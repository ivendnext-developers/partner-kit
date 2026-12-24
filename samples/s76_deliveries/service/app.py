#!/usr/bin/env python3
"""S76 — *Customer deliveries*: the service behind the till's **Delivery slot** key and the drivers' *Today's deliveries*
page (standard library only).

    GET  /dlv/slot/                     the till's page (a sheet over the sale, with #ctx=<payload>.<signature>)
    GET  /dlv/slot/slot.js · slot.css · ivn-kit.css · ivn-kit.js
    POST /dlv/api/slot-days {"ctx", "at", "tz", "from"}      → 200 {"days": […]}: the days the store can still take
    POST /dlv/api/slot-book {"ctx", "at", "tz", "day", "window"} → 200 {"state": "held"} | refused
    a schedule ``pass`` (every 15 minutes)                   each slot tied to its sale; the ones to look at
    GET  /dlv/today/                    the driver's page (framed at /delivery, or in Desk, with #ctx=<payload>.<signature>)
    GET  /dlv/today/page.js · page.css · ivn-kit.css · ivn-kit.js
    POST /dlv/api/open      {"ctx"}                          → 200 {"t", "user", "driver", "today", …}
    POST /dlv/api/stops     {"t"}                            → 200 {"stops": […]}: the driver's own, today's
    POST /dlv/api/record    {"t", "stop", "outcome", …}      → 200 {"stop"} | refused
    GET  /health            200 {"ok": 1, "zones": …}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

**The slot at the till.** The till signs the page's context with that page's own secret: the store, the sale's reference and
its lines (no price), for fifteen minutes. A tap writes a *Slot* at once (*Held*, two hours), counts the lower numbers of
that window and day, and answers the till (``page.submit``) with a message and the sale detail *Booked delivery*, which the
cashier confirms. If the till does not take the answer, the slot is freed.

**The pass** (``slots.settle``, ``slots.look``) reads the sales with a delivery or a slot that changed in the last two hours,
the slots due today and tomorrow with their sales, and once a night every one still to come. It never sees a customer's
name, phone or address: a slot is made without its sale, then the sale is set with ``save``, which answers only what
failed, and the site itself fetches the rest onto the slot.

**Who records.** The retailer's site opens the driver's page for the roles its manifest names and signs its
context with the page's own secret, with the signed-in user in it (``page_send_user``). ``/dlv/api/open`` checks that
signature and its expiry, finds the *Driver* whose ``user`` is that user, and hands the page a session of its own (twelve
hours, a shift). The page lists only that driver's own submitted trips of the site's today, and a proof is kept only
for a stop of one of them, under that user's name. The page holds no secret.

**What it writes** (as the app's own user, through the record API): the slots; and one *Proof* per stop (the app's own
record) with its refused lines, its signature and photo as private files attached to it, and its workflow step (*Delivered*,
or *To book back*). A step is two writes: the mark its condition reads, then the step. It never changes a sale, a delivery
note or a trip, and moves no stock: the store books a return from the delivery note in Desk and takes *Booked back* on the
proof.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the app's user), IVN_TODAY_SECRET and IVN_SLOT_SECRET (handed
    back at install as pp_dlv:sub:today and pp_dlv:sub:slot), PORT
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_dlv), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
DLV_PREFIX (default PP DLV; IVENDNEXT DLV for the library's app)

    python3 service/app.py service/.env.local
    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``), the context check, the page's session and its photo are S66's
(``samples/s66_store_tasks/service/app.py``), kit ``main`` ``ff827fa1``; ``opened`` is S86's, the pass S73's: a defect here is
a defect there.
"""

from __future__ import annotations

import base64
import binascii
import concurrent.futures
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
import dlv  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import slots  # noqa: E402
import testcall  # noqa: E402

PAGES = {"/dlv/today": "today", "/dlv/slot": "slot"}       # the manifest's extension_subscriptions[].key, by route


def _files(page: str) -> dict:
    kit = {"ivn-kit.css": ("ivn-kit.css", "text/css; charset=utf-8"), "ivn-kit.js": ("ivn-kit.js", "text/javascript; charset=utf-8")}
    return {"": (f"{page}.html", "text/html; charset=utf-8"), f"{page}.js": (f"{page}.js", "text/javascript; charset=utf-8"),
            f"{page}.css": (f"{page}.css", "text/css; charset=utf-8"), **kit}


STATIC = {"today": _files("page"), "slot": _files("slot")}
API = ("open", "stops", "record")
SLOT_API = ("slot-days", "slot-book")
SUBMIT = "/api/method/ivendnext_mpos.api.page.submit"          # where a page on the till answers, signed with its own secret
SAVE = "/api/method/ivendnext_mpos.api.v1.bulk_update"
SET_UP = ("PermissionError",)
TWICE = ("UniqueValidationError", "DuplicateEntryError")
READ_S = 6.0
PASS_READ_S = 30.0                   # one read in the pass, where nobody waits
READERS = 6                          # reads at once in the pass
SAVES = 20                           # slots saved in one call
CONTEXT_SKEW_S = 60
SESSION_S = 12 * 3600                # the page's own session: one driver's shift
SESSION_TAG = b"dlv-session|"        # what a session's signature covers besides its body: never a context's bytes
ZONE_KEEP_S = 3600
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (its own default)
PHOTO_MAX = 600 * 1024               # a photo's bytes; with a signature, sent as base64 in JSON under the hosting's 1 MB
SIGN_MAX = 120 * 1024                # a signature's bytes (a small PNG)
BODY_MAX = 1000 * 1024
CHUNK_BYTES = 1200                   # bytes of one encoded name list in a read's address: a site refuses a line over 4,094
CHANGED_H, NIGHT_H = 2, 26           # the pass reads the sales changed in the last hours; the night's pass more
NIGHT_AT = 3                         # the site's hour whose passes read every delivery still to come
NO_FIELD = (403, 404, 417)           # a site not updated yet: no such record type, or no such field
CACHE_MAX = 2000
NOT_SET_UP = ("Deliveries are not set up yet: no key from this site has reached the app. Ask whoever looks after "
              "iVendNext to check the app's user has its key, then press Connect again on the app.")
