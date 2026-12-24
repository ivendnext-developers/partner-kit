#!/usr/bin/env python3
"""S93 — *Sales vs last year*: the service behind the Desk button *Compare* (standard library only).

    POST /svl/compare   the retailer's signed press of *Compare* on one comparison (``desk_action/1``)
                        →  200 {"message": …, "refresh": true}
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)
    a schedule ``pass`` (every 5 minutes): works out the comparisons too large for a press, which read *Working*

A press reads, with the app's own integration user's key (that user's rights, never the pressing user's): the comparison; the
stores, tills, companies and item groups; each day's sales by till and store and the old system's by month and store, which say
which months can be compared; then the sales' lines added up by item over those months, the site's own sums, in reads of at
most ``SALES_A_READ`` sales each; and the items' names. No sale, customer, cashier or payment is read: only sums. It writes the
comparison in one save. What a press cannot finish in its time it marks *Working*, and the pass finishes it.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user), IVN_WORK_SECRET (handed back at
    install as pp_svl:sub:compare), PORT (8080)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_svl), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
SVL_PREFIX (default PP SVL; IVENDNEXT SVL for the library's app)

    python3 service/app.py service/.env.local            # the web server
    python3 service/app.py --pass service/.env.local     # one pass
On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``), the press's checks, the pass and the web server are S74's (``samples/s74_lost_sales/service/app.py``, kit
``main`` ``d321ab53``): a defect there is a defect here. Report it on the Partner Programme's board.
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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import svl  # noqa: E402
import testcall  # noqa: E402

SUB = "compare"                      # the manifest's extension_subscriptions[].key
READ_BUDGET_S = 4.5                  # a press's reads; then its save. The retailer waits 10 seconds at most, a cold start first
BUDGET_S = 7.5                       # the whole press
READ_S = 4.5                         # one read, within the budget
SAVE_S = 4.0                         # the one save of up to 1,000 lines
PASS_READ_S = 60.0                   # one read in the scheduled pass, where nobody waits
RETAILER_S = 240.0                   # the most one comparison may take in the pass
PASS_SPARE_S = 60.0                  # the pass stops this long before the function's own time is up
READERS = 4                          # reads at once: the tills are selling meanwhile
SALES_A_READ = 50_000                # sales whose lines one read adds up
FEW_TILLS = 20                       # a store or a few: one month of them is one read
HEAD_MONTHS = 3                      # months of day totals in one read
CHUNK_BYTES = 1800                   # an "in" list as the address carries it: a site refuses a request line over 4,094 bytes
ITEMS_BY_NAME = 600                  # more items than this are read as the whole item list, a page at a time
ITEM_PAGE = 20_000
RETRY = (429, 502, 503, 504)         # the site is busy or being updated: the pass tries again
TILL, TILL_LINE = "POS Invoice", "POS Invoice Item"
INVOICE, INVOICE_LINE = "Sales Invoice", "Sales Invoice Item"
ITEM_FIELDS = ["name", "item_name", "item_group"]
NOT_SET_UP = ("Sales vs last year is not set up yet: no key from this site has reached it. Ask whoever looks after iVendNext to "
              "check that the app's user has its key and to press Connect again on the app.")
REFUSED = ("Sales vs last year may not read the sales, stores or items, or write the comparison. Ask whoever looks after iVendNext "
           "to check the app's user and its role.")
CONNECT_AGAIN = " Then press Connect again on the app."    # many retailers: a new key reaches the service only that way
LARGE = "This one is large. It is ready within about ten minutes: nothing to press."
BUSY = "This one is being worked out right now. Open it again in a few minutes."
SLOW = "Your iVendNext was slow to answer, so nothing was worked out. Press Compare again in a minute."
TOO_MUCH = "Too much for one comparison. Choose fewer months or fewer stores, then press Compare."
MEANWHILE = "Someone changed this comparison meanwhile, so nothing was written. Press Compare again."
FAILED = "Your iVendNext answered {0}. Press Compare again; if this stays, ask whoever looks after iVendNext."
STALE = "TimestampMismatchError"     # the record was saved after the service read it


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

    def rows(self, doctype: str, fields: list, filters: list, timeout: float | None = None, group_by: str = "", order_by: str = "",
             limit: int = 0) -> list:
        query = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if group_by:
            query["group_by"] = group_by
        if order_by:
            query["order_by"] = order_by
        return [r for r in self._data("GET", doctype, query=query, kind=list, timeout=timeout) if isinstance(r, dict)]

    def update(self, doctype: str, name: str, body: dict, timeout: float | None = None) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body, timeout=timeout)


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def _host(url: str) -> str:
    return (urllib.parse.urlsplit(url).netloc or "").lower()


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
    """No answer in the time there was (the budget spent, a read timed out, no connection)."""
    return e.code is None


def read_all(calls: list) -> None:
    """Each (read, what to do with one of its rows), the reads made side by side. The rows are added up as each answer comes, so a
    chain's answers are never all held at once."""
    lock = threading.Lock()

    def run(read, add):
        rows = read()
        with lock:
            for r in rows:
                add(r)
    together([lambda c=c: run(*c) for c in calls])


