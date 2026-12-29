"""S65 — *Cash office*: the partner's service behind the retailer's three Desk buttons (since 1.1; five on a retailer still
on 1.0, whose two extra routes it keeps serving) (standard library only).

    POST /cof/safe       *Work out the safe* on an open safe day           →  200 {"message": …, "refresh": true}
    POST /cof/close      *Close the safe day* (1.0 only): worked out again, checked, closed
    POST /cof/banking    *Work out the banking* on a prepared banking
    POST /cof/handover   *Hand over* (1.0 only): worked out again, checked, handed over
    POST /cof/audit      *Work out the audit* on a cash audit
    a schedule ``pass`` (every 5 minutes, 0.5): the cash limit alerts of every connected retailer (``pass_site``)
    GET  /health         200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

On CitiXsys hosting it runs as a FUNCTION with a schedule, paid per call (app.json "runs": "function", "schedule";
``lambda_handler`` below).

It reads with the app's own integration user's key (that user's rights, never the pressing user's): the pressed
record; the store's POS Profiles; its submitted till days (POS Opening Entry) with their opening amounts and cash
movements, and closes (POS Closing Entry) with their counted methods, dated since the last closed safe day; the reasons
ticked *Cash to or from the safe*; the Mode of Payment types and the cash method's notes and coins; the store's bankings, safe days and *Treasury
above*; the till's spot counts. Since 0.6, for a store that keeps shortages as owed, also the closes' own differences, whether the
till day was a team's, and the day's cancelled closes with their reviews. It writes only the pressed record and, from *Work out the safe*, a variance review
for each close with a difference that has none, and (1.1) the till's store expenses of the closes it counts for the first
time. Since 1.1, *Close the day* and *Hand over* are the workflow's steps for the people's roles, each with a condition;
on a retailer still on 1.0 the service keeps answering its *Close the safe day* and *Hand over* buttons, which work the
record out again and move it on only when it adds up and is complete. Every write
of the pressed record carries its ``modified`` as read, so a press never writes over someone's edit. A press reads for
at most ``BUDGET_S`` seconds; past it, it writes nothing and the site says the press did not answer in time.

ONE RETAILER (an env file):
    PP_BASE, PP_KEY, PP_SECRET (the integration user), PP_SAFE_SECRET, PP_BANKING_SECRET and PP_AUDIT_SECRET
    (handed back at install as pp_cof:sub:<key>; on 1.0 also PP_CLOSE_SECRET and PP_HANDOVER_SECRET), PP_PORT (8165)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_cof), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
COF_PREFIX (default PP COF; IVENDNEXT COF for the library's app) · PORT (default 8080)

    python3 service/app.py service/.env.local
    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
"""

from __future__ import annotations

import concurrent.futures
import datetime
import http.client
import json
import os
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
import cof  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

KEYS = ("safe", "close", "banking", "handover", "audit")       # the manifest's extension_subscriptions[].key; close and
# handover are 1.0's buttons alone (0.2 has the workflow's steps): kept for a retailer not yet updated
ONLY_1_0 = ("close", "handover")
ROUTES = {f"/cof/{k}": k for k in KEYS}
STALE = "TimestampMismatchError"     # the site's refusal of a write whose ``modified`` is not the row's own
RIGHTS_KINDS = ("PermissionError", "WorkflowPermissionError")   # a 417 that is a rights problem
READ_S = 6                           # one read may take this long, within BUDGET_S; the site waits 10 seconds at most,
                                     # and a hosted function's cold start (about 2.5 s, APPF run 9) comes first
BUDGET_S = 7.0                       # the whole press: past it, the press stops before it writes anything
SIDE = 8                             # reads (and the reviews' writes) made side by side
CHUNK = 100                          # names a read: the address stays short
RECOUNT_DAYS = 7                     # 0.7: a till day counted again up to a week after its safe day is still that day's
BANKINGS = 200                       # 0.7: the store's newest bankings, months of them: whether each is out is worked out here
# 0.5, the cash limit pass: nobody waits for it, so a read may take longer
PASS_READ_S = 30
DAYS_A_READ = 60                     # till days a read (a site refuses an address over 4,094 bytes)
VERSIONS = "ivendnext_mpos.api.v1.get_versions"
VERSIONS_S = 3600                    # the site's version is read once an hour
TILL_APP = "ivendnext_mpos"
# 0.2: the till's store expenses of the safe day's till days, one row a line (the till writes one line an expense)
EXPENSE_FIELDS = ["name", "posting_date", "owner", "pos_opening_entry", "`tabStore Expense Detail`.expense_type as expense_type",
                  "`tabStore Expense Detail`.base_amount as amount"]
EXPENSE_OUT = ("expense_lines", "till_expenses", "expenses_limit", "expenses_over")
NOT_SET_UP = ("Cash office is not set up yet: no key from this site has reached it. Ask your manager to check that "
              "the app's user has its key and, if the site could not reach the app, or a key was lost or changed, to "
              "press Connect again on the app.")
REFUSED = ("Cash office may not read the tills' days and closes or write its records. Ask your manager to check the "
           "app's user, its role and its rights (the app's set-up names them).")
CONNECT_AGAIN = " Then press Connect again on the app."    # many retailers: a new key reaches the service only that way
CHANGED = "The record was changed while this press read it. Open it again and press once more."
GONE = "This record was not found. Open it again from the list."
NOT_OPEN = "This safe day is closed. Treasury (Accounts Manager) can reopen it."
NOT_PREPARED = "This banking was handed over or cancelled. Make a new banking instead."
# a state the retailer added before the app's last one: worked out in the first state only, so no figure changes behind
# the person who checked it
WAITING = "This {} is at {}. To work it out again, have it sent back to {} first (a step in Actions)."
NO_STORE = "Choose the store and the date first, then save."
EARLIER_OPEN = ("Safe day {} of {} is still open. Close it first: its count is this day's "
                "opening.")
EARLIER_WAITS = "Safe day {} of {} is at {}, not closed yet. Close it first: its count is this day's opening."
NO_SAFE_DAY = "Choose the safe day this banking is from, then save."
SAFE_OPEN = "Close safe day {} first: the banking is worked out from its count."
NO_NOTES = ("The cash method has no notes and coins set up. Ask your manager to add them on its Mode of Payment "
            "(Currency Denomination), then press again.")


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code = code            # the site's HTTP status, when it answered one
        self.kind = kind            # the site's error type (exc_type), never its message


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


