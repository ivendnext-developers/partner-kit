#!/usr/bin/env python3
"""S79 — *Customer segments*: the service that works out each customer's activity, keeps each active segment's
members and answers Count (standard library only).

    a schedule ``pass`` (hourly): for each connected retailer,
                        the night's work, from 02:00 on the site's clock once a day (``seg.night_due``): reads the till's
                        sales and returns of the last 90 and 365 days grouped by customer and till (never a store's walk-in
                        customer), every customer's group, disabled tick and change time, on an updated site each loyalty
                        member's level and the day their next points expire (``loyalty``), the activity rows and every
                        segment's members; writes only the activity rows that changed (``seg.plan_activity``), deletes an
                        erased customer's activity and memberships, and saves again a member whose customer changed
                        (``seg.plan_refresh``), and takes a customer who withdrew consent off a Paused segment that
                        asks for it (``seg.plan_withdrawn``); marks the night done on the settings record when nothing
                        is left;
                        every pass: each Active segment's members kept equal to the activity rows its conditions filter
                        (and, where it names one, the customers who gave consent in the Consent app); a segment taken
                        back to Draft loses its members; a *What they buy* too large for a press is finished. Writes stop
                        before the pass's time is up; the next pass goes on.
    POST /seg/count     the retailer's signed press of *Count* on one segment (``desk_action/1``): one filtered count
    POST /seg/buys      the retailer's signed press of *What they buy*: the segment's customers' sales at the tills of the
                        store picked, added up by item group, written on the site and opened
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

Every read and write is made with the app's own integration user's key (that user's rights): read on POS Invoice, POS
Profile, Warehouse, Customer and System Settings, the Consent app's purposes and consents once the retailer gives the app's role
Read on them, the Loyalty Journal, Loyalty Level and Loyalty Setup, and the app's own records. It reads per-customer
counts and net totals, the days of the sales of a customer whose last visit was an order cancelled whole, and each
loyalty member's tick, program, level and points by expiry day, by customer ID (on a site that names customers by their
name, the ID is the name); and, for *What they buy*, net totals by item group. It never asks for a phone, an e-mail, an
item or a sale line by itself: the members' names and phones are fetched by the retailer's own site, whose answer to a
member written brings them back, and ``insert`` and ``update`` drop it. Nothing it reads is kept here after the pass or
the press.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user), IVN_COUNT_SECRET and IVN_BUYS_SECRET
    (handed back at install as pp_seg:sub:count and pp_seg:sub:buys)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_seg), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
SEG_PREFIX (default PP SEG; IVENDNEXT SEG for the library's app)
SEG_CONSENT_PREFIX (default IVENDNEXT CNS, the App library's Consent; PP CNS for the kit's sample S69)

    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
    python3 service/app.py service/.env.local            # the web server (health, Count and the handshake)
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``) and the pass are S78's (``samples/s78_repeat_reminders/service/app.py``), the press S74's
(``samples/s74_lost_sales/service/app.py``), kit ``main`` 2026-12-16: a defect here is a defect there — report it on
the Partner Programme's board.
"""

from __future__ import annotations

import concurrent.futures
import datetime
import http.client
import itertools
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
import oneshop  # noqa: E402
import seg  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