def together(calls: list) -> list:
    """Each call's answer, in order, the calls made side by side; the first failure is raised."""
    if not calls:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(READERS, len(calls))) as pool:
        return list(pool.map(lambda f: f(), calls))


def chunks(names) -> list:
    """The names in lists whose ``in`` filter, as the address carries it, stays within ``CHUNK_BYTES``."""
    out, size = [], CHUNK_BYTES
    for n in sorted(names):
        w = len(urllib.parse.quote_plus(json.dumps(n))) + 4              # the name and its ", " as urlencode sends them
        if size + w > CHUNK_BYTES:
            out.append([])
            size = 0
        out[-1].append(n)
        size += w
    return out


def _c(doctype: str, field: str) -> str:
    return f"`tab{doctype}`.{field}"


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("SVL_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but SVL_PREFIX is not (IVENDNEXT SVL for the App library's app)")
        svl.use_prefix(prefix or "PP SVL")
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

    def today(self) -> datetime.date:
        return datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc).date()

    # ---- the reads -------------------------------------------------------------------------------------------------

    def day_totals(self, door, at: svl.Place, months: list, totals: svl.Totals, t: Clock) -> list:
        """Each day's sales by till and by the invoices' store, and the old system's by month and store: what is held. Each read
        comes with what to do with one of its rows."""
        calls = []
        for years in ([svl.year_before(m) for m in months], months):
            for i in range(0, len(years), HEAD_MONTHS):
                part = years[i:i + HEAD_MONTHS]
                days = ["posting_date", "between", [part[0].isoformat(), svl.month_end(part[-1]).isoformat()]]
                for tills in self.tills(at):
                    calls.append((lambda d=days, w=tills: door.rows(
                        TILL, ["posting_date as day", "pos_profile as till", "sum(base_net_total) as sales", "count(name) as n"],
                        self.sold(at) + [d, ["base_net_total", "!=", 0]] + w, timeout=t.left(), group_by="posting_date, pos_profile"),
                        lambda r: totals.add_own("till", r.get("day"), at.tills.get(r.get("till")), r.get("sales"), r.get("n"))))
                calls.append((lambda d=days: door.rows(
                    INVOICE, ["posting_date as day", "set_warehouse as store", "return_against.set_warehouse as against_store",
                              "sum(base_net_total) as sales", "count(name) as n"], self.invoiced(at) + [d], timeout=t.left(),
                    group_by="posting_date, set_warehouse, return_against.set_warehouse"),
                    lambda r: totals.add_own("invoices", r.get("day"), at.store_of(r), r.get("sales"), r.get("n"))))
        named = [svl.key(m) for m in sorted({*months, *map(svl.year_before, months)})]
        for stores in self.old_stores(at):
            calls.append((lambda w=stores: door.rows(svl.OLD, ["month", "store", "sum(net_sales) as sales"], [["month", "in", named]] + w,
                                                     timeout=t.left(), group_by="month, store"),
                          lambda r: totals.add_old(r.get("month"), r.get("store"), r.get("sales"))))
        return calls

    @staticmethod
    def sold(at: svl.Place) -> list:
        return [["docstatus", "=", 1], ["company", "=", at.company], ["transaction_mode", "not in", list(svl.NOT_SOLD)]]

    @staticmethod
    def invoiced(at: svl.Place) -> list:
        """The invoices the till did not make: one a till's day close made (is_consolidated) is the till's sales again, and an opening
        invoice is a balance brought from the old system, whose sale is in the old system's rows."""
        return [["docstatus", "=", 1], ["company", "=", at.company], ["is_consolidated", "=", 0], ["is_opening", "!=", "Yes"]]

    @staticmethod
    def tills(at: svl.Place) -> list:
        """The filters that name the tills: none when every till of the company is asked for; no read at all for a store with no till."""
        return [[]] if at.every_till else [[["pos_profile", "in", c]] for c in chunks(at.tills)]

    @staticmethod
    def old_stores(at: svl.Place) -> list:
        return [[]] if at.whole and at.only_company else [[["store", "in", c]] for c in chunks(at.stores)]

    def by_item(self, door, ask: svl.Ask, at: svl.Place, days_sold: dict | None, months: list, tally: svl.Tally, t: Clock) -> list:
        """The sales of the months that count, both years, by item: from the sales' own lines where the comparison is about items, and the
        old system's. ``days_sold`` sizes the reads; None reads the months whole."""
        calls, by_store, by_month = [], ask.bucket == svl.STORE, ask.bucket == svl.MONTH

        def own(r, before, kind, month):
            store = at.store_of(r) if kind == "invoices" else at.tills.get(r.get("till")) if by_store else ""
            if store is not None:            # a payment on account has no line: the join gives one row, no item and nothing sold, which shows no line
                tally.add(before, (svl.month_on(month, 12 if before else 0) if by_month else store if by_store else ""), r["code"],
                          r.get("quantity"), r.get("sales"))

        more = (["store"] if by_store else ["month"] if by_month else []) if ask.lines else []       # else the old codes are only looked up
        fields, group = ["item_code as code", *more], ", ".join(["item_code", *more])
        for before, ms in ((True, [svl.year_before(m) for m in months]), (False, months)):
            for kind in ("till", "invoices") if ask.lines else ():
                for a, b in ([(m, svl.month_end(m)) for m in ms] if days_sold is None else svl.spans(days_sold[kind], ms, SALES_A_READ, by_month)):
                    days = ["posting_date", "between", [a.isoformat(), b.isoformat()]]
                    calls += [(f, lambda r, x=(before, kind, a): own(r, *x)) for f in self.line_reads(door, kind, at, days, by_store, t)]
            for w in self.old_stores(at):
                f = [["month", "in", [svl.key(m) for m in ms]]] + w
                calls.append((lambda f=f: door.rows(svl.OLD, [*fields, "sum(quantity) as quantity", "sum(net_sales) as sales"], f, timeout=t.left(), group_by=group),
                              lambda r, x=before: self.old_row(tally, ask, x, r)))
        return calls

    @staticmethod
    def by_totals(ask: svl.Ask, totals: svl.Totals, months: list, tally: svl.Tally) -> None:
        """By store or by month alone, the day totals already read are the answer."""
        for held in (totals.own, totals.old):
            for (m, store), sales in held.items():
                for before, month in ((False, m), (True, svl.month_on(m, 12))):
                    if month in months:
                        tally.add(before, month if ask.bucket == svl.MONTH else store, "", 0, sales)

    @staticmethod
    def old_row(tally: svl.Tally, ask: svl.Ask, before: bool, r: dict) -> None:
        tally.old_code(r.get("code"), r.get("sales"))
        if ask.lines:
            bucket = r.get("store") if ask.bucket == svl.STORE else ""
            if ask.bucket == svl.MONTH:
                bucket = svl.month_on(datetime.date.fromisoformat(f"{r.get('month')}-01"), 12 if before else 0)
            tally.add(before, bucket, r.get("code"), r.get("quantity"), r.get("sales"))

    def line_reads(self, door, kind: str, at: svl.Place, days: list, by_store: bool, t: Clock) -> list:
        """The reads of one run of days: the sales' lines, added up by item (and by till or by the invoice's store)."""
        line = TILL_LINE if kind == "till" else INVOICE_LINE
        sums = [f"{_c(line, 'item_code')} as code", f"sum({_c(line, 'stock_qty')}) as quantity", f"sum({_c(line, 'base_net_amount')}) as sales"]
        if kind == "till":
            by = ["pos_profile as till"] if by_store else []
            return [lambda w=w: door.rows(TILL, sums + by, self.sold(at) + [days] + w, timeout=t.left(),
                                          group_by=_c(line, "item_code") + (", pos_profile" if by_store else "")) for w in self.tills(at)]
        return [lambda: door.rows(INVOICE, [*sums, "set_warehouse as store", "return_against.set_warehouse as against_store"],
                                  self.invoiced(at) + [days], timeout=t.left(),
                                  group_by=f"{_c(line, 'item_code')}, set_warehouse, return_against.set_warehouse")]

    def items(self, door, tally: svl.Tally, t: Clock) -> dict:
        """{item: its Item row} of every code met. A code that is not in it is no item here."""
        codes = [c for k, c in tally.codes.items() if k]
        if len(codes) <= ITEMS_BY_NAME:
            got = together([lambda c=c: door.rows("Item", ITEM_FIELDS, [["name", "in", c]], timeout=t.left()) for c in chunks(codes)])
            return {svl.same(r["name"]): r for rows in got for r in rows}
        out, last = {}, ""
        while True:
            rows = door.rows("Item", ITEM_FIELDS, [["name", ">", last]], timeout=t.left(), order_by="name asc", limit=ITEM_PAGE)
            out.update((k, r) for r in rows if (k := svl.same(r["name"])) in tally.codes)
            if len(rows) < ITEM_PAGE:
                return out
            last = rows[-1]["name"]

    # ---- one comparison --------------------------------------------------------------------------------------------

    def compare(self, door, ask: svl.Ask, t: Clock) -> dict | str:
        """What to write on the comparison, or what to say when nothing can be compared."""
        warehouses, profiles, companies, groups = together([
            lambda: door.rows("Warehouse", ["name", "warehouse_name", "parent_warehouse", "is_group", "company"], [], timeout=t.left()),
            lambda: door.rows("POS Profile", ["name", "warehouse", "company"], [], timeout=t.left()),
            lambda: door.rows("Company", ["name", "default_currency"], [], timeout=t.left()),
            lambda: door.rows("Item Group", ["name", "parent_item_group"], [], timeout=t.left()) if ask.item_group else []])
        at = svl.place(ask, warehouses, profiles)
        if isinstance(at, str):
            return at
        over = [m for m in ask.months if m <= svl.last_over(ask.today)]
        totals, tally = svl.Totals(), svl.Tally()
        # one month of a few tills, the question asked most: its lines are read beside its day totals, one wait instead of two
        small = ask.lines and len(over) == 1 and len(at.tills) <= FEW_TILLS
        heads = self.day_totals(door, at, over, totals, t)
        read_all(heads + (self.by_item(door, ask, at, None, over, tally, t) if small else []))
        got = svl.months_of(ask, totals)
        if isinstance(got, str):
            return got
        months, left_out = got
        if not small:
            read_all(self.by_item(door, ask, at, totals.sales, months, tally, t))
        if not ask.lines:
            self.by_totals(ask, totals, months, tally)
        currency = next((svl.text(c.get("default_currency")) for c in companies if c.get("name") == at.company), "")
        return svl.result(ask, at, tally, totals, months, left_out, self.items(door, tally, t),
                          svl.under(groups, ask.item_group, "parent_item_group") if ask.item_group else None, currency)

    def held(self, doc: dict) -> bool:
        return doc.get("status") == svl.WORKING and svl.num(doc.get("working_until")) > self.now()

    def work(self, door, name: str) -> tuple[str, str]:
        """A press: (what happened, its level)."""
        t, reads = Clock(BUDGET_S, SAVE_S, self.clock), Clock(READ_BUDGET_S, READ_S, self.clock)
        doc = door.doc(svl.COMPARISON, name, timeout=reads.left())
        if self.held(doc):
            return BUSY, "warning"
        ask = svl.asked(doc, self.today())
        if isinstance(ask, str):
            return ask, "warning"
        try:
            out = self.compare(door, ask, reads)
        except TenantError as e:
            if not _late(e):
                raise
            # what the last work-out showed goes: a sentence and lines of another question would read as this one's
            self.save(door, doc, {"status": svl.WORKING, "compared": LARGE, "working_until": None, "lines": [], "sales": 0, "sales_before": 0, "change": 0,
                                  "change_pct": 0, "has_change_pct": 0}, t)
            return LARGE, "success"
        if isinstance(out, str):
            return out, "warning"
        self.save(door, doc, out, t)
        return out["compared"], "success"

    @staticmethod
    def save(door, doc: dict, body: dict, t: Clock) -> dict:
        """Written only if nobody saved the comparison since it was read (its ``modified``)."""
        return door.update(svl.COMPARISON, doc["name"], {"working_until": None, **body, "modified": doc.get("modified")}, timeout=t.left())

    # ---- the press -------------------------------------------------------------------------------------------------

    def press(self, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site, secrets, door = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(svl.verify(ts, sig, raw, s.decode()) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the extension point itself does not run
            return testcall.answer(SUB)
        try:
            name = svl.pressed(json.loads(raw))
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if door is None:
            return 200, svl.message(NOT_SET_UP, "warning")
        try:
            return 200, svl.message(*self.work(door, name))
        except TenantError as e:
            return 200, svl.message(self.why(e, name), "warning")

    def why(self, e: TenantError, name: str = "") -> str:
        """A failure in words that say what to do next."""
        if e.kind == STALE:
            return MEANWHILE
        if e.code in (401, 403):        # the retailer refused the app's user
            return REFUSED + (CONNECT_AGAIN if self.app else "")
        if e.code == 404:
            return f"{name} was not found."
        return SLOW if _late(e) else FAILED.format(f"HTTP {e.code}")

    # ---- the scheduled pass ----------------------------------------------------------------------------------------

    def pass_one(self, door, name: str, t: Clock, full: bool) -> str:
        """One *Working* comparison worked out while ``t`` lasts. ``full``: it had all the time one may take."""
        doc = door.doc(svl.COMPARISON, name, timeout=t.left())
        if doc.get("status") != svl.WORKING or self.held(doc):
            return "left"
        doc = {**doc, **door.update(svl.COMPARISON, name, {"working_until": str(int(self.now() + t.rest() + SAVE_S)), "modified": doc.get("modified")},
                                    timeout=SAVE_S)}
        ask = svl.asked(doc, self.today())
        try:
            out = self.compare(door, ask, t) if isinstance(ask, svl.Ask) else ask
            done = "done"
        except TenantError as e:
            if e.code in RETRY or (_late(e) and not full and t.rest() <= 0):          # its share was short: the next pass takes it
                self.save(door, doc, {}, Clock(None, PASS_READ_S))
                return "again"
            out, done = TOO_MUCH if _late(e) else self.why(e, name), "failed"
        body = {"status": svl.DRAFT, "compared": out} if isinstance(out, str) else out
        self.save(door, doc, body, Clock(None, PASS_READ_S))          # nobody waits on it: not cut by the comparison's own time
        return done

    def pass_site(self, door, t: Clock) -> dict:
        """Every comparison still *Working*, while the pass's time lasts; the oldest first."""
        out: dict = {}
        for r in door.rows(svl.COMPARISON, ["name"], [["status", "=", svl.WORKING]], timeout=t.left(), order_by="modified asc"):
            most = min(t.rest(), RETAILER_S)
            if most < READ_S:
                break
            try:
                what = self.pass_one(door, r["name"], Clock(most, PASS_READ_S, self.clock), most >= RETAILER_S)
            except TenantError as e:            # changed or deleted meanwhile, or the site is away: the next pass reads it afresh
                what = "missed"
                print(json.dumps({"pass_missed": r.get("name"), "error": str(e)}), flush=True)
            out[what] = out.get(what, 0) + 1
        return out

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        t = Clock(max(seconds - PASS_SPARE_S, 1.0), PASS_READ_S, self.clock)
        claimed = function.Claimed(self.store, seconds) if self.app else None
        sites = claimed.sites() if claimed else [self.site]
        for site in sites:
            try:
                _, _, door = self.retailer(site, claimed) if self.app else self.retailer(site)
                # a comparison starts afresh each pass, so each retailer gets the time one may take, not a share: it ends Done or too much
                share = Clock(max(min(t.rest(), RETAILER_S + PASS_READ_S), 1.0), PASS_READ_S, self.clock)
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
            return _json(200, {"ok": 1}) if path == "/health" else _json(404, {"error": "not found"})
        if method != "POST":
            return _json(404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        if path == "/svl/compare":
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
    print(json.dumps({"listening": srv.server_address[1], "prefix": svl.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
