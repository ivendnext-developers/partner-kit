#!/usr/bin/env python3
"""S50 — *Required sale details*: the service behind the retailer's check before payment (standard library only).

    POST /rsd/check   the retailer's signed check (``check/1``)   →  200 {"verdict": "allow"} | {"verdict": "refuse", "reason"}
                      | {"verdict": "allow", "exclude_tenders", "reason"} | {"verdict": "ask", "question", "buttons"}
    GET  /health      200 {"status": "ok"}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"; ``lambda_handler`` below): it only
answers presses. The shape is S46's (``samples/s46_payment_method_rules/service/app.py``), copied: a defect there is a
defect here.

The call is checked with the secret the install made for the check, ``<app>:sub:details``. A refund or an exchange's
returned lines (``stage: "return"``) are allowed at once, without reading the retailer's iVendNext. Otherwise the
retailer's switched-on rule records (``<prefix> Rule``, every one, one row per detail and POS Profile) and its Customer
Group tree are read at the same time with the app's integration key and kept one minute (``RULES_TTL``) for that retailer
and that key. The service writes nothing to the retailer's iVendNext.

**Account buyers** (``buyers.py``): when that rule lets the sale go on and the retailer has chosen the detail the buyer is typed
in, a sale to a customer who has a list, at a till that offers a method of type *On Account*, is judged on that list. Kept one
minute beside the rules: the setting (with the site's time zone), the *On Account* methods, which customers have a list. Read at each
such sale and never kept: that one customer's list, and the store's time zone. A retailer that chose no detail waits for one
step of reads, as before, and nothing about buyers is read; so is one whose site is not yet updated (it refuses a read naming
the rule's hidden field, 417): the answer is the rule's alone. When the setting cannot be read, the last one kept stands if it
was empty; else the service cannot answer.

When the retailer's iVendNext cannot be read, has not handed over its integration user's key yet, or refuses the key (401
or 403: a key withdrawn, a user disabled, a right not given), the service answers 503 and the till applies the
subscription's down answer (``allow_and_flag`` in this manifest: the sale goes on and is flagged; a retailer that must never
take a sale without its details sets the check's down answer to ``refuse``). Any other error answer is the retailer down.

ONE RETAILER (env or an env file):
    IVN_CHECK_SECRET   the check's secret (handed back at install as pp_rsd:sub:details)
    IVN_SHOP_URL       the retailer's address, e.g. https://retailer.example.com
    IVN_SHOP_KEY       the app's integration user's key, "<api key>:<api secret>"
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_rsd), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
                       Each retailer connects itself after its install and hands over the check's secret and its integration
                       user's key ("user:<email>": "<api key>:<api secret>"); every call names its retailer (X-iVendNext-Site).
RSD_PREFIX (default PP RSD; IVENDNEXT RSD for the library's app) · PORT (default 8080)

    python3 service/app.py [service/.env.local]
"""

from __future__ import annotations

import datetime
import copy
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
import zoneinfo
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import buyers  # noqa: E402
import details  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

KEY, ROUTE = "details", "/rsd/check"   # the subscription's key in the manifest; its secret is "<app>:sub:<key>"
RULES_TTL, READ_TIMEOUT = 60, 0.9      # two steps inside the check's 3 s: the rules and the tree at once, then the lists' reads
SITE_DEFAULT_ZONE = "Asia/Kolkata"     # the clock a site keeps when its setup never set one


class ShopUnreadable(Exception):
    """The retailer did not answer with records: nothing was judged, so the till applies the down answer."""


class KeyRefused(ShopUnreadable):
    """The retailer has handed over no key yet, or answered 401 or 403 to it (a key withdrawn, a user disabled, a right not given):
    judged as the retailer unreadable, but named apart: *Test connection* then says to press *Connect again*."""


class FieldMissing(ShopUnreadable):
    """The retailer refused a read naming a field its record type lacks: a site not yet updated to Account buyers."""


