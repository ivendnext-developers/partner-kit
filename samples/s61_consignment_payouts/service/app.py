"""S61 — *Consignment payouts*: the partner's service behind the retailer's two Desk buttons on a draft payout (standard
library only).

    POST /csg/work     the retailer's signed press of *Work out the payout* (``desk_action/1``)  →  200 {"message": …, "refresh": true}
    POST /csg/pay      the retailer's signed press of *Pay this payout*                          →  200 {"message": …, "refresh": true}
    POST /csg/owe      the retailer's signed press of *Work out a payout*, on a consignor          →  200 {"message": …, "refresh": true}
    POST /csg/paying   1.3.0: the site's signed webhook after an accounts role took the workflow's *Pay* step (v16): the
                       payout is *Paying*; the same check as *Pay this payout* moves it to Paid, or back to Draft with why
    GET  /health       200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"; ``lambda_handler`` below): it only
answers presses.

For the pressed payout it reads, with the app's own integration user's key (that user's rights, never the pressing
user's): the payout, its consignor's share and *Consigned since*, the consignor's payouts (one draft a consignor), the consignor's items
(each one's own share), every till sale line and Desk invoice line of those items, those sales' headers (a till order and
its hand-over are no sale: 1.5.0), the lines other payouts already hold, and the lines of the consignor's paid payouts with their sales' state (``consign.work_out``).
Since 1.2.0 a consignor may be a Supplier on *Cost per unit sold* terms: the press then also reads the supplier's buying
Item Prices for those items. Every press reads each line's tax (v16: the invoice's Item Wise Tax Detail rows; the
customers' release: each tax row's ``item_wise_tax_detail``), shown on the statement and never owed. The reads start at
the window ``consign.window_from`` gives (the last paid payout that held every owed line), and a cancelled sale is taken
back from the payouts paid in the last ``consign.SETTLE_DAYS`` days, so a busy supplier's press stays inside its time.
*Work out the payout* writes the payout's lines, its totals and a summary. Since 1.3.0 paying is the workflow's own *Pay*
step, taken by an accounts role (Draft → Paying); the step's webhook, sent once the step is saved, has the service check
the payout as *Pay this payout* does and move it to Paid, or back to Draft with *Why it was not paid* saying what to do.
*Pay this payout* (on a draft, or on a payout left *Paying*: a v15 site, which installs the step without its webhook)
writes nothing but the payout's step: it reads the same again and the payout lock's state, checks the payout's lines are exactly what is owed now
and on no other payout (``consign.check_to_pay``), and only then moves the payout to Paid, which only the app's own role
may do (the workflow's transition), and since 1.4.0 only right after its check: the mark first, then the step
(``Service.move``), so no person holding the role is offered the step. Every write carries the payout's ``modified`` as read, so a press never writes over
someone's edit. A press reads for at most ``BUDGET_S`` seconds; past it, it writes nothing and the site says the press
did not answer in time.

ONE RETAILER (an env file):
    PP_BASE, PP_KEY, PP_SECRET (the integration user), PP_WORK_SECRET, PP_PAY_SECRET and PP_OWE_SECRET (handed back at install as
    pp_csg:sub:work and pp_csg:sub:pay), PP_PAYING_SECRET (1.3.0: the webhook PP CSG Pay check's secret), PP_PORT (8161)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_csg), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
CSG_PREFIX (default PP CSG; IVENDNEXT CSG for the library's app) · PORT (default 8080)

    python3 service/app.py service/.env.local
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
import asked  # noqa: E402
import consign  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

ROUTES = {"/csg/work": "work", "/csg/pay": "pay", "/csg/owe": "owe"}   # the manifest's extension_subscriptions[].key
HOOK_PATH = "/csg/paying"            # 1.3.0: the Pay step's webhook (manifest ``webhooks``, event workflow_transition)
HOOK_HEADER, HOOK_SUFFIX = "X-iVendNext-Webhook-Signature", "-webhook-signature"
APP_USERS = ("@integration.example", "@integration.invalid")   # an installed app's own user: never a person
STALE = "TimestampMismatchError"     # the site's refusal of a write whose ``modified`` is not the row's own
NO_STEP = "WorkflowPermissionError"  # its refusal of a step the workflow does not have from the payout's state
RIGHTS_KINDS = ("PermissionError", NO_STEP)   # a 417 that is a rights problem;
                                     # any other 417 (a value the site refused) takes the site's own did-not-answer words
CHUNK_BYTES = 2400                   # a long "in" list is cut by its bytes in the address: a retailer's site refuses a
                                     # request line over 4,094 bytes, and every press would then fail
READERS = 4                          # a long list's reads at once, so a busy supplier's press stays inside its time
READ_S = 6                           # one read may take this long, within BUDGET_S; the site waits 10 seconds at most,
                                     # and a hosted function's cold start (about 2.5 s, APPF run 9) comes first
SHARES_A_PRESS = 50                  # consignors given their list share by one press (fill_shares)
BUDGET_S = 7.0                       # the whole press: past it, the press stops before it writes anything
LINE_READ = ["name", "parent", "item_code", "item_name", "qty", "stock_qty", "base_net_amount"]
OF_LINE = "pos_invoice_item"         # on a till return's line and on a hand-over's: the sale's or the order's line it is of
OF_ORDER = "so_detail"               # on a till return of an order, and on the invoice of its hand-over (the sale): the Sales Order's line
HEAD_READ = {"POS Invoice": ["name", "docstatus", "company", "posting_date", "is_return", "return_against",
                             "transaction_mode"],
             "Sales Invoice": ["name", "docstatus", "company", "posting_date", "is_return", "return_against",
                               "is_consolidated"]}
CONSIGNOR_READ = ["name", "share", "since"]
PRICE_READ = ["item_code", "uom", "packing_unit", "currency", "price_list_rate", "valid_from", "valid_upto"]
TAX_V16 = ("Item Wise Tax Detail", ["parent", "item_row", "amount"])           # amount in the company's currency
TAX_V15 = ("Sales Taxes and Charges", ["parent", "item_wise_tax_detail"])      # {item code: [rate, amount]} per tax
                                                                               # row, already in the company's currency
HOLD_READ = ["parent", "sale_row", "sale_line"]
PAID_READ = ["parent", "sale_type", "sale", "sale_row", "sale_line", "kind", "posting_date", "item_code", "item_name",
             "sale_amount", "share", "payout"]      # never a 1.2.0 field: a site still on 1.1 refuses a field it lacks
NOT_SET_UP = ("Consignment payouts is not set up yet: no key from this site has reached it. Ask your manager to check "
              "that the app's user has its key and, if the site could not reach the app, or a key was lost or changed, "
              "to press Connect again on the app.")
REFUSED = ("Consignment payouts may not read the sales and items or write the payout. Ask your manager to check the "
           "app's user, its role and its rights (the app's set-up names them).")
CONNECT_AGAIN = " Then press Connect again on the app."    # many retailers: a new key reaches the service only that way
CHANGED = "The payout was changed while this press read it. Open it again and press once more."
GONE = "This payout was not found. Open it again from the list."
NOT_DRAFT = "Only a draft payout can be worked out. This one is already paid or cancelled."
FINISHED = "This payout is already paid or cancelled: nothing was paid again."
NO_CONSIGNOR = "Choose the consignor and the company first, then save the payout."
CHANGED_SINCE_PAID = ("Paid payout {} no longer has the lines it was paid with. Nothing is worked out or paid until it is "
                      "put back as it was paid (its history shows the change).")
GONE_CONSIGNOR = "This consignor was not found. Open it again from the list."
NO_COMPANY = ("Your site has no default company, so the payout cannot be made here. Add a payout under Payouts below and "
              "choose its company.")
OTHER_DRAFT = ("Payout {} for this consignor is not paid yet. Pay it, work it out again, or drop it (Actions, Drop) "
               "first: a consignor has one open payout at a time.")
WAITS_FIRST = ("Payout {} for this consignor is at {} and not paid yet. Whoever has its next step takes it from Actions, or "
               "sends it back to Draft to be dropped, first: a consignor has one open payout at a time.")
WAITS = ("Payout {} for this consignor is at {} and not paid yet, so no second one is made. Whoever has its next step takes "
         "it from Actions on the payout. Once it is paid, or back at Draft, press Work out a payout again.")
SEND_BACK = "Only a draft payout can be worked out. This one is at {}: have it sent back to Draft first (Actions)."
IF_IT_CHANGES = " This payout is at {}: to change it, have it sent back to Draft first."
NEXT_STEP = ("Nothing was paid: in your workflow a payout at {} does not go straight to Paid. Take its next step from Actions; if "
             "Actions offers you none, it is another person's step.")
PAYING_NOW = ("Payout {} for this consignor is being paid. Open it: once it reads Paid, press Work out a payout again. If it "
              "stays Paying, an Accounts Manager presses Pay this payout on it.")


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
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout or self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise TenantError(f"{method} {path.split('/')[0]} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {path.split('/')[0]} -> {type(e).__name__}") from None   # the outcome is unknown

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

    def rows(self, doctype: str, fields: list, filters: list, parent: str | None = None,
             timeout: float | None = None) -> list:
        """A list read; a table's rows are read through their record type (``parent``), with its read check."""
        q = {"fields": fields, "filters": filters, "limit_page_length": 0}
        if parent:
            q["parent"] = parent
        got = [r for r in self._data("GET", doctype, query=q, kind=list, timeout=timeout) if isinstance(r, dict)]
        if gone := asked.left_out(got, fields):         # never "no share of its own": the consignor would be paid at another one
            raise TenantError(f"GET {doctype} -> no {gone[0]}: the app's role may not read it", 403)
        return got

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body)

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body)


