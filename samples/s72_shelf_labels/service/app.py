#!/usr/bin/env python3
"""S72 — *Shelf labels for price changes*: the service that makes each store's label list (standard library only).

    a schedule ``pass`` (every hour): for each connected retailer, reads the stores, their POS Profiles and label
                        formats, each store's last *Price changes* list, the price rows changed since, the items, the
                        stores' stock records and barcodes, and the till's own price (``item_prices``), and makes ONE new
                        *Item Label Printing* list per store that has changes (``slp``)
    GET  /health        200 {"ok": 1, "zones": …}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

There is nothing to press: the store opens its label list in iVendNext Desk and presses *Print Labels*. Every read and
write is made with the app's own integration user's key (that user's rights): read on Warehouse, POS Profile, Item,
Item Price, Bin, Thermal Label and System Settings, read and create on Item Label Printing, and the till's
``item_prices``. It reads no customer and no sale: every price row it asks for is a general one (``slp.GENERAL``), and of
the rows for one customer it asks only which items have one, never whose or at what price. It keeps nothing between
passes: where a store's next list starts is read from that store's last list on the site.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_slp), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
SLP_PREFIX (default PP SLP; IVENDNEXT SLP for the library's app)

    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
    python3 service/app.py service/.env.local            # the web server (health and the handshake)
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``) and the server are S71's (``samples/s71_till_monitor/service/app.py``, kit ``main`` ``82609381``),
with a parent, or-filters and a group on a list read and the till's v1 call added, and no update or delete (the app
only reads and makes lists): a defect here is a defect there —
report it on the Partner Programme's board.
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
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import slp  # noqa: E402

READ_S = 30.0                        # one read in the pass, where nobody waits
WRITE_S = 120.0                      # one list written
READERS = 6                          # reads at once
WRITERS = 4                          # lists written at once
TILLS = 4                            # stores' tills asked at once
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (its own default)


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

    def __init__(self, base: str, key: str, secret: str, timeout: float = READ_S):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _open(self, method: str, url: str, what: str, body: bytes | None) -> dict:
        req = urllib.request.Request(url, data=body, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            # a list of thousands of labels takes longer to save than a read takes to answer
            wait = WRITE_S if method in ("POST", "PUT") and "/api/resource/" in url else self.timeout
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=wait) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise TenantError(f"{method} {what} -> HTTP {e.code}", e.code, kind) from None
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
             group_by: str = "") -> list:
        query = self.query(fields, filters, or_filters, parent, group_by)
        return [r for r in self._data("GET", doctype, query=query, kind=list) if isinstance(r, dict)]

    @staticmethod
    def query(fields: list, filters: list, or_filters: list | None = None, parent: str = "", group_by: str = "") -> dict:
        query = {"fields": fields, "filters": filters, "limit_page_length": 0}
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


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("SLP_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's field is not the sample's: every list would miss its mark
            raise SystemExit("IVN_LIBRARY_APP is set but SLP_PREFIX is not (IVENDNEXT SLP for the App library's app)")
        slp.use_prefix(prefix or "PP SLP")
        self.tenants, self.now = tenants, now
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY"])
            self.site = (urllib.parse.urlsplit(one["IVN_SHOP_URL"]).netloc or "").lower()
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])

    def door(self, site, store=None):
        """The retailer's door: None until its site handed over the app's user's key."""
        if not self.app:
            return self.tenant if site == self.site else None
        record = (store or self.store).get(site)
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None

    @staticmethod
    def warehouses(door) -> list:
        """The warehouses that hold stock, with the app's own and the Handheld's label format where the Handheld is installed (a site without it has no such
        field, and the read naming it is refused: read again without it)."""
        mine = slp.WAREHOUSE_FIELDS + [slp.FORMAT_FIELD]
        try:
            return door.rows("Warehouse", mine + [slp.HH_FORMAT], [["is_group", "=", 0]])
        except TenantError as e:
            if e.code in (401, 403) or e.code is None:
                raise
            return door.rows("Warehouse", mine, [["is_group", "=", 0]])

    @staticmethod
    def chunked(door, doctype: str, fields: list, filters: list, key: str, codes: list, **more) -> list:
        """One list read per chunk of ``codes`` (``key`` in the chunk), the chunks side by side."""
        return [r for part in together([lambda c=c: door.rows(doctype, fields, filters + [[key, "in", c]], **more)
                                         for c in slp.chunks(sorted(codes))]) for r in part]

    @staticmethod
    def till_prices(door, profile: str, codes: list) -> dict:
        """The till's own list price today for each item, as a tap at that POS Profile's till rings it to the store's
        walk-in customer (one call at a time for one till; ``TILLS`` stores' tills at once at most, since the tills
        share the site's workers with the pass)."""
        out = {}
        for part in slp.chunks(sorted(codes), slp.PRICES_MAX, by_bytes=False) if profile else []:
            for row in door.call("item_prices", {"pos_profile": profile, "items": part}).get("items") or []:
                if isinstance(row, dict) and row.get("item_code"):
                    out[row["item_code"]] = row.get("price_list_rate")
        return out

    def last_lists(self, door, todo: list, last: dict) -> dict:
        """Each store's last *Price changes* list's rows, (item, unit, price): what a new list need not hold again."""
        marks = {s["name"]: slp.when(last.get(s["name"])) for s in todo if last.get(s["name"])}
        if not marks:
            return {}
        lists = self.chunked(door, slp.LIST, ["name", "warehouse", slp.FIELD],
                             [[slp.FIELD, ">=", min(marks.values()).strftime(slp.STAMP)]], "warehouse", list(marks))
        names = {d["name"]: d["warehouse"] for d in lists if marks.get(d.get("warehouse")) == slp.when(d.get(slp.FIELD))}
        rows = self.chunked(door, slp.DETAIL, ["parent", "item", "uom", "price"], [], "parent", list(names), parent=slp.LIST)
        out: dict = {}
        for r in rows:
            out.setdefault(names.get(r.get("parent")), []).append(r)
        return {store: slp.held(rs) for store, rs in out.items() if store}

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
        lists = sorted({s["price_list"] for s in todo})
        firsts = {pl: min(s["since"] for s in todo if s["price_list"] == pl) for pl in lists}
        edge = datetime.timedelta(seconds=slp.OVERLAP_S)
        changed = dict(zip(lists, together([lambda pl=pl: door.rows("Item Price", slp.PRICE_FIELDS, [
            ["price_list", "=", pl]] + slp.GENERAL, or_filters=[
            ["modified", ">", (firsts[pl] - edge).strftime(slp.STAMP)],
            ["valid_from", ">", firsts[pl].date().isoformat()],
            ["valid_upto", ">=", firsts[pl].date().isoformat()]]) for pl in lists])))
        pairs = {s["name"]: slp.changes_for(changed[s["price_list"]], s["since"], today) for s in todo}
        todo = [s for s in todo if pairs[s["name"]]]
        if not todo:
            print(json.dumps({"site_pass": out}), flush=True)
            return out
        codes = sorted({c for s in todo for c, _ in pairs[s["name"]]})
        named, kids = together([
            lambda: self.chunked(door, "Item", slp.ITEM_FIELDS, [], "name", codes),
            # a price on a template prices its variants
            lambda: self.chunked(door, "Item", slp.ITEM_FIELDS, [], "variant_of", codes),
        ])
        items = {i["name"]: i for i in named + kids if i.get("name")}
        variants = {}
        for k in kids:
            variants.setdefault(k.get("variant_of"), []).append(k["name"])
        for s in todo:
            pairs[s["name"]] = slp.with_variants(pairs[s["name"]], variants)
        every = sorted(items)
        bins, barcodes, factors, own, *price_rows = together([
            # every store's stock records for these items, the stores kept in memory: a chain's store names never
            # ride the request line
            lambda: self.chunked(door, "Bin", ["item_code", "warehouse"], [], "item_code", every),
            lambda: self.chunked(door, "Item Barcode", ["parent", "barcode", "uom"], [], "parent", every, parent="Item"),
            lambda: self.chunked(door, "UOM Conversion Detail", ["parent", "uom", "conversion_factor"], [], "parent",
                                 every, parent="Item"),
            # the items that some customer has a price of its own for: their codes alone. A store's walk-in customer may
            # be one, so these items are asked at each store's own till
            lambda: self.chunked(door, "Item Price", ["item_code"], [["customer", "is", "set"]], "item_code",
                                 sorted({*every, *(i["variant_of"] for i in items.values() if i.get("variant_of"))}),
                                 group_by="item_code"),
        ] + [lambda pl=pl: self.chunked(door, "Item Price", slp.PRICE_FIELDS, [["price_list", "=", pl]] + slp.GENERAL,
                                        "item_code", every) for pl in lists])
        rows_of = {pl: slp.by_item(rs) for pl, rs in zip(lists, price_rows)}
        barcodes = slp.by_item(barcodes, "parent")
        factors = {(f.get("parent"), f.get("uom")): f.get("conversion_factor") for f in factors}
        mine = {s["name"] for s in todo}
        stocked = {}
        for b in bins:
            if b.get("warehouse") in mine:
                stocked.setdefault(b["warehouse"], set()).add(b.get("item_code"))
        # the till's own price for what each store stocks, in the unit a tap rings: once a price list, but for an item
        # (or its template) that some customer has a price of its own for, once a store: each store's till rings it to
        # that store's walk-in customer. A store with no till takes the general price (``slp.dated_price``)
        own = {r.get("item_code") for r in own}
        asked = {s["name"]: {c for c, u in pairs[s["name"]] if c in items and slp.rung(items[c], u, factors)
                             and c in stocked.get(s["name"], ())} for s in todo}
        apart = {s["name"]: {c for c in asked[s["name"]] if c in own or items[c].get("variant_of") in own} for s in todo}
        priced = {}
        for pl in lists:
            on = [s for s in todo if s["price_list"] == pl]
            profile = next((s["profile"] for s in on if s["profile"]), "")
            priced[pl] = self.till_prices(door, profile, sorted({c for s in on for c in asked[s["name"]] - apart[s["name"]]}))
        stores_own = dict(zip([s["name"] for s in todo], together([
            lambda s=s: self.till_prices(door, s["profile"], sorted(apart[s["name"]])) for s in todo], TILLS)))
        already = self.last_lists(door, todo, last)
        made = []
        for s in todo:
            rows = slp.label_rows(pairs[s["name"]], items, stocked.get(s["name"], set()),
                                  {**priced[s["price_list"]], **stores_own[s["name"]]}, rows_of[s["price_list"]],
                                  barcodes, factors, today, already.get(s["name"], set()))
            if rows:
                made.append((s["name"], slp.new_list(s, rows, now)))

        def write(store, body):
            def run():
                try:
                    door.insert(slp.LIST, body)
                    return len(body[slp.ROWS])
                except TenantError as e:
                    print(json.dumps({"list_failed": store, "error": str(e)}), flush=True)
                    return None
            return run

        for n in together([write(st, b) for st, b in made], WRITERS):
            if n is None:
                out["failed"] += 1
            else:
                out["lists"] += 1
                out["labels"] += n
        print(json.dumps({"site_pass": out}), flush=True)
        return out

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        claimed = function.Claimed(self.store, seconds) if self.app else None
        for site in (claimed.sites() if claimed else [self.site]):
            try:
                door = self.door(site, claimed)
                out[site] = self.pass_site(door) if door else {"state": "not_set_up"}
            except TenantError as e:
                out[site] = {"error": str(e)}
            finally:
                if claimed:
                    claimed.release(site)
        print(json.dumps({"pass": out}), flush=True)
        return out

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        """Every call: (status, body, headers). The web server and the function entry both use it."""
        path = path.split("?", 1)[0]
        if method == "GET":
            return _json(200, {"ok": 1, "zones": zones_ok()}) if path == "/health" else _json(404, {"error": "not found"})
        if method == "POST" and self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        return _json(404, {"error": "not found"})


def _json(code: int, body: dict) -> tuple[int, bytes, dict]:
    return code, json.dumps(body).encode(), {"Content-Type": "application/json", "Cache-Control": "no-store",
                                             "X-Content-Type-Options": "nosniff"}


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
    """One call, and one log line (the route, the status and the time; never the body or a key)."""
    t0 = time.monotonic()
    code, body, hdrs = svc.handle(method, path, headers, raw)
    print(json.dumps({"route": path.split("?", 1)[0][:20], "status": code,
                      "ms": int((time.monotonic() - t0) * 1000)}), flush=True)
    return code, body, hdrs


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _answer(self, method: str):
            raw = b""
            if method == "POST":
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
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