def _kind(e: urllib.error.HTTPError) -> str:
    """The site's error type from its error body (``exc_type``): a name the service branches on, never shown."""
    try:
        kind = json.loads(e.read(64 * 1024) or b"{}").get("exc_type")
    except (OSError, ValueError, http.client.HTTPException, AttributeError):
        return ""
    return kind if isinstance(kind, str) and kind.isidentifier() else ""


class Tenant:
    """The service's only door into iVendNext: the record API, as the integration user (token key:secret)."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = 3):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _call(self, method: str, path: str, body: dict | None = None, query: dict | None = None,
              timeout: float | None = None) -> dict:
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        return self._open(method, url, path.split("/")[0], body, timeout)

    def _open(self, method: str, url: str, what: str, body: dict | None, timeout: float | None) -> dict:
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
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

    def _data(self, method: str, path: str, body: dict | None = None, query: dict | None = None, kind=dict,
              timeout: float | None = None):
        try:
            data = self._call(method, path, body, query, timeout)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"{method} {path.split('/')[0]} -> an answer with no data") from None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {path.split('/')[0]} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str, timeout: float | None = None) -> dict:
        return self._data("GET", f"{doctype}/{name}", timeout=timeout)

    def versions(self, timeout: float | None = None) -> dict:
        """The site's apps and their versions."""
        try:
            out = self._open("GET", f"{self.base}/api/method/{VERSIONS}", "versions", None, timeout)["message"]
        except (KeyError, TypeError):
            out = None
        if not isinstance(out, dict):
            raise TenantError("GET versions -> an answer with no data")
        return out

    def rows(self, doctype: str, fields: list, filters: list, parent: str | None = None, order_by: str | None = None,
             limit: int = 0, timeout: float | None = None, group_by: str | None = None) -> list:
        """A list read; a table's rows are read through their record type (``parent``), with its read check."""
        q = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if parent:
            q["parent"] = parent
        if order_by:
            q["order_by"] = order_by
        if group_by:
            q["group_by"] = group_by
        return [r for r in self._data("GET", doctype, query=q, kind=list, timeout=timeout) if isinstance(r, dict)]

    def insert(self, doctype: str, body: dict, timeout: float | None = None) -> dict:
        return self._data("POST", doctype, body, timeout=timeout)

    def update(self, doctype: str, name: str, body: dict, timeout: float | None = None) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body, timeout=timeout)


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def d_mark(day: dict) -> bool:
    """The till's own mark on a day that opened with a drawer."""
    return str(day.get("custom_mpos_drawered_open") or 0) not in ("0", "")


