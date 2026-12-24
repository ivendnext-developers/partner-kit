#!/usr/bin/env python3
"""S88 — *Returned goods check*: the service that keeps each returns store's sheet and drafts what is sent on (standard library only).

    POST /rgc/refresh   the retailer's signed press of *Refresh list* on one sheet (``desk_action/1``)
    POST /rgc/send      its press of *Send on*          →  200 {"message": …, "refresh": true}
    GET  /health        200 {"ok": 1, "zones": …}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)
    a schedule ``pass`` (every 5 minutes): for each connected retailer, makes the drafts of a sheet sent on over ten minutes ago
    that has none yet, makes a sheet for each returns store with none open, and, once a night after 02:00 on the site's clock,
    brings every open sheet up to date.

A returns store is one a till's POS Profile names for returned goods and no till sells from. The sheet's count is the store's
stock less what waits to leave it, read in one order always: sheets, draft stock entries, stock. A change between two reads then
leaves the list short, never long, until the next refresh.

**The app submits nothing.** *Send on* checks every decided row, takes the sheet to *Sent on* and drafts one stock entry a
destination; a person submits each one. Before each draft it looks for one of that sheet to that store, in any state.

Every read of the retailer's records is a list read with its fields named; only the app's own sheets and three settings pages
are opened whole. No customer, price or cost is asked for. Making a stock entry answers with the whole entry, an item's cost in it:
only its number is used, and nothing is kept.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user), IVN_REFRESH_SECRET and IVN_SEND_SECRET (handed
    back at install as pp_rgc:sub:refresh and pp_rgc:sub:send), PORT (8080)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_rgc), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
RGC_PREFIX (default PP RGC; IVENDNEXT RGC for the library's app)

    python3 service/app.py service/.env.local            # the web server
    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``), the pass and its claims are S83's (``samples/s83_tip_sharing/service/app.py``), the step in two writes S70's
(``samples/s70_supplier_funding/service/app.py``), kit ``main`` ``caa3c32f``: a defect here is a defect there — report it on the
Partner Programme's board.
"""

from __future__ import annotations

import concurrent.futures
import datetime
import http.client
import json
import os
import signal
import sys
import threading
import time
import urllib.parse
import zoneinfo
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import function  # noqa: E402
import oneshop  # noqa: E402
import rgc  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

POINTS = {"/rgc/refresh": "refresh", "/rgc/send": "send"}     # the manifest's extension_subscriptions[].key
BUDGET_S = 8.0                       # the whole press; the retailer waits 10 seconds at most, a cold start first
READ_S = 5.0                         # one read, within the budget
SAVE_S = 4.0                         # each save
SAVE_FROM = 1.5                      # seconds a save needs left: less, and it is left to the pass
PASS_READ_S = 60.0                   # one read in the scheduled pass, where nobody waits
KEEP_S = 30.0                        # seconds of a run kept for its end
NAMES_S = 2.5                        # what a press gives to finding the returns: among a million sales the read by item took 0.8 s for 20
                                     # items and up to 7 s for 500 (24 Dec 2026), so past this the pass names them
READERS = 8                          # reads at once
CHUNK_BYTES = 2000                   # a long "in" list is cut by bytes, so the address stays under 4 KB (S62's)
LACKS_S = 3600                       # how long this copy remembers that a site's release has no such field: a second read saved at each press
LEFT_S = 600                         # a sheet sent on this long ago with no draft yet is the pass's: a press, and the site's slow
                                     # insert after it, are over by then, so no draft is made twice
NIGHT = 2                            # the hour, on the site's clock, from which an open sheet is brought up to date
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (its own default)
STORE_FIELD, TICK_FIELD = "custom_mpos_return_warehouse", "custom_mpos_returns_not_for_sale"     # the tick: from release 27.1.0
CONTAINER_FIELD = "custom_mpos_returnable_container"                                             # from release 27.1.0
EXPIRED_FIELD, EXPIRED_WAS = "custom_expired_batch_outward", "allow_selling_expired_batch"       # Stock Settings; Retail Setting
RETURN_MODES = ["Sale Return", "Item Return"]
STALE = "TimestampMismatchError"     # the record was saved after the service read it
NO_STEP = ("WorkflowPermissionError", "WorkflowTransitionError")    # the retailer's own workflow does not let the app take the step
NO_ANSWER = (None, 429, 502, 503, 504)      # the site did not say no: what it did is not known
BUSY = ("QueryDeadlockError", "QueryTimeoutError", "DocumentLockedError")
NOT_SET_UP = ("Returned goods check is not set up yet: no key from this site has reached it. Ask whoever looks after iVendNext to "
              "check that the app's user has its key and to press Connect again on the app.")
REFUSED = ("Returned goods check may not read the stock or the returns, or write the sheet. Ask whoever looks after iVendNext to check the "
           "app's user and its role.")
CONNECT_AGAIN = " Then press Connect again on the app."    # many retailers: a new key reaches the service only that way
LATE = "Your iVendNext took the press's time, so nothing was changed. Press again in a minute."
MEANWHILE = "Someone saved this sheet meanwhile, so nothing was changed. Reload the page, then press again."
ALREADY = "This sheet was sent on already, so nothing was changed. Reload the page to see it."
AT_A_STEP = "This sheet is at {0}. Have it sent back to Open, under Actions, then press Refresh list. New returns are listed once it is sent on."
OWN_STEP = "Not sent yet: your own workflow has a step before Sent on. Have it taken under Actions, then press Send on again."
OTHER_STEP = ("Not sent. If another step comes before Sent on, have it taken under Actions, then press Send on again. If none does, ask your "
              "administrator to start the Send on step at {0}.")
SEND_BACK = " Have the sheet sent back to Open to change it."
UNKNOWN = ("The site did not answer. Reload the page. If the sheet says Sent on, the stock entries follow. If it does not, press Send on again.")
LOOKS = " The return beside {0} of them is added within 5 minutes: reload the page then, before you check them."
FOLLOWS = "Sent on. The stock entries and your new list follow within 15 minutes."


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = "", words: str = ""):
        super().__init__(msg)
        self.code = code            # the retailer's HTTP status, when it answered one
        self.kind = kind            # the retailer's error type (exc_type)
        self.words = words          # its own sentence, shown to the person on a refused draft and never logged

    @property
    def said_no(self) -> bool:
        """The site refused. After a timeout, or a gateway's error, what it did is not known."""
        return self.code not in NO_ANSWER and self.kind not in BUSY


