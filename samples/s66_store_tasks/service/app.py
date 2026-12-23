#!/usr/bin/env python3
"""S66 — *Store checklists*: the service behind the store's checklist page and the quarter-hour pass that opens
each day's checklists (standard library only).

    GET  /tsk/run/ · /tsk/certify/    the page (the retailer's Desk opens it with #ctx=<payload>.<signature>)
    GET  /tsk/<page>/page.js · page.css · ivn-kit.css · ivn-kit.js
    POST /tsk/api/open      {"ctx"}                          → 200 {"t", "user", "mode", "stores", "today", …}
    POST /tsk/api/runs      {"t", "store"}                   → 200 {"runs": […]}
    POST /tsk/api/run       {"t", "run"}                     → 200 {"run": {…, "rows": […]}}
    POST /tsk/api/answer    {"t", "run", "row", "answer"}    → 200 {"row", "score", "finding"} | refused
    POST /tsk/api/photo     {"t", "run", "row", "image"}     → 200 {"row", "score"} | refused (a JPEG, base64)
    POST /tsk/api/certify   {"t", "run"}                     → refused: certify on the run in Desk (its Certify step, 0.2.0)
    GET  /health            200 {"ok": 1, "zones": …}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)
    a schedule ``pass`` (every 15 minutes): opens each day's runs, closes the to-dos of findings that are resolved

**Who answers, and who certifies.** The retailer's Desk opens one of two pages: *Checklists* (``run``) and *Certify
checklists* (``certify``, which the site opens only for the roles its page names). The site signs the page's context
with that page's own secret and puts the signed-in user in it (``page_send_user``). ``/tsk/api/open`` checks that
signature and its expiry (``read_context``), then hands the page a session of its own, signed with the same page's
secret, so a walk round the store longer than the context's fifteen minutes is not cut off. Every answer is written
under that user's name. Since 0.2.0 a supervisor certifies on the run itself in Desk, with the workflow's *Certify*
step (offered once every required item has an answer); *Certify checklists* lists the runs and names each one to open in Desk.
The page holds no secret.

**What it writes** (as the app's own user, through the record API): the run's answers, score and certification; a photo
(a private File attached to the run); a finding (*PP TSK Finding*, the app's own record) with a to-do (*ToDo*) for its
owner, each once; the day's runs; a to-do closed when its finding is resolved; a finding resolved (its workflow's
*Resolve*) when its owner closed the to-do; and a certified run's *Certified by* and *Certified at*, from the step. Nothing posts, and no customer is read.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the app's user), IVN_RUN_SECRET and IVN_CERTIFY_SECRET
    (handed back at install as pp_tsk:sub:run and pp_tsk:sub:certify), IVN_HANDHELD_SECRET (pp_tsk:sub:handheld,
    0.3.0: unset, Checklists under Apps on iVendNext Handheld is told to open it from iVendNext), PORT
0.5.0: a finding that is closed reads *Resolved by* or *Cancelled by* on the page; the retailer may add steps of its own to
    either workflow (``at_step``: a checklist waiting there takes no answers; no pass takes a record round such a step).
0.4.0: the page names who answered and who fixes a finding by their full name (a read of User, which every Desk user
    may select); a refused read names no one, never an e-mail address.
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_tsk), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
TSK_PREFIX (default PP TSK; IVENDNEXT TSK for the library's app)

    python3 service/app.py service/.env.local      # then, once a quarter hour:  python3 service/app.py --pass <env>

The door (``Tenant``) and the site's clock are S64's (``samples/s64_production_station/service/app.py``); the context
check is S17's (``samples/s17_partner_page/page.py``): a defect here is a defect there.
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
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402
import tsk  # noqa: E402

PAGES = {"/tsk/run": "run", "/tsk/hh": "handheld", "/tsk/certify": "certify"}   # extension_subscriptions[].key, by route
# the page subscriptions whose signed context opens the page: Checklists in Desk, Certify checklists, and (0.3.0)
# Checklists under Apps on iVendNext Handheld, at /tsk/hh/: the same page, answering as Checklists does
PAGE_KEYS = ("run", "handheld", "certify")
DOOR = "/tsk/door"                   # *Answer this checklist* on a run (desk_action/1, key ``door``): opens Checklists at it
DOOR_SKEW_S = 300                    # a press stamped further than this from our clock is refused
STATIC = {"": ("page.html", "text/html; charset=utf-8"), "page.js": ("page.js", "text/javascript; charset=utf-8"),
          "page.css": ("page.css", "text/css; charset=utf-8"),
          "ivn-kit.css": ("ivn-kit.css", "text/css; charset=utf-8"),     # the kit's own files, copied beside the page
          "ivn-kit.js": ("ivn-kit.js", "text/javascript; charset=utf-8")}  # and pinned (kit/design/README.md §1)
API = ("open", "runs", "run", "answer", "photo", "certify")
STALE = "TimestampMismatchError"     # the site's refusal of a write whose ``modified`` is not the record's own
TWICE = ("UniqueValidationError", "DuplicateEntryError")   # a second run with one key (two passes at once)
SET_UP = ("PermissionError",)
REFUSED_SAVE = 417                   # the site's refusal of a save: a step its workflow lacks, or a state no longer in it
READ_S = 6.0
WRITES = 4                           # a write refused as stale is read and written again, at most this many times
CONTEXT_SKEW_S = 60
SESSION_S = 4 * 3600                 # the page's own session: a walk round the store, never a whole week
SESSION_TAG = b"tsk-session|"        # what a session's signature covers besides its body: never a context's bytes
STORE_KEEP_S = 300                   # a store's findings owner
ZONE_KEEP_S = 3600
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (its own default)
LIST_COUNTS = 10                     # 0.4.0: today's open checklists counted on the list, at most
RECENT_DAYS = 2                      # the page lists the runs of today and the two days before that are not certified
PHOTO_MAX = 700 * 1024               # a photo's bytes: sent as base64 in JSON it stays under the hosting's 1 MB a call
BODY_MAX = 1000 * 1024
CHUNK_BYTES = 2000                   # a long ``in`` list is read in parts, so the request line stays short
CACHE_MAX = 2000
NOT_SET_UP = ("Checklists are not set up yet: no key from this site has reached the app. Ask whoever looks after "
              "iVendNext to press Connect again on the app.")
REFUSED = "The app may not read or write what it needs. Ask whoever looks after iVendNext to check the app's user."
GONE = "This checklist is no longer there. Go back and open it again."
SIGNED_OFF = "This checklist is certified: it takes no more answers."
CERTIFY_ONLY = "Certify from Certify checklists. Ask your manager for the supervisor's role if you certify."
CERTIFY_IN_DESK = ("Certify on the run in iVendNext: open Checklist run, pick this run, add a note if you like, save, "
                   "then take its next step under Actions, usually Certify.")
AT_A_STEP = ("This checklist is at {}: it takes no answers there. To change an answer, ask your supervisor to send it "
             "back first.")


def legacy(run: dict) -> bool:
    """A run of a retailer still on 0.1.2: its record type has no workflow, so the record carries no workflow_state."""
    return "workflow_state" not in run


def at_step(run: dict) -> str:
    """The step of the retailer's own a run waits at (their word for it), or "": the app's own are Open and Certified."""
    state = run.get("workflow_state") or ""
    return "" if state in ("", tsk.RUN_OPEN) or run.get("status") == tsk.CERTIFIED else state


def takes_answers(run: dict) -> None:
    if run.get("status") == tsk.CERTIFIED:
        raise _Answer(200, _refused(SIGNED_OFF))
    if at_step(run):
        raise _Answer(200, _refused(AT_A_STEP.format(at_step(run))))


LATE = "Your page ran out. Open Checklists again: your answers are kept."
BUSY = "Someone else saved this checklist at the same moment. Tap your answer again."
UNREACHABLE = "iVendNext did not answer. Tap Send again."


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


ROW_FIELDS = ("name", "idx", "question", "kind", "required", "low", "high", "unit", "finding_owner", "fix_days", "answer",
              "photo", "result", "answered_by", "answered_at", "finding")


def _row(r: dict) -> dict:
    """An answer row as the page and a write carry it: the row's own fields only."""
    return {k: r.get(k) for k in ROW_FIELDS if k in r}


