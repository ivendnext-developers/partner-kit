#!/usr/bin/env python3
"""S24 — *Price-checker kiosk*: the service that serves the kiosk's page and answers each scan (standard library only).

    GET  /                    the kiosk's page (its address carries #shop=<the shop's site>&kiosk=<code>)
    GET  /kiosk.js · /kiosk.css
    POST /prc/price           {"shop", "kiosk", "scan", "date"}  →  200 {"status": "found", "item", "price", ...}
                                                                   or {"status": "not_found" | "no_price" | ...}
    GET  /health              200 {"status": "ok"}
    POST /ivendnext/connect · /ivendnext/disconnect   many shops: the app template's handshake (shops.py)

A kiosk is a browser on a tablet: it holds no secret and signs nothing. Its call names its shop and its kiosk; the service
answers only for a shop that connected (or the one shop it is set up for) and a Kiosk record of that code which the shop
has switched on, read with the app's own integration key and kept one minute (``KIOSK_TTL``). Then it asks the shop:
its price check (``ivendnext_mpos.api.v1.price_check``: the barcode lookup, a price-and-weight label decoded as the till
reads it from POS build 2.1.0.698, then the line pricer for one unit, and from release 27.1.0 the words of the offer on
the item), whitelisted and read-only as called here (never a ``rate``).
The service writes nothing to the shop and keeps nothing but the Kiosk records it read.

ONE SHOP (env or an env file):
    IVN_SHOP_URL       the shop's address, e.g. https://shop.example.com
    IVN_SHOP_KEY       the app's integration user's key, "<api key>:<api secret>"
MANY SHOPS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_prc), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
                       Each shop connects itself after its install and hands over the key of the app's own user
                       ("user:<email>": "<api key>:<api secret>"); a kiosk's call names its shop in its body.
PRC_PREFIX (default PP PRC; IVENDNEXT PRC for the library's app) · PORT (default 8080)

    python3 service/app.py [service/.env.local]
On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"; ``lambda_handler`` below).
"""

from __future__ import annotations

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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import function  # noqa: E402
import price  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402

KIOSK_TTL, READ_TIMEOUT = 60, 3.0
PRICE_CHECK = "/api/method/ivendnext_mpos.api.v1.price_check"
STATIC = {"/": ("kiosk.html", "text/html; charset=utf-8"), "/kiosk.js": ("kiosk.js", "text/javascript; charset=utf-8"),
          "/kiosk.css": ("kiosk.css", "text/css; charset=utf-8")}


def _bare(named):
    """The site's name as the kiosk's address gives it, also when copied from a browser (https://…/…?…#…): the shop is
    still found by that name only, and called back at the address it connected with."""
    if not isinstance(named, str):
        return named
    s = named.strip()
    for scheme in ("https://", "http://"):
        if s.lower().startswith(scheme):
            s = s[len(scheme):]
    for mark in "/?#":
        s = s.split(mark, 1)[0]
    return s


class ShopUnreadable(Exception):
    """The shop gave no usable answer: not reached, too slow, an answer cut short, or its own fault (a 5xx)."""


class ShopRefused(Exception):
    """The shop answered, and refused the app: its key changed or the app and its user gone (401), its rights (403), its
    record type not there (404). Someone at the store puts it right; the service is not down."""


REFUSED = (401, 403, 404)
_SAID = threading.local()       # the shop's own status code on this call, for the log line


class NotPriced(Exception):
    """The shop refused to price the item (disabled, past its end of life, a template): its 4xx answer."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


def _call(url: str, key: str, path: str, body: dict | None = None, timeout: float = READ_TIMEOUT) -> dict:
    """One call to the shop with the app's key: GET (no body) or POST JSON. Its JSON, or HTTPError / ShopUnreadable."""
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": f"token {key}", "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url.rstrip("/") + path, data=data, headers=headers)
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}") or {}
    except urllib.error.HTTPError:
        raise
    except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError, http.client.HTTPException) as e:
        raise ShopUnreadable(type(e).__name__) from None


