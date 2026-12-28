#!/usr/bin/env python3
"""S36 — *Duty-free allowance*: the service behind the shop's check before payment (standard library
only).

    POST /dfa/check   the shop's signed check (``check/1``)   →  200 {"verdict": "allow" | "refuse", ...}
    GET  /health      200 {"status": "ok"}
    POST /ivendnext/connect · /ivendnext/disconnect   many shops: the app template's handshake (shops.py)

On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"; ``lambda_handler`` below): it only
answers presses.

The call is checked with the secret the install made for the check, ``<app>:sub:allowance``. A sale that sells nothing (a
refund) is allowed at once, and a sale with no boarding pass is refused, both without reading the shop. Otherwise the
shop's settings (``<prefix> Settings``: the record titled as the till's POS Profile, else ``Default``) and its item groups (with their allowance fields) are read
with the app's integration key and kept one minute (``KEPT_TTL``). The pass is judged (``dutyfree.pass_problem``); then, if
the sale holds an item of a limited group, the basket's items are read (their stock unit and *Counts toward the allowance
as*; the units of those rung in another one; never an item's own record), and what the passenger already bought: the lines of every submitted POS Invoice whose pass is this passenger's for this
flight (``dutyfree.same_passenger``), in one read that asks for no customer and no payment. The pass goes in that read's body,
never in its address: web servers keep addresses in their logs. ``dutyfree.counted`` makes one sale of each order. From release 27.1.0
the till says which order a change replaces (``changes_order``) and what an exchange gives back (``exchange_of``); before it, the names of
the customer's open orders are read when an order is changed. The service writes nothing to the shop.

When the shop cannot be read, the service answers 503 and the till applies the subscription's down answer
(``allow_and_flag`` in this manifest: the sale goes on and is flagged). When the shop has not handed over its integration
user's key yet, or refuses it (401 or 403: a key withdrawn, a user disabled, a right not given), it answers 403: nothing was
judged, so the down answer applies there too, never a refusal of ours. The site's *Test connection* gets the same 403 (so here a
test call reads the settings and groups, and asks for no item and for the sales on no pass): for an app CitiXsys hosts it then
says to press *Connect again*.

ONE SHOP (env or an env file):
    IVN_CHECK_SECRET   the check's secret (handed back at install as pp_dfa:sub:allowance)
    IVN_SHOP_URL       the shop's address, e.g. https://shop.example.com
    IVN_SHOP_KEY       the app's integration user's key, "<api key>:<api secret>"
MANY SHOPS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_dfa), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
                       Each shop connects itself after its install and hands over the check's secret and its integration
                       user's key ("user:<email>": "<api key>:<api secret>"); every call names its shop (X-iVendNext-Site).
DFA_PREFIX (default PP DFA; IVENDNEXT DFA for the library's app) · PORT (default 8080)

    python3 service/app.py [service/.env.local]
"""

from __future__ import annotations

import http.client
import json
from concurrent.futures import ThreadPoolExecutor
import os
import signal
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
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import dutyfree  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

KEY, ROUTE = "allowance", "/dfa/check"   # the subscription's key in the manifest; its secret is "<app>:sub:<key>"
STOP_S = 8                               # at SIGTERM, how long a call in hand is waited for: the platform kills at about 10
KEPT_TTL, READ_TIMEOUT = 60, 1.3         # three steps of reads at most (settings and groups; items and earlier sales; the
                                         # rest of the items), each read 1.3 s per wait on its connection, inside the
                                         # check's 5 s; a slower shop gets the down answer
HEAD = ("name", "transaction_mode", "custom_pos_recall_reference", "custom_deliver_against", "return_against")
LINE = ("name", "item_code", "item_group", "stock_qty")   # read as line_name, line_item_code …
NOT_CONNECTED = "not connected: the app has no key that this site takes; an administrator presses Connect again on its package"


class ShopUnreadable(Exception):
    pass


