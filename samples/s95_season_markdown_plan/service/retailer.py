"""S95 — the retailer as the service sees it: the only door into iVendNext (``Tenant``), and what a plan's sums read of one
retailer (``Site``). ``app.py`` holds the work, ``mdp.py`` the sums.

Named fields, and general prices alone. No customer and no supplier is read; of the tills' sales, sums by item, store and promotion, and the parts of sets still held. What left a store by a sale comes from the
stock ledger, added up by item and store, so a sale counts once however it was rung, ordered or delivered.

The names read in batches and the door's words are S94's (``samples/s94_assortment_planning/service/retailer.py``), the tax reads S80's
(``samples/s80_competitor_prices/service/app.py``), kit ``main`` ``7e8a9dd2``: a defect here is a defect there. Report it on the
Partner Programme's board.
"""

from __future__ import annotations

import collections
import concurrent.futures
import copy
import datetime
import http.client
import json
import re
import threading
import time
import urllib.parse
import zoneinfo

import mdp
import offers

READ_S, WRITE_S = 30.0, 110.0        # one read; one save
BATCH, NAMES_BYTES = 100, 2000       # names in one read's filter, and their length in its address: a site refuses a line over 4,094 bytes
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (S71's)
GONE_DAYS = 30                       # a till not in touch for so long was put away or replaced: no device is ever taken off the list by itself
AT_ONCE = 8                          # calls to one site at a time, however many a piece of work asks for
PLACES = {"#,###.##": 2, "#.###,##": 2, "# ###.##": 2, "# ###,##": 2, "#'###.##": 2, "#, ###.##": 2, "#,##,###.##": 2, "#,###.###": 3, "#.###": 0, "#,###": 0}      # a number format's money places
TILL, TILL_LINE, LEDGER = "POS Invoice", "POS Invoice Item", "Stock Ledger Entry"
SALES = ["Sales Invoice", "Delivery Note"]     # what a sale is in the stock ledger (S75's): a till's sales post as the first
GENERAL = [["customer", "is", "not set"], ["supplier", "is", "not set"], ["batch_no", "is", "not set"]]      # no customer's, supplier's or lot's own price leaves the site (S72's)
ITEM_FIELDS = ["name", "item_name", "item_group", "variant_of", "has_variants", "stock_uom", "sales_uom", "disabled", "last_purchase_rate", "valuation_rate", "custom_is_gift_card", "custom_is_weighted_item"]
PRICE_FIELDS = ["item_code", "price_list", "uom", "packing_unit", "price_list_rate", "valid_from", "valid_upto"]
OWN_TAX = ["item_tax_template", "tax_category", "valid_from", "minimum_net_rate", "maximum_net_rate", "custom_warehouse"]
MODES = "Retail Service Mode"        # a till profile's service modes: eat in, take away
OFFER, SOLD_BY = "Promotion Bonus Buys Master", "Transaction Promotion Bonus Buys Detail"      # iVendNext's promotion, and its row on a sale
SIDES, OFFER_AT = ("Promotion Buy Side", "Promotion Get Side"), "Promotion Applicability Detail"
OURS = re.compile(r"^MDP-\d+-S\d+-\d+$")       # a plan's number, the step and its part: the app writes no other promotion
NOT_A_SALE = ["Delivery", "Quotation"]         # a delivery hands over an order's goods: the order is the sale (S70's)
OLDER = "custom_pos_recall_reference"          # on a changed order: the order it took the place of


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = "", words: str = ""):
        super().__init__(msg)
        self.code = code            # the retailer's HTTP status, when it answered one
        self.kind = kind            # the retailer's error type (exc_type)
        self.words = words          # what the retailer's site says to a person, shown to that person and never logged


class Late(Exception):
    """The time this piece of work had is used up."""


def _refusal(raw: bytes) -> tuple[str, str]:
    """(the error's type, the site's own sentence) of a refusal."""
    try:
        body = json.loads(raw or b"{}")
        kind, said = body.get("exc_type"), json.loads(body.get("_server_messages") or "[]")
        words = json.loads(said[-1]).get("message") if said else ""
    except (ValueError, AttributeError, TypeError):
        return "", ""
    return (kind if isinstance(kind, str) and kind.isidentifier() else ""), (words[:200] if isinstance(words, str) else "")