def _missing_field(err) -> bool:
    """A 417 for a field that is not there, told by its kind, never by its words: they are in the site's own language."""
    try:
        return err.code == 417 and json.loads(err.read(64 * 1024) or b"{}").get("exc_type") == "DataError"
    except (ValueError, AttributeError, OSError, http.client.HTTPException):
        return False


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


class ShopApi:
    """The reads the service makes, with the retailer's own key. Swapped for a stand-in in the tests."""

    def _get(self, url: str, key: str, path: str, query: dict):
        req = urllib.request.Request(f"{url.rstrip('/')}{path}?{urllib.parse.urlencode(query)}",
                                     headers={"Authorization": f"token {key}", "Accept": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=READ_TIMEOUT) as r:
                return json.loads(r.read() or b"{}") or {}
        except urllib.error.HTTPError as e:
            missing = _missing_field(e)
            e.close()
            raise (KeyRefused if e.code in (401, 403) else FieldMissing if missing else ShopUnreadable)(
                f"the retailer answered {e.code}") from None
        except (OSError, http.client.HTTPException, ValueError) as e:   # OSError: URLError, timeouts, TLS, a cut
            raise ShopUnreadable(type(e).__name__) from None             # connection; HTTPException: a cut answer

    def _list(self, url: str, key: str, doctype: str, fields, filters: list, limit: int = 0):
        out = self._get(url, key, "/api/resource/" + urllib.parse.quote(doctype),
                        {"fields": json.dumps(list(fields)), "filters": json.dumps(filters), "limit_page_length": limit})
        return out.get("data") if isinstance(out, dict) else None

    def rules(self, url: str, key: str, prefix: str) -> list:
        """The retailer's switched-on Rule records, one row per detail and POS Profile (every one: ``limit_page_length`` 0)."""
        return self._list(url, key, prefix + " Rule", details.RULE_FIELDS, [["enabled", "=", 1]])

    def updated(self, url: str, key: str, prefix: str) -> bool:
        """Whether the site has Account buyers: one that has not updated refuses a read naming the rule's hidden field (or, should
        a release leave an unknown field out instead, answers a rule without it)."""
        try:
            rows = self._list(url, key, prefix + " Rule", [details.MARK], [], limit=1)
        except FieldMissing:
            return False
        return not rows or details.MARK in rows[0]

    def tree(self, url: str, key: str) -> list:
        """The retailer's Customer Group tree: every group's ``lft`` and ``rgt``."""
        return self._list(url, key, "Customer Group", details.TREE_FIELDS, [])

    def _doc(self, url: str, key: str, doctype: str, name: str) -> dict:
        out = self._get(url, key, f"/api/resource/{urllib.parse.quote(doctype)}/{urllib.parse.quote(name, safe='')}", {})
        if not isinstance(out, dict) or not isinstance(out.get("data"), dict):
            raise ShopUnreadable("the retailer's answer is not a record")
        return out["data"]

    def _names(self, url: str, key: str, doctype: str, field: str, filters: list) -> frozenset:
        rows = self._list(url, key, doctype, [field], filters)
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ShopUnreadable("the retailer's answer is not a list of records")
        return frozenset(r[field] for r in rows if r.get(field))

    def setting(self, url: str, key: str, prefix: str) -> tuple[str, str]:
        """The sale detail the buyer is typed in (``""``: none chosen), and the site's time zone, which iVendNext copies onto this
        record as it is saved: so the app needs no right on the site's own settings, which are read whole or not at all."""
        doc = self._doc(url, key, *[prefix + " Account Buyers Settings"] * 2)
        return doc.get("buyer_detail") or "", doc.get("time_zone") or SITE_DEFAULT_ZONE

    def methods(self, url: str, key: str) -> frozenset:
        """Every payment method of type *On Account*, however it is named."""
        return self._names(url, key, "Mode of Payment", "name", [["type", "=", "On Account"]])

    def listed(self, url: str, key: str, prefix: str) -> frozenset:
        """The customers who have a list, by the record's *Customer*: its own name stays the old one when a customer is renamed."""
        return self._names(url, key, prefix + " Account Buyers", "customer", [])

    def people(self, url: str, key: str, prefix: str, customer: str) -> list:
        """One customer's list, every row."""
        return self._list(url, key, prefix + " Account Buyers", buyers.FIELDS, [["customer", "=", customer]])

    def store_zone(self, url: str, key: str, store: str) -> str:
        """The store's own time zone, on its Warehouse, and nothing else of that record; ``""`` when it has none."""
        return next(iter(self._names(url, key, "Warehouse", "custom_mpos_time_zone", [["name", "=", store]])), "")


class Service:
    def __init__(self, conf: dict, store=None, api=None, clock=time.monotonic, now=time.time):
        self.prefix = (conf.get("RSD_PREFIX") or "PP RSD").strip()
        self.app = oneshop.value(conf, oneshop.MANY)
        self.api, self.clock, self.now, self.lock = api or ShopApi(), clock, now, threading.Lock()
        self.kept, self.lists = {}, {}
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_CHECK_SECRET", "IVN_SHOP_URL", "IVN_SHOP_KEY"])
            self.secret = one["IVN_CHECK_SECRET"]
            self.shop = {"url": one["IVN_SHOP_URL"].rstrip("/"), "key": one["IVN_SHOP_KEY"]}

    def caller(self, headers) -> tuple[str, list[str], dict | None]:
        """(the retailer's name for the cache, the secrets this call may be signed with, the retailer's address and key)."""
        if not self.app:
            return "-", [self.secret], self.shop
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{KEY}")]
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        shop = {"url": record["url"], "key": record["secrets"][users[0]]} if record and users else None
        return site or "", secrets, shop

    def rules(self, name: str, shop: dict | None) -> tuple[dict, dict, tuple | None]:
        """The retailer's rules, its group tree and its setting (``ShopApi.setting``; no detail on a site not yet updated;
        ``None``: it could not be read), read at the same time (each read has its own timeout, so two in a row could
        outrun the check's 3 s) and kept RULES_TTL seconds for that retailer and that key."""
        if not shop:
            raise KeyRefused("the retailer has not handed over its integration user's key")
        url, key, now = shop["url"], shop["key"], self.clock()
        with self.lock:
            hit = self.kept.get(name)
        if hit and hit[1] == key and now - hit[0] < RULES_TTL:
            return hit[2]
        older = bool(hit) and hit[1] == key and not hit[3]      # a site known not to be updated is not asked for its setting
        with ThreadPoolExecutor(max_workers=4) as pool:
            rows, groups = pool.submit(self.api.rules, url, key, self.prefix), pool.submit(self.api.tree, url, key)
            updated = pool.submit(self.api.updated, url, key, self.prefix)
            asked = None if older else pool.submit(self.api.setting, url, key, self.prefix)
            kept = (details.rules_of(rows.result()), details.tree_of(groups.result()))
            try:
                has = updated.result()
                setting = ("", "") if not has else asked.result() if asked else self.api.setting(url, key, self.prefix)
            except ShopUnreadable:                      # nothing is kept: the rules may still answer, and a retailer whose
                return *kept, hit[2][2] if hit and hit[1] == key and not hit[2][2][0] else None      # setting was empty is answered as before
        with self.lock:
            self.kept[name] = (now, key, (*kept, setting), has)
        return *kept, setting

    def buyers(self, name: str, shop: dict, ctx: dict, detail: str, zone: str) -> dict:
        """The answer of the customer's list (``buyers.judge``), for a sale the rules let go on, at a retailer that chose the
        buyer's ``detail``; ``zone`` is its site's. Reads side by side: what is kept a minute when it is not, and with it this customer's list."""
        url, key, now, customer = shop["url"], shop["key"], self.clock(), ctx.get("customer") or ""
        with self.lock:
            hit = self.lists.get(name)
        kept = hit[2] if hit and hit[1] == key and now - hit[0] < RULES_TTL else None
        if kept and customer not in kept[1]:
            return {"verdict": "allow"}                 # a customer with no list
        pool = ThreadPoolExecutor(max_workers=4)
        try:
            people = pool.submit(self.api.people, url, key, self.prefix, customer)
            store = pool.submit(self.api.store_zone, url, key, ctx["store"]) if ctx.get("store") else None
            if not kept:
                methods, listed = pool.submit(self.api.methods, url, key), pool.submit(self.api.listed, url, key, self.prefix)
                kept = (methods.result(), listed.result())
                with self.lock:
                    self.lists[name] = (now, key, kept)
            methods, listed = kept
            if customer not in listed:
                return {"verdict": "allow"}
            offered = buyers.on_account(buyers.check_context(ctx), methods)
            if not offered:                             # nothing on account at this till: nothing to judge
                return {"verdict": "allow"}
            rows = buyers.people_of(people.result(), customer)
            if rows is None:                            # the whole list was deleted a moment ago
                return {"verdict": "allow"}
            return buyers.judge(ctx, detail, rows, offered, lambda: self.today((store.result() if store else "") or zone))
        finally:
            pool.shutdown(wait=False, cancel_futures=True)      # a read nobody needs is not waited for

    def today(self, zone: str) -> datetime.date:
        """The calendar day in ``zone``; the framework's own clock for a zone it cannot read."""
        try:
            at = zoneinfo.ZoneInfo(zone)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            at = zoneinfo.ZoneInfo(SITE_DEFAULT_ZONE)
        return datetime.datetime.fromtimestamp(self.now(), at).date()

    def readable(self, name: str, shop: dict | None):
        """Raises unless a sale could be judged now: the rules, the tree and the setting, with nothing kept from the last minute;
        and, where the retailer lists its buyers, what that asks for, of a customer and a store that nobody has."""
        now = copy.copy(self)
        now.kept = {}
        setting = now.rules(name, shop)[2]
        url, key = shop["url"], shop["key"]
        if setting is None:                             # the rules leave it out when it cannot be read: this says why
            setting = self.api.setting(url, key, self.prefix)
        if setting[0]:
            with ThreadPoolExecutor(max_workers=4) as pool:
                for read in [pool.submit(self.api.methods, url, key), pool.submit(self.api.listed, url, key, self.prefix),
                             pool.submit(self.api.people, url, key, self.prefix, "-"), pool.submit(self.api.store_zone, url, key, "-")]:
                    read.result()

    def answer(self, path: str, headers, raw: bytes) -> tuple[int, dict]:
        if path != ROUTE:
            return 404, {"error": "not found"}
        try:
            name, secrets, shop = self.caller(headers)
        except Exception:               # noqa: BLE001 — the retailers' store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(details.verify(ts, sig, raw, s) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; no call is judged, only whether one could be
            return testcall.answer(KEY, lambda: self.readable(name, shop), KeyRefused)
        try:
            ctx = details.check_context(json.loads(raw))
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if ctx["stage"] != "sale":
            return 200, {"verdict": "allow"}            # a refund: nothing to read
        try:
            rules, tree, setting = self.rules(name, shop)
            out = details.on_check(ctx, rules, tree)
            if out != {"verdict": "allow"} or setting and not setting[0]:     # the rule's own answer, or no lists to ask
                return 200, out
            if setting is None:
                raise ShopUnreadable("whether the retailer lists its buyers could not be read")
            return 200, self.buyers(name, shop, ctx, *setting)
        except (ShopUnreadable, ValueError) as e:       # the retailer did not answer, or not with records: nothing was judged
            print(json.dumps({"error": type(e).__name__}), file=sys.stderr, flush=True)   # the class only: no retailer data
            return 503, {"error": "the retailer cannot be read"}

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
                         "or IVN_LIBRARY_APP with a store (many retailers): the app does not start without a way to check a call")
    srv = make_server(Service(conf), int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1]}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
