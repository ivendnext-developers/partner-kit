"""S28 — one service for both doors of the app ``pp_mhs`` (standard library only).

    POST /mhs/merge                 the shop's signed press of *Merge counts* (``desk_action/1``) → the answer
    GET  /mhs/history/              the customer history page (``history.html``); the shop opens it with ``#ctx=…``
    GET  /mhs/history/ivn-kit.css   the design kit, served from the kit's ``kit/design/`` (a partner copies it beside)
    POST /mhs/history/api/open      {ctx} → the context checked (signature · expiry), then the visits

Both doors work through the shop's record API with the service's own key (the app's integration user), and both read
the one settings record ``PP MHS Settings`` named ``Default``: the merge rule and how many sales the page shows.

    python3 service/app.py service/.env.local
    env: PP_BASE, PP_KEY, PP_SECRET (the integration user), PP_ACTION_SECRET (pp_mhs:sub:merge, handed back once at
         install), PP_PAGE_SECRET (pp_mhs:sub:history), PP_PORT (8133)

On CitiXsys hosting it runs as a FUNCTION for many sites (app.json; ``lambda_handler`` below): each site connects itself
(``shops.py``) and hands over its secrets and the key of the app's own user. A press names its site; a page's context is
signed for its site. A copy of the function remembers the contexts it saw.
"""

from __future__ import annotations

import http.client
import json
import os
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(SAMPLE)), "tools", "app_template", "service"))   # the test call
import function  # noqa: E402
import history  # noqa: E402
import merge  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402

SETTINGS = "PP MHS Settings"
NOT_SET_UP = "This app is not set up yet: its user's key has not reached it. Ask your manager to press Connect again on the app."
DESIGN = [os.path.join(HERE, "design"), os.path.join(SAMPLE, "..", "..", "kit", "design")]   # a copy beside, else the kit's


class ShopError(Exception):
    def __init__(self, text: str, status: int = 0):
        super().__init__(text)
        self.status = status