class Tenant:
    """The service's only door into iVendNext: the record API, as the integration user."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = READ_S):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"
        self._gate, self._idle = threading.BoundedSemaphore(AT_ONCE), []      # as many kept connections as calls at once
        self.end: float | None = None

    def until(self, end: float) -> "Tenant":
        """The same door for a press, which must answer: a read that is not back by ``end`` is ``Late``."""
        door = copy.copy(self)
        door.end = end
        return door

    def _open(self, method: str, url: str, what: str, body: bytes | None, timeout: float | None = None) -> dict:
        """One call. Two saves that met at the site's database: the site undid this one whole, so it is sent again."""
        for left in (2, 1, 0):
            try:
                return self._once(method, url, what, body, timeout)
            except TenantError as e:
                if e.kind != "QueryDeadlockError" or not left:
                    raise
                time.sleep(0.2)
        return {}

    def _once(self, method: str, url: str, what: str, body: bytes | None, timeout: float | None) -> dict:
        """The call itself. Connections are kept open between calls: a press makes over a hundred, and a site may be an ocean away. A
        read whose kept connection had been closed meanwhile is made again on a new one; a save always has a new one, so it is never
        sent twice. No redirect is followed: a key never travels to another host."""
        parts = urllib.parse.urlsplit(url)
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        kind = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        with self._gate:
            try:
                kept = self._idle.pop() if method == "GET" else None
            except IndexError:
                kept = None
            while True:
                wait = timeout or self.timeout
                if self.end is not None and method == "GET":
                    wait = min(wait, self.end - time.monotonic())
                    if wait <= 0:
                        raise Late
                line = kept or kind(parts.netloc, timeout=wait)
                if getattr(line, "sock", None):              # a kept connection waits as long as this read may, not as the last one did
                    line.sock.settimeout(wait)
                try:
                    line.request(method, path, body, {"Authorization": self._auth, "Accept": "application/json", "Content-Type": "application/json"})
                    answer = line.getresponse()
                    raw, code = answer.read(), answer.status
                    break
                except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds timeouts and TLS
                    line.close()
                    if kept and not isinstance(e, TimeoutError):
                        kept = None
                        continue
                    if isinstance(e, TimeoutError) and self.end is not None and method == "GET":
                        raise Late from None
                    raise TenantError(f"{method} {what} -> {type(e).__name__}") from None
            if answer.will_close or method != "GET":
                line.close()
            else:
                self._idle.append(line)
        if not 200 <= code < 300:
            raise TenantError(f"{method} {what} -> HTTP {code}", code, *_refusal(raw))
        try:
            return json.loads(raw or b"{}")
        except ValueError as e:
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None

    def _data(self, method: str, path: str, body: dict | None = None, query: dict | None = None, kind=dict, timeout: float | None = None):
        what = path.split("/")[0]
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v for k, v in query.items()})
        data = self._open(method, url, what, json.dumps(body).encode() if body is not None else None, timeout).get("data")
        if not isinstance(data, kind):
            raise TenantError(f"{method} {what} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str) -> dict:
        return self._data("GET", f"{doctype}/{name}")

    def rows(self, doctype: str, fields: list, filters: list, order_by: str = "", limit: int = 0, group_by: str = "", or_filters: list | None = None) -> list:
        query = {"fields": fields, "filters": filters, "limit_page_length": limit, **({"order_by": order_by} if order_by else {}), **({"group_by": group_by} if group_by else {}), **({"or_filters": or_filters} if or_filters else {})}
        out = [r for r in self._data("GET", doctype, query=query, kind=list) if isinstance(r, dict)]
        hidden = [f for f in fields if out and f.split(" as ")[-1].split(".")[-1].strip("`") not in out[0]]
        if hidden:                                           # a site leaves out, without a word, a field the role may not read: a cost would then count as nothing
            raise TenantError(f"GET {doctype} -> a field left out", 417, "PermissionError", f"The app's user may not read {hidden[0].split(' as ')[0]} of {doctype}. Ask your administrator to let its role read it.")
        return out

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body, timeout=WRITE_S)

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body, timeout=WRITE_S)


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def together(calls: list, most: int = AT_ONCE) -> list:
    """Each call's answer, in order, the calls made side by side; the first failure is raised."""
    if not calls:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(most, len(calls))) as pool:
        return list(pool.map(lambda f: f(), calls))


def batches(names, most: int = BATCH) -> list:
    """The names in lists of at most ``most``, each no longer in an address than NAMES_BYTES."""
    out, room = [], 0
    for name in sorted({x for x in names if x}):
        size = len(urllib.parse.quote_plus(json.dumps(name))) + 4
        if not out or len(out[-1]) == most or size > room:
            out.append([])
            room = NAMES_BYTES
        out[-1].append(name)
        room -= size
    return out


def by_names(read, names, most: int = BATCH) -> list:
    """One read for each batch of names, several at once, the rows together."""
    return [r for part in together([lambda b=b: read(b) for b in batches(names, most)]) for r in part]


