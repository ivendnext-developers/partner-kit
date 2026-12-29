#!/usr/bin/env python3
"""S72 — *Shelf labels*: the service that makes each store's label list, and the page staff check shelf labels with
(standard library only).

    a schedule ``pass`` (every hour): for each connected retailer, ends the shelf price checks nobody ended
                        (``end_rounds``), then reads the stores, their POS Profiles and label
                        formats, each store's *Price changes* lists of the last week, the price rows changed since the
                        last one, the items, the stores' stock records and barcodes, and each store's own till's price
                        (``item_prices``), and makes ONE new *Item Label Printing* list per store that has labels to
                        change (``slp``)
    GET  /slp/desk/     the page *Shelf price check* (Desk opens it with #ctx=<payload>.<signature>), and its files
    POST /slp/api/open  {"ctx"}                                        → 200 {"t", "user", "stores", …}
    POST /slp/api/find  {"t", "store", "code" | "item" | "text"}       → 200 {"item": {…, "units"}} | {"items": […]}
    POST /slp/api/save  {"t", "store", "round", "key", "item" | "scanned", "unit", "till", "answer", "price", "at",
                         "taken_back"}                                 → 200 {"state": "saved", "check": {…}} | refused
    POST /slp/api/done  {"t", "store", "round"}                        → 200 {"state": "done", "round": {…}}
    GET  /health        200 {"ok": 1, "zones": …}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

The lists need nothing pressed: the store opens its label list in iVendNext Desk and presses *Print Labels*. Every read and
write is made with the app's own integration user's key (that user's rights): read on Warehouse, POS Profile, Item,
Item Price, Bin, Thermal Label and System Settings, read and create on Item Label Printing, read, write and create on the
app's own shelf checks, and the till's ``item_prices`` and ``scan_barcode``. It reads no customer and no sale: every price it
asks for is a general one (``slp.GENERAL``); of a price made for a store's own walk-in customer it asks which item and when,
never the price (``slp.OWN_FIELDS``). It keeps nothing between passes: where a store's next list starts, and what its labels
say, is read from its lists on the site.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user), and for the page IVN_DESK_SECRET
    (handed back at install as pp_slp:sub:desk)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_slp), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
SLP_PREFIX (default PP SLP; IVENDNEXT SLP for the library's app)

    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
    python3 service/app.py service/.env.local            # the web server (health and the handshake)
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``) and the server are S71's (``samples/s71_till_monitor/service/app.py``, kit ``main`` ``82609381``),
with a parent, or-filters and a group on a list read and the till's v1 call added, and no delete. The page's calls are
S80's (``samples/s80_competitor_prices/service/app.py``). A defect here is a defect there: report it on the kit's issues
(``feedback/README.md``).
"""

from __future__ import annotations

import base64
import concurrent.futures
import datetime
import hashlib
import hmac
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
sys.path.insert(0, HERE)
import asked  # noqa: E402
import dynamo  # noqa: E402
import filepass  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import pricefiles  # noqa: E402
import session  # noqa: E402
import shelf  # noqa: E402
import shops  # noqa: E402
import slp  # noqa: E402
import testcall  # noqa: E402

READ_S = 30.0                        # one read in the pass, where nobody waits
WRITE_S = 120.0                      # one list written
READERS = 6                          # reads at once
STORES = 4                           # stores at once, each from its till's prices to its list
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (its own default)
PAGE_S = 8.0                         # one read behind the page, where a person waits
PAGE = "/slp/desk"                   # extension_subscriptions[].key "desk"
STATIC = {"": ("page.html", "text/html; charset=utf-8"), "page.js": ("page.js", "text/javascript; charset=utf-8"),
          "page.css": ("page.css", "text/css; charset=utf-8"),
          "ivn-kit.css": ("ivn-kit.css", "text/css; charset=utf-8"),     # the kit's own files, copied beside the page
          "ivn-kit.js": ("ivn-kit.js", "text/javascript; charset=utf-8")}  # and pinned (kit/design/README.md §1)
API = ("open", "find", "save", "done")
NO_CHECKS = (403, 404, 417)          # what a site on an earlier version answers about a record type it does not have
TWICE = ("UniqueValidationError", "DuplicateEntryError")   # a check or a round sent twice (its key)
KEEP_S = 300                         # the stores, their tills and the site's zone, for the page
CLAIM_S = 120                        # a round being added up: another call waits its turn, a stopped one is taken over
SEARCH_MAX = 20
BODY_MAX = 64 * 1024
NOT_SET_UP = ("Shelf price check is not set up yet: no key from this site has reached the app. Ask whoever looks after "
              "iVendNext to press Connect again on the app.")
REFUSED = "The app may not read or write what it needs. Ask whoever looks after iVendNext to check the app's user."
LATE = "Your page ran out. Open Shelf price check again: your checks are kept on this device."
UNREACHABLE = "iVendNext did not answer. Tap Send again."
NO_STORE = "Pick your store first."
NOT_FOUND = "No item with this code. Search for it by name."
OPEN_AGAIN = "Open Shelf price check again, then check this label again."
IS_DONE = "This round is done, so its checks stay as they are."
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; "
       "form-action 'none'; frame-ancestors https: http://localhost:* http://*.localhost:*")
CHECK_OUT = ["client_key", "item", "item_name", "unit", "scanned", "answer", "till_price", "label_price", "difference",
             "currency", "taken_back"]


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code = code            # the retailer's HTTP status, when it answered one
        self.kind = kind            # the retailer's error type (exc_type), never its message