class Shop:
    """The service's only door into iVendNext: the record API, as the app's integration user (token key:secret)."""

    def __init__(self, base: str, key: str, secret: str, timeout: float = 4):
        self.base, self.timeout, self._auth = base.rstrip("/"), timeout, f"token {key}:{secret}"

    def _call(self, method: str, path: str, params: dict | None = None, body: dict | None = None) -> dict:
        url = f"{self.base}/api/resource/{urllib.parse.quote(path)}"
        if params:
            # lists as JSON, text as it is: a JSON-quoted order_by is ignored by the shop (read on a sandbox, 2026-10-16)
            url += "?" + urllib.parse.urlencode({k: v if isinstance(v, str) else json.dumps(v) for k, v in params.items()})
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            raise ShopError(f"{method} {path} -> HTTP {e.code}", e.code) from None
        except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
            raise ShopError(f"{method} {path} -> {e}") from None

    def _list(self, doctype: str, **params) -> list[dict]:
        return self._call("GET", doctype, params)["data"]

    # ── the merge ──
    def count(self, name: str) -> dict:
        return self._call("GET", f"{merge.COUNT}/{name}")["data"]

    def merged_by(self, key: str) -> str | None:
        rows = self._list(merge.COUNT, filters=[[merge.KEY_FIELD, "=", key]], fields=["name"], order_by="creation asc",
                          limit_page_length=1)
        return rows[0]["name"] if rows else None

    def create_count(self, doc: dict) -> str:
        return self._call("POST", merge.COUNT, body=doc)["data"]["name"]

    def comments(self, name: str) -> list[str]:
        rows = self._list("Comment", filters=[["reference_doctype", "=", merge.COUNT], ["reference_name", "=", name],
                                              ["comment_type", "=", "Comment"]], fields=["content"], limit_page_length=100)
        return [r.get("content") or "" for r in rows]

    def add_comment(self, name: str, text: str) -> None:
        self._call("POST", "Comment", body={"comment_type": "Comment", "reference_doctype": merge.COUNT,
                                            "reference_name": name, "content": text})

    # ── both ──
    def settings(self) -> dict:
        try:
            return self._call("GET", f"{SETTINGS}/Default")["data"]
        except ShopError as e:
            if e.status == 404:            # no record yet: the defaults
                return {}
            raise

    # ── the history ──
    def sales(self, doctype: str, customer: str, count: int) -> list[dict]:
        filters = [["customer", "=", customer], ["docstatus", "=", 1]]
        fields = ["name", "customer", "docstatus", "posting_date", "posting_time"]
        if doctype == history.SI:
            filters += [["is_consolidated", "=", 0], ["is_opening", "!=", "Yes"]]
            fields += ["is_consolidated", "is_opening"]
        else:
            filters.append(["transaction_mode", "not in", list(history.NOT_A_VISIT)])
            fields += ["is_return", "transaction_mode", history.PREVIOUS]
        return self._list(doctype, filters=filters, fields=fields, order_by="posting_date desc, posting_time desc",
                          limit_page_length=count)

    def billed(self, invoices: list[str]) -> set:
        """The Sales Invoices among these that bill an order taken at the till: the order is the visit."""
        if not invoices:
            return set()
        of: dict = {}
        for r in self._list(history.SI, filters=[["name", "in", invoices]], fields=["name", "items.sales_order as sales_order"], limit_page_length=0):
            if r.get("sales_order"):
                of.setdefault(r["sales_order"], set()).add(r["name"])
        if not of:
            return set()
        rows = self._list(history.POS, filters=[["custom_sale_order_reference_number", "in", sorted(of)]],
                          fields=["custom_sale_order_reference_number as sales_order"], limit_page_length=0)
        return {name for r in rows for name in of.get(r.get("sales_order"), ())}

    def sale(self, doctype: str, name: str) -> dict:
        return self._call("GET", f"{doctype}/{name}")["data"]

    def full_names(self, users: list[str]) -> dict:
        if not users:
            return {}
        rows = self._list("User", filters=[["name", "in", users]], fields=["name", "full_name"],
                          limit_page_length=len(users))
        return {r["name"]: r.get("full_name") or r["name"] for r in rows}


