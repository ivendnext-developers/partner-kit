"""S35 — *Send to store*: the partner's service behind the shop's Desk button (standard library only).

    POST /press/route   the shop's signed press (``desk_action/1``)  →  200 {"message": …, "refresh": true}
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many shops: the app template's handshake (shops.py)

On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"; ``lambda_handler`` below): it only
answers presses.

For the one draft Sales Order in the press it reads the order with the app's own integration user's key (that user's
rights, never the pressing user's), walks the order's territory up the tree to the first Serving store, and writes that
warehouse on the order and on every line, then answers. Where the territory (or one above it) says *Ship from: The nearest
store with the stock* (1.2.0), it reads the shop's district tree, its Serving stores and their stock (Bin: in stock less
reserved for submitted orders) and writes the territory's own store if it holds every line, else the nearest store that
does; if none does, the territory's own store, and the answer says so. The write carries the order's ``modified`` as read, so the
shop refuses it if the order changed meanwhile; the service reads it once more without writing, answers Already if a
second press routed it meanwhile, and otherwise asks the agent to reload: it never writes over someone's edit. A press repeated (a retry, a second click, two copies of the function) finds the order already routed
and writes nothing but its delivery fee, worked out again: the routing is the same every time, so no press needs remembering. The shop's save may change the
total (a store's own item tax, a price limited to a warehouse): the answer then says so.

Since 1.5.0 the same press puts the district's delivery fee on the order: a territory names one of Desk's own Shipping Rules
(*Delivery fee rule*), the save that sends the order carries it, the shop works the fee out, and a second save takes the rule
off again, so that a part delivery does not charge it anew (route.py, *the delivery fee*). Since 1.6.0 the district also says whether the fee
is taxed as the goods are (*Tax on the delivery fee*): its tax rows go in the first save, and no tax template is needed.

ONE SHOP (an env file):
    PP_BASE, PP_KEY, PP_SECRET (the integration user), PP_POINT_SECRET (handed back at install as pp_cco:sub:route),
    PP_PORT (8147)
MANY SHOPS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_cco), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
                       Each shop connects itself after its install and hands over the press's secret
                       (<app>:sub:route) and the key of the app's own user (the install made it)
                       ("user:<email>"); every call names its shop (X-iVendNext-Site).
CCO_PREFIX (default PP CCO; IVENDNEXT CCO for the library's app) · PORT (default 8080)

    python3 service/app.py service/.env.local
"""

from __future__ import annotations

import concurrent.futures
import datetime
import http.client
import json
import os
import re
import sys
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
import route  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

SUB = "route"           # the manifest's extension_subscriptions[].key; its secret is "<app>:sub:route"
STALE = "TimestampMismatchError"     # the shop's refusal of a write whose ``modified`` is not the order's own
BUSY = ("QueryDeadlockError", "QueryTimeoutError")      # another save held the order: not the order's fault
# What the service asks for of an order (1.4.0). An order opened by its name, and the answer to a PUT of it, bring the customer's
# name, tax ID, phone, e-mail and both addresses: so the header is asked for by these fields, and saved with ``bulk_update``.
HEADER = ["name", "docstatus", "modified", "company", "territory", "set_warehouse", "transaction_date", "currency", "conversion_rate",
          "price_list_currency", "plc_conversion_rate", "selling_price_list", "tax_category", "taxes_and_charges", "shipping_rule", "grand_total", "rounded_total"]
# Its three tables: a save replaces a table with the rows it is sent, so before a save every row is read whole (a line's cost, margin
# and supplier with it). After one, the fields the reply is worked out from.
TABLES = {"items": ("Sales Order Item", ["name", "item_code", "warehouse", "qty", "uom", "conversion_factor", "rate", "net_rate", "amount",
                                         "item_tax_template", "item_tax_rate"]),
          "packed_items": ("Packed Item", ["name", "warehouse"]),
          "taxes": ("Sales Taxes and Charges", ["name", "charge_type", "account_head", "rate", "tax_amount", "description", "row_id"])}
