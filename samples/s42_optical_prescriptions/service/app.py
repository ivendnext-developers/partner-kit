#!/usr/bin/env python3
"""S42 — *Glasses and lenses*: the service behind the shop's check before payment (standard library
only).

    POST /opt/check   the shop's signed check (``check/1``)   →  200 {"verdict": "allow" | "refuse", ...}
    GET  /health      200 {"status": "ok"}
    POST /ivendnext/connect · /ivendnext/disconnect   many shops: the app template's handshake (shops.py)

On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"; ``lambda_handler`` below): it only
answers presses.

The route is checked with the secret the install made for it, ``<app>:sub:check``. A sale that sells nothing (a refund) is
allowed at once, without reading the shop. Otherwise two steps at most, with the app's integration key:

1. side by side, what is not kept from the last minute (``KEPT_TTL``): the shop's settings (``<prefix> Settings``, the
   record ``Default``), its item groups (with their ``<prefix>_needs``) and the sold items (their name, their own mark and
   their template's, one read);
2. only when a sold line needs a prescription, the sale customer's prescriptions: their kind and *Valid until*, never a
   lens value, a note or a scan, and never kept.

The two steps share one time, ``BUDGET``, counted from the call's arrival: a read that is slow for a moment may use what the
others left, and past it the answer goes out at once. The service writes nothing to the shop.

When the shop cannot be read in that time, refuses the key, or has not handed over its integration user's key yet, the service
answers 503 and the till applies the subscription's down answer (``allow_and_flag`` in this manifest: the sale is paid,
and it is flagged on *Sales to review*).

ONE SHOP (env or an env file):
    IVN_CHECK_SECRET   the check's secret (handed back at install as pp_opt:sub:check)
    IVN_SHOP_URL       the shop's address, e.g. https://shop.example.com
    IVN_SHOP_KEY       the app's integration user's key, "<api key>:<api secret>"
MANY SHOPS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_opt), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
                       Each shop connects itself after its install and hands over the secret and its integration user's
                       key ("user:<email>": "<api key>:<api secret>"); every call names its shop (X-iVendNext-Site).
OPT_PREFIX (default PP OPT; IVENDNEXT OPT for the library's app) · PORT (default 8080)

    python3 service/app.py [service/.env.local]
"""

from __future__ import annotations

import copy
import http.client
import json
import os
import signal
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, TimeoutError as TooLate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import function  # noqa: E402
import optical  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

KEPT_TTL = 60
BUDGET = 3.0                         # seconds from the call's arrival to the answer, for every read together. The till waits
                                     # the manifest's 4 for the whole call: 1 is left for the way there and back and for a
                                     # function's cold start. Past it: the down answer
ITEMS_MAX = 20000                    # item marks kept per running copy; past it the copy forgets them all and reads again
ROUTES = {"/opt/check": "check"}
STOP_S = 8                           # at SIGTERM, how long a call in hand is waited for: the platform kills at about 10
TLS = ssl.create_default_context()   # one for every read: making it for each costs more than the read
TLS.set_alpn_protocols(["http/1.1"])


class ShopUnreadable(Exception):
    pass


class KeyRefused(ShopUnreadable):
    """The shop has handed over no key yet, or answered 401 or 403 to it: judged as the shop unreadable, but named apart:
    *Test connection* then says to press *Connect again*."""