REFUSED = "The app may not read or write what it needs. Ask whoever looks after iVendNext to check the app's user."
NO_DRIVER = ("Your login is not a driver's yet. Ask your manager to open your Driver record in iVendNext and set User to "
             "your login.")
NOT_YOURS = "This stop is not on one of your runs today. Go back and open it again."
LATE = ("Your page ran out. Open Today's deliveries again: what you recorded is kept on this phone and goes when it opens.")
UNREACHABLE = "iVendNext did not answer. What you recorded is kept on this phone: tap Send again in a minute."
SLOT_LATE = "This page has been open for a while. Close it and press Delivery slot again."
SLOT_UNKNOWN = "Close this page and press Delivery slot again."
SLOT_DOWN = {"slot-days": "iVendNext did not answer. Close this page and press Delivery slot again.",
             "slot-book": "iVendNext did not answer. Tap the window again."}
NO_WINDOWS = "No delivery windows are set for this store. Ask your manager."
NO_PLACE = "Every delivery window is full for the next eight weeks. Ask your manager."
JUST_FILLED = "That window has just filled. Pick another."
TOO_LATE = "That window can no longer be booked. Pick another."
NOT_ADDED = "Not added. Tap the window again."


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
    """The service's only door into iVendNext, as the app's own user (token key:secret): the record API."""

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
             group_by: str = "") -> list:
        q = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if order_by:
            q["order_by"] = order_by
        if group_by:
            q["group_by"] = group_by
        return [r for r in self._data("GET", doctype, query=q, kind=list) if isinstance(r, dict)]

    def either(self, doctype: str, fields: list, filters: list, or_filters: list) -> list:
        """The records that fit ``filters`` and at least one of ``or_filters``."""
        q = {"fields": fields, "filters": filters, "or_filters": or_filters, "limit_page_length": 0}
        return [r for r in self._data("GET", doctype, query=q, kind=list) if isinstance(r, dict)]

    def save(self, doctype: str, changes: dict) -> list:
        """Save several records and receive nothing of them (``update`` is answered with the whole record, and a slot holds the
        customer's name and phone): {name: fields} → the names the site refused."""
        docs = [{**fields, "doctype": doctype, "docname": name} for name, fields in changes.items()]
        out = self._open("POST", self.base + SAVE, json.dumps({"docs": json.dumps(docs)}).encode(), "bulk_update").get("message")
        failed = (out or {}).get("failed_docs") if isinstance(out, dict) else None
        if not isinstance(failed, list):
            raise TenantError("POST bulk_update -> an answer that says nothing of the save")
        return [(f.get("doc") or {}).get("docname") for f in failed]

    def answer(self, nonce: str, result: dict, secret: str, now: float) -> int:
        """The page's one answer to the till, signed with the page's own secret and sent with no key: the HTTP status."""
        raw, stamp = json.dumps({"ctx_nonce": nonce, "result": result}).encode(), str(int(now))
        sign = base64.b64encode(hmac.new(secret.encode(), f"{stamp}.".encode() + raw, hashlib.sha256).digest()).decode()
        req = urllib.request.Request(self.base + SUBMIT, data=raw, method="POST", headers={
            "Content-Type": "application/json", "Accept": "application/json", "X-iVendNext-Timestamp": stamp, "X-iVendNext-Signature": sign})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=self.timeout) as r:
                return r.status
        except urllib.error.HTTPError as e:
            e.close()
            return e.code
        except (OSError, http.client.HTTPException):
            return 0

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body)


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


# ── the site's context, and the page's own session ──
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


def make_session(secret: str, site: str, user: str, mode: str, now: float) -> str:
    body = _b64(json.dumps({"s": site, "u": user, "m": mode, "x": int(now) + SESSION_S}, separators=(",", ":")).encode())
    return body + "." + _b64(hmac.new(secret.encode(), SESSION_TAG + body.encode(), hashlib.sha256).digest())


