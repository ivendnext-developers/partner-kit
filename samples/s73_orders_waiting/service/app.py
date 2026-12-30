#!/usr/bin/env python3
"""S73 — *Customer back orders*: the service that keeps the waiting lines (standard library only).

    a schedule ``pass`` (every 15 minutes): for each connected retailer, reads the orders taken at the iVendNext POS
                        since the newest order it follows (a day's overlap; 90 days on the first pass), the open waiting
                        lines and their orders, each store's person to tell, and the stock of the items they wait for;
                        makes a line for each undelivered stock line not yet followed, and moves each open line
                        (``wfs.plan``): In stock when the units have come in, Waiting when they are gone again, Closed
                        when the order line is delivered, cancelled or its order closed. Only what changed is written;
                        a step is two writes (``wfs.mark``: the mark its condition reads, then the step).
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

There is nothing to press: the store opens the list in iVendNext Desk, and the store's person gets an e-mail when a line
comes in stock (the app's notification, on the retailer's site). Every read and write is made with the app's own
integration user's key (that user's rights): read on POS Invoice, Sales Order, Item, Bin and Warehouse, and the app's own
waiting lines. It reads no amount and never a phone number (the site fetches it onto the line), and keeps nothing between
passes: the newest order it follows dates the next read.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_wfs), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
WFS_PREFIX (default PP WFS; IVENDNEXT WFS for the library's app)

    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
    python3 service/app.py service/.env.local            # the web server (health and the handshake)
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``) and the pass are S71's (``samples/s71_till_monitor/service/app.py``), kit ``main`` ``210c6b5d``:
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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import wfs  # noqa: E402

READ_S = 30.0                        # one read in the pass, where nobody waits
READERS = 8                          # reads at once
WRITERS = 4                          # line writes at once
URL_PART = 1200                      # bytes of one encoded name list in a read's address: a site refuses a line over 4,094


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

    def rows(self, doctype: str, fields: list, filters: list, order_by: str = "", limit: int = 0,
             group_by: str = "", or_filters: list | None = None) -> list:
        query = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if order_by:
            query["order_by"] = order_by
        if group_by:
            query["group_by"] = group_by
        if or_filters:
            query["or_filters"] = or_filters
        return [r for r in self._data("GET", doctype, query=query, kind=list) if isinstance(r, dict)]

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body)

    def delete(self, doctype: str, name: str) -> None:
        self._open("DELETE", self._url(f"{doctype}/{name}"), doctype, None)


def _chunks(names: list) -> list:
    """``names`` in groups whose encoded list fits URL_PART, so no read's address is too long for the site."""
    out, part = [], []
    for n in names:
        if part and len(urllib.parse.quote_plus(json.dumps(part + [n]))) > URL_PART:
            out.append(part)
            part = []
        part.append(n)
    return out + [part] if part else out


# A till sale not booked yet is normally from a day still open or just closed, so it is looked for from this many days back alone, not in
# every sale the chain ever rang. S35's and S74's, word for word (a test holds them together): a defect here is a defect there.
NOT_BOOKED, NOT_BOOKED_DAYS = ["consolidated_invoice", "is", "not set"], 14


