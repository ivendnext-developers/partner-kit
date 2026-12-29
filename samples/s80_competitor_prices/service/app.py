#!/usr/bin/env python3
"""S80 — *Competitor prices*: the service behind the checker's page and the hourly pass that keeps the weekly
price index (standard library only).

    GET  /cpc/hh/ · /cpc/desk/       the page (iVendNext Handheld or Desk opens it with #ctx=<payload>.<signature>)
    GET  /cpc/<page>/page.js · page.css · ivn-kit.css · ivn-kit.js
    POST /cpc/api/open   {"ctx"}                                   → 200 {"t", "user", "mode", "stores", "competitors", …}
    POST /cpc/api/find   {"t", "store", "code" | "text"}           → 200 {"item": {…, "our_price"}} | {"items": […]}
    POST /cpc/api/save   {"t", "store", "competitor", "key", "item" | "scanned", "price", "promotion",
                          "not_stocked", "at"}                     → 200 {"state": "saved", "check": {…}} | refused
    GET  /health         200 {"ok": 1, "zones": …}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)
    a schedule ``pass`` (every hour): works out the checks someone else wrote, then the index of each week changed

**Who checks.** iVendNext Handheld opens *Competitor prices* under Apps (``handheld``) with the person signed in there
and the store they chose; Desk opens it as a Desk page (``desk``) with the signed-in user, who picks the store once.
The site signs the page's context with that page's own secret (``page_send_user``); ``/cpc/api/open`` checks it and
its expiry, then hands the page a session of its own, signed with the same secret and as long as a shift, so a round of
a competitor's store is never cut off. Every check is written under that person's name (*Checked by*). The page holds
no secret.

**Our price** is the till's own list price for the unit a tap rings, at the store's till profile, for its walk-in
customer, with no pricing rule and no price row written: ``ivendnext_mpos.api.v1.item_prices``. ⛔ The service never
writes a price: it reads Competitor, Item, POS Profile, Bin, System Settings and the tax set-up (TAX_READS) and writes only the app's own checks and index.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the app's user), IVN_HANDHELD_SECRET and IVN_DESK_SECRET
    (handed back at install as pp_cpc:sub:handheld and pp_cpc:sub:desk), PORT
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_cpc), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
CPC_PREFIX (default PP CPC; IVENDNEXT CPC for the library's app)

    python3 service/app.py service/.env.local      # then, once an hour:  python3 service/app.py --pass <env>

The door (``Tenant``), the context check and the page's session are S66's (``samples/s66_store_tasks/service/app.py``,
kit ``main`` 030ee948, 2026-12-19), which took them from S64 and S17: a defect here is a defect there; report it on the
kit's issues (``feedback/README.md``).
"""

from __future__ import annotations

import base64
import binascii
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
import cpc  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

PAGES = {"/cpc/hh": "handheld", "/cpc/desk": "desk"}       # extension_subscriptions[].key, by route
PAGE_KEYS = ("handheld", "desk")
STATIC = {"": ("page.html", "text/html; charset=utf-8"), "page.js": ("page.js", "text/javascript; charset=utf-8"),
          "page.css": ("page.css", "text/css; charset=utf-8"),
          "ivn-kit.css": ("ivn-kit.css", "text/css; charset=utf-8"),     # the kit's own files, copied beside the page
          "ivn-kit.js": ("ivn-kit.js", "text/javascript; charset=utf-8")}  # and pinned (kit/design/README.md §1)
API = ("open", "find", "save")
ITEM_PRICES = "ivendnext_mpos.api.v1.item_prices"
SCAN = "ivendnext_mpos.api.v1.scan_barcode"
TWICE = ("UniqueValidationError", "DuplicateEntryError")   # a check sent twice (its key), or an index row two passes made
LINK = ("LinkValidationError",)
SET_UP = ("PermissionError",)
READ_S = 6.0
CONTEXT_SKEW_S = 60
SESSION_S = 12 * 3600                # the page's own session: a shift, so checks kept on the device still go
SESSION_TAG = b"cpc-session|"        # what a session's signature covers besides its body: never a context's bytes
KEEP_S = 300                         # a store's till profile and its tax set-up, the competitor list
ZONE_KEEP_S = 3600
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (its own default)
SEARCH_MAX = 20
LOOK_BACK_H = 26                     # the pass works out the index of every week with a check changed this long ago
WORK_MAX = 200                       # checks someone else wrote, read at a time
WORK_ROUNDS = 10                     # … and at most this many times a pass: 2,000 an hour
BODY_MAX = 64 * 1024
CACHE_MAX = 2000
NOT_SET_UP = ("Competitor prices is not set up yet: no key from this site has reached the app. Ask whoever looks "
              "after iVendNext to press Connect again on the app.")
