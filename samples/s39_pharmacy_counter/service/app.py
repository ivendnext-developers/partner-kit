#!/usr/bin/env python3
"""S39 — *Pharmacy counter*: the service behind the till's check before payment (two subscriptions) and the Desk's
document checks (three), standard library only.

    POST /rxc/dispensary/fill  the dispensary's check from 0.1.4 (``check/1``; refuse): it also fills the prescription's date
    POST /rxc/dispensary       the dispensary's check before 0.1.4 (``check/1``; refuse): the cashier types the date
    POST /rxc/front            the front of the shop's check (``check/1``; allow and flag)
    POST /rxc/desk/order       the document check on Sales Order    (``doccheck/1``, submit)
    POST /rxc/desk/delivery    the document check on Delivery Note  (``doccheck/1``, submit)
    POST /rxc/desk/invoice     the document check on Sales Invoice  (``doccheck/1``, submit)
    POST /rxc/dose             0.2.5: the scan capture (``capture/1``, event scan; allow and flag): the line's *Dose* from the
                               newest active prescription of the sale's customer that lists the item
    POST /rxc/doses            1.3.0: the customer-select capture (``capture/1``; allow and flag): the *Dose* of each medicine
                               on the patient's active prescriptions, by item, for the lines rung before the patient was put on
    POST /rxc/erasure/list     *List patients due* on a <prefix> Erasure (``desk_action/1``, 0.1.4)
    POST /rxc/erasure/erase    *Erase these patients* on it (``desk_action/1``, 0.1.4): the only call that deletes
    GET  /health               200 {"status": "ok"}
    POST /ivendnext/connect · /ivendnext/disconnect   many shops: the app template's handshake (shops.py)

On CitiXsys hosting it runs as a FUNCTION, paid per call (app.json ``"runs": "function"``): it only answers presses, and
it keeps nothing between them but a short copy of the shop's settings, schedules, item groups and its stores' walk-in
customers. Every prescription, pharmacist, patient field and dispensing is a record in the shop, read with the
app's integration key. A till's or the Desk's check writes one record, its own ``<prefix> Dispensing``.

Every 15 minutes (1.6.0) a pass keeps the shop's *Item Alternative* rows in step with its medicines' facts (``Service.match``,
``substitutes.py``): the till offers the medicines with the same active ingredients, strength and dosage form.

Each route is checked with ITS OWN secret, the one the install made for that subscription (``<app>:sub:<key>``).

How a sale is decided (``Service.decide``):
1. the shop's settings, schedules and item groups (kept a minute), the lines' items, their schedule rows and units;
2. a sale with no line under a schedule or a group that needs directions is allowed, after releasing any reservation the
   same sale made on an earlier press of Pay;
3. otherwise the operator's Pharmacist record, whether the patient's record holds each identity field, the named
   prescriptions and the patient's dispensings, each dispensing's status read back from the shop (``rxrules.resolve``);
   A customer who stands for nobody (``Service.walk_ins``) has none of these: a line that needs a named one is refused;
4. ``rxrules.decide``; on allow, the reservation is inserted as the patient's next number. The name is unique: an insert
   another till made first fails, and the decision is made again from a fresh read (at most ``TRIES`` times);
5. this sale's earlier reservation, and every status the shop gave back, are written (best effort).
From release 27.1.0 the till names an exchange's original sale with the goods coming back, and the order a change replaces
(1.4.1): only then are that document and its dispensing looked for (``Service.taken_in``).

When the shop cannot be read, refuses the key, or has not handed over its integration user's key yet, the service
answers 503 and the till applies the subscription's down answer.

ONE SHOP (env or an env file):
    IVN_SECRET_<KEY>   each subscription's secret (handed back at install as pp_rxc:sub:<key>), for the keys
                       DISPENSARY, FRONT, DESK_ORDER, DESK_DELIVERY, DESK_INVOICE; and, for 0.1.4's two buttons,
                       LIST_DUE and ERASE (left out, those buttons are refused and the checks run as before); and, for
                       0.2.5's scan, DOSE (left out, the scan is refused and the till adds the item, flagged, with no dose); and,
                       for 1.3.0's customer select, DOSES (left out, it is refused and the customer goes on, flagged)
    IVN_SHOP_URL       the shop's address, e.g. https://shop.example.com
    IVN_SHOP_KEY       the app's integration user's key, "<api key>:<api secret>"
MANY SHOPS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_rxc), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
RXC_PREFIX (default PP RXC; IVENDNEXT RXC for the library's app) · PORT (default 8080)

    python3 service/app.py [service/.env.local]
"""

from __future__ import annotations

import copy
import datetime
import json
import os
import random
import signal
import sys
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
KIT = os.path.dirname(os.path.dirname(SAMPLE))
sys.path.insert(0, SAMPLE)
sys.path.append(os.path.join(KIT, "tools", "app_template", "service"))   # the template's handshake, never a copy
import asked  # noqa: E402
import function  # noqa: E402
import keepopen  # noqa: E402
import rxrules  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import substitutes  # noqa: E402
import testcall  # noqa: E402
import words  # noqa: E402
from words import say  # noqa: E402

KEPT_TTL = 60          # the shop's settings, schedules and item groups, kept a minute per shop
WALK_INS_TTL = 150     # 1.4.0: its walk-in customers: the sweep reads them each minute, so a sale finds them read already
RESERVE_BY = 4.0       # seconds from the call's arrival: past it the service answers 503 rather than reserve a fill the
                       # till may already have given up on (its 5 s), which would hold the fill until the day closes
READ_TIMEOUT = 2.0     # each read waits at most this (1.0 timed out once on our test bench, a read queued behind
                       # its parallel siblings); the till cuts the whole check at its 5 s and applies the down answer
WRITE_BACK_MAX = 5     # statuses written back per call (the Desk list's words; every decision reads them back anyway)
TRIES = 3              # decide again after another till took the patient's next number first
RECHECK_DAYS = 400     # a dispensing is re-read from the shop this many days (a prescription's life): a cancellation, a
                       # status set by hand
ROWS_MAX = 2000        # a patient's dispensings read per decision (the newest first)
SWEEP_EVERY = 60       # 0.1.6: seconds between two sweeps of each shop's open reservations (app.json "schedule")
SWEEP_DAYS = 3         # the reservations of these last days are swept; an older one waits for its patient's next check
SWEEP_MAX = 50         # reservations read per shop and sweep, the newest first
SWEEP_WRITES = 25      # statuses written per shop and sweep; the next sweep writes the rest
MATCH_EVERY = 900      # 1.6.0: seconds between two passes that match medicines (app.json "schedule")
MATCH_BY = 40.0        # seconds one shop's pass works; the next goes on where it stopped
MATCH_READ = 15.0      # each read or write in it waits at most this
MATCH_PAGE = 2000      # records read at once
MATCH_WRITERS = 5
#        route                   (secret key, point)
ROUTES = {"/rxc/dispensary/fills-address": ("dispensary", "check"),   # 0.2.4's: and the prescriber's address
          "/rxc/dispensary/fills": ("dispensary", "check"),    # 0.1.6's: the date, the prescriber and the licence
          "/rxc/dispensary/fill": ("dispensary", "check"),     # 0.1.4's address: its subscription lists the date to fill
          "/rxc/dispensary": ("dispensary", "check"),          # 0.1.3's: a fill there would be refused whole (its list is empty)
          "/rxc/front": ("front", "check"),
          "/rxc/desk/order": ("desk_order", "doccheck"),
          "/rxc/desk/delivery": ("desk_delivery", "doccheck"),
          "/rxc/desk/invoice": ("desk_invoice", "doccheck")}
# the sale details each address's subscription lists to fill (a fill naming any other is refused whole by the till)
FILLS = {"/rxc/dispensary/fill": (rxrules.RX_DATE,),
         "/rxc/dispensary/fills": (rxrules.RX_DATE, rxrules.PRESCRIBER, rxrules.LICENCE),
         "/rxc/dispensary/fills-address": (rxrules.RX_DATE, rxrules.PRESCRIBER, rxrules.LICENCE, rxrules.ADDRESS)}
CHANGE_KEY = "foc-"    # 1.4.2: a changed order is asked about under its change's own key, which the till begins with this
PRESSES = {"/rxc/erasure/list": "list_due", "/rxc/erasure/erase": "erase"}     # route → secret key (desk_action/1)
CAPTURES = {"/rxc/dose": "dose",     # 0.2.5: route → secret key (capture/1, event scan)
            "/rxc/doses": "doses"}   # 1.3.0: capture/1, event customer_select (POS build 2.1.0.749 and later)
PRESS_BY = 7.0         # seconds a press works before it answers what it did (its button waits 10)
PRESS_READ = 5.0       # each read or delete in a press waits at most this
CANDIDATES_MAX = 500   # customers read per record type, oldest first, when listing who is due
BATCH = 50             # customers named in one filter (an address holds the filter)
DELETES = 6            # deletes in parallel
DESK_DOCTYPE = {"desk_order": "Sales Order", "desk_delivery": "Delivery Note", "desk_invoice": "Sales Invoice"}
# what every call at each point needs, for its test call (``Service.readable``): (the app's own record types, the retailer's)
RULES = (("Pharmacist", "Prescription", "Dispensing", "Patient"), ("Customer", "POS Profile", "Warehouse", "POS Invoice", "POS Opening Entry"))
DOSES, ERASURE = (("Pharmacist", "Prescription"), ()), (("Erasure", "Settings", "Patient", "Prescription", "Dispensing"), ("Customer",))
READS = {"dispensary": RULES, "front": RULES, **{k: (RULES[0], (*RULES[1], dt)) for k, dt in DESK_DOCTYPE.items()},
         "dose": DOSES, "doses": DOSES, "list_due": ERASURE, "erase": ERASURE}


class ShopUnreadable(Exception):
    def __init__(self, msg: str = "", code: int | None = None):
        super().__init__(msg)
        self.code = code            # the shop's HTTP status, when it answered one


class KeyRefused(ShopUnreadable):
    """The shop has handed over no key yet, or answered 401 or 403 to it: judged as the shop unreadable, but named apart:
    *Test connection* then says to press *Connect again*."""