def _warning(body: str, refresh: bool = False) -> dict:
    return cof.message(body, "warning", refresh)


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, clock=time.monotonic, wall=time.time):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("COF_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but COF_PREFIX is not (IVENDNEXT COF for the App library's app)")
        cof.use_prefix(prefix or "PP COF")
        self.tenants, self.clock, self.wall = tenants, clock, wall
        self._versions: dict[str, tuple] = {}            # 0.5: each site's till counts change or not, kept an hour
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            names = [f"PP_{k.upper()}_SECRET" for k in KEYS if k not in ONLY_1_0]     # 1.1 hands back three
            one = oneshop.settings(conf, names, optional=[f"PP_{k.upper()}_SECRET" for k in ONLY_1_0])
            self.secrets = {k: one.get(f"PP_{k.upper()}_SECRET") or "" for k in KEYS}
            self.tenant = tenant
        self._lock = threading.Lock()    # one retailer: one press at a time
        self._pool = concurrent.futures.ThreadPoolExecutor(SIDE)

    def caller(self, headers, sub: str) -> tuple[str, list[str], object | None]:
        """(the site's name, the secrets its press may be signed with, its door: None until it handed over a user's key)."""
        if not self.app:                 # a route with no secret set (1.0's on a 1.1 install) has nothing to check against
            return "-", [self.secrets[sub]] if self.secrets[sub] else [], self.tenant
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{sub}")]
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        door = self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None
        return site or "", secrets, door

    def door(self, record):
        """A connected retailer's door for the pass; None until its site handed over the app's user's key."""
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return self.tenants(record["url"], record["secrets"][users[0]]) if users else None

    def left(self, t0: float) -> float:
        """The time a read may still take; past the press's budget, nothing more is read and nothing is written."""
        rest = BUDGET_S - (self.clock() - t0)
        if rest <= 0:
            raise TenantError("the press ran out of time")
        return min(READ_S, rest)

    def side(self, t0: float, **calls) -> dict:
        """Several reads side by side: {name: a callable taking the read's timeout} → {name: answer}. The first
        failure is raised. Never nested: a call inside one makes its own reads in turn."""
        self.left(t0)
        futs = {k: self._pool.submit(fn, self.left(t0)) for k, fn in calls.items()}
        return {k: f.result() for k, f in futs.items()}

    def _in(self, door, doctype, fields, field, names, t0, filters=(), parent=None) -> list:
        """``rows`` for a list of names, ``CHUNK`` a read, in turn (a store's day rarely needs two)."""
        names, out = sorted(set(n for n in names if n)), []
        for i in range(0, len(names), CHUNK):       # ``field``: [its table, its name] for a table's
            out += door.rows(doctype, fields, list(filters) + [[*([field] if isinstance(field, str) else field), "in",
                                                               names[i:i + CHUNK]]], parent=parent,
                             timeout=self.left(t0))
        return out

    def held(self, door, store: str, but: str, names: list, t0: float) -> dict:
        """0.7: which of the store's safe days, ``but`` one, counted each of these records (``cof.held_in``)."""
        return cof.held_in(self._in(door, cof.SAFE, ["name", *(f"`tab{cof.SLINE}`.{f} as {f}" for f in ("kind", "source", "source_row"))],
                                    [cof.SLINE, "source"], names, t0, filters=[["store", "=", store], ["name", "!=", but]]))

    # ── the store's day: what Work out the safe, Close the safe day and Work out the audit read ──

    def store_day(self, door, store: str, date: str, t0: float, with_closes: bool = True, since: str = "") -> dict:
        """The store's POS Profiles, and its submitted till days dated from ``since`` (that date alone when none) to ``date``;
        its closes to a week after, since one counted again carries that day's date (``cof.closes_of`` leaves the others out)."""
        profiles = door.rows("POS Profile", ["name", "currency"], [["warehouse", "=", store]], timeout=self.left(t0))
        names = [p["name"] for p in profiles if p.get("name")]
        out = {"currency": next((p.get("currency") for p in profiles if p.get("currency")), "") or "",
               "currencies": {p["name"]: p.get("currency") or "" for p in profiles if p.get("name")},
               "openings": [], "closes": []}
        if not names:
            return out
        last = cof.date_of(date)
        when = [["pos_profile", "in", names], ["posting_date", ">=", since or date], ["docstatus", "=", 1]]
        to = lambda days: [["posting_date", "<=", str(last + datetime.timedelta(days)) if last else date]]
        calls = {"openings": lambda t: door.rows("POS Opening Entry", ["name", "pos_profile", "posting_date",
                                                                       "custom_active_pos_terminal"], when + to(0), timeout=t)}
        if with_closes:
            calls["closes"] = lambda t: door.rows("POS Closing Entry", ["name", "pos_profile", "posting_date",
                                                                        "custom_pos_terminal", "user", "pos_opening_entry"],
                                                  when + to(RECOUNT_DAYS), timeout=t)
        out.update(self.side(t0, **calls))
        return out

    def store_settings(self, door, store: str, new: bool, t: float) -> list[dict]:
        """The store's own settings, by name. A site not yet updated lacks 0.6's two and refuses a read that names one:
        asked again without them, and a refusal of another cause is raised then."""
        fields = ["name", "company", cof.FIELD + "treasury_above"] + ([cof.FIELD + "expenses_above"] if new else [])
        read = lambda more: door.rows("Warehouse", fields + more, [["name", "=", store]], timeout=t)
        try:
            return read([cof.FIELD + "keep_owed", cof.FIELD + "forgive_first"])
        except TenantError as e:
            if e.code not in (403, 417):
                raise
        return read([])

    def work_safe(self, door, d: dict, t0: float) -> tuple[dict, list[dict], str, dict]:
        """(what to write on the safe day, the reviews to make, the words when nothing can be worked out, the day)."""
        store, date = d.get("store"), str(d.get("date") or "")[:10]
        new = cof.SINCE_0_2 in d        # 0.2's safe day: its store's limit and its till expenses are read too
        marked = cof.SINCE_0_4 in d    # 0.4's safe day: a finished one carries its mark, whatever state it went on to
        mark = [cof.MARK] if marked else []
        first = self.side(
            t0,
            # the last earlier day, in whatever state: used only when no earlier day is unfinished
            prev=lambda t: door.rows(cof.SAFE, ["name", "date", "counted", "modified"], [["store", "=", store], ["date", "<", date]],
                                     order_by="date desc", limit=1, timeout=t),
            # never a list of the open states: one the retailer added is open too, until the day is closed
            unclosed=lambda t: door.rows(cof.SAFE, ["name", "date", "workflow_state"],
                                         [["store", "=", store], ["date", "<", date], ["workflow_state", "!=", cof.S_CLOSED]]
                                         + ([[cof.MARK, "is", "not set"]] if marked else []),
                                         order_by="date asc", limit=1, timeout=t),
            # one in the first state is open even where the retailer's own workflow left the mark on it
            opened=lambda t: door.rows(cof.SAFE, ["name", "date", "workflow_state"],
                                       [["store", "=", store], ["date", "<", date], ["workflow_state", "=", cof.S_OPEN]],
                                       order_by="date asc", limit=1, timeout=t) if marked else [],
            later=lambda t: door.rows(cof.SAFE, ["name"], [["store", "=", store], ["date", ">", date]], timeout=t),
            pickups=lambda t: door.rows("Reason Code Master", ["name"], [[cof.FIELD + "pickup", "=", 1]], timeout=t),
            modes=lambda t: door.rows("Mode of Payment", ["name", "type"], [], timeout=t),
            wh=lambda t: self.store_settings(door, store, new, t),
        )
        unclosed = sorted(first["unclosed"] + first["opened"], key=lambda r: str(r.get("date") or ""))
        if unclosed:                    # its count is this day's opening: the chain is never skipped
            u, state = unclosed[0], unclosed[0].get("workflow_state") or cof.S_OPEN
            words = EARLIER_OPEN if state == cof.S_OPEN else EARLIER_WAITS
            return {}, [], words.format(u.get("name"), str(u.get("date") or "")[:10], cof.state_words(state)), {}
        prev = first["prev"][0] if first["prev"] else None
        wh = first["wh"][0] if first["wh"] else {}
        keep = cof.keeps_owed(wh)       # 0.6: a store that keeps shortages as owed; every other store's reads stay as they were
        since = str(prev.get("date") or "")[:10] if prev else date    # a late close or hand-over lands on the next day
        day = self.store_day(door, store, date, t0, since=since)
        opening_names = [o["name"] for o in day["openings"]]
        close_names = [c["name"] for c in day["closes"]]
        cash = cof.cash_modes(first["modes"])
        several = len(cash) > 1         # 0.7: a second cash method may be in another currency
        rows = self.side(
            t0,
            balance=lambda t: self._in(door, "POS Opening Entry Detail", ["parent", "mode_of_payment", "opening_amount"],
                                       "parent", opening_names, t0, parent="POS Opening Entry"),
            moves=lambda t: self._in(door, "Cash In Out", ["name", "parent", "transaction_type", "reason_code",
                                                           "amount"],
                                     "parent", opening_names, t0, parent="POS Opening Entry"),
            counted=lambda t: self._in(door, "POS Closing Entry Detail",
                                       ["parent", "mode_of_payment", "expected_amount", "closing_amount"]
                                       + (["difference", "custom_currency", "custom_is_counted"] if keep else
                                          ["custom_currency"] if several else []),
                                       "parent", close_names, t0, parent="POS Closing Entry"),
            reviewed=lambda t: self._in(door, cof.REV, ["name", "close", "route", "workflow_state", "modified"],
                                        "close", close_names, t0),
            bankings=lambda t: door.rows(cof.BANK, ["name", "prepared", "deposit_reference", "workflow_state", "safe_day",
                                                    "handed_over_on", "handed_over_at", "modified", "creation"] + mark, [["store", "=", store]],
                                         order_by="creation desc", limit=BANKINGS, timeout=t),
            # by till day, never by date: a close may be cancelled and counted again days later, after another safe day closed
            cancelled=lambda t: self._in(door, "POS Closing Entry", ["name", "pos_opening_entry", "posting_date"], "pos_opening_entry",
                                         opening_names + [c.get("pos_opening_entry") for c in day["closes"]], t0,
                                         filters=[["docstatus", "=", 2]]),
            before=lambda t: door.rows(cof.SLINE, ["kind", "source", "source_row"], [["parent", "=", prev["name"]]],
                                       parent=cof.SAFE, timeout=t) if prev else [],
            **({"uncounted": lambda t: door.rows("Mode of Payment", ["name"], [["custom_counted", "=", 0]], timeout=t)} if keep
               else {}),
            **({"defaults": lambda t: door.rows("POS Payment Method", ["parent", "mode_of_payment"],
                                                [["default", "=", 1], ["parent", "in", sorted(day["currencies"])]],
                                                parent="POS Profile", timeout=t)} if several and day["currencies"] else {}),
        )
        later = {r["name"] for r in first["later"]}
        judge = lambda held: cof.bankings_of(          # noqa: E731
            rows["bankings"], d["name"], later, since, date, str((prev or {}).get("modified") or ""),
            {r.get("source") for r in rows["before"] if r.get("source_row") == cof.WAITS}, held)
        # 0.7: which safe day counted each banking, and each close of a till day that was counted again; on an older day opened
        # again, every record of it, since a later one may have counted a late one. Beside it the till's expenses: an expense
        # follows its till's close, so it is this day's when this day counts that close for the first time (never lost, never
        # twice; a till still trading brings its expenses with its close)
        twice = {c.get("pos_opening_entry") for c in rows["cancelled"]}
        names = [b["name"] for b in sum(judge({}), [])] + [c["name"] for c in rows["cancelled"]] + [
            c["name"] for c in day["closes"] if later or c.get("pos_opening_entry") in twice] + (opening_names if later else [])
        last = {r.get("source") for r in rows["before"] if r.get("kind") == cof.CLOSE}
        more = self.side(
            t0,
            held=lambda t: self.held(door, store, d["name"], names, t0),
            spent=lambda t: self._in(door, "Store Expense", EXPENSE_FIELDS, "pos_opening_entry",
                                     [c.get("pos_opening_entry") for c in day["closes"] if c.get("name") not in last], t0,
                                     filters=[["docstatus", "=", 1]]) if new else [],
        )
        held = more["held"]
        before = {cof.key_of(r) for r in rows["before"]} | set(held)      # a line another safe day counted is never counted again
        day["closes"], again = cof.closes_of(day["closes"], rows["cancelled"], held, date)
        bankings, waits = judge(held)
        other = cof.other_cash(rows["counted"], day["closes"], cash, day["currencies"],
                               {(r.get("parent"), r.get("mode_of_payment")) for r in rows.get("defaults") or []}) if several else {}
        cur = day["currency"]
        worked, methods = cof.safe_lines(day["openings"], rows["balance"], rows["moves"],
                                         {r["name"] for r in first["pickups"] if r.get("name")}, day["closes"],
                                         rows["counted"], cash - set(other), bankings, cur, counted=before, waits=waits,
                                         again=again, other=other)
        out = cof.work_safe(d, cof.money(prev.get("counted")) if prev else None, worked, methods,
                            sum((cof.money(b.get("prepared")) for b in waits), cof.ZERO))
        reviews = cof.reviews_of(day["closes"], rows["counted"], {r.get("close") for r in rows["reviewed"]},
                                 wh.get(cof.FIELD + "treasury_above"), store, cur)
        said = ""
        if keep:
            reviews, said = self.owed(door, reviews, day, rows, wh.get(cof.FIELD + "forgive_first"), t0)
        # 1.0: the service moves a review for treasury itself; 0.2: the store manager sends it (the workflow's step)
        stuck = [] if new else [r for r in rows["reviewed"]
                                if r.get("route") == "Treasury" and r.get("workflow_state") == cof.R_OPEN]
        if new:
            mine = {c.get("pos_opening_entry") for c in day["closes"] if c.get("name") not in again and (cof.CLOSE, c["name"], "") not in before}
            spent = [r for r in more["spent"] if r.get("pos_opening_entry") in mine]
            out.update(cof.expenses_of(spent, wh.get(cof.FIELD + "expenses_above"), cur))
            for r in reviews:
                r["move"] = False
        out.update(company=wh.get("company") or d.get("company") or "", currency=cur or d.get("currency") or "")
        return out, reviews, "", {"prev": prev, "stuck": stuck, "said": said}

    def owed(self, door, reviews: list[dict], day: dict, rows: dict, forgive, t0: float) -> tuple[list[dict], str]:
        """0.6, a store that keeps shortages as owed: (each new review with what would be owed, why, and a proposed name;
        what the press says of one that stands for a close cancelled since). A till day's team is read only when
        something is owed."""
        old = [c["name"] for c in rows["cancelled"] if c.get("name")]
        before = cof.owed_before(self._in(door, cof.REV, ["name", "close", "workflow_state", cof.MARK, "amount_owed"], "close",
                                          old, t0), rows["cancelled"])
        uncounted = {m["name"] for m in rows["uncounted"] if m.get("name")}
        till_day = {c.get("name"): c.get("pos_opening_entry") for c in day["closes"]}
        worked = []
        for r in reviews:
            cur, own = day["currencies"].get(r["till"]) or "", [x for x in rows["counted"] if x.get("parent") == r["close"]]
            r["difference"] = sum((cof.exact(x.get("difference")) for x in own), cof.ZERO)     # beside the amount, to its last decimal
            worked.append((r, cur, *cof.owed_of(own, cur, forgive, uncounted)))
        teams = {o["name"]: o.get("custom_team") or "" for o in self._in(
            door, "POS Opening Entry", ["name", "custom_team"], "name", [till_day[r["close"]] for r, _, owed, _ in worked if owed],
            t0) if o.get("name")}
        out = [cof.owed_review(r, owed, why, cur, r["cashier"], teams.get(till_day[r["close"]]),
                               before.get(till_day[r["close"]]) or []) for r, cur, owed, why in worked]
        return out, cof.cancelled_words(before)

    def make_reviews(self, door, reviews: list[dict], stuck: list[dict], t0: float) -> int:
        """Each new review, side by side, made in *To review*; one above the store's threshold is then moved to *With
        treasury* by the app's own step (the framework refuses a record made straight into a later state). A review
        for treasury still in *To review* (its move did not land before) is moved now."""
        self.left(t0)
        futs = [(r, self._pool.submit(door.insert, cof.REV, cof.as_written({k: v for k, v in r.items() if k != "move"}),
                                      timeout=self.left(t0))) for r in reviews]
        made = [(r, f.result()) for r, f in futs]
        moves = [self._pool.submit(door.update, cof.REV, d["name"], {"workflow_state": cof.R_TREAS,
                                                                     "modified": d.get("modified")}, timeout=self.left(t0))
                 for r, d in made if r["route"] == "Treasury" and r.get("move", True)]
        moves += [self._pool.submit(door.update, cof.REV, d["name"], {"workflow_state": cof.R_TREAS,
                                                                      "modified": d.get("modified")}, timeout=self.left(t0))
                  for d in stuck]
        for f in moves:
            f.result()
        return len(made)

    def _safe_body(self, d: dict, out: dict, user: str) -> dict:
        lines = [{k: v for k, v in x.items()} for x in out["lines"]]
        return cof.as_written({"opening": out["opening"], "lines": lines, "methods": out["methods"],
                               "lines_worked": len(lines),     # 0.4: Close waits if a line goes or comes
                               "total_in": out["total_in"], "total_out": out["total_out"],
                               "expected": out["expected"], "difference": out["difference"],
                               "to_bank": out["to_bank"], "company": out["company"], "currency": out["currency"],
                               "worked_out_by": user,   # worked_out_at: hidden from 1.0.1, the service cannot know the site's zone
                               "modified": d.get("modified"),
                               **({k: out[k] for k in EXPENSE_OUT} if cof.SINCE_0_2 in d else {}),
                               **({k: out[k] for k in ("waiting", "bank_now")} if cof.SINCE_0_7 in d else {})})

    def safe(self, door, d: dict, user: str, t0: float, close: bool = False) -> dict:
        state = d.get("workflow_state") or cof.S_OPEN
        if state != cof.S_OPEN:
            return _warning(NOT_OPEN if cof.day_finished(d) else
                            WAITING.format("safe day", cof.state_words(state), cof.state_words(cof.S_OPEN)), refresh=True)
        if not d.get("store") or not d.get("date"):
            return _warning(NO_STORE)
        out, reviews, why, seen = self.work_safe(door, d, t0)
        if why:
            return _warning(why)
        refused = cof.close_refusal(d, out) if close else ""
        made = self.make_reviews(door, reviews, seen["stuck"], t0) if reviews or seen["stuck"] else 0
        treasury = sum(1 for r in reviews if r["route"] == "Treasury")
        words = cof.safe_summary(out, made, treasury, out["currency"])
        body = dict(self._safe_body(d, out, user), summary=words)
        if close and not refused:
            body["workflow_state"] = cof.S_CLOSED
        self.left(t0)                   # out of time after the reads: the safe day is not written
        door.update(cof.SAFE, d["name"], body, timeout=self.left(t0))
        if refused:
            return _warning(refused, refresh=True)
        if close:                          # closed: what came out and the next step, the form refreshed (KITAPPSOWED3)
            return cof.message(cof.worked_words(out, cof.money(d.get("counted")), close=True), "success", refresh=True)
        if out["counted_in"]:              # counted: the figures in one line, the form refreshed (KITAPPSOWED3)
            return cof.message(seen["said"] + cof.worked_words(out, cof.money(d.get("counted")), doc=d), "success", refresh=True)
        return cof.message(seen["said"] + words, "info", refresh=True)     # nothing counted yet: the box says what to do next

    # ── the banking ──

    def work_banking(self, door, b: dict, t0: float) -> tuple[dict, str]:
        if not b.get("safe_day"):
            return {}, NO_SAFE_DAY
        got = self.side(
            t0,
            day=lambda t: door.doc(cof.SAFE, b["safe_day"], timeout=t),
            others=lambda t: [o for o in door.rows(
                cof.BANK, ["*"],               # never the mark by its name: a site not yet updated has no such field
                [["safe_day", "=", b["safe_day"]], ["name", "!=", b["name"]]], timeout=t) if not cof.banking_cancelled(o)],
            modes=lambda t: door.rows("Mode of Payment", ["name", "type"], [["type", "=", "Cash"]], timeout=t),
        )
        day = got["day"]
        if not cof.day_finished(day):
            return {}, SAFE_OPEN.format(day.get("name") or b["safe_day"])
        # the store's own cash alone: one in another currency is listed on the safe day with the other methods (0.7)
        apart = {r.get("mode_of_payment") for r in day.get("methods") or []}
        cash = [m["name"] for m in got["modes"] if m.get("name") and m["name"] not in apart]
        store, date = day.get("store"), str(day.get("date") or "")[:10]
        more = self.side(
            t0,
            denoms=lambda t: self._in(door, "Currency Denomination", ["parent", "code", "description", "value"], "parent", cash, t0,
                                      parent="Mode of Payment"),
            bankings=lambda t: door.rows(cof.BANK, ["name", "prepared", "workflow_state", "safe_day", "handed_over_on", "handed_over_at", "modified", "creation"]
                                         + ([cof.MARK] if cof.SINCE_0_4 in day else []), [["store", "=", store], ["safe_day", "!=", day["name"]]],
                                         order_by="creation desc", limit=BANKINGS, timeout=t),
            later=lambda t: door.rows(cof.SAFE, ["name"], [["store", "=", store], ["date", ">", date]], timeout=t),
        )
        denoms, later = more["denoms"], {r["name"] for r in more["later"]}
        # one gone, and not saved since the day's date, left before the day's count
        names = [x["name"] for x in more["bankings"] if not cof.banking_cancelled(x) and x.get("safe_day") not in later
                 and (not cof.banking_gone(x) or str(x.get("modified") or "")[:10] >= date)]
        waiting = cof.bagged(more["bankings"], day, later, self.held(door, store, "", names, t0))
        notes = cof.notes_of(denoms, b.get("notes") or [], day.get("currency") or "")
        if not notes:
            return {}, NO_NOTES
        out = cof.work_banking(day.get("to_bank"), got["others"], notes, waiting)
        out.update(waiting=waiting, store=day.get("store"), company=day.get("company"), currency=day.get("currency") or "",
                   new=cof.SINCE_0_2 in day)
        return out, ""

    def banking(self, door, b: dict, user: str, t0: float, hand_over: bool = False) -> dict:
        state = b.get("workflow_state") or cof.B_PREP
        if state != cof.B_PREP:
            return _warning(NOT_PREPARED if cof.banking_gone(b) or cof.banking_cancelled(b) else
                            WAITING.format("banking", cof.state_words(state), cof.state_words(cof.B_PREP)), refresh=True)
        out, why = self.work_banking(door, b, t0)
        if why:
            return _warning(why)
        refused = cof.handover_refusal(b, out) if hand_over else ""
        cur = out["currency"]
        counted = sum(1 for r in out["notes"] if r["count"])
        less = f" ({cof._amt(out['waiting'])} is bagged already)" if out["waiting"] else ""
        if not counted:
            words = (f"Expected {cof._amt(out['expected'], cur)}{less}. Type the count of each note and coin, save, then "
                     f"press Work out the banking again.")
        else:
            words = (f"Expected {cof._amt(out['expected'], cur)}{less}; prepared {cof._amt(out['prepared'], cur)} in "
                     f"{cof._n(counted, 'kind of note or coin', 'kinds of notes and coins')}"
                     + ("." if not out["difference"] else
                        f", {'over' if out['difference'] > 0 else 'short'} by {cof._amt(abs(out['difference']), cur)}."))
        body = cof.as_written({"store": out["store"], "company": out["company"], "currency": cur,
                               "notes": out["notes"], "expected": out["expected"], "prepared": out["prepared"],
                               "difference": out["difference"], "summary": words, "worked_out_by": user,
                               "notes_worked": len(out["notes"]),     # 1.2: Hand over waits if a row goes or comes
                               "modified": b.get("modified")})
        if hand_over and not refused:
            body["workflow_state"] = cof.B_HANDED
        self.left(t0)
        door.update(cof.BANK, b["name"], body, timeout=self.left(t0))
        if refused:
            return _warning(refused, refresh=True)
        if hand_over:
            return cof.message(f"Handed over: {cof._amt(out['prepared'], cur)}. The banking is locked.", refresh=True)
        if counted and out["new"]:         # 0.2: Hand over is the workflow's step: the next step, only what is missing
            return cof.message(words + " " + cof.banking_next(b, out), "success", refresh=True)
        if counted:                        # the banking's figures and summary are on its form
            return {"refresh": True}
        return cof.message(words, "info", refresh=True)

    # ── the audit ──

    def audit(self, door, a: dict, user: str, t0: float) -> dict:
        store, date = a.get("store"), str(a.get("date") or "")[:10]
        if not store or not date:
            return _warning(NO_STORE)
        day = self.store_day(door, store, date, t0, with_closes=False)
        safe_rows = door.rows(cof.SAFE, ["name", "expected", "workflow_state"], [["store", "=", store], ["date", "=", date]],
                              timeout=self.left(t0))
        days = {o["name"]: o for o in day["openings"]}
        counts = self._in(door, "Retail Drawer Spot Count", ["name", "pos_opening_entry", "counted_amount",
                                                             "expected_amount", "counted_by", "counted_at"],
                          "pos_opening_entry", list(days), t0)
        safe = safe_rows[0] if safe_rows else None
        expected, why = safe.get("expected") if safe else None, ""
        if safe and safe.get("workflow_state") != cof.S_CLOSED:   # an open day: what it holds now, never written
            d = door.doc(cof.SAFE, safe["name"], timeout=self.left(t0))
            if not cof.day_finished(d):          # moved on since it closed: its figure stands
                worked, _, why, _ = self.work_safe(door, d, t0)
                expected = worked["expected"] if not why else None        # 0.7: an earlier day is open, so nobody can tell
        out = cof.audit_of(counts, days, expected, a.get("safe_counted"), day["currency"])
        cur = day["currency"]
        words = (f"{cof._n(len(out['tills']), 'spot count', 'spot counts')} of the tills, "
                 f"{'adding up' if not out['tills_difference'] else 'a difference of ' + cof._amt(out['tills_difference'], cur)}.")
        if not safe:
            words += " No safe day for this store and date: the safe is not compared."
        elif why:
            words += " The safe is not compared yet. " + why
        elif cof.money(a.get("safe_counted")):
            d = out["safe_difference"]
            words += " The safe " + ("adds up." if not d else f"is {'over' if d > 0 else 'short'} by {cof._amt(abs(d), cur)}.")
        else:
            words += " Count the safe, type it in Safe counted, save and press again."
        self.left(t0)
        door.update(cof.AUDIT, a["name"], cof.as_written(dict(out, currency=cur, summary=words, worked_out_by=user,
                                                              modified=a.get("modified"))), timeout=self.left(t0))
        return cof.message(words, "success", refresh=True)

    # ── the cash limit alerts (0.5): a pass, no press ──

    def _pass_reads(self, **calls) -> dict:
        """The pass's reads side by side: {name: a callable} → {name: answer}; the first failure is raised."""
        futs = {k: self._pool.submit(fn) for k, fn in calls.items()}
        return {k: f.result() for k, f in futs.items()}

    def _of_days(self, door, doctype: str, fields: list, names: list, filters=(), parent=None, by="parent") -> list:
        """A read for a list of till days, ``DAYS_A_READ`` at a time."""
        out = []
        for i in range(0, len(names), DAYS_A_READ):
            out += door.rows(doctype, fields, list(filters) + [[by, "in", names[i:i + DAYS_A_READ]]], parent=parent,
                             timeout=PASS_READ_S)
        return out

    def before_change(self, site: str, door) -> bool:
        """Whether this site's till counts its cash before change (its version, read once an hour)."""
        kept = self._versions.get(site)
        if not kept or self.clock() - kept[0] > VERSIONS_S:
            app = door.versions(PASS_READ_S).get(TILL_APP)
            kept = self._versions[site] = (self.clock(), cof.counts_change((app or {}).get("version")))
        return kept[1]

    def pass_site(self, site: str, door) -> dict:
        """One retailer: each open till's cash against its levels, and a row for each till that is over."""
        rows = lambda dt, fields, filters=(), parent=None: door.rows(dt, fields, list(filters), parent=parent,
                                                                     timeout=PASS_READ_S)
        try:
            first = self._pass_reads(
                profiles=lambda: rows("POS Shift Profile", ["name", "warning_level", "lock_out_level"]),
                kept=lambda: rows(cof.ALERT, ["name", "till_day", "state", "over_since", "seen_at", "most", "taken_out",
                                              "taken_out_at", "moves_before"], [["state", "!=", cof.ENDED]]))
        except TenantError as e:
            if e.code in (403, 404, 417):        # a site not yet updated: neither the right nor the record
                return {"state": "not_updated", "code": e.code}
            raise
        shift = {p["name"]: p for p in first["profiles"] if p.get("name")
                 and (cof.exact(p.get("warning_level")) > 0 or cof.exact(p.get("lock_out_level")) > 0)}
        kept: dict[str, list[dict]] = {}          # one open row a day; two only if a write landed after it timed out
        for r in first["kept"]:
            if r.get("till_day"):
                kept.setdefault(r["till_day"], []).append(r)
        if not shift and not kept:
            return {"state": "no_levels"}
        fields = ["name", "pos_profile", "posting_date", "user", "status", "docstatus", "custom_current_cashier",
                  "custom_active_pos_terminal", "custom_mpos_drawered_open", cof.FIELD + "cashier_profile",
                  cof.FIELD + "team_profile"]
        got = self._pass_reads(
            opened=lambda: rows("POS Opening Entry", fields, [["docstatus", "=", 1], ["status", "=", "Open"]]),
            shops=lambda: rows("POS Profile", ["name", "warehouse", "company"]),
            default=lambda: rows("POS Payment Method", ["parent", "mode_of_payment"], [["default", "=", 1]],
                                 parent="POS Profile"),
            cash=lambda: rows("Mode of Payment", ["name", "custom_affects_tipple_point"], [["type", "=", "Cash"]]),
            people=lambda: rows(cof.PERSON, ["parent", "user"], [["parenttype", "=", "Warehouse"]], parent="Warehouse"),
            before=lambda: self.before_change(site, door),
        )
        shops = {p["name"]: p for p in got["shops"] if p.get("name")}
        cash = {m["name"] for m in got["cash"] if m.get("custom_affects_tipple_point")}
        method = {r.get("parent"): r.get("mode_of_payment") for r in got["default"] if r.get("mode_of_payment") in cash}
        days = {d["name"]: d for d in got["opened"] if d.get("name")}
        now = self.wall()
        today = datetime.datetime.fromtimestamp(now, datetime.timezone.utc).date()
        old = {n for n, d in days.items() if (today - (cof.date_of(d.get("posting_date")) or today)).days > cof.FOLLOW_DAYS}
        levels = {n: cof.levels_of(d, shift) for n, d in days.items()}
        follow = [n for n, d in days.items() if n not in old and (n in kept or max(levels[n]) > 0)
                  and d.get("pos_profile") in method]
        unmarked = [n for n in follow if not d_mark(days[n])]
        more = self._pass_reads(
            shut=lambda: self._of_days(door, "POS Closing Entry", ["pos_opening_entry"], sorted({*follow, *(kept.keys() & days)}),
                                       [["docstatus", "=", 1]], by="pos_opening_entry"),
            counted=lambda: self._of_days(door, "Currency Denomination Count", ["parent"], unmarked,
                                          [["parenttype", "=", "POS Opening Entry"]], parent="POS Opening Entry"),
        )
        shut = {r.get("pos_opening_entry") for r in more["shut"]}
        counted = {r.get("parent") for r in more["counted"]}
        follow = [n for n in follow if n not in shut and (d_mark(days[n]) or n in counted)]
        # the rows of a day that closed are read too: a pick-up just before the close is on its alert
        listed = sorted({*follow, *(n for n in kept if n not in old)})
        sums = self.day_sums(door, [days[n] for n in follow], {m["name"] for m in got["cash"]})
        side = self._pass_reads(
            floats=lambda: self._of_days(door, "POS Opening Entry Detail", ["parent", "mode_of_payment", "opening_amount"],
                                         follow, parent="POS Opening Entry"),
            moves=lambda: self._of_days(door, "Cash In Out", ["parent", "idx", "transaction_type", "amount", "created_by",
                                                              "modified"], listed, parent="POS Opening Entry"),
        )
        by_day = lambda found: {n: [r for r in found if r.get("parent") == n] for n in {r.get("parent") for r in found}}
        floats, moves = by_day(side["floats"]), by_day(side["moves"])
        people: dict[str, list[str]] = {}
        for r in got["people"]:
            if r.get("user") and r["user"] not in people.setdefault(r.get("parent"), []):
                people[r["parent"]].append(r["user"])
        make, write = [], []
        for n in sorted({*follow, *kept}):
            fig = None
            if n in follow:
                m = method[days[n]["pos_profile"]]
                fig = cof.drawer_of(floats.get(n, []), moves.get(n, []), m, *sums(n, m),
                                    got["before"])
            if n in kept:
                if n in old and n not in shut:       # a day left open too long to follow: its row waits for the close
                    continue
                for row in kept[n]:
                    change = cof.alert_next(row, fig, levels.get(n, (0, 0)), moves.get(n, []), n not in days or n in shut, now)
                    if change:
                        write.append((row["name"], change))
                continue
            state = cof.limit_state(fig["counted"], levels[n])
            if state:
                shop = shops.get(days[n]["pos_profile"]) or {}
                store = shop.get("warehouse")
                make.append(cof.alert_new(days[n], store, shop.get("company"), state, fig, levels[n], moves.get(n, []),
                                          people.get(store, []), now))
        out = {"followed": len(follow), "made": 0, "written": 0, "failed": 0}

        def step(kind, call):
            try:
                call()
                return kind
            except TenantError as e:             # one row the site refuses never holds the others
                print(json.dumps({"row_failed": kind, "error": str(e)}), flush=True)
                return "failed"
        futs = [self._pool.submit(step, "made", lambda b=b: door.insert(cof.ALERT, cof.as_written(b), timeout=PASS_READ_S))
                for b in make]
        futs += [self._pool.submit(step, "written", lambda n=n, b=b: door.update(cof.ALERT, n, cof.as_written(b),
                                                                                 timeout=PASS_READ_S)) for n, b in write]
        for f in futs:
            out[f.result()] += 1
        return out

    def day_sums(self, door, days: list[dict], methods: set):
        """(cash paid, change given) by a till day and its cash method, from the site's own sums and nothing of any sale:
        the payments of each cash method, and the change. Two reads, because a sale with two payment rows would count its
        change twice. The sale's till day has no index, its date has one: both read by date alone, from the oldest day
        followed, so they are two reads however many tills are open; a till day that is not followed is left out."""
        paid, back = [], []
        if days:
            sale = [["docstatus", "=", 1], ["posting_date", ">=", str(min(cof.date_of(d.get("posting_date")) for d in days))]]
            day, line = "custom_pos_opening_entry", "`tabSales Invoice Payment`"
            got = self._pass_reads(
                paid=lambda: door.rows("POS Invoice", [f"{day} as till_day", f"{line}.mode_of_payment as method",
                                                       f"{line}.account as account", f"sum({line}.base_amount) as paid",
                                                       "sum(base_change_amount) as given"],
                                       sale + [["Sales Invoice Payment", "mode_of_payment", "in", sorted(methods)]],
                                       group_by=f"{day}, {line}.mode_of_payment, {line}.account", timeout=PASS_READ_S),
                back=lambda: door.rows("POS Invoice", [f"{day} as till_day", "account_for_change_amount as account",
                                                       "sum(base_change_amount) as given"], sale,
                                       group_by=f"{day}, account_for_change_amount", timeout=PASS_READ_S))
            paid, back = got["paid"], got["back"]
        return lambda n, method: cof.sums_of(paid, back, n, method)

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        claimed = function.Claimed(self.store, seconds) if self.app else None
        for site in (claimed.sites() if claimed else ["-"]):
            try:
                door = self.tenant if not claimed else self.door(claimed.get(site))
                out[site] = self.pass_site(site, door) if door else {"state": "not_set_up"}
            except TenantError as e:
                out[site] = {"error": str(e)}
            except Exception as e:               # noqa: BLE001 — one retailer's odd record never stops the pass for the next
                out[site] = {"error": type(e).__name__}
            finally:
                if claimed:
                    claimed.release(site)
        print(json.dumps({"pass": out}), flush=True)
        return out

    # ── one press ──

    DOCTYPE = {"safe": "SAFE", "close": "SAFE", "banking": "BANK", "handover": "BANK", "audit": "AUDIT"}

    def run(self, door, sub: str, name: str, user: str) -> dict:
        t0 = self.clock()
        doctype = getattr(cof, self.DOCTYPE[sub])
        try:
            d = door.doc(doctype, name, timeout=self.left(t0))
        except TenantError as e:
            if e.code == 404:
                return _warning(GONE)
            raise
        try:
            if sub in ("safe", "close"):
                return self.safe(door, d, user, t0, close=sub == "close")
            if sub in ("banking", "handover"):
                return self.banking(door, d, user, t0, hand_over=sub == "handover")
            return self.audit(door, d, user, t0)
        except TenantError as e:
            if e.kind == STALE:                 # someone saved the record, or another press wrote it, meanwhile
                return _warning(CHANGED)
            raise

    def press(self, sub: str, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site, secrets, door = self.caller(headers, sub)
        except Exception:               # noqa: BLE001 — the retailers store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(cof.verify(ts, sig, raw, s) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the point itself does not run
            return testcall.answer(sub)
        try:
            name, user = cof.record_of(json.loads(raw), getattr(cof, self.DOCTYPE[sub]))
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if door is None:
            return 200, _warning(NOT_SET_UP)
        try:
            if not self.app:
                with self._lock:        # one retailer: one press at a time
                    return 200, self.run(door, sub, name, user)
            return 200, self.run(door, sub, name, user)
        except TenantError as e:
            if e.code in (401, 403) or (e.code == 417 and e.kind in RIGHTS_KINDS):   # the site refused the app's user
                return 200, _warning(REFUSED + (CONNECT_AGAIN if self.app and e.code == 401 else ""))
            # the site tells the user "did not answer in time. Check the record before you try again": nothing was
            # written unless a write landed, and the record then shows it
            return 502, {"error": str(e)}

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
        """One call: (status, answer). The web server below and the function entry both call this."""
        if method == "GET":
            return (200, {"ok": 1}) if path == "/health" else (404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return shops.handle(self.store, self.app, path, headers, raw)
        if path in ROUTES:
            return self.press(ROUTES[path], headers, raw)
        return 404, {"error": "not found"}


def _now() -> str:
    """The site's own form of a date and time (UTC: the service cannot know the site's zone)."""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _log(log, rid: str, path: str, code: int, t0: float):
    """One line per call: never the body, the context, a secret or a signature."""
    log.write(json.dumps({"request": rid, "route": path[:40], "status": code,
                          "ms": int((time.monotonic() - t0) * 1000)}) + "\n")
    log.flush()


def make_handler(svc: Service, log=sys.stderr):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _send(self, code: int, body: dict):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            t0, rid, code = time.monotonic(), (self.headers.get("X-iVendNext-Request-Id") or "-")[:40], 500
            try:
                n = int(self.headers.get("Content-Length") or 0)
                code, out = svc.handle("POST", self.path, self.headers, self.rfile.read(n))
                return self._send(code, out)
            finally:
                _log(log, rid, self.path, code, t0)

        def do_GET(self):
            self._send(*svc.handle("GET", self.path, self.headers, b""))

        def log_message(self, fmt, *args):     # the server's own access line carries the path; keep it off
            pass

    return Handler


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
    """The function's call: the answer, and one log line."""
    t0 = time.monotonic()
    code, out = svc.handle(method, path, headers, raw)
    _log(sys.stdout, (headers.get("X-iVendNext-Request-Id") or "-")[:40], path, code, t0)
    return code, out


# As a function on CitiXsys hosting (app.json "runs": "function"; guide chapter 1a): settings from the environment.
lambda_handler = function.entry(lambda: Service(dict(os.environ)), handle,
                                scheduled=lambda svc, name, seconds: svc.pass_all(seconds))


def env(path: str) -> dict:
    out = {}
    for line in open(path):
        if "=" in line and not line.startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            out[k] = v
    return out


ONE = ("PP_BASE", "PP_KEY", "PP_SECRET", "PP_SAFE_SECRET", "PP_BANKING_SECRET", "PP_AUDIT_SECRET")


def one_retailer(conf: dict) -> bool:
    """One retailer's service starts with the three secrets a 1.1 install hands back (1.2, the bench of 19 Dec: it asked
    for 1.0's five); a 1.0 install's close and handover secrets are kept when given."""
    return all(oneshop.value(conf, k) for k in ONE)


def main():
    args = sys.argv[1:]
    once = args[:1] == ["--pass"]
    args = args[1:] if once else args
    conf = dict(os.environ, **(env(args[0]) if args else {}))
    if oneshop.many(conf):
        svc = Service(conf)
    elif one_retailer(conf):
        svc = Service(conf, Tenant(conf["PP_BASE"], conf["PP_KEY"], conf["PP_SECRET"]))
    else:
        raise SystemExit("set " + ", ".join(ONE) + " (one retailer), or IVN_LIBRARY_APP with a store (many "
                         "retailers): the app does not start without a way to check a press")
    if once:                            # one pass, as the hosting's schedule runs it
        svc.pass_all()
        return
    srv = ThreadingHTTPServer(("0.0.0.0", int(conf.get("PP_PORT") or conf.get("PORT") or 8165)), make_handler(svc))
    print(f"s65 cash office on :{srv.server_port} ({'many retailers, ' + svc.app if svc.app else 'one retailer'}, "
          f"prefix {cof.PREFIX})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
