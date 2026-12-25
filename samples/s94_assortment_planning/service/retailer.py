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

READ_S, REPORT_S, WRITE_S = 30.0, 110.0, 110.0      # one read; one store's report; one write of many records
READERS = 3                          # stores read at once: more is no faster (50,000 items a store: 3 in 17 s, 6 in 40 s)
BATCH, NAMES_BYTES = 100, 2400       # names in one read's filter, and their length in its address: a site refuses a line over 4,094 bytes
INSERTS, UPDATES = 200, 500          # records in one call: the site's own limit for new ones
REPORT, WRITER, DRAFTER = "Reorder Levels by Store", "set_reorder_levels", "replenishment_draft"
API = "ivendnext_mpos.api.v1."
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (S71's)
AGENTS, REPLENISHMENT = "Retail AI Agents", "Replenishment"
ITEM_FIELDS = ["name", "item_name", "item_group", "variant_of", "has_variants", "stock_uom", "disabled", "end_of_life", "is_stock_item", "lead_time_days", "min_order_qty"]


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = "", words: str = ""):
        super().__init__(msg)
        self.code = code            # the retailer's HTTP status, when it answered one
        self.kind = kind            # the retailer's error type (exc_type)
        self.words = words          # what the retailer's site says to a person, shown to that person and never logged


class Late(Exception):
    """The time this piece of work had is used up."""


class Changed(Late):
    """A line was changed while the change was worked out: it starts again."""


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
        msg = self.call("run_report", timeout, report_name=name, filters=filters)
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
        clusters, stores, agents, stock, system = together([
            lambda: door.rows(rng.CLUSTER, ["name", "item_group", "known_stores", f"{child(rng.CLUSTER_STORE, 'store')} as store"], []),
            lambda: door.rows("Warehouse", ["name", "company", "email_id", "custom_is_retail_store", "lft", "rgt"], [["is_group", "=", 0], ["disabled", "=", 0]]),
            lambda: door.doc(AGENTS, AGENTS), lambda: door.doc("Stock Settings", "Stock Settings"), lambda: door.doc("System Settings", "System Settings")])
        self.stores = {w["name"]: w for w in stores}
        self.clusters, self.known, self.about = {}, {}, {}      # {cluster: its stores}, those its plan knows, the category it is for
        for r in clusters:
            self.about[r["name"]] = r.get("item_group")
            self.known[r["name"]] = r.get("known_stores")
            self.clusters.setdefault(r["name"], set()).update({r["store"]} & set(self.stores) if r.get("store") else set())
        self.usual, self.lasts = int(rng.num(agents.get("usual_lead_time"))) or rng.LEAD_TIME, int(rng.num(agents.get("days_each_order_lasts"))) or rng.ORDER_LASTS
        self.submits = bool(rng.num(stock.get("auto_indent")))
        self.drafts = any(a.get("agent") == REPLENISHMENT and rng.num(a.get("enabled")) for a in agents.get("agents") or [])
        try:
            self.zone = zoneinfo.ZoneInfo(system.get("time_zone") or SITE_DEFAULT_ZONE)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            self.zone = datetime.timezone.utc
        self.today = datetime.datetime.fromtimestamp(now, self.zone).date()

    # ---- reads ----

    def items(self, names) -> rng.Items:
        """The items named, with the sizes of the styles among them."""
        door, names = self.door, set(names)
        rows = by_names(lambda b: door.rows("Item", ITEM_FIELDS, [["name", "in", b]]), names)
        styles = [r["name"] for r in rows if rng.num(r.get("has_variants"))]
        rows += [r for r in by_names(lambda b: door.rows("Item", ITEM_FIELDS, [["variant_of", "in", b]]), styles) if r["name"] not in names]
        every, sizes = [r["name"] for r in rows], [r["name"] for r in rows if r.get("variant_of")]
        attr, home = "Item Variant Attribute", "Item Default"
        return rng.Items(rows, by_names(lambda b: door.rows("Item", ["name", f"{child(attr, 'attribute')} as attribute", f"{child(attr, 'attribute_value')} as value"], [["name", "in", b]]), sizes),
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
        fields = ["name", "item", "cluster", "store", "in_range", "from_date", "to_date", "stop_on", "similar_item", "range_change"]
        return rng.Book(self.clusters, by_names(lambda b: self.door.rows(rng.RANGE, fields, [["item", "in", b]]), items))

    def group_of(self, groups: set) -> str:
        """The smallest item group that holds all of these: the report takes one, and reads less with it."""
        rows = {g["name"]: g for g in self.door.rows("Item Group", ["name", "lft", "rgt"], [])}
        mine = [rows[g] for g in groups if g in rows]
        if not mine:
            return ""
        low, high = min(g["lft"] for g in mine), max(g["rgt"] for g in mine)
        return min((g for g in rows.values() if g["lft"] <= low and g["rgt"] >= high), key=lambda g: g["rgt"] - g["lft"], default={"name": ""})["name"]

    def sold(self, stores, group: str, first, last, wanted: set | None, end: float, told=None) -> dict:
        """{store: {item: the report's line}}, one run for each store."""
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
            with lock:
                out[store] = {r["item_code"]: r for r in got if wanted is None or r["item_code"] in wanted}
                if told and len(out) % 10 == 0:
                    told(len(out))
        together([lambda s=s: run(s) for s in stores], READERS)
        return out
