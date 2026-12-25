#!/usr/bin/env python3
"""S95 — *Season markdown plan*: the service that works a markdown plan out (standard library only).

    POST /mdp/work      *Work out* on a plan: stock, prices and sales are read afresh and every figure of the plan is written,
                        with what must be put right. Nothing a person typed is changed; the lines are put in the
                        order of the slowest sold through first.
    POST /mdp/add       *Add lines* on a plan: one line for each style or item of a group (and a brand), and the plan is worked out.
    a schedule ``pass`` (every 5 minutes): a plan too large for a press is worked out; and each plan that is not over is worked
                        out once a night, from 02:00 on the site's clock.
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

Every read and write is made as the app's own integration user. It writes on its own plans alone: no price and no promotion. It
keeps nothing between presses.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user), and the two secrets handed back at install:
    IVN_WORK_SECRET, IVN_ADD_SECRET
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_mdp), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
MDP_PREFIX (default PP MDP; IVENDNEXT MDP for the library's app)

    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
    python3 service/app.py service/.env.local            # the web server
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door and the reads are ``retailer.py``'s, the sums ``mdp.py``'s. The press and the pass are S94's
(``samples/s94_assortment_planning/service/app.py``), kit ``main`` ``7e8a9dd2``: a defect here is a defect there. Report it on
the Partner Programme's board.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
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
sys.path[:0] = [HERE, SAMPLE]
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import testcall  # noqa: E402
import mdp  # noqa: E402
from retailer import Late, Site, Tenant, TenantError, tenant_of, together  # noqa: E402, F401

PRESS_S = 6.0                        # reading, in a press: Desk waits 10 seconds, and the save comes after
SPARE_S = 60                         # kept at the end of a pass
SKEW_S = 300                         # how far a press's time may be from ours
NIGHT = 2                            # the hour on the site's clock from which a night's figures are worked out
TITLE = "Markdown plan"
ROUTES = {"/mdp/work": "work", "/mdp/add": "add"}

NOT_SET_UP = "The app has no key to this site yet. In the App library open Season markdown plan and press Connect again."
REFUSED = "iVendNext refused the app's user. In the App library open Season markdown plan and press Connect again."
SLOW = "iVendNext did not answer in time. Try again in a minute."
LATER = "It is being worked out: a plan of this size takes longer than a press may. The figures come by themselves, usually within ten minutes. You can close this."


# ---- a press -----------------------------------------------------------------------------------------------------------

def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> bool:
    """Whether the press is the retailer's."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit()) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return False
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    return hmac.compare_digest(want, sig.encode())


def pressed(body, doctype: str) -> tuple[str, dict]:
    """(the pressed record's name, what the dialog sent), or ``ValueError``. One record a press."""
    ctx = body.get("context") if isinstance(body, dict) and body.get("point") == "desk_action/1" else None
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list) or len(ctx["records"]) != 1:
        raise ValueError("not one record of a desk_action/1 call")
    rec = ctx["records"][0]
    if not isinstance(rec, dict) or rec.get("doctype") != doctype or not isinstance(rec.get("name"), str) or not rec["name"]:
        raise ValueError(f"not a {doctype}")
    return rec["name"], ctx["inputs"] if isinstance(ctx.get("inputs"), dict) else {}