class KeyRefused(TenantError):
    """No key of the app's reached the service yet, the site answered 401 or 403 to it, or brings its rows without a field that was asked for:
    *Test connection* says so, and a price file's *Left out* names the right."""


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

    def __init__(self, base: str, key: str, secret: str, timeout: float = READ_S):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _open(self, method: str, url: str, what: str, body: bytes | None) -> dict:
        req = urllib.request.Request(url, data=body, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            # a list of thousands of labels takes longer to save than a read takes to answer
            wait = WRITE_S if method in ("POST", "PUT") and ("/api/resource/" in url or what == "bulk_update") else self.timeout
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=wait) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise (KeyRefused if e.code in (401, 403) else TenantError)(f"{method} {what} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None

    def _url(self, path: str, query: dict | None = None) -> str:
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        return url

    def _data(self, method: str, path: str, body: dict | None = None, query: dict | None = None, kind=dict):
        what = path.split("/")[0]
        try:
            data = self._open(method, self._url(path, query), what,
                              json.dumps(body).encode() if body is not None else None)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"{method} {what} -> an answer with no data") from None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {what} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str) -> dict:
        return self._data("GET", f"{doctype}/{name}")

    def rows(self, doctype: str, fields: list, filters: list, or_filters: list | None = None, parent: str = "",
             group_by: str = "", limit: int = 0, order_by: str = "") -> list:
        query = self.query(fields, filters, or_filters, parent, group_by, limit, order_by)
        got = [r for r in self._data("GET", doctype, query=query, kind=list) if isinstance(r, dict)]
        if gone := asked.left_out(got, fields):         # never "not weighed": every item would leave the scales' file
            raise KeyRefused(f"GET {doctype} -> no {gone[0]}: the app's role may not read it", 403)
        return got

    @staticmethod
    def query(fields: list, filters: list, or_filters: list | None = None, parent: str = "", group_by: str = "",
              limit: int = 0, order_by: str = "") -> dict:
        query = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if order_by:
            query["order_by"] = order_by
        if or_filters:
            query["or_filters"] = or_filters
        if parent:                      # a child table's rows are read through their parent's record type
            query["parent"] = parent
        if group_by:
            query["group_by"] = group_by
        return query

    def call(self, name: str, body: dict) -> dict:
        """One of the till's v1 calls (``/api/method/ivendnext_mpos.api.v1.<name>``), its ``message``."""
        url = f"{self.base}/api/method/ivendnext_mpos.api.v1.{urllib.parse.quote(name, safe='')}"
        got = self._open("POST", url, name, json.dumps(body).encode()).get("message")
        if not isinstance(got, dict):
            raise TenantError(f"POST {name} -> an answer with no message")
        return got

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body)


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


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


def together(calls: list, most: int = READERS) -> list:
    """Each call's answer, in order, the calls made side by side; the first failure is raised."""
    if not calls:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(most, len(calls)))) as pool:
        return list(pool.map(lambda f: f(), calls))


class _Answer(Exception):
    """What the page is told in place of an answer."""


