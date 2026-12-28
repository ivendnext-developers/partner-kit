#!/usr/bin/env python3
"""S86 — *Compare items*: the service behind the till's **Compare** key (standard library only).

    GET  /cmp/                       the page (the till opens it as a sheet, with #ctx=<payload>.<signature>)
    GET  /cmp/page.js · page.css · ivn-kit.css · ivn-kit.js
    POST /cmp/api/open  {"ctx"}                          → 200 {"state": "open", "at", "store"}
    POST /cmp/api/find  {"ctx", "at", "text" | "item"}   → 200 {"state": "ok", "column": {…}} | {"state": "ok", "items": […]}
    POST /cmp/api/with  {"ctx", "at", "item"}            → 200 {"state": "ok", "columns": […]}   its alternatives on hand here
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

**Who may ask.** The till signs the page's context with that page's own secret: the store and the POS Profile, for
fifteen minutes, with no user, customer or sale. Every call carries it, and it is checked before anything is read. ``at`` is
the site the page heard back at ``open``: only where to look for the secret first, never proof of anything.

**What it reads,** as the app's own user, every record by named fields: the item a code names (the site's own barcode
lookup), the item, its template and their *Details to compare*; its Item Alternative rows; this store's Bin; the till's own
list prices (``item_prices``); and the engine's *Stock Projected Quantity* report, one item and this store a call, which
counts what the tills have sold and the site has not booked yet (Bin alone still counts those units). ⛔ It writes nothing.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the app's user), IVN_PAGE_SECRET (handed back at install as
    pp_cmp:sub:compare), PORT
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_cmp), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
CMP_PREFIX (default PP CMP; IVENDNEXT CMP for the library's app)

    python3 service/app.py service/.env.local

The door (``Tenant``) and the context check are S80's (``samples/s80_competitor_prices/service/app.py``, kit ``main``
7f2fb3dd, 2026-12-24): a defect here is a defect there; report it on the kit's issues (``feedback/README.md``).
"""

from __future__ import annotations

import base64
import binascii
import concurrent.futures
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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import cmp  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

PAGE = "/cmp"
SUB = "compare"                       # extension_subscriptions[].key
STATIC = {"": ("page.html", "text/html; charset=utf-8"), "page.js": ("page.js", "text/javascript; charset=utf-8"),
          "page.css": ("page.css", "text/css; charset=utf-8"),
          "ivn-kit.css": ("ivn-kit.css", "text/css; charset=utf-8"),     # the kit's own files, copied beside the page
          "ivn-kit.js": ("ivn-kit.js", "text/javascript; charset=utf-8")}  # and pinned (kit/design/README.md §1)
API = ("open", "find", "with")
ITEM_PRICES = "ivendnext_mpos.api.v1.item_prices"
SCAN = "ivendnext_mpos.api.v1.scan_barcode"
RUN_REPORT = "ivendnext_mpos.api.v1.run_report"
STOCK_REPORT = "Stock Projected Quantity"
READ_S = 6.0
CONTEXT_SKEW_S = 60
SEARCH_MAX = 20                      # names offered to pick from
LINKS_MAX = 50                       # Item Alternative rows read each way (the till's own cap)
CLOSEST = 8                          # alternatives whose units are counted
READERS = 10                         # reads side by side
NAMES_BYTES = 2000                   # of names in one read: a site refuses a request line over 4,094 bytes
BODY_MAX = 32 * 1024
ITEM = ("item_name", "image", "variant_of", "disabled", "has_variants", "is_sales_item", "is_stock_item", "stock_uom",
        "sales_uom", "has_serial_no", "custom_is_weighted_item", "warranty_period")
FOR_SALE = (["disabled", "=", 0], ["is_sales_item", "=", 1], ["has_variants", "=", 0])      # the till's own list
LINK = ("item_code", "alternative_item_code", "custom_match_factor")
NOT_SET_UP = ("Compare items is not set up yet: no key from this site has reached the app. Ask whoever looks after "
              "iVendNext to press Connect again on the app.")
