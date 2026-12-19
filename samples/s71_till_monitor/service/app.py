#!/usr/bin/env python3
"""S71 — *Till estate monitor*: the service that works out every till's row (standard library only).

    a schedule ``pass`` (every 15 minutes): for each connected retailer, reads every enrolled till device, the tills
                        and stores, the open days and the closings still Queued or Failed, works out each device's row
                        (``tem.assess``) and writes only the rows that changed; a device no longer enrolled loses its row
    GET  /health        200 {"ok": 1, "zones": …}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

There is nothing to press: the retailer opens the list in iVendNext Desk. Every read and write is made with the app's own
integration user's key (that user's rights): read on Retail Device Trust, POS Terminal, POS Profile, Warehouse, POS
Opening Entry, POS Closing Entry and System Settings, the app's own *Till status* rows, and (since 0.2, where the
retailer gives it Read) iVendNext Handheld's own *Handheld Device Trust*. It reads no customer, no
sale and no amount, and keeps nothing between passes.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_tem), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
TEM_PREFIX (default PP TEM; IVENDNEXT TEM for the library's app)

    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
    python3 service/app.py service/.env.local            # the web server (health and the handshake)
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``) is S68's (``samples/s68_daily_flash/service/app.py``), the pass S66's, kit ``main`` ``210c6b5d``:
a defect here is a defect there — report it on the Partner Programme's board.
"""

from __future__ import annotations

import concurrent.futures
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
import tem  # noqa: E402

