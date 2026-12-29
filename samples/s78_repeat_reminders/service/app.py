#!/usr/bin/env python3
"""S78 — *Refill reminders*: the service that keeps the due list and makes the reminders (standard
library only).

    a schedule ``pass`` (hourly): for each connected retailer, reads the repeat items (the app's field on Item, and the
                        variants of a repeat template), the stores' walk-in customers and the site's clock; reads the till's
                        sales and returns of those items since a week before the newest sale it follows (180 days back
                        for an item it follows for nobody yet), and keeps one *Refill due* per customer and item
                        (``rpt.plan_sales``, ``rpt.plan_returns``); turns a record Due within 3 days of its date, and
                        closes one 30 days past it (``rpt.plan_dates``), one whose order was changed to another item
                        (``rpt.plan_changed``) and a walk-in customer's (``rpt.plan_walk_ins``); between 09:00 and 18:00 on the site's clock,
                        makes one *Refill reminder* per customer a day on the channels the customer's consent allows
                        (``rpt.plan_reminders``), and writes on each due record the channels the customer said no to
                        (``said_no``: staff call from that list). Only what changed is written; a step is two writes (``rpt.writes``:
                        the mark its condition reads, then the step).
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

There is nothing to press: the store opens the list in iVendNext Desk, and the retailer's own Notification on *Repeat
reminder* sends the message. Every read and write is made with the app's own integration user's key (that user's rights):
read on POS Invoice, POS Profile, Warehouse, Customer, Item and System Settings, the Consent app's purposes and consents once the
retailer gives the app's role Read on them, and the app's own records. It reads no amount, keeps nothing between passes (the newest sale it
follows dates the next read) and writes only its own records.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user)
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_rpt), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
RPT_PREFIX (default PP RPT; IVENDNEXT RPT for the library's app)
RPT_CONSENT_PREFIX (default IVENDNEXT CNS, the App library's Consent; PP CNS for the kit's sample S69)

    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
    python3 service/app.py service/.env.local            # the web server (health and the handshake)
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``) and the pass are S73's (``samples/s73_orders_waiting/service/app.py``), the site's clock S75's
(``samples/s75_aged_stock/service/app.py``), kit ``main`` 2026-12-16: a defect here is a defect there — report it on the
Partner Programme's board.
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
import rpt  # noqa: E402
import shops  # noqa: E402

SITE_DEFAULT_ZONE = "Asia/Kolkata"   # the zone a site keeps its clock in when its setup never set one (S71's)
READ_S = 30.0                        # one read in the pass, where nobody waits
READERS = 8                          # reads at once
WRITERS = 4                          # record writes at once
NIGHT = 2                            # the hour, on the site's clock, of the one pass a day that asks for every record to close
REDATED = 2000                       # records one pass dates again after *Lasts* changed: the next passes write the rest
NAMES_BYTES = 1200                   # the names in one read's filter, as its address carries them: a site refuses a
                                     # request line over 4,094 bytes, and one letter of a non-Latin name takes 8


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

    def delete(self, doctype: str, name: str) -> None:
        self._open("DELETE", self._url(f"{doctype}/{name}"), doctype, None)


def tenant_of(url: str, key: str) -> Tenant:
    """A retailer's door from the key the retailer's site handed over ("<api key>:<api secret>")."""
    api_key, _, api_secret = key.partition(":")
    return Tenant(url, api_key, api_secret)


def parts(names) -> list:
    """The names, sorted, in lists of at most NAMES_BYTES in an address (S77's rule)."""
    out, room = [], 0
    for n in sorted({n for n in names if n}):
        size = len(urllib.parse.quote_plus(json.dumps(n))) + 4          # and the comma before it
        if not out or size > room:
            out.append([])
            room = NAMES_BYTES
        out[-1].append(n)
        room -= size
    return out


class Service:
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("RPT_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but RPT_PREFIX is not (IVENDNEXT RPT for the App library's app)")
        rpt.use_prefix(prefix or "PP RPT")
        self.consent = (conf.get("RPT_CONSENT_PREFIX") or "IVENDNEXT CNS").strip().upper()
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
        if not calls:
            return []
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(most, len(calls)))) as pool:
            return list(pool.map(lambda f: f(), calls))

    @staticmethod
    def first_alone(calls: list) -> list:
        """New records: the first made alone, then the rest side by side. A site's naming series has no counter row before
        its first record, and two first inserts at once collide on making it (the bench met an HTTP 500)."""
        return [calls[0]()] + Service.together(calls[1:], WRITERS) if calls else []

    @staticmethod
    def batched(read, names) -> list:
        """One read per list of names an address takes (``parts``), the rows together."""
        return [r for b in parts(names) for r in read(b)]

    def local(self, door) -> datetime.datetime:
        """The site's own clock (its time zone in System Settings), else UTC."""
        zone = datetime.timezone.utc
        try:
            name = (door.doc("System Settings", "System Settings") or {}).get("time_zone") or SITE_DEFAULT_ZONE
            zone = zoneinfo.ZoneInfo(name)
        except (TenantError, zoneinfo.ZoneInfoNotFoundError, ValueError):
            zone = datetime.timezone.utc
        return datetime.datetime.fromtimestamp(self.now(), zone)

    def write(self, door, doctype: str, writes: list, out: dict, kind: str, marks: dict | None = None) -> list:
        """Each (name, change) written side by side; a refused one is logged and counted, never raised. ``marks``, on a
        site with the mark field: {name: the mark it was read with}; a state change is then two writes (``rpt.writes``)."""
        def one(name, change):
            def run():
                try:
                    for w in (rpt.writes(change, marks.get(name)) if marks is not None else [change]):
                        door.update(doctype, name, w)
                    if marks is not None:
                        marks[name] = None
                    return name
                except TenantError as e:
                    print(json.dumps({"write_failed": kind, "error": str(e)}), flush=True)
                    return None
            return run
        done = [n for n in self.together([one(n, c) for n, c in writes], WRITERS) if n]
        out[kind] = out.get(kind, 0) + len(done)
        out["failed"] += len(writes) - len(done)
        return done

    @staticmethod
    def first(today: datetime.date) -> str:
        return (today - datetime.timedelta(days=rpt.FIRST_DAYS)).isoformat()

    @staticmethod
    def store_walk_ins(door) -> set | None:
        """The customer the till puts on a sale nobody is named on: the *Cash Customer* of the store's Warehouse. None on a
        site not updated to 0.4.0, whose app has no *Read* on Warehouse: the tills' own customers are then all there is, and
        no record closes for one of 0.4.0's reasons."""
        try:
            return {r["custom_cash_customer"] for r in door.rows("Warehouse", ["custom_cash_customer"],
                                                                 [["custom_cash_customer", "is", "set"]])}
        except TenantError as e:
            if e.code != 403:
                raise
            return None

    def disabled(self, door, customers) -> set:
        """Which of these customers the retailer switched off (*Erase personal data* does it too)."""
        return {r["name"] for r in self.batched(lambda b: door.rows("Customer", ["name"], [["name", "in", b], ["disabled", "=", 1]]),
                                                customers) if r.get("name")}

    @staticmethod
    def replaced(door, since: str) -> set:
        """The orders a later order replaced since then (or the quotation it was made from: no record follows one)."""
        return {r[rpt.PREVIOUS] for r in door.rows("POS Invoice", [rpt.PREVIOUS], [
            ["docstatus", "=", 1], ["is_return", "=", 0], ["transaction_mode", "=", "Order"], [rpt.PREVIOUS, "is", "set"],
            ["posting_date", ">=", since]])}

    def sales(self, door, days: dict, since_known: str, known: set, today: datetime.date, walk_ins: set):
        """The till's sales and returns of the repeat items: those it follows someone for since ``since_known``, the
        others FIRST_DAYS back. ([sale lines], [return lines])."""
        first = self.first(today)
        groups = [(sorted(i for i in days if i in known), since_known), (sorted(i for i in days if i not in known), first)]
        # the site leaves the walk-ins out while their names fit in the address; ``rpt.newest_sales`` drops them always
        outside = [["customer", "not in", sorted(walk_ins)]] if len(parts(walk_ins)) == 1 else []

        def read(fields, filters, since):
            return lambda b: door.rows("POS Invoice", fields, [["docstatus", "=", 1], ["customer", "is", "set"],
                                                               ["posting_date", ">=", since],
                                                               ["POS Invoice Item", "item_code", "in", b]] + filters + outside)
        calls = []
        for items, since in groups:
            if items:
                calls.append(lambda items=items, since=since: self.batched(read(
                    rpt.SALE_FIELDS, [["is_return", "=", 0], ["transaction_mode", "in", rpt.SALE_MODES]], since), items))
                calls.append(lambda items=items, since=since: self.batched(read(
                    rpt.RETURN_FIELDS, [["is_return", "=", 1]], since), items))
        got = self.together(calls)
        return [r for g in got[0::2] for r in g], [r for g in got[1::2] for r in g]

    @staticmethod
    def due_rows(door, filters: list, marks: dict) -> list:
        """Due records with their mark, kept in ``marks`` ({name: mark}). A site still on 0.1.0 has no mark field and
        its steps no condition: a read naming the field answers 417, so it reads without it and ``marks["*"]`` turns
        False (each move is then one write)."""
        if marks.get("*", True):
            try:
                rows = door.rows(rpt.DUE, rpt.DUE_FIELDS + [rpt.MARK], filters)
                marks.update({r["name"]: r.get(rpt.MARK) for r in rows if r.get("name")})
                return rows
            except TenantError as e:
                if e.code != 417:
                    raise
                marks["*"] = False
        return door.rows(rpt.DUE, rpt.DUE_FIELDS, filters)

    @staticmethod
    def marked(marks: dict):
        """The marks to write with: None on a site still on 0.1.0."""
        return marks if marks.get("*", True) else None

    def pass_site(self, door) -> dict:
        """One retailer: the due list kept by the till's sales and the date, and the day's reminders."""
        f = rpt.field()
        marks: dict = {}
        clock = self.local(door)
        today = clock.date()
        items, tills, stores, newest, followed = self.together([
            lambda: door.rows("Item", ["name", "has_variants", f], [[f, ">", 0]]),
            lambda: door.rows("POS Profile", ["name", "customer"], []),
            lambda: self.store_walk_ins(door),
            lambda: door.rows(rpt.DUE, ["bought_at"], [], order_by="bought_at desc", limit=1),
            lambda: door.rows(rpt.DUE, ["item"], [], group_by="item"),
        ])
        templates = [r["name"] for r in items if str(r.get("has_variants")) == "1"]
        variants = self.batched(lambda b: door.rows("Item", ["name", "variant_of", f], [["variant_of", "in", b]]),
                                templates)
        days = rpt.days_of(items, variants)
        walk_ins = {t["customer"] for t in tills if t.get("customer")} | (stores or set())
        # a step the retailer added is asked for once a night: one with no *Close* of the app's own refuses it each time
        still = [["workflow_state", "in", [rpt.WAITING, rpt.DUE_STATE, rpt.DONE]] if clock.hour != NIGHT
                 else ["workflow_state", "!=", rpt.CLOSED], ["closed_why", "is", "not set"]]
        out = {"repeat_items": len(days), "made": 0, "moved": 0, "returned": 0, "redated": 0, "dated": 0,
               "reminders": 0, "failed": 0}

        if days:
            mark = rpt.day_of((newest[0] or {}).get("bought_at")) if newest else None
            since = ((mark - datetime.timedelta(days=rpt.OVERLAP_DAYS)) if mark
                     else today - datetime.timedelta(days=rpt.FIRST_DAYS)).isoformat()
            sold, back = self.sales(door, days, since, {r.get("item") for r in followed}, today, walk_ins)
            # an order is never older than the one it replaces: from the oldest sale read, an item marked today included
            replaced = self.replaced(door, self.first(today) if clock.hour == NIGHT
                                     else min([since] + [str(r.get("posting_date"))[:10] for r in sold]))
            last = rpt.newest_sales([r for r in sold if r.get("name") not in replaced], walk_ins, days)
            customers = {c for c, _ in last} | {r.get("customer") for r in back if r.get("customer")}
            rows = self.batched(lambda b: self.due_rows(door, [["customer", "in", b]], marks), customers)
            by_key = rpt.records_by_key(rows)
            inserts, updates = rpt.plan_sales(last, by_key, days, today)
            held = {r.get("name"): r.get("customer") for r in by_key.values()}
            gone = self.disabled(door, {b["customer"] for b in inserts} | {held[n] for n, _ in updates})
            if gone:                    # a disabled customer (erased ones too) gets no record, and theirs is not started again
                inserts = [b for b in inserts if b["customer"] not in gone]
                updates = [(n, c) for n, c in updates if held[n] not in gone]
                out["disabled_customers"] = len(gone)

            def make(body):
                def run():
                    try:
                        return door.insert(rpt.DUE, body)
                    except TenantError as e:
                        print(json.dumps({"write_failed": "made", "error": str(e)}), flush=True)
                        return None
                return run
            for made in self.first_alone([make(b) for b in inserts]):
                if made:
                    out["made"] += 1
                    by_key[(made.get("customer"), made.get("item"))] = {k: made.get(k) for k in rpt.DUE_FIELDS}
                else:
                    out["failed"] += 1
            changes = dict(updates)
            for name in self.write(door, rpt.DUE, updates, out, "moved", self.marked(marks)):
                for k, rec in by_key.items():
                    if rec.get("name") == name:
                        by_key[k] = dict(rec, **changes[name])
            hit = {r.get("return_against") for r in back if r.get("return_against")}
            touched = [r for r in by_key.values() if r.get("last_sale") in hit]
            if touched:
                every = self.batched(lambda b: door.rows("POS Invoice", rpt.RETURN_FIELDS,
                                                         [["docstatus", "=", 1], ["is_return", "=", 1],
                                                          ["return_against", "in", b]]),
                                     [r["last_sale"] for r in touched])
                self.write(door, rpt.DUE, rpt.plan_returns(touched, every), out, "returned", self.marked(marks))
            if stores is not None and replaced:
                rows = self.together([lambda b=b: self.due_rows(door, [["last_sale", "in", b]] + still, marks)
                                      for b in parts(replaced)])
                self.write(door, rpt.DUE, rpt.plan_changed([r for g in rows for r in g if r.get("item") in days], replaced, last), out,
                           "changed", self.marked(marks))
            self.redate(door, days, today, out, marks)

        if stores is not None and walk_ins:
            rows = self.batched(lambda b: self.due_rows(door, [["customer", "in", b]] + still, marks), walk_ins)
            self.write(door, rpt.DUE, rpt.plan_walk_ins(rows, walk_ins), out, "walk_ins", self.marked(marks))

        soon = (today + datetime.timedelta(days=rpt.REMIND_BEFORE)).isoformat()
        # a step the retailer added: open until the record says why it closed. Every one is asked for once a night, and in
        # the other passes the past week's alone: a step with no *Close* of the app's own refuses it each time
        gone, week = ((today - datetime.timedelta(days=rpt.LAPSE_AFTER + n)).isoformat() for n in (0, 7))
        waiting, overdue, added = self.together([
            lambda: self.due_rows(door, [["workflow_state", "=", rpt.WAITING], ["due_on", "<=", soon]], marks),
            lambda: self.due_rows(door, [["workflow_state", "in", [rpt.DUE_STATE, rpt.DONE]], ["due_on", "<", gone]], marks),
            lambda: self.due_rows(door, [["workflow_state", "not in", [rpt.WAITING, rpt.DUE_STATE, rpt.DONE, rpt.CLOSED]],
                                         ["closed_why", "is", "not set"], ["due_on", "<", gone]]
                                  + ([] if clock.hour == NIGHT else [["due_on", ">=", week]]), marks),
        ])
        gone = self.disabled(door, {r.get("customer") for r in waiting})      # one disabled since the sale never reaches the call list
        waiting = [r for r in waiting if r.get("customer") not in gone]
        self.write(door, rpt.DUE, rpt.plan_dates(waiting, overdue + added, today), out, "dated", self.marked(marks))

        self.say_no(door, out, marks)
        if rpt.in_hours(clock.hour):
            self.remind(door, days, today, out, marks, walk_ins)
        else:
            out["reminders"] = "not_the_hours"
        return out

    def say_no(self, door, out: dict, marks: dict) -> None:
        """On each record staff may call from (Due, and a step the retailer added), the channels its customer said no to in
        Consent, kept as Consent says today: two small reads, and a third for the customers of a withdrawn consent alone."""
        try:
            open_ = door.rows(rpt.DUE, ["name", "customer", rpt.SAID_NO], [["workflow_state", "not in", [rpt.WAITING, rpt.DONE, rpt.CLOSED]]])
        except TenantError as e:
            if e.code != 417:
                raise
            return                          # a site not updated to 0.5.0 has no such field
        if not open_:
            return
        about = [["purpose", "=", rpt.PURPOSE], ["channel", "in", list(rpt.ASKED)]]
        try:
            no = {r.get("customer") for r in door.rows(f"{self.consent} Consent", ["customer"], about + [["status", "=", "Withdrawn"]])}
            consents = self.batched(lambda b: door.rows(f"{self.consent} Consent", ["customer", "channel", "status"],
                                                        about + [["customer", "in", b]], order_by="modified desc"),
                                    no & {r.get("customer") for r in open_})
        except TenantError as e:            # Consent not installed, or the app's role not given Read on it: left as it stands
            out["said_no"] = f"unreadable ({e.code or e.kind or 'no answer'})"
            return
        want = rpt.said_no(consents)
        self.write(door, rpt.DUE, [(r["name"], {rpt.SAID_NO: want.get(r.get("customer"), "")}) for r in open_
                                   if (r.get(rpt.SAID_NO) or "") != want.get(r.get("customer"), "")], out, "said_no", self.marked(marks))

    def redate(self, door, days: dict, today: datetime.date, out: dict, marks: dict) -> None:
        """The records nobody was reminded of yet, dated again where the item's *Lasts* is no longer the one they hold: one
        grouped read of the figures in use, then the records of the items that differ."""
        fresh = [["workflow_state", "in", [rpt.WAITING, rpt.DUE_STATE]], ["reminder", "is", "not set"]]
        held = door.rows(rpt.DUE, ["item", "days_per_unit"], fresh, group_by="item, days_per_unit")
        stale = {r["item"] for r in held if r.get("item") in days and not rpt.same_days(r.get("days_per_unit"), days[r["item"]])}
        if stale:
            rows = self.batched(lambda b: self.due_rows(door, [["item", "in", b]] + fresh, marks), stale)
            self.write(door, rpt.DUE, rpt.plan_lasts(rows, days, today)[:REDATED], out, "redated", self.marked(marks))

    def remind(self, door, days: dict, today: datetime.date, out: dict, marks: dict, walk_ins: set) -> None:
        """The day's reminders: one per customer with a Due record not yet on one, where their consent allows it, and whose
        item is still a repeat item (*Lasts* emptied: typed on the wrong item). Never a walk-in customer, whose record may
        still be open because the site refused to close it."""
        due = [r for r in self.due_rows(door, [["workflow_state", "=", rpt.DUE_STATE], ["reminder", "is", "not set"],
                                               ["due_on", ">=", today.isoformat()]], marks)
               if r.get("item") in days and r.get("customer") not in walk_ins]
        who = sorted({r["customer"] for r in due if r.get("customer")})
        if not who:
            return
        cust_rows, today_rows = self.together([
            lambda: self.batched(lambda b: door.rows("Customer", rpt.CUSTOMER_FIELDS, [["name", "in", b]]), who),
            lambda: self.batched(lambda b: door.rows(rpt.REMINDER, ["customer"], [["date", "=", today.isoformat()],
                                                                                 ["customer", "in", b]]), who),
        ])
        try:
            purpose = door.rows(f"{self.consent} Purpose", ["name", "needs_no_consent"], [["name", "=", rpt.PURPOSE]])
            consents = [] if not purpose or str(purpose[0].get("needs_no_consent")) == "1" else self.batched(
                lambda b: door.rows(f"{self.consent} Consent", ["customer", "channel", "status"],
                                    [["purpose", "=", rpt.PURPOSE], ["channel", "in", list(rpt.CHANNELS)],
                                     ["customer", "in", b]], order_by="modified desc"), who)
        except TenantError as e:            # Consent not installed, or the app's role not given Read on it
            out["consent"] = f"unreadable ({e.code or e.kind or 'no answer'}): no reminder made"
            return
        if not purpose:
            out["consent"] = f"no purpose {rpt.PURPOSE!r} in Consent: no reminder made"
            return
        allowed = rpt.consent_of(purpose[0], consents)
        plan, counts = rpt.plan_reminders(due, {r.get("customer") for r in today_rows},
                                          {c["name"]: c for c in cust_rows if c.get("name")}, allowed, today)
        out.update({k: v for k, v in counts.items() if k != "reminders"})

        def make(cust, body, names):
            def run():
                try:
                    made = door.insert(rpt.REMINDER, body)
                except TenantError as e:
                    print(json.dumps({"write_failed": "reminder", "error": str(e)}), flush=True)
                    return [], 1
                return [(n, {"reminder": made["name"]}) for n in names], 0
            return run
        links, failed = [], 0
        for got, bad in self.first_alone([make(*p) for p in plan]):
            links += got
            failed += bad
        out["failed"] += failed
        out["reminders"] = len(plan) - failed
        self.write(door, rpt.DUE, links, out, "linked", self.marked(marks))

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
    print(json.dumps({"listening": srv.server_address[1], "prefix": rpt.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
