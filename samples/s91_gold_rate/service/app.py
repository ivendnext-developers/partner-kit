#!/usr/bin/env python3
"""S91 — *Gold-rate pricing*: the service that writes the day's gold prices, and answers the till at Pay (standard library only).

    a schedule ``pass`` (every minute): checks each *Gold rate* in Draft, so a person can confirm it; writes the prices of the
                        confirmed ones, for their day only; puts back a price something else changed; says on the record what it did
    POST /gld/check     the till's check before payment (``check/1``): a gold line sells at today's price or not at all. It is
                        answered from what the pass last read back from the site, so it never waits for the site
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

THE ORDER OF A WRITE (``Pass.write``): the day's price, then a read of it, and only then the end of the rows it replaces. In
any other order an item stands at 0 in every store. Nothing is ended for an item the app has not priced.

WHAT A PASS TRUSTS: the rows as the site holds them. It works out the whole of what the site should hold and writes what
differs, so a pass that died half way is finished by the next one, whatever it left. It never skips a record because of what it
remembers having written.

WHAT IT KEEPS, in the shops table beside the retailer's record: the book (the days in force with their rates, how far each
write got, the last rate of each purity) and, for each gold item, its purity and its price in each unit for each day in force.
No name, no description, no cashier, no customer. The till sends the sale with each check: it is judged and dropped.

WHAT ARRIVES: every read names its fields. A row that names a customer or a batch arrives as its name, its item and its list.
Saves go through ``bulk_update``, whose answer holds no record. ⚠ A NEW price row can only be made by the record API, and its
answer is the row whole, the item's name and description in it: only its name and its figures are kept.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL        https://erp.your-retailer.com
    IVN_SHOP_KEY        <api key>:<api secret> of the app's own user
    IVN_CHECK_SECRET    the check's secret, as the install showed it (pp_gld:sub:gold)
    PP_STATE            a folder the service may write to: what it keeps
MANY RETAILERS (the app template's handshake; guide chapter 1a):
    IVN_LIBRARY_APP     the App library's id (ivendnext_gld), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE
GLD_PREFIX names the record types (``PP GLD``, the default; the App library's copy: ``IVENDNEXT GLD``).

Run:
    python3 service/app.py service/.env.local            # the web server
    python3 service/app.py --pass service/.env.local     # one pass, for a schedule of your own
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json; ``lambda_handler`` below).

The door (``Tenant``) is S90's (``samples/s90_digital_codes/service/app.py``) with S77's save: a defect here is a defect there.
"""

from __future__ import annotations

import base64
import concurrent.futures
import datetime
import hashlib
import hmac
import http.client
import json
import os
import random
import re
import signal
import sys
import threading
import time
import urllib.parse
import zlib
import zoneinfo
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import asked  # noqa: E402
import function  # noqa: E402
import gold  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

ROUTE, KEY = "/gld/check", "gold"
SKEW_S = 300                         # a signed call older than this is refused
READ_S = 60.0                        # one read or write of a pass
AT_ONCE = 8                          # retailers a pass serves side by side: one whose site is down or slow holds up no other's turn. Each turn holds all its gold items in memory
SHARE_S = 240                        # one retailer's part of a pass: the next pass goes on where it stopped
FULL_S = 30 * 60                     # every item and row is read again this often, changed or not (a deleted row makes no sign)
OVERLAP = datetime.timedelta(minutes=10)     # a row saved in a long import carries the time it was saved, not committed
SAID_S = 10                          # how often a running write says how far it is
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the clock a site keeps when its setup never set one
NAMES_BYTES = 2000                   # names in one read's filter: a site refuses an address over 4,094 bytes
PAGE = 1000                          # rows in one read
ITEMS = 40                           # items written, read back and settled at a time
BATCH = 25                           # rows saved in one call
TEST_S = 1.2                         # one read of a test call: the site waits 3 seconds for it
HANDS = 4                            # calls side by side: a store is selling meanwhile
BUCKETS = 16                         # the items' prices are kept in this many parts, so a check reads the few it needs
MANY = 500                           # more changed items than this: read everything
PASS = "pass"
PRICE = "Item Price"
FOR_ALL = [["customer", "is", "not set"], ["supplier", "is", "not set"], ["batch_no", "is", "not set"]]
ROW_FIELDS = ["name", "item_code", "price_list", "uom", "price_list_rate", "valid_from", "valid_upto", "packing_unit"]


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, why: str = ""):
        super().__init__(msg)                   # what goes in the log: never the site's words
        self.code, self.why = code, why         # the HTTP status, and the site's reason for the record


class KeyRefused(TenantError):
    """No key of the app's reached the service yet, the site answered 401 or 403 to it, or brings its rows without a field that was asked for (the
    app's role has lost *Read* on Item): *Test connection* then says to press *Connect again*, and the till's check judges no gold."""


class Denied(str):
    """The site's reason for a refused save, where it is that the app's role may not write."""


