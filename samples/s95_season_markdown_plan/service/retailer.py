"""S95 — the retailer as the service sees it: the only door into iVendNext (``Tenant``), and what a plan's sums read of one
retailer (``Site``). ``app.py`` holds the work, ``mdp.py`` the sums.

Named fields, and general prices alone. No customer and no supplier is read; of the tills' sales, sums by item and store. What left a store by a sale comes from the
stock ledger, added up by item and store, so a sale counts once however it was rung, ordered or delivered.

The door and the names read in batches are S94's (``samples/s94_assortment_planning/service/retailer.py``), the tax reads S80's
(``samples/s80_competitor_prices/service/app.py``), kit ``main`` ``7e8a9dd2``: a defect here is a defect there. Report it on the
Partner Programme's board.
"""

from __future__ import annotations

import concurrent.futures
import datetime
import http.client
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zoneinfo

import mdp

READ_S, WRITE_S = 30.0, 110.0        # one read; one save
BATCH, NAMES_BYTES = 100, 2000       # names in one read's filter, and their length in its address: a site refuses a line over 4,094 bytes
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (S71's)
AT_ONCE = 8                          # calls to one site at a time, however many a piece of work asks for
PLACES = {"#,###.##": 2, "#.###,##": 2, "# ###.##": 2, "# ###,##": 2, "#'###.##": 2, "#, ###.##": 2, "#,##,###.##": 2, "#,###.###": 3, "#.###": 0, "#,###": 0}      # a number format's money places
TILL, TILL_LINE, LEDGER = "POS Invoice", "POS Invoice Item", "Stock Ledger Entry"
SALES = ["Sales Invoice", "Delivery Note"]     # what a sale is in the stock ledger (S75's): a till's sales post as the first
GENERAL = [["customer", "is", "not set"], ["supplier", "is", "not set"], ["batch_no", "is", "not set"]]      # no customer's, supplier's or lot's own price leaves the site (S72's)
ITEM_FIELDS = ["name", "item_name", "item_group", "variant_of", "has_variants", "stock_uom", "sales_uom", "disabled", "last_purchase_rate", "valuation_rate", "custom_is_gift_card", "custom_is_weighted_item"]
PRICE_FIELDS = ["item_code", "price_list", "uom", "packing_unit", "price_list_rate", "valid_from", "valid_upto"]
OWN_TAX = ["item_tax_template", "tax_category", "valid_from", "minimum_net_rate", "maximum_net_rate", "custom_warehouse"]
MODES = "Retail Service Mode"        # a till profile's service modes: eat in, take away


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = "", words: str = ""):
        super().__init__(msg)
        self.code = code            # the retailer's HTTP status, when it answered one
        self.kind = kind            # the retailer's error type (exc_type)
        self.words = words          # what the retailer's site says to a person, shown to that person and never logged


class Late(Exception):
    """The time this piece of work had is used up."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


def _refusal(e: urllib.error.HTTPError) -> tuple[str, str]:
    """(the error's type, the site's own sentence) of a refusal."""
    try:
        body = json.loads(e.read(256 * 1024) or b"{}")
        kind, said = body.get("exc_type"), json.loads(body.get("_server_messages") or "[]")
        words = json.loads(said[-1]).get("message") if said else ""
    except (OSError, ValueError, http.client.HTTPException, AttributeError, TypeError):
        return "", ""
    return (kind if isinstance(kind, str) and kind.isidentifier() else ""), (words[:200] if isinstance(words, str) else "")


class Tenant:
    """The service's only door into iVendNext: the record API, as the integration user."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = READ_S):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"
        self._gate = threading.BoundedSemaphore(AT_ONCE)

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
        req = urllib.request.Request(url, data=body, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json", "Content-Type": "application/json"})
        try:
            with self._gate, urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout or self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind, words = _refusal(e)
            e.close()
            raise TenantError(f"{method} {what} -> HTTP {e.code}", e.code, kind, words) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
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

    def rows(self, doctype: str, fields: list, filters: list, order_by: str = "", limit: int = 0, group_by: str = "") -> list:
        query = {"fields": fields, "filters": filters, "limit_page_length": limit, **({"order_by": order_by} if order_by else {}), **({"group_by": group_by} if group_by else {})}
        out = [r for r in self._data("GET", doctype, query=query, kind=list) if isinstance(r, dict)]
        hidden = [f for f in fields if out and f.split(" as ")[-1].split(".")[-1].strip("`") not in out[0]]
        if hidden:                                           # a site leaves out, without a word, a field the role may not read: a cost would then count as nothing
            raise TenantError(f"GET {doctype} -> a field left out", 417, "PermissionError", f"The app's user may not read {hidden[0].split(' as ')[0]} of {doctype}. Ask your administrator to let its role read it.")
        return out

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body, timeout=WRITE_S)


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


def batches(names) -> list:
    """The names in lists of at most BATCH, each no longer in an address than NAMES_BYTES."""
    out, room = [], 0
    for name in sorted({x for x in names if x}):
        size = len(urllib.parse.quote_plus(json.dumps(name))) + 4
        if not out or len(out[-1]) == BATCH or size > room:
            out.append([])
            room = NAMES_BYTES
        out[-1].append(name)
        room -= size
    return out


def by_names(read, names) -> list:
    """One read for each batch of names, several at once, the rows together."""
    return [r for part in together([lambda b=b: read(b) for b in batches(names)]) for r in part]


def child(doctype: str, field: str) -> str:
    return f"`tab{doctype}`.{field}"


