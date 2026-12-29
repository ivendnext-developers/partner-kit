#!/usr/bin/env python3
"""S51 — *Refund rules*: the service behind the retailer's two checks before payment, judging refunds only (standard library only).

    POST /rfr/check     the signed check *Refund rules* (``check/1``)      →  200 {"verdict": "allow"} | allow with exclude_tenders | refuse
    POST /rfr/approve   the signed check *Refund approvals* (``check/1``)  →  200 {"verdict": "allow"} | approve: a manager signs in at the till
    GET  /health      200 {"status": "ok"}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"; ``lambda_handler`` below): it only
answers presses. The shape is S50's (``samples/s50_required_sale_details/service/app.py``, S46's before it), copied: a defect
there is a defect here.

Each call is checked with its own check's secret, ``<app>:sub:refunds`` or ``<app>:sub:approvals``. A sale, and a return whose
money goes nowhere, are allowed at once, without reading the retailer's iVendNext. Otherwise the retailer's settings record
(``<prefix> Settings``, ``Default``, with its two tables; none: every rule off) is read with the app's integration key and kept
one minute (``RULES_TTL``) for that retailer and that key. With a limit set, a refund against a sale also reads the refunds the
sale has had (POS Invoice: their totals), what the goods were delivered against, and, from the limit, the approved
requests for it (``<prefix> Refund Approval``: their amounts); nothing of these is kept. The service writes nothing to the
retailer's iVendNext. All of one call's reads fit ``ANSWER_S``, counted from its arrival.

When the retailer's iVendNext cannot be read, has not handed over its integration user's key yet, or refuses the key (401
or 403: a key withdrawn, a user disabled, a right not given), the service
answers 503 and the till applies the subscription's down answer (``allow_and_flag`` in this manifest: the refund goes on and
is flagged; a retailer that must never refund outside its rules sets the check's down answer to ``refuse``).

ONE RETAILER (env or an env file):
    IVN_CHECK_SECRET   the check's secret (handed back at install as pp_rfr:sub:refunds)
    IVN_APPROVE_SECRET the second check's (pp_rfr:sub:approvals); without it that check answers nobody
    IVN_SHOP_URL       the retailer's address, e.g. https://retailer.example.com
    IVN_SHOP_KEY       the app's integration user's key, "<api key>:<api secret>"
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_rfr), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
                       Each retailer connects itself after its install and hands over the checks' secrets and its integration
                       user's key ("user:<email>": "<api key>:<api secret>"); every call names its retailer (X-iVendNext-Site).
RFR_PREFIX (default PP RFR; IVENDNEXT RFR for the library's app) · PORT (default 8080)

    python3 service/app.py [service/.env.local]
"""

from __future__ import annotations

import copy
import json
import os
import signal
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import refunds  # noqa: E402
import function  # noqa: E402
import keepopen  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

KEY, ROUTE = "refunds", "/rfr/check"   # the subscription's key in the manifest; its secret is "<app>:sub:<key>"
KEY2, ROUTE2 = "approvals", "/rfr/approve"
KEYS = {ROUTE: KEY, ROUTE2: KEY2}
RULES_TTL, READ_TIMEOUT = 60, 0.9      # one read
ANSWER_S = 2.2                         # every read of one call, inside the check's 3 s


class ShopUnreadable(Exception):
    """The retailer did not answer with records: nothing was judged, so the till applies the down answer."""


class KeyRefused(ShopUnreadable):
    """The retailer has handed over no key yet, or answered 401 or 403 to it (a key withdrawn, a user disabled, a right not given):
    judged as the retailer unreadable, but named apart: *Test connection* then says to press *Connect again*."""


class Missing(ShopUnreadable):
    """The retailer answered 404: the record asked for does not exist (no settings record: every rule off)."""