REFUSED = "The app may not read or write what it needs. Ask whoever looks after iVendNext to check the app's user."
LATE = "Your page ran out. Open Competitor prices again: your checks are kept on this device."
UNREACHABLE = "iVendNext did not answer. Tap Send again."
NO_STORE = "Pick your store first."
NO_COMPETITOR = "Pick the competitor first."
GONE_COMPETITOR = "This competitor is no longer on the list. Pick the competitor again."
NOT_FOUND = "No item with this code. Search for it by name, or type their price: the code is kept."
MODES = "custom_mpos_service_modes"     # a POS Profile's service modes
TAX_READS = ("Sales Taxes and Charges Template", "Item Tax Template", "Item Group", "Warehouse")
# what the service asks for of each record, by name, so nothing else of it leaves the site (an item's suppliers and customers'
# own codes, a warehouse's address and phone): (its fields, its table, the table's fields)
ITEM = (("item_name", "stock_uom", "sales_uom", "has_serial_no", "custom_is_weighted_item", "item_group", "valuation_rate"),
        "uoms", ("uom", "conversion_factor"))
OWN_TAX = ("item_tax_template", "tax_category", "valid_from", "minimum_net_rate", "maximum_net_rate", "custom_warehouse")
ASKED = {"Item": ((), "taxes", OWN_TAX), "Item Group": (("parent_item_group",), "taxes", OWN_TAX),
         "Warehouse": (("custom_item_tax_template",), "", ()),
         "Item Tax Template": (("company", "disabled"), "taxes", ("tax_type", "tax_rate", "not_applicable")),
         "Sales Taxes and Charges Template": ((), "taxes", ("charge_type", "account_head", "rate", "included_in_print_rate"))}
NO_TAX_READ = "the app may not read your taxes yet: update it in the App library"
NOT_FOUND_KEPT = "No item with this code in iVendNext: the check is kept with the code, for head office."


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

    def doc(self, doctype: str, name: str) -> dict:
        return self._data("GET", f"{doctype}/{name}")

    def rows(self, doctype: str, fields: list, filters: list, limit: int = 500, order_by: str = "",
             group_by: str = "", or_filters: list | None = None) -> list:
        q = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if order_by:
            q["order_by"] = order_by
        if group_by:
            q["group_by"] = group_by
        if or_filters:
            q["or_filters"] = or_filters
        return [r for r in self._data("GET", doctype, query=q, kind=list) if isinstance(r, dict)]

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body)

    def method(self, name: str, body: dict):
        """A whitelisted name (``ivendnext_mpos.api.v1.<name>``), POSTed: its ``message``."""
        got = self._open("POST", f"{self.base}/api/method/{name}", json.dumps(body).encode(), name.rsplit(".", 1)[-1])
        return got.get("message") if isinstance(got, dict) else None


def tenant_of(url: str, key: str) -> Tenant:
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def user_key(record: dict | None) -> str | None:
    secrets = (record or {}).get("secrets") or {}
    users = sorted(k for k in secrets if k.startswith("user:"))
    return secrets[users[0]] if users else None


def _host(url: str) -> str:
    return (urllib.parse.urlsplit(url).netloc or "").lower()


def zone_of(name: str):
    for n in (name, SITE_DEFAULT_ZONE):
        try:
            return zoneinfo.ZoneInfo(n)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError, TypeError):
            continue
    return datetime.timezone.utc


def zones_ok() -> bool:
    try:
        zoneinfo.ZoneInfo("America/New_York")
        return True
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return False


# ── the site's context, and the page's own session (S66's) ──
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


def make_session(secret: str, site: str, user: str, mode: str, store: str, now: float) -> str:
    body = _b64(json.dumps({"s": site, "u": user, "m": mode, "w": store, "x": int(now) + SESSION_S},
                           separators=(",", ":")).encode())
    return body + "." + _b64(hmac.new(secret.encode(), SESSION_TAG + body.encode(), hashlib.sha256).digest())


def session_claims(token) -> dict | None:
    """What a session says (its site and page), read BEFORE its signature is checked, only to find the secret."""
    if not isinstance(token, str) or token.count(".") != 1 or len(token) > 2048:
        return None
    try:
        claims = json.loads(_unb64(token.split(".")[0]))
    except (binascii.Error, ValueError):
        return None
    ok = isinstance(claims, dict) and all(isinstance(claims.get(k), str) for k in ("s", "u", "m", "w"))
    return claims if ok and claims["m"] in PAGE_KEYS and isinstance(claims.get("x"), int) else None


def session_holds(token: str, secret: str) -> bool:
    body, _, sig = token.partition(".")
    try:
        got = _unb64(sig)
    except (binascii.Error, ValueError):
        return False
    return hmac.compare_digest(hmac.new(secret.encode(), SESSION_TAG + body.encode(), hashlib.sha256).digest(), got)


class _Answer(Exception):
    def __init__(self, code: int, body: dict):
        super().__init__(code)
        self.code, self.body = code, body


def _refused(why: str, **more) -> dict:
    return dict({"state": "refused", "why": why}, **more)