COUNT, BUYS = "count", "buys"        # the manifest's extension_subscriptions[].key
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (S71's)
READ_S = 30.0                        # one read in the pass, where nobody waits
PRESS_READ_S = 3.0                   # one read in a press: the retailer waits 10 seconds at most, a cold start first
PASS_SPARE_S = 60.0                  # the pass stops writing this long before the function's own time is up
READERS = 8                          # reads at once
WRITERS = 4                          # record writes at once
NAMES_BYTES = 1500                   # the names in one read's filter, as its address carries them: a site refuses a
                                     # request line over 4,094 bytes, and one letter of a non-Latin name takes 8
NAMES_A_READ = 1000                  # customers named in one read of sales or points: they go in the request's body
ADDING_S = 4.5                       # *What they buy* starts no new read this long after the press; the pass finishes it
PAGE = int(os.environ.get("SEG_PAGE") or 5000)   # rows in one page of a long read (SEG_PAGE: a test bench only)
NOT_SET_UP = ("Customer segments is not set up yet: no key from this site has reached it. Ask whoever looks after "
              "iVendNext to check that the app's user has its key and to press Connect again on the app.")
REFUSED = ("Customer segments may not read the records it needs. Ask whoever looks after iVendNext to check the "
           "app's user and its role.")
SLOW = "Your iVendNext was slow to answer, so nothing was counted. Press again in a minute."
CONSENT_UNREAD = ("Consent could not be read ({0}): the members were left as they were. Ask whoever looks after iVendNext "
                  "to install Consent and give the app's role Read on Consent and Consent purpose.")
NO_PURPOSE = ("Consent has no purpose {0!r}: the members were left as they were. Type it as Consent purpose names it, then "
              "save.")
NOT_TAKEN_OFF = ("Some customers without that consent could not be taken off this list: the next night tries again. Do not send "
                 "to it before then.")
LOYALTY_UNREAD = ("The loyalty records could not be read ({0}): lists with a loyalty condition stay as they were. Give the app's role "
                  "Read on Loyalty Journal, Loyalty Level and Loyalty Setup.")
LOYALTY_WAIT = "Levels and points are still being worked out for the first time: look again in an hour."
NOBODY = "No customer is on {0} now, so there is nothing to add up."
NOT_YET = "{0} gets its members within the hour: press again then."
NO_TILL = "No till sells at {0}. Pick a store, or a group of stores."
WORKING = "This takes longer than one press. It is finished within the hour: find it then under What they buy in the side menu."
EARLIER = "This is the answer worked out today at {0}: adding it up again takes longer than one press."
NO_CHANNEL = "Name the channel the customers gave consent on: the members were left as they were."


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code = code            # the retailer's HTTP status, when it answered one
        self.kind = kind            # the retailer's error type (exc_type), never its message


class TooLong(Exception):
    """*What they buy* did not fit in the press's time."""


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

    def __init__(self, base: str, key: str, secret: str, timeout: float = READ_S):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _open(self, method: str, url: str, what: str, body: bytes | None) -> dict:
        req = urllib.request.Request(url, data=body, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise TenantError(f"{method} {what} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None

    def _url(self, path: str, query: dict | None = None) -> str:
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        return url

    def _data(self, method: str, path: str, body: dict | None = None, query: dict | None = None, kind=dict):
        what = path.split("/")[0]
        try:
            data = self._open(method, self._url(path, query), what,
                              json.dumps(body).encode() if body is not None else None)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"{method} {what} -> an answer with no data") from None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {what} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str) -> dict:
        return self._data("GET", f"{doctype}/{name}")

    def rows(self, doctype: str, fields: list, filters: list, order_by: str = "", limit: int = 0,
             group_by: str = "", start: int = 0, named: bool = False) -> list:
        """``named``: the filters name customers, so the question goes in the request's body: no list of names is too long
        for it, and none is in an address a log keeps (S36's ``_get``). Each list in it is JSON text, as in an address:
        release 26.12.0 answers a bare one with HTTP 500."""
        query = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if order_by:
            query["order_by"] = order_by
        if group_by:
            query["group_by"] = group_by
        if start:
            query["limit_start"] = start
        asked = {"body": {k: json.dumps(v) if isinstance(v, list) else v for k, v in query.items()}} if named else {"query": query}
        return [r for r in self._data("GET", doctype, kind=list, **asked) if isinstance(r, dict)]

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body)

    def delete(self, doctype: str, name: str) -> None:
        self._open("DELETE", self._url(f"{doctype}/{name}"), doctype, None)


def tenant_of(url: str, key: str, timeout: float = READ_S) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret, timeout)


def together(calls: list, most: int = READERS) -> list:
    """Each call's answer, in order, the calls made side by side; the first failure is raised."""
    if not calls:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(most, len(calls)))) as pool:
        return list(pool.map(lambda f: f(), calls))


def paged(read) -> list:
    """Every row of a long read, PAGE rows at a time (``read(start)`` reads one page)."""
    out, start = [], 0
    while True:
        page = read(start)
        out += page
        if len(page) < PAGE:
            return out
        start += PAGE


def parts(names) -> list:
    """The names, sorted, in lists of at most NAMES_BYTES in an address (S77's rule)."""
    out, room = [], 0
    for n in sorted({n for n in names if n}):
        size = len(urllib.parse.quote_plus(json.dumps(n))) + 4          # and the comma before it
        if not out or size > room:
            out.append([])
            room = NAMES_BYTES
        out[-1].append(n)
        room -= size
    return out


def by_name(names) -> list:
    """The names, sorted, in lists of at most NAMES_A_READ."""
    names = sorted({n for n in names if n})
    return [names[i:i + NAMES_A_READ] for i in range(0, len(names), NAMES_A_READ)]