class Site:
    """One retailer's facts, read once in a piece of work."""

    def __init__(self, door, now: float):
        self.door = door
        system, selling, stores, self.profiles, lists, companies, modes = together([
            lambda: door.doc("System Settings", "System Settings"), lambda: door.doc("Selling Settings", "Selling Settings"),
            lambda: door.rows("Warehouse", ["name", "company", "custom_is_retail_store", "custom_selling_price_list", "custom_item_tax_template"], [["is_group", "=", 0], ["disabled", "=", 0]]),
            lambda: door.rows("POS Profile", ["name", "warehouse", "company", "selling_price_list", "taxes_and_charges", "tax_category"], [["disabled", "=", 0]], order_by="name asc"),
            lambda: door.rows("Price List", ["name", "currency"], [["selling", "=", 1]]), lambda: door.rows("Company", ["name", "default_currency"], []), self._modes])
        self.warehouses, self.modes = {w["name"]: w for w in stores}, modes
        self.list_money, self.company_money = {r["name"]: r.get("currency") or "" for r in lists}, {r["name"]: r.get("default_currency") or "" for r in companies}
        self.fallback = str(selling.get("selling_price_list") or "") if mdp.num(selling.get("fallback_to_default_price_list")) else ""
        self.first_day, self.method = system.get("first_day_of_the_week") or "Sunday", system.get("rounding_method") or mdp.LEGACY
        self.places, self.format, self.by_currency = system.get("currency_precision"), system.get("number_format") or "#,###.##", bool(mdp.num(system.get("use_number_format_from_currency")))
        try:
            zone = zoneinfo.ZoneInfo(system.get("time_zone") or SITE_DEFAULT_ZONE)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            zone = datetime.timezone.utc
        self.now = datetime.datetime.fromtimestamp(now, zone).replace(tzinfo=None)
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

    def items(self, names) -> tuple[dict, dict]:
        """({item: its row}, {a line's item: the items it is counted in}): each item named, with the sizes of the styles among them. A
        disabled size is left out: no till sells it."""
        names = set(names)
        rows = by_names(lambda b: self.door.rows("Item", ITEM_FIELDS, [["name", "in", b]]), names)
        styles = [r["name"] for r in rows if mdp.num(r.get("has_variants"))]
        sizes = by_names(lambda b: self.door.rows("Item", ITEM_FIELDS, [["variant_of", "in", b]]), styles)
        out = {r["name"]: {**r, "gift_card": bool(mdp.num(r.get("custom_is_gift_card"))), "in_parts": bool(mdp.num(r.get("custom_is_weighted_item"))), "factors": {}} for r in [*sizes, *rows]}
        of = {n: [n] for n in out if n in names and n not in styles}
        of.update({n: [] for n in styles})
        for r in sizes:
            if not mdp.num(r.get("disabled")):
                of[r["variant_of"]].append(r["name"])
        return out, of

    def shelf(self, codes, stores) -> tuple[dict, dict, dict, dict]:
        """(units on hand by item and store, the store's cost of one, units on order for these stores, units on hand in every other
        warehouse). On hand is the stock less what tills have sold and not posted."""
        rows, *waiting = together([lambda: by_names(lambda b: self.door.rows("Bin", ["item_code", "warehouse", "actual_qty", "ordered_qty", "valuation_rate"], [["item_code", "in", b]]), codes), *self.unposted(codes)])
        hand, cost, ordered, elsewhere, sold = {}, {}, {}, {}, {}
        for r in (r for part in waiting for r in part):
            k = (r["item"], r["store"])
            sold[k] = sold.get(k, 0.0) + mdp.num(r["units"])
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

    def unposted(self, codes) -> list:
        """Three reads: what the tills have sold and the stock record does not show yet, as iVendNext counts it in *Stock Projected
        Quantity* (*Reserved for POS Transactions*): the sales of a day not closed, the parts of the sets in them, and goods paid for
        that are still to be handed over."""
        fields = [f"{child(TILL_LINE, 'item_code')} as item", f"{child(TILL_LINE, 'warehouse')} as store", f"sum({child(TILL_LINE, 'stock_qty')}) as units"]
        every, by = [["docstatus", "=", 1], ["custom_consolidated_credit_note", "is", "not set"], ["transaction_mode", "!=", "Delivery"]], f"{child(TILL_LINE, 'item_code')}, {child(TILL_LINE, 'warehouse')}"
        open_ = [["consolidated_invoice", "is", "not set"], [TILL_LINE, "transaction_mode", "!=", "Order"]]
        kept = [["consolidated_invoice", "is", "set"], [TILL_LINE, "transaction_mode", "=", "FulFillment"], [TILL_LINE, "custom_is_fulfillment_delivered", "=", 0], [TILL_LINE, "custom_is_fulfillment_returned", "=", 0]]
        parts = [f"{child('Packed Item', 'item_code')} as item", f"{child('Packed Item', 'warehouse')} as store", f"sum({child('Packed Item', 'qty')}) as units"]
        return [lambda w=w: by_names(lambda b: self.door.rows(TILL, fields, every + w + [[TILL_LINE, "item_code", "in", b]], group_by=by), codes) for w in (open_, kept)] + [
            lambda: by_names(lambda b: self.door.rows(TILL, parts, every + [open_[0], ["transaction_mode", "!=", "Order"], ["Packed Item", "item_code", "in", b]], group_by=by.replace(TILL_LINE, "Packed Item")), codes)]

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
