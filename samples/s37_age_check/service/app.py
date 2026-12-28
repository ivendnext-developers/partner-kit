#!/usr/bin/env python3
"""S37 — *Age-restricted sales*: the service behind the shop's capture on scan and its check before payment
(standard library only).

    POST /age/scan    the shop's signed scan (``capture/1``)   →  200 {"verdict": "notice", "message": …, "sale_attributes": […]}
                      or {"verdict": "allow"} (no age, or this sale already asked about at that age or above)
    POST /age/check   the shop's signed check (``check/1``)    →  200 {"verdict": "allow" | "refuse", ...}
    GET  /health      200 {"status": "ok"}
    POST /ivendnext/connect · /ivendnext/disconnect   many shops: the app template's handshake (shops.py)

On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"; ``lambda_handler`` below): it only
answers presses.

Each route is checked with ITS OWN secret, the one the install made for that service: ``<app>:sub:scan`` for the scan,
``<app>:sub:check`` for the check. A sale that sells nothing (a refund) is allowed at once, without reading the shop.
Otherwise the shop's settings (``<prefix> Settings``, the record ``Default``) and its item groups (with their
``<prefix>_min_age``) are read with the app's integration key and kept one minute (``KEPT_TTL``), and the items' own ages,
with their templates' (a variant does not inherit a field its template gained later), for the codes not already kept (kept
one minute). Every read of a call runs side by side, and the call has one deadline (``ANSWER_S``), set by how long the till
waits: a slow site is waited for, and the till is never left without an answer. Since 0.3 the settings carry the *Selling hours*
table, and the store's time zone (Warehouse ``custom_mpos_time_zone``) is read beside them and kept one minute: a store
that has no zone counts on the settings' hours from UTC; where a store's clock cannot be read, a sale of an item with selling
hours is not judged. The service writes nothing to the shop.

When the shop cannot be read the service answers 503; when it has handed over no key of its integration user yet, refuses the key, or has taken a right away from the app's role, 403.
Either way nothing was judged and the till applies each subscription's down answer (``allow_and_flag`` in this manifest: the item goes on,
or the sale is paid, and it is flagged on *Sales to review*).

ONE SHOP (env or an env file):
    IVN_SCAN_SECRET    the scan's secret (handed back at install as pp_age:sub:scan)
    IVN_CHECK_SECRET   the check's secret (pp_age:sub:check)
    IVN_SHOP_URL       the shop's address, e.g. https://shop.example.com
    IVN_SHOP_KEY       the app's integration user's key, "<api key>:<api secret>"
MANY SHOPS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_age), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
                       Each shop connects itself after its install and hands over the two secrets and its integration
                       user's key ("user:<email>": "<api key>:<api secret>"); every call names its shop (X-iVendNext-Site).
AGE_PREFIX (default PP AGE; IVENDNEXT AGE for the library's app) · PORT (default 8080)

    python3 service/app.py [service/.env.local]
"""

from __future__ import annotations

import copy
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
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as TooLate      # its own class before Python 3.11
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import agecheck  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

KEPT_TTL = 60
ANSWER_S = {"scan": 2.2, "check": 3.2}   # how long a call may read the site: the till waits 3 s at the scan and 4 s at Checkout
                                         # (timeout_seconds in manifest.json); the 0.8 s left is for the call to reach a
                                         # function that is just starting, and for its answer, in the US and Europe; from
                                         # further away such a call may end after the till's wait. Slower: the down answer
CODES_BYTES = 2500                       # item codes in one read, as they travel: a site refuses a request line over 4,094 bytes
STOP_S = 8                               # at SIGTERM, how long a call in hand is waited for: the platform kills at about 10
ITEMS_MAX = 20000                    # item ages kept per running copy; past it the copy forgets them all and reads again
#        route        (secret key, read the context)
ROUTES = {"/age/scan": ("scan", agecheck.scan_context),
          "/age/check": ("check", agecheck.check_context)}


class ShopUnreadable(Exception):
    pass


