"""S38 — *Mark down*: the partner's service behind the shop's Desk button on the Batch list (standard library only).

    POST /press/markdown   the shop's signed press (``desk_action/1``)  →  200 {"message": …, "refresh": true}
    GET  /health           200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many shops: the app template's handshake (shops.py)

On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json "runs": "function"; ``lambda_handler`` below): it only
answers presses.

For the ticked lots it reads, with the app's own integration user's key (that user's rights, never the pressing user's),
the shop's settings (the price list, the hours from UTC), the lots, their items, the item group tree with its markdown
steps, the list's currency, the shop's other selling lists in that currency and those items' general prices on them (a
price made for one customer or one supplier is never asked for: ``markdown.GENERAL``). Then, lot by lot, it writes each
lot's own price (the item's price less the step's percent, valid until the lot's expiry date, noted as the app's own; on
each other list the same percent off that list's own price), changes it when the lot reached its last step, and removes
it when the lot is past its date, out of stock or out of every step. A price the shop typed for a lot is never changed.
Then it removes up to ``SWEEP`` of its own prices whose date has passed, anywhere, and
answers. A press repeated (a retry, a second click, two copies of the function) finds the prices already right and
writes nothing; an update carries the row's ``modified`` as read, so it never writes over someone's edit. A press stops
writing after ``BUDGET_S`` seconds and says how many are left: the shop waits at most 10 seconds.

ONE SHOP (an env file):
    PP_BASE, PP_KEY, PP_SECRET (the integration user), PP_POINT_SECRET (handed back at install as pp_exm:sub:markdown),
    PP_PORT (8150)
MANY SHOPS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_exm), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
EXM_PREFIX (default PP EXM; IVENDNEXT EXM for the library's app) · PORT (default 8080)

    python3 service/app.py service/.env.local
"""

from __future__ import annotations

import http.client
import json
import os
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
import asked  # noqa: E402
import function  # noqa: E402
import markdown  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

SUB = "markdown"        # the manifest's extension_subscriptions[].key; its secret is "<app>:sub:markdown"
STALE = "TimestampMismatchError"     # the shop's refusal of a write whose ``modified`` is not the row's own
BUDGET_S = 5.0          # no new write is started after this: the shop waits 10 seconds at most, and a hosted function's
                        # cold start (about 2.5 s, APPF run 9) comes before this clock starts
PRESS_S = 7.0           # every site call of one press may take what is left of this: the shop waits 10 seconds, a hosted
                        # function's cold start (about 2.5 s) comes first, and the answer needs a moment
SWEEP = 20              # expired prices of the app's own removed per press, at most
APP_NAME = "Mark down"
NOT_SET_UP = (f"{APP_NAME} is not set up yet: no key from this shop has reached it. Ask your manager to check that the "
              "app's user has its key and, if the site could not reach the app, or a key was lost or changed, to press Connect again on the app.")
REFUSED = f"{APP_NAME} may not read or change prices. Ask your manager to check the app's user, its role and its API key."
CONNECT_AGAIN = " Then press Connect again on the app."    # many shops: a new key reaches the service only that way
NO_SETTINGS = ("Mark down has no price list yet. Ask your manager to open the settings record Default and choose the "
               "price list your tills sell from.")


def bad_list(price_list: str) -> str:
    return markdown._fit(f"Mark down cannot use the price list {price_list}: it is not a selling price list that is "
                         "switched on. Ask your manager to choose another in the settings record Default.")


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = ""):
        super().__init__(msg)
        self.code = code            # the shop's HTTP status, when it answered one
        self.kind = kind            # the shop's error type (exc_type), never its message


class KeyRefused(TenantError):
    """No key of the app's reached the service yet, or the site answered 401 or 403 to it: *Test connection* then says to press *Connect again*."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


def _kind(e: urllib.error.HTTPError) -> str:
    """The shop's error type from its error body (``exc_type``): a name the service branches on, never shown."""
    try:
        kind = json.loads(e.read(64 * 1024) or b"{}").get("exc_type")
    except (OSError, ValueError, http.client.HTTPException, AttributeError):
        return ""
    return kind if isinstance(kind, str) and kind.isidentifier() else ""


