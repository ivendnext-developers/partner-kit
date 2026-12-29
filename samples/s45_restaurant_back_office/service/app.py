"""S45 — *Recipes and food cost*: the partner's service behind the shop's Desk buttons (standard library only).

    POST /press/issue      *Issue ingredients* on a company's settings record (``desk_action/1``)
    POST /press/foodcost   *Work out food cost* on a food cost record
    POST /press/allergens  *Check allergens* on the Item list or an item's form
    POST /press/menucheck  *Check allergens* on a check record made from the checks' own list
    GET  /health           200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many shops: the app template's handshake (shops.py)

On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"; ``lambda_handler`` below): it only
answers presses.

**Issue ingredients.** With the app's own integration user's key (that user's rights, never the pressing user's), for
the company whose settings were pressed: it first finishes any issue an earlier press left *Pending*, *Short* or
*Refused* (the stock entry it already made is found by its link, so nothing is booked twice); then it reads the
company's booked till sales from the settings' start date (at most ``days_back`` days back) that no issue of the app
names yet, never an order (its ingredients leave when the food is handed over, and the hand-over is a till sale of its
own: ``backoffice.handed_over``), and the delivery notes of the till's orders that no till made (``_without_till``), their lines, the dishes' engine recipes (BOMs, and the recipes inside them), and puts the sales into one
issue per store and day. Each issue is written FIRST, naming its sales (so a sale is never issued twice) and holding
the parts its dishes used; then the shop's own Material Issue of those parts is made and submitted in one call. When
the shop refuses it for want of stock, the service reads the store's stock and names every short part on the issue.
With the time left, an issue written before 1.2.3 (its covers, turns and tips 0, its checks holding them) is given its
day's figures from its own checks, newest day first, a few a press, so *Covers, turns and tips* reads the old days too.
One press at a time per company: the press stamps the settings record with the shop's own ``modified`` check, and a
second press while one runs is told so. A press starts no new set of store-days (those sharing a sale) after ``BUDGET_S`` and says what is left.

**Work out food cost** fills a food cost record from the shop's own stock ledger, counts and the app's issues.
**Check allergens** reads the ticked items' (or the whole menu's) recipes and allergens and writes what it found to a check record.

ONE SHOP (an env file):
    PP_BASE, PP_KEY, PP_SECRET (the integration user), PP_SECRET_ISSUE, PP_SECRET_FOODCOST, PP_SECRET_ALLERGENS, PP_SECRET_MENUCHECK (handed
    back at install as pp_rbo:sub:issue …), PP_PORT (8145)
MANY SHOPS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_rbo), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
RBO_PREFIX (default PP RBO; IVENDNEXT RBO for the library's app) · PORT (default 8080)

    python3 service/app.py service/.env.local
"""

from __future__ import annotations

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
sys.path[:0] = [SAMPLE, HERE]
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import asked  # noqa: E402
import backoffice as bo  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402
import without_till  # noqa: E402

SUBS = {"/press/issue": "issue", "/press/foodcost": "foodcost", "/press/allergens": "allergens", "/press/menucheck": "menucheck"}
STALE = "TimestampMismatchError"     # the shop's refusal of a write whose ``modified`` is not the row's own
SHORT = "NegativeStockError"         # the shop's refusal of an issue it has not the stock for
TOO_EARLY = ("BackDatedStockTransaction",   # its refusals of an entry dated before a part's last one: kept to a role; a count of its
             "SerialNoExistsInFutureTransactionError", "BackdatedEntryBeforeAdjustmentError")   # lot or serial number; an adjustment of its value
PLACE = "Retail Floor Place"    # a table on the till's floor: its label
CHECK = "Retail Open Check"    # the till's check of a table or a tab: its place, covers, server and opening time
BUDGET_S = 5.5          # no new set of store-days is started after this: the shop waits 10 seconds at most, and a hosted
                        # function's cold start (about 2.5 s, APPF run 9) comes before this clock starts
LOCK_S = 180            # a press stamp older than this has lapsed: a press clears its own at once, and one whose
                        # answer was lost keeps it this long, while the shop may still be writing (the function stops at
                        # 10 s, the shop's own request well within this)
MOST_SALES = 400        # sales taken up by one press, oldest first; the rest wait for the next press
MOST_BYTES = 4000       # a read's whole request line: a site refuses one over 4,094 bytes, so a long list of names is read in parts
TILL, TILL_LINE = "POS Invoice", "POS Invoice Item"
NOT_A_SALE = ("Order", "Quotation")     # a till sale's header mode: nothing of it is handed over yet
PREVIOUS = "custom_pos_recall_reference"    # on a changed order: the order it replaces (both stay submitted)
MOST_DAYS = 92          # the longest food cost period one press works out
RETRIES = 5             # issues left Short or Refused tried again per press, after the new sales
MOST_DISHES = 300       # dishes one allergen check made from its own list reads: a longer menu is checked a group at a time
MOST_FILLS = 60         # issues written before 1.2.3 given their day's covers, turns and tips per press, newest day first
APP_NAME = "Recipes and food cost"
NOT_SET_UP = (f"{APP_NAME} is not set up yet: no key from this shop has reached it. Ask your manager to check that the "
              "app's user has its key and, if the site could not reach the app, or a key was lost or changed, to press Connect again on the app.")
REFUSED = (f"{APP_NAME} may not read or write what it needs. Ask your manager to check the app's user, its role and its "
           "API key.")
CONNECT_AGAIN = " Then press Connect again on the app."    # many shops: a new key reaches the service only that way
BUSY = ("Another press is issuing for this company now, or one did not answer in time. Press Issue ingredients again "
        "in a few minutes.")
NO_STORE = ("Not issued: the sales name no store and the settings no kitchen store. Choose the kitchen store, then press "
            "again.")
NO_START = ("Choose Issue sales booked from on this record first: sales booked before that moment are never issued "
            "(set it to when you start, so stock already taken off by hand is not taken off again).")


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = "", said: str = ""):
        super().__init__(msg)
        self.code = code            # the shop's HTTP status, when it answered one
        self.kind = kind            # the shop's error type (exc_type)
        self.said = said            # the shop's own words, kept on the app's issue record for the shop to read


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


def _error_of(e: urllib.error.HTTPError) -> tuple[str, str]:
    """The shop's error type and its own words from its error body (``exc_type``, the last server message)."""
    try:
        body = json.loads(e.read(64 * 1024) or b"{}")
    except (OSError, ValueError, http.client.HTTPException, AttributeError):
        return "", ""
    kind = body.get("exc_type")
    said = ""
    try:
        msgs = json.loads(body.get("_server_messages") or "[]")
        said = json.loads(msgs[-1]).get("message", "") if msgs else ""
    except (ValueError, TypeError, AttributeError, IndexError):
        said = ""
    said = said if isinstance(said, str) else ""
    for tag in ("<b>", "</b>", "<strong>", "</strong>", "<br>"):
        said = said.replace(tag, " " if tag == "<br>" else "")
    return (kind if isinstance(kind, str) and kind.isidentifier() else ""), " ".join(said.split())[:300]