def _said(raw: bytes) -> tuple[str, str]:
    """(the retailer's error type, its first sentence) from the body of a refusal."""
    try:
        got = json.loads(raw or b"{}")
        kind, said = got.get("exc_type"), json.loads(got.get("_server_messages") or "[]")
        words = json.loads(said[0]).get("message") if said else str(got.get("exception") or "").partition(": ")[2]
    except (ValueError, AttributeError, TypeError, IndexError):
        return "", ""
    return kind if isinstance(kind, str) and kind.isidentifier() else "", words if isinstance(words, str) else ""


class Tenant:
    """The service's only door into iVendNext: the record API, as the integration user. It keeps its connections open while it lives (one press,
    or one pass of a site): a press makes some fifteen reads one after another, and to a site far away a new connection costs two more journeys
    than the read (0.77 s against 0.25, 24 Dec 2026)."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = 3):
        self.base, self.timeout, self._auth, self._idle = base.rstrip("/"), timeout, f"token {key}:{secret}", []
        at = urllib.parse.urlsplit(self.base)
        self._host, self._path = at.netloc, at.path
        self._new = http.client.HTTPSConnection if at.scheme == "https" else http.client.HTTPConnection

    def _open(self, method: str, url: str, what: str, body: bytes | None, ctype: str, timeout: float | None) -> dict:
        """One call. A redirect is an answer like any other refusal: a key never travels to another host."""
        head = {"Authorization": self._auth, "Accept": "application/json", "Content-Type": ctype}
        timeout = timeout or self.timeout
        while True:
            try:
                conn, kept = self._idle.pop(), True         # list.pop and append are safe between the threads of ``together``
                conn.sock.settimeout(timeout)
            except (IndexError, AttributeError):
                conn, kept = self._new(self._host, timeout=timeout), False
            try:
                conn.request(method, url[len(self.base) - len(self._path):], body=body, headers=head)
                r = conn.getresponse()
                raw, code = r.read(), r.status
            except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds timeouts and TLS
                conn.close()
                if kept and method == "GET" and isinstance(e, (http.client.RemoteDisconnected, ConnectionError)):
                    continue                                                  # the site had closed it: a read is safe to ask again
                raise TenantError(f"{method} {what} -> {type(e).__name__}") from None   # the outcome is unknown
            if r.will_close:
                conn.close()
            else:
                self._idle.append(conn)
            if code >= 300:
                raise TenantError(f"{method} {what} -> HTTP {code}", code, *_said(raw))
            try:
                return json.loads(raw or b"{}")
            except ValueError:
                raise TenantError(f"{method} {what} -> not an answer") from None

    def _data(self, method: str, path: str, body: dict | None = None, query: dict | None = None, kind=dict,
              timeout: float | None = None):
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        what = path.split("/")[0]
        try:
            data = self._open(method, url, what, json.dumps(body).encode() if body is not None else None,
                              "application/json", timeout)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"{method} {what} -> an answer with no data") from None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {what} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str, timeout: float | None = None) -> dict:
        return self._data("GET", f"{doctype}/{name}", timeout=timeout)

    def rows(self, doctype: str, fields: list, filters: list, timeout: float | None = None, parent: str = "", order_by: str = "", limit: int = 0) -> list:
        """A list read; a table's rows are read through their record type (``parent``), with its read check."""
        query = {"fields": fields, "filters": filters, "limit_page_length": limit, **({"parent": parent} if parent else {}),
                 **({"order_by": order_by} if order_by else {})}
        return [r for r in self._data("GET", doctype, query=query, kind=list, timeout=timeout) if isinstance(r, dict)]

    def lots(self, store: str, timeout: float | None = None) -> list:
        """The site's own lot read: every lot ``store`` holds, expired and recalled ones too."""
        url = f"{self.base}/api/method/ivendnext_mpos.api.v1.get_batch_qty"
        got = self._open("POST", url, "get_batch_qty", json.dumps({"warehouse": store, "for_stock_levels": 1}).encode(), "application/json", timeout).get("message")
        return [r for r in got if isinstance(r, dict)] if isinstance(got, list) else []

    def insert(self, doctype: str, body: dict, timeout: float | None = None) -> dict:
        return self._data("POST", doctype, body, timeout=timeout)

    def update(self, doctype: str, name: str, body: dict, timeout: float | None = None) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body, timeout=timeout)


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def _host(url: str) -> str:
    return (urllib.parse.urlsplit(url).netloc or "").lower()


def zone_of(name: str):
    for n in (name, SITE_DEFAULT_ZONE):
        try:
            return zoneinfo.ZoneInfo(n)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError, TypeError):
            continue
    return datetime.timezone.utc


def zones_ok() -> bool:
    try:
        zoneinfo.ZoneInfo("Africa/Nairobi")
        return True
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return False


class Clock:
    """A deadline: each read gets at most ``most`` seconds, and none once the budget is spent."""

    def __init__(self, budget: float | None, most: float, clock=time.monotonic):
        self.clock, self.most = clock, most
        self.end = clock() + budget if budget else None

    def left(self, most: float | None = None) -> float:
        most = most or self.most
        if self.end is None:
            return most
        rest = self.end - self.clock()
        if rest <= 0:
            raise TenantError("the press ran out of time")
        return min(most, rest)

    def rest(self) -> float:
        return float("inf") if self.end is None else self.end - self.clock()