# A till sale not booked yet is normally from a day still open or just closed. Looked for in every sale a chain ever rang, a best-seller's
# read takes seconds among a million sales (bench, 30 Dec); from this many days back it does not. The limit and the reads are S35's, S73's and
# S74's, word for word (a test holds them together): a defect here is a defect there.
NOT_BOOKED, NOT_BOOKED_DAYS = ["consolidated_invoice", "is", "not set"], 14
TILL_BATCH = 25                      # items in one read of the tills' sales: it looks at every sale an item ever had, and with a hundred of them could outlast READ_S


def held_by_tills(rows, items: list, stores: list | None = None) -> list:
    """The reads (calls, each giving {item_code, warehouse, qty} rows) of what a store's tills hold of ``items``: the units on
    the shelf that are no longer for sale. It is the engine's own rule for what a till may still sell (its
    ``get_pos_reserved_qty``), in the record API's list reads, but for one thing: goods sold here and sent from another store are
    taken off that store, whose shelf they are on and whose till alone can hand them over (``target_warehouse`` on the line and on a
    set's part). A till takes them off the store that sold them. Copy it into any app that decides by a store's free stock.

    A till sale holds its units until it is booked (its day's close, or at once), and after that only the lines paid for and
    not collected yet. A till ORDER is not counted here: its Sales Order already reserves it (Bin's ``reserved_qty``). Its
    hand-over (*Delivery*) has left the shelf. A return that is booked has its credit note's name in a field of its own and
    ``consolidated_invoice`` empty, so it is left out by the credit note: read as not booked it would add its units for good.
    A set holds its parts; a part's row does not say how its set was sold, so it is matched to its line.

    ``rows(doctype, fields, filters, group_by="", or_filters=None)`` is the app's list read; ``stores`` None reads every store. A
    list of stores stands in the address twice."""
    line, part = "`tabPOS Invoice Item`", "`tabPacked Item`"
    sale = [["docstatus", "=", 1], ["custom_consolidated_credit_note", "is", "not set"], ["transaction_mode", "!=", "Delivery"]]
    not_booked = [["consolidated_invoice", "is", "not set"], ["POS Invoice Item", "transaction_mode", "!=", "Order"]]
    to_collect = [["consolidated_invoice", "is", "set"], ["POS Invoice Item", "transaction_mode", "=", "FulFillment"],
                  ["POS Invoice Item", "custom_is_fulfillment_delivered", "=", 0],
                  ["POS Invoice Item", "custom_is_fulfillment_returned", "=", 0]]

    def at(child):
        return {"or_filters": [[child, "warehouse", "in", stores], [child, "target_warehouse", "in", stores]]} if stores else {}

    def leaving(got):
        got = [{**r, "warehouse": r.get("sent_from") or r.get("warehouse")} for r in got]
        return [r for r in got if not stores or r["warehouse"] in stores]

    def lines(which):
        return lambda: leaving(rows("POS Invoice", [f"{line}.item_code as item_code", f"{line}.warehouse as warehouse",
                                                    f"sum({line}.stock_qty) as qty", f"{line}.target_warehouse as sent_from"],
                                    sale + which + [["POS Invoice Item", "item_code", "in", items]], **at("POS Invoice Item"),
                                    group_by=f"{line}.item_code, {line}.warehouse, {line}.target_warehouse"))

    def parts(which):
        return lambda: leaving(r for r in rows("POS Invoice", [f"{part}.item_code as item_code", f"{part}.warehouse as warehouse",
                                                               f"{part}.qty as qty", f"{part}.target_warehouse as sent_from",
                                                               f"{part}.parent_detail_docname as of_line", f"{line}.name as line"],
                                               sale + which + [["Packed Item", "item_code", "in", items]], **at("Packed Item"))
                               if r.get("of_line") == r.get("line"))
    return [lines(not_booked), lines(to_collect), parts(not_booked), parts(to_collect)]


def child(doctype: str, field: str) -> str:
    return f"`tab{doctype}`.{field}"


def clock(system: dict, now: float) -> datetime.datetime:
    """The time on the site's clock."""
    try:
        zone = zoneinfo.ZoneInfo(system.get("time_zone") or SITE_DEFAULT_ZONE)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        zone = datetime.timezone.utc
    return datetime.datetime.fromtimestamp(now, zone).replace(tzinfo=None)