def message(body: str, level: str = "success") -> dict:
    return {"message": {"title": TITLE, "body": body if len(body) <= 280 else body[:279] + "…", "level": level}, "refresh": True}


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("MDP_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but MDP_PREFIX is not (IVENDNEXT MDP for the App library's app)")
        mdp.use_prefix(prefix or "PP MDP")
        self.tenants, self.now = tenants, now
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_WORK_SECRET", "IVN_ADD_SECRET"])
            self.site = (urllib.parse.urlsplit(one["IVN_SHOP_URL"]).netloc or "").lower()
            self.secrets = {k: one[f"IVN_{k.upper()}_SECRET"] for k in ROUTES.values()}
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])

    def retailer(self, site, key: str = "", store=None) -> tuple[list, object | None]:
        """(the secrets a press on ``key`` may be signed with, the retailer's door: None until it handed over a key)."""
        if not self.app:
            return ([self.secrets[key].encode()] if key else [], self.tenant) if site == self.site else ([], None)
        site = shops.site_of(site)
        record = (store or self.store).get(site) if site else None
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return shops.secrets_for(record, f"{self.app}:sub:{key}") if key else [], self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None

    # ---- a plan is worked out ----------------------------------------------------------------------------------------------

    @staticmethod
    def facts(site: Site, plan: mdp.Plan, end: float) -> tuple[dict, mdp.Money, list, list]:
        """(what ``mdp.Work`` takes, how money is written, the stores named that sell nothing, what to know)."""
        def in_time():
            if time.monotonic() > end:
                raise Late
        in_time()                                            # *Add lines* has searched already
        stores, bare = site.stores_of(plan.doc)
        (items, sizes), money = together([lambda: site.items({ln["item"] for ln in plan.lines if ln.get("item")}), lambda: site.money(stores)])
        codes = {c for its in sizes.values() for c in its}
        in_time()
        yesterday, first = site.today - datetime.timedelta(days=1), next((s.first for s in plan.steps if s.first), None)
        since = mdp.day(plan.doc.get("sold_from")) or min(first or site.today, site.today) - datetime.timedelta(weeks=mdp.SOLD_WEEKS)      # a step still to come counts the last 13 weeks
        a, b = mdp.last_weeks(site.today, site.first_day)
        (hand, cost, ordered, elsewhere), prices = together([lambda: site.shelf(codes, stores), lambda: site.prices(codes, items, {x["price_list"] for x in stores.values()})])
        in_time()
        sold, rate, taxes = together([lambda: site.sold(codes, since, yesterday), lambda: site.sold(codes, a, b), lambda: site.taxes(codes, items, stores)])
        in_time()
        for (c, s), n in (*hand.items(), *sold.items(), *rate.items()):
            if s in stores and abs(n - round(n)) > 0.0005:
                items[c]["in_parts"] = True                     # sold by weight or length, whatever its unit says
        know = [f"Sold is counted from {mdp.said(since, True)}, {mdp.SOLD_WEEKS} weeks before {'the first step' if first < site.today else 'today'}."] if first and not plan.doc.get("sold_from") else []
        know += [f"{mdp.text(items[i].get('item_name')) or i} is disabled: no till sells it." for i in dict.fromkeys(ln.get("item") for ln in plan.lines) if i in items and mdp.num(items[i].get("disabled"))]
        return {"stores": stores, "items": items, "sizes": sizes, "hand": hand, "cost": cost, "sold": sold, "rate": rate, "ordered": ordered, "elsewhere": elsewhere, "prices": prices, "taxes": taxes}, money, bare, know

    def work_out(self, door, site: Site, doc: dict, end: float, said: str = "") -> tuple[str, str]:
        """Every figure of the plan ``doc`` (as it was read, with any line just added), written in one save that a person's own save in
        between refuses. ``said``: what the press did before."""
        plan = mdp.Plan(doc)
        if len(plan.lines) > mdp.LINES_MAX:                  # said at once: nothing is read for a plan that must be cut first
            over = mdp.too_many(plan)
            if over == doc.get("in_the_way") and not mdp.num(doc.get("asked")):
                return over, "warning"                       # said already: a save would only take the form from under her
            door.update(mdp.PLAN, doc["name"], {"in_the_way": over, "asked": 0, "progress": "", "modified": doc["modified"]})
            return over, "warning"
        facts, money, bare, know = self.facts(site, plan, end)
        work = mdp.Work(plan, facts, money, site.today)
        got = work.run()
        way = mdp.put_right(plan, work) + [f"{s} has no selling price list, or is closed. Take it off this plan, or give it one." for s in bare]
        for row, figures in zip(doc.get("steps") or [], got["steps"]):
            row.update(figures)
        lines = []
        for i, (ln, figures) in enumerate(got["lines"], start=1):
            ln.update(figures, idx=i)                       # a site keeps the number a row came with, so the new order is said
            lines.append(ln)
        named = bool(doc.get("stores"))
        head, n = got["head"], len(facts["stores"])
        door.update(mdp.PLAN, doc["name"], {
            **head, "steps": doc.get("steps") or [], "lines": lines, "worked_out_at": site.now.strftime("%Y-%m-%d %H:%M:%S"), "asked": 0, "progress": "",
            "stores_words": mdp.many(n, "store") if named else f"Every selling store: {n}", "in_the_way": mdp.first_of(way), "to_know": mdp.first_of([*know, *work.know]), "modified": doc["modified"]})
        if way:
            return f"{said}{mdp.many(len(dict.fromkeys(way)), 'thing')} to put right. {way[0]}" + (" The rest are on the plan." if len(way) > 1 else ""), "warning"
        return (f"{said}Worked out: {mdp.many(len(lines), 'line')} at {mdp.many(n, 'store')}, {mdp.units(head['on_hand'])} units on hand, {money.say(head['cost_value'])} at cost, "
                f"{money.say(head['ticket_value'])} at ticket prices. Nothing to put right."), "success"

    def work(self, door, name: str, inputs: dict) -> tuple[str, str]:
        """The press *Work out*: on the plan as it was saved."""
        end, doc = time.monotonic() + PRESS_S, door.doc(mdp.PLAN, name)
        try:
            return self.work_out(door, Site(door, self.now()), doc, end)
        except Late:
            door.update(mdp.PLAN, name, {"asked": 1, "progress": "Being worked out", "modified": doc["modified"]})
            return LATER, "info"

    def add(self, door, name: str, inputs: dict) -> tuple[str, str]:
        """The press *Add lines*: the styles and items of a group that are not on the plan yet, up to what a plan holds."""
        end, doc = time.monotonic() + PRESS_S, door.doc(mdp.PLAN, name)
        group, brand, held = mdp.text(inputs.get("item_group")), mdp.text(inputs.get("brand")), bool(mdp.num(inputs.get("in_stock")))
        if not group:
            return "Pick an item group first.", "warning"
        site = Site(door, self.now())
        found = site.styles(group, brand, site.stores_of(doc)[0] if held else None)
        lines = doc.setdefault("lines", [])
        have = {ln.get("item") for ln in lines}
        new = [i for i in found if i not in have]
        what = f"{brand + ' in ' if brand else ''}{group}"
        if not found:
            return f"Nothing to add: no item of {what} {'is in stock at these stores' if held else 'can be sold from stock'}.", "info"
        if not new:
            return f"Nothing to add: every item of {what}{' in stock at these stores' if held else ''} is on the plan already.", "info"
        room = max(0, mdp.LINES_MAX - len(lines))
        lines += [{"item": i} for i in new[:room]]
        left = len(new) - len(new[:room])
        said = f"{mdp.many(len(new[:room]), 'line')} added. " + (f"{left} more left out: a plan holds {mdp.LINES_MAX} lines. " if left else "")
        try:
            return self.work_out(door, site, doc, end, said)
        except Late:
            door.update(mdp.PLAN, name, {"lines": lines, "asked": 1, "progress": "Being worked out", "modified": doc["modified"]})
            return said + LATER, "info"

    # ---- the pass ------------------------------------------------------------------------------------------------------------

    def pass_site(self, door, seconds: float = 900) -> dict:
        """The plans a press left, then, once a night, every plan whose last day has not passed (one begun today waits for its buyer's own
        press: nothing is written while she is still typing it). Each on its own: one that fails is
        tried again by the next pass."""
        end, site, out = time.monotonic() + seconds, Site(door, self.now()), {"asked": 0, "night": 0}
        due = [("asked", r["name"]) for r in door.rows(mdp.PLAN, ["name"], [["asked", "=", 1]], order_by="modified asc")]
        tonight = site.now.replace(hour=NIGHT, minute=0, second=0, microsecond=0)
        if site.now >= tonight:
            due += [("night", r["name"]) for r in door.rows(mdp.PLAN, ["name", "worked_out_at", "creation"], [["last_day", ">=", site.today.isoformat()], ["asked", "=", 0]], order_by="modified asc")
                    if str(r.get("worked_out_at") or r.get("creation") or "") < tonight.strftime("%Y-%m-%d %H:%M:%S")]
        for kind, name in due:
            if time.monotonic() > end - SPARE_S:
                out["later"] = out.get("later", 0) + 1
                continue
            try:
                self.work_out(door, site, door.doc(mdp.PLAN, name), end - SPARE_S / 2)
                out[kind] += 1
            except (TenantError, Late) as e:
                out["failed"] = f"{type(e).__name__} {e}"[:200]
            except Exception as e:      # noqa: BLE001 — one odd plan never stops the next
                out["failed"] = type(e).__name__
        return out

    # ---- every call ------------------------------------------------------------------------------------------------------------

    def press(self, key: str, headers, raw: bytes) -> tuple[int, dict]:
        try:
            secrets, door = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site, key)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not any(verify(ts, sig, raw, s.decode()) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the extension point itself does not run
            return testcall.answer(key)
        try:
            name, inputs = pressed(json.loads(raw), mdp.PLAN)
        except (ValueError, KeyError, TypeError, AttributeError) as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e) if isinstance(e, ValueError) else "not a press"}
        if door is None:
            return 200, message(NOT_SET_UP, "warning")
        try:
            return 200, message(*getattr(self, key)(door, name, inputs))
        except TenantError as e:
            print(json.dumps({"press_failed": key, "error": str(e), "kind": e.kind}), flush=True)
            if e.kind == "TimestampMismatchError":
                return 200, message("Someone saved the plan a moment ago. Press again.", "warning")
            return 200, message(REFUSED if e.code in (401, 403) else SLOW if e.code is None else f"iVendNext refused it: {e.words or f'HTTP {e.code}'}", "warning")

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once). The first differs
        each time, and each gets an equal share of what is left."""
        out, end = {}, time.monotonic() + max(1.0, seconds - 20)
        claimed = function.Claimed(self.store, seconds) if self.app else None
        sites = claimed.sites() if claimed else [self.site]
        turn = int(self.now() // 300) % len(sites) if sites else 0
        sites = sites[turn:] + sites[:turn]
        for i, site in enumerate(sites):
            try:
                left = (end - time.monotonic()) / (len(sites) - i)
                _, door = self.retailer(site, store=claimed) if claimed else self.retailer(site)
                out[site] = self.pass_site(door, max(left, SPARE_S * 1.5)) if door else {"state": "not_set_up"}
            except TenantError as e:
                out[site] = {"error": str(e)}
            except Exception as e:      # noqa: BLE001 — one retailer's odd record never stops the next one's plans
                out[site] = {"error": type(e).__name__}
            finally:
                if claimed:
                    claimed.release(site)
        print(json.dumps({"pass": out}), flush=True)
        return out

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
        """Every call. The web server and the function entry both use it; one log line each (the route, the status and the time)."""
        t0, path = time.monotonic(), path.split("?", 1)[0]
        if method == "GET" and path == "/health":
            return 200, {"ok": 1}
        if method == "POST" and self.app and path in (shops.CONNECT, shops.DISCONNECT):
            code, body = shops.handle(self.store, self.app, path, headers, raw)
        elif method == "POST" and path in ROUTES:
            code, body = self.press(ROUTES[path], headers, raw)
        else:
            code, body = 404, {"error": "not found"}
        print(json.dumps({"route": path[:20], "status": code, "ms": int((time.monotonic() - t0) * 1000)}), flush=True)
        return code, body


lambda_handler = function.entry(lambda: Service(dict(os.environ)), lambda svc, *call: svc.handle(*call), lambda svc, _name, seconds=900: svc.pass_all(seconds))


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _answer(self, method: str):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)) if method == "POST" else b""
            code, answer = svc.handle(method, self.path, self.headers, raw)
            body = json.dumps(answer).encode()
            self.send_response(code)
            for k, v in (("Content-Type", "application/json"), ("Cache-Control", "no-store"), ("Content-Length", str(len(body)))):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._answer("GET")

        def do_POST(self):
            self._answer("POST")

        def log_message(self, fmt, *args):     # the server's own access line carries the path; keep it off
            pass

    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


def env_file(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return dict(line.rstrip("\n").split("=", 1) for line in f if "=" in line and not line.startswith("#"))


def main():
    args = sys.argv[1:]
    once = bool(args) and args[0] == "--pass"
    args = args[1:] if once else args
    conf = dict(os.environ, **(env_file(args[0]) if args else {}))
    svc = Service(conf)
    if once:                                          # one pass, as the hosting's schedule runs it
        svc.pass_all()
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": mdp.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