def chunks(values: list, size: int = CHUNK_BYTES) -> list:
    """``values`` cut into lists whose names come to at most ``size`` bytes in an address."""
    out, room = [], 0
    for v in values:
        n = len(urllib.parse.quote(json.dumps(v))) + 3
        if not out or n > room:
            out.append([])
            room = size
        out[-1].append(v)
        room -= n
    return out


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("RGC_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but RGC_PREFIX is not (IVENDNEXT RGC for the App library's app)")
        rgc.use_prefix(prefix or "PP RGC")
        self.tenants, self.now, self.clock, self.lacks = tenants, now, clock, {}
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_REFRESH_SECRET", "IVN_SEND_SECRET"])
            self.site = _host(one["IVN_SHOP_URL"])
            self.secrets = {"refresh": one["IVN_REFRESH_SECRET"], "send": one["IVN_SEND_SECRET"]}
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])

    def retailer(self, site, sub: str = "", store=None) -> tuple[str, list[bytes], object | None]:
        """(the retailer's site, the secrets a press of ``sub`` may be signed with, newest first, its door: None until it
        handed over a user's key). A site the service does not know has no secrets."""
        if not self.app:
            return (self.site, [self.secrets[sub].encode()] if sub else [], self.tenant) if site == self.site else ("", [], None)
        site = shops.site_of(site)
        record = (store or self.store).get(site) if site else None
        secrets = shops.secrets_for(record, f"{self.app}:sub:{sub}") if sub else []
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        door = self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None
        return site or "", secrets, door

    # ---- the reads ---------------------------------------------------------------------------------------------------

    @staticmethod
    def together(*calls) -> list:
        """Each call's answer, in order, the calls made side by side; the first failure is raised."""
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(READERS, len(calls)))) as pool:
            return list(pool.map(lambda f: f(), calls))

    def by_name(self, door, doctype: str, fields: list, field, names, t: Clock, more: list = (), parent: str = "") -> list:
        """``rows`` for a list of names of any length, as many a read as the site's request line holds. ``field``: the record's own, or
        (its table's record type, the table's field)."""
        at = list(field) if isinstance(field, tuple) else [field]
        cut = chunks(sorted({n for n in names if n}))
        return [r for got in self.together(*(lambda c=c: door.rows(doctype, fields, [[*at, "in", c], *more], timeout=t.left(), parent=parent) for c in cut))
                for r in got] if cut else []

    def since_27(self, door, read, fields: list, field: str) -> tuple[list, bool]:
        """(``read(fields and field)``, True), or (``read(fields)``, False) where the site's release has no such field."""
        k = (getattr(door, "base", ""), field)
        if self.lacks.get(k, 0) < self.now():
            try:
                return read([*fields, field]), True
            except TenantError as e:
                if e.code != 417:
                    raise
                self.lacks[k] = self.now() + LACKS_S
        return read(fields), False

    def site_now(self, door, t: Clock) -> datetime.datetime:
        """The site's own date and time."""
        zone = door.doc("System Settings", "System Settings", timeout=t.left()).get("time_zone")
        return datetime.datetime.fromtimestamp(self.now(), zone_of(zone or SITE_DEFAULT_ZONE))

    def tills(self, door, t: Clock) -> dict:
        """{"stores": {returns store: the stores of the tills that name it}, "of": {till: its store}, "sells": the
        stores a till sells from, "picks": the returns stores where, from
        release 27.1.0, only what the cashier marks comes}. A store a till sells from is never a returns store: it would list the whole shelf."""
        got, ticks = self.since_27(door, lambda f: door.rows("POS Profile", f, [], timeout=t.left()), ["name", "warehouse", "disabled", STORE_FIELD], TICK_FIELD)
        live = [p for p in got if not rgc.num(p.get("disabled"))]
        sells, stores, ticked = {p.get("warehouse") for p in live}, {}, set()
        for p in live:
            if p.get(STORE_FIELD) and p[STORE_FIELD] not in sells:
                stores.setdefault(p[STORE_FIELD], set()).add(p.get("warehouse") or "")
                if rgc.num(p.get(TICK_FIELD)):
                    ticked.add(p[STORE_FIELD])
        return {"stores": stores, "of": {p["name"]: p.get("warehouse") or "" for p in got}, "sells": sells, "picks": set(stores) - ticked if ticks else set()}

    def sent_rows(self, door, store: str, t: Clock) -> list:
        """The decided rows of the store's sent sheets that something may still follow: no draft yet, a draft to look at again, or a
        piece to put back on the list."""
        fields = [f"pieces.{f} as {f}" for f in (*rgc.ROW, "name")]
        return door.rows(rgc.SHEET, ["name as sheet", *fields], [["store", "=", store], ["sent_at", "is", "set"], [rgc.PIECE, "outcome", "is", "set"],
                                                                 [rgc.PIECE, "settled", "=", 0]], timeout=t.left())

    def entries(self, door, store: str, rows: list, t: Clock) -> tuple[list, dict]:
        """(what waits to leave ``store`` on the app's draft stock entries, a line each; {stock entry: its state} of the drafts that
        ``rows`` name, and of every canceled one of the app's). A site gives a deleted draft's number to the next entry made: one that names
        another sheet, or none, is not the row's."""
        line, of = "Stock Entry Detail", {r["draft"]: r["sheet"] for r in rows if r.get("draft")}
        waits, named, canceled = self.together(
            lambda: door.rows("Stock Entry", ["name as draft", *(f"items.{f} as {f}" for f in ("item_code", "transfer_qty", "serial_no", "batch_no", "serial_and_batch_bundle"))],
                              [[rgc.LINK, "is", "set"], ["docstatus", "=", 0], [line, "s_warehouse", "=", store]], timeout=t.left()),
            lambda: [e for e in self.by_name(door, "Stock Entry", ["name", "docstatus", rgc.LINK], "name", of, t) if e.get(rgc.LINK) == of[e["name"]]],
            lambda: door.rows("Stock Entry", ["name", "docstatus"], [[rgc.LINK, "is", "set"], ["docstatus", "=", 2], [line, "s_warehouse", "=", store]], timeout=t.left()))
        bundles = self.bundles(door, waits, t)
        out = [{"draft": w["draft"], "key": k, "qty": n} for w in waits for k, n in self.split(w["item_code"], rgc.num(w.get("transfer_qty")), w, bundles)]
        return out, {e["name"]: int(rgc.num(e.get("docstatus"))) for e in [*named, *canceled]}

    def bundles(self, door, lines: list, t: Clock) -> dict:
        """{bundle: its serial and lot rows}, for the lines that name nothing but a bundle."""
        out: dict = {}
        names = {x.get("serial_and_batch_bundle") for x in lines if not x.get("serial_no") and not x.get("batch_no")}
        for r in self.by_name(door, "Serial and Batch Bundle", ["name", "entries.serial_no as serial_no", "entries.batch_no as batch_no", "entries.qty as qty"], "name", names, t):
            out.setdefault(r["name"], []).append(r)
        return out

    @staticmethod
    def split(item: str, qty: float, x: dict, bundles: dict) -> list:
        """[(a piece's key, how many)] of one line: a serial number each, a lot each, or the item."""
        got = [] if x.get("serial_no") or x.get("batch_no") else bundles.get(x.get("serial_and_batch_bundle")) or []
        if got:
            return [((item, rgc.text(r.get("serial_no")), rgc.text(r.get("batch_no"))), 1.0 if r.get("serial_no") else abs(rgc.num(r.get("qty")))) for r in got]
        lot = rgc.text(x.get("batch_no"))
        return [((item, s, lot), 1.0) for s in rgc.serials(x.get("serial_no"))] or [((item, "", lot), abs(qty))]

    def held(self, door, store: str, more: set, today: datetime.date, t: Clock) -> tuple[dict, dict, dict]:
        """({piece's key: how many the store holds}, {item: its name, unit, and whether it is a returnable container}, {lot: {"is": "recalled",
        "expired" or ""}}). ``more``: the keys of pieces on a sheet or a draft, whose names and lots are wanted too."""
        bins, batches = self.together(lambda: door.rows("Bin", ["item_code", "actual_qty"], [["warehouse", "=", store], ["actual_qty", ">", 0]], timeout=t.left()),
                                      lambda: door.lots(store, t.left()))
        bins = {b["item_code"]: rgc.num(b.get("actual_qty")) for b in bins}
        batches = {b["batch_no"]: rgc.num(b.get("qty")) for b in batches if b.get("batch_no") and rgc.num(b.get("qty")) > 0}       # the lot read names no item
        names = {*bins, *(k[0] for k in more)}
        fields = ["name", "item_name", "stock_uom", "has_serial_no", "has_batch_no"]
        (got, _), units, lots = self.together(
            lambda: self.since_27(door, lambda f: self.by_name(door, "Item", f, "name", names, t), fields, CONTAINER_FIELD) if names else ([], False),
            lambda: self.by_name(door, "Serial No", ["name", "item_code", "batch_no"], "item_code", bins, t, [["warehouse", "=", store]]),
            lambda: self.by_name(door, "Batch", ["name", "item", "expiry_date", "disabled"], "name", {*batches, *(k[2] for k in more)}, t))
        items = {i["name"]: {"item_name": i.get("item_name") or i["name"], "uom": i.get("stock_uom") or "", "container": bool(rgc.num(i.get(CONTAINER_FIELD))),
                             "serial": bool(rgc.num(i.get("has_serial_no"))), "lot": bool(rgc.num(i.get("has_batch_no")))} for i in got}
        serial = {n for n, i in items.items() if i["serial"]}
        out: dict = {(u["item_code"], u["name"], rgc.text(u.get("batch_no"))): 1.0 for u in units if u["item_code"] in serial}
        for b in lots:
            if b["name"] in batches and b.get("item") in items and b["item"] not in serial:
                rgc.add(out, (b["item"], "", b["name"]), batches[b["name"]])
        out.update({(n, "", ""): q for n, q in bins.items() if n in items and not items[n]["serial"] and not items[n]["lot"]})
        gone = {k[2] for k in out if k[2]} - {b["name"] for b in lots}          # a serial number's lot
        lots += self.by_name(door, "Batch", ["name", "expiry_date", "disabled"], "name", gone, t)
        return out, items, {b["name"]: {"is": "recalled" if rgc.num(b.get("disabled")) else "expired" if b.get("expiry_date") and str(b["expiry_date"])[:10] < f"{today}" else ""} for b in lots}

    def look(self, door, store: str, rows: list, today: datetime.date, t: Clock) -> dict:
        """The store as it is, read in one order always: the sheets, the draft stock entries, the stock. ``rows``: the open sheet's."""
        sent = self.sent_rows(door, store, t)
        drafts, state = self.entries(door, store, sent, t)
        held, items, lots = self.held(door, store, {*(d["key"] for d in drafts), *(rgc.key(r) for r in [*rows, *sent] if r.get("item"))}, today, t)
        return {"sent": sent, "drafts": drafts, "state": state, "held": held, "items": items, "lots": lots}

    @staticmethod
    def waits(at: dict) -> dict:
        """{piece's key: how many wait to leave the store}: on a draft stock entry, or decided on a sheet sent on whose draft is not made yet."""
        out: dict = {}
        for k, n in [(d["key"], d["qty"]) for d in at["drafts"]] + [(rgc.key(r), rgc.num(r.get("qty"))) for r in at["sent"] if not r.get("result")]:
            rgc.add(out, k, n)
        return out

    def found(self, door, store: str, keys: list, today: datetime.date, of: dict, rows: list, back: set, t: Clock) -> dict | None:
        """``returns``, or None where a press has no time for it: the pieces are listed all the same, and the next pass names them."""
        if t.end is None:
            return self.returns(door, store, keys, today, of, rows, back, t)
        try:
            most = max(min(NAMES_S, t.rest() - SAVE_S), 0.5)
            return self.returns(door, store, keys, today, of, rows, back, Clock(most, most, self.clock))
        except TenantError as e:
            if e.said_no:
                raise
            return None

    def returns(self, door, store: str, keys: list, today: datetime.date, of: dict, rows: list, back: set, t: Clock) -> dict:
        """{piece's key: the returns that brought it into ``store``, newest first, less what the app has listed (``rows``) or sent on, but for the sent rows in
        ``back``, which are listed again}. The lines are read
        by item, which has an index; the store and the date have none. A line counts once its stock has posted, and never for goods that were
        paid and not handed over."""
        items = sorted({k[0] for k in keys})
        since = f"{today - datetime.timedelta(days=rgc.BACK_DAYS)}"
        tracked = ["serial_no", "batch_no", "serial_and_batch_bundle"]
        lines, parts, words = self.together(
            lambda: self.by_name(door, "POS Invoice Item", ["name", "parent as sale", "idx", "item_code", "stock_qty", "transaction_mode", "pos_invoice_item", *tracked], "item_code", items, t,
                                 [["warehouse", "=", store], ["transaction_mode", "in", RETURN_MODES], ["docstatus", "=", 1], ["creation", ">=", since]], parent="POS Invoice"),
            lambda: self.by_name(door, "Packed Item", ["name", "parent as sale", "item_code", "qty as stock_qty", "parent_detail_docname as set", *tracked], "item_code", items, t,
                                 [["parenttype", "=", "POS Invoice"], ["qty", "<", 0], ["docstatus", "=", 1], ["creation", ">=", since]], parent="POS Invoice"),
            lambda: door.rows("Reason Code Master", ["name", "description"], [["reason_type", "in", RETURN_MODES]], timeout=t.left()))
        sets = {s["name"]: s for s in self.by_name(door, "POS Invoice Item", ["name", "idx", "transaction_mode", "pos_invoice_item"], "name", {p.get("set") for p in parts}, t,
                                                         [["warehouse", "=", store]], parent="POS Invoice")}
        for p in parts:             # a set's part takes its set line's store, mode, place and sale line: its own store is the till's (measured)
            line = sets.get(p.get("set")) or {}
            p.update({f: line.get(f) for f in ("idx", "transaction_mode", "pos_invoice_item")})
        lines += [p for p in parts if p.get("transaction_mode") in RETURN_MODES]
        if not lines:
            return {}
        names = {x["sale"] for x in lines}
        sales, reasons, sold, bundles, taken = self.together(
            lambda: self.by_name(door, "POS Invoice", ["name", "posting_date", "pos_profile", "consolidated_invoice", "custom_consolidated_credit_note"], "name", names, t, [["posting_date", ">=", since]]),
            lambda: self.by_name(door, "POS Invoice", ["name", *(f"custom_reasons.{f} as {f}" for f in ("reason_code", "reason_type", "item_row_reference"))], "name", names, t),
            lambda: self.by_name(door, "POS Invoice Item", ["name", "transaction_mode", "custom_is_fulfillment_delivered as handed"], "name", {x.get("pos_invoice_item") for x in lines}, t, parent="POS Invoice"),
            lambda: self.bundles(door, lines, t),
            lambda: self.by_name(door, rgc.SHEET, ["name as sheet", "sent_at", "pieces.name as name", *(f"pieces.{f} as {f}" for f in ("till_line", "serial_no", "lot", "item", "qty", "outcome", "result"))],
                                 (rgc.PIECE, "till_line"), {x["name"] for x in lines}, t))
        reasons = [r for r in reasons if r.get("reason_type") in RETURN_MODES and r.get("reason_code")]
        words = {r["name"]: r.get("description") or r["name"] for r in words}
        # one reason for a whole Sale Return; on an Item Return one a line, whose reference counts from 0 where the lines count from 1
        why = {(r["name"], -1 if r["reason_type"] == RETURN_MODES[0] else int(rgc.num(r.get("item_row_reference")))): words.get(r["reason_code"]) or r["reason_code"] for r in reasons}
        never = {s["name"] for s in sold if s.get("transaction_mode") == "FulFillment" and not rgc.num(s.get("handed"))}
        sales = {s["name"]: s for s in sales if s.get("consolidated_invoice") or s.get("custom_consolidated_credit_note")}
        gone: dict = {}
        for r in [r for r in taken if r.get("sent_at") and r.get("outcome") and r.get("result") != rgc.NOT_MOVED and r["name"] not in back] + [r for r in rows if r.get("till_line")]:
            rgc.add(gone, (r["till_line"], *rgc.key(r)), rgc.num(r.get("qty")))
        out: dict = {}
        for x in sorted((x for x in lines if x["sale"] in sales and x.get("pos_invoice_item") not in never),
                        key=lambda x: (str(sales[x["sale"]].get("posting_date")), x["sale"], x["name"]), reverse=True):
            sale, home = sales[x["sale"]], of.get(sales[x["sale"]].get("pos_profile")) or ""
            item_return = x.get("transaction_mode") == RETURN_MODES[1]
            for k, n in self.split(x["item_code"], rgc.num(x.get("stock_qty")), x, bundles):
                n = rgc.num(n - gone.get((x["name"], *k), 0))
                if n > 0:
                    out.setdefault(k, []).append({"till_line": x["name"], "return_no": x["sale"], "here_since": str(sale.get("posting_date"))[:10], "qty": n,
                                                  "reason": why.get((x["sale"], int(rgc.num(x.get("idx"))) - 1 if item_return else -1)) or "", "home_store": home})
        return out

    # ---- the store's open sheet ----------------------------------------------------------------------------------------

    def refresh(self, door, store: str, sheet: dict | None, tills: dict, now: datetime.datetime, t: Clock, last: dict | None = None, at: dict | None = None) -> dict:
        """The store's open sheet brought up to date, or made when ``sheet`` is None and every sheet of the store has been sent on. Gives
        {"name", "pieces", "rows", "more", "looking"}. A sheet saved since it was read is not written (``STALE``). *Send on* gives what it has
        just read, and the sheet it sent on (``at``, ``last``)."""
        today = now.date()
        if sheet is None and last is None:      # the number of the new sheet comes from the same read that finds no open one
            got = door.rows(rgc.SHEET, ["name", "sheet_number", "sent_at"], [["store", "=", store]], timeout=t.left(), order_by="sheet_number desc", limit=1)
            last = door.doc(rgc.SHEET, got[0]["name"], timeout=t.left()) if got else {}
            if last and not last.get("sent_at"):
                sheet, last = last, {}
        rows = [dict(r) for r in sheet.get("pieces") or []] if sheet else [rgc.carried(r) for r in last.get("pieces") or [] if not r.get("outcome")]
        at = at or self.look(door, store, rows, today, t)
        sent, drafts, state, held, items, lots = (at[k] for k in ("sent", "drafts", "state", "held", "items", "lots"))

        settled: dict = {}      # {sent sheet: {row: what is written on it}}, once the open sheet holds what comes back
        void = {n for n, s in state.items() if s == 2}
        back = [r for r in self.canceled(door, store, void, t) if r["name"] not in {x["name"] for x in sent}] if void else []
        for r in [*sent, *back]:
            if r.get("draft") and r.get("result") in (rgc.DRAFTED, rgc.MOVED):
                if state.get(r["draft"], -1) == 0:
                    continue
                if state.get(r["draft"], -1) == 1:
                    settled.setdefault(r["sheet"], {})[r["name"]] = {"result": rgc.MOVED, "settled": 1}
                    continue
                r["not_moved_because"] = f"Stock entry {r['draft']} was {'canceled' if r['draft'] in state else 'deleted'}."
            elif r.get("result") != rgc.NOT_MOVED:
                continue
            settled.setdefault(r["sheet"], {})[r["name"]] = {"result": rgc.NOT_MOVED, "not_moved_because": r.get("not_moved_because"), "settled": 1}
            r = rgc.carried(r)      # once: a refresh whose note on the sent sheet did not land finds the same row again
            if not any(rgc.key(x) == rgc.key(r) and all((x.get(f) or "") == (r.get(f) or "") for f in ("till_line", "not_moved_because")) for x in rows):
                rows.append(r)
        again = {n for by in settled.values() for n, w in by.items() if w["result"] == rgc.NOT_MOVED}
        free = rgc.left(held, self.waits(at))
        rows, missing = rgc.trim([r for r in rows if rgc.touched(r) or not rgc.looking(r)], free)
        named = [k for k in {*missing, *(rgc.key(r) for r in rows if rgc.looking(r))} if not (items.get(k[0]) or {}).get("container")]
        units = self.found(door, store, named, today, tills["of"], rows, again, t) if named else {}
        rows = rgc.name(rows, missing, units, items, lots, today)
        shown, more = rgc.listed(rows)
        body = {"pieces": [{f: r.get(f) for f in ("name", *rgc.ROW) if r.get(f) not in (None, "")} for r in shown], "more": more, "refreshed_on": now.strftime("%Y-%m-%d %H:%M:%S"),
                "top_line": rgc.top_line(len(shown), more, held, drafts, items, store in tills["picks"])}
        if t.rest() < SAVE_FROM:
            raise TenantError("the press ran out of time")
        if sheet:
            made = door.update(rgc.SHEET, sheet["name"], {**body, "checked_move": None, "modified": sheet.get("modified")}, timeout=t.left(SAVE_S))
        else:
            made = door.insert(rgc.SHEET, {"store": store, "sheet_number": int(rgc.num(last.get("sheet_number"))) + 1, "sheet_date": f"{today}", **body}, timeout=t.left(SAVE_S))
        for name, by in settled.items():        # best effort: what is not written now is found again at the next refresh, and the count keeps it single
            try:
                self.write_rows(door, name, by, t)
            except TenantError as e:
                print(json.dumps({"not_settled": str(e)[:200]}), flush=True)
        return {"name": made.get("name") or (sheet or {}).get("name"), "pieces": rgc.count(shown), "rows": len(shown), "more": more,
                "looking": rgc.count([r for r in shown if rgc.looking(r)])}

    @staticmethod
    def canceled(door, store: str, void: set, t: Clock) -> list:
        """The rows of the store's sent sheets whose stock entry was submitted, and canceled since."""
        fields = [f"pieces.{f} as {f}" for f in (*rgc.ROW, "name")]
        return [r for c in chunks(sorted(void)) for r in door.rows(rgc.SHEET, ["name as sheet", *fields], [
            ["store", "=", store], [rgc.PIECE, "result", "=", rgc.MOVED], [rgc.PIECE, "draft", "in", c]], timeout=t.left())]

    @staticmethod
    def write_rows(door, name: str, by: dict, t: Clock) -> None:
        """What the app says of the rows of a sheet already sent on: ``by`` {row's name: fields}. A person's save meanwhile wins."""
        sheet = door.doc(rgc.SHEET, name, timeout=t.left())
        door.update(rgc.SHEET, name, {"pieces": [{**r, **by.get(r.get("name"), {})} for r in sheet.get("pieces") or []], "modified": sheet.get("modified")}, timeout=t.left(SAVE_S))

    # ---- Send on -------------------------------------------------------------------------------------------------------

    def send(self, door, sheet: dict, t: Clock) -> tuple[str, str]:
        """*Send on*: every decided row checked, the sheet taken to *Sent on*, one stock entry a destination drafted, the next list made."""
        if sheet.get("sent_at"):
            return ALREADY, "info"
        store, name, here = sheet["store"], sheet["name"], rgc.state_words(sheet)
        in_open = sheet.get("workflow_state") in (None, "", rgc.OPEN)
        rows = sheet.get("pieces") or []
        mine = rgc.decided(rows)
        now = self.site_now(door, t)
        at, tills, last = self.together(lambda: self.look(door, store, rows, now.date(), t), lambda: self.tills(door, t),
                                        lambda: self.last_picked(door, store, {r["outcome"] for r in mine if not r.get("goes_to")} & {rgc.REPAIR, rgc.SUPPLIER}, t))
        lots, waiting, shelves = at["lots"], self.waits(at), tills["stores"].get(store) or set()
        drafted: dict = {}
        for d in at["drafts"]:
            rgc.add(drafted, d["key"], d["qty"])
        rows = rgc.with_stores(rows, last, next(iter(shelves)) if len(shelves) == 1 else "")
        stores = {w["name"]: w for w in self.by_name(door, "Warehouse", ["name", "warehouse_name", "company", "is_group", "disabled", "is_rejected_warehouse"], "name",
                                                     {store, *(r.get("goes_to") for r in rows if r.get("outcome"))}, t)}
        company = (stores.get(store) or {}).get("company") or ""
        may = any((lots.get(rgc.text(r.get("lot"))) or {}).get("is") == "expired" for r in mine) and self.expired_may_move(door, t)
        wrong = rgc.problem(rows, rgc.left(at["held"], waiting), drafted, lots, stores, {"name": store, "company": company}, may)
        if wrong:
            return wrong + ("" if in_open or not mine else SEND_BACK), "warning"
        if t.rest() < SAVE_FROM:
            raise TenantError("the press ran out of time")
        try:
            sheet = self.move(door, sheet, rows, now, t)
        except TenantError as e:
            if e.kind == STALE:             # a double click: the other press sent the sheet, or is about to
                again = door.doc(rgc.SHEET, name, timeout=max(min(t.rest(), READ_S), 1.0))
                return (ALREADY, "info") if again.get("sent_at") or again.get("checked_move") else (MEANWHILE, "warning")
            if e.kind in NO_STEP:           # the retailer's administrator put a step of their own before Sent on
                return (OWN_STEP if in_open else OTHER_STEP.format(here)), "warning"
            if not e.said_no:
                return UNKNOWN, "warning"
            raise
        try:                                # sent on: from here the pass takes up whatever this press cannot finish
            done, refused, waits = self.draft(door, sheet, company, t)
            if waits:                       # no new sheet yet: a draft made whose answer was lost would count twice, and take a like piece off it
                return FOLLOWS, "success"
            for r in sheet["pieces"]:       # what this press has just done to the store: the next sheet needs no second look at it
                if r.get("result") == rgc.DRAFTED:
                    at["drafts"].append({"draft": r["draft"], "key": rgc.key(r), "qty": rgc.num(r.get("qty"))})
                elif r.get("result") == rgc.NOT_MOVED:
                    at["sent"].append({**r, "sheet": name})
            new = self.refresh(door, store, None, tills, now, t, last=sheet, at=at)
        except TenantError as e:
            print(json.dumps({"left_to_the_pass": str(e)[:200]}), flush=True)
            return FOLLOWS, "success"
        titles = {n: w.get("warehouse_name") or n for n, w in stores.items()}
        said = rgc.sent_words(done, refused, titles, new["name"], new["pieces"])
        late = LOOKS.format(rgc.g(new["looking"])) if new["looking"] else ""
        return said + (late if len(said + late) <= 280 else ""), "warning" if refused else "success"

    @staticmethod
    def last_picked(door, store: str, outcomes: set, t: Clock) -> dict:
        """{outcome: the store last picked for it on a sheet of this returns store}."""
        out = {}
        for o in sorted(outcomes):
            got = door.rows(rgc.SHEET, ["name", "pieces.goes_to as goes_to"], [["store", "=", store], ["sent_at", "is", "set"], [rgc.PIECE, "outcome", "=", o], [rgc.PIECE, "goes_to", "is", "set"]],
                            timeout=t.left(), order_by="sheet_number desc", limit=1)
            out.update({o: r["goes_to"] for r in got})
        return out

    @staticmethod
    def expired_may_move(door, t: Clock) -> bool:
        """Whether the site lets an expired lot go: the choice in Stock Settings from release 27.1.0, or the older tick, which still counts."""
        if rgc.text(door.doc("Stock Settings", "Stock Settings", timeout=t.left()).get(EXPIRED_FIELD)) in ("Warn", "Allow"):
            return True
        return bool(rgc.num(door.doc("Retail Setting", "Retail Setting", timeout=t.left()).get(EXPIRED_WAS)))

    def move(self, door, sheet: dict, rows: list, now: datetime.datetime, t: Clock) -> dict:
        """The sheet to *Sent on*, in two writes: the mark, then the step, whose condition (the mark, and an installed app's own user the last
        saver) the site reads on the record as it was before the save. Each carries ``modified``, so a press never writes over another save. The
        stores the app filled in go with the step: where the site refuses it, nothing but the mark was written, and that is cleared."""
        name = sheet["name"]
        try:
            marked = door.update(rgc.SHEET, name, {"checked_move": rgc.MOVE, "modified": sheet.get("modified")}, timeout=t.left(SAVE_S))
            return door.update(rgc.SHEET, name, {"pieces": rows, "workflow_state": rgc.SENT, "sent_at": now.strftime("%Y-%m-%d %H:%M:%S"), "checked_move": None,
                                                 "modified": marked.get("modified")}, timeout=max(min(t.rest(), SAVE_S), 1.0))
        except TenantError as e:
            if e.kind != STALE:             # a save meanwhile left no mark of ours: a person is the last saver
                try:                        # best effort: a step whose answer was lost may have landed, and stays taken
                    door.update(rgc.SHEET, name, {"checked_move": None}, timeout=1.0)
                except TenantError:
                    pass
            raise

    def draft(self, door, sheet: dict, company: str, t: Clock) -> tuple[list, list, bool]:
        """The stock entries of a sheet sent on, each looked for before it is made: (drafted, refused, whether one is still to come). What became
        of each row is written on it, and on ``sheet`` as it is held here.
        No answer is not a refusal: its rows stay with no Result, and the pass looks again before it makes one."""
        plan = rgc.drafts_of(sheet["name"], sheet["store"], company, sheet.get("pieces") or [])
        if not plan:
            return [], [], False
        have: dict = {}         # the app's own alone: a person can add an entry to the sheet too, under Stock Entry
        for e in door.rows("Stock Entry", ["name", "creation", "stock_entry_type", "items.t_warehouse as t_warehouse"], [[rgc.LINK, "=", sheet["name"]], ["owner", "like", "%@integration.%"]], timeout=t.left(), order_by="creation asc"):
            have.setdefault("" if e.get("stock_entry_type") == rgc.OFF else e.get("t_warehouse") or "", e["name"])
        done, refused, by, waits = [], [], {}, False
        for to, body, rows in plan:
            n = rgc.count(rows)
            try:
                if to not in have and t.rest() < 2 * SAVE_FROM:      # one draft, then its number on the rows
                    raise TenantError("the press ran out of time")
                made = have.get(to) or door.insert("Stock Entry", body, timeout=t.left(SAVE_S))["name"]
                done.append((to, n))
                by.update({r["name"]: {"result": rgc.DRAFTED, "draft": made, "not_moved_because": None} for r in rows})
            except TenantError as e:
                print(json.dumps({"no_draft": str(e)[:200], "kind": e.kind}), flush=True)       # never the site's words
                if not e.said_no:
                    waits = True
                    continue
                refused.append((to, n, e.words or "The site refused it"))
                by.update({r["name"]: {"result": rgc.NOT_MOVED, "not_moved_because": rgc.cut(rgc.plain(e.words) or "The site refused it.", 500)} for r in rows})
        if by:
            sheet["pieces"] = [{**r, **by.get(r.get("name"), {})} for r in sheet["pieces"]]
            sheet["modified"] = door.update(rgc.SHEET, sheet["name"], {"pieces": sheet["pieces"], "modified": sheet.get("modified")}, timeout=t.left(SAVE_S)).get("modified")
        return done, refused, waits

    def press(self, sub: str, headers, raw: bytes) -> tuple[int, dict]:
        try:
            _, secrets, door = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site, sub)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(rgc.verify(ts, sig, raw, s.decode()) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the point itself does not run
            return testcall.answer(sub)
        try:
            name = rgc.record_of_press(json.loads(raw))
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if door is None:
            return 200, rgc.message(NOT_SET_UP, "warning")
        t = Clock(BUDGET_S, READ_S, self.clock)
        try:
            sheet = door.doc(rgc.SHEET, name, timeout=t.left())
            return 200, rgc.message(*(self.send(door, sheet, t) if sub == "send" else self.pressed_refresh(door, sheet, t)))
        except TenantError as e:
            if e.code in (401, 403):    # the retailer refused the app's user: say so
                return 200, rgc.message(REFUSED + (CONNECT_AGAIN if self.app else ""), "warning")
            if e.code == 404:
                return 200, rgc.message(f"{name} was not found, so nothing was changed.", "warning")
            if e.kind == STALE:
                return 200, rgc.message(MEANWHILE, "warning")
            if str(e).endswith("ran out of time"):
                return 200, rgc.message(LATE, "warning")
            # the retailer tells the user "did not answer in time. Check the record before you try again"
            print(json.dumps({"press_failed": str(e)[:200]}), flush=True)     # which read, never a key or a body
            return 502, {"error": str(e)}

    def pressed_refresh(self, door, sheet: dict, t: Clock) -> tuple[str, str]:
        """*Refresh list*, in the first state only: in a step the retailer added, what was looked at there stays as it is."""
        if sheet.get("sent_at"):
            return ALREADY, "info"
        if sheet.get("workflow_state") not in (None, "", rgc.OPEN):
            return AT_A_STEP.format(rgc.state_words(sheet)), "warning"
        now, tills = self.together(lambda: self.site_now(door, t), lambda: self.tills(door, t))
        got = self.refresh(door, sheet["store"], sheet, tills, now, t)
        more = f" {got['rows']} of {got['rows'] + got['more']} rows shown." if got["more"] else ""
        late = LOOKS.format(rgc.g(got["looking"])) if got["looking"] else ""
        return f"The list is up to date: {rgc.pieces(got['pieces'])}.{more}{late}", "success"

    # ---- the scheduled pass ----------------------------------------------------------------------------------------

    def pass_site(self, door, site: str, stop: float) -> dict:
        """One site: the drafts a press left, a sheet for each returns store with none open, and the night's refresh."""
        t = Clock(None, PASS_READ_S, self.clock)
        out = {"drafted": 0, "made": 0, "refreshed": 0, "later": 0, "failed": 0}
        now, tills = self.together(lambda: self.site_now(door, t), lambda: self.tills(door, t))
        ago = (now - datetime.timedelta(seconds=LEFT_S)).strftime("%Y-%m-%d %H:%M:%S")
        open_, left, looking = self.together(
            lambda: door.rows(rgc.SHEET, ["name", "store", "workflow_state", "refreshed_on"], [["sent_at", "is", "not set"]], timeout=t.left()),
            lambda: door.rows(rgc.SHEET, ["name", "store", "sent_at", "pieces.name as row"], [["sent_at", "is", "set"], [rgc.PIECE, "outcome", "is", "set"], [rgc.PIECE, "result", "is", "not set"]],
                              timeout=t.left()),
            lambda: {r["name"] for r in door.rows(rgc.SHEET, ["name", "pieces.name as row"], [["sent_at", "is", "not set"], [rgc.PIECE, "return_no", "=", rgc.LOOKING]], timeout=t.left())})
        night = now.replace(hour=NIGHT, minute=0, second=0, microsecond=0)
        due = night if now >= night else night - datetime.timedelta(days=1)
        busy = {r["store"] for r in left}               # its next sheet waits for the drafts: a press is at work, or ``finish`` makes it

        def finish(name):
            sheet = door.doc(rgc.SHEET, name, timeout=t.left())
            company = next((w.get("company") for w in door.rows("Warehouse", ["name", "company"], [["name", "=", sheet["store"]]], timeout=t.left())), "")
            self.draft(door, sheet, company or "", t)
            again = next((s for s in open_ if s["store"] == sheet["store"]), None)
            one(again) if again else self.refresh(door, sheet["store"], None, tills, now, t)

        def one(s):
            sheet = door.doc(rgc.SHEET, s["name"], timeout=t.left())
            if not sheet.get("sent_at") and sheet.get("workflow_state") in (None, "", rgc.OPEN):     # else taken on since the list was read
                self.refresh(door, s["store"], sheet, tills, now, t)

        jobs = [("drafted", n, lambda n=n: finish(n)) for n in sorted({r["name"] for r in left if str(r.get("sent_at"))[:19] < ago})]
        jobs += [("made", s, lambda s=s: self.refresh(door, s, None, tills, now, t)) for s in sorted(set(tills["stores"]) - {o["store"] for o in open_} - busy)]
        jobs += [("refreshed", s["name"], lambda s=s: one(s)) for s in sorted(open_, key=lambda s: str(s.get("refreshed_on") or ""))
                 if s["store"] not in tills["sells"] and s.get("workflow_state") in (None, "", rgc.OPEN) and (s["name"] in looking or str(s.get("refreshed_on") or "")[:19] < due.strftime("%Y-%m-%d %H:%M:%S"))]
        for kind, what, job in jobs:
            if self.clock() > stop:
                out["later"] += 1
                continue
            try:
                job()
                out[kind] += 1
            except TenantError as e:
                if e.kind in (STALE, "DuplicateEntryError"):    # a person, or a press, got there first
                    continue
                out["failed"] += 1                              # one store the site refuses never stops the others
                print(json.dumps({"pass_failed": site, "job": kind, "record": what, "error": str(e)}), flush=True)
        return out

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        end = self.clock() + seconds - KEEP_S
        claimed = function.Claimed(self.store, seconds) if self.app else None
        sites = claimed.sites() if claimed else [self.site]
        for i, site in enumerate(sites):
            now = self.clock()
            stop = now + max(0.0, end - now) / (len(sites) - i)     # each retailer an equal share of what is left
            try:
                _, _, door = self.retailer(site, store=claimed)
                out[site] = self.pass_site(door, site, stop) if door else {"state": "not_set_up"}
            except TenantError as e:
                out[site] = {"error": str(e)}
            finally:
                if claimed:
                    claimed.release(site)
        print(json.dumps({"pass": out}), flush=True)
        return out

    # ---- every call ------------------------------------------------------------------------------------------------

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        """Every call: (status, body, headers). The web server and the function entry both use it."""
        path = path.split("?", 1)[0]
        if method == "GET":
            return _json(200, {"ok": 1, "zones": zones_ok()}) if path == "/health" else _json(404, {"error": "not found"})
        if method != "POST":
            return _json(404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        if path in POINTS:
            return _json(*self.press(POINTS[path], headers, raw))
        return _json(404, {"error": "not found"})


def _json(code: int, body: dict) -> tuple[int, bytes, dict]:
    return code, json.dumps(body).encode(), {"Content-Type": "application/json", "Cache-Control": "no-store",
                                             "X-Content-Type-Options": "nosniff"}


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
    """One call, and one log line (the route, the status and the time; never the body or a key)."""
    t0 = time.monotonic()
    code, body, hdrs = svc.handle(method, path, headers, raw)
    print(json.dumps({"request": (headers.get("X-iVendNext-Request-Id") or "-")[:40], "route": path.split("?", 1)[0][:20],
                      "status": code, "ms": int((time.monotonic() - t0) * 1000)}), flush=True)
    return code, body, hdrs


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _answer(self, method: str):
            raw = None
            if method == "POST":
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n)
            self._send(*handle(svc, method, self.path, self.headers, raw))

        def _send(self, code: int, body: bytes, hdrs: dict):
            self.send_response(code)
            for k, v in hdrs.items():
                self.send_header(k, v)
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


_KEPT: dict = {}   # the function's settings, opened on the first call of each copy and kept while it lives


def lambda_handler(event, context=None):
    """As a function on CitiXsys hosting (app.json "runs": "function", "schedule"). A scheduled call carries
    ``{"ivn_schedule": "pass"}``; every other call is the load balancer's."""
    if "svc" not in _KEPT:
        _KEPT["svc"] = Service(dict(os.environ))
    if isinstance(event, dict) and "ivn_schedule" in event:
        left = context.get_remaining_time_in_millis() / 1000 if hasattr(context, "get_remaining_time_in_millis") else 900
        out = _KEPT["svc"].pass_all(left)
        return {"schedule": str(event["ivn_schedule"]), "shops": len(out)}
    method, path, headers, raw = function.request(event)
    code, body, hdrs = handle(_KEPT["svc"], method, path, headers, raw)
    return {"statusCode": code, "statusDescription": f"{code} {'OK' if code == 200 else 'Error'}",
            "isBase64Encoded": False, "headers": hdrs, "body": body.decode("utf-8")}


def env_file(path: str) -> dict:
    out = {}
    for line in open(path):
        if "=" in line and not line.startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            out[k] = v
    return out


def main():
    args = sys.argv[1:]
    once = bool(args) and args[0] == "--pass"
    args = args[1:] if once else args
    conf = dict(os.environ, **(env_file(args[0]) if args else {}))
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_REFRESH_SECRET", "IVN_SEND_SECRET"))):
        raise SystemExit("set IVN_SHOP_URL, IVN_SHOP_KEY and both secrets (one retailer), or IVN_LIBRARY_APP with a "
                         "store (many retailers): the app does not start without a way to check a press")
    svc = Service(conf)
    if once:                                          # one pass, as the hosting's schedule runs it
        svc.pass_all()
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": rgc.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