def _page_row(r: dict) -> dict:
    out = {k: r.get(k) for k in ("name", "question", "kind", "required", "unit", "answer", "result", "answered_by",
                                 "answered_at", "finding")}
    out["range"] = tsk.range_words(r) if r.get("kind") == tsk.NUMBER else ""
    out["signed"] = r.get("kind") == tsk.NUMBER and tsk.signed(r)
    out["photo"] = bool(r.get("photo"))
    out["sent_to"] = r.get("finding_owner") if r.get("finding") else None
    return out


def _named(rows: list[dict], names: dict) -> list[dict]:
    """0.4.0 (the F229 walk): the page names people by their full name, never by their e-mail address."""
    for r in rows:
        r["closed_by_name"] = names.get(r.get("closed_by") or "") or ""
        r["answered_by_name"] = names.get(r.get("answered_by") or "") or ""
        r["sent_to_name"] = names.get(r.get("sent_to") or "") or ""
    return rows


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time, clock=time.monotonic):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("TSK_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but TSK_PREFIX is not (IVENDNEXT TSK for the App library's app)")
        tsk.use_prefix(prefix or "PP TSK")
        self.tenants, self.now, self.clock = tenants, now, clock
        if self.app:
            self.store = store or shops.open_store(conf)
        else:
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_RUN_SECRET", "IVN_CERTIFY_SECRET"])
            self.site = _host(one["IVN_SHOP_URL"])
            self.secrets = {"run": one["IVN_RUN_SECRET"], "certify": one["IVN_CERTIFY_SECRET"],
                            "handheld": oneshop.value(conf, "IVN_HANDHELD_SECRET") or "",
                            "door": oneshop.value(conf, "IVN_DOOR_SECRET") or ""}   # 0.1.3: unset, the button answers 401
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])
        self._owners: dict = {}
        self._keepers: dict = {}
        self._names: dict = {}
        self._zones: dict = {}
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

    def _kept(self, cache: dict, key, most: float):
        kept = cache.get(key)
        return kept[1] if kept and self.clock() - kept[0] < most else None

    def _keep(self, cache: dict, key, value):
        with self._lock:
            if len(cache) >= CACHE_MAX:
                cache.clear()
            cache[key] = (self.clock(), value)

    def site_now(self, door, site: str) -> datetime.datetime:
        """The site's own date and time, from its time zone (System Settings, which the app's role may read)."""
        zone = self._kept(self._zones, site, ZONE_KEEP_S)
        if zone is None:
            name = (door.doc("System Settings", "System Settings") or {}).get("time_zone") or SITE_DEFAULT_ZONE
            zone = zone_of(name)
            self._keep(self._zones, site, zone)
        return datetime.datetime.fromtimestamp(self.now(), zone)

    # ── opening the page ──
    def open(self, body: dict) -> dict:
        ctx, now = body.get("ctx"), self.now()
        found = None
        late = False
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
        today = self.site_now(door, site).date()
        out = {"state": "open", "t": make_session(secret, site, user, mode, now), "user": user, "mode": mode,
               "lang": payload.get("lang") or "en", "theme": payload.get("theme"), "today": today.isoformat(),
               "stores": self.stores(door, today)}
        if payload.get("doctype") == tsk.RUN and isinstance(payload.get("name"), str):
            out["open_run"] = payload["name"]       # opened from a run in Desk: the page opens that run
        if mode == "handheld" and isinstance(payload.get("store"), str) and payload["store"]:
            out["store"] = payload["store"]         # 0.3.0: the store the person chose on iVendNext Handheld
        return out

    def session(self, body: dict) -> tuple[str, str, str, object]:
        """(site, user, page, door) of a call's own session, checked; else the page is told what to do."""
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
        return claims["s"], claims["u"], claims["m"], door

    # ── reads ──
    def stores(self, door, today: datetime.date) -> list[str]:
        """The stores with a run of today or the two days before: the page's store picker."""
        since = (today - datetime.timedelta(days=RECENT_DAYS)).isoformat()
        rows = door.rows(tsk.RUN, ["store"], [["run_date", ">=", since]], limit=2000, group_by="store", order_by="store asc")
        return sorted({r["store"] for r in rows if isinstance(r.get("store"), str) and r["store"]})

    def runs(self, door, site: str, store: str) -> list[dict]:
        today = self.site_now(door, site).date()
        since = (today - datetime.timedelta(days=RECENT_DAYS)).isoformat()
        rows = door.rows(tsk.RUN, ["name", "template", "store", "run_date", "due", "status", "score", "findings"],
                         [["store", "=", store], ["run_date", ">=", since]], limit=200,
                         order_by="run_date desc, due asc")
        out = [r for r in rows if r.get("run_date") == today.isoformat() or r.get("status") != tsk.CERTIFIED]
        # 0.4.0 (the F229 walk): how far each of today's open checklists is, for the colleague's list ("3 of 7 done");
        # a run nobody opened has no rows yet. A few reads a store (one a checklist); a failed one only leaves the words out.
        for r in [r for r in out if r.get("run_date") == today.isoformat() and r.get("status") != tsk.CERTIFIED][:LIST_COUNTS]:
            try:
                answers = door.doc(tsk.RUN, r["name"]).get("answers") or []
            except TenantError:
                continue
            r["total"], r["answered"] = len(answers), sum(1 for a in answers if a.get("result"))
        return out

    def read_run(self, door, name: str) -> dict:
        if not isinstance(name, str) or not name:
            raise _Answer(200, _refused(GONE))
        try:
            return door.doc(tsk.RUN, name)
        except TenantError as e:
            if e.code == 404:
                raise _Answer(200, _refused(GONE)) from None
            raise

    def with_questions(self, door, run: dict) -> dict:
        """The run, its questions copied from its template the first time it is opened (once: a second copy is refused
        as stale and the first one read)."""
        for _ in range(WRITES):
            if run.get("answers"):
                return run
            template = door.doc(tsk.TEMPLATE, run["template"])
            try:
                return door.update(tsk.RUN, run["name"], {"answers": tsk.questions(template), "modified": run["modified"]})
            except TenantError as e:
                if e.kind != STALE:
                    raise
            run = door.doc(tsk.RUN, run["name"])
        raise _Answer(200, _refused(BUSY))

    def names(self, door, site: str, users) -> dict:
        """{user: full name} for the people a run's page names (who answered an item, who fixes its finding). The site
        gives every Desk user Select on User, whose search field is the full name, so the app's own user reads it with
        no right of its own (measured on the bench). A refused read names no one: the page then says *you* or *the
        person who fixes it*, never an e-mail address (the F229 walk); a read that fails otherwise names no one this
        time and is asked again at the next tap."""
        out, want = {}, []
        for u in sorted({u for u in users if isinstance(u, str) and u}):
            kept = self._kept(self._names, (site, u), STORE_KEEP_S)
            if kept is None:
                want.append(u)
            elif kept:
                out[u] = kept
        if want and door is not None:
            try:
                got = {r.get("name"): r.get("full_name") or "" for r in door.rows("User", ["name", "full_name"],
                                                                                      [["name", "in", want]], limit=len(want))}
            except TenantError as e:     # a name is only words: never a reason to fail the answer it is shown with
                if e.code not in (403, 417):
                    return out                # not kept: asked again at the next tap
                got = {}
            for u in want:
                self._keep(self._names, (site, u), got.get(u) or "")
                if got.get(u):
                    out[u] = got[u]
        return out

    def closed(self, door, run: dict) -> dict:
        """{finding: (where it is, who closed it)} for the run's findings that are no longer at Open: *Resolved* or
        *Cancelled* once closed, the retailer's own step it waits at (*At Area manager checked*), or *Marked fixed*. Who: whoever saved
        the finding in the app's own last state; its owner when the app's user did (they closed its to-do); no one once
        the retailer moved it on. A read that fails says nothing this time."""
        if door is None or not any(r.get("finding") for r in run.get("answers") or []):
            return {}
        fields = ["name", "status", "finding_owner", "owner", "modified_by"] + ([] if legacy(run) else ["workflow_state"])
        try:
            found = door.rows(tsk.FINDING_DT, fields, [["run", "=", run["name"]]])
        except TenantError:
            return {}
        out, ends = {}, ("", tsk.FINDING_RESOLVED, tsk.FINDING_CANCELLED)
        for f in found:
            state = f.get("workflow_state") or ""
            if f["status"] != tsk.F_OPEN:
                who = f.get("finding_owner") if f.get("modified_by") == f.get("owner") else f.get("modified_by")
                out[f["name"]] = (f["status"], who if state in ends else "")
            elif state not in ("", tsk.RUN_OPEN):
                out[f["name"]] = (f"At {state}", "")
        left = [f["name"] for f in found if f["name"] not in out]
        try:                            # its owner ticked the to-do off, and the pass or the retailer's check is still to come
            done = door.rows(tsk.TODO, ["reference_name"], [["reference_type", "=", tsk.FINDING_DT], ["reference_name", "in", left],
                                                            ["status", "=", "Closed"]]) if left else []
        except TenantError:
            done = []
        return dict(out, **{t["reference_name"]: ("Marked fixed", "") for t in done})

    def page_run(self, run: dict, door=None, site: str = "") -> dict:
        rows = run.get("answers") or []
        page_rows = [_page_row(r) for r in rows]
        closed = self.closed(door, run)
        for r in page_rows:
            r["closed"], r["closed_by"] = closed.get(r.get("finding")) or ("", "")
        named = self.names(door, site, [u for r in page_rows for u in (r.get("answered_by"), r.get("sent_to"), r["closed_by"])]
                           + [run.get("certified_by")])
        return {"name": run["name"], "template": run.get("template"), "store": run.get("store"),
                "run_date": run.get("run_date"), "due": run.get("due"), "status": run.get("status"),
                "score": tsk.score(rows), "findings": tsk.findings(rows), "certified_by": run.get("certified_by"),
                "certified_by_name": named.get(run.get("certified_by") or "") or "",
                "certified_at": run.get("certified_at"), "missing": tsk.missing(rows), "legacy": legacy(run),
                "step": at_step(run),
                "rows": _named(page_rows, named)}

    # ── writes ──
    def store_owner(self, door, store: str) -> str:
        kept = self._kept(self._owners, store, STORE_KEEP_S)
        if kept is None:
            try:
                kept = door.doc("Warehouse", store).get(tsk.field("owner")) or ""
            except TenantError as e:
                if e.code not in (403, 404):
                    raise
                kept = ""
            self._keep(self._owners, store, kept)
        return kept

    def keeper(self, door, template: str) -> str:
        """Whoever last kept the template (head office): a finding's owner when neither the item nor the store names one."""
        kept = self._kept(self._keepers, template, STORE_KEEP_S)
        if kept is None:
            try:
                kept = door.doc(tsk.TEMPLATE, template).get("modified_by") or ""
            except TenantError as e:
                if e.code not in (403, 404):
                    raise
                kept = ""
            kept = "" if kept in ("Administrator", "Guest") else kept
            self._keep(self._keepers, template, kept)
        return kept

    def finding(self, door, run: dict, row: dict, user: str, at: str, today: datetime.date) -> tuple[str, str]:
        """(the row's open finding, its owner), the finding and the owner's to-do each made once: a retry finds them."""
        found = door.rows(tsk.FINDING_DT, ["name", "finding_owner", "owner"],
                          [["run", "=", run["name"]], ["row", "=", row["name"]], ["status", "=", tsk.F_OPEN]], limit=1)
        owner = (found[0].get("finding_owner") if found else "") or tsk.owner_of(
            row, self.store_owner(door, run.get("store") or ""), self.keeper(door, run.get("template") or ""), user)
        due = tsk.due_of(row, today)
        made = found[0] if found else door.insert(tsk.FINDING_DT, tsk.new_finding(run, row, owner, due, user, at))
        name = made["name"]
        todo = door.rows(tsk.TODO, ["name", "status"], [["reference_type", "=", tsk.FINDING_DT], ["reference_name", "=", name]], limit=1)
        if todo and todo[0].get("status") == "Closed":       # its owner ticked it off, and the item is out of order again
            door.update(tsk.TODO, todo[0]["name"], {"status": "Open"})
        if not todo:
            subj = tsk.subject(run.get("store") or "", run.get("template") or "", row)
            # assigned by the app's own user (the finding's maker): a to-do's rights follow who it is assigned to or by,
            # and the customers' release counts nothing else, so the pass can close it later
            door.insert(tsk.TODO, {"allocated_to": owner, "assigned_by": made.get("owner") or None, "date": due.isoformat(),
                                   "reference_type": tsk.FINDING_DT, "reference_name": name, "priority": "Medium",
                                   "description": tsk.todo_text(subj, due)})
        return name, owner

    def write_row(self, door, site: str, user: str, name: str, row_name: str, change) -> dict:
        """Read the run, apply ``change(row, run, today, at)`` to one row, write the run back with its ``modified``;
        a write refused as stale (someone saved the run between) is read and applied again."""
        for _ in range(WRITES):
            run = self.with_questions(door, self.read_run(door, name))
            takes_answers(run)
            rows = [_row(r) for r in run.get("answers") or []]
            row = next((r for r in rows if r.get("name") == row_name), None)
            if row is None:
                raise _Answer(200, _refused(GONE))
            now = self.site_now(door, site)
            at = now.strftime("%Y-%m-%d %H:%M:%S")
            change(row, run, now.date(), at)
            try:
                saved = door.update(tsk.RUN, name, dict(
                    {"answers": rows, "score": tsk.score(rows), "findings": tsk.findings(rows), "modified": run["modified"]},
                    **({"certified_by": None, "certified_at": None} if run.get("certified_by") else {})))   # sent back
            except TenantError as e:
                if e.kind == STALE:
                    continue
                raise
            return saved
        raise _Answer(200, _refused(BUSY))

    def answer(self, door, site: str, user: str, body: dict) -> dict:
        def change(row, run, today, at):
            try:
                value, result = tsk.grade(row, body.get("answer"))
            except tsk.Refusal as e:
                raise _Answer(200, _refused(str(e))) from None
            row.update(answer=value, result=result, answered_by=user, answered_at=at)
            if result == tsk.FINDING:                # its open finding, or a new one once the last was closed
                row["finding"], row["finding_owner"] = self.finding(door, run, row, user, at, today)
        saved = self.write_row(door, site, user, body.get("run"), body.get("row"), change)
        return {"state": "saved", "run": self.page_run(saved, door, site)}

    def photo(self, door, site: str, user: str, body: dict) -> dict:
        image = body.get("image")
        try:
            raw = base64.b64decode(image, validate=True) if isinstance(image, str) else b""
        except (binascii.Error, ValueError):
            raw = b""
        if not raw.startswith(b"\xff\xd8"):
            raise _Answer(200, _refused("Take the photo again: it did not arrive whole."))
        if len(raw) > PHOTO_MAX:
            raise _Answer(200, _refused("This photo is too big to send. Take it again from a little further away."))
        run_name, row_name = body.get("run"), body.get("row")
        run = self.read_run(door, run_name)
        takes_answers(run)
        row = next((r for r in run.get("answers") or [] if r.get("name") == row_name), None)
        if row is None:
            raise _Answer(200, _refused(GONE))
        digest = hashlib.sha256(raw).hexdigest()[:12]
        words = "".join(c if c.isalnum() else "-" for c in (row.get("question") or "").lower())[:40].strip("-")
        fname = f"{run_name}-{row.get('idx') or 0}-{words}-{digest}.jpg"[:140]   # the item it shows, in the name
        kept = door.rows("File", ["file_url"], [["attached_to_doctype", "=", tsk.RUN], ["attached_to_name", "=", run_name],
                                                ["file_name", "=", fname]], limit=1)
        url = kept[0]["file_url"] if kept else door.insert("File", {
            "file_name": fname, "attached_to_doctype": tsk.RUN, "attached_to_name": run_name, "is_private": 1,
            "content": base64.b64encode(raw).decode(), "decode": 1})["file_url"]

        def change(row, run, today, at):
            row["photo"] = url
            if row.get("kind") == tsk.PHOTO:
                value, result = tsk.grade(row, None, photo=url)
                row.update(answer=value, result=result, answered_by=user, answered_at=at)
        saved = self.write_row(door, site, user, run_name, row_name, change)
        kept = next((r for r in saved.get("answers") or [] if r.get("name") == row_name), {})
        if kept.get("finding"):                     # a photo taken after the No: the finding's owner sees it too
            try:
                if door.doc(tsk.FINDING_DT, kept["finding"]).get("status") == tsk.F_OPEN:
                    door.update(tsk.FINDING_DT, kept["finding"], {"photo": url})
            except TenantError as e:
                if e.code != 404:
                    raise
        return {"state": "saved", "run": self.page_run(saved, door, site)}

    def certify(self, door, site: str, user: str, mode: str, body: dict) -> dict:
        """0.2.0: certification is the run's own workflow step in Desk; a page from before it is told where."""
        if mode != "certify":
            raise _Answer(200, _refused(CERTIFY_ONLY))
        note = body.get("note") if isinstance(body.get("note"), str) else ""
        for _ in range(WRITES):
            run = self.with_questions(door, self.read_run(door, body.get("run")))
            if run.get("status") == tsk.CERTIFIED:
                return {"state": "saved", "run": self.page_run(run, door, site)}
            rows = run.get("answers") or []
            why = tsk.refusal_to_certify(rows)
            if why or not legacy(run):      # 0.2.0: the run's own Certify step; the page only names what is missing
                return _refused(why or CERTIFY_IN_DESK, run=self.page_run(run, door, site))
            # a retailer still on 0.1.2 (its runs have no workflow): certified here, as before, until it updates
            at = self.site_now(door, site).strftime("%Y-%m-%d %H:%M:%S")
            try:
                saved = door.update(tsk.RUN, run["name"], {
                    "status": tsk.CERTIFIED, "certified_by": user, "certified_at": at, "note": note.strip()[:500],
                    "score": tsk.score(rows), "findings": tsk.findings(rows), "modified": run["modified"]})
            except TenantError as e:
                if e.kind == STALE:
                    continue
                raise
            return {"state": "saved", "run": self.page_run(saved, door, site)}
        raise _Answer(200, _refused(BUSY))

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
            site, user, mode, door = self.session(body)
            if verb == "runs":
                store = body.get("store")
                return 200, {"state": "ok", "runs": self.runs(door, site, store) if isinstance(store, str) else []}
            if verb == "run":
                return 200, {"state": "ok", "run": self.page_run(self.with_questions(door, self.read_run(door, body.get("run"))), door, site)}
            if verb == "answer":
                return 200, self.answer(door, site, user, body)
            if verb == "photo":
                return 200, self.photo(door, site, user, body)
            return 200, self.certify(door, site, user, mode, body)
        except _Answer as a:
            return a.code, a.body
        except TenantError as e:
            if e.kind in SET_UP or e.code in (401, 403):
                return 200, {"state": "not_set_up", "why": REFUSED}
            return 503, {"state": "unavailable", "why": UNREACHABLE}

    # ── the quarter-hour pass ──
    def retail_stores(self, door) -> list[str]:
        try:
            rows = door.rows("Warehouse", ["name"], [["custom_is_retail_store", "=", 1], ["is_group", "=", 0],
                                                     ["disabled", "=", 0]], limit=2000)
        except TenantError as e:
            if e.code in (400, 403, 417):         # a site with no retail-store mark: name the stores on the template
                return []
            raise
        return [r["name"] for r in rows]

    def open_runs(self, door, site: str) -> int:
        """Each template opened every day whose *Opens at* has passed gets one run per store today (its stores, else
        every retail store); a run another pass made first is left as it is."""
        now = self.site_now(door, site)
        today = now.date()
        temps = [t for t in door.rows(tsk.TEMPLATE, ["name", "every_day", "opens_at", "due_by", "disabled"],
                                      [["every_day", "=", 1], ["disabled", "=", 0]], limit=500) if tsk.opens_now(t, now)]
        if not temps:
            self.name_runs(door, today)      # runs made in Desk get their title on every pass
            return 0
        have = {r.get("run_key") for r in door.rows(tsk.RUN, ["run_key"], [["run_date", "=", today.isoformat()]],
                                                    limit=10000)}
        retail = None
        made = 0
        for t in temps:
            doc = door.doc(tsk.TEMPLATE, t["name"])
            stores = [s.get("store") for s in doc.get("stores") or [] if s.get("store")]
            if not stores:
                retail = self.retail_stores(door) if retail is None else retail
                stores = retail
            for store in stores:
                run = tsk.new_run(doc, store, today)
                if run["run_key"] in have:
                    continue
                try:
                    door.insert(tsk.RUN, run)
                    made += 1
                except TenantError as e:
                    if e.kind not in TWICE:
                        raise
                have.add(run["run_key"])
        self.name_runs(door, today)
        return made

    def name_runs(self, door, today) -> int:
        """Today's runs made in Desk, or before 0.1.3, get their title (*Pre-opening · Thika Road*), which a phone's run list
        shows instead of the run's number. A site still on an earlier package has no title field: left as it is."""
        try:
            blank = door.rows(tsk.RUN, ["name", "template", "store"], [["run_date", "=", today.isoformat()],
                                                                       ["title", "is", "not set"]], limit=500)
        except TenantError:             # an earlier package (no title field) or any other refusal: the pass goes on
            return 0
        for r in blank:
            door.update(tsk.RUN, r["name"], {"title": tsk.title_of(r.get("template") or "", r.get("store") or "")})
        return len(blank)

    def close_todos(self, door) -> int:
        """The app's open to-dos whose finding is no longer open (resolved or cancelled) are closed."""
        todos = door.rows(tsk.TODO, ["name", "reference_name"], [["reference_type", "=", tsk.FINDING_DT], ["status", "=", "Open"]],
                          limit=2000)
        refs = sorted({t["reference_name"] for t in todos if t.get("reference_name")})
        done = set()
        for part in _chunks(refs):
            done |= {r["name"] for r in door.rows(tsk.FINDING_DT, ["name"], [["name", "in", part], ["status", "!=", tsk.F_OPEN]],
                                                  limit=len(part))}
        closed = 0
        for t in todos:
            if t.get("reference_name") in done:
                door.update(tsk.TODO, t["name"], {"status": "Closed"})
                closed += 1
        return closed

    def close_findings(self, door) -> int:
        """The other way round: an open finding whose to-do its owner closed in Desk (the usual way to finish one) is
        resolved, so no overdue e-mail goes out for a problem already fixed. What the owner wrote under *What was done*
        stays. Where the retailer put a step of their own before *Resolved*, the site refuses the move: the finding stays
        where it is until that step is taken, and the pass goes on. A finding open beside a to-do the app itself closed
        was sent back by the retailer: its to-do opens again."""
        open_ = {r["name"]: r.get("action") for r in door.rows(tsk.FINDING_DT, ["name", "action"], [["status", "=", tsk.F_OPEN]],
                                                               limit=2000)}
        finished, resolved = {}, 0
        for part in _chunks(list(open_)):
            finished.update({r["reference_name"]: r for r in door.rows(
                tsk.TODO, ["name", "reference_name", "modified_by", "assigned_by"], [
                    ["reference_type", "=", tsk.FINDING_DT], ["reference_name", "in", part], ["status", "=", "Closed"]],
                limit=len(part))})
        for name, todo in sorted(finished.items()):
            if todo.get("assigned_by") and todo.get("modified_by") == todo["assigned_by"]:      # the app made and closed it
                door.update(tsk.TODO, todo["name"], {"status": "Open"})
            elif moved(door, tsk.FINDING_DT, name, {     # the workflow's Resolve, which the app's role may take (0.2.0)
                    "workflow_state": tsk.FINDING_RESOLVED, "status": tsk.F_RESOLVED, "action": open_[name] or tsk.CLOSED_FROM_TODO}):
                door.update(tsk.TODO, todo["name"], {"status": "Closed"})     # saved by the app: it is done with
                resolved += 1
        return resolved

    def into_steps(self, door) -> int:
        """An updated retailer's runs and findings from before the workflows: each put in the step its typed Status
        says (the framework starts every record without a step at the first one, Open), through the app's own role. A
        record at any other step was put there by a person, one of the retailer's own steps included: never moved."""
        done = 0
        for dt, status, state in ((tsk.RUN, tsk.CERTIFIED, tsk.RUN_CERTIFIED), (tsk.FINDING_DT, tsk.F_RESOLVED, tsk.FINDING_RESOLVED),
                                  (tsk.FINDING_DT, tsk.F_CANCELLED, tsk.FINDING_CANCELLED)):
            try:
                found = door.rows(dt, ["name"], [["status", "=", status], ["workflow_state", "=", tsk.RUN_OPEN]], limit=500)
            except TenantError as e:
                if e.code == 417:       # a retailer not yet updated has no workflow on these records: nothing to move
                    return done
                raise
            for r in found:
                done += moved(door, dt, r["name"], {"workflow_state": state})
        return done

    def sign_certified(self, door) -> int:
        """A run certified with the workflow's step since the last pass: its Certified by and Certified at, read from that
        step's own save (a certified run is changed by nobody after it but a System Manager), for the report and page. A
        run the retailer moved on to a step of their own first was last saved by someone else: left blank, never signed
        in their name. One sent back loses both (here, or at its next answer), so its next Certify is signed afresh."""
        try:
            done = door.rows(tsk.RUN, ["name", "modified_by", "modified"], [
                ["workflow_state", "=", tsk.RUN_CERTIFIED], ["certified_by", "is", "not set"]], limit=500)
            back = door.rows(tsk.RUN, ["name"], [["status", "=", tsk.OPEN], ["certified_by", "is", "set"]], limit=500)
        except TenantError as e:
            if e.code == 417:           # a retailer not yet updated: the page certified the run and signed it
                return 0
            raise
        for r in back:
            door.update(tsk.RUN, r["name"], {"certified_by": None, "certified_at": None})
        for r in done:
            door.update(tsk.RUN, r["name"], {"certified_by": r.get("modified_by"), "certified_at": r.get("modified")})
        return len(done)

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        claimed = function.Claimed(self.store, seconds) if self.app else None
        for site in (claimed.sites() if claimed else [self.site]):
            try:
                _, door = self.retailer(site, "run")
                if door is None:
                    out[site] = {"state": "not_set_up"}
                    continue
                signed = self.sign_certified(door)      # first: the pass's own writes below never pass for the certifier
                out[site] = {"opened": self.open_runs(door, site), "resolved": self.close_findings(door),
                             "closed": self.close_todos(door), "signed": signed, "in_step": self.into_steps(door)}
            except TenantError as e:
                out[site] = {"error": str(e)}
            finally:
                if claimed:
                    claimed.release(site)
        print(json.dumps({"pass": {s: v for s, v in out.items()}}), flush=True)
        return out

    # ── every call ──
    def csp(self) -> str:
        return ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' blob: data:; "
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
        if path == DOOR:
            return _json(*self.door(headers, raw))
        page = PAGES.get(path.rstrip("/"))
        if page and testcall.is_test(headers):
            return _json(*self.page_test(page, headers, raw))
        if path.startswith("/tsk/api/") and path[len("/tsk/api/"):] in API:
            return _json(*self.api(path[len("/tsk/api/"):], raw))
        return _json(404, {"error": "not found"})

    def door(self, headers, raw: bytes) -> tuple[int, dict]:
        """*Answer this checklist* (TSKDESKDOOR): the run's form opens the Checklists page at that run. Nothing is read: the
        answer is the page's own address with the run in its query, which the site frames with the user's context."""
        site = shops.site_of(headers.get(shops.SITE_HEADER)) if self.app else self.site
        secrets, _ = self.retailer(site or "", "door")
        stamp, sig = headers.get("X-iVendNext-Timestamp") or "", headers.get("X-iVendNext-Signature") or ""
        signed = stamp.isdigit() and abs(self.now() - int(stamp)) <= DOOR_SKEW_S and any(
            s and hmac.compare_digest(base64.b64encode(hmac.new(s, f"{stamp}.".encode() + (raw or b""),
                                                                hashlib.sha256).digest()).decode(), sig) for s in secrets)
        if not signed:
            return 401, {"error": "the signature does not match"}
        if testcall.is_test(headers):
            return testcall.answer("door")
        try:
            ctx = json.loads(raw)["context"]
            (rec,) = ctx["records"]
            if rec.get("doctype") != tsk.RUN or not isinstance(rec.get("name"), str) or not rec["name"]:
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return 400, {"error": "not a press on a run"}
        host = (headers.get("X-Forwarded-Host") or headers.get("Host") or "").split(",")[0].strip()
        if not host:
            return 400, {"error": "no host"}
        return 200, {"open_page": {"url": f"https://{host}/tsk/run/?run={urllib.parse.quote(rec['name'], safe='')}"}}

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


def moved(door, doctype: str, name: str, body: dict) -> int:
    """1 when the site took the step, 0 when it refused the save: its workflow has no such step from where the record is, or
    (on release 26.12.0, after an update that wrote the workflow again) no longer has the state the record is in."""
    try:
        door.update(doctype, name, body)
    except TenantError as e:
        if e.code != REFUSED_SAVE:
            raise
        return 0
    return 1


def _chunks(names: list[str]) -> list[list[str]]:
    out, part, size = [], [], 0
    for n in names:
        if part and size + len(n) > CHUNK_BYTES:
            out.append(part)
            part, size = [], 0
        part.append(n)
        size += len(n) + 4
    return out + ([part] if part else [])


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
    one = ("IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_RUN_SECRET", "IVN_CERTIFY_SECRET")
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in one)):
        raise SystemExit("set IVN_SHOP_URL, IVN_SHOP_KEY, IVN_RUN_SECRET and IVN_CERTIFY_SECRET (one retailer), or "
                         "IVN_LIBRARY_APP with a store (many retailers)")
    svc = Service(conf)
    if once:                                          # one pass, as the hosting's schedule runs it
        svc.pass_all()
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": tsk.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
