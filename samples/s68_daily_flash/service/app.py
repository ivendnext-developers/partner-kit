#!/usr/bin/env python3
"""S68 — *Daily flash report*: the service that works out each day's flash (standard library only).

    POST /fls/work      the retailer's signed press of *Work out again* on one report (``desk_action/1``)
                        →  200 {"message": …, "refresh": true}
    GET  /health        200 {"ok": 1, "zones": …}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)
    a schedule ``pass`` (every hour): for each connected retailer, makes yesterday's report (the site's own day) for each
    company that sold, and works out again every report of the last four days still in Draft, so a till closed late reads
    closed by the morning. A day on which the whole company was shut has a report too, when it sold a year before (0.9.2):
    ``shut_days``. An unchanged report is not written again. Then (0.4) *Store visitors*: who bought, beside each door
    count someone sent or changed, and the last four days' again (``visits.py``); and *Sales against target*: the weeks (0.6), the
    month and each season someone made, added up from the flashes (``periods.py``), with each store's share in the last two whole
    weeks (0.8) and what each planner's note on a store was written against (0.7). A site not yet updated has none of these record types.
Where a store has more than one target, or door count, for a day, one of them counts and the record says so (0.10).

A work-out reads, with the app's own integration user's key (that user's rights, never the pressing user's), side by
side: the company's tills (POS Profile) and stores (Warehouse) and its currency; the record API's own sums of the day's
submitted POS Invoices by till (never an order or its hand-over) and Sales Invoices not made by a till's close by store (never an opening
invoice), for the day and the same weekday last year; the engine's Tender Collection Report (Report By POS) through ``run_report`` (``recipes/shop_reports.md``);
the day targets; the till days (POS Opening Entry) and the closings still Queued or Failed (POS Closing Entry). It writes
the figures on the report in one save, before it answers. A press that runs out of time before its save writes nothing.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user), IVN_WORK_SECRET (handed back at
    install as pp_fls:sub:work), PORT (8080)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_fls), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
FLS_PREFIX (default PP FLS; IVENDNEXT FLS for the library's app)

    python3 service/app.py service/.env.local            # the web server
    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``) and the press's checks are S54's (``samples/s54_sell_through/service/app.py``), the site's day and
the pass S66's (``samples/s66_store_tasks/service/app.py``), kit ``main`` ``0543346e``: a defect here is a defect there —
report it on the Partner Programme's board.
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
import fls  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import periods  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402
import visits  # noqa: E402

SUB = "work"                         # the manifest's extension_subscriptions[].key
BUDGET_S = 7.0                       # the whole press; the retailer waits 10 seconds at most, a cold start first
READ_S = 5.0                         # one read, within the budget
SAVE_S = 4.0                         # the one save of the figures
SAVE_FROM = 1.0                      # seconds the save needs left: less, and nothing is written
PASS_READ_S = 55.0                   # one read in the scheduled pass, where nobody waits: a hosted site lets a call go after 60 seconds
READERS = 8                          # reads at once
RECENT_DAYS = 4                      # the pass works out again the flashes still in Draft of the last four days (a long weekend)
SHUT_DAYS = 35                       # a day the whole company was shut is looked for this far back, as long as a month over is worked out
VISITS_S = 120.0                     # a pass's time for one site's door counts: a long file is finished by the next ones
BATCH = 200                          # door counts worked out at once
PERIOD_DAYS = 35                     # a month or season is worked out for this long after it ends, and later when a flash of it changes
WEEK_KEPT = 7                        # a week, for the seven days after it: eight of them every hour would be three times the reads
CHUNK_BYTES = 2000                   # an ``in`` list's share of a request line: a customer's site refuses one over 4,094
ME = "ivendnext_mpos.api.v1.get_logged_user"
TRADING_DAY = "ivendnext_mpos.api.v1.trading_day"      # from release 27.1.0; an earlier one answers 417
STALE = "TimestampMismatchError"     # the record was saved after the service read it: the next pass takes it
BOUGHT_FIELDS = ["name", "pos_profile as till", "posting_date as day", "posting_time as time", "transaction_mode as mode",
                 "custom_pos_recall_reference as before"]       # what an order replaces, or the quotation it came from
NOTE_FIELDS = ["name", "period", "store", "period_name", "company", "filed", "against", "vs_target", "against_now", "vs_target_now", "modified"]      # never
# 0.8's own by name: a site not updated refuses a field it does not have
VISIT_FIELDS = ["name", "store", "day", *visits.FILLED, "creation", "modified", "modified_by"]
TARGET_FIELDS = ["name", "store", "target_date", "amount", "last_year", "modified"]
ZONE_KEEP_S = 3600
NOT_SOLD = ["transaction_mode", "not in", list(fls.NOT_SOLD)]
INVOICED = [["is_consolidated", "=", 0], ["is_opening", "!=", "Yes"]]   # the invoices that are sales of their own: one a till's day close
# made is the till's sales again, and an opening invoice is a balance brought from the old system, sold there (0.3.1)
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (its own default)
RUN_REPORT = "ivendnext_mpos.api.v1.run_report"
TILL_FIELDS = ["pos_profile as till", "custom_pos_terminal as terminal", "sum(base_net_total) as net", "sum(base_total_taxes_and_charges) as tax",
               "sum(base_grand_total) as gross", "count(name) as count"]      # never an alias that is a database word, such as "change":
# the customers' release passes it to the database unquoted (HTTP 500 on a demo site, 10 Dec)
SALE_FIELDS = ["pos_profile as till", "custom_pos_terminal as terminal", "owner as cashier", "customer", "posting_time",
               "is_return"]   # one row a sale:
# who rang it, when, and whether a customer was named (compared with the till's cash customer, then only counted)
INVOICE_FIELDS = ["set_warehouse as store", "return_against.set_warehouse as against_store", "sum(base_net_total) as net", "count(name) as count"]
OPENING_FIELDS = ["name", "pos_profile", "user", "status", "period_start_date", "pos_closing_entry",
                  "custom_shift_start_on_terminal"]   # the till day's terminal: the till sets it with the active one and
# never clears it (a suspend or a closing clears only the active one)
REPORT_FIELDS = ["name", "flash_date", "company", "workflow_state", "sales", "worked_out_at"]
NOT_SET_UP = ("The daily flash is not set up yet: no key from this site has reached it. Ask whoever looks after "
              "iVendNext to check that the app's user has its key and to press Connect again on the app.")
REFUSED = ("The daily flash may not read the day's sales, tills or report, or write the flash. Ask whoever looks after "
           "iVendNext to check the app's user and its role.")
NOT_UPDATED = "not updated yet"      # a site on a version before 0.4 has no such record type, and refuses it (403)
CONNECT_AGAIN = " Then press Connect again on the app."    # many retailers: a new key reaches the service only that way
LATE = ("Your iVendNext took the press's time, so nothing was written. Press again in a minute. A Draft flash of the last "
        "four days is also worked out again every hour; a reopened one only when you press.")
REPORT_REFUSED = ("The daily flash could not run {0}: check that the app's role is on it (the install adds it; see Role "
                  "Permission for Page and Report) and that the report is switched on.")
AT_A_STEP = "{0} is at {1}, so its figures stay as they are. To work it out again, have it sent back or reopened first (a step in Actions)."
APPROVED_ALREADY = "{0} is approved: its figures stay as they were sent. Reopen it first to work it out again."


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code = code            # the retailer's HTTP status, when it answered one
        self.kind = kind            # the retailer's error type (exc_type), never its message


class ReportRefused(TenantError):
    """A report refused the app's user: 417 (a right missing on a filter's record type, the report's record type, or
    the report switched off) or 403 (the role not on the report)."""

    def __init__(self, report: str, code: int | None):
        super().__init__(f"POST {report} -> HTTP {code}", code, "")
        self.report = report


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
    """The service's only door into iVendNext: the record API and ``run_report``, as the integration user."""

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

    def rows(self, doctype: str, fields: list, filters: list, timeout: float | None = None, group_by: str = "",
             order_by: str = "", limit: int = 0) -> list:
        query = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if order_by:
            query["order_by"] = order_by
        if group_by:
            query["group_by"] = group_by
        return [r for r in self._data("GET", doctype, query=query, kind=list, timeout=timeout) if isinstance(r, dict)]

    def insert(self, doctype: str, body: dict, timeout: float | None = None) -> dict:
        return self._data("POST", doctype, body, timeout=timeout)

    def update(self, doctype: str, name: str, body: dict, timeout: float | None = None) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body, timeout=timeout)

    def me(self, timeout: float | None = None) -> str:
        """The user this door signs in as."""
        return self._open("GET", f"{self.base}/api/method/{ME}", ME, None, "application/json", timeout).get("message") or ""

    def trading_day(self, day: datetime.date, timeout: float | None = None) -> dict:
        """The week and the period ``day`` is in, by the retailer's own trading calendar."""
        got = self._open("GET", f"{self.base}/api/method/{TRADING_DAY}?day={day.isoformat()}", TRADING_DAY, None, "application/json", timeout).get("message")
        if not isinstance(got, dict) or not {"week", "period"} <= set(got):
            raise TenantError(f"GET {TRADING_DAY} -> an answer with no data")
        return got

    def report(self, name: str, filters: dict, timeout: float | None = None) -> dict:
        """``run_report``: the report's columns and rows, as the integration user reads them. Run now, also once iVendNext has
        moved the report to the background (it does after one run of over 15 seconds, anyone's)."""
        body = urllib.parse.urlencode({"report_name": name, "filters": json.dumps(filters), "ignore_prepared_report": 1}).encode()
        try:
            return self._open("POST", f"{self.base}/api/method/{RUN_REPORT}", name, body,
                              "application/x-www-form-urlencoded", timeout)
        except TenantError as e:
            if e.code in (403, 417):
                raise ReportRefused(name, e.code) from None
            if str(e).endswith(("TimeoutError", "timeout")):       # a read: nothing was written (Python 3.9 says timeout)
                raise TenantError(f"POST {name} ran out of time") from None
            raise