class ShopApi:
    """The reads the service makes, with the retailer's own key. Swapped for a stand-in in the tests."""

    def _get(self, url: str, key: str, path: str, query: dict, timeout: float = READ_TIMEOUT):
        try:            # no redirect is followed: a key never travels to another host
            code, raw = keepopen.send(url, "GET", f"{path}?{urllib.parse.urlencode(query)}",
                                      {"Authorization": f"token {key}", "Accept": "application/json"}, timeout=timeout)
            if code == 200:
                return json.loads(raw or b"{}") or {}
        except keepopen.ERRORS as e:                # a timeout, TLS, a cut connection or answer, a 200 that is no JSON
            raise ShopUnreadable(f"{type(e).__name__}: {e}"[:200]) from None
        raise (KeyRefused if code in (401, 403) else Missing if code == 404 else ShopUnreadable)(f"the retailer answered {code}")

    def rows(self, url: str, key: str, doctype: str, fields: list, filters: list, timeout: float = READ_TIMEOUT) -> list:
        """The records of a type that match, each with ``fields`` alone."""
        out = self._get(url, key, "/api/resource/" + urllib.parse.quote(doctype),
                        {"fields": json.dumps(fields), "filters": json.dumps(filters), "limit_page_length": 0}, timeout)
        rows = out.get("data") if isinstance(out, dict) else None
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ShopUnreadable("the retailer did not answer with records")
        return rows

    def settings(self, url: str, key: str, prefix: str):
        """The retailer's settings record ``Default`` with its tables, or ``None`` when there is none (every rule off)."""
        try:
            out = self._get(url, key, "/api/resource/" + urllib.parse.quote(prefix + " Settings") + "/Default", {})
        except Missing:
            print(json.dumps({"error": "Missing"}), file=sys.stderr, flush=True)   # every rule off: said, so a wrong prefix shows
            return None
        data = out.get("data") if isinstance(out, dict) else None
        if not isinstance(data, dict):  # a 200 that holds no record is not "no record": never every rule off, silently
            raise ShopUnreadable("the retailer did not answer with its settings record")
        return data


