#!/usr/bin/env python3
"""S82 — *Cycle count planner*: the service that proposes each store's weekly count list, puts a released list on the store's
iVendNext Handheld as a count request, clears the request again and shows which items had a difference (standard library only).

    a schedule ``lists`` (hourly, working at 02:00 and 03:00 on the site's clock): for each store that names its counters,
                        the week's list made, or an unreleased older one made afresh; then the results of the lists sent
                        lately.
    a schedule ``pass`` (every 15 minutes): each released list becomes one draft Stock Reconciliation with a to-do for each
                        counter (which is what puts it on their Handheld); a request a week old, or replaced by the
                        store's next weekly list, is deleted; its to-dos follow the store's *Counts go to*.
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

There is nothing to press: a person takes *Release* on the list in iVendNext Desk. Every read and write is made with the
app's own integration user's key (that user's rights). The app submits nothing and cancels nothing; the only records it
deletes are drafts whose *Count list* it has just read filled. It never lists the workflow's states: a list is sent once the
workflow has written its mark (``released``) and it has no *Sent on*, whatever step a retailer added.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_ccp), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
CCP_PREFIX (default PP CCP; IVENDNEXT CCP for the library's app)

    python3 service/app.py --pass service/.env.local     # one 15-minute pass
    python3 service/app.py --lists service/.env.local    # the nightly work, now
    python3 service/app.py service/.env.local            # the web server (health and the handshake)
On CitiXsys hosting it runs as a FUNCTION with two schedules (app.json "runs": "function"; ``lambda_handler`` below).

The two schedules and the site's clock are S75's (``samples/s75_aged_stock/service/app.py``), the door (``Tenant``) with the
site's own refusal words and the delete S77's (``samples/s77_bought_together/service/app.py``), the first new record made
alone S73's, kit ``main`` ``22c8b07d``: a defect here is a defect there — report it on the Partner Programme's board.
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
import ccp  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402

READ_S = 60.0                        # one call in a pass, where nobody waits: a request of many lines is one save
TOGETHER = 4                         # stores or lists worked on at once
NAMES_BYTES = 2000                   # one read's list of names, as its address holds it: a site refuses a line over 4,094 bytes
PAGE = int(os.environ.get("CCP_PAGE") or 1000)     # stock rows in one read (a test bench sets fewer)
KEEP_S = 90                          # nothing new is started this long before the run's time ends, for the work begun
NEVER = float("inf")
SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (S71's)
TODO, REQUEST, ROW = "ToDo", "Stock Reconciliation", "Stock Reconciliation Item"
FLAGS = ["has_serial_no", "has_batch_no", "disabled", "end_of_life", "is_customer_provided_item"]
BUSY = ("QueryDeadlockError", "QueryTimeoutError", "TimestampMismatchError")    # another save was in the way: tried again


class TenantError(Exception):
    def __init__(self, msg: str, code: int | None = None, kind: str = "", words: str = ""):
        super().__init__(msg)
        self.code = code            # the retailer's HTTP status, when it answered one
        self.kind = kind            # the retailer's error type (exc_type)
        self.words = words          # the retailer's own message to a person, when it gave one


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # a key never travels to another host
        return None


def _answer(e: urllib.error.HTTPError) -> tuple[str, str]:
    """(the error type, the last message the site shows a person: the refusal comes after any warning)."""
    try:
        body = json.loads(e.read(64 * 1024) or b"{}")
    except (OSError, ValueError, http.client.HTTPException, AttributeError):
        return "", ""
    kind = body.get("exc_type") if isinstance(body, dict) else None
    return kind if isinstance(kind, str) and kind.isidentifier() else "", _words(body)


def _words(body) -> str:
    """The answer's last message to a person, without its markup."""
    words = ""
    try:
        said = json.loads(json.loads(body.get("_server_messages") or "[]")[-1])
        words = said.get("message", "") if isinstance(said, dict) else str(said)
    except (ValueError, IndexError, TypeError, AttributeError):
        pass
    while "<" in words and ">" in words.split("<", 1)[1]:
        head, rest = words.split("<", 1)
        words = head + rest.split(">", 1)[1]
    return " ".join(words.split())[:300]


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
            kind, words = _answer(e)
            e.close()
            raise TenantError(f"{method} {what} -> HTTP {e.code}", e.code, kind, words) from None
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
             group_by: str = "", start: int = 0) -> list:
        query = {"fields": fields, "filters": filters, "limit_page_length": limit}
        if start:
            query["limit_start"] = start
        if order_by:
            query["order_by"] = order_by
        if group_by:
            query["group_by"] = group_by
        return [r for r in self._data("GET", doctype, query=query, kind=list) if isinstance(r, dict)]

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        """Save one of the app's own records (a PUT is answered with the whole record)."""
        return self._data("PUT", f"{doctype}/{name}", body)

    def delete(self, doctype: str, name: str) -> None:
        self._open("DELETE", self._url(f"{doctype}/{name}"), doctype, None)


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("CCP_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but CCP_PREFIX is not (IVENDNEXT CCP for the App library's app)")
        ccp.use_prefix(prefix or "PP CCP")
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
    def first_alone(calls: list) -> list:
        """The first call made alone, then the rest side by side: a site's naming series has no counter row before its
        first record, and two first inserts at once collide on making it."""
        if not calls:
            return []
        with concurrent.futures.ThreadPoolExecutor(max_workers=TOGETHER) as pool:
            return [calls[0]()] + list(pool.map(lambda f: f(), calls[1:]))

    @staticmethod
    def batched(read, names) -> list:
        """One read per part of the names (a part's list fits NAMES_BYTES in the address), the rows together."""
        out, part = [], []
        for n in sorted(n for n in set(names) if n):
            if part and len(urllib.parse.quote_plus(json.dumps(part + [n]))) > NAMES_BYTES:
                out += read(part)
                part = []
            part.append(n)
        return out + (read(part) if part else [])

    def clock(self, door) -> tuple[datetime.datetime, str]:
        """(the site's own time, its first day of the week). A clock that can't be read stops the work: another zone's
        would send a list on the wrong day."""
        s = door.doc("System Settings", "System Settings")
        try:
            zone = zoneinfo.ZoneInfo(s.get("time_zone") or SITE_DEFAULT_ZONE)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            raise TenantError(f"the site's time zone is not known: {s.get('time_zone')}") from None
        return (datetime.datetime.fromtimestamp(self.now(), zone).replace(microsecond=0, tzinfo=None),
                s.get("first_day_of_the_week") or "Sunday")

    @staticmethod
    def stores(door) -> dict:
        """{store: {company, disabled, many, counters}}: the stores that name at least one counter."""
        out = {}
        for w in door.rows("Warehouse", ["name", "company", "disabled", ccp.field("items"),
                                         f"{ccp.field('counters')}.user as counter"], [["is_group", "=", 0]]):
            if w.get("counter"):
                s = out.setdefault(w["name"], {"company": w.get("company"), "disabled": bool(ccp.num(w.get("disabled"))),
                                               "many": ccp.size(w.get(ccp.field("items"))), "counters": []})
                if w["counter"] not in s["counters"]:
                    s["counters"].append(w["counter"])
        return out

    # ---- once a night ----

    def lists_site(self, door, stop: float = NEVER, now: bool = False) -> dict:
        """The nightly work: each store's list for the week, then the results of the lists sent lately. The schedule calls
        it every hour; it works at LISTS_HOUR on the site's own clock and again the hour after, for a store that failed or
        was left for later (and the night the clocks skip an hour), or ``now`` (a run by hand). Nothing new is started
        after ``stop``."""
        clock, first = self.clock(door)
        if not now and clock.hour not in (ccp.LISTS_HOUR, ccp.LISTS_HOUR + 1):
            return {"state": "not_the_hour"}
        out = {"made": 0, "afresh": 0, "waiting": 0, "done": 0, "nothing": 0,
               "failed": 0, "later": 0}
        stores = {n: s for n, s in self.stores(door).items() if not s["disabled"]}
        week = ccp.week_start(clock.date(), first)
        waiting = {}
        for r in door.rows(ccp.LIST, ["name", "store", "workflow_state", "week_of"],
                           [["weekly", "=", 1], ["sent_on", "is", "not set"]]):
            waiting.setdefault(r["store"], []).append(r)
        sent = {r["store"] for r in door.rows(ccp.LIST, ["store"], [["weekly", "=", 1], ["sent_on", ">=", week.isoformat()]])}

        def one(store):
            def run():
                if time.monotonic() > stop:
                    return "later"             # the next hour, or the next night, makes it
                mine = waiting.get(store) or []
                stale = [r for r in mine if r["workflow_state"] == ccp.PROPOSED and (ccp.day(r.get("week_of")) or week) < week]
                if mine and not (len(mine) == len(stale) == 1):
                    return "waiting"           # this week's, released, or at a step the retailer added: left as it is
                if not mine and store in sent:
                    return "done"
                try:
                    lines = self.propose(door, store, stores[store]["many"], clock.date())
                    if not lines:
                        return "nothing"
                    if stale:
                        door.update(ccp.LIST, stale[0]["name"], {"week_of": week.isoformat(), "items": lines})
                        return "afresh"
                    door.insert(ccp.LIST, {"store": store, "week_of": week.isoformat(), "weekly": 1, "items": lines})
                    return "made"
                except TenantError as e:
                    print(json.dumps({"store_failed": str(e)}), flush=True)       # never the store's name: nothing is kept
                    return "failed"
            return run

        for kind in self.first_alone([one(s) for s in sorted(stores)]):
            out[kind] += 1
        out["results"] = self.results(door, clock, stop)
        return out

    def propose(self, door, store: str, many: int, today: datetime.date) -> list:
        """The store's lines for the week. The stock is read from the highest value down, a page at a time, until enough
        items can be counted: the weekly lists can't have asked more than that inside the 26 weeks the rule looks back."""
        flags = [f"item_code.{f} as {f}" for f in FLAGS]
        fields = ["item_code as item", "actual_qty as qty", "stock_value as value"] + flags

        def pages(filters, order_by, enough=None):
            out, start = [], 0
            while True:
                page = door.rows("Bin", fields, [["warehouse", "=", store]] + filters, order_by=order_by, limit=PAGE, start=start)
                out += [r for r in page if r.get("item") and not ccp.not_countable(r, today)]
                start += PAGE
                if len(page) < PAGE or (enough and len(out) >= enough):
                    return out
        valued = pages([["actual_qty", ">", 0], ["stock_value", ">", 0]], "stock_value desc, item_code asc",
                       (ccp.WEEKS_MAX + 1) * many)
        negative = pages([["actual_qty", "<", 0]], "item_code asc")
        if not valued and not negative:
            return []
        since = (today - datetime.timedelta(weeks=ccp.WEEKS_MAX)).isoformat()
        last = {}
        for r in door.rows(ccp.LIST, ["sent_on", f"`tab{ccp.LINE}`.item as item", f"`tab{ccp.LINE}`.result as result"],
                           [["store", "=", store], ["sent_on", ">=", since]]):
            if not str(r.get("result") or "").startswith(ccp.NOT_SENT):
                last[r["item"]] = ccp.latest(last.get(r["item"]), ccp.day(r["sent_on"]))
        for r in door.rows(REQUEST, ["max(posting_date) as counted_on", f"`tab{ROW}`.item_code as item"],
                           [["docstatus", "=", 1], ["purpose", "=", REQUEST], ["posting_date", ">=", since],
                            [ROW, "warehouse", "=", store]], group_by=f"`tab{ROW}`.item_code"):
            last[r["item"]] = ccp.latest(last.get(r["item"]), ccp.day(r["counted_on"]))
        return ccp.propose(negative, valued, last, many, today)

    def results(self, door, clock: datetime.datetime, stop: float) -> int:
        """Each list sent lately: which of its items a count at its store changed, by the count's own date."""
        since = (clock - datetime.timedelta(days=ccp.RESULT_DAYS)).isoformat(" ")
        lists = door.rows(ccp.LIST, ["name", "store", "sent_on", "differences"], [["sent_on", ">=", since]])
        if not lists:
            return 0
        still = {r[ccp.field("list")] for r in door.rows(REQUEST, [ccp.field("list")],
                                                         [[ccp.field("list"), "is", "set"], ["docstatus", "=", 0]])}

        def one(r):
            def run():
                if time.monotonic() > stop:
                    return 0
                try:
                    lines = door.doc(ccp.LIST, r["name"]).get("items") or []
                    first = ccp.day(r["sent_on"])
                    dates = [first.isoformat(), (first + datetime.timedelta(days=ccp.REQUEST_DAYS)).isoformat()]
                    counts = self.batched(lambda b: door.rows(
                        REQUEST, [f"`tab{ROW}`.item_code as item", f"`tab{ROW}`.qty as qty", f"`tab{ROW}`.current_qty as was"],
                        [["docstatus", "=", 1], ["purpose", "=", REQUEST], ["posting_date", "between", dates],
                         [ROW, "warehouse", "=", r["store"]], [ROW, "item_code", "in", b]]), [ln["item"] for ln in lines])
                    new, found = ccp.results(lines, counts, r["name"] not in still)
                    if found == ccp.num(r.get("differences")) and all(
                            (a.get("result") or "") == b["result"] and (a.get("difference") or "") == (b.get("difference") or "")
                            for a, b in zip(lines, new)):
                        return 0
                    door.update(ccp.LIST, r["name"], {"items": new, "differences": found})
                    return 1
                except TenantError as e:
                    print(json.dumps({"results_failed": r["name"], "error": str(e)}), flush=True)
                    return 0
            return run
        return sum(self.first_alone([one(r) for r in lists]))

    # ---- every 15 minutes ----

    def pass_site(self, door, stop: float = NEVER) -> dict:
        out = {"sent": 0, "refused": 0, "failed": 0, "later": 0}
        todo = door.rows(ccp.LIST, ["name", "store", "problem"], [["released", "is", "set"], ["sent_on", "is", "not set"]],
                         order_by="creation asc")
        # the open requests first: a site with none, and nothing to send, is asked no more
        open_ = door.rows(REQUEST, ["name", ccp.field("list"), "creation"], [[ccp.field("list"), "is", "set"], ["docstatus", "=", 0]])
        if not todo and not open_:
            return out
        clock, stores = self.clock(door)[0], self.stores(door)

        def one(r):
            def run():
                if time.monotonic() > stop:
                    return "later"
                try:
                    problem = self.send(door, r["name"], r["store"], stores.get(r["store"]), clock)
                except TenantError as e:
                    print(json.dumps({"list_failed": r["name"], "error": str(e)}), flush=True)
                    if not (e.code and 400 <= e.code < 500 and e.code not in (401, 408, 429)) or e.kind in BUSY:
                        return "failed"            # down, slow or busy: the next pass tries again, and it is no Problem
                    problem = e.words or f"iVendNext refused the count request ({e.kind or e.code})."
                if not problem:
                    return "sent"
                try:
                    if problem != (r.get("problem") or ""):
                        door.update(ccp.LIST, r["name"], {"problem": problem})
                except TenantError as e:
                    print(json.dumps({"problem_failed": r["name"], "error": str(e)}), flush=True)
                return "refused"
            return run

        for kind in self.first_alone([one(r) for r in todo]):
            out[kind] += 1
        out.update(self.follow(door, clock, stores, stop))
        return out

    def send(self, door, name: str, store: str, at: dict | None, clock: datetime.datetime) -> str:
        """One released list made a count request with its counters' to-dos; "" once it is on their Handheld, else what
        stops it. A pass whose answer was lost finds the request it made and finishes that one."""
        if not at:
            return ccp.NO_COUNTER
        lines = door.doc(ccp.LIST, name).get("items") or []
        codes = list(dict.fromkeys(ln["item"] for ln in lines))      # an item listed twice is asked once
        items = {i["name"]: i for i in self.batched(lambda b: door.rows(
            "Item", ["name", "item_name", "item_group", "is_stock_item", "has_variants"] + FLAGS, [["name", "in", b]]), codes)}
        why = {c: (ccp.not_countable(items[c], clock.date()) if c in items else "not found") for c in codes}
        link = ccp.field("list")
        made = door.rows(REQUEST, ["name", f"`tab{ROW}`.item_code as item"], [[link, "=", name], ["docstatus", "<", 2]])
        if made:
            request, on_it = made[0]["name"], {m["item"] for m in made}
        else:
            good = [c for c in codes if not why[c]]
            if not good:
                self.mark(door, name, lines, why, set())
                return ccp.NOTHING_LEFT
            stock = {b["item_code"]: b.get("actual_qty") for b in self.batched(lambda b: door.rows(
                "Bin", ["item_code", "actual_qty"], [["warehouse", "=", store], ["item_code", "in", b]]), good)}
            answer = door.insert(REQUEST, {
                "company": at["company"], "purpose": REQUEST, "set_warehouse": store, link: name,
                "items": ccp.request_lines([{"item": c, "qty": stock.get(c), "item_name": items[c].get("item_name"),
                                             "item_group": items[c].get("item_group")} for c in good], store)})
            request, on_it = answer["name"], {ln.get("item_code") for ln in answer.get("items") or []}
        have = {t["allocated_to"] for t in self.todos(door, [request])}
        for user in at["counters"]:
            if user not in have:
                self.ask(door, request, store, user, clock)
        self.mark(door, name, lines, why, on_it, clock)
        return ""

    @staticmethod
    def mark(door, name: str, lines: list, why: dict, on_it: set, clock: datetime.datetime | None = None) -> None:
        """The list says what was sent (``clock``: it is on the Handheld now) and why the rest was not."""
        new = [{**ln, "result": "" if ln["item"] in on_it else
                f"{ccp.NOT_SENT}: {why[ln['item']]}" if why.get(ln["item"]) else ccp.NOT_SENT} for ln in lines]
        body = {"items": new}
        if clock:
            body.update(sent_on=clock.isoformat(" "), items_sent=len(on_it), problem="")
        elif all((a.get("result") or "") == b["result"] for a, b in zip(lines, new)):
            return
        door.update(ccp.LIST, name, body)

    @staticmethod
    def ask(door, request: str, store: str, user: str, clock: datetime.datetime) -> None:
        """A to-do on the request: the Handheld lists the requests given to its user."""
        door.insert(TODO, {"allocated_to": user, "reference_type": REQUEST, "reference_name": request, "priority": "Medium",
                           "date": (clock.date() + datetime.timedelta(days=ccp.REQUEST_DAYS)).isoformat(),
                           "description": f"Count the items asked for at {store}: on iVendNext Handheld, open Stock Take and "
                                          "look under The back office asked for a count."})

    def todos(self, door, requests: list) -> list:
        return self.batched(lambda b: door.rows(
            TODO, ["name", "allocated_to", "reference_name", "status"],
            [["reference_type", "=", REQUEST], ["reference_name", "in", b], ["status", "!=", "Cancelled"]]), requests)

    def follow(self, door, clock: datetime.datetime, stores: dict, stop: float) -> dict:
        """The open requests: one a week old, or replaced by its store's next weekly list, is deleted; the rest follow the
        store's *Counts go to*. A to-do its counter closed is left closed: they are done with it."""
        out = {"cleared": 0, "asked": 0, "dropped": 0, "follow_failed": 0}
        link = ccp.field("list")
        open_ = door.rows(REQUEST, ["name", link, "creation"], [[link, "is", "set"], ["docstatus", "=", 0]])
        if not open_:
            return out
        lists = {r["name"]: r for r in self.batched(lambda b: door.rows(
            ccp.LIST, ["name", "store", "sent_on", "weekly"], [["name", "in", b]]), [r[link] for r in open_])}
        newest = {r["store"]: ccp.moment(r["last_sent"]) for r in door.rows(
            ccp.LIST, ["store", "max(sent_on) as last_sent"], [["weekly", "=", 1], ["sent_on", "is", "set"]], group_by="store")}
        todos = {}
        for t in self.todos(door, [r["name"] for r in open_]):
            todos.setdefault(t["reference_name"], []).append(t)
        for r in open_:
            if time.monotonic() > stop:
                break                                # the next pass does the rest
            if not r.get(link):
                continue                             # only a request this read says is the app's is ever touched
            of = lists.get(r[link]) or {}
            sent = ccp.moment(of.get("sent_on"))
            if of and not sent:
                continue                             # not finished yet: the next pass sends it
            due = (sent or ccp.moment(r.get("creation")) or clock) + datetime.timedelta(days=ccp.REQUEST_DAYS)
            replaced = ccp.num(of.get("weekly")) and newest.get(of["store"]) and newest[of["store"]] > sent
            try:
                if clock >= due or replaced:
                    door.delete(REQUEST, r["name"])
                    out["cleared"] += 1
                    continue
                if not of:
                    continue
                now = (stores.get(of["store"]) or {}).get("counters") or []
                mine = todos.get(r["name"]) or []
                for user in now:
                    if user not in {t["allocated_to"] for t in mine}:
                        self.ask(door, r["name"], of["store"], user, sent)
                        out["asked"] += 1
                for t in mine:
                    if t["status"] == "Open" and t["allocated_to"] not in now:
                        door.update(TODO, t["name"], {"status": "Cancelled"})
                        out["dropped"] += 1
            except TenantError as e:
                print(json.dumps({"request_failed": r["name"], "error": str(e)}), flush=True)
                out["follow_failed"] += 1
        return out

    def pass_all(self, seconds: float = 900, job: str = "pass", by_hand: bool = False) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once)."""
        out = {}
        end = time.monotonic() + seconds - KEEP_S
        claimed = function.Claimed(self.store, seconds, kind=job) if self.app else None
        sites = claimed.sites() if claimed else [self.site]
        for i, site in enumerate(sites):
            now = time.monotonic()
            stop = now + max(0.0, end - now) / (len(sites) - i)     # each retailer an equal share of what is left
            try:
                door = self.door(site, claimed)
                out[site] = ((self.lists_site(door, stop, now=by_hand) if job == "lists" else self.pass_site(door, stop))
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
        out = _KEPT["svc"].pass_all(left, "lists" if event["ivn_schedule"] == "lists" else "pass")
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
    once = args[0][2:] if args and args[0] in ("--pass", "--lists") else ""
    args = args[1:] if once else args
    conf = dict(os.environ, **(env_file(args[0]) if args else {}))
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in ("IVN_SHOP_URL", "IVN_SHOP_KEY"))):
        raise SystemExit("set IVN_SHOP_URL and IVN_SHOP_KEY (one retailer), or IVN_LIBRARY_APP with a store (many "
                         "retailers)")
    svc = Service(conf)
    if once:                                          # one pass, or the nightly work, as the hosting's schedule runs it
        svc.pass_all(job=once, by_hand=True)
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": ccp.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
