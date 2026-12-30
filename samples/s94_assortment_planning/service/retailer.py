"""S94 — the retailer as the service sees it: the only door into iVendNext (``Tenant``), and what a piece of work reads of one
retailer (``Site``). ``app.py`` holds the work, ``page.py`` the page *Range plan*.

The door and the names read in batches are S75's (``samples/s75_aged_stock/service/app.py``), kit ``main`` ``b658b396``: a defect
here is a defect there — report it on the Partner Programme's board.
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

import rng
import send

READ_S, REPORT_S, WRITE_S = 30.0, 110.0, 110.0      # one read; one store's report; one write of many records
READERS = 3                          # stores read at once: more is no faster (50,000 items a store: 3 in 17 s, 6 in 40 s)
BATCH, NAMES_BYTES = 100, 2400       # names in one read's filter, and their length in its address: a site refuses a line over 4,094 bytes
INSERTS, UPDATES = 200, 500          # records in one call: the site's own limit for new ones
REQUESTS = 20                        # requests of up to 500 lines each in one read
REPORT, WRITER, DRAFTER = "Reorder Levels by Store", "set_reorder_levels", "replenishment_draft"
API = "ivendnext_mpos.api.v1."
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (S71's)
AGENTS, REPLENISHMENT = "Retail AI Agents", "Replenishment"
ITEM_FIELDS = ["name", "item_name", "item_group", "variant_of", "has_variants", "stock_uom", "disabled", "end_of_life", "is_stock_item", "lead_time_days", "min_order_qty", "purchase_uom", "default_material_request_type", "brand"]


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = "", words: str = ""):
        super().__init__(msg)
        self.code = code            # the retailer's HTTP status, when it answered one
        self.kind = kind            # the retailer's error type (exc_type)
        self.words = words          # what the retailer's site says to a person, shown to that person and never logged


TOUCHED_S = 15 * 60                  # how far back a pass looks for a request or a transfer somebody has just moved
PRESS_S = 7.5                        # what a press may take: Desk waits 10 seconds


class Late(Exception):
    """The time this piece of work had is used up."""


class Changed(Late):
    """A line was changed while the change was worked out: it starts again."""


class Wrong(Exception):
    """What must be put right on the lines before the change can be sent."""

    def __init__(self, lines: list):
        super().__init__(len(lines))
        self.lines = lines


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
    """The service's only door into iVendNext: the record API and the wrapper names, as the integration user."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = READ_S):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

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
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout or self.timeout) as r:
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
        return [r for r in self._data("GET", doctype, query=query, kind=list, timeout=REPORT_S) if isinstance(r, dict)]

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body, timeout=WRITE_S)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body, timeout=WRITE_S)

    def delete(self, doctype: str, name: str) -> None:
        self._open("DELETE", f"{self.base}/api/resource/{urllib.parse.quote(doctype, safe='')}/{urllib.parse.quote(name, safe='')}", doctype, None)

    def call(self, method: str, timeout: float = WRITE_S, **args):
        """One of iVendNext's wrapper names; its answer's ``message``."""
        return self._open("POST", f"{self.base}/api/method/{API}{method}", method, json.dumps(args).encode(), timeout).get("message")

    def insert_many(self, docs: list) -> list:
        out = []
        for i in range(0, len(docs), INSERTS):
            out += self.call("insert_many", docs=docs[i:i + INSERTS]) or []
        return out

    def update_many(self, doctype: str, docs: list) -> list:
        """Many records saved, each on its own; the names of those the site refused."""
        lost = []
        for i in range(0, len(docs), UPDATES):
            answer = self.call("bulk_update", docs=json.dumps([{"doctype": doctype, "docname": d["name"], **{k: v for k, v in d.items() if k != "name"}} for d in docs[i:i + UPDATES]]))
            if not isinstance(answer, dict) or not isinstance(answer.get("failed_docs"), list):
                raise TenantError(f"POST {doctype} -> an answer that says nothing of the save")
            lost += [(f.get("doc") or {}).get("docname") for f in answer["failed_docs"]]
        return lost

    def report(self, name: str, filters: dict, timeout: float = REPORT_S) -> list:
        """The report's rows, run now: also once iVendNext has moved it to the background, as it does after one run of over 15 seconds, anyone's (S54's, a defect here is a defect there)."""
        msg = self.call("run_report", timeout, report_name=name, filters=filters, ignore_prepared_report=1)
        if not isinstance(msg, dict) or msg.get("prepared_report") or not isinstance(msg.get("result"), list):
            raise TenantError(f"POST {name} -> no rows")
        return [r for r in msg["result"] if isinstance(r, dict) and r.get("item_code")]


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def together(calls: list, most: int = 8) -> list:
    """Each call's answer, in order, the calls made side by side; the first failure is raised."""
    if not calls:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(most, len(calls))) as pool:
        return list(pool.map(lambda f: f(), calls))