class Service:
    def __init__(self, conf: dict, store=None, api=None, clock=time.monotonic):
        self.prefix = (conf.get("RFR_PREFIX") or "PP RFR").strip()
        self.app = oneshop.value(conf, oneshop.MANY)
        self.api, self.clock, self.kept, self.lock = api or ShopApi(), clock, {}, threading.Lock()
        if self.app and not (conf.get("RFR_PREFIX") or "").strip():   # never PP RFR on a library retailer: every read a 404
            raise SystemExit("set RFR_PREFIX (IVENDNEXT RFR for the library's app)")
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_CHECK_SECRET", "IVN_SHOP_URL", "IVN_SHOP_KEY"], optional=["IVN_APPROVE_SECRET"])
            self.secrets = {KEY: one["IVN_CHECK_SECRET"], KEY2: one["IVN_APPROVE_SECRET"]}
            self.shop = {"url": one["IVN_SHOP_URL"].rstrip("/"), "key": one["IVN_SHOP_KEY"]}

    def caller(self, headers, key: str = KEY) -> tuple[str, list[str], dict | None]:
        """(the retailer's name for the cache, the secrets this call may be signed with, the retailer's address and key). The
        address keeps its connections open for this one call."""
        if not self.app:
            return "-", [s for s in (self.secrets[key],) if s], {**self.shop, "url": keepopen.Site(self.shop["url"])}
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{key}")]
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        shop = {"url": keepopen.Site(record["url"]), "key": record["secrets"][users[0]]} if record and users else None
        return site or "", secrets, shop

    def settings(self, name: str, shop: dict | None) -> dict | None:
        """The retailer's settings, kept RULES_TTL seconds for that retailer and that key (``None``: no record)."""
        if not shop:
            raise KeyRefused("the retailer has not handed over its integration user's key")
        now = self.clock()
        with self.lock:
            hit = self.kept.get(name)
        if hit and hit[1] == shop["key"] and now - hit[0] < RULES_TTL:
            return hit[2]
        kept = refunds.settings_of(self.api.settings(shop["url"], shop["key"], self.prefix))
        with self.lock:
            self.kept[name] = (now, shop["key"], kept)
        return kept

    def standing(self, shop: dict, ctx: dict, limit: int | None, end: float) -> dict:
        """What a refund's sale says (``refunds.on_check``'s ``sale``): was it handed over, what did its earlier refunds give
        back, and, once this refund brings them to ``limit``, what is approved for it.

        A return of goods handed over later names the delivery, and the refund is booked against the order, or the sale they
        were paid on. So both names are asked for, and a request may name either. A changed order is a new document each time, on
        one Sales Order: every one of them is asked for. Money paid back on an order that now costs less is a document of its own,
        which names the order as it was that day: it counts too. The refund in hand is not counted twice when the till
        asks again after it was booked (its own key, ``sale_ref``)."""
        def read(doctype, fields, filters):
            left = end - time.monotonic()
            if left <= 0:
                raise ShopUnreadable("the retailer took too long")
            rows = self.api.rows(shop["url"], shop["key"], doctype, fields, filters, min(READ_TIMEOUT, left))
            if any(f not in row for row in rows for f in fields):   # a right to pick the record alone gives names and no figures
                raise KeyRefused("the retailer left a field out")
            return rows
        ro = ctx["return_of"]
        names, sale = [ro["invoice"]], {"handed_over": ro["channel"] != "layaway", "refunded": 0, "approved": 0}
        order = None                    # the Sales Order: a changed order's documents share it
        for row in read("POS Invoice", ["transaction_mode", "custom_deliver_against", "custom_sale_order_reference_number"], [["name", "=", ro["invoice"]]]):
            sale["handed_over"] = row.get("transaction_mode") != "Order"
            names += [row["custom_deliver_against"]] if row.get("custom_deliver_against") else []
            order = row.get("custom_sale_order_reference_number")
        if limit is None:
            return sale
        if order:
            every = read("POS Invoice", ["name"], [["custom_sale_order_reference_number", "=", order], ["transaction_mode", "=", "Order"]])
            names += [r["name"] for r in every if r["name"] not in names]
        back, booked = ["transaction_mode", "grand_total", "paid_amount", "custom_mpos_idempotency_key"], ["docstatus", "=", 1]
        rows = read("POS Invoice", back, [["return_against", "in", names], ["is_return", "=", 1], booked])
        if ro["channel"] != "pos":      # an order's or a plan's pay-back names the order on its own line alone; by customer, for speed
            rows += read("POS Invoice", back, [["AR Payment", "pos_invoice", "in", names], ["customer", "=", ctx.get("customer") or ""],
                                               ["transaction_mode", "=", "AR-SO"], ["paid_amount", "<", 0], booked])
        for row in rows:
            if row.get("custom_mpos_idempotency_key") != ctx.get("sale_ref"):
                sale["refunded"] += refunds.went_back(row, ctx["currency_exponent"])
        if sale["refunded"] - ctx["totals"]["grand_minor"] >= limit:
            rows = read(self.prefix + " Refund Approval", ["amount"], [["sale", "in", names], ["finished_as", "=", refunds.APPROVED]])
            sale["approved"] = max([refunds.minor(r.get("amount"), ctx["currency_exponent"]) for r in rows], default=0)
        return sale

    def judge(self, key: str, ctx: dict, settings: dict | None, shop: dict | None, end: float) -> dict:
        """One check's answer."""
        if key == KEY:
            sale = self.standing(shop, ctx, refunds.limit(ctx, settings, "desk_from"), end) if refunds.needs_sale(ctx, settings) else None
            return refunds.on_check(ctx, settings, sale)
        till = refunds.limit(ctx, settings, "till_from") if settings else None
        if till is None or ctx["return_of"]["channel"] == "none":
            return refunds.on_approval(ctx, settings)
        try:
            return refunds.on_approval(ctx, settings, self.standing(shop, ctx, till, end))
        except ShopUnreadable:
            out = refunds.on_approval(ctx, settings)
            if out["verdict"] == "allow":           # below the limit by itself: what the sale's other refunds gave back is not known
                raise
            return out                              # large enough by itself: the manager is asked, whatever the site did not say

    def readable(self, name: str, shop: dict | None):
        """Raises unless a call could be judged now: the settings, with nothing kept from the last minute, and, when they hold a
        limit or refuse discounted lines, the records a refund at a limit reads (for a sale nobody has)."""
        now = copy.copy(self)
        now.kept = {}
        kept = now.settings(name, shop)
        if kept and (kept["till_from"] or kept["desk_from"] or kept["no_discounted"]):
            nobody = {"return_of": {"invoice": "-", "channel": "order"}, "currency_exponent": 2, "sale_ref": "", "totals": {"grand_minor": 0}}
            self.standing(shop, nobody, 0, time.monotonic() + ANSWER_S)

    def answer(self, path: str, headers, raw: bytes) -> tuple[int, dict]:
        end = time.monotonic() + ANSWER_S
        key = KEYS.get(path)
        if key is None:
            return 404, {"error": "not found"}
        try:
            name, secrets, shop = self.caller(headers, key)
        except Exception:               # noqa: BLE001 — the retailers' store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(refunds.verify(ts, sig, raw, s) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; no call is judged, only whether one could be
            return testcall.answer(key, lambda: self.readable(name, shop), KeyRefused)
        try:
            ctx = refunds.check_context(json.loads(raw))
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if not refunds.pays_back(ctx):
            return 200, {"verdict": "allow"}            # a sale, or nothing going back: nothing to read
        try:
            return 200, self.judge(key, ctx, self.settings(name, shop), shop, end)
        except (ShopUnreadable, ValueError, ArithmeticError) as e:       # the retailer did not answer, or not with records: nothing was judged
            print(json.dumps({"error": str(e) if isinstance(e, ShopUnreadable) else type(e).__name__}), file=sys.stderr, flush=True)   # why the retailer was not read; any other error: the class only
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
