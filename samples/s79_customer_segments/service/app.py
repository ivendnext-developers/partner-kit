#!/usr/bin/env python3
"""S79 — *Customer segments*: the service that works out each customer's activity, keeps each active segment's
members and answers Count (standard library only).

    a schedule ``pass`` (hourly): for each connected retailer,
                        the night's work, from 02:00 on the site's clock once a day (``seg.night_due``): reads the till's
                        sales and returns of the last 90 and 365 days grouped by customer and till (never a store's walk-in
                        customer), every customer's group, disabled tick and change time, the activity rows and every
                        segment's members; writes only the activity rows that changed (``seg.plan_activity``), deletes an
                        erased customer's activity and memberships, and saves again a member whose customer changed
                        (``seg.plan_refresh``), and takes a customer who withdrew consent off a Paused segment that
                        asks for it (``seg.plan_withdrawn``); marks the night done on the settings record when nothing
                        is left;
                        every pass: each Active segment's members kept equal to the activity rows its conditions filter
                        (and, where it names one, the customers who gave consent in the Consent app); a segment taken
                        back to Draft loses its members. Writes stop before the pass's time is up; the next pass goes on.
    POST /seg/count     the retailer's signed press of *Count* on one segment (``desk_action/1``): one filtered count
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

Every read and write is made with the app's own integration user's key (that user's rights): read on POS Invoice, POS
Profile, Warehouse, Customer and System Settings, the Consent app's purposes and consents once the retailer gives the app's role
Read on them, and the app's own records. It reads per-customer counts and net totals, and the days of the
sales of a customer whose last visit was an order cancelled whole, by customer ID (on a site that names
customers by their name, the ID is the name), never a phone, e-mail, item or sale line; the members' names and phones are
fetched by the retailer's own site.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user), IVN_COUNT_SECRET (handed back at
    install as pp_seg:sub:count)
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

SUB = "count"                        # the manifest's extension_subscriptions[].key
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (S71's)
READ_S = 30.0                        # one read in the pass, where nobody waits
PRESS_READ_S = 3.0                   # one read in a press: the retailer waits 10 seconds at most, a cold start first
PASS_SPARE_S = 60.0                  # the pass stops writing this long before the function's own time is up
READERS = 8                          # reads at once
WRITERS = 4                          # record writes at once
NAMES_BYTES = 1500                   # the names in one read's filter, as its address carries them: a site refuses a
                                     # request line over 4,094 bytes, and one letter of a non-Latin name takes 8
PAGE = int(os.environ.get("SEG_PAGE") or 5000)   # rows in one page of a long read (SEG_PAGE: a test bench only)
NOT_SET_UP = ("Customer segments is not set up yet: no key from this site has reached it. Ask whoever looks after "
              "iVendNext to check that the app's user has its key and to press Connect again on the app.")
REFUSED = ("Customer segments may not read the customers' activity. Ask whoever looks after iVendNext to check the "
           "app's user and its role.")
SLOW = "Your iVendNext was slow to answer, so nothing was counted. Press again in a minute."
CONSENT_UNREAD = ("Consent could not be read ({0}): the members were left as they were. Ask whoever looks after iVendNext "
                  "to install Consent and give the app's role Read on Consent and Consent purpose.")
NO_PURPOSE = ("Consent has no purpose {0!r}: the members were left as they were. Type it as Consent purpose names it, then "
              "save.")
NOT_TAKEN_OFF = ("Some customers without that consent could not be taken off this list: the next night tries again. Do not send "
                 "to it before then.")
NO_CHANNEL = "Name the channel the customers gave consent on: the members were left as they were."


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
             group_by: str = "", start: int = 0) -> list:
        query = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if order_by:
            query["order_by"] = order_by
        if group_by:
            query["group_by"] = group_by
        if start:
            query["limit_start"] = start
        return [r for r in self._data("GET", doctype, query=query, kind=list) if isinstance(r, dict)]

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
            self.secret = one["IVN_COUNT_SECRET"]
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

    def night(self, door, today: datetime.date, until: float, out: dict) -> None:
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

        reads = together([sales(d, False) for d in seg.WINDOWS] + [sales(d, True) for d in seg.WINDOWS] + [
            every("Customer", seg.CUSTOMER_FIELDS), every(seg.ACTIVITY, seg.ACTIVITY_FIELDS),
            every(seg.MEMBER, seg.MEMBER_FIELDS), changes, cancels])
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
            "POS Invoice", seg.SEEN_FIELDS, [["customer", "in", p]] + flt, "name asc", PAGE, "", s))
            for p in parts(asked)]) for r in rows]
        older = seg.seen_again(worked, asked, seen, gone_orders, since_of[max(seg.WINDOWS)])
        inserts, updates, deletes, kept = seg.plan_activity(worked, reads[2 * n + 1], customers, today, older)
        left = self.writes(door, seg.ACTIVITY, deletes, [], [], until, out, "activity")
        left += out["failed"]                       # a row that could not go is asked for again at the next pass, or ``keep`` lists it
        left += self.writes(door, seg.ACTIVITY, [], updates, inserts, until, out, "activity")
        gone, saves = seg.plan_refresh(members, customers, kept)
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
        door.update(seg.SETTINGS, seg.SETTINGS, mark)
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

    def keep(self, door, name: str, today: datetime.date, until: float, out: dict) -> None:
        """One Active segment's members kept equal to the customers who fit."""
        doc = door.doc(seg.SEGMENT, name)
        want = {r["customer"] for flt in in_parts(seg.filters_of(doc, today)) for r in paged(
            lambda s: door.rows(seg.ACTIVITY, ["customer"], flt, "name asc", PAGE, "", s)) if r.get("customer")}
        yes, note = self.consenting(door, doc)
        want = want if yes is None else want & yes
        if note:
            self.mark(door, doc, int(doc.get("size_now") or 0), int(doc.get("still_to_come") or 0), note, out)
            return
        have = paged(lambda s: door.rows(seg.MEMBER, ["name", "customer"], [["segment", "=", name]], "name asc", PAGE,
                                         "", s))
        adds, drops = seg.plan_members(want, have)
        left = self.writes(door, seg.MEMBER, drops, [], [{"segment": name, "customer": c} for c in adds], until, out,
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
            self.night(door, today, until, out)
        segments = door.rows(seg.SEGMENT, ["name", "workflow_state"],
                             [["workflow_state", "in", [seg.ACTIVE, seg.DRAFT]]], "name asc")
        for s in segments:
            if self.clock() >= until:
                out["segments_left"] = out.get("segments_left", 0) + 1
                continue
            try:
                if s.get("workflow_state") == seg.ACTIVE:
                    self.keep(door, s["name"], today, until, out)
                else:
                    self.empty(door, s["name"], until, out)
            except TenantError as e:            # one segment's failure never stops the others
                print(json.dumps({"segment_failed": s.get("name"), "error": str(e)}), flush=True)
                out["failed"] += 1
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

    # ---- the press: Count ----------------------------------------------------------------------------------------

    def retailer(self, site) -> tuple[list, object | None]:
        """(the secrets a press from the site may be signed with, newest first; its door, None until it handed over a
        user's key). A site the service does not know has no secrets."""
        if not self.app:
            return ([self.secret.encode()], self.door(self.site, timeout=PRESS_READ_S)) if site == self.site else ([], None)
        site = shops.site_of(site)
        record = self.store.get(site) if site else None
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        door = self.tenants(record["url"], record["secrets"][users[0]], PRESS_READ_S) if record and users else None
        return shops.secrets_for(record, f"{self.app}:sub:{SUB}"), door

    def press(self, headers, raw: bytes) -> tuple[int, dict]:
        try:
            secrets, door = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(seg.verify(ts, sig, raw, s.decode()) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the extension point itself does not run
            return testcall.answer(SUB)
        try:
            name = seg.segment_of_press(json.loads(raw))
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if door is None:
            return 200, seg.message(NOT_SET_UP, "warning")
        try:
            doc, settings, clock = together([lambda: door.doc(seg.SEGMENT, name),
                                             lambda: door.doc(seg.SETTINGS, seg.SETTINGS),
                                             lambda: self.local(door)])
            got = together([lambda f=f: door.rows(seg.ACTIVITY, ["count(name) as customer_count"], f)
                            for f in in_parts(seg.filters_of(doc, clock.date()))])
        except TenantError as e:
            if e.code in (401, 403):    # the retailer refused the app's user: say so
                return 200, seg.message(REFUSED, "warning")
            if e.code == 404:
                return 200, seg.message(f"{name} was not found. Save the segment, then press Count.", "warning")
            return 200, seg.message(SLOW, "warning")
        n = sum(int((rows[0] if rows else {}).get("customer_count") or 0) for rows in got)
        return 200, seg.message(seg.count_words(name, n, doc, (settings or {}).get("worked_out_on")))

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        """Every call: (status, body, headers). The web server and the function entry both use it."""
        path = path.split("?", 1)[0]
        if method == "GET":
            return _json(200, {"ok": 1}) if path == "/health" else _json(404, {"error": "not found"})
        if method != "POST":
            return _json(404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        if path == "/seg/count":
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
