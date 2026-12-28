#!/usr/bin/env python3
"""S98 — *Auto-receive transfers*: a shipment sent to a store against its stock request, which nobody there has received or begun
to receive, is received once the hours that store has set have passed, and the people named for the store are told (standard
library only).

    a schedule ``pass`` (every 15 minutes), for each connected retailer:
        first what earlier passes left: a receipt whose post gave no clear answer is looked for; a wrong receipt the site would not
        cancel is canceled again; the last day's receipts are looked at for a second one; receipts somebody canceled are written down
        then the shipments whose time is up, oldest first, at most 50: ``Pass.take`` for each
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

THE RULE: what the store receives is exactly what was sent, once. What keeps it, here:

  * THE RECEIPT IS THE SITE'S OWN: the entry Desk's **End Transit** builds, asked for with ``transfer_to_receipt``. No line of it is
    changed. It is posted only when every line equals the sent one, batches and serial numbers included (``atr.differs``,
    ``atr.unclear``).
  * THE RECORD COMES FIRST. It is named after the shipment and made before anything is posted, so the site itself refuses a second
    pass the same shipment. One try a shipment, for ever.
  * A POST WITH NO CLEAR ANSWER IS NEVER SENT AGAIN. The next pass looks for the receipt and goes on from what it finds.
  * WHAT WAS BOOKED IS READ BACK and compared with what was sent. A receipt that differs, or that is not the shipment's only one, is
    canceled: the app's own, never a person's.
  * A CANCEL THE SITE REFUSES IS SAID, on the record and to its people, and tried again at every pass.

There is nothing to press. It keeps nothing between passes. The receipt the site offers and the one it answers carry the items'
rates: neither is read or kept. The log holds counts and the kind of an error, never a name.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL        https://erp.your-retailer.com
    IVN_SHOP_KEY        <api key>:<api secret> of the app's own user
MANY RETAILERS (the app template's handshake; guide chapter 1a):
    IVN_LIBRARY_APP     the App library's id (ivendnext_atr), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE
ATR_PREFIX names the record types (``PP ATR``, the default; the App library's copy: ``IVENDNEXT ATR``).

Run:
    python3 service/app.py service/.env.local            # the web server (health and the handshake)
    python3 service/app.py --pass service/.env.local     # one pass, for a schedule of your own
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json; ``lambda_handler`` below).

The door (``Site``) and ``Service.run`` are S96's (``samples/s96_bill_payments/service/app.py``): a defect here is a defect there.
Report it on the kit's issues (``feedback/README.md``).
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
import zoneinfo
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import atr  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402

THE_RECEIPT = "transfer_to_receipt"  # the site's name for the entry that Desk's End Transit builds, from release 27.1.0
READ_S, POST_S = 60.0, 150.0         # one read, and one booking or cancel: a site lets a call go after two minutes
ADDRESS = 3000                       # a site refuses an address over 4,094 bytes: a longer question goes in the call's body
AT_ONCE = 16                         # retailers a pass serves side by side: one whose site is down or slow holds up no other's turn
STOP_S = 15                          # a pass stops asking a site this long before its own time is up
MOST = 50                            # shipments one pass takes at one retailer; the rest wait for the next one
PAGE = 200                           # shipments read at a time while looking for them
NEEDS_S = 200                        # a shipment is begun only with this much time left, so none is left half done
STILL_S = 300                        # a post that gave no answer may still be booking: looked for this long after
LOOK_AGAIN = datetime.timedelta(days=1)        # how long a receipt is looked at for a second one
CANCELED_SINCE = datetime.timedelta(days=7)    # how far back canceled receipts are read
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the clock a site keeps when its setup never set one
PASS = "pass"

ENTRY, REQUEST, BUNDLE, COUNT = "Stock Entry", "Material Request", "Serial and Batch Bundle", "Stock Reconciliation"
SHIPMENT = ["name", "modified", "posting_date", "company"]
LINES = ["name", "items.name as line", "items.item_code as item_code", "items.item_name as item_name", "items.qty as qty", "items.uom as uom",
         "items.transfer_qty as transfer_qty", "items.s_warehouse as s_warehouse", "items.t_warehouse as t_warehouse",
         "items.batch_no as batch_no", "items.serial_no as serial_no", "items.serial_and_batch_bundle as serial_and_batch_bundle",
         "items.material_request_item as material_request_item", "items.ste_detail as ste_detail"]
RECEIPT = ["name", "docstatus", "owner", "creation", "outgoing_stock_entry", "total_additional_costs"]
RECORD = ["name", "owner", "shipment", "store", "receipt", "why", "finished_as"]


class SiteError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = "", words: str = ""):
        super().__init__(msg)
        self.code, self.kind, self.words = code, kind, words        # the HTTP status, the error's type, what a person would have read

    @property
    def said_no(self) -> bool:
        """The site answered and refused, so nothing was saved. Anything else leaves the outcome unknown."""
        return self.code is not None and 400 <= self.code < 500


class NoSuchCall(Exception):
    """The site is on an earlier release, which has no such call: the pass receives nothing there."""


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

    def _open(self, method: str, path: str, what: str, body=None, timeout: float = READ_S) -> dict:
        """One call. The connection is kept for the next one. An answer that sends the key elsewhere is an error, and no call is
        made twice: one that broke off may have booked."""
        wait = min(timeout, self.left())
        if wait < 0.2:
            raise SiteError(f"{method} {what} -> out of time")
        try:
            if self._line is None:
                self._line = self.kind(self.host, timeout=wait)
                self._line.connect()
            self._line.sock.settimeout(wait)
            self._line.request(method, path, json.dumps(body).encode() if body is not None else None,
                               {"Authorization": self._auth, "Accept": "application/json", "Content-Type": "application/json", "User-Agent": "auto-receive-transfers"})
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

    def _data(self, method: str, path: str, kind, body=None, timeout: float = READ_S, asked: str = ""):
        what = path.split("/")[0]
        out = self._open(method, "/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1)) + asked, what, body, timeout)
        if not isinstance(out.get("data"), kind):
            raise SiteError(f"{method} {what} -> an answer with no data")
        return out["data"]

    def rows(self, doctype: str, fields: list, filters: list, order_by: str = "name asc", limit: int = 0, start: int = 0) -> list:
        """Every row unless ``limit`` says how many (a list read gives 20 when it is asked for neither)."""
        asked = {"fields": json.dumps(fields), "filters": json.dumps(filters), "order_by": order_by, "limit_page_length": limit, "limit_start": start}
        address = urllib.parse.urlencode(asked)
        return self._data("GET", doctype, list, asked=f"?{address}") if len(address) < ADDRESS else self._data("GET", doctype, list, asked)

    def time_zone(self) -> str:
        return self._data("GET", "System Settings/System Settings", dict).get("time_zone") or SITE_DEFAULT_ZONE

    def insert(self, doctype: str, body: dict, timeout: float = READ_S) -> dict:
        return self._data("POST", doctype, dict, body, timeout)

    def update(self, doctype: str, name: str, body: dict, timeout: float = READ_S) -> dict:
        return self._data("PUT", f"{doctype}/{name}", dict, body, timeout)

    def offered(self, shipment: str) -> dict:
        """The receipt Desk's **End Transit** builds for this shipment, not saved. By POST: a site keeps nothing a GET makes, and with
        *Use Serial / Batch fields* off the answer names a bundle it has just made for each batch or serial line."""
        out = self._open("POST", f"/api/method/ivendnext_mpos.api.v1.{THE_RECEIPT}", THE_RECEIPT, {"source_name": shipment}, POST_S).get("message")
        if not isinstance(out, dict) or not isinstance(out.get("items"), list):
            raise SiteError(f"POST {THE_RECEIPT} -> an answer with no data")
        return out


def log(**said_) -> None:
    print(json.dumps(said_) + "\n", end="", flush=True)     # one write: a pass's threads share the log


class Pass:
    """One look at one retailer."""

    def __init__(self, site: Site, now: datetime.datetime):
        self.site, self.now = site, now
        self.did = {"received": 0, "left_to_people": 0, "undone": 0, "stuck": 0, "later": 0}

    # ── what the site holds ──

    def lines(self, names: list) -> dict:
        """{entry: its lines}, in the order they were sent."""
        out: dict = {}
        for r in self.site.rows(ENTRY, LINES, [["name", "in", names]], "name asc, items.idx asc") if names else []:
            if r.get("line"):
                out.setdefault(r["name"], []).append(r)
        return out

    def receipts(self, names: list) -> dict:
        """{shipment: every receipt made against it}, drafts and canceled ones too."""
        out: dict = {}
        for r in self.site.rows(ENTRY, RECEIPT, [["outgoing_stock_entry", "in", names]]) if names else []:
            out.setdefault(r["outgoing_stock_entry"], []).append(r)
        return out

    def bundles(self, *lines: list) -> dict:
        names = sorted({ln["serial_and_batch_bundle"] for some in lines for ln in some if ln.get("serial_and_batch_bundle")})
        return atr.bundles_of(self.site.rows(BUNDLE, ["name", "entries.serial_no as serial_no", "entries.batch_no as batch_no", "entries.qty as qty"],
                                             [["name", "in", names]])) if names else {}

    def records(self, *filters) -> list:
        return self.site.rows(atr.RECORD, RECORD, list(filters))

    # ── the record's steps ──

    def move(self, rec: dict, to: str, **put) -> None:
        """One of the app's own steps. Where the retailer's own step stands in the way, the site refuses it: what happened is written
        down all the same, and the record stays where they put it."""
        ended = {"finished_as": to} if to in (atr.NOT_RECEIVED, atr.UNDONE) else {}
        try:
            self.site.update(atr.RECORD, rec["name"], {"workflow_state": atr.state(to), **ended, **put})
        except SiteError as e:
            if not e.said_no:
                raise
            log(step_refused=to, kind=e.kind)
            self.site.update(atr.RECORD, rec["name"], {**ended, **put})

    def leave(self, rec: dict, why: str) -> None:
        self.move(rec, atr.NOT_RECEIVED, why=why)
        self.did["left_to_people"] += 1

    # ── a shipment whose time is up ──

    def due(self) -> list:
        """At most ``MOST`` shipments, the one sent longest ago first: [(shipment, its store, the store's settings, its lines)]."""
        stores = atr.stores_of(self.site.rows("Warehouse", ["name", "company", f"{atr.HOURS} as hours", f"{atr.START} as start", f"{atr.TELL}.user as person"],
                                              [[atr.HOURS, ">", 0], [atr.START, "is", "set"], ["is_group", "=", 0], ["disabled", "=", 0]]))
        if not stores:
            return []
        first = min(s["start"] for s in stores.values())
        latest = self.now - datetime.timedelta(hours=min(s["hours"] for s in stores.values()))
        found, start = [], 0
        while len(found) < MOST:
            page = self.site.rows(ENTRY, SHIPMENT, [["docstatus", "=", 1], ["purpose", "=", "Material Transfer"], ["add_to_transit", "=", 1], ["per_transferred", "<", 1],
                                                    ["modified", "<=", latest.strftime(atr.STAMP)], ["modified", ">=", first], ["posting_date", ">=", first]],
                                  "modified asc, name asc", PAGE, start)
            found += self.ours(page, stores)
            start += PAGE
            if len(page) < PAGE:
                break
        self.did["later"] += max(0, len(found) - MOST)
        return found[:MOST]

    def ours(self, page: list, stores: dict) -> list:
        """Of these shipments, the ones that are this app's to take: no record yet, for one store that is switched on, due, and with no receipt of
        anybody's, saved, submitted or canceled. A shipment somebody began stays on the road for as long as it likes and takes nobody's turn."""
        had = {r["name"] for r in self.site.rows(atr.RECORD, ["name"], [["name", "in", [s["name"] for s in page]]])} if page else set()
        page = [s for s in page if s["name"] not in had]
        lines = self.lines([s["name"] for s in page])
        asked = sorted({ln["material_request_item"] for some in lines.values() for ln in some if ln.get("material_request_item")})
        by = {r["line"]: r.get("store") for r in self.site.rows(REQUEST, ["name", "items.name as line", "items.warehouse as store"],
                                                               [["Material Request Item", "name", "in", asked]])} if asked else {}
        out = []
        for s in page:
            sent = lines.get(s["name"]) or []
            store = atr.store_for(sent, by)
            if store in stores and atr.due(s, stores[store], self.now):
                out.append((s, store, stores[store], sent))
        begun = self.receipts([s["name"] for s, *_ in out])
        return [x for x in out if x[0]["name"] not in begun]

    def counted(self, store: str, shipment: dict, sent: list) -> list:
        """The items of this shipment the store has counted since it was sent."""
        since = str(shipment["modified"])
        line = "Stock Reconciliation Item"
        got = self.site.rows(COUNT, ["name", "items.item_code as item_code"], [
            ["docstatus", "=", 1], ["modified", ">=", since], ["posting_date", ">=", since[:10]], [line, "warehouse", "=", store],
            [line, "item_code", "in", sorted({s["item_code"] for s in sent})]])
        return [r["item_code"] for r in got if r.get("item_code")]

    def take(self, shipment: dict, store: str, of: dict, sent: list) -> None:
        """Receive one shipment, or leave it to the store's people with why."""
        name = shipment["name"]
        if self.receipts([name]):                           # somebody began while this pass was at another one
            return
        why, draft, bundles = "", None, {}
        counted = self.counted(store, shipment, sent)
        if counted:
            why, bundles = atr.COUNTED.format(store=store, items=atr.named(counted)), self.bundles(sent)
        else:
            try:
                draft = self.site.offered(name)
            except SiteError as e:
                if not e.said_no:
                    raise                                   # nothing was begun: the next pass asks again
                if THE_RECEIPT in e.words:
                    raise NoSuchCall from None
                why = atr.REFUSED.format(words=e.words or atr.NO_WORDS)
            bundles = self.bundles(sent, draft["items"] if draft else [])
        if draft:
            wrong = atr.differs(sent, draft["items"], store)
            if wrong and self.receipts([name]):
                return                                      # received by hand meanwhile: a person's
            tracked = [] if wrong else atr.unclear(sent, draft["items"], bundles)
            why = atr.INEXACT.format(items=atr.named(wrong)) if wrong else atr.PICKED.format(items=atr.named(tracked)) if tracked else ""
        try:
            rec = self.site.insert(atr.RECORD, {
                "shipment": name, "store": store, "sender": ", ".join(sorted({s["s_warehouse"] for s in sent if s.get("s_warehouse")}))[:140], "company": shipment.get("company"),
                "sent_on": str(shipment["modified"])[:19], "hours": of["hours"], "told": [{"user": p} for p in of["people"]], "goods": atr.goods(sent, bundles), "why": why})
        except SiteError as e:
            if e.code == 409:                               # another pass has it
                return
            raise
        rec = {**rec, "shipment": name, "store": store}
        if why:
            self.leave(rec, why)
            return
        try:
            made = self.site.insert(ENTRY, atr.to_post(draft, store, of["hours"]), POST_S)
        except SiteError as e:
            if e.said_no:
                other = next((r["name"] for r in self.receipts([name]).get(name) or [] if r["docstatus"] == 1), "")
                self.leave(rec, atr.FIRST_BY_HAND.format(receipt=other) if other else atr.REFUSED.format(words=e.words or atr.NO_WORDS))
                return
            log(no_answer=PASS, error=str(e))               # it may have booked: the next pass looks for it
            return
        self.settle(rec, str(made.get("name") or ""), sent, bundles)

    def settle(self, rec: dict, receipt: str, sent: list | None = None, bundles: dict | None = None) -> None:
        """What the site booked, read back: it stands only when it is the shipment's one receipt and equals the shipment."""
        shipment = rec["shipment"]
        sent = sent or self.lines([shipment]).get(shipment) or []
        every = self.receipts([shipment]).get(shipment) or []
        mine = next((r for r in every if r["name"] == receipt), None)
        if not mine:
            raise SiteError("the receipt cannot be read back")
        got = self.lines([receipt]).get(receipt) or []
        wrong = atr.booked_wrong(sent, mine, got, {**(bundles or {}), **self.bundles(sent, got)}, rec["store"])
        go, stands = atr.mine_to_cancel(every, rec["owner"])
        body = {"receipt": receipt, "received_on": str(mine["creation"])[:19]}
        if not wrong and receipt not in {r["name"] for r in go}:
            self.move(rec, atr.TO_CHECK, **body)
            self.did["received"] += 1
            return
        other = stands["name"] if stands and stands["name"] != receipt else ""
        words = self.cancel(receipt, shipment, rec["owner"])
        if words is None:
            self.move(rec, atr.NOT_RECEIVED, **body, why=atr.BY_HAND.format(receipt=other) if other else atr.DIFFERENT.format(items=atr.named(wrong)))
            self.did["left_to_people"] += 1
            return
        self.move(rec, atr.TO_CHECK, **body, undo_owed=1, why=self.stuck(receipt, other, wrong, words))
        self.did["stuck"] += 1

    @staticmethod
    def stuck(receipt: str, other: str, wrong: list, words: str) -> str:
        if other:
            return atr.STUCK_TWICE.format(receipt=receipt, other=other, words=words)
        return atr.STUCK_DIFFERENT.format(receipt=receipt, items=atr.named(wrong), words=words)

    def cancel(self, receipt: str, shipment: str, me: str) -> str | None:
        """Cancel one of the app's own receipts: None once the site says it is canceled, else the site's words."""
        words = "it did not say why."
        try:
            self.site.update(ENTRY, receipt, {"docstatus": 2}, POST_S)
        except SiteError as e:
            words = e.words or words
        now = next((r for r in self.receipts([shipment]).get(shipment) or [] if r["name"] == receipt and r["owner"] == me), None)
        return None if now and now["docstatus"] == 2 else words

    # ── what earlier passes left ──

    def follow(self) -> None:
        for step in (self.unanswered, self.owed, self.second_look, self.canceled):
            step()

    def each(self, records: list, act) -> None:
        """One record the site refuses never stops the ones after it."""
        for rec in records:
            try:
                act(rec)
            except SiteError as e:
                self.did["errors"] = self.did.get("errors", 0) + 1
                log(record_failed=act.__name__, error=str(e))

    def unanswered(self) -> None:
        """A post that gave no clear answer: is its receipt there?"""
        old = (self.now - datetime.timedelta(seconds=STILL_S)).strftime(atr.STAMP)

        def look(rec):
            mine = [r for r in self.receipts([rec["shipment"]]).get(rec["shipment"]) or [] if r["owner"] == rec["owner"]]
            live = [r for r in mine if r["docstatus"] == 1]
            if live:
                self.settle(rec, min(live, key=lambda r: (str(r["creation"]), r["name"]))["name"])
            else:
                self.leave(rec, atr.CANCELED.format(receipt=mine[0]["name"]) if mine else rec.get("why") or atr.SILENT)
        self.each(self.records(["receipt", "is", "not set"], ["finished_as", "is", "not set"], ["creation", "<=", old]), look)

    def owed(self) -> None:
        """A wrong receipt the site would not cancel: again."""
        def again(rec):
            if self.cancel(rec["receipt"], rec["shipment"], rec["owner"]) is None:
                self.undone(rec, self.receipts([rec["shipment"]]).get(rec["shipment"]) or [])
        self.each(self.records(["undo_owed", "=", 1]), again)

    def second_look(self) -> None:
        """The last day's receipts: did somebody receive one of those shipments by hand in the same moment?"""
        recent = {r["shipment"]: r for r in self.records(["receipt", "is", "set"], ["undo_owed", "=", 0], ["received_on", ">=", (self.now - LOOK_AGAIN).strftime(atr.STAMP)])}
        every = self.receipts(sorted(recent))

        def look(rec):
            go, stands = atr.mine_to_cancel(every.get(rec["shipment"]) or [], rec["owner"])
            for r in go:
                words = self.cancel(r["name"], rec["shipment"], rec["owner"])
                if r["name"] != rec["receipt"]:
                    continue
                if words is None:
                    self.undone(rec, self.receipts([rec["shipment"]]).get(rec["shipment"]) or [])
                else:
                    self.site.update(atr.RECORD, rec["name"], {"undo_owed": 1, "why": self.stuck(rec["receipt"], stands["name"], [], words)})
                    self.did["stuck"] += 1
        self.each([recent[s] for s in sorted(recent)], look)

    def canceled(self) -> None:
        """Receipts of the app's that somebody canceled in Desk."""
        one = self.site.rows(atr.RECORD, ["owner"], [], limit=1)
        gone = {r["outgoing_stock_entry"]: r["name"] for r in self.site.rows(ENTRY, ["name", "outgoing_stock_entry"], [
            ["owner", "=", one[0]["owner"]], ["docstatus", "=", 2], ["outgoing_stock_entry", "is", "set"], ["modified", ">=", (self.now - CANCELED_SINCE).strftime(atr.STAMP)]])} if one else {}
        if not gone:
            return
        open_ = [r for r in self.records(["name", "in", sorted(gone)], ["receipt", "is", "set"]) if r["finished_as"] not in (atr.NOT_RECEIVED, atr.UNDONE) and r["receipt"] == gone[r["shipment"]]]
        self.each(open_, lambda rec: self.undone(rec, self.receipts([rec["shipment"]]).get(rec["shipment"]) or []))

    def undone(self, rec: dict, every: list) -> None:
        other = next((r["name"] for r in every if r["docstatus"] == 1), "")
        self.move(rec, atr.UNDONE, undo_owed=0, why=(atr.CANCELED_AND_RECEIVED if other else atr.CANCELED).format(receipt=rec["receipt"], other=other))
        self.did["undone"] += 1

    # ── the whole of it ──

    def work(self) -> dict:
        self.follow()
        shipments = self.due()
        for i, s in enumerate(shipments):
            if self.site.left() < NEEDS_S:
                self.did["later"] += len(shipments) - i
                break
            try:
                self.take(*s)
            except NoSuchCall:
                self.did["state"] = "needs release 27.1.0"
                break
            except SiteError as e:                          # one shipment never stops the ones after it
                self.did["errors"] = self.did.get("errors", 0) + 1
                log(shipment_failed=1, error=str(e))
        return self.did


class Service:
    def __init__(self, conf: dict, store=None, sites=Site, now=time.time):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("ATR_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but ATR_PREFIX is not (IVENDNEXT ATR for the App library's app)")
        atr.use_prefix(prefix or "PP ATR")
        self.sites, self.now = sites, now
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            self.one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY"])
            self.site = (urllib.parse.urlsplit(self.one["IVN_SHOP_URL"]).netloc or "").lower()

    def door(self, site: str, store=None):
        """The retailer's door: None until its site handed over the app's user's key."""
        if not self.app:
            return self.sites(self.one["IVN_SHOP_URL"], self.one["IVN_SHOP_KEY"])
        record = (store or self.store).get(site)
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return self.sites(record["url"], record["secrets"][users[0]]) if record and users else None

    def local(self, door) -> datetime.datetime:
        """The site's own clock, as the site writes its times."""
        try:
            zone = zoneinfo.ZoneInfo(door.time_zone())
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            zone = zoneinfo.ZoneInfo(SITE_DEFAULT_ZONE)
        return datetime.datetime.fromtimestamp(self.now(), zone).replace(tzinfo=None)

    def run(self, seconds: float = 900) -> dict:
        """One pass over every connected retailer, side by side. Each is claimed, so two copies never work one at once."""
        out, until = {}, time.monotonic() + seconds - STOP_S
        claimed = function.Claimed(self.store, seconds, kind=PASS) if self.app else None

        def turn(site):
            door = None
            try:
                door = self.door(site, claimed)
                if door is None:
                    out[site] = {"state": "not_set_up"}
                    return
                door.until = until
                out[site] = Pass(door, self.local(door)).work()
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
    print(json.dumps({"listening": srv.server_address[1], "prefix": atr.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