def _refusal(code: int) -> Exception:
    """What the shop's error answer means for the kiosk, its status code kept for the log line."""
    _SAID.code = code
    return (ShopRefused if code in REFUSED else ShopUnreadable)(f"the shop answered {code}")


class ShopApi:
    """The three reads the service makes, each with the app's key. Swapped for a stand-in in the tests."""

    def kiosk(self, url: str, key: str, prefix: str, code: str) -> dict | None:
        """The Kiosk record; None when the shop says that record does not exist. Any other 404 (no such record type: the app
        is not on that site, or a wrong prefix) is the shop refusing the app, never "no kiosk"."""
        path = "/api/resource/" + urllib.parse.quote(f"{prefix} Kiosk") + "/" + code
        try:
            return _call(url, key, path).get("data") or None
        except urllib.error.HTTPError as e:
            try:
                body = e.read() or b""
            except (OSError, http.client.HTTPException):        # an error answer cut short: its code still says what it is
                body = b""
            e.close()
            if e.code == 404 and code.encode() in body:     # the code alone: the shop says the record type's plain name, in its own language
                return None
            raise _refusal(e.code) from None

    def check(self, url: str, key: str, text: str, args: dict) -> dict:
        """The shop's price check, one call: ``{"scan": …, "price": …, "offer": …}``. ``args`` carry no item (the scan
        supplies it) and never a rate. ``{}`` when nothing matches. ``with_offer`` asks for the offer's words: a shop on an
        earlier release drops it, and one that may not say leaves ``offer`` out."""
        if "rate" in args:      # an explicit refusal, not an assert (python -O drops asserts)
            raise ValueError("never send a rate: the shop's pricer may then write a price row")
        try:
            return _call(url, key, PRICE_CHECK, {"search_value": text, "args": args, "with_offer": 1}).get("message") or {}
        except urllib.error.HTTPError as e:
            e.close()
            if e.code == 417:       # the pricer refused the item the shop found (disabled, past its end of life, a template)
                raise NotPriced(str(e.code)) from None
            raise _refusal(e.code) from None


