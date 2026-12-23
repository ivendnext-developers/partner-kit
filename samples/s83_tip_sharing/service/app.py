#!/usr/bin/env python3
"""S83 — *Tip sharing*: the service that works out each store's weekly tip sheet (standard library only).

    POST /tip/send      the retailer's signed press of *Check and send* on one tip sheet (``desk_action/1``)
                        →  200 {"message": …, "refresh": true}
    GET  /health        200 {"ok": 1, "zones": …}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)
    a schedule ``pass`` (every hour): for each connected retailer, puts on each store's Tip rule whoever clocked in or took
    a tip there in the last 14 days, makes the sheet of every week with a tip that has none, and works out again every
    sheet still in Draft. A figure is replaced, never added to, so a pass made twice, or stopped half way and taken up
    again, gives the same sheet; an unchanged sheet is not written again; the lines added by hand are never written.

The pass reads, with the app's own integration user's key (that user's rights, never the pressing user's): the rules, the
till profiles, the till days, the shifts, and **then** the tips, one date at a time (the sales with a tip and the till's tip
journals, joined by the sale's name): a sheet whose week had ended and whose till days were all closed before the tips were
read has all its tips, for good, because the site books no sale into a closed day (``tip.seen``). The press reads the
sheet, its store's rule, shifts and till days, and no sale: it works the shares out again on the tips the sheet holds, and
sends it for approval when no person's amount moved.

Every read names its fields. No customer, no item and no sale's total is asked for.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user), IVN_SEND_SECRET (handed back at
    install as pp_tip:sub:send), PORT (8080)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_tip), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
TIP_PREFIX (default PP TIP; IVENDNEXT TIP for the library's app)

    python3 service/app.py service/.env.local            # the web server
    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``), the pass and its claims are S68's (``samples/s68_daily_flash/service/app.py``), the send in two writes
S70's (``samples/s70_supplier_funding/service/app.py``), kit ``main`` ``8b4e8c58``: a defect here is a defect there — report
it on the Partner Programme's board.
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
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402
import tip  # noqa: E402

SUB = "send"                         # the manifest's extension_subscriptions[].key
BUDGET_S = 8.0                       # the whole press; the retailer waits 10 seconds at most, a cold start first
READ_S = 5.0                         # one read, within the budget
SAVE_S = 4.0                         # each save
SAVE_FROM = 1.5                      # seconds the saves need left: less, and nothing is written
PASS_READ_S = 60.0                   # one read in the scheduled pass, where nobody waits
READERS = 8                          # reads at once
CHUNK_BYTES = 2000                   # a long "in" list is cut by bytes, so the address stays under 4 KB (S62's)
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (its own default)
CLOCK = "Retail Time Clock Entry"
SHIFT_FIELDS = ["name", "user as person", "store", "clock_in", "clock_out", "status", "hours", "needs_review"]
DAY_FIELDS = ["name", "pos_profile", "posting_date", "status", "pos_closing_entry", "custom_shift_start_on_terminal as till"]
SALE_FIELDS = ["name", "custom_pos_opening_entry as opening", "pos_profile as till", "owner as rang", "custom_mpos_check.server as server",
               "posting_date as on_date"]
TIP_FIELDS = ["custom_reference_1 as sale", "custom_reference_3 as mode", "total_debit as amount"]
SHEET_FIELDS = ["name", "store", "week_from", "week_to", "workflow_state", "tips_complete"]
STALE = "TimestampMismatchError"     # the record was saved after the service read it
NO_STEP = ("WorkflowPermissionError", "WorkflowTransitionError")    # the retailer's own workflow does not let the app send
NOT_SET_UP = ("Tip sharing is not set up yet: no key from this site has reached it. Ask whoever looks after iVendNext to "
              "check that the app's user has its key and to press Connect again on the app.")
REFUSED = ("Tip sharing may not read the shifts, the till days or the Tip rule, or write the sheet. Ask whoever looks after "
           "iVendNext to check the app's user and its role.")
CONNECT_AGAIN = " Then press Connect again on the app."    # many retailers: a new key reaches the service only that way
LATE = "Your iVendNext took the press's time, so nothing was sent. Press again in a minute."
CHANGED = "Someone changed this sheet meanwhile, so it was not sent. Reload the page, then press Check and send again."
TWICE = "Another press of Check and send came first. Reload the page to see the sheet."
NO_RULE = "{0} has no Tip rule, so nothing was worked out. Make one for the store, then press again."
AT_A_STEP = ("This sheet is at {0}, so its figures stay as they were and nothing was sent. To change it, have it sent back to Draft "
             "(Reject, under Actions), then press Check and send.")
APPROVED_ALREADY = "This sheet was approved: its figures stay as they were. Put a mistake right by hand on the store's next sheet."
OWN_STEP = "Not sent yet: your own workflow has a step before approval. Take it under Actions."
MOVED = "The figures changed. Not sent yet: look the shares over, then press again."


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

    def _open(self, method: str, url: str, what: str, body: bytes | None, ctype: str, timeout: float | None) -> dict:
        req = urllib.request.Request(url, data=body, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": ctype})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout or self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise TenantError(f"{method} {what} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None   # the outcome is unknown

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

    def rows(self, doctype: str, fields: list, filters: list, timeout: float | None = None) -> list:
        query = {"fields": fields, "filters": filters, "limit_page_length": 0}
        return [r for r in self._data("GET", doctype, query=query, kind=list, timeout=timeout) if isinstance(r, dict)]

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
        prefix = (conf.get("TIP_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but TIP_PREFIX is not (IVENDNEXT TIP for the App library's app)")
        tip.use_prefix(prefix or "PP TIP")
        self.tenants, self.now, self.clock = tenants, now, clock
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_SEND_SECRET"])
            self.site = _host(one["IVN_SHOP_URL"])
            self.secret = one["IVN_SEND_SECRET"]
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
        """The site's own date and time."""
        return datetime.datetime.fromtimestamp(self.now(), zone_of(settings.get("time_zone") or SITE_DEFAULT_ZONE))

    @staticmethod
    def together(calls: list) -> list:
        """Each call's answer, in order, the calls made side by side; the first failure is raised."""
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(READERS, len(calls)))) as pool:
            return list(pool.map(lambda f: f(), calls))

    @staticmethod
    def shifts(door, start: datetime.date, end: datetime.date, t: Clock, more: list) -> list:
        """The shifts clocked in from ``start`` to ``end``, both days whole."""
        return door.rows(CLOCK, SHIFT_FIELDS, [["clock_in", ">=", f"{start} 00:00:00"],
                                               ["clock_in", "<", f"{end + datetime.timedelta(days=1)} 00:00:00"], *more], timeout=t.left())

    # ---- the press -------------------------------------------------------------------------------------------------

    def check_and_send(self, door, name: str, user: str, t: Clock) -> tuple[str, str]:
        """*Check and send* on the sheet ``name``: worked out again, then sent when nothing stops it and no amount moved."""
        sheet = door.doc(tip.SHEET, name, timeout=t.left())
        if sheet.get("workflow_state") not in (None, "", tip.DRAFT):
            return (APPROVED_ALREADY if sheet.get(tip.MARK) or sheet["workflow_state"] == tip.APPROVED
                    else AT_A_STEP.format(tip.state_words(sheet))), "warning"
        store, start, end = sheet.get("store") or "", tip.day(sheet.get("week_from")), tip.day(sheet.get("week_to"))

        def rule():
            try:
                return door.doc(tip.RULE, store, timeout=t.left())
            except TenantError as e:
                if e.code == 404:
                    return None
                raise

        rule, settings, tills, here, nowhere = self.together([
            rule, lambda: door.doc("System Settings", "System Settings", timeout=t.left()),
            lambda: door.rows("POS Profile", ["name"], [["warehouse", "=", store]], timeout=t.left()),
            lambda: self.shifts(door, start, end, t, [["store", "=", store]]),
            lambda: self.shifts(door, start, end, t, [["store", "is", "not set"]])])
        if rule is None:
            return NO_RULE.format(store), "warning"
        openings = [o for got in self.together([
            lambda c=c: door.rows("POS Opening Entry", DAY_FIELDS, [["docstatus", "=", 1], ["posting_date", ">=", f"{start}"],
                                                                    ["posting_date", "<=", f"{end}"], ["pos_profile", "in", c]], timeout=t.left())
            for c in chunks(sorted(r["name"] for r in tills))]) for o in got]
        mine = {r.get("person") for r in rule.get("people") or []}
        listed = mine
        if any(s.get("person") not in mine for s in nowhere):
            listed = {r.get("person") for r in door.rows(tip.RULE, ["name", "people.person as person"], [], timeout=t.left())}
        now = self.site_now(settings)
        final = sheet.get("tips_complete") or ""
        got = tip.work(sheet, rule, *tip.taken_on(sheet), here + nowhere, openings, now.date(), sheet.get("currency") or "", settings,
                       final=final if final == tip.seen(openings) else "", listed=listed)
        body, stops, at = got["body"], got["stops"], now.strftime("%Y-%m-%d %H:%M:%S")
        moved = tip.moved(sheet, body)
        if t.rest() < SAVE_FROM:
            return LATE, "warning"
        try:
            if stops or moved:
                if tip.changed(sheet, body):
                    door.update(tip.SHEET, name, {**body, "worked_out_at": at, "checked_move": None, "modified": sheet.get("modified")},
                                timeout=t.left(SAVE_S))
                if not stops:
                    return MOVED, "warning"
                more = f" And {len(stops) - 1} more: see What to do next." if len(stops) > 1 else ""
                return f"Not sent. {stops[0]}{more}", "warning"
            self.send(door, sheet, body, user, at, t)
        except TenantError as e:
            if e.kind == STALE:             # a double click: the other press sent the sheet, or is about to
                sheet = door.doc(tip.SHEET, name, timeout=max(min(t.rest(), READ_S), 1.0))
                twice = sheet.get("workflow_state") != tip.DRAFT or sheet.get("checked_move")
                return (TWICE, "info") if twice else (CHANGED, "warning")
            if e.kind in NO_STEP:           # the retailer's administrator put a step of their own before the approval
                return OWN_STEP, "warning"
            raise
        left = f" {got['money'](body['not_shared'])} is on Not shared." if body["not_shared"] else ""
        people = "1 person" if got["paid"] == 1 else f"{got['paid']} people"
        return f"Sent: {got['money'](body['shared'])} shared among {people}, waiting for approval.{left}", "success"

    def send(self, door, sheet: dict, body: dict, user: str, at: str, t: Clock) -> None:
        """The sheet to *Waiting for approval*, in two writes, as S70 sends a claim: the checked figures with the mark, then the
        step, whose condition (the mark, and an installed app's own user the last saver) the site reads on the record as it
        was before the save. Each write carries ``modified``, so a press never writes over another save."""
        name = sheet["name"]
        try:
            marked = door.update(tip.SHEET, name, {**body, "worked_out_at": at, "checked_move": tip.SEND_MOVE, "modified": sheet.get("modified")},
                                 timeout=t.left(SAVE_S))
            door.update(tip.SHEET, name, {"workflow_state": tip.WAITING, "checked_move": None, "sent_by": user or None, "sent_on": at,
                                          "modified": marked.get("modified")}, timeout=max(min(t.rest(), SAVE_S), 1.0))
        except TenantError as e:
            if e.kind != STALE:     # a save meanwhile left no mark of ours: a person is the last saver
                try:                # best effort: a step whose answer was lost may have landed, and stays taken
                    door.update(tip.SHEET, name, {"checked_move": None}, timeout=1.0)
                except TenantError:
                    pass
            raise

    def press(self, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site, secrets, door = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(tip.verify(ts, sig, raw, s.decode()) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the point itself does not run
            return testcall.answer(SUB)
        try:
            name, user = tip.record_of_press(json.loads(raw))
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if door is None:
            return 200, tip.message(NOT_SET_UP, "warning")
        try:
            return 200, tip.message(*self.check_and_send(door, name, user, Clock(BUDGET_S, READ_S, self.clock)))
        except TenantError as e:
            if e.code in (401, 403):    # the retailer refused the app's user: say so
                return 200, tip.message(REFUSED + (CONNECT_AGAIN if self.app else ""), "warning")
            if e.code == 404:
                return 200, tip.message(f"{name} was not found, so nothing was sent.", "warning")
            if str(e).endswith("ran out of time"):
                return 200, tip.message(LATE, "warning")
            # the retailer tells the user "did not answer in time. Check the record before you try again"
            print(json.dumps({"press_failed": str(e)[:200]}), flush=True)     # which read, never a key or a body
            return 502, {"error": str(e)}

    # ---- the scheduled pass ----------------------------------------------------------------------------------------

    def tips(self, door, dates: list, days: dict, stores: dict, t: Clock) -> list[dict]:
        """Every tip on ``dates``, one posting date at a time: neither the mark on the sale nor the journal's kind has an index,
        the date has one on both. A sale that was cancelled keeps its tip until the accountant cancels its journal. A journal the
        accountant made again on another date than its sale's looks its sale up by name."""
        cash = {r["name"] for r in door.rows("Mode of Payment", ["name"], [["type", "=", "Cash"]], timeout=t.left())}

        def one(d):
            sales = door.rows("POS Invoice", SALE_FIELDS, [["custom_mpos_tip_amount", ">", 0], ["posting_date", "=", d]], timeout=t.left())
            journals = door.rows("Journal Entry", TIP_FIELDS, [["docstatus", "=", 1], ["custom_reference_2", "=", "Tip"], ["posting_date", "=", d]], timeout=t.left())
            return tip.tips_of(sales, journals, days, stores, cash)

        got = self.together([lambda d=d: one(d) for d in dates])
        loose = [j for _, more in got for j in more]
        named = [s for c in chunks(sorted({str(j.get("sale")) for j in loose if j.get("sale")}))
                 for s in door.rows("POS Invoice", SALE_FIELDS, [["name", "in", c]], timeout=t.left())]
        return [x for rows, _ in got for x in rows] + tip.tips_of(named, loose, days, stores, cash)[0]

    def pass_site(self, door, site: str) -> dict:
        """One site's rules, new sheets and sheets still in Draft."""
        t, one = Clock(None, PASS_READ_S, self.clock), datetime.timedelta(days=1)
        out = {"made": 0, "worked": 0, "unchanged": 0, "listed": 0, "failed": 0}
        names = [r["name"] for r in door.rows(tip.RULE, ["name"], [], timeout=t.left())]
        if not names:
            return out
        settings = door.doc("System Settings", "System Settings", timeout=t.left())
        now = self.site_now(settings)
        today, at = now.date(), now.strftime("%Y-%m-%d %H:%M:%S")
        rules = {r["store"]: r for r in self.together([lambda n=n: door.doc(tip.RULE, n, timeout=t.left()) for n in names]) if r.get("store")}
        profiles = {r["name"]: r for r in door.rows("POS Profile", ["name", "warehouse", "company"], [], timeout=t.left()) if r.get("warehouse") in rules}
        stores = {n: r["warehouse"] for n, r in profiles.items()}
        company = {r["warehouse"]: r.get("company") or "" for r in profiles.values()}
        currency = {r["name"]: r.get("default_currency") or "" for r in door.rows("Company", ["name", "default_currency"], [], timeout=t.left())}

        # the weeks: the sheets still in Draft, and the weeks that no sheet covers
        back = today - datetime.timedelta(weeks=tip.READ_WEEKS + 1)          # a week may start up to six days before the first read
        sheets = door.rows(tip.SHEET, SHEET_FIELDS, [["week_to", ">=", f"{back}"]], timeout=t.left())
        old = door.rows(tip.SHEET, SHEET_FIELDS, [["week_to", "<", f"{back}"], ["workflow_state", "=", tip.DRAFT]], timeout=t.left())
        old = [s for s in old if not s.get("tips_complete")]
        if old:         # a till day nobody closes for weeks: its sheet says so already, and must not have every date since read each hour
            still = door.rows("POS Opening Entry", DAY_FIELDS, [["docstatus", "=", 1], ["status", "!=", "Closed"], ["posting_date", ">=", min(str(s["week_from"]) for s in old)],
                                                                ["posting_date", "<=", f"{back}"]], timeout=t.left())
            old = [s for s in old if not any(stores.get(o.get("pos_profile")) == s.get("store") and str(s["week_from"]) <= str(o.get("posting_date"))[:10] <= str(s["week_to"]) for o in still)]
        drafts = [s for s in sheets + old if s.get("workflow_state") == tip.DRAFT and s.get("store") in rules]
        missing = {}
        for store, rule in rules.items():
            have = [(tip.day(s.get("week_from")), tip.day(s.get("week_to"))) for s in sheets if s.get("store") == store]
            missing[store] = tip.periods(have, tip.first_sheet(rule, today), tip.first_day(rule), today)
        since = min([today - (tip.LISTED_DAYS - 1) * one] + [tip.day(s["week_from"]) for s in drafts] + [p[0] for ps in missing.values() for p in ps])

        # the till days first, then the tips: a week whose days were all closed by now has all its tips in what follows
        openings: dict = {}
        for o in door.rows("POS Opening Entry", DAY_FIELDS, [["docstatus", "=", 1], ["posting_date", ">=", f"{since}"]], timeout=t.left()):
            if o.get("pos_profile") in stores:
                openings.setdefault(stores[o["pos_profile"]], []).append(o)
        shifts: dict = {}
        for only in [["store", "in", c] for c in chunks(sorted(rules))] + [["store", "is", "not set"]]:     # no other store's hours
            for s in self.shifts(door, since, today, t, [only]):
                shifts.setdefault(s.get("store") or "", []).append(s)
        dates = [f"{since + n * one}" for n in range((today - since).days + 1)]
        tips: dict = {}
        for x in self.tips(door, dates, {o["name"]: str(o.get("posting_date"))[:10] for got in openings.values() for o in got}, stores, t):
            tips.setdefault(x["store"], []).append(x)
        listed = {r.get("person") for rule in rules.values() for r in rule.get("people") or []}

        def within(rows, start, end, key):
            return [r for r in rows if f"{start}" <= str(r.get(key))[:10] <= f"{end}"]

        def worked(sheet, store, start, end):
            mine = within(openings.get(store, []), start, end, "posting_date")
            closed = today > end and all(o.get("status") == "Closed" for o in mine)
            return tip.work(sheet, rules[store], *tip.taken_from(within(tips.get(store, []), start, end, "day")),
                            within(shifts.get(store, []) + shifts.get("", []), start, end, "clock_in"), mine, today,
                            currency.get(company.get(store, ""), "") or sheet.get("currency") or "", settings, company.get(store, ""),
                            tip.seen(mine) if closed else "", listed)["body"]

        def tried(what: str, f) -> None:            # one record the site refuses never stops the ones after it
            try:
                f()
            except TenantError as e:
                if e.kind == STALE:                 # someone saved it meanwhile: the next pass takes it up
                    return
                out["failed"] += 1
                print(json.dumps({"pass_failed": site, "record": what, "error": str(e)}), flush=True)

        for store, rule in sorted(rules.items()):
            def list_people():
                weeks = [(today - (tip.LISTED_DAYS - 1) * one, today)] + [(s["week_from"], s["week_to"]) for s in drafts if s["store"] == store]
                weeks += [w for w in missing[store] if within(tips.get(store, []), *w, "day")]
                seen = {r["person"] for a, b in weeks for r in within(shifts.get(store, []), a, b, "clock_in") + within(tips.get(store, []), a, b, "day")}
                new = tip.rule_update(rule, seen, today)
                if new:                         # the site answers the rule with each new person's name on it: the sheets use it
                    rules[store] = door.update(tip.RULE, rule["name"], {**new, "modified": rule.get("modified")}, timeout=t.left())
                    out["listed"] += 1
            tried(f"rule {store}", list_people)

            for start, end in missing[store]:
                if within(tips.get(store, []), start, end, "day"):
                    def make():
                        week = {"store": store, "week_from": f"{start}", "week_to": f"{end}"}
                        door.insert(tip.SHEET, {**week, **worked(week, store, start, end), "worked_out_at": at}, timeout=t.left())
                        out["made"] += 1
                    tried(f"sheet {store} {start}", make)

        for s in drafts:
            def again():
                sheet = door.doc(tip.SHEET, s["name"], timeout=t.left())
                if sheet.get("workflow_state") != tip.DRAFT:        # sent since the list was read
                    return
                body = worked(sheet, sheet["store"], tip.day(sheet["week_from"]), tip.day(sheet["week_to"]))
                if not tip.changed(sheet, body) and not sheet.get("checked_move"):
                    out["unchanged"] += 1
                    return
                door.update(tip.SHEET, sheet["name"], {**body, "worked_out_at": at, "checked_move": None, "modified": sheet.get("modified")}, timeout=t.left())
                out["worked"] += 1
            tried(f"sheet {s['name']}", again)
        return out

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        claimed = function.Claimed(self.store, seconds) if self.app else None
        for site in (claimed.sites() if claimed else [self.site]):
            try:
                _, _, door = self.retailer(site, claimed) if self.app else self.retailer(site)
                out[site] = self.pass_site(door, site) if door else {"state": "not_set_up"}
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
        if path == "/tip/send":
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
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_SEND_SECRET"))):
        raise SystemExit("set IVN_SHOP_URL, IVN_SHOP_KEY and IVN_SEND_SECRET (one retailer), or IVN_LIBRARY_APP with a "
                         "store (many retailers): the app does not start without a way to check a press")
    svc = Service(conf)
    if once:                                          # one pass, as the hosting's schedule runs it
        svc.pass_all()
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": tip.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