def chunks(names) -> list:
    """The names in lists whose ``in`` filter, as the address carries it, stays within ``CHUNK_BYTES`` (S93's)."""
    out, size = [], CHUNK_BYTES
    for n in sorted(names):
        w = len(urllib.parse.quote_plus(json.dumps(n))) + 4
        if size + w > CHUNK_BYTES:
            out.append([])
            size = 0
        out[-1].append(n)
        size += w
    return out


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


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("FLS_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but FLS_PREFIX is not (IVENDNEXT FLS for the App library's app)")
        fls.use_prefix(prefix or "PP FLS")
        self.tenants, self.now, self.clock = tenants, now, clock
        self._zones: dict = {}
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

    def settings(self, door, site: str, t: Clock) -> tuple:
        """(the site's time zone, the day its week starts on), from System Settings, which the app's role may read, kept an hour."""
        kept = self._zones.get(site)
        if not kept or self.clock() - kept[0] >= ZONE_KEEP_S:
            got = door.doc("System Settings", "System Settings", timeout=t.left()) or {}
            kept = self._zones[site] = (self.clock(), (zone_of(got.get("time_zone") or SITE_DEFAULT_ZONE), got.get("first_day_of_the_week") or ""), {})
        return kept[1]

    def zone(self, door, site: str, t: Clock):
        return self.settings(door, site, t)[0]

    def calendar(self, door, site: str, day: datetime.date, t: Clock) -> tuple:
        """(the day its week starts on, its trading period or None) of ``day``, asked of the site's own trading calendar (0.9) once and
        kept as the settings are. A site on a release without it, or one that refuses it to the app, has the weeks of its System
        Settings and calendar months."""
        starts = self.settings(door, site, t)[1]
        kept = self._zones[site][2]
        if day not in kept:
            try:
                kept[day] = periods.calendar_of(door.trading_day(day, timeout=t.left()))
            except TenantError as e:
                if e.code not in (403, 404, 417):
                    raise
                kept[day] = starts, None
        return kept[day]

    def site_now(self, door, site: str, t: Clock) -> datetime.datetime:
        """The site's own date and time."""
        return datetime.datetime.fromtimestamp(self.now(), self.zone(door, site, t))

    @staticmethod
    def together(calls: list) -> list:
        """Each call's answer, in order, the calls made side by side; the first failure is raised."""
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(READERS, len(calls))) as pool:
            return list(pool.map(lambda f: f(), calls))

    # ---- one work-out ----------------------------------------------------------------------------------------------

    def read(self, door, day: datetime.date, company: str, t: Clock) -> dict:
        """Every answer a day's flash needs, read side by side: a far retailer pays one round of waits."""
        d, ly = day.isoformat(), fls.last_year(day).isoformat()
        nxt = (day + datetime.timedelta(days=1)).isoformat()

        def tills_sold(on):
            return lambda: door.rows("POS Invoice", TILL_FIELDS, [["docstatus", "=", 1], ["company", "=", company],
                                                                  ["posting_date", "=", on], NOT_SOLD,
                                                                  # a payment on account or a layaway instalment at the
                                                                  # till is a sale with nothing sold: not counted
                                                                  ["base_net_total", "!=", 0]],
                                     timeout=t.left(), group_by="pos_profile, custom_pos_terminal")

        def invoiced(on):     # an order's sale is here: the invoice its hand-over made, or the one the back office billed it with
            return lambda: door.rows("Sales Invoice", INVOICE_FIELDS, [["docstatus", "=", 1], ["company", "=", company],
                                                                       ["posting_date", "=", on], *INVOICED],
                                     timeout=t.left(), group_by="set_warehouse, return_against.set_warehouse")

        names = ["tills", "stores", "company", "till", "invoices", "ly_till", "ly_invoices", "tenders", "targets",
                 "opened", "still_open", "closings", "sales"]
        got = self.together([
            lambda: door.rows("POS Profile", ["name", "warehouse", "company", "customer"], [], timeout=t.left()),
            # every field, so a site whose stores have no cash customer field still answers (naming a field a record
            # type lacks is refused with HTTP 417)
            lambda: door.rows("Warehouse", ["*"], [["company", "=", company], ["is_group", "=", 0]],
                              timeout=t.left()),
            lambda: door.doc("Company", company, timeout=t.left()),
            tills_sold(d), invoiced(d), tills_sold(ly), invoiced(ly),
            lambda: door.report(fls.TENDER_REPORT, {"report_by": "POS", "from_date": d, "to_date": d, "warehouse": "",
                                                    "pos": "", "cashier": "", "tender": ""}, timeout=t.left()),
            lambda: door.rows(fls.TARGET, TARGET_FIELDS, [["target_date", "=", d]], timeout=t.left()),
            lambda: door.rows("POS Opening Entry", OPENING_FIELDS,
                              [["docstatus", "=", 1], ["company", "=", company], ["period_start_date", ">=", d],
                               ["period_start_date", "<", nxt]], timeout=t.left()),
            lambda: door.rows("POS Opening Entry", OPENING_FIELDS,
                              [["docstatus", "=", 1], ["company", "=", company], ["status", "=", "Open"],
                               ["period_start_date", "<", d]], timeout=t.left()),
            # every closing still Queued or Failed, whatever its day: a few rows, and its till day stays Open until it
            # is merged, so the till days read above hold it
            lambda: door.rows("POS Closing Entry", ["name", "status", "pos_opening_entry"],
                              [["company", "=", company], ["status", "in", ["Queued", "Failed"]]], timeout=t.left()),
            # the day's till sales one by one, as the sums above count them: who named a customer, and when each sale was
            lambda: door.rows("POS Invoice", SALE_FIELDS, [["docstatus", "=", 1], ["company", "=", company],
                                                           ["posting_date", "=", d], NOT_SOLD,
                                                           ["base_net_total", "!=", 0]],
                              timeout=t.left()),
        ])
        return dict(zip(names, got))

    def work_out(self, door, site: str, name: str, t: Clock, doc: dict | None = None) -> tuple[str, str]:
        """(what happened, its level): the report's figures written, unchanged, or why not."""
        doc = doc or door.doc(fls.REPORT, name, timeout=t.left())
        state = doc.get("workflow_state")
        if state not in (None, "", fls.DRAFT, fls.REOPENED):     # approved, or at a step the retailer added
            return (APPROVED_ALREADY if state == fls.APPROVED else AT_A_STEP).format(name, state), "warning"
        day = fls.day_of(doc)
        if isinstance(day, str):
            return day, "warning"
        day, company = day
        got = self.read(door, day, company, t)
        tills = fls.tills_of(got["tills"], company)
        try:
            new = fls.figures(day, company, (got["company"] or {}).get("default_currency") or "", tills,
                              {r["name"] for r in got["stores"] if r.get("name")}, got["till"], got["invoices"],
                              got["ly_till"], got["ly_invoices"], fls.table(got["tenders"], fls.TENDER_REPORT),
                              got["targets"], fls.not_closed(got["opened"] + got["still_open"], got["closings"], day),
                              got["sales"], fls.cash_of(got["tills"], got["stores"], company),
                              fls.store_offsets(got["stores"], self.zone(door, site, t), day))
        except ValueError as e:
            return f"{name}: {e}. Nothing was written.", "warning"
        version = fls.next_version(doc)
        if not version and not fls.changed(doc, new):
            return f"No change since it was last worked out. {new['summary']}", "success"
        if t.rest() < SAVE_FROM:
            return LATE, "warning"
        at = self.site_now(door, site, t).strftime("%Y-%m-%d %H:%M:%S")
        door.update(fls.REPORT, name, {**new, **version, "worked_out_at": at},
                    timeout=t.left(SAVE_S if t.end is not None else None))     # the pass: nobody waits on its save
        lead = f"Version {version['flash_version']} worked out. " if version else "Worked out. "
        return lead + new["summary"], "success"

    # ---- the press -------------------------------------------------------------------------------------------------

    def press(self, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site, secrets, door = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(fls.verify(ts, sig, raw, s.decode()) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the point itself does not run
            return testcall.answer(SUB)
        try:
            name, _user = fls.report_of_press(json.loads(raw))
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if door is None:
            return 200, fls.message(NOT_SET_UP, "warning")
        try:
            return 200, fls.message(*self.work_out(door, site, name, Clock(BUDGET_S, READ_S, self.clock)))
        except ReportRefused as e:      # before the 401/403 arm: a report names what to fix
            return 200, fls.message(REPORT_REFUSED.format(e.report), "warning")
        except TenantError as e:
            if e.code in (401, 403):    # the retailer refused the app's user: say so
                return 200, fls.message(REFUSED + (CONNECT_AGAIN if self.app else ""), "warning")
            if e.code == 404:
                return 200, fls.message(f"{name}, its company or a report was not found.", "warning")
            if str(e).endswith("ran out of time"):
                return 200, fls.message(LATE, "warning")
            # the retailer tells the user "did not answer in time. Check the record before you try again"
            return 502, {"error": str(e)}

    # ---- the scheduled pass ----------------------------------------------------------------------------------------

    def pass_site(self, door, site: str) -> dict:
        """Yesterday's report for each company that sold, made and worked out; the recent drafts worked out again."""
        t = Clock(None, PASS_READ_S, self.clock)
        self._zones.pop(site, None)         # a pass reads the site's settings again: a week's first day changed since is in this one
        today = self.site_now(door, site, t).date()
        day = today - datetime.timedelta(days=1)
        d = day.isoformat()
        sold = set()                # an order counts here: its deposit is takings, and its till day may not be closed
        for doctype, more in (("POS Invoice", []), ("Sales Invoice", INVOICED)):
            for r in door.rows(doctype, ["company", "count(name) as count"],
                               [["docstatus", "=", 1], ["posting_date", "=", d]] + more, timeout=t.left(),
                               group_by="company"):
                if r.get("company") and fls._num(r.get("count")):
                    sold.add(r["company"])
        since = (day - datetime.timedelta(days=RECENT_DAYS - 1)).isoformat()
        have = door.rows(fls.REPORT, REPORT_FIELDS, [["flash_date", ">=", (day - datetime.timedelta(days=SHUT_DAYS - 1)).isoformat()]], timeout=t.left())
        out = {"made": 0, "worked": 0, "unchanged": 0, "failed": 0}
        # an older one that was made and never worked out, since a read failed in that hour, is worked out too
        todo = [r for r in have if r.get("workflow_state") == fls.DRAFT and (str(r.get("flash_date"))[:10] >= since or not r.get("worked_out_at"))]
        for company in sorted(sold - {r.get("company") for r in have if str(r.get("flash_date"))[:10] == d}):
            todo.append(door.insert(fls.REPORT, {"flash_date": d, "company": company}, timeout=t.left()))
            out["made"] += 1
        try:
            for company, on in self.shut_days(door, have, sold, day, t):
                todo.append(door.insert(fls.REPORT, {"flash_date": on, "company": company}, timeout=t.left()))
                out["made"] += 1
        except TenantError as e:        # never in the way of a day that sold: the next pass looks again
            out["failed"] += 1
            print(json.dumps({"pass_failed": site, "report": "shut days", "error": str(e)}), flush=True)
        for r in todo:
            try:
                what, level = self.work_out(door, site, r["name"], t)
                if level == "warning":      # nothing written, and why: in the log for whoever looks after the app
                    out["failed"] += 1
                    print(json.dumps({"pass_failed": site, "report": r.get("name"), "why": what[:200]}), flush=True)
                    continue
                out["unchanged" if what.startswith("No change") else "worked"] += 1
            except TenantError as e:
                out["failed"] += 1
                print(json.dumps({"pass_failed": site, "report": r.get("name"), "error": str(e)}), flush=True)
        for what, work in (("visits", self.pass_visits), ("periods", self.pass_periods)):     # never in the flash's way
            try:
                out[what] = work(door, site, today, t)
            except TenantError as e:
                out[what] = NOT_UPDATED if e.code in (403, 404) else f"failed: {e}"
            except Exception as e:      # noqa: BLE001 — one site's odd record never costs the next retailer its flash
                out[what] = f"failed: {type(e).__name__}"
        return out

    def shut_days(self, door, have: list, sold: set, yesterday: datetime.date, t: Clock) -> list:
        """[(company, day)]: each day of the last ``SHUT_DAYS`` with no flash on which the whole company sold nothing, and sold on last
        year's same weekday (or imported that day's sales with its targets). Its flash holds last year's sales, which the week, the month
        and the season would lose. Only after a flash with sales in those days: never before the app came, nor for a company that no
        longer trades. ``have``: the flashes of those days; ``sold``: the companies that sold yesterday."""
        held, first = {(r.get("company"), str(r.get("flash_date"))[:10]) for r in have}, {}
        for r in have:
            if fls._num(r.get("sales")):
                first[r["company"]] = min(first.get(r["company"], "9"), str(r["flash_date"])[:10])
        days = [yesterday - datetime.timedelta(days=i) for i in range(SHUT_DAYS)]
        bare = {(c, d.isoformat()) for c, since in first.items() for d in days if d.isoformat() > since} - held - {(c, yesterday.isoformat()) for c in sold}
        if not bare:
            return []
        on = sorted({d for _, d in bare})
        before = {fls.last_year(datetime.date.fromisoformat(d)).isoformat(): d for d in on}

        def sales(doctype, dates, more):
            return lambda: {(r.get("company"), str(r.get("posting_date"))[:10]) for r in door.rows(
                doctype, ["company", "posting_date", "count(name) as count"], [["docstatus", "=", 1], ["posting_date", "in", dates], *more],
                timeout=t.left(), group_by="company, posting_date") if fls._num(r.get("count"))}
        some = ["base_net_total", "!=", 0]
        now, billed, ly, ly_billed, imported = self.together([
            sales("POS Invoice", on, []), sales("Sales Invoice", on, INVOICED), sales("POS Invoice", sorted(before), [NOT_SOLD, some]),
            sales("Sales Invoice", sorted(before), [*INVOICED, some]),
            lambda: door.rows(fls.TARGET, ["store", "target_date"], [["target_date", "in", on], ["last_year", ">", 0]], timeout=t.left())])
        last = {(c, before[d]) for c, d in ly | ly_billed}
        if imported:
            of = {w["name"]: w.get("company") for w in door.rows("Warehouse", ["name", "company"], [["is_group", "=", 0]], timeout=t.left())}
            last |= {(of.get(r.get("store")), str(r.get("target_date"))[:10]) for r in imported}
        return sorted((bare & last) - now - billed)

    # ---- store visitors (0.4) --------------------------------------------------------------------------------------

    def pass_visits(self, door, site: str, today: datetime.date, t: Clock) -> dict:
        """The door counts someone sent or changed since the app last saved them, the oldest first, and every one of the last four
        days again, for the sales that came late. What is left when the time is up is the next pass's."""
        end = self.clock() + VISITS_S
        since, me = today - datetime.timedelta(days=RECENT_DAYS), door.me(t.left())
        fresh = [["modified_by", "!=", me], ["day", "<", since.isoformat()]]
        out = {"written": 0, "left": 0}
        recent = door.rows(fls.VISITORS, VISIT_FIELDS, [["day", ">=", since.isoformat()]], timeout=t.left())
        for i in range(0, len(recent), BATCH):
            out["written"] += self.count_visits(door, site, me, recent[i:i + BATCH], today, t)
        again = self.counted_twice(door, t)
        for i in range(0, len(again), BATCH):
            if self.clock() >= end:
                break
            out["written"] += self.count_visits(door, site, me, self.named(door, fls.VISITORS, VISIT_FIELDS, again[i:i + BATCH], t), today, t)
        seen: set = set()
        while self.clock() < end:
            batch = door.rows(fls.VISITORS, VISIT_FIELDS, fresh, timeout=t.left(), order_by="day asc", limit=BATCH)
            if not batch or {r["name"] for r in batch} <= seen:        # nothing new, or none of them could be saved
                break
            seen |= {r["name"] for r in batch}
            out["written"] += self.count_visits(door, site, me, batch, today, t)
        else:
            out["left"] = 1
        return out

    @staticmethod
    def more_than_one(door, doctype: str, day: str, within: list, t: Clock) -> bool:
        """Whether any store has more than one record for a day (0.10): one row is read."""
        top = door.rows(doctype, ["store", day, "count(name) as held"], within, timeout=t.left(), group_by=f"store, {day}", order_by="held desc", limit=1)
        return any(fls._num(r.get("held")) > 1 for r in top)

    def counted_twice(self, door, t: Clock) -> list:
        """The door counts of a store and day with more than one that do not say so yet, and those that still say so once the other is
        deleted (0.10). An older day is worked out again for no other reason."""
        note = ["name", "store", "day", "note"]
        if self.more_than_one(door, fls.VISITORS, "day", [], t):
            rows = door.rows(fls.VISITORS, note, [], timeout=t.left())
        else:
            rows = door.rows(fls.VISITORS, note, [["note", "like", f"%{visits.OTHER}%"]], timeout=t.left())
        held: dict = {}
        for r in rows:
            held.setdefault((r["store"], str(r["day"])[:10]), []).append(r)
        return sorted(r["name"] for same in held.values() for r in same if (len(same) > 1) != (visits.OTHER in (r.get("note") or "")))

    def count_visits(self, door, site: str, me: str, batch: list, today: datetime.date, t: Clock) -> int:
        """Who bought on these records' days, and each one's last seven days, with those of the six days after it. How many were
        written. A save that someone else's save came before is left for the next pass."""
        recs = {r["name"]: r for r in batch if visits.day_of(r.get("day"))}
        if not recs:
            return 0
        for r in recs.values():
            r.update(at=visits.day_of(r["day"]))
        first, last = min(r["at"] for r in recs.values()), max(r["at"] for r in recs.values())
        near, asked = datetime.timedelta(days=visits.WEEK - 1), {(r["store"], r["at"]) for r in recs.values()}
        others = {r["name"]: r for r in self.named(door, fls.VISITORS, VISIT_FIELDS, {r["store"] for r in recs.values()}, t, "store",
                                                   [["day", ">=", (first - near).isoformat()], ["day", "<=", (last + near).isoformat()]]) if r["name"] not in recs}
        for n, r in list(others.items()):       # another count of a day asked for is worked out with it
            if (r["store"], visits.day_of(r["day"])) in asked:
                recs[n] = {**others.pop(n), "at": visits.day_of(r["day"])}
        counts = visits.which_count(recs.values())
        for r in recs.values():
            r.update(hours=[])
        for r in self.named(door, fls.VISITORS, ["name", "hours.name as row", "hours.hour as hour", "hours.visitors as visitors",
                                                 "hours.bought as bought", "hours.share as share", "hours.idx as idx"], recs, t):
            if r.get("row"):
                recs[r["name"]]["hours"].append({**r, "name": r["row"]})
        for r in recs.values():
            r["hours"].sort(key=lambda h: fls._num(h.get("idx")))
        stores = {r["store"] for r in recs.values()}
        profiles = {p["name"]: p["warehouse"] for p in door.rows("POS Profile", ["name", "warehouse"], [], timeout=t.left())
                    if p.get("warehouse") in stores}
        sold = self.who_bought(door, site, [(r["store"], r["at"]) for r in recs.values()], stores, profiles, t)
        new = {n: visits.figures(r["at"], today, r["hours"], sold.get((r["store"], r["at"]), {}), r["store"] in profiles.values(), counts.get(n))
               for n, r in recs.items()}
        days: dict = {}                     # {store: {day: (visitors, bought)}}: the days that are worked out
        for r, f in [*((r, new[n]) for n, r in recs.items()), *((r, r) for r in others.values())]:
            if f.get("share"):
                days.setdefault(r["store"], {})[visits.day_of(r["day"])] = (int(fls._num(f["visitors"])), int(fls._num(f["bought"])))
        moved = {(r["store"], r["at"] + datetime.timedelta(days=i)) for r in recs.values() for i in range(visits.WEEK)}
        saves = []
        for n, r in recs.items():
            f = {**new[n], "week_share": visits.week_of(r["at"], days.get(r["store"], {}))}
            if visits.changed(r, f) or r.get("modified_by") != me:
                saves.append((n, {**f, "counted_at": self.site_now(door, site, t).strftime("%Y-%m-%d %H:%M:%S"), "modified": r["modified"]}))
        for r in others.values():           # a day whose last seven now read otherwise; one not worked out yet waits its turn
            at = visits.day_of(r["day"])
            week = visits.week_of(at, days.get(r["store"], {}))
            if (r["store"], at) in moved and r.get("modified_by") == me and week != (r.get("week_share") or ""):
                saves.append((r["name"], {"week_share": week, "modified": r["modified"]}))
        return sum(self.together([lambda n=n, b=b: self.saved(door, fls.VISITORS, n, b, t) for n, b in saves])) if saves else 0

    @staticmethod
    def saved(door, doctype: str, name: str, body: dict, t: Clock) -> int:
        try:
            door.update(doctype, name, body, timeout=t.left())
            return 1
        except TenantError as e:
            if not e.code or e.code in (401, 403) or e.code >= 500:
                raise
            if e.kind != STALE:         # saved meanwhile: the next pass looks again. Any other refusal is this record's alone
                print(json.dumps({"not_saved": f"{doctype} {name}", "error": str(e), "kind": e.kind}), flush=True)
            return 0

    def named(self, door, doctype: str, fields: list, names, t: Clock, field: str = "name", more: list | None = None) -> list:
        """The rows whose ``field`` is one of ``names``, read in lists a request line can carry."""
        calls = [lambda c=c: door.rows(doctype, fields, [[field, "in", c], *(more or [])], timeout=t.left()) for c in chunks(names)]
        return [r for part in self.together(calls) for r in part] if calls else []

    def who_bought(self, door, site: str, asked: list, stores: set, profiles: dict, t: Clock) -> dict:
        """``{(store, day): {hour: sales}}`` of the days ``asked``, on each store's own clock (``visits.by_hour``)."""
        if not profiles:
            return {}
        held, zone = self.named(door, "Warehouse", ["*"], stores, t), self.zone(door, site, t)
        days = sorted({x for s, d in asked for x in visits.site_days(d, fls.store_offsets(held, zone, d).get(s, 0))})
        got = [r for d in days for r in self.named(
            door, "POS Invoice", BOUGHT_FIELDS, profiles, t, "pos_profile",
            [["docstatus", "=", 1], ["posting_date", "=", d.isoformat()],
             ["base_net_total", ">", 0],          # what a return took back is below 0, with a receipt or (no "is_return") without
             ["transaction_mode", "not in", list(visits.NOT_BOUGHT)]])]
        before = {r["before"] for r in got if r.get("mode") == visits.ORDER and r.get("before")}
        orders = {r["name"] for r in self.named(door, "POS Invoice", ["name"], before, t, more=[["transaction_mode", "=", visits.ORDER]])}
        return visits.by_hour(visits.bought_rows(got, orders), profiles, {d: fls.store_offsets(held, zone, d) for d in days})

    # ---- a week's, a month's and a season's sales against their targets (0.4, weeks 0.6) ---------------------------

    def pass_periods(self, door, site: str, today: datetime.date, t: Clock) -> dict:
        """The month of yesterday (the trading calendar's period, where the retailer keeps one), and its week with the seven before it, made for each company with a flash and a target in them, and every period worked out that ended
        no more than ``PERIOD_DAYS`` days ago (a week ``WEEK_KEPT``), that someone made or changed, that holds a flash saved in the last two days, or that was last
        worked out before the site had the figures of 0.5, 0.6's kind or 0.8's weeks. The weeks first: the others read them."""
        yesterday, out = today - datetime.timedelta(days=1), {"made": 0, "written": 0}
        me = door.me(t.left())
        have = door.rows(fls.PERIOD, ["*"], [], timeout=t.left())       # every field: a site not updated lacks ``at_rate``, and refuses its name
        starts, now = self.calendar(door, site, yesterday, t)
        name, first, last = now or periods.month_of(yesterday)
        within = [first.isoformat(), last.isoformat()]
        weeks = periods.weeks_of(yesterday, starts)
        flashes = door.rows(fls.REPORT, ["company", "flash_date", "target"], [
            ["flash_date", "between", [min(first, weeks[-1][1]).isoformat(), within[1]]]], timeout=t.left())
        sold = {r.get("company") for r in flashes if str(r["flash_date"])[:10] >= within[0]}
        there = {r["company"] for r in have if (str(r["from_date"])[:10], str(r["to_date"])[:10]) == tuple(within)}
        for company in sorted(sold - there - {None}):
            if self.targets_of(door, self.warehouses(door, company, t), first, last, t)[0]:
                # a trading period keeps its number when the retailer corrects the calendar, with other dates: the second name is for that
                for called in [name, f"{name}, {periods.short(first)} to {periods.short(last)}"][:2 if now else 1]:
                    try:
                        have.append(door.insert(fls.PERIOD, {"period_name": called, "company": company, "from_date": within[0], "to_date": within[1]},
                                                timeout=t.left()))
                        out["made"] += 1
                        break
                    except TenantError as e:
                        if e.code != 409:       # someone's own period has the month's name, with other dates: theirs stands
                            raise
        if any("stores_behind" in r for r in have):         # a site not updated could not tell a week from a month: it gets none
            out["made"] += self.make_weeks(door, weeks, [r for r in flashes if fls._num(r.get("target"))], have, me, t)
        noted = self.file_notes(door, have, starts, me, t)         # before the figures move: as the writer saw them
        seen = {"lines": {}, "stores": set(), "shares": {}, "weeks": None}
        if any("two_weeks" in r for r in have):
            seen["weeks"] = {(r["company"], str(r["from_date"])[:10], str(r["to_date"])[:10]): r["name"] for r in have}
        week = lambda r: (visits.day_of(r["to_date"]) - visits.day_of(r["from_date"])).days == 6       # noqa: E731
        moved = {(f.get("company"), str(f.get("flash_date"))[:10]) for f in door.rows(fls.REPORT, ["company", "flash_date"], [
            ["modified", ">=", yesterday.isoformat()]], timeout=t.left())}
        for r in sorted(have, key=lambda r: (not week(r), str(r["from_date"]))):
            a, b = str(r["from_date"])[:10], str(r["to_date"])[:10]
            since = (yesterday - datetime.timedelta(days=WEEK_KEPT if r.get("kind") == periods.WEEK else PERIOD_DAYS)).isoformat()
            before_it = (visits.day_of(a) - datetime.timedelta(days=7)).isoformat()       # a week's line reads the week before it too
            before = (r.get("at_rate") == 0 and fls._num(r.get("target"))) or ("stores_behind" in r and not r.get("kind")) or (
                "two_weeks" in r and not r["two_weeks"])      # worked out before the site had 0.5's figures, 0.6's or 0.8's
            if b < since and not before and r.get("modified_by") == me and not any(c == r["company"] and before_it <= d <= b for c, d in moved):
                continue
            try:
                out["written"] += self.add_up(door, site, r["name"], yesterday, me, t, seen)
            except TenantError as e:
                if not e.code or e.code == 401 or e.code >= 500:
                    raise
                print(json.dumps({"period_not_saved": r["name"], "error": str(e), "kind": e.kind}), flush=True)     # this one alone
        if noted is not None:
            self.list_stores(door, seen["stores"], t)
            if noted + self.notes_now(door, seen["lines"], t):
                out["notes"] = 1
        return out

    # ---- a planner's note against one store for one period (0.7) ---------------------------------------------------

    def file_notes(self, door, have: list, starts: str, me: str, t: Clock) -> int | None:
        """What each new note was written against, from its period's record before this pass works it out again. A week of the app's from
        another first day is let go of, so finance may delete it, and the note keeps the week's name; made again, it has its notes back.
        How many were written, or None on a site with no notes yet."""
        try:
            new = door.rows(fls.NOTE, NOTE_FIELDS, [["filed", "=", 0], ["period", "is", "set"]], timeout=t.left())
        except TenantError as e:
            if e.code in (403, 404):
                return None
            raise
        out, held = 0, {r["name"] for r in have if r.get("summary")}         # one not worked out yet has no figure and no currency: the next pass
        for period in sorted({n["period"] for n in new} & held):
            doc = door.doc(fls.PERIOD, period, timeout=t.left())
            out += sum(self.saved(door, fls.NOTE, n["name"], {**periods.then_of(doc, n["store"]), "modified": n["modified"]}, t) for n in new if n["period"] == period)
        if any("two_weeks" in r for r in have):         # a note filed before the update, whatever its period
            for n in door.rows(fls.NOTE, NOTE_FIELDS, [["filed", "=", 1], ["then_words", "is", "not set"]], timeout=t.left()):
                out += self.saved(door, fls.NOTE, n["name"], {"then_words": periods.in_words(fls._num(n.get("against")), n.get("vs_target"), False),
                                                              "now_words": periods.in_words(fls._num(n.get("against_now")), n.get("vs_target_now")), "modified": n["modified"]}, t)
        old = {r["name"] for r in have if r.get("kind") == periods.WEEK and r.get("owner") == me and not periods.starts_on(visits.day_of(r["from_date"]), starts)}
        for n in [*self.named(door, fls.NOTE, NOTE_FIELDS, old, t, "period"),
                  *door.rows(fls.NOTE, NOTE_FIELDS, [["filed", "=", 1], ["period", "is", "not set"]], timeout=t.left())]:
            name = f"{n['period_name']}-{n['company']}"
            want = name if name in held - old else ""
            if want != (n.get("period") or "") and n.get("filed"):
                out += self.saved(door, fls.NOTE, n["name"], {"period": want, "modified": n["modified"]}, t)
        return out

    def notes_now(self, door, lines: dict, t: Clock) -> int:
        """Each note's *now*, on the periods this pass worked out: ``lines`` by period. How many moved."""
        saves = []
        for n in self.named(door, fls.NOTE, NOTE_FIELDS, lines, t, "period"):
            against, share = periods.standing(lines[n["period"]], n["store"])
            if n.get("filed") and (abs(fls._num(n.get("against_now")) - against) >= 0.005 or n.get("vs_target_now") != share):
                saves.append((n["name"], {"against_now": against, "vs_target_now": share, "now_words": periods.in_words(against, share), "modified": n["modified"]}))
        return sum(self.together([lambda n=n, b=b: self.saved(door, fls.NOTE, n, b, t) for n, b in saves])) if saves else 0

    @staticmethod
    def list_stores(door, stores: set, t: Clock):
        """The stores a note may name: a planner may not read the retailer's warehouses, so the app lists those that have a line."""
        for s in sorted(stores - {r["name"] for r in door.rows(fls.STORE, ["name"], [], timeout=t.left())}):
            try:
                door.insert(fls.STORE, {"warehouse": s}, timeout=t.left())
            except TenantError as e:
                if not e.code or e.code == 401 or e.code >= 500:
                    raise
                print(json.dumps({"not_saved": f"{fls.STORE} {s}", "error": str(e), "kind": e.kind}), flush=True)

    @staticmethod
    def make_weeks(door, weeks: list, on_target: list, have: list, me: str, t: Clock) -> int:
        """Each of ``weeks`` that a company has a flash with a target in and no record of, made and added to ``have``. How many. A week the app
        made from another first day stands, and none is made over it: no day is in two of the app's weeks."""
        made = 0
        for name, first, last in weeks:
            a, b = first.isoformat(), last.isoformat()
            for company in sorted({r["company"] for r in on_target if r.get("company") and a <= str(r["flash_date"])[:10] <= b}):
                held = [(visits.day_of(r["from_date"]), visits.day_of(r["to_date"]), r.get("owner") == me) for r in have if r["company"] == company]
                if any((x, y) == (first, last) or ours and (y - x).days == 6 and x <= last and y >= first for x, y, ours in held):
                    continue
                try:
                    have.append(door.insert(fls.PERIOD, {"period_name": name, "company": company, "from_date": a, "to_date": b}, timeout=t.left()))
                    made += 1
                except TenantError as e:
                    if e.code != 409:       # someone's own period has the week's name: theirs stands
                        raise
        return made

    def warehouses(self, door, company: str, t: Clock) -> list:
        """The company's stores and the groups they sit in."""
        return door.rows("Warehouse", ["name", "warehouse_name", "parent_warehouse", "is_group"], [["company", "=", company]], timeout=t.left())

    def targets_of(self, door, places: list, first: datetime.date, last: datetime.date, t: Clock) -> tuple[list, list]:
        """(every target of the stores among ``places`` from ``first`` to ``last``, one a store and day, added up by store; [(store, day)] of
        those with more than one). The site adds them up, and each is read only where some store has two for a day."""
        stores, within = {w["name"] for w in places if not w.get("is_group")}, [["target_date", "between", [first.isoformat(), last.isoformat()]]]
        two = self.more_than_one(door, fls.TARGET, "target_date", within, t)
        fields, by_store = (TARGET_FIELDS, "") if two else (["store", "sum(amount) as amount"], "store")
        rows = [r for r in door.rows(fls.TARGET, fields, within, timeout=t.left(), group_by=by_store) if r.get("store") in stores]
        if not two:
            return rows, []
        rows, more = fls.one_a_day(rows)
        by: dict = {}
        for r in rows:
            by[r["store"]] = by.get(r["store"], 0.0) + fls._num(r.get("amount"))
        return [{"store": s, "amount": a} for s, a in by.items()], more

    def add_up(self, door, site: str, name: str, yesterday: datetime.date, me: str, t: Clock, seen: dict) -> int:
        """One period's figures, from its flashes' store lines; written when they changed or someone else saved it last. ``seen`` gathers
        its lines and their stores."""
        doc = door.doc(fls.PERIOD, name, timeout=t.left())
        first, last, company = visits.day_of(doc.get("from_date")), visits.day_of(doc.get("to_date")), doc.get("company")
        if not (first and last and company):
            return 0
        line = lambda f: f"`tab{fls.STORE_LINE}`.{f}"          # noqa: E731
        so_far = [["company", "=", company], ["flash_date", "between", [first.isoformat(), min(last, yesterday).isoformat()]]]
        by_store = lambda fields, only: lambda: door.rows(      # noqa: E731
            fls.REPORT, [f"{line('store')} as store", *(f"sum({line(f)}) as {f}" for f in fields)],
            [*so_far, [fls.STORE_LINE, *only]], timeout=t.left(), group_by=line("store"))
        held, sold, on_target, same = ([], [], [], []) if min(last, yesterday) < first else self.together([
            lambda: door.rows(fls.REPORT, ["name"], so_far, timeout=t.left()),
            by_store(("sales", "target", "last_year"), ("store", "is", "set")), by_store(("sales",), ("target", ">", 0)),
            by_store(("sales", "last_year"), ("like_for_like", "=", 1))])
        places, (starts, now) = self.warehouses(door, company, t), self.calendar(door, site, yesterday, t)
        whole, more = self.targets_of(door, places, first, last, t) if last >= first else ([], [])
        new = periods.figures(doc.get("period_name") or name, first, last, yesterday,
                              (door.doc("Company", company, timeout=t.left()) or {}).get("default_currency") or "", sold, on_target, whole, len(held), same, periods.areas_of(places),
                              periods.more_than_one(more, yesterday))
        new["kind"] = periods.kind_of(first, last, starts, doc.get("owner") == me, now, yesterday)
        seen["lines"][name] = new["lines"]
        seen["shares"][name] = periods.shares_of(new)
        if seen["weeks"] is not None:
            periods.add_weeks(new, self.two_weeks(door, starts, company, first, min(last, yesterday), seen, t))
        seen["stores"] |= {x["store"] for x in new["lines"]} & {w["name"] for w in places if not w.get("is_group")}
        if not periods.changed(doc, new) and doc.get("modified_by") == me:
            return 0
        try:
            door.update(fls.PERIOD, name, {**new, "modified": doc.get("modified")}, timeout=t.left())
        except TenantError as e:
            if e.kind != STALE:
                raise
            return 0
        return 1

    def two_weeks(self, door, starts: str, company: str, first: datetime.date, upto: datetime.date, seen: dict, t: Clock) -> list:
        """(its name, ``shares_of`` it) for each of the last two whole weeks ended by ``upto``, from the weeks' own records: those this pass worked
        out are in ``seen``, an older one is read once. None before the period's first day."""
        out = []
        for name, a, b in periods.last_two(upto, starts) if upto >= first else []:
            record = seen["weeks"].get((company, a.isoformat(), b.isoformat()))
            if record and record not in seen["shares"]:
                seen["shares"][record] = periods.shares_of(door.doc(fls.PERIOD, record, timeout=t.left()))
            out.append((name, seen["shares"].get(record) or {}))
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
        if path == "/fls/work":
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
    print(json.dumps({"listening": srv.server_address[1], "prefix": fls.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