class Service:
    def __init__(self, conf: dict, store=None, api=None, clock=time.monotonic, today=None):
        self.prefix = (conf.get("PRC_PREFIX") or "PP PRC").strip()
        self.app = oneshop.value(conf, oneshop.MANY)
        self.api, self.clock = api or ShopApi(), clock
        self.today = today or (lambda: datetime.datetime.now(datetime.timezone.utc).date())
        self.cache, self.lock = {}, threading.Lock()
        if self.app:                                    # many shops: each connects itself
            self.store = store or shops.open_store(conf)
            self.one = None
        else:                                           # one shop, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY"])
            self.one = {"url": one["IVN_SHOP_URL"].rstrip("/"), "key": one["IVN_SHOP_KEY"]}

    def shop(self, named) -> tuple[str, dict | None]:
        """(the shop's name for the cache, its address and the app's key there): None for a shop that did not connect,
        or one that has not handed over its integration user's key yet."""
        if self.one:
            return "-", self.one
        site = shops.site_of(_bare(named))
        record = self.store.get(site) if site else None
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return site or "", ({"url": record["url"], "key": record["secrets"][users[0]]} if record and users else None)

    def kiosk(self, name: str, shop: dict, code: str) -> dict | None:
        """The shop's Kiosk record, as the pricer needs it, kept KIOSK_TTL seconds (so switching it off stops it within a
        minute). None: no such kiosk, or switched off."""
        now = self.clock()
        with self.lock:
            hit = self.cache.get((name, code))
        if hit and now - hit[0] < KIOSK_TTL:
            return hit[1]
        record = self.api.kiosk(shop["url"], shop["key"], self.prefix, code)
        if record is None:
            return None
        k = price.kiosk_of(record)
        with self.lock:
            self.cache[(name, code)] = (now, k)
        return k

    def price(self, raw: bytes) -> tuple[int, dict]:
        try:
            body = json.loads(raw)
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return 400, price.refusal("bad_request")
        code, text = price.kiosk_code(body.get("kiosk")), price.scan_text(body.get("scan"))
        if not code:
            return 403, price.refusal("not_set_up")
        if not text:
            return 400, price.refusal("bad_request")
        try:
            name, shop = self.shop(body.get("shop"))
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was read
            return 503, price.refusal("unavailable")
        if not shop:                    # the same words for a shop the app does not know: nothing to learn here
            return 403, price.refusal("not_set_up")
        try:
            kiosk = self.kiosk(name, shop, code)
            if not kiosk:
                return 403, price.refusal("not_set_up")
            base = price.pricer_args(kiosk, {"item_code": ""}, price.kiosk_date(body.get("date"), self.today()))
            del base["item_code"]
            both = self.api.check(shop["url"], shop["key"], text, base)
            hit = both.get("scan") if isinstance(both, dict) else None
            if not isinstance(hit, dict) or not isinstance(hit.get("item_code"), str) or not hit["item_code"] \
                    or not isinstance(both.get("price"), dict):
                return 200, price.refusal("not_found")
            answer, offer = price.answer_of(both["price"], kiosk), price.offer_of(both)
        except NotPriced:
            return 200, price.refusal("not_on_sale")
        except ShopRefused:             # the store's to put right, never told as the service being down
            return 403, price.refusal("refused")
        except ShopUnreadable:
            return 503, price.refusal("unavailable")
        if offer and answer["status"] == "found":
            answer["offer"] = offer
        if answer.get("image"):
            answer["image"] = shop["url"] + answer["image"]
        return 200, answer

    def csp(self) -> str:
        imgs = "https:" + (f" {self.one['url']}" if self.one and self.one["url"].startswith("http://") else "")
        return ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                f"img-src {imgs}; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        """Every call: (status, body, headers). The web server and the function entry both use it."""
        path = path.split("?", 1)[0]
        if method == "GET" and path == "/health":
            return _json(200, {"status": "ok"})
        if method == "GET" and path in STATIC:
            fname, ctype = STATIC[path]
            with open(os.path.join(HERE, fname), "rb") as f:
                data = f.read()
            return 200, data, {"Content-Type": ctype, "Content-Security-Policy": self.csp(),
                               "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
                               "Cache-Control": "no-cache"}
        if method != "POST":
            return _json(404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw or b""))
        if path == "/prc/price":
            return _json(*self.price(raw or b""))
        return _json(404, {"error": "not found"})


def _json(code: int, body: dict) -> tuple[int, bytes, dict]:
    return code, json.dumps(body).encode(), {"Content-Type": "application/json", "Cache-Control": "no-store",
                                             "X-Content-Type-Options": "nosniff"}


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
    """One call, and one log line (the route, the status, the time and, when a shop's error answer stopped the price check,
    ``site``: the shop's own status code; never the body, the scan, a code or a key)."""
    t0, _SAID.code = time.monotonic(), None
    code, body, hdrs = svc.handle(method, path, headers, raw)
    line = {"route": path.split("?", 1)[0][:20], "status": code, "ms": int((time.monotonic() - t0) * 1000)}
    print(json.dumps(dict(line, site=_SAID.code) if _SAID.code else line), flush=True)
    return code, body, hdrs


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _answer(self, method: str):
            raw = None
            if method == "POST":
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n)
            self._send(*handle(svc, method, self.path, self.headers, raw))

        def _send(self, code: int, body: bytes, hdrs: dict):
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

        def log_message(self, fmt, *args):     # the framework's own access line carries the path; keep it off
            pass

    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


_KEPT: dict = {}   # the function's settings, opened on the first call of each copy and kept while it lives


def lambda_handler(event, context=None):
    """As a function on CitiXsys hosting (app.json "runs": "function"; guide chapter 1a). The template's ``function``
    reads the load balancer's call; the answer carries its own content type, because this app also serves a page."""
    if "svc" not in _KEPT:
        _KEPT["svc"] = Service(dict(os.environ))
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
    conf = dict(os.environ, **(env_file(sys.argv[1]) if len(sys.argv) > 1 else {}))
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY"))):
        raise SystemExit("set IVN_SHOP_URL and IVN_SHOP_KEY (one shop), or IVN_LIBRARY_APP with a store (many shops)")
    srv = make_server(Service(conf), int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1]}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