class Tenant:
    """The service's only door into iVendNext, as the app's own integration user. One connection for each thread that calls."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = READ_S):
        at = urllib.parse.urlsplit(base)
        self.host, self.kind = at.netloc, http.client.HTTPSConnection if at.scheme == "https" else http.client.HTTPConnection
        self.timeout, self._auth, self._mine = timeout, f"token {key}:{secret}", threading.local()

    def _open(self, method: str, path: str, what: str, body: bytes | None) -> dict:
        line = getattr(self._mine, "line", None)
        try:
            if line is None:
                line = self._mine.line = self.kind(self.host, timeout=self.timeout)
            line.request(method, path, body, {"Authorization": self._auth, "Accept": "application/json", "Content-Type": "application/json"})
            r = line.getresponse()
            raw = r.read()
            if r.will_close:
                self.close()
            out = json.loads(raw or b"{}")
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds timeouts and TLS
            self.close()
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None
        if r.status != 200:
            raise (KeyRefused if r.status in (401, 403) else TenantError)(f"{method} {what} -> HTTP {r.status}", r.status, _why(out.get("exception")) if isinstance(out, dict) and out.get("exception") else "")
        return out

    def close(self) -> None:
        line, self._mine.line = getattr(self._mine, "line", None), None
        if line is not None:
            line.close()

    def _data(self, method: str, path: str, kind, body: dict | None = None, query: dict | None = None):
        url = "/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + _query(query)
        what = path.split("/")[0]
        out = self._open(method, url, what, json.dumps(body).encode() if body is not None else None)
        data = out.get("data") if isinstance(out, dict) else None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {what} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str) -> dict:
        """The app's own settings, or System Settings. No record of the retailer's trade is opened by name: it would arrive whole."""
        return self._data("GET", f"{doctype}/{name}", dict)

    def rows(self, doctype: str, fields: list, filters: list, order_by: str = "name asc", limit: int = 0, **more) -> list:
        got = self._data("GET", doctype, list, query={"fields": fields, "filters": filters, "order_by": order_by, "limit_page_length": limit, **more})
        if gone := asked.left_out(got, fields):         # never "no purity": every gold item would leave the book, and sell at any price
            raise KeyRefused(f"GET {doctype} -> no {gone[0]}", 403, f"the app's role may not read {doctype}")
        return got

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, dict, body)

    def me(self) -> str:
        """The app's own user on this site."""
        return str(self._open("POST", "/api/method/ivendnext_mpos.api.v1.get_logged_user", "me", b"{}").get("message") or "")

    def save(self, doctype: str, docs: list[dict]) -> dict[str, str]:
        """Save some records and receive nothing of them: {name: why} of those the site refused. It answers 200 to a refusal."""
        out = self._open("POST", "/api/method/ivendnext_mpos.api.v1.bulk_update", doctype,
                         json.dumps({"docs": json.dumps([{**d, "doctype": doctype} for d in docs])}).encode())
        failed = (out.get("message") or {}).get("failed_docs") if isinstance(out, dict) else None
        if not isinstance(failed, list):
            raise TenantError(f"SAVE {doctype} -> an answer with no data")
        return {(f.get("doc") or {}).get("docname") or "": _why(f.get("exc")) for f in failed}


def _query(query: dict) -> str:
    return urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v for k, v in query.items()})


def _why(exc) -> str:
    """The site's own reason for a refusal: the last line of its answer, without markup and without its error's name."""
    last = ([ln for ln in str(exc or "").strip().splitlines() if ln.strip()] or [""])[-1]
    if "PermissionError" in last.partition(":")[0]:
        return Denied("the app's role may not write it")
    words = gold.plain(re.sub(r"<[^>]*>", "", re.sub(r"^[\w.]+(Error|Exception|Item)?: ", "", last)))
    return words[:200] or "no reason given"


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def log(**said) -> None:
    print(json.dumps(said) + "\n", end="", flush=True)     # one write: a pass's threads share the log


def parts(names, room: int = NAMES_BYTES):
    """The names, in lists each short enough for a filter in an address."""
    out, left = [], 0
    for n in sorted({n for n in names if n}):
        size = len(urllib.parse.quote_plus(json.dumps(n))) + 4          # and the comma before it
        if not out or size > left:
            out.append([])
            left = room
        out[-1].append(n)
        left -= size
    return out


# ── what the service keeps of one retailer ──

class Memory:
    """The book and the items' prices, in the shops table under names no site has (a "|" in each)."""

    def __init__(self, store, site: str):
        self.store, self.name = store, f"gold|{site}"

    def book(self) -> dict:
        return self.store.get(self.name) or {}

    def put_book(self, book: dict) -> None:
        self.store.put(self.name, book)

    @staticmethod
    def bucket(code: str) -> int:
        return zlib.crc32(code.encode()) % BUCKETS

    def entries(self, codes) -> dict[str, dict]:
        """What is held of these items; an item not held is not in the answer."""
        wanted = {c for c in codes if c}
        numbers = sorted({self.bucket(c) for c in wanted})
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(numbers))) as pool:
            got = list(pool.map(lambda n: self.store.get(f"{self.name}|{n}") or {}, numbers))
        return {c: e for part in got for c, e in part.items() if c in wanted}

    def all(self) -> dict[str, dict]:
        return {c: e for n in range(BUCKETS) for c, e in (self.store.get(f"{self.name}|{n}") or {}).items()}

    def put(self, entries: dict[str, dict], changed) -> None:
        """Write the parts that hold a changed item."""
        for n in sorted({self.bucket(c) for c in changed}):
            self.store.put(f"{self.name}|{n}", {c: e for c, e in entries.items() if self.bucket(c) == n})

    def forget(self) -> None:
        for name in [self.name, *(f"{self.name}|{n}" for n in range(BUCKETS))]:
            self.store.delete(name)


# ── one pass for one retailer ──

RECORD = ["name", "day", "modified", "workflow_state", "confirmed_as", "change_is_right", "checked_rows",
          "says", "progress", "not_priced", "repriced", "replaced", "other_lists", "named_prices"]
RECORD_ROWS = ["name", "idx", "purity", "rate", "checked_purity", "checked_rate", "last_rate", "items", "words"]
CHANGED = "These rates changed after they were checked. Press Correct, save, and confirm again."
KEEPS = "Today's prices are still the ones confirmed at {at}. They change when you confirm this record again."