class Tenant:
    """The service's only door into iVendNext: the record API, as the integration user (token key:secret)."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = 3, clock=time.monotonic):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"
        self.clock, self.until = clock, None        # until: the press's deadline, while one runs (Service.timed)

    def _timeout(self) -> float:
        """One call's time: what is left of the press, so a slow site's read is not given up while the shop still waits;
        outside a press, ``timeout``."""
        if self.until is None:
            return self.timeout
        left = self.until - self.clock()
        if left <= 0:
            raise TenantError("out of time")
        return left

    @staticmethod
    def address(base: str, path: str, query: dict | None = None) -> str:
        url = f"{base}/api/resource/" + "/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))
        return url + ("?" + urllib.parse.urlencode({k: json.dumps(v) if not isinstance(v, (str, int)) else v
                                                    for k, v in query.items()}) if query else "")

    def _call(self, method: str, path: str, body: dict | None = None, query: dict | None = None) -> dict:
        url = self.address(self.base, path, query)
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=self._timeout()) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise (KeyRefused if e.code in (401, 403) else TenantError)(f"{method} {path.split('/')[0]} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds URLError, timeouts, TLS
            raise TenantError(f"{method} {path.split('/')[0]} -> {type(e).__name__}") from None   # the outcome is unknown

    def _data(self, method: str, path: str, body: dict | None = None, query: dict | None = None, kind=dict):
        try:
            data = self._call(method, path, body, query)["data"]
        except (KeyError, TypeError):
            raise TenantError(f"{method} {path.split('/')[0]} -> an answer with no data") from None
        if not isinstance(data, kind):
            raise TenantError(f"{method} {path.split('/')[0]} -> an answer with no data")
        return data

    def doc(self, doctype: str, name: str) -> dict:
        return self._data("GET", f"{doctype}/{name}")

    def rows(self, doctype: str, fields: list, filters: list, limit: int = 0) -> list:
        got = self._data("GET", doctype, query={"fields": fields, "filters": filters, "limit_page_length": limit}, kind=list)
        if gone := asked.left_out(got, fields):         # never "no steps": the markdown prices already made would be deleted
            raise KeyRefused(f"GET {doctype} -> no {gone[0]}: the app's role may not read it", 403)
        return got

    def create(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body)

    def delete(self, doctype: str, name: str) -> None:
        self._call("DELETE", f"{doctype}/{name}")


def tenant_of(url: str, key: str) -> Tenant:
    """A shop's door from the key the shop's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def _warning(body: str) -> dict:
    return {"message": {"title": APP_NAME, "body": body, "level": "warning"}}


