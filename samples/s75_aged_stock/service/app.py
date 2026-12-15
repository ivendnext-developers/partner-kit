#!/usr/bin/env python3
"""S75 — *Aged stock decisions by store*: the service that lists each store's aged stock and follows its decisions
(standard library only).

    a schedule ``review`` (hourly, working at 02:00 on the site's clock): for each store with a reviewer, runs the site's *Stock Ageing* report as the app's
                        user, once per distinct *Aged after (days)*, and keeps the store's draft review up to date (the
                        store's decisions kept); a store with no open review gets a new one and a to-do for its reviewer.
    a schedule ``pass`` (every 15 minutes): each newly approved review gets its actions (one to-do each) and its drafts
                        (a stock transfer per destination store, a write-off); an action whose draft was submitted, or
                        whose to-do its owner closed, is Done; a to-do whose action or review moved on is closed.
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

There is nothing to press: the store opens its review in iVendNext Desk. Every read and write is made with the app's own
integration user's key (that user's rights): read on Warehouse, Item Group, Item and System Settings (the site's time
zone), the *Stock Ageing* report (whose rows also carry stock values: none is kept or written), read and
write on the app's own reviews and actions and on the to-dos it makes, and read, create and write (never submit) on
Stock Entry. It reads no customer, and keeps nothing between passes.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_ags), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
AGS_PREFIX (default PP AGS; IVENDNEXT AGS for the library's app)

    python3 service/app.py --pass service/.env.local     # one 15-minute pass
    python3 service/app.py --review service/.env.local   # one daily review
    python3 service/app.py service/.env.local            # the web server (health and the handshake)
On CitiXsys hosting it runs as a FUNCTION with two schedules (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``) is S73's (``samples/s73_orders_waiting/service/app.py``), the report read S54's
(``samples/s54_sell_through/sst.py``), the action's to-do S66's (``samples/s66_store_tasks/service/app.py``), kit ``main``
``6be9b453``: a defect here is a defect there — report it on the Partner Programme's board.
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
import ags  # noqa: E402

READ_S = 30.0                        # one read in the pass, where nobody waits
READERS = 8                          # stores reviewed at once
BATCH = 50                           # names in one read's filter (the address stays short)
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (S71's)
RUN_REPORT = "ivendnext_mpos.api.v1.run_report"
TODO = "ToDo"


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
             group_by: str = "") -> list:
        query = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if order_by:
            query["order_by"] = order_by
        if group_by:
            query["group_by"] = group_by
        return [r for r in self._data("GET", doctype, query=query, kind=list) if isinstance(r, dict)]

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body)

    def report(self, name: str, filters: dict) -> list:
        """``run_report``: the report's rows as dicts by column name, as the integration user reads them."""
        body = urllib.parse.urlencode({"report_name": name, "filters": json.dumps(filters)}).encode()
        req = urllib.request.Request(f"{self.base}/api/method/{RUN_REPORT}", data=body, method="POST",
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/x-www-form-urlencoded"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=self.timeout) as r:
                answer = json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            kind = _kind(e)
            e.close()
            raise TenantError(f"POST {name} -> HTTP {e.code}", e.code, kind) from None
        except (OSError, ValueError, http.client.HTTPException) as e:
            raise TenantError(f"POST {name} -> {type(e).__name__}") from None
        return table(answer, name)


def _col(c) -> str:
    if isinstance(c, dict):
        c = c.get("fieldname") or c.get("label") or ""
    return c.strip().lower().replace(" ", "_") if isinstance(c, str) else ""


def table(answer, report: str) -> list:
    """A report's rows as dicts by column name (S54's ``_table``); a report moved to the background answers none."""
    msg = answer.get("message") if isinstance(answer, dict) and "message" in answer else answer
    if isinstance(msg, dict) and msg.get("prepared_report"):
        raise TenantError(f"{report} was made a prepared report: untick Prepared Report on it")
    if not isinstance(msg, dict) or not isinstance(msg.get("result"), list):
        raise TenantError(f"{report} answered no rows")
    cols = [_col(c) for c in msg.get("columns") or []]
    out = []
    for r in msg["result"]:
        if isinstance(r, dict):
            out.append({_col(k): v for k, v in r.items()})
        elif isinstance(r, (list, tuple)) and cols:
            out.append(dict(zip(cols, r)))
    return out


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("AGS_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but AGS_PREFIX is not (IVENDNEXT AGS for the App library's app)")
        ags.use_prefix(prefix or "PP AGS")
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
    def batched(read, names) -> list:
        """One read per BATCH names (a filter's list stays short), the rows together."""
        names = sorted(n for n in set(names) if n)
        out = []
        for i in range(0, len(names), BATCH):
            out += read(names[i:i + BATCH])
        return out

    def today(self, door=None) -> datetime.date:
        """The site's own date (its time zone in System Settings), else the hosting's: a report run with another day's
        date leaves out the stock booked since."""
        return self.local(door).date()

    def local(self, door=None) -> datetime.datetime:
        """The site's own clock."""
        zone = datetime.timezone.utc
        if door is not None:
            try:
                name = (door.doc("System Settings", "System Settings") or {}).get("time_zone") or SITE_DEFAULT_ZONE
                zone = zoneinfo.ZoneInfo(name)
            except (TenantError, zoneinfo.ZoneInfoNotFoundError, ValueError):
                zone = datetime.timezone.utc
        return datetime.datetime.fromtimestamp(self.now(), zone)

    def stores(self, door) -> dict:
        """{store: {company, reviewer}}: the stores with a reviewer named on their warehouse."""
        who = ags.field("reviewer")
        return {w["name"]: {"company": w.get("company") or "", "reviewer": w.get(who) or ""}
                for w in door.rows("Warehouse", ["name", "company", who], [[who, "is", "set"], ["is_group", "=", 0]])
                if w.get("name")}

    def todo(self, door, doctype: str, name: str, user: str, due: str, text: str) -> None:
        """The record's to-do for ``user``, made once (a retry finds it)."""
        if user and not door.rows(TODO, ["name"], [["reference_type", "=", doctype], ["reference_name", "=", name]], limit=1):
            door.insert(TODO, {"allocated_to": user, "date": due or None, "reference_type": doctype,
                               "reference_name": name, "priority": "Medium", "description": text})

    def review_site(self, door, seconds: float = 900, now: bool = False) -> dict:
        """The daily review: each store's aged items read and its draft review kept up to date, several stores at once,
        the one reviewed longest ago first; a store not started before the run's time runs out is reviewed next time.
        The schedule calls it every hour; it runs at REVIEW_HOUR on the site's own clock (before the stores open, and
        never while a manager is editing), or ``now`` (a run by hand)."""
        clock = self.local(door)
        if not now and clock.hour != ags.REVIEW_HOUR:
            return {"state": "not_the_hour"}
        today = clock.date()
        stores = self.stores(door)
        days = ags.days_of(door.rows("Item Group", ["name", "lft", "rgt", ags.field("days")], []))
        out = {"stores": len(stores), "made": 0, "refreshed": 0, "busy": 0, "failed": 0, "later": 0}
        if not stores or not days:
            return out
        reviews = door.rows(ags.REVIEW, ["name", "store", "workflow_state", "review_date", "modified"], [])
        open_ = [r for r in reviews if r.get("workflow_state") in (ags.R_DRAFT, ags.R_PROPOSED, ags.R_SENT_BACK)]
        last = {}
        for r in reviews:
            last[r["store"]] = max(str(last.get(r["store"]) or ""), str(r.get("modified") or ""))
        lately = (today - datetime.timedelta(days=ags.DONE_DAYS)).isoformat()
        acting = (door.rows(ags.ACTION, ["store", "item"], [["workflow_state", "=", ags.A_OPEN]])
                  + door.rows(ags.ACTION, ["store", "item"], [["workflow_state", "=", ags.A_DONE], ["act_by", ">=", lately]]))
        line = f"`tab{ags.LINE}`"
        kept = door.rows(ags.REVIEW, ["store", f"{line}.item as item"],
                         [["workflow_state", "=", ags.R_APPROVED], [ags.LINE, "treatment", "=", ags.KEEP],
                          [ags.LINE, "act_by", ">=", today.isoformat()]])
        stop = time.monotonic() + max(0.0, seconds - 90)       # leave the last store its reads

        def one(store):
            def run():
                if time.monotonic() > stop:
                    return "later"
                s = stores[store]
                mine = [r for r in open_ if r.get("store") == store]
                if any(r["workflow_state"] != ags.R_DRAFT for r in mine):
                    return "busy"                  # being decided: left as the store proposed it
                skip = ({a["item"] for a in acting if a.get("store") == store}
                        | {k["item"] for k in kept if k.get("store") == store})
                try:
                    runs = {d: door.report("Stock Ageing", {"company": s["company"], "to_date": today.isoformat(),
                                                            "warehouse": store, "range": str(d)})
                            for d in sorted(set(days.values()))}
                    fresh = ags.candidates(runs, days, skip)
                    if mine:
                        doc = door.doc(ags.REVIEW, mine[0]["name"])
                        lines = ags.refresh(doc.get("lines") or [], fresh, today)
                        if ags.changed(doc.get("lines") or [], lines):
                            door.update(ags.REVIEW, doc["name"], {"lines": lines})
                            return "refreshed"
                        return "same"
                    if not fresh:
                        return "same"
                    made = door.insert(ags.REVIEW, {"store": store, "review_date": today.isoformat(),
                                                    "lines": ags.refresh([], fresh, today)})
                    many = "the 200 oldest" if len(fresh) >= ags.MAX_LINES else f"{len(fresh)} items"
                    self.todo(door, ags.REVIEW, made["name"], s["reviewer"], today.isoformat(),
                              f"Decide what to do with the aged stock at {store} ({many})")
                    return "made"
                except TenantError as e:
                    print(json.dumps({"store_failed": store, "error": str(e)}), flush=True)
                    return "failed"
            return run

        for kind in self.together([one(st) for st in ags.order_of(list(stores), last)]):
            if kind in out:
                out[kind] += 1
        return out

    def pass_site(self, door) -> dict:
        """Every 15 minutes: approved reviews' actions and drafts; drafts submitted and to-dos closed followed."""
        today = self.today(door).isoformat()
        out = {"actions": 0, "drafts": 0, "done": 0, "todos_closed": 0, "failed": 0}
        approved = door.rows(ags.REVIEW, ["name", "store"], [["workflow_state", "=", ags.R_APPROVED], ["actions_made", "=", 0]])
        stores = self.stores(door) if approved else {}
        for r in approved:
            try:
                self.act_on(door, r["name"], stores, today, out)
            except TenantError as e:                     # one review the site refuses never stops the others
                print(json.dumps({"review_failed": r["name"], "error": str(e)}), flush=True)
                out["failed"] += 1
        out["done"] += self.drafts_submitted(door) + self.closed_todos(door)
        out["moved"] = self.new_owner(door)
        out["todos_closed"] = self.close_todos(door)
        out["sent_back"] = self.sent_back(door)
        return out

    def act_on(self, door, name: str, stores: dict, today: str, out: dict) -> None:
        """One approved review: its actions, their to-dos and its drafts, each made once; then marked done."""
        doc = door.doc(ags.REVIEW, name)
        s = stores.get(doc["store"]) or {}
        owner = s.get("reviewer") or ""
        wanted = ags.actions_of(doc, owner)
        have = {a.get("line"): a for a in door.rows(ags.ACTION, ["name", "line", "draft"], [["review", "=", doc["name"]]])}
        names = []
        for a in wanted:
            made = have.get(a["line"]) or door.insert(ags.ACTION, a)
            names.append(made["name"])
            out["actions"] += a["line"] not in have
            self.todo(door, ags.ACTION, made["name"], owner, a["act_by"], ags.subject(a))
        company = s.get("company") or doc.get("company") or ""
        for doctype, body, idx in ags.drafts_of(doc["store"], company, doc["name"], wanted, today):
            if any((have.get(wanted[i]["line"]) or {}).get("draft") for i in idx):
                continue                       # made on an earlier pass
            try:
                draft = door.insert(doctype, body)
                change = {"draft": draft["name"]}
                out["drafts"] += 1
            except TenantError as e:
                print(json.dumps({"draft_failed": doctype, "error": str(e)}), flush=True)
                change = {"note": f"No draft {doctype} could be made ({e.kind or e.code or 'refused'}): do it the usual way, "
                                  "then take Done."}
                out["failed"] += 1
            for i in idx:
                door.update(ags.ACTION, names[i], change)
        door.update(ags.REVIEW, doc["name"], {"actions_made": 1})

    def sent_back(self, door) -> int:
        """A review head office sent back is the store's again: its reviewer gets a new to-do."""
        back = door.rows(ags.REVIEW, ["name", "store"], [["workflow_state", "=", ags.R_SENT_BACK]])
        if not back:
            return 0
        stores, made = self.stores(door), 0
        for r in back:
            if not door.rows(TODO, ["name"], [["reference_type", "=", ags.REVIEW], ["reference_name", "=", r["name"]],
                                              ["status", "=", "Open"]], limit=1):
                user = (stores.get(r["store"]) or {}).get("reviewer") or ""
                if user:
                    door.insert(TODO, {"allocated_to": user, "reference_type": ags.REVIEW, "reference_name": r["name"],
                                       "priority": "Medium", "description": f"Head office sent back the aged stock review "
                                                                           f"at {r['store']}: change it and propose it again"})
                    made += 1
        return made

    def drafts_submitted(self, door) -> int:
        """An open action whose draft was submitted is Done (the workflow's Done, which the app's role may take)."""
        acts = door.rows(ags.ACTION, ["name", "draft"], [["workflow_state", "=", ags.A_OPEN], ["draft", "is", "set"]])
        submitted = {d["name"] for d in self.batched(
            lambda b: door.rows("Stock Entry", ["name"], [["name", "in", b], ["docstatus", "=", 1]]), [a["draft"] for a in acts])}
        done = 0
        for a in acts:
            if a["draft"] in submitted:
                door.update(ags.ACTION, a["name"], {"workflow_state": ags.A_DONE, "done_note": f"Stock Entry {a['draft']} submitted"})
                done += 1
        return done

    def closed_todos(self, door) -> int:
        """An open action with no draft whose to-do its owner closed in Desk is Done (S66's close_findings); one with a
        draft is done when the draft is submitted, so the stock has moved."""
        acts = [a["name"] for a in door.rows(ags.ACTION, ["name"], [["workflow_state", "=", ags.A_OPEN],
                                                                     ["draft", "is", "not set"]])]
        finished = {t["reference_name"] for t in self.batched(lambda b: door.rows(
            TODO, ["reference_name"], [["reference_type", "=", ags.ACTION], ["reference_name", "in", b],
                                       ["status", "=", "Closed"]]), acts)}
        for name in sorted(finished):
            door.update(ags.ACTION, name, {"workflow_state": ags.A_DONE, "done_note": "To-do closed by its owner"})
        return len(finished)

    def new_owner(self, door) -> int:
        """An open action follows its store's reviewer: a store that named someone new hands them its open actions and
        their to-dos (and the overdue e-mail)."""
        stores = self.stores(door)
        moved = 0
        for a in door.rows(ags.ACTION, ["name", "store", "action_owner"], [["workflow_state", "=", ags.A_OPEN]]):
            now = (stores.get(a.get("store")) or {}).get("reviewer") or ""
            if now and now != a.get("action_owner"):
                door.update(ags.ACTION, a["name"], {"action_owner": now})
                for t in door.rows(TODO, ["name"], [["reference_type", "=", ags.ACTION], ["reference_name", "=", a["name"]],
                                                    ["status", "=", "Open"]]):
                    door.update(TODO, t["name"], {"allocated_to": now})
                moved += 1
        return moved

    def close_todos(self, door) -> int:
        """The app's open to-dos whose action is no longer open, or whose review was proposed, are closed."""
        closed = 0
        for doctype, still in ((ags.ACTION, [ags.A_OPEN]), (ags.REVIEW, [ags.R_DRAFT, ags.R_SENT_BACK])):
            todos = door.rows(TODO, ["name", "reference_name"], [["reference_type", "=", doctype], ["status", "=", "Open"]])
            live = {r["name"] for r in self.batched(lambda b: door.rows(
                doctype, ["name"], [["name", "in", b], ["workflow_state", "in", still]]), [t["reference_name"] for t in todos])}
            for t in todos:
                if t.get("reference_name") not in live:
                    door.update(TODO, t["name"], {"status": "Closed"})
                    closed += 1
        return closed

    def pass_all(self, seconds: float = 900, job: str = "pass", by_hand: bool = False) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        claimed = function.Claimed(self.store, seconds, kind=job) if self.app else None
        for site in (claimed.sites() if claimed else [self.site]):
            try:
                door = self.door(site, claimed)
                out[site] = ((self.review_site(door, seconds, now=by_hand) if job == "review" else self.pass_site(door))
                             if door else {"state": "not_set_up"})
            except TenantError as e:
                out[site] = {"error": str(e)}
            finally:
                if claimed:
                    claimed.release(site)
        print(json.dumps({job: out}), flush=True)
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
        out = _KEPT["svc"].pass_all(left, "review" if event["ivn_schedule"] == "review" else "pass")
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
    once = args[0][2:] if args and args[0] in ("--pass", "--review") else ""
    args = args[1:] if once else args
    conf = dict(os.environ, **(env_file(args[0]) if args else {}))
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY"))):
        raise SystemExit("set IVN_SHOP_URL and IVN_SHOP_KEY (one retailer), or IVN_LIBRARY_APP with a store (many "
                         "retailers)")
    svc = Service(conf)
    if once:                                          # one pass or review, as the hosting's schedule runs it
        svc.pass_all(job=once, by_hand=True)
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": ags.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