class Pass:
    def __init__(self, door, memory: Memory, now: datetime.datetime, until: float, clock=time.monotonic):
        self.door, self.memory, self.now, self.until, self.clock = door, memory, now, until, clock
        self.began = clock()
        self.today, self.did = now.date().isoformat(), {"written": 0, "ended": 0, "refused": 0}
        self.book = memory.book()
        self.days: dict = self.book.setdefault("days", {})
        self.held: dict | None = None
        self.said_at = 0.0
        self.lost = False                                   # a price was refused for want of a right

    def at(self) -> datetime.datetime:
        """The site's clock now."""
        return self.now + datetime.timedelta(seconds=self.clock() - self.began)

    # ── reading ──

    def together(self, calls: list) -> list:
        """Each call's answer, in order, a few side by side; the first failure is raised."""
        if len(calls) < 2:
            return [f() for f in calls]
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(HANDS, len(calls))) as pool:
            return list(pool.map(lambda f: f(), calls))

    def every(self, doctype: str, fields: list, filters: list, **more) -> list:
        """All the rows, a page at a time, by name. A page of a joined read may cut the last record's rows: that record is read again."""
        out, after = [], ""
        while True:
            page = self.door.rows(doctype, fields, filters + ([["name", ">", after]] if after else []), "name asc", PAGE, **more)
            if len(page) < PAGE:
                return out + page
            last = page[-1]["name"]
            whole = [r for r in page if r["name"] != last] or page
            out += whole
            after = whole[-1]["name"]

    def items(self, codes=None) -> dict[str, gold.Item]:
        fields = ["name", "stock_uom", "weight_per_unit", "weight_uom", gold.F_PURITY, gold.F_MAKING, "custom_is_weighted_item", "disabled", "has_variants",
                  "uoms.uom as unit_uom", "uoms.conversion_factor as unit_factor"]
        if codes is None:
            got = self.every("Item", fields, [[gold.F_PURITY, "is", "set"]])
        else:
            got = [r for p in self.together([lambda p=p: self.every("Item", fields, [["name", "in", p]]) for p in parts(codes)]) for r in p]
        units: dict[str, dict] = {}
        for r in got:
            if r.get("unit_uom"):
                units.setdefault(r["name"], {})[r["unit_uom"]] = gold.dec(r.get("unit_factor"))
        return {r["name"]: gold.Item(r, units.get(r["name"], {})) for r in got}

    def rows(self, lists: list[str], codes=None) -> dict[tuple[str, str], list]:
        """The price rows for everyone on these lists: {(item, list): rows}."""
        if codes is None:
            asks = [[["price_list", "=", n], [f"item_code.{gold.F_PURITY}", "is", "set"]] for n in lists]
        else:
            asks = [[["price_list", "=", n], ["item_code", "in", p]] for n in lists for p in parts(codes)]
        out: dict = {}
        for got in self.together([lambda a=a: self.every(PRICE, ROW_FIELDS, [*a, *FOR_ALL]) for a in asks]):
            for r in got:
                out.setdefault((r["item_code"], r["price_list"]), []).append(r)
        return out

    def records(self, name: str = "") -> list[dict]:
        """The rates dated from a week ago on, or one, each with its rows in order. Who made or saved one is not asked for."""
        first = (self.now.date() - datetime.timedelta(days=7)).isoformat()
        got = self.every(gold.RATE, [*RECORD, *(f"rates.{f} as row_{f}" for f in RECORD_ROWS)], [["name", "=", name] if name else ["day", ">=", first]])
        out: dict = {}
        for r in got:
            rec = out.setdefault(r["name"], {**{k: r.get(k) for k in RECORD}, "day": gold.day(r["day"]), "rates": []})
            if r.get("row_name"):
                rec["rates"].append({f: r.get(f"row_{f}") for f in RECORD_ROWS})
        for rec in out.values():
            rec["rates"].sort(key=lambda x: x["idx"])
        return sorted(out.values(), key=lambda r: r["day"])

    # ── the whole pass ──

    def run(self) -> dict:
        settings = self.door.doc(gold.SETTINGS, gold.SETTINGS)
        lists = {r["name"]: r for r in self.door.rows("Price List", ["name", "currency", "selling", "enabled"], [])}
        self.terms = terms = gold.Terms(settings, lists)
        self.selling = [n for n, r in lists.items() if r.get("selling")]
        if (settings.get("says") or "") != terms.says():
            self.door.save(gold.SETTINGS, [{"docname": gold.SETTINGS, "says": terms.says()}])
        for _ in range(3):                                  # a rate confirmed or taken back while the write ran: from the top
            if not self.once():
                break
        self.book.pop("lost", None)
        if self.lost:
            self.book["lost"] = 1
        self.memory.put_book(self.book)
        return self.did

    def once(self) -> bool:
        """The rates, the write, the words. True when a rate moved meanwhile."""
        self.recs = self.records()
        taken_back = self.adopt()
        self.book["read"] = self.today                      # the day whose rates are known: the till's check says "no rate today" of no other
        mark = json.dumps([self.today, self.terms.currency, self.terms.lists, str(self.terms.step), self.terms.rounding])
        whole = (self.held is None and "count" not in self.book) or bool(taken_back) or mark != self.book.get("mark") \
            or any(d.get("writing") for d in self.days.values()) or self.at().timestamp() - self.book.get("full_at", 0) > FULL_S
        if "count" in self.book:
            self.drafts()                                   # before a long write: a person is waiting for Confirm
        moved = False
        codes = set() if self.terms.stop else None if whole else self.changed()     # stopped: the prices written stay as they are
        if codes is None or codes:
            moved = self.write(codes, taken_back)
            if codes is None and not moved and not self.short():
                self.book.update(mark=mark, full_at=self.at().timestamp())
        self.drafts()
        self.tell()
        return moved

    def short(self) -> bool:
        return self.clock() > self.until

    # ── the rates ──

    def adopt(self) -> set[str]:
        """Take the rates in force into the book. The later days whose rate was taken back are returned: their prices end."""
        hist = self.book.setdefault("last", {})
        for d in sorted(d for d in self.days if d < self.today):
            hist.update(self.days.pop(d)["rates"])
        if not hist and not self.book.get("looked_back"):   # a first pass, or a store that was lost: the newest earlier rate
            got = self.door.rows(gold.RATE, ["name"], [["day", "<", self.today], ["confirmed_as", "is", "set"]], "day desc", 1)
            if got:
                for r in self.door.rows(gold.RATE, ["rates.purity as purity", "rates.checked_rate as rate"], [["name", "=", got[0]["name"]]]):
                    if gold.dec(r.get("rate")) > 0:
                        hist[r["purity"]] = str(gold.dec(r["rate"]))
            self.book["looked_back"] = 1
        there = {}
        for r in self.recs:
            if r["day"] >= self.today and gold.in_force(r):
                there[r["day"]] = r
                if gold.as_checked(r) and not self.terms.stop:
                    rates = {x["purity"]: str(gold.dec(x["rate"])) for x in r["rates"]}
                    was = self.days.get(r["day"], {})
                    if was.get("rates") != rates:
                        self.days[r["day"]] = {"record": r["name"], "rates": rates, "at": self.at().strftime("%H:%M"), "writing": True,
                                               **{k: was[k] for k in ("repriced", "replaced") if k in was}}
        back = {d for d in self.days if d > self.today and d not in there}
        for d in back:
            del self.days[d]
        for k in ("back", "taken_back"):                    # to end; and to say so for as long as the rate stands in Draft
            self.book[k] = sorted(d for d in {*self.book.get(k, []), *back} - set(self.days) if d >= self.today)
        return set(self.book["back"])

    def last(self, on: str) -> dict[str, Decimal]:
        """The last rate of each purity confirmed for a day before ``on``: a rate being corrected is never measured against the slip in it."""
        out = dict(self.book.get("last") or {})
        for d in sorted(self.days):
            if d < on:
                out.update(self.days[d]["rates"])
        return {p: Decimal(r) for p, r in out.items()}

    def drafts(self) -> None:
        """Check the figures of each rate in Draft. In any other state nothing is checked."""
        for r in self.recs:
            state, body = r["workflow_state"], {}
            if state != gold.DRAFT:
                continue
            if r["day"] < self.today:
                self.put(r, {"says": "This day is past: its prices are not changed. Add a Gold rate for today."})
                continue
            costs = {} if self.terms.stop else self.costs({x["purity"]: gold.dec(x["rate"]) for x in r["rates"] if x.get("purity") and gold.dec(x["rate"]) > 0})
            body = gold.check(r, self.last(r["day"]), self.book.get("count") or {}, costs, r["day"] in self.days)
            says = body.pop("problems")
            if self.terms.stop:
                says, body = [self.terms.stop], {"checked_rows": 0, "rates": [{**x, "checked_rate": 0, "checked_purity": ""} for x in body["rates"]]}
            now = self.days.get(r["day"])
            if now and r["day"] == self.today:
                says.append(KEEPS.format(at=now["at"]))
            elif r["day"] in self.book["taken_back"]:
                says.append("The prices written for this day were taken back.")
            shown = [costs[p] for p in (x["checked_purity"] for x in body["rates"]) if p in costs]
            self.put(r, {**body, "says": "\n".join(says), "progress": "At these rates: " + ", ".join(f"{c} {price:,}" for c, price in shown) + "." if shown else ""})

    def costs(self, rates: dict[str, Decimal]) -> dict[str, tuple[str, Decimal]]:
        """One item of each purity, and its price at the rate typed: a real price to look at before the yes."""
        first: dict = {}
        for c, e in sorted(self.entries().items()):
            if not e.get("why"):
                first.setdefault(e["purity"], c)
        rates = {p: rate for p, rate in rates.items() if p in first}
        items = self.items([first[p] for p in rates]) if rates else {}
        out = {}
        for p, rate in rates.items():
            item = items.get(first[p])
            price = gold.prices(rate, item, self.terms).get(item.stock) if item and item.purity == p and not item.why_not() else None
            if price:
                out[p] = (item.code, price)
        return out

    def put(self, rec: dict, body: dict) -> None:
        """Write on a rate what differs from what it holds, unless a person saved it since it was read: a row is sent whole, so
        an old reading would put an old figure back."""
        if "rates" in body:
            same = {x["name"]: x for x in body["rates"]}
            rows = [{**r, **same[r["name"]]} for r in rec["rates"]]
            if all(_same(r, n) for r, n in zip(rec["rates"], rows)):
                body.pop("rates")
            else:
                body["rates"] = rows
        body = {k: v for k, v in body.items() if k == "rates" or not _equal(rec.get(k), v)}
        if not body or rec.get("theirs"):
            return
        if rec.get("saved"):                                # by this pass: is it still as this pass left it?
            now = self.records(rec["name"])
            if not now or _typed(now[0]) != _typed(rec):
                rec["theirs"] = True                        # the next pass reads it from the top
                return
            rec["modified"] = now[0]["modified"]
        if self.door.save(gold.RATE, [{"docname": rec["name"], "modified": rec["modified"], **body}]):
            rec["theirs"] = True
            return
        rec.update(body, saved=True)

    def wrote(self, bad: dict) -> dict:
        """What a save refused, as it came; a refusal for want of a right is kept in mind."""
        self.lost = self.lost or any(isinstance(why, Denied) for why in bad.values())
        return bad

    # ── the prices ──

    def entries(self) -> dict[str, dict]:
        if self.held is None:
            self.held = self.memory.all()
        return self.held

    def changed(self) -> set[str] | None:
        """The gold items saved, or with a price row saved by anyone but the app, since the last pass; None for more than MANY."""
        self.book["me"] = self.book.get("me") or self.door.me()
        since = self.book.get("since") or "2000-01-01 00:00:00"
        self.next_since = (self.at() - OVERLAP).strftime("%Y-%m-%d %H:%M:%S")
        items = self.door.rows("Item", ["name"], [[gold.F_PURITY, "is", "set"], ["modified", ">", since]], limit=MANY + 1)
        rows = self.door.rows(PRICE, ["name", "item_code"], [[f"item_code.{gold.F_PURITY}", "is", "set"], ["modified", ">", since], ["modified_by", "!=", self.book["me"]]], limit=MANY + 1)
        self.book["since"] = self.next_since
        if len(items) > MANY or len(rows) > MANY:
            return None
        return {r["name"] for r in items} | {r["item_code"] for r in rows} | {c for c, e in self.entries().items() if e.get("refused")}

    def write(self, codes, taken_back: set[str]) -> bool:
        """Bring the site's rows for these items (all, when None) to the rates in force. True: stop, a rate moved."""
        if codes is None:
            self.book["since"] = (self.at() - OVERLAP).strftime("%Y-%m-%d %H:%M:%S")
        terms, held = self.terms, self.entries()
        self.book["currency"] = terms.currency
        items = self.items(codes)
        if codes is None:
            left = [c for c in held if c not in items]      # no purity any more, renamed or deleted
            items.update(self.items(left) if left else {})
            for c in left:
                if c not in items:
                    held.pop(c)
                    self.memory.put(held, [c])
        lists = terms.lists
        rows = self.rows(lists, codes) if (self.days or taken_back or any(e.get("first") for e in held.values())) else {}
        if codes is None:
            left = [c for c in items if not items[c].purity]
            rows.update(self.rows(lists, left) if left else {})
        jobs, quiet = [], []
        for code in sorted(items):
            item, entry = items[code], held.get(code) or {}
            why, wanted, minor = item.why_not() if item.purity else "it has no purity", {}, {}
            for on, d in self.days.items():
                if why or item.purity not in d["rates"]:
                    continue
                got = gold.prices(Decimal(d["rates"][item.purity]), item, terms)
                if not got:
                    why, wanted, minor = "its price would be 0 or less", {}, {}
                    break
                wanted.update({(u, on): p for u, p in got.items()})
                minor[on] = {u: int(p.scaleb(gold.digits(terms.currency))) for u, p in got.items()}
            job = {"item": item, "entry": entry, "why": why, "wanted": wanted, "minor": minor, "write": [], "end": []}
            # its price of today goes when it can no longer be priced, and when today's corrected rate leaves its purity out
            gone = bool(entry.get("first") and (why or (self.today in self.days and not wanted)))
            for n in lists:
                mine = rows.get((code, n), [])
                w, e = gold.plan(mine, wanted, item.units, self.today, gone, taken_back)
                was = {r["name"]: r for r in mine}
                job["write"] += [(n, name, body, was.get(name)) for name, body in w]
                job["end"] += [(n, name, body, was[name]) for name, body in e]
            (jobs if job["write"] or job["end"] else quiet).append(job)
        self.settle(quiet, {})
        for d in self.days.values():
            if codes is None:
                d["total"], d["done"] = self.priced(items, d), self.priced([j["item"] for j in quiet], d)
        self.memory.put_book(self.book)                         # from here the till is told that the write is running
        moved = False
        for n in range(0, len(jobs), ITEMS):
            if self.short() or self.moved():
                moved = not self.short()
                break
            self.page(jobs[n:n + ITEMS])
            self.memory.put_book(self.book)
            if self.clock() - self.said_at > SAID_S:
                self.tell()
        else:
            for d in self.days.values():
                if codes is None:
                    d["writing"] = False
                if not d.get("writing"):
                    ours = [e for e in held.values() if e["purity"] in d["rates"] and not e.get("why")]
                    d["total"], d["done"] = len(ours), sum(1 for e in ours if not e.get("refused"))
            if codes is None and not self.did.get("not_ended"):
                self.book["back"] = [d for d in self.book["back"] if d not in taken_back]
        count: dict = {}
        for e in held.values():
            if not e.get("why"):
                count[e["purity"]] = count.get(e["purity"], 0) + 1
        self.book["count"] = count
        self.others()
        self.memory.put_book(self.book)
        return moved

    def priced(self, items, d: dict) -> int:
        got = items.values() if isinstance(items, dict) else items
        return sum(1 for i in got if i.purity in d["rates"] and not i.why_not())

    def moved(self) -> bool:
        """Did a rate change its state since this pass read it?"""
        got = {r["name"]: r for r in self.door.rows(gold.RATE, ["name", "workflow_state", "confirmed_as"], [["day", ">=", self.today]])}
        was = {r["name"]: r for r in self.recs if r["day"] >= self.today}
        return got.keys() != was.keys() or any((r["workflow_state"], r.get("confirmed_as") or "") != (was[n]["workflow_state"], was[n].get("confirmed_as") or "") for n, r in got.items())

    def page(self, jobs: list) -> None:
        """Some items: their prices written, read back, and only then the rows they replace ended."""
        refused: dict[str, str] = {}
        saves = [(j, n, name, body) for j in jobs for n, name, body, _ in j["write"] if name]
        makes = [(j, n, body) for j in jobs for n, name, body, _ in j["write"] if not name]

        def save(some):
            try:
                bad = self.wrote(self.door.save(PRICE, [{"docname": name, **body} for _, _, name, body in some]))
            except TenantError as e:
                bad = dict.fromkeys((name for _, _, name, _ in some), e.why or "no answer")
                self.lost = self.lost or isinstance(e, KeyRefused)
            for j, n, name, _ in some:
                if name in bad:
                    refused[j["item"].code] = f"{n}: {bad[name]}"

        def make(j, n, body):
            try:
                self.door.insert(PRICE, {"item_code": j["item"].code, "price_list": n, **body})
            except TenantError as e:
                refused[j["item"].code] = f"{n}: {e.why or 'no answer'}"
                self.lost = self.lost or isinstance(e, KeyRefused)

        self.together([lambda s=saves[i:i + BATCH]: save(s) for i in range(0, len(saves), BATCH)] + [lambda m=m: make(*m) for m in makes])
        back = self.rows(self.terms.lists, [j["item"].code for j in jobs]) if saves or makes else None
        ends = []
        for j in jobs:
            code = j["item"].code
            for n in self.terms.lists:
                now = back.get((code, n), []) if back is not None else None
                right = back is None or all(any(r["uom"] == u and gold.holds(r, p, on) for r in now) for (u, on), p in j["wanted"].items())
                if right:
                    ends += [(name, body) for m, name, body, _ in j["end"] if m == n]
                elif code not in refused:
                    refused[code] = f"{n}: its new price did not read back"
        for i in range(0, len(ends), BATCH):
            try:
                bad = len(self.door.save(PRICE, [{"docname": name, **body} for name, body in ends[i:i + BATCH]]))
            except TenantError as e:
                log(end=str(e))
                bad = len(ends[i:i + BATCH])
            self.did["not_ended"] = self.did.get("not_ended", 0) + bad
        self.did["written"] += len(saves) + len(makes)
        self.did["ended"] += len(ends)
        self.did["refused"] += len(refused)
        self.notes(jobs, refused)
        self.settle(jobs, refused)
        for d in self.days.values():
            if "done" in d:
                d["done"] = min(d["total"], d["done"] + self.priced([j["item"] for j in jobs if j["item"].code not in refused], d))
                d["last_at"] = self.at().strftime("%H:%M:%S")

    def notes(self, jobs: list, refused: dict) -> None:
        """What the day's record shows of these items: rows replaced, and prices that moved after the morning's write."""
        for on, d in self.days.items():
            for j in jobs:
                code, had = j["item"].code, (j["entry"].get("days") or {}).get(on)
                if code in refused or on not in j["minor"]:
                    continue
                unit = j["item"].stock
                new, old = j["minor"][on][unit], (had or {}).get(unit)
                if not d.get("writing") and new != old:
                    shown = "no price" if old is None else self.money(old)
                    d["repriced"] = [*d.get("repriced", []), f"{code}: {shown} → {self.money(new)}"][-gold.SHOWN:]
                if on == min(self.days):
                    theirs = [r for _, _, body, r in j["write"] if r and gold.day(r.get("valid_from")) == body["valid_from"] == on
                              and (not gold.holds(r, gold.dec(r.get("price_list_rate")), on) or had == j["minor"][on])]
                    theirs += [r for _, _, _, r in j["end"] if not (gold.day(r.get("valid_from")) == gold.day(r.get("valid_upto")))]
                    if theirs and code not in d.get("replaced", []):
                        d["replaced"] = [*d.get("replaced", []), code]

    def money(self, minor: int) -> str:
        return f"{Decimal(minor).scaleb(-gold.digits(self.terms.currency)):,}"

    def settle(self, jobs: list, refused: dict) -> None:
        """Keep what the site now holds of these items: this is what the till is answered from."""
        held, changed = self.entries(), []
        for j in jobs:
            code, old = j["item"].code, j["entry"]
            if not j["item"].purity:
                if code in held:
                    held.pop(code)
                    changed.append(code)
                continue
            new = {"purity": j["item"].purity}
            if j["why"]:
                new["why"] = j["why"]
            if code in refused:
                new["refused"] = refused[code]
            days = (old.get("days") or {}) if code in refused else j["minor"]
            days = {d: u for d, u in days.items() if d >= self.today}
            if days:
                new["days"] = days
            first = min([old["first"]] if old.get("first") else [], default=min(days, default=""))
            if first:
                new["first"] = first
            new.update({k: old[k] for k in ("other", "named") if k in old})
            if new != old:
                held[code] = new
                changed.append(code)
        if changed:
            self.memory.put(held, changed)

    # ── prices the app does not write ──

    def others(self) -> None:
        """Gold prices on lists the settings do not name, and rows that name a customer or a batch: counted, never changed."""
        live = [["valid_upto", "is", "not set"], ["valid_upto", ">=", self.today]]
        mine = [f"item_code.{gold.F_PURITY}", "is", "set"]
        away = [n for n in self.selling if n not in self.terms.lists]
        fields = ["name", "item_code", "price_list"]
        calls = [lambda p=p: self.every(PRICE, fields, [["price_list", "in", p], mine, *FOR_ALL], or_filters=live) for p in parts(away)]
        calls += [lambda w=w: self.every(PRICE, fields, [["selling", "=", 1], [w, "is", "set"], mine], or_filters=live) for w in ("customer", "batch_no")]
        got = self.together(calls)
        lists, named, codes, special = {}, {}, {}, set()
        for r in {r["name"]: r for part in got[:-2] for r in part}.values():
            lists.setdefault(r["price_list"], []).append(r["item_code"])
            codes.setdefault(r["item_code"], set()).add(r["price_list"])
        for r in {r["name"]: r for part in got[-2:] for r in part}.values():
            named.setdefault(r["price_list"], []).append(r["item_code"])
            special.add(r["item_code"])
        self.book.update({k: {n: [len(v), gold.some(sorted(set(v)))] for n, v in x.items()} for k, x in (("others", lists), ("named", named))})
        held, changed = self.entries(), []
        for c, e in held.items():
            new = {**{k: v for k, v in e.items() if k not in ("other", "named")}, **({"other": sorted(codes[c])} if c in codes else {}), **({"named": 1} if c in special else {})}
            if new != e:
                held[c] = new
                changed.append(c)
        if changed:
            self.memory.put(held, changed)

    # ── the words on the records ──

    def tell(self) -> None:
        """What each rate from today on says of its prices."""
        self.said_at = self.clock()
        held = self.entries()
        for r in self.recs:
            if r["day"] < self.today:
                continue
            force, d = gold.in_force(r), self.days.get(r["day"])
            body = {}
            if force:
                right = gold.as_checked(r)
                body["says"] = self.terms.stop or ("" if right else CHANGED)
            elif r["workflow_state"] != gold.DRAFT:
                state = str(r["workflow_state"] or "").removeprefix(f"{gold.PREFIX} ")
                body["says"] = "" if gold.as_checked(r) else f"This rate stands in {state}, and its figures are not the ones that were checked. Send it back to Draft and save it there."
            if d and force:
                done, total = d.get("done", 0), d.get("total", 0)
                body["progress"] = f"{done:,} of {total:,} items written" + (f". The last at {d['last_at']}." if d.get("last_at") else ".")
                if not total and not d.get("writing"):
                    body["progress"] = "No item to price: set Gold purity and Weight Per Unit, in grams, on your gold items."
                body["repriced"] = "\n".join(d.get("repriced", []))
                gone = d.get("replaced", [])
                body["replaced"] = f"{gold.plural(len(gone), 'item')} had another price from today on, now ended: {gold.some(gone)}" if gone else ""
            why = {c: f"its price was refused ({e['refused']})" for c, e in held.items() if e.get("refused")}
            body["not_priced"] = gold.by_reason({**why, **{c: e["why"] for c, e in held.items() if e.get("why")}})
            if r["day"] == self.today:
                body["other_lists"] = "\n".join(self.other_words(n, *c) for n, c in sorted((self.book.get("others") or {}).items()))
                body["named_prices"] = "\n".join(
                    f"{n} holds {gold.plural(c, 'gold price')} for one customer or one batch ({codes}). At Checkout, gold at that price is refused: end the customer's price, delete the batch's."
                    for n, (c, codes) in sorted((self.book.get("named") or {}).items()))
            self.put(r, body)

    def other_words(self, name: str, n: int, codes: str) -> str:
        other = self.terms.other_currency.get(name)
        if other:
            return f"{name} is in {other} and holds {gold.plural(n, 'gold price')} ({codes}). The app cannot price it: end that price, or accept that gold is refused on it."
        return f"{name} holds {gold.plural(n, 'gold price')} this app did not write ({codes}). Ask your administrator to add {name} in Gold pricing settings, or end that price."