READ_S = 30.0                        # one read in the pass, where nobody waits
READERS = 8                          # reads at once: the pass's eight reads go side by side
WRITERS = 4                          # row writes at once
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (its own default)


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code = code            # the retailer's HTTP status, when it answered one
        self.kind = kind            # the retailer's error type (exc_type), never its message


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
    """The service's only door into iVendNext: the record API, as the integration user."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = READ_S):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _open(self, method: str, url: str, what: str, body: bytes | None) -> dict:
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
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {what} -> {type(e).__name__}") from None

    def _url(self, path: str, query: dict | None = None) -> str:
        url = f"{self.base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        if query:
            url += "?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                 for k, v in query.items()})
        return url

    def _data(self, method: str, path: str, body: dict | None = None, query: dict | None = None, kind=dict):
        what = path.split("/")[0]
        try:
            data = self._open(method, self._url(path, query), what,
                              json.dumps(body).encode() if body is not None else None)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"{method} {what} -> an answer with no data") from None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {what} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str) -> dict:
        return self._data("GET", f"{doctype}/{name}")

    def rows(self, doctype: str, fields: list, filters: list) -> list:
        query = {"fields": fields, "filters": filters, "limit_page_length": 0}
        return [r for r in self._data("GET", doctype, query=query, kind=list) if isinstance(r, dict)]

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body)

    def delete(self, doctype: str, name: str) -> None:
        self._open("DELETE", self._url(f"{doctype}/{name}"), doctype, None)


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def zone_of(name: str):
    for n in (name, SITE_DEFAULT_ZONE):
        try:
            return zoneinfo.ZoneInfo(n)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError, TypeError):
            continue
    return datetime.timezone.utc


def zones_ok() -> bool:
    try:
        zoneinfo.ZoneInfo("Africa/Nairobi")
        return True
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return False


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("TEM_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but TEM_PREFIX is not (IVENDNEXT TEM for the App library's app)")
        tem.use_prefix(prefix or "PP TEM")
        self.tenants, self.now = tenants, now
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY"])
            self.site = (urllib.parse.urlsplit(one["IVN_SHOP_URL"]).netloc or "").lower()
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])

    def door(self, site, store=None):
        """The retailer's door: None until its site handed over the app's user's key."""
        if not self.app:
            return self.tenant if site == self.site else None
        record = (store or self.store).get(site)
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None

    @staticmethod
    def together(calls: list, most: int = READERS) -> list:
        """Each call's answer, in order, the calls made side by side; the first failure is raised."""
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(most, len(calls)))) as pool:
            return list(pool.map(lambda f: f(), calls))

    def read(self, door) -> dict:
        """Everything a pass needs, read side by side: a retailer far from the hosting pays one round of waits."""
        alerts = tem.field("alerts_to")
        names = ["devices", "tills", "profiles", "stores", "openings", "closings", "kept"]
        got = self.together([
            lambda: door.rows("Retail Device Trust", tem.DEVICE_FIELDS, [["status", "=", "Enrolled"]]),
            lambda: door.rows("POS Terminal", ["name", "store", "hardware_id"], []),
            lambda: door.rows("POS Profile", ["name", "warehouse"], []),
            # every store, not only those with someone named: a row may name only a store the site still has (0.3)
            lambda: door.rows("Warehouse", ["name", alerts], []),
            lambda: door.rows("POS Opening Entry", tem.OPENING_FIELDS, [["docstatus", "=", 1], ["status", "=", "Open"]]),
            # every closing still Queued or Failed, whatever its day: its till day stays Open until it is merged
            lambda: door.rows("POS Closing Entry", tem.CLOSING_FIELDS, [["status", "in", ["Queued", "Failed"]]]),
            # every field: a site still on 0.1 has no ``kind``, and a read naming it would be refused (417)
            lambda: door.rows(tem.STATUS, ["*"], []),
            lambda: self.handhelds(door),
        ])
        out = dict(zip(names + ["handhelds"], got))
        out["zone"] = (door.doc("System Settings", "System Settings") or {}).get("time_zone") or SITE_DEFAULT_ZONE
        return out

    @staticmethod
    def handhelds(door) -> list:
        """0.2: iVendNext Handheld's enrolled devices; none on a site without Handheld, or where the app's role has not
        been given Read on Handheld Device Trust (a refusal is no Handheld, never a failed pass)."""
        try:
            return door.rows(tem.HH_DOCTYPE, tem.HH_FIELDS, [["status", "in", ["Enrolled"]]])
        except TenantError as e:
            if e.code in (403, 404, 417):
                if e.code == 417:       # the record answered but refused the read: a field drifted, say so (403 and
                    print(json.dumps({"handheld_read": str(e)}), flush=True)    # 404 are every site without Handheld)
                return []
            raise

    def pass_site(self, door) -> dict:
        """One retailer: every enrolled device's row worked out, and only the changed ones written."""
        got = self.read(door)
        now = datetime.datetime.fromtimestamp(self.now(), zone_of(got["zone"])).replace(tzinfo=None)
        rows = tem.assess(got["devices"],
                          {t["name"]: {"store": t.get("store") or "", "hardware_id": t.get("hardware_id") or ""}
                           for t in got["tills"] if t.get("name")},
                          {p["name"]: p.get("warehouse") or "" for p in got["profiles"] if p.get("name")},
                          tem.days_by_till(got["openings"], got["closings"]),
                          {w["name"]: w.get(tem.field("alerts_to")) or "" for w in got["stores"] if w.get("name")},
                          now)
        if not got["kept"] or any(tem.SINCE_0_2 in r for r in got["kept"]):     # 0.2's site (or none kept yet)
            rows.update(tem.assess_handhelds(got["handhelds"], {w["name"]: w.get(tem.field("alerts_to")) or ""
                                                                  for w in got["stores"] if w.get("name")}, now))
        else:                           # 0.1's site: no kind to write, no Handheld row
            for r in rows.values():
                r.pop(tem.SINCE_0_2, None)
        tem.drop_gone_stores(rows, {w["name"] for w in got["stores"] if w.get("name")})
        make, write, gone = tem.plan(got["kept"], rows)
        out = {"made": 0, "written": 0, "deleted": 0, "failed": 0, **tem.summary(rows)}

        def step(kind, call):
            def run():
                try:
                    call()
                    return kind
                except TenantError as e:
                    print(json.dumps({"row_failed": kind, "error": str(e)}), flush=True)
                    return "failed"
            return run

        calls = ([step("made", lambda r=r: door.insert(tem.STATUS, r)) for r in make]
                 + [step("written", lambda n=n, d=d: door.update(tem.STATUS, n, d)) for n, d in write]
                 + [step("deleted", lambda n=n: door.delete(tem.STATUS, n)) for n in gone])
        for kind in (self.together(calls, WRITERS) if calls else []):
            out[kind] += 1
        return out

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        claimed = function.Claimed(self.store, seconds) if self.app else None
        for site in (claimed.sites() if claimed else [self.site]):
            try:
                door = self.door(site, claimed)
                out[site] = self.pass_site(door) if door else {"state": "not_set_up"}
            except TenantError as e:
                out[site] = {"error": str(e)}
            finally:
                if claimed:
                    claimed.release(site)
        print(json.dumps({"pass": out}), flush=True)
        return out

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        """Every call: (status, body, headers). The web server and the function entry both use it."""
        path = path.split("?", 1)[0]
        if method == "GET":
            return _json(200, {"ok": 1, "zones": zones_ok()}) if path == "/health" else _json(404, {"error": "not found"})
        if method == "POST" and self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        return _json(404, {"error": "not found"})


def _json(code: int, body: dict) -> tuple[int, bytes, dict]:
    return code, json.dumps(body).encode(), {"Content-Type": "application/json", "Cache-Control": "no-store",
                                             "X-Content-Type-Options": "nosniff"}


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
    """One call, and one log line (the route, the status and the time; never the body or a key)."""
    t0 = time.monotonic()
    code, body, hdrs = svc.handle(method, path, headers, raw)
    print(json.dumps({"route": path.split("?", 1)[0][:20], "status": code,
                      "ms": int((time.monotonic() - t0) * 1000)}), flush=True)
    return code, body, hdrs


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _answer(self, method: str):
            raw = b""
            if method == "POST":
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            code, body, hdrs = handle(svc, method, self.path, self.headers, raw)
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

        def log_message(self, fmt, *args):     # the server's own access line carries the path; keep it off
            pass

    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


_KEPT: dict = {}   # the function's settings, opened on the first call of each copy and kept while it lives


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
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY"))):
        raise SystemExit("set IVN_SHOP_URL and IVN_SHOP_KEY (one retailer), or IVN_LIBRARY_APP with a store (many "
                         "retailers)")
    svc = Service(conf)
    if once:                                          # one pass, as the hosting's schedule runs it
        svc.pass_all()
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": tem.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
