#!/usr/bin/env python3
"""S67 — *Loss prevention*: the quarter-hour pass that turns the day's till records into scored cases, the night's read of
the stock's losses, and the service behind the Desk button *Open a case* on a sale (standard library only).

    a schedule ``pass`` (every 15 minutes): reads the till's records changed since its newest event, writes one event
                        each, scores them by the enabled rules, and opens or adds to cases. The first pass from 02:00 on,
                        on the site's clock, also reads this month's and last month's stock counts and write-offs
                        (``night``): the events behind the report *Stock losses*
    POST /lpc/open      *Open a case* on a submitted sale   →  200 {"message": …, "open_record": {the case}}
    GET  /health        200 {"ok": 1, "zones": …}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

It reads with the app's own user's key (that user's rights, never the pressing user's): submitted sales (POS Invoice,
the lines a manual discount or a typed price marks, those taken back with no sale, and what was paid back on an order), the drawer log, the approval requests and the offline
approvals' log, the loyalty journal's redemptions, the POS Profiles' and tills' stores, the stores' walk-in customers, the till days an offline approval
names, the kept voided sales, the reprint log, the stock counts and write-offs with their types and first comments, and the
site's time zone. It writes only the app's own records: events and cases. It writes nothing to a sale.

ONE RETAILER (an env file):
    PP_BASE, PP_KEY, PP_SECRET (the app's user), PP_OPEN_SECRET (handed back at install as pp_lpc:sub:open), PP_PORT
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_lpc), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
LPC_PREFIX (default PP LPC; IVENDNEXT LPC for the library's app) · PORT (default 8080)

    python3 service/app.py service/.env.local        # then, once a quarter hour:  python3 service/app.py --pass <env>
    python3 service/app.py --night <env>             # a pass that reads the stock too, whatever the hour

The door (``Tenant``) and the press's shape are S65's (``samples/s65_cash_office/service/app.py``), the site's clock and
the pass's claim S66's (``samples/s66_store_tasks/service/app.py``): a defect here is a defect there.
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
import zoneinfo
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import function  # noqa: E402
import lpc  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

KEYS = ("open",)                       # the manifest's extension_subscriptions[].key
ROUTES = {"/lpc/open": "open"}
STALE = "TimestampMismatchError"       # the site's refusal of a write whose ``modified`` is not the record's own
TWICE = ("UniqueValidationError", "DuplicateEntryError")   # an event written once already (its key is unique)
RIGHTS_KINDS = ("PermissionError",)
READ_S = 8.0                           # a read while somebody waits (*Open a case*)
PASS_READ_S = 30.0                     # a read in the pass, where nobody waits: a month-end count has a great many lines
CHUNK_BYTES = 2000                     # a long ``in`` list is read in parts, so the request line stays short
ZONE_KEEP_S = 3600
KEPT_VOID = [["docstatus", "=", 0], ["custom_void_transaction", "=", 1]]   # a sale voided whole, kept as a draft
REPAIR = "ivendnext_rpr_repair"        # *Repairs* names the repair on the stock issue of its spare parts
WRITERS = 4                            # events written side by side, a night
KEEP_S = 60                            # a night stops this long before the run's end, and goes on at the next pass
NIGHT_KEPT_S = 3 * 86400               # a site's night is claimed for its day
SITE_DEFAULT_ZONE = "Asia/Kolkata"     # the zone a site keeps its clock in when its setup never set one
SALE = ["name", "owner", "posting_date", "posting_time", "pos_profile", "set_warehouse", "custom_pos_terminal",
        "customer", "grand_total", "currency", "is_return", "modified", "creation"]
STAMP = ["discount_amount", "custom_mpos_sale_discount_pct", "custom_mpos_sale_discount_amt"]
ORDER = ["transaction_mode", "custom_pos_recall_reference", "return_against"]
PAID = ["transaction_mode", "return_against", "custom_ar_payment_total"]
ENTRY, ENTRY_LINE, STOCK_COUNT, COUNT_LINE = ("Stock Entry", "Stock Entry Detail", "Stock Reconciliation",
                                              "Stock Reconciliation Item")
NOT_SET_UP = ("Loss prevention is not set up yet: no key from this site has reached it. Ask whoever looks after "
              "iVendNext to press Connect again on the app.")
REFUSED = ("The app may not read the sale or write its cases. Ask whoever looks after iVendNext to check the app's user "
           "and its role (the app's set-up names them).")
CONNECT_AGAIN = " Then press Connect again on the app."
GONE = "This sale was not found. Open it again from the list."
NO_WHY = "Say why in a few words, then press again."


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code = code
        self.kind = kind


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
    """The service's only door into iVendNext: the record API, as the app's own user (token key:secret)."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = READ_S):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _call(self, method: str, path: str, body: dict | None = None, query: dict | None = None) -> dict:
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise TenantError(f"{method} {path.split('/')[0]} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {path.split('/')[0]} -> {type(e).__name__}") from None

    def _data(self, method: str, path: str, body: dict | None = None, query: dict | None = None, kind=dict):
        try:
            data = self._call(method, path, body, query)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"{method} {path.split('/')[0]} -> an answer with no data") from None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {path.split('/')[0]} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str) -> dict:
        return self._data("GET", f"{doctype}/{name}")

    def rows(self, doctype: str, fields: list, filters: list, order_by: str = "", group_by: str = "",
             limit: int = 0) -> list:
        q = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if order_by:
            q["order_by"] = order_by
        if group_by:
            q["group_by"] = group_by
        return [r for r in self._data("GET", doctype, query=q, kind=list) if isinstance(r, dict)]

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body)


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def user_key(record: dict | None) -> str | None:
    users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
    return record["secrets"][users[0]] if users else None


