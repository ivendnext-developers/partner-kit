#!/usr/bin/env python3
"""S100: *Extended warranties*: each plan a till sells is kept against the unit it was sold with, and follows that unit through
returns, exchanges and cancels (standard library only).

    a schedule ``pass`` (every 5 minutes), for each connected retailer:
        1. which sales to look at: a till sale of a plan, any return, any canceled sale, booked or changed since the last pass; the
           records on which somebody has typed a serial number; the exchanges whose new sale was not booked yet
           and the plans that wait for a product's warranty days, which hold a number now
        2. for each of them, what every plan's record should hold (``exw.wanted``), written where the record differs
        3. the plans whose last day has gone by
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

There is nothing to press. A record is worked out from the sale, its returns and the new sales of its exchanges every time, never
from what the last pass thought, so a pass that ran twice, or stopped half way, leaves the same records. ``source`` (the sold line
and the plan's place on it) is unique on the site, so no plan has two.

It keeps one thing between passes: how far it has read (``Marks``), in the site's own clock. The log holds counts and the kind of an
error, never a name. It asks for no price and no payment.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL        https://erp.your-retailer.com
    IVN_SHOP_KEY        <api key>:<api secret> of the app's own user
    EXW_MARK_FILE       where to keep how far it has read (service/.mark.local.json)
MANY RETAILERS (the app template's handshake; guide chapter 1a):
    IVN_LIBRARY_APP     the App library's id (ivendnext_exw), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE
EXW_PREFIX names the record type and the fields (``PP EXW``, the default; the App library's copy: ``IVENDNEXT EXW``).

Run:
    python3 service/app.py service/.env.local            # the web server (health and the handshake)
    python3 service/app.py --pass service/.env.local     # one pass, for a schedule of your own
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json; ``lambda_handler`` below).

The door (``Site``) and ``Service.run`` are S98's (``samples/s98_auto_receive_transfers/service/app.py``), which has them from S96: a
defect here is a defect there. Report it on the kit's issues (``feedback/README.md``).
"""

from __future__ import annotations

import datetime
import http.client
import json
import os
import re
import signal
import sys
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import asked  # noqa: E402
import exw  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402

READ_S = 60.0                        # one call
ADDRESS = 3000                       # a site refuses an address over 4,094 bytes: a longer question goes in the call's body
AT_ONCE = 16                         # retailers a pass serves side by side: one whose site is down or slow holds up no other's turn
STOP_S = 15                          # a pass stops asking a site this long before its own time is up
NEEDS_S = 60                         # no more sales are begun with less time left than this
PAGE = 500                           # changed sales asked for at a time
TOGETHER = 40                        # sales read and settled at a time
NAMES = 100                          # names in one question
OVERLAP = datetime.timedelta(minutes=10)       # read again at each pass: tills book out of order
STAMP = "%Y-%m-%d %H:%M:%S.%f"
EARLIEST = "2000-01-01 00:00:00.000000"
PASS = "pass"

SALE, LINE, ITEM, SERIAL = "POS Invoice", "POS Invoice Item", "Item", "Serial No"
HEAD = ["name", "docstatus", "is_return", "return_against", "transaction_mode", "posting_date", "creation", "customer", "set_warehouse", exw.KEY, exw.REF, exw.EXCHANGE]
LINES = ["items.name as line", "items.idx as idx", "items.item_code as item_code", "items.item_name as item_name", "items.qty as qty", "items.serial_no as serial_no",
         "items.warehouse as warehouse", "items.pos_invoice_item as pos_invoice_item", f"items.{exw.LINK} as {exw.LINK}"]
KEPT = ["status", "serial_no", "unit", "item", "unit_name", "plan", "plan_name", "months", "counts_from", "starts", "covered_until", "last_day", "customer", "sale", "sold_on", "store", "changed_by",
        "moved_from", "note", "source", "unit_sale", "waits_for", "pick_seen", "chosen"]
NUMBER = "sale_no"                   # the sale's number as plain text (manifest 0.2.0): never among those, since a site on the version before has no such field


class SiteError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = "", words: str = ""):
        super().__init__(msg)
        self.code, self.kind, self.words = code, kind, words        # the HTTP status, the error's type, what a person would have read

    @property
    def said_no(self) -> bool:
        """The site answered and refused, so nothing was saved. Anything else leaves the outcome unknown."""
        return self.code is not None and 400 <= self.code < 500 and self.code != 429        # 429: ask again later