class Tenant:
    """The service's only door into iVendNext: the record API, as the integration user (token key:secret)."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = 3):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _url(self, path: str, query: dict | None = None) -> str:
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        return url

    def _call(self, method: str, path: str, body: dict | None = None, query: dict | None = None) -> dict:
        url = self._url(path, query)
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind, said = _error_of(e)
            e.close()
            raise TenantError(f"{method} {path.split('/')[0]} -> HTTP {e.code}", e.code, kind, said) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {path.split('/')[0]} -> {type(e).__name__}") from None   # the outcome is unknown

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

    def rows(self, doctype: str, fields: list, filters: list, parent: str | None = None, or_filters: list = ()) -> list:
        """A list read; a table's rows are read through their record type (``parent``), with its read check."""
        got = [r for r in self._data("GET", doctype, query=self._query(fields, filters, parent, or_filters), kind=list) if isinstance(r, dict)]
        if gone := asked.left_out(got, fields):         # never "no recipe": the sales would be marked issued with no stock taken
            raise TenantError(f"GET {doctype} -> no {gone[0]}: the app's role may not read it", 403)
        return got

    @staticmethod
    def _query(fields: list, filters: list, parent: str | None = None, or_filters: list = ()) -> dict:
        q = {"fields": fields, "filters": filters, "limit_page_length": 0}
        if parent:
            q["parent"] = parent
        if or_filters:
            q["or_filters"] = list(or_filters)
        return q

    def list(self, doctype: str, filters: list, fields: list) -> list:
        """``rows`` as without_till.py asks for them."""
        return self.rows(doctype, fields, filters)

    def rows_in(self, doctype: str, fields: list, field: str, names, filters: list = (), parent: str | None = None) -> list:
        """``rows`` for a long list of names, as many a read as the site's request line holds."""
        out, part = [], []
        empty = len(self._url(doctype, self._query(fields, list(filters) + [[field, "in", []]], parent))) + 20   # GET … HTTP/1.1
        size = empty
        for name in sorted(set(names)):
            more = len(urllib.parse.quote_plus(json.dumps(name) + ", "))
            if part and size + more > MOST_BYTES:
                out += self.rows(doctype, fields, list(filters) + [[field, "in", part]], parent=parent)
                part, size = [], empty
            part.append(name)
            size += more
        return out + self.rows(doctype, fields, list(filters) + [[field, "in", part]], parent=parent) if part else out

    def create(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body)