APP_NAME = "Send to store"
NOT_SET_UP = (f"{APP_NAME} is not set up yet: no key from this iVendNext site has reached it. Ask your manager to check that the "
              "app's user has its key and, if the site could not reach the app, or a key was lost or changed, to press Connect again on the app.")
REFUSED = f"{APP_NAME} may not read or change this order. Ask your manager to check the app's user, its role and its API key."
CONNECT_AGAIN = " Then press Connect again on the app."    # many shops: a new key reaches the service only that way
NO_RIGHT = (f"{APP_NAME} may not read everything this order's save reads: the app's role is missing a read right. Ask "
            "your manager to update the app (App library, Update), then press Send to store again.")
NO_TERRITORY = "This order has no territory. Choose the customer's territory on the order, save it, and press Send to store again."
SUBMITTED = ("This order is already submitted, so it was not changed. To send it to another store, cancel and amend it, "
             "then press Send to store on the draft.")
GONE = "This order is no longer there. Reload the page."
CHANGED = "This order changed while it was being sent. Reload it and press Send to store again."
NOT_SAVED = "iVendNext would not save this order. Open it, change a line and press Save to see why, then press Send to store again."


def no_district(territory: str) -> str:
    return route._fit(f"{territory} is not a district: no store can be set on it. Choose the customer's district in Territory "
                      "(Address & Contact tab), save the order, and press Send to store again.")


def no_rate(store: str, item: str) -> str:
    return route._fit(f"This order was not sent: {store} has no sales tax set for {item}, so its tax cannot be worked out "
                      "there. Ask your manager to add the store's row in Taxes on the item or its item group, then press "
                      "Send to store again.")


def no_store(territory: str) -> str:
    return route._fit(f"No store serves {territory} or the territories above it. Ask your manager to set Serving store "
                      "on the territory, then press Send to store again.")


def no_stock_no_store(territory: str) -> str:
    return route._fit(f"No store has every line of this order in stock, and no store serves {territory} or the territories "
                      "above it. Ask your manager to set Serving store on the territory, or press again when the stock is in.")


def unread(store: str) -> str:
    return route._fit(f"This order now ships from {store}, but its new total and sales tax could not be read. Check both on the order "
                      "before you tell the customer the total.")


def unread_fee(store: str) -> str:
    return route._fit(f"This order now ships from {store}, but its new total and delivery fee could not be read. Press Send to store once more "
                      "before you submit it or tell the customer the total.")


def not_taken(store: str) -> str:
    return route._fit(f"{store} cannot ship this order. Ask your manager to check that it is a store of this order's "
                      "company, not a group and not disabled, then press Send to store again.")


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code = code            # the shop's HTTP status, when it answered one
        self.kind = kind            # the type of the error a save was refused with, never its message


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


