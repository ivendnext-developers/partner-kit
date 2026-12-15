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
and writes nothing: the routing is the same every time, so no press needs remembering. The shop's save may change the
total (a store's own item tax, a price limited to a warehouse): the answer then says so.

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

import http.client
import json
import os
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
APP_NAME = "Send to store"
NOT_SET_UP = (f"{APP_NAME} is not set up yet: no key from this shop has reached it. Ask your manager to check that the "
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
NOT_SAVED = "The shop would not save this order. Open it and press Save to see why, then press Send to store again."


def no_store(territory: str) -> str:
    return route._fit(f"No store serves {territory} or the territories above it. Ask your manager to set Serving store "
                      "on the territory, then press Send to store again.")


def no_stock_no_store(territory: str) -> str:
    return route._fit(f"No store has every line of this order in stock, and no store serves {territory} or the territories "
                      "above it. Ask your manager to set Serving store on the territory, or press again when the stock is in.")


def not_taken(store: str) -> str:
    return route._fit(f"{store} cannot ship this order. Ask your manager to check that it is a store of this order's "
                      "company, not a group and not disabled, then press Send to store again.")


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code = code            # the shop's HTTP status, when it answered one
        self.kind = kind            # the shop's error type (exc_type), never its message


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


def _kind(e: urllib.error.HTTPError) -> str:
    """The shop's error type from its error body (``exc_type``): a name the service branches on, never shown."""
    try:
        kind = json.loads(e.read(64 * 1024) or b"{}").get("exc_type")
    except (OSError, ValueError, http.client.HTTPException, AttributeError):
        return ""
    return kind if isinstance(kind, str) and kind.isidentifier() else ""


class Tenant:
    """The service's only door into iVendNext: the record API, as the integration user (token key:secret)."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = 3):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _call(self, method: str, path: str, body: dict | None = None, query: dict | None = None) -> dict:
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        url += "?" + urllib.parse.urlencode(query) if query else ""     # a list read's; a record's name stays one segment
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise TenantError(f"{method} {path.split('/')[0]} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {path.split('/')[0]} -> {type(e).__name__}") from None   # the outcome is unknown

    def _doc(self, method: str, doctype: str, name: str, body: dict | None = None) -> dict:
        try:
            data = self._call(method, f"{doctype}/{name}", body)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"{method} {doctype} -> an answer with no record") from None
        if not isinstance(data, dict):
            raise TenantError(f"{method} {doctype} -> an answer with no record")
        return data

    def order(self, name: str) -> dict:
        return self._doc("GET", "Sales Order", name)

    def territory(self, name: str) -> dict:
        return self._doc("GET", "Territory", name)

    def warehouse(self, name: str) -> dict:
        return self._doc("GET", "Warehouse", name)

    def rows(self, doctype: str, fields: list, filters: list | None = None) -> list:
        """Every record of ``doctype`` (the list read, all pages), the named fields only."""
        q = {"fields": json.dumps(fields), "limit_page_length": "0"}
        if filters:
            q["filters"] = json.dumps(filters)
        try:
            data = self._call("GET", doctype, query=q)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"GET {doctype} -> an answer with no rows") from None
        if not isinstance(data, list):
            raise TenantError(f"GET {doctype} -> an answer with no rows")
        return [r for r in data if isinstance(r, dict)]

    def tree(self) -> dict:
        """The shop's district tree: {territory: {parent_territory, Serving store}}."""
        return {r["name"]: r for r in self.rows("Territory", ["name", "parent_territory", route.FIELD]) if r.get("name")}

    def stores(self, names: list) -> dict:
        """{warehouse: its company, group and disabled flags} for the named warehouses that exist."""
        return {r["name"]: r for part in _chunks(names) for r in self.rows(
            "Warehouse", ["name", "company", "is_group", "disabled"], [["name", "in", part]]) if r.get("name")}

    def stock(self, items: list, stores: list) -> dict:
        """{(item, warehouse): free stock}: the store's stock less what submitted orders reserve (Bin), less what its tills
        sold today and the day's close has not yet booked (submitted till sales not yet consolidated, their lines and their
        bundles' parts): the engine's own figure for a till's availability. No row is none."""
        out: dict = {}
        mine = set(stores)
        few = len(_chunks(stores)) == 1     # a short list of stores is a filter; a chain's long one is applied here
        for its in _chunks(items):          # 3 reads per part of the items, whatever the number of stores
            for r in self.rows("Bin", ["item_code", "warehouse", "actual_qty", "reserved_qty"],
                               [["item_code", "in", its]] + ([["warehouse", "in", stores]] if few else [])):
                k = (r.get("item_code"), r.get("warehouse"))
                if k[1] in mine:
                    out[k] = route._n(r.get("actual_qty")) - route._n(r.get("reserved_qty"))
            for child, qty in (("POS Invoice Item", "stock_qty"), ("Packed Item", "qty")):
                t = f"`tab{child}`"
                for r in self.rows("POS Invoice", [f"{t}.item_code", f"{t}.warehouse", f"{t}.{qty}"],
                                   [["POS Invoice", "docstatus", "=", 1],
                                    ["POS Invoice", "consolidated_invoice", "is", "not set"],
                                    [child, "item_code", "in", its]] + ([[child, "warehouse", "in", stores]] if few else [])):
                    k = (r.get("item_code"), r.get("warehouse"))
                    if k[1] in mine:
                        out[k] = out.get(k, 0.0) - route._n(r.get(qty))
        return out

    def non_stock(self, items: list) -> set:
        """The named items that are not stock items (a service in a bundle): they need no stock anywhere."""
        return {r["name"] for part in _chunks(items) for r in self.rows("Item", ["name", "is_stock_item"], [["name", "in", part]])
                if r.get("name") and not r.get("is_stock_item")}

    def write(self, name: str, body: dict) -> dict:
        return self._doc("PUT", "Sales Order", name, body)


URL_PART = 1200     # bytes of one encoded name list in a list read's address: two lists and the fields stay well under
                    # the 4 KB request line a site's web server takes (a chain's 150 stores, Arabic names included)


def _chunks(names: list) -> list:
    """``names`` in groups whose encoded list fits URL_PART, so no read's address is too long for the site."""
    out, part = [], []
    for n in names:
        if part and len(urllib.parse.quote(json.dumps(part + [n]))) > URL_PART:
            out.append(part)
            part = []
        part.append(n)
    return out + [part] if part else out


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

        def read(t):            # a territory up the tree that is gone ends the walk: nothing above it is named
            try:
                return door.territory(t)
            except TenantError as e:
                if e.code == 404:
                    return {}
                raise

        store, named_by, how = route.walk(territory, read)
        need = {}
        if how == route.NEAREST:
            parts = sorted({p.get("item_code") for p in order.get("packed_items") or [] if p.get("item_code")})
            need = route.need_of(order, door.non_stock(parts) if parts else set())
        if need:                # Ship from: the nearest store with the stock (an order with no stock line routes as 1.1)
            return self.route_by_stock(door, name, order, store, named_by, need)
        if not store:
            return _warning(no_store(territory))
        if route.routed(order, store):
            return route.already(store, named_by)
        try:            # the shop takes a group or another company's warehouse on a DRAFT and refuses it only at submit
            wh = door.warehouse(store)
        except TenantError as e:
            if e.code == 404:
                return _warning(not_taken(store))
            raise
        if not route.can_ship(wh, order):
            return _warning(not_taken(store))
        return self.write(door, name, order, store, named_by)

    def route_by_stock(self, door, name: str, order: dict, home, named_by, need: dict) -> dict:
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
                return _warning(no_stock_no_store(order["territory"]))
            if home not in ok:
                return _warning(not_taken(home))
            pick, why = home, route.SHORT
        else:
            why = "" if pick == home else route.STOCKED if home in ok or not home else route.OWN_OUT
        if route.routed(order, pick):
            return route.already(pick, named_by, why)
        return self.write(door, name, order, pick, named_by, why)

    def write(self, door, name: str, order: dict, store: str, named_by, why: str = "") -> dict:
        """Write the order to ``store`` once, carrying ``modified`` as read; a stale write is answered, never retried."""
        try:
            saved = door.write(name, route.plan(order, store))
        except TenantError as e:
            if e.kind == STALE:                 # someone saved it meanwhile: never write over their edit, nor retry;
                if route.routed(door.order(name), store):   # a second press (a double click, another copy) just routed it
                    return route.already(store, named_by, why)
                return _warning(CHANGED)
            if e.code == 417:                   # the order's own fault (a field the shop now requires): never its text
                return _warning(NOT_SAVED)
            raise
        return route.sent(order, store, named_by, saved, why)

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
            # a write may have landed; a second press finds the order routed and writes nothing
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
