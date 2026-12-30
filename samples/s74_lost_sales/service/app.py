#!/usr/bin/env python3
"""S74 — *Lost sales report*: the service that works out a run's lost sales, store after store (standard library only).

    POST /lsr/work      the retailer's signed press of *Work out lost sales* on one run (``desk_action/1``)
                        →  200 {"message": …, "refresh": true}
    GET  /health        200 {"ok": 1, "zones": …}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)
    a schedule ``pass`` (every 15 minutes): for each connected retailer, carries on every run still *Working*, so the
    buyer presses once and the run reads *Done* when it is.

A press reads the run, the site's *First Day of the Week* and time zone (System Settings), the stores (Warehouse) and
tills (POS Profile) and, store after store while its time lasts: deletes the lines this run already has for the store (a
press that stopped mid-store left some), reads the record API's own counts of the *Not today* taps by day and item on
the store's submitted sales (Sale or Order mode, not returns) and on its POS days, the asked items' name and group and
the store's stock of them (Bin), writes one *PP LSR Line* per week and item, and keeps its place on the run (*Stores
worked out*). It says how many stores are left; the pass carries on. Every read and write is the app's own integration
user's (that user's rights, never the pressing user's).

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user), IVN_WORK_SECRET (handed back at
    install as pp_lsr:sub:work), PORT (8080)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_lsr), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
LSR_PREFIX (default PP LSR; IVENDNEXT LSR for the library's app)
LSR_PRESS_STORES   for a test bench only: at most this many stores a press (unset: as many as the press's time allows)

    python3 service/app.py service/.env.local            # the web server
    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``), the clock, the press's checks and the pass are S68's (``samples/s68_daily_flash/service/app.py``,
kit ``main`` ``5302ef07``), with a delete added (the app's own lines only): a defect here is a defect there — report it
on the Partner Programme's board.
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
import urllib.error
import urllib.parse
import urllib.request
import zoneinfo
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import function  # noqa: E402
import lsr  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

SUB = "work"                         # the manifest's extension_subscriptions[].key
BUDGET_S = 7.0                       # the whole press; the retailer waits 10 seconds at most, a cold start first
READ_S = 5.0                         # one read or write, within the budget
SAVE_S = 4.0                         # one save of the run
STORE_FROM = 2.0                     # seconds a store needs left to be started: less, and the press stops there
PASS_READ_S = 30.0                   # one read or write in the scheduled pass, where nobody waits
PASS_SPARE_S = 60.0                  # the pass stops this long before the function's own time is up
READERS = 8                          # reads at once
WRITERS = 6                          # lines written or deleted at once
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (its own default)
# one grouped read per record type and store: the taps by day and item (kit recipes/bulk_reads.md §1–2). The table is
# joined, so each tap is a row; counting the table's own names counts them (the record API refuses `count(*)`: 'Field
# not permitted in query: *', HTTP 417, bench 16 Dec), and the filter on the table's field keeps only sales with a tap
TAP_FIELDS = ["posting_date", "custom_lost_sale.item_code as item_code", "count(`tabLost Sale`.name) as taps"]
TAP_GROUP = "posting_date, item_code"
TAPPED = ["Lost Sale", "item_code", "is", "set"]
# a till sale not booked yet is from a day still open or just closed. Looked for in every sale a chain ever rang, a best-seller
# took over 30 seconds among a million (bench, 30 Dec) and the run never ended; from this many days back it takes under one
NOT_BOOKED, NOT_BOOKED_DAYS = ["consolidated_invoice", "is", "not set"], 14
# the run's totals once it is done; never an alias that is one of the database's own words (LINES is: the customers'
# release passes an alias unquoted, S68's lesson)
TOTAL_FIELDS = ["count(name) as line_count", "sum(times_asked) as tap_count", "sum(no_sale_open) as day_count"]
SETTINGS_FIELDS = ("first_day_of_the_week", "time_zone")
NOT_SET_UP = ("Lost sales is not set up yet: no key from this site has reached it. Ask whoever looks after "
              "iVendNext to check that the app's user has its key and to press Connect again on the app.")
REFUSED = ("Lost sales may not read the sales, POS days, stores or stock, or write the run's lines. Ask whoever looks "
           "after iVendNext to check the app's user and its role.")
CONNECT_AGAIN = " Then press Connect again on the app."    # many retailers: a new key reaches the service only that way
LATE = ("Your iVendNext was slow to answer. The run is Working and carries on by itself within 15 minutes: nothing to "
        "press.")
SLOW = "Your iVendNext was slow to answer, so nothing was worked out yet. Press again in a minute."
DONE_ALREADY = "{0} is done. Make a new run for today's figures; the report keeps each store and week's latest count."
BUSY = "{0} is being worked out right now ({1} of {2} stores so far). Open it again in a few minutes."
NO_STORES = "{0}: no store to work out. Name the stores on the run, then press again."
PASS_FAILED = ("Lost sales could not carry on: your iVendNext answered {0}. It tries again within 15 minutes; if this "
               "stays, ask whoever looks after iVendNext.")
PRESS_HOLD_S = BUDGET_S + 3          # a press holds its run this long, so the pass does not work it at the same time
NO_DAY_TAPS = (" This site keeps no Not today taps with no sale open (its POS days have no lost sales table), so only "
               "the taps on sales are counted.")


class Held(Exception):
    """Another press or the pass is working the run out right now: (its name, stores worked out, stores)."""


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code = code            # the retailer's HTTP status, when it answered one
        self.kind = kind            # the retailer's error type (exc_type), never its message


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


def _kind(e: urllib.error.HTTPError) -> str:
    try:
        kind = json.loads(e.read(64 * 1024) or b"{}").get("exc_type")
    except (OSError, ValueError, http.client.HTTPException, AttributeError):
        return ""
    return kind if isinstance(kind, str) and kind.isidentifier() else ""


class Tenant:
    """The service's only door into iVendNext: the record API, as the integration user."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = 3):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _open(self, method: str, url: str, what: str, body: bytes | None, timeout: float | None) -> dict:
        req = urllib.request.Request(url, data=body, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout or self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise TenantError(f"{method} {what} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None   # the outcome is unknown

    def _url(self, path: str, query: dict | None = None) -> str:
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        return url

    def _data(self, method: str, path: str, body: dict | None = None, query: dict | None = None, kind=dict,
              timeout: float | None = None):
        what = path.split("/")[0]
        try:
            data = self._open(method, self._url(path, query), what,
                              json.dumps(body).encode() if body is not None else None, timeout)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"{method} {what} -> an answer with no data") from None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {what} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str, timeout: float | None = None) -> dict:
        return self._data("GET", f"{doctype}/{name}", timeout=timeout)

    def rows(self, doctype: str, fields: list, filters: list, timeout: float | None = None, group_by: str = "",
             or_filters: list | None = None) -> list:
        query = {"fields": fields, "filters": filters, "limit_page_length": 0}
        if group_by:
            query["group_by"] = group_by
        if or_filters:
            query["or_filters"] = or_filters
        return [r for r in self._data("GET", doctype, query=query, kind=list, timeout=timeout) if isinstance(r, dict)]

    def insert(self, doctype: str, body: dict, timeout: float | None = None) -> dict:
        return self._data("POST", doctype, body, timeout=timeout)

    def update(self, doctype: str, name: str, body: dict, timeout: float | None = None) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body, timeout=timeout)

    def delete(self, doctype: str, name: str, timeout: float | None = None) -> None:
        """One of the app's own records gone (its answer carries no data)."""
        self._open("DELETE", self._url(f"{doctype}/{name}"), doctype, None, timeout)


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