def held_by_tills(rows, items: list, stores: list | None = None) -> list:
    """The reads (calls, each giving {item_code, warehouse, qty} rows) of what a store's tills hold of ``items``: the units on
    the shelf that are no longer for sale. It is the engine's own rule for what a till may still sell (its
    ``get_pos_reserved_qty``), in the record API's list reads, but for one thing: goods sold here and sent from another store are
    taken off that store, whose shelf they are on and whose till alone can hand them over (``target_warehouse`` on the line and on a
    set's part). A till takes them off the store that sold them. Copy it into any app that decides by a store's free stock.

    A till sale holds its units until it is booked (its day's close, or at once), and after that only the lines paid for and
    not collected yet. A till ORDER is not counted here: its Sales Order already reserves it (Bin's ``reserved_qty``). Its
    hand-over (*Delivery*) has left the shelf. A return that is booked has its credit note's name in a field of its own and
    ``consolidated_invoice`` empty, so it is left out by the credit note: read as not booked it would add its units for good.
    A set holds its parts; a part's row does not say how its set was sold, so it is matched to its line.

    ``rows(doctype, fields, filters, group_by="", or_filters=None)`` is the app's list read; ``stores`` None reads every store. A
    list of stores stands in the address twice."""
    line, part = "`tabPOS Invoice Item`", "`tabPacked Item`"
    sale = [["docstatus", "=", 1], ["custom_consolidated_credit_note", "is", "not set"], ["transaction_mode", "!=", "Delivery"]]
    not_booked = [["consolidated_invoice", "is", "not set"], ["POS Invoice Item", "transaction_mode", "!=", "Order"]]
    to_collect = [["consolidated_invoice", "is", "set"], ["POS Invoice Item", "transaction_mode", "=", "FulFillment"],
                  ["POS Invoice Item", "custom_is_fulfillment_delivered", "=", 0],
                  ["POS Invoice Item", "custom_is_fulfillment_returned", "=", 0]]

    def at(child):
        return {"or_filters": [[child, "warehouse", "in", stores], [child, "target_warehouse", "in", stores]]} if stores else {}

    def leaving(got):
        got = [{**r, "warehouse": r.get("sent_from") or r.get("warehouse")} for r in got]
        return [r for r in got if not stores or r["warehouse"] in stores]

    def lines(which):
        return lambda: leaving(rows("POS Invoice", [f"{line}.item_code as item_code", f"{line}.warehouse as warehouse",
                                                    f"sum({line}.stock_qty) as qty", f"{line}.target_warehouse as sent_from"],
                                    sale + which + [["POS Invoice Item", "item_code", "in", items]], **at("POS Invoice Item"),
                                    group_by=f"{line}.item_code, {line}.warehouse, {line}.target_warehouse"))

    def parts(which):
        return lambda: leaving(r for r in rows("POS Invoice", [f"{part}.item_code as item_code", f"{part}.warehouse as warehouse",
                                                               f"{part}.qty as qty", f"{part}.target_warehouse as sent_from",
                                                               f"{part}.parent_detail_docname as of_line", f"{line}.name as line"],
                                               sale + which + [["Packed Item", "item_code", "in", items]], **at("Packed Item"))
                               if r.get("of_line") == r.get("line"))
    return [lines(not_booked), lines(to_collect), parts(not_booked), parts(to_collect)]


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("WFS_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but WFS_PREFIX is not (IVENDNEXT WFS for the App library's app)")
        wfs.use_prefix(prefix or "PP WFS")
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

    @staticmethod
    def first_alone(calls: list) -> list:
        """New records: the first made alone, then the rest side by side. A site's naming series has no counter row before
        its first record, and two first inserts at once collide on making it (S78's, after a walk met an HTTP 500)."""
        return [calls[0]()] + Service.together(calls[1:], WRITERS) if calls else []

    @staticmethod
    def batched(read, names) -> list:
        """One read per part of the names (``_chunks``), the parts side by side, the rows together."""
        parts = _chunks(sorted(n for n in set(names) if n))
        return [r for rows in Service.together([lambda b=b: read(b) for b in parts]) for r in rows] if parts else []

    def since(self, newest: list) -> str:
        """The day the pass reads till orders from: a day before the newest order it follows, else 90 days back."""
        day = str((newest[0] or {}).get("ordered_on") or "")[:10] if newest else ""
        try:
            start = datetime.date.fromisoformat(day) - datetime.timedelta(days=wfs.OVERLAP_DAYS)
        except ValueError:
            start = datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc).date() - datetime.timedelta(
                days=wfs.FIRST_DAYS)
        return start.isoformat()

    def stock(self, door, lines: list) -> dict:
        """{(item, store): units}: the stock on hand less what the store's tills hold (``held_by_tills``) and less what other
        orders hold (``wfs.available``). ``lines``: the open lines still to hand over (``wfs.standing``)."""
        stores = sorted({ln["store"] for ln in lines if ln.get("store")})
        items = _chunks(sorted({ln["item"] for ln in lines if ln.get("item")}))
        if not stores or not items:
            return {}
        few = stores if len(_chunks(stores)) == 1 else None      # a long list of stores: every store is read
        near = stores if len(urllib.parse.quote_plus(json.dumps(stores))) <= URL_PART // 2 else None      # held_by_tills writes it twice
        where = [["warehouse", "in", few]] if few else []
        bins = [lambda b=b: door.rows("Bin", ["item_code", "warehouse", "actual_qty", "reserved_qty"], [["item_code", "in", b]] + where)
                for b in items]
        lately = ["posting_date", ">=", (datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc).date()
                                         - datetime.timedelta(days=NOT_BOOKED_DAYS)).isoformat()]

        def till_rows(doctype, fields, filters, **more):
            return door.rows(doctype, fields, filters + ([lately] if NOT_BOOKED in filters else []), **more)

        got = self.together(bins + [read for b in items for read in held_by_tills(till_rows, b, near)])
        return wfs.available([r for rows in got[:len(bins)] for r in rows], [r for rows in got[len(bins):] for r in rows], lines)

    def pass_site(self, door) -> dict:
        """One retailer: new till orders followed, and every open line moved by its order and its store's stock."""
        tell = wfs.field("tell")
        marks = [True]                    # False on a site still on 0.1.0: its lines have no mark, its steps no condition

        def open_lines():
            # not by the open states' names alone: a line in a state the retailer added is open until its reason is written
            open_ = {"filters": [["workflow_state", "!=", wfs.CLOSED]],
                     "or_filters": [["workflow_state", "in", list(wfs.OPEN)], ["closed_why", "is", "not set"]]}
            try:
                return door.rows(wfs.LINE, wfs.LINE_FIELDS + [wfs.MARK], **open_)
            except TenantError as e:
                if e.code != 417:         # a read naming a field the site lacks answers 417
                    raise
                marks[0] = False
                return door.rows(wfs.LINE, wfs.LINE_FIELDS, **open_)
        lines, newest, stores = self.together([
            open_lines,
            lambda: door.rows(wfs.LINE, ["ordered_on"], [], order_by="ordered_on desc", limit=1),
            lambda: door.rows("Warehouse", ["name", tell], [[tell, "is", "set"]]),
        ])
        tells = {w["name"]: w.get(tell) or "" for w in stores if w.get("name")}
        invoices = door.rows("POS Invoice", wfs.INVOICE_FIELDS,
                             [["docstatus", "=", 1], ["is_return", "=", 0], ["transaction_mode", "=", "Order"],
                              ["custom_sale_order_reference_number", "is", "set"],
                              ["posting_date", ">=", self.since(newest)]])
        so = wfs.orders(self.batched(lambda b: door.rows("Sales Order", wfs.SO_FIELDS, [["name", "in", b]]),
                                     [i["custom_sale_order_reference_number"] for i in invoices]
                                     + [ln["sales_order"] for ln in lines]))
        wanted = {r["item_code"] for o in so.values() for r in o["lines"].values() if r.get("item_code")}
        stock_items = {r["name"] for r in self.batched(
            lambda b: door.rows("Item", ["name"], [["name", "in", b], ["is_stock_item", "=", 1]]), wanted)}
        kept = {ln["order_line"] for ln in lines} | {r["order_line"] for r in self.batched(   # finished ones too: an
            lambda b: door.rows(wfs.LINE, ["order_line"], [["sales_order", "in", b]]),         # order line never twice
            [i["custom_sale_order_reference_number"] for i in invoices])}
        out = {"made": 0, "written": 0, "closed": 0, "in_stock": 0, "failed": 0}
        fresh = set()

        def make(body):
            def run():
                try:
                    return door.insert(wfs.LINE, body)
                except TenantError as e:
                    print(json.dumps({"line_failed": "made", "error": str(e)}), flush=True)
                    return None
            return run

        bodies = wfs.new_lines(invoices, so, kept, stock_items, tells)
        for made in self.first_alone([make(b) for b in bodies]):
            if not made:
                out["failed"] += 1
                continue
            out["made"] += 1
            fresh.add(made["name"])
            lines.append({**{k: made.get(k) for k in wfs.LINE_FIELDS}, "name": made["name"]})
        writes = wfs.plan(lines, so, self.stock(door, wfs.standing(lines, so)), tells, fresh)

        def step(name, change):
            def run():
                try:
                    for write in (wfs.mark(change) if marks[0] else [change]):
                        door.update(wfs.LINE, name, write)
                except TenantError as e:
                    print(json.dumps({"line_failed": "written", "error": str(e)}), flush=True)
                    return "failed"
                state = change.get("workflow_state")
                return "closed" if state == wfs.CLOSED else "in_stock" if state == wfs.IN_STOCK else "written"
            return run

        for kind in (self.together([step(n, c) for n, c in writes], WRITERS) if writes else []):
            out[kind] += 1
        out["open"] = len(lines) - out["closed"]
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
            return _json(200, {"ok": 1}) if path == "/health" else _json(404, {"error": "not found"})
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
    print(json.dumps({"listening": srv.server_address[1], "prefix": wfs.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