class Service:
    def __init__(self, conf: dict, shop):
        self.action_secret, self.page_secret, self.shop = conf["PP_ACTION_SECRET"], conf["PP_PAGE_SECRET"], shop
        self._lock = threading.Lock()     # one merge at a time: a retry racing its first try finds its draft

    # ── the Desk button ──
    def press(self, headers, raw: bytes) -> tuple[int, dict]:
        why = merge.verify(headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature"), raw,
                           self.action_secret)
        if why:
            return 401, {"error": why}
        if testcall.is_test(headers):     # checked as a real press; the merge itself does not run
            return testcall.answer("merge")
        try:
            ctx = merge.context_of(json.loads(raw))
        except ValueError as e:
            return 400, {"error": str(e)}
        names, key = [r["name"] for r in ctx["records"]], ctx["idempotency_key"]
        with self._lock:
            try:
                made = self.shop.merged_by(key)
                if made:                  # a retry from the same dialog: answer about the draft that exists
                    self._comment(names, made)
                    return 200, merge.answer(made, names, len(self.shop.count(made).get("items") or []))
                with ThreadPoolExecutor(max_workers=6) as pool:  # each read is a round trip: Desk waits 10 s at most
                    settings = pool.submit(self.shop.settings)
                    docs = list(pool.map(self.shop.count, names))  # re-read: the saved record, never the press's copy
                why = merge.refusal(docs)
                if why:
                    return 200, merge.refused(why)
                doc = merge.plan(docs, (settings.result().get("merge_rule") or merge.SUM), key)
                made = self.shop.create_count(doc)
                self._comment(names, made, fresh=True)
            except (ShopError, ValueError) as e:
                # a non-2xx: Desk says "did not answer in time. Check the record before you try again" — true, as the
                # draft may exist; the same key's retry finds it and writes no second one
                return 502, {"error": str(e)}
        return 200, merge.answer(made, names, len(doc["items"]))

    def _comment(self, sources: list[str], made: str, fresh: bool = False) -> None:
        """``merged into <name>`` on each source, once. A fresh draft has no comment yet, so only a retry looks first
        (each look is a round trip, and Desk waits at most 10 seconds for the whole press)."""
        text = merge.comment_text(made)

        def one(s):
            if s != made and (fresh or text not in self.shop.comments(s)):
                self.shop.add_comment(s, text)
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(one, sources))                  # list(): a failed comment raises here, so the press says so

    # ── the page ──
    def open(self, data: dict) -> tuple[int, dict]:
        payload, why = history.read_context(data.get("ctx"), self.page_secret)
        if not payload:
            return 403, {"error": why}
        out = {"theme": payload.get("theme"), "lang": payload.get("lang"), "on": "till" if "sale" in payload or payload.get("pos_profile") else "desk"}
        customer = history.customer_of(payload)
        if not customer:
            return 200, {**out, "state": "no_customer"}
        try:
            count = history.count_of(self.shop.settings())
            most = 2 * count               # room for the orders a change replaced and the invoices that bill an order
            invoices = self.shop.sales(history.SI, customer, most)
            picked = history.pick(self.shop.sales(history.POS, customer, most), invoices, customer, count,
                                  self.shop.billed([r["name"] for r in invoices]))
            with ThreadPoolExecutor(max_workers=5) as pool:     # each read is a round trip: read the sales side by side
                docs = list(pool.map(lambda p: (p[0], self.shop.sale(*p)), picked))
            docs = [(dt, d) for dt, d in docs if d.get("customer") == customer]    # never another customer's
            names = self.shop.full_names(sorted({d.get("owner") for _dt, d in docs if d.get("owner")}))
        except ShopError:
            return 502, {**out, "error": "The shop could not be read. Close this page and open it again."}
        return 200, {**out, "state": "ok", "customer": customer, "count": count,
                     "visits": [history.visit(dt, d, names) for dt, d in docs]}


def design_file(name: str) -> bytes | None:
    for folder in DESIGN:
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            return open(path, "rb").read()
    return None