def zone_of(name: str):
    for n in (name, SITE_DEFAULT_ZONE):
        try:
            return zoneinfo.ZoneInfo(n)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError, TypeError):
            continue
    return datetime.timezone.utc


def zones_ok() -> bool:
    try:
        zoneinfo.ZoneInfo("America/New_York")
        return True
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return False


def _chunks(names: list[str]) -> list[list[str]]:
    out, part, size = [], [], 0
    for n in names:
        if part and size + len(n) > CHUNK_BYTES:
            out.append(part)
            part, size = [], 0
        part.append(n)
        size += len(n) + 4
    return out + ([part] if part else [])


def of(table: str, field: str) -> str:
    """A field of a record's own table, as a list read names it."""
    return f"`tab{table}`.{field}"


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("LPC_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but LPC_PREFIX is not (IVENDNEXT LPC for the App library's app)")
        lpc.use_prefix(prefix or "PP LPC")
        self.tenants, self.now = tenants, now
        if self.app:
            self.store = store or shops.open_store(conf)
        else:
            one = oneshop.settings(conf, ["PP_OPEN_SECRET"])
            self.secrets = {"open": one["PP_OPEN_SECRET"]}
            self.tenant = tenant
        self._zones: dict = {}
        self._nights: dict = {}
        self._lock = threading.Lock()

    # ── which retailer ──
    def caller(self, headers, sub: str) -> tuple[str, list[str], object | None]:
        """(the site's name, the secrets its press may be signed with, its door: None until it handed over a key)."""
        if not self.app:
            return "-", [self.secrets[sub]], self.tenant
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{sub}")]
        key = user_key(record)
        return site or "", secrets, (self.tenants(record["url"], key) if key else None)

    def site_now(self, door, site: str) -> datetime.datetime:
        """The site's own date and time (naive, its clock), from its time zone in System Settings."""
        kept = self._zones.get(site)
        if not kept or time.monotonic() - kept[0] > ZONE_KEEP_S:
            name = (door.doc("System Settings", "System Settings") or {}).get("time_zone") or SITE_DEFAULT_ZONE
            kept = (time.monotonic(), zone_of(name))
            with self._lock:
                self._zones[site] = kept
        return datetime.datetime.fromtimestamp(self.now(), kept[1]).replace(tzinfo=None, microsecond=0)

    # ── what the pass reads ──
    @staticmethod
    def store_walk_ins(door, customer: str = "") -> set:
        """The customer the till puts on a sale nobody is named on: the *Cash Customer* of the store's Warehouse (every
        store's, or ``customer`` alone when it is one). None on a site whose app has no *Read* on Warehouse yet (not
        updated to 0.3.0): the tills' own customers are then all there is."""
        try:
            return {r["custom_cash_customer"] for r in door.rows("Warehouse", ["custom_cash_customer"], [
                ["custom_cash_customer", "=", customer] if customer else ["custom_cash_customer", "is", "set"]])}
        except TenantError as e:
            if e.code != 403:
                raise
            return set()

    def lookups(self, door) -> tuple[dict, dict, set]:
        """The store of each POS Profile and of each till (POS Terminal), and the walk-in customers."""
        rows = door.rows("POS Profile", ["name", "warehouse", "customer"], [])
        profiles = {r["name"]: r.get("warehouse") or "" for r in rows}
        walk_ins = {r["customer"] for r in rows if r.get("customer")} | self.store_walk_ins(door)
        terminals = {r["name"]: r.get("store") or "" for r in door.rows("POS Terminal", ["name", "store"], [])}
        return profiles, terminals, walk_ins

    def sales_with_lines(self, door, field: str, value: str, start: str, line_fields: list[str]) -> list:
        """Submitted sales changed since ``start`` with a line whose ``field`` is ``value``: [(sale, its lines)]."""
        return self.lines_of(door.rows("POS Invoice", SALE + ORDER + STAMP + self.line(line_fields), [
            ["docstatus", "=", 1], ["modified", ">=", start], ["POS Invoice Item", field, "=", value]]), line_fields)

    @staticmethod
    def line(line_fields: list[str]) -> list[str]:
        return [f"{of('POS Invoice Item', f)} as line_{f}" for f in line_fields]

    @staticmethod
    def lines_of(rows: list, line_fields: list[str]) -> list:
        out: dict = {}
        for r in rows:
            sale, lines = out.setdefault(r["name"], (r, []))
            lines.append({f: r.get(f"line_{f}") for f in line_fields})
        return list(out.values())

    def counted_once(self, door, sales: list, field: str, value: str, line_fields: list[str]) -> list:
        """The sales whose discounts or typed prices count, each with the order it replaces: ``[(sale, lines, before)]``. A
        till order is booked again at its hand-over, and again whole at each change; what was given counts once, when it
        was placed. ``before``: (the order before, its own such lines), read by name for the changed orders alone."""
        sales = [(s, lines) for s, lines in sales if not lpc.handed_over(s)]
        before: dict = {}
        for part in _chunks(sorted({lpc.replaces(s) for s, _ in sales} - {""})):
            named = [["name", "in", part], ["transaction_mode", "=", lpc.ORDER]]
            before.update({r["name"]: (r, []) for r in door.rows("POS Invoice", ["name"] + STAMP, named)})
            before.update({r["name"]: (r, lines) for r, lines in self.lines_of(door.rows(
                "POS Invoice", ["name"] + STAMP + self.line(line_fields),
                named + [["POS Invoice Item", field, "=", value]]), line_fields)})
        return [(s, lines, before.get(lpc.replaces(s))) for s, lines in sales]

    @staticmethod
    def sales_named(door, names) -> dict:
        return {s["name"]: s for part in _chunks(sorted(names)) for s in door.rows("POS Invoice", SALE, [["name", "in", part]])}

    def read_kind(self, door, kind: str, start: str, profiles: dict, terminals: dict, walk_ins: set,
                  kinds: set | frozenset = frozenset()) -> list[dict]:
        clean = lambda s: lpc.without_walk_in(s, walk_ins)  # noqa: E731
        if kind in (lpc.REFUND, lpc.NO_RECEIPT):
            booked = [["docstatus", "=", 1], ["modified", ">=", start]]
            back = [(s, None) for s in door.rows("POS Invoice", SALE + PAID, booked + [["is_return", "=", 1]])]
            back += [(s, lines) for s, lines in self.sales_with_lines(door, "transaction_mode", lpc.ITEM_RETURN, start, ["amount"])
                     if not s.get("is_return")]
            if kind == lpc.REFUND:
                back += [(s, None) for s in door.rows("POS Invoice", SALE + PAID, booked + [
                    ["transaction_mode", "=", lpc.PAY_BACK], ["custom_ar_payment_total", "<", 0]])]
            return [e for s, lines in back for e in lpc.refund_events(clean(s), profiles, lines) if e["kind"] == kind]
        if kind == lpc.VOID:
            line = [["remarks", "like", "% ×%"], ["modified", ">=", start]]       # the void line's shape, in any language
            sales = door.rows("POS Invoice", SALE + ["remarks"], [["docstatus", "=", 1]] + line) \
                + door.rows("POS Invoice", SALE + ["remarks"], KEPT_VOID + line)      # taken off before the whole was voided
            return [e for s in sales for e in lpc.void_events(clean(s), profiles)]
        if kind == lpc.SALE_VOIDED:
            reason = "Item Reason Code"
            drafts = door.rows("POS Invoice", SALE + [f"{of(reason, 'reason_type')} as reason_type",
                                                      f"{of(reason, 'reason_code')} as reason_code",
                                                      f"{of(reason, 'comment')} as said"],
                               KEPT_VOID + [["modified", ">=", start]])
            asked = door.rows("Retail Override Request", ["name", "requested_by", "resolved_approver", "store",
                                                          "consumed_invoice", "resolved_on", "creation", "modified"],
                              [["capability", "=", "void-sale"], ["status", "in", list(lpc.GIVEN)], ["modified", ">=", start]])
            return lpc.sale_voided_events([clean(d) for d in lpc.one_reason(drafts)], asked, profiles)
        if kind == lpc.DISCOUNT:
            by_sale: dict = {}
            marked = ("custom_discount_source", "Manual Discount", ["item_code", "discount_amount", "qty"])
            for field in ("custom_mpos_sale_discount_pct", "custom_mpos_sale_discount_amt"):   # the cashier's own
                for s in door.rows("POS Invoice", SALE + ORDER + STAMP, [["docstatus", "=", 1], ["is_return", "=", 0],
                                                                         [field, ">", 0], ["modified", ">=", start]]):
                    by_sale[s["name"]] = (s, [])
            for s, lines in self.sales_with_lines(door, marked[0], marked[1], start, marked[2]):
                if not s.get("is_return"):
                    by_sale[s["name"]] = (by_sale.get(s["name"], (s, []))[0], lines)
            return [e for s, lines, before in self.counted_once(door, list(by_sale.values()), *marked)
                    if (e := lpc.discount_event(clean(s), lines, profiles, before))]
        if kind == lpc.PRICE:
            marked = ("custom_mpos_price_intent", "Open Price",
                      ["item_code", "custom_mpos_list_rate", "custom_mpos_typed_rate", "price_list_rate", "qty"])
            # a return of a sale, or an order's cancel, carries the price typed at that sale: nobody typed it again
            sales = [(s, lines) for s, lines in self.sales_with_lines(door, marked[0], marked[1], start, marked[2])
                     if not (s.get("is_return") and s.get("return_against"))]
            return [e for s, lines, before in self.counted_once(door, sales, *marked)
                    if (e := lpc.price_event(clean(s), lines, profiles, before))]
        if kind == lpc.NO_SALE:
            rows = door.rows("Cash Drawer Log", ["name", "cashier", "pos_terminal", "cash_drawer_opening_date",
                                                 "reason_code", "creation", "modified"],
                             [["operation", "=", "Manual"], ["modified", ">=", start]])
            return [lpc.drawer_event(r, terminals) for r in rows]
        if kind == lpc.APPROVAL:
            out = [e for r in door.rows("Retail Override Request",
                                        ["name", "request_type", "status", "requested_by", "resolved_approver", "store",
                                         "item_code", "line_amount", "discount_value", "resolved_on", "creation",
                                         "modified", "capability", "verb"],
                                        [["status", "in", list(lpc.RESOLVED)], ["modified", ">=", start]])
                   if not lpc.is_own_kind(r, kinds) and (e := lpc.request_event(r))]
            # a manager's act on a till day (an offline till's sales posted); a row on a sale or a till is the
            # sale's own approval (read above as its request) or a till freed, never a cashier's approval
            logs = door.rows("Manager Override Log", ["name", "user", "pos_command", "description", "posting_date",
                                                      "reference_doctype", "reference_name", "creation", "modified"],
                             [["reference_doctype", "=", "POS Opening Entry"], ["modified", ">=", start]])
            names = sorted({r["reference_name"] for r in logs if r.get("reference_doctype") == "POS Opening Entry"
                            and r.get("reference_name")})
            openings = {}
            for part in _chunks(names):
                for o in door.rows("POS Opening Entry", ["name", "user", "custom_current_cashier", "pos_profile",
                                                         "custom_active_pos_terminal"], [["name", "in", part]]):
                    openings[o["name"]] = o
            return out + [lpc.override_log_event(r, openings, terminals, profiles) for r in logs]
        if kind == lpc.REPRINT:
            logs = door.rows("Reprint Transaction Log", ["name", "pos_invoice", "cashier", "manager", "printed_on", "creation",
                                                         "modified"], [["modified", ">=", start]])
            sales = self.sales_named(door, {r["pos_invoice"] for r in logs if r.get("pos_invoice")})
            return lpc.reprint_events(logs, {n: clean(s) for n, s in sales.items()}, profiles)
        if kind == lpc.COMP:
            return [lpc.comp_event(r) for r in door.rows(
                "Retail Override Request", ["name", "requested_by", "resolved_approver", "store", "line_amount",
                                            "resolved_on", "creation", "modified"],
                [["capability", "=", "check-comp"], ["status", "in", list(lpc.GIVEN)], ["modified", ">=", start]])]
        if kind in (lpc.LOYALTY, lpc.EARNED):
            rows = door.rows("Loyalty Journal", ["name", "customer", "loyalty_points", "transaction_type",
                                                 "transaction_id", "creation", "modified"],
                             [["loyalty_points", "<" if kind == lpc.LOYALTY else ">", 0], ["modified", ">=", start]])
            sales = self.sales_named(door, {r["transaction_id"] for r in rows if r.get("transaction_type") == "POS Invoice"
                                            and r.get("transaction_id")})
            if kind == lpc.EARNED:
                return [e for r in rows if r.get("customer") not in walk_ins and r.get("transaction_type") == "POS Invoice"
                        and (e := lpc.earned_event(r, sales.get(r.get("transaction_id")), profiles))]
            return [e for r in rows if (e := lpc.loyalty_event(
                r, sales.get(r.get("transaction_id")) if r.get("transaction_type") == "POS Invoice" else None, profiles))]
        return []

    def collect(self, door, now: datetime.datetime, kinds: set[str], deadline: float) -> dict:
        """Each watched kind's till records changed since that kind's newest event (a rule switched on mid-day reads its
        kind from 26 hours back), written as events (each once), oldest first. When the time is up the rest waits for the
        next pass, which goes on from the newest one written."""
        profiles, terminals, walk_ins = self.lookups(door)
        found, missed, starts = {}, {}, {}
        for kind in [k for k in lpc.READ_KINDS if k in kinds]:
            newest = door.rows(lpc.EVENT, ["source_modified"], [["source", "=", lpc.TILL], ["kind", "=", kind],
                                                                ["source_modified", "is", "set"]],
                               order_by="source_modified desc", limit=1)
            start = starts[kind] = lpc.since(now, newest[0]["source_modified"] if newest else None)
            try:
                for e in self.read_kind(door, kind, start, profiles, terminals, walk_ins, kinds):
                    found[e["event_key"]] = e
            except TenantError as e:
                if e.code in (403, 404, 417):      # a record type this site lacks or the app may not read
                    missed[kind] = f"HTTP {e.code}"
                    continue
                raise
        have = set()
        for part in _chunks(sorted(found)):
            have |= {r["event_key"] for r in door.rows(lpc.EVENT, ["event_key"], [["event_key", "in", part]])}
        written, failed = 0, {}
        for e in sorted((e for k, e in found.items() if k not in have),
                        key=lambda e: (e.get("source_modified") or "", e["event_key"])):
            if time.monotonic() > deadline:
                failed["the time ran out"] = f"{len([k for k in found if k not in have]) - written} events wait for the next pass"
                break
            try:
                door.insert(lpc.EVENT, e)
                written += 1
            except TenantError as err:
                if err.kind in TWICE:
                    continue
                if err.code is None:           # the site did not answer: the next pass reads it again
                    raise
                failed[e["event_key"]] = str(err)     # one odd record never stops the rest of the pass
        out = {"since": min(starts.values()) if starts else None, "events": written}
        return dict(out, **({"missed": missed} if missed else {}), **({"failed": failed} if failed else {}))

    def complete_outside(self, door, now: datetime.datetime) -> int:
        """An outside event that names a sale gets the sale's cashier, till and store where it left them blank."""
        rows = door.rows(lpc.EVENT, ["name", "sale", "cashier", "till", "store", "customer"],
                         [["source", "not in", list(lpc.OURS)], ["sale", "is", "set"], ["cashier", "is", "not set"],
                          ["modified", ">=", lpc.window_start(now, lpc.LOOKBACK_H)]])
        if not rows:
            return 0
        profiles, _, walk_ins = self.lookups(door)
        sales = {}
        for part in _chunks(sorted({r["sale"] for r in rows})):
            for s in door.rows("POS Invoice", SALE, [["name", "in", part]]):
                sales[s["name"]] = s
        done = 0
        for r in rows:
            s = sales.get(r["sale"])
            if not s:
                continue
            v = {k: x for k, x in lpc._sale_values(lpc.without_walk_in(s, walk_ins), profiles).items()
                 if x and not r.get(k) and k != "sale"}
            if v:
                door.update(lpc.EVENT, r["name"], v)
                done += 1
        return done

    # ── cases ──
    def open_cases(self, door) -> dict:
        names = [r["name"] for r in door.rows(lpc.CASE, ["name"], [["status", "!=", lpc.CLOSED]])]
        out = {}
        for n in names:
            c = lpc.Case(door.doc(lpc.CASE, n))
            if c.subject:
                out[(c.per, c.subject)] = c
        return out

    def last_closed(self, door, now: datetime.datetime, hours: int) -> dict:
        out = {}
        for r in door.rows(lpc.CASE, ["per", "cashier", "till", "store", "customer", "closed_at"],
                           [["status", "=", lpc.CLOSED], ["closed_at", ">=",
                                                          lpc.window_start(now, max(hours, lpc.EVIDENCE_H_MAX) + 24)]]):
            key = (r.get("per"), r.get(lpc.PER.get(r.get("per"), "")))
            out[key] = max(out.get(key) or "", str(r.get("closed_at") or ""))
        return out

    def stamp_closed(self, door, now: datetime.datetime) -> int:
        rows = door.rows(lpc.CASE, ["name", "modified"], [["status", "=", lpc.CLOSED], ["closed_at", "is", "not set"]])
        for r in rows:
            try:
                door.update(lpc.CASE, r["name"], {"closed_at": str(r["modified"])[:19], "modified": r["modified"]})
            except TenantError as e:
                if e.kind != STALE:
                    raise
        return len(rows)

    def score(self, door, now: datetime.datetime) -> dict:
        rules = [r for r in door.rows(lpc.RULE, ["name", "title", "kind", "source", "per", "at_least",
                                                 "amount_at_least", "within_hours", "score", "cases_go_to", "store",
                                                 "enabled"], [["enabled", "=", 1]]) if lpc.rule_ok(r)]
        by_name = {r["name"]: r for r in rules}
        widest = max([int(r["within_hours"]) for r in rules] or [0])
        cases = self.open_cases(door)
        closed = self.last_closed(door, now, widest)
        events_of: dict = {}

        def subject_events(per: str, value: str, start: str, kind: str = "", rule: dict | None = None) -> list:
            field = lpc.PER[per]
            f = [[field, "=", value], ["at", ">=", start]]
            if kind:
                f.append(["kind", "=", kind])
            if rule and rule.get("source"):
                f.append(["source", "=", rule["source"]])
            if rule and rule.get("store"):
                f.append(["store", "=", rule["store"]])
            if kind in lpc.STOCK_KINDS:                 # a document canceled since is kept at 0, and counts for no rule
                f.append(["reason", "not in", list(lpc.OUT)])
            key = (field, value, start, kind, (rule or {}).get("name"))
            if key not in events_of:
                events_of[key] = door.rows(lpc.EVENT, ["name", "kind", "at", "amount", "sale", "clip", "detail",
                                                       "store", "creation"], f, order_by="at asc")
            return events_of[key]

        opened = met = 0
        for rule in rules:
            field = lpc.PER[rule["per"]]
            f = [["kind", "=", rule["kind"]], [field, "is", "set"],
                 ["at", ">=", lpc.rule_start(rule, now)]]
            if rule.get("source"):
                f.append(["source", "=", rule["source"]])
            if rule.get("store"):
                f.append(["store", "=", rule["store"]])
            if rule["kind"] in lpc.STOCK_KINDS:
                f.append(["reason", "not in", list(lpc.OUT)])
            groups = door.rows(lpc.EVENT, [field, "count(name) as n", "sum(amount) as total"], f, group_by=field)
            for g in groups:
                value = g.get(field)
                if not value or not lpc.met(rule, int(g.get("n") or 0), g.get("total")):
                    continue
                events = subject_events(rule["per"], value, lpc.rule_start(rule, now), rule["kind"], rule)
                case = cases.get((rule["per"], value))
                events = lpc.after_close(events, closed.get((rule["per"], value)))   # never a closed case's events
                if case is None:
                    n, total = lpc.totals(events)
                    if not lpc.met(rule, n, total):
                        continue
                    case = cases[(rule["per"], value)] = lpc.Case(None, rule["per"], value)
                    case.store = value if rule["per"] == "Store" else lpc.subject_store(events)
                n, total = lpc.totals(events)
                case.add(events)
                met += case.meet(rule, n, total)
        # an open cashier's or customer's case gathers that subject's other events within its rules' windows (the
        # no-sale open beside the refunds); a till's case only the kinds it met and outside events; a store's none
        # (every event in a store is no evidence)
        for (per, value), case in cases.items():
            met_rules = [by_name[n] for n in case.rules if n in by_name]
            hours = min(max([int(r["within_hours"]) for r in met_rules] or [widest]), lpc.EVIDENCE_H_MAX)
            if per == "Store" or not hours:
                continue
            got = subject_events(per, value, lpc.window_start(now, hours))
            kinds = {r["kind"] for r in met_rules} | {lpc.OUTSIDE}
            if per == "Till":
                got = [e for e in got if e.get("kind") in kinds]
            elif per == "Cashier" and lpc.EARNED not in kinds:       # every member she serves earns points: no evidence
                got = [e for e in got if e.get("kind") != lpc.EARNED]
            case.add(lpc.after_close(got, closed.get((per, value))))
        # an outside event naming a sale lands on every open case holding that sale, whenever it arrives
        outside = door.rows(lpc.EVENT, ["name", "kind", "at", "amount", "sale", "clip", "detail", "store"],
                            [["source", "not in", list(lpc.OURS)], ["sale", "is", "set"],
                             ["modified", ">=", lpc.window_start(now, lpc.LOOKBACK_H)]])
        for e in outside:
            for case in cases.values():
                if any(r.get("sale") == e["sale"] for r in case.rows):
                    case.add([e])
        written = 0
        for case in cases.values():
            body = case.body(lpc.fmt(now))
            if body is None:
                continue
            try:
                if case.new:
                    door.insert(lpc.CASE, body)
                    opened += 1
                else:
                    door.update(lpc.CASE, case.doc["name"], body)
                written += 1
            except TenantError as e:
                if e.kind != STALE:            # someone saved the case meanwhile: the next pass adds it again
                    raise
        return {"rules": len(rules), "met": met, "opened": opened, "cases_written": written}

    # ── the night: the stock's losses ──
    def night_name(self, site: str, now: datetime.datetime, days: int = 0) -> str:
        return f"stock|{site}|{(now - datetime.timedelta(days=days)).date().isoformat()}"

    def night_due(self, site: str, now: datetime.datetime) -> bool:
        """Whether this pass reads the stock: the day's first from 02:00 on. The day is claimed in the store that keeps the
        retailers (one retailer: in this process), and given back by a night that did not finish."""
        if now.hour < lpc.NIGHT_FROM:
            return False
        if self.app:
            return self.store.claim(self.night_name(site, now), self.now(), NIGHT_KEPT_S)
        due = self._nights.get(site) != now.date()
        self._nights[site] = now.date()
        return due

    def night_over(self, site: str, now: datetime.datetime, done: bool):
        if self.app:
            self.store.delete(self.night_name(site, now, days=1 if done else 0))
        elif not done:
            self._nights.pop(site, None)

    def night(self, door, now: datetime.datetime, deadline: float) -> dict:
        """This month's stock counts and write-offs and last month's, a week at a time, the newest first, beside the events
        written for them: the new ones are written, and those whose document moved are put right (``lpc.night_changes``).
        ``{"done": False}`` when the time ran out; the next pass goes on from what is written."""
        out = {"done": True, "new": 0, "put_right": 0}
        ticked = f"{lpc.PREFIX.lower().replace(' ', '_')}_not_a_loss"
        not_losses = {r["name"] for r in door.rows("Stock Entry Type", ["name"], [[ticked, "=", 1]])}
        returns: dict = {}
        for r in door.rows("POS Profile", ["warehouse", "custom_mpos_return_warehouse"],
                           [["custom_mpos_return_warehouse", "is", "set"], ["disabled", "=", 0]]):
            returns.setdefault(r["custom_mpos_return_warehouse"], set()).add(r.get("warehouse"))
        repairs, failed = [REPAIR], []
        for first, last in lpc.months(now):
            if time.monotonic() > deadline:
                return dict(out, done=False)
            found = {e["event_key"]: e for e in self.write_offs(door, first, last, not_losses, returns, repairs)
                     + self.counts(door, first, last, returns)}
            events = door.rows(lpc.EVENT, ["name", "event_key", "document_type", "document", *lpc.KEPT],
                               [["source", "=", lpc.STOCK], ["at", ">=", f"{first} 00:00:00"], ["at", "<=", f"{last} 23:59:59"]])
            canceled = set()
            for doctype in (ENTRY, STOCK_COUNT):
                gone = {e["document"] for e in events if e["event_key"] not in found and e.get("document_type") == doctype}
                for part in _chunks(sorted(gone)):
                    canceled |= {r["name"] for r in door.rows(doctype, ["name"], [["docstatus", "=", 2], ["name", "in", part]])}
            new, moved = lpc.night_changes(found, events, canceled)
            jobs = [lambda e=e: door.insert(lpc.EVENT, e) for e in new] \
                + [lambda n=n, c=c: door.update(lpc.EVENT, n, c) for n, c in moved]
            wrote = self.write_all(jobs, deadline, failed)
            out["new"] += min(wrote, len(new))
            out["put_right"] += max(wrote - len(new), 0)
            if wrote < len(jobs):
                return dict(out, done=False)
        return dict(out, **({"failed": failed[:5]} if failed else {}))

    @staticmethod
    def write_all(jobs: list, deadline: float, failed: list) -> int:
        """The writes, a few side by side, until the time is up; how many were tried. An event another pass wrote is one. One
        the site refuses never stops the rest: it is said in the pass's log line, and tried again the next night."""
        def one(job):
            try:
                job()
            except TenantError as e:
                if e.code is None:                     # the site did not answer: the next pass goes on from here
                    raise
                if e.kind not in TWICE:
                    failed.append(str(e))
        done = 0
        with concurrent.futures.ThreadPoolExecutor(WRITERS) as pool:
            while done < len(jobs) and time.monotonic() < deadline:
                part = jobs[done:done + 10 * WRITERS]
                list(pool.map(one, part))
                done += len(part)
        return done

    def write_offs(self, door, first: str, last: str, not_losses: set, returns: dict, repairs: list) -> list[dict]:
        """The week's stock issues that are losses, one event for each issue and store at the site's own value."""
        store = of(ENTRY_LINE, "s_warehouse")

        def read(more: list) -> list:
            return door.rows(ENTRY, ["name", "posting_date", "posting_time", "creation", "owner", "stock_entry_type",
                                     "remarks", f"{store} as store", f"sum({of(ENTRY_LINE, 'amount')}) as value", *more],
                             [["docstatus", "=", 1], ["purpose", "=", lpc.PLAIN_ISSUE], ["posting_date", ">=", first],
                              ["posting_date", "<=", last], [ENTRY_LINE, "s_warehouse", "is", "set"]],
                             group_by=f"{of(ENTRY, 'name')}, {store}")
        try:
            rows = read([f"{f} as repair" for f in repairs])
        except TenantError as e:
            if e.code != 417 or not repairs:
                raise
            repairs.clear()                              # no *Repairs* app here: its field is not on a stock entry
            rows = read([])
        rows = [r for r in rows if lpc.is_loss(r, not_losses)]
        silent = {r["name"] for r in rows if not r.get("remarks")}
        notes: dict = {}
        for part in _chunks(sorted(silent)):             # iVendNext Handheld keeps the reason typed there as a comment
            for c in door.rows("Comment", ["reference_name", "content"], [
                    ["reference_doctype", "=", ENTRY], ["comment_type", "=", "Comment"], ["reference_name", "in", part]],
                    order_by="creation asc"):
                notes.setdefault(c["reference_name"], lpc.plain(c.get("content")))
        return [lpc.write_off_event(r, notes.get(r["name"], ""), returns) for r in rows]

    def counts(self, door, first: str, last: str, returns: dict) -> list[dict]:
        """The week's stock counts, one event for each count and store. A price put right and a store's opening stock are the
        same record type: neither is a count, nor is a line whose quantity did not change (kept as text by the site)."""
        store, value = of(COUNT_LINE, "warehouse"), of(COUNT_LINE, "amount_difference")
        rows = []
        for sign in ("<", ">"):
            rows += door.rows(STOCK_COUNT, ["name", "posting_date", "posting_time", "creation", "owner",
                                            f"{store} as store", f"sum({value}) as value"],
                              [["docstatus", "=", 1], ["purpose", "=", STOCK_COUNT], ["posting_date", ">=", first],
                               ["posting_date", "<=", last], [COUNT_LINE, "quantity_difference", "not in", ["0", "0.0", "-0.0"]],
                               [COUNT_LINE, "amount_difference", sign, 0]], group_by=f"{of(STOCK_COUNT, 'name')}, {store}")
        return [lpc.count_event(p, returns) for p in lpc.counted(rows)]

    def losses(self, door, site: str, now: datetime.datetime, deadline: float, by_hand: bool = False) -> dict:
        """The night's read where it is due: ``{"stock": …}``, or nothing. A site not updated to 0.4.0 has no place for it."""
        if not (self.night_due(site, now) or by_hand):
            return {}
        done = False
        try:
            try:
                door.rows(lpc.EVENT, ["document"], [], limit=1)
            except TenantError as e:
                if e.code != 417:
                    raise
                return {}
            out = self.night(door, now, deadline)
            done = out["done"]
            return {"stock": out}
        except TenantError as e:                         # the till's events and the cases go on; the next pass tries again
            return {"stock": {"error": str(e)}}
        finally:
            self.night_over(site, now, done)

    def pass_site(self, door, site: str, deadline: float, by_hand: bool = False) -> dict:
        now = self.site_now(door, site)
        kinds = {r.get("kind") for r in door.rows(lpc.RULE, ["kind"], [["enabled", "=", 1]])}
        out = {"closed": self.stamp_closed(door, now)}
        out.update(self.collect(door, now, kinds, deadline))
        out["outside_completed"] = self.complete_outside(door, now)
        out.update(self.losses(door, site, now, deadline, by_hand))
        out.update(self.score(door, now))
        return out

    def pass_all(self, seconds: float = 900, by_hand: bool = False) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        end = time.monotonic() + seconds - KEEP_S
        claimed = function.Claimed(self.store, seconds) if self.app else None
        sites = claimed.sites() if claimed else ["-"]
        for i, site in enumerate(sites):
            started = time.monotonic()
            deadline = started + (end - started) / (len(sites) - i)      # a night takes a retailer's share of what is left
            try:
                _, _, door = self.caller({shops.SITE_HEADER: site}, "open") if self.app else ("-", [], self.tenant)
                if door is None:
                    out[site] = {"state": "not_set_up"}
                    continue
                door.timeout = PASS_READ_S
                out[site] = self.pass_site(door, site, deadline, by_hand)
            except TenantError as e:
                out[site] = {"error": str(e)}
            finally:
                if claimed:
                    claimed.release(site)
        print(json.dumps({"pass": out}), flush=True)
        return out

    # ── Open a case ──
    def open_case(self, door, site: str, name: str, user: str, inputs: dict, key: str) -> dict:
        why = " ".join(str(inputs.get("why") or "").split())
        if len(why) < 3:
            return lpc.message(NO_WHY, "warning")
        clip = str(inputs.get("clip") or "").strip()
        found = door.rows("POS Invoice", SALE, [["name", "=", name]])       # never the record whole: it holds the customer's phone
        if not found:
            return lpc.message(GONE, "warning")
        sale = found[0]
        now = self.site_now(door, site)
        prof = door.rows("POS Profile", ["name", "warehouse", "customer"], [["name", "=", sale.get("pos_profile") or ""]])
        profiles = {r["name"]: r.get("warehouse") or "" for r in prof}
        nobody = {r["customer"] for r in prof if r.get("customer")}
        if sale.get("customer") and sale["customer"] not in nobody:
            nobody |= self.store_walk_ins(door, sale["customer"])
        sale = lpc.without_walk_in(sale, nobody)
        event = lpc.hand_event(sale, profiles, why, clip, user, key, lpc.fmt(now))
        try:
            made = door.insert(lpc.EVENT, event)
        except TenantError as e:
            if e.kind not in TWICE:
                raise
            made = door.rows(lpc.EVENT, ["name"], [["event_key", "=", event["event_key"]]], limit=1)[0]
        made = {**event, "name": made["name"]}
        cashier = sale.get("owner") or ""
        found = door.rows(lpc.CASE, ["name"], [["per", "=", "Cashier"], ["cashier", "=", cashier],
                                               ["status", "!=", lpc.CLOSED]], order_by="creation desc", limit=1)
        case = lpc.Case(door.doc(lpc.CASE, found[0]["name"]) if found else None, "Cashier", cashier)
        if case.new:
            case.owner = user
            case.store = made.get("store") or ""
        if case.add([made]):
            case.note(f"Flagged by hand by {user} on {name}: {why}")
        body = case.body(lpc.fmt(now))
        if body is not None:
            if case.new:
                case.doc = door.insert(lpc.CASE, body)
            else:
                door.update(lpc.CASE, case.doc["name"], body)
        out = lpc.message(lpc.opened_words(case.doc["name"], case.new, cashier))
        out["open_record"] = {"doctype": lpc.CASE, "name": case.doc["name"]}
        return out

    def press(self, sub: str, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site, secrets, door = self.caller(headers, sub)
        except Exception:               # noqa: BLE001 — the retailers store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(lpc.verify(ts, sig, raw, s, now=self.now()) for s in secrets):
            return 401, {"error": "the signature does not match"}
        if testcall.is_test(headers):               # checked as a real call; the point itself does not run
            return testcall.answer(sub)
        try:
            name, user, inputs, key = lpc.press_of(json.loads(raw))
        except ValueError as e:
            return 400, {"error": str(e)}
        if door is None:
            return 200, lpc.message(NOT_SET_UP, "warning")
        try:
            return 200, self.open_case(door, site, name, user, inputs, key)
        except TenantError as e:
            if e.code in (401, 403) or (e.code == 417 and e.kind in RIGHTS_KINDS):
                return 200, lpc.message(REFUSED + (CONNECT_AGAIN if self.app and e.code == 401 else ""), "warning")
            if e.kind == STALE:
                return 200, lpc.message("The case was saved by someone else at the same moment. Press again.",
                                        "warning")
            return 502, {"error": str(e)}

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
        """One call: (status, answer). The web server below and the function entry both call this."""
        path = path.split("?", 1)[0]
        if method == "GET":
            return (200, {"ok": 1, "zones": zones_ok()}) if path == "/health" else (404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return shops.handle(self.store, self.app, path, headers, raw)
        if path in ROUTES:
            return self.press(ROUTES[path], headers, raw)
        return 404, {"error": "not found"}


def _log(log, rid: str, path: str, code: int, t0: float):
    """One line per call: never the body, a secret or a signature."""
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
                code, out = svc.handle("POST", self.path, self.headers, self.rfile.read(min(n, 1024 * 1024)))
                return self._send(code, out)
            finally:
                _log(log, rid, self.path, code, t0)

        def do_GET(self):
            self._send(*svc.handle("GET", self.path, self.headers, b""))

        def log_message(self, fmt, *args):
            pass

    return Handler


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
    t0 = time.monotonic()
    code, out = svc.handle(method, path, headers, raw)
    _log(sys.stdout, (headers.get("X-iVendNext-Request-Id") or "-")[:40], path, code, t0)
    return code, out


def scheduled(svc: Service, name: str, seconds: float) -> dict:
    """The hosting's schedule: ``pass`` every quarter hour."""
    return svc.pass_all(seconds) if name == "pass" else {}


# As a function on CitiXsys hosting (app.json "runs": "function", "schedule"; guide chapter 1a): settings from the
# environment, loaded once per copy.
lambda_handler = function.entry(lambda: Service(dict(os.environ)), handle, scheduled)


def env(path: str) -> dict:
    out = {}
    for line in open(path):
        if "=" in line and not line.startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            out[k] = v
    return out


def main():
    args = sys.argv[1:]
    night = bool(args) and args[0] == "--night"
    once = night or (bool(args) and args[0] == "--pass")
    args = args[1:] if once else args
    conf = dict(os.environ, **(env(args[0]) if args else {}))
    one = ("PP_BASE", "PP_KEY", "PP_SECRET", "PP_OPEN_SECRET")
    if oneshop.many(conf):
        svc = Service(conf)
    elif all(oneshop.value(conf, k) for k in one):
        svc = Service(conf, Tenant(conf["PP_BASE"], conf["PP_KEY"], conf["PP_SECRET"]))
    else:
        raise SystemExit("set " + ", ".join(one) + " (one retailer), or IVN_LIBRARY_APP with a store (many "
                         "retailers)")
    if once:
        svc.pass_all(by_hand=night)
        return
    srv = ThreadingHTTPServer(("0.0.0.0", int(conf.get("PP_PORT") or conf.get("PORT") or 8167)), make_handler(svc))
    print(f"s67 loss prevention on :{srv.server_port} ({'many retailers, ' + svc.app if svc.app else 'one retailer'}, "
          f"prefix {lpc.PREFIX})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