def tenant_of(url: str, key: str) -> Tenant:
    """A shop's door from the key the shop's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def _warning(body: str, refresh: bool = False) -> dict:
    return bo.message(APP_NAME, body, "warning", refresh)


def _now_utc(now) -> datetime.datetime:
    return datetime.datetime.fromtimestamp(now() if now else time.time(), datetime.timezone.utc)


class Busy(Exception):
    """Another press holds this company."""


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, clock=time.monotonic, now=None):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("RBO_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but RBO_PREFIX is not (IVENDNEXT RBO for the App library's app)")
        bo.use_prefix(prefix or "PP RBO")
        self.tenants, self.clock, self.now = tenants, clock, now
        if self.app:                                    # many shops: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one shop, from the settings
            one = oneshop.settings(conf, [f"PP_SECRET_{k.upper()}" for k in SUBS.values()])
            self.secrets = {k: one[f"PP_SECRET_{k.upper()}"] for k in SUBS.values()}
            self.tenant = tenant

    def caller(self, headers, sub: str) -> tuple[str, list[str], object | None]:
        """(the shop's name, the secrets its press may be signed with, its door: None until it handed over a user's key)."""
        if not self.app:
            return "-", [self.secrets[sub]], self.tenant
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{sub}")]
        users = sorted(k for k in (record or {}).get("secrets") or {}
                       if k.startswith("user:"))
        door = self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None
        return site or "", secrets, door

    # ── the press stamp: one press at a time per company ──
    def _lock(self, door, s: dict) -> str:
        stamp = s.get("run_started") or ""
        try:
            age = (_now_utc(self.now) - datetime.datetime.fromisoformat(stamp)).total_seconds() if stamp else None
        except ValueError:
            age = None
        if age is not None and -LOCK_S < age < LOCK_S:
            raise Busy()
        mine = _now_utc(self.now).isoformat(timespec="seconds")
        try:
            s["modified"] = door.update(bo.dt("Settings"), s["name"], {"run_started": mine, "modified": s.get("modified")}).get("modified")
        except TenantError as e:
            if e.kind == STALE:         # another press stamped it first (or someone saved the record a moment ago)
                raise Busy() from None
            raise
        return mine

    def _unlock(self, door, name: str, mine: str):
        try:
            s = door.doc(bo.dt("Settings"), name)
            if s.get("run_started") == mine:
                door.update(bo.dt("Settings"), name, {"run_started": "", "modified": s.get("modified")})
        except TenantError:
            pass                        # the stamp then lapses after LOCK_S

    # ── recipes, read as deep as they go ──
    def _recipes(self, door, codes, items: dict, boms: dict, deep: bool = False):
        """Fills ``items`` (stock or not, default recipe, stock unit, allergens, template) and ``boms`` for ``codes`` and
        every part their recipes reach: two list reads per level (the recipes, then their rows through their record
        type), never one read per recipe. ``deep`` opens a stocked part's own recipe too (the allergen check)."""
        want = sorted(set(codes) - set(items))
        for _ in range(bo.DEPTH + 2):
            if want:
                for r in door.rows_in("Item", ["name", "is_stock_item", "default_bom", "stock_uom", "variant_of",
                                               f"{bo.FIELD}_allergens"], "name", want):
                    items[r["name"]] = r
            todo = sorted({b for b in bo.boms_to_read(list(items), items, deep) + bo.bom_rows_to_read(boms, items, deep)
                           if b not in boms})
            if not todo:
                return
            heads = {r["name"]: r for r in door.rows_in("BOM", ["name", "quantity", "is_active", "docstatus"], "name", todo)}
            rows = door.rows_in("BOM Item", ["parent", "item_code", "stock_qty", "bom_no"], "parent", todo, parent="BOM")
            for name in todo:
                h = heads.get(name) or {}
                ok = h.get("docstatus") == 1 and h.get("is_active")
                boms[name] = {"quantity": h.get("quantity") if ok else 0,
                              "items": [r for r in rows if r.get("parent") == name] if ok else []}
            want = sorted({r["item_code"] for b in boms.values() for r in b["items"] if r.get("item_code")} - set(items))

    # ── Issue ingredients ──
    @staticmethod
    def _made(door, issue: dict) -> bool:
        """Whether an earlier press made the issue's stock entry and stopped before it said so; says so now."""
        found = door.rows("Stock Entry", ["name"], [[f"{bo.FIELD}_issue", "=", issue["name"]], ["docstatus", "=", 1]])
        if found:                       # an earlier press made it
            door.update(bo.dt("Issue"), issue["name"], {"status": "Issued", "stock_entry": found[0]["name"],
                                                        "problem": ""})
        return bool(found)

    @staticmethod
    def _counts(door, company: str, issue: dict) -> tuple[dict, dict]:
        """When each part was counted in the issue's store since its day began: ``{part: [moment, …]}``; and, the same way, when a
        row there left its quantity as it was (its cost alone put right), which is no count."""
        counts, kept = {}, {}
        for r in door.rows("Stock Reconciliation", ["posting_date", "posting_time", "items.item_code as item_code", "items.qty as qty", "items.current_qty as current_qty"],
                           [["company", "=", company], ["docstatus", "=", 1], ["purpose", "!=", "Adjustment Entry"], ["posting_date", ">=", str(issue["posting_date"])[:10]],
                            ["Stock Reconciliation Item", "warehouse", "=", issue["issue_from"]]]):
            of = counts if bo.num(r.get("qty")) != bo.num(r.get("current_qty")) else kept
            of.setdefault(r["item_code"], []).append(bo.moment_of(f"{r['posting_date']} {r['posting_time']}"))
        return counts, kept

    def _book(self, door, company: str, issue: dict, need) -> str:
        """Makes the issue's Material Issue, or says on the issue why not (its ``problem``). Returns its outcome.

        First at the time of the day's last sale; if the shop refuses that for want of stock, or because it is too early
        (``TOO_EARLY``), once more at the moment it books it (stock booked in after the sales, a delivery entered late); only
        then is the issue Short, naming every short part. An issue already Short is tried at that moment straight away, and so is
        one with a part whose cost alone was put right since: that row holds the part's quantity, and would swallow an entry
        dated before it. What a stock count already left out is never taken off again (``backoffice.less_counted``; ``need(lines)``: what those lines take)."""
        se, (counts, kept) = None, self._counts(door, company, issue)
        last = bo.moment_of(f"{str(issue['posting_date'])[:10]} {issue.get('posting_time')}")
        late = issue.get("status") == "Short" or any(m > last for p in issue["parts"] for m in kept.get(p["item_code"], ()))
        for now in ([True] if late else [False, True]):
            parts, known = bo.less_counted(issue, counts, need, now)
            said = {"note": "; ".join(x for x in (known, issue.get("note")) if x)[:500]} if known else {}
            if not parts:
                door.update(bo.dt("Issue"), issue["name"], {"status": "Nothing to issue", "problem": "", **said})
                return "counted"
            try:
                se = door.create("Stock Entry", bo.stock_entry(company, dict(issue, parts=parts), now=now))
                break
            except TenantError as e:
                if e.code is None or e.code in (401, 403) or (e.code >= 500 and e.kind != SHORT):
                    raise               # the outcome is unknown, or the app's user is refused: the next press looks again
                if e.kind in (SHORT, *TOO_EARLY) and not now:
                    continue
                if e.kind == SHORT:
                    bins = door.rows_in("Bin", ["item_code", "actual_qty"], "item_code", [p["item_code"] for p in parts],
                                        [["warehouse", "=", issue["issue_from"]]])
                    short = bo.short_of(parts, {b["item_code"]: b.get("actual_qty") for b in bins})
                    why = bo.short_note(short, issue["issue_from"]) if short else \
                        ("Not issued: the shop refused it for want of stock. " + e.said)[:500]
                    door.update(bo.dt("Issue"), issue["name"], {"status": "Short", "problem": why})
                    return "short"
                door.update(bo.dt("Issue"), issue["name"], {"status": "Refused", "problem": (
                    "Not issued: the shop refused the stock entry" + (f": {e.said}" if e.said else f" ({e.kind or e.code}).")
                    + " Fix it, then press Issue ingredients again, or mark the issue Left out.")[:500]})
                return "refused"
        door.update(bo.dt("Issue"), issue["name"], {"status": "Issued", "stock_entry": se.get("name"), "problem": "", **said})
        return "issued"

    def _retry(self, door, company: str, s: dict, name: str, items: dict, boms: dict) -> str:
        """An issue left Pending, Short or Refused, tried again with the recipes and the kitchen store as they are NOW:
        the parts are worked out again from its own lines, so fixing a recipe and pressing again is enough. A line an
        earlier version took up at the order, before its food was handed over, is let go: the hand-over's issue takes it."""
        issue = door.doc(bo.dt("Issue"), name)
        if self._made(door, issue):
            return "issued"
        lines = issue.get("lines") or []
        rung = {r["name"]: r for r in door.rows_in(TILL_LINE, ["parent", "name", "item_code", "qty", "stock_qty", "net_amount",
                                                              "transaction_mode"], "name",
                                                   [ln["row"] for ln in lines if ln.get("row")], parent=TILL)}
        lines = [ln for ln in lines if bo.handed_over(rung.get(ln.get("row")) or {})]
        # a hand-over's lines as the till holds them, less what an earlier issue took when it was ordered: worked out
        # from the till's own figures at every try, never from what an earlier try left
        visits = door.rows_in(TILL, ["name", "custom_deliver_against"], "name",
                              {r["parent"] for r in rung.values() if r.get("transaction_mode") == "Delivery"})
        went = [r for r in rung.values() if r["parent"] in {v["name"] for v in visits}]
        if visits and self._taken_at_the_order(door, visits, went):
            left = {r["name"]: r for r in went}
            for ln in lines:
                r = left.get(ln.get("row"))
                if r:
                    ln.update(qty=bo.num(r.get("stock_qty")) or bo.num(r.get("qty")), amount=round(bo.num(r.get("net_amount")), 2))
        holds = bo.holds_of(s.get("holds"))
        sold = {"lines": lines, "food_sales": round(sum(bo.num(ln.get("amount")) for ln in lines), 2)}
        self._recipes(door, {ln.get("item_code") for ln in lines if ln.get("item_code")}, items, boms)
        for ln in lines:
            meta = items.get(ln.get("item_code")) or {}
            ln["has_recipe"] = int(not meta.get("is_stock_item") and bool(meta.get("default_bom")))
        try:
            need, _ = bo.need_of({"lines": lines}, items, boms, holds)
        except bo.RecipeError as e:
            door.update(bo.dt("Issue"), name, {"status": "Refused",
                                               "problem": f"Not issued: {e}. Fix the recipe, then press again."[:500]})
            return "refused"
        if not need:
            door.update(bo.dt("Issue"), name, dict(sold, status="Nothing to issue", parts=[], problem=""))
            return "nothing"
        issue_from = s.get("kitchen_store") or issue.get("store")
        if not issue_from:
            door.update(bo.dt("Issue"), name, {"status": "Refused", "problem": NO_STORE})
            return "refused"
        parts = [{"item_code": k, "qty": v, "uom": (items.get(k) or {}).get("stock_uom")} for k, v in need.items()]
        door.update(bo.dt("Issue"), name, dict(sold, parts=parts, issue_from=issue_from))
        return self._book(door, company, dict(issue, lines=lines, parts=parts, issue_from=issue_from),
                          lambda some: bo.need_of({"lines": some}, items, boms, holds)[0])

    def issue(self, door, settings_name: str) -> dict:
        t0 = self.clock()
        try:
            s = door.doc(bo.dt("Settings"), settings_name)
        except TenantError as e:
            if e.code == 404:
                return _warning(f"{settings_name} was not found. Reload the page.")
            raise
        company, start = s.get("company") or settings_name, bo.moment_of(s.get("start_from"))
        if not start:
            return _warning(NO_START)
        try:
            mine = self._lock(door, s)
        except Busy:
            return _warning(BUSY)
        unknown = False
        try:
            return self._issue(door, s, company, start, t0)
        except TenantError as e:
            # an answer that never came back: the shop may still be booking it. The stamp stays until it lapses
            # (LOCK_S), so no press books the same sales while the first is still being written
            unknown = e.code is None or e.code >= 500
            raise
        finally:
            if not unknown:
                self._unlock(door, settings_name, mine)

    def _issue(self, door, s: dict, company: str, start: str, t0: float) -> dict:
        out = {"issued": 0, "counted": 0, "short": 0, "refused": 0, "nothing": 0, "sales": 0, "waiting": 0}
        items, boms, holds = {}, {}, bo.holds_of(s.get("holds"))
        touched = set()                         # touched: the issues this press already tried, never tried twice
        # 1. an issue whose stock entry an earlier press may have made before its answer was lost
        for old in door.rows(bo.dt("Issue"), ["name"], [["company", "=", company], ["status", "=", "Pending"]]):
            if self.clock() - t0 > BUDGET_S:
                return self._answer(out, left=True)
            out[self._retry(door, company, s, old["name"], items, boms)] += 1
            touched.add(old["name"])
        # 2. the sales no issue names yet
        today = _now_utc(self.now).date()
        days = int(bo.num(s.get("days_back")) or 7)
        since = max(bo.date_of(start), today - datetime.timedelta(days=days)).isoformat()
        listed = door.rows(TILL, ["name", "posting_date", "posting_time", "owner", "set_warehouse", "pos_profile",
                                           "amended_from", "custom_mpos_check", "custom_mpos_tip_amount",
                                           "custom_mpos_service_mode", "custom_deliver_against"],
                           [["company", "=", company], ["docstatus", "=", 1], ["posting_date", ">=", since],
                            ["transaction_mode", "not in", list(NOT_A_SALE)]])
        claimed = set()
        for r in door.rows(bo.dt("Issue"), ["sales"], [["company", "=", company], ["posting_date", ">=", since]]):
            claimed |= set((r.get("sales") or "").split("\n"))
        # a sale cancelled and amended in Desk comes back under a new name: it is taken when a sale it amends was
        amends = {x["name"]: x["amended_from"] for x in listed if x.get("name") and x.get("amended_from")}
        if amends:
            amends.update((r["name"], r.get("amended_from")) for r in door.rows(
                TILL, ["name", "amended_from"],
                [["company", "=", company], ["docstatus", "=", 2], ["posting_date", ">=", since]]))
        claimed |= {x for x in amends if bo.taken_before(x, amends, claimed)}
        went = self._without_till(door, s, company, start, since, claimed, out)
        sales = sorted([x for x in listed if x.get("name") and x["name"] not in claimed and bo.booked_from(x, start)] + went["sales"],
                       key=lambda x: (str(x.get("posting_date")), str(x.get("posting_time")), x["name"]))
        left = len(sales) > MOST_SALES
        sales = sales[:MOST_SALES]
        if sales:
            names = [x["name"] for x in sales if not x.get("order")]
            lines = door.rows_in(TILL_LINE, ["parent", "name", "item_code", "qty", "stock_qty", "net_amount", "warehouse",
                                             bo.UNDER, "transaction_mode", "custom_original_transaction_mode",
                                             "pos_invoice_item"], "parent", names, parent=TILL)
            self._unreturned(door, lines)
            taking = {x["name"] for x in sales}
            lines += [ln for ln in went["lines"] if ln["parent"] in taking]
            self._delivered_again(door, lines, went)
            early = self._taken_at_the_order(door, sales, lines, went["left"])
            paid = sorted({x["custom_mpos_check"] for x in sales if x.get("custom_mpos_check")})
            try:
                checks = {r["name"]: r for r in door.rows_in(CHECK, ["name", "place", "label", "covers", "server", "opened_at",
                                                                     "service_mode", "status"], "name", paid)} if paid else {}
                places = sorted({c["place"] for c in checks.values() if c.get("place")})
                tables = {r["name"]: r.get("label") for r in door.rows_in(PLACE, ["name", "label"], "name", places)} if places else {}
            except TenantError as e:
                if e.code not in (401, 403):
                    raise
                checks, tables = {}, {}     # a site not yet updated to the version that gives the app these reads: the issue books
                                            # as before, and the covers, turn and server of its sales are left blank
            for c in checks.values():           # the table's own name (Table 12), as the till shows it
                c["place_label"] = tables.get(c.get("place")) or ""
            profiles = sorted({x["pos_profile"] for x in sales if x.get("pos_profile")})
            stores = {r["name"]: r.get("warehouse") for r in door.rows_in("POS Profile", ["name", "warehouse"], "name", profiles)}
            self._recipes(door, {ln.get("item_code") for ln in lines if ln.get("item_code")}, items, boms)
            groups = bo.group_lines(sales, lines, items, stores, s.get("day_parts") or [], s.get("kitchen_store") or "",
                                    checks)
            to_book = []
            # every store-day's issue first, the store-days that share a sale together (a sale whose lines left two
            # stores is claimed by each of them at once); no new set is started after the budget
            for keys in bo.sharing_sales(groups):
                if self.clock() - t0 > BUDGET_S:
                    left = True
                    break
                for key in keys:
                    g = groups[key]
                    try:
                        need, notes = bo.need_of(g, items, boms, holds)
                        problem = "" if g["issue_from"] else NO_STORE
                    except bo.RecipeError as e:
                        need, notes, problem = {}, [], f"Not issued: {e}. Fix the recipe, then press again."[:500]
                    notes = [f"{x}: taken off stock when it was ordered" for x in g["sales"] if x in early] + notes
                    body = bo.issue_doc(company, g, need, items, notes)
                    if problem:     # claimed as Refused: a retry works it out again from the recipes and settings then
                        body.update(status="Refused", problem=problem)
                    doc = door.create(bo.dt("Issue"), body)      # FIRST: it claims the sales
                    touched.add(doc.get("name"))
                    out["sales"] += len(g["sales"])
                    if body["status"] == "Nothing to issue":
                        out["nothing"] += 1
                    elif body["status"] == "Refused":
                        out["refused"] += 1
                    else:
                        to_book.append(dict(body, name=doc.get("name")))
            for issue in to_book:       # then their stock, with the time left: one not reached stays Pending (step 1)
                if self.clock() - t0 > BUDGET_S:
                    left = True
                    break
                out[self._book(door, company, issue, lambda some: bo.need_of({"lines": some}, items, boms, holds)[0])] += 1
        # 3. issues left Short or Refused, with what time is left, oldest first, a few a press
        stuck = door.rows(bo.dt("Issue"), ["name", "posting_date", "status"], [["company", "=", company],
                                                                    ["status", "in", ["Short", "Refused"]]])
        stuck = sorted((r for r in stuck if r["name"] not in touched),
                       key=lambda r: (r.get("status") != "Short", str(r.get("posting_date")), r["name"]))
        for old in stuck[:RETRIES]:     # Short first: a delivery fixes those; a Refused one waits for a person
            if self.clock() - t0 > BUDGET_S:
                left = True
                break
            out[self._retry(door, company, s, old["name"], items, boms)] += 1
        out["waiting"] = max(0, len(stuck) - RETRIES)
        self._day_average(door, company, since, t0)
        if self.clock() - t0 <= BUDGET_S:
            out["filled"] = self._fill(door, company, t0)
        return self._answer(out, left)

    def _without_till(self, door, s: dict, company: str, start: str, since: str, claimed: set, out: dict) -> dict:
        """What left without the till: the delivery notes of the till's orders (and of sales paid in full, to be handed over
        later) that the back office made in Desk, or staff on a Handheld. ``sales`` and their ``lines``: a note is a sale of
        its own here, one for each order on it, named ``note order``, and an issue claims it by that name. What the till handed
        over is the till's (``without_till.without_the_till``). ``left``, ``canceled``, ``till``: every such line of the orders
        looked at, their canceled notes' lines and the till's hand-overs' lines. A note counts from the settings' *Count
        deliveries from*: until 1.4.0 the retailer took those ingredients off by hand, so the first press on an updated site
        writes that moment, and the notes before it are left alone."""
        none = {"sales": [], "lines": [], "left": [], "canceled": [], "till": []}
        try:
            found = door.rows(without_till.NOTE, ["name", "docstatus", "posting_date", "posting_time", "items.against_sales_order as order_",
                                                  "items.against_sales_invoice as invoice", "items.item_code as item_code",
                                                  "items.stock_qty as stock_qty"],
                              [["company", "=", company], ["docstatus", ">", 0], ["posting_date", ">=", since]])
        except TenantError as e:
            if e.code not in (401, 403) or s.get("deliveries_from"):     # a press has counted deliveries here, so the site is updated: the right
                raise                                                    # was taken away, and those dishes would be passed over
            print(json.dumps({"note": "delivery notes not read: the site is not updated to 1.4.0"}), flush=True)
            return none
        since_when = bo.moment_of(s.get("deliveries_from"))
        if not since_when:
            since_when = bo.moment_of(s.get("modified"))        # the site's own clock: this press has just stamped the record
            door.update(bo.dt("Settings"), s["name"], {"deliveries_from": since_when})
            out["from_now"] = bool(found)

        def is_new(note, key):      # an older note may be in an issue older than the ones ``claimed`` names: never a new one
            return str(note["posting_date"])[:10] >= since and f"{note['name']} {key}" not in claimed \
                and bo.booked_from(note, start) and bo.booked_from(note, since_when)
        moved: dict = {}            # (order or invoice, item) → what the notes no issue names moved, less the till's hand-overs
        kind, undone = {}, set()    # an order or invoice → the field a note names it in; those a canceled note was issued for
        for n in found:
            key, mine = n.get("order_") or n.get("invoice"), f"{n['name']} {n.get('order_') or n.get('invoice')}" in claimed
            if not key:
                continue
            if n["docstatus"] == 2:
                undone |= {key} if mine else set()
            elif not mine:          # a return counts as a move too, or it would hide the delivery it gives back
                moved[key, n["item_code"]] = moved.get((key, n["item_code"]), 0.0) + abs(bo.num(n.get("stock_qty")))
            if n["docstatus"] == 2 and mine or n["docstatus"] == 1 and is_new(n, key):
                kind[key] = "against_sales_order" if n.get("order_") else "against_sales_invoice"
        if not kind:
            return none
        again = set()               # an order whose canceled note was issued, and the till hands it over now
        names = ["name", "custom_sale_order_reference_number", "consolidated_invoice"]
        hands = door.rows(TILL, names + ["custom_deliver_against", "items.item_code as item_code", "items.stock_qty as stock_qty"],
                          [["company", "=", company], ["docstatus", "=", 1], ["is_return", "=", 0], ["posting_date", ">=", since],
                           ["transaction_mode", "=", "Delivery"]])
        bare = {h["custom_deliver_against"] for h in hands if h.get("custom_deliver_against")       # rung on a till that writes neither:
                and not (h.get("custom_sale_order_reference_number") or h.get("consolidated_invoice"))}     # its order says which
        orders = {r["name"]: r for r in door.rows_in(TILL, names, "name", bare)}
        for h in hands:
            by = orders.get(h.get("custom_deliver_against")) or h
            key = by.get("custom_sale_order_reference_number") or by.get("consolidated_invoice")
            if (key, h["item_code"]) in moved:
                moved[key, h["item_code"]] -= bo.num(h.get("stock_qty"))
            if key in undone and h["name"] not in claimed:
                again.add(key)
        named: dict = {}            # an order the till handed over whole needs no more reads
        for key in {k for (k, _item), qty in moved.items() if k in kind and abs(qty) > 1e-6} | again:
            named.setdefault(kind[key], set()).add(key)
        if not named:
            return none
        of, left, canceled, till = without_till.delivered(door, named)
        new = [n for n in left if is_new(n, n["sales_order"])]
        rung = door.rows_in(TILL_LINE, ["parent", "name", "item_code", "so_detail", bo.UNDER], "parent",
                            {of[n["sales_order"]][0]["name"] for n in new}, parent=TILL) if new else []
        sales, lines = bo.note_sales(new, of, rung)
        return {"sales": sales, "lines": lines, "left": [dict(n, order=of[n["sales_order"]][0]["name"]) for n in left],
                "canceled": canceled, "till": till}

    def _delivered_again(self, door, lines: list, went: dict):
        """A note canceled in Desk after an issue took it, and the goods delivered again, on another note or at the till: the
        food was made once, so what comes after takes only what the canceled note did not."""
        if went["canceled"]:
            gone = [dict(n, qty=float(n["left"])) for n in went["left"] if n["left"] > 0] \
                + [dict(h, qty=bo.num(h.get("stock_qty"))) for h in went["till"]]
            took: dict = {}
            for r in self._counted(door, "row", [n["line"] for n in went["canceled"] + gone if n.get("line")], [["status", "!=", "Left out"]]):
                took[r["row"]] = took.get(r["row"], 0.0) + bo.num(r.get("qty"))
            bo.less_canceled(lines, gone, went["canceled"], took)

    def _day_average(self, door, company: str, since: str, t0: float):
        """The day's one average time at the table on each of its issues at a store, however many presses the day took; one
        a busy press had no time for is put right by the next. Best effort: a site not yet updated has no such field, and an
        error here never stops an issue."""
        if self.clock() - t0 > BUDGET_S:
            return
        try:
            rows = door.rows(bo.dt("Issue"), ["name", "store", "posting_date", "table_minutes", "tables_timed", "table_average"],
                             [["company", "=", company], ["posting_date", ">=", since]])
            for name, said in bo.day_averages(rows).items():
                if self.clock() - t0 > BUDGET_S:
                    break
                door.update(bo.dt("Issue"), name, {"table_average": said})
        except TenantError:
            pass

    @staticmethod
    def _counted(door, field: str, names, those=(["status", "in", ["Issued", "Nothing to issue"]],)) -> list:
        """The lines an issue of the app has counted, whose ``field`` is one of ``names``. Only an issue that booked its
        stock (or had none to book) counts: one Pending, Short, Refused or Left out took nothing (``those``: other issues)."""
        issue, line = bo.dt("Issue"), bo.dt("Issue Line")
        fields = ["parent", "sale", "item_code", "qty", "row"]
        try:
            named = door.rows_in(line, fields, field, names, parent=issue)
        except TenantError as e:        # a site whose records are older than 1.2.0: its lines name no till row
            if e.code in (None, 401, 403) or e.code >= 500:
                raise
            named = door.rows_in(line, fields[:-1], field, names, parent=issue) if field != "row" else []
        done = {r["name"] for r in door.rows_in(issue, ["name"], "name", {r["parent"] for r in named}, list(those))}
        return [r for r in named if r["parent"] in done]

    def _unreturned(self, door, lines: list):
        """Marks the returned lines of goods that never left the store (an order or a paid sale given back before its
        hand-over) to be left out, as the line they give back is, unless an earlier version's issue counted that one."""
        back = bo.unreturned(lines)
        if back:        # by the sale that holds the row: a site keeps no index on the row itself, and would read every line ever sold
            sales = {r["parent"] for r in door.rows_in(TILL_LINE, ["parent"], "name", back, parent=TILL)}
            left = {r["row"] for r in door.rows_in(TILL, ["name", "items.pos_invoice_item as row"], "custom_deliver_against", sales,
                                                   [["docstatus", "=", 1], [TILL_LINE, "transaction_mode", "=", "Delivery"]])}
            left |= {r["row"] for r in self._counted(door, "row", set(back) - left)}
            for row in set(back) - left:
                for ln in back[row]:
                    ln["left_out"] = 1

    def _taken_at_the_order(self, door, sales: list, lines: list, left_store: list = ()) -> set:
        """Until 1.3.0 an issue took an order's ingredients when it was placed. A hand-over of such an order (or of the one
        that replaced it, or of a paid sale) issues only what that issue did not take (``backoffice.less_taken``), and so does
        a delivery without the till (``left_store``: every such line of those orders). Returns the hand-overs it touched."""
        order_of = {x["custom_deliver_against"]: x["custom_deliver_against"] for x in sales if x.get("custom_deliver_against")}
        todo = set(order_of)
        while todo:                     # the orders each one replaced, back to the first
            found = door.rows_in(TILL, ["name", PREVIOUS], "name", todo, [["transaction_mode", "=", "Order"], [PREVIOUS, "is", "set"]])
            todo = {r[PREVIOUS] for r in found} - set(order_of)
            order_of.update((r[PREVIOUS], order_of[r["name"]]) for r in found if r[PREVIOUS] in todo)
        named = self._counted(door, "sale", order_of)
        if not named:
            return set()
        here = {r["name"] for r in door.rows_in(TILL_LINE, ["name"], "parent", order_of,
                                                [["transaction_mode", "in", list(bo.STILL_HERE)]], parent=TILL)}
        taken: dict = {}
        for r in named:                 # an issue line from before 1.2.0 names no till row
            if (not r.get("row") or r["row"] in here) and bo.num(r.get("qty")) > 0:
                key = (order_of[r["sale"]], r.get("item_code"))
                taken[key] = taken.get(key, 0.0) + bo.num(r["qty"])
        if not taken:
            return set()
        visits = door.rows_in(TILL, ["name", "posting_date", "posting_time", "custom_deliver_against"],
                              "custom_deliver_against", order_of, [["docstatus", "=", 1]])
        went = door.rows_in(TILL_LINE, ["parent", "name", "item_code", "qty", "stock_qty"], "parent",
                            [v["name"] for v in visits], parent=TILL)
        for n in left_store:
            if n["left"] > 0:
                name = f"{n['name']} {n['sales_order']}"
                visits.append({"name": name, "posting_date": n["posting_date"], "posting_time": n["posting_time"],
                               "custom_deliver_against": n["order"]})
                went.append({"parent": name, "name": n["line"], "item_code": n["item_code"], "stock_qty": float(n["left"])})
        return bo.less_taken(lines, visits, went, order_of, taken)

    def _fill(self, door, company: str, t0: float) -> int:
        """The day's covers, turns and tips on issues written before 1.2.3, which read 0 there though their checks hold
        them, from the issue's own check rows. The list asks only for such issues with a check row holding a figure, so
        a counter-only day (no checks) is never read again, and a filled one leaves the list. Best effort: a site whose
        issue has no such fields yet (before the 1.2.3 update) or a read that fails books nothing and is left alone."""
        issue, sale, filled = bo.dt("Issue"), bo.dt("Issue Sale"), 0
        try:
            old = door.rows(issue, ["name", "posting_date"],
                            [["company", "=", company], ["covers", "=", 0], ["turns", "=", 0], ["tips", "=", 0]],
                            or_filters=[[sale, f, ">", 0] for f in ("covers", "turn", "tip")])
            day = {r["name"]: str(r.get("posting_date")) for r in old if r.get("name")}   # a row per matching check
            names = sorted(day, key=lambda n: (day[n], n), reverse=True)[:MOST_FILLS]
            if not names:
                return filled
            sums: dict = {}
            for r in door.rows_in(sale, ["parent", "covers", "turn", "tip"], "parent", names, parent=issue):
                c, t, tip = sums.get(r.get("parent"), (0, 0, 0.0))
                sums[r.get("parent")] = (c + int(bo.num(r.get("covers"))), t + int(bo.num(r.get("turn"))),
                                         tip + bo.num(r.get("tip")))
            for name in names:
                if self.clock() - t0 > BUDGET_S:
                    break
                c, t, tip = sums.get(name, (0, 0, 0.0))
                if c or t or tip:
                    door.update(issue, name, {"covers": c, "turns": t, "tips": round(tip, 2)})
                    filled += 1
        except TenantError:
            pass
        return filled

    @staticmethod
    def _answer(out: dict, left: bool = False) -> dict:
        parts = []
        if out["issued"]:
            parts.append(f"Issued the ingredients of {bo.n(out['issued'], 'store-day', 'store-days')}.")
        if out.get("counted"):
            parts.append(f"{bo.n(out['counted'], 'store-day needed', 'store-days needed')} no stock issue: a stock count had "
                         f"already left {'its' if out['counted'] == 1 else 'their'} ingredients out.")
        if out["short"]:
            parts.append(f"{bo.n(out['short'], 'store-day is', 'store-days are')} short of stock: open the issues "
                         "marked Short.")
        if out["refused"]:
            parts.append(f"{bo.n(out['refused'], 'store-day was', 'store-days were')} refused: open the issues marked "
                         "Refused.")
        if out["nothing"]:
            parts.append(f"{bo.n(out['nothing'], 'store-day', 'store-days')} had nothing to issue.")
        if out["sales"]:
            parts.append(f"{bo.n(out['sales'], 'sale', 'sales')} taken up.")
        if out.get("waiting"):
            parts.append(f"{bo.n(out['waiting'], 'more issue waits', 'more issues wait')} to be tried again: fix them, or "
                         "mark them Left out.")
        if out.get("filled"):
            parts.append(f"{bo.n(out['filled'], 'earlier issue now shows its', 'earlier issues now show their')} covers, "
                         "turns and tips.")
        if out.get("from_now"):
            parts.append("From now on, orders delivered without the till are counted too. Earlier delivery "
                         "notes are not: take those ingredients off by hand, unless you have done so or counted them since.")
        if left:
            parts.append("More is waiting: press Issue ingredients again.")
        warn = left or out["short"] or out["refused"] or out.get("waiting")
        return bo.message(APP_NAME, " ".join(parts) or "Nothing new to issue.", "warning" if warn else "success")

    # ── Work out food cost ──
    def foodcost(self, door, name: str) -> dict:
        try:
            fc = door.doc(bo.dt("Food Cost"), name)
        except TenantError as e:
            if e.code == 404:
                return _warning(f"{name} was not found. Reload the page.")
            raise
        company, store = fc.get("company"), fc.get("store")
        a, b = bo.date_of(fc.get("from_date")), bo.date_of(fc.get("to_date"))
        if not (company and store and a and b) or a > b:
            return _warning("Choose the company, the store and a period (From before To) first.")
        if (b - a).days >= MOST_DAYS:
            return _warning(f"Choose a period of at most {MOST_DAYS} days.")
        span = ["between", [a.isoformat(), b.isoformat()]]
        base = [["company", "=", company], ["docstatus", "=", 1], ["posting_date"] + span]
        # the app's own Material Issues: an entry one of its issues names, or, with no link at all, one whose remarks
        # are the app's (the link field goes with an uninstall, the remarks stay). A copy made in Desk carries the
        # link but no issue names it: it is the shop's own issue
        issues = door.rows("Stock Entry", ["name", f"{bo.FIELD}_issue", "remarks"], base + [["purpose", "=", "Material Issue"]])
        named = {r.get("stock_entry") for r in door.rows_in(bo.dt("Issue"), ["stock_entry"], "stock_entry",
                                                            [r["name"] for r in issues])}
        ours = {r["name"] for r in issues if r["name"] in named
                or (not r.get(f"{bo.FIELD}_issue") and bo.ours_by_remarks(r.get("remarks")))}
        other = {r["name"] for r in issues} - ours
        ledger = door.rows("Stock Ledger Entry", ["item_code", "actual_qty", "stock_value_difference", "voucher_type",
                                                  "voucher_no"],
                           [["warehouse", "=", store], ["is_cancelled", "=", 0], ["posting_date"] + span])
        recos = [r["name"] for r in door.rows("Stock Reconciliation", ["name"],
                                              base + [["purpose", "=", "Stock Reconciliation"]])]
        counts = door.rows_in("Stock Reconciliation Item", ["item_code", "qty", "current_qty", "amount_difference"], "parent",
                              recos, [["warehouse", "=", store]], parent="Stock Reconciliation")
        # every store-day's sales: a day still Short has eaten its food (the count finds it), so it counts its sales too
        sold = sum(bo.num(r.get("food_sales")) for r in door.rows(
            bo.dt("Issue"), ["food_sales"], [["company", "=", company], ["issue_from", "=", store],
                                             ["posting_date"] + span]))
        codes = sorted({r["item_code"] for r in ledger + counts if r.get("item_code")})
        uoms = {r["name"]: r.get("stock_uom") for r in door.rows_in("Item", ["name", "stock_uom"], "name", codes)}
        got = bo.food_cost(ledger, ours, other, counts, sold, uoms)
        when = _now_utc(self.now).isoformat(timespec="seconds")
        try:
            door.update(bo.dt("Food Cost"), name, dict(got, worked_out_at=when, modified=fc.get("modified")))
        except TenantError as e:
            if e.kind == STALE:
                return _warning("The record changed while it was worked out. Press Work out food cost again.")
            raise
        if not got["food_sales"]:
            body = (f"No issued sales at {store} in the period, so no percentages. Press Issue ingredients first, "
                    "then work it out again.")
        else:
            body = (f"Food cost at {store}: {got['theoretical_pct']:g}% by recipe and sales, {got['actual_pct']:g}% "
                    f"actual, on sales of {got['food_sales']:,.2f}.")
        return bo.message(APP_NAME, body, "success" if got["food_sales"] else "warning")

    # ── Check allergens ──
    def allergen_check(self, door, name: str, user: str = "") -> dict:
        """The button on a check record made from the checks' own list: every dish with a recipe, or those of the item group
        the record names, checked into that record."""
        try:
            group = door.doc(bo.dt("Allergen Check"), name).get("item_group")
        except TenantError as e:
            if e.code == 404:
                return _warning(f"{name} was not found. Reload the page.")
            raise
        dishes = [r["name"] for r in door.rows("Item", ["name"], [["disabled", "=", 0], ["is_sales_item", "=", 1], ["default_bom", "is", "set"]]
                                               + ([["item_group", "descendants of (inclusive)", group]] if group else []))]
        where = f"in {group}" if group else "on the menu"
        if not dishes:
            return _warning(f"No dish {where} has a recipe. Give the dishes their recipes, or choose another item group, then press again.")
        if len(dishes) > MOST_DISHES:
            return _warning(f"{len(dishes)} dishes {where} have a recipe, and one check reads {MOST_DISHES}. Choose a smaller item "
                            "group, save, then press again: one check for each group.")
        return self.allergens(door, dishes, user, into=name)

    def allergens(self, door, names: list[str], user: str = "", into: str = "") -> dict:
        """Every ticked item's findings, written to a check record the answer opens (a message holds 280 characters,
        a menu's findings do not fit), or to the check record the press came from (``into``). Nothing on an item is changed."""
        items, boms = {}, {}
        self._recipes(door, names, items, boms, deep=True)
        known = []
        for r in door.rows(bo.dt("Settings"), ["allergens"], []):
            known += [w for w in bo.words_of(r.get("allergens")) if w.lower() not in {k.lower() for k in known}]
        tpls = sorted({m["variant_of"] for m in items.values() if m.get("variant_of")} - set(items))
        if tpls:
            for r in door.rows_in("Item", ["name", f"{bo.FIELD}_allergens"], "name", tpls):
                items.setdefault(r["name"], r)
        own = {k: v.get(f"{bo.FIELD}_allergens") for k, v in items.items()}
        # an ingredient that is a variant with none of its own carries its template's (the till would show nothing for
        # it, but the dish's allergens are still in it)
        words = {k: own.get(k) if bo.words_of(own.get(k)) else own.get(v.get("variant_of")) for k, v in items.items()}
        rows, missing = [], 0
        for name in names:
            if name not in items:
                rows.append({"item_code": name, "finding": "Not found", "detail": ""})
                continue
            tpl = bo.variant_gap(name, items, own)
            if tpl:
                rows.append({"item_code": name, "finding": "Variant with no allergens",
                             "detail": f"its template {tpl} has them: the till shows this item's own (add the field to "
                                       "Item Variant Settings, or type them here)"})
            bom = items[name].get("default_bom")
            if not (bom and bom in boms and boms[bom]["items"]):
                rows.append({"item_code": name, "finding": "No recipe to check", "detail": ""})
                parts = []
            else:
                try:
                    m, src = bo.allergens_missing(name, items, boms, words)
                    parts = sorted(bo.recipe_items(name, items, boms))
                except bo.RecipeError as e:
                    rows.append({"item_code": name, "finding": "Recipe goes round in a loop", "detail": str(e)[:140]})
                    continue
                if m:
                    missing += 1
                    rows.append({"item_code": name, "finding": "Misses an allergen of its recipe",
                                 "detail": f"{', '.join(m)} (from {', '.join(src)})"[:140]})
                elif not bo.words_of(own.get(name)):
                    rows.append({"item_code": name, "finding": "No allergens typed",
                                 "detail": "its recipe's items carry none either: the till prints nothing for it"})
            for code in [name] + parts:
                bad = bo.unknown_words(own.get(code), known)
                if bad:
                    rows.append({"item_code": code, "finding": "Not on your allergen list",
                                 "detail": f"{', '.join(bad)}: check the spelling"[:140]})
        rows = [dict(r) for r in {(r["item_code"], r["finding"], r["detail"]): r for r in rows}.values()]
        flagged = len({r["item_code"] for r in rows})
        if not known:
            rows.append({"item_code": "", "finding": "No allergen list", "detail": "no settings record holds one: "
                         "words were not checked against a list"})
        found = {"checked_by": user, "items_checked": len(names), "flagged": flagged, "lines": rows}
        if into:
            door.update(bo.dt("Allergen Check"), into, found)
        if not rows:                    # nothing to show: no record is made for it
            return bo.message(APP_NAME, f"Nothing found in {bo.n(len(names), 'item', 'items')}: every allergen of the recipes is named.",
                              refresh=bool(into))
        doc = {"name": into} if into else door.create(bo.dt("Allergen Check"), found)
        if missing:
            body = (f"{bo.n(missing, 'dish misses an allergen of its', 'dishes miss an allergen of their')} recipe. "
                    "Open the check for every finding.")
        elif flagged:
            body = f"{bo.n(flagged, 'item needs', 'items need')} a look. Open the check for every finding."
        else:
            body = "No allergen list in the settings: words were not checked against one. Open the check."
        out = bo.message(APP_NAME, body.replace("Open the check for every finding.", "The findings are below.").replace("Open the check.", "")
                         .strip() if into else body, "warning", refresh=bool(into))
        if not into:
            out["open_record"] = {"doctype": bo.dt("Allergen Check"), "name": doc.get("name")}
        return out

    # ── the call ──
    def press(self, path: str, headers, raw: bytes) -> tuple[int, dict]:
        sub = SUBS[path]
        try:
            site, secrets, door = self.caller(headers, sub)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(bo.verify(ts, sig, raw, s) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the point itself does not run
            return testcall.answer(sub)
        try:
            body = json.loads(raw)
            if sub == "issue":
                names = bo.records_of(body, bo.dt("Settings"), most=1)
            elif sub == "foodcost":
                names = bo.records_of(body, bo.dt("Food Cost"), most=1)
            elif sub == "menucheck":
                names = bo.records_of(body, bo.dt("Allergen Check"), most=1)
            else:
                names = bo.records_of(body, "Item")
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if door is None:
            return 200, _warning(NOT_SET_UP)
        try:
            if sub == "issue":
                return 200, self.issue(door, names[0])
            if sub == "foodcost":
                return 200, self.foodcost(door, names[0])
            user = str(body["context"].get("user") or "")[:140]
            return 200, self.allergen_check(door, names[0], user) if sub == "menucheck" else self.allergens(door, names, user)
        except TenantError as e:
            if e.code in (401, 403):    # the shop refused the app's user: say so
                return 200, _warning(REFUSED + (CONNECT_AGAIN if self.app else ""))
            # the shop tells the user "did not answer in time. Check the record before you try again": true, because
            # an issue may have been booked; the next press finds it by its link and books nothing twice
            return 502, {"error": str(e)}

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
        """One call: (status, answer). The web server below and the function entry both call this."""
        if method == "GET":
            return (200, {"ok": 1}) if path == "/health" else (404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return shops.handle(self.store, self.app, path, headers, raw)
        if path in SUBS:
            return self.press(path, headers, raw)
        return 404, {"error": "not found"}


def _log(log, rid: str, path: str, code: int, t0: float):
    """One line per call: never the body, the context, a secret or a signature."""
    log.write(json.dumps({"request": rid, "route": path[:40], "status": code, "ms": int((time.monotonic() - t0) * 1000)}) + "\n")
    log.flush()


def make_handler(svc: Service, log=sys.stderr):
    lock = threading.Lock()          # one shop served by one process: one press at a time (the stamp guards many)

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
                raw = self.rfile.read(n)
                with lock:
                    code, out = svc.handle("POST", self.path, self.headers, raw)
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
    one = ["PP_BASE", "PP_KEY", "PP_SECRET"] + [f"PP_SECRET_{k.upper()}" for k in SUBS.values()]
    if oneshop.many(conf):
        svc = Service(conf)
    elif all(oneshop.value(conf, k) for k in one):
        svc = Service(conf, Tenant(conf["PP_BASE"], conf["PP_KEY"], conf["PP_SECRET"]))
    else:
        raise SystemExit("set " + ", ".join(one) + " (one shop), or IVN_LIBRARY_APP with a store (many shops): the app "
                         "does not start without a way to check a press")
    srv = ThreadingHTTPServer(("0.0.0.0", int(conf.get("PP_PORT") or conf.get("PORT") or 8145)), make_handler(svc))
    print(f"s45 restaurant back office on :{srv.server_port} ({'many shops, ' + svc.app if svc.app else 'one shop'}, "
          f"prefix {bo.PREFIX})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