def chunks(names, size: int = CHUNK_BYTES) -> list[list]:
    """``names`` cut into lists that each take at most ``size`` bytes in an address."""
    out, cur, n = [], [], 0
    for v in names:
        w = len(urllib.parse.quote(json.dumps(v))) + 4          # the comma and the space after it
        if cur and n + w > size:
            out.append(cur)
            cur, n = [], 0
        cur.append(v)
        n += w
    return out + [cur] if cur else out


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def _warning(body: str, refresh: bool = False) -> dict:
    return consign.message(body, "warning", refresh)


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("CSG_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but CSG_PREFIX is not (IVENDNEXT CSG for the App library's app)")
        consign.use_prefix(prefix or "PP CSG")
        self.tenants, self.clock = tenants, clock
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["PP_WORK_SECRET", "PP_PAY_SECRET"])
            self.secrets = {"work": one["PP_WORK_SECRET"], "pay": one["PP_PAY_SECRET"],
                            "owe": oneshop.value(conf, "PP_OWE_SECRET") or "",   # 1.2.1: unset, the button answers 401
                            "hook": oneshop.value(conf, "PP_PAYING_SECRET") or ""}   # 1.3.0: unset, the webhook 401s
            self.tenant = tenant
        self._lock = threading.Lock()    # one retailer: one press at a time

    def caller(self, headers, sub: str) -> tuple[str, list[str], object | None]:
        """(the site's name, the secrets its press may be signed with, its door: None until it handed over a user's key)."""
        if not self.app:                # an unset secret signs nothing (PP_OWE_SECRET before 1.2.1)
            return "-", [self.secrets[sub]] if self.secrets[sub] else [], self.tenant
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        name = consign.HOOK if sub == "hook" else f"{self.app}:sub:{sub}"    # a webhook's secret goes by its own name
        secrets = [s.decode() for s in shops.secrets_for(record, name)]
        users = sorted(k for k in (record or {}).get("secrets") or {}
                       if k.startswith("user:"))
        door = self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None
        return site or "", secrets, door

    def left(self, t0: float) -> float:
        """The time a read may still take; past the press's budget, nothing more is read and nothing is written."""
        rest = BUDGET_S - (self.clock() - t0)
        if rest <= 0:
            raise TenantError("the press ran out of time")
        return min(READ_S, rest)

    def _in(self, door, doctype, fields, field, names, t0, filters=(), parent=None, table=None) -> list:
        """``rows`` for a long list of names, cut so each address is short (``chunks``), ``READERS`` reads at once.
        ``table``: the field is on this table of the record's, not on the record."""
        def read(some):
            return door.rows(doctype, fields, list(filters) + [([table] if table else []) + [field, "in", some]], parent=parent,
                             timeout=self.left(t0))
        parts = chunks(sorted(set(names)))
        if len(parts) < 2:
            return read(parts[0]) if parts else []
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(READERS, len(parts))) as pool:
            return [r for got in pool.map(read, parts) for r in got]

    def payouts_of(self, door, consignor: str, t0: float) -> list[dict]:
        """The consignor's payouts, each ``workflow_state`` said as where it stands (``consign.stands``): one the retailer
        moved on after *Paid* counts as Paid, so what it settled is never owed again and what it must give back is. Every
        field is read (a site on an earlier version refuses a field it lacks by name)."""
        return [dict(r, workflow_state=consign.stands(r), moved_on=consign.stands(r) != (r.get("workflow_state") or consign.DRAFT))
                for r in door.rows(consign.PAYOUT, ["*"], [["consignor", "=", consignor]], timeout=self.left(t0))]

    def orders_paid(self, door, recent: list[dict], t0: float) -> set:
        """The till orders and deliveries among the sales these paid lines name: a version before 1.5.0 paid them beside
        the invoice. Read by the lines' items, so a consignor's months of payouts take a read or two, not one a sale."""
        # a take-back's line names the order too: once the payout that paid the order is cancelled, it alone does
        mine = [r for r in recent if r.get("sale_type") == "POS Invoice" and r.get("sale") and r.get("item_code")]
        if not mine:
            return set()
        first = min(str(r.get("posting_date") or "")[:10] for r in mine)
        got = self._in(door, "POS Invoice", ["name"], "item_code", {r["item_code"] for r in mine}, t0, table="POS Invoice Item",
                       filters=[["docstatus", "!=", 0], ["transaction_mode", "in", list(consign.NOT_SOLD)]]
                       + ([["posting_date", ">=", first]] if first else []))
        return {r.get("name") for r in got} & {r["sale"] for r in mine}

    def taxes(self, door, typ: str, lines: list[dict], heads: dict, t0: float) -> dict:
        """``{sale line: its tax in the company's currency}`` for these lines. v16 keeps it in the invoice's Item Wise Tax
        Detail rows (by line); the customers' release in each tax row's text (by item code: a code on two lines of one
        sale is shared by their net amounts). A tax that cannot be read is left blank: it is shown, never owed."""
        parents = {r.get("parent") for r in lines if r.get("parent")}
        if not parents:
            return {}
        out: dict[str, consign.Decimal] = {}
        try:
            for r in self._in(door, TAX_V16[0], TAX_V16[1], "parent", parents, t0, parent=typ):
                a = consign.money(r.get("amount"))
                if a is not None and r.get("item_row"):
                    out[r["item_row"]] = out.get(r["item_row"], consign.Decimal(0)) + a
            return out
        except TenantError as e:
            if e.code not in (403, 404, 417):       # no such record type here: the customers' release
                raise
        try:
            rows = self._in(door, TAX_V15[0], TAX_V15[1], "parent", parents, t0, parent=typ)
        except TenantError as e:
            if e.code not in (403, 404, 417):
                raise
            return {}                               # neither shape reads here: the tax column stays blank
        by_code: dict[tuple, consign.Decimal] = {}
        for r in rows:
            try:
                detail = json.loads(r.get("item_wise_tax_detail") or "{}")
            except ValueError:
                continue
            for code, v in (detail.items() if isinstance(detail, dict) else []):
                a = consign.money(v.get("tax_amount") if isinstance(v, dict) else (v[1] if isinstance(v, list) and len(v) > 1 else None))
                if a is not None:
                    k = (r.get("parent"), code)
                    by_code[k] = by_code.get(k, consign.Decimal(0)) + a      # stored in the company's currency
        for (sale, code), tax in by_code.items():
            mine = [r for r in lines if r.get("parent") == sale and r.get("item_code") == code and r.get("name")]
            net = sum((consign.money(r.get("base_net_amount")) or consign.Decimal(0) for r in mine), consign.Decimal(0))
            for r in mine:
                part = consign.money(r.get("base_net_amount")) or consign.Decimal(0)
                out[r["name"]] = tax * part / net if net else tax / len(mine)
        return out

    def owed(self, door, p: dict, t0: float) -> tuple[list[dict], str, dict]:
        """(every line the payout's consignor is owed now, the words when none can be worked out, the holds)."""
        try:                            # never the consignor's name or contact: only what the work-out needs
            found = door.rows(consign.CONSIGNOR, CONSIGNOR_READ + ["terms", "supplier"],
                              [["name", "=", p.get("consignor")]], timeout=self.left(t0))
        except TenantError as e:        # a site still on 1.1 has no terms or supplier: a share, as before
            if e.code != 417 or e.kind in RIGHTS_KINDS:
                raise
            found = door.rows(consign.CONSIGNOR, CONSIGNOR_READ, [["name", "=", p.get("consignor")]],
                              timeout=self.left(t0))
        if not found:
            return [], NO_CONSIGNOR, {}
        con = found[0]
        mine = self.payouts_of(door, p["consignor"], t0)
        others = sorted((r["name"], r["workflow_state"]) for r in mine if r.get("name") != p.get("name") and consign.is_open(r))
        if others:                      # one open payout a consignor, in whatever state it waits (1.6.0): a second would hide the
            # first one's lines from it, and paid first it would move the reads' window past them: they would never be owed
            name, st = others[0]
            return [], (OTHER_DRAFT.format(name) if st == consign.DRAFT else WAITS_FIRST.format(name, consign.step_name(st))), {}
        today = datetime.date.today()
        recent = today - datetime.timedelta(days=consign.SETTLE_DAYS)
        all_paid = {r["name"] for r in mine if r.get("workflow_state") == consign.PAID
                    and r.get("company") == p.get("company")}
        paid = [r["name"] for r in mine if r["name"] in all_paid
                and (consign.date_of(r.get("paid_on")) or today) >= recent]
        # 1.5.0: what is looked through for till orders paid too early or twice is counted back from the LAST paid payout,
        # never from today: a draft that stays below zero for months still takes back what it must
        last = max((consign.date_of(r.get("paid_on")) or today for r in mine if r["name"] in all_paid), default=today)
        since_last = min(today, last) - datetime.timedelta(days=consign.SETTLE_DAYS)
        read_back = [r["name"] for r in mine if r["name"] in all_paid
                     and (consign.date_of(r.get("paid_on")) or today) >= since_last]
        ours = [r for r in mine if r.get("company") == p.get("company")]
        start = consign.window_from(ours, [])
        undone = [r["name"] for r in ours if start and r["workflow_state"] == consign.CANCELLED
                  and str(r.get("modified") or "")[:10] >= start.isoformat()]
        if undone:
            start = consign.window_from(ours, self._in(door, consign.LINE, ["parent", "posting_date"], "parent", undone, t0,
                                                       parent=consign.PAYOUT))
        if start:                       # 1.6.0: and never after this payout's own lines: one that waited while a second was
            # paid, or that the retailer took back from Paid, still holds what no other payout does
            start = min([start] + [d for d in (consign.date_of(r.get("posting_date")) for r in p.get("lines") or []) if d])
        # nothing before Consigned since is ever owed: every read is bounded by it, so a first payout fits the press too
        since = consign.date_of(con.get("since"))
        floor = max(d for d in (start, since) if d) if (start or since) else None
        got_items = door.rows("Item", ["name", "item_name", "stock_uom", "modified", consign.FIELD + "share"],
                              [[consign.FIELD + "consignor", "=", p["consignor"]]], timeout=self.left(t0))
        items = {r["name"]: {"item_name": r.get("item_name"), "share": r.get(consign.FIELD + "share"),
                             "stock_uom": r.get("stock_uom")} for r in got_items if r.get("name")}
        # an item named to the consignor (or edited) since the window began: all its sales are read, as before 1.2.0
        late = {r["name"] for r in got_items if r.get("name") and start
                and str(r.get("modified") or "")[:10] >= start.isoformat()}
        cost, supplier = consign.is_cost(con.get("terms")), con.get("supplier") or ""
        prices: dict[str, list] = {}
        if cost and supplier and items:
            for r in self._in(door, "Item Price", PRICE_READ, "item_code", items, t0,
                              filters=[["buying", "=", 1], ["supplier", "=", supplier], ["batch_no", "is", "not set"]]):
                prices.setdefault(r.get("item_code"), []).append(r)
        recent_lines = self._in(door, consign.LINE, PAID_READ, "parent", read_back, t0, parent=consign.PAYOUT) if read_back else []
        changed = consign.changed_since_paid([r for r in mine if r["name"] in paid], recent_lines)
        if changed:                     # a paid payout's lines changed since Pay counted them: never pay over it
            return [], CHANGED_SINCE_PAID.format(changed[0]), {}
        # a sale cancelled since the window began (a complete paid payout carried every take-back owed before it) that a
        # paid payout of this consignor holds is settled by EVERY paid line of the consignor on it, found by the payout
        # line's own indexed ``sale``; with no window yet, every cancelled sale is looked at, as before 1.2.0
        # 1.6.0: a payout moved on after Paid was not counted as paid before, so what was cancelled on it may still be owed
        # back: its own sales are looked at from the first day the paid ones are read back to
        cancelled = {}
        moved = {r["name"] for r in mine if r["name"] in read_back and r["moved_on"]}
        early = min(floor, since_last) if floor and moved else floor
        for typ in consign.SALE_TYPES:
            on_moved = {r.get("sale") for r in recent_lines if r.get("parent") in moved and r.get("sale_type") == typ}
            cancelled[typ] = {r["name"] for r in door.rows(
                typ, ["name"] + (["modified"] if early != floor else []), [["docstatus", "=", 2]] + ([["modified", ">=", early.isoformat()]] if early else []),
                timeout=self.left(t0)) if r.get("name") and (early == floor or r["name"] in on_moved
                                                               or str(r.get("modified") or "")[:10] >= floor.isoformat())}
        # 1.5.0: and a till order or its delivery that an earlier version paid: never a sale, so its balance is settled too
        orders = self.orders_paid(door, recent_lines, t0)
        names = sorted(set().union(orders, *cancelled.values()))
        settled = [r for r in self._in(door, consign.LINE, PAID_READ, "sale", names, t0, parent=consign.PAYOUT)
                   if r.get("parent") in all_paid and (r.get("sale") in cancelled.get(r.get("sale_type"), ())
                                                       or (r.get("sale_type") == "POS Invoice" and r.get("sale") in orders))] \
            if names and all_paid else []
        lines, heads, taxes = [], {}, {}
        # a line is read once it is submitted or changed after the window began: ``modified``, which a submit rewrites
        window = [["modified", ">=", floor.isoformat()]] if floor else []
        from_since = [["modified", ">=", since.isoformat()]] if since else []
        for typ in consign.SALE_TYPES:
            got = []
            if items:
                rest = sorted(set(items) - late)
                asked = LINE_READ + ([OF_ORDER] if typ == "POS Invoice" else []) + ([OF_LINE] if typ == "POS Invoice" and cost else [])
                got = self._in(door, typ + " Item", asked, "item_code", rest, t0,
                               filters=[["docstatus", "!=", 0]] + window, parent=typ) if rest else []
                got += self._in(door, typ + " Item", asked, "item_code", sorted(late), t0,
                                filters=[["docstatus", "!=", 0]] + from_since, parent=typ) if late else []
            lines += [dict(r, sale_type=typ) for r in got]
            parents = {r.get("parent") for r in got if r.get("parent")}
            parents |= {r.get("sale") for r in settled if r.get("sale_type") == typ and r.get("sale")}
            for h in self._in(door, typ, HEAD_READ[typ], "name", parents, t0, filters=[["docstatus", "!=", 0]]) \
                    if parents else []:
                heads[(typ, h.get("name"))] = h
            origins = {h.get("return_against") for (t, _), h in heads.items()
                       if t == typ and h.get("is_return") and h.get("return_against")}
            if not origins:
                continue
            # what each return's sale was PAID at (a cost since 1.6.1, a share since 1.6.3): never taken back higher or lower
            against = {r["name"]: (heads.get((typ, r.get("parent"))) or {}).get("return_against") for r in lines if r["sale_type"] == typ}
            back = [r for r in lines if against.get(r["name"]) and r["sale_type"] == typ]
            handed = {r[OF_ORDER] for r in back if r.get(OF_ORDER)}         # an order's return names the order: the sale paid is its
            sold_on: dict[tuple, list] = {}                                 # hand-over's own invoice, one a visit
            for x in self._in(door, "Sales Invoice Item", ["parent", "item_code", OF_ORDER], OF_ORDER, handed, t0,
                              filters=[["docstatus", "=", 1]], parent="Sales Invoice") if handed else []:
                sold_on.setdefault((x.get(OF_ORDER), x.get("item_code")), []).append(x.get("parent"))
            paid_at = {(r.get("sale"), r.get("item_code")): r for r in self._in(
                door, consign.LINE, ["parent", "sale", "item_code", "share"] + (["unit_cost"] if "terms" in con else []), "sale",
                origins.union(*sold_on.values()), t0, filters=[["kind", "=", consign.SALE]], parent=consign.PAYOUT)
                if r.get("parent") in all_paid} if all_paid else {}
            for r in back:
                code = r.get("item_code")
                was = next((paid_at[s, code] for s in [against[r["name"]], *sorted(sold_on.get((r.get(OF_ORDER), code), []))]
                            if (s, code) in paid_at), {})
                r["paid_cost"], r["paid_share"] = was.get("unit_cost"), was.get("share")
            if cost:                    # a return of a sale not paid yet is priced on its sale's day
                sold = {o.get("name"): o for o in self._in(
                    door, typ, ["name", "posting_date"] + (["transaction_mode"] if typ == "POS Invoice" else []), "name",
                    origins, t0)}
                for (t, _), h in heads.items():
                    if t == typ and h.get("return_against") in sold:
                        h["origin_date"] = sold[h["return_against"]].get("posting_date")
                # the till's return of an order names the order: its units were sold the day they were handed over
                back = [r for r in back if (sold.get(against[r["name"]]) or {}).get("transaction_mode") == consign.ORDER]
                days = self._in(door, typ, ["posting_date as day", f"`tab{typ} Item`.{OF_LINE} as line"], "item_code",
                                {r["item_code"] for r in back}, t0, table=typ + " Item",
                                filters=[["docstatus", "=", 1], ["transaction_mode", "=", consign.DELIVERY],      # since the first order
                                         ["posting_date", ">=", min(str(o.get("posting_date") or "")[:10] for o in sold.values())]]) \
                    if back else []
                for r in back:
                    r["origin_date"] = consign.handed_over(r, days, heads[(typ, r["parent"])].get("posting_date"))
        keys = [str(r["name"]) for r in lines if r.get("name")]
        held = self._in(door, consign.LINE, HOLD_READ, "sale_row", keys, t0, parent=consign.PAYOUT) if keys else []
        states = {r.get("name"): r.get("workflow_state") or consign.DRAFT
                  for r in (self._in(door, consign.PAYOUT, ["name", "workflow_state"], "name",
                                     {r.get("parent") for r in held if r.get("parent")}, t0) if held else [])}
        holds = consign.holds_of(held, states, p.get("name"))
        if supplier:                    # the tax column is a supplier's statement's: only sales with a line still owed
            for typ in consign.SALE_TYPES:
                open_sales = {r.get("parent") for r in lines if r["sale_type"] == typ and str(r.get("name")) not in holds}
                taxes.update(self.taxes(door, typ, [r for r in lines if r["sale_type"] == typ
                                                    and r.get("parent") in open_sales], heads, t0))
        up_to = consign.date_of(p.get("up_to")) or datetime.date.today()
        rows, why = consign.work_out(con.get("share"), items, lines, heads, holds, settled, p.get("company"), up_to,
                                     consign.date_of(con.get("since")), terms=con.get("terms") or "", prices=prices,
                                     currency=p.get("currency") or "", taxes=taxes, supplier=supplier)
        p["_terms"], p["_supplier"] = con.get("terms") or "", supplier
        return rows, why, holds

    def work(self, door, p: dict, user: str, t0: float) -> dict:
        rows, why, _ = self.owed(door, p, t0)
        if why:
            if p.get("checked_move"):           # a mark left behind by a failed write: cleared, so no person is offered Paid
                self.unmark(door, p, p.get("modified"))
            return _warning(why)
        n = consign.MOST_LINES
        while n < len(rows) and consign.totals(rows[:n])[1] < 0:   # a kept part below 0 would stick: take the next
            n += 1
        kept, left = rows[:n], max(0, len(rows) - n)
        sales, part = consign.totals(kept)
        cost = consign.is_cost(p.get("_terms"))
        words = consign.summary_of(kept, left, p.get("currency") or "", cost, p.get("_supplier") or "")
        tax = sum((r["tax_amount"] for r in kept if r.get("tax_amount") is not None), consign.Decimal(0))
        self.left(t0)                   # out of time after the reads: nothing is written
        dated = p.get("_asked") or consign.dated_by_the_button(p)
        door.update(consign.PAYOUT, p["name"], {"lines": consign.as_written(kept), "sales_total": float(sales),
                                                "payout_total": float(part), "worked_out_by": user,
                                                "summary": words + (consign.asked_on(consign.date_of(p["up_to"])) if dated else ""),
                                                **({"up_to": p["up_to"]} if p.get("_asked") else {}),
                                                "supplier": p.get("_supplier") or None, "terms": p.get("_terms") or None,
                                                "tax_total": float(tax), "modified": p.get("modified"),
                                                **({"pay_refused": None} if "pay_refused" in p else {}),
                                                # 1.6.0: a draft copied from a paid payout carries who paid that one
                                                **({"paid_by": None, "lines_paid": 0, "settled_to": None}
                                                   if p.get("checked_move") or p.get("paid_by") or p.get("lines_paid") else {}),
                                                **({"checked_move": None} if p.get("checked_move") else {})})
        self.fill_shares(door, t0)
        return consign.message(words, "success" if kept else "info", refresh=True)

    def pay(self, door, p: dict, user: str, t0: float) -> dict:
        rows, why, holds = self.owed(door, p, t0)
        if not why:
            lock = door.rows("Retail Save Rule", ["name", "enabled", "mode"], [["rule_name", "=", consign.LOCK_RULE]],
                             timeout=self.left(t0))
            why = consign.check_to_pay(p, rows, holds, lock[0] if lock else None)
        if why:
            if p.get("workflow_state") == consign.PAYING:   # the Pay step was taken: back to Draft, saying what to do
                self.left(t0)
                # only a 1.3 payout is ever Paying, so its Why it was not paid is there (a read leaves an empty field out)
                self.move(door, p, consign.NOT_PAID, {"workflow_state": consign.DRAFT, "pay_refused": why})
                return _warning(why, refresh=True)
            if p.get("checked_move"):           # a mark left behind by a failed write: cleared, so no person is offered Paid
                self.unmark(door, p, p.get("modified"))
            st = consign.stands(p)
            return _warning(why if st == consign.DRAFT else why + IF_IT_CHANGES.format(consign.step_name(st)))
        self.left(t0)
        held = {consign._key(r) for r in p.get("lines") or [] if isinstance(r, dict)}
        complete = all(r["sale_line"] in held for r in rows)     # nothing owed is left off: the next reads start later
        up_to = consign.date_of(p.get("up_to")) or datetime.date.today()
        self.move(door, p, consign.PAID_MOVE, {"workflow_state": consign.PAID, "paid_by": user,
                                               **({"pay_refused": None} if p.get("pay_refused") else {}),
                                               "lines_paid": len(p.get("lines") or []),
                                               "settled_to": min(up_to, datetime.date.today()
                                                                 - datetime.timedelta(days=1)).isoformat()
                                               if complete else None})
        try:                            # the consignor's owed figures were this payout's: now paid (CSGOWEDDOOR)
            door.update(consign.CONSIGNOR, p["consignor"], {"owed": 0, "owed_sales": 0, "owed_payout": "",
                                                           "owed_on": datetime.date.today().isoformat()})
        except TenantError:             # a site still on 1.2.0 has no such fields: the payout is paid all the same
            pass
        return consign.paid_answer(p.get("payout_total") or 0, p.get("currency") or "")

    def move(self, door, p: dict, move: str, body: dict) -> dict:
        """1.4.0: the app's own steps (to Paid, and Not paid back to Draft) are offered to no person. Each step's
        condition asks that ``checked_move`` names it and that the payout was last saved by an installed app's own user,
        and the site reads it on the payout as it was before the save. So a checked move is two writes: the mark, then
        the step, each carrying the payout's ``modified`` as read, so a press never writes over someone's edit. A person
        who saves the payout is its last saver from then on, so no person ever meets the condition. On a site still on
        1.2.0 the payout has no such field and its steps no condition: the mark writes only who pays and the counts, and
        the step moves it.
        A mark left behind (a write whose answer was lost) would let a person holding the app's role take the step, so
        whenever a write fails the mark is cleared (best effort), and the next press or work-out clears one it finds. The
        Paid mark carries who pays, so a second delivery that finds the mark still pays as that person."""
        # the Paid mark carries the paid figures, so even a mark left behind books who paid and what (a person who then
        # took the step would still record the payout as the check left it)
        mark = {"checked_move": move, **{k: body[k] for k in ("paid_by", "lines_paid", "settled_to") if body.get(k)}}
        try:
            marked = door.update(consign.PAYOUT, p["name"], {**mark, "modified": p.get("modified")})
        except TenantError as e:
            if e.kind != STALE:         # the mark may have landed with its answer lost
                self.unmark(door, p, None)
            raise
        try:
            return door.update(consign.PAYOUT, p["name"], {**body, "checked_move": None, "modified": marked.get("modified")})
        except TenantError as e:
            if e.kind != STALE:         # a save meanwhile is someone's: they are the last saver, the mark reads nowhere
                self.unmark(door, p, marked.get("modified"))
            raise

    def unmark(self, door, p: dict, modified: str | None) -> None:
        """Clear a mark (and the payer it carries) on a payout that is not Paid; best effort. Without ``modified`` it
        writes only those two fields, so no one's edit is written over; a Paid payout's lock refuses it."""
        try:
            door.update(consign.PAYOUT, p["name"], {"checked_move": None, "paid_by": None, "lines_paid": 0, "settled_to": None,
                                                    **({"modified": modified} if modified else {})})
        except TenantError:
            pass

    def fill_shares(self, door, t0: float) -> int:
        """Consignors saved before 1.2.1 have no *Share (%)* in the list (a rule copies it on save): any press fills up to
        ``SHARES_A_PRESS`` of them while it has time. Best effort: a site on 1.2.0 (no such field) or a refused read is left."""
        try:
            if BUDGET_S - (self.clock() - t0) < 1.5:
                return 0
            blank = door.rows(consign.CONSIGNOR, ["name", "share"], [["share_shown", "is", "not set"]],
                              timeout=self.left(t0))[:SHARES_A_PRESS]
            for r in blank:
                if BUDGET_S - (self.clock() - t0) < 1.0:
                    break
                door.update(consign.CONSIGNOR, r["name"], {"share_shown": r.get("share") or 0})
            return len(blank)
        except TenantError:
            return 0

    def owe(self, door, consignor: str, user: str) -> dict:
        """*Work out a payout* on a consignor (CSGOWEDDOOR): the consignor's draft payout (a new one when it has none, for
        the company of its last payout, else the site's default company), worked out exactly as *Work out the payout*
        does, then *Sold since the last payout*, *Owed* and the payout written on the consignor, and the figures said.
        Nothing is paid or booked: the payout stays a draft for whoever pays it."""
        t0 = self.clock()
        if not door.rows(consign.CONSIGNOR, ["name"], [["name", "=", consignor]], timeout=self.left(t0)):
            return _warning(GONE_CONSIGNOR)
        mine = self.payouts_of(door, consignor, t0)
        drafts = sorted(r["name"] for r in mine if r["workflow_state"] == consign.DRAFT)
        waiting = sorted((r["name"], r["workflow_state"]) for r in mine if r["workflow_state"] != consign.DRAFT and consign.is_open(r))
        if waiting:                     # being paid now (1.3.0), or in a step the retailer added: no second payout is made,
            name, st = waiting[0]       # and nothing is written on it
            return _warning(PAYING_NOW.format(name) if st == consign.PAYING else WAITS.format(name, consign.step_name(st)))
        if drafts:
            name = drafts[0]
        else:
            body = {"consignor": consignor, "up_to": datetime.date.today().isoformat()}
            last = max((r for r in mine if r.get("company")), key=lambda r: str(r.get("creation") or ""), default=None)
            if last:
                body["company"] = last["company"]
            self.left(t0)
            try:
                name = door.insert(consign.PAYOUT, body)["name"]
            except TenantError as e:
                if e.code == 417 and e.kind == "MandatoryError":
                    return _warning(NO_COMPANY)
                raise
        p = door.doc(consign.PAYOUT, name, timeout=self.left(t0))
        if not p.get("company"):
            return _warning(NO_COMPANY)
        # 1.6.3: a draft this button made and dated itself counts up to today again; a day a person gave it is theirs, and one
        # with Paid with filled is what the consignor was handed: a sale since waits for the next payout
        today = datetime.date.today()
        if not drafts or (consign.dated_by_the_button(p) and not p.get("paid_with")):
            p.update(up_to=max(str(p["up_to"])[:10], today.isoformat()), _asked=True)
        try:
            said = self.work(door, p, user, t0)
        except TenantError as e:
            if e.kind == STALE:
                return _warning(CHANGED)
            raise
        if said["message"]["level"] == "warning":
            return said
        p = door.doc(consign.PAYOUT, name, timeout=self.left(t0))
        cur, up_to = p.get("currency") or "", str(p.get("up_to") or datetime.date.today().isoformat())[:10]
        door.update(consign.CONSIGNOR, consignor, {"owed_sales": p.get("sales_total") or 0, "owed": p.get("payout_total") or 0,
                                                  "owed_on": up_to, "owed_payout": name})
        day = consign.date_of(up_to)
        upto = consign.day_words(day) if day else up_to
        if day and day < today:         # the counter reads the day first: a sale after it is not in the figure
            upto += ", the day this draft is dated"
        if not float(p.get("payout_total") or 0) and not p.get("lines"):
            words = f"Nothing owed: nothing of theirs sold since the last payout, up to {upto}. Draft payout {name} is a draft."
        elif float(p.get("payout_total") or 0) < 0:
            words = (f"Nothing to pay yet: what is taken back and returned is {consign.owed_words(-p['payout_total'], cur)} more than "
                     f"their part of what sold, up to {upto}. Draft payout {name} keeps it: work it out again when more has sold.")
        else:   # a draft the back office dated earlier keeps its date: the words say which
            words = (f"Owed {consign.owed_words(p.get('payout_total'), cur)} on "
                     f"{consign.owed_words(p.get('sales_total'), cur)} sold since the last payout, up to {upto}. "
                     f"Payout {name} is a draft: whoever pays consignors finds it under Payouts on this form.")
        self.fill_shares(door, t0)
        # the figures, and the consignor refreshed with them: never open_record, which the site refuses for a presser who
        # may not read payouts (the walk of 14 Dec: a shop's Role Permissions Manager copy had replaced the app's rights)
        return consign.message(words, "success", refresh=True)

    def run(self, door, sub: str, name: str, user: str) -> dict:
        t0 = self.clock()
        try:
            p = door.doc(consign.PAYOUT, name, timeout=self.left(t0))
        except TenantError as e:
            if e.code == 404:
                return _warning(GONE)
            raise
        state = consign.stands(p)
        if not consign.is_open(p):
            return _warning(NOT_DRAFT if sub == "work" else FINISHED, refresh=True)
        if sub == "work" and state != consign.DRAFT:    # what a person has checked, or is being paid, is not worked out anew
            return _warning(SEND_BACK.format(consign.step_name(state)), refresh=True)
        if not p.get("consignor") or not p.get("company"):
            return _warning(NO_CONSIGNOR)
        try:
            return (self.work if sub == "work" else self.pay)(door, p, user, t0)
        except TenantError as e:
            if e.kind == STALE:                 # someone saved the payout, or another press wrote it, meanwhile
                return _warning(CHANGED)
            if sub == "pay" and e.kind == NO_STEP:      # 1.6.0: the retailer's own step comes before Paid: never gone round
                return _warning(NEXT_STEP.format(consign.step_name(state)), refresh=True)
            raise

    def press(self, sub: str, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site, secrets, door = self.caller(headers, sub)
        except Exception:               # noqa: BLE001 — the retailers store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(consign.verify(ts, sig, raw, s) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the point itself does not run
            return testcall.answer(sub)
        try:
            body = json.loads(raw)
            name, user = (consign.consignor_of if sub == "owe" else consign.payout_of)(body)
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if door is None:
            return 200, _warning(NOT_SET_UP)
        try:
            go = (lambda: self.owe(door, name, user)) if sub == "owe" else (lambda: self.run(door, sub, name, user))
            if not self.app:
                with self._lock:        # one retailer: one press at a time
                    return 200, go()
            return 200, go()
        except TenantError as e:
            if e.code in (401, 403) or (e.code == 417 and e.kind in RIGHTS_KINDS):   # the site refused the app's user
                return 200, _warning(REFUSED + (CONNECT_AGAIN if self.app and e.code == 401 else ""))
            # the site tells the user "did not answer in time. Check the record before you try again": nothing was
            # written unless the one update landed, and the payout then shows it
            return 502, {"error": str(e)}

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
        """One call: (status, answer). The web server below and the function entry both call this."""
        if method == "GET":
            return (200, {"ok": 1}) if path == "/health" else (404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return shops.handle(self.store, self.app, path, headers, raw)
        if path in ROUTES:
            return self.press(ROUTES[path], headers, raw)
        if path == HOOK_PATH:
            return self.hook(headers, raw)
        return 404, {"error": "not found"}

    def hook(self, headers, raw: bytes) -> tuple[int, dict]:
        """The Pay step's webhook: the payout named, if it is still *Paying*, checked and moved on as *Pay this payout*
        would, paid by whoever took the step. Safe twice: a payout already moved (by this call's twin, or by Pay this
        payout) is left as it is, and a move that loses to another write is refused by the payout's own ``modified``."""
        try:
            site, secrets, door = self.caller(headers, "hook")
        except Exception:               # noqa: BLE001 — the retailers store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        # ours, else an older release's (the same value under a header ending -Webhook-Signature: S1's receiver)
        sig = headers.get(HOOK_HEADER) or next((v for k, v in headers.items() if k.lower().endswith(HOOK_SUFFIX)), None)
        if not secrets or all(consign.verify_hook(raw, sig, s) for s in secrets):   # over the raw body, before parsing
            return 401, {"error": "the signature does not match"}
        if testcall.is_test(headers):
            return testcall.answer("hook")
        try:
            body = json.loads(raw)
        except ValueError:
            return 400, {"error": "the body is not JSON"}
        name = body.get("name") if isinstance(body, dict) else None
        if not isinstance(name, str) or not name or body.get("doctype") != consign.PAYOUT:
            return 400, {"error": "not a payout"}
        if door is None:
            return 503, {"error": "not set up"}

        def go():
            t0 = self.clock()
            try:
                p = door.doc(consign.PAYOUT, name, timeout=self.left(t0))
            except TenantError as e:
                if e.code == 404:
                    return {"done": "gone"}
                raise
            if p.get("workflow_state") != consign.PAYING:
                return {"done": "nothing to do"}          # already moved on: a second delivery, or Pay this payout
            try:
                who = p.get("modified_by") or ""        # who took the step; a second delivery after the mark: its payer
                if who.lower().endswith(APP_USERS):
                    who = p.get("paid_by") or ""
                return self.pay(door, p, who, t0)
            except TenantError as e:
                if e.kind == STALE:                       # another call moved it meanwhile: that one's move stands
                    return {"done": "moved meanwhile"}
                raise
        try:
            if not self.app:
                with self._lock:
                    return 200, go()
            return 200, go()
        except TenantError as e:
            return 502, {"error": str(e)}


def _log(log, rid: str, path: str, code: int, t0: float):
    """One line per call: never the body, the context, a secret or a signature."""
    log.write(json.dumps({"request": rid, "route": path[:40], "status": code, "ms": int((time.monotonic() - t0) * 1000)}) + "\n")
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
lambda_handler = function.entry(lambda: Service(dict(os.environ)), handle)


def env(path: str) -> dict:
    out = {}
    for line in open(path):
        if "=" in line and not line.startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            out[k] = v
    return out


def main():
    conf = dict(os.environ, **(env(sys.argv[1]) if len(sys.argv) > 1 else {}))
    if oneshop.many(conf):
        svc = Service(conf)
    elif all(oneshop.value(conf, k) for k in ("PP_BASE", "PP_KEY", "PP_SECRET", "PP_WORK_SECRET", "PP_PAY_SECRET")):
        svc = Service(conf, Tenant(conf["PP_BASE"], conf["PP_KEY"], conf["PP_SECRET"]))
    else:
        raise SystemExit("set PP_BASE, PP_KEY, PP_SECRET, PP_WORK_SECRET and PP_PAY_SECRET (one retailer), or "
                         "IVN_LIBRARY_APP with a store (many retailers): the app does not start without a way to check a press")
    srv = ThreadingHTTPServer(("0.0.0.0", int(conf.get("PP_PORT") or conf.get("PORT") or 8161)), make_handler(svc))
    if not svc.app and not svc.secrets.get("hook"):
        print("PP_PAYING_SECRET is not set: every Pay step's webhook is refused and its payout stays Paying until Pay this "
              "payout is pressed. Set it to the secret of the webhook PP CSG Pay check (shown once at the install or "
              "update).", file=sys.stderr)
    print(f"s61 consignment payouts on :{srv.server_port} ({'many retailers, ' + svc.app if svc.app else 'one retailer'}, "
          f"prefix {consign.PREFIX})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