def session_claims(token) -> dict | None:
    """What a session says (its site and page), read BEFORE its signature is checked, only to find the secret."""
    if not isinstance(token, str) or token.count(".") != 1 or len(token) > 2048:
        return None
    try:
        claims = json.loads(_unb64(token.split(".")[0]))
    except (binascii.Error, ValueError):
        return None
    ok = isinstance(claims, dict) and all(isinstance(claims.get(k), str) for k in ("s", "u", "m"))
    return claims if ok and claims["m"] == "today" and isinstance(claims.get("x"), int) else None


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


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("DLV_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but DLV_PREFIX is not (IVENDNEXT DLV for the App library's app)")
        dlv.use_prefix(prefix or "PP DLV")
        self.tenants, self.now, self.clock = tenants, now, clock
        if self.app:
            self.store = store or shops.open_store(conf)
        else:
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_TODAY_SECRET"])
            self.site = _host(one["IVN_SHOP_URL"])
            self.secrets = {"today": one["IVN_TODAY_SECRET"], "slot": oneshop.value(conf, "IVN_SLOT_SECRET") or ""}
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])
        self._zones: dict = {}
        self._lock = threading.Lock()

    # ── which retailer ──
    def retailer(self, site: str, sub: str) -> tuple[list[bytes], object | None]:
        """(the secrets ``sub``'s page may be signed with, newest first, the retailer's door: None until it handed over
        its user's key). A site the service does not know has no secrets."""
        if not self.app:
            secret = self.secrets[sub]                    # ⛔ an unset secret signs nothing: never an empty key
            return ([secret.encode()] if secret else [], self.tenant) if site == self.site else ([], None)
        record = self.store.get(site) if shops.site_of(site) else None
        key = user_key(record)
        return shops.secrets_for(record, f"{self.app}:sub:{sub}"), (self.tenants(record["url"], key) if key else None)

    def sites(self) -> list[str]:
        return self.store.sites() if self.app else [self.site]

    def site_now(self, door, site: str) -> datetime.datetime:
        """The site's own date and time, from its time zone (System Settings, which the app's role may read)."""
        kept = self._zones.get(site)
        if kept and self.clock() - kept[0] < ZONE_KEEP_S:
            zone = kept[1]
        else:
            name = (door.doc("System Settings", "System Settings") or {}).get("time_zone") or SITE_DEFAULT_ZONE
            zone = zone_of(name)
            with self._lock:
                if len(self._zones) >= CACHE_MAX:
                    self._zones.clear()
                self._zones[site] = (self.clock(), zone)
        return datetime.datetime.fromtimestamp(self.now(), zone)

    # ── opening the page ──
    def open(self, body: dict) -> dict:
        ctx, now = body.get("ctx"), self.now()
        found, late = None, False
        for site in self.sites():
            secrets, door = self.retailer(site, "today")
            for secret in secrets:
                payload, why = read_context(ctx, secret.decode(), now)
                late = late or why == "late"
                if payload:
                    found = (site, secret.decode(), door, payload)
                    break
            if found:
                break
        if not found:
            raise _Answer(200, {"state": "late" if late else "unknown"})
        site, secret, door, payload = found
        user = payload.get("user")
        if not isinstance(user, str) or not user or user == "Guest":
            raise _Answer(200, {"state": "no_user"})
        if door is None:
            raise _Answer(200, {"state": "not_set_up", "why": NOT_SET_UP})
        drivers = self.drivers(door, user)
        if not drivers:
            raise _Answer(200, {"state": "no_driver", "why": NO_DRIVER})
        return {"state": "open", "t": make_session(secret, site, user, "today", now), "user": user,
                "driver": drivers[0]["full_name"] or drivers[0]["name"], "lang": payload.get("lang") or "en",
                "theme": payload.get("theme"), "today": self.site_now(door, site).date().isoformat()}

    def session(self, body: dict) -> tuple[str, str, object]:
        """(site, user, door) of a call's own session, checked; else the page is told what to do."""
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
        return claims["s"], claims["u"], door

    # ── the driver's day ──
    @staticmethod
    def drivers(door, user: str) -> list:
        """The active *Driver* records whose ``user`` is the signed-in user."""
        return door.rows("Driver", ["name", "full_name"], [["user", "=", user], ["status", "=", "Active"]], limit=5)

    def stops(self, door, site: str, user: str) -> list:
        """The signed-in driver's own stops: their submitted trips leaving on the site's today, in each trip's order."""
        drivers = [d["name"] for d in self.drivers(door, user)]
        if not drivers:
            return []
        today = self.site_now(door, site).date()
        stop = f"`tab{dlv.STOP}`"
        rows = door.rows("Delivery Trip", dlv.TRIP_FIELDS + [
            f"{stop}.name as stop", f"{stop}.idx as idx", f"{stop}.customer as customer",
            f"{stop}.customer_address as customer_address", f"{stop}.customer_contact as customer_contact",
            f"{stop}.delivery_note as delivery_note"],
            [["driver", "in", drivers], ["docstatus", "=", 1],
             ["departure_time", ">=", f"{today.isoformat()} 00:00:00"],
             ["departure_time", "<", f"{(today + datetime.timedelta(days=1)).isoformat()} 00:00:00"]], limit=500)
        notes, proofs = [], []
        names = sorted({r["delivery_note"] for r in rows if r.get("delivery_note")})
        for part in _chunks(names):
            item = "`tabDelivery Note Item`"
            notes += door.rows("Delivery Note", ["name", "customer_name", "contact_mobile", "set_warehouse",
                                                 f"{item}.warehouse as warehouse", f"{item}.name as row",
                                                 f"{item}.item_code as item_code", f"{item}.item_name as item_name",
                                                 f"{item}.qty as qty", f"{item}.uom as uom", f"{item}.custom_pos_invoice as till_sale",
                                                 f"{item}.against_sales_order as sales_order"], [["name", "in", part]], limit=2000)
        line = f"`tab{dlv.LINE}`"
        for part in _chunks(sorted({r["stop"] for r in rows if r.get("stop")})):
            proofs += door.rows(dlv.PROOF, ["name", "stop", "outcome", "received_by", "reason", "note", "workflow_state",
                                            f"{line}.item_name as back_item", f"{line}.qty as back_qty"], [["stop", "in", part]], limit=2000)
        return dlv.stops_of(rows, notes, proofs, self.booked(door, notes), today.isoformat())

    @staticmethod
    def booked(door, notes: list) -> list:
        """The booked slots of the notes' sales and orders: the hours the customer was promised, and a phone where the note has
        none. A site not updated yet has no slots: the driver sees what they saw before."""
        sales, orders = ({n[k] for n in notes if n.get(k)} for k in ("till_sale", "sales_order"))
        out = []
        try:
            for field, names in (("till_sale", sales), ("sales_order", orders)):
                for part in _chunks(sorted(names)):
                    out += door.rows(slots.SLOT, ["day", "window_words", "phone", "till_sale", "sales_order"],
                                     [[field, "in", part], ["status", "=", slots.BOOKED], ["not_needed", "=", 0]], limit=0)
        except TenantError as e:
            if e.code not in NO_FIELD:
                raise
        return out

    def attach(self, door, name: str, raw: bytes, kind: str, kept: str) -> str:
        """A private File attached to the proof, named by its bytes: the same picture sent again (the proof already holds
        it) is not attached twice. The site keeps identical content once and may hand back an earlier file's address, so
        the compare is on the kind and the bytes' hash, the end of the name."""
        ext = "png" if kind == "signature" else "jpg"
        tail = f"-{kind}-{hashlib.sha256(raw).hexdigest()[:12]}.{ext}"
        if kept and kept.endswith(tail):
            return kept
        fname = name + tail
        return door.insert("File", {"file_name": fname, "attached_to_doctype": dlv.PROOF, "attached_to_name": name,
                                    "attached_to_field": kind, "is_private": 1,     # named, or the site attaches it again
                                    "content": base64.b64encode(raw).decode(), "decode": 1})["file_url"]

    @staticmethod
    def picture(body: dict, key: str, magic: bytes, most: int, words: str) -> bytes | None:
        image = body.get(key)
        if not image:
            return None
        try:
            raw = base64.b64decode(image, validate=True) if isinstance(image, str) else b""
        except (binascii.Error, ValueError):
            raw = b""
        if not raw.startswith(magic):
            raise _Answer(200, _refused(f"{words} did not arrive whole: take it again."))
        if len(raw) > most:
            raise _Answer(200, _refused(f"{words} is too big to send: take it again."))
        return raw

    def record(self, door, site: str, user: str, body: dict) -> dict:
        """One stop's proof, kept once (a second send updates it), with its signature and photo, then its step."""
        sign = self.picture(body, "signature", b"\x89PNG", SIGN_MAX, "The signature")
        photo = self.picture(body, "photo", b"\xff\xd8", PHOTO_MAX, "The photo")
        mine = next((s for s in self.stops(door, site, user) if s["stop"] == body.get("stop")), None)
        if mine is None:
            raise _Answer(200, _refused(NOT_YOURS))
        why = dlv.check(mine, body)
        if body.get("outcome") in dlv.TAKEN and not why and not (
                sign or photo or (mine.get("proof") or {}).get("outcome") in dlv.TAKEN):   # goods taken before: its pictures are kept
            why = "Take the signature or a photo."
        if why:
            raise _Answer(200, _refused(why))
        driver = self.drivers(door, user)[0]["name"]
        at = self.site_now(door, site).strftime("%Y-%m-%d %H:%M:%S")
        fields = dlv.proof_of(mine, body, driver, user, at)
        state = dlv.state_of(fields["outcome"])

        def held() -> dict | None:
            """The stop's proof as it stands. ⛔ At a state the app does not move itself, the retailer's own included, the store
            is dealing with the stop: the correction is refused here, before anything of it is written."""
            kept = door.rows(dlv.PROOF, ["name", "workflow_state", "signature", "photo"], [["stop", "=", mine["stop"]]], limit=1)
            closed = dlv.dealing(kept[0].get("workflow_state") or "") if kept else ""
            if closed:
                raise _Answer(200, _refused(closed))
            return kept[0] if kept else None
        had = held()
        if not had:
            try:                                                      # the mark rides the first save, for the step below
                name = door.insert(dlv.PROOF, dict(fields, checked_move=dlv.step_of(state)))["name"]
            except TenantError as e:
                if e.kind not in TWICE:
                    raise
                had = held()                                                                         # sent twice
        if had:
            name = had["name"]
            moves = state != (had.get("workflow_state") or dlv.S_RECORDED)
            door.update(dlv.PROOF, name, dict(fields, **({"checked_move": dlv.step_of(state)} if moves else {})))
        else:
            had, moves = {}, True
        files = {}
        if sign:
            files["signature"] = self.attach(door, name, sign, "signature", had.get("signature") or "")
        if photo:
            files["photo"] = self.attach(door, name, photo, "photo", had.get("photo") or "")
        files = {k: v for k, v in files.items() if v != had.get(k)}
        if moves:                            # the site writes the finished mark only for a step a person takes: here the app does
            files.update(workflow_state=state, checked_move=None, finished_as="Delivered" if state == dlv.S_DELIVERED else None)
        if files:
            door.update(dlv.PROOF, name, files)
        return {"state": "saved", "stop": mine["stop"], "proof": name, "outcome": fields["outcome"]}

    # ── the slot at the till ──
    def opened(self, body: dict) -> tuple:
        """(site, door, secret, the context's payload) of the till page's call, its signature and its time checked. ``at``: the
        site the page heard back, only where to look first."""
        ctx, first, late = body.get("ctx"), body.get("at"), False
        for site in ([first] if isinstance(first, str) and first else []) + self.sites():
            secrets, door = self.retailer(site, "slot")
            for secret in secrets:
                payload, why = read_context(ctx, secret.decode(), self.now())
                if payload and isinstance(payload.get("sale"), dict) and isinstance(payload.get("store"), str) and payload["store"]:
                    if door is None:
                        raise _Answer(200, {"state": "not_set_up", "why": NOT_SET_UP})
                    return site, door, secret.decode(), payload
                if why == "late":
                    raise _Answer(200, {"state": "late", "why": SLOT_LATE})
        raise _Answer(200, {"state": "unknown", "why": SLOT_UNKNOWN})

    def clocks(self, door, site: str, body: dict) -> tuple[datetime.datetime, datetime.datetime]:
        """(the till's own clock, the site's), both with no zone. The page sends the device's time zone."""
        here = self.site_now(door, site)
        try:
            till = here.astimezone(zoneinfo.ZoneInfo(str(body.get("tz") or "")))
        except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError):
            till = here
        return till.replace(tzinfo=None), here.replace(tzinfo=None)

    def offer(self, door, store: str, first: datetime.date, last: datetime.date) -> tuple[list, list]:
        """The store's windows, and the days that differ between two days."""
        mine = [["store", "=", store], ["every_store", "=", 1]]
        windows, changed = self.together(lambda: door.either(slots.WINDOW, slots.WINDOW_FIELDS, [], mine),
                                         lambda: door.either(slots.CHANGED, slots.CHANGED_FIELDS, _between(first, last), mine))
        return slots.windows_for(windows, store), changed

    def held(self, door, windows: list, first: datetime.date, last: datetime.date) -> list:
        """The slots of these windows that may hold a place between two days."""
        return self.named(lambda p: door.rows(slots.SLOT, ["name", "day", "window", "status", "not_needed", "held_until", "sale_ref"],
                                              [["window", "in", p], *_between(first, last), ["status", "!=", slots.FREED], ["not_needed", "=", 0]], limit=0),
                          [w["name"] for w in windows])

    def slot_days(self, body: dict) -> dict:
        """The days a store can still take, a week at a time: from the day asked for, else the earliest one the sale's lines
        carry, else the first with a free place."""
        site, door, _, ctx = self.opened(body)
        till, here = self.clocks(door, site, body)
        planned = _planned(ctx)
        asked = slots.day_of(body.get("from"))
        first = max(asked or (min(planned) if planned else till.date()), till.date())
        last = first + datetime.timedelta(days=slots.AHEAD_DAYS)
        windows, changed = self.offer(door, ctx["store"], first, last)
        out = {"state": "ok", "at": site, "theme": ctx.get("theme"), "lang": ctx.get("lang") or "en", "days": [], "say": "", "later": "", "earlier": ""}
        if not windows:
            return dict(out, state="none", why=NO_WINDOWS)
        ref = str(ctx["sale"].get("sale_ref") or "")
        days = slots.days_open(windows, changed, self.held(door, windows, first, last), ctx["store"], first, slots.AHEAD_DAYS, till, here, ref)
        if not asked:
            if planned and not (days and days[0]["day"] == first.isoformat() and slots.free(days[0])):
                out["say"] = f"{slots.words_of(first)} cannot be booked."
            days = days[next((i for i, d in enumerate(days) if slots.free(d)), len(days)):]
        if not days:
            return dict(out, state="none", why=NO_PLACE, earlier=till.date().isoformat() if first > till.date() else "")
        then = (slots.day_of(days[0]["day"]) + datetime.timedelta(days=slots.SHOWN_DAYS)).isoformat()
        out["days"] = [d for d in days if d["day"] < then]
        out["later"] = then if any(d["day"] >= then for d in days) else ""
        out["earlier"] = till.date().isoformat() if planned and not asked and first > till.date() else ""
        return out

    def slot_book(self, body: dict) -> dict:
        """One place: the slot is written first, then the lower numbers of its window and day are counted, then the till is
        answered. An earlier hold of the same sale is freed only once the new one is on its way to the till."""
        site, door, secret, ctx = self.opened(body)
        till, here = self.clocks(door, site, body)
        day, ref, store = slots.day_of(body.get("day")), str(ctx["sale"].get("sale_ref") or ""), ctx["store"]
        if not day or not ref:
            raise _Answer(200, {"state": "unknown", "why": SLOT_UNKNOWN})
        windows, changed = self.offer(door, store, day, day)
        window = next((w for w in windows if w["name"] == body.get("window")), None)
        most = slots.places(window, day, store, changed) if window else 0
        if not most or not slots.can_book(window, day, till):
            raise _Answer(200, _refused(TOO_LATE))
        iso, words, sent = day.isoformat(), window.get("window") or "", 0
        mine = door.insert(slots.SLOT, {"day": iso, "first_day": iso, "window": window["name"], "store": store, "status": slots.HELD, "sale_ref": ref,
                                        "held_until": _stamp(here + datetime.timedelta(hours=slots.HOLD_H))})["name"]
        try:
            before, earlier = self.together(
                lambda: slots.beaten(mine, self.held(door, [window], day, day), here, ref),
                lambda: [s["name"] for s in door.rows(slots.SLOT, ["name"], [["sale_ref", "=", ref], ["status", "=", slots.HELD], ["name", "!=", mine]], limit=50)])
            if before >= most:
                raise _Answer(200, _refused(JUST_FILLED))
            sent = door.answer(ctx["nonce"], {"message": slots.told(day, words, _planned(ctx)),
                                              "sale_attributes": [{"sale_attribute": slots.DETAIL, "attribute_value": slots.detail(day, words, mine)}]}, secret, self.now())
        finally:
            if sent != 200:
                self.freed(door, [mine])
        if sent == 409 and earlier:              # this page's first answer had reached the till; the page had not heard
            return {"state": "held"}
        if sent != 200:
            return _refused(NOT_ADDED)
        self.freed(door, earlier)
        return {"state": "held"}

    @staticmethod
    def freed(door, names: list) -> None:
        if names:
            try:
                door.save(slots.SLOT, {n: {"status": slots.FREED} for n in names})
            except TenantError as e:             # a hold runs out by itself
                print(json.dumps({"slot_not_freed": str(e)}), flush=True)

    # ── the pass ──
    @staticmethod
    def together(*calls) -> list:
        """Each call's answer, in order, the calls made side by side; the first failure is raised."""
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(READERS, len(calls)))) as pool:
            return list(pool.map(lambda f: f(), calls))

    def named(self, read, names) -> list:
        """One read for each part of the names, side by side, the rows together."""
        parts = _chunks(sorted(n for n in set(names) if n))
        return [r for rows in self.together(*(lambda p=p: read(p) for p in parts)) for r in rows] if parts else []

    def sales(self, door, names: set, plans: dict) -> dict:
        """The sales by name, with the orders that replaced one of them and the ones they replaced (``slots.sales_of``)."""
        line, plan, det = "`tabPOS Invoice Item`", "`tabFulfillment Plan Details`", "`tabPOS Invoice Sale Attribute`"
        paid = [["docstatus", "=", 1], ["is_return", "=", 0], ["transaction_mode", "in", ["Sale", "Order"]]]
        rows, seen, ask = [], set(), set(names)
        for _ in range(50):                       # an order changed again and again: each change names the one before
            if not ask:
                break
            seen |= ask
            got = self.named(lambda p: door.rows("POS Invoice", [
                "name", "set_warehouse", "transaction_mode", "custom_pos_recall_reference", f"{line}.name as line", f"{line}.idx as idx",
                f"{line}.item_code as item_code", f"{line}.qty as qty", f"{line}.target_warehouse as target_warehouse",
                f"{line}.custom_fulfillment_option as custom_fulfillment_option", f"{line}.custom_mpos_fulfilment_mode as custom_mpos_fulfilment_mode",
                f"{line}.custom_mpos_fulfilment_store as custom_mpos_fulfilment_store",
                f"{line}.custom_is_fulfillment_returned as custom_is_fulfillment_returned"], [["name", "in", p], *paid], limit=0), ask)
            rows += got
            orders = {r["name"] for r in got if r.get("transaction_mode") == "Order"}
            later = self.named(lambda p: door.rows("POS Invoice", ["name"], [["custom_pos_recall_reference", "in", p], *paid], limit=0), orders)
            ask = ({r["name"] for r in later} | {r["custom_pos_recall_reference"] for r in got if r.get("custom_pos_recall_reference")}) - seen
        found = {r["name"] for r in rows}
        van = [n for n, p in plans.items() if p["mode"] == slots.HOME]
        days = self.named(lambda p: door.rows("POS Invoice", ["name", f"{plan}.row_no as row_no", f"{plan}.delivery_date as delivery_date"],
                                              [["name", "in", p], ["Fulfillment Plan Details", "fulfillment_plan", "in", van]], limit=0), found) if van else []
        details = self.named(lambda p: door.rows("POS Invoice", ["name", f"{det}.attribute_value as value"],
                                                 [["name", "in", p], ["POS Invoice Sale Attribute", "sale_attribute", "=", slots.DETAIL]], limit=0), found)
        returned = self.named(lambda p: door.rows("POS Invoice", ["return_against", f"{line}.item_code as item_code", f"{line}.qty as qty"],
                                                  [["return_against", "in", p], ["docstatus", "=", 1], ["is_return", "=", 1]], limit=0), found)
        out = slots.sales_of(rows, days, details, returned)
        planned = [n for n, s in out.items() if s["mode"] == "Order" and slots.by_van(s, plans)]
        for r in self.named(lambda p: door.rows("Retail Layaway Plan", ["order_invoice"], [["order_invoice", "in", p]], limit=0), planned):
            out[r["order_invoice"]]["layaway"] = True
        return out

    def pass_site(self, door, site: str) -> dict:
        """One retailer: each slot tied to its sale, the holds nobody paid for freed, the deliveries sold with no slot listed."""
        try:
            windows = door.rows(slots.WINDOW, [*slots.WINDOW_FIELDS, "modified"], [], limit=0)
        except TenantError as e:
            if e.code not in NO_FIELD:
                raise
            return {"state": "no_slots", "status": e.code}          # a site not updated yet
        if not windows:
            return {"state": "no_windows"}                          # a retailer who uses only the proofs
        now = self.site_now(door, site).replace(tzinfo=None, microsecond=0)
        today, tick = now.date(), slots.NO_SLOT_TICK
        tied = door.rows(slots.SLOT, ["name"], [["till_sale", "is", "set"]], limit=1)
        # every delivery still to come: at night, on the first pass, and while the planner is still typing the windows in
        typed = _stamp(now - datetime.timedelta(hours=CHANGED_H))
        night = not tied or now.hour == NIGHT_AT or any(str(w.get("modified") or "") >= typed for w in windows)
        since = now - datetime.timedelta(hours=NIGHT_H if night else CHANGED_H)
        near = [["day", ">=", today.isoformat()], ["status", "!=", slots.FREED]] + ([] if night else [["day", "<=", (today + datetime.timedelta(days=1)).isoformat()]])
        read = lambda *f: lambda: door.rows(slots.SLOT, slots.SLOT_FIELDS, list(f), limit=0)      # noqa: E731
        plans_, changed, *some = self.together(
            lambda: door.rows("Fulfillment Plan", ["name", "delivery_mode", tick], [], limit=0),
            lambda: door.rows(slots.CHANGED, slots.CHANGED_FIELDS, [["day", ">=", today.isoformat()]], limit=0),
            read(*near), read(["modified", ">=", _stamp(since)]), read(["why", "is", "set"]),
            read(["status", "=", slots.HELD], ["held_until", "<", _stamp(now)]))
        plans = {p["name"]: {"mode": p.get("delivery_mode"), "no_slot": bool(slots.whole(p.get(tick)))} for p in plans_}
        mine = {s["name"]: s for part in some for s in part}
        van = [n for n, p in plans.items() if p["mode"] == slots.HOME]
        # ⚠ ``modified`` has no index on the till's sales: the posting date, which has one, bounds the read first
        lately = [["posting_date", ">=", (since.date() - datetime.timedelta(days=1)).isoformat()], ["modified", ">=", _stamp(since)]]
        paid = [["docstatus", "=", 1], ["is_return", "=", 0], ["transaction_mode", "in", ["Sale", "Order"]]]
        fresh = [*paid, *lately]
        still = [*paid, ["Fulfillment Plan Details", "delivery_date", ">=", today.isoformat()], ["Fulfillment Plan Details", "fulfillment_plan", "in", van]]
        # a return or a cancel today of a sale of last week: found by the return, which is new
        calls = [lambda: [{"name": r["return_against"]} for r in door.rows("POS Invoice", ["return_against"], [["docstatus", "=", 1], ["is_return", "=", 1], *lately], limit=0) if r.get("return_against")],
                 lambda: door.rows("POS Invoice", ["name"], [*fresh, ["POS Invoice Sale Attribute", "sale_attribute", "=", slots.DETAIL]], limit=0)]
        if van:
            calls.append(lambda: door.rows("POS Invoice", ["name"], [*fresh, ["POS Invoice Item", "custom_fulfillment_option", "in", van]], limit=0))
            if night:
                calls.append(lambda: door.rows("POS Invoice", ["name"], still, limit=0))
        asked = {r["name"] for rows in self.together(*calls) for r in rows} | {s["till_sale"] for s in mine.values() if s.get("till_sale")}
        sales = self.sales(door, asked, plans)
        numbers = {s["number"] for s in sales.values() if s["number"]} - set(mine)
        more = self.named(lambda p: door.rows(slots.SLOT, slots.SLOT_FIELDS, [["name", "in", p]], limit=0), numbers)
        more += self.named(lambda p: door.rows(slots.SLOT, slots.SLOT_FIELDS, [["till_sale", "in", p]], limit=0), sales)
        mine.update({s["name"]: s for s in more})
        new, after = slots.settle(sales, mine, plans, windows, now, asked)
        out = {"sales": len(sales), "slots": len(mine), "made": 0, "changed": 0, "failed": 0}
        self.made(door, new, out)
        whys, _ = slots.look(after, [], windows, changed, today)
        keep = lambda s: s.get("why") and (s["why"] == slots.W_CLOSED or s["why"].endswith(" in this window"))      # noqa: E731  judged below
        self.write(door, mine, {n: {**{k: a.get(k) for k in ("status", "sale_day", "till_sale")},
                                    "why": mine[n]["why"] if not whys[n] and keep(mine[n]) and a["status"] == slots.BOOKED else whys[n]} for n, a in after.items()}, out)
        # the places are counted after the writes: a hold that ran out holds none, a sale paid late holds one again
        taken = door.rows(slots.SLOT, ["window", "day", "store", "count(name) as n"],
                          [["day", ">=", today.isoformat()], ["window", "is", "set"], ["status", "!=", slots.FREED], ["not_needed", "=", 0]],
                          limit=0, group_by="window, day, store")
        _, full = slots.look({}, taken, windows, changed, today)
        for window, day, store, words, many in full:
            rows = door.rows(slots.SLOT, slots.SLOT_FIELDS, [["window", "=", window], ["day", "=", day.isoformat()], ["status", "=", slots.BOOKED], ["not_needed", "=", 0]]
                             + ([["store", "=", store]] if store else []), limit=0)
            for s in rows:
                mine.setdefault(s["name"], s)
                after.setdefault(s["name"], dict(s))
            for name in slots.last_of(rows, many):
                whys[name] = whys.get(name) or words
        self.write(door, mine, {n: {"why": whys.get(n, "")} for n in after if whys.get(n) or keep(mine[n])}, out)
        return out

    def made(self, door, new: list, out: dict) -> None:
        """A slot for each delivery sold with none: made without its sale, whose customer would come back in the answer, then
        the sale set. The first alone: a site's numbers have no counter before the first record, and two at once collide."""
        def make(body):
            sale = body.pop("till_sale")
            try:
                name = door.insert(slots.SLOT, body)["name"]
                out["made"] += not door.save(slots.SLOT, {name: {"till_sale": sale}})
            except TenantError as e:
                out["failed"] += 1
                print(json.dumps({"slot_failed": "made", "error": str(e)}), flush=True)
        for part in ([new[:1], new[1:]] if new else []):
            if part:
                self.together(*(lambda b=b: make(b) for b in part))

    def write(self, door, was: dict, want: dict, out: dict) -> None:
        """Only what changed. A slot that takes another sale has the customer's fields emptied, so the site fetches them again.
        One slot the site refuses never stops the others."""
        changes = {}
        for n, fields in want.items():
            diff = {k: v for k, v in fields.items() if (v or "") != (str(was[n].get(k) or ""))}
            if diff.get("till_sale"):
                diff.update({k: None for k in slots.FETCHED})
            if diff:
                changes[n] = diff
                was[n].update(diff)
        names = sorted(changes)
        for part in (names[i:i + SAVES] for i in range(0, len(names), SAVES)):
            try:
                failed = door.save(slots.SLOT, {n: changes[n] for n in part})
            except TenantError as e:
                failed = part
                print(json.dumps({"slot_failed": "written", "error": str(e)}), flush=True)
            out["failed"] += len(failed)
            out["changed"] += len(part) - len(failed)

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        claimed = function.Claimed(self.store, seconds) if self.app else None
        for site in (claimed.sites() if claimed else [self.site]):
            try:
                if claimed:
                    record = claimed.get(site)
                    key = user_key(record)
                    door = self.tenants(record["url"], key) if key else None
                else:
                    door = self.tenant
                if door is not None:
                    door.timeout = PASS_READ_S
                out[site] = self.pass_site(door, site) if door is not None else {"state": "not_set_up"}
            except TenantError as e:
                out[site] = {"error": str(e)}
            finally:
                if claimed:
                    claimed.release(site)
        print(json.dumps({"pass": out}), flush=True)
        return out

    def slot_api(self, verb: str, raw: bytes) -> tuple[int, dict]:
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return 400, {"state": "unknown", "why": SLOT_UNKNOWN}
        try:
            return 200, (self.slot_days if verb == "slot-days" else self.slot_book)(body)
        except _Answer as a:
            return a.code, a.body
        except TenantError as e:
            print(json.dumps({"slot_api": verb, "error": str(e)}), flush=True)
            if e.kind in SET_UP or e.code in (401, 403):
                return 200, {"state": "not_set_up", "why": REFUSED}
            return 503, {"state": "unavailable", "why": SLOT_DOWN[verb]}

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
            site, user, door = self.session(body)
            if verb == "stops":
                return 200, {"state": "ok", "stops": self.stops(door, site, user)}
            return 200, self.record(door, site, user, body)
        except _Answer as a:
            return a.code, a.body
        except TenantError as e:
            if e.kind in SET_UP or e.code in (401, 403):
                return 200, {"state": "not_set_up", "why": REFUSED}
            return 503, {"state": "unavailable", "why": UNREACHABLE}

    # ── every call ──
    def csp(self) -> str:
        return ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' blob: data:; "
                "base-uri 'none'; form-action 'none'; frame-ancestors https: http://localhost:* http://*.localhost:*")

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        path = path.split("?", 1)[0]
        if method == "GET":
            if path == "/health":
                return _json(200, {"ok": 1, "zones": zones_ok()})
            for prefix, page in PAGES.items():
                if path == prefix or path.startswith(prefix + "/"):
                    rest = path[len(prefix):].lstrip("/")
                    if rest in STATIC[page]:
                        fname, ctype = STATIC[page][rest]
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
        if path.startswith("/dlv/api/") and path[len("/dlv/api/"):] in API:
            return _json(*self.api(path[len("/dlv/api/"):], raw))
        if path.startswith("/dlv/api/") and path[len("/dlv/api/"):] in SLOT_API:
            return _json(*self.slot_api(path[len("/dlv/api/"):], raw))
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