def _refused(why: str) -> dict:
    return {"state": "refused", "why": why}


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic,
                 sleep=time.sleep):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("SLP_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's field is not the sample's: every list would miss its mark
            raise SystemExit("IVN_LIBRARY_APP is set but SLP_PREFIX is not (IVENDNEXT SLP for the App library's app)")
        pricefiles.use_prefix(prefix or "PP SLP")
        self.tenants, self.now, self.clock, self.sleep = tenants, now, clock, sleep
        self._kept_: dict = {}
        self._claims, self._lock = set(), threading.Lock()
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY"])
            self.site = (urllib.parse.urlsplit(one["IVN_SHOP_URL"]).netloc or "").lower()
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])
            self.secret = (conf.get("IVN_DESK_SECRET") or "").strip()

    def door(self, site, store=None):
        """The retailer's door: None until its site handed over the app's user's key."""
        if not self.app:
            return self.tenant if site == self.site else None
        record = (store or self.store).get(site)
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None

    @staticmethod
    def warehouses(door) -> list:
        """The warehouses that hold stock, with the store's walk-in customer, the app's own label format and the Handheld's
        where it is installed (a site without it, or with an older till, has no such field, and the read naming one is
        refused: read again without it)."""
        mine = slp.WAREHOUSE_FIELDS + [slp.FORMAT_FIELD]
        for more in ([slp.WALK_IN, slp.HH_FORMAT], [slp.WALK_IN], [slp.HH_FORMAT], []):
            try:
                return door.rows("Warehouse", mine + more, [["is_group", "=", 0]])
            except TenantError as e:
                if e.code in (401, 403) or e.code is None or not more:
                    raise

    @staticmethod
    def chunked(door, doctype: str, fields: list, filters: list, key: str, codes: list, **more) -> list:
        """One list read per chunk of ``codes`` (``key`` in the chunk), the chunks side by side."""
        return [r for part in together([lambda c=c: door.rows(doctype, fields, filters + [[key, "in", c]], **more)
                                         for c in slp.chunks(sorted(codes))]) for r in part]

    @staticmethod
    def till_says(door, profile: str, codes: list, most: int = 1) -> tuple[dict, str, str | None]:
        """(the till's own list price today for each item, as a tap at that POS Profile's till rings it to the store's
        walk-in customer; the till's currency; the currency of the price list it answered from, None from a till before
        27.1.0, which does not say). One call at a time for one till (``most``: more, where one store is worked alone);
        ``STORES`` calls at once at most, since the tills share the site's workers with the pass."""
        out, said = {}, set()
        for got in together([lambda part=part: door.call("item_prices", {"pos_profile": profile, "items": part})
                             for part in (slp.chunks(sorted(codes), slp.PRICES_MAX, by_bytes=False) if profile else [])], most):
            said.add((got.get("currency") or "", (got["price_list_currency"] or "") if "price_list_currency" in got else None, got.get("price_list")))
            for row in got.get("items") or []:
                if isinstance(row, dict) and row.get("item_code"):
                    out[row["item_code"]] = row.get("price_list_rate")
        if len(said) > 1:                       # the site was updated, or its price list changed, between two calls
            raise TenantError("POST item_prices -> two answers that differ")
        return (out, *(said.pop()[:2] if said else ("", None)))

    def till_prices(self, door, profile: str, codes: list) -> tuple[dict, str]:
        return self.till_says(door, profile, codes)[:2]

    def labels_made(self, door, todo: list, last: dict, now: datetime.datetime) -> tuple[dict, dict]:
        """From the stores' *Price changes* lists: the labels, (item, unit, price), a new list need not hold again (each store's
        last list's and the newest of the last days); and the price on its newest label of the last days, by (item, unit). A
        shelf price check's label counts as the newest where its price is another; one at the same price holds nothing back: the
        item may stand on a second shelf."""
        marks = {s["name"]: slp.when(last.get(s["name"])) for s in todo if last.get(s["name"])}
        rounds = self.rounds_made(door, todo, now)
        if not marks:
            return {}, {store: {pair: price for pair, (_, price) in labels.items()} for store, labels in rounds.items()}
        week = now - datetime.timedelta(days=slp.LOOK_AGAIN_DAYS)
        lists = self.lists_since(door, min([week, *marks.values()]), list(marks))
        made = {d["name"]: (d["warehouse"], slp.when(d[slp.FIELD])) for d in lists if d.get("warehouse") in marks
                and slp.when(d.get(slp.FIELD)) and slp.when(d[slp.FIELD]) >= min(week, marks[d["warehouse"]])}
        made_from = {d["warehouse"]: d.get(slp.PRICE_LIST) for d in lists if d["name"] in made and made[d["name"]][1] == marks[d["warehouse"]]}
        for s in todo:                      # its last list was made from another price list: the store has moved
            if made_from.get(s["name"]) != s["price_list"]:
                s["moved_from"] = made_from.get(s["name"])      # none: a list of the version before, or no list
        sizes = {r.get("parent"): int(r.get("labels") or 0) for r in self.chunked(
            door, slp.DETAIL, ["parent", "count(name) as labels"], [], "parent", list(made), parent=slp.LIST, group_by="parent")}
        read = 0
        for name in sorted(made, key=lambda n: made[n][1], reverse=True):
            read += sizes.get(name, 0)
            if read > slp.LOOK_AGAIN_ROWS:
                del made[name]
        if read > slp.LOOK_AGAIN_ROWS:
            print(json.dumps({"labels_of_the_week": read, "looked_at": slp.LOOK_AGAIN_ROWS}), flush=True)
        rows = self.chunked(door, slp.DETAIL, ["parent", "item", "uom", "price"], [], "parent", list(made), parent=slp.LIST)
        held, made_at = {}, {}
        for r in sorted((r for r in rows if r.get("item") and r.get("parent") in made), key=lambda r: made[r["parent"]][1]):
            store, at = made[r["parent"]]
            if at == marks[store]:
                held.setdefault(store, []).append(r)
            if at >= week:                                      # oldest first: the newest label's price stays
                made_at.setdefault(store, {})[(r["item"], r.get("uom") or "")] = (at, slp.money(r.get("price")))
        already = {store: slp.held(rs) | {(c, u, p) for (c, u), (_, p) in made_at.get(store, {}).items()} for store, rs in held.items()}
        for store, labels in rounds.items():
            mine = made_at.setdefault(store, {})
            for pair, (at, price) in labels.items():
                if pair not in mine or (at > mine[pair][0] and price != mine[pair][1]):
                    mine[pair] = (at, price)
                    already[store] = {x for x in already.get(store, ()) if x[:2] != pair}
        return already, {store: {pair: price for pair, (_, price) in labels.items()} for store, labels in made_at.items()}

    def lists_since(self, door, since: datetime.datetime, stores: list) -> list:
        """The stores' *Price changes* lists up to ``since`` or later, each with the price list it was made from: a site not
        updated yet has no such field, and the read naming it is refused, so it is read again without it."""
        for more in ([slp.PRICE_LIST], []):
            try:
                return self.chunked(door, slp.LIST, ["name", "warehouse", slp.FIELD] + more, [[slp.FIELD, ">=", since.strftime(slp.STAMP)]], "warehouse", stores)
            except TenantError as e:
                if e.code != 417 or not more:
                    raise

    def rounds_made(self, door, todo: list, now: datetime.datetime) -> dict:
        """{store: {(item, unit): (when, price)}}: the newest label of each on the shelf price checks' lists of the last days. A
        price typed wrong, printed by a round and put right before the next pass leaves nothing else to tell by."""
        out: dict = {}
        try:
            lists = {r["name"]: r for r in door.rows(slp.LIST, ["name", "warehouse", "creation"], [[shelf.LIST_FIELD, "is", "set"], [
                "creation", ">=", (now - datetime.timedelta(days=slp.LOOK_AGAIN_DAYS)).strftime(slp.STAMP)]])}
        except TenantError as e:
            if e.code not in NO_CHECKS:
                raise
            return out
        for r in self.chunked(door, slp.DETAIL, ["parent", "item", "uom", "price"], [], "parent", list(lists), parent=slp.LIST):
            made, pair = lists[r["parent"]], (r.get("item"), r.get("uom") or "")
            mine, label = out.setdefault(made["warehouse"], {}), (slp.when(made["creation"]), slp.money(r.get("price")))
            mine[pair] = max(mine.get(pair, label), label)
        return out

    def met(self, door, codes: list) -> dict:
        """{store: the (item, unit) pairs of ``codes`` whose label a shelf price check has met there, at a price the app was sure
        of}: a pack the page called *Not compared* would be printed at a price its till may not charge. A site on a version with
        no shelf checks has none."""
        out: dict = {}
        try:
            for r in self.chunked(door, shelf.CHECK, ["store", "item", "unit"], [["taken_back", "=", 0], ["till_price", ">", 0]], "item", codes,
                                  group_by="store, item, unit"):
                out.setdefault(r.get("store"), set()).add((r.get("item"), r.get("unit") or ""))
        except TenantError as e:
            if e.code not in NO_CHECKS:
                raise
        return out

    def pass_site(self, door) -> dict:
        """One retailer: one new label list per store whose labels changed, nothing else written."""
        zone, warehouses, profiles, formats, lasts = together([
            lambda: (door.doc("System Settings", "System Settings") or {}).get("time_zone") or SITE_DEFAULT_ZONE,
            lambda: self.warehouses(door),
            lambda: door.rows("POS Profile", slp.PROFILE_FIELDS, []),
            lambda: door.rows("Thermal Label", ["name", "label_type"], []),
            # each store's newest Price changes list: where its next list starts
            lambda: door.rows(slp.LIST, ["warehouse", f"max({slp.FIELD}) as made_up_to"], [[slp.FIELD, "is", "set"]],
                              group_by="warehouse"),
        ])
        # the moment the pass reads up to, taken before the price rows are read: a row changed while the pass runs is
        # newer than it, so the store's next list takes it
        now = datetime.datetime.fromtimestamp(self.now(), zone_of(zone)).replace(tzinfo=None)
        today = now.date()
        last = {r.get("warehouse"): r.get("made_up_to") for r in lasts if r.get("warehouse")}
        out = {"stores": 0, "lists": 0, "labels": 0, "failed": 0, "no_format": [], "no_price_list": []}
        todo = []
        for s in slp.stores(warehouses, profiles, formats):
            if not s["price_list"]:
                out["no_price_list"].append(s["name"])
            elif not s["format"]:
                out["no_format"].append(s["name"])
            else:
                s["since"] = slp.since_of(last.get(s["name"]), now)
                todo.append(s)
        out["stores"] = len(todo)
        already, on_shelf = self.labels_made(door, todo, last, now)

        def new_list(s, labels, *_):
            if labels:
                door.insert(slp.LIST, slp.new_list(s, labels, now))
            return len(labels)

        for n in self.changed_labels(door, todo, now, already, on_shelf, new_list):
            if n is None:
                out["failed"] += 1
            elif n:
                out["lists"] += 1
                out["labels"] += n
        print(json.dumps({"site_pass": out}), flush=True)
        return out

    def changed_labels(self, door, todo: list, now: datetime.datetime, already: dict, on_shelf: dict, deliver, late=lambda: False) -> list:
        """The labels of each store of ``todo`` whose price moved since its own ``since``, handed to ``deliver`` as soon as its till
        has answered: a new label list (``pass_site``), or the store's label file brought up to date (``filepass``). ``already``: the
        labels, (item, unit, price), a store need not get again; ``on_shelf``: the price on each of its newest labels, by (item,
        unit). What ``deliver`` answered for each store with something to look at; None when its till or its save was refused."""
        today = now.date()
        lists = sorted({s["price_list"] for s in todo})
        firsts = {pl: min(s["since"] for s in todo if s["price_list"] == pl) for pl in lists}
        since = {pl: slp.changed_since(firsts[pl]) for pl in lists}
        changed = dict(zip(lists, together([lambda pl=pl: door.rows("Item Price", slp.PRICE_FIELDS, [
            ["price_list", "=", pl]] + slp.GENERAL, or_filters=since[pl]) for pl in lists])))
        # a price made for a store's own walk-in customer: which item and when, never the price
        walk_ins = {pl: {s["walk_in"] for s in todo if s["price_list"] == pl and s["profile"] and s["walk_in"]} for pl in lists}
        own = dict(zip(lists, together([lambda pl=pl: self.chunked(door, "Item Price", slp.OWN_FIELDS, [
            ["price_list", "=", pl]], "customer", list(walk_ins[pl]), or_filters=since[pl]) for pl in lists])))
        pairs = {s["name"]: slp.changes_for(changed[s["price_list"]], s["since"], today) for s in todo}
        mine = {s["name"]: {c for c, _ in slp.changes_for([r for r in own[s["price_list"]] if s["profile"]
                            and r.get("customer") == s["walk_in"]], s["since"], today)} for s in todo}
        self.moved_labels(door, [s for s in todo if s.get("moved_from")], today, pairs, mine)
        todo = [s for s in todo if pairs[s["name"]] or mine[s["name"]] or on_shelf.get(s["name"])]
        if not todo:
            return []
        codes = sorted({c for s in todo for c in {c for c, _ in pairs[s["name"]]} | mine[s["name"]]})
        named, kids = together([
            lambda: self.chunked(door, "Item", slp.ITEM_FIELDS, [], "name",
                                 sorted({*codes, *(c for s in todo for c, _ in on_shelf.get(s["name"], ()))})),
            # a price on a template prices its variants
            lambda: self.chunked(door, "Item", slp.ITEM_FIELDS, [], "variant_of", codes),
        ])
        items = {i["name"]: i for i in named + kids if i.get("name")}
        variants = {}
        for k in kids:
            variants.setdefault(k.get("variant_of"), []).append(k["name"])
        for s in todo:
            pairs[s["name"]] = slp.with_variants(pairs[s["name"]], variants)
            mine[s["name"]] |= {v for c in mine[s["name"]] for v in variants.get(c, ())}
        lists = [pl for pl in lists if any(s["price_list"] == pl for s in todo)]
        every = sorted({*items, *(i["variant_of"] for i in items.values() if i.get("variant_of"))})
        factors, met, *price_rows = together([
            lambda: self.chunked(door, "UOM Conversion Detail", ["parent", "uom", "conversion_factor"], [], "parent",
                                 every, parent="Item"),
            lambda: self.met(door, sorted({*codes, *(k["name"] for k in kids)})),
        ] + [lambda pl=pl: self.chunked(door, "Item Price", slp.PRICE_FIELDS, [["price_list", "=", pl]] + slp.GENERAL,
                                        "item_code", every) for pl in lists])
        rows_of = {pl: slp.by_item(rs) for pl, rs in zip(lists, price_rows)}
        factors = {(f.get("parent"), f.get("uom")): f.get("conversion_factor") for f in factors}
        for s in todo:
            # a pack that rings the unit's price times its size, and what the walk-in customer's own price moves: the unit a tap rings
            pairs[s["name"]] |= slp.packs_of(pairs[s["name"]], items, met.get(s["name"], set()), rows_of[s["price_list"]], factors, today)
            pairs[s["name"]] |= {(c, slp.tap_unit(items[c], factors)) for c in mine[s["name"]] if c in items}
            # of the labels of the last days, those whose general price is still the one on them need nothing more
            pairs[s["name"]] |= {(c, u) for (c, u), price in slp.look_again(pairs[s["name"]], on_shelf.get(s["name"], {}), items).items()
                                 if c in items and price != slp.money(slp.price_of(items[c], u, {}, rows_of[s["price_list"]], factors, today))}
        todo = [s for s in todo if pairs[s["name"]]]
        codes = sorted({c for s in todo for c, _ in pairs[s["name"]] if c in items})
        here = {s["name"] for s in todo}
        # every store's stock records for these items: a chain's store names never ride the request line. Of each answer only the
        # stores of this pass are kept, at once: a large chain's other stores would fill a function's memory (0.7.0)
        bins, barcodes = together([
            lambda: together([lambda c=c: [(b["warehouse"], b.get("item_code")) for b in door.rows(
                "Bin", ["item_code", "warehouse"], [["item_code", "in", c]]) if b.get("warehouse") in here] for c in slp.chunks(codes)]),
            lambda: self.chunked(door, "Item Barcode", ["parent", "barcode", "uom"], [], "parent", codes, parent="Item"),
        ])
        barcodes = slp.by_item(barcodes, "parent")
        stocked: dict = {}
        for w, code in (b for part in bins for b in part):
            stocked.setdefault(w, set()).add(code)

        def one(s):
            """One store, from its till's prices to its list, so a store that is done stays done if the pass is cut short: its
            next list starts where this one ends. Its own till is asked for what the store stocks, in the unit a tap rings:
            two stores on one price list each charge their own walk-in customer's price. A store with no till takes the
            general price (``slp.dated_price``). None when its till or its save was refused: the next pass takes that store
            again."""
            name, rows = s["name"], rows_of[s["price_list"]]
            if late():
                return 0
            ask = {c for c, u in pairs[name] if c in items and slp.rung(items[c], u, factors) and c in stocked.get(name, ())}
            try:
                says = self.till_says(door, s["profile"], list(ask))
                labels = slp.label_rows(pairs[name], items, stocked.get(name, set()), says[0], rows, barcodes, factors, today, already.get(name, set()))
                return deliver(s, labels, pairs[name], says, items, rows, factors)
            except TenantError as e:
                print(json.dumps({"store_failed": name, "error": str(e)}), flush=True)
                return None

        return together([lambda s=s: one(s) for s in todo], STORES)

    def moved_labels(self, door, todo: list, today: datetime.date, pairs: dict, mine: dict) -> None:
        """Adds to ``pairs`` and ``mine`` what the stores of ``todo`` must look at because they moved to another price list: every
        price that is not the same on both (``slp.moved``), and every item their walk-in customer has a price of its own for on
        either. The two lists are read whole, two at a time in memory."""
        for was, now in sorted({(s["moved_from"], s["price_list"]) for s in todo}):
            old = new = None                                    # the pair before goes first
            old, new = together([lambda pl=pl: filepass.every(door, "Item Price", slp.PRICE_FIELDS[1:], [["price_list", "=", pl]] + slp.GENERAL)
                                 for pl in (was, now)])
            differ = slp.moved(old, new, today)
            for s in (s for s in todo if (s["moved_from"], s["price_list"]) == (was, now)):
                # and what the old list changed since the store's last list: its label still says the price before that
                pairs[s["name"]] |= differ | slp.changes_for(old, s["since"], today)
                if s["profile"] and s["walk_in"]:
                    mine[s["name"]] |= {r["item_code"] for r in door.rows("Item Price", slp.OWN_FIELDS, [
                        ["customer", "=", s["walk_in"]], ["price_list", "in", [was, now]]]) if r.get("item_code")}

    # ── the shelf price check: its page ──
    def _kept(self, key, make, fresh=False):
        """``make``'s answer, kept ``KEEP_S`` for the page."""
        with self._lock:
            kept = self._kept_.get(key)
        if kept and not fresh and self.clock() - kept[0] < KEEP_S:
            return kept[1]
        value = make()
        with self._lock:
            self._kept_[key] = (self.clock(), value)
        return value

    def page_door(self, site: str) -> tuple[list, object]:
        """(the secrets the site's page may be signed with, newest first; its door, None until it handed over its key)."""
        if not self.app:
            return ([self.secret] if self.secret else [], self.tenant) if site == self.site else ([], None)
        record = self.store.get(site) if shops.site_of(site) else None
        door = self.door(site) if record else None               # a site nobody connected is never looked up again
        if door is not None:
            door.timeout = PAGE_S
        return [k.decode() if isinstance(k, bytes) else k for k in shops.secrets_for(record, f"{self.app}:sub:desk")], door

    def site_now(self, door, site: str) -> datetime.datetime:
        zone = self._kept(("zone", site), lambda: zone_of(
            (door.doc("System Settings", "System Settings") or {}).get("time_zone") or SITE_DEFAULT_ZONE))
        return datetime.datetime.fromtimestamp(self.now(), zone)

    def tills(self, door, site: str, fresh: bool = False) -> dict:
        """{store: it, with its price list, till profile, label format and walk-in customer}: the stores a till sells from."""
        def read():
            warehouses, profiles, formats = together([
                lambda: self.warehouses(door), lambda: door.rows("POS Profile", slp.PROFILE_FIELDS, []),
                lambda: door.rows("Thermal Label", ["name", "label_type"], [])])
            return {s["name"]: s for s in slp.stores(warehouses, profiles, formats) if s["profile"]}
        return self._kept(("tills", site), read, fresh)

    def open(self, body: dict) -> dict:
        late = False
        for site in self.store.sites() if self.app else [self.site]:
            secrets, door = self.page_door(site)
            for secret in secrets:
                payload, why = session.read_context(body.get("ctx"), secret, self.now())
                late = late or why == "late"
                if not payload:
                    continue
                user = payload.get("user")
                if not isinstance(user, str) or not user or user == "Guest":
                    return {"state": "no_user"}
                if door is None:
                    return {"state": "not_set_up", "why": NOT_SET_UP}
                return {"state": "open", "t": session.make_session(secret, site, user, self.now()), "user": user,
                        "lang": payload.get("lang") or "en", "theme": payload.get("theme"),
                        "stores": sorted(self.tills(door, site, fresh=True))}
        return {"state": "late" if late else "unknown"}

    def session(self, body: dict) -> tuple[str, str, object]:
        """(site, user, door) of a call's own session, checked; else the page is told what to do."""
        token = body.get("t")
        claims = session.session_claims(token)
        secrets, door = self.page_door(claims["s"]) if claims else ([], None)
        if not any(session.session_holds(token, s) for s in secrets) or self.now() > claims["x"]:
            raise _Answer({"state": "late", "why": LATE})
        if door is None:
            raise _Answer({"state": "not_set_up", "why": NOT_SET_UP})
        return claims["s"], claims["u"], door

    def prices(self, door, store: dict, codes: list, today: datetime.date) -> tuple[dict, dict, str, object]:
        """(the items, their units' sizes, the till's currency, and ``price(item, unit)``): the till's price for one of the
        unit before promotions, 0 when the till has none, None when the app cannot be sure of it (``slp.sure``)."""
        items = {i["name"]: i for i in self.chunked(door, "Item", slp.ITEM_FIELDS, [], "name", codes)}
        every = sorted({*items, *(i["variant_of"] for i in items.values() if i.get("variant_of"))})
        on = [["price_list", "=", store["price_list"]]]
        sizes, rows, own, (till, currency) = together([
            lambda: self.chunked(door, "UOM Conversion Detail", ["parent", "uom", "conversion_factor"], [], "parent", every,
                                 parent="Item"),
            lambda: self.chunked(door, "Item Price", slp.PRICE_FIELDS, on + slp.GENERAL, "item_code", every),
            lambda: self.chunked(door, "Item Price", slp.OWN_FIELDS, on + [["customer", "=", store["walk_in"]]], "item_code",
                                 every) if store["walk_in"] else [],
            lambda: self.till_prices(door, store["profile"], sorted(items)),
        ])
        factors = {(f.get("parent"), f.get("uom")): f.get("conversion_factor") for f in sizes}
        rows, own = slp.by_item(rows), slp.by_item(own)

        def price(code: str, unit: str):
            item = items.get(code)
            if not item or int(item.get("disabled") or 0) or int(item.get("has_variants") or 0):
                return 0
            mine = own.get(code, []) + own.get(item.get("variant_of") or "", [])
            if not slp.sure(item, unit, till, rows, mine, factors, today, currency):
                return None
            return round(slp.money(slp.price_of(item, unit, till, rows, factors, today)), 4)
        return items, factors, currency, price

    def look(self, door, site: str, store: dict, code: str, picked: bool = False) -> dict | None:
        """What a scanned code names, with the till's price for each unit the till sells it in: a barcode, a serial number or
        a lot (the site's own lookup), else the code as an item's own (``picked`` from a search by name: only that). None
        when it names nothing."""
        hit = {} if picked else door.call("scan_barcode", {"search_value": code})
        name = hit.get("item_code") or code
        items, factors, currency, price = self.prices(door, store, [name], self.site_now(door, site).date())
        if not items:
            return None
        (item,) = items.values()
        stock = item.get("stock_uom") or ""
        one = int(item.get("has_serial_no") or 0) or int(item.get("custom_is_weighted_item") or 0)       # sold in its stock unit alone
        units = [stock] + sorted(u for c, u in factors if c == item["name"] and u != stock and not one)
        tap = slp.tap_unit(item, factors)
        return {"item": item["name"], "item_name": (item.get("item_name") or item["name"])[:140], "scanned": code,
                "lot": int(bool(hit.get("batch_no"))), "off": int(item.get("disabled") or 0), "currency": currency, "decimals": shelf.decimals(currency),
                "unit": hit.get("uom") if hit.get("uom") in units else tap,
                "units": [{"unit": u, "price": price(item["name"], u)} for u in units]}

    def find(self, door, site: str, store: dict, body: dict) -> dict:
        code, item, text = (shelf.scan_text(body.get(k)) for k in ("code", "item", "text"))
        if code or item:
            got = self.look(door, site, store, item or code, picked=bool(item))
            return {"state": "ok", "item": got} if got else {"state": "not_found", "why": NOT_FOUND}
        if not text:
            return _refused("Scan the label, or type the item's name.")
        like = f"%{text}%"
        rows = door.rows("Item", ["name", "item_name"], [["disabled", "=", 0], ["is_sales_item", "=", 1], ["has_variants", "=", 0]],
                         or_filters=[["item_name", "like", like], ["name", "like", like]], limit=SEARCH_MAX, order_by="item_name asc")
        return {"state": "ok", "items": [{"item": r["name"], "item_name": r.get("item_name") or r["name"]} for r in rows]}

    def round_of(self, door, key: str, user: str, store: str, at: datetime.datetime) -> dict:
        """The person's round by the page's own key, made at its first check."""
        def read():
            return door.rows(shelf.ROUND, ["name", "done_at"], [["client_key", "=", key], ["store", "=", store], ["checked_by", "=", user]])
        found = read()
        if found:
            return found[0]
        try:
            return door.insert(shelf.ROUND, {"client_key": key, "store": store, "checked_by": user,
                                             "started_at": at.strftime("%Y-%m-%d %H:%M:%S"), "day": at.date().isoformat()})
        except TenantError as e:
            found = read() if e.kind in TWICE else []            # two checks of a new round at once
            if not found:
                raise
            return found[0]

    def save(self, door, site: str, user: str, store: dict, body: dict) -> dict:
        key, rnd, answer = body.get("key"), body.get("round"), body.get("answer")
        if not all(isinstance(k, str) and 8 <= len(k) <= 64 and k.replace("-", "").isalnum() for k in (key, rnd)) or answer not in shelf.ANSWERS:
            return _refused(OPEN_AGAIN)
        back, now = bool(body.get("taken_back")), self.site_now(door, site)
        at = shelf.checked_at(body.get("at"), now)
        this = self.round_of(door, rnd, user, store["name"], at)
        kept = lambda: door.rows(shelf.CHECK, ["name"] + CHECK_OUT, [["client_key", "=", key]])     # noqa: E731
        if back:
            for old in kept():
                if this.get("done_at"):
                    return _refused(IS_DONE)
                door.update(shelf.CHECK, old["name"], {"taken_back": 1})
                return {"state": "saved", "check": dict({k: old.get(k) for k in CHECK_OUT}, taken_back=1)}
        label = shelf.typed_price(body.get("price")) if answer == shelf.WRONG else 0.0
        seen = {"item": shelf.scan_text(body.get("item")), "item_name": str(body.get("item_name") or "")[:140],
                "unit": shelf.scan_text(body.get("unit")), "currency": shelf.scan_text(body.get("currency"))}
        till = body.get("till")
        if not seen["item"] or till is None:                     # made with no signal: its price is the till's of now
            code = seen["item"] or shelf.scan_text(body.get("scanned"))
            got = self.look(door, site, store, code, picked=bool(seen["item"])) if code else None
            if got is None:
                return _refused("No item with this code.")
            unit = seen["unit"] if seen["unit"] in [u["unit"] for u in got["units"]] else got["unit"]
            seen, till = dict({k: got[k] for k in ("item", "item_name", "currency")}, unit=unit), next(
                u["price"] for u in got["units"] if u["unit"] == unit)
        elif isinstance(till, bool) or not isinstance(till, (int, float)):
            till = None                                          # the page was told the app cannot tell
        check = dict(seen, shelf_check=this["name"], store=store["name"], checked_by=user, client_key=key,
                     checked_at=at.strftime("%Y-%m-%d %H:%M:%S"), scanned=shelf.scan_text(body.get("scanned")),
                     taken_back=int(back), **shelf.judge(answer, till, label, seen["currency"]))
        again = bool(this.get("done_at")) and not back and not kept()
        if again:                                                # made before Done and sent after it: the round is added up again
            door.update(shelf.ROUND, this["name"], {"done_at": None})
        try:
            door.insert(shelf.CHECK, check)
        except TenantError as e:
            if e.kind == "LinkValidationError":
                return _refused("This item is not in iVendNext any more.")
            old = kept() if e.kind in TWICE else []              # sent before, its answer lost: kept once
            if not old:
                raise
            check = old[0]
            if back and not int(check.get("taken_back") or 0):   # taken back while its own save was on its way
                door.update(shelf.CHECK, check["name"], {"taken_back": 1})
                check["taken_back"] = 1
        return {"state": "saved", "check": {k: check.get(k) for k in CHECK_OUT}, "again": int(again)}

    def _claim(self, name: str, take: bool = True) -> bool:
        """Take (or free) a round, so that two calls never add one up at once: in the shops' table for a function's copies,
        in this process for one retailer's."""
        if self.app:
            return self.store.claim(name, self.now(), CLAIM_S) if take else self.store.delete(name)
        with self._lock:
            if not take:
                self._claims.discard(name)
            elif name in self._claims:
                return False
            self._claims.add(name) if take else None
            return True

    def finish(self, door, site: str, store: dict | None, name: str, wait_s: float = 0) -> dict | None:
        """Add up a round: its figures, one label list of the wrong and missing labels its earlier lists do not hold, and the
        time it was done. None while another call is at it for longer than ``wait_s``."""
        claim, end = f"round|{site}|{name}", self.clock() + wait_s
        while not self._claim(claim):
            if self.clock() >= end:
                return None
            self.sleep(0.5)
        try:
            checks = door.rows(shelf.CHECK, ["name"] + CHECK_OUT, [["shelf_check", "=", name]])
            out, want = shelf.tally(checks), shelf.wanted(checks)
            names = {c["item"]: c.get("item_name") for c in checks if c.get("item")}
            lists = [r["name"] for r in door.rows(slp.LIST, ["name"], [[shelf.LIST_FIELD, "=", name]])] if want else []
            held: dict = {}
            for r in self.chunked(door, slp.DETAIL, ["parent", "item", "uom", "quantity_to_print"], [], "parent", lists, parent=slp.LIST):
                pair = (r.get("item"), r.get("uom") or "")
                held[pair] = held.get(pair, 0) + int(r.get("quantity_to_print") or 0)
            now, prices, currency = self.site_now(door, site), {}, ""
            if want and store:
                _, _, currency, price = self.prices(door, store, sorted({c for c, _ in want}), now.date())
                prices = {pair: price(*pair) for pair in want}
            rows, left = shelf.to_print(want, prices if store else {p: None for p in want}, held, currency)
            if rows and store and store["format"]:
                codes = slp.by_item(self.chunked(door, "Item Barcode", ["parent", "barcode", "uom"], [], "parent",
                                                 sorted({c for c, _ in rows}), parent="Item"), "parent")
                door.insert(slp.LIST, shelf.round_list(store, [
                    {"item": c, "description": (names.get(c) or c)[:slp.DESC_MAX], "uom": u, "quantity_to_print": n,
                     "price": p, "bar_code": slp.barcode_of(codes, c, u)} for (c, u), (p, n) in sorted(rows.items())], name))
                held = {**held, **{pair: held.get(pair, 0) + n for pair, (_, n) in rows.items()}}
                rows = {}
            out.update(labels=sum(held.values()), note=shelf.note_of(left, names, bool(rows)))
            door.update(shelf.ROUND, name, dict(out, done_at=now.strftime("%Y-%m-%d %H:%M:%S")))
            return dict(out, no_format=int(bool(rows)))
        finally:
            self._claim(claim, take=False)

    def done(self, door, site: str, user: str, store: dict, body: dict) -> dict:
        found = door.rows(shelf.ROUND, ["name"], [["client_key", "=", str(body.get("round") or "")], ["store", "=", store["name"]],
                                                  ["checked_by", "=", user]])
        if not found:
            return _refused("No label is checked in this round yet.")
        # the store as it is now: a label format set a minute ago counts
        out = self.finish(door, site, self.tills(door, site, fresh=True).get(store["name"]), found[0]["name"], wait_s=8)
        return {"state": "done", "round": out} if out else {"state": "unavailable", "why": UNREACHABLE}

    def end_rounds(self, door, site: str) -> int:
        """End each round nobody ended, two hours after its last check arrived. A site on a version with no shelf checks has
        none, and a round that fails stops neither the others nor the price lists."""
        ended = 0
        try:
            rounds = door.rows(shelf.ROUND, ["name", "store", "creation"], [["done_at", "is", "not set"]])
            if not rounds:
                return 0
            last = {r["shelf_check"]: r["last"] for r in self.chunked(door, shelf.CHECK, ["shelf_check", "max(creation) as last"], [],
                                                                      "shelf_check", [r["name"] for r in rounds], group_by="shelf_check")}
            over = self.site_now(door, site).replace(tzinfo=None) - datetime.timedelta(seconds=shelf.ROUND_ENDS_S)
            tills = self.tills(door, site, fresh=True)
        except TenantError as e:
            if e.code not in NO_CHECKS:
                print(json.dumps({"rounds_failed": str(e)}), flush=True)
            return 0
        for r in rounds:
            if (slp.when(last.get(r["name"]) or r["creation"]) or over) > over:
                continue
            try:
                ended += bool(self.finish(door, site, tills.get(r["store"]), r["name"]))
            except (TenantError, dynamo.StoreError) as e:
                print(json.dumps({"round_failed": r["name"], "error": str(e)}), flush=True)
        return ended

    def api(self, verb: str, raw: bytes) -> tuple[int, dict]:
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return 400, {"state": "unknown"}
        try:
            if verb == "open":
                return 200, self.open(body)
            site, user, door = self.session(body)
            store = self.tills(door, site).get(body.get("store")) if isinstance(body.get("store"), str) else None
            if store is None:
                return 200, _refused(NO_STORE)
            if verb == "find":
                return 200, self.find(door, site, store, body)
            return 200, (self.save if verb == "save" else self.done)(door, site, user, store, body)
        except _Answer as a:
            return 200, a.args[0]
        except shelf.Refusal as e:
            return 200, _refused(str(e))
        except TenantError as e:
            print(json.dumps({"page": verb, "error": str(e), "kind": e.kind}), flush=True)
            if e.kind == "PermissionError" or e.code in (401, 403):
                return 200, {"state": "not_set_up", "why": REFUSED}
            return 503, {"state": "unavailable", "why": UNREACHABLE}

    def page_test(self, headers, raw: bytes) -> tuple[int, dict]:
        """The site's test call to the page: checked with the page's secret. It reads any one item with its unit, no more."""
        def read():
            if (door := self.door(site)) is None:
                raise KeyRefused("the site has not handed over its key")
            door.rows("Item", ["name", "stock_uom"], [], limit=1)
        site = shops.site_of(headers.get(shops.SITE_HEADER)) if self.app else self.site
        stamp, sig = headers.get("X-iVendNext-Timestamp") or "", headers.get("X-iVendNext-Signature") or ""
        for s in self.page_door(site or "")[0]:
            want = base64.b64encode(hmac.new(s.encode(), f"{stamp}.".encode() + (raw or b""), hashlib.sha256).digest()).decode()
            if stamp and hmac.compare_digest(want, sig):
                return testcall.answer("desk", read, KeyRefused)
        return 401, {"error": "the signature does not match"}

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        claimed = function.Claimed(self.store, seconds) if self.app else None
        files, begun, sites = {}, self.clock(), claimed.sites() if claimed else [self.site]
        try:
            for site in sites:
                try:
                    door = self.door(site, claimed)
                    if door:
                        files[site] = filepass.Files(self, door, begun + seconds * 2 / 3, sys.modules[__name__])
                    ended = self.end_rounds(door, site) if door else 0      # its own failure never stops the price lists
                    out[site] = dict(self.pass_site(door), **({"rounds": ended} if ended else {})) if door else {"state": "not_set_up"}
                except TenantError as e:
                    out[site] = {"error": str(e)}
            # then the price files, every retailer's scales and small changes before anybody's whole label files
            for site in list(files):
                self.stage(files, site, lambda f: f.small() if f.open() else files.pop(site))
            for site in sorted(files, key=lambda s: len(files[s].labels)):     # one large chain never keeps the others waiting
                self.stage(files, site, lambda f: f.mornings())
                out[site]["files"] = files[site].out if site in files else "stopped"
        finally:
            for site in sites if claimed else ():
                claimed.release(site)
        print(json.dumps({"pass": out}), flush=True)
        return out

    @staticmethod
    def stage(files: dict, site: str, work) -> None:
        """One part of a retailer's price files: a fault in it ends that retailer's files for this pass and nothing else."""
        try:
            work(files[site])
        except Exception as e:                      # noqa: BLE001 — never the other retailers' files
            if isinstance(e, KeyRefused):
                files[site].unread()
            files.pop(site, None)
            print(json.dumps({"files_failed": site, "error": str(e) if isinstance(e, TenantError) else type(e).__name__}), flush=True)

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        """Every call: (status, body, headers). The web server and the function entry both use it."""
        path = path.split("?", 1)[0]
        if method == "GET":
            if path == "/health":
                return _json(200, {"ok": 1, "zones": zones_ok()})
            if path == PAGE or path.startswith(PAGE + "/"):
                fname, ctype = STATIC.get(path[len(PAGE):].lstrip("/"), ("", ""))
                if fname:
                    with open(os.path.join(HERE, fname), "rb") as f:
                        return 200, f.read(), {"Content-Type": ctype, "Content-Security-Policy": CSP, "Cache-Control": "no-cache",
                                               "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff"}
        if method == "POST":
            if self.app and path in (shops.CONNECT, shops.DISCONNECT):
                return _json(*shops.handle(self.store, self.app, path, headers, raw))
            if path.rstrip("/") == PAGE and testcall.is_test(headers):
                return _json(*self.page_test(headers, raw))
            if path.startswith("/slp/api/") and path[len("/slp/api/"):] in API:
                return _json(*self.api(path[len("/slp/api/"):], raw))
        return _json(404, {"error": "not found"})