class Tenant:
    """The service's only door into iVendNext: the record API, as the integration user (token key:secret)."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = 3):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _get(self, path: str, query: dict | None = None) -> dict:
        url = "/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        url += "?" + urllib.parse.urlencode(query) if query else ""     # a list read's; a record's name stays one segment
        return self._send("GET", url, None, path.split("/")[0])

    def _send(self, method: str, url: str, body: dict | None, what: str) -> dict:
        req = urllib.request.Request(self.base + url, data=json.dumps(body).encode() if body is not None else None, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            e.close()
            raise TenantError(f"{method} {what} -> HTTP {e.code}", e.code) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None   # the outcome is unknown

    def _doc(self, doctype: str, name: str) -> dict:
        try:
            data = self._get(f"{doctype}/{name}")["data"]
        except (KeyError, TypeError):
            raise TenantError(f"GET {doctype} -> an answer with no record") from None
        if not isinstance(data, dict):
            raise TenantError(f"GET {doctype} -> an answer with no record")
        return data

    def header(self, name: str) -> dict:
        """The order's header, by its named fields."""
        got = self.rows("Sales Order", HEADER, [["name", "=", name]])
        if not got:
            raise TenantError("GET Sales Order -> no such order", 404)
        return got[0]

    def order(self, name: str, saved: bool = False) -> dict:
        """The order: its header by named fields, its tables whole and in their own order. ``saved``: as it stands after a save,
        by named fields alone. The header is read first, so an edit between the reads makes the shop refuse the write."""
        tables = [lambda field=field, child=child, named=named: self.rows(
            child, named if saved else ["*"], [["parent", "=", name], ["parenttype", "=", "Sales Order"], ["parentfield", "=", field]],
            order_by="idx asc", parent="Sales Order") for field, (child, named) in TABLES.items()]
        first, *rest = together([lambda: self.header(name), *tables]) if saved else [self.header(name), *together(tables)]
        return {**first, **dict(zip(TABLES, rest))}

    def territory(self, name: str) -> dict:
        return self._doc("Territory", name)

    def warehouse(self, name: str) -> dict:
        return self._doc("Warehouse", name)

    def rules(self, names: list) -> dict:
        """{name: the Shipping Rule by its named fields}; one that is gone is left out. A role that may not read them (HTTP 403)
        gives each as an empty record: such a rule is never put on an order."""
        try:
            return {r["name"]: r for r in self.rows("Shipping Rule", route.RULE, [["name", "in", names]])}
        except TenantError as e:
            if e.code != 403:
                raise
            return {n: {} for n in names}

    def any_fee(self) -> bool:
        """Some territory names a Delivery fee rule: the retailer uses the fee. A site not yet updated has no such field and answers
        403; whatever this read answers, the press goes on without a word about a fee."""
        try:
            return bool(self.rows("Territory", ["name"], [[route.FEE, "is", "set"]], most="1"))
        except TenantError:
            return False

    def rows(self, doctype: str, fields: list, filters: list | None = None, group_by: str = "", order_by: str = "",
             parent: str = "", most: str = "0", or_filters: list | None = None) -> list:
        """Every record of ``doctype`` (the list read, all pages), the named fields only; an empty field is left out, as a record
        read leaves it out. ``parent``: the record type whose rows ``doctype`` holds; its rights are the ones asked for. ``most``: 0 is every row."""
        q = {"fields": json.dumps(fields), "limit_page_length": most}
        if filters:
            q["filters"] = json.dumps(filters)
        if or_filters:
            q["or_filters"] = json.dumps(or_filters)
        if group_by:
            q["group_by"] = group_by
        if order_by:
            q["order_by"] = order_by
        if parent:
            q["parent"] = parent
        try:
            data = self._get(doctype, q)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"GET {doctype} -> an answer with no rows") from None
        if not isinstance(data, list):
            raise TenantError(f"GET {doctype} -> an answer with no rows")
        return [{k: v for k, v in r.items() if v is not None} for r in data if isinstance(r, dict)]

    def tree(self) -> dict:
        """The shop's district tree: {territory: {parent_territory, Serving store}}."""
        return {r["name"]: r for r in self.rows("Territory", ["name", "parent_territory", route.FIELD]) if r.get("name")}

    def stores(self, names: list) -> dict:
        """{warehouse: its company, group and disabled flags} for the named warehouses that exist."""
        got = together([lambda part=part: self.rows("Warehouse", ["name", "company", "is_group", "disabled"], [["name", "in", part]])
                        for part in _chunks(names)])
        return {r["name"]: r for rows in got for r in rows if r.get("name")}

    def stock(self, items: list, stores: list) -> dict:
        """{(item, warehouse): free stock}: what is on the store's shelf (Bin), less what submitted orders reserve, less what
        its tills sold or hold for a customer (``held_by_tills``). No row is none. The reads are made side by side."""
        few = stores if len(_chunks(stores)) == 1 else None     # a short list of stores is a filter; a chain's long one is applied here
        near = stores if len(urllib.parse.quote_plus(json.dumps(stores))) <= URL_PART // 2 else None      # held_by_tills writes it twice
        parts = _chunks(items)
        where = [["warehouse", "in", few]] if few else []
        bins = [lambda its=its: self.rows("Bin", ["item_code", "warehouse", "actual_qty", "reserved_qty"],
                                          [["item_code", "in", its]] + where) for its in parts]
        lately = ["posting_date", ">=", (datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=NOT_BOOKED_DAYS)).isoformat()]

        def till_rows(doctype, fields, filters, **more):
            return self.rows(doctype, fields, filters + ([lately] if NOT_BOOKED in filters else []), **more)

        got = together(bins + [read for its in parts for read in held_by_tills(till_rows, its, near)])
        out: dict = {}
        for r in (r for rows in got[:len(bins)] for r in rows):
            out[(r.get("item_code"), r.get("warehouse"))] = route._n(r.get("actual_qty")) - route._n(r.get("reserved_qty"))
        for r in (r for rows in got[len(bins):] for r in rows):
            k = (r.get("item_code"), r.get("warehouse"))
            out[k] = out.get(k, 0.0) - route._n(r.get("qty"))
        mine = set(stores)
        return {k: v for k, v in out.items() if k[1] in mine}

    def tax_at(self, order: dict, line: dict, store: str, template: str = "") -> dict:
        """The line's Item Tax Template and rates at ``store``, worked out by iVendNext: its own *item details*, the read
        Desk's form makes as a line is entered (the item's tax rows, else its item group's; by warehouse, tax category, date
        and price). ``{}`` when it finds none there. With ``template``, that template's rates for the line. Nothing is written by it."""
        ask = {k: order.get(k) for k in ("company", "currency", "conversion_rate", "price_list_currency", "plc_conversion_rate",
                                         "selling_price_list", "transaction_date", "tax_category")}
        ask.update({k: line.get(k) for k in ("item_code", "qty", "uom", "conversion_factor", "rate", "net_rate", "item_tax_template")})
        ask.update({"doctype": "Sales Order", "name": order.get("name"), "child_doctype": "Sales Order Item", "ignore_pricing_rule": 1,
                    "set_warehouse": store, "warehouse": store, **({"item_tax_template": template} if template else {})})
        got = self._send("POST", "/api/method/ivendnext_mpos.api.v1.get_item_details", {"args": ask}, "item details").get("message")
        if not isinstance(got, dict):
            raise TenantError("POST item details -> an answer with no details")
        if template:            # with no template of its own the answer's rates are those of the template it was sent
            return {"item_tax_rate": got.get("item_tax_rate")}
        return {k: got[k] for k in ("item_tax_template", "item_tax_rate")} if got.get("item_tax_template") else {}

    def non_stock(self, items: list) -> set:
        """The named items that are not stock items (a service in a bundle): they need no stock anywhere."""
        return {r["name"] for part in _chunks(items) for r in self.rows("Item", ["name", "is_stock_item"], [["name", "in", part]])
                if r.get("name") and not r.get("is_stock_item")}

    def write(self, name: str, body: dict) -> None:
        """Save the order. ``bulk_update`` answers with no record, only with what the shop refused, as this
        call sent it, and why. It answers 200 to a refusal too, so a refusal is raised here with the status a PUT has."""
        out = self._send("POST", "/api/method/ivendnext_mpos.api.v1.bulk_update",
                         {"docs": json.dumps([{**body, "doctype": "Sales Order", "docname": name}])}, "save")
        got = out.get("message") if isinstance(out, dict) else None
        failed = got.get("failed_docs") if isinstance(got, dict) else None
        if not isinstance(failed, list):
            raise TenantError("POST save -> an answer with no outcome")
        if failed:
            kind = (re.findall(r"^(?:\w+\.)*(\w+Error)\b", str(failed[0].get("exc") or ""), re.M) or [""])[-1]
            said = str(out.get("_server_messages") or "[]") != "[]" and kind not in BUSY      # words for a person: the order's own fault
            raise TenantError("POST save -> refused", {"PermissionError": 403, "DoesNotExistError": 404}.get(kind, 417 if said else 500), kind)