class Site:
    """One retailer's facts, read once in a piece of work."""

    def __init__(self, door, now: float):
        self.door = door
        system, selling, retail, stores, self.profiles, lists, companies, modes = together([
            lambda: door.doc("System Settings", "System Settings"), lambda: door.doc("Selling Settings", "Selling Settings"), lambda: door.doc("Retail Setting", "Retail Setting"),
            lambda: door.rows("Warehouse", ["name", "company", "email_id", "custom_is_retail_store", "custom_selling_price_list", "custom_item_tax_template"], [["is_group", "=", 0], ["disabled", "=", 0]]),
            lambda: door.rows("POS Profile", ["name", "warehouse", "company", "selling_price_list", "taxes_and_charges", "tax_category"], [["disabled", "=", 0]], order_by="name asc"),
            lambda: door.rows("Price List", ["name", "currency"], [["selling", "=", 1]]), lambda: door.rows("Company", ["name", "default_currency"], []), self._modes])
        self.warehouses, self.modes = {w["name"]: w for w in stores}, modes
        self.list_money, self.company_money = {r["name"]: r.get("currency") or "" for r in lists}, {r["name"]: r.get("default_currency") or "" for r in companies}
        self.fallback = str(selling.get("selling_price_list") or "") if mdp.num(selling.get("fallback_to_default_price_list")) else ""
        self.first_day, self.method = system.get("first_day_of_the_week") or "Sunday", system.get("rounding_method") or mdp.LEGACY
        self.places, self.format, self.by_currency = system.get("currency_precision"), system.get("number_format") or "#,###.##", bool(mdp.num(system.get("use_number_format_from_currency")))
        self.no_loss, self.refunds = bool(mdp.num(selling.get("validate_selling_price"))), bool(mdp.num(retail.get("refund_for_promotional_items")))
        self.now = clock(system, now)
        self.today = self.now.date()

    def _modes(self) -> dict:
        """{till profile: the tax categories its service modes bring}."""
        out: dict = {}
        try:
            for r in self.door.rows("POS Profile", ["name", f"{child(MODES, 'tax_category')} as category"], [["disabled", "=", 0], [MODES, "tax_category", "is", "set"]]):
                out.setdefault(r["name"], set()).add(r["category"])
        except TenantError as e:
            if e.code != 417:                                # a site whose till has no service modes
                raise
        return out

    # ---- the plan's stores ----

    def list_of(self, store: str) -> str:
        """The price list a store's tills charge: the list its enabled till profiles sell from (its warehouse's own when a profile uses
        it), else its warehouse's own (S72's rule)."""
        own = self.warehouses[store].get("custom_selling_price_list") or ""
        mine = [p["selling_price_list"] for p in self.profiles if p["warehouse"] == store and p.get("selling_price_list")]
        return own if own in mine or not mine else mine[0]

    def stores_of(self, doc: dict) -> tuple[dict, list]:
        """({store: its price list and money}, the stores named that sell nothing): the stores a plan names, or every selling store."""
        named = list(dict.fromkeys(r["store"] for r in doc.get("stores") or [] if r.get("store")))
        out, bare = {}, []
        for s in named or sorted(n for n, w in self.warehouses.items() if mdp.num(w.get("custom_is_retail_store"))):
            plist = self.list_of(s) if s in self.warehouses else ""
            if plist:
                out[s] = {"price_list": plist, "currency": self.list_money.get(plist, ""), "cost_currency": self.company_money.get(self.warehouses[s].get("company"), "")}
            elif named:
                bare.append(s)
        return out, bare

    def money(self, stores: dict) -> mdp.Money:
        """How this site writes and rounds the plan's money."""
        code = next((x["currency"] for x in stores.values() if x["currency"]), "")
        row = next(iter(self.door.rows("Currency", ["name", "symbol", "symbol_on_right", "number_format"], [["name", "=", code]])), {}) if code else {}
        places = int(self.places) if str(self.places or "").isdigit() else PLACES.get((self.by_currency and row.get("number_format")) or self.format, 2)
        return mdp.Money(code, row.get("symbol") or "", places, self.method, bool(mdp.num(row.get("symbol_on_right"))))

    # ---- the items and what is counted of them ----

    def items(self, names, every: bool = False) -> tuple[dict, dict]:
        """({item: its row}, {a line's item: the items it is counted in}): each item named, with the sizes of the styles among them. A
        disabled size is left out, because no till sells it; ``every`` keeps it, for what it sold before."""
        names = set(names)
        rows = by_names(lambda b: self.door.rows("Item", ITEM_FIELDS, [["name", "in", b]]), names)
        styles = [r["name"] for r in rows if mdp.num(r.get("has_variants"))]
        sizes = by_names(lambda b: self.door.rows("Item", ITEM_FIELDS, [["variant_of", "in", b]]), styles)
        out = {r["name"]: {**r, "gift_card": bool(mdp.num(r.get("custom_is_gift_card"))), "in_parts": bool(mdp.num(r.get("custom_is_weighted_item"))), "factors": {}} for r in [*sizes, *rows]}
        of = {n: [n] for n in out if n in names and n not in styles}
        of.update({n: [] for n in styles})
        for r in sizes:
            if every or not mdp.num(r.get("disabled")):
                of[r["variant_of"]].append(r["name"])
        return out, of

    def shelf(self, codes, stores) -> tuple[dict, dict, dict, dict]:
        """(units on hand by item and store, the store's cost of one, units on order for these stores, units on hand in every other
        warehouse). On hand is the stock less what tills have sold and not posted, and less what is paid for and not collected."""
        lately = ["posting_date", ">=", (self.today - datetime.timedelta(days=NOT_BOOKED_DAYS)).isoformat()]

        def till_rows(doctype, fields, filters, **more):
            return self.door.rows(doctype, fields, filters + ([lately] if NOT_BOOKED in filters else []), **more)

        rows, *waiting = together([lambda: by_names(lambda b: self.door.rows("Bin", ["item_code", "warehouse", "actual_qty", "ordered_qty", "valuation_rate"], [["item_code", "in", b]]), codes),
                                   *[read for b in batches(codes, TILL_BATCH) for read in held_by_tills(till_rows, b)]])
        hand, cost, ordered, elsewhere, sold = {}, {}, {}, {}, {}
        for r in (r for part in waiting for r in part):
            k = (r["item_code"], r["warehouse"])
            sold[k] = sold.get(k, 0.0) + mdp.num(r["qty"])
        for r in rows:
            i, s = r["item_code"], r["warehouse"]
            if s in stores:
                hand[(i, s)], cost[(i, s)] = mdp.num(r["actual_qty"]), mdp.num(r["valuation_rate"])
                ordered[i] = ordered.get(i, 0.0) + mdp.num(r["ordered_qty"])
            else:
                elsewhere[i] = elsewhere.get(i, 0.0) + max(0.0, mdp.num(r["actual_qty"]))
        for k, n in sold.items():
            if k[1] in stores:
                hand[k] = hand.get(k, 0.0) - n
        return {k: round(h, 6) for k, h in hand.items()}, cost, ordered, elsewhere

    def sold(self, codes, first: datetime.date, last: datetime.date) -> dict:
        """{(item, store): units that left the store by a sale from ``first`` to ``last``, less what came back}."""
        if first > last:
            return {}
        return {(r["item_code"], r["warehouse"]): -mdp.num(r["moved"]) for r in by_names(lambda b: self.door.rows(
            LEDGER, ["item_code", "warehouse", "sum(actual_qty) as moved"],
            [["item_code", "in", b], ["voucher_type", "in", SALES], ["is_cancelled", "=", 0], ["posting_date", "between", [first.isoformat(), last.isoformat()]]], group_by="item_code, warehouse"), codes)}

    def prices(self, codes, items: dict, lists: set) -> mdp.Prices:
        lists = sorted({*lists, *([self.fallback] if self.fallback else [])})
        rows = [r for part in together([lambda p=p: by_names(lambda b: self.door.rows("Item Price", PRICE_FIELDS, [["price_list", "=", p], ["selling", "=", 1], *GENERAL, ["item_code", "in", b]]), codes) for p in lists]) for r in part]
        own = {r["item_code"] for r in rows if (r.get("uom") or items[r["item_code"]]["stock_uom"]) == items[r["item_code"]]["stock_uom"]}
        t = "UOM Conversion Detail"
        for r in by_names(lambda b: self.door.rows("Item", ["name", f"{child(t, 'uom')} as uom", f"{child(t, 'conversion_factor')} as factor"], [["name", "in", b]]), {r["item_code"] for r in rows} - own):
            if r.get("uom"):
                items[r["name"]]["factors"][r["uom"]] = mdp.num(r.get("factor"))
        return mdp.Prices(rows, items, self.fallback)

    # ---- the tax in a price ----

    def taxes(self, codes, items: dict, stores: dict) -> mdp.Taxes:
        """What ``mdp.Taxes`` needs; nothing of an item's tax is read where no till of these stores has a tax in its prices."""
        mine = [p for p in self.profiles if p["warehouse"] in stores]
        t = "Sales Taxes and Charges"
        heads: dict = {}
        for r in by_names(lambda b: self.door.rows(f"{t} Template", ["name", *(f"{child(t, f)} as {f}" for f in ("charge_type", "account_head", "rate", "included_in_print_rate"))], [["name", "in", b]]), {p.get("taxes_and_charges") for p in mine}):
            heads.setdefault(r["name"], []).extend([r] if r.get("account_head") else [])
        bare = {p["company"] for p in mine if not p.get("taxes_and_charges")}
        held = {r["company"] for r in self.door.rows(f"{t} Template", ["company"], [["company", "in", sorted(bare)], ["disabled", "=", 0], [t, "included_in_print_rate", "=", 1]])} if bare else set()
        tills: dict = {}
        for p in mine:
            rows = heads.get(p["taxes_and_charges"], []) if p.get("taxes_and_charges") else None if p["company"] in held else []
            tills.setdefault(p["warehouse"], []).append((p["company"], rows, frozenset({p.get("tax_category") or ""} | self.modes.get(p["name"], set()))))
        default = {s: self.warehouses[s].get("custom_item_tax_template") or None for s in stores}
        out = mdp.Taxes(tills, {}, {}, default)
        if not out.held:
            return out
        fields = [f"{child('Item Tax', f)} as {f}" for f in OWN_TAX]
        own: dict = {}
        for r in by_names(lambda b: self.door.rows("Item", ["name", *fields], [["name", "in", b], ["Item Tax", "item_tax_template", "is", "set"]]), codes):
            own.setdefault(r["name"], []).append(r)
        groups, grouped = {g["name"]: g for g in self.door.rows("Item Group", ["name", "parent_item_group"], [])}, {}
        for r in self.door.rows("Item Group", ["name", *fields], [["Item Tax", "item_tax_template", "is", "set"]]):
            grouped.setdefault(r["name"], []).append(r)
        alike: dict = {}
        for c in codes:
            ladder, g, group = [own.get(c, [])], items[c].get("item_group"), []
            while g and len(ladder) < 20:
                ladder.append(grouped.get(g, []))
                group.append(g)
                g = (groups.get(g) or {}).get("parent_item_group")
            out.ladders[c] = alike.setdefault((c if own.get(c) else "", *group), ladder)      # items taxed alike share one ladder, so a tax is worked out once
        named = {r["item_tax_template"] for rows in (*own.values(), *grouped.values()) for r in rows} | {x for x in default.values() if x}
        t = "Item Tax Template Detail"
        for r in by_names(lambda b: self.door.rows("Item Tax Template", ["name", "company", "disabled", *(f"{child(t, f)} as {f}" for f in ("tax_type", "tax_rate", "not_applicable"))], [["name", "in", b]]), named):
            if not mdp.num(r.get("disabled")) or r["name"] in default.values():
                x = out.templates.setdefault(r["name"], {"company": r["company"], "taxes": {}})
                if r.get("tax_type"):
                    x["taxes"][r["tax_type"]] = 0 if mdp.num(r.get("not_applicable")) else mdp.num(r.get("tax_rate"))
        return out

    # ---- lines to add ----

    def styles(self, group: str, brand: str, stores: dict | None) -> list:
        """The styles and single items of a group, its sub-groups with it, by code; with ``stores``, only those with a unit in stock at one."""
        rows = {g["name"]: g for g in self.door.rows("Item Group", ["name", "lft", "rgt"], [])}
        top = rows.get(group) or {"lft": 0, "rgt": -1}
        names = [g["name"] for g in rows.values() if top["lft"] <= g["lft"] and g["rgt"] <= top["rgt"]]
        more = [["disabled", "=", 0], ["has_variants", "=", 0], ["is_stock_item", "=", 1], ["is_sales_item", "=", 1], ["custom_is_gift_card", "=", 0], *([["brand", "=", brand]] if brand else [])]
        got = {r["name"]: r.get("variant_of") or r["name"] for r in by_names(lambda b: self.door.rows("Item", ["name", "variant_of"], [["item_group", "in", b], *more]), names)}
        if stores is not None:
            held = {r["item_code"] for r in by_names(lambda b: self.door.rows("Bin", ["item_code", "warehouse"], [["item_code", "in", b], ["actual_qty", ">", 0]]), got) if r["warehouse"] in stores}
            got = {c: s for c, s in got.items() if c in held}
        return sorted(set(got.values()))

    # ---- the promotions ----

    def units(self, codes, items: dict) -> dict:
        """{size: every unit a till may ring it in}: its stock unit, its sales unit, and each unit on its record."""
        t = "UOM Conversion Detail"
        out = {c: {items[c]["stock_uom"], items[c].get("sales_uom") or items[c]["stock_uom"]} for c in codes}
        for r in by_names(lambda b: self.door.rows("Item", ["name", f"{child(t, 'uom')} as uom"], [["name", "in", b]]), codes):
            if r.get("uom"):
                out[r["name"]].add(r["uom"])
        return {c: sorted(us) for c, us in out.items()}

    def own(self, plan: str) -> dict:
        """{id: the promotion as it stands} of one plan, over or not."""
        ids = [r["name"] for r in self.door.rows(OFFER, ["name"], [["name", "like", f"{plan}-S%"]]) if OURS.match(r["name"])]      # never a copy somebody made under a name like it
        return {d["name"]: offers.stands(d) for d in together([lambda n=n: self.door.doc(OFFER, n) for n in ids])}

    def others(self, plan: str, codes, stores) -> list:
        """The chain's other active promotions on these goods, on their groups, or on the whole bill, at these stores."""
        live = [["active", "=", 1], ["name", "not like", f"{plan}-S%"]]
        heads = self.door.rows(OFFER, ["name", "description", "has_valid_date", "start_date", "end_date", "sequence_number", "discount_percent", "exclude_discounted_items"], live)
        if not heads:
            return []
        key = lambda t: ["name", f"{child(t, 'source_key')} as item"]      # noqa: E731
        its, groups, at = together([
            lambda: [r for t in SIDES for r in by_names(lambda b: self.door.rows(OFFER, key(t), [*live, [t, "source_type", "=", "Item"], [t, "source_key", "in", b]]), codes)],
            lambda: [r for t in SIDES for r in self.door.rows(OFFER, key(t), [*live, [t, "source_type", "=", "Item Group"]])],
            lambda: by_names(lambda b: self.door.rows(OFFER, ["name", f"{child(OFFER_AT, 'source')} as store"], [*live, [OFFER_AT, "source_type", "=", "Warehouse"], [OFFER_AT, "source", "in", b]]), stores)])
        out = []
        for h in heads:
            dated = mdp.num(h.get("has_valid_date"))
            out.append({"name": h["name"], "title": mdp.text(h.get("description")) or h["name"], "start": mdp.day(h.get("start_date")) if dated else None, "end": mdp.day(h.get("end_date")) if dated else None,
                        "place": int(mdp.num(h.get("sequence_number"))), "bill": mdp.num(h.get("discount_percent")) > 0, "spares": bool(mdp.num(h.get("exclude_discounted_items"))),
                        "items": {r["item"] for r in its if r["name"] == h["name"]}, "groups": {r["item"] for r in groups if r["name"] == h["name"]}, "stores": {r["store"] for r in at if r["name"] == h["name"]}})
        return [o for o in out if o["stores"] and (not o["end"] or o["end"] >= self.today)]

    def lots(self, codes, lists: set) -> set:
        """The sizes some lot of which has a price of its own."""
        return {r["item_code"] for r in by_names(lambda b: self.door.rows("Item Price", ["item_code", "price_list", "valid_upto"], [["item_code", "in", b], ["selling", "=", 1], ["batch_no", "is", "set"]]), codes)
                if r["price_list"] in lists and (mdp.day(r.get("valid_upto")) or self.today) >= self.today}

    def in_touch(self, stores, since: str) -> str:
        """How many of the stores' tills have been in touch since a moment, and which have not (S14's read, by store). A till that was replaced stays enrolled
        for good, so one that has not been in touch since then nor for ``GONE_DAYS`` is left out, and said."""
        of = {p["name"]: p["warehouse"] for p in self.profiles if p["warehouse"] in stores}
        mine = [t for t in self.door.rows("Retail Device Trust", ["name", "device_label", "claimed_terminal", "outlet_profile", "last_contact"], [["status", "=", "Enrolled"]]) if t.get("outlet_profile") in of]
        if not mine:
            return "No till is enrolled at these stores."
        long_ago = (self.now - datetime.timedelta(days=GONE_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
        late = [t for t in mine if str(t.get("last_contact") or "") < since]
        waits, gone = [t for t in late if str(t.get("last_contact") or "") >= long_ago], [t for t in late if str(t.get("last_contact") or "") < long_ago]
        used = len(mine) - len(gone)
        if not used:
            return f"No till at these stores has been in touch for {GONE_DAYS} days."
        words = f"{used - len(waits)} of {mdp.many(used, 'till')} in touch since then."
        if waits:
            called = sorted(collections.Counter(f"{of[t['outlet_profile']]}: {t.get('device_label') or t.get('claimed_terminal') or t['name']}" for t in waits).items())
            named, rest = [k + (f" ({n})" if n > 1 else "") for k, n in called[:12]], sum(n for _k, n in called[12:])
            words += f" Not yet: {', '.join(named) + f' and {rest} more' if rest else mdp.names(named, 12)}. Until it is, a till charges what it had before."
        if gone:
            words += f"\n{len(gone)} more at {mdp.names(sorted({of[t['outlet_profile']] for t in gone}), 5)} {'has' if len(gone) == 1 else 'have'} not been in touch for {GONE_DAYS} days and {'is' if len(gone) == 1 else 'are'} left out."
        return words

    # ---- what each step sold ----

    def came(self, codes, stores, since: str) -> dict:
        """{size: (units that came in other than by a return of a sale, at how many of the stores)} since a moment."""
        out: dict = {}
        for r in by_names(lambda b: self.door.rows(LEDGER, ["item_code", "warehouse", "sum(actual_qty) as moved"],
                                                   [["item_code", "in", b], ["actual_qty", ">", 0], ["voucher_type", "not in", SALES], ["is_cancelled", "=", 0], ["creation", ">", since]], group_by="item_code, warehouse"), codes):
            if r["warehouse"] in stores:
                out.setdefault(r["item_code"], {})[r["warehouse"]] = mdp.num(r["moved"])
        return out

    def rung(self, plan: str, codes, first: datetime.date, last: datetime.date) -> tuple[list, dict]:
        """(the tills' lines that a promotion of ``plan`` priced, added up by promotion, size and store; {(size, store): every unit the tills sold}), from
        ``first`` to ``last``. An order counts on the day it was rung, once: one that was changed or canceled is taken out again, read by its own name."""
        base = [["docstatus", "=", 1], ["is_return", "=", 0], ["transaction_mode", "not in", NOT_A_SALE], ["posting_date", "between", [first.isoformat(), last.isoformat()]]]
        order = [["docstatus", "=", 1], ["transaction_mode", "=", "Order"], ["posting_date", ">=", first.isoformat()]]
        line, by = lambda f: child(TILL_LINE, f), lambda f: child(SOLD_BY, f)      # noqa: E731
        keys = [f"{by('promotion_name')} as offer", f"{by('item_row_reference')} as ref", f"{line('idx')} as idx", f"{line('item_code')} as item", f"{line('warehouse')} as store"]
        group = lambda ks: ", ".join(k.split(" as ")[0] for k in ks)      # noqa: E731

        def priced(some):
            return self.door.rows(TILL, [*keys, f"sum({line('stock_qty')}) as units", f"sum({line('net_amount')}) as sales", f"sum({by('discount_amount')}) as discount"],
                                  [*base, some, [SOLD_BY, "promotion_name", "like", f"{plan}-S%"], [SOLD_BY, "discount_amount", "not in", ["", "0", "0.0"]]], group_by=group(keys)) if plan else []

        def every(some):
            return self.door.rows(TILL, [*keys[3:], f"sum({line('stock_qty')}) as units"], [*base, some, [TILL_LINE, "stock_qty", ">", 0]], group_by=group(keys[3:]))
        changed, canceled, sold, rung = together([
            lambda: self.door.rows(TILL, [f"{OLDER} as was"], [*order, [OLDER, "is", "set"]]), lambda: self.door.rows(TILL, ["return_against as was"], [*order, ["is_return", "=", 1], ["return_against", "is", "set"]]),
            lambda: by_names(lambda b: priced([TILL_LINE, "item_code", "in", b]), codes, TILL_BATCH), lambda: by_names(lambda b: every([TILL_LINE, "item_code", "in", b]), codes, TILL_BATCH)])
        gone, codes = {r["was"] for r in (*changed, *canceled)}, set(codes)
        less_sold, less = together([lambda: by_names(lambda g: priced(["name", "in", g]), gone), lambda: by_names(lambda g: every(["name", "in", g]), gone)])
        lines: dict = {}
        for sign, rows in ((1, sold), (-1, less_sold)):
            for r in rows:
                if r["ref"] == r["idx"] and r["item"] in codes and OURS.match(r["offer"]):          # a row stands beside every line of its sale: this is its own
                    x = lines.setdefault((r["offer"], r["item"], r["store"]), {"offer": r["offer"], "item": r["item"], "store": r["store"], "units": 0.0, "sales": 0.0, "discount": 0.0})
                    for k in ("units", "sales", "discount"):
                        x[k] += sign * mdp.num(r[k])
        total: dict = {}
        for sign, rows in ((1, rung), (-1, less)):
            for r in rows:
                if r["item"] in codes:
                    total[(r["item"], r["store"])] = total.get((r["item"], r["store"]), 0.0) + sign * mdp.num(r["units"])
        return list(lines.values()), total