class NoSuchItem(ShopUnreadable):
    """The shop answered, and does not show an item that is on the sale."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


class ShopApi:
    """The reads the service makes, with the shop's own key. Swapped for a stand-in in the tests."""

    def _get(self, url: str, key: str, path: str, query: dict | None = None, body: dict | None = None, missing=False):
        """``query`` goes in the address; ``body`` in the request's body, which the shop reads in its place: for a customer's
        name, and for a list of codes of any length (a shop refuses a request line over 4,094 bytes). There too ``fields`` and
        ``filters`` are JSON as text: a shop answers 500 to a list."""
        q = f"?{urllib.parse.urlencode(query)}" if query else ""
        req = urllib.request.Request(f"{url.rstrip('/')}{path}{q}", method="GET", data=json.dumps(body).encode() if body else None,
                                     headers={"Authorization": f"token {key}", "Accept": "application/json",
                                              **({"Content-Type": "application/json"} if body else {})})
        opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=TLS))
        try:
            with opener.open(req, timeout=BUDGET) as r:      # one wait on the connection; the caller holds the whole time
                return json.loads(r.read() or b"{}") or {}
        except urllib.error.HTTPError as e:
            e.close()
            if missing and e.code == 404:
                return None
            raise (KeyRefused if e.code in (401, 403) else ShopUnreadable)(f"the shop answered {e.code}") from None
        except (OSError, http.client.HTTPException, ValueError) as e:   # OSError: URLError, timeouts, TLS, a cut
            raise ShopUnreadable(type(e).__name__) from None             # connection; HTTPException: a cut answer

    @staticmethod
    def _data(out, kind):
        data = out.get("data") if isinstance(out, dict) else None
        if not isinstance(data, kind):
            raise ShopUnreadable("the shop's answer is not records")
        return data

    def settings(self, url: str, key: str, prefix: str):
        """The record ``Default`` of ``<prefix> Settings``, or ``None`` when the shop has not made it."""
        out = self._get(url, key, "/api/resource/" + urllib.parse.quote(f"{prefix} Settings") + "/Default", missing=True)
        return None if out is None else self._data(out, dict)

    def groups(self, url: str, key: str, prefix: str) -> list:
        """Every item group, with its place in the tree and the app's mark."""
        return self._data(self._get(url, key, "/api/resource/Item%20Group", {
            "fields": json.dumps(["name", "lft", "rgt", optical.field_of(prefix)]), "limit_page_length": 0}), list)

    def items(self, url: str, key: str, prefix: str, codes: list) -> list:
        """The named items: their name, their own mark, and the mark of the template a variant is made from. A shop whose
        request lost its body on the way answers any items' codes alone: ``optical.items_of`` refuses them."""
        field = optical.field_of(prefix)
        return self._data(self._get(url, key, "/api/resource/Item", body={
            "fields": json.dumps(["name", "item_name", field, f"variant_of.{field} as {optical.TEMPLATE}"]),
            "filters": json.dumps([["name", "in", codes]]), "limit_page_length": 0}), list)

    def prescriptions(self, url: str, key: str, prefix: str, customer: str) -> list:
        """The customer's prescriptions: their kind and *Valid until* only (``optical.prescriptions_of`` refuses rows
        without both, a lost body's among them)."""
        return self._data(self._get(url, key, "/api/resource/" + urllib.parse.quote(f"{prefix} Prescription"), body={
            "fields": json.dumps(["kind", "valid_until"]), "filters": json.dumps([["customer", "=", customer]]),
            "limit_page_length": 0}), list)