URL_PART = 1200     # bytes of one encoded name list in a list read's address: two lists and the fields stay well under
                    # the 4 KB request line a site's web server takes (a chain's 150 stores, Arabic names included)


def _chunks(names: list) -> list:
    """``names`` in groups whose encoded list fits URL_PART, so no read's address is too long for the site."""
    out, part = [], []
    for n in names:
        if part and len(urllib.parse.quote_plus(json.dumps(part + [n]))) > URL_PART:
            out.append(part)
            part = []
        part.append(n)
    return out + [part] if part else out


WAIT_S = (1, 1, 2, 3, 4, 0)     # a save slower than the service's own wait: the seconds after each look at the order; then the press gives up
READERS = 6         # list reads made side by side: a press waits for one round of them, not for each


def together(calls: list) -> list:
    """Each call's answer, in order, the calls made side by side; the first failure is raised."""
    if not calls:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(READERS, len(calls))) as pool:
        return list(pool.map(lambda f: f(), calls))


# A till sale not booked yet is normally from a day still open or just closed. Looked for in every sale a chain ever rang, a best-seller's
# read outlasts the 3 seconds a press gives it (a million sales, bench, 30 Dec); from this many days back it does not. S74's and
# S73's, word for word (tests hold them together): a defect here is a defect there.
NOT_BOOKED, NOT_BOOKED_DAYS = ["consolidated_invoice", "is", "not set"], 14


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