class Taken(Exception):
    """Another till took the patient's next dispensing number first; or the connection closed on a reservation, so nobody knows
    whether it was saved. Either way the patient's dispensings are read again, and one this sale already has is kept."""


def _q(name: str) -> str:
    return urllib.parse.quote(name, safe="")


class ShopApi:
    """The reads and the one write the service makes, with the shop's own key. Swapped for a stand-in in the tests."""

    def _call(self, url: str, key: str, method: str, path: str, query: dict | None = None, body: dict | None = None,
              missing=False, timeout=READ_TIMEOUT):
        q = f"?{urllib.parse.urlencode(query)}" if query else ""
        data = json.dumps(body).encode() if body is not None else None
        try:        # on a connection this call already has open, when there is one (``caller``); a save is never sent twice
            code, raw = keepopen.send(url, method, path + q, {"Authorization": f"token {key}", "Accept": "application/json",
                                                              "Content-Type": "application/json"}, data, timeout, again=method != "POST")
            if 200 <= code < 300:
                return json.loads(raw or b"{}") or {}
        except keepopen.ERRORS as e:                                    # a timeout, TLS, a cut connection or answer
            if method == "POST" and isinstance(e, ConnectionError):     # closed on us: saved or not, reading again says
                raise Taken() from None
            raise ShopUnreadable(type(e).__name__) from None
        if missing and code == 404:
            return None
        if method == "POST" and code == 409:
            raise Taken()
        raise (KeyRefused if code in (401, 403) else ShopUnreadable)(f"the shop answered {code}", code)

    @staticmethod
    def _data(out, kind):
        data = out.get("data") if isinstance(out, dict) else None
        if not isinstance(data, kind):
            raise ShopUnreadable("the shop's answer is not records")
        return data

    def get_list(self, url, key, doctype, fields, filters=None, parent=None, order_by=None, limit=0, group_by=None,
                 timeout=READ_TIMEOUT) -> list:
        query = {"fields": json.dumps(fields), "limit_page_length": limit}
        if filters:
            query["filters"] = json.dumps(filters)
        if parent:
            query["parent"] = parent
        if order_by:
            query["order_by"] = order_by
        if group_by:
            query["group_by"] = group_by
        return self._data(self._call(url, key, "GET", "/api/resource/" + _q(doctype), query, timeout=timeout), list)

    def get_one(self, url, key, doctype, name):
        out = self._call(url, key, "GET", "/api/resource/" + _q(doctype) + "/" + _q(name), missing=True)
        return None if out is None else self._data(out, dict)

    def insert(self, url, key, doctype, doc: dict, timeout=READ_TIMEOUT) -> dict:
        return self._data(self._call(url, key, "POST", "/api/resource/" + _q(doctype), body=doc, timeout=timeout), dict)

    def update(self, url, key, doctype, name, values: dict, timeout=READ_TIMEOUT) -> dict:
        return self._data(self._call(url, key, "PUT", "/api/resource/" + _q(doctype) + "/" + _q(name), body=values,
                                     timeout=timeout), dict)

    def delete(self, url, key, doctype, name) -> None:
        """Delete one record; one already gone (404) is no error."""
        self._call(url, key, "DELETE", "/api/resource/" + _q(doctype) + "/" + _q(name), missing=True, timeout=PRESS_READ)