class Hosted:
    """The same two doors for many sites: each connected site gets its own ``Service``, with its secrets and its user's key."""

    def __init__(self, conf: dict, store=None, shop_of=Shop):
        self.app, self.shop_of = oneshop.value(conf, oneshop.MANY), shop_of
        self.store = store or shops.open_store(conf)
        with open(os.path.join(HERE, "history.html"), "rb") as f:
            self.html = f.read()

    def service(self, record: dict, action_secret: str = "", page_secret: str = "") -> Service | None:
        users = sorted(k for k in (record.get("secrets") or {}) if k.startswith("user:"))
        key, _, secret = (record["secrets"][users[0]] if users else "").partition(":")
        if not (key and secret):
            return None
        return Service({"PP_ACTION_SECRET": action_secret, "PP_PAGE_SECRET": page_secret}, self.shop_of(record["url"], key, secret))

    def press(self, headers, raw: bytes) -> tuple[int, dict]:
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        for secret in shops.secrets_for(record, f"{self.app}:sub:merge"):
            secret = secret.decode()
            if not merge.verify(headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature"), raw, secret):
                if testcall.is_test(headers):
                    return testcall.answer("merge")
                svc = self.service(record, action_secret=secret)
                return svc.press(headers, raw) if svc else (200, merge.refused(NOT_SET_UP))
        return 401, {"error": "the signature does not match"}

    def page_test(self, headers, raw: bytes) -> tuple[int, dict]:
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        if any(not merge.verify(headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature"), raw, s.decode())
               for s in shops.secrets_for(record, f"{self.app}:sub:history")):
            return testcall.answer("history")
        return 401, {"error": "the signature does not match"}

    def open_page(self, raw: bytes) -> tuple[int, dict]:
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            return 400, {"error": "not JSON"}
        data = data if isinstance(data, dict) else {}
        def holds(secret: str) -> bool:     # signed by this site: one run out says so in the page's own words
            payload, why = history.read_context(data.get("ctx"), secret)
            return bool(payload) or "run out" in why
        record, secret = shops.site_signed(self.store, f"{self.app}:sub:history", holds)
        if not record:
            return 403, {"error": "the context is not one the shop made"}
        svc = self.service(record, page_secret=secret)
        return svc.open(data) if svc else (502, {"error": NOT_SET_UP})

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, str]:
        path = path.split("?", 1)[0]
        if method == "GET":
            if path in ("/mhs/history", "/mhs/history/"):
                return 200, self.html, "text/html; charset=utf-8"
            if path in ("/mhs/history/ivn-kit.css", "/mhs/history/ivn-kit.js"):
                data = design_file(path.rsplit("/", 1)[1])
                if data is not None:
                    return 200, data, "text/css" if path.endswith(".css") else "text/javascript"
            return _json(200, {"status": "ok"}) if path == "/health" else _json(404, {"error": "not found"})
        if path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        if path == "/mhs/merge":
            return _json(*self.press(headers, raw))
        if path in ("/mhs/history", "/mhs/history/") and testcall.is_test(headers):
            return _json(*self.page_test(headers, raw))
        if path == "/mhs/history/api/open":
            return _json(*self.open_page(raw))
        return _json(404, {"error": "not found"})


def _json(code: int, body: dict) -> tuple[int, bytes, str]:
    return code, json.dumps(body).encode(), "application/json"


_KEPT: dict = {}   # the function's settings, opened on the first call of each copy and kept while it lives


def lambda_handler(event, context=None):
    """As a function on CitiXsys hosting (app.json "runs": "function"). The answer carries its own content type: this app
    also serves a page."""
    if "svc" not in _KEPT:
        _KEPT["svc"] = Hosted(dict(os.environ))
    method, path, headers, raw = function.request(event)
    code, body, ctype = _KEPT["svc"].handle(method, path, headers, raw)
    return {"statusCode": code, "statusDescription": f"{code} {'OK' if code == 200 else 'Error'}", "isBase64Encoded": False,
            "headers": {"Content-Type": ctype, "Cache-Control": "no-store"}, "body": body.decode("utf-8")}


def make_handler(svc: Service):
    page = open(os.path.join(HERE, "history.html"), "rb").read()

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _send(self, code: int, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path in ("/mhs/history", "/mhs/history/"):
                return self._send(200, page, "text/html; charset=utf-8")
            if self.path in ("/mhs/history/ivn-kit.css", "/mhs/history/ivn-kit.js"):
                data = design_file(self.path.rsplit("/", 1)[1])
                if data is not None:
                    return self._send(200, data, "text/css" if self.path.endswith(".css") else "text/javascript")
            if self.path == "/health":
                return self._send(200, {"ok": 1})
            self._send(404, {"error": "not found"})

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n)
            if self.path == "/mhs/merge":
                return self._send(*svc.press(self.headers, raw))
            if self.path == "/mhs/history/api/open":
                try:
                    data = json.loads(raw or b"{}")
                except ValueError:
                    return self._send(400, {"error": "not JSON"})
                return self._send(*svc.open(data if isinstance(data, dict) else {}))
            self._send(404, {"error": "not found"})

        def log_message(self, fmt, *args):
            sys.stderr.write("s28 %s\n" % (fmt % args))   # the request line only: the context rides the body

    return Handler


def env(path: str) -> dict:
    out = {}
    for line in open(path):
        if "=" in line and not line.startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            out[k] = v
    return out


if __name__ == "__main__":
    conf = env(sys.argv[1])
    svc = Service(conf, Shop(conf["PP_BASE"], conf["PP_KEY"], conf["PP_SECRET"]))
    srv = ThreadingHTTPServer(("0.0.0.0", int(conf.get("PP_PORT") or 8133)), make_handler(svc))
    print(f"s28 merge and history on :{srv.server_port}", flush=True)
    srv.serve_forever()