CHECK_OUT = ("name", "item", "item_name", "scanned", "unit", "their_price", "our_price", "currency", "gap", "item_index",
             "their_promotion", "not_stocked", "in_index", "note")


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("CPC_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but CPC_PREFIX is not (IVENDNEXT CPC for the App library's app)")
        cpc.use_prefix(prefix or "PP CPC")
        self.tenants, self.now, self.clock = tenants, now, clock
        if self.app:
            self.store = store or shops.open_store(conf)
        else:
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_HANDHELD_SECRET", "IVN_DESK_SECRET"])
            self.site = _host(one["IVN_SHOP_URL"])
            self.secrets = {"handheld": one["IVN_HANDHELD_SECRET"], "desk": one["IVN_DESK_SECRET"]}
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])
        self._kept_: dict = {}
        self._lock = threading.Lock()

    # ── which retailer ──
    def retailer(self, site: str, sub: str) -> tuple[list[bytes], object | None]:
        """(the secrets ``sub``'s page may be signed with, newest first, the retailer's door: None until it handed over
        its user's key). A site the service does not know has no secrets."""
        if not self.app:
            secret = self.secrets.get(sub) or ""          # ⛔ an unset secret signs nothing: never an empty key
            return ([secret.encode()] if secret else [], self.tenant) if site == self.site else ([], None)
        record = self.store.get(site) if shops.site_of(site) else None
        key = user_key(record)
        return shops.secrets_for(record, f"{self.app}:sub:{sub}"), (self.tenants(record["url"], key) if key else None)

    def sites(self) -> list[str]:
        return self.store.sites() if self.app else [self.site]

    def _kept(self, key, most: float):
        kept = self._kept_.get(key)
        return kept[1] if kept and self.clock() - kept[0] < most else None

    def _keep(self, key, value):
        with self._lock:
            if len(self._kept_) >= CACHE_MAX:
                self._kept_.clear()
            self._kept_[key] = (self.clock(), value)

    def site_now(self, door, site: str) -> datetime.datetime:
        """The site's own date and time, from its time zone (System Settings, which the app's role may read)."""
        zone = self._kept(("zone", site), ZONE_KEEP_S)
        if zone is None:
            name = (door.doc("System Settings", "System Settings") or {}).get("time_zone") or SITE_DEFAULT_ZONE
            zone = zone_of(name)
            self._keep(("zone", site), zone)
        return datetime.datetime.fromtimestamp(self.now(), zone)

    # ── opening the page ──
    def open(self, body: dict) -> dict:
        ctx, now = body.get("ctx"), self.now()
        found, late = None, False
        for sub in PAGE_KEYS:
            for site in self.sites():
                secrets, door = self.retailer(site, sub)
                for secret in secrets:
                    payload, why = read_context(ctx, secret.decode(), now)
                    late = late or why == "late"
                    if payload:
                        found = (site, sub, secret.decode(), door, payload)
                        break
                if found:
                    break
            if found:
                break
        if not found:
            raise _Answer(200, {"state": "late" if late else "unknown"})
        site, mode, secret, door, payload = found
        user = payload.get("user")
        if not isinstance(user, str) or not user or user == "Guest":
            raise _Answer(200, {"state": "no_user"})
        if door is None:
            raise _Answer(200, {"state": "not_set_up", "why": NOT_SET_UP})
        store = payload.get("store") if mode == "handheld" and isinstance(payload.get("store"), str) else ""
        out = {"state": "open", "t": make_session(secret, site, user, mode, store, now), "user": user, "mode": mode,
               "lang": payload.get("lang") or "en", "theme": payload.get("theme"),
               "today": self.site_now(door, site).date().isoformat(), "competitors": self.competitors(door, site)}
        if store:
            out["store"], out["stores"] = store, [store]     # the store the person chose on iVendNext Handheld
        else:
            out["stores"] = sorted(self.profiles(door, site))
        return out

    def session(self, body: dict) -> tuple[str, str, str, str, object]:
        """(site, user, page, the Handheld's store or "", door) of a call's own session, checked; else the page is told
        what to do."""
        token = body.get("t")
        claims = session_claims(token)
        if not claims:
            raise _Answer(200, {"state": "late", "why": LATE})
        secrets, door = self.retailer(claims["s"], claims["m"])
        if not any(session_holds(token, s.decode()) for s in secrets):
            raise _Answer(200, {"state": "late", "why": LATE})
        if self.now() > claims["x"]:
            raise _Answer(200, {"state": "late", "why": LATE})
        if door is None:
            raise _Answer(200, {"state": "not_set_up", "why": NOT_SET_UP})
        return claims["s"], claims["u"], claims["m"], claims["w"], door

    # ── reads ──
    def competitors(self, door, site: str) -> list[str]:
        kept = self._kept(("competitors", site), 60)
        if kept is None:
            kept = sorted(r["name"] for r in door.rows(cpc.COMPETITOR, ["name"], [], limit=500)
                          if isinstance(r.get("name"), str))
            self._keep(("competitors", site), kept)
        return kept

    def stores(self, door, site: str) -> dict:
        """{store: its till profile, and how its till profiles tax a sale}: each warehouse an enabled POS Profile sells from
        (S72's rule: a store is such a warehouse), the first profile by name where a store has several (they share the
        store's price list). A tax: (company, its tax template, the tax categories a sale there can have)."""
        kept = self._kept(("stores", site), KEEP_S)
        if kept is None:
            rows = door.rows("POS Profile", ["name", "warehouse", "company", "taxes_and_charges", "tax_category"],
                             [["disabled", "=", 0]], limit=2000, order_by="name asc")
            modes: dict = {}
            try:                                      # eat in, take away: a mode may have a tax category of its own
                for r in door.rows("POS Profile", ["name", f"{MODES}.tax_category as line_tax_category"], [["disabled", "=", 0]], limit=5000):
                    modes.setdefault(r["name"], set()).add(r.get("line_tax_category") or "")
            except TenantError as e:
                if e.code != 417:                     # a site whose till has no service modes
                    raise
            kept = {}
            for r in rows:
                if isinstance(r.get("warehouse"), str) and r["warehouse"]:
                    own = r.get("tax_category") or ""
                    kept.setdefault(r["warehouse"], (r["name"], set()))[1].add(
                        (r.get("company") or "", r.get("taxes_and_charges") or "", frozenset({own} | (modes.get(r["name"], set()) - {""}))))
            self._keep(("stores", site), kept)
        return kept

    def profiles(self, door, site: str) -> dict:
        """{store: its till profile}."""
        return {store: name for store, (name, _) in self.stores(door, site).items()}

    @staticmethod
    def record(door, doctype: str, name: str, fields: tuple, table: str = "", columns: tuple = (), every: bool = False) -> dict | None:
        """``name``'s ``fields``, and its ``table``'s rows with ``columns``, each asked for by name; None when there is none.
        A site can leave a field the role may not read out of its answer without a word: with ``every``, that is a refusal."""
        got = door.rows(doctype, ["name", *fields, *(f"{table}.{c} as line_{c}" for c in ("idx", *columns) if table)], [["name", "=", name]])
        if not got:
            return None
        if every and not {*fields, *(f"line_{c}" for c in ("idx", *columns) if table)} <= set(got[0]):
            raise TenantError(f"GET {doctype} -> a field left out", 403, "PermissionError")
        lines = sorted((r for r in got if r.get("line_idx")), key=lambda r: r["line_idx"])     # a record with no line comes once
        return dict({f: got[0].get(f) for f in ("name", *fields)}, **({table: [{c: r.get(f"line_{c}") for c in columns} for r in lines]} if table else {}))

    def _tax_doc(self, door, site: str, doctype: str, name: str) -> dict:
        """One record of the retailer's tax set-up, kept a few minutes."""
        kept = self._kept((doctype, site, name), KEEP_S)
        if kept is None:
            try:
                kept = self.record(door, doctype, name, *ASKED[doctype], every=True)
            except TenantError as e:
                if e.code in (403, 417):
                    raise cpc.Unread(NO_TAX_READ) from None
                raise
            if kept is None:
                raise cpc.Unread(f"{name} is not there any more")
            self._keep((doctype, site, name), kept)
        return kept

    def heads(self, door, site: str, company: str) -> list:
        """The rows of the company's own tax template for a till profile that names none: a Tax Rule may still bring one. When
        none of the company's templates puts a tax in the price, whichever comes adds nothing to take out; else ``Unread``."""
        kept = self._kept(("in the price", site, company), KEEP_S)
        if kept is None:
            try:
                kept = door.rows("Sales Taxes and Charges Template", ["name"], [["company", "=", company], ["disabled", "=", 0],
                                 ["Sales Taxes and Charges", "included_in_print_rate", "=", 1]], limit=1)
            except TenantError as e:
                if e.code in (403, 417):
                    raise cpc.Unread(NO_TAX_READ) from None
                raise
            self._keep(("in the price", site, company), kept)
        if kept:
            raise cpc.Unread("the store's till profile names no tax template")
        return []

    def tax(self, door, site: str, store: str, item: dict, price: float, day: str = "") -> float:
        """The percent of tax in ``price`` at the store on ``day`` (else today), read as its till picks it (``cpc.tax_in``),
        else ``Unread``."""
        tills = self.stores(door, site).get(store, ("", ()))[1]
        ladder, group = [self._tax_doc(door, site, "Item", item["name"])["taxes"]], item.get("item_group")
        while group and len(ladder) < 20:
            g = self._tax_doc(door, site, "Item Group", group)
            ladder.append(g["taxes"])
            group = g.get("parent_item_group")
        fallback = self._tax_doc(door, site, "Warehouse", store).get("custom_item_tax_template")
        templates = {}
        for name in {r.get("item_tax_template") for rows in ladder for r in rows} | {fallback}:
            t = self._tax_doc(door, site, "Item Tax Template", name) if name else {}
            if name and (name == fallback or not int(t.get("disabled") or 0)):
                templates[name] = {"company": t.get("company"), "taxes": {
                    r["tax_type"]: 0 if int(r.get("not_applicable") or 0) else cpc.num(r.get("tax_rate")) for r in t["taxes"]}}
        day, found = day or self.site_now(door, site).date().isoformat(), set()
        for company, head, categories in tills:
            rows = self._tax_doc(door, site, "Sales Taxes and Charges Template", head)["taxes"] if head else self.heads(door, site, company)
            found.add(cpc.tax_in(price, {"company": company, "store": store, "categories": categories, "rows": rows,
                                         "fallback": fallback}, ladder, templates, day))
        if len(found) != 1:
            raise cpc.Unread("the store's tills are taxed differently" if found else "the store has no till profile")
        return found.pop()

    def margins(self, door, site: str, store: str, item: dict, ours: float, theirs: float, day: str = "") -> tuple[tuple, str]:
        """(the tax in our price and in theirs, what the check says of it). Their price carries the tax ours does."""
        try:
            taxes = tuple(self.tax(door, site, store, item, p, day) if p > 0 else 0.0 for p in (ours, theirs))
        except cpc.Unread as e:
            return (None, None), f"{cpc.NO_MARGIN}: {e}."
        top = max(taxes)
        return taxes, f"The margins are without the {top:g}% tax in the price." if top and len({t for t in taxes if t}) == 1 else ""

    def item(self, door, code: str, units: dict | None = None) -> dict | None:
        """The item a scanned code names (a barcode, a serial number or a batch: the site's own lookup; else the code as an
        item code, which a name search's pick sends), else None."""
        hit = door.method(SCAN, {"search_value": code}) or {}
        name = (hit.get("item_code") if isinstance(hit, dict) else None) or code   # the lookup reads no item code: try it as one
        if units is not None and isinstance(hit, dict) and isinstance(hit.get("uom"), str):
            units["scanned"] = hit["uom"]         # a barcode of its own unit (a 6-pack's code on the item)
        return self.record(door, "Item", name, *ITEM)

    def our(self, door, site: str, store: str, item: dict) -> dict:
        """Our side of a check for one item at one store: the till's own list price for the unit a tap rings, the price
        list and currency, the unit, and our cost there (the store's stock valuation, else the item's)."""
        unit, factor = cpc.unit_of(item)
        profile = self.profiles(door, site).get(store)
        out = {"item": item["name"], "item_name": (item.get("item_name") or item["name"])[:140], "unit": unit,
               "our_price": 0.0, "price_list": None, "currency": None, "cost_unit": 0.0, "factor": factor,
               "note": cpc.NO_TILL if not profile else ""}
        if profile:
            got = door.method(ITEM_PRICES, {"pos_profile": profile, "items": [item["name"]]}) or {}
            row = next((r for r in got.get("items") or [] if r.get("item_code") == item["name"]), {})
            out.update(our_price=round(cpc.num(row.get("price_list_rate")), 4), price_list=got.get("price_list"),
                       currency=got.get("currency"))
            if out["our_price"] <= 0:
                out["note"] = cpc.NO_PRICE
        bins = door.rows("Bin", ["valuation_rate"], [["item_code", "=", item["name"]], ["warehouse", "=", store]], limit=1)
        out["cost_unit"] = cpc.num((bins[0] if bins else {}).get("valuation_rate")) or cpc.num(item.get("valuation_rate"))
        return out

    def find(self, door, site: str, store: str, body: dict) -> dict:
        if not store:
            return _refused(NO_STORE)
        code, text = cpc.scan_text(body.get("code")), cpc.scan_text(body.get("text"))
        if code:
            units: dict = {}
            item = self.item(door, code, units)
            if item is None:
                return {"state": "not_found", "why": NOT_FOUND, "scanned": code}
            o = self.our(door, site, store, item)
            out = {k: o[k] for k in ("item", "item_name", "unit", "our_price", "currency", "note")}
            if units.get("scanned") and units["scanned"] != o["unit"]:
                out["scanned_unit"] = units["scanned"]     # the page says: type their price for one of ours
            return {"state": "ok", "item": out}
        if not text:
            return _refused("Scan the item, or type its name.")
        like = f"%{text}%"
        rows = door.rows("Item", ["name", "item_name"], [["disabled", "=", 0], ["is_sales_item", "=", 1],
                                                        ["has_variants", "=", 0]], limit=SEARCH_MAX,
                         or_filters=[["item_name", "like", like], ["name", "like", like]], order_by="item_name asc")
        return {"state": "ok", "items": [{"item": r["name"], "item_name": r.get("item_name") or r["name"]} for r in rows]}

    # ── writes ──
    def figures(self, door, site: str, store: str, item: dict | None, check: dict, scanned: str = "") -> dict:
        """What the service writes on a check when it works it out (never a price of ours: ``our_price`` is the till's).
        ``scanned``: the unit of the code the item was found by, when the page could not say which unit to price (no signal, or
        a row a partner wrote)."""
        promo, none = bool(int(check.get("their_promotion") or 0)), bool(int(check.get("not_stocked") or 0))
        if item is None:
            return dict(cpc.work_out(check.get("their_price"), 0, 0, 1, promotion=promo, not_stocked=none),
                        no_price=0, note=NOT_FOUND_KEPT, worked_out=1)
        o = self.our(door, site, store, item)
        other = bool(scanned and scanned != o["unit"] and not none)
        kept_in = self._kept(("cost currency", site, store), KEEP_S)
        apart = o["cost_unit"] > 0 and kept_in and o["currency"] and kept_in != o["currency"]
        if apart:                                    # a cost in another currency than the prices beside it is not shown
            o["cost_unit"] = 0.0
        taxes, says = (None, None), ""
        if other:                                    # their price is for the unit on the code, ours for the one a tap rings
            says = cpc.OTHER_UNIT.format(scanned, o["unit"])
        elif apart:
            says = f"{cpc.NO_MARGIN}: {cpc.OTHER_CURRENCY.format(o['currency'], kept_in)}."
        elif o["cost_unit"] > 0:                     # with no cost there is no margin to speak of
            taxes, says = self.margins(door, site, store, item, o["our_price"], 0.0 if none else cpc.num(check.get("their_price")))
        f = cpc.work_out(check.get("their_price"), o["our_price"], o["cost_unit"], o["factor"], promotion=promo,
                         not_stocked=none, taxes=taxes, other_unit=other)
        f.update(item=o["item"], item_name=o["item_name"], unit=o["unit"], price_list=o["price_list"],
                 currency=o["currency"], note=" ".join(x for x in (o["note"], says) if x), worked_out=1)
        return f

    def cost_apart(self, site: str, rec: dict) -> bool:
        """Whether a check just kept has a cost in another currency than its till sells in, which only the site's answer says
        (the app may not read a company: the site fills the check's own *Currency of the cost*). Kept for the store's next checks,
        whose ``figures`` then leave the cost and the margins out at once."""
        kept_in, sold_in = rec.get("cost_currency"), rec.get("currency")
        if kept_in:
            self._keep(("cost currency", site, rec.get("store")), kept_in)
        return bool(kept_in and sold_in and kept_in != sold_in and cpc.num(rec.get("cost")) > 0)

    def settle(self, door, rec: dict) -> bool:
        """Keep only the newest of the week's checks of this item at this store against this competitor in the index;
        whether ``rec`` is the one. Each save settles it, so two checkers at once settle on the same one."""
        if not rec.get("item"):
            if int(rec.get("in_index") or 0):
                door.update(cpc.CHECK, rec["name"], {"in_index": 0})
            return False
        same = door.rows(cpc.CHECK, ["name", "checked_at", "in_index", "our_price", "their_price", "item_index"],
                         [["week", "=", rec["week"]], ["store", "=", rec["store"]], ["competitor", "=", rec["competitor"]],
                          ["item", "=", rec["item"]]], limit=500)
        keep = cpc.newest(same + ([] if any(r.get("name") == rec["name"] for r in same) else [rec]))
        for r in same:
            want = int(r.get("name") == keep)
            if int(r.get("in_index") or 0) != want:
                door.update(cpc.CHECK, r["name"], {"in_index": want})
        return keep == rec["name"]

    def save(self, door, site: str, user: str, store: str, body: dict) -> dict:
        if not store:
            return _refused(NO_STORE)
        comp = body.get("competitor")
        if not isinstance(comp, str) or not comp:
            return _refused(NO_COMPETITOR)
        key = body.get("key")
        if not isinstance(key, str) or not 8 <= len(key) <= 64 or not key.replace("-", "").isalnum():
            return _refused("Open Competitor prices again, then save this check again.")
        none = bool(body.get("not_stocked"))
        try:
            theirs = 0.0 if none else cpc.their_price(body.get("price"))
        except cpc.Refusal as e:
            return _refused(str(e))
        code = cpc.scan_text(body.get("item")) or ""
        scanned = cpc.scan_text(body.get("scanned")) or ""
        item = self.record(door, "Item", code, *ITEM) if code else None
        units: dict = {}
        if item is None and (scanned or code):
            item = self.item(door, scanned or code, units)
        now = self.site_now(door, site)
        at, own = cpc.checked_at(body.get("at"), now)
        check = {"store": store, "competitor": comp, "scanned": scanned or code, "their_price": theirs,
                 "their_promotion": int(bool(body.get("promotion"))), "not_stocked": int(none), "source": cpc.IN_STORE,
                 "checked_by": user, "checked_at": at.strftime("%Y-%m-%d %H:%M:%S"), "client_key": key,
                 "week": cpc.week_of(at.date()).isoformat(), "in_index": 1}

        def figures() -> dict:
            f = self.figures(door, site, store, item, check, units.get("scanned") or "")
            if own and at.date() < now.date() and item is not None:
                f["note"] = " ".join(x for x in (f.get("note"), cpc.LATE_PRICE) if x)
            return f
        check.update(figures())
        check["in_index"] = int(bool(check.get("item")))
        try:
            rec = door.insert(cpc.CHECK, check)
        except TenantError as e:
            if e.kind in TWICE:                       # sent before (its answer lost), or twice at once: kept once
                again = door.rows(cpc.CHECK, list(CHECK_OUT) + ["week", "store", "competitor", "checked_at"],
                                  [["client_key", "=", key]], limit=1)
                if again:
                    again[0]["in_index"] = int(self.settle(door, again[0]))   # the first save may have stopped before it
                    return {"state": "saved", "check": {k: again[0].get(k) for k in CHECK_OUT}}
            if e.kind in LINK:
                return _refused(GONE_COMPETITOR)
            raise
        if self.cost_apart(site, rec):
            rec = door.update(cpc.CHECK, rec["name"], figures())
        rec["in_index"] = int(self.settle(door, rec))
        return {"state": "saved", "check": {k: rec.get(k) for k in CHECK_OUT}}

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
            site, user, mode, hh_store, door = self.session(body)
            store = hh_store or (body.get("store") if isinstance(body.get("store"), str) else "")
            if mode == "desk" and store and store not in self.profiles(door, site):
                return 200, _refused(NO_STORE)
            if verb == "find":
                return 200, self.find(door, site, store, body)
            return 200, self.save(door, site, user, store, body)
        except _Answer as a:
            return a.code, a.body
        except TenantError as e:
            if e.kind in SET_UP or e.code in (401, 403):
                return 200, {"state": "not_set_up", "why": REFUSED}
            return 503, {"state": "unavailable", "why": UNREACHABLE}

    # ── the hourly pass ──
    def work_out_others(self, door, site: str) -> int:
        """Checks someone else wrote (a partner's online prices, over the record API): worked out as the page's are."""
        rows = door.rows(cpc.CHECK, ["name", "store", "competitor", "item", "scanned", "their_price", "their_promotion",
                                     "not_stocked", "checked_at", "modified"], [["worked_out", "=", 0]], limit=WORK_MAX,
                         order_by="creation asc")
        done = 0
        for r in rows:
            units: dict = {}
            item = self.item(door, r["scanned"], units) if r.get("scanned") else None
            if r.get("item") and (item is None or item["name"] != r["item"]):        # the item named wins; a code of another item says no unit
                item, units = self.record(door, "Item", r["item"], *ITEM), {}
            stamp = str(r.get("checked_at") or "")[:19]
            day = (datetime.date.fromisoformat(stamp[:10]) if len(stamp) >= 10 else self.site_now(door, site).date())
            f = self.figures(door, site, r.get("store") or "", item, r, units.get("scanned") or "")
            f.update(week=cpc.week_of(day).isoformat(), in_index=int(bool(f.get("item"))), modified=r["modified"])
            try:
                rec = door.update(cpc.CHECK, r["name"], f)
                if self.cost_apart(site, rec):
                    rec = door.update(cpc.CHECK, r["name"], self.figures(door, site, r.get("store") or "", item, r, units.get("scanned") or ""))
            except TenantError as e:
                if e.kind == "TimestampMismatchError":     # changed meanwhile: the next pass works it out
                    continue
                raise
            self.settle(door, rec)
            done += 1
        return done

    def work_out_margins(self, door, site: str) -> int:
        """Checks of a version before 0.2, whose margins counted the tax in the price, and those saved since then before the
        site gave the app its tax reads: their margins worked out again from
        the prices and cost they keep, with the tax of the day they arrived. A site not updated yet has no *Margin worked out* to ask by (417): left alone."""
        try:
            rows = door.rows(cpc.CHECK, ["name", "store", "item", "our_price", "their_price", "cost", "note", "creation", "modified"],
                             [["margin_known", "=", 0], ["cost", ">", 0]], limit=WORK_MAX, order_by="creation asc",
                             or_filters=[["our_margin", "!=", 0], ["margin_at_theirs", "!=", 0], ["note", "like", f"%{NO_TAX_READ}%"]])
        except TenantError as e:
            if e.code == 417:
                return 0
            raise
        for r in rows:
            item = self.record(door, "Item", r["item"], *ITEM)
            (ours, theirs), says = self.margins(door, site, r["store"], item, cpc.num(r["our_price"]), cpc.num(r["their_price"]),
                                                  str(r.get("creation") or "")[:10]) \
                if item else ((None, None), f"{cpc.NO_MARGIN}: the item is not there any more.")
            if NO_TAX_READ in says:                               # still refused: every one would be, each hour
                return 0
            noted = (r.get("note") or "").replace(f"{cpc.NO_MARGIN}: {NO_TAX_READ}.", "").strip()
            f = cpc.work_out(r["their_price"], r["our_price"], r["cost"], 1, promotion=False, not_stocked=False, taxes=(ours, theirs))
            try:
                rec = door.update(cpc.CHECK, r["name"], {"our_margin": f["our_margin"] or 0, "margin_at_theirs": f["margin_at_theirs"] or 0,
                                                         "margin_known": f["margin_known"], "modified": r["modified"],
                                                         "note": " ".join(x for x in (noted, says) if x)})
                if self.cost_apart(site, rec):
                    says = f"{cpc.NO_MARGIN}: {cpc.OTHER_CURRENCY.format(rec['currency'], rec['cost_currency'])}."
                    door.update(cpc.CHECK, r["name"], {"our_margin": 0, "margin_at_theirs": 0, "margin_known": 0, "cost": 0,
                                                       "note": " ".join(x for x in (noted, says) if x)})
            except TenantError as e:
                if e.kind != "TimestampMismatchError":
                    raise
        return len(rows)

    def weeks(self, door, site: str) -> list[str]:
        since = (self.site_now(door, site) - datetime.timedelta(hours=LOOK_BACK_H)).strftime("%Y-%m-%d %H:%M:%S")
        rows = door.rows(cpc.CHECK, ["week"], [["modified", ">=", since]], limit=500, group_by="week")
        return sorted({str(r["week"])[:10] for r in rows if r.get("week")})

    def index_week(self, door, week: str) -> int:
        """The week's index rows from its checks in the index (one grouped read), each written only when its figures
        changed; a row whose checks are all gone is set to nothing."""
        fields = ["store", "competitor", "currency"] + [f"sum({k}) as n_{k}" for k in cpc.SUMS]
        grouped = door.rows(cpc.CHECK, fields, [["week", "=", week], ["in_index", "=", 1]], limit=5000,
                            group_by="store, competitor, currency", order_by="store asc")
        new = cpc.index_rows(week, [dict(g, **{k: g.get(f"n_{k}") for k in cpc.SUMS}) for g in grouped])
        kept = {r["name"]: r for r in door.rows(cpc.INDEX, ["name"] + list(cpc.FIGURES), [["week", "=", week]], limit=5000)}
        wrote = 0
        for key, row in new.items():
            if key not in kept:
                try:
                    door.insert(cpc.INDEX, row)
                except TenantError as e:
                    if e.kind not in TWICE:
                        raise
                wrote += 1
            elif cpc.changed(kept[key], row):
                door.update(cpc.INDEX, key, {k: row[k] for k in cpc.FIGURES})
                wrote += 1
        for key, row in kept.items():
            if key not in new and any(cpc.num(row.get(k)) for k in cpc.FIGURES):
                door.update(cpc.INDEX, key, {k: 0 for k in cpc.FIGURES})
                wrote += 1
        return wrote

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        claimed, end = function.Claimed(self.store, seconds) if self.app else None, self.clock() + seconds * 0.8   # the rest is for the indexes
        for site in (claimed.sites() if claimed else [self.site]):
            try:
                _, door = self.retailer(site, "handheld")
                if door is None:
                    out[site] = {"state": "not_set_up"}
                    continue
                worked, rounds = 0, 0
                while rounds < WORK_ROUNDS and self.clock() < end:            # a partner's feed of a whole catalogue: WORK_MAX at a time
                    n = self.work_out_others(door, site)
                    worked, rounds = worked + n, rounds + 1
                    if n < WORK_MAX:
                        break
                weeks = self.weeks(door, site)
                out[site] = {"worked_out": worked, "weeks": len(weeks), "index_rows": sum(self.index_week(door, w) for w in weeks),
                             "margins_again": 0}
                for _ in range(WORK_ROUNDS):               # after the index: an old check that will not save holds nothing up
                    n = self.work_out_margins(door, site)
                    out[site]["margins_again"] += n
                    if n < WORK_MAX or self.clock() > end:
                        break
            except TenantError as e:
                out[site] = {"error": str(e)}
            finally:
                if claimed:
                    claimed.release(site)
        print(json.dumps({"pass": out}), flush=True)
        return out

    # ── every call ──
    def csp(self) -> str:
        return ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; "
                "base-uri 'none'; form-action 'none'; frame-ancestors https: http://localhost:* http://*.localhost:*")

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        path = path.split("?", 1)[0]
        if method == "GET":
            if path == "/health":
                return _json(200, {"ok": 1, "zones": zones_ok()})
            for prefix in PAGES:
                if path == prefix or path.startswith(prefix + "/"):
                    rest = path[len(prefix):].lstrip("/")
                    if rest in STATIC:
                        fname, ctype = STATIC[rest]
                        with open(os.path.join(HERE, fname), "rb") as f:
                            data = f.read()
                        return 200, data, {"Content-Type": ctype, "Content-Security-Policy": self.csp(),
                                           "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
                                           "Cache-Control": "no-cache"}
            return _json(404, {"error": "not found"})
        if method != "POST":
            return _json(404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        page = PAGES.get(path.rstrip("/"))
        if page and testcall.is_test(headers):
            return _json(*self.page_test(page, headers, raw))
        if path.startswith("/cpc/api/") and path[len("/cpc/api/"):] in API:
            return _json(*self.api(path[len("/cpc/api/"):], raw))
        return _json(404, {"error": "not found"})

    def page_test(self, page: str, headers, raw: bytes) -> tuple[int, dict]:
        """The site's test call to a page: checked with that page's secret, answered without reading anything."""
        site = shops.site_of(headers.get(shops.SITE_HEADER)) if self.app else self.site
        secrets, _ = self.retailer(site or "", page)
        stamp, sig = headers.get("X-iVendNext-Timestamp") or "", headers.get("X-iVendNext-Signature") or ""
        for s in secrets:
            want = base64.b64encode(hmac.new(s, f"{stamp}.".encode() + (raw or b""), hashlib.sha256).digest()).decode()
            if stamp and hmac.compare_digest(want, sig):
                return testcall.answer(page)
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
    one = ("IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_HANDHELD_SECRET", "IVN_DESK_SECRET")
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in one)):
        raise SystemExit("set IVN_SHOP_URL, IVN_SHOP_KEY, IVN_HANDHELD_SECRET and IVN_DESK_SECRET (one retailer), or "
                         "IVN_LIBRARY_APP with a store (many retailers)")
    svc = Service(conf)
    if once:                                          # one pass, as the hosting's schedule runs it
        svc.pass_all()
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": cpc.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
