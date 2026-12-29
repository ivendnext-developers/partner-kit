#!/usr/bin/env python3
"""S99 — *Supplier lead times*: how long each supplier really takes, from a chain's own orders and receipts, and its items' lead times put right at one press
(standard library only).

    a schedule ``pass`` (every five minutes), for each connected retailer:
        first what a press left to save, and the figures a buyer has just ticked to keep;
        then, once a night after 02:00 on the site's own clock, on the first pass after the install, and after a press has saved something: every supplier's line and
        every item whose lead time the deliveries say is wrong are worked out again (``Look.work_out``)
    POST /slt/use       the Desk button *Use the proposed lead times*, on a supplier or on ticked items
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

WHAT KEEPS IT RIGHT:

  * It writes one field of the retailer's, *Lead Time in days* on the item, and only for a person's press. A save names that field alone, so no reorder level, price or
    other field goes with it, and the site's answer holds nothing of the item (``Site.save``).
  * Each item is read again just before it is saved: one that no longer holds the figure the proposal was made from is left as it is, and named.
  * A press on a supplier writes down that it was made before it saves anything (*Being saved for*), so one that breaks off is finished by the next pass. Ticked items it
    has no time for are written down as *To save*. Saving the same figure twice changes nothing, so a person may always press again.
  * A record somebody saved while the night's work was going on is not written over (``modified`` goes with each save): the next work-out sees it.

It reads the dates and quantities of purchase orders and receipts, the items' names and lead times, and the supplier named on each order; no price, amount or customer.
It keeps nothing between passes. The log holds counts and the kind of an error, never a name.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL        https://erp.your-retailer.com
    IVN_SHOP_KEY        <api key>:<api secret> of the app's own user
    IVN_USE_SECRET      the secret of the Desk action's subscription
MANY RETAILERS (the app template's handshake; guide chapter 1a):
    IVN_LIBRARY_APP     the App library's id (ivendnext_slt), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE
SLT_PREFIX names the record types (``PP SLT``, the default; the App library's copy: ``IVENDNEXT SLT``).

Run:
    python3 service/app.py service/.env.local            # the web server
    python3 service/app.py --pass service/.env.local     # one pass, for a schedule of your own
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json; ``lambda_handler`` below).

The door (``Site``) and ``Service.run`` are S98's (``samples/s98_auto_receive_transfers/service/app.py``), ``Site.save`` is S77's: a defect here is a defect there.
Report it on the kit's issues (``feedback/README.md``).
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import http.client
import json
import os
import re
import signal
import sys
import threading
import time
import urllib.parse
import zoneinfo
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import slt  # noqa: E402
import testcall  # noqa: E402
from asked import left_out  # noqa: E402

PASS, SUB, ROUTE = "pass", "use", "/slt/use"
READ_S = 60.0                        # one call of a pass
PRESS_S, REST_S, MARK_S = 8.5, 2.5, 0.03     # Desk waits ten seconds for a press: all of it, what is kept for its last writes, and one row written down for later
SKEW_S = 300                         # how far a press's time may be from ours
ADDRESS = 3000                       # a site refuses an address over 4,094 bytes: a longer question goes in the call's body
NAMES = 300                          # names in one read's filter
PAGE = 5000                          # lines in one read
WEEK = 7                             # days of receipts in one read
SAVES, OWN_SAVES = 10, 50            # items in one save, which a person may be waiting for; the app's own records in one
AT_ONCE = 8                          # retailers a pass serves side by side: one whose site is down or slow holds up no other's turn. A chain of 100,000 receipt lines takes 70 MB
STOP_S = 15                          # a pass stops asking a site this long before its own time is up
NIGHT = 2                            # the hour of the site's clock from which a night's work-out may begin
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the clock a site keeps when its setup never set one
STAMP = "%Y-%m-%d %H:%M:%S"

ORDER, RECEIPT, ITEM = "Purchase Order", "Purchase Receipt", "Item"
AGENTS = "Retail AI Agents"          # where release 27.1.0 keeps the site's usual lead time
RECEIPT_LINES = ["name", "posting_date", "items.item_code as item_code", "items.warehouse as store", "items.purchase_order as po", "items.purchase_order_item as line"]
ORDER_LINES = ["name", "transaction_date", "supplier", "supplier_name", "items.name as line", "items.schedule_date as asked"]
OWING_LINES = [*ORDER_LINES, "status", "items.item_code as item_code", "items.qty as qty", "items.received_qty as received", "items.returned_qty as returned", "items.warehouse as store", "items.delivered_by_supplier as direct"]
CHANGE = ["name", "item", "item_name", "supplier", "on_record", "proposed", "why", "keep", "state", "note", "saved_by", "saved_on", "modified"]

NOT_SET_UP = "The app has no key to this site yet. Ask your administrator to open Supplier lead times in the App library and press Connect again."
REFUSED = "iVendNext refused the app's user. Ask your administrator to open Supplier lead times in the App library and press Connect again."
SLOW = "iVendNext did not answer in time. Press again: nothing is saved twice."


class SiteError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = "", words: str = ""):
        super().__init__(msg)
        self.code, self.kind, self.words = code, kind, words        # the HTTP status, the error's type, what a person would have read


class NoKey(Exception):
    """The site has handed over no key."""


def said(out) -> tuple[str, str]:
    """(the error's type, the site's last words to a person, without their markup) of an answer."""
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
        """One call. The connection is kept for the next one. An answer that sends the key elsewhere is an error, and no call is made twice."""
        wait = min(READ_S, self.left())
        if wait < 0.2:
            raise SiteError(f"{method} {what} -> out of time")
        try:
            if self._line is None:
                self._line = self.kind(self.host, timeout=wait)
                self._line.connect()
            self._line.sock.settimeout(wait)
            self._line.request(method, path, json.dumps(body).encode() if body is not None else None,
                               {"Authorization": self._auth, "Accept": "application/json", "Content-Type": "application/json", "User-Agent": "supplier-lead-times"})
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
        if r.status not in (200, 202):          # 202: a record deleted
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
        asked = {"fields": json.dumps(fields), "filters": json.dumps(filters), "order_by": order_by, "limit_page_length": limit, "limit_start": start}
        address = urllib.parse.urlencode(asked)
        got = self._data("GET", doctype, list, asked=f"?{address}") if len(address) < ADDRESS else self._data("GET", doctype, list, asked)
        if gone := left_out(got, fields):          # a right the app has lost, never "no lead time" or "no stock item"
            raise SiteError(f"GET {doctype} -> no {gone[0]}: the app's role may not read it", 403)
        return got

    def named(self, doctype: str, fields: list, names, more: list | None = None, field: str = "name") -> list:
        names = sorted({n for n in names if n})
        return [r for i in range(0, len(names), NAMES) for r in self.rows(doctype, fields, [[field, "in", names[i:i + NAMES]], *(more or [])])]

    def single(self, doctype: str) -> dict:
        return self._data("GET", f"{doctype}/{doctype}", dict)

    def insert(self, doctype: str, body: dict) -> None:
        self._data("POST", doctype, dict, body)

    def delete(self, doctype: str, name: str) -> None:
        self._open("DELETE", f"/api/resource/{urllib.parse.quote(doctype, safe='')}/{urllib.parse.quote(name, safe='')}", doctype)

    def save(self, doctype: str, bodies: dict, most: int = OWN_SAVES) -> dict:
        """Save the fields named on each record, {name: fields}, and receive nothing of them: {a name the site refused: (the error's type, its words)}. The site answers
        200 to a refusal, and gives the words for the last one alone, so a refused record is saved once more by itself to learn why."""
        lost, names = {}, list(bodies)
        for i in range(0, len(names), most):
            some = names[i:i + most]
            out = self._open("POST", "/api/method/ivendnext_mpos.api.v1.bulk_update", f"SAVE {doctype}",
                             {"docs": json.dumps([{**bodies[n], "doctype": doctype, "docname": n} for n in some])})
            failed = (out.get("message") or {}).get("failed_docs") if isinstance(out.get("message"), dict) else None
            if not isinstance(failed, list):
                raise SiteError(f"SAVE {doctype} -> an answer with no data")
            for f in failed:
                name = (f.get("doc") or {}).get("docname")
                if len(some) == 1:
                    kinds = re.findall(r"^(?:\w+\.)*(\w+Error)\b", str(f.get("exc") or ""), re.M)
                    lost[name] = kinds[-1] if kinds else "", said(out)[1]
                else:
                    lost.update(self.save(doctype, {name: bodies[name]}, 1))
        return lost


def log(**said_) -> None:
    print(json.dumps(said_) + "\n", end="", flush=True)     # one write: a pass's threads share the log


def day(v) -> datetime.date:
    return datetime.date.fromisoformat(str(v)[:10])


def came_in(o: dict) -> float:
    """What an order's line has had delivered. The site takes goods sent back off what was received: they came all the same."""
    return float(o.get("received") or 0) + float(o.get("returned") or 0)


class Look:
    """One look at one retailer: what a press asks for, and what a pass does."""

    def __init__(self, site: Site, now: datetime.datetime):
        self.site, self.now = site, now
        self._copied: bool | None = None

    # ── a person's press ─────────────────────────────────────────────────────────────────────────────────────────────

    def changes(self, *filters) -> list:
        return self.site.rows(slt.CHANGE, CHANGE, list(filters))

    def waiting(self, supplier: str) -> list:
        return self.changes(["supplier", "=", supplier], ["state", "in", [slt.DECIDE, slt.NOT_SAVED]])

    def for_supplier(self, name: str, user: str) -> slt.Tally:
        """Every item of a supplier that waits. That it was asked for is written first: a pass finishes what this call does not."""
        self.site.save(slt.SUPPLIER, {name: {"saving_for": user}})
        who = next((r["supplier"] for r in self.site.rows(slt.SUPPLIER, ["supplier"], [["name", "=", name]])), name)      # its name may have been changed since last night
        tally = self.use(self.waiting(who), user)
        self.count([who], **({} if tally.later else {"saving_for": ""}))
        return tally

    def for_items(self, names: list, user: str) -> slt.Tally:
        """The items ticked in the list. One pressed by itself is a new answer, whatever its state; among several, a figure somebody typed since is left."""
        rows = self.changes(["name", "in", names])
        typed = [r for r in rows if r["state"] == slt.CHANGED and len(rows) > 1]
        tally = self.use([r for r in rows if r not in typed], user, mark=True)
        tally.changed += [r["item_name"] or r["item"] for r in typed]
        self.count({r["supplier"] for r in rows})
        return tally

    def use(self, rows: list, user: str, mark: bool = False, whole: bool = False) -> slt.Tally:
        """Save the proposed lead time on each row's item, ``SAVES`` at a time, while there is time. ``mark``: what is left is written down as *To save*.
        ``whole``: a pass, which stops only when its own time is up."""
        tally, waiting = slt.Tally(), []
        for r in rows:
            if r.get("keep"):
                tally.kept += 1
            else:
                waiting.append(r)
        while waiting and (whole or self.site.left() > REST_S + (MARK_S * len(waiting) if mark else 0)):
            some, waiting = waiting[:SAVES], waiting[SAVES:]
            self.use_some(some, user, tally)
        tally.later = len(waiting)
        if waiting and mark:
            self.site.save(slt.CHANGE, {r["name"]: {"state": slt.TO_SAVE, "saved_by": user, "note": ""} for r in waiting if r["state"] != slt.TO_SAVE})
        return tally

    def use_some(self, rows: list, user: str, tally: slt.Tally) -> None:
        have = {x["name"]: x for x in self.site.named(ITEM, ["name", "lead_time_days", "variant_of"], [r["item"] for r in rows])}
        put, write = {}, {}
        done = {"state": slt.SAVED, "saved_by": user, "saved_on": self.now.strftime(STAMP), "note": ""}
        for r in rows:
            typed = int((have.get(r["item"]) or {}).get("lead_time_days") or 0)
            if typed == r["proposed"]:
                tally.stood += 1
                if r["state"] != slt.SAVED:
                    write[r["name"]] = done
            elif r["item"] in have and typed == r["on_record"]:
                put[r["item"]] = r
            else:                                # somebody typed another figure since: theirs stands
                tally.changed.append(r["item_name"] or r["item"])
                write[r["name"]] = {"state": slt.CHANGED, "on_record": typed, "note": slt.TYPED}
        lost = self.site.save(ITEM, {i: {"lead_time_days": r["proposed"]} for i, r in put.items()}, SAVES) if put else {}
        for i, r in put.items():
            if i in lost:
                tally.refused.append(r["item_name"] or i)
                write[r["name"]] = {"state": slt.NOT_SAVED, "note": lost[i][1] or "iVendNext did not say why. Try again, or type it on the item.", "saved_by": ""}
                continue
            tally.saved += 1
            write[r["name"]] = done
            if have[i].get("variant_of") and self.copied():
                tally.styles.append(have[i]["variant_of"])
        if write:
            self.site.save(slt.CHANGE, write)

    def copied(self) -> bool:
        """Whether saving a style puts its own lead time back on its sizes, on this site."""
        if self._copied is None:
            s = self.site.single("Item Variant Settings")
            self._copied = not s.get("do_not_update_variants") and any(f.get("field_name") == "lead_time_days" for f in s.get("fields") or [])
        return self._copied

    def count(self, suppliers, **also) -> None:
        """*Items to correct* on these suppliers, as it stands now."""
        names = {s for s in suppliers if s}
        still = {n: 0 for n in names}
        for r in self.site.named(slt.CHANGE, ["supplier"], names, [["state", "in", list(slt.OPEN)], ["keep", "=", 0]], "supplier"):
            still[r["supplier"]] += 1
        there = self.site.named(slt.SUPPLIER, ["name", "supplier"], names, field="supplier")
        self.site.save(slt.SUPPLIER, {r["name"]: {"to_correct": still[r["supplier"]], **also} for r in there})

    # ── a pass ───────────────────────────────────────────────────────────────────────────────────────────────────────

    def work(self) -> dict:
        did = self.finish()
        if self.due():
            did.update(self.work_out())
        return did

    def finish(self) -> dict:
        """What presses left to save, and the figures ticked, or no longer ticked, to keep."""
        did, touched = {"saved": 0}, set()
        for s in self.site.rows(slt.SUPPLIER, ["name", "supplier", "saving_for"], [["saving_for", "is", "set"]]):
            tally = self.use(self.waiting(s["supplier"]), s["saving_for"], whole=True)
            self.count([s["supplier"]], saving_for="")
            did["saved"] += tally.saved
        by_user: dict = {}
        for r in self.changes(["state", "=", slt.TO_SAVE]):
            by_user.setdefault(r["saved_by"] or "", []).append(r)
        for user, rows in by_user.items():
            did["saved"] += self.use(rows, user, whole=True).saved
            touched |= {r["supplier"] for r in rows}
        for now_, keep, to in (list(slt.OPEN), 1, slt.KEPT), ([slt.KEPT], 0, slt.DECIDE):
            rows = self.changes(["state", "in", now_], ["keep", "=", keep])
            self.site.save(slt.CHANGE, {r["name"]: {"state": to, "note": "", "modified": r["modified"]} for r in rows})
            touched |= {r["supplier"] for r in rows}
        if touched:
            self.count(touched)
        return did

    def due(self) -> bool:
        """Never worked out, not since last night, or something was saved since. The time is on the suppliers' own records, the oldest one's."""
        oldest = self.site.rows(slt.SUPPLIER, ["worked_out_on"], [], "worked_out_on asc", 1)
        if not oldest or not oldest[0].get("worked_out_on"):
            return True
        at = str(oldest[0]["worked_out_on"])[:19]
        if at[:10] < self.now.date().isoformat() and self.now.hour >= NIGHT:
            return True
        return bool(self.site.rows(slt.CHANGE, ["name"], [["state", "=", slt.SAVED], ["saved_on", ">", at]], limit=1))

    def usual(self) -> int:
        """The lead time the site's levels use for an item with none typed. A site on 26.12.0 has no such setting, and one on 27.1.0 shows it to the app only once an
        administrator has given the app's role *Read* on it: both then count as the product's own usual. A site without it writes a line in its Error Log for each read of
        the record, so a list of a field nobody has asks first: 417 where the record type is there; where it is missing 403, and 404 to an administrator. A site logs none of them."""
        try:
            self.site.rows(AGENTS, ["is_it_here"], [])
        except SiteError as e:
            if e.code in (403, 404):
                return slt.USUAL
        try:
            return int(self.site.single(AGENTS).get("usual_lead_time") or 0) or slt.USUAL
        except SiteError as e:
            if e.code not in (403, 404, 417, 500):
                raise
            return slt.USUAL

    def receipts(self, first: datetime.date):
        """The lines of the goods that came against an order since ``first``, a page at a time. A return is no delivery."""
        start, today = first, self.now.date()
        while start <= today:
            end, at = min(start + datetime.timedelta(days=WEEK - 1), today), 0
            while True:
                got = self.site.rows(RECEIPT, RECEIPT_LINES, [["docstatus", "=", 1], ["is_return", "=", 0],
                                                              ["posting_date", "between", [start.isoformat(), end.isoformat()]], ["Purchase Receipt Item", "purchase_order", "is", "set"]],
                                     "name asc, items.idx asc", PAGE, at)
                yield got
                at += PAGE
                if len(got) < PAGE:
                    break
            start = end + datetime.timedelta(days=1)

    def work_out(self) -> dict:
        now, today = self.now.strftime(STAMP), self.now.date()
        first = today - datetime.timedelta(days=slt.DAYS)
        live = [["docstatus", "=", 1], ["is_internal_supplier", "=", 0]]      # goods from another company of the chain are no supplier's
        owing = [o for o in self.site.rows(ORDER, OWING_LINES, [*live, ["per_received", "<", 100], ["Purchase Order Item", "schedule_date", ">=", first.isoformat()]])     # each line's own day: an order's is its first line's
                 if o.get("line") and not o.get("direct") and came_in(o) < float(o.get("qty") or 0) - 1e-6
                 and (o["status"] == "Closed" or day(o["asked"]) < today)]
        every = self.changes()
        rows = {r["item"]: r for r in every}
        items: dict = {}

        def know(codes) -> None:
            for x in self.site.named(ITEM, ["name", "item_name", "lead_time_days", "variant_of", "disabled", "is_stock_item"], {c for c in codes if c not in items}):
                items[x["name"]] = {**x, "stocked": x.get("is_stock_item") and not x.get("disabled")}
        know({o["item_code"] for o in owing} | set(rows))

        names, theirs, own, listed, seen, lines = {}, {}, {}, {}, set(), {}
        for page in self.receipts(first):         # what a page needs is read with it, and little of it is kept: a large chain has 100,000 lines
            new = sorted({r["po"] for r in page} - seen)
            seen |= set(new)
            for i in range(0, len(new), NAMES):
                for o in self.site.named(ORDER, ORDER_LINES, new[i:i + NAMES], live):
                    names[o["supplier"]] = o.get("supplier_name") or o["supplier"]
                    lines[o["line"]] = sys.intern(o["supplier"]), sys.intern(o["name"]), day(o["transaction_date"]), day(o["asked"])
            know({r["item_code"] for r in page})
            for r in page:
                o, x = lines.get(r["line"]), items.get(r["item_code"])
                if not o or not x or not x["stocked"]:
                    continue                      # an order canceled since, a service or a charge, or an item no longer sold
                (who, po, ordered, asked), came, store = o, day(r["posting_date"]), r.get("store") or ""
                c = slt.Came(who, po, (came - ordered).days, came <= asked)
                theirs.setdefault(who, []).append(c)
                own.setdefault(x["name"], []).append(c)
                if c.days > 0:
                    d = listed.setdefault(who, {}).setdefault((po, came, store), {"purchase_order": po, "store": store, "ordered_on": ordered.isoformat(), "asked_by": asked.isoformat(),
                                                                                  "received_on": came.isoformat(), "days": c.days, "late": 0, "short": 0})
                    if not c.on_time:
                        d.update(late=1, asked_by=min(d["asked_by"], asked.isoformat()))
        usual, typed = self.usual(), {i: int(x.get("lead_time_days") or 0) for i, x in items.items()}
        record = {i: n or usual for i, n in typed.items()}
        overdue = {o["item_code"] for o in owing if o["status"] != "Closed"}      # still waited for: the days of those that came say nothing of it
        short: dict = {}
        for o in owing:
            if (items.get(o["item_code"]) or {}).get("stocked"):
                names[o["supplier"]] = o.get("supplier_name") or o["supplier"]
                short.setdefault(o["supplier"], {}).setdefault(o["name"], o)

        brought = {who: {o["item_code"] for o in orders.values()} for who, orders in short.items()}
        for i, cs in own.items():
            for c in cs:
                brought.setdefault(c.supplier, set()).add(i)
        kept: dict = {}

        def all_goods(who, rec):
            if (who, rec) not in kept:
                kept[who, rec] = slt.orders(theirs[who], rec)
            return kept[who, rec]

        names = {who: name for who, name in names.items() if who in theirs or who in short}
        did = {"suppliers": len(names), "to_correct": 0, "written": 0}
        want, back = {}, {}                       # ``back``: {supplier: its shorter lead times that an overdue order holds back}
        for i in set(own) | set(rows):
            p = slt.proposal(record[i], own[i], all_goods, names) if i in own else None
            if p and not typed[i] and p.days < usual:
                p = None                          # none typed: the usual one serves, and is long enough
            if p and i in overdue and p.days < record[i]:
                back[p.supplier] = back.get(p.supplier, 0) + 1
                p = None                          # its supplier may be in trouble: no shorter one until the order has come whole or is closed
            if p and not typed[i]:
                p = p._replace(why=f"{p.why} No lead time is typed on the item: {slt.many(usual, 'day')} {'is' if usual == 1 else 'are'} used.")
            row, style = rows.get(i), None
            if row and row["state"] == slt.SAVED and typed.get(i) != row["proposed"] and i in items and items[i].get("variant_of") and self.copied():
                over = self.site.named(ITEM, ["name", "lead_time_days"], [items[i]["variant_of"]])
                style = int(over[0].get("lead_time_days") or 0) if over else None
            want[i] = slt.settle(row, typed.get(i), p, today.isoformat(), style)

        for r in every:                           # two items made one: one record is enough
            if rows[r["item"]] is not r:
                self.site.delete(slt.CHANGE, r["name"])
        still: dict = {}
        put = {}
        for i, new in want.items():
            row = rows.get(i)
            if new is None:
                if row:
                    self.site.delete(slt.CHANGE, row["name"])
                    did["written"] += 1
                continue
            if row is None:
                self.site.insert(slt.CHANGE, {"item": i, "item_name": items[i].get("item_name") or i, **new})
                did["written"] += 1
            elif new:
                put[row["name"]] = {**new, "modified": row["modified"]}
            after = {**(row or {}), **new}
            if after["state"] in slt.OPEN and not after.get("keep"):
                still[after["supplier"]] = still.get(after["supplier"], 0) + 1
        self.site.save(slt.CHANGE, put)           # one a person has just saved is refused, and seen by the next work-out
        did["written"] += len(put)
        did["to_correct"] = sum(still.values())

        bodies = {}
        for who, name in names.items():
            rec = slt.most(record[i] for i in brought[who])
            s = slt.summary(theirs.get(who, []), rec, back.get(who, 0))
            here = listed.get(who, {})
            for po, o in short.get(who, {}).items():
                mine = [d for (p_, _, _), d in here.items() if p_ == po]
                for d in mine:
                    d["short"] = 1
                if not mine:                      # nothing of it has come
                    here[po, None, None] = {"purchase_order": po, "store": o.get("store") or "", "ordered_on": str(o["transaction_date"])[:10], "asked_by": str(o["asked"])[:10],
                                            "received_on": None, "days": None, "late": 0, "short": 1}
            latest = sorted(here.values(), key=lambda d: (d["short"], d["received_on"] or d["asked_by"], d["purchase_order"]), reverse=True)[:slt.SHOWN]
            rows_ = [{**{k: v for k, v in d.items() if k not in ("late", "short")}, "how": slt.how(d["received_on"], d["late"], d["short"])} for d in latest]
            bodies[who] = {"supplier": who, "supplier_name": name, "on_record": rec, "takes": s.takes, "took": s.took, "state": s.state, "late": len({d["purchase_order"] for d in here.values() if d["late"]}),
                           "short": len(short.get(who, {})), "to_correct": still.get(who, 0), "deliveries": rows_, "worked_out_on": now}
        there = {r["name"] for r in self.site.rows(slt.SUPPLIER, ["name"], [])}
        for name in sorted(there - set(bodies)):
            self.site.delete(slt.SUPPLIER, name)
        for who in sorted(set(bodies) - there):   # new ones before the rest: the oldest work-out says whether all are done
            self.site.insert(slt.SUPPLIER, bodies[who])
        lost = self.site.save(slt.SUPPLIER, {w: b for w, b in bodies.items() if w in there})
        if lost:
            did["suppliers_not_saved"] = len(lost)
        return did


class Service:
    def __init__(self, conf: dict, store=None, sites=Site, now=time.time):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("SLT_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but SLT_PREFIX is not (IVENDNEXT SLT for the App library's app)")
        slt.use_prefix(prefix or "PP SLT")
        self.sites, self.now = sites, now
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            self.one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_USE_SECRET"])
            self.site = (urllib.parse.urlsplit(self.one["IVN_SHOP_URL"]).netloc or "").lower()

    def door(self, record: dict | None):
        """The retailer's door: None until its site handed over the app's user's key."""
        if not self.app:
            return self.sites(self.one["IVN_SHOP_URL"], self.one["IVN_SHOP_KEY"])
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return self.sites(record["url"], record["secrets"][users[0]]) if record and users else None

    def local(self, door) -> datetime.datetime:
        """The site's own clock, as the site writes its times."""
        try:
            zone = zoneinfo.ZoneInfo(door.single("System Settings").get("time_zone") or SITE_DEFAULT_ZONE)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            zone = zoneinfo.ZoneInfo(SITE_DEFAULT_ZONE)
        return datetime.datetime.fromtimestamp(self.now(), zone).replace(tzinfo=None)

    # ── the Desk button ──────────────────────────────────────────────────────────────────────────────────────────────

    def signed(self, headers, raw: bytes) -> tuple[bool, dict | None]:
        """(whether the call is the retailer's, its record in the store)."""
        if self.app:
            site = shops.site_of(headers.get(shops.SITE_HEADER))
            record = self.store.get(site) if site else None
            secrets = shops.secrets_for(record, f"{self.app}:sub:{SUB}")
        else:
            record, secrets = None, [self.one["IVN_USE_SECRET"].encode()]
        ts, sig = headers.get("X-iVendNext-Timestamp") or "", (headers.get("X-iVendNext-Signature") or "").encode()
        if not (ts.isascii() and ts.isdigit()) or abs(self.now() - int(ts)) > SKEW_S:
            return False, None
        return any(hmac.compare_digest(base64.b64encode(hmac.new(s, ts.encode() + b"." + raw, hashlib.sha256).digest()), sig) for s in secrets), record

    def press(self, headers, raw: bytes) -> tuple[int, dict]:
        began = time.monotonic()
        try:
            ours, record = self.signed(headers, raw)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        if not ours:
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        door = self.door(record)
        if door is not None:
            door.until = began + PRESS_S
        try:
            if testcall.is_test(headers):
                return testcall.answer(SUB, lambda: self.test(door), (NoKey, Refused))
            try:
                doctype, names, user = pressed(json.loads(raw))
            except ValueError as e:         # json's own errors are ValueErrors too
                return 400, {"error": str(e)}
            if door is None:
                return 200, warning(NOT_SET_UP)
            try:
                look = Look(door, self.local(door))
                tally = look.for_supplier(names[0], user) if doctype == slt.SUPPLIER else look.for_items(names, user)
            except SiteError as e:
                log(press_failed=1, error=str(e))
                return 200, warning(REFUSED) if e.code in (401, 403) else {**warning(SLOW, "Not finished"), "refresh": True}
            return 200, {"message": tally.message(), "refresh": True}
        finally:
            if door is not None:
                door.close()

    @staticmethod
    def test(door) -> None:
        """What a press reads, for an item and a supplier nobody has."""
        if door is None:
            raise NoKey
        try:
            door.single("System Settings")
            for doctype in (slt.SUPPLIER, slt.CHANGE, ITEM):
                door.rows(doctype, ["name"], [["name", "=", "no such record"]], limit=1)
        except SiteError as e:
            raise (Refused if e.code in (401, 403) else SiteError)(str(e)) from None

    # ── the schedule ─────────────────────────────────────────────────────────────────────────────────────────────────

    def run(self, seconds: float = 900) -> dict:
        """One pass over every connected retailer, side by side. Each is claimed, so two copies never work one at once."""
        out, until = {}, time.monotonic() + seconds - STOP_S
        claimed = function.Claimed(self.store, seconds, kind=PASS) if self.app else None

        def turn(site):
            door = None
            try:
                door = self.door(claimed.get(site) if claimed else None)
                if door is None:
                    out[site] = {"state": "not_set_up"}
                    return
                door.until = until
                out[site] = Look(door, self.local(door)).work()
            except SiteError as e:
                out[site] = {"error": str(e)}
            except Exception as e:      # noqa: BLE001 — one retailer's trouble never stops another's pass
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
        if method == "POST" and path == ROUTE:
            return self.press(headers, raw)
        return 404, {"error": "not found"}


class Refused(Exception):
    """The site takes no key of the app's, or refuses it a read it needs."""


def warning(body: str, title: str = "No lead time saved") -> dict:
    return {"message": {"title": title, "body": body, "level": "warning"}}


def pressed(body) -> tuple[str, list, str]:
    """(the record type, the names pressed on, who pressed), or ``ValueError``."""
    ctx = body.get("context") if isinstance(body, dict) and body.get("point") == "desk_action/1" else None
    records = ctx.get("records") if isinstance(ctx, dict) and ctx.get("v") == 1 else None
    if not isinstance(records, list) or not records or not all(isinstance(r, dict) and isinstance(r.get("name"), str) and r["name"] for r in records):
        raise ValueError("not the records of a desk_action/1 call")
    kinds = {r.get("doctype") for r in records}
    if kinds not in ({slt.SUPPLIER}, {slt.CHANGE}) or kinds == {slt.SUPPLIER} and len(records) > 1:
        raise ValueError(f"not one {slt.SUPPLIER}, nor a list of {slt.CHANGE}")
    return kinds.pop(), [r["name"] for r in records], str(ctx.get("user") or "")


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
    print(json.dumps({"listening": srv.server_address[1], "prefix": slt.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