REFUSED = "The app may not read what it needs. Ask whoever looks after iVendNext to check the app's user."
LATE = "This page has been open for a while. Close it and press Compare again."
UNKNOWN = "Close this page and press Compare again. If this stays, ask whoever looks after iVendNext to check the app."
UNREACHABLE = "iVendNext did not answer. Try again."
NOT_FOUND = "No item with this code or name."
EMPTY = "Scan an item, or type its name."
NOT_ASKED = object()                 # the units on hand not read yet; None is a report that did not answer


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code = code
        self.kind = kind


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
    """The service's only door into iVendNext, as the app's own user (token key:secret): the record API and the POS
    app's v1 names."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = READ_S):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _open(self, method: str, url: str, body: bytes | None, what: str):
        req = urllib.request.Request(url, data=body, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise TenantError(f"{method} {what} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None

    def _data(self, method: str, path: str, body: dict | None = None, query: dict | None = None, kind=dict):
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        what = path.split("/")[0]
        try:
            data = self._open(method, url, json.dumps(body).encode() if body is not None else None, what)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"{method} {what} -> an answer with no data") from None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {what} -> an answer with no data")
        return data

    def rows(self, doctype: str, fields: list, filters: list, limit: int = 500, order_by: str = "") -> list:
        q = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if order_by:
            q["order_by"] = order_by
        return [r for r in self._data("GET", doctype, query=q, kind=list) if isinstance(r, dict)]

    def method(self, name: str, body: dict):
        """A whitelisted name (``ivendnext_mpos.api.v1.<name>``), POSTed: its ``message``."""
        got = self._open("POST", f"{self.base}/api/method/{name}", json.dumps(body).encode(), name.rsplit(".", 1)[-1])
        return got.get("message") if isinstance(got, dict) else None

    def report(self, name: str, filters: dict) -> list[dict]:
        """``run_report``: a report's rows as dicts by column name, as the app's user reads them. Run now, also once iVendNext
        has moved the report to the background (it does after one run of over 15 seconds, anyone's)."""
        got = self.method(RUN_REPORT, {"report_name": name, "filters": json.dumps(filters), "ignore_prepared_report": 1})
        if not isinstance(got, dict) or not isinstance(got.get("result"), list):
            raise TenantError(f"POST {name} -> an answer with no rows")
        cols = [c.get("fieldname") if isinstance(c, dict) else None for c in got.get("columns") or []]
        return [r if isinstance(r, dict) else dict(zip(cols, r)) for r in got["result"] if isinstance(r, (dict, list))]


def tenant_of(url: str, key: str) -> Tenant:
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def user_key(record: dict | None) -> str | None:
    secrets = (record or {}).get("secrets") or {}
    users = sorted(k for k in secrets if k.startswith("user:"))
    return secrets[users[0]] if users else None


def _host(url: str) -> str:
    return (urllib.parse.urlsplit(url).netloc or "").lower()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def read_context(ctx, secret: str, now: float) -> tuple[dict | None, str]:
    """``(payload, "")`` for a context the site signed with ``secret`` that has not run out, else ``(None, why)``.
    ⛔ The signature is checked BEFORE the payload is parsed, over the bytes as they came (S17)."""
    if not isinstance(ctx, str) or ctx.count(".") != 1 or len(ctx) > 16384:
        return None, "unknown"
    body, sig = ctx.split(".")
    try:
        raw, got = _unb64(body), _unb64(sig)
    except (binascii.Error, ValueError):
        return None, "unknown"
    if not hmac.compare_digest(hmac.new(secret.encode(), raw, hashlib.sha256).digest(), got):
        return None, "unknown"
    try:
        payload = json.loads(raw)
    except ValueError:
        return None, "unknown"
    if not isinstance(payload, dict) or payload.get("v") != 1 or not isinstance(payload.get("nonce"), str):
        return None, "unknown"
    if not isinstance(payload.get("exp"), int) or now > payload["exp"] or payload.get("iat", 0) > now + CONTEXT_SKEW_S:
        return None, "late"
    return payload, ""


class _Answer(Exception):
    def __init__(self, code: int, body: dict):
        super().__init__(code)
        self.code, self.body = code, body


def picture(url: str, path) -> str:
    """Where the page finds an item's picture: a path on the retailer's site takes the site's address. A picture the
    retailer keeps private opens for nobody outside the site, so the page shows its placeholder at once."""
    p = path.strip() if isinstance(path, str) else ""
    if p.startswith("https://"):
        return p
    return url.rstrip("/") + p if p.startswith("/") and not p.startswith(("//", "/private/")) and url else ""


def named(names: list[str]) -> list[list[str]]:
    """``names`` in parts whose filter keeps the request line short (a name may be 140 letters of any script)."""
    out, size = [[]], 0
    for n in names:
        long = len(urllib.parse.quote(json.dumps(n))) + 6
        if out[-1] and size + long > NAMES_BYTES:
            out.append([])
            size = 0
        out[-1].append(n)
        size += long
    return [p for p in out if p]


def together(*calls) -> list:
    """The calls' answers, asked for side by side; the first failure is raised."""
    if len(calls) < 2:
        return [f() for f in calls]
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(READERS, len(calls))) as pool:
        return list(pool.map(lambda f: f(), calls))


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("CMP_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's field is not the sample's: every read would be refused
            raise SystemExit("IVN_LIBRARY_APP is set but CMP_PREFIX is not (IVENDNEXT CMP for the App library's app)")
        cmp.use_prefix(prefix or "PP CMP")
        self.tenants, self.now = tenants, now
        if self.app:
            self.store = store or shops.open_store(conf)
        else:
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_PAGE_SECRET"])
            self.site, self.url = _host(one["IVN_SHOP_URL"]), one["IVN_SHOP_URL"].rstrip("/")
            self.secret = one["IVN_PAGE_SECRET"]
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])

    # ── which retailer ──
    def retailer(self, site: str) -> tuple[list[bytes], object | None, str]:
        """(the secrets the page may be signed with, newest first; the retailer's door, None until its user's key was
        handed over; its address). A site the service does not know has no secrets."""
        if not self.app:                                  # ⛔ an unset secret signs nothing: never an empty key
            return ([self.secret.encode()] if self.secret else [], self.tenant, self.url) if site == self.site else ([], None, "")
        record = self.store.get(site) if shops.site_of(site) else None
        key = user_key(record)
        return (shops.secrets_for(record, f"{self.app}:sub:{SUB}"), self.tenants(record["url"], key) if key else None,
                (record or {}).get("url") or "")

    def _at(self, ctx, site: str):
        secrets, door, url = self.retailer(site)
        late = False
        for secret in secrets:
            payload, why = read_context(ctx, secret.decode(), self.now())
            if payload:
                return (site, door, url, payload), False
            late = late or why == "late"
        return None, late

    def opened(self, body: dict):
        """(site, door, address, the context's payload) of a call, its signature and its time checked."""
        ctx, first = body.get("ctx"), body.get("at")
        found, late = self._at(ctx, first) if isinstance(first, str) and first else (None, False)
        if not found and not late:
            for site in self.store.sites() if self.app else [self.site]:
                found, old = self._at(ctx, site)
                late = late or old
                if found or old:                          # an old context names its site as surely as a new one
                    break
        if not found:
            raise _Answer(200, {"state": "late", "why": LATE} if late else {"state": "unknown", "why": UNKNOWN})
        payload = found[3]
        if not all(isinstance(payload.get(k), str) and payload[k] for k in ("store", "pos_profile")):
            raise _Answer(200, {"state": "unknown", "why": UNKNOWN})
        if found[1] is None:
            raise _Answer(200, {"state": "not_set_up", "why": NOT_SET_UP})
        return found

    # ── reads ──
    @staticmethod
    def items(door, names: list[str], *filters) -> dict[str, dict]:
        """{name: the item's fields, its attributes in their order and its typed details}, each asked for by name."""
        fields = ["name", *ITEM, cmp.DETAILS, *(f"attributes.{c} as line_{c}" for c in ("idx", "attribute", "attribute_value"))]
        out: dict[str, dict] = {}
        for rows in together(*(lambda p=p: door.rows("Item", fields, [["name", "in", p], *filters], limit=0) for p in named(names))):
            for r in rows:
                it = out.setdefault(r["name"], {**{f: r.get(f) for f in ("name", *ITEM)}, "details": r.get(cmp.DETAILS), "lines": []})
                if r.get("line_attribute"):
                    it["lines"].append((r.get("line_idx") or 0, r["line_attribute"], r.get("line_attribute_value")))
        for it in out.values():
            it["attributes"] = [(a, str(v)) for _, a, v in sorted(it.pop("lines"), key=lambda x: x[0]) if v]
        return out

    @staticmethod
    def shelf(door, store: str, names: list[str]) -> dict[str, dict]:
        """{item: its Bin row} at this store; an item with no row has none here."""
        rows = together(*(lambda p=p: door.rows("Bin", ["item_code", "actual_qty", "reserved_stock"],
                                                [["warehouse", "=", store], ["item_code", "in", p]], limit=0) for p in named(names)))
        return {r["item_code"]: r for part in rows for r in part}

    def units(self, door, store: str, names: list[str], shelf: dict[str, dict] | None = None) -> dict[str, float] | None:
        """{item: units on hand here, as the till counts them}; None when the report does not answer (a retailer switched
        it off, say): the rest of the page is still worth showing."""
        def one(name):
            rows = door.report(STOCK_REPORT, {"item_code": name, "warehouse": store})
            rows = [r for r in rows if r.get("item_code") == name and r.get("warehouse") == store]    # never the total row
            return tuple(sum(cmp.num(r.get(k)) for r in rows) for k in ("actual_qty", "reserved_qty_for_pos"))
        try:
            read, *counted = together(lambda: self.shelf(door, store, names) if shelf is None else shelf, *(lambda n=n: one(n) for n in names))
        except TenantError as e:
            print(json.dumps({"report": STOCK_REPORT, "status": e.code or 0}), flush=True)
            return None
        return {n: cmp.on_hand(actual, sold, (read.get(n) or {}).get("reserved_stock")) for n, (actual, sold) in zip(names, counted)}

    @staticmethod
    def prices(door, profile: str, names: list[str]) -> tuple[dict[str, float], str]:
        """({item: the till's own list price for the unit a tap rings}, the currency)."""
        got = door.method(ITEM_PRICES, {"pos_profile": profile, "items": names}) or {}
        return {r["item_code"]: cmp.num(r.get("price_list_rate")) for r in got.get("items") or []}, got.get("currency") or ""

    def columns(self, door, url: str, ctx: dict, found: list[dict], units=NOT_ASKED) -> list[dict]:
        """What the page shows of each item found: its own, and its template's for what it does not have."""
        names = [it["name"] for it in found]
        counted = [it["name"] for it in found if int(it.get("is_stock_item") or 0)]

        def stock():
            if units is not NOT_ASKED:
                return units
            return self.units(door, ctx["store"], counted) if counted else {}

        def packs():
            """{item: the units in its own table}, for those a tap may ring in another unit than the stock unit's."""
            ask = [it["name"] for it in found if cmp.unit_of(it) != (it.get("stock_uom") or "")]
            rows = door.rows("Item", ["name", "uoms.uom as line_uom", "uoms.conversion_factor as line_factor"], [["name", "in", ask]], limit=0) if ask else []
            return {n: {r["line_uom"] for r in rows if r["name"] == n and cmp.num(r.get("line_factor")) > 0} for n in ask}
        templates = sorted({it["variant_of"] for it in found if it.get("variant_of")})
        above, (price, currency), units, tables = together(lambda: self.items(door, templates) if templates else {},
                                                           lambda: self.prices(door, ctx["pos_profile"], names), stock, packs)
        out = []
        for it in found:
            top = above.get(it.get("variant_of")) or {}
            unit = cmp.unit_of(it, tables.get(it["name"]))
            other = unit != (it.get("stock_uom") or "")
            stocked = int(it.get("is_stock_item") or 0)
            out.append({"item": it["name"], "item_name": it.get("item_name") or it["name"],
                        "image": picture(url, it.get("image") or top.get("image")),
                        "price": price.get(it["name"], 0.0), "currency": currency, "unit": unit if other else "",
                        "on_hand": (None if units is None else units.get(it["name"], 0.0)) if stocked else None,
                        "stock_unit": it.get("stock_uom") if other else "", "unread": int(bool(stocked) and units is None),
                        "warranty": cmp.warranty(it.get("warranty_period")), "attributes": it["attributes"],
                        "details": cmp.details_of(it.get("details"), top.get("details"), it["attributes"])})
        return out

    def find(self, door, url: str, ctx: dict, body: dict) -> dict:
        """The item a code names, or the one item whose name holds every word typed; else the items to pick from."""
        picked, text = cmp.typed(body.get("item")), cmp.typed(body.get("text"))
        if not picked and not text:
            return {"state": "refused", "why": EMPTY}
        if not picked:
            hit = door.method(SCAN, {"search_value": text})
            picked = (hit.get("item_code") if isinstance(hit, dict) else None) or text      # the lookup reads no item code
        got = self.items(door, [picked], *FOR_SALE)
        if not got and text:
            rows, codes = together(
                lambda: door.rows("Item", ["name", "item_name"], [*FOR_SALE, *(["item_name", "like", f"%{w}%"] for w in cmp.words(text))],
                                  limit=SEARCH_MAX, order_by="item_name asc"),
                lambda: door.rows("Item", ["name", "item_name"], [*FOR_SALE, ["name", "like", f"%{text}%"]], limit=SEARCH_MAX, order_by="name asc"))
            rows = list({r["name"]: r for r in rows + codes}.values())[:SEARCH_MAX]
            if len(rows) > 1:
                return {"state": "ok", "items": [{"item": r["name"], "item_name": r.get("item_name") or r["name"]} for r in rows],
                        "more": int(len(rows) == SEARCH_MAX)}
            got = self.items(door, [rows[0]["name"]], *FOR_SALE) if rows else {}
        if not got:
            return {"state": "not_found", "why": NOT_FOUND}
        return {"state": "ok", "column": self.columns(door, url, ctx, list(got.values()))[0]}

    def alternatives(self, door, url: str, ctx: dict, body: dict) -> dict:
        """The item's alternatives this store has on hand, closest match first: as many as the page has room for."""
        item = cmp.typed(body.get("item"))
        it = self.items(door, [item], *FOR_SALE).get(item) if item else None
        if not it:
            return {"state": "ok", "columns": []}

        def links(field, name, *more):
            return door.rows("Item Alternative", list(LINK), [[field, "=", name], *more], limit=LINKS_MAX, order_by="custom_match_factor desc")
        top = it.get("variant_of")
        own, back, above = together(lambda: links("item_code", item), lambda: links("alternative_item_code", item, ["two_way", "=", 1]),
                                    lambda: links("item_code", top) if top else [])
        factors = cmp.linked(item, own, back, above)
        if not factors:
            return {"state": "ok", "columns": []}
        names = sorted(factors)
        sold, shelf = together(lambda: self.items(door, names, *FOR_SALE), lambda: self.shelf(door, ctx["store"], names))
        here = {n: cmp.on_hand(shelf[n].get("actual_qty"), 0, shelf[n].get("reserved_stock")) for n in names if n in sold and n in shelf}
        near = cmp.closest({n: factors[n] for n, q in here.items() if q > 0}, here)[:CLOSEST]
        units = self.units(door, ctx["store"], near, shelf) if near else {}
        if units is not None:
            near = cmp.closest({n: factors[n] for n in near if units.get(n, 0) > 0}, units)
        near = near[:cmp.SHOWN_MAX - 1]
        if not near:
            return {"state": "ok", "columns": []}
        return {"state": "ok", "columns": self.columns(door, url, ctx, [sold[n] for n in near], units)}

    def api(self, verb: str, raw: bytes) -> tuple[int, dict]:
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return 400, {"state": "unknown", "why": UNKNOWN}
        try:
            site, door, url, ctx = self.opened(body)
            if verb == "open":
                return 200, {"state": "open", "at": site, "store": ctx["store"]}
            return 200, (self.find if verb == "find" else self.alternatives)(door, url, ctx, body)
        except _Answer as a:
            return a.code, a.body
        except TenantError as e:
            if e.code in (401, 403):
                return 200, {"state": "not_set_up", "why": REFUSED}
            return 503, {"state": "unavailable", "why": UNREACHABLE}

    # ── every call ──
    def csp(self) -> str:
        plain = "" if self.app or not self.url.startswith("http://") else f" {self.url}"
        return (f"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src https:{plain}; "
                "base-uri 'none'; form-action 'none'; frame-ancestors https: http://localhost:* http://*.localhost:*")

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        path = path.split("?", 1)[0]
        if method == "GET":
            if path == "/health":
                return _json(200, {"ok": 1})
            rest = path[len(PAGE) + 1:]
            if path.startswith(PAGE + "/") and rest in STATIC:
                fname, ctype = STATIC[rest]
                with open(os.path.join(HERE, fname), "rb") as f:
                    data = f.read()
                return 200, data, {"Content-Type": ctype, "Content-Security-Policy": self.csp(), "Referrer-Policy": "no-referrer",
                                   "X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"}
            return _json(404, {"error": "not found"})
        if method != "POST":
            return _json(404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        if path.rstrip("/") == PAGE and testcall.is_test(headers):
            return _json(*self.page_test(headers, raw))
        if path.startswith(PAGE + "/api/") and path[len(PAGE) + 5:] in API:
            return _json(*self.api(path[len(PAGE) + 5:], raw))
        return _json(404, {"error": "not found"})

    def page_test(self, headers, raw: bytes) -> tuple[int, dict]:
        """The site's test call to the page: checked with that page's secret, answered without reading anything."""
        site = shops.site_of(headers.get(shops.SITE_HEADER)) if self.app else self.site
        secrets, _, _ = self.retailer(site or "")
        stamp, sig = headers.get("X-iVendNext-Timestamp") or "", headers.get("X-iVendNext-Signature") or ""
        for s in secrets:
            want = base64.b64encode(hmac.new(s, f"{stamp}.".encode() + (raw or b""), hashlib.sha256).digest()).decode()
            if stamp and hmac.compare_digest(want, sig):
                return testcall.answer(SUB)
        return 401, {"error": "the signature does not match"}


def _json(code: int, body: dict) -> tuple[int, bytes, dict]:
    return code, json.dumps(body).encode(), {"Content-Type": "application/json", "Cache-Control": "no-store",
                                             "X-Content-Type-Options": "nosniff"}


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
    """One call, and one log line (the route, the status and the time; never the body, a session or a key)."""
    t0 = time.monotonic()
    code, body, hdrs = svc.handle(method, path, headers, raw)
    print(json.dumps({"route": path.split("?", 1)[0][:24], "status": code, "ms": int((time.monotonic() - t0) * 1000)}),
          flush=True)
    return code, body, hdrs


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 30

        def _answer(self, method: str):
            raw = None
            if method == "POST":
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(min(n, BODY_MAX))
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

        def log_message(self, fmt, *args):
            pass

    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


_KEPT: dict = {}


def lambda_handler(event, context=None):
    """As a function on CitiXsys hosting (app.json "runs": "function"): every call is the load balancer's."""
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
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_PAGE_SECRET"))):
        raise SystemExit("set IVN_SHOP_URL, IVN_SHOP_KEY and IVN_PAGE_SECRET (one retailer), or IVN_LIBRARY_APP with a store "
                         "(many retailers)")
    svc = Service(conf)
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": cmp.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