class Service:
    def __init__(self, conf: dict, store=None, api=None, clock=time.monotonic, now=time.time):
        self.prefix = (conf.get("OPT_PREFIX") or "PP OPT").strip()
        self.app = oneshop.value(conf, oneshop.MANY)
        self.api, self.clock, self.now, self.lock = api or ShopApi(), clock, now, threading.Lock()
        self.kept, self.item_marks = {}, {}
        if self.app:                                    # many shops: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one shop, from the settings
            one = oneshop.settings(conf, ["IVN_CHECK_SECRET", "IVN_SHOP_URL", "IVN_SHOP_KEY"])
            self.secret = one["IVN_CHECK_SECRET"]
            self.shop = {"url": one["IVN_SHOP_URL"].rstrip("/"), "key": one["IVN_SHOP_KEY"]}

    def caller(self, route_key: str, headers) -> tuple[str, list[str], dict | None]:
        """(the shop's name for the caches, the secrets this route's call may be signed with, the shop's address and key)."""
        if not self.app:
            return "-", [self.secret], self.shop
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{route_key}")]
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        shop = {"url": record["url"], "key": record["secrets"][users[0]]} if record and users else None
        return site or "", secrets, shop

    @staticmethod
    def side_by_side(until: float, reads: dict) -> dict:
        """Every read's answer, all started at once, or ``ShopUnreadable`` as soon as ``until`` has passed: a read still
        waiting then is left behind (it ends once the shop has been silent for ``BUDGET``) and never holds the answer back."""
        if not reads:
            return {}
        pool = ThreadPoolExecutor(max_workers=len(reads))
        try:
            jobs = {k: pool.submit(*call) for k, call in reads.items()}
            return {k: job.result(max(0.0, until - time.monotonic())) for k, job in jobs.items()}
        except TooLate:
            raise ShopUnreadable("the shop did not answer in time") from None
        finally:
            pool.shutdown(wait=False)

    def marks(self, name: str, shop: dict | None, codes: list, until: float) -> tuple[dict, dict, dict]:
        """(the shop's settings, its item groups, the named items' marks and names), each kept KEPT_TTL seconds for that shop
        and that key, and read in one step."""
        if not shop:
            raise KeyRefused("the shop has not handed over its integration user's key")
        url, key, now = shop["url"], shop["key"], self.clock()
        mine = (name, key)                              # an item's mark is kept for this shop and this key only
        with self.lock:
            hit = self.kept.get(name)
            items = {c: v[1] for c in codes if (v := self.item_marks.get((*mine, c))) and now - v[0] < KEPT_TTL}
        missing, reads = sorted(set(codes) - set(items)), {}
        if not (hit and hit[1] == key and now - hit[0] < KEPT_TTL):
            hit, reads = None, {"settings": (self.api.settings, url, key, self.prefix), "groups": (self.api.groups, url, key, self.prefix)}
        if missing:
            reads["items"] = (self.api.items, url, key, self.prefix, missing)
        got = self.side_by_side(until, reads)
        if not hit:
            hit = (now, key, (optical.settings_of(got["settings"]), optical.groups_of(got["groups"], self.prefix)))
            with self.lock:
                self.kept[name] = hit
        if missing:
            read = optical.items_of(got["items"], self.prefix)
            if set(missing) - set(read):
                raise NoSuchItem("an item could not be read")
            with self.lock:
                if len(self.item_marks) >= ITEMS_MAX:
                    self.item_marks.clear()
                self.item_marks.update({(*mine, c): (now, read[c]) for c in missing})
            items.update(read)
        return hit[2][0], hit[2][1], items

    def check(self, name: str, shop: dict | None, ctx: dict, until: float) -> dict:
        if not optical.sells(ctx):
            return {"verdict": "allow"}                 # a refund: nothing leaves the shop, nothing to read
        settings, groups, items = self.marks(name, shop, sorted({x["item_code"] for x in ctx["lines"]}), until)
        needs = [optical.need_of(x["item_code"], x["item_group"], items, groups) if x["qty_milli"] > 0 else ""
                 for x in ctx["lines"]]
        if not any(needs):
            return {"verdict": "allow"}                 # nothing on the sale needs a prescription: none is read
        got = self.side_by_side(until, {"rx": (self.api.prescriptions, shop["url"], shop["key"], self.prefix, ctx["customer"])})
        return optical.on_check(ctx, needs, optical.prescriptions_of(got["rx"]), optical.today_at(settings["hours"], self.now()),
                                lambda code: items[code][1])

    def readable(self, name: str, shop: dict | None, until: float):
        """Raises unless a sale could be judged now: its own reads, of an item and a customer that nobody has, with nothing kept from
        the last minute."""
        now = copy.copy(self)
        now.kept, now.item_marks = {}, {}
        try:
            now.marks(name, shop, ["-"], until)
        except NoSuchItem:
            pass
        self.side_by_side(until, {"rx": (self.api.prescriptions, shop["url"], shop["key"], self.prefix, "-")})

    def answer(self, path: str, headers, raw: bytes) -> tuple[int, dict]:
        if path not in ROUTES:
            return 404, {"error": "not found"}
        until = time.monotonic() + BUDGET
        try:
            name, secrets, shop = self.caller(ROUTES[path], headers)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(optical.verify(ts, sig, raw, s) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; no call is judged, only whether one could be
            return testcall.answer(ROUTES[path], lambda: self.readable(name, shop, until), KeyRefused)
        try:
            ctx = optical.check_context(json.loads(raw))
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        try:
            return 200, self.check(name, shop, ctx, until)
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

        def log_message(self, fmt, *args):     # the server's own access line carries the path; keep it off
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
    srv.daemon_threads = False                  # server_close() waits for the calls in hand

    def stop(*_):
        threading.Thread(target=srv.shutdown, daemon=True).start()
        limit = threading.Timer(STOP_S, os._exit, (0,))         # a caller that never finishes is not waited for past this
        limit.daemon = True
        limit.start()

    # A platform stops a container with SIGTERM: finish the call in hand, then exit 0 (the app template's main()).
    signal.signal(signal.SIGTERM, stop)
    print(json.dumps({"listening": srv.server_address[1]}), flush=True)
    srv.serve_forever()
    srv.server_close()


if __name__ == "__main__":
    main()