def said(out) -> tuple[str, str]:
    """(the error's type, the site's own words) of a refusal."""
    try:
        kind = out.get("exc_type")
        told = [json.loads(m) if isinstance(m, str) else m for m in json.loads(out.get("_server_messages") or "[]")]
    except (ValueError, AttributeError, TypeError):
        return "", ""
    text = next((str(m.get("message") or "") for m in reversed(told) if isinstance(m, dict)), "")
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", text)).strip()
    return (kind if isinstance(kind, str) and kind.isidentifier() else ""), text[:300]


class Site:
    """The service's only door into iVendNext, as the app's own user."""

    def __init__(self, base: str, key: str):
        at = urllib.parse.urlsplit(base)
        self.host, self.kind = at.netloc, http.client.HTTPSConnection if at.scheme == "https" else http.client.HTTPConnection
        self._auth, self._line = f"token {key}", None
        self.until = None                       # the moment (time.monotonic) by which every call must have answered

    def left(self) -> float:
        return float("inf") if self.until is None else self.until - time.monotonic()

    def _open(self, method: str, path: str, what: str, body=None) -> dict:
        """One call. The connection is kept for the next one. An answer that sends the key elsewhere is an error, and no call is
        made twice: one that broke off may have booked."""
        wait = min(READ_S, self.left())
        if wait < 0.2:
            raise SiteError(f"{method} {what} -> out of time")
        try:
            if self._line is None:
                self._line = self.kind(self.host, timeout=wait)
                self._line.connect()
            self._line.sock.settimeout(wait)
            self._line.request(method, path, json.dumps(body).encode() if body is not None else None,
                               {"Authorization": self._auth, "Accept": "application/json", "Content-Type": "application/json", "User-Agent": "extended-warranties"})
            r = self._line.getresponse()
            raw = r.read()
            if r.will_close:
                self.close()
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds timeouts and TLS
            self.close()
            raise SiteError(f"{method} {what} -> {type(e).__name__}") from None
        try:
            out = json.loads(raw or b"{}")
        except ValueError:
            out = None
        if r.status != 200:
            raise SiteError(f"{method} {what} -> HTTP {r.status}", r.status, *said(out))
        if not isinstance(out, dict):
            raise SiteError(f"{method} {what} -> an answer with no data")
        return out

    def close(self) -> None:
        line, self._line = self._line, None
        if line is not None:
            line.close()

    def _data(self, method: str, path: str, kind, body=None, asked: str = ""):
        what = path.split("/")[0]
        out = self._open(method, "/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1)) + asked, what, body)
        if not isinstance(out.get("data"), kind):
            raise SiteError(f"{method} {what} -> an answer with no data")
        return out["data"]

    def rows(self, doctype: str, fields: list, filters: list, order_by: str = "name asc", limit: int = 0, start: int = 0) -> list:
        """Every row unless ``limit`` says how many (a list read gives 20 when it is asked for neither)."""
        q = {"fields": json.dumps(fields), "filters": json.dumps(filters), "order_by": order_by, "limit_page_length": limit, "limit_start": start}
        address = urllib.parse.urlencode(q)
        got = self._data("GET", doctype, list, asked=f"?{address}") if len(address) < ADDRESS else self._data("GET", doctype, list, q)
        if gone := asked.left_out(got, fields):          # never "no plan": the sales would be passed over for good
            raise SiteError(f"GET {doctype} -> no {gone[0]}: the app's role may not read it", 403)
        return got

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, dict, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", dict, body)


def log(**said_) -> None:
    print(json.dumps(said_) + "\n", end="", flush=True)     # one write: a pass's threads share the log


def parts(names, size: int = NAMES) -> list:
    names = sorted({n for n in names if n})
    return [names[i:i + size] for i in range(0, len(names), size)]


class Book:
    """The retailer's sales, items and serial numbers, each read once in a pass's step: what ``exw.wanted`` asks."""

    def __init__(self, site: Site):
        self.site = site
        self._sales: dict = {}
        self._returns: dict = {}
        self._new: dict = {}
        self._items: dict = {}
        self._serials: dict = {}

    def _read(self, *filters) -> list:
        """Whole sales, by name: the header's fields and the lines, in their order."""
        out: dict = {}
        for r in self.site.rows(SALE, HEAD + LINES, list(filters)):
            sale = out.setdefault(r["name"], {**{k: r.get(k) for k in HEAD}, "items": []})
            if r.get("line"):
                sale["items"].append({"name": r["line"], **{k: r.get(k) for k in ("idx", "item_code", "item_name", "qty", "serial_no", "warehouse", "pos_invoice_item", exw.LINK)}})
        for sale in out.values():
            sale["items"].sort(key=lambda x: x["idx"] or 0)
            self._sales[sale["name"]] = sale
        return list(out.values())

    def ready(self, names: list) -> None:
        """These sales, their returns, the new sales of their exchanges and the items on them, in four questions instead of four for each."""
        got = self._read(["name", "in", names])
        notes = self._notes(names)
        keys = [k for k in {exw.new_sale_key(n) for n in notes} if k]
        new = self._read([exw.KEY, "in", keys], ["is_return", "=", 0], ["docstatus", "=", 1]) if keys else []
        for k in keys:
            self._new[k] = next((s for s in new if s[exw.KEY] == k), None) or self._sent(k)
        codes = {ln["item_code"] for s in got + new for ln in s["items"]} - set(self._items)
        for some in parts(codes):
            for r in self.site.rows(ITEM, ["name", "item_name", "variant_of", "is_stock_item", "has_serial_no", "warranty_period"], [["name", "in", some]]):
                self._items[r["name"]] = r

    def _notes(self, names: list) -> list:
        got = self._read(["return_against", "in", names], ["is_return", "=", 1], ["docstatus", "=", 1])
        for n in names:
            self._returns[n] = [g for g in got if g["return_against"] == n]
        return got

    def sale(self, name: str) -> dict | None:
        if name not in self._sales:
            self._read(["name", "=", name])
        return self._sales.get(name)

    def returns(self, name: str) -> list:
        if name not in self._returns:
            self._notes([name])
        return self._returns[name]

    def new_sale(self, key: str) -> dict | None:
        if key not in self._new:
            self._new[key] = next(iter(self._read([exw.KEY, "=", key], ["is_return", "=", 0], ["docstatus", "=", 1])), None) or self._sent(key)
        return self._new[key]

    def _sent(self, key: str) -> dict | None:
        """The new sale of an exchange that a phone sent to a till: the till books it under a key of its own and keeps the exchange's in its reference."""
        return next(iter(self._read([exw.REF, "=", exw.SENT + key], ["is_return", "=", 0], ["docstatus", "=", 1])), None)

    def item(self, code: str) -> dict:
        if code not in self._items:
            rows = self.site.rows(ITEM, ["name", "item_name", "variant_of", "is_stock_item", "has_serial_no", "warranty_period"], [["name", "=", code]])
            self._items[code] = rows[0] if rows else {}
        return self._items[code]

    def serial(self, number: str) -> dict:
        if number not in self._serials:
            rows = self.site.rows(SERIAL, ["name", "item_code", "customer", "warranty_expiry_date"], [["name", "=", number]])
            self._serials[number] = rows[0] if rows else {}
        return self._serials[number]

    def unit_of(self, number: str, sale: str) -> dict | None:
        """The unit with this serial number, where it was sold last: on the plan's own sale, on another till sale, or, for one the back office sold, by the serial
        number's own *Customer*. None for a number you do not have, or one still in stock. For a product with no serial number, the number of its sale."""
        def on(sales):
            for s in sorted(sales, key=lambda x: str(x["creation"]), reverse=True):
                for ln in s["items"]:
                    held = next((n for n in exw.numbers(ln["serial_no"]) if n.casefold() == number.casefold()), None)
                    if held:
                        return {"sale": s["name"], "line": ln["name"], "serial": held, "place": 0, "of": 1, "item": ln["item_code"], "customer": s["customer"]}
            return None
        own = on([self.sale(sale)])
        if own:
            return own
        held = self.serial(number)
        if not held:
            return self.on_sale(number)
        return on(self._read([LINE, "item_code", "=", held["item_code"]], [LINE, "serial_no", "like", f"%{held['name']}%"], ["is_return", "=", 0], ["docstatus", "=", 1])) or (
            {"sale": "", "line": "", "serial": held["name"], "place": 0, "of": 1, "item": held["item_code"], "customer": held["customer"]} if held.get("customer") else None)

    def on_sale(self, number: str) -> dict | None:
        """The one product with no serial number on the sale with this number: for a television, the sale is all there is to name."""
        sale = next(iter(self._read(["name", "=", number])), None)      # as typed: a site does not mind capitals
        if not sale or sale["is_return"] or sale["docstatus"] != 1:
            return None
        lines = [ln for ln in sale["items"] if self.item(ln["item_code"]).get("is_stock_item") and exw.units(self, ln) and not exw.numbers(ln["serial_no"])]
        if len(lines) != 1:
            return None
        n = exw.count(lines[0])
        return {"sale": sale["name"], "line": lines[0]["name"], "serial": "", "place": 0, "of": n, "item": lines[0]["item_code"], "customer": sale["customer"]}


class Marks:
    """How far one site has been read, by the site's own clock: beside its place in the shops store, under a name no site can have."""

    def __init__(self, store, site: str):
        self.store, self.name = store, shops.CLAIM_MARK.join(("exw", site, "mark"))

    def get(self) -> dict | None:
        return self.store.get(self.name)

    def put(self, mark: dict) -> None:
        self.store.put(self.name, mark)


class Pass:
    """One look at one retailer. ``connected_s``: the seconds since its site connected, for the first look."""

    def __init__(self, site: Site, marks: Marks, today: datetime.date, connected_s: float = 0):
        self.site, self.marks, self.today, self.connected_s = site, marks, today.isoformat(), connected_s
        self.updated = False
        self.did = {"kept": 0, "changed": 0, "expired": 0}

    def records(self, *filters) -> list:
        return self.site.rows(exw.RECORD, ["name", "pick", *KEPT], list(filters))

    def begin(self) -> dict:
        """The first look starts at the install: the site's newest sale, less the time since it connected. Older sales are left alone."""
        mark = self.marks.get()
        if not mark:
            newest = self.site.rows(SALE, ["modified"], [], "modified desc", 1)
            at = (stamp(newest[0]["modified"]) - datetime.timedelta(seconds=self.connected_s)).strftime(STAMP) if newest else EARLIEST
            mark = {"at": at, "first": at}
            self.marks.put(mark)
        return mark

    def since(self, look: str, first: str, plans: dict) -> tuple[list, bool]:
        """(what was booked, changed or canceled since, the oldest first; whether there is more)."""
        seen = ["name", "modified", "is_return", "return_against", "docstatus"]
        asks = [[["is_return", "=", 1], ["docstatus", ">", 0]], [["is_return", "=", 0], ["docstatus", "=", 2]]]
        asks += [[["is_return", "=", 0], ["docstatus", "=", 1], ["creation", ">=", first], [LINE, "item_code", "in", some]] for some in parts(plans)]
        out, until = {}, None
        for ask in asks:
            rows = self.site.rows(SALE, seen, [["modified", ">=", look], *ask], "modified asc", PAGE)
            if len(rows) == PAGE and str(rows[-1]["modified"]) <= look:        # a page of one moment: all of it
                rows = self.site.rows(SALE, seen, [["modified", ">=", look], *ask], "modified asc")
            elif len(rows) == PAGE:
                until = min(until or str(rows[-1]["modified"]), str(rows[-1]["modified"]))
            out.update({r["name"]: r for r in rows})
        return sorted((r for r in out.values() if until is None or str(r["modified"]) <= until), key=lambda r: str(r["modified"])), until is not None

    def sales_of(self, events: list, plans: dict) -> set:
        """The sales whose plans these may touch: a sale of a plan itself, and every sale a record of ours names, as its own or as the unit's."""
        named = {r["return_against"] if r["is_return"] else r["name"] for r in events} - {None, ""}
        sales = {r["name"] for r in events if not r["is_return"] and r["docstatus"] == 1}
        for some in parts(named):
            for field in ("sale", "unit_sale"):
                sales |= {r["sale"] for r in self.site.rows(exw.RECORD, ["sale"], [[field, "in", some]])}
        return sales

    def fill(self) -> None:
        """The sale's number on the records made before the box for it: once, a page at a pass. A site on the version before has no such field and
        answers 417 (or 403, as for a right that is gone: the next read says that one)."""
        try:
            for r in self.site.rows(exw.RECORD, ["name", "sale"], [[NUMBER, "is", "not set"], ["sale", "is", "set"]], limit=PAGE):
                self.write({NUMBER: r["sale"]}, r["name"], "numbered")
            self.updated = True
        except SiteError as e:
            if e.code not in (403, 417):
                raise

    def asked(self) -> set:
        """The sales of the records a person has answered since, or answered again, of those whose exchange has its new sale now, and of those whose
        product has its warranty days in digits now."""
        asks = ["name", "sale", "status", "pick", "pick_seen", "waits_for"]
        open_ = self.site.rows(exw.RECORD, asks, [["status", "in", [*exw.WAITING, exw.UNDATED]]]) + self.site.rows(exw.RECORD, asks, [["status", "=", exw.COVERED], ["chosen", "is", "set"]])
        out = {r["sale"] for r in open_ if (r["pick"] or "").strip() != (r["pick_seen"] or "")}
        late = [r for r in open_ if (r["waits_for"] or "").startswith(exw.DAYS)]
        still = {r["name"] for some in parts(r["waits_for"].removeprefix(exw.DAYS) for r in late) for r in self.site.rows(ITEM, ["name", "warranty_period"], [["name", "in", some]]) if exw.period(r) is None}
        out |= {r["sale"] for r in late if r["waits_for"].removeprefix(exw.DAYS) not in still or self.updated and r["status"] == exw.UNKNOWN}
        keys = {r["waits_for"]: r["sale"] for r in open_ if r["waits_for"] and not r["waits_for"].startswith(exw.DAYS)}
        for some in parts(keys):
            out |= {keys[r[exw.KEY]] for r in self.site.rows(SALE, ["name", exw.KEY], [[exw.KEY, "in", some], ["is_return", "=", 0], ["docstatus", "=", 1]])}
            sent = {(exw.SENT + k).casefold(): keys[k] for k in some}
            out |= {sent[r[exw.REF].casefold()] for r in self.site.rows(SALE, ["name", exw.REF], [[exw.REF, "in", [exw.SENT + k for k in some]], ["is_return", "=", 0], ["docstatus", "=", 1]])}
        return out

    def settle(self, sales, plans: dict) -> None:
        for some in parts(sales, TOGETHER):
            book, had = Book(self.site), {}
            book.ready(some)
            for r in self.records(["sale", "in", some]):
                had.setdefault(r["sale"], {})[r["source"]] = r
            for name in some:
                sale = book.sale(name)
                if not sale:
                    continue
                for source, want in exw.wanted(book, sale, plans, had.get(name) or {}, self.today).items():
                    self.keep(want, (had.get(name) or {}).get(source))

    def keep(self, want: dict, had: dict | None) -> None:
        """Written where it differs. One record the site refuses never stops the ones after it."""
        if want["status"] == exw.UNDATED and not self.updated:       # a site on the version before has no such status; the reason is on the record all the same
            want = {**want, "status": exw.UNKNOWN}
        body = {k: want[k] for k in KEPT if not had or plain(want[k]) != plain(had.get(k))}
        if body and not had and self.updated:
            body[NUMBER] = want["sale"]
        if body:
            self.write(body, had["name"] if had else "", "changed" if had else "kept")

    def write(self, body: dict, name: str, done: str) -> None:
        try:
            if name:
                self.site.update(exw.RECORD, name, body)
            else:
                self.site.insert(exw.RECORD, body)
            self.did[done] = self.did.get(done, 0) + 1
        except SiteError as e:
            if not e.said_no or e.code in (401, 403):       # a right that is missing stops the pass: the plan waits, it is not passed over
                raise
            if name or e.kind not in ("UniqueValidationError", "DuplicateEntryError"):      # another pass made it
                self.did["errors"] = self.did.get("errors", 0) + 1
                log(record_refused=e.kind or e.code)

    def expire(self) -> None:
        """A site counts an empty day as long ago, so those are left out: they wait for their unit."""
        for r in self.site.rows(exw.RECORD, ["name", "status"], [["status", "in", list(exw.RUNNING)], ["covered_until", "is", "set"], ["covered_until", "<", self.today]], limit=PAGE):
            self.write({"status": exw.EXPIRED, **({"note": ""} if r["status"] in exw.WAITING else {})}, r["name"], "expired")

    def work(self) -> dict:
        mark = self.begin()                     # first: where the first look starts is kept even when the items cannot be read yet
        self.fill()
        plans = {r["name"]: r for r in self.site.rows(ITEM, ["name", "item_name", f"{exw.MONTHS} as months", f"{exw.FROM} as counts_from"], [[exw.MONTHS, ">", 0]])}
        self.settle(self.asked(), plans)
        look, more = max((stamp(mark["at"]) - OVERLAP).strftime(STAMP), mark["first"]), True
        while more and self.site.left() > NEEDS_S:
            events, more = self.since(look, mark["first"], plans)
            for i in range(0, len(events), PAGE):
                some = events[i:i + PAGE]
                self.settle(self.sales_of(some, plans), plans)
                look = max(look, stamp(some[-1]["modified"]).strftime(STAMP))
                mark = {**mark, "at": max(mark["at"], look)}
                self.marks.put(mark)
        self.did.update({"later": 1} if more else {})
        self.expire()
        return self.did


def plain(value) -> str:
    return "" if value in (None, 0, "0") else str(value)


def stamp(value) -> datetime.datetime:
    return datetime.datetime.fromisoformat(str(value))


def since_connected(record: dict | None) -> float:
    """Seconds since the site connected (its install, or its last *Connect again*); 0 where that is not known."""
    try:
        at = datetime.datetime.strptime((record or {}).get("connected") or "", "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return 0
    return max(0.0, (datetime.datetime.now(datetime.timezone.utc) - at).total_seconds())


class Service:
    def __init__(self, conf: dict, store=None, sites=Site, now=time.time):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("EXW_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but EXW_PREFIX is not (IVENDNEXT EXW for the App library's app)")
        exw.use_prefix(prefix or "PP EXW")
        self.sites, self.now = sites, now
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            self.one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY"])
            self.site = (urllib.parse.urlsplit(self.one["IVN_SHOP_URL"]).netloc or "").lower()
            self.store = store or shops.FileStore(conf.get("EXW_MARK_FILE") or os.path.join(HERE, ".mark.local.json"))

    def door(self, site: str, record: dict | None):
        """The retailer's door: None until its site handed over the app's user's key."""
        if not self.app:
            return self.sites(self.one["IVN_SHOP_URL"], self.one["IVN_SHOP_KEY"])
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return self.sites(record["url"], record["secrets"][users[0]]) if record and users else None

    def today(self) -> datetime.date:
        """A day that has begun everywhere: a plan is never called expired on its last day, wherever the retailer is."""
        return (datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc) - datetime.timedelta(hours=12)).date()

    def run(self, seconds: float = 900) -> dict:
        """One pass over every connected retailer, side by side. Each is claimed, so two copies never work one at once."""
        out, until = {}, time.monotonic() + seconds - STOP_S
        claimed = function.Claimed(self.store, seconds, kind=PASS) if self.app else None

        def turn(site):
            door = None
            try:
                record = claimed.get(site) if claimed else None
                door = self.door(site, record)
                if door is None:
                    out[site] = {"state": "not_set_up"}
                    return
                door.until = until
                out[site] = Pass(door, Marks(self.store, site), self.today(), since_connected(record)).work()
            except SiteError as e:
                out[site] = {"error": str(e)}
            except Exception as e:      # noqa: BLE001: one retailer's trouble never stops another's pass
                out[site] = {"error": type(e).__name__}
            finally:
                if door is not None:
                    door.close()
                if claimed:
                    claimed.release(site)
        with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
            list(pool.map(turn, claimed.sites() if claimed else [self.site]))
        log(**{PASS: out})
        return out

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
        path = path.split("?", 1)[0]
        if method == "GET" and path == "/health":
            return 200, {"ok": 1}
        if method == "POST" and self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return shops.handle(self.store, self.app, path, headers, raw)
        return 404, {"error": "not found"}


lambda_handler = function.entry(lambda: Service(dict(os.environ)), lambda svc, *call: svc.handle(*call), lambda svc, name, seconds: svc.run(seconds))


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 20

        def _answer(self, method: str):
            raw = self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1 << 20)) if method == "POST" else b""
            code, answer = svc.handle(method, self.path, self.headers, raw)
            body = json.dumps(answer).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._answer("GET")

        def do_POST(self):
            self._answer("POST")

        def log_message(self, fmt, *args):     # the server's own access line carries the path; keep it off
            pass

    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


def env_file(path: str) -> dict:
    with open(path) as f:
        return dict(line.rstrip("\n").split("=", 1) for line in f if "=" in line and not line.startswith("#"))


def main():
    args = sys.argv[1:]
    once = bool(args and args[0] == f"--{PASS}")
    args = args[1:] if once else args
    conf = dict(os.environ, **(env_file(args[0]) if args else {}))
    svc = Service(conf)
    if once:                                          # one pass, as the hosting's schedule runs it
        svc.run()
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": exw.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
