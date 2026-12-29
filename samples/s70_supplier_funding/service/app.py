#!/usr/bin/env python3
"""S70 — *Promotion funding*: the service behind the Desk button *Work out* (standard library only).

    POST /spf/work      the retailer's signed press of *Work out* on one promotion funding (``desk_action/1``)
                        →  200 {"message": …, "refresh": true}
    POST /spf/send      0.5: the buyer's signed press of *Check and send* on one claim in Draft → the same answer
    POST /spf/coupon    0.7: the signed press of *Work out* on one coupon result → the same answer
    GET  /health        200 {"ok": 1, "zones": …}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

A press reads, with the app's own integration user's key (that user's rights, never the pressing user's), side by side:
the promotion (the engine's *Promotion Bonus Buys Master*) and its item and store rows; the items of its item groups;
the promotion's rows on the till's submitted sales (POS Invoice), each with the line it names, added up by the record API;
the funded items' sale lines (the till's, and the Sales Invoices the till did not make) in the promotion's dates and in as
many days before; the till's changed and cancelled orders; every other active promotion; the like promotion's funding. Then
what those leave to read: the returns of those sales, line by line, and what changed and cancelled orders take out. It writes the funding's
results and clashes in one save and, once the promotion has ended on agreed terms, the claim in Draft (made, or worked
out again while it is still a Draft). A claim sent to the supplier is never changed.

*Check and send* (0.5) does the same work-out for the claim's funding first, because goods come back, orders are cancelled
and terms change after a claim is worked out. The claim comes to the same amount: it is sent, at one press. It does not: it
stays in Draft with the new figures, and the answer says what it was and what it is now.

**A step the retailer added before *Sent*** (*Area manager checked*, 0.6): the amount is worked out in *Draft* only, and *Check and
send* sends the claim from the state the retailer's own step leads to. Another amount or other terms than the ones that were
checked: nothing is written, and the claim goes back to *Draft*. A claim moved on after *Sent* stays sent, by its mark
(``spf.finished``).

*Work out* on a **coupon result** (0.7, ``coupons.py``) reads the sales that carry the coupon in the days asked for, one line a
sale, the changed orders, what came back, the coupons the tills gave out in those days and what became of them, and writes the
result alone. No figure of it goes into a claim.

On the retailer's own promotion
(*The supplier pays*: *Nothing (our own promotion)*, since 0.2) it writes the results and clashes alone, never a claim.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user), IVN_WORK_SECRET (handed back at
    install as pp_spf:sub:work), IVN_SEND_SECRET (0.5: pp_spf:sub:send; unset, Check and send answers 401),
    IVN_COUPON_SECRET (0.7: pp_spf:sub:coupon, the same), PORT (8080)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_spf), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
SPF_PREFIX (default PP SPF; IVENDNEXT SPF for the library's app)

    python3 service/app.py service/.env.local            # the web server
On CitiXsys hosting it runs as a FUNCTION (app.json "runs": "function"; ``lambda_handler`` below): it only answers presses.

The door (``Tenant``), the press's checks and the site's day are S68's (``samples/s68_daily_flash/service/app.py``, kit
``main`` ``481fe2f0``): a defect there is a defect here — report it on the Partner Programme's board.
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
import coupons  # noqa: E402
import function  # noqa: E402
import offer  # noqa: E402
import oneshop  # noqa: E402
import result  # noqa: E402
import shops  # noqa: E402
import spf  # noqa: E402
import testcall  # noqa: E402

WORK, SEND, COUPON = "work", "send", "coupon"          # the manifest's extension_subscriptions[].key
ROUTES = {"/spf/work": WORK, "/spf/send": SEND, "/spf/coupon": COUPON}
BUDGET_S = 8.0                       # the whole press; the retailer waits 10 seconds at most, a cold start first
READ_S = 6.0                         # one read, within the budget
SAVE_S = 4.0                         # each save
SAVE_FROM = 1.5                      # seconds the saves need left: less, and nothing is written
KEEP_S = 3.0                         # 0.9: last year and who used it are given up this long before the press ends: the totals and the claim go first
READERS = 8                          # reads at once
CHUNK_BYTES = 2500                   # a long "in" list is cut by its bytes as the address carries them (a quote is three), so the
                                     # address stays under 4 KB (S62's); a list of stores beside it takes its share of them
SHAPE_BYTES = 950                    # the same for a read that names many fields (the promotion's rows with their lines)
STORES_BYTES = 1000                  # a longer list of stores is not sent: the answer is by store, and is cut here
ZONE_KEEP_S = 3600
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (its own default)
MASTER = "Promotion Bonus Buys Master"
ROW = "Transaction Promotion Bonus Buys Detail"
ITEM_FIELDS = ["name", "item_group", "valuation_rate", "item_name", "stock_uom", "is_stock_item", "has_variants", "disabled", "custom_is_weighted_item"]
# the sales the results add up: the till's (an order when it is placed, never its delivery again), and the invoices the
# till did not make (an online order's, say). The till makes two kinds: a day close's (is_consolidated), and one at each
# delivery of an order, which names the order's Sales Order as the till's order does. Only the till's sales carry the
# promotion's rows: a connector's rows on Sales Invoice carry no item, units or discount.
TILL, TILL_LINE = "POS Invoice", "POS Invoice Item"
ONLINE, ONLINE_LINE = "Sales Invoice", "Sales Invoice Item"
SOLD = [["docstatus", "=", 1], ["transaction_mode", "not in", list(spf.NOT_A_SALE)]]
INVOICED = [["docstatus", "=", 1], ["is_consolidated", "=", 0], ["is_opening", "!=", "Yes"]]     # a balance brought from an old system is no sale
# a coupon on a sale (Transaction Coupon), and one a sale gave out (Coupon Detail, the sale's custom_coupon_issue)
USED, GIVEN, LEDGER = "Transaction Coupon", "Coupon Detail", "Coupon Ledger"
# 0.8, before an offer's first day: the price for everyone (never one made for a customer, a supplier or a lot), and the
# sales whose share of tax is read (no discount on the whole sale, which lowers the amount before tax alone)
GENERAL = [["customer", "is", "not set"], ["supplier", "is", "not set"], ["batch_no", "is", "not set"]]
PRICE_FIELDS = ["item_code", "uom", "price_list_rate", "packing_unit", "valid_from", "valid_upto", "currency"]
STORE_LIST = "custom_selling_price_list"
PROMOTED_BY, PROMOTED_SHARE = "custom_mpos_funding_supplier", "custom_mpos_funding_share"      # the promotion's own Supplier Funding
WALK_IN = "custom_cash_customer"    # the account a store's sales with no customer are booked on
WHOLE_PRICE = SOLD + [["is_return", "=", 0], ["discount_amount", "=", 0]]
TAX_DAYS, TAX_FAR, TAX_SALES = 7, 90, 100   # the days whose share of tax is read; those for the goods that did not sell in them; and,
                                    # with none of the items sold, the last lines of whatever did
STOCK = "stock_qty"                 # the check counts in stock units, as the cost and the stock are kept
LATE_DAYS = 90                      # an order of a year ago changed or canceled later than this counts as it stood
PREVIOUS, TILL_ORDER = "custom_pos_recall_reference", "custom_sale_order_reference_number"
# a line's price as spf.priced_by_the_promotion reads it
PRICES = {"qty": "qty", "rate": "rate", "list_rate": "price_list_rate", "typed_rate": "custom_mpos_typed_rate",
          "rules": "pricing_rules"}
NONE_SOLD = {"rows": [], "back": {}, "during": [], "before": [], "transactions": 0, "bins": []}
NOT_SET_UP = ("Promotion funding is not set up yet: no key from this site has reached it. Ask whoever looks after "
              "iVendNext to check that the app's user has its key and to press Connect again on the app.")
REFUSED = ("Promotion funding may not read the promotion or the sales, or write the funding. Ask whoever looks after "
           "iVendNext to check the app's user and its role.")
REFUSED_COUPON = ("Promotion funding may not read the coupon, the Coupon Ledger or the sales, or write the result. Ask whoever "
                  "looks after iVendNext to check the app's user and its role.")
CONNECT_AGAIN = " Then press Connect again on the app."    # many retailers: a new key reaches the service only that way
LATE = "Your iVendNext took the press's time, so nothing was written. Press again in a minute."
LATE_COUPON = LATE + " If it happens again, ask for fewer days."
CHANGED = "Someone changed this claim meanwhile, so it was not sent. Reload the page, then press Check and send again."
MEANWHILE = "Someone changed the claim meanwhile, so nothing was written. Press Work out again."
RESULT_MEANWHILE = "Someone changed this result meanwhile, so nothing was written. Reload the page, then press Work out again."
TWICE = "Another press of Check and send came first. Reload the page to see the claim: nothing more to do if it is Sent."
STALE = "TimestampMismatchError"     # the record was saved after the service read it
BACK = "Have it sent back to Draft (a step in Actions), then press Check and send there."     # a claim at a state of the retailer's
KEEP = "If the supplier already has it, leave it as it is."       # sent and moved on before 0.6, so it has no mark
NO_STEP = ("WorkflowPermissionError", "WorkflowTransitionError")    # the retailer's own workflow does not let the app send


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
        self.at_once = threading.BoundedSemaphore(READERS)       # a press's reads side by side, however they were started

    def _open(self, method: str, url: str, what: str, body: bytes | None, timeout: float | None) -> dict:
        req = urllib.request.Request(url, data=body, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        end = time.monotonic() + (timeout or self.timeout)
        if not self.at_once.acquire(timeout=timeout or self.timeout):
            raise TenantError(f"{method} {what} -> TimeoutError")
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=max(end - time.monotonic(), 0.1)) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise TenantError(f"{method} {what} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None   # the outcome is unknown
        finally:
            self.at_once.release()

    def _data(self, method: str, path: str, body: dict | None = None, query: dict | None = None, kind=dict,
              timeout: float | None = None):
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        what = path.split("/")[0]
        try:
            data = self._open(method, url, what, json.dumps(body).encode() if body is not None else None, timeout)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"{method} {what} -> an answer with no data") from None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {what} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str, timeout: float | None = None) -> dict:
        return self._data("GET", f"{doctype}/{name}", timeout=timeout)

    def rows(self, doctype: str, fields: list, filters: list, timeout: float | None = None, group_by: str = "", most: int = 0, in_body: bool = False) -> list:
        """``in_body``: the question goes in the request's body, so no list in it is too long, and none is in an address that a log keeps
        (S79's). Each list in it is JSON text, as in an address: release 26.12.0 answers a bare one with HTTP 500."""
        query = {"fields": fields, "filters": filters, "limit_page_length": most}
        if group_by:
            query["group_by"] = group_by
        asked = {"body": {k: json.dumps(v) if isinstance(v, list) else v for k, v in query.items()}} if in_body else {"query": query}
        return [r for r in self._data("GET", doctype, kind=list, timeout=timeout, **asked) if isinstance(r, dict)]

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


def sent(values: list) -> int:
    """The bytes a list takes in an address."""
    return len(urllib.parse.quote_plus(json.dumps(values)))


def chunks(values: list, size: int = CHUNK_BYTES, beside: list | None = None) -> list:
    """``values`` cut into lists that take at most ``size`` bytes in an address, less those of the list ``beside`` (never empty:
    one empty list for none)."""
    size -= sent(beside) if beside else 0
    out, cur, n = [], [], 6
    for v in values:
        w = sent([v]) - 2
        if cur and n + w > size:
            out.append(cur)
            cur, n = [], 6
        cur.append(v)
        n += w
    return out + [cur] if cur or not out else out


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

    def sooner(self, by: float) -> Clock:
        """A clock for what the press can do without: it ends ``by`` seconds before this one."""
        c = Clock(None, self.most, self.clock)
        c.end = self.end - by if self.end is not None else None
        return c

    def rest(self) -> float:
        return float("inf") if self.end is None else self.end - self.clock()


def _c(doctype: str, field: str) -> str:
    return f"`tab{doctype}`.{field}"


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("SPF_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but SPF_PREFIX is not (IVENDNEXT SPF for the App library's app)")
        spf.use_prefix(prefix or "PP SPF")
        coupons.use_prefix(prefix or "PP SPF")
        self.tenants, self.now, self.clock = tenants, now, clock
        self._zones: dict = {}
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_WORK_SECRET"])
            self.site = _host(one["IVN_SHOP_URL"])
            self.secrets = {WORK: one["IVN_WORK_SECRET"], SEND: oneshop.value(conf, "IVN_SEND_SECRET"),
                            COUPON: oneshop.value(conf, "IVN_COUPON_SECRET")}
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])

    def retailer(self, site, sub: str = WORK, store=None) -> tuple[str, list[bytes], object | None]:
        """(the retailer's site, the secrets its press of ``sub`` may be signed with, newest first, its door: None until
        it handed over a user's key). A site the service does not know has no secrets, and an unset secret signs nothing."""
        if not self.app:
            mine = [self.secrets[sub].encode()] if self.secrets[sub] else []
            return (self.site, mine, self.tenant) if site == self.site else ("", [], None)
        site = shops.site_of(site)
        record = (store or self.store).get(site) if site else None
        secrets = shops.secrets_for(record, f"{self.app}:sub:{sub}")
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        door = self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None
        return site or "", secrets, door

    def site_now(self, door, site: str, t: Clock) -> datetime.datetime:
        """The site's own date and time, from its time zone (System Settings, which the app's role may read)."""
        kept = self._zones.get(site)
        if kept and self.clock() - kept[0] < ZONE_KEEP_S:
            zone = kept[1]
        else:
            name = (door.doc("System Settings", "System Settings", timeout=t.left()) or {}).get("time_zone")
            zone = zone_of(name or SITE_DEFAULT_ZONE)
            self._zones[site] = (self.clock(), zone)
        return datetime.datetime.fromtimestamp(self.now(), zone)

    @staticmethod
    def together(calls: list) -> list:
        """Each call's answer, in order, the calls made side by side; the first failure is raised."""
        if not calls:
            return []
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(READERS, len(calls))) as pool:
            return list(pool.map(lambda f: f(), calls))

    # ---- the reads -------------------------------------------------------------------------------------------------

    def promotion(self, door, name: str, t: Clock) -> dict:
        """The promotion: the master's own record carries its item rows (both sides) and its store rows."""
        master = door.doc(MASTER, name, timeout=t.left())
        rows = [r for k in ("table_buy_items", "table_get_items") for r in master.get(k) or [] if isinstance(r, dict)]
        return {"master": master, "rows": rows,
                "stores": [r for r in master.get("table_applicable_source") or [] if isinstance(r, dict)]}

    def groups(self, door, groups: list, items: list, t: Clock) -> dict:
        """{item: its Item row (``item_group``, ``valuation_rate``)} of the items under the promotion's groups and of the
        funding's own items."""
        calls = [lambda c=c: door.rows("Item", ITEM_FIELDS, [["item_group", "in", c]], timeout=t.left())
                 for c in chunks(sorted(groups))] if groups else []
        calls += [lambda c=c: door.rows("Item", ITEM_FIELDS, [["name", "in", c]], timeout=t.left())
                  for c in chunks(sorted(items))] if items else []
        return {r["name"]: r for rows in self.together(calls) for r in rows if r.get("name")}

    def given(self, door, promo: dict, upto: datetime.date, t: Clock) -> set:
        """The items the till gave the promotion on in its days, whatever the promotion holds now (0.11)."""
        item = _c(ROW, "item_code")
        return {spf._text(r.get("item")) for r in door.rows(
            TILL, [f"{item} as item"], SOLD + [["is_return", "=", 0], [ROW, "promotion_name", "=", promo["name"]]]
            + self.days((promo["start"], min(promo["end"], upto))), timeout=t.left(), group_by=item)} - {""}

    def notes(self, door, name: str, got: dict, promo: dict, items: list, terms: dict, stores: list, t: Clock) -> dict:
        """What to settle before the claim goes (``spf.notes_of``): the goods back with no sale named, and who else bills this promotion."""
        store = _c(TILL, "set_warehouse")       # the till's own store: a returned line may go to a store for returns
        fundings, *loose = self.together([
            lambda: door.rows(spf.FUNDING, ["name", "supplier", "basis", "status", f"{_c(spf.FUNDED_ITEM, 'item')} as item"],
                              [["promotion", "=", promo["name"]]], timeout=t.left())]
            + [lambda c=c: door.rows(TILL, [f"{store} as store", f"sum({_c(TILL_LINE, 'qty')}) as units"],
                                     SOLD + [["is_return", "=", 0], [TILL_LINE, "qty", "<", 0], [TILL_LINE, "item_code", "in", c]]
                                     + self.days((promo["start"], promo["end"])), timeout=t.left(), group_by=store) for c in chunks(items) if terms["basis"] != spf.FIXED])     # a fixed sum does not change with returns
        own = got["master"].get(PROMOTED_BY) if spf._num(got["master"].get(PROMOTED_SHARE)) > 0 else ""
        return spf.notes_of([r for rows in loose for r in rows], fundings, name, terms["items"], stores, spf._text(own))

    def changes(self, door, since: datetime.date, t: Clock, until: datetime.date | None = None) -> list:
        """The till's orders that replace another (a change books a new order naming the old one), since ``since``."""
        return door.rows(TILL, ["name", f"{PREVIOUS} as previous", "posting_date as day"],
                         [["docstatus", "=", 1], ["is_return", "=", 0], ["transaction_mode", "=", "Order"],
                          [PREVIOUS, "is", "set"]] + self.since(since, until), timeout=t.left())

    @classmethod
    def since(cls, first: datetime.date, last: datetime.date | None = None) -> list:
        return cls.days((first, last)) if last else [["posting_date", ">=", first.isoformat()]]

    @staticmethod
    def days(window: tuple) -> list:
        """The sales of some days. *Between* and never a *from* with a *to*: the site's database cannot use its index of dates for the
        *to*, so a week of a year ago read every sale since (12 s a read among a million sales; so, under one)."""
        return [["posting_date", "between", [window[0].isoformat(), window[1].isoformat()]]]

    def sold(self, door, promo: dict, items: list, goods: list, stores: list, t: Clock, upto: datetime.date, changes: list) -> dict:
        """Every answer the work-out needs about the sales: one round of reads side by side, each sale by its day, then
        the few sales that round names, read line by line: the replaced and cancelled orders, which are taken out, the
        orders changed after the end, which are put in (``spf.put_right``), and the sales returned. The promotion's rows and what
        came back are read for ``items``, the claim's; the sales for ``goods``, the results' (``offer.goods_of``)."""
        during = (promo["start"], min(promo["end"], upto))
        before = spf.window_before(*during)
        near, days = self.near(stores), self.days

        def shapes(chunk):                  # the promotion's rows, each beside the lines of its sale (spf.sums_of)
            f = [(_c(ROW, "store"), "store"), (_c(ROW, "item_code"), "item"), (_c(ROW, "item_row_reference"), "line"),
                 (_c(ROW, "quantity"), "units"), (_c(ROW, "discount_amount"), "discount"), (_c(TILL_LINE, "idx"), "idx"),
                 (_c(TILL_LINE, "item_code"), "line_item")] + [(_c(TILL_LINE, f), k) for k, f in PRICES.items()]
            return lambda: door.rows(TILL, [f"{x} as {k}" for x, k in f] + [f"count({_c(TILL, 'name')}) as n"],
                                     SOLD + [["is_return", "=", 0], [ROW, "promotion_name", "=", promo["name"]],
                                             [TILL_LINE, "item_code", "in", chunk]] + days(during),
                                     timeout=t.left(), group_by=", ".join(x for x, _k in f))

        def lines(doctype, line, base, chunk, window, count=False):
            return self.lines(door, doctype, line, base, chunk, window, near, stores, t, count)

        calls = [("shapes", shapes(chunk)) for chunk in chunks(items, SHAPE_BYTES)]
        for chunk in chunks(goods, beside=near):
            for dt, line, base in ((TILL, TILL_LINE, SOLD), (ONLINE, ONLINE_LINE, INVOICED)):
                calls += [("during", lines(dt, line, base, chunk, during)), ("before", lines(dt, line, base, chunk, before)),
                          ("transactions", lines(dt, line, base, chunk, during, count=True))]
            f = [["item_code", "in", chunk]] + ([["warehouse", "in", near]] if near else [])
            calls.append(("bins", lambda f=f: door.rows(      # the cost of a unit: each store's own valuation rate
                "Bin", ["item_code", "warehouse", "valuation_rate"], f, timeout=t.left())))
        for chunk in chunks(items, beside=near):
            # the till's returns since the promotion began, line by line (a few); its cancelled orders are returns too
            calls.append(("returns", lambda c=chunk: door.rows(
                TILL, ["name", "return_against", f"{_c(TILL_LINE, 'pos_invoice_item')} as source_line",
                       f"{_c(TILL_LINE, 'qty')} as qty"],
                [["docstatus", "=", 1], ["is_return", "=", 1], ["posting_date", ">=", promo["start"].isoformat()],
                 ["return_against", "is", "set"], [TILL_LINE, "item_code", "in", c]], timeout=t.left())))
            calls.append(("cancels", self.cancels(door, chunk, before[0], t)))
        calls += [("placed", f) for f in self.placed(door, changes, during, t)]
        out: dict = {k: [] for k in ("shapes", "during", "before", "returns", "cancels", "bins", "placed", "transactions")}
        for (kind, _f), answer in zip(calls, self.together([f for _kind, f in calls])):
            out[kind] += answer
        if stores and not near:
            for k in ("during", "before", "transactions"):
                out[k] = [r for r in out[k] if r.get("store") in stores]

        moved = spf.order_changes(changes, {r.get("name"): r.get("day") for r in out["placed"]}, during, before)
        named = {*moved["out"], *moved["during"], *moved["before"], *(r.get("return_against") for r in out["returns"]),
                 *(r.get(k) for r in out["cancels"] for k in ("name", "sale"))} - {None, ""}
        orders = {r.get("sales_order") for k in ("during", "before", "transactions") for r in out[k]} - {None, ""}
        detail, rows, tills = self.named_sales(door, promo["name"], sorted(named), sorted(orders), t)
        # the Sales Invoice a till's delivery made is the order again, whenever the order was placed
        for k in ("during", "before", "transactions"):
            out[k] = [r for r in out[k] if not r.get("sales_order") or r["sales_order"] not in tills]

        def settle(mine):                   # the canceled orders as far as these items go, and what they and the changed ones put right
            gone = spf.cancelled_orders(out["cancels"], [{"name": x.get("parent"), "item": x.get("item"), "units": x.get("qty")}
                                                         for x in detail if x.get("item") in mine and not spf._num(x.get("is_return"))])
            return gone, spf.put_right(detail, rows, gone | set(moved["out"]), {k: set(moved[k]) - gone for k in ("during", "before")},
                                       during, before, mine, stores)
        (gone, claimed), (_gone, right) = settle(items), settle(goods)
        gone_or_replaced = gone | set(moved["out"])
        out["shapes"] += claimed["shapes"]
        for k in ("during", "before"):
            out[k] += right[k]
        # a list of more than about a hundred items is read in parts: a sale with items in two parts is counted in each
        out["transactions"] = sum(int(spf._num(r.get("transactions"))) for r in out["transactions"]) + right["transactions"]
        out["rows"] = spf.sums_of(out["shapes"])
        # what the returns brought back, of the sales the claim counts
        counted = [x for x in detail if x.get("parent") not in gone_or_replaced and (
            x.get("parent") in moved["during"] or during[0] <= (spf._date(x.get("day")) or datetime.date.min) <= during[1])]
        out["back"] = spf.returned(out["returns"], counted, rows, promo["name"])
        out["not_counted"] = result.not_counted(rows, gone, set(moved["out"]), changes, {r.get("name"): r.get("day") for r in out["placed"]}, set(moved["during"]), during)
        return out

    @staticmethod
    def near(stores: list) -> list:
        """The stores to ask for by name, or none where their list is too long for an address: the answer is then cut here."""
        return stores if sent(stores) <= STORES_BYTES else []

    def lines(self, door, doctype, line, base, chunk, window, near, stores, t: Clock, count=False, qty="qty"):
        """The items' lines on the sales of some days, returns taken off, added up by item and store; or how many sales. ``qty``:
        the units as sold, or ``stock_qty`` (a box of six is six), which each row carries beside them: the cost is counted in it."""
        f = base + [[line, "item_code", "in", chunk]] + self.days(window) + ([[line, "warehouse", "in", near]] if near else [])
        by = {"sales_order": _c(line, "sales_order")} if doctype == ONLINE else {}
        if count:                       # the sales with a funded item (not the returns): one count
            by = {**by, **({"store": _c(line, "warehouse")} if stores and not near else {})}
            return lambda: door.rows(doctype, [f"count(distinct {_c(doctype, 'name')}) as transactions"]
                                     + [f"{x} as {k}" for k, x in by.items()], f + [["is_return", "=", 0]],
                                     timeout=t.left(), group_by=", ".join(by.values()))
        by = {"item": _c(line, "item_code"), "store": _c(line, "warehouse"), **by}
        return lambda: door.rows(doctype, [f"{x} as {k}" for k, x in by.items()]
                                 + [f"sum({_c(line, qty)}) as units", f"sum({_c(line, STOCK)}) as stock", f"sum({_c(line, 'base_net_amount')}) as sales"],
                                 f, timeout=t.left(), group_by=", ".join(by.values()))

    def cancels(self, door, chunk, since: datetime.date, t: Clock, until: datetime.date | None = None, qty="qty"):
        """The till's canceled orders of the items: the returns that cancel them, line by line (a few)."""
        return lambda: door.rows(
            TILL, ["name", "return_against as sale", f"{_c(TILL_LINE, 'item_code')} as item", f"{_c(TILL_LINE, qty)} as units"],
            [["docstatus", "=", 1], ["is_return", "=", 1], ["transaction_mode", "=", "Order"],
             ["return_against", "is", "set"], [TILL_LINE, "item_code", "in", chunk]] + self.since(since, until), timeout=t.left())

    @staticmethod
    def placed(door, changes: list, during: tuple, t: Clock) -> list:
        """The day an order was first placed, where its last change came after ``during`` ended (an order made from a quotation
        names the quotation the same way: that is no order, and its day is not read)."""
        late = sorted({c.get("previous") for c in changes if (spf._date(c.get("day")) or during[0]) > during[1]}
                      - {c.get("name") for c in changes})
        return [lambda c=c: door.rows(TILL, ["name", "posting_date as day"], [["transaction_mode", "=", "Order"], ["name", "in", c]],
                                      timeout=t.left()) for c in chunks(late) if c]

    def named_sales(self, door, promo: str, names: list, orders: list, t: Clock, qty="qty") -> tuple[list, list, set]:
        """(the lines of the till's sales ``names``, the promotion's rows on them, which of the Sales Orders ``orders``
        are the till's own orders), read side by side."""
        fields = {"day": "posting_date", "is_return": "is_return", "parent": _c(TILL_LINE, "parent"),
                  "name": _c(TILL_LINE, "name"), "idx": _c(TILL_LINE, "idx"), "item": _c(TILL_LINE, "item_code"),
                  "store": _c(TILL_LINE, "warehouse"), "sales": _c(TILL_LINE, "base_net_amount"), "stock": _c(TILL_LINE, STOCK),
                  **{k: _c(TILL_LINE, f) for k, f in {**PRICES, "qty": qty}.items()}}
        row = {"parent": "parent", "line": "item_row_reference", "promotion": "promotion_name", "store": "store",
               "item": "item_code", "units": "quantity", "discount": "discount_amount"}
        calls: list = []
        for chunk in chunks(names) if names else []:
            calls += [("lines", lambda c=chunk: door.rows(TILL, [f"{x} as {k}" for k, x in fields.items()],
                                                          SOLD + [["name", "in", c]], timeout=t.left()))]
            calls += [("rows", lambda c=chunk: door.rows(TILL, [f"{_c(ROW, x)} as {k}" for k, x in row.items()],
                                                         [["name", "in", c], [ROW, "promotion_name", "=", promo]],
                                                         timeout=t.left()))] if promo else []
        calls += [("tills", lambda c=c: door.rows(TILL, [f"{TILL_ORDER} as sales_order"], [[TILL_ORDER, "in", c]],
                                                  timeout=t.left())) for c in chunks(orders) if c]
        out: dict = {"lines": [], "rows": [], "tills": []}
        for (kind, _f), answer in zip(calls, self.together([f for _kind, f in calls])):
            out[kind] += answer
        return out["lines"], out["rows"], {r.get("sales_order") for r in out["tills"]}

    def others(self, door, t: Clock) -> list:
        """Every active promotion with its items, groups and stores: the clash list's candidates."""
        def side(table, fields):
            return lambda: door.rows(MASTER, ["name"] + [f"{_c(table, f)} as {f}" for f in fields],
                                     [["active", "=", 1]], timeout=t.left())
        masters, buy, get, at = self.together([
            lambda: door.rows(MASTER, ["name", "description", "has_valid_date", "start_date", "end_date"],
                              [["active", "=", 1]], timeout=t.left()),
            side("Promotion Buy Side", ["source_type", "source_key"]),
            side("Promotion Get Side", ["source_type", "source_key"]),
            side("Promotion Applicability Detail", ["source_type", "source"]),
        ])
        by: dict = {}
        for r in buy + get:
            by.setdefault(r.get("name"), {"rows": [], "stores": []})["rows"].append(r)
        for r in at:
            by.setdefault(r.get("name"), {"rows": [], "stores": []})["stores"].append(r)
        out = []
        for m in masters:
            dated = m.get("has_valid_date") in (1, "1", True)
            items, groups = spf.sides(by.get(m["name"], {}).get("rows", []))
            out.append({"name": m["name"], "title": m.get("description") or m["name"],
                        "start": spf._date(m.get("start_date")) if dated else None,
                        "end": spf._date(m.get("end_date")) if dated else None,
                        "items": sorted(items), "groups": sorted(groups),
                        "stores": spf.stores_of(by.get(m["name"], {}).get("stores", []))})
        return out

    @staticmethod
    def currencies(door, companies: list, stores: list, t: Clock) -> dict:
        """{store: the currency its company keeps}, read only on a site whose companies keep more than one; else the site's
        one currency ("" when it names none) for each store, or under "" for no store."""
        by_company = {r.get("name"): r.get("default_currency") for r in companies if r.get("default_currency")}
        if len(set(by_company.values())) <= 1:
            return dict.fromkeys(stores or [""], next(iter(by_company.values()), ""))
        at = [w for c in chunks(stores) if c for w in door.rows("Warehouse", ["name", "company"], [["name", "in", c]], timeout=t.left())]
        return {w.get("name"): by_company[w.get("company")] for w in at if w.get("company") in by_company}

    # ---- before an offer's first day (0.8, offer.py) ------------------------------------------------------------------

    def units_in(self, door, items: list, stores: list, window: tuple, t: Clock, qty: str = STOCK) -> dict:
        """{(item, store): stock units} of the items sold in the days ``window`` at ``stores`` (none: every store), by the results' own
        rule: each order once, as it was last changed, a canceled one not at all, returns taken off. ``qty``: ``qty`` for the units as sold."""
        until, near, away = window[1] + datetime.timedelta(days=LATE_DAYS), self.near(stores), spf.window_before(*window)
        changes = self.changes(door, window[0], t, until)
        calls = [("sums", self.lines(door, dt, line, base, chunk, window, near, stores, t, qty=qty)) for chunk in chunks(items, beside=near)
                 for dt, line, base in ((TILL, TILL_LINE, SOLD), (ONLINE, ONLINE_LINE, INVOICED))]
        calls += [("cancels", self.cancels(door, chunk, window[0], t, until, qty)) for chunk in chunks(items)]
        calls += [("placed", f) for f in self.placed(door, changes, window, t)]
        out: dict = {"sums": [], "cancels": [], "placed": []}
        for (kind, _f), answer in zip(calls, self.together([f for _kind, f in calls])):
            out[kind] += answer
        moved = spf.order_changes(changes, {r.get("name"): r.get("day") for r in out["placed"]}, window, away)
        named = {*moved["out"], *moved["during"], *(r.get(k) for r in out["cancels"] for k in ("name", "sale"))} - {None, ""}
        orders = {r.get("sales_order") for r in out["sums"]} - {None, ""}
        detail, _rows, tills = self.named_sales(door, "", sorted(named), sorted(orders), t, qty)
        gone = spf.cancelled_orders(out["cancels"], [{"name": x.get("parent"), "item": x.get("item"), "units": x.get("qty")}
                                                     for x in detail if not spf._num(x.get("is_return"))])
        right = spf.put_right(detail, [], gone | set(moved["out"]), {"during": set(moved["during"]) - gone, "before": set()},
                              window, away, items, stores)
        units: dict = {}
        for r in [r for r in out["sums"] if not r.get("sales_order") or r["sales_order"] not in tills] + right["during"]:
            if not stores or r.get("store") in stores:
                units[r.get("item"), r.get("store")] = units.get((r.get("item"), r.get("store")), 0.0) + spf._num(r.get("units"))
        return units

    def offers_then(self, door, promo: str, items: list, near: list, window: tuple, t: Clock) -> list:
        """The other promotions that the items sold on in the days ``window``."""
        got = self.together([lambda c=c: door.rows(
            TILL, [f"{_c(ROW, 'promotion_name')} as promotion"], SOLD + [["is_return", "=", 0], [ROW, "item_code", "in", c]] + self.days(window)
            + ([[ROW, "store", "in", near]] if near else []), timeout=t.left(), group_by=_c(ROW, "promotion_name")) for c in chunks(items, beside=near)])
        return sorted({spf._text(r.get("promotion")) for rows in got for r in rows} - {"", promo})

    def like_units(self, door, name: str, today: datetime.date, t: Clock) -> dict | None:
        """The last like promotion's units by item and store: what its own *Units sold* adds up."""
        if not name:
            return None
        doc = door.doc(spf.FUNDING, name, timeout=t.left())
        got = self.promotion(door, doc.get("promotion") or "", t)
        promo = spf.promotion_of(got["master"], today)
        if isinstance(promo, str) or promo["start"] > today:
            return {"units": {}, "words": f"{doc.get('promotion')}: it has not run"}
        named, groups = spf.sides(got["rows"])
        own = [r.get("item") for r in doc.get("items") or [] if isinstance(r, dict) and r.get("item")]
        rows = self.groups(door, sorted(groups), sorted(named | set(own)), t)
        group_items = {k: r.get("item_group") or "" for k, r in rows.items()}
        items = offer.goods_of(offer.offer_of(got["master"]), spf.promoted_items(got["rows"], group_items, own), group_items)
        window = (promo["start"], min(promo["end"], today))
        days = (window[1] - window[0]).days + 1
        return {"units": self.units_in(door, items, spf.stores_of(got["stores"]), window, t) if items else {},
                "words": f"{promo['title']}: {window[0]} to {window[1]}, {days} day{'' if days == 1 else 's'}"[:140]}

    def tax_reads(self, door, items: list, stores: list, windows: list, t: Clock) -> list:
        """For each of ``windows`` what the items sold for, with and without tax, by item and store (``offer.shares_of``), and the price
        list the till took."""
        near = self.near(stores)
        by = {"item": _c(TILL_LINE, "item_code"), "store": _c(TILL_LINE, "warehouse"), "plist": _c(TILL, "selling_price_list")}
        pairs = [(w, c) for w in windows for c in chunks(items, beside=near)]
        got = self.together([lambda w=w, c=c: door.rows(
            TILL, [f"{x} as {k}" for k, x in by.items()] + [f"sum({_c(TILL_LINE, 'base_net_amount')}) as net", f"sum({_c(TILL_LINE, 'base_amount')}) as gross",
                                                                 f"count({_c(TILL_LINE, 'name')}) as lines"],
            WHOLE_PRICE + [[TILL_LINE, "item_code", "in", c]] + self.days(w) + ([[TILL_LINE, "warehouse", "in", near]] if near else []),
            timeout=t.left(), group_by=", ".join(by.values())) for w, c in pairs])
        return [[r for (w, _c2), rows in zip(pairs, got) if w == window for r in rows if not stores or r.get("store") in stores] for window in windows]

    def before_start(self, door, doc: dict, terms: dict, promo: dict, got: dict, item_rows: dict, items: list, stores: list,
                     today: datetime.date, currency: str, t: Clock) -> dict:
        """The check's fields for an offer whose first day is still to come."""
        deal, first = offer.offer_of(got["master"]), promo["start"].isoformat()
        year, now = offer.last_year(promo["start"], promo["end"]), offer.lately(promo["start"], promo["end"], today)
        near = self.near(stores)
        # a fixed price is shared over every item it buys, the ones this funding does not list too
        beside = {spf._text(r.get("source_key")) for r in deal["get"] if spf._text(r.get("source_type")) == "Item"} if deal["fixed"] is not None else set()
        priced = sorted(set(items) | beside)
        units = {(spf._text(r.get("source_key")), spf._text(r.get("uom"))) for r in deal["buy"] + deal["get"] if spf._text(r.get("uom"))}
        others = sorted({i for i, u in units if i in item_rows and u != item_rows[i].get("stock_uom")})
        size = "`tabUOM Conversion Detail`"
        sold_then, like, taxes, bins, sizes, on_offer = self.together([
            lambda: self.units_in(door, items, stores, year, t),
            lambda: self.like_units(door, doc.get("like_funding") or "", today, t),
            lambda: self.tax_reads(door, items, stores, [(today - datetime.timedelta(days=TAX_DAYS), today), year], t),
            lambda: [r for rows in self.together([lambda c=c: door.rows(
                "Bin", ["item_code", "warehouse", "valuation_rate", "actual_qty", "ordered_qty"],
                [["item_code", "in", c]] + ([["warehouse", "in", near]] if near else []), timeout=t.left()) for c in chunks(items, beside=near)]) for r in rows],
            lambda: [r for rows in self.together([lambda c=c: door.rows(
                "Item", ["name", f"{size}.uom as uom", f"{size}.conversion_factor as size"], [["name", "in", c]], timeout=t.left())
                for c in chunks(others) if c]) for r in rows],
            lambda: self.offers_then(door, promo["name"], items, near, year, t)])
        fresh, opened = offer.new_of(sold_then, items, stores)          # goods and stores with no sales a year ago: the last days
        share = offer.shares_of(*taxes)
        far = [i for i in items if any(taxes) and not share(i, "")]     # goods that did not sell in those days, where rates differ
        *parts, older = self.together([lambda: self.units_in(door, fresh, stores, now, t) if fresh else {},
                                       lambda: self.units_in(door, items, opened, now, t) if opened else {},
                                       lambda: self.tax_reads(door, far, stores, [(today - datetime.timedelta(days=TAX_FAR), today)], t) if far else []])
        taxes += older
        sold, a_year_ago, since = offer.days_of(sold_then, {**parts[0], **parts[1]}, items)
        # no list of stores is every store: the ones that sold any of it, never a warehouse no till sells from
        at = stores or sorted({s for by in (sold, (like or {}).get("units") or {}) for _i, s in by if s}
                              | {r.get("store") for rows in taxes for r in rows if r.get("store")})
        homes = [w for rows in self.together([lambda c=c: door.rows("Warehouse", ["name", STORE_LIST], [["name", "in", c]], timeout=t.left())
                                              for c in chunks(at) if c]) for w in rows]
        lists = {w.get("name"): w.get(STORE_LIST) or "" for w in homes}
        for rows in taxes:                  # a store that names no list: the one its till sold from most
            most: dict = {}
            for r in rows:
                most.setdefault(r.get("store"), {}).setdefault(r.get("plist") or "", 0.0)
                most[r.get("store")][r.get("plist") or ""] += spf._num(r.get("gross"))
            for s, by in most.items():
                lists[s] = lists.get(s) or max(sorted(by), key=lambda p: by[p])
        wanted = [(p, c) for p in sorted(set(lists.values()) - {""}) for c in chunks(priced)]
        calls = [lambda p=p, c=c: door.rows("Item Price", PRICE_FIELDS, [["price_list", "=", p], ["item_code", "in", c], *GENERAL], timeout=t.left())
                 for p, c in wanted]
        if not any(taxes):                  # none of them ever sold: the share of tax of whatever these stores sold last
            calls.append(lambda: door.rows(TILL, [f"{_c(TILL_LINE, 'item_code')} as item", f"{_c(TILL_LINE, 'base_net_amount')} as net",
                                                  f"{_c(TILL_LINE, 'base_amount')} as gross"], WHOLE_PRICE + self.days((today - datetime.timedelta(days=TAX_DAYS), today))
                                           + ([[TILL_LINE, "warehouse", "in", near]] if near else []), timeout=t.left(), most=TAX_SALES))
        answers = self.together(calls)
        prices: dict = {}
        for (p, _c2), rows in zip(wanted, answers):
            for r in rows:
                prices.setdefault((p, r.get("item_code")), []).append(r)
        check = offer.check_of(deal, terms, {i: item_rows[i] for i in priced if i in item_rows}, at, prices, lists,
                               {(r.get("name"), r.get("uom")): spf._num(r.get("size")) for r in sizes if spf._num(r.get("size")) > 0},
                               offer.shares_of(*taxes, *answers[len(wanted):]), spf.costs_of(bins, [item_rows[i] for i in items if i in item_rows]),
                               {(b.get("item_code"), b.get("warehouse")): (spf._num(b.get("actual_qty")), spf._num(b.get("ordered_qty"))) for b in bins},
                               sold, (like or {}).get("units"), first, currency, items)
        names = on_offer if a_year_ago else []
        return {**{k: v for k, v in check.items() if k != "_"}, "check_days": offer.days_words(year, now, a_year_ago, since),
                "check_summary": offer.summary_of(check, a_year_ago, names, currency), "_says": offer.answer_of(check, currency),
                "check_like": like["words"] if like else "None is named: choose the Last like promotion to see its units by store"}

    # ---- after the offer (0.9, result.py) ------------------------------------------------------------------------------

    @staticmethod
    def tried(read):
        """What ``read`` gives, or None where the site did not answer in time: the totals and the claim never wait on it."""
        try:
            return read()
        except TenantError as e:
            print(json.dumps({"left_out": str(e)[:200]}), flush=True)
            return None

    def a_year_ago(self, door, promo: dict, items: list, stores: list, upto: datetime.date, t: Clock) -> dict:
        """The same weekdays last year: the units as sold, by item and store, and the other promotions they sold on."""
        window = offer.last_year(promo["start"], min(promo["end"], upto))
        units, others = self.together([lambda: self.units_in(door, items, stores, window, t, "qty"),
                                       lambda: self.offers_then(door, promo["name"], items, self.near(stores), window, t)])
        return {"window": window, "units": units, "others": others}

    def used_by(self, door, promo: dict, items: list, stores: list, upto: datetime.date, not_counted: list, t: Clock) -> dict:
        """The till's sales that the promotion gave something on, and their customers, both counted by the retailer's site: the answers are
        numbers by store, never a name. ``items``: the funding's own, where it lists any. The stores' walk-in accounts (*Cash Customer* on
        the Warehouse, a setting) are nobody."""
        walk_ins = sorted({spf._text(w.get(WALK_IN)) for w in door.rows("Warehouse", [WALK_IN], [[WALK_IN, "is", "set"]], timeout=t.left(), group_by=WALK_IN)} - {""})
        mine = SOLD + [["is_return", "=", 0], [ROW, "promotion_name", "=", promo["name"]]] + self.days((promo["start"], min(promo["end"], upto)))
        mine += ([[ROW, "item_code", "in", items]] if items else []) + ([[ROW, "store", "in", stores]] if stores else [])
        mine += [["name", "not in", not_counted]] if not_counted else []
        named = mine + ([["customer", "not in", walk_ins]] if walk_ins else [])
        store, sales, people = _c(ROW, "store"), f"count(distinct {_c(TILL, 'name')}) as sales", f"count(distinct {_c(TILL, 'customer')}) as customers"
        return result.used(*self.together([
            lambda: door.rows(TILL, [f"{store} as store", sales], mine, timeout=t.left(), group_by=store, in_body=True),
            lambda: door.rows(TILL, [f"{store} as store", people], named, timeout=t.left(), group_by=store, in_body=True),
            lambda: door.rows(TILL, [sales, people], named, timeout=t.left(), in_body=True)]))

    # ---- one work-out ----------------------------------------------------------------------------------------------

    def work_out(self, door, site: str, name: str, t: Clock, send: dict | None = None) -> tuple[str, str]:
        """(what happened, its level): the funding's results written, the claim made or worked out again, or why not.
        ``send``: the claim in Draft whose *Check and send* was pressed (``send_claim``)."""
        doc = door.doc(spf.FUNDING, name, timeout=t.left())
        terms = spf.terms_of(doc)
        if isinstance(terms, str):
            return terms, "warning"
        today = self.site_now(door, site, t).date()
        got = self.promotion(door, terms["promotion"], t)
        promo = spf.promotion_of(got["master"], today)
        if isinstance(promo, str):
            return promo, "warning"
        _items, groups = spf.sides(got["rows"])
        since = spf.window_before(promo["start"], min(promo["end"], today))[0]
        early = promo["start"] > today          # its first day is still to come: nothing sold on it, and (0.8) the check instead
        item_rows, changes, given = self.together([
            lambda: self.groups(door, sorted(groups), sorted(_items | set(terms["items"])), t),
            lambda: self.changes(door, since, t),
            lambda: set() if early else self.given(door, promo, today, t)])
        group_items = {k: r.get("item_group") or "" for k, r in item_rows.items()}
        on_it = spf.promoted_items(got["rows"], group_items, terms["items"])
        # 0.11: an item taken off the promotion, or moved out of its group, since the till gave it stays in the claim
        left = (given & set(terms["items"]) if terms["items"] else given) - set(on_it)
        items = sorted(set(on_it) | left)
        if left - set(item_rows):
            item_rows.update(self.groups(door, [], sorted(left - set(item_rows)), t))
        if not items:
            return (f"{name}: none of the funding's items is on the promotion {promo['name']}. Check the items, then "
                    "press again.", "warning")
        goods = offer.goods_of(offer.offer_of(got["master"]), on_it or items, group_items)      # the results' items; the claim keeps them all
        stores = spf.stores_of(got["stores"])
        ended, agreed = promo["ended"], doc.get("status") in (spf.AGREED_TERMS, spf.ENDED)
        more = "units_last_year" in doc         # 0.9: a site not yet updated has no place for the rest, so nothing of it is asked for
        spare = t.sooner(KEEP_S)
        sold, others, like, companies, year, notes = self.together([
            lambda: dict(NONE_SOLD) if early else self.sold(door, promo, items, goods, stores, t, today, changes),
            lambda: self.others(door, t),
            lambda: door.doc(spf.FUNDING, doc["like_funding"], timeout=t.left()) if doc.get("like_funding") else None,
            lambda: door.rows("Company", ["name", "default_currency"], [], timeout=t.left()),
            lambda: self.tried(lambda: self.a_year_ago(door, promo, goods, stores, today, spare)) if more and not early else None,
            lambda: self.notes(door, name, got, promo, items, terms, stores, t) if ended and agreed and terms["basis"] != spf.OWN else {},
        ])
        claim = spf.claim_of(terms, sold["rows"], sold["back"], items)
        kept = set(self.currencies(door, companies, stores, t).values())
        if len(kept) != 1:
            return (f"{name}: the promotion's stores keep more than one currency, so its figures cannot be added "
                    "up. Give each currency's stores a promotion of their own, then press again.", "warning")
        currency = kept.pop()
        costs = spf.costs_of(sold["bins"], [item_rows[i] for i in items if i in item_rows])
        out = set(items) - set(goods)          # what the offer left out: units of it that the claim holds sold on the offer before that
        paid = spf.claim_of(terms, sold["rows"], sold["back"], goods)["claim_amount"] if out else None
        res = spf.results_of(sold["during"], sold["before"], sold["transactions"], costs, claim, like, paid)
        gave = sum(x["units"] for x in claim["lines"] if x["item"] in out)
        clashes = spf.clashes_of(promo, goods, group_items, stores, others)
        after = result.not_yet(offer.NOT_STARTED) if more and early else {}
        if more and not early:
            uses = self.tried(lambda: self.used_by(door, promo, items if terms["items"] else [], stores, today, sold["not_counted"], spare))
            then = year or {"units": None, "window": offer.last_year(promo["start"], min(promo["end"], today)), "others": []}
            after = result.result_of(sold["during"], sold["before"], then["units"], then["window"], then["others"], claim["lines"], uses, costs, stores, currency, promo["start"], not promo["ended"])
        at = self.site_now(door, site, t).strftime("%Y-%m-%d %H:%M:%S")
        days_before = (min(promo["end"], today) - promo["start"]).days + 1
        new = {**res, "currency": currency, "start_date": promo["start"].isoformat(),
               "end_date": promo["end"].isoformat(), "promotion_title": promo["title"][:140],
               "summary": spf.summary_of(promo, res, claim, clashes, currency, days_before, result.words_of(after, year is None, uses is None) if more and not early else None, gave),
               "clashes": clashes, **after}
        check = None
        if early and "check_units" in doc and not send:      # a site not yet updated has no place for it, and no right on the prices
            check = self.before_start(door, doc, terms, promo, got, item_rows, goods, stores, today, currency, t)
            new.update({k: v for k, v in check.items() if k != "_says"}, lift_words=offer.NOT_STARTED, summary=spf.not_started(promo, clashes))
        claim_doc, claim_word, level = None, "", "success"
        end = promo["end"].isoformat()
        if terms["basis"] == spf.OWN:      # our own promotion (0.2): its results and clashes only, never a claim
            if send:
                return "Not sent. No supplier pays for this promotion now, so there is no claim to send.", "warning"
        elif ended and agreed and send:
            return self.send_claim(door, doc, send, self.claim_body(doc, promo, terms, claim, currency, notes), new, at, t)
        elif ended and agreed:
            claim_doc, claim_word = self.claim_for(door, doc, promo, terms, claim, currency, notes, t)
            if not spf.finished(claim_doc):     # a claim that left is past settling
                claim_word, level = claim_word + spf.notes_words(notes), "warning" if notes["also_claimed"] else level
        elif send:
            why = "its funding is not Agreed" if ended else f"its promotion runs to {end}"
            return (f"Not sent: {why}. Press Check and send again once the promotion has ended and the funding is Agreed.",
                    "warning")
        elif ended:
            claim_word = "Set Status to Agreed once the supplier agrees, then press again to make the claim. "
        elif agreed:
            claim_word = f"Press Work out again after {end}, when the promotion has ended, to make the claim. "
        else:
            claim_word = f"Set Status to Agreed once the supplier agrees, and press again after {end} to make the claim. "
        status = spf.ENDED if claim_doc and doc.get("status") == spf.AGREED_TERMS else doc.get("status")
        if check:
            claim_word = ""
        says = check.pop("_says") + spf.clash_words(clashes) if check else new["summary"]
        # the outcome first: the answer is cut at 280 characters, and the summary is on the funding anyway
        if terms["basis"] == spf.OWN and "promo_units" in doc:     # 0.4: a site on an earlier version has no such status
            status = spf.OWN_STATUS
        fields = spf.RESULTS + result.FIELDS + (offer.FIELDS if check else ())          # those the press worked out (spf.changed)
        tables = ("clashes",) + (result.TABLES if more else ()) + (offer.TABLES if check else ())
        if not spf.changed(doc, new, fields, tables) and status == doc.get("status"):
            return claim_word + "No change since it was last worked out. " + says, level
        if t.rest() < SAVE_FROM:
            if claim_doc:               # the claim is saved; the funding's figures wait for the next press
                return claim_word + "Press again in a minute to finish the funding's figures.", "warning"
            return LATE, "warning"
        body = {**new, "worked_out_at": at, "status": status, **({"checked_at": at} if check else {})}
        door.update(spf.FUNDING, name, body, timeout=t.left(SAVE_S if t.end is not None else None))
        return claim_word + (f"Checked: it starts {promo['start']}. " if check else "Worked out. ") + says, level

    @staticmethod
    def claim_body(funding: dict, promo: dict, terms: dict, claim: dict, currency: str, notes: dict) -> dict:
        """The claim's record as the sales and the terms give it now."""
        return {"funding": funding["name"], "promotion": promo["name"], "supplier": terms["supplier"],
                "period_from": promo["start"].isoformat(), "period_to": promo["end"].isoformat(),
                "currency": currency, "lines": claim["lines"],
                "summary": spf.claim_summary(promo, terms, claim, currency), **notes,
                **{k: claim[k] for k in ("units", "discount", "returned_units", "amount_before_cap", "claim_amount",
                                         "capped", "basis", "rate", "cap")}}

    def claim_for(self, door, funding: dict, promo: dict, terms: dict, claim: dict, currency: str, notes: dict,
                  t: Clock) -> tuple[dict | None, str]:
        """The funding's claim made in Draft, or worked out again while it is a Draft; a claim sent is left as sent, and one
        that waits in a step the retailer added as it was checked."""
        body = self.claim_body(funding, promo, terms, claim, currency, notes)
        mine = door.rows(spf.CLAIM, ["name"], [["funding", "=", funding["name"]]], timeout=t.left())
        if mine:                          # one claim a funding: the press makes it once
            have = door.doc(spf.CLAIM, mine[0]["name"], timeout=t.left())
            stands = abs(spf._num(have.get("claim_amount")) - claim["claim_amount"]) < 0.005       # else a late return, say
            two = (f" at {spf._money(spf._num(have.get('claim_amount')))} {currency}; the sales now give "
                   f"{spf._money(claim['claim_amount'])} {currency}")
            if spf.finished(have):
                return have, f"Its claim {have['name']} was sent, so it stays as sent{'' if stands else two}. "
            if not spf.in_draft(have):    # it waits in a step of the retailer's: what was checked does not change behind them
                word = f"Its claim {have['name']} is at {spf.state_words(have)}, so it stays"
                if stands and not spf.changed(have, body, spf.CLAIM_TERMS, ()):
                    return have, word + " as it is. "
                word += " as it is, but the supplier or the terms changed since" if stands else two
                return have, word + ". To change it, have it sent back to Draft (a step in Actions), then press Work out again. " + KEEP + " "
            if not have.get("checked_move") and not have.get(spf.MARK) and not spf.changed(
                    have, body, spf.CLAIM_FIGURES + (spf.CLAIM_NOTES if "loose_units" in have else ()), ("lines",)):     # not on a site not yet updated
                return have, f"Its claim {have['name']}: {spf._money(claim['claim_amount'])} {currency}, unchanged. "
            if t.rest() < SAVE_FROM:
                raise TenantError("the press ran out of time")
            # 0.5: always without a mark, one a cut-off Check and send left
            # (0.6: nor what an earlier send left, on a claim reopened since)
            # and never over a step or a save made since it read the claim: the area manager's check, say
            door.update(spf.CLAIM, have["name"], {**body, "checked_move": None, spf.MARK: None, "modified": have.get("modified")},
                        timeout=t.left(SAVE_S))
            was = spf._num(have.get("claim_amount"))        # an amount that moved says from what
            was = f" (it was {spf._money(was)})" if abs(was - claim["claim_amount"]) >= 0.005 else ""
            return have, f"Its claim {have['name']} worked out again: {spf._money(claim['claim_amount'])} {currency}{was}. "
        if t.rest() < SAVE_FROM:
            raise TenantError("the press ran out of time")
        made = door.insert(spf.CLAIM, body, timeout=t.left(SAVE_S))
        return made, f"Claim {made.get('name')} made: {spf._money(claim['claim_amount'])} {currency}, in Draft. "

    def check_and_send(self, door, site: str, name: str, t: Clock) -> tuple[str, str]:
        """*Check and send* on the claim ``name``: worked out again, then sent when its amount did not move."""
        have = door.doc(spf.CLAIM, name, timeout=t.left())
        if spf.finished(have):
            again = "" if have["workflow_state"] in (spf.SENT, spf.AGREED) else f" If it was reopened since: {BACK[0].lower()}{BACK[1:]}"
            return f"{name} was sent already, so it stays as sent. Nothing changed.{again}", "info"
        return self.work_out(door, site, have.get("funding") or "", t, send=have)

    def send_claim(self, door, funding: dict, have: dict, body: dict, new: dict, at: str, t: Clock) -> tuple[str, str]:
        """``have`` (not sent yet) against ``body``, what the sales and the terms give now: the same amount is sent, with its
        lines brought up to date (a claim at its cap keeps its amount when goods come back); another amount is written
        and stays in Draft, for the buyer to look at. The funding's results follow the claim. In a step the retailer added
        another amount, supplier or term is not what was checked: nothing is written, and the claim is to go back to Draft."""
        was, now = spf._num(have.get("claim_amount")), body["claim_amount"]
        cur = f" {body['currency']}" if body["currency"] else ""
        moved, fresh = abs(was - now) >= 0.005, spf.changed(have, body, spf.CLAIM_FIGURES, ("lines",))
        draft, at_state = spf.in_draft(have), spf.state_words(have)
        if not draft and moved:
            return (f"Not sent: this claim is at {at_state} with {spf._money(was)}{cur}, and it now comes to {spf._money(now)}{cur}. "
                    f"{BACK} {KEEP}", "warning")
        if not draft and spf.changed(have, body, spf.CLAIM_TERMS, ()):
            return f"Not sent: the supplier or the terms of the funding changed since this claim came to {at_state}. {BACK}", "warning"
        if t.rest() < SAVE_FROM:
            return LATE, "warning"
        try:
            if moved:
                door.update(spf.CLAIM, have["name"], {**body, "checked_move": None, spf.MARK: None, "modified": have.get("modified")},
                            timeout=t.left(SAVE_S))
            else:
                self.move(door, have, body, t)
        except TenantError as e:
            if e.kind == STALE:             # a double click: the other press sent the claim, or is about to
                have = door.doc(spf.CLAIM, have["name"], timeout=max(min(t.rest(), READ_S), 1.0))
                ours = str(have.get("modified_by") or "").lower().endswith(("@integration.example", "@integration.invalid"))
                twice = spf.finished(have) or (have.get("checked_move") and ours)
                return (TWICE, "info") if twice else (CHANGED, "warning")
            if e.kind in NO_STEP and draft:     # the retailer's administrator put a step of their own before Sent
                return (f"Not sent yet: the claim is right at {spf._money(now)}{cur}, and your own workflow has a step before Sent. "
                        "Have it taken under Actions, then press Check and send again.", "warning")
            if e.kind in NO_STEP:               # a second step of theirs, or the app's own row still starts elsewhere
                return (f"Not sent: the claim is right at {spf._money(now)}{cur}. If another step comes before Sent, have it taken "
                        "under Actions, then press Check and send again. If none does, and it was never sent, ask your "
                        f"administrator to start the Send step at {at_state}.", "warning")
            raise
        # the claim is settled: the funding's figures follow it, and a save that fails leaves them to the next Work out
        status = spf.ENDED if funding.get("status") == spf.AGREED_TERMS else funding.get("status")
        if (spf.changed(funding, new, spf.RESULTS, ("clashes",)) or status != funding.get("status")) and t.rest() >= SAVE_FROM:
            try:
                door.update(spf.FUNDING, funding["name"], {**new, "worked_out_at": at, "status": status}, timeout=t.left(SAVE_S))
            except TenantError:
                pass
        if moved:
            return (f"Not sent yet: this claim now comes to {spf._money(now)}{cur}, and it was {spf._money(was)}{cur}. "
                    f"Look it over, then press Check and send again. {spf.notes_words(body)}".strip(), "warning")
        # Sent is the claim's step: the app tells the supplier nothing, so the answer says whose move is next
        fresh, left = ", with its lines brought up to date" if fresh else "", spf.notes_words(body).strip()
        if left:
            return (f"Sent: {have['name']}, {spf._money(now)}{cur}{fresh}. Before you give it to the supplier: {left}",
                    "warning" if body["also_claimed"] else "success")
        return (f"Checked: {have['name']} is still right at {spf._money(now)}{cur}{fresh}. It is now Sent"
                f"{': print it and give it to the supplier' if now else ', with nothing to claim'}.", "success")

    def move(self, door, have: dict, body: dict, t: Clock) -> None:
        """The claim to *Sent*, in two writes, as S61 pays a payout: the checked figures with the mark, then the step, whose
        condition (the mark, and an installed app's own user the last saver) the site reads on the record as it was before
        the save. Each write carries ``modified``, so a press never writes over another save. In a step the retailer added the
        figures go with the step: where the site refuses it, nothing but the mark was written, and that is cleared."""
        first, last = ({**body, spf.MARK: None}, {}) if spf.in_draft(have) else ({}, body)
        try:
            marked = door.update(spf.CLAIM, have["name"], {**first, "checked_move": spf.SEND_MOVE, "modified": have.get("modified")},
                                 timeout=t.left(SAVE_S))
            door.update(spf.CLAIM, have["name"], {**last, "workflow_state": spf.SENT, "checked_move": None, spf.MARK: spf.SENT_AS,
                                                  "modified": marked.get("modified")}, timeout=max(min(t.rest(), SAVE_S), 1.0))
        except TenantError as e:
            if e.kind != STALE:     # a save meanwhile left no mark of ours: a person is the last saver, Work out writes none
                self.unmark(door, have["name"])
            raise

    def unmark(self, door, name: str) -> None:
        """Clear a mark, best effort. A step whose answer was lost may have landed: the claim is Sent, and stays so."""
        try:
            door.update(spf.CLAIM, name, {"checked_move": None}, timeout=1.0)
        except TenantError:
            pass

    # ---- a coupon's result (0.7) -------------------------------------------------------------------------------------

    def coupon_result(self, door, site: str, name: str, t: Clock) -> tuple[str, str]:
        """(what happened, its level): the coupon's figures for its days written on the result, or why not."""
        doc = door.doc(coupons.RESULT, name, timeout=t.left())
        terms = coupons.terms_of(doc)
        if isinstance(terms, str):
            return terms, "warning"
        coupon, start, end = terms["coupon"], terms["start"], terms["end"]
        since = [["posting_date", ">=", start.isoformat()]]
        inside, after = since + [["posting_date", "<=", end.isoformat()]], [["posting_date", ">", end.isoformat()]]
        given_out = [["docstatus", "=", 1], [GIVEN, "coupon", "=", coupon]] + inside
        mine = ["coupon_code", "=", coupon]
        record, sales, changed, given, ledger, out, companies, today = self.together([
            lambda: door.doc("Coupon", coupon, timeout=t.left()),
            lambda: self.coupon_sales(door, coupon, inside, coupons.MOST_SALES, t),
            lambda: self.coupon_sales(door, coupon, after + [["transaction_mode", "=", "Order"], [PREVIOUS, "is", "set"]], 0, t),
            lambda: door.rows(TILL, [f"{_c(GIVEN, 'serial_number')} as serial"], given_out, timeout=t.left(), most=coupons.MOST_GIVEN + 1),
            lambda: door.rows(LEDGER, ["count(name) as n"], [mine], timeout=t.left()),
            lambda: door.rows(LEDGER, ["count(name) as n"], [mine, ["coupon_redemption_transaction", "is", "not set"]], timeout=t.left()),
            lambda: door.rows("Company", ["name", "default_currency"], [], timeout=t.left()),
            lambda: self.site_now(door, site, t)])
        if len(sales) > coupons.MOST_SALES:
            return (f"{name}: more than {coupons.MOST_SALES:,} sales used {coupon} in these days, too many for one press. Ask for fewer days, "
                    "a week say.", "warning")
        many = len(given) > coupons.MOST_GIVEN
        serials = {str(r.get("serial") or "") for r in given} - {""}
        # the coupons given out are followed by their serial number: to the sales since, and to the ledger's marks
        numbered = spf._num(record.get("is_serial_managed")) == 1
        follow, why = bool(serials) and numbered and not many, ""
        later, marks = [], []
        if follow:
            later, marks = self.together([
                lambda: self.coupon_sales(door, coupon, after + [[USED, "serial_number", "is", "set"]], coupons.MOST_LATER, t),
                lambda: door.rows(LEDGER, ["serial_number as serial", "coupon_redemption_transaction as mark"],
                                  [mine, ["coupon_redemption_transaction", "is", "set"], ["creation", ">=", (start - datetime.timedelta(days=1)).isoformat()]],
                                  timeout=t.left(), most=coupons.MOST_LATER + 1)])
            if max(len(later), len(marks)) > coupons.MOST_LATER:
                follow, later, why = False, [], f"more than {coupons.MOST_LATER:,} were used since, too many to follow"
        elif given:
            why = "too many to follow, so ask for fewer days to see the share" if many and numbered else "it has no serial numbers, so its uses cannot be matched to them"

        every = list({(r.get("name"), r.get("serial"), r.get("store")): r for r in sales + changed + later}.values())
        older = self.named(door, coupons.unknown_orders(every), [["transaction_mode", "=", "Order"]], t)
        counted = coupons.sales_of(every, set(older), (start, end))
        # what came back on them, and the orders canceled whole (the till books a canceled order's return as an Order)
        ask = sorted(n for n, s in counted.items() if s["inside"] or (s["order"] and s["serials"] & serials))
        orders = [n for n in ask if counted[n]["order"]]
        returns, left = [], set()
        for kind, rows in self.together(
                [lambda c=c: ("back", door.rows(
                    TILL, ["name", "return_against as against", "transaction_mode as mode", "base_net_total as sales"],
                    [["docstatus", "=", 1], ["is_return", "=", 1], ["return_against", "in", c]], timeout=t.left())) for c in chunks(ask) if c]
                # an order replaced by one with no mark of this coupon: from 27.1.0, its goods were changed for others
                + [lambda c=c: ("left", door.rows(
                    TILL, [f"{PREVIOUS} as previous"],
                    [["docstatus", "=", 1], ["is_return", "=", 0], ["transaction_mode", "=", "Order"], [PREVIOUS, "in", c]], timeout=t.left()))
                   for c in chunks(orders) if c]):
            if kind == "back":
                returns += rows
            else:
                left |= {r.get("previous") for r in rows}
        detailed = {r.get("against") for r in returns} | {n for n in ask if len(counted[n]["chain"]) > 1}
        chains = {n for d in detailed for n in counted[d]["chain"]}
        unused = sorted({r["mark"] for r in marks if r.get("serial") in serials} - set(counted)) if follow else []
        lines, cuts, marked = self.coupon_details(door, coupon, sorted(chains | {r.get("name") for r in returns}), sorted(chains), unused, t)
        against = {r.get("name"): r for r in returns}
        back = [{**x, "against": against[x["parent"]].get("against"), "mode": against[x["parent"]].get("mode")}
                for x in lines if x.get("parent") in against]
        gone = spf.cancelled_orders([{"name": x["parent"], "sale": x["against"], "item": x.get("item"), "units": x.get("qty")}
                                     for x in back if x["mode"] == "Order"],
                                    [{"name": x.get("parent"), "item": x.get("item"), "units": x.get("qty")} for x in lines if x.get("parent") in detailed])
        # nor one still marked with the coupon that took nothing off any of its goods (26.12.0 copies the mark to every change)
        left |= {n for n in detailed if len(counted[n]["chain"]) > 1 and not coupons.taken_off(counted[n], lines, cuts, [])}
        kept = {n: s for n, s in counted.items() if n not in gone and n not in left}
        for r in returns:
            if r.get("against") in kept:
                kept[r["against"]]["sales"] += spf._num(r.get("sales"))
        for n in detailed & set(kept):
            kept[n]["cut"] = coupons.taken_off(kept[n], lines, cuts, back)
        using = [s for _n, s in sorted(kept.items()) if s["inside"]]
        money = self.currencies(door, companies, sorted({s["store"] for s in using} - {""}), t)
        what = None
        if given or any(spf._num(r.get("n")) for r in ledger):
            what = {"count": f"Over {coupons.MOST_GIVEN:,}" if many else len(serials) or len(given)}
            if why:
                what["why"] = why
            else:
                what.update(coupons.followed(serials, {x for s in kept.values() for x in s["serials"]},
                                             {r.get("serial"): r.get("mark") for r in marks},
                                             {n for n, r in marked.items() if spf._num(r.get("is_return"))}, set(marked) | (set(counted) - set(kept))))
            if numbered:
                what["out"] = int(sum(spf._num(r.get("n")) for r in out))
        new = coupons.result_of(terms, str(record.get("description") or coupon), using, money, what)
        if not spf.changed(doc, new, coupons.FIGURES, ("stores",)):
            return "No change since it was last worked out. " + new["summary"], "success"
        if t.rest() < SAVE_FROM:
            return LATE_COUPON, "warning"
        door.update(coupons.RESULT, name, {**new, "worked_out_at": today.strftime("%Y-%m-%d %H:%M:%S"), "modified": doc.get("modified")},
                    timeout=t.left(SAVE_S if t.end is not None else None))
        return "Worked out. " + new["summary"], "success"

    @staticmethod
    def coupon_sales(door, coupon: str, days: list, most: int, t: Clock) -> list:
        """The till's sales that carry the coupon, one line for each sale and serial number: the sale's total beside its coupon
        rows added up (the total is the sale's own, never multiplied by its rows)."""
        by = [("name", _c(TILL, "name")), ("day", _c(TILL, "posting_date")), ("mode", _c(TILL, "transaction_mode")), ("previous", _c(TILL, PREVIOUS)),
              ("sales", _c(TILL, "base_net_total")), ("store", _c(USED, "store")), ("serial", _c(USED, "serial_number"))]
        return door.rows(TILL, [f"{x} as {k}" for k, x in by] + [f"sum({_c(USED, 'discount_amount')}) as cut"],
                         SOLD + [["is_return", "=", 0], [USED, "coupon_name", "=", coupon]] + days, timeout=t.left(),
                         group_by=", ".join(x for _k, x in by), most=most and most + 1)

    def named(self, door, names: list, filters: list, t: Clock) -> dict:
        """{name: whether it is a return} of the till's sales ``names`` that are on the site."""
        found = self.together([lambda c=c: door.rows(TILL, ["name", "is_return"], [["name", "in", c]] + filters, timeout=t.left())
                               for c in chunks(names) if c])
        return {r.get("name"): r for rows in found for r in rows}

    def coupon_details(self, door, coupon: str, sales: list, first: list, marked: list, t: Clock) -> tuple[list, list, dict]:
        """(the lines of ``sales``, the coupon's rows on ``first``, which of ``marked`` are returns), read side by side."""
        line = {"parent": "parent", "name": "name", "idx": "idx", "item": "item_code", "qty": "qty", "source": "pos_invoice_item",
                "list": "price_list_rate", "rate": "rate", "amount": "amount"}
        row = {"parent": "parent", "line": "item_row_reference", "item": "item_code", "cut": "discount_amount"}
        calls = [("lines", lambda c=c: door.rows(TILL, [f"{_c(TILL_LINE, x)} as {k}" for k, x in line.items()], [["name", "in", c]], timeout=t.left()))
                 for c in chunks(sales) if c]
        calls += [("rows", lambda c=c: door.rows(TILL, [f"{_c(USED, x)} as {k}" for k, x in row.items()],
                                                 [["name", "in", c], [USED, "coupon_name", "=", coupon]], timeout=t.left()))
                  for c in chunks(first) if c]
        calls.append(("marked", lambda: self.named(door, marked, [], t)))
        out: dict = {"lines": [], "rows": []}
        for (kind, _f), answer in zip(calls, self.together([f for _kind, f in calls])):
            if kind == "marked":
                out[kind] = answer
            else:
                out[kind] += answer
        return out["lines"], out["rows"], out["marked"]

    # ---- the press -------------------------------------------------------------------------------------------------

    def press(self, sub: str, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site, secrets, door = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site, sub)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(spf.verify(ts, sig, raw, s.decode()) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the point itself does not run
            return testcall.answer(sub)
        kind, title, run = {SEND: (spf.CLAIM, "Supplier claim", self.check_and_send), COUPON: (coupons.RESULT, "Coupon result", self.coupon_result),
                            WORK: (spf.FUNDING, "Promotion funding", self.work_out)}[sub]
        try:
            name, _user = spf.record_of_press(json.loads(raw), kind)
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if door is None:
            return 200, spf.message(NOT_SET_UP, "warning", title)
        try:
            return 200, spf.message(*run(door, site, name, Clock(BUDGET_S, READ_S, self.clock)), title)
        except TenantError as e:
            if e.code in (401, 403):    # the retailer refused the app's user: say so
                return 200, spf.message((REFUSED_COUPON if sub == COUPON else REFUSED) + (CONNECT_AGAIN if self.app else ""), "warning", title)
            if e.code == 404 and sub == SEND:
                return 200, spf.message(f"{name}, its funding or its promotion was not found, so nothing was sent. Ask whoever "
                                        "keeps the promotions.", "warning", title)
            if e.code == 404 and sub == COUPON:
                return 200, spf.message(f"{name} or its coupon was not found: check the coupon on the result, then press again.",
                                        "warning", title)
            if e.code == 404:
                return 200, spf.message(f"{name}, its promotion or its last like promotion was not found: check both on "
                                        "the funding, then press again.", "warning", title)
            if e.kind == STALE:
                return 200, spf.message(RESULT_MEANWHILE if sub == COUPON else MEANWHILE, "warning", title)
            if str(e).endswith("ran out of time"):
                return 200, spf.message(LATE_COUPON if sub == COUPON else LATE, "warning", title)
            # the retailer tells the user "did not answer in time. Check the record before you try again"
            print(json.dumps({"press_failed": str(e)[:200]}), flush=True)     # which read, never a key or a body
            return 502, {"error": str(e)}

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
        if path in ROUTES:
            return _json(*self.press(ROUTES[path], headers, raw))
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
    """As a function on CitiXsys hosting (app.json "runs": "function"): every call is the load balancer's."""
    if "svc" not in _KEPT:
        _KEPT["svc"] = Service(dict(os.environ))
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
    conf = dict(os.environ, **(env_file(args[0]) if args else {}))
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_WORK_SECRET"))):
        raise SystemExit("set IVN_SHOP_URL, IVN_SHOP_KEY and IVN_WORK_SECRET (one retailer), or IVN_LIBRARY_APP with a "
                         "store (many retailers): the app does not start without a way to check a press")
    svc = Service(conf)
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": spf.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