def batches(names, most: int = NAMES_BYTES) -> list:
    """The names in lists of at most BATCH, each no longer in an address than ``most`` bytes."""
    out, room = [], 0
    for name in sorted({x for x in names if x}):
        size = len(urllib.parse.quote_plus(json.dumps(name))) + 4
        if not out or len(out[-1]) == BATCH or size > room:
            out.append([])
            room = most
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
        clusters, stores, agents, stock, system = together([
            lambda: door.rows(rng.CLUSTER, ["name", "item_group", "known_stores", "most_options", f"{child(rng.CLUSTER_STORE, 'store')} as store"], []),
            lambda: door.rows("Warehouse", ["name", "company", "email_id", "custom_is_retail_store", "lft", "rgt", "warehouse_type", "is_rejected_warehouse"], [["is_group", "=", 0], ["disabled", "=", 0]]),
            lambda: door.doc(AGENTS, AGENTS), lambda: door.doc("Stock Settings", "Stock Settings"), lambda: door.doc("System Settings", "System Settings")])
        self.stores = {w["name"]: w for w in stores}
        self.clusters, self.known, self.about, self.most = {}, {}, {}, {}      # {cluster: its stores}, those its plan knows, the category it is for, the most options its planner wants
        for r in clusters:
            self.about[r["name"]] = r.get("item_group")
            self.known[r["name"]] = r.get("known_stores")
            self.most[r["name"]] = int(rng.num(r.get("most_options")))
            self.clusters.setdefault(r["name"], set()).update({r["store"]} & set(self.stores) if r.get("store") else set())
        self.usual, self.lasts = int(rng.num(agents.get("usual_lead_time"))) or rng.LEAD_TIME, int(rng.num(agents.get("days_each_order_lasts"))) or rng.ORDER_LASTS
        self.submits = bool(rng.num(stock.get("auto_indent")))
        self.drafts = any(a.get("agent") == REPLENISHMENT and rng.num(a.get("enabled")) for a in agents.get("agents") or [])
        try:
            self.zone = zoneinfo.ZoneInfo(system.get("time_zone") or SITE_DEFAULT_ZONE)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            self.zone = datetime.timezone.utc
        self.today = datetime.datetime.fromtimestamp(now, self.zone).date()
        self.week_starts = rng.text(system.get("first_day_of_the_week")) or "Sunday"      # iVendNext's own setting; Sunday as it ships
        self.dates = rng.text(system.get("date_format")).lower()      # how the site writes a date: mm-dd-yyyy
        self.weeks, self.mostly = {}, {}                     # filled by ``sold``
        self.now = now

    # ---- reads ----

    def items(self, names) -> rng.Items:
        """The items named, with the sizes of the styles among them."""
        door, names = self.door, set(names)
        rows = by_names(lambda b: door.rows("Item", ITEM_FIELDS, [["name", "in", b]]), names)
        styles = [r["name"] for r in rows if rng.num(r.get("has_variants"))]
        rows += [r for r in by_names(lambda b: door.rows("Item", ITEM_FIELDS, [["variant_of", "in", b]]), styles) if r["name"] not in names]
        every, sizes = [r["name"] for r in rows], [r["name"] for r in rows if r.get("variant_of")]
        attr, home = "Item Variant Attribute", "Item Default"
        return rng.Items(rows, by_names(lambda b: door.rows("Item", ["name", f"{child(attr, 'attribute')} as attribute", f"{child(attr, 'attribute_value')} as value", f"{child(attr, 'idx')} as idx"], [["name", "in", b]]), sizes),
                         by_names(lambda b: door.rows("Item", ["name", f"{child(home, 'company')} as company", f"{child(home, 'default_warehouse')} as warehouse"], [["name", "in", b]]), every))

    def levels(self, names, stores=None) -> dict:
        """{item: [{store, level, qty, most, stop, kind}]}: the reorder rows as they are typed on each item."""
        t, out = "Item Reorder", {}
        fields = ["name", *(f"{child(t, f)} as {a}" for f, a in (("warehouse", "store"), ("warehouse_reorder_level", "level"), ("warehouse_reorder_qty", "qty"),
                                                                 ("custom_mpos_max_stock_level", "most"), ("custom_mpos_not_ordered_from", "stop"), ("material_request_type", "kind")))]
        for r in by_names(lambda b: self.door.rows("Item", fields, [["name", "in", b]]), names):
            if r.get("store") and (stores is None or r["store"] in stores):
                out.setdefault(r["name"], []).append(r)
        return out

    def held(self, names) -> dict:
        """{(item, store): {in_stock, on_order}}, what a store asked for counted as on its way."""
        return {(b["item_code"], b["warehouse"]): {"in_stock": rng.num(b.get("actual_qty")), "on_order": rng.num(b.get("ordered_qty")) + rng.num(b.get("indented_qty"))}
                for b in by_names(lambda b: self.door.rows("Bin", ["item_code", "warehouse", "actual_qty", "ordered_qty", "indented_qty"], [["item_code", "in", b]]), names)}

    def orders(self, items, stores) -> dict:
        """{(item, store): the numbers of the open requests and orders that hold it}. The app cancels none: a buyer decides."""
        out: dict = {}
        for kind, table, still in (("Material Request", "Material Request Item", [["docstatus", "<", 2], ["status", "not in", ["Stopped", "Cancelled", "Received", "Ordered", "Transferred", "Issued", "Manufactured"]]]),
                                   ("Purchase Order", "Purchase Order Item", [["docstatus", "<", 2], ["status", "in", ["Draft", "On Hold", "To Receive", "To Receive and Bill"]]])):
            for r in by_names(lambda b, k=kind, t=table, s=still: self.door.rows(k, ["name", f"{child(t, 'item_code')} as item", f"{child(t, 'warehouse')} as store"], s + [[t, "item_code", "in", b]]), items):
                if r.get("store") in stores:
                    out.setdefault((r["item"], r["store"]), set()).add(r["name"])
        return out

    def book(self, items) -> rng.Book:
        fields = ["name", "item", "color", "cluster", "store", "in_range", "from_date", "to_date", "stop_on", "similar_item", "similar_color", "range_change"]
        return rng.Book(self.clusters, by_names(lambda b: self.door.rows(rng.RANGE, fields, [["item", "in", b]]), items))

    def options(self, lines: list, clusters=None) -> dict:
        """{cluster: (the options in its range once these lines of a change are in, the most its planner wants, the day they are counted on
        where it is still to come)}, of the clusters that have such a number: those of the lines, or these. It counts the cluster's whole range,
        whatever the item, on the day the last of the change's items has joined it; where the change adds none there, the last that is planned."""
        mine: dict = {}
        for x in lines:
            if x.get("cluster") and not x.get("store"):
                mine.setdefault(x["cluster"], []).append(rng.dated(x, self.today, self.usual, self.lasts))
        most, by = {c: m for c in (mine if clusters is None else clusters) if (m := self.most.get(c))}, {}
        for r in by_names(lambda b: self.door.rows(rng.RANGE, ["name", "item", "color", "cluster", "in_range", "from_date", "to_date", "stop_on"], [["cluster", "in", b], ["in_range", "=", 1]]), most):
            by.setdefault(r["cluster"], []).append(r)
        out = {}
        for c, m in most.items():
            book = rng.Book({}, by.get(c, ()))
            joins = [x["from_date"] for x in mine.get(c, ()) if x["does"] == rng.ADD] or [d for r in by.get(c, ()) if (d := rng.day(r.get("from_date")))]
            for x in mine.get(c, ()):
                book.take(x)
            on = max([self.today, *joins])
            out[c] = (rng.options_on(book.lines.values(), on), m, on if on > self.today else None)
        return out

    def attributes(self, groups) -> tuple[list, dict]:
        """([[an attribute of these item groups' styles, whether it is a color, its values in the retailer's own order]], {style: the places of its
        values, counted through all of them}): what the page filters by. The site adds the sizes up: one row for each style and value."""
        t = "Item Variant Attribute"
        rows = [r for b in batches(groups) for r in self.door.rows("Item", ["variant_of as style", f"{child(t, 'attribute')} as attribute", f"{child(t, 'attribute_value')} as value"],
                                                                  [["item_group", "in", b], ["variant_of", "is", "set"], ["disabled", "=", 0]], group_by="variant_of, attribute, value") if rng.text(r.get("attribute")) and rng.text(r.get("value"))]
        items = rng.Items([], [{"name": (a, v), "attribute": a, "value": v} for a, v in {(rng.text(r["attribute"]), rng.text(r["value"])) for r in rows}])
        self.ranks(items)
        place = {k: (bool(not rng.COLOR.search(k[0])), k[0].casefold(), items.place(k), k[1].casefold()) for k in items.attr}
        order, out, has = sorted(place, key=place.get), [], {}
        for a, v in order:
            if not out or out[-1][0] != a:
                out.append([a, int(bool(rng.COLOR.search(a))), []])
            out[-1][2].append(v)
        at = {k: i for i, k in enumerate(order)}
        for r in rows:
            has.setdefault(r["style"], []).append(at[rng.text(r["attribute"]), rng.text(r["value"])])
        return out, has

    def touched(self, doctype: str, field: str, names) -> set:
        """Those of these of our records that a request or a transfer of the retailer's names in ``field``, saved in the last quarter of an hour: three passes, so that none slips between two. A person
        who has just submitted one opens our record next. One that was deleted leaves nothing to find: the day's own look sees it."""
        since = datetime.datetime.fromtimestamp(self.now - TOUCHED_S, self.zone).strftime("%Y-%m-%d %H:%M:%S")
        return {r["ours"] for r in by_names(lambda b: self.door.rows(doctype, [f"{field} as ours"], [[field, "in", b], ["modified", ">", since]]), names)} if names else set()

    def group_of(self, groups: set) -> str:
        """The smallest item group that holds all of these: the report takes one, and reads less with it."""
        rows = {g["name"]: g for g in self.door.rows("Item Group", ["name", "lft", "rgt"], [])}
        mine = [rows[g] for g in groups if g in rows]
        if not mine:
            return ""
        low, high = min(g["lft"] for g in mine), max(g["rgt"] for g in mine)
        return min((g for g in rows.values() if g["lft"] <= low and g["rgt"] >= high), key=lambda g: g["rgt"] - g["lft"], default={"name": ""})["name"]

    def sold(self, stores, group: str, first, last, wanted: set | None, end: float, told=None) -> dict:
        """{store: {item: the report's line}}, one run for each store. ``weeks`` and ``mostly`` keep what the whole answer says of a
        store: a week's sales of the category, and how most of its levels order."""
        out, stores, lock = {}, sorted(stores), threading.Lock()

        def run(store):
            left = end - time.monotonic()
            if left <= 1:
                raise Late
            f = {"store": [store], "show": ["All"], "from_date": first.isoformat(), "to_date": last.isoformat(), **({"item_group": group} if group else {})}
            try:
                got = self.door.report(REPORT, f, min(REPORT_S, left))
            except TenantError as e:
                if e.code is None and time.monotonic() >= end - 1:
                    raise Late from None
                raise
            kinds = [k for r in got if r.get("level_now") is not None and (k := r.get("request_type"))]
            with lock:
                self.weeks[store] = sum(rng.over_days(r, first, last) for r in got if rng.num(r.get("sold")) > 0) * 7
                self.mostly[store] = min(set(kinds), key=lambda k: (-kinds.count(k), k), default="")
                out[store] = {r["item_code"]: r for r in got if wanted is None or r["item_code"] in wanted}
                if told and len(out) % 10 == 0:
                    told(len(out))
        together([lambda s=s: run(s) for s in stores], READERS)
        return out

    # ---- what a first order needs ----

    def ranks(self, items: rng.Items) -> None:
        """Each attribute's values in the order the retailer keeps them: S, M, L, XL."""
        t, names = "Item Attribute Value", {a for got in items.attr.values() for a in got if not rng.COLOR.search(a)}
        for r in by_names(lambda b: self.door.rows("Item Attribute", ["name", f"{child(t, 'attribute_value')} as value", f"{child(t, 'idx')} as idx"], [["name", "in", b]]), names):
            items.rank[(r["name"].casefold(), rng.fold(r.get("value")))] = int(rng.num(r.get("idx")))

    def group_items(self, group: str) -> rng.Items:
        """The sizes of every style of a category."""
        rows = {g["name"]: g for g in self.door.rows("Item Group", ["name", "lft", "rgt"], [])}
        top = rows.get(group) or {"lft": 0, "rgt": -1}
        names = [g["name"] for g in rows.values() if top["lft"] <= g["lft"] and g["rgt"] <= top["rgt"]]
        return self.items({r["name"] for r in by_names(lambda b: self.door.rows("Item", ["name"], [["item_group", "in", b], ["has_variants", "=", 1]]), names)})

    def came(self, items, last) -> dict:
        """{item: the stores it ever came to, by the last day}: from what the stock ledger shows coming in, never from a stock record,
        which can stand though nothing ever arrived."""
        out: dict = {}
        for r in by_names(lambda b: self.door.rows("Stock Ledger Entry", ["item_code", "warehouse", "count(name) as times"],
                                                   [["item_code", "in", b], ["actual_qty", ">", 0], ["is_cancelled", "=", 0], ["posting_date", "<=", last.isoformat()]], group_by="item_code, warehouse"), items):
            out.setdefault(r["item_code"], set()).add(r["warehouse"])
        return out

    def moved_in(self, items, since) -> dict:
        """{(item, store): what transfers brought there since a day}: a request that travels in two steps never says what was received."""
        return {(r["item_code"], r["warehouse"]): rng.num(r["qty"]) for r in by_names(lambda b: self.door.rows("Stock Ledger Entry", ["item_code", "warehouse", "sum(actual_qty) as qty"],
                [["item_code", "in", b], ["voucher_type", "=", "Stock Entry"], ["actual_qty", ">", 0], ["is_cancelled", "=", 0], ["posting_date", ">=", since.isoformat()]], group_by="item_code, warehouse"), items)}

    def units(self, items: rng.Items, codes) -> dict:
        """{item: (its buying unit, how many are in one)}, for the items bought in another unit than they are stocked in."""
        t, buys = "UOM Conversion Detail", {c: u for c in codes if (u := (items.row.get(c) or {}).get("purchase_uom")) and u != items.row[c].get("stock_uom")}
        return {r["name"]: (r["uom"], rng.num(r["factor"])) for r in by_names(lambda b: self.door.rows("Item", ["name", f"{child(t, 'uom')} as uom", f"{child(t, 'conversion_factor')} as factor"], [["name", "in", b]]), buys)
                if r.get("uom") == buys[r["name"]] and rng.num(r.get("factor"))}

    def supplied(self, items: rng.Items, codes) -> dict:
        """{item: {company: its usual supplier there}}: its own, else its group's or its brand's, as *PO Builder* looks for one."""
        t, row = "Item Default", {c: items.row.get(c) or {} for c in codes}

        def read(kind, names) -> dict:
            out: dict = {}
            for r in by_names(lambda b: self.door.rows(kind, ["name", f"{child(t, 'company')} as company", f"{child(t, 'default_supplier')} as supplier"], [["name", "in", b], [t, "default_supplier", "is", "set"]]), names):
                out.setdefault(r["name"], {})[r.get("company") or ""] = r["supplier"]
            return out
        own, groups, brands = together([lambda: read("Item", codes), lambda: read("Item Group", {r.get("item_group") for r in row.values()}), lambda: read("Brand", {r.get("brand") for r in row.values()})])
        return {c: s for c, r in row.items() if (s := {**brands.get(r.get("brand"), {}), **groups.get(r.get("item_group"), {}), **own.get(c, {})})}

    def requested(self, codes) -> tuple[dict, dict]:
        """({(item, warehouse): what open transfer requests still take from it, and the goods sent out on *Send to stores* that nobody has submitted}, {(item, warehouse): what purchase requests nobody has
        submitted yet would bring it}). The stock record counts neither."""
        t, taken, asked = "Material Request Item", {}, {}
        fields = ["name", "docstatus", "material_request_type as type", *(f"{child(t, f)} as {a}" for f, a in (("item_code", "item"), ("warehouse", "store"), ("from_warehouse", "source"), ("stock_qty", "qty"), ("ordered_qty", "sent")))]
        for r in by_names(lambda b: self.door.rows("Material Request", fields, [["docstatus", "<", 2], ["status", "not in", ["Stopped", "Cancelled", "Transferred"]], ["material_request_type", "in", ["Purchase", "Material Transfer"]],
                                                                               [t, "item_code", "in", b]]), codes):
            if r["type"] == "Material Transfer" and r.get("source"):
                k = (r["item"], r["source"])
                taken[k] = taken.get(k, 0.0) + max(0.0, rng.num(r["qty"]) - rng.num(r["sent"]))
            elif r["type"] == "Purchase" and not rng.num(r["docstatus"]):
                k = (r["item"], r["store"])
                asked[k] = asked.get(k, 0.0) + rng.num(r["qty"])
        sed = "Stock Entry Detail"
        out = [(r["item"], r["source"], rng.num(r["qty"])) for r in by_names(lambda b: self.door.rows("Stock Entry", [f"{child(sed, f)} as {a}" for f, a in (("item_code", "item"), ("s_warehouse", "source"), ("transfer_qty", "qty"))], [["docstatus", "=", 0], [rng.SENT_FROM, "is", "set"], [sed, "item_code", "in", b]]), codes)]
        for item, source, q in [*out, *((i, w, q) for i, _s, w, q in self.undrafted(codes, ""))]:
            taken[item, source] = taken.get((item, source), 0.0) + q
        return taken, asked

    def goods(self, codes, warehouse: str, but: str = "") -> tuple[dict, dict]:
        """({item: what this warehouse can send of it}, {(item, store): (what it has, what is coming)}), read together. Coming is what is on order and
        asked for, the drafts of both, the app's transfers nobody has submitted, and every transfer that is still on its way through another warehouse. What an
        allocation has given its stores and not drafted yet, cut off or refused, is promised too; ``but``: the allocation that asks."""
        mri, sed = "Material Request Item", "Stock Entry Detail"
        still, detail = [["docstatus", "<", 2], ["status", "not in", ["Stopped", "Cancelled", "Transferred"]], ["material_request_type", "in", ["Purchase", "Material Transfer"]]], (("item_code", "item"), ("s_warehouse", "source"), ("t_warehouse", "store"), ("transfer_qty", "qty"), ("transferred_qty", "came"), ("material_request_item", "asked"))
        entry = ["name", f"{rng.FOR_STORE} as goes_to", *(f"{child(sed, f)} as {a}" for f, a in detail)]
        door = self.door
        bins, asks, drafts, road, owed = together([
            lambda: by_names(lambda b: door.rows("Bin", ["item_code", "warehouse", "actual_qty", "reserved_qty", "reserved_stock", "ordered_qty", "indented_qty"], [["item_code", "in", b]]), codes),
            lambda: by_names(lambda b: door.rows("Material Request", ["docstatus", *(f"{child(mri, f)} as {a}" for f, a in (("item_code", "item"), ("warehouse", "store"), ("from_warehouse", "source"), ("stock_qty", "qty"), ("ordered_qty", "sent")))], [*still, [mri, "item_code", "in", b]]), codes),
            lambda: by_names(lambda b: door.rows("Stock Entry", entry, [["docstatus", "=", 0], [rng.SENT_FROM, "is", "set"], [sed, "item_code", "in", b]]), codes),
            lambda: by_names(lambda b: door.rows("Stock Entry", entry, [["docstatus", "=", 1], ["add_to_transit", "=", 1], ["per_transferred", "<", 100], [sed, "item_code", "in", b]]), codes),
            lambda: self.undrafted(codes, but)])
        # one that a request asked for says its store on the request's line
        asked_by = {r["line"]: r["store"] for r in by_names(lambda b: door.rows("Material Request", [f"{child(mri, 'name')} as line", f"{child(mri, 'warehouse')} as store"], [[mri, "name", "in", b]]), {r["asked"] for r in road if r.get("asked") and not r.get("goes_to")})}
        here, coming, taken, drafted, has = {}, {}, {}, {}, {}
        more = lambda to, k, q: to.__setitem__(k, to.get(k, 0.0) + q)      # noqa: E731
        for b in bins:
            k = (b["item_code"], b["warehouse"])
            has[k] = rng.num(b.get("actual_qty"))
            more(coming, k, sum(rng.num(b.get(f)) for f in ("ordered_qty", "indented_qty")))
            if b["warehouse"] == warehouse:
                here[b["item_code"]] = b
        for r in asks:
            left = max(0.0, rng.num(r["qty"]) - rng.num(r["sent"]))
            if r.get("source") == warehouse:
                more(taken, r["item"], left)
            if not rng.num(r["docstatus"]):                  # a submitted one is on the store's own stock record
                more(coming, (r["item"], r["store"]), left)
        for r in drafts:
            more(drafted, r["item"], rng.num(r["qty"]) if r["source"] == warehouse else 0.0)
            more(coming, (r["item"], r.get("goes_to") or r["store"]), rng.num(r["qty"]))
        for r in road:
            more(coming, (r["item"], r.get("goes_to") or asked_by.get(r.get("asked")) or ""), rng.num(r["qty"]) - rng.num(r["came"]))
        for item, store, source, q in owed:
            more(drafted, item, q if source == warehouse else 0.0)
            more(coming, (item, store), q)
        return {i: send.available(here.get(i) or {}, taken.get(i, 0.0), drafted.get(i, 0.0)) for i in codes}, {k: (has.get(k, 0.0), coming.get(k, 0.0)) for k in {*has, *coming}}

    def undrafted(self, codes, but: str) -> list:
        """[(item, store, the warehouse, units)] that allocations sent to the warehouse have given stores with no transfer yet."""
        t, s, left = rng.ALLOCATION_TRANSFER, rng.ALLOCATION_STORE, {}
        for r in self.door.rows(rng.ALLOCATION, ["name", "warehouse", "drafted_on", f"{child(t, 'store')} as store", f"{child(t, 'transfer')} as transfer"], [["decided", "=", send.SENT], ["checked", "=", 1], ["carried_out", "=", 0], ["canceled_on", "is", "not set"], ["name", "!=", but]]):
            a = left.setdefault(r["name"], [r["warehouse"], set(), not r.get("drafted_on")])
            if r.get("transfer"):
                a[1].add(r["store"])
            elif r.get("store"):
                a[2] = True
        open_ = {n: a for n, a in left.items() if a[2]}
        if not open_:
            return []
        rows = by_names(lambda b: self.door.rows(rng.ALLOCATION_ITEM, ["item", "allocation", f"{child(s, 'store')} as store", f"{child(s, 'gets')} as gets"], [["item", "in", b], [s, "gets", ">", 0]]), codes)
        return [(r["item"], r["store"], open_[r["allocation"]][0], rng.num(r["gets"])) for r in rows if r["allocation"] in open_ and r["store"] not in open_[r["allocation"]][1]]

    def receipts(self, warehouse: str, also=()) -> list:
        """The receipts at a warehouse in the last days, and these however old, the newest first: [number, day, how many items, how many units were accepted, whose they were]."""
        t = "Purchase Receipt Item"
        read = lambda *which: self.door.rows("Purchase Receipt", ["name", "posting_date", "supplier_name", f"count({child(t, 'name')}) as items", f"sum({child(t, 'stock_qty')}) as units"], [["docstatus", "=", 1], ["is_return", "=", 0], *which, [t, "warehouse", "=", warehouse], [t, "stock_qty", ">", 0]],
                              group_by="name, posting_date, supplier_name")      # noqa: E731
        rows = {r["name"]: r for r in [*read(["posting_date", ">=", (self.today - datetime.timedelta(days=send.RECEIPT_DAYS)).isoformat()]), *by_names(lambda b: read(["name", "in", b]), also)]}.values()
        return sorted(([r["name"], str(r["posting_date"])[:10], int(rng.num(r["items"])), rng.num(r["units"]), r.get("supplier_name") or ""] for r in rows), key=lambda r: (r[1], r[0]), reverse=True)

    def received(self, receipt: str, warehouse: str) -> dict:
        """{item: the units a receipt brought to a warehouse, those rejected left out}, in stock units."""
        t, out = "Purchase Receipt Item", {}
        for r in self.door.rows("Purchase Receipt", [f"{child(t, 'item_code')} as item", f"{child(t, 'stock_qty')} as qty"], [["name", "=", receipt], ["docstatus", "=", 1], [t, "warehouse", "=", warehouse]]):
            out[r["item"]] = out.get(r["item"], 0.0) + rng.num(r["qty"])
        return {i: q for i, q in out.items() if q > 0}

    def prices(self, codes, stores) -> tuple[dict, str]:
        """({item: its list price}, the money), at the list the till of one of these stores uses; nothing where none has a till."""
        till = next((p["name"] for p in self.door.rows("POS Profile", ["name", "warehouse"], [["disabled", "=", 0]], order_by="name asc") if p["warehouse"] in stores), "")
        codes, out, money = sorted(codes), {}, ""
        for i in range(0, len(codes) if till else 0, 500):
            got = self.door.call("item_prices", pos_profile=till, items=codes[i:i + 500]) or {}
            money = got.get("currency") or money
            out.update({p["item_code"]: rng.num(p.get("price_list_rate")) for p in got.get("items") or []})
        return out, money

    def open_firsts(self, codes, but: str = "", drafted_for: str = "") -> dict:
        """{(item, store): (the change whose first order has not arrived there yet, whether that one starts the level)}. ``drafted_for``: at that store alone, and only those
        that have a request."""
        t = rng.NOTICE_LINE
        rows = by_names(lambda b: self.door.rows(rng.NOTICE, ["store", "range_change", "change_title", f"{child(t, 'item')} as item", f"{child(t, 'waits')} as waits"],
                                                 [["status", "=", rng.ON], [t, "first_open", "=", 1], [t, "arrived", "=", 0], [t, "does", "=", rng.JOIN], *([["store", "=", drafted_for], [t, "request", "is", "set"]] if drafted_for else []), [t, "item", "in", b]]), codes)
        return {(r["item"], r["store"]): (r.get("change_title") or r["range_change"], bool(rng.num(r["waits"]))) for r in sorted(rows, key=lambda r: rng.num(r["waits"])) if r["range_change"] != but}