def tenant_of(url: str, key: str) -> Tenant:
    """A shop's door from the key the shop's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def _warning(body: str) -> dict:
    return {"message": {"title": APP_NAME, "body": body, "level": "warning"}}


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("CCO_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's field is not the sample's: every territory would read empty
            raise SystemExit("IVN_LIBRARY_APP is set but CCO_PREFIX is not (IVENDNEXT CCO for the App library's app)")
        route.use_prefix(prefix or "PP CCO")
        self.tenants = tenants
        if self.app:                                    # many shops: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one shop, from the settings
            self.secret, self.tenant = oneshop.settings(conf, ["PP_POINT_SECRET"])["PP_POINT_SECRET"], tenant

    def caller(self, headers) -> tuple[str, list[str], object | None]:
        """(the shop's name, the secrets its press may be signed with, its door: None until it handed over a user's key)."""
        if not self.app:
            return "-", [self.secret], self.tenant
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{SUB}")]
        users = sorted(k for k in (record or {}).get("secrets") or {}
                       if k.startswith("user:"))
        door = self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None
        return site or "", secrets, door

    def route_order(self, door, name: str) -> dict:
        """Read the order, find its store, check it, write once; a stale write is answered in words, never retried."""
        order = door.order(name)
        if order.get("docstatus") != 0:
            return _warning(SUBMITTED)
        territory = order.get("territory")
        if not territory:
            return _warning(NO_TERRITORY)

        above = {}

        def read(t):            # a territory up the tree that is gone ends the walk: nothing above it is named
            try:
                above[t] = door.territory(t)
            except TenantError as e:
                if e.code == 404:
                    return {}
                raise
            return above[t]

        store, named_by, how, *asks = route.walk(territory, read)     # ``asks``: the district's fee rule, and the tax on its fee
        need = {}
        if how == route.NEAREST:
            parts = sorted({p.get("item_code") for p in order.get("packed_items") or [] if p.get("item_code")})
            need = route.need_of(order, door.non_stock(parts) if parts else set())
        if need:                # Ship from: the nearest store with the stock (an order with no stock line routes as 1.1)
            return self.route_by_stock(door, name, order, store, named_by, need, asks)
        if not store:           # the tree's top cannot be edited, so nobody can set a store on it: the order needs a district
            top = territory in above and not above[territory].get("parent_territory")
            return _warning(no_district(territory) if top else no_store(territory))
        if route.routed(order, store):
            return self.there(door, name, order, store, named_by, asks=asks)
        try:            # the shop takes a group or another company's warehouse on a DRAFT and refuses it only at submit
            wh = door.warehouse(store)
        except TenantError as e:
            if e.code == 404:
                return _warning(not_taken(store))
            raise
        if not route.can_ship(wh, order):
            return _warning(not_taken(store))
        return self.write(door, name, order, store, named_by, asks=asks)

    def route_by_stock(self, door, name: str, order: dict, home, named_by, need: dict, asks=(None, "")) -> dict:
        """The territory's own store if it holds every line, else the nearest Serving store that does (the shop's own tree
        is the map); a store that cannot ship (a group, disabled, another company's, gone) is never chosen. If none holds
        every line the territory's own store takes the order, as 1.1 did, and the answer says so."""
        tree = door.tree()
        near = route.by_distance(order["territory"], tree)      # the territory's own store is one of them
        whs = door.stores(near) if near else {}
        ok = [s for s in near if s in whs and route.can_ship(whs[s], order)]
        stock = door.stock(sorted(need), ok) if ok else {}
        pick = route.choose(home if home in ok else None, ok, need, stock)
        if pick is None:
            if not home:
                top = not (tree.get(order["territory"]) or {"parent_territory": "?"}).get("parent_territory")
                return _warning(no_district(order["territory"]) if top else no_stock_no_store(order["territory"]))
            if home not in ok:
                return _warning(not_taken(home))
            pick, why = home, route.SHORT
        else:
            why = "" if pick == home else route.STOCKED if home in ok or not home else route.OWN_OUT
        if route.routed(order, pick):
            return self.there(door, name, order, pick, named_by, why, asks)
        return self.write(door, name, order, pick, named_by, why, asks)

    @staticmethod
    def fee(door, order: dict, asks) -> dict | None:
        """What this press does about the delivery fee (``route.fee_of``); None when no territory of the retailer has a rule."""
        rule, tax = asks
        if not rule and not door.any_fee():
            return None
        names = sorted({n for n in (rule, order.get("shipping_rule")) if n})
        return {**route.fee_of(order, rule, door.rules(names) if names else {}), "tax": tax}

    def there(self, door, name: str, order: dict, store: str, named_by, why: str = "", asks=(None, "")) -> dict:
        """The order already ships from its store. Its fee is worked out again (a line may have changed since), and its store's tax
        rows are added if its tax was lost on the way there (this app did that before 1.3.0, between two stores with different tax
        accounts), or if the tax has been set since the order was entered. With none to do, nothing is written."""
        fee = self.fee(door, order, asks)
        lost = route.lost(order)
        tax = {} if lost else self.set_since(door, order, store)
        body = {"taxes": route.tax_rows(order, order["items"])} if lost else route.plan(order, store, tax) if tax else {}
        if not route.with_fee(body, order, fee):
            return route.already(store, named_by, why, order, self.tills_tax(door, order, store), route.fee_words(fee, order, order))

        def say(saved, words):
            if lost or tax:
                return route.put_right(order, store, saved, words, *((self.tills_tax(door, saved, store), "" if words else route.carries(saved), True) if tax else ()))
            return route.already(store, named_by, why, saved, self.tills_tax(door, saved, store), words, order if saved is not order else None)
        return self.save(door, name, order, body, say, store, named_by, why, {**fee, "late": True} if fee and tax else fee)

    def set_since(self, door, order: dict, store: str) -> dict:
        """{line name: its tax at ``store``} for an order entered before its tax was set, as the form would add it now; {} when there is still
        none, or it is not for this app to add. A read that gets no answer ends the press: its fee's save would give the lines their templates with
        no tax row, and no later press could tell that nobody had taken the tax off."""
        if not route.never_taxed(order):
            return {}
        try:
            tax, _ = self.tax_there(door, order, store)
        except TenantError as e:
            if e.code != 417:                       # 417: an item disabled since; the order is answered as before
                raise
            return {}
        return tax if any(v for t in tax.values() for v in route.rates(t).values()) and not route.by_hand(order, tax) else {}

    @staticmethod
    def tills_tax(door, order: dict, store: str) -> str:
        """The note when lines of the order have no tax: the items' own tax is set at this store, and a person took it off or it was set since; or
        the store's tills charge it (its Warehouse's own template, which Desk never reads); else "". The order is saved by now, so a read that fails says nothing."""
        lines = route.untaxed(order)
        if not lines:
            return ""
        same = {(ln["item_code"], ln.get("net_rate")): ln for ln in lines}
        try:
            now = dict(zip(same, together([lambda ln=ln: door.tax_at(order, ln, store) for ln in same.values()])))
            off = [ln["item_code"] for ln in lines if any(route.rates(now[(ln["item_code"], ln.get("net_rate"))]).values())]
            if off:
                return "" if route.by_hand(order, now) else route.left_off(order, off)
            own = door.warehouse(store).get("custom_item_tax_template")
            charged = own and any(route.rates(door.tax_at(order, lines[0], store, own)).values())
        except TenantError:
            return ""
        return route.not_set(store, lines[0]["item_code"]) if charged else ""

    def tax_there(self, door, order: dict, store: str) -> tuple[dict, str]:
        """({line name: its tax at ``store``}, why the order may not go there). An order with no tax on it, on its rows or its
        lines, still asks: the new store may tax what the first did not. A line whose tax a person took off does not (``route.freed``)."""
        every = [ln for ln in order.get("items") or [] if ln.get("item_code") and ln.get("name")]
        out = {ln["name"]: route.NO_TEMPLATE for ln in every if route.freed(order, ln)}
        lines = [ln for ln in every if ln["name"] not in out]
        same = {}               # one question for each item at each price
        for ln in lines:
            same.setdefault((ln["item_code"], ln.get("item_tax_template"), ln.get("net_rate"), ln.get("rate")), ln)
        got = dict(zip(same, together([lambda ln=ln: door.tax_at(order, ln, store) for ln in same.values()])))
        own = None
        for ln in lines:
            tax = got[(ln["item_code"], ln.get("item_tax_template"), ln.get("net_rate"), ln.get("rate"))]
            if tax:
                out[ln["name"]] = tax
            elif route.taxed(order, ln):        # taxed where it is, and no tax found there: right only when that store's own
                own = own if own is not None else door.warehouse(store).get("custom_item_tax_template") or ""    # template is on it
                if ln["item_tax_template"] != own:
                    return {}, no_rate(store, ln["item_code"])
        return out, ""

    def write(self, door, name: str, order: dict, store: str, named_by, why: str = "", asks=(None, "")) -> dict:
        """Write the order to ``store`` once, with that store's tax; an order whose tax cannot be told there is not sent."""
        try:
            tax, not_sent = self.tax_there(door, order, store)
        except TenantError as e:
            if e.code == 417:                   # an item disabled or past its end of life since: the save would refuse it too
                return _warning(NOT_SAVED)
            raise
        if not_sent:
            return _warning(not_sent)
        return self.save(door, name, order, route.plan(order, store, tax),
                         lambda saved, words: route.sent(order, store, named_by, saved, why, self.tills_tax(door, saved, store), words),
                         store, named_by, why, self.fee(door, order, asks))

    def save(self, door, name: str, order: dict, base: dict, say, store: str, named_by, why: str, fee: dict | None = None) -> dict:
        """One write of ``base`` and the fee's rule, carrying ``modified`` as read; a stale write is answered, never retried. Then a
        second, of the header alone, takes the rule off again: whatever the first was answered, no rule of this press is left on the
        order. ``say(saved, words)`` is the reply, worked out from the order read again: the save's answer holds none of it."""
        body = route.with_fee(base, order, fee)
        if not body:                                # the site refused the rule, and nothing else is to be written
            return say(order, route.fee_words(fee, order, order))
        put, body = body.get("shipping_rule"), {**body, "modified": order["modified"]}
        try:
            door.write(name, body)
        except TenantError as e:
            if e.kind == STALE:                 # someone saved it meanwhile: never write over their edit, nor retry;
                now = door.order(name, saved=True)      # a second press (a double click, another copy) may just have routed it
                if put and now.get("shipping_rule") == put and fee["why"] == "set":     # the other press's, or one cut short
                    self.take_off(door, name, now, put)
                if route.routed(now, store) and not route.lost(now) and not ((fee or base.get("items")) and route.routed(order, store)):
                    return route.already(store, named_by, why, now)
                return _warning(CHANGED)
            if e.code is None and (not put or not self.landed(door, name, order)):      # no answer: the outcome is unknown
                raise
            saved = self.reread(door, name, order, put) if e.code is None else door.order(name, saved=True)
            if saved and (saved["modified"] == order["modified"] or not route.routed(saved, store)):    # else a refusal after the write: it stands (``bulk_update``)
                if e.code == 417 and put:       # the rule may be why (another country's, a weight in mixed units): the order goes without it
                    return self.save(door, name, order, base, say, store, named_by, why, route.refused(fee))
                if e.code == 417:               # the order's own fault (a field the shop now requires): never its text
                    return _warning(NOT_SAVED)
                raise
        else:
            saved = self.reread(door, name, order, put)
        if not saved:                           # never *did not answer*, nor *Sent* with its total and tax unseen
            return {"refresh": True, **_warning((unread_fee if put else unread)(store))}
        now = saved.get("shipping_rule")
        if put and now and now != put:          # someone chose another rule between the save and the read: it is theirs
            return {"refresh": True, **_warning(CHANGED)}
        return say(saved, route.fee_words(fee, order, saved, not put or not now or self.take_off(door, name, saved, put)))

    def reread(self, door, name: str, order: dict, put: str | None) -> dict | None:
        """The order as saved; None when it cannot be read again, and then a rule of this press is taken off all the same."""
        try:
            return door.order(name, saved=True)
        except TenantError:
            if put:
                self.landed(door, name, order, put)
            return None

    def landed(self, door, name: str, order: dict, put: str = "") -> bool:
        """A save that was not answered, or not read again: look at the order until the save is on it. With ``put``, take that rule off."""
        for wait in WAIT_S:
            try:
                now = door.header(name)
                if now["modified"] != order["modified"]:
                    return self.take_off(door, name, now, put) if put and now.get("shipping_rule") == put else True
            except TenantError:
                pass
            time.sleep(wait)
        return False

    @staticmethod
    def take_off(door, name: str, now: dict, put: str) -> bool:
        """The rule this press put on the order comes off: the header alone, on the order as it stands (``now``). True: it is off."""
        for _ in range(2):                      # a save of someone else's in between: once more, on the order as they left it
            try:
                door.write(name, {"shipping_rule": "", "modified": now["modified"]})
                return True
            except TenantError:
                try:
                    now = door.header(name)
                except TenantError:
                    return False
                if now.get("shipping_rule") != put:
                    return True
        return False

    def press(self, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site, secrets, door = self.caller(headers)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(route.verify(ts, sig, raw, s) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the point itself does not run
            return testcall.answer(SUB)
        try:
            body = json.loads(raw)
            name = route.order_of(body)
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if door is None:
            return 200, _warning(NOT_SET_UP)
        try:
            return 200, self.route_order(door, name)
        except TenantError as e:
            if e.code == 401:           # the shop did not take the app's key: say so
                return 200, _warning(REFUSED + (CONNECT_AGAIN if self.app else ""))
            if e.code == 403:           # the key is good, a right is missing: the app's update brings its rights
                return 200, _warning(NO_RIGHT)
            if e.code == 404:
                return 200, _warning(GONE)
            # the shop tells the user "did not answer in time. Check the record before you try again": true, because
            # a write may have landed; a second press finds the order routed, and adds no second fee
            return 502, {"error": str(e)}

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
        """One call: (status, answer). The web server below and the function entry both call this."""
        if method == "GET":
            return (200, {"ok": 1}) if path == "/health" else (404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return shops.handle(self.store, self.app, path, headers, raw)
        if path == "/press/route":
            return self.press(headers, raw)
        return 404, {"error": "not found"}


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
    elif all(oneshop.value(conf, k) for k in ("PP_BASE", "PP_KEY", "PP_SECRET", "PP_POINT_SECRET")):
        svc = Service(conf, Tenant(conf["PP_BASE"], conf["PP_KEY"], conf["PP_SECRET"]))
    else:
        raise SystemExit("set PP_BASE, PP_KEY, PP_SECRET and PP_POINT_SECRET (one shop), or IVN_LIBRARY_APP with a store "
                         "(many shops): the app does not start without a way to check a press")
    srv = ThreadingHTTPServer(("0.0.0.0", int(conf.get("PP_PORT") or conf.get("PORT") or 8147)), make_handler(svc))
    print(f"s35 send to store on :{srv.server_port} ({'many shops, ' + svc.app if svc.app else 'one shop'}, "
          f"field {route.FIELD})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