class KeyRefused(ShopUnreadable):
    """The app has no key that the shop takes: none handed over yet, or the shop answered 401 or 403 (a key withdrawn, a user
    disabled or a right not given: the app reads Item Group, Item and POS Invoice), not an outage."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


class ShopApi:
    """The reads the service makes, with the shop's own key. Swapped for a stand-in in the tests."""

    def _get(self, url: str, key: str, path: str, query: dict | None = None, body: dict | None = None):
        """``query`` goes in the address; ``body`` in the request's body, which the shop reads in its place: for a pass,
        and for a list of names of any length (a shop refuses a request line over 4,094 bytes)."""
        q = f"?{urllib.parse.urlencode(query)}" if query else ""
        req = urllib.request.Request(f"{url.rstrip('/')}{path}{q}", method="GET", data=json.dumps(body).encode() if body else None,
                                     headers={"Authorization": f"token {key}", "Accept": "application/json",
                                              **({"Content-Type": "application/json"} if body else {})})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=READ_TIMEOUT) as r:
                return json.loads(r.read() or b"{}") or {}
        except urllib.error.HTTPError as e:
            e.close()
            raise (KeyRefused if e.code in (401, 403) else ShopUnreadable)(f"the shop answered {e.code}") from None
        except (OSError, http.client.HTTPException, ValueError) as e:   # OSError: URLError, timeouts, TLS, a cut
            raise ShopUnreadable(type(e).__name__) from None             # connection; HTTPException: a cut answer

    @staticmethod
    def _data(out, kind):
        data = out.get("data") if isinstance(out, dict) else None
        if not isinstance(data, kind):
            raise ShopUnreadable("the shop's answer is not records")
        return data

    def settings(self, url: str, key: str, prefix: str) -> list:
        """Every record of ``<prefix> Settings`` (none, until the shop has made one)."""
        return self._data(self._get(url, key, "/api/resource/" + urllib.parse.quote(f"{prefix} Settings"),
                                    {"fields": '["*"]', "limit_page_length": 0}), list)

    def groups(self, url: str, key: str, prefix: str) -> list:
        """Every item group, with its place in the tree and the app's two fields."""
        p = prefix.lower().replace(" ", "_")
        return self._data(self._get(url, key, "/api/resource/Item%20Group", {
            "fields": json.dumps(["name", "lft", "rgt", f"{p}_allowance", f"{p}_unit"]), "limit_page_length": 0}), list)

    @staticmethod
    def _asked(rows: list, field: str) -> list:
        """The rows, when each carries what was asked for: a shop whose request lost its body on the way answers the names of
        any records, never to be counted."""
        if not all(isinstance(r, dict) and field in r for r in rows):
            raise ShopUnreadable("the shop's answer is not what was asked for")
        return rows

    def items(self, url: str, key: str, prefix: str, codes: list) -> list:
        """The named items' stock unit and *Counts toward the allowance as*."""
        p = prefix.lower().replace(" ", "_")
        return self._asked(self._data(self._get(url, key, "/api/resource/Item", body={
            "fields": json.dumps(["name", "stock_uom", f"{p}_counts_as"]), "filters": json.dumps([["name", "in", codes]]),
            "limit_page_length": 0}), list), "stock_uom")

    def uoms(self, url: str, key: str, codes: list) -> list:
        """The named items' units, a row for each, and how many stock units one holds: those two columns by name, never an
        item's own record, which carries its cost, its suppliers and customers' own codes for it."""
        return self._asked(self._data(self._get(url, key, "/api/resource/Item", body={
            "fields": json.dumps(["name", "uoms.uom as unit", "uoms.conversion_factor as holds"]),
            "filters": json.dumps([["name", "in", codes]]), "limit_page_length": 0}), list), "holds")

    def earlier(self, url: str, key: str, attribute: str, like: str) -> list:
        """The lines of the submitted POS Invoices whose boarding pass is ``like`` this one, each with its document's head."""
        child = "POS Invoice Sale Attribute"
        rows = self._asked(self._data(self._get(url, key, "/api/resource/POS%20Invoice", body={
            "fields": json.dumps([*HEAD, *(f"items.{f} as line_{f}" for f in LINE)]), "limit_page_length": 0,
            "filters": json.dumps([[child, "sale_attribute", "=", attribute], [child, "attribute_value", "like", like],
                                   ["docstatus", "=", 1]])}), list), "line_name")
        return list({r["line_name"]: r for r in rows if r["line_name"]}.values())


    def open_orders(self, url: str, key: str, customer: str) -> list:
        """The names of the customer's orders that can still change: one of them is the order a change is about (a change
        keeps its order's customer, and an order always names one)."""
        rows = self._asked(self._data(self._get(url, key, "/api/resource/POS%20Invoice", body={
            "fields": '["name", "transaction_mode"]', "limit_page_length": 0, "filters": json.dumps([
                ["customer", "=", customer], ["transaction_mode", "=", "Order"], ["is_return", "=", 0], ["docstatus", "=", 1],
                ["status", "not in", ["Closed", "Cancelled"]]])}), list), "transaction_mode")
        return [r["name"] for r in rows]