def _late(e: TenantError) -> bool:
    return str(e).endswith("ran out of time")


def together(calls: list, most: int = READERS) -> list:
    """Each call's answer, in order, the calls made side by side; the first failure is raised."""
    if not calls:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(most, len(calls))) as pool:
        return list(pool.map(lambda f: f(), calls))


# S35's (*Call-center orders*), word for word (a test holds them together): a defect there is a defect here
def held_by_tills(rows, items: list, stores: list | None = None) -> list:
    """The reads (calls, each giving {item_code, warehouse, qty} rows) of what a store's tills hold of ``items``: the units on
    the shelf that are no longer for sale. It is the engine's own rule for what a till may still sell (its
    ``get_pos_reserved_qty``), in the record API's list reads, but for one thing: goods sold here and sent from another store are
    taken off that store, whose shelf they are on and whose till alone can hand them over (``target_warehouse`` on the line and on a
    set's part). A till takes them off the store that sold them. Copy it into any app that decides by a store's free stock.

    A till sale holds its units until it is booked (its day's close, or at once), and after that only the lines paid for and
    not collected yet. A till ORDER is not counted here: its Sales Order already reserves it (Bin's ``reserved_qty``). Its
    hand-over (*Delivery*) has left the shelf. A return that is booked has its credit note's name in a field of its own and
    ``consolidated_invoice`` empty, so it is left out by the credit note: read as not booked it would add its units for good.
    A set holds its parts; a part's row does not say how its set was sold, so it is matched to its line.

    ``rows(doctype, fields, filters, group_by="", or_filters=None)`` is the app's list read; ``stores`` None reads every store. A
    list of stores stands in the address twice."""
    line, part = "`tabPOS Invoice Item`", "`tabPacked Item`"
    sale = [["docstatus", "=", 1], ["custom_consolidated_credit_note", "is", "not set"], ["transaction_mode", "!=", "Delivery"]]
    not_booked = [["consolidated_invoice", "is", "not set"], ["POS Invoice Item", "transaction_mode", "!=", "Order"]]
    to_collect = [["consolidated_invoice", "is", "set"], ["POS Invoice Item", "transaction_mode", "=", "FulFillment"],
                  ["POS Invoice Item", "custom_is_fulfillment_delivered", "=", 0],
                  ["POS Invoice Item", "custom_is_fulfillment_returned", "=", 0]]

    def at(child):
        return {"or_filters": [[child, "warehouse", "in", stores], [child, "target_warehouse", "in", stores]]} if stores else {}

    def leaving(got):
        got = [{**r, "warehouse": r.get("sent_from") or r.get("warehouse")} for r in got]
        return [r for r in got if not stores or r["warehouse"] in stores]

    def lines(which):
        return lambda: leaving(rows("POS Invoice", [f"{line}.item_code as item_code", f"{line}.warehouse as warehouse",
                                                    f"sum({line}.stock_qty) as qty", f"{line}.target_warehouse as sent_from"],
                                    sale + which + [["POS Invoice Item", "item_code", "in", items]], **at("POS Invoice Item"),
                                    group_by=f"{line}.item_code, {line}.warehouse, {line}.target_warehouse"))

    def parts(which):
        return lambda: leaving(r for r in rows("POS Invoice", [f"{part}.item_code as item_code", f"{part}.warehouse as warehouse",
                                                               f"{part}.qty as qty", f"{part}.target_warehouse as sent_from",
                                                               f"{part}.parent_detail_docname as of_line", f"{line}.name as line"],
                                               sale + which + [["Packed Item", "item_code", "in", items]], **at("Packed Item"))
                               if r.get("of_line") == r.get("line"))
    return [lines(not_booked), lines(to_collect), parts(not_booked), parts(to_collect)]


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("LSR_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but LSR_PREFIX is not (IVENDNEXT LSR for the App library's app)")
        lsr.use_prefix(prefix or "PP LSR")
        most = str(conf.get("LSR_PRESS_STORES") or "").strip()
        self.press_stores = int(most) if most.isdigit() and int(most) > 0 else None   # a test bench's setting only
        self.tenants, self.now, self.clock = tenants, now, clock
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_WORK_SECRET"])
            self.site = _host(one["IVN_SHOP_URL"])
            self.secret = one["IVN_WORK_SECRET"]
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])

    def retailer(self, site, store=None) -> tuple[str, list[bytes], object | None]:
        """(the retailer's site, the secrets its press may be signed with, newest first, its door: None until it handed
        over a user's key). A site the service does not know has no secrets."""
        if not self.app:
            return (self.site, [self.secret.encode()], self.tenant) if site == self.site else ("", [], None)
        site = shops.site_of(site)
        record = (store or self.store).get(site) if site else None
        secrets = shops.secrets_for(record, f"{self.app}:sub:{SUB}")
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        door = self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None
        return site or "", secrets, door

    def site_now(self, settings: dict) -> datetime.datetime:
        """The site's own date and time (its time zone from System Settings)."""
        return datetime.datetime.fromtimestamp(self.now(), zone_of(settings.get("time_zone") or SITE_DEFAULT_ZONE))

    # ---- one store -------------------------------------------------------------------------------------------------

    def taps(self, door, doctype: str, tills: list, start: str, end: str, t: Clock) -> list:
        """The record API's own count of the store's taps by day and item, on its submitted sales or POS days."""
        filters = [["docstatus", "=", 1], ["pos_profile", "in", tills], ["posting_date", "between", [start, end]], TAPPED]
        if doctype == "POS Invoice":    # a sale at the counter: Sale or Order mode, never a return (it copies its sale's taps)
            filters += [["is_return", "=", 0], ["transaction_mode", "in", lsr.SALE_MODES]]
        return door.rows(doctype, TAP_FIELDS, filters, timeout=t.left(), group_by=TAP_GROUP)

    def work_store(self, door, run: str, store: str, tills: list, start, end, first: int, t: Clock) -> tuple[int, bool]:
        """(the lines written for ``store``, whether the site has no taps on its POS days). Every line of the store in
        the run's weeks is deleted first, whatever run made it: the store, week and item read once, the latest run's
        count, and a store worked out again is never counted twice."""
        weeks = [lsr.week_of(start, first).isoformat(), lsr.week_of(end, first).isoformat()]
        old = door.rows(lsr.LINE, ["name"], [["store", "=", store], ["week", "between", weeks]], timeout=t.left())
        together([lambda n=r["name"]: door.delete(lsr.LINE, n, timeout=t.left()) for r in old if r.get("name")], WRITERS)
        if not tills:                   # a store no till sells from has no taps
            return 0, False
        s, e = start.isoformat(), end.isoformat()
        no_day = False

        def days():
            nonlocal no_day
            try:
                return self.taps(door, "POS Opening Entry", tills, s, e, t)
            except TenantError as err:
                # a site whose POS days have no lost sales table: the record API cannot follow the field (on v16 an
                # AttributeError, HTTP 500, probed on the bench 16 Dec; a validation error, 417, elsewhere)
                if err.code != 417 and err.kind != "AttributeError":
                    raise
                no_day = True
                return []

        sales, day_rows = together([lambda: self.taps(door, "POS Invoice", tills, s, e, t), days])
        counts = lsr.count(sales, day_rows, first, start, end)
        items = sorted({item for _, item in counts})
        parts = lsr.chunks(items)
        lately = ["posting_date", ">=", (datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc).date()
                                         - datetime.timedelta(days=NOT_BOOKED_DAYS)).isoformat()]

        def till_rows(doctype, fields, filters, **more):
            return door.rows(doctype, fields, filters + ([lately] if NOT_BOOKED in filters else []), timeout=t.left(), **more)

        got = together([lambda c=c: door.rows("Item", ["name", "item_name", "item_group"], [["name", "in", c]],
                                               timeout=t.left()) for c in parts]
                       + [lambda c=c: door.rows("Bin", ["item_code", "actual_qty", "reserved_stock", "ordered_qty", "indented_qty"],
                                                [["warehouse", "=", store], ["item_code", "in", c]], timeout=t.left())
                          for c in parts]
                       + [read for c in parts for read in held_by_tills(till_rows, c, [store])])
        item_rows, bins, sold = ([r for part in some for r in part] for some in (
            got[:len(parts)], got[len(parts):2 * len(parts)], got[2 * len(parts):]))
        new = lsr.lines(run, store, counts, item_rows, bins, sold)
        together([lambda b=b: door.insert(lsr.LINE, b, timeout=t.left()) for b in new], WRITERS)
        return len(new), no_day

    # ---- one run ---------------------------------------------------------------------------------------------------

    def work(self, door, name: str, t: Clock, press: bool = True) -> tuple[str, str]:
        """(what happened, its level): the run worked out store after store while ``t`` lasts, or why not."""
        doc = door.doc(lsr.RUN, name, timeout=t.left())
        status = doc.get("status") or lsr.DRAFT
        if status == lsr.DONE:
            return DONE_ALREADY.format(name), "warning"
        stores = [lsr._text(r.get("store")) for r in doc.get("stores") or [] if isinstance(r, dict)]
        stores = [s for s in stores if s]
        done = int(lsr._num(doc.get("stores_worked"))) if status == lsr.WORKING else 0
        settings, profiles, warehouses = together([
            lambda: door.doc("System Settings", "System Settings", timeout=t.left()),
            lambda: door.rows("POS Profile", ["name", "warehouse", "disabled"], [], timeout=t.left()),
            # every field, so a site whose stores have no retail-store mark still answers (S68's lesson: naming a field a
            # record type lacks is refused with 417, the wildcard never is)
            lambda: door.rows("Warehouse", ["*"], [["is_group", "=", 0]], timeout=t.left()) if not stores else []])
        now = self.site_now(settings or {})
        stamp = now.strftime("%Y-%m-%d %H:%M:%S")
        if str(doc.get("working_until") or "")[:19] > stamp:     # another press or the pass is on it
            raise Held(name, done, len(stores))
        first = lsr.first_weekday((settings or {}).get("first_day_of_the_week"))
        span = lsr.period(doc, now.date(), first)
        if isinstance(span, str):
            return span, "warning"
        start, end = span
        start_up = {}
        if status != lsr.WORKING:      # the first press fixes the period and the stores, so later presses work the same
            if not stores:
                stores = lsr.stores_of(warehouses, profiles)
                start_up["stores"] = [{"store": s} for s in stores]
            if not stores:
                return NO_STORES.format(name), "warning"
            start_up.update(from_date=start.isoformat(), to_date=end.isoformat(), status=lsr.WORKING, stores_worked=0,
                            what_happened=lsr.left_words(0, len(stores)))
        # the press or the pass holds the run while it works, so another one meanwhile does not double it
        hold = PRESS_HOLD_S if press else min(t.rest(), 900)
        start_up["working_until"] = (now + datetime.timedelta(seconds=hold)).strftime("%Y-%m-%d %H:%M:%S")
        door.update(lsr.RUN, name, start_up, timeout=t.left(SAVE_S))
        no_day, worked = False, 0
        for i in range(done, len(stores)):
            if press and self.press_stores and worked >= self.press_stores:
                break
            if t.rest() < STORE_FROM:
                break
            try:
                _, none = self.work_store(door, name, stores[i], lsr.tills_of(stores[i], profiles), start, end, first, t)
                no_day = no_day or none
                done, worked = i + 1, worked + 1
                door.update(lsr.RUN, name, {"stores_worked": done, "what_happened": lsr.left_words(done, len(stores))
                                            + (NO_DAY_TAPS if no_day else "")}, timeout=t.left(SAVE_S))
            except TenantError as e:
                if not _late(e):
                    raise
                done = i                 # this store is worked out again from its start next time
                break
        note = NO_DAY_TAPS if no_day else ""
        if done < len(stores):
            if t.rest() > 1:           # let go: the pass, or the buyer's next press, carries on at once
                door.update(lsr.RUN, name, {"working_until": None}, timeout=t.left(SAVE_S))
            if press and not worked:   # the site was slow before the first store: the pass carries on
                return LATE, "warning"
            return lsr.left_words(done, len(stores)) + note, "success"
        try:
            (totals,) = door.rows(lsr.LINE, TOTAL_FIELDS, [["run", "=", name]], timeout=t.left()) or [{}]
            words = lsr.done_words(len(stores), totals, start, end) + note
            door.update(lsr.RUN, name, {"status": lsr.DONE, "stores_worked": len(stores), "what_happened": words,
                                        "worked_out_at": stamp, "working_until": None}, timeout=t.left(SAVE_S))
        except TenantError as e:       # every store is worked out: the next pass only marks it Done
            if not _late(e):
                raise
            return (LATE, "warning") if press else (lsr.left_words(done, len(stores)), "success")
        return words, "success"

    # ---- the press -------------------------------------------------------------------------------------------------

    def press(self, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site, secrets, door = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(lsr.verify(ts, sig, raw, s.decode()) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the extension point itself does not run
            return testcall.answer(SUB)
        try:
            name, _user = lsr.run_of_press(json.loads(raw))
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if door is None:
            return 200, lsr.message(NOT_SET_UP, "warning")
        try:
            return 200, lsr.message(*self.work(door, name, Clock(BUDGET_S, READ_S, self.clock)))
        except Held as h:
            return 200, lsr.message(BUSY.format(*h.args), "warning")
        except TenantError as e:
            if e.code in (401, 403):    # the retailer refused the app's user: say so
                return 200, lsr.message(REFUSED + (CONNECT_AGAIN if self.app else ""), "warning")
            if e.code == 404:
                return 200, lsr.message(f"{name} was not found.", "warning")
            if _late(e):                # before the run was started or held: nothing was worked out
                return 200, lsr.message(SLOW, "warning")
            # the retailer tells the user "did not answer in time. Check the record before you try again"
            return 502, {"error": str(e)}

    # ---- the scheduled pass ----------------------------------------------------------------------------------------

    def pass_site(self, door, t: Clock) -> dict:
        """Every run still Working carried on, while the pass's time lasts; a run held by a press is left to it."""
        out = {"worked": 0, "done": 0, "held": 0, "failed": 0}
        for r in door.rows(lsr.RUN, ["name"], [["status", "=", lsr.WORKING]], timeout=t.left()):
            if t.rest() < STORE_FROM:
                break
            why = ""
            try:
                what, level = self.work(door, r["name"], t, press=False)
                if level != "warning":
                    out["done" if what.startswith("Done") else "worked"] += 1
                    continue
                why = what              # the run's own fault, in the press's words
            except Held:
                out["held"] += 1
                continue
            except TenantError as e:
                if _late(e) or e.code == 404:       # the pass's time is up, or the run is gone: nothing to say on it
                    out["failed"] += 1
                    print(json.dumps({"pass_failed": r.get("name"), "error": str(e)}), flush=True)
                    continue
                why = REFUSED + (CONNECT_AGAIN if self.app else "") if e.code in (401, 403) else PASS_FAILED.format(e)
            out["failed"] += 1
            print(json.dumps({"pass_failed": r.get("name"), "why": why[:200]}), flush=True)
            try:                        # said on the run, as the press says it, for the buyer who opens it
                door.update(lsr.RUN, r["name"], {"what_happened": why, "working_until": None}, timeout=t.left(SAVE_S))
            except TenantError:
                pass
        return out

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        t = Clock(max(seconds - PASS_SPARE_S, 1.0), PASS_READ_S, self.clock)
        claimed = function.Claimed(self.store, seconds) if self.app else None
        sites = claimed.sites() if claimed else [self.site]
        for i, site in enumerate(sites):
            try:
                _, _, door = self.retailer(site, claimed) if self.app else self.retailer(site)
                # each retailer its share of what is left, so one large run never leaves a later retailer no time
                share = Clock(max(t.rest() / (len(sites) - i), 1.0), PASS_READ_S, self.clock)
                out[site] = self.pass_site(door, share) if door else {"state": "not_set_up"}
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
        if path == "/lsr/work":
            return _json(*self.press(headers, raw))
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
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_WORK_SECRET"))):
        raise SystemExit("set IVN_SHOP_URL, IVN_SHOP_KEY and IVN_WORK_SECRET (one retailer), or IVN_LIBRARY_APP with a "
                         "store (many retailers): the app does not start without a way to check a press")
    svc = Service(conf)
    if once:                                          # one pass, as the hosting's schedule runs it
        svc.pass_all()
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": lsr.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