def _chunks(names: list[str]) -> list[list[str]]:
    """``names`` in groups whose encoded list fits CHUNK_BYTES, so no read's address is too long for the site."""
    out, part = [], []
    for n in names:
        if part and len(urllib.parse.quote_plus(json.dumps(part + [n]))) > CHUNK_BYTES:
            out.append(part)
            part = []
        part.append(n)
    return out + [part] if part else out


def _stamp(at: datetime.datetime) -> str:
    return at.strftime("%Y-%m-%d %H:%M:%S")


def _between(first: datetime.date, last: datetime.date) -> list:
    return [["day", ">=", first.isoformat()], ["day", "<=", last.isoformat()]]


def _planned(ctx: dict) -> list:
    """The days the till sent with the sale's lines (from release 27.1.0; before it, none)."""
    lines = (ctx.get("sale") or {}).get("lines")
    return sorted({d for ln in (lines if isinstance(lines, list) else []) if isinstance(ln, dict) for d in [slots.day_of(ln.get("delivery_date"))] if d})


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
    one = ("IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_TODAY_SECRET")
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in one)):
        raise SystemExit("set IVN_SHOP_URL, IVN_SHOP_KEY and IVN_TODAY_SECRET (one retailer), or IVN_LIBRARY_APP with a "
                         "store (many retailers)")
    svc = Service(conf)
    if once:                                          # one pass, as the hosting's schedule runs it
        svc.pass_all()
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": dlv.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