def in_parts(filters: list) -> list:
    """The same conditions as one read or several that share no row: each list of names cut to an address's length."""
    return [list(c) for c in itertools.product(*[[[f[0], "in", p] for p in parts(f[2])] if f[1] == "in" else [f] for f in filters])]


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("SEG_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but SEG_PREFIX is not (IVENDNEXT SEG for the App library's app)")
        seg.use_prefix(prefix or "PP SEG")
        self.consent = (conf.get("SEG_CONSENT_PREFIX") or "IVENDNEXT CNS").strip().upper()
        self.tenants, self.now, self.clock = tenants, now, clock
        self.zone = datetime.timezone.utc     # the site's time zone, read at the start of each retailer's pass
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_COUNT_SECRET"])
            self.site = (urllib.parse.urlsplit(one["IVN_SHOP_URL"]).netloc or "").lower()
            self.secrets = {COUNT: one["IVN_COUNT_SECRET"], BUYS: (conf.get("IVN_BUYS_SECRET") or "").strip()}
            self.url, self.key = one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"]
            self.tenant = tenant

    def door(self, site, store=None, timeout: float = READ_S):
        """The retailer's door: None until its site handed over the app's user's key."""
        if not self.app:
            return (self.tenant or self.tenants(self.url, self.key, timeout)) if site == self.site else None
        record = (store or self.store).get(site)
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return self.tenants(record["url"], record["secrets"][users[0]], timeout) if record and users else None

    def local(self, door) -> datetime.datetime:
        """The site's own clock (its time zone in System Settings), else UTC."""
        zone = datetime.timezone.utc
        try:
            name = (door.doc("System Settings", "System Settings") or {}).get("time_zone") or SITE_DEFAULT_ZONE
            zone = zoneinfo.ZoneInfo(name)
        except (TenantError, zoneinfo.ZoneInfoNotFoundError, ValueError):
            zone = datetime.timezone.utc
        return datetime.datetime.fromtimestamp(self.now(), zone)

    # ---- writes, within the pass's time --------------------------------------------------------------------------

    def run(self, calls: list, until: float, first_alone: bool = False) -> tuple[list, int]:
        """(each answer, in order, of the calls made; how many were left for the next pass). Side by side, a few at a
        time, stopping at ``until`` (this service's clock). New records start with one made alone: a site's naming
        series has no counter row before its first record, and two first inserts at once collide on making it (S78)."""
        done, i = [], 0
        if first_alone and calls and self.clock() < until:
            done.append(calls[0]())
            i = 1
        while i < len(calls) and self.clock() < until:
            done += together(calls[i:i + WRITERS * 5], WRITERS)
            i += WRITERS * 5
        return done, len(calls) - len(done)

    @staticmethod
    def _call(fn, *args):
        """One write: True when it was made, False (logged) when the retailer refused it."""
        def go():
            try:
                fn(*args)
                return True
            except TenantError as e:
                print(json.dumps({"write_failed": args[0], "error": str(e)}), flush=True)
                return False
        return go

    def writes(self, door, doctype: str, deletes: list, updates: list, inserts: list, until: float, out: dict,
               kind: str) -> int:
        """Deletes, then updates, then inserts; counted in ``out``. How many were left for the next pass."""
        left = 0
        for verb, calls, alone in (("deleted", [self._call(door.delete, doctype, n) for n in deletes], False),
                                   ("changed", [self._call(door.update, doctype, n, c) for n, c in updates], False),
                                   ("made", [self._call(door.insert, doctype, b) for b in inserts], True)):
            got, rest = self.run(calls, until, alone)
            out[f"{kind}_{verb}"] = out.get(f"{kind}_{verb}", 0) + sum(got)
            out["failed"] = out.get("failed", 0) + len(got) - sum(got)
            left += rest
        return left

    # ---- the night's work ----------------------------------------------------------------------------------------

    @staticmethod
    def store_walk_ins(door) -> set:
        """The customer the till puts on a sale nobody is named on: the *Cash Customer* of the store's Warehouse. None on a
        site whose app has no *Read* on Warehouse yet (not updated to 0.3.0): the tills' own customers are then all there is."""
        try:
            return {r["custom_cash_customer"] for r in door.rows("Warehouse", ["custom_cash_customer"],
                                                                 [["custom_cash_customer", "is", "set"]])}
        except TenantError as e:
            if e.code != 403:
                raise
            return set()

    def loyalty(self, door, customers: dict, rows: list, today: datetime.date) -> dict:
        """{loyalty member: their level and the last day the till takes their next points to expire}. A level the retailer
        renamed is on the customer by its old name until their next points: the activity's own link moved with it, and a
        member with no activity yet gets the level their points reach, as the till will give it."""
        members = {n: c for n, c in customers.items() if seg.tick(c.get("custom_loyalty_member")) and not seg.tick(c.get("disabled"))}
        levels, programs = together([
            lambda: door.rows("Loyalty Level", ["name", "loyalty_program", "minimum_value_to_attain_this_level"], []),
            lambda: door.rows("Loyalty Setup", ["name", "points_expiry_override_allowed",
                                                "grace_period_allowed_for_points_expiry_date_override"], [])])
        known, was, out, lost = {x["name"] for x in levels}, {r.get("customer"): r.get("loyalty_level") for r in rows}, {}, set()
        for n, c in members.items():
            level = c.get("custom_current_level") or None
            if level and level not in known:
                level = was.get(n) if was.get(n) in known else None
                lost |= set() if level else {n}
            out[n] = {"loyalty_level": level, "points_expire_on": None}

        def points(program, names):
            grace = seg.grace_of(program)
            mine = [["loyalty_program", "=", program["name"]], ["loyalty_points", "!=", 0]]
            live = [*mine, ["expiry_date", ">=", (today - datetime.timedelta(days=grace)).isoformat()]]
            first = door.rows("Loyalty Journal", ["customer", "min(expiry_date) as first_day", "min(loyalty_points) as smallest"],
                              [*live, ["customer", "in", names]], group_by="customer", named=True)
            ends = {r["customer"]: r["first_day"] for r in first if str(r.get("first_day") or seg.NEVER) < seg.NEVER}
            spent = [r["customer"] for r in first if r["customer"] in ends and seg.num(r.get("smallest")) < 0]
            lots: dict = {n: [] for n in spent}
            for r in door.rows("Loyalty Journal", ["customer", "expiry_date", "sum(loyalty_points) as points_left"],
                               [*live, ["customer", "in", spent]], group_by="customer, expiry_date", named=True) if spent else []:
                lots[r["customer"]].append((r["expiry_date"], r["points_left"]))
            ends.update({n: seg.next_to_expire(x) for n, x in lots.items()})
            for n, day in ends.items():
                out[n]["points_expire_on"] = seg.last_day(day, grace)
            old = [n for n in names if n in lost]
            if old:
                held = {r["customer"]: r["points_held"] for r in door.rows(
                    "Loyalty Journal", ["customer", "sum(loyalty_points) as points_held"],
                    [*mine, ["expiry_date", ">=", today.isoformat()], ["customer", "in", old]], group_by="customer", named=True)}
                for n in old:
                    out[n]["loyalty_level"] = seg.level_by_points(held.get(n), [x for x in levels if x.get("loyalty_program") == program["name"]])

        together([lambda p=p, names=names: points(p, names) for p in programs
                  for names in by_name(n for n, c in members.items() if c.get("custom_loyaltyprogram") == p["name"])], WRITERS)
        return out

    def night(self, door, today: datetime.date, until: float, out: dict, settings: dict) -> None:
        tills = door.rows("POS Profile", ["name", "customer", "warehouse"], [])
        walk_ins = sorted({t["customer"] for t in tills if t.get("customer")} | self.store_walk_ins(door))
        store_of = {t["name"]: t.get("warehouse") for t in tills if t.get("name")}
        # the site leaves the walk-ins out while their names fit in the address; a chain with more has them dropped below
        outside = [["customer", "not in", walk_ins]] if len(parts(walk_ins)) == 1 else []
        since_of = {d: (today - datetime.timedelta(days=d)).isoformat() for d in seg.WINDOWS}

        def sales(days, ret):
            flt = [["docstatus", "=", 1], ["customer", "is", "set"], ["posting_date", ">", since_of[days]]] + outside
            if ret:
                flt += [["is_return", "=", 1]]
                return lambda: paged(lambda s: door.rows("POS Invoice", seg.RETURN_FIELDS, flt, "customer asc", PAGE,
                                                         "customer", s))
            flt += [["is_return", "=", 0], ["transaction_mode", "in", seg.SALE_MODES]]
            return lambda: paged(lambda s: door.rows("POS Invoice", seg.SALE_FIELDS, flt,
                                                     "customer asc, pos_profile asc", PAGE, "customer, pos_profile", s))

        def every(doctype, fields):
            return lambda: paged(lambda s: door.rows(doctype, fields, [], "name asc", PAGE, "", s))

        def changes():                              # the orders that replace another (or were made from a quotation)
            flt = [["docstatus", "=", 1], ["is_return", "=", 0], ["transaction_mode", "=", "Order"],
                   [seg.PREVIOUS, "is", "set"], ["posting_date", ">", since_of[max(seg.WINDOWS)]]]
            return paged(lambda s: door.rows("POS Invoice", [seg.PREVIOUS], flt, "name asc", PAGE, "", s))

        def cancels():                              # an order's cancel is a return in the mode Order that names it
            flt = [["docstatus", "=", 1], ["is_return", "=", 1], ["transaction_mode", "=", "Order"],
                   ["return_against", "is", "set"], ["posting_date", ">", since_of[max(seg.WINDOWS)]]]
            return paged(lambda s: door.rows("POS Invoice", seg.CANCEL_FIELDS, flt, "name asc", PAGE, "", s))

        ours = seg.updated(settings)
        reads = together([sales(d, False) for d in seg.WINDOWS] + [sales(d, True) for d in seg.WINDOWS] + [
            every("Customer", seg.CUSTOMER_FIELDS + (seg.MEMBER_OF if ours else [])),
            every(seg.ACTIVITY, seg.ACTIVITY_FIELDS + (seg.LOYALTY_FIELDS if ours else [])),
            every(seg.MEMBER, seg.MEMBER_FIELDS + (["points_expire_on"] if ours else [])), changes, cancels])
        n = len(seg.WINDOWS)
        members = reads[2 * n + 2]
        changed, back = {r.get(seg.PREVIOUS) for r in reads[2 * n + 3]}, reads[2 * n + 4]
        flt = [["docstatus", "=", 1], ["is_return", "=", 0], ["transaction_mode", "in", seg.SALE_MODES]]
        orders = [r for rows in together([lambda p=p: door.rows("POS Invoice", seg.ORDER_FIELDS, [["name", "in", p]] + flt)
                                          for p in parts(changed | {r.get("return_against") for r in back})]) for r in rows]
        void = [o for o in seg.cancelled(orders, back) if o["name"] not in changed]
        off = [o for o in orders if o["name"] in changed] + void
        gone_orders = {o["name"] for o in off}
        worked = seg.activity({d: rows + seg.taken_off(off, since_of[d]) for d, rows in zip(seg.WINDOWS, reads[:n])},
                              {d: rows + seg.cancels_off(back, gone_orders, since_of[d])
                               for d, rows in zip(seg.WINDOWS, reads[n:2 * n])}, store_of)
        customers = {c["name"]: c for c in reads[2 * n] if c.get("name")}
        for w in walk_ins:                          # one with activity or on a list leaves both: a customer not looked for
            customers.pop(w, None)
        asked = seg.in_doubt(worked, void)
        seen = [r for rows in together([lambda p=p: paged(lambda s: door.rows(
            "POS Invoice", seg.SEEN_FIELDS, [["customer", "in", p]] + flt, "name asc", PAGE, "", s, named=True))
            for p in parts(asked)]) for r in rows]
        older = seg.seen_again(worked, asked, seen, gone_orders, since_of[max(seg.WINDOWS)])
        loyal, unread_loyalty = None, ""
        if ours:
            try:
                loyal = self.loyalty(door, customers, reads[2 * n + 1], today)
            except TenantError as e:
                if e.code not in (403, 404, 417):       # slow or down: the next pass asks again
                    raise
                unread_loyalty = LOYALTY_UNREAD.format(e.code)
        inserts, updates, deletes, kept = seg.plan_activity(worked, reads[2 * n + 1], customers, today, older, loyal)
        left = self.writes(door, seg.ACTIVITY, deletes, [], [], until, out, "activity")
        left += out["failed"]                       # a row that could not go is asked for again at the next pass, or ``keep`` lists it
        left += self.writes(door, seg.ACTIVITY, [], updates, inserts, until, out, "activity")
        gone, saves = seg.plan_refresh(members, customers, kept, loyal)
        held, lost, unread = self.held(door, members)
        gone, failed = sorted({*gone, *lost}), out.get("failed", 0)
        left += self.writes(door, seg.MEMBER, gone, [(m, c) for m, c in saves if m not in lost], [], until, out, "members")
        for doc, note in held if not left else []:
            own = {m["name"] for m in members if m.get("segment") == doc["name"]}
            if own & lost and out["failed"] > failed:
                note = NOT_TAKEN_OFF
            self.mark(door, doc, len(own - set(gone)), 0, note, out, moved=bool(own & set(gone)))
        left += unread
        mark = {"customers": len(kept), "still_to_write": left}
        if not left:
            mark["worked_out_on"] = today.isoformat()
            mark.update({"loyalty_read": int(loyal is not None), "loyalty_note": unread_loyalty} if ours else {})
        door.update(seg.SETTINGS, seg.SETTINGS, mark)
        settings.update(mark)
        out["night"] = "done" if not left else f"{left} still to write"

    def held(self, door, members: list) -> tuple[list, set, int]:
        """The segments whose list is kept (Paused, or at a step the retailer added: never Active or Draft): ([(the
        segment, why the consent it asks for could not be read)], the members whose consent is not given, how many
        segments the next pass must ask again for because the site was slow). Each purpose and channel is read once."""
        out, lost, answers = [], set(), {}
        for doc in door.rows(seg.SEGMENT, seg.HELD_FIELDS, [["workflow_state", "not in", [seg.ACTIVE, seg.DRAFT]]], "name asc"):
            asked = (doc.get("consent_purpose"), doc.get("consent_channel"))
            if asked not in answers:
                try:
                    answers[asked] = self.consenting(door, doc, again=True)
                except TenantError as e:
                    print(json.dumps({"consent_unread": doc["name"], "error": str(e)}), flush=True)
                    answers[asked] = None
            if answers[asked] is None:
                continue
            yes, note = answers[asked]
            lost |= set() if note else seg.plan_withdrawn(members, doc["name"], yes)
            out.append((doc, note))
        return out, lost, sum(a is None for a in answers.values())

    # ---- the members ---------------------------------------------------------------------------------------------

    def consenting(self, door, doc: dict, again: bool = False) -> tuple[set | None, str]:
        """(the customers who gave the consent the segment asks for, None for everyone; why it could not be read). With
        ``again``, a site that was slow or down is raised, for a caller that can ask again."""
        purpose = (doc.get("consent_purpose") or "").strip()
        channel = (doc.get("consent_channel") or "").strip()
        if not purpose:
            return None, ""
        if not channel:
            return None, NO_CHANNEL
        try:
            found = door.rows(f"{self.consent} Purpose", ["name", "needs_no_consent"], [["name", "=", purpose]])
            flt = [["purpose", "=", purpose], ["channel", "=", channel]]
            rows = [] if not found or str(found[0].get("needs_no_consent")) == "1" else paged(
                lambda s: door.rows(f"{self.consent} Consent", ["customer", "channel", "status"], flt,
                                    "customer asc, modified desc", PAGE, "", s))
        except TenantError as e:                # Consent not installed, or the app's role not given Read on it
            if again and (e.code is None or e.code >= 500):
                raise
            return None, CONSENT_UNREAD.format(e.code or e.kind or "no answer")
        return (seg.consented(found[0], rows), "") if found else (None, NO_PURPOSE.format(purpose))

    @staticmethod
    def members_of(door, name: str) -> list:
        return paged(lambda s: door.rows(seg.MEMBER, ["name", "customer"], [["segment", "=", name]], "name asc", PAGE, "", s))

    @staticmethod
    def loyalty_wait(settings: dict) -> str:
        """Why the activity has no loyalty figures to go by on an updated site; blank when it has them."""
        return "" if not seg.updated(settings) or seg.tick(settings["loyalty_read"]) else settings.get("loyalty_note") or LOYALTY_WAIT

    def keep(self, door, name: str, today: datetime.date, until: float, out: dict, settings: dict) -> None:
        """One Active segment's members kept equal to the customers who fit; one with a loyalty condition is left as it is
        while the loyalty records are not read, but for a customer without the consent it asks for."""
        doc, wait = door.doc(seg.SEGMENT, name), self.loyalty_wait(settings)
        if wait and seg.asks_loyalty(doc):
            yes, unread = self.consenting(door, doc)
            have = [] if yes is None else self.members_of(door, name)
            gone = [] if unread else [m["name"] for m in have if m["customer"] not in (yes or ())]
            self.writes(door, seg.MEMBER, gone, [], [], until, out, "members")
            self.mark(door, doc, int(doc.get("size_now") or 0) - len(gone), int(doc.get("still_to_come") or 0), wait, out, moved=bool(gone))
            return
        day = ["points_expire_on"] if seg.updated(settings) else []        # on the member too: the day a letter to them names
        fits = {r["customer"]: {k: r.get(k) for k in day} for flt in in_parts(seg.filters_of(doc, today)) for r in paged(
            lambda s: door.rows(seg.ACTIVITY, ["customer", *day], flt, "name asc", PAGE, "", s)) if r.get("customer")}
        want = set(fits)
        yes, note = self.consenting(door, doc)
        want = want if yes is None else want & yes
        if note:
            self.mark(door, doc, int(doc.get("size_now") or 0), int(doc.get("still_to_come") or 0), note, out)
            return
        have = self.members_of(door, name)
        adds, drops = seg.plan_members(want, have)
        left = self.writes(door, seg.MEMBER, drops, [], [{"segment": name, "customer": c, **fits[c]} for c in adds], until, out,
                           "members")
        self.mark(door, doc, len(want), left, "", out, moved=bool(adds or drops))

    def empty(self, door, name: str, until: float, out: dict) -> None:
        """A segment back in Draft: its members go, so it can be deleted."""
        have = door.rows(seg.MEMBER, ["name"], [["segment", "=", name]], "name asc", PAGE)
        if have:
            left = self.writes(door, seg.MEMBER, [m["name"] for m in have], [], [], until, out, "members")
            doc = door.doc(seg.SEGMENT, name)
            self.mark(door, doc, left, left, "", out, moved=True)

    def mark(self, door, doc: dict, size: int, still: int, note: str, out: dict, moved: bool = False) -> None:
        stamp = datetime.datetime.fromtimestamp(self.now(), self.zone).strftime("%Y-%m-%d %H:%M:%S")   # the site's time
        change = seg.segment_change(doc, size, still, note, stamp, moved)
        if change:
            try:
                door.update(seg.SEGMENT, doc["name"], change)
                out["segments_marked"] = out.get("segments_marked", 0) + 1
            except TenantError as e:            # a manager saved it meanwhile: the next pass marks it
                print(json.dumps({"write_failed": seg.SEGMENT, "error": str(e)}), flush=True)

    def pass_site(self, door, until: float) -> dict:
        """One retailer: the night's work when it is due, then every Active segment's members."""
        clock = self.local(door)
        today, self.zone = clock.date(), clock.tzinfo
        out: dict = {"failed": 0}
        settings = door.doc(seg.SETTINGS, seg.SETTINGS)
        if seg.night_due(settings, clock):
            self.night(door, today, until, out, settings)
        segments = door.rows(seg.SEGMENT, ["name", "workflow_state"],
                             [["workflow_state", "in", [seg.ACTIVE, seg.DRAFT]]], "name asc")
        for s in segments:
            if self.clock() >= until:
                out["segments_left"] = out.get("segments_left", 0) + 1
                continue
            try:
                if s.get("workflow_state") == seg.ACTIVE:
                    self.keep(door, s["name"], today, until, out, settings)
                else:
                    self.empty(door, s["name"], until, out)
            except TenantError as e:            # one segment's failure never stops the others
                print(json.dumps({"segment_failed": s.get("name"), "error": str(e)}), flush=True)
                out["failed"] += 1
        if seg.updated(settings):
            self.finish(door, clock, until, out)
        return out

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        until = self.clock() + max(0.0, seconds - PASS_SPARE_S)
        claimed = function.Claimed(self.store, seconds) if self.app else None
        for site in (claimed.sites() if claimed else [self.site]):
            try:
                door = self.door(site, claimed)
                out[site] = self.pass_site(door, until) if door else {"state": "not_set_up"}
            except TenantError as e:
                out[site] = {"error": str(e)}
            finally:
                if claimed:
                    claimed.release(site)
        print(json.dumps({"pass": out}), flush=True)
        return out

    # ---- What they buy -------------------------------------------------------------------------------------------

    def on_list(self, door, doc: dict, today: datetime.date, until: float) -> tuple[set | None, bool]:
        """(the segment's members, False); where it has none yet, in Draft or at a step the retailer put before Active, (the
        customers who fit now, True). None for the customers where ``until`` came first."""
        def page(what, flt, start):
            if self.clock() >= until:
                raise TooLong
            return door.rows(what, ["customer"], flt, "name asc", PAGE, "", start)
        def every(what, reads):
            return {r["customer"] for flt in reads for r in paged(lambda s: page(what, flt, s)) if r.get("customer")}
        state = doc.get("workflow_state") or seg.DRAFT
        try:
            names = every(seg.MEMBER, [[["segment", "=", doc["name"]]]]) if state != seg.DRAFT else set()
            fitting = not names and state not in (seg.ACTIVE, seg.PAUSED)
            return (every(seg.ACTIVITY, in_parts(seg.filters_of(doc, today))) if fitting else names), fitting
        except TooLong:
            return None, False

    def bought_by(self, door, names: list, tills: list | None, periods: list, until: float) -> list:
        """[(the period's place, a read's rows)]: what these customers bought at the tills (None: every till), by item group.
        The same sales as their visits and spend: an order counts when it is made, not again when it is handed over, one
        replaced or cancelled whole is left out with its cancels, and a return comes off."""
        def ask(fields, flt, group=""):
            if self.clock() >= until:
                raise TooLong
            return door.rows("POS Invoice", fields, [["customer", "in", names], ["docstatus", "=", 1], *flt], group_by=group, named=True)
        since = min(first for first, _ in periods).isoformat()
        order = ["transaction_mode", "=", "Order"]
        changes, back = together([
            lambda: ask([seg.PREVIOUS], [["is_return", "=", 0], order, [seg.PREVIOUS, "is", "set"], ["posting_date", ">=", since]]),
            lambda: ask(["name", *seg.CANCEL_FIELDS], [["is_return", "=", 1], order, ["return_against", "is", "set"], ["posting_date", ">=", since]])])
        changed = {r[seg.PREVIOUS] for r in changes}
        cut = sorted(changed | {r["return_against"] for r in back})
        orders = ask(seg.ORDER_FIELDS, [["is_return", "=", 0], ["transaction_mode", "in", seg.SALE_MODES], ["name", "in", cut]]) if cut else []
        gone = {o["name"] for o in orders if o["name"] in changed} | {o["name"] for o in seg.cancelled(orders, back)}
        cancels = [r["name"] for r in back if r["return_against"] in gone]
        at = [] if tills is None else [["pos_profile", "in", tills]]
        reads = []
        for place, (first, last) in enumerate(periods):
            days = [["posting_date", ">=", first.isoformat()], ["posting_date", "<=", last.isoformat()], *at]
            for only, out in (([["is_return", "=", 0], ["transaction_mode", "in", seg.SALE_MODES]], sorted(gone)), ([["is_return", "=", 1]], cancels)):
                flt = days + only + ([["name", "not in", out]] if out else [])
                reads.append(lambda place=place, flt=flt: (place, ask(seg.BOUGHT_FIELDS, flt, f"{seg.LINE}.item_group")))
        return together(reads)

    def add_up(self, door, doc: dict, store: str, first: datetime.date, clock: datetime.datetime, until: float) -> dict:
        """*What they buy* of one segment at a store or a group of stores, as the record it is written on: its status
        reads *Working* where ``until`` came first. ``ValueError`` for a store no till sells at."""
        today = clock.date()
        stores, tills, (names, fitting) = together([lambda: door.rows("Warehouse", ["name", "lft", "rgt"], []),
                                         lambda: door.rows("POS Profile", ["name", "warehouse"], []),
                                         lambda: self.on_list(door, doc, today, until)])
        mine, every = seg.tills_under(store, stores, tills)
        if not mine:
            raise ValueError(NO_TILL.format(store))
        out = {"segment": doc["name"], "store": store, "month_first": first.isoformat(), "month_shown": seg.month_name(first),
               "customers": len(names or ()), "status": "Working", "note": WORKING, "worked_out_at": None, "spent_year": 0, "spent_month": 0, "lines": []}
        if names is None:
            return dict(out, customers=int(doc.get("size_now") or 0))
        # the year is the activity's own: a customer's lines add up to their net spend, but for goods bought before it and
        # brought back in it by a customer who bought nothing since: they come off here
        periods, tally = [(today - datetime.timedelta(days=max(seg.WINDOWS) - 1), today), (first, seg.month_end(first))], {}
        chunks = by_name(names)
        try:
            for i in range(0, len(chunks), WRITERS):
                if self.clock() >= until:
                    raise TooLong
                for got in together([lambda c=c: self.bought_by(door, c, None if every else mine, periods, until) for c in chunks[i:i + WRITERS]]):
                    for place, rows in got:
                        seg.add_up(tally, rows, place)
        except TooLong:
            return out
        except TenantError as e:
            if e.code is not None:
                raise
            return out                              # no answer in time: the pass asks again, with more time
        lines, year, month = seg.spent(tally)
        who = "customers who fit it now, before consent" if fitting else "members"
        return dict(out, status="Done", lines=lines, spent_year=year, spent_month=month, worked_out_at=clock.strftime("%Y-%m-%d %H:%M:%S"),
                    note=f"The till sales of its {who}, less returns, before tax. An order counts on the day it was made or last changed.")

    @staticmethod
    def write_bought(door, name: str | None, body: dict) -> str:
        """The one record of this segment at this store (``name``, None where there is none yet), written over by each press."""
        if name is None:
            return door.insert(seg.BOUGHT, body)["name"]
        door.update(seg.BOUGHT, name, body)
        return name

    def finish(self, door, clock: datetime.datetime, until: float, out: dict) -> None:
        """What a press had no time for; and the answers of a segment that is no longer there go."""
        rows = door.rows(seg.BOUGHT, ["name", "segment", "store", "month_first", "status"], [], "name asc")
        there = {s["name"] for s in door.rows(seg.SEGMENT, ["name"], [])} if rows else set()
        for r in rows:
            if self.clock() >= until:
                return
            try:
                if r["segment"] not in there:
                    door.delete(seg.BOUGHT, r["name"])
                elif r.get("status") == "Working":
                    doc = door.doc(seg.SEGMENT, r["segment"])
                    self.write_bought(door, r["name"], self.add_up(door, doc, r["store"], seg.day_of(r["month_first"]), clock, until))
                    out["added_up"] = out.get("added_up", 0) + 1
            except (TenantError, ValueError) as e:  # one answer's failure never stops the others
                print(json.dumps({"bought_failed": r["name"], "error": str(e)}), flush=True)
                out["failed"] += 1

    def buys(self, door, body: dict, name: str) -> dict:
        """The press of *What they buy*: added up, written on the site and opened there, where the site itself judges who may
        read what a store sold: the dialog takes a store the person may see, and the record carries it."""
        store, choice = seg.asked_of_press(body)
        until = self.clock() + ADDING_S
        doc, settings, clock = together([lambda: door.doc(seg.SEGMENT, name), lambda: door.doc(seg.SETTINGS, seg.SETTINGS), lambda: self.local(door)])
        try:
            got = self.add_up(door, doc, store, seg.month_asked(choice, clock.date()), clock, until)
        except ValueError as e:
            return seg.message(str(e), "info", "What they buy")
        done = got["status"] == "Done"
        if done and not got["customers"]:
            why = self.loyalty_wait(settings) if seg.asks_loyalty(doc) else ""
            new = doc.get("workflow_state") == seg.ACTIVE and not doc.get("refreshed_at")
            return seg.message(why or (NOT_YET if new else NOBODY).format(name), "info", "What they buy")
        had = door.rows(seg.BOUGHT, ["name", "status", "month_first", "worked_out_at"], [["segment", "=", name], ["store", "=", store]], "name asc", 1)
        old = had[0] if had else {}
        words = seg.bought_words(got) if done else WORKING
        if not done and (old.get("status"), str(old.get("month_first") or "")[:10], str(old.get("worked_out_at") or "")[:10]) == (
                "Done", got["month_first"], clock.date().isoformat()):
            words = EARLIER.format(str(old["worked_out_at"])[11:16])          # an answer the pass finished is not taken away by another press
        else:
            old = {"name": self.write_bought(door, old.get("name"), got)}
        return dict(seg.message(words, "success" if done else "info", "What they buy"), open_record={"doctype": seg.BOUGHT, "name": old["name"]})

    # ---- the presses ---------------------------------------------------------------------------------------------

    def retailer(self, site, sub: str) -> tuple[list, object | None]:
        """(the secrets a press from the site may be signed with, newest first; its door, None until it handed over a
        user's key). A site the service does not know has no secrets."""
        if not self.app:
            return ([self.secrets[sub].encode()] if self.secrets[sub] else [],
                    self.door(self.site, timeout=PRESS_READ_S)) if site == self.site else ([], None)
        site = shops.site_of(site)
        record = self.store.get(site) if site else None
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        door = self.tenants(record["url"], record["secrets"][users[0]], PRESS_READ_S) if record and users else None
        return shops.secrets_for(record, f"{self.app}:sub:{sub}"), door

    def press(self, headers, raw: bytes, sub: str) -> tuple[int, dict]:
        try:
            secrets, door = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site, sub)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(seg.verify(ts, sig, raw, s.decode()) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the extension point itself does not run
            return testcall.answer(sub)
        try:
            body = json.loads(raw)
            name = seg.segment_of_press(body)
            if sub == BUYS:
                seg.asked_of_press(body)
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if door is None:
            return 200, seg.message(NOT_SET_UP, "warning")
        try:
            if sub == BUYS:
                return 200, self.buys(door, body, name)
            doc, settings, clock = together([lambda: door.doc(seg.SEGMENT, name),
                                             lambda: door.doc(seg.SETTINGS, seg.SETTINGS),
                                             lambda: self.local(door)])
            got = together([lambda f=f: door.rows(seg.ACTIVITY, ["count(name) as customer_count"], f)
                            for f in in_parts(seg.filters_of(doc, clock.date()))])
        except TenantError as e:
            if e.code in (401, 403):    # the retailer refused the app's user: say so
                return 200, seg.message(REFUSED, "warning")
            if e.code == 404:
                return 200, seg.message(f"{name} was not found. Save the segment, then press again.", "warning")
            return 200, seg.message(SLOW, "warning")
        n = sum(int((rows[0] if rows else {}).get("customer_count") or 0) for rows in got)
        return 200, seg.message(seg.count_words(name, n, doc, (settings or {}).get("worked_out_on"),
                                                self.loyalty_wait(settings) if seg.asks_loyalty(doc) else ""))

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        """Every call: (status, body, headers). The web server and the function entry both use it."""
        path = path.split("?", 1)[0]
        if method == "GET":
            return _json(200, {"ok": 1}) if path == "/health" else _json(404, {"error": "not found"})
        if method != "POST":
            return _json(404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        if path in ("/seg/count", "/seg/buys"):
            return _json(*self.press(headers, raw, path.rpartition("/")[2]))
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
            raw = b""
            if method == "POST":
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            code, body, hdrs = handle(svc, method, self.path, self.headers, raw)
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
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_COUNT_SECRET"))):
        raise SystemExit("set IVN_SHOP_URL, IVN_SHOP_KEY and IVN_COUNT_SECRET (one retailer), or IVN_LIBRARY_APP with a "
                         "store (many retailers)")
    svc = Service(conf)
    if once:                                          # one pass, as the hosting's schedule runs it
        svc.pass_all()
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": seg.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