def _num(v) -> float:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


class Service:
    def __init__(self, conf: dict, store=None, api=None, clock=time.monotonic, now=time.time):
        self.prefix = (conf.get("DFA_PREFIX") or "PP DFA").strip()
        self.field = self.prefix.lower().replace(" ", "_") + "_counts_as"
        self.app = oneshop.value(conf, oneshop.MANY)
        self.api, self.clock, self.now, self.kept, self.lock = api or ShopApi(), clock, now, {}, threading.Lock()
        if self.app:                                    # many shops: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one shop, from the settings
            one = oneshop.settings(conf, ["IVN_CHECK_SECRET", "IVN_SHOP_URL", "IVN_SHOP_KEY"])
            self.secret = one["IVN_CHECK_SECRET"]
            self.shop = {"url": one["IVN_SHOP_URL"].rstrip("/"), "key": one["IVN_SHOP_KEY"]}

    def caller(self, headers) -> tuple[str, list[str], dict | None]:
        """(the shop's name for the cache, the secrets this call may be signed with, the shop's address and key)."""
        if not self.app:
            return "-", [self.secret], self.shop
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{KEY}")]
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        shop = {"url": record["url"], "key": record["secrets"][users[0]]} if record and users else None
        return site or "", secrets, shop

    def shop_rules(self, name: str, shop: dict | None) -> tuple[list, dict]:
        """(the shop's settings records, its item groups), kept KEPT_TTL seconds for that shop and that key."""
        if not shop:
            raise KeyRefused("the shop has not handed over its integration user's key")
        now = self.clock()
        with self.lock:
            hit = self.kept.get(name)
        if hit and hit[1] == shop["key"] and now - hit[0] < KEPT_TTL:
            return hit[2]
        with ThreadPoolExecutor(max_workers=2) as pool:
            s = pool.submit(self.api.settings, shop["url"], shop["key"], self.prefix)
            g = pool.submit(self.api.groups, shop["url"], shop["key"], self.prefix)
            kept = (s.result(), dutyfree.groups_of(g.result(), self.prefix))
        with self.lock:
            self.kept[name] = (now, shop["key"], kept)
        return kept

    def amounts(self, shop: dict, ctx: dict, settings: dict, groups: dict, pass_text: str) -> tuple[list, set]:
        """(``(item_group, amount)`` rows for this sale's lines and what the passenger already bought, one list for each of
        ``dutyfree.counted``'s; the limited groups this sale's own lines fall under). Amounts are in each allowance's measure: stock units times *Counts toward*."""
        url, key = shop["url"], shop["key"]
        def limited(lines):
            return [x for x in lines if dutyfree.limited_groups(x["item_group"], groups)]
        mine, changes = limited(ctx["lines"]), ctx.get("changes_order") or ""
        touched = {g for x in mine if x["qty_milli"] > 0 for g in dutyfree.limited_groups(x["item_group"], groups)}
        if not touched:
            return [], touched
        swapped = limited((ctx.get("exchange_of") or {}).get("lines") or [])         # read with the rest; used once we know its sale
        codes = sorted({x["item_code"] for x in mine + swapped})
        with ThreadPoolExecutor(max_workers=8) as pool:
            items_f = pool.submit(self.api.items, url, key, self.prefix, codes)
            earlier_f = pool.submit(self.api.earlier, url, key, f"{self.prefix} {dutyfree.PASS}",
                                    dutyfree.same_passenger(pass_text)) if settings["earlier"] else None
            open_f = pool.submit(self.api.open_orders, url, key, str(ctx.get("customer") or "")) \
                if earlier_f and not changes and str(ctx.get("sale_ref") or "").startswith(dutyfree.CHANGE) else None
            items = {r.get("name"): r for r in items_f.result() if isinstance(r, dict)}
            if set(codes) - set(items):
                raise ShopUnreadable("an item on the sale could not be read")
            earlier = earlier_f.result() if earlier_f else []
            mine += limited(dutyfree.coming_back(ctx, earlier))
            bought = [[r for r in rows if dutyfree.limited_groups(r["line_item_group"], groups)]
                      for rows in dutyfree.counted(earlier, open_f.result() if open_f else None, changes)]
            more = sorted({r["line_item_code"] for rows in bought for r in rows} - set(items))
            other_units = sorted({x["item_code"] for x in mine if x["uom"] != items[x["item_code"]].get("stock_uom")})
            more_f = pool.submit(self.api.items, url, key, self.prefix, more) if more else None
            units_f = pool.submit(self.api.uoms, url, key, other_units) if other_units else None
            holds = {(r.get("name"), r.get("unit")): _num(r["holds"]) for r in units_f.result()} if units_f else {}
            if more_f:
                items.update({r.get("name"): r for r in more_f.result() if isinstance(r, dict)})

        def per_unit(code):
            return _num((items.get(code) or {}).get(self.field)) or 1.0       # blank or 0: each unit counts 1

        rows = []
        for x in mine:
            factor = 1.0
            if x["uom"] != items[x["item_code"]].get("stock_uom"):
                factor = holds.get((x["item_code"], x["uom"]), 0.0)
                if not factor:
                    raise ShopUnreadable("a line's unit is not one of its item's")
            rows.append((x["item_group"], x["qty_milli"] / 1000 * factor * per_unit(x["item_code"])))
        return [rows + [(r["line_item_group"], _num(r["line_stock_qty"]) * per_unit(r["line_item_code"])) for r in lines]
                for lines in bought], touched

    def judge(self, name: str, shop: dict | None, ctx: dict) -> dict:
        pass_text = dutyfree.pass_of(ctx, self.prefix)
        if not pass_text:
            return {"verdict": "refuse", "reason": dutyfree.NO_PASS}
        records, groups = self.shop_rules(name, shop)
        settings = dutyfree.settings_of(dutyfree.record_for(records, str(ctx.get("pos_profile") or "")))
        problem = dutyfree.pass_problem(pass_text, settings, dutyfree.today_at(settings["hours"], self.now()))
        if problem:
            return {"verdict": "refuse", "reason": problem}
        sums, touched = self.amounts(shop, ctx, settings, groups, pass_text)
        reason = next(filter(None, (dutyfree.over_allowance(rows, groups, touched) for rows in sums)), "")
        return {"verdict": "refuse", "reason": reason} if reason else {"verdict": "allow"}

    def readable(self, name: str, shop: dict | None):
        """Raises unless a sale could be judged: what ``judge`` reads, asked for no item and a pass nobody holds."""
        self.shop_rules(name, shop)
        self.api.items(shop["url"], shop["key"], self.prefix, [""])
        self.api.earlier(shop["url"], shop["key"], f"{self.prefix} {dutyfree.PASS}", "-")

    def answer(self, path: str, headers, raw: bytes) -> tuple[int, dict]:
        if path != ROUTE:
            return 404, {"error": "not found"}
        try:
            name, secrets, shop = self.caller(headers)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(dutyfree.verify(ts, sig, raw, s) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        test = testcall.is_test(headers)            # checked as a real call; no sale is judged, only whether one could be
        if not test:
            try:
                ctx = dutyfree.check_context(json.loads(raw))
            except ValueError as e:         # json's own errors are ValueErrors too
                return 400, {"error": str(e)}
            if not dutyfree.sells(ctx):
                return 200, {"verdict": "allow"}            # a refund: nothing leaves the shop, nothing to read
        try:
            if test:
                self.readable(name, shop)
                return testcall.answer(KEY)
            return 200, self.judge(name, shop, ctx)
        except KeyRefused:              # never a verdict: any answer but a 2xx is "down" to the shop, and its own setting decides
            print(json.dumps({"error": "not connected"}), file=sys.stderr, flush=True)
            return 403, {"error": NOT_CONNECTED}
        except (ShopUnreadable, ValueError) as e:       # the shop did not answer, or not with records: nothing was judged
            print(json.dumps({"error": type(e).__name__}), file=sys.stderr, flush=True)   # the class only: no shop data
            return 503, {"error": "the shop cannot be read"}

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
        """One call: (status, answer). The web server below and the function entry both call this."""
        if method == "GET":
            return (200, {"status": "ok"}) if path == "/health" else (404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return shops.handle(self.store, self.app, path, headers, raw)
        return self.answer(path, headers, raw)


def _log(log, rid: str, path: str, code: int, t0: float):
    """One line per call: never the body, the context, a secret or a signature."""
    log.write(json.dumps({"request": rid, "route": path[:40], "status": code, "ms": int((time.monotonic() - t0) * 1000)}) + "\n")
    log.flush()


def make_server(svc: Service, port: int, log=sys.stdout):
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

        def log_message(self, fmt, *args):     # the framework's own access line carries the path; keep it off
            pass

    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
    """The function's call: the answer, and one log line."""
    t0 = time.monotonic()
    code, out = svc.handle(method, path, headers, raw)
    _log(sys.stdout, (headers.get("X-iVendNext-Request-Id") or "-")[:40], path, code, t0)
    return code, out


# As a function on CitiXsys hosting (app.json "runs": "function"; guide chapter 1a): settings from the environment.
lambda_handler = function.entry(lambda: Service(dict(os.environ)), handle)


def env_file(path: str) -> dict:
    out = {}
    for line in open(path):
        if "=" in line and not line.startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            out[k] = v
    return out


def main():
    conf = dict(os.environ, **(env_file(sys.argv[1]) if len(sys.argv) > 1 else {}))
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_CHECK_SECRET", "IVN_SHOP_URL", "IVN_SHOP_KEY"))):
        raise SystemExit("set IVN_CHECK_SECRET, IVN_SHOP_URL and IVN_SHOP_KEY (one shop), "
                         "or IVN_LIBRARY_APP with a store (many shops): the app does not start without a way to check a call")
    srv = make_server(Service(conf), int(conf.get("PORT") or 8080))
    srv.daemon_threads = False                          # server_close() waits for the calls in hand

    def stop(*_):
        threading.Thread(target=srv.shutdown, daemon=True).start()
        limit = threading.Timer(STOP_S, os._exit, (0,))         # a caller that never finishes is not waited for past this
        limit.daemon = True
        limit.start()

    signal.signal(signal.SIGTERM, stop)     # a platform stops a container with SIGTERM: finish the call in hand, then exit 0
    print(json.dumps({"listening": srv.server_address[1]}), flush=True)
    srv.serve_forever()
    srv.server_close()


if __name__ == "__main__":
    main()