class KeyRefused(ShopUnreadable):
    """The shop has handed over no key yet, answered 401 or 403 to it, or shows the app's user an item or a group without
    its age (the app's role has lost *Read* on it): nothing was judged, so the call answers 403, and *Test connection* says so."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


class ShopApi:
    """The reads the service makes, with the shop's own key. Swapped for a stand-in in the tests."""

    def _get(self, url: str, key: str, path: str, query: dict | None = None, missing=False):
        q = f"?{urllib.parse.urlencode(query)}" if query else ""
        req = urllib.request.Request(f"{url.rstrip('/')}{path}{q}",
                                     headers={"Authorization": f"token {key}", "Accept": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=max(ANSWER_S.values())) as r:
                return json.loads(r.read() or b"{}") or {}
        except urllib.error.HTTPError as e:
            e.close()
            if missing and e.code == 404:
                return None
            raise (KeyRefused if e.code in (401, 403) else ShopUnreadable)(f"the shop answered {e.code}") from None
        except (OSError, http.client.HTTPException, ValueError) as e:   # OSError: URLError, timeouts, TLS, a cut
            raise ShopUnreadable(f"{type(e).__name__}: {e}"[:200]) from None             # connection; HTTPException: a cut answer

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

    @staticmethod
    def _asked(rows: list, field: str) -> list:
        """The rows, when each carries the field that was asked for. A site lets every app list its items and item groups: with
        *Read* taken away there is no error, the rows come back without most fields, this one among them, and an age that is
        set would read as none."""
        if not all(isinstance(r, dict) and field in r for r in rows):
            raise KeyRefused(f"the shop shows no {field}: the app's role may not read Item or Item Group")
        return rows

    def store_zone(self, url: str, key: str, store: str) -> str:
        """The store's time zone (the till's, on the Warehouse), or ``""``: none set, or no such store (404). A store the app's
        role may not read (403) has a clock nobody knows: it is unread, never *none set*."""
        out = self._get(url, key, "/api/resource/Warehouse/" + urllib.parse.quote(store, safe=""), missing=True)
        zone = (out.get("data") or {}).get("custom_mpos_time_zone") if isinstance(out, dict) else None
        return zone.strip() if isinstance(zone, str) else ""

    def groups(self, url: str, key: str, prefix: str) -> list:
        """Every item group, with its place in the tree and the app's age."""
        p = prefix.lower().replace(" ", "_")
        return self._asked(self._data(self._get(url, key, "/api/resource/Item%20Group", {
            "fields": json.dumps(["name", "lft", "rgt", f"{p}_min_age"]), "limit_page_length": 0}), list), f"{p}_min_age")

    def items(self, url: str, key: str, prefix: str, codes: list) -> list:
        """The named items' own ages, and for a variant its template's (one read: the site follows ``variant_of``)."""
        p = prefix.lower().replace(" ", "_")
        return self._asked(self._data(self._get(url, key, "/api/resource/Item", {
            "fields": json.dumps(["name", f"{p}_min_age", f"variant_of.{p}_min_age as template_age"]),
            "filters": json.dumps([["name", "in", codes]]), "limit_page_length": 0}), list), f"{p}_min_age")

    def any_item(self, url: str, key: str, prefix: str) -> None:
        """For the test call: raises unless an item, any one, comes back with its age."""
        field = f"{prefix.lower().replace(' ', '_')}_min_age"
        self._asked(self._data(self._get(url, key, "/api/resource/Item", {"fields": json.dumps(["name", field]), "limit_page_length": 1}), list), field)

    def any_store(self, url: str, key: str) -> None:
        """For the test call: raises unless the app may read stores."""
        self._get(url, key, "/api/resource/Warehouse", {"filters": '[["name", "=", "-"]]', "limit_page_length": 1})


def in_reads(codes: list) -> list:
    """The item codes in lists that each fit one read's address (``CODES_BYTES``)."""
    out, size = [[]], 0
    for c in codes:
        n = len(urllib.parse.quote_plus(json.dumps(c) + ", "))
        if out[-1] and size + n > CODES_BYTES:
            out.append([])
            size = 0
        out[-1].append(c)
        size += n
    return out


class Service:
    def __init__(self, conf: dict, store=None, api=None, clock=time.monotonic, now=time.time):
        self.prefix = (conf.get("AGE_PREFIX") or "PP AGE").strip()
        self.app = oneshop.value(conf, oneshop.MANY)
        self.api, self.clock, self.now, self.lock = api or ShopApi(), clock, now, threading.Lock()
        self.kept, self.item_ages, self.zones, self.asked = {}, {}, {}, agecheck.Asked(clock)
        if self.app:                                    # many shops: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one shop, from the settings
            one = oneshop.settings(conf, ["IVN_SCAN_SECRET", "IVN_CHECK_SECRET", "IVN_SHOP_URL", "IVN_SHOP_KEY"])
            self.secrets = {"scan": one["IVN_SCAN_SECRET"], "check": one["IVN_CHECK_SECRET"]}
            self.shop = {"url": one["IVN_SHOP_URL"].rstrip("/"), "key": one["IVN_SHOP_KEY"]}

    def caller(self, route_key: str, headers) -> tuple[str, list[str], dict | None]:
        """(the shop's name for the caches, the secrets this route's call may be signed with, the shop's address and key)."""
        if not self.app:
            return "-", [self.secrets[route_key]], self.shop
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{route_key}")]
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        shop = {"url": record["url"], "key": record["secrets"][users[0]]} if record and users else None
        return site or "", secrets, shop

    def ages(self, name: str, shop: dict | None, codes: list, store: str, until: float,
             dated: bool) -> tuple[dict, dict, dict, str | None]:
        """(the shop's settings, its item groups, the named items' ages, the store's time zone), each kept KEPT_TTL seconds
        for that shop and that key. What is not kept is read side by side, and nothing is waited for past ``until``. The time
        zone is waited for only where it counts: when the answer shows a date (``dated``), or the shop has selling hours;
        it is ``None`` when it could not be read and none was read before (``""``: the store has none)."""
        if not shop:
            raise KeyRefused("the shop has not handed over its integration user's key")
        url, key, now = shop["url"], shop["key"], self.clock()
        mine = (name, key)                              # what is kept is for this shop and this key only
        with self.lock:
            hit, zone = self.kept.get(mine), self.zones.get((*mine, store))
            items = {c: v[1] for c in codes if (v := self.item_ages.get((*mine, c))) and now - v[0] < KEPT_TTL}
        missing = sorted(set(codes) - set(items))
        pool = ThreadPoolExecutor(max_workers=8)
        try:
            fresh = hit and now - hit[0] < KEPT_TTL
            s, g = (None, None) if fresh else (pool.submit(self.api.settings, url, key, self.prefix),
                                               pool.submit(self.api.groups, url, key, self.prefix))
            timed = dated or not fresh or hit[1][0]["selling"]
            z = pool.submit(self.api.store_zone, url, key, store) if store and timed and not (zone and now - zone[0] < KEPT_TTL) else None
            reads = [pool.submit(self.api.items, url, key, self.prefix, some) for some in in_reads(missing)] if missing else []
            if not fresh:
                hit = (now, (agecheck.settings_of(self.result(s, until)), agecheck.groups_of(self.result(g, until), self.prefix)))
                with self.lock:
                    self.kept[mine] = hit
            if missing:
                read = agecheck.items_of([row for r in reads for row in self.result(r, until)], self.prefix)
                if set(missing) - set(read):
                    raise ShopUnreadable("an item could not be read")
                with self.lock:
                    if len(self.item_ages) >= ITEMS_MAX:
                        self.item_ages.clear()
                    self.item_ages.update({(*mine, c): (now, read[c]) for c in missing})
                items.update(read)
            if z and (dated or hit[1][0]["selling"]):
                try:
                    zone = (now, self.result(z, until))
                    with self.lock:
                        if len(self.zones) >= ITEMS_MAX:
                            self.zones.clear()
                        self.zones[(*mine, store)] = zone
                except ShopUnreadable:                  # never kept, and read again next call; the last zone read stands
                    pass
        finally:
            pool.shutdown(wait=False, cancel_futures=True)      # a read still out is not waited for
        return *hit[1], items, zone[1] if zone else None if z else ""

    def result(self, read, until: float):
        """A read's answer, waited for until the call's deadline and no longer."""
        try:
            return read.result(timeout=max(0, until - self.clock()))
        except TooLate:
            raise ShopUnreadable("the shop took too long") from None

    def scan(self, name: str, shop: dict | None, ctx: dict, until: float) -> dict:
        line, ref, store = ctx["line"], ctx.get("sale_ref") or "", ctx.get("store") or ""
        settings, groups, items, zone = self.ages(name, shop, [line["item_code"]], store, until, dated=True)
        local = agecheck.local_now(settings, zone or "", self.now())
        # a clock that could not be read judges no hours: the age is asked, and Checkout holds the hours
        shut = agecheck.closed(line.get("item_group") or "", groups, settings, store, local) if zone is not None else None
        if shut:
            return agecheck.on_scan_closed(*shut)       # outside its selling hours: no ID makes it sellable now
        age = agecheck.age_of(line["item_code"], line.get("item_group") or "", items, groups)
        if not age or self.asked.covered(name, ref, age):
            return {"verdict": "allow"}
        self.asked.remember(name, ref, age)
        return agecheck.on_scan(ctx, age, settings, local.date(), self.prefix)

    def check(self, name: str, shop: dict | None, ctx: dict, until: float) -> dict:
        if not agecheck.sells(ctx):
            return {"verdict": "allow"}                 # a refund: nothing leaves the shop, nothing to read
        store = ctx.get("store") or ""
        settings, groups, items, zone = self.ages(name, shop, sorted({x["item_code"] for x in ctx["lines"]}), store, until,
                                                  dated=False)
        if settings["selling"] and zone is not None:
            local = agecheck.local_now(settings, zone, self.now())
            shut = agecheck.on_check_closed(ctx, [agecheck.closed(x["item_group"], groups, settings, store, local)
                                                  for x in ctx["lines"]])
            if shut:
                return shut                             # the hours first: no ID makes the line sellable now
        ages = [agecheck.age_of(x["item_code"], x["item_group"], items, groups) for x in ctx["lines"]]
        said = agecheck.on_check(ctx, ages, agecheck.checked_age(ctx, self.prefix), agecheck.checked_as_read(ctx, self.prefix))
        if zone is None and said["verdict"] == "allow" and any(
                x["qty_milli"] > 0 and agecheck.hours_groups(x["item_group"], groups, settings["selling"]) for x in ctx["lines"]):
            raise ShopUnreadable("the store's time zone could not be read")     # its hours were not judged: flagged, never a plain allow
        return said

    def readable(self, name: str, shop: dict | None, until: float):
        """Raises unless a call could be judged now: the settings and the item groups, with nothing kept from the last minute, any
        one item with its age, and the stores, where *Selling hours* need their clock."""
        if not shop:
            raise KeyRefused("the shop has not handed over its integration user's key")
        now, url, key = copy.copy(self), shop["url"], shop["key"]
        now.kept = {}
        pool = ThreadPoolExecutor(max_workers=1)
        try:
            item = pool.submit(self.api.any_item, url, key, self.prefix)
            settings, *_ = now.ages(name, shop, [], "", until, dated=False)
            self.result(item, until)
            if settings["selling"]:
                self.result(pool.submit(self.api.any_store, url, key), until)
        finally:
            pool.shutdown(wait=False)

    def answer(self, path: str, headers, raw: bytes) -> tuple[int, dict]:
        if path not in ROUTES:
            return 404, {"error": "not found"}
        route_key, read = ROUTES[path]
        until = self.clock() + ANSWER_S[route_key]
        try:
            name, secrets, shop = self.caller(route_key, headers)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(agecheck.verify(ts, sig, raw, s) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; no call is judged, only whether one could be
            return testcall.answer(route_key, lambda: self.readable(name, shop, until), KeyRefused)
        try:
            ctx = read(json.loads(raw))
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        try:
            return 200, (self.scan if route_key == "scan" else self.check)(name, shop, ctx, until)
        except (ShopUnreadable, ValueError) as e:       # the shop did not answer, or not with records: nothing was judged
            print(json.dumps({"error": str(e) if isinstance(e, ShopUnreadable) else type(e).__name__}), file=sys.stderr, flush=True)   # why the shop was not read; any other error: the class only
            return (403, {"error": testcall.NOT_CONNECTED}) if isinstance(e, KeyRefused) else (503, {"error": "the shop cannot be read"})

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
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SCAN_SECRET", "IVN_CHECK_SECRET",
                                                                       "IVN_SHOP_URL", "IVN_SHOP_KEY"))):
        raise SystemExit("set IVN_SCAN_SECRET, IVN_CHECK_SECRET, IVN_SHOP_URL and IVN_SHOP_KEY (one shop), "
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