def _json(code: int, body: dict) -> tuple[int, bytes, dict]:
    return code, json.dumps(body).encode(), {"Content-Type": "application/json", "Cache-Control": "no-store",
                                             "X-Content-Type-Options": "nosniff"}


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
    """One call, and one log line (the route, the status and the time; never the body or a key)."""
    t0 = time.monotonic()
    code, body, hdrs = svc.handle(method, path, headers, raw)
    print(json.dumps({"route": path.split("?", 1)[0][:24], "status": code,
                      "ms": int((time.monotonic() - t0) * 1000)}), flush=True)
    return code, body, hdrs


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _answer(self, method: str):
            raw = b""
            if method == "POST":
                raw = self.rfile.read(min(int(self.headers.get("Content-Length") or 0), BODY_MAX))
            code, body, hdrs = handle(svc, method, self.path, self.headers, raw)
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
    """As a function on CitiXsys hosting (app.json "runs": "function", "schedule"). A scheduled call carries
    ``{"ivn_schedule": "pass"}``; every other call is the load balancer's."""
    if "svc" not in _KEPT:
        _KEPT["svc"] = Service(dict(os.environ))
    if isinstance(event, dict) and "ivn_schedule" in event:
        left = context.get_remaining_time_in_millis() / 1000 if hasattr(context, "get_remaining_time_in_millis") else 900
        out = _KEPT["svc"].pass_all(left)
        return {"schedule": str(event["ivn_schedule"]), "shops": len(out)}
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
    once = bool(args) and args[0] == "--pass"
    args = args[1:] if once else args
    conf = dict(os.environ, **(env_file(args[0]) if args else {}))
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY"))):
        raise SystemExit("set IVN_SHOP_URL and IVN_SHOP_KEY (one retailer), or IVN_LIBRARY_APP with a store (many "
                         "retailers)")
    svc = Service(conf)
    if once:                                          # one pass, as the hosting's schedule runs it
        svc.pass_all()
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": slp.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