class Service:
    def __init__(self, conf: dict, store=None, api=None, clock=time.monotonic, now=time.time):
        self.prefix = (conf.get("RXC_PREFIX") or "PP RXC").strip()
        self.p = rxrules.field_prefix(self.prefix)
        self.app = oneshop.value(conf, oneshop.MANY)
        self.api, self.clock, self.now, self.lock = api or ShopApi(), clock, now, threading.Lock()
        self.kept, self.nobody = {}, {}
        if self.app:                                    # many shops: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one shop, from the settings
            optional = list(PRESSES.values()) + list(CAPTURES.values())     # left out, that route is refused
            one = oneshop.settings(conf, [f"IVN_SECRET_{k.upper()}" for k, _ in ROUTES.values()]
                                   + ["IVN_SHOP_URL", "IVN_SHOP_KEY"], [f"IVN_SECRET_{k.upper()}" for k in optional])
            self.secrets = {k: one[f"IVN_SECRET_{k.upper()}"] for k in [k for k, _ in ROUTES.values()] + optional}
            self.shop = {"url": one["IVN_SHOP_URL"].rstrip("/"), "key": one["IVN_SHOP_KEY"]}

    def dt(self, suffix: str) -> str:
        return f"{self.prefix} {suffix}"

    # ── who is calling ────────────────────────────────────────────────────────

    def caller(self, route_key: str, headers) -> tuple[str, list[str], dict | None]:
        """(the shop's name for the caches, the secrets this route's call may be signed with, the shop's address, which keeps its
        connections open while this call is answered, and key)."""
        if not self.app:
            return ("-", [self.secrets[route_key]] if self.secrets.get(route_key) else [],
                    {**self.shop, "url": keepopen.Site(self.shop["url"])})
        site = shops.site_of(headers.get(shops.SITE_HEADER))
        record = self.store.get(site) if site else None
        secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{route_key}")]
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        shop = {"url": keepopen.Site(record["url"]), "key": record["secrets"][users[0]]} if record and users else None
        return site or "", secrets, shop

    # ── reads ────────────────────────────────────────────────────────────────

    def _list(self, shop, doctype, fields, *a, **k):
        got = self.api.get_list(shop["url"], shop["key"], doctype, fields, *a, **k)
        if doctype in ("Item", "Item Group") and (gone := asked.left_out(got, fields)):     # listed for every app, right or no right
            raise KeyRefused(f"the shop shows no {gone[0]} of {doctype}: the app's role may not read it", 403)
        return got

    def readable(self, name: str, shop: dict | None, route_key: str):
        """Raises unless a call at this point could be answered now: each record type it needs (``READS``), asked for the one record
        that nobody has (a site answers 403 to an app that may not read the type, whatever the record). For a sale and a Desk
        document also the settings, the groups and the schedules, with nothing kept from the last minute, and any one item: without
        *Read* on Item a site still lists the items, but no stock unit of theirs."""
        if not shop:
            raise KeyRefused("the shop has not handed over its integration user's key")
        own, theirs = READS[route_key]
        with ThreadPoolExecutor(max_workers=6) as pool:
            reads = [pool.submit(self._list, shop, dt, ["name"], [["name", "=", "-"]], limit=1) for dt in (*map(self.dt, own), *theirs)]
            if own is RULES[0]:
                now = copy.copy(self)
                now.kept = {}
                reads += [pool.submit(now.basics, name, shop), pool.submit(self._list, shop, "Item", ["name", "stock_uom"], limit=1)]
            for read in reads:
                read.result()

    def basics(self, name: str, shop: dict) -> tuple[dict, dict, dict]:
        """(settings, item groups, schedules), kept KEPT_TTL seconds for this shop and this key."""
        now, key = self.clock(), shop["key"]
        with self.lock:
            hit = self.kept.get(name)
        if hit and hit[1] == key and now - hit[0] < KEPT_TTL:
            return hit[2]
        p = self.p
        with ThreadPoolExecutor(max_workers=3) as pool:
            s = pool.submit(self.api.get_one, shop["url"], key, self.dt("Settings"), "Default")
            g = pool.submit(self._list, shop, "Item Group", ["name", "lft", "rgt", f"{p}_schedule", f"{p}_needs_directions"])
            d = pool.submit(self._schedules, shop)
            out = (rxrules.settings_of(s.result()), rxrules.groups_of(g.result(), self.prefix),
                   rxrules.schedules_of(d.result()))
        with self.lock:
            self.kept[name] = (now, key, out)
        return out

    def _schedules(self, shop) -> list:
        """The drug schedules, every field of each: a site still on an earlier version has no field for a newer tick, and may
        refuse a list that names one. So this service can move before every site it answers has updated, in one read."""
        return self._list(shop, self.dt("Drug Schedule"), ["*"])

    def walk_ins(self, name: str, shop: dict, ahead: bool = False) -> tuple[set, bool]:
        """(the customers that stand for nobody, whether every store's was read). The till puts a sale nobody is named on
        on the *Cash Customer* of its store's Warehouse; a POS Profile's own default customer stands for nobody either.
        Both lists are read side by side and kept WALK_INS_TTL seconds for this shop and this key; the sweep reads them
        ``ahead`` of the sales. Stores that cannot be read are said, and never kept, the app's role without its right on Warehouse
        (403) among them: ``decide`` then judges what it can, and never takes a customer who may be a store's walk-in for a
        named one."""
        now, k = self.clock(), (name, shop["key"])
        with self.lock:
            hit = self.nobody.get(k)
        if hit and not ahead and now - hit[0] < WALK_INS_TTL:
            return hit[1], True
        with ThreadPoolExecutor(max_workers=2) as pool:
            profiles = pool.submit(self._list, shop, "POS Profile", ["name", "customer"])
            stores = pool.submit(self._list, shop, "Warehouse", ["custom_cash_customer"], [["custom_cash_customer", "is", "set"]])
            custs = {r.get("customer") for r in profiles.result() if r.get("customer")}
            try:
                custs |= {r["custom_cash_customer"] for r in stores.result() if r.get("custom_cash_customer")}
            except ShopUnreadable:
                return custs, False
        with self.lock:
            if len(self.nobody) > 5000:
                self.nobody.clear()
            self.nobody[k] = (now, custs)
        return custs, True

    def item_data(self, shop: dict, codes: list, with_units: bool, today) -> tuple[dict, dict, dict]:
        """(items, their schedule rows, their units): one step for the items, a second for the templates of variants."""
        p = self.p
        items, rows, units = {}, {}, {}
        want = sorted(set(codes))
        for _step in range(2):
            if not want:
                break
            with ThreadPoolExecutor(max_workers=3) as pool:
                i = pool.submit(self._list, shop, "Item", ["name", "variant_of", "stock_uom", f"{p}_directions"],
                                [["name", "in", want]])
                r = pool.submit(self._list, shop, self.dt("Item Schedule"), ["parent", "schedule", "effective_from"],
                                [["parent", "in", want]], parent="Item")
                u = pool.submit(self._list, shop, "UOM Conversion Detail", ["parent", "uom", "conversion_factor"],
                                [["parent", "in", want]], parent="Item") if with_units else None
                got = rxrules.items_of(i.result(), self.prefix)
                if set(want) - set(got):
                    raise ShopUnreadable("an item could not be read")
                items.update(got)
                for code, xs in rxrules.item_schedules_of(r.result(), today).items():
                    rows.setdefault(code, []).extend(xs)
                if u:
                    units.update(rxrules.conversions_of(u.result()))
            # 1.4.6: every variant's template, one with rows of its own too: they never hide its template's class
            want = sorted({v["template"] for v in items.values() if v["template"] and v["template"] not in items})
        return items, rows, units

    def patient(self, shop: dict, ctx: dict, refs: list, ids: list, today=None) -> dict:
        """The operator's Pharmacist record, WHETHER each identity field this sale needs is filled in on the patient's
        ``<prefix> Patient`` record (a filter on the shop's side: the value never leaves the shop), the named prescriptions
        and the patient's dispensings (newest first), in one parallel step. A customer with no patient record has none
        filled in. Each field of a record is asked both ways, set and not set: a shop that answers yes to both (a filter it
        dropped) or no to both is unreadable, never a field read as filled in. A dated field is also asked whether its
        day has come."""
        cust = ctx["customer"]
        on = (today or datetime.date.today()).isoformat()
        asks = {f: {"set": [[f, "is", "set"]], "unset": [[f, "is", "not set"]],
                    **({"due": [[f, "<=", on]]} if f in rxrules.DATED else {})} for f in ids}
        mine = [["customer", "=", cust]]
        with ThreadPoolExecutor(max_workers=5 + 3 * len(ids)) as pool:
            ph = pool.submit(self._pharmacist_rows, shop, ctx["operator"])
            known = pool.submit(self._list, shop, "Customer", ["name"], [["name", "=", cust]])
            record = pool.submit(self._list, shop, self.dt("Patient"), ["name", "customer"], mine) if ids else None
            has = {f: {k: pool.submit(self._list, shop, self.dt("Patient"), ["name", "customer"], mine + c)
                       for k, c in a.items()} for f, a in asks.items()}
            rx = pool.submit(self._rx_headers, shop, refs, cust,
                             rxrules.ADDRESS in (ctx.get("fill_names") or ())) if refs else None
            disp = pool.submit(self._dispensings, shop, [["customer", "=", cust]])
            sent = pool.submit(self.sent_sales, shop, ctx) if ctx["source"] == "till" and ctx["stage"] == "sale" else None
            if not known.result():
                raise ShopUnreadable("the customer could not be read")

            def mine_only(rows):     # an answer about another customer is a filter the shop dropped, never this patient's
                if any(r.get("customer") != cust for r in rows):
                    raise ShopUnreadable("the shop answered for another customer's patient record")
                return bool(rows)
            on_record = mine_only(record.result()) if record else False
            filled = {}
            for f, js in has.items():
                got = {k: mine_only(j.result()) for k, j in js.items()}
                if on_record and got["set"] == got["unset"]:
                    raise ShopUnreadable("the shop answered a patient field both ways")
                if not on_record and (got["set"] or got["unset"]):
                    raise ShopUnreadable("the shop answered for a patient record it does not list")
                filled[f] = got["set"] and got.get("due", True)
            return {"pharmacist": self._pharmacist(ph.result()), "customer_fields": filled,
                    "rx_headers": rx.result() if rx else [], "dispensings": disp.result(),
                    "sent": sent.result() if sent else []}

    def sent_sales(self, shop, ctx) -> list:
        """0.1.5: the sales a pharmacist sent to a till for this customer that THIS cashier has rung up (newest first):
        a sent sale is a park (a draft POS Invoice naming the till it is paid at); ringing it up disables it and names
        the draft rung up in its place, which is the cashier's own. Each ``{"name", "sale_ref", "pharmacist", "items"}``:
        the pharmacist who sent it (the park's owner) and the stock quantity of each item it holds. A park another sale
        already took (a dispensing names it, reserved or dispensed) is left out: one sent sale is paid once, even when the
        cashier cleared the basket it was rung up into and rings the lines again. A shop still on 0.1.4 cannot say which
        park a dispensing took, so it gets none until it updates."""
        parks = self._list(shop, "POS Invoice", ["name", "owner", "custom_mpos_sale_ref", "custom_pos_recall_reference"],
                           [["docstatus", "=", 0], ["customer", "=", ctx["customer"] or "-"],
                            ["custom_settle_at_register", "is", "set"], ["custom_disabled", "=", 1],
                            ["custom_pos_recall_reference", "is", "set"]], order_by="modified desc", limit=ROWS_MAX)
        if not parks or not ctx["operator"]:
            return []
        with ThreadPoolExecutor(max_workers=4) as pool:
            took = pool.submit(self._list, shop, self.dt("Dispensing"), ["park", "sale_ref", "status"],
                               [["park", "in", [p["name"] for p in parks]]])
            mine = pool.submit(self._list, shop, "POS Invoice", ["name"], [
                ["name", "in", [p["custom_pos_recall_reference"] for p in parks]], ["owner", "=", ctx["operator"]],
                ["docstatus", "=", 0]])
            items = pool.submit(self._list, shop, "POS Invoice Item", ["parent", "item_code", "stock_qty"],
                                [["parent", "in", [p["name"] for p in parks]]], parent="POS Invoice")
            phs = pool.submit(self._list, shop, self.dt("Pharmacist"), ["name", "user", "full_name", "active",
                                                                        "valid_until", "delegate"],
                              [["user", "in", sorted({p.get("owner") or "-" for p in parks})]])
            rung = {r["name"] for r in mine.result()}
            held: dict = {}
            for r in items.result():
                if rxrules._number(r.get("stock_qty")):
                    one = held.setdefault(r.get("parent"), {})
                    one[r.get("item_code")] = one.get(r.get("item_code"), 0.0) + r["stock_qty"]
            by_user: dict = {}
            for r in phs.result():
                by_user.setdefault(r.get("user"), []).append(r)
            try:
                spent = {r.get("park") for r in took.result() if r.get("sale_ref") != ctx["sale_ref"]
                         and r.get("status") in (rxrules.RESERVED, rxrules.DISPENSED)}
            except ShopUnreadable as e:
                if not str(e).startswith("the shop answered") or "401" in str(e) or "403" in str(e):
                    raise
                return []                                 # a 0.1.4 shop: no park field to say which was taken
        return [{"name": p["name"], "sale_ref": rxrules._text(p.get("custom_mpos_sale_ref")),
                 "pharmacist": self._pharmacist(by_user.get(p.get("owner"), [])), "items": held.get(p["name"], {})}
                for p in parks if p.get("custom_pos_recall_reference") in rung and p["name"] not in spent]

    def _pharmacist_rows(self, shop, operator):
        return self._list(shop, self.dt("Pharmacist"), ["name", "user", "full_name", "active", "valid_until", "delegate"],
                          [["user", "=", operator or "-"]])

    @staticmethod
    def _pharmacist(rows):
        row = next((r for r in rows if rxrules._flag(r.get("active"))), rows[0] if rows else None)
        return {"active": rxrules._flag(row.get("active")), "valid_until": rxrules._date(row.get("valid_until")),
                "delegate": rxrules._flag(row.get("delegate")), "full_name": rxrules._text(row.get("full_name"))} if row else None

    def _rx_headers(self, shop, refs, customer, address=False):
        # the prescriber's address only at 0.2.4's filling address: a shop still on an earlier version has no such field
        # and would refuse a list naming it
        fields = ["name", "reference", "customer", "date_written", "fills_authorised", "retained", "status", "prescriber",
                  "prescriber_licence"] + (["prescriber_address"] if address else [])
        by_name = self._list(shop, self.dt("Prescription"), fields, [["name", "in", refs]])
        by_ref = self._list(shop, self.dt("Prescription"), fields, [["reference", "in", refs], ["customer", "=", customer]])
        seen = {r["name"] for r in by_name}
        return by_name + [r for r in by_ref if r["name"] not in seen]

    DISPENSING_FIELDS = ["name", "seq", "status", "source", "sale_ref", "document_type", "document", "pos_opening",
                         "pos_invoice", "day", "lines_json", "customer", "creation", "summary"]

    def _dispensings(self, shop, filters, limit=ROWS_MAX) -> list:
        """The dispensings, with 0.1.5's park; a shop still on 0.1.4 refuses a list naming it, and is asked without it."""
        try:
            return self._list(shop, self.dt("Dispensing"), self.DISPENSING_FIELDS + ["park"], filters, order_by="seq desc",
                              limit=limit)
        except ShopUnreadable as e:
            if not str(e).startswith("the shop answered") or "401" in str(e) or "403" in str(e):
                raise
            return self._list(shop, self.dt("Dispensing"), self.DISPENSING_FIELDS, filters, order_by="seq desc",
                              limit=limit)

    def _dispensed(self, shop, field, names, more=()) -> list:
        """The dispensings whose ``field`` is one of ``names``, a few names at a time (``_many``)."""
        return [r for some in self._some(names) for r in self._dispensings(shop, [[field, "in", some], *more])]

    def shop_states(self, shop: dict, dispensings: list, return_of: str, today, nobody=()) -> dict:
        """What the shop says about the patient's open dispensings (``rxrules.resolve``'s ``shop``), and of the document a till
        return takes back. ``nobody``: the walk-in customers, who have no order at the till."""
        # every reservation, and every dispensing of the last RECHECK_DAYS days whatever its status (a sale cancelled
        # since, a status set by hand): an older one is not looked for, so it stays as it was
        since = today - datetime.timedelta(days=RECHECK_DAYS)
        open_ = [d for d in dispensings if d["status"] == rxrules.RESERVED or d["day"] >= since]
        till = [d for d in open_ if d["source"] != "desk"]
        sale_refs = sorted({d["sale_ref"].strip().lower() for d in till if not any(x["qty"] < 0 for x in d["lines"])})
        return_keys = sorted({d["sale_ref"] for d in till if any(x["qty"] < 0 for x in d["lines"])})
        days = sorted({d["pos_opening"] for d in till if d["pos_opening"]})
        desk: dict = {}
        for d in open_:
            if d["source"] == "desk":
                desk.setdefault(d["document_type"], set()).add(d["document"])
        newest: dict = {}
        for d in dispensings:            # the newest dispensing of each sale or document is the one its booking matches
            if d["sale_ref"] and d["seq"] >= newest.get(d["sale_ref"], (0, ""))[0]:
                newest[d["sale_ref"]] = (d["seq"], d["name"])
        out = {"sales": {}, "returns": {}, "closed_days": set(), "documents": {},
               "newest": {k: v[1] for k, v in newest.items()}, "parks_gone": set()}
        # 0.1.5: a sent sale's park, read BEFORE its sale: paying it deletes the park and books the sale in one step, so
        # a park read gone and its sale then read unbooked was voided
        parks = sorted({d["park"] for d in till if d.get("park") and d["status"] == rxrules.RESERVED})
        if parks:
            here = {r["name"] for r in self._list(shop, "POS Invoice", ["name"], [["name", "in", parks]])}
            for n in parks:
                if n not in here:
                    try:
                        if self.api.get_one(shop["url"], shop["key"], "POS Invoice", n) is None:
                            out["parks_gone"].add(n)
                    except ShopUnreadable:
                        pass                                  # not shown to the app: never read as gone
        jobs = []
        # 1.4.2: the patients' orders at the till, whatever became of them: one that nobody changed is found by its POS day
        # and quantities, a changed one by its change's own key (``rxrules.settle``)
        buyers = [d for d in till if d["customer"] and d["customer"] not in nobody and not any(x["qty"] < 0 for x in d["lines"])]
        with ThreadPoolExecutor(max_workers=8) as pool:
            orders = pool.submit(self.orders, shop, sorted({d["customer"] for d in buyers}),
                                 max(min(d["day"] for d in buyers), datetime.date(2000, 1, 1))) if buyers else None
            if sale_refs:
                jobs.append(("sales", pool.submit(self._many, shop, "POS Invoice", ["name", "docstatus", "custom_mpos_sale_ref"],
                                                  "custom_mpos_sale_ref", sale_refs, [["is_return", "=", 0]])))
            if return_keys:
                jobs.append(("returns", pool.submit(self._many, shop, "POS Invoice", ["name", "docstatus", "custom_mpos_idempotency_key"],
                                                    "custom_mpos_idempotency_key", return_keys, [["is_return", "=", 1]])))
            if days:
                jobs.append(("days", pool.submit(self._many, shop, "POS Opening Entry", ["name", "status"], "name", days)))
            for doctype, names in desk.items():
                if doctype in rxrules.DESK_TYPES:
                    jobs.append((f"doc:{doctype}", pool.submit(self._documents, shop, doctype, sorted(names))))
            orig = pool.submit(self._list, shop, "POS Invoice", ["name", "custom_mpos_sale_ref", "custom_deliver_against",
                                                                 "transaction_mode"],
                               [["name", "=", return_of]]) if return_of else None
            for kind, job in jobs:
                rows = job.result()
                if kind == "sales":
                    for r in rows:                                    # a booked sale wins over a cancelled one
                        k = (r.get("custom_mpos_sale_ref") or "").strip().lower()
                        if k not in out["sales"] or r.get("docstatus") == 1:
                            out["sales"][k] = (r["name"], r.get("docstatus"))
                elif kind == "returns":
                    for r in rows:
                        k = r.get("custom_mpos_idempotency_key") or ""
                        if k not in out["returns"] or r.get("docstatus") == 1:
                            out["returns"][k] = (r["name"], r.get("docstatus"))
                elif kind == "days":
                    out["closed_days"] = {r["name"] for r in rows if r.get("status") == "Closed"}
                else:
                    doctype = kind[4:]
                    out["documents"].update({f"{doctype}:{k}": v for k, v in rows.items()})
            orig_rows = orig.result() if orig else []
            out["orders"] = orders.result() if orders else {}
        out["return_of_ref"] = (orig_rows[0].get("custom_mpos_sale_ref") or "").strip().lower() if orig_rows else ""
        out["return_of_order"] = rxrules._text(orig_rows[0].get("custom_deliver_against")) if orig_rows else ""
        # 1.4.2: goods "coming back" from an order itself are an order canceled: nothing of them had left the store
        out["cancels"] = bool(orig_rows) and orig_rows[0].get("transaction_mode") == "Order"
        rxrules.settle(open_, out)
        return out

    def _many(self, shop, doctype, fields, field, names, more=(), parent=None) -> list:
        """The records whose ``field`` is one of ``names``, asked a few names at a time, side by side."""
        with ThreadPoolExecutor(max_workers=4) as pool:
            return [r for rows in list(pool.map(lambda some: self._list(shop, doctype, fields, [[field, "in", some], *more],
                                                                        parent=parent), self._some(names))) for r in rows]

    @staticmethod
    def _some(names: list) -> list:
        """``names`` in lists that fit an address: a shop refuses one over 4,094 bytes."""
        out: list = []
        for n in names:
            if out and len(urllib.parse.quote(json.dumps([*out[-1], n]))) <= 1800:
                out[-1].append(n)
            else:
                out.append([n])
        return out

    def orders(self, shop: dict, customers: list, since) -> dict:
        """1.4.2: these customers' orders at the till (placed for delivery or pickup, or a layaway) from the day before
        ``since``, with their goods and what their Sales Orders still hold and handed over (``rxrules.settle``): one read
        for a patient with none, and three more at once for one with some."""
        text, docs = rxrules._text, {}
        for r in self._many(shop, "POS Invoice", [
                "name", "docstatus", "customer", "custom_mpos_idempotency_key", "custom_mpos_sale_ref", "custom_pos_opening_entry",
                "custom_pos_recall_reference", "custom_sale_order_reference_number", "creation"], "customer", customers,
                [["transaction_mode", "=", "Order"], ["docstatus", "in", [1, 2]], ["is_return", "=", 0],
                 ["posting_date", ">=", (since - datetime.timedelta(days=1)).isoformat()]]):
            docs[r["name"]] = {"docstatus": r.get("docstatus"), "customer": text(r.get("customer")),
                               "key": rxrules.sale_key(r.get("custom_mpos_idempotency_key")), "ref": text(r.get("custom_mpos_sale_ref")),
                               "opening": text(r.get("custom_pos_opening_entry")), "was": text(r.get("custom_pos_recall_reference")),
                               "sales_order": text(r.get("custom_sale_order_reference_number")), "made": text(r.get("creation")),
                               "items": {}, "stands": None, "given": {}}
        if not docs:
            return docs
        made = sorted({o["sales_order"] for o in docs.values() if o["sales_order"]})

        def add(to, item, qty):
            if rxrules._number(qty):
                to[item] = to.get(item, 0.0) + qty
        with ThreadPoolExecutor(max_workers=3) as pool:
            goods = pool.submit(self._many, shop, "POS Invoice Item", ["parent", "item_code", "stock_qty"], "parent", sorted(docs),
                                parent="POS Invoice")
            heads = pool.submit(self._many, shop, "Sales Order", ["name", "docstatus", "status"], "name", made)
            rows = pool.submit(self._many, shop, "Sales Order Item", ["parent", "item_code", "stock_qty", "delivered_qty",
                                                                      "conversion_factor"], "parent", made, parent="Sales Order")
            for x in goods.result():
                add(docs[x["parent"]]["items"], x.get("item_code"), x.get("stock_qty"))
            try:
                left, shown = {h["name"]: ({}, {}, h) for h in heads.result()}, {x.get("parent") for x in rows.result()}
                for x in rows.result():
                    if x.get("parent") in left:
                        stands, given, head = left[x["parent"]]
                        out = (x.get("delivered_qty") or 0) * (x.get("conversion_factor") or 1)
                        add(given, x.get("item_code"), out)
                        if head.get("docstatus") == 1:        # closed: only what was handed over by then
                            add(stands, x.get("item_code"), out if head.get("status") == "Closed" else x.get("stock_qty"))
            except ShopUnreadable as e:
                if e.code != 403:
                    raise
                left, shown = {}, set()                       # not shown to the app: never read as canceled
        for o in docs.values():
            if o["sales_order"] in left and o["sales_order"] in shown:
                o["stands"], o["given"], _ = left[o["sales_order"]]
        return docs

    def taken_in(self, shop: dict, invoice: str, dispensings: list, states: dict) -> list:
        """1.4.1: the dispensings that stand for this till document: a sale's, an order's (its earlier copies' too), or a
        hand-over's, by the order or sale whose goods it hands over. None when it is not this patient's, or no longer
        counts: nothing is then taken off."""
        ends = states["ends"]
        sold = [d for d in dispensings if d["booked_as"] and rxrules.counts(d)]
        for step in range(2):
            found = [d for d in sold if d["booked_as"] == invoice or (
                invoice in ends and d["booked_as"] in ends and ends[d["booked_as"]][0] == ends[invoice][0])]
            if found or step:
                return found
            rows = self._list(shop, "POS Invoice", ["name", "custom_deliver_against"], [["name", "=", invoice]])
            invoice = rxrules._text(rows[0].get("custom_deliver_against")) if rows else ""
            if not invoice:
                return []

    def _documents(self, shop, doctype, names) -> dict:
        """``{name: (docstatus, customer)}`` for the Desk documents a patient's dispensings name. One the list does not
        return is asked for by name: a 404 is gone (``None``); any other refusal means the shop will not show it to the
        app's user (a User Permission), which is never read as gone (``"hidden"``)."""
        rows = {r["name"]: (r.get("docstatus"), r.get("customer"))
                for r in self._many(shop, doctype, ["name", "docstatus", "customer"], "name", names)}
        for n in names:
            if n not in rows:
                try:
                    one = self.api.get_one(shop["url"], shop["key"], doctype, n)
                    rows[n] = None if one is None else (one.get("docstatus"), one.get("customer"))
                except ShopUnreadable:
                    rows[n] = ("hidden", None)
        return {k: v for k, v in rows.items() if v is not None}

    # ── the decision ─────────────────────────────────────────────────────────

    # ── 0.1.6: the sweep, on its own schedule, never inside a till's check ──────────────────────────────────────

    def sweep_all(self, seconds: float = SWEEP_EVERY) -> dict:
        """Every shop's open reservations of the last SWEEP_DAYS days, read and resolved as a patient's own are at each
        check, so a sale booked since reads Dispensed on the prescriptions register (and one abandoned, its day closed,
        Released) without waiting for its patient's next visit. Run each minute by the schedule (app.json), or by the
        one-shop server's own loop; never by a till's check, whose 5 s are the decision's alone. Many shops: each shop
        claimed (``function.Claimed``), so two copies never sweep one shop at once. {shop: statuses written}."""
        return self.each_shop("sweep", seconds, self.sweep)

    def match_all(self, seconds: float = MATCH_EVERY) -> dict:
        """1.6.0: every shop's medicines matched (``match``), while this call has the time. {shop: records written}."""
        until = self.clock() + seconds - MATCH_BY - 5
        return self.each_shop("match", seconds, lambda _name, shop: self.match(shop) if self.clock() < until else 0)

    def each_shop(self, kind: str, seconds: float, work) -> dict:
        out = {}
        if not self.app:
            out["-"] = work("-", self.shop)
            return out
        store = function.Claimed(self.store, seconds, kind=kind)

        def one(site):
            try:
                record = store.get(site)
                users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
                if record and users:
                    out[site] = work(site, {"url": record["url"], "key": record["secrets"][users[0]]})
            finally:
                store.release(site)            # a slow shop never holds the others
        with ThreadPoolExecutor(max_workers=6) as pool:
            sites = store.sites()
            random.shuffle(sites)              # where the time runs out, it is not always the same shops that wait
            list(pool.map(one, sites))
        return out

    # ── 1.6.0: the medicines that stand in for one another ────────────────────

    def _pages(self, shop, doctype, fields, filters) -> list:
        """Every record, a page at a time in the order of their names."""
        out, last = [], None
        while last is None or len(last) == MATCH_PAGE:
            after = [["name", ">", last[-1]["name"]]] if last else []
            last = self._list(shop, doctype, fields, [*filters, *after], order_by="name asc", limit=MATCH_PAGE, timeout=MATCH_READ)
            out += last
        return out

    def match(self, shop: dict) -> int:
        """The shop's *Item Alternative* rows, brought in step with its medicines' facts (``substitutes.plan``): the app's own
        rows alone are made and deleted. *Allow Alternative Item* is ticked on an item before its first row: the record asks
        for it. Nothing is kept between two passes, so what one did not finish, or a shop refused, the next tries again."""
        p, started, done = self.p, self.clock(), 0
        shop = {**shop, "url": keepopen.Site(str(shop["url"]))}
        try:
            fields = [*substitutes.fields(p), "is_stock_item", "is_sales_item", "disabled", "has_variants", "allow_alternative_item"]
            items = self._pages(shop, "Item", fields, [[f"{p}_{substitutes.FACTS[0]}", "is", "set"]])
            here = {r["name"] for r in items}
            items += [r for r in self._many(shop, "Item", fields, "variant_of", sorted(r["name"] for r in items if r.get("has_variants")))
                      if r["name"] not in here]
            # a template can hold a fact its variant's own row leaves out
            here = {r["name"] for r in items}
            items += self._many(shop, "Item", fields, "name", sorted({r["variant_of"] for r in items if r.get("variant_of")} - here))
            mark = f"{p}_{substitutes.MATCHED}"
            rows = self._pages(shop, "Item Alternative", ["name", "item_code", "alternative_item_code", mark], [] if items else [[mark, "=", 1]])
            tick, make, drop = substitutes.plan(items, rows, p)
            refused: set = set()

            def do(job):
                kind, what = job
                if self.clock() - started > MATCH_BY or (kind == "make" and refused & set(what)):
                    return 0
                try:
                    if kind == "drop":
                        self.api.delete(shop["url"], shop["key"], "Item Alternative", what)
                    elif kind == "tick":
                        self.api.update(shop["url"], shop["key"], "Item", what, {"allow_alternative_item": 1}, timeout=MATCH_READ)
                    else:
                        self.api.insert(shop["url"], shop["key"], "Item Alternative", {
                            "item_code": what[0], "alternative_item_code": what[1], "two_way": 1,
                            "custom_match_factor": substitutes.CLOSEST, mark: 1}, timeout=MATCH_READ)
                    return 1
                except (ShopUnreadable, Taken):          # one item's own fault holds up no other
                    if kind == "tick":
                        refused.add(what)
                    return 0
            with ThreadPoolExecutor(max_workers=MATCH_WRITERS) as pool:
                for kind, some in (("drop", drop), ("tick", tick), ("make", make)):
                    done += sum(pool.map(do, [(kind, x) for x in some]))
            return done
        except Exception as e:          # noqa: BLE001 — the next pass tries again
            if getattr(e, "code", None) != 417:      # a site that has not updated the app has no such fields yet
                print(json.dumps({"match": type(e).__name__}), file=sys.stderr, flush=True)
            return done

    def same(self, name: str, shop: dict, codes, today) -> tuple[dict, set, dict]:
        """(``{item: what it must share with another to stand in for it}`` (``substitutes.keys``), each with its template's facts;
        the items that a schedule of theirs keeps to the medicine prescribed; their names)."""
        fields, rows = substitutes.fields(self.p), []
        _settings, groups, schedules = self.basics(name, shop)
        want = sorted(set(codes))
        with ThreadPoolExecutor(max_workers=1) as pool:                 # beside the facts: a till is waiting
            ruled = pool.submit(self.item_data, shop, want, False, today)
            for _step in range(2):
                rows += self._many(shop, "Item", fields, "name", want) if want else []
                want = sorted({r["variant_of"] for r in rows if r.get("variant_of")} - {r["name"] for r in rows})
            items, item_rows, _units = ruled.result()
        rules = {r["name"]: rxrules.strictest(rxrules.schedules_for(r["name"], r.get("item_group") or "", items, item_rows, groups, schedules)) for r in rows}
        return substitutes.keys(rows, self.p), {n for n, r in rules.items() if r and r["bars"]}, {r["name"]: rxrules._text(r.get("item_name")) or r["name"] for r in rows}

    def sweep(self, name: str, shop: dict) -> int:
        try:
            self.walk_ins(name, shop, ahead=True)
        except ShopUnreadable:
            pass                        # the next sale reads them itself
        try:
            settings, _, _ = self.basics(name, shop)
            today = rxrules.today_at(settings["hours"], self.now())
            since = (today - datetime.timedelta(days=SWEEP_DAYS)).isoformat()
            with ThreadPoolExecutor(max_workers=4) as pool:
                jobs = [pool.submit(self._list, shop, self.dt("Dispensing"), ["sale_ref", "customer"],
                                    [["status", "=", rxrules.RESERVED], ["day", ">=", since]], order_by="creation desc",
                                    limit=SWEEP_MAX)]
                # 1.4.2: the orders canceled or changed at a till, or closed on the Desk, since yesterday, however old: the
                # register shows what still stands
                eve = (today - datetime.timedelta(days=1)).isoformat()
                jobs += [pool.submit(self._list, shop, "POS Invoice", ["customer"], [
                    ["transaction_mode", "=", "Order"], ["docstatus", "=", 1], ["posting_date", ">=", eve], one])
                    for one in (["is_return", "=", 1], ["custom_pos_recall_reference", "is", "set"])]
                jobs.append(pool.submit(self._list, shop, "Sales Order", ["customer"], [["status", "=", "Closed"], ["modified", ">=", eve]]))
                reserved, *moved = [j.result() for j in jobs]
            refs = sorted({r["sale_ref"] for r in reserved if r.get("sale_ref")})
            nobody = settings["walk_ins"] | (self.nobody.get((name, shop["key"])) or (0, set()))[1]
            buyers = sorted({r["customer"] for r in reserved if r.get("customer")} - nobody)
            moved = sorted({r["customer"] for rows in moved for r in rows if r.get("customer")} - nobody)
            written = 0
            # every dispensing of those sales (the newest of each is the one its booking matches, an older one is released) and
            # of those patients' last days (two of one day are told apart only side by side)
            for asks in ([("sale_ref", refs, []), ("customer", buyers, [["day", ">=", since]])], [("customer", moved, [])]):
                rows = {r["name"]: r for field, names, more in asks for r in self._dispensed(shop, field, names, more)}
                every = rxrules.dispensings_of(list(rows.values()))
                if every:
                    changed = self.news(every, self.shop_states(shop, every, "", today, nobody))
                    some = dict(list(changed.items())[:SWEEP_WRITES - written])    # a sweep's cap: the next writes the rest
                    self.write_back(shop, some)
                    written += len(some)
            return written
        except Exception as e:          # noqa: BLE001 — best effort: the patient's next check resolves it anyway
            print(json.dumps({"sweep": type(e).__name__}), file=sys.stderr, flush=True)
            return 0

    @staticmethod
    def news(dispensings: list, states: dict) -> dict:
        """What the shop's own records change on each dispensing: its status, and what it reads as when a part of its order
        was canceled (the register prints it). ``{name: values}``; the statuses are set here too."""
        out = {}
        for d in dispensings:
            new, now = rxrules.resolve(d, states), {}
            if new != d["status"]:
                now["status"] = d["status"] = new
            if d["less"] and d["lines"] and new == rxrules.DISPENSED and rxrules.summary(d["lines"]) != d["summary"]:
                now["summary"] = rxrules.summary(d["lines"])
            if now:
                out[d["name"]] = now
        return out

    def decide(self, name: str, shop: dict | None, ctx: dict, route: str) -> dict:
        if not shop:
            raise ShopUnreadable("the shop has not handed over its integration user's key")
        if not ctx["lines"]:
            return {"verdict": "allow"}
        started = self.clock()
        settings, groups, schedules = self.basics(name, shop)
        today = rxrules.today_at(settings["hours"], self.now())
        codes = [x["item"] for x in ctx["lines"]]
        back, changes = ctx.get("back") or [], ctx.get("changes") or ""     # 1.4.1: only a till of release 27.1.0 sends them
        items, item_rows, units = self.item_data(shop, codes + [x["item"] for x in back],
                                                 any(x["uom"] for x in ctx["lines"] + back), today)

        def rule_of(x):
            return rxrules.strictest(rxrules.schedules_for(x["item"], x["group"], items, item_rows, groups, schedules))
        rules = [rule_of(x) for x in ctx["lines"]]
        directions = [bool(rxrules.nearest_group(x["group"], groups, lambda row: row[3])) for x in ctx["lines"]]
        if not any(rules) and not any(directions) and not changes:
            self.release_earlier(shop, ctx, keep=None, allowed=True)
            return {"verdict": "allow"}
        walk, sure = not ctx["customer"] or ctx["customer"] in settings["walk_ins"], True
        if not walk:
            nobody, sure = self.walk_ins(name, shop)
            walk = ctx["customer"] in nobody
        ids = sorted({f for r, x in zip(rules, ctx["lines"]) if r and x["qty"] > 0 for f in r["ids"]})
        refs = rxrules.refs_of(ctx["details"].get(f"{self.prefix} {rxrules.RX}", ""))
        qty = [rxrules.to_stock(x, items, units) for x in ctx["lines"]]
        for attempt in range(TRIES):
            if walk:
                pat = {"pharmacist": None, "customer_fields": {}, "rx_headers": [], "dispensings": [], "sent": []}
                with ThreadPoolExecutor(max_workers=2) as pool:
                    ph = pool.submit(self.patient_pharmacist, shop, ctx["operator"])
                    sent = pool.submit(self.sent_sales, shop, ctx) \
                        if ctx["source"] == "till" and ctx["stage"] == "sale" else None
                    pat["pharmacist"] = ph.result()
                    pat["sent"] = sent.result() if sent else []
                if pat["sent"]:      # a sent sale records a dispensing: only the newest, for the next number (a walk-in
                    # has no fill to count, and whether its park was taken is read by park)
                    pat["dispensings"] = self._dispensings(shop, [["customer", "=", ctx["customer"]]], limit=1)
            else:
                pat = self.patient(shop, ctx, refs, ids, today)
            dispensings = rxrules.dispensings_of(pat["dispensings"])
            till_return = ctx["return_of"] if ctx["source"] == "till" else ""
            states = self.shop_states(shop, dispensings, till_return, today, {ctx["customer"]} if walk else ())
            changed = self.news(dispensings, states)
            # the dispensings a return takes back: its original sale's (till) or its chain's (Desk), as resolved now
            positive = [d for d in dispensings if d["status"] in (rxrules.RESERVED, rxrules.DISPENSED)
                        and any(x["qty"] > 0 for x in d["lines"])]
            if ctx["source"] == "desk":
                parents = {ctx["return_of"]} | {x.get("parent", "") for x in ctx["lines"]}
                returned_from = [d for d in positive if d["source"] == "desk" and d["document"] in parents]
            else:
                ref = states.get("return_of_ref") or ""
                # 1.4.1: or an order's, by its hand-over, or the ones this return's own exchange took off
                order, swapped = states["ends"].get(states["return_of_order"]), {n for d in positive if ctx["return_of"] and
                                                                                 d["swap_of"] == ctx["return_of"] for n in d["swap_from"]}
                returned_from = [d for d in positive if d["source"] != "desk" and (
                    (ref and d["sale_ref"].strip().lower() == ref) or d["name"] in swapped or (
                        order and states["ends"].get(d["booked_as"], ("",))[0] == order[0]))]
            rx_items = self._list(shop, self.dt("Prescription Item"), ["parent", "item_code", "qty", "directions"],
                                  [["parent", "in", [r["name"] for r in pat["rx_headers"]]]],
                                  parent=self.dt("Prescription")) if pat["rx_headers"] else []
            # 1.6.0: only a site that has the tick has the facts, and only a medicine that is on none of them needs them
            on_rx = {r["item_code"] for r in rx_items if r.get("item_code")}
            other = {x["item"] for r, x in zip(rules, ctx["lines"]) if r and r["rx"] and x["qty"] > 0} - on_rx
            knows = other and on_rx and any(s["knows"] for s in schedules.values())
            same, barred, _names = self.same(name, shop, other | on_rx, today) if knows else ({}, set(), {})
            data = {"same": same, "barred": barred, "rules": rules, "qty": qty, "items": items, "group_directions": directions, "walk_in": walk,
                    "pharmacist": pat["pharmacist"], "customer_fields": pat["customer_fields"],
                    "rxs": rxrules.prescriptions_of(pat["rx_headers"], rx_items), "dispensings": dispensings,
                    "returned_from": returned_from, "sent": pat.get("sent") or [], "cancels": states["cancels"]}
            if ctx["sale_ref"].startswith(CHANGE_KEY) and ctx["source"] == "till" and not changes:
                # 1.4.2: a till before release 27.1.0 asks about a changed order and does not say so, nor which
                want: dict = {}
                for x, q in zip(ctx["lines"], qty):
                    want[x["item"]] = want.get(x["item"], 0.0) + (q or 0.0)
                changes = ctx["changes"] = rxrules.changed_order(want, states["orders"])
            if back and dispensings:
                data["back"] = [(x["item"], -q if (q := rxrules.to_stock(x, items, units)) is not None else None, rule_of(x))
                                for x in back]
                data["swap_from"] = self.taken_in(shop, ctx["swap_of"], dispensings, states)
            if changes and dispensings:       # the order's own dispensing, and a change of it that nobody saved
                was = self.taken_in(shop, changes, dispensings, states)
                data["instead_of"] = was + [d for d in dispensings if d["order"] == changes and d not in was
                                            and d["status"] == rxrules.RESERVED and d["sale_ref"] != ctx["sale_ref"]]
            answer = rxrules.decide(ctx, route, data, today, self.prefix)
            if not walk and not sure and answer["verdict"] != "refuse" and any(
                    rxrules.needs_name(r) and x["qty"] > 0 and not x["linked"] for r, x in zip(rules, ctx["lines"])):
                raise ShopUnreadable("whether the customer is a store's walk-in")    # nothing is reserved
            ph = pat["pharmacist"] or {}
            if answer.get("record"):     # the register's pharmacist (0.1.3): a licensed pharmacist's own name, else none;
                rec = answer["record"]   # 0.1.5: on a sent sale a cashier pays, the pharmacist who sent it
                if rec.get("by_sender"):
                    ph = rec["sent"]["pharmacist"] or {}
                rec["pharmacist_name"] = rxrules.plain(ph.get("full_name") or "") if rxrules.licensed(ph or None, today) \
                    else ""
            keep = None
            if answer["verdict"] in ("allow", "fill") and answer.get("record"):
                mine = [d for d in dispensings if d["sale_ref"] == ctx["sale_ref"] and d["status"] == rxrules.RESERVED]
                keep = next((d["name"] for d in mine if rxrules.same_record(d, answer["record"])), None)
                if not keep:
                    if self.clock() - started > RESERVE_BY:
                        raise ShopUnreadable("too late to reserve")
                    try:
                        keep = self.reserve(shop, ctx, dispensings, answer["record"], today)
                    except Taken:
                        continue                         # another till took the number: read again, decide again
            self.release_earlier(shop, ctx, keep=keep, allowed=answer["verdict"] != "refuse")
            sent = (answer.get("record") or {}).get("sent")
            if keep and sent:            # 0.1.5: the sent sale's reservation, taken over by this one
                for d in dispensings:
                    if d["status"] == rxrules.RESERVED and d["name"] != keep and d["source"] != "desk" \
                            and rxrules.sale_key(d["sale_ref"]) == rxrules.sale_key(sent["sale_ref"]):
                        changed.pop(d["name"], None)
                        self.write_back(shop, {d["name"]: {"status": rxrules.RELEASED}})     # first, never behind the cap
            self.write_back(shop, dict(list(changed.items())[:WRITE_BACK_MAX]))
            answer.pop("record", None)
            return answer
        raise ShopUnreadable("the patient's next dispensing number stayed taken")

    def patient_pharmacist(self, shop, operator):
        return self._pharmacist(self._pharmacist_rows(shop, operator))

    def reserve(self, shop: dict, ctx: dict, dispensings: list, record: dict, today) -> str:
        """Insert the patient's next dispensing (``Taken`` when another till took the number)."""
        name, seq = rxrules.next_name(ctx["customer"], dispensings)
        give_back = any(x["qty"] < 0 for x in record["lines"])
        doc = {"key": name, "seq": seq, "customer": ctx["customer"], "status": rxrules.RESERVED,
               "source": ctx["source"], "sale_ref": ctx["sale_ref"], "pos_opening": ctx["pos_opening"],
               "document_type": ctx["doctype"], "document": ctx["name"], "day": today.isoformat(),
               "operator": ctx["operator"], "give_back": 1 if give_back else 0,
               "prescription": next((x["rx"] for x in record["lines"] if x.get("rx")), ""),
               "lines_json": json.dumps({k: record[k] for k in ("lines", "fingerprints", "order", "instead_of", "swap_of",
                                                                "swap_from") if k in record}),
               "summary": rxrules.summary(record["lines"]), "prescriber": record.get("prescriber") or "",
               "directions": record.get("directions") or "", "pharmacist_name": record.get("pharmacist_name") or ""}
        if record.get("sent"):           # 0.1.5: the park it was sent as, so a void of it frees the fill
            doc["park"] = record["sent"]["name"]
        self.api.insert(shop["url"], shop["key"], self.dt("Dispensing"), doc)
        return name

    def write_back(self, shop: dict, changed: dict) -> None:
        """Each status the shop gave back, written on its dispensing so the Desk list reads it (best effort: the next
        decision reads it back again)."""
        def one(item):
            try:
                self.api.update(shop["url"], shop["key"], self.dt("Dispensing"), *item)
            except (ShopUnreadable, Taken):
                pass
        if changed:
            with ThreadPoolExecutor(max_workers=5) as pool:
                list(pool.map(one, changed.items()))

    def release_earlier(self, shop: dict, ctx: dict, keep: str | None, allowed: bool = False) -> None:
        """This sale's (or document's) earlier reservations, made on an earlier press of Pay or an earlier submit, other
        than the one kept: released (best effort). Read by the sale's reference, whoever the customer was then. ``allowed``
        (1.4.2): this sale may be paid. Where it holds no such medicine any more, or is another customer's by now, what the
        earlier one held is taken off: once the sale is booked, it would read *Dispensed* again."""
        if not ctx["sale_ref"]:
            return
        try:
            rows = rxrules.dispensings_of(self._dispensings(shop, [["sale_ref", "=", ctx["sale_ref"]]]))
        except (ShopUnreadable, ValueError):
            return
        for d in rows:
            # one a refused press released before is taken off too: it still says what it held
            off = allowed and (not keep or d["customer"] != ctx["customer"]) and not d["taken_off"]
            if d["sale_ref"] == ctx["sale_ref"] and d["name"] != keep and (d["status"] == rxrules.RESERVED or (
                    off and d["status"] == rxrules.RELEASED)):
                values = {"status": rxrules.RELEASED, **({"lines_json": json.dumps({"lines": [], "taken_off": True})} if off else {})}
                try:
                    self.api.update(shop["url"], shop["key"], self.dt("Dispensing"), d["name"], values)
                except (ShopUnreadable, Taken):
                    pass

    # ── after the keeping period: the Records Officer's two buttons (0.1.4) ─────

    def _agg(self, shop, doctype, col, filters=None, order_by=None, limit=0) -> list:
        """Each customer's newest ``col`` among ``doctype``'s records (and how many), one row per customer."""
        # the column in backticks: the shop's field reader fails on a bare max(day) (measured on :8114, 2.1.0.682)
        return self._list(shop, self.dt(doctype), ["customer", f"max(`{col}`) as last", "count(name) as n"], filters,
                          order_by=order_by, limit=limit, group_by="customer", timeout=PRESS_READ)

    # a patient record counts from its last change (a consent re-recorded, an ID corrected), not its making
    KINDS = (("Dispensing", "day"), ("Prescription", "date_written"), ("Patient", "modified"))

    def due_patients(self, shop, cut) -> tuple[list, bool]:
        """([(customer, newest, prescriptions, dispensings)] whose newest record of every kind is before ``cut``, oldest
        first, at most LIST_MAX; whether more may be due)."""
        cands: list = []
        with ThreadPoolExecutor(max_workers=3) as pool:     # oldest first: a kind's rows past the cut-off are not wanted
            firsts = [pool.submit(self._agg, shop, k, col, order_by="last asc", limit=CANDIDATES_MAX) for k, col in self.KINDS]
            for job in firsts:
                for r in job.result():
                    d = rxrules._date(r.get("last"))
                    if d and d < cut and r.get("customer") and r["customer"] not in cands:
                        cands.append(r["customer"])
        newest, counts = {}, {}
        for i in range(0, len(cands), BATCH):
            names = cands[i:i + BATCH]
            with ThreadPoolExecutor(max_workers=3) as pool:
                jobs = {k: pool.submit(self._agg, shop, k, col, [["customer", "in", names]]) for k, col in self.KINDS}
                reads = {k: j.result() for k, j in jobs.items()}
            newest.update(rxrules.newest_of(*reads.values()))
            for k in ("Prescription", "Dispensing"):
                for r in reads[k]:
                    counts[(k, r.get("customer"))] = r.get("n") or 0
        due = sorted((c for c in cands if newest.get(c, datetime.date.max) < cut), key=lambda c: (newest[c], c))
        return ([(c, newest[c], counts.get(("Prescription", c), 0), counts.get(("Dispensing", c), 0))
                 for c in due[:rxrules.LIST_MAX]], len(due) > rxrules.LIST_MAX or len(cands) >= CANDIDATES_MAX)

    def _erasure(self, shop, name):
        rec = self.api.get_one(shop["url"], shop["key"], self.dt("Erasure"), name)
        settings = self.api.get_one(shop["url"], shop["key"], self.dt("Settings"), "Default")
        return rec, rxrules.keep_years_of(settings), rxrules.settings_of(settings)

    def list_due(self, shop, name) -> dict:
        rec, years, settings = self._erasure(shop, name)
        if not rec:
            return rxrules.message(say("This erasure cannot be read. Reload the page."), "warning")
        if rec.get("status") == rxrules.ERASED:
            return rxrules.message(say("This erasure is done. Make a new one for the patients due now."), "warning")
        if any(r.get("outcome") for r in rec.get("patients") or []):   # its rows are the record of what was erased
            return rxrules.message(say("This erasure has begun: press Erase these patients to finish it, or make a new one."),
                                   "warning")
        if not years:
            return rxrules.message(say("Set Keep a patient's records for (years) in Pharmacy counter settings first: the longest period your pharmacy law sets."), "warning")
        cut = rxrules.cut_off(rxrules.today_at(settings["hours"], self.now()), years)
        due, more = self.due_patients(shop, cut)
        rows = [{"customer": c, "last_record": d.isoformat(), "prescriptions": nrx, "dispensings": nd, "outcome": ""}
                for c, d, nrx, nd in due]
        self.api.update(shop["url"], shop["key"], self.dt("Erasure"), name,
                        {"status": rxrules.LISTED if rows else rxrules.DRAFT, "keep_years": years,
                         "cut_off": cut.isoformat(), "patients": rows})
        if not rows and more:
            return rxrules.message(say("None of the {n} oldest patients is due: each has a record dated on or after {date}.",
                                       n=CANDIDATES_MAX, date=cut.isoformat()), "info", refresh=True)
        if not rows:
            return rxrules.message(say("No patient is due: everyone has a record dated on or after {date}.", date=cut.isoformat()),
                                   "info", refresh=True)
        text = say("1 patient with no record since {date}, listed here. " if len(rows) == 1 else
                   "{n} patients with no record since {date}, listed here. ", n=len(rows), date=cut.isoformat())
        text += say("Erase them, then make a new erasure for the rest. ") if more else ""
        return rxrules.message(text + say("Check the list, then press Erase these patients."), refresh=True)

    def erase(self, shop, name, user, inputs, started) -> dict:
        rec, years_now, settings = self._erasure(shop, name)
        if not rec:
            return rxrules.message(say("This erasure cannot be read. Reload the page."), "warning")
        if rec.get("status") != rxrules.LISTED:
            return rxrules.message(say("List the patients due first.") if rec.get("status") != rxrules.ERASED
                                   else say("This erasure is done."), "warning")
        reference = rxrules.plain(inputs.get("reference") or "", 140)
        if not reference:
            return rxrules.message(say("Type your destruction record (the minutes, the inspector present)."), "warning")
        # the period now in force, never shorter than the one the list was made under
        years = max(rxrules.keep_years_of(rec), years_now)
        cut = rxrules.cut_off(rxrules.today_at(settings["hours"], self.now()), years)
        rows = [dict(r) for r in rec.get("patients") or []]
        todo = [r for r in rows if not r.get("outcome")]
        stopped = 0
        with ThreadPoolExecutor(max_workers=DELETES, initializer=words.speak, initargs=(words.spoken(),)) as pool:
            jobs = [pool.submit(self._erase_one, shop, row, cut, started) for row in todo]
            for job in jobs:
                try:
                    if job.result() is None:
                        stopped = stopped or 1
                except ShopUnreadable:
                    stopped = 2
        erased = words.every(rxrules.ERASED_ROW)            # an earlier press may have been in another language
        done = sum(1 for r in todo if r.get("outcome") in erased)
        left = sum(1 for r in rows if not r.get("outcome"))
        values = {"patients": rows, "reference": reference, "erased_by": user,
                  "erased_at": datetime.datetime.fromtimestamp(self.now()).strftime("%Y-%m-%d %H:%M:%S"),
                  "erased_count": sum(1 for r in rows if r.get("outcome") in erased),
                  "kept_count": sum(1 for r in rows if r.get("outcome") and r["outcome"] not in erased)}
        if not left:
            values["status"] = rxrules.ERASED
        try:
            self.api.update(shop["url"], shop["key"], self.dt("Erasure"), name, values, timeout=PRESS_READ)
        except ShopUnreadable:      # deletes made, the record not saved: the next press records them (each row re-read)
            return rxrules.message(say("Erased 1 patient, but the erasure record could not be saved: press Erase these patients again." if done == 1 else
                                       "Erased {n} patients, but the erasure record could not be saved: press Erase these patients again.", n=done),
                                   "warning", refresh=True)
        text = say("Erased 1 patient." if done == 1 else "Erased {n} patients.", n=done)
        if values["kept_count"]:
            text += " " + say("{n} kept: each row says why.", n=values["kept_count"])
        if stopped == 2:
            return rxrules.message(text + " " + say("iVendNext refused a read or a delete, so {n} wait: press Erase again.", n=left),
                                   "warning", refresh=True)
        if left:
            return rxrules.message(text + " " + say("{n} still to do: press Erase these patients again.", n=left), "info", refresh=True)
        return rxrules.message(f"{text} {say('This erasure is done.')} {say(rxrules.COPIES_KEPT)}", refresh=True)

    def _erase_one(self, shop, row, cut, started):
        """One patient of an erasure: read again, keep (the reason on the row) or delete in order. ``None`` when the press
        ran out of time before it began; a refused read or delete raises ShopUnreadable and leaves the row open."""
        if self.clock() - started > PRESS_BY:
            return None
        c, fp = row.get("customer") or "", self.p
        f = [["customer", "=", c]]
        got = {k: self._list(shop, self.dt(k), ["name", f"{col} as last", "customer"], f, timeout=PRESS_READ)
               for k, col in self.KINDS}
        if any(r.get("customer") != c for rs in got.values() for r in rs):
            raise ShopUnreadable("the shop answered for another customer")
        # 0.1.1's five Customer fields: asked set or not, as the checks ask, so a value never leaves the shop
        moved = [self._list(shop, "Customer", ["name"], [["name", "=", c], [f"{fp}_{m}", "is", "set"]], timeout=PRESS_READ)
                 for m in rxrules.MOVED]
        newest = rxrules.newest_of(*got.values()).get(c)
        if newest and newest >= cut:
            row["outcome"] = say(rxrules.KEPT_NEWER, day=newest.isoformat()) if newest != datetime.date.max else say(rxrules.KEPT_UNDATED)
            return row
        if any(rs for rs in moved):
            row["outcome"] = say(rxrules.KEPT_MOVED)
            return row
        for k, _col in self.KINDS:     # a dispensing names its prescription: dispensings, then prescriptions, then the patient
            for n in [r["name"] for r in got[k]]:
                self.api.delete(shop["url"], shop["key"], self.dt(k), n)
        # an earlier press that stopped part-way already deleted some: keep the larger count, as listed
        row.update({"outcome": say(rxrules.ERASED_ROW),
                    "prescriptions": max(row.get("prescriptions") or 0, len(got["Prescription"])),
                    "dispensings": max(row.get("dispensings") or 0, len(got["Dispensing"]))})
        return row

    def press(self, path: str, headers, raw: bytes) -> tuple[int, dict]:
        route_key, started = PRESSES[path], self.clock()
        try:
            name, secrets, shop = self.caller(route_key, headers)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was done
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(rxrules.verify(ts, sig, raw, s) for s in secrets):
            return 401, {"error": "the signature does not match"}
        if testcall.is_test(headers):               # checked as a real call; nothing is done, only whether it could be
            return testcall.answer(route_key, lambda: self.readable(name, shop, route_key), KeyRefused)
        try:
            body = json.loads(raw)
            words.listen(body)
            name, user, inputs = rxrules.press_context(body, self.dt("Erasure"))
        except ValueError as e:
            return 400, {"error": str(e)}
        if not shop:
            return 200, rxrules.message(say("The app has not been given its user's key yet: press Connect again on its installed version."), "warning")
        try:
            if route_key == "list_due":
                return 200, self.list_due(shop, name)
            return 200, self.erase(shop, name, user, inputs, started)
        except (ShopUnreadable, ValueError) as e:
            print(json.dumps({"error": type(e).__name__, "why": str(e)[:60] if isinstance(e, ShopUnreadable) else ""}),
                  file=sys.stderr, flush=True)
            return 200, rxrules.message(say("iVendNext could not be read, so nothing was changed. Try again."), "warning")

    # ── 0.2.5: the dose, at the scan ─────────────────────────────────────────

    def dose(self, path: str, headers, raw: bytes) -> tuple[int, dict]:
        """The scan capture (``/rxc/dose``): the line's *Dose* from the customer's newest active prescription that lists the item
        (``rxrules.dose_answer``), only when the operator is an active pharmacist on the app's list (a counter
        assistant's scan is answered with nothing, so no prescription is shown to them). The operator and the
        prescriptions are read together, then the prescriptions' rows for the item; 503 when the shop cannot be read,
        so the till adds the item, flagged. The customer-select capture (``/rxc/doses``, 1.3.0) reads the same, for every
        medicine on the patient's prescriptions (``rxrules.doses_answer``): the request names no lines."""
        route_key = CAPTURES[path]
        try:
            name, secrets, shop = self.caller(route_key, headers)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was read
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(rxrules.verify(ts, sig, raw, s) for s in secrets):
            return 401, {"error": "the signature does not match"}
        if testcall.is_test(headers):               # checked as a real call; nothing is done, only whether it could be
            return testcall.answer(route_key, lambda: self.readable(name, shop, route_key), KeyRefused)
        try:
            body = json.loads(raw)
            words.listen(body)
            ctx = rxrules.scan_context(body) if route_key == "dose" else rxrules.select_context(body)
        except ValueError as e:
            return 400, {"error": str(e)}
        if not ctx["customer"] or (route_key == "dose" and not ctx["item"]):   # no customer yet: no prescription to read
            return 200, {"verdict": "allow"}
        try:
            if not shop:
                raise ShopUnreadable("the shop has not handed over its integration user's key")
            since = (rxrules.today_at(0, self.now()) - datetime.timedelta(days=rxrules.DOSE_DAYS)).isoformat()
            with ThreadPoolExecutor(max_workers=2) as pool:
                ph = pool.submit(self._pharmacist_rows, shop, ctx["operator"])
                rx = pool.submit(self._list, shop, self.dt("Prescription"), ["name", "reference", "date_written", "status", "prescriber"],
                                 [["customer", "=", ctx["customer"]], ["status", "=", "Active"],
                                  ["date_written", ">=", since]])
                pharmacist, heads = self._pharmacist(ph.result()), rx.result()
            if not (pharmacist and pharmacist["active"]):
                return 200, {"verdict": "allow"}
            if not heads:
                return 200, {"verdict": "allow"}
            # 1.6.0: where a schedule lets another maker's be sold, the scan reads every medicine of theirs: the newest prescription
            # for this one or for one like it gives the dose, never an older one because it names this maker
            wide = route_key == "doses" or any(x["substitute"] for x in self.basics(name, shop)[2].values())
            only = [] if wide else [["item_code", "=", ctx["item"]]]
            rows = self._list(shop, self.dt("Prescription Item"), ["parent", "item_code", "directions"],
                              [["parent", "in", [r["name"] for r in heads]], *only], parent=self.dt("Prescription"))
            if route_key == "doses":
                return 200, rxrules.doses_answer(heads, rows)
            others = {r["item_code"] for r in rows if r.get("item_code")} - {ctx["item"]}
            if others:
                same, barred, names = self.same(name, shop, others | {ctx["item"]}, rxrules.today_at(0, self.now()))
                alike = {i for i in others if same.get(i) and same[i] == same.get(ctx["item"]) and not {i, ctx["item"]} & barred} | {ctx["item"]}
                first = next((r["item_code"] for h in rxrules._newest_first(heads) for r in sorted(rows, key=lambda r: r["item_code"] != ctx["item"])
                              if r["parent"] == h["name"] and r["item_code"] in alike), ctx["item"])
                if first != ctx["item"]:
                    return 200, rxrules.dose_answer(heads, rows, first, instead_of=names.get(first) or first)
            return 200, rxrules.dose_answer(heads, rows, ctx["item"])
        except ShopUnreadable as e:
            print(json.dumps({"error": type(e).__name__, "why": str(e)[:60]}), file=sys.stderr, flush=True)
            return 503, {"error": "the shop cannot be read"}

    # ── the call ─────────────────────────────────────────────────────────────

    def answer(self, path: str, headers, raw: bytes) -> tuple[int, dict]:
        if path not in ROUTES:
            return 404, {"error": "not found"}
        route_key, point = ROUTES[path]
        try:
            name, secrets, shop = self.caller(route_key, headers)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(rxrules.verify(ts, sig, raw, s) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; no call is judged, only whether one could be
            return testcall.answer(route_key, lambda: self.readable(name, shop, route_key), KeyRefused)
        try:
            body = json.loads(raw)
            words.listen(body)
            ctx = rxrules.sale_context(body) if point == "check" else rxrules.desk_context(body, self.prefix)
            if point == "check":        # nothing is filled on a return, so it is never answered there
                ctx["fillable"] = path in FILLS and ctx["stage"] == "sale"
                ctx["fill_names"] = FILLS.get(path, ()) if ctx["fillable"] else ()
            if point == "doccheck" and ctx["doctype"] != DESK_DOCTYPE[route_key]:
                raise ValueError("this route checks another record type")
        except ValueError as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e)}
        if point == "doccheck" and ctx["event"] != "submit":
            return 200, {"verdict": "allow"}            # a draft's save is never judged
        route = route_key if point == "check" else "desk"
        try:
            return 200, self.decide(name, shop, ctx, route)
        except (ShopUnreadable, ValueError) as e:       # the shop did not answer, or not with records: nothing was judged
            # the class, and a refusal's own fixed words ("the shop answered 417"): never shop data
            print(json.dumps({"error": type(e).__name__, "why": str(e)[:60] if isinstance(e, ShopUnreadable) else ""}),
                  file=sys.stderr, flush=True)
            return 503, {"error": "the shop cannot be read"}

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
        """One call: (status, answer). The web server below and the function entry both call this."""
        if method == "GET":
            return (200, {"status": "ok"}) if path == "/health" else (404, {"error": "not found"})
        if self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return shops.handle(self.store, self.app, path, headers, raw)
        if path in PRESSES:
            return self.press(path, headers, raw)
        if path in CAPTURES:
            return self.dose(path, headers, raw)
        return self.answer(path, headers, raw)