def _typed(rec: dict) -> tuple:
    """What a person puts on a rate: its state, the tick and each row's purity and rate."""
    return (rec["workflow_state"], rec.get("confirmed_as") or "", int(rec.get("change_is_right") or 0),
            [(r["name"], r["purity"], gold.dec(r["rate"])) for r in rec["rates"]])


def _equal(a, b) -> bool:
    if isinstance(b, (int, float)):
        return abs(gold.dec(a) - gold.dec(b)) < Decimal("0.0000005")
    return str(a or "") == str(b or "")


def _same(row: dict, new: dict) -> bool:
    return all(_equal(row.get(k), v) for k, v in new.items())


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("GLD_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but GLD_PREFIX is not (IVENDNEXT GLD for the App library's app)")
        gold.use_prefix(prefix or "PP GLD")
        self.tenants, self.now, self.clock, self.zones = tenants, now, clock, {}
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_CHECK_SECRET", "PP_STATE"])
            self.site, self.secret = (urllib.parse.urlsplit(one["IVN_SHOP_URL"]).netloc or "").lower(), one["IVN_CHECK_SECRET"]
            os.makedirs(one["PP_STATE"], exist_ok=True)
            self.store = store or shops.FileStore(os.path.join(one["PP_STATE"], "gold.json"))
            self.tenant = tenant or (lambda: tenants(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"]))

    def no_key(self, record) -> bool:
        """Has a retailer's site not handed over its integration user's key?"""
        return self.app and not any(k.startswith("user:") for k in (record or {}).get("secrets") or {})

    def lose(self, site: str) -> None:
        """The site refused the app's key, or a read it needs: kept with the book, for the till's check, until a pass goes through."""
        memory = Memory(self.store, site)
        book = memory.book()
        if not book.get("lost"):
            memory.put_book({**book, "lost": 1})

    def door(self, site, store=None):
        """The retailer's door: None until its site handed over the app's user's key."""
        if not self.app:
            return self.tenant() if site == self.site else None
        record = (store or self.store).get(site)
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None

    def local(self, zone: str) -> datetime.datetime:
        """The site's own clock, as the site writes its times: never this machine's."""
        try:
            at = zoneinfo.ZoneInfo(zone or SITE_DEFAULT_ZONE)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            at = zoneinfo.ZoneInfo(SITE_DEFAULT_ZONE)
        return datetime.datetime.fromtimestamp(self.now(), at).replace(tzinfo=None)

    # ── the till's call ──

    def signed(self, headers, raw: bytes, secrets: list) -> bool:
        stamp, given = headers.get("X-iVendNext-Timestamp") or "", headers.get("X-iVendNext-Signature") or ""
        if not stamp.isdigit() or abs(self.now() - int(stamp)) > SKEW_S:
            return False
        return any(hmac.compare_digest(base64.b64encode(hmac.new(s, stamp.encode() + b"." + raw, hashlib.sha256).digest()).decode(), given) for s in secrets)

    def readable(self, site) -> None:
        """Raises unless a pass could read the site now: the check answers from what the last pass kept, so a sale does not show that the site
        refuses the app's key, and tomorrow's price is never written."""
        door = self.door(site)
        if door is None:
            raise KeyRefused("the site has not handed over its integration user's key")
        door.timeout = TEST_S
        reads = [lambda t=t: door.doc(t, t) for t in ("System Settings", gold.SETTINGS)] + [
            lambda t=t: door.rows(t, ["name"], [["name", "=", "-"]]) for t in (gold.RATE, "Price List", PRICE)] + [
            lambda: door.rows("Item", ["name", gold.F_PURITY], [], limit=1)]        # any one: without the right its name comes back alone
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(reads)) as pool:
            list(pool.map(lambda read: read(), reads))

    def check(self, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site = shops.site_of(headers.get(shops.SITE_HEADER)) if self.app else self.site
            record = self.store.get(site) if self.app and site else None
        except Exception:                               # noqa: BLE001 — the store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        secrets = shops.secrets_for(record, f"{self.app}:sub:{KEY}") if self.app else [self.secret.encode()]
        if not self.signed(headers, raw, secrets):
            return 401, {"error": "the signature does not match"}
        if testcall.is_test(headers):                   # checked as a real call; nothing is judged, only whether the prices could be kept
            return testcall.answer(KEY, lambda: self.readable(site), KeyRefused)
        try:
            context = json.loads(raw)["context"]
            codes = [ln["item_code"] for ln in context["lines"]]
        except (ValueError, KeyError, TypeError):
            return 400, {"error": "not a check call"}
        try:
            memory = Memory(self.store, site)
            book = memory.book()
            entries, today = memory.entries(codes) if book else {}, self.local(book.get("zone")).date().isoformat()
            # the last pass could not read the site, or write its prices: nobody knows today's rate, so no gold is judged, and before the first
            # whole pass nobody knows which items are gold. The retailer's own When the service is down decides, never a refusal of ours
            if book.get("lost") or self.no_key(record):
                lines = gold.lines_of(context, entries, today, True)
                if back := gold.came_back(lines):
                    return 200, back
                if lines or "count" not in book:
                    log(check="not connected")
                    return 403, {"error": testcall.NOT_CONNECTED}
            answer = gold.judge(context, book, entries, today)
            if book.get("read", today) != today and answer.get("reason", "").startswith(gold.NO_RATE.partition("{")[0]):
                log(check="the day's rates are not read yet")
                return 503, {"error": "ask again"}
        except Exception as e:                          # noqa: BLE001 — no answer: the retailer's own choice for that applies
            log(check="no answer", error=type(e).__name__)
            return 503, {"error": "ask again"}
        log(check=answer["verdict"], gold=len(entries))
        return 200, answer

    # ── the schedule ──

    def run(self, seconds: float = 900) -> dict:
        """One pass over every connected retailer, side by side. Each is claimed, so two copies never work one at once."""
        out, ends = {}, self.clock() + seconds
        claimed = function.Claimed(self.store, seconds, kind=PASS) if self.app else None

        def turn(site):
            try:
                door = self.door(site, claimed)
                if door is None:
                    out[site] = {"state": "not_set_up"}
                elif self.clock() < ends - 60:
                    memory = Memory(self.store, site)
                    zone = door.doc("System Settings", "System Settings").get("time_zone")
                    p = Pass(door, memory, self.local(zone), min(self.clock() + SHARE_S, ends - 60), self.clock)
                    p.book["zone"] = zone or SITE_DEFAULT_ZONE
                    out[site] = p.run()
            except TenantError as e:
                out[site] = {"error": str(e)}
                if isinstance(e, KeyRefused):
                    try:
                        self.lose(site)
                    except Exception as x:              # noqa: BLE001 — the store did not answer: the next pass says it
                        out[site]["not_kept"] = type(x).__name__
            except Exception as e:      # noqa: BLE001 — one retailer's trouble never stops another's pass
                out[site] = {"error": type(e).__name__}
            finally:
                if claimed:
                    claimed.release(site)
        sites = claimed.sites() if claimed else [self.site]
        random.shuffle(sites)                           # with more than AT_ONCE of them, no retailer always comes last
        with concurrent.futures.ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
            list(pool.map(turn, sites))
        log(**{PASS: out})
        return out

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
        """Every call. The web server and the function entry both use it."""
        path = path.split("?", 1)[0]
        if method == "GET" and path == "/health":
            return 200, {"ok": 1}
        if method == "POST" and path == ROUTE:
            return self.check(headers, raw)
        if method == "POST" and self.app and path in (shops.CONNECT, shops.DISCONNECT):
            code, answer = shops.handle(self.store, self.app, path, headers, raw)
            if code == 200 and path == shops.DISCONNECT:
                try:
                    Memory(self.store, answer["disconnected"]).forget()
                except Exception:       # noqa: BLE001 — the retailer has left: nothing reads what is left of it
                    pass
            return code, answer
        return 404, {"error": "not found"}


def scheduled(svc: Service, name: str, seconds: float = 900) -> dict:
    return svc.run(seconds)


lambda_handler = function.entry(lambda: Service(dict(os.environ)), lambda svc, *call: svc.handle(*call), scheduled)


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 20

        def _answer(self, method: str):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)) if method == "POST" else b""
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
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_CHECK_SECRET", "PP_STATE"))):
        raise SystemExit("set IVN_SHOP_URL, IVN_SHOP_KEY, IVN_CHECK_SECRET and PP_STATE (one retailer), or IVN_LIBRARY_APP with a store (many retailers)")
    svc = Service(conf)
    if once:                                          # one pass, as the hosting's schedule runs it
        svc.run()
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": gold.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
