#!/usr/bin/env python3
"""S68 — *Daily flash report*: the service that works out each day's flash (standard library only).

    POST /fls/work      the retailer's signed press of *Work out again* on one report (``desk_action/1``)
                        →  200 {"message": …, "refresh": true}
    GET  /health        200 {"ok": 1, "zones": …}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)
    a schedule ``pass`` (every hour): for each connected retailer, makes yesterday's report (the site's own day) for each
    company that sold, and works out again every report of the last four days still in Draft, so a till closed late is in
    by the morning. An unchanged report is not written again.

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
import shops  # noqa: E402
import testcall  # noqa: E402

SUB = "work"                         # the manifest's extension_subscriptions[].key
BUDGET_S = 7.0                       # the whole press; the retailer waits 10 seconds at most, a cold start first
READ_S = 5.0                         # one read, within the budget
SAVE_S = 4.0                         # the one save of the figures
SAVE_FROM = 1.0                      # seconds the save needs left: less, and nothing is written
PASS_READ_S = 30.0                   # one read in the scheduled pass, where nobody waits
READERS = 8                          # reads at once
RECENT_DAYS = 4                      # the pass works out again the flashes still in Draft of the last four days (a long weekend)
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
REPORT_FIELDS = ["name", "flash_date", "company", "workflow_state"]
NOT_SET_UP = ("The daily flash is not set up yet: no key from this site has reached it. Ask whoever looks after "
              "iVendNext to check that the app's user has its key and to press Connect again on the app.")
REFUSED = ("The daily flash may not read the day's sales, tills or report, or write the flash. Ask whoever looks after "
           "iVendNext to check the app's user and its role.")
CONNECT_AGAIN = " Then press Connect again on the app."    # many retailers: a new key reaches the service only that way
LATE = "Your iVendNext took the press's time, so nothing was written. Press again in a minute."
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

    def rows(self, doctype: str, fields: list, filters: list, timeout: float | None = None, group_by: str = "") -> list:
        query = {"fields": fields, "filters": filters, "limit_page_length": 0}
        if group_by:
            query["group_by"] = group_by
        return [r for r in self._data("GET", doctype, query=query, kind=list, timeout=timeout) if isinstance(r, dict)]

    def insert(self, doctype: str, body: dict, timeout: float | None = None) -> dict:
        return self._data("POST", doctype, body, timeout=timeout)

    def update(self, doctype: str, name: str, body: dict, timeout: float | None = None) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body, timeout=timeout)

    def report(self, name: str, filters: dict, timeout: float | None = None) -> dict:
        """``run_report``: the report's columns and rows, as the integration user reads them."""
        body = urllib.parse.urlencode({"report_name": name, "filters": json.dumps(filters)}).encode()
        try:
            return self._open("POST", f"{self.base}/api/method/{RUN_REPORT}", name, body,
                              "application/x-www-form-urlencoded", timeout)
        except TenantError as e:
            if e.code in (403, 417):
                raise ReportRefused(name, e.code) from None
            raise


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

    def zone(self, door, site: str, t: Clock):
        """The site's time zone (System Settings, which the app's role may read), kept an hour."""
        kept = self._zones.get(site)
        if kept and self.clock() - kept[0] < ZONE_KEEP_S:
            return kept[1]
        name = (door.doc("System Settings", "System Settings", timeout=t.left()) or {}).get("time_zone")
        zone = zone_of(name or SITE_DEFAULT_ZONE)
        self._zones[site] = (self.clock(), zone)
        return zone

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
            lambda: door.rows(fls.TARGET, ["store", "amount", "last_year"], [["target_date", "=", d]], timeout=t.left()),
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
        have = door.rows(fls.REPORT, REPORT_FIELDS, [["flash_date", ">=", since]], timeout=t.left())
        out = {"made": 0, "worked": 0, "unchanged": 0, "failed": 0}
        todo = [r for r in have if r.get("workflow_state") == fls.DRAFT]
        for company in sorted(sold - {r.get("company") for r in have if str(r.get("flash_date"))[:10] == d}):
            todo.append(door.insert(fls.REPORT, {"flash_date": d, "company": company}, timeout=t.left()))
            out["made"] += 1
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