def _log(log, rid: str, path: str, code: int, t0: float):
    """One line per call: never the body, the context, a secret or a signature."""
    log.write(json.dumps({"request": rid, "route": path[:40], "status": code, "ms": int((time.monotonic() - t0) * 1000)}) + "\n")
    log.flush()


def make_server(svc: Service, port: int, log=sys.stdout):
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

        def log_message(self, fmt, *args):     # the framework's own access line carries the path; keep it off
            pass

    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, dict]:
    """The function's call: the answer, and one log line."""
    t0 = time.monotonic()
    code, out = svc.handle(method, path, headers, raw)
    _log(sys.stdout, (headers.get("X-iVendNext-Request-Id") or "-")[:40], path, code, t0)
    return code, out


def scheduled(svc: Service, name: str, seconds: float = SWEEP_EVERY) -> dict:
    """The schedule's passes (app.json ``"schedule"``): every shop's open reservations swept (0.1.6), or its medicines
    matched (1.6.0)."""
    return svc.match_all(seconds) if name == "match" else svc.sweep_all(seconds)


# As a function on CitiXsys hosting (app.json "runs": "function"; guide chapter 1a): settings from the environment.
lambda_handler = function.entry(lambda: Service(dict(os.environ)), handle, scheduled)


def _sweeping(svc: Service) -> None:
    """On a server of your own the schedule is this loop: the sweep each minute, the match on every fifteenth."""
    n = 0
    while True:
        time.sleep(SWEEP_EVERY)
        try:
            svc.sweep_all(SWEEP_EVERY)
            if n % (MATCH_EVERY // SWEEP_EVERY) == 0:
                svc.match_all()
        except Exception as e:      # noqa: BLE001 — the next minute tries again
            print(json.dumps({"sweep": type(e).__name__}), file=sys.stderr, flush=True)
        n += 1


def env_file(path: str) -> dict:
    out = {}
    for line in open(path):
        if "=" in line and not line.startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            out[k] = v
    return out


def main():
    conf = dict(os.environ, **(env_file(sys.argv[1]) if len(sys.argv) > 1 else {}))
    one = sorted({f"IVN_SECRET_{k.upper()}" for k, _ in ROUTES.values()}) + ["IVN_SHOP_URL", "IVN_SHOP_KEY"]
    if not (oneshop.many(conf) or all(oneshop.value(conf, k) for k in one)):
        raise SystemExit("set " + ", ".join(one) + " (one shop), or IVN_LIBRARY_APP with a store (many shops): "
                         "the app does not start without a way to check a call")
    svc = Service(conf)
    threading.Thread(target=_sweeping, args=(svc,), daemon=True).start()
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1]}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