PRICE_FIELDS = ["name", "item_code", "price_list", "uom", "packing_unit", "batch_no", "price_list_rate", "valid_from", "valid_upto",
                "note", "modified"]        # read with markdown.GENERAL: never a customer's or a supplier's row


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, clock=time.monotonic, now=None):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("EXM_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's fields are not the sample's: every group would read empty
            raise SystemExit("IVN_LIBRARY_APP is set but EXM_PREFIX is not (IVENDNEXT EXM for the App library's app)")
        markdown.use_prefix(prefix or "PP EXM")
        self.settings = f"{markdown.PREFIX} Settings"
        self.tenants, self.clock, self.now = tenants, clock, now
        if self.app:                                    # many shops: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one shop, from the settings
            self.secret, self.tenant = oneshop.settings(conf, ["PP_POINT_SECRET"])["PP_POINT_SECRET"], tenant
        self._lock = threading.Lock()    # one shop: one press at a time

    def caller(self, headers) -> tuple[str, list[str], object | None]:
        """(the shop's name, the secrets its press may be signed with, its door: None until it handed over a user's key)."""
        if not self.app:
            return "-", [self.secret], self.tenant
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{SUB}")]
        users = sorted(k for k in (record or {}).get("secrets") or {}
                       if k.startswith("user:"))
        door = self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None
        return site or "", secrets, door

    def write(self, door, w) -> str:
        """One write; ``""`` when it landed, else the outcome that names why not (never the shop's own text)."""
        try:
            if w[0] == "create":
                door.create("Item Price", w[1])
            elif w[0] == "update":
                door.update("Item Price", w[1]["name"], w[2])
            else:
                door.delete("Item Price", w[1]["name"])
        except TenantError as e:
            if e.kind == STALE or (w[0] == "delete" and e.code == 404):   # someone changed it, or it is already gone
                return "changed" if e.kind == STALE else ""
            if e.code in (409, 417):        # the shop's own refusal (a duplicate written by a second press, a date)
                return "changed" if e.kind in ("DuplicateEntryError", "ItemPriceDuplicateItem") else "refused"
            raise
        return ""

    @staticmethod
    def named(door, doctype: str, fields: list, key: str, names: list, more=()) -> list:
        """One list read for ``names``, in as many calls as keep each address short enough for a site (``chunks``)."""
        return [r for part in markdown.chunks(names, markdown.NAMES_BYTES)
                for r in door.rows(doctype, fields, [[key, "in", part], *more])]

    def mark_down(self, door, lots: list[str]) -> dict:
        t0 = self.clock()
        try:
            settings = door.doc(self.settings, "Default")
        except TenantError as e:
            if e.code == 404:
                return _warning(NO_SETTINGS)
            raise
        price_list = settings.get("price_list")
        if not price_list:
            return _warning(NO_SETTINGS)
        try:
            pl = door.doc("Price List", price_list)
        except TenantError as e:
            if e.code == 404:
                return _warning(bad_list(price_list))
            raise
        if not pl.get("selling") or not pl.get("enabled"):
            return _warning(bad_list(price_list))
        try:            # the currency's own digits: never guessed, a price rounded to the wrong grain is a wrong price
            exponent = markdown.exponent_of(door.doc("Currency", pl.get("currency") or "-").get("number_format"))
        except TenantError as e:
            if e.code == 404:
                return _warning(bad_list(price_list))
            raise
        # the shop's other selling lists in the same currency (a member list): a customer on one is priced from it alone
        others = tuple(sorted({r["name"] for r in door.rows("Price List", ["name"], [
            ["selling", "=", 1], ["enabled", "=", 1], ["currency", "=", pl.get("currency") or "-"]])
            if isinstance(r, dict) and isinstance(r.get("name"), str) and r["name"] != price_list}))
        hours = settings.get("hours_from_utc")
        today = markdown.today_at(hours if isinstance(hours, (int, float)) else 0, self.now)
        got = {r["name"]: r for r in self.named(door, "Batch", ["name", "item", "expiry_date", "batch_qty", "disabled"],
                                                "name", lots) if isinstance(r, dict) and r.get("name")}
        items = sorted({r.get("item") for r in got.values() if r.get("item")})
        item_rows = {r["name"]: r for r in self.named(door, "Item", ["name", "item_group", "item_name", "stock_uom"],
                                                      "name", items) if isinstance(r, dict) and r.get("name")}
        groups = markdown.groups_of(door.rows("Item Group", ["name", "lft", "rgt", *markdown.DAYS, *markdown.PCT], []))
        prices = [r for part in markdown.chunks([price_list, *others], markdown.LISTS_BYTES)
                  for r in self.named(door, "Item Price", PRICE_FIELDS, "item_code", items,
                                      [["price_list", "in", part], *markdown.GENERAL])]
        outcomes, done, shown, waiting, wrote = {}, 0, [], [], 0
        for name in lots:
            lot = got.get(name) or {"name": name}
            outcome, writes = markdown.plan(lot, item_rows.get(lot.get("item")), prices, groups, today, price_list,
                                            exponent, others)
            late = False
            for w in writes:            # a lot has a write a selling list: a chain with a list a store may need more than one press
                late = bool(wrote) and self.clock() - t0 > BUDGET_S
                if late:
                    break
                wrote += 1
                why = self.write(door, w)
                if why:
                    outcome = why
                    break
            if late:                    # not counted as done: the next press finds the lists already right and writes the rest
                break
            if outcome == "not_due":        # say why, and when, never a bare count (APPDESKWORDS)
                expiry = markdown.date_of(lot.get("expiry_date"))
                if expiry and expiry < today:
                    outcome = "past"
                elif lot.get("disabled") or (isinstance(lot.get("batch_qty"), (int, float)) and lot["batch_qty"] <= 0):
                    outcome = "idle"
            outcomes[outcome] = outcomes.get(outcome, 0) + 1
            done += 1
            item = item_rows.get(lot.get("item")) or {}
            now = markdown.shown_price(name, prices, writes, price_list, item.get("stock_uom")) \
                if outcome in ("marked", "already") else None
            if now:         # what the lot rings at now, and before, so the person who pressed sees both prices
                was = markdown.was_price(lot.get("item"), prices, price_list, today, now[2], item.get("stock_uom"))
                since = None
                if outcome == "already":    # the press found it marked down: say since when (the re-walk of 14 Dec)
                    unit = now[2] or item.get("stock_uom")       # the unit of the price the answer shows
                    mine = [r for r in prices if r.get("batch_no") == name and markdown.own(r)
                            and (r.get("price_list") or price_list) == price_list and (r.get("uom") or unit) == unit]
                    since = max((r.get("valid_from") or "" for r in mine), default="") or None
                shown.append((name, item.get("item_name") or lot.get("item") or "", *now, was, since))
            elif outcome == "not_due":
                due = markdown.due_of(lot, item, groups)
                if due is None:             # no First markdown on its item group: never "not yet due" (the walk of 14 Dec)
                    outcomes["not_due"] -= 1
                    outcomes["no_steps"] = outcomes.get("no_steps", 0) + 1
                waiting.append((name, item.get("item_name") or lot.get("item") or "", due, ""))
        swept = 0
        if self.clock() - t0 <= BUDGET_S:
            old = door.rows("Item Price", ["name", "note", "valid_upto"],
                            [["note", "like", markdown.PREFIX + ": %"], ["valid_upto", "<", today.isoformat()],
                             *markdown.GENERAL])
            for r in [r for r in old if isinstance(r, dict) and markdown.own(r)][:SWEEP]:
                if self.clock() - t0 > BUDGET_S:
                    break
                if not self.write(door, ("delete", r)):
                    swept += 1
        return markdown.answer(outcomes, done, len(lots), swept, shown, pl.get("currency") or "", exponent, waiting)

    def timed(self, door, lots: list[str]) -> dict:
        """``mark_down`` with every site call sharing one deadline, ``PRESS_S`` from now."""
        if not isinstance(door, Tenant):
            return self.mark_down(door, lots)
        door.until = door.clock() + PRESS_S
        try:
            return self.mark_down(door, lots)
        finally:
            door.until = None

    def readable(self, door):
        """Raises unless a press could be worked now: the record types it reads, asked for a record that is not there, and any one item,
        item group and currency with what a press needs of it: without *Read* a site still lists those three, by name alone."""
        if door is None:
            raise KeyRefused("the shop has not handed over its integration user's key")
        for kind in (self.settings, "Price List", "Batch", "Item Price"):
            door.rows(kind, ["name"], [["name", "=", "-"]])
        for kind, fields in (("Currency", ["number_format"]), ("Item", ["stock_uom"]), ("Item Group", ["lft", *markdown.DAYS])):
            door.rows(kind, ["name", *fields], [], 1)

    def press(self, headers, raw: bytes) -> tuple[int, dict]:
        try:
            site, secrets, door = self.caller(headers)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(markdown.verify(ts, sig, raw, s) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; nothing is done, only whether it could be
            return testcall.answer(SUB, lambda: self.readable(door), KeyRefused)
        try:
            body = json.loads(raw)
            lots = markdown.lots_of(body)
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if door is None:
            return 200, _warning(NOT_SET_UP)
        try:
            if not self.app:
                with self._lock:        # one shop: one press at a time
                    return 200, self.timed(door, lots)
            return 200, self.timed(door, lots)
        except TenantError as e:
            if e.code in (401, 403):    # the shop refused the app's user: say so, and in our log what it refused
                print(json.dumps({"refused": str(e)}), flush=True)
                return 200, _warning(REFUSED + (CONNECT_AGAIN if self.app else ""))
            # the shop tells the user "did not answer in time. Check the record before you try again": true, because
            # some prices may have been written; a second press finds them right and writes nothing
            return 502, {"error": str(e)}

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
        """One call: (status, answer). The web server below and the function entry both call this."""
        if method == "GET":
            return (200, {"ok": 1}) if path == "/health" else (404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return shops.handle(self.store, self.app, path, headers, raw)
        if path == "/press/markdown":
            return self.press(headers, raw)
        return 404, {"error": "not found"}


def _log(log, rid: str, path: str, code: int, t0: float):
    """One line per call: never the body, the context, a secret or a signature."""
    log.write(json.dumps({"request": rid, "route": path[:40], "status": code, "ms": int((time.monotonic() - t0) * 1000)}) + "\n")
    log.flush()


def make_handler(svc: Service, log=sys.stderr):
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

    return Handler


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
    """The function's call: the answer, and one log line."""
    t0 = time.monotonic()
    code, out = svc.handle(method, path, headers, raw)
    _log(sys.stdout, (headers.get("X-iVendNext-Request-Id") or "-")[:40], path, code, t0)
    return code, out


# As a function on CitiXsys hosting (app.json "runs": "function"; guide chapter 1a): settings from the environment.
lambda_handler = function.entry(lambda: Service(dict(os.environ)), handle)


def env(path: str) -> dict:
    out = {}
    for line in open(path):
        if "=" in line and not line.startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            out[k] = v
    return out


def main():
    conf = dict(os.environ, **(env(sys.argv[1]) if len(sys.argv) > 1 else {}))
    if oneshop.many(conf):
        svc = Service(conf)
    elif all(oneshop.value(conf, k) for k in ("PP_BASE", "PP_KEY", "PP_SECRET", "PP_POINT_SECRET")):
        svc = Service(conf, Tenant(conf["PP_BASE"], conf["PP_KEY"], conf["PP_SECRET"]))
    else:
        raise SystemExit("set PP_BASE, PP_KEY, PP_SECRET and PP_POINT_SECRET (one shop), or IVN_LIBRARY_APP with a store "
                         "(many shops): the app does not start without a way to check a press")
    srv = ThreadingHTTPServer(("0.0.0.0", int(conf.get("PP_PORT") or conf.get("PORT") or 8150)), make_handler(svc))
    print(f"s38 mark down on :{srv.server_port} ({'many shops, ' + svc.app if svc.app else 'one shop'}, "
          f"prefix {markdown.PREFIX})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
