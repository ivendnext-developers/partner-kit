#!/usr/bin/env python3
"""S75 — *Aged stock*: the service that lists each store's aged stock, suggests a store that sells it, and follows each
decision (standard library only).

    a schedule ``review`` (hourly, working at 02:00 on the site's clock): for each store with a reviewer, runs the site's *Stock Ageing* report as the app's
                        user, once per distinct *Aged after (days)*, and keeps the store's draft review up to date (the
                        store's decisions kept); a store with no open review gets a new one and a to-do for its reviewer.
                        Before it writes them it reads what every store sold of those items and holds, and gives each
                        store's room out once over the chain (``ags.share``). It adds what the store itself sold, the weeks its
                        stock lasts, the day the suggested store last sold the item, and what each line is worth at the
                        store's own shelf price; and what all of it comes to for each company, by treatment.
    a schedule ``pass`` (every 15 minutes): a proposed review's blank stores and quantities are written in, so head
                        office approves what will go, a line whose quantity changed is valued again, and one that is no transfer any more names no store; each newly approved review gets its actions (one to-do each) and its drafts
                        (a stock transfer per destination store, a write-off), for no more than the store still has; a transfer is owned by whoever approved it; an action whose draft was submitted, or
                        whose to-do its owner closed, is Done; a cancelled action's item comes off its draft; an action is late the day after its date; a review counts its open actions;
                        a finished transfer or markdown starts to say what sold since (the review brings it up to date each night);
                        a to-do whose action or review moved on is closed.
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

There is nothing to press: the store opens its review in iVendNext Desk. Every read and write is made with the app's own
integration user's key (that user's rights): read on Warehouse, Item Group, Item and System Settings (the site's time
zone), on POS Profile, the stock ledger and Bin (which stores sell, what they sold, what they hold), the *Stock Ageing*
report (whose rows, like the ledger's, also carry stock values: none is kept or written), on Item Price (each store's shelf
prices, never a customer's, a supplier's or a lot's), read and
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
import asked  # noqa: E402
import function  # noqa: E402
import oneshop  # noqa: E402
import shops  # noqa: E402
import ags  # noqa: E402

READ_S = 30.0                        # one read in the pass, where nobody waits
REPORT_S = 55.0                      # one store's report: a hosted site lets a call go after 60 seconds
READERS = 8                          # stores reviewed at once
BATCH, NAMES_BYTES = 100, 2400       # names in one read's filter, and their length in its address: a site refuses a
                                     # request line over 4,094 bytes, and one letter of a non-Latin name takes 6 or more
# a shelf price is one made for everyone: a customer's, a supplier's or a lot's own price stays on the site
GENERAL = [["customer", "is", "not set"], ["supplier", "is", "not set"], ["batch_no", "is", "not set"]]
PRICE_FIELDS = ["item_code", "uom", "price_list_rate", "packing_unit", "valid_from", "valid_upto", "currency"]
KEEP_S = 240                         # a review stops reading stores this long before its time runs out: for the sales,
                                     # the stock and the writes, so what was read is written
REFUSED = (403, 417)                 # the site refused it (a right, a field or a step it does not have)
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
        got = [r for r in self._data("GET", doctype, query=query, kind=list) if isinstance(r, dict)]
        if gone := asked.left_out(got, fields):          # a right the app has lost, never "no price", "no unit" or "no store"
            raise TenantError(f"GET {doctype} -> no {gone[0]}: the app's role may not read it", 403)
        return got

    def insert(self, doctype: str, body: dict) -> dict:
        return self._data("POST", doctype, body)

    def update(self, doctype: str, name: str, body: dict) -> dict:
        return self._data("PUT", f"{doctype}/{name}", body)

    def report(self, name: str, filters: dict) -> list:
        """``run_report``: the report's rows as dicts by column name, as the integration user reads them. Run now, also once
        iVendNext has moved the report to the background (it does after one run of over 15 seconds, anyone's)."""
        body = urllib.parse.urlencode({"report_name": name, "filters": json.dumps(filters), "ignore_prepared_report": 1}).encode()
        req = urllib.request.Request(f"{self.base}/api/method/{RUN_REPORT}", data=body, method="POST",
                                     headers={"Authorization": self._auth, "Accept": "application/json",
                                              "Content-Type": "application/x-www-form-urlencoded"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=REPORT_S) as r:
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
    """A report's rows as dicts by column name (S54's ``_table``)."""
    msg = answer.get("message") if isinstance(answer, dict) and "message" in answer else answer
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

    def batched(self, read, names) -> list:
        """One read per BATCH names or NAMES_BYTES of them, several at once, the rows together."""
        batches, room = [], 0
        for n in sorted(n for n in set(names) if n):
            size = len(urllib.parse.quote_plus(json.dumps(n))) + 4          # and the comma before it
            if not batches or len(batches[-1]) == BATCH or size > room:
                batches.append([])
                room = NAMES_BYTES
            batches[-1].append(n)
            room -= size
        return [r for part in self.together([lambda b=b: read(b) for b in batches]) for r in part] if batches else []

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

    @staticmethod
    def reviews(door, filters: list) -> tuple:
        """(the app's version there: 4 with 0.4.0's fields, 3 with 0.3.0's, 2 with 0.2.0's, 0 before; its reviews). A site not updated yet
        refuses a read that names a field it does not have, whether or not it has a review."""
        fields = ["name", "store", "workflow_state", "modified", "actions_made"]
        for new, more in ((4, ["finished_as", "quantity_rule", "currency", "open_actions"]), (3, ["finished_as", "quantity_rule", "currency"]),
                          (2, ["finished_as", "quantity_rule"])):
            try:
                return new, door.rows(ags.REVIEW, fields + more, filters)
            except TenantError as e:
                if e.code != 417:
                    raise
        return 0, door.rows(ags.REVIEW, fields, filters)

    @staticmethod
    def unfinished(new: bool) -> list:
        """The filters of an action still to be done: not at one of the app's two endings, nor past one (the mark). On a
        site without the mark, *Open*."""
        return ([["workflow_state", "not in", [ags.A_DONE, ags.A_CANCELLED]], ["finished_as", "is", "not set"]] if new
                else [["workflow_state", "=", ags.A_OPEN]])

    def moved(self, door, doctype: str, name: str, body: dict) -> int:
        """1 when the site took the step, 0 when it refused the save: the retailer's own step comes first there, or an update
        took away the state the record is in. The record stays where it is, and the others go on."""
        try:
            door.update(doctype, name, body)
        except TenantError as e:
            if e.code not in REFUSED:
                raise
            return 0
        return 1

    def review_site(self, door, seconds: float = 900, now: bool = False) -> dict:
        """The daily review: each store's aged items read, several stores at once, the one reviewed longest ago first; then a
        store that sells them suggested on each line, over all the stores read; then each draft review kept up to date. A
        store not read before the run's time runs out is reviewed next time. The schedule calls it every hour; it runs at
        REVIEW_HOUR on the site's own clock (before the stores open, and never while a manager is editing), or ``now``."""
        end = time.monotonic() + seconds * 0.95      # what sold since comes last, with the writes' own time
        stop = time.monotonic() + max(0.0, seconds - min(KEEP_S, seconds * 0.4))
        clock = self.local(door)
        if not now and clock.hour != ags.REVIEW_HOUR:
            return {"state": "not_the_hour"}
        today = clock.date()
        stores = self.stores(door)
        days = ags.days_of(door.rows("Item Group", ["name", "lft", "rgt", ags.field("days")], []))
        out = {"stores": len(stores), "made": 0, "refreshed": 0, "busy": 0, "failed": 0, "later": 0}
        if not stores or not days:
            return out
        new, reviews = self.reviews(door, [])
        last, mine = {}, {}
        for r in reviews:
            last[r["store"]] = max(str(last.get(r["store"]) or ""), str(r.get("modified") or ""))
            if ags.deciding(r):
                mine.setdefault(r["store"], []).append(r)
        line = f"`tab{ags.LINE}`"
        # every line of a review whose actions are not made yet: approved a moment ago, it keeps its item off a new review;
        # marked *Transfer*, it holds the other store's room. Read before the open actions: a pass that ends between the two
        # reads leaves the item in both, never in neither
        waiting = door.rows(ags.REVIEW, ["name", "store", "workflow_state"] + (["finished_as"] if new else [])
                            + [f"{line}.{f} as {f}" for f in ["item", "treatment", "qty", "to_store", "aged_qty"]
                               + (["suggested_store", "could_send"] if new else [])],
                            [["actions_made", "=", 0], [ags.LINE, "item", "is", "set"]])
        lately = (today - datetime.timedelta(days=ags.DONE_DAYS)).isoformat()
        acting = self.acting(door, new)
        skip = [(a["store"], a["item"]) for a in acting if a.get("treatment") not in ags.GOES]
        for done in [["workflow_state", "=", ags.A_DONE]] + ([["finished_as", "=", ags.DONE]] if new else []):
            skip += [(a["store"], a["item"]) for a in door.rows(ags.ACTION, ["store", "item"], [
                done, ["act_by", ">=", lately], ["treatment", "not in", list(ags.GOES)]])]
        skip += [(k["store"], k["item"]) for k in door.rows(
            ags.REVIEW, ["store", f"{line}.item as item"],
            [["actions_made", "=", 1], [ags.LINE, "treatment", "=", ags.KEEP], [ags.LINE, "act_by", ">=", today.isoformat()]])]
        # what an open transfer or write-off takes is left off by quantity: the rest of the item is still to be decided. Once
        # its draft is submitted the stock is gone, and the report no longer counts it
        going, counted = {}, {(a.get("review"), a["item"]) for a in acting}
        for a in acting:
            if a.get("treatment") in ags.GOES and not a.get("gone"):
                ags.add(going.setdefault(a["store"], {}), a["item"], ags.num(a.get("qty")))
        for w in waiting:
            if ags.approved(w) and w.get("treatment") in ags.GOES and (w["name"], w["item"]) not in counted:
                ags.add(going.setdefault(w["store"], {}), w["item"], ags.filled(w)[1])
            elif ags.approved(w) and w.get("treatment") and w["treatment"] not in ags.GOES:
                skip.append((w["store"], w["item"]))
        left_off = {}
        for st, item in skip:
            left_off.setdefault(st, set()).add(item)

        ordered = self.ordered(door, stores)

        def read(store):
            """The store's draft review and its lines for today; or why there are none."""
            def run():
                if time.monotonic() > stop:
                    return "later"
                own = mine.get(store) or []
                if any(r["workflow_state"] != ags.R_DRAFT for r in own):
                    return "busy"                  # being decided: left as the store proposed it
                try:
                    runs = {}
                    for d in sorted(set(days.values())):
                        if time.monotonic() > stop:        # a large store with several day counts: the writes keep their time
                            return "later"
                        runs[d] = door.report("Stock Ageing", {"company": stores[store]["company"], "to_date": today.isoformat(),
                                                               "warehouse": store, "range": str(d)})
                    fresh = ags.candidates(runs, days, left_off.get(store) or set(), going.get(store), ordered.get(store))
                    doc = door.doc(ags.REVIEW, own[0]["name"]) if own else {}
                    first = new and bool(doc) and not doc.get("quantity_rule")
                    return doc, ags.refresh(doc.get("lines") or [], fresh, today, new, first), first
                except TenantError as e:
                    print(json.dumps({"store_failed": store, "error": str(e)}), flush=True)
                    return "failed"
            return run

        order = ags.order_of(list(stores), last)
        got = dict(zip(order, self.together([read(st) for st in order])))
        ready = {st: g for st, g in got.items() if not isinstance(g, str)}
        if new:
            try:
                sold = self.sold(door, [ln for _doc, lines, first in ready.values() for ln in lines if new >= 3 or ags.unplaced(ln, first)], days, today)
                self.suggest(door, ready, stores, days, sold, acting, waiting)
                if new >= 3:
                    self.figures(door, [(st, ln) for st, (_doc, lines, _first) in ready.items() for ln in lines], days, today, sold)
            except TenantError as e:                 # the review is worth having without the suggestions
                print(json.dumps({"no_suggestions": str(e)}), flush=True)
                out["no_suggestions"] = 1
        money = self.money(door, {st: lines for st, (_doc, lines, _first) in ready.items()}, today) if new >= 3 else {}

        def write(store):
            doc, lines, _first = ready[store]

            def run():
                try:
                    return self.keep(door, store, stores[store], doc, lines, today, new, money.get(store) or "")
                except TenantError as e:
                    print(json.dumps({"store_failed": store, "error": str(e)}), flush=True)
                    return "failed"
            return run

        kinds, writes = [g for g in got.values() if isinstance(g, str)], [write(st) for st in order if st in ready]
        while writes and not reviews and "made" not in kinds:        # the site's first review ever is made alone: it starts the
            kinds.append(writes.pop(0)())                            # number series, and side by side only one of them could
        for kind in kinds + (self.together(writes) if writes else []):
            if kind in out:
                out[kind] += 1
        if new >= 3:
            self.totals(door)
        if new >= 4:
            out["counted"] = self.sold_since(door, today, end)
        return out

    def acting(self, door, new: int, more=()) -> list:
        """The open actions. ``gone``: the draft was submitted, so the stock has left, and the action waits only for a step
        of the retailer's own."""
        rows = door.rows(ags.ACTION, ["store", "item", "treatment", "qty", "to_store", "review"] + (["checked_move"] if new else []),
                         self.unfinished(new) + list(more))
        return [dict(a, gone=a.get("checked_move") == ags.DONE) for a in rows]

    def keep(self, door, store: str, of: dict, doc: dict, lines: list, today: datetime.date, new: int, currency: str = "") -> str:
        """The store's draft review with today's lines, or a new one with its reviewer's to-do."""
        for ln in lines:                       # what a 0 on a split item was valued at: no field of the site's
            ln.pop("part", None)
        reviewer, rule = of["reviewer"], {"quantity_rule": 1} if new else {}
        if new >= 3:
            rule.update(self.head(of["company"], currency, lines))
        if doc:
            if not ags.changed(doc.get("lines") or [], lines) and all(doc.get(k) == v for k, v in rule.items() if v):
                return "same"
            door.update(ags.REVIEW, doc["name"], {"lines": lines, "modified": doc["modified"], **rule})   # not over a manager's save
            return "refreshed"
        if not lines:
            return "same"
        made = door.insert(ags.REVIEW, {"store": store, "review_date": today.isoformat(), "lines": lines, **rule})
        many = "the 200 oldest" if len(lines) >= ags.MAX_LINES else f"{len(lines)} item{'s' if len(lines) > 1 else ''}"
        self.todo(door, ags.REVIEW, made["name"], reviewer, today.isoformat(),
                  f"Decide what to do with the aged stock at {store} ({many})")
        return "made"

    @staticmethod
    def head(company: str, currency: str, lines: list) -> dict:
        """What the review itself says of its lines: the store's company, the money it counts in and what they are worth."""
        return {"company": company, "value": round(sum(ags.num(ln.get("value")) for ln in lines), ags.ROUND),
                **({"currency": currency} if currency else {})}

    def sold(self, door, lines: list, days: dict, today: datetime.date) -> dict:
        """{days counted: {(item, warehouse): units}} sold of these lines' items, less what came back."""
        by_days: dict = {}
        for ln in lines:
            by_days.setdefault(ags.counted(days.get(ln.get("item_group")) or 0), set()).add(ln["item"])
        out = {}
        for d, items in by_days.items():
            since = (today - datetime.timedelta(days=d)).isoformat()
            out[d] = {(r["item_code"], r["warehouse"]): -ags.num(r.get("moved")) for r in self.batched(lambda b, since=since: door.rows(
                "Stock Ledger Entry", ["item_code", "warehouse", "sum(actual_qty) as moved"],
                [["item_code", "in", b], ["voucher_type", "in", ags.SALES], ["is_cancelled", "=", 0], ["posting_date", ">=", since]],
                group_by="item_code, warehouse"), items)}
        return out

    def figures(self, door, lines: list, days: dict, today: datetime.date, sold: dict) -> None:
        """On each (store, line): what the store itself sold in the days counted, the weeks its stock lasts at that rate, and
        the day the suggested store last sold the item (a sale, never something brought back)."""
        since = (today - datetime.timedelta(days=ags.MOST_DAYS)).isoformat()
        last = {(r["item_code"], r["warehouse"]): str(r.get("last_on") or "")[:10] for r in self.batched(lambda b: door.rows(
            "Stock Ledger Entry", ["item_code", "warehouse", "max(posting_date) as last_on"],
            [["item_code", "in", b], ["voucher_type", "in", ags.SALES], ["is_cancelled", "=", 0], ["actual_qty", "<", 0], ["posting_date", ">=", since]],
            group_by="item_code, warehouse"), {ln["item"] for _st, ln in lines if ln.get("suggested_store")})}
        for store, ln in lines:
            d = ags.counted(days.get(ln.get("item_group")) or 0)
            here = max(0.0, round((sold.get(d) or {}).get((ln["item"], store), 0), ags.ROUND))
            ln.update(sold_here=here, weeks_left=ags.weeks_of(ags.num(ln.get("stock")), here, d),
                      last_sold_there=(last.get((ln["item"], ln["suggested_store"])) or ln.get("last_sold_there") or None) if ln.get("suggested_store") else None)

    def suggest(self, door, ready: dict, stores: dict, days: dict, sold: dict, acting: list, waiting: list) -> None:
        """A store that sells the item written on each line that may have one: what every store sold of the day's items
        (``sold``), what it holds and its maximum, then ``ags.share``."""
        wants = [(st, stores[st]["company"], ln) for st, (_doc, lines, first) in ready.items() for ln in lines
                 if ags.unplaced(ln, first)]
        if not wants:
            return
        taken: dict = {}
        for a in acting:                             # a drafted transfer is in none of the engine's figures
            if a.get("treatment") == ags.TRANSFER and a.get("to_store") and not a["gone"]:      # nor once it is submitted
                ags.add(taken, (a["item"], a["to_store"]), ags.num(a.get("qty")))
        standing, today_s = {id(w[2]) for w in wants}, {doc.get("name") for doc, _lines, _first in ready.values()}
        for ln in ([ln for _doc, lines, _first in ready.values() for ln in lines if id(ln) not in standing]
                   + [w for w in waiting if w["name"] not in today_s]):
            to, qty = ags.filled(ln)
            if to:                                   # marked *Transfer*, whatever its review waits for
                ags.add(taken, (ln["item"], to), qty)
            elif not ln.get("treatment") and ln.get("suggested_store") and ln.get("workflow_state") in (ags.R_DRAFT, ags.R_SENT_BACK):
                ags.add(taken, (ln["item"], ln["suggested_store"]), ags.num(ln.get("could_send")))   # still shown to its manager
        open_ = {w["name"]: w.get("company") or "" for w in door.rows(
            "Warehouse", ["name", "company"], [["is_group", "=", 0], ["disabled", "=", 0]])}
        sellers = {p["warehouse"]: open_[p["warehouse"]] for p in door.rows("POS Profile", ["warehouse"], [["disabled", "=", 0]])
                   if p.get("warehouse") in open_}
        items = {ln["item"] for _st, _co, ln in wants}
        sold = {d: {(item, st): units for (item, st), units in by.items() if st in sellers and item in items} for d, by in sold.items()}
        selling = {item for by in sold.values() for (item, _store), units in by.items() if units > 0}
        held = {(b["item_code"], b["warehouse"]): max(0.0, ags.num(b.get("actual_qty"))) + ags.num(b.get("indented_qty")) + ags.num(b.get("ordered_qty"))
                for b in self.batched(lambda b: door.rows("Bin", ["item_code", "warehouse", "actual_qty", "indented_qty", "ordered_qty"],
                                                          [["item_code", "in", b]]), selling) if b.get("warehouse") in sellers}
        row = "`tabItem Reorder`"
        most = {(m["name"], m["store"]): ags.num(m.get("most")) for m in self.batched(lambda b: door.rows(
            "Item", ["name", f"{row}.warehouse as store", f"{row}.custom_mpos_max_stock_level as most"],
            [["name", "in", b], ["Item Reorder", "custom_mpos_max_stock_level", ">", 0]]), selling)}
        ags.share(wants, days, sold, held, most, sellers, taken)

    def money(self, door, by_store: dict, today: datetime.date) -> dict:
        """What each line is worth at its store's shelf price, written on the lines; {store: its currency}. A site that refuses
        a read keeps the lines as they were."""
        lines_of = {st: lines for st, lines in by_store.items() if lines}
        if not lines_of:
            return {}
        try:
            own = {w["name"]: w for w in self.batched(lambda b: door.rows(
                "Warehouse", ["name", "company", "custom_selling_price_list"], [["name", "in", b]]), lines_of)}
            tills: dict = {}
            for p in self.batched(lambda b: door.rows("POS Profile", ["name", "warehouse", "selling_price_list"],
                                                      [["disabled", "=", 0], ["warehouse", "in", b]]), lines_of):
                tills.setdefault(p["warehouse"], []).append((p["name"], p.get("selling_price_list") or ""))
            lists = {st: ags.list_of((own.get(st) or {}).get("custom_selling_price_list") or "", tills.get(st) or []) for st in lines_of}
            wanted: dict = {}
            for st, plist in lists.items():
                if plist:
                    wanted.setdefault(plist, set()).update(ln["item"] for ln in lines_of[st])
            units = {i["name"]: i.get("stock_uom") or "" for i in self.batched(
                lambda b: door.rows("Item", ["name", "stock_uom"], [["name", "in", b]]), set().union(*wanted.values()))}
            rows, money_of = {}, {}
            for plist, some in wanted.items():
                for r in self.batched(lambda b, plist=plist: door.rows(
                        "Item Price", PRICE_FIELDS, [["price_list", "=", plist], ["item_code", "in", b], *GENERAL]), some):
                    rows.setdefault((plist, r["item_code"]), []).append(r)
                    money_of[plist] = r.get("currency") or ""
            homes = {c["name"]: c.get("default_currency") or "" for c in door.rows("Company", ["name", "default_currency"], [])}
        except TenantError as e:
            print(json.dumps({"no_values": str(e)}), flush=True)
            return {}
        for st, plist in lists.items():
            for ln in lines_of[st]:
                ags.value_line(ln, plist, rows.get((plist, ln["item"])) or [], units.get(ln["item"]) or "", today.isoformat())
        return {st: money_of.get(plist) or homes.get((own.get(st) or {}).get("company")) or "" for st, plist in lists.items()}

    def totals(self, door) -> None:
        """What the lines of the list of all stores come to (the reviews whose actions are not made yet), by company and currency and by treatment: added up by the site."""
        line, sums = f"`tab{ags.LINE}`", {}
        for r in door.rows(ags.REVIEW, ["company", "currency", f"{line}.treatment as treatment", f"sum({line}.value) as worth"],
                           [["actions_made", "=", 0], ["currency", "is", "set"]], group_by=f"company, currency, {line}.treatment"):
            by = sums.setdefault((r.get("company") or "", r["currency"]), dict.fromkeys([*ags.WORTH.values(), "total"], 0))
            for k in (ags.WORTH.get(r.get("treatment") or "", "not_decided"), "total"):
                by[k] = round(by[k] + ags.num(r.get("worth")), ags.ROUND)
        there = {(v.get("company") or "", v.get("currency")): v for v in door.rows(
            ags.VALUE, ["name", "company", "currency", *ags.WORTH.values(), "total"], [])}
        for key in sorted(set(sums) | set(there)):
            now, was = sums.get(key) or dict.fromkeys([*ags.WORTH.values(), "total"], 0), there.get(key)
            if not was:
                door.insert(ags.VALUE, {"company": key[0], "currency": key[1], **now})
            elif any(abs(ags.num(was.get(k)) - v) > 0.0001 for k, v in now.items()):
                door.update(ags.VALUE, was["name"], now)

    def pass_site(self, door, seconds: float = 900) -> dict:
        """Every 15 minutes: a proposed review's blanks written in; approved reviews' actions and drafts; drafts submitted
        and to-dos closed followed. A review not reached before the time runs out is done next time."""
        stop = time.monotonic() + max(0.0, seconds * 0.7)
        today = self.today(door)
        out = {"filled": 0, "actions": 0, "drafts": 0, "done": 0, "todos_closed": 0, "failed": 0, "later": 0}
        new, waiting = self.reviews(door, [["actions_made", "=", 0]])
        if new >= 4:                         # sent back before the update, which asks for a reason: nobody could save it without one
            for r in door.rows(ags.REVIEW, ["name"], [["workflow_state", "=", ags.R_SENT_BACK], ["head_office_note", "is", "not set"]]):
                self.moved(door, ags.REVIEW, r["name"], {"head_office_note": ags.NO_REASON})
        if new:                              # brought back to one of the app's own steps after its actions were made: open again
            for r in door.rows(ags.REVIEW, ["name"], [["actions_made", "=", 1], ["workflow_state", "in", [
                    ags.R_DRAFT, ags.R_PROPOSED, ags.R_SENT_BACK]]]):
                self.moved(door, ags.REVIEW, r["name"], {"actions_made": 0})
        proposed = {r["name"] for r in waiting if new and not ags.approved(r) and r["workflow_state"] not in (ags.R_DRAFT, ags.R_SENT_BACK)}
        blank = self.blanks(door, proposed) if proposed else set()
        if new >= 3 and proposed:
            still = (self.local(door) - datetime.timedelta(minutes=ags.QUIET)).strftime("%Y-%m-%d %H:%M:%S")
            quiet = {r["name"] for r in waiting if r["name"] in proposed and str(r["modified"]) < still}
            blank |= self.unvalued(door, quiet) | self.strays(door, quiet)
        approved = [r for r in waiting if ags.approved(r)]
        stores = self.stores(door) if approved else {}
        out["done"] += self.drafts_submitted(door, new)      # first: what a submitted draft took is not taken off a second time
        for r in approved + [r for r in waiting if r not in approved]:      # what head office waits for comes first
            if r not in approved and r["name"] not in blank:
                continue
            if time.monotonic() > stop:
                out["later"] += 1
                continue
            try:
                if r in approved:
                    self.act_on(door, r["name"], stores, today, out, new)
                else:
                    out["filled"] += self.fill(door, r["name"], today, new)
            except TenantError as e:                     # one review the site refuses never stops the others
                print(json.dumps({"review_failed": r["name"], "error": str(e)}), flush=True)
                out["failed"] += 1
        out["done"] += self.closed_todos(door, new)
        out["dropped"] = self.dropped(door, new)
        out["moved"] = self.new_owner(door, new)
        if new >= 4:
            out["counted"] = self.sold_since(door, today, stop, first=True)      # before *Late* is taken off: that saves the action again
            out["late"] = self.lateness(door, today)
            self.still_open(door)
        out["todos_closed"] = self.close_todos(door, new)
        out["sent_back"] = self.sent_back(door, new)
        if new >= 3:
            self.totals(door)
        return out

    def blanks(self, door, names: set) -> set:
        """Of these reviews, those with a decided line whose quantity or store was left blank."""
        found = set()
        for left in ([[ags.LINE, "treatment", "in", list(ags.ACTIONABLE)], [ags.LINE, "qty", "=", 0]],
                     [[ags.LINE, "treatment", "=", ags.TRANSFER], [ags.LINE, "to_store", "is", "not set"]]):
            found |= {r["name"] for r in self.batched(
                lambda b, left=left: door.rows(ags.REVIEW, ["name"], [["name", "in", b], *left]), names)}
        return found

    def strays(self, door, names: set) -> set:
        """Of these reviews, those with a line that is no transfer any more and still names a store."""
        return {r["name"] for r in self.batched(lambda b: door.rows(ags.REVIEW, ["name"], [
            ["name", "in", b], [ags.LINE, "treatment", "in", [t for t in ags.TREATMENTS if t != ags.TRANSFER]], [ags.LINE, "to_store", "is", "set"]]), names)}

    def unvalued(self, door, names: set) -> set:
        """Of these reviews, those with a line whose quantity changed since it was valued, or never valued: proposed before the update."""
        line = f"`tab{ags.LINE}`"
        return {r["name"] for r in self.batched(lambda b: door.rows(ags.REVIEW, ["name", "currency"] + [f"{line}.{f} as {f}" for f in [
            "treatment", "qty", "aged_qty", "to_store", "suggested_store", "could_send", "price", "value", "no_value"]],
            [["name", "in", b], [ags.LINE, "item", "is", "set"]]), names) if not r.get("currency") or ags.stale(r)}

    def valued(self, door, doc: dict, today: datetime.date) -> dict:
        """The review's lines valued again as they now stand; what the review says of them (``head``). One never valued gets its
        other figures too."""
        lines = doc.get("lines") or []
        if not doc.get("currency"):
            days = ags.days_of(door.rows("Item Group", ["name", "lft", "rgt", ags.field("days")], []))
            self.figures(door, [(doc["store"], ln) for ln in lines], days, today, self.sold(door, lines, days, today))
        currency = self.money(door, {doc["store"]: lines}, today).get(doc["store"]) or ""
        company = doc.get("company") or (self.stores(door).get(doc["store"]) or {}).get("company") or ""
        return self.head(company, currency, lines) if currency else {}

    @staticmethod
    def written_in(lines: list) -> bool:
        """The store and the quantity a blank stands for, written on the lines, a store taken off a line that is no transfer, and the
        half of a split item that its other lines leave nothing taken out; whether there was one."""
        was = [(ln.get("to_store") or None, ln.get("qty")) for ln in lines]
        lines[:] = ags.parts(lines)
        for ln in lines:
            if ln.get("treatment") in ags.ACTIONABLE:
                to, ln["qty"] = ags.filled(ln)
                ln["to_store"] = to or None
            elif ln.get("treatment"):
                ln["to_store"] = None
        return was != [(ln.get("to_store") or None, ln.get("qty")) for ln in lines]

    def fill(self, door, name: str, today: datetime.date, new: int) -> int:
        """The store and the quantity a blank stands for, written on the lines, so whoever approves reads what will go, and what
        each line is then worth. 1 when there was something to write."""
        doc = door.doc(ags.REVIEW, name)
        was = [dict(ln) for ln in doc.get("lines") or []]
        self.written_in(doc.get("lines") or [])
        head = self.valued(door, doc, today) if new >= 3 else {}
        if not ags.changed(was, doc.get("lines") or []) and all(doc.get(k) == v for k, v in head.items() if v):
            return 0
        door.update(ags.REVIEW, name, {"lines": doc["lines"], "modified": doc["modified"], **head})   # refused if someone just saved it
        return 1

    def ordered(self, door, stores) -> dict:
        """{store: {item: units}} that customers have ordered from the store and not had yet: still on its shelf, and not the
        store's to send away. None where the site refuses the read (0.1.0 asked for no right to it)."""
        out: dict = {}
        try:
            for b in self.batched(lambda b: door.rows("Bin", ["item_code", "warehouse", "reserved_qty"],
                                                      [["warehouse", "in", b], ["reserved_qty", ">", 0]]), stores):
                out.setdefault(b["warehouse"], {})[b["item_code"]] = ags.num(b["reserved_qty"])
        except TenantError as e:
            if e.code not in REFUSED:
                raise
        return out

    def on_hand(self, door, store: str, lines: list) -> tuple:
        """({item: the store's stock now}, {item: what customers have ordered of it}) for the lines a draft is made for; the
        first is None where the site refuses the read."""
        try:
            rows = self.batched(lambda b: door.rows("Bin", ["item_code", "actual_qty", "reserved_qty"], [["warehouse", "=", store], ["item_code", "in", b]]),
                                [ln["item"] for ln in lines if ln.get("treatment") in (ags.TRANSFER, ags.WRITE_OFF)])
        except TenantError as e:
            if e.code not in REFUSED:
                raise
            return None, {}
        return ({b["item_code"]: ags.num(b.get("actual_qty")) for b in rows}, {b["item_code"]: max(0.0, ags.num(b.get("reserved_qty"))) for b in rows})

    def act_on(self, door, name: str, stores: dict, today: datetime.date, out: dict, new: bool) -> None:
        """One approved review: its actions, their to-dos and its drafts, each made once; then marked done. The stock may
        have been sold since the store proposed, so a draft is for no more than is there."""
        doc = door.doc(ags.REVIEW, name)
        s = stores.get(doc["store"]) or {}
        owner = s.get("reviewer") or ""
        # who approved it: the last to save it. At *Approved* the form is head office's, and this pass saves the review only once
        # its actions are all made
        by = str(doc.get("modified_by") or "") if new >= 4 else ""
        approver = by if by != doc.get("owner") else ""            # the app's own user, who made it, approves nothing
        have = {a.get("line"): a for a in door.rows(ags.ACTION, ["name", "line", "draft", "qty", "workflow_state"], [["review", "=", doc["name"]]])
                if a.get("workflow_state") != ags.A_CANCELLED}      # a review brought back and approved again: a cancelled step is decided anew
        going: dict = {}
        for a in self.acting(door, new, [["store", "=", doc["store"]], ["review", "!=", doc["name"]], ["treatment", "in", list(ags.GOES)]]) if new else []:
            if not a["gone"]:                  # the rest of a part move: another draft takes its share of the same stock
                ags.add(going, a["item"], ags.num(a.get("qty")))
        company = s.get("company") or doc.get("company") or ""
        late = ags.due_again(doc.get("lines") or [], today)
        stock, ordered = self.on_hand(door, doc["store"], doc.get("lines") or []) if new else (None, {})
        whole = dict(doc, lines=ags.parts([dict(ln) for ln in doc.get("lines") or []])) if new else doc
        wanted, gone = ags.actions_of(whole, owner, blanks=bool(new), day=f"{today.day} {today:%b %Y}", going=going, approver=approver,
                                      stock=stock, ordered=ordered)
        for a in wanted:                       # made on an earlier pass that did not finish: as it was made
            a["qty"] = ags.num((have.get(a["line"]) or a)["qty"])
            a["company"] = company
        made, none = [], set()
        for a in wanted:
            made.append(have.get(a["line"]) or door.insert(ags.ACTION, a))
            out["actions"] += a["line"] not in have
        for doctype, body, idx in ags.drafts_of(doc["store"], company, doc["name"], wanted, today.isoformat()):
            draft = next((made[i]["draft"] for i in idx if made[i].get("draft")), None)
            try:
                if not draft:
                    was = (door.rows(doctype, ["name"], [["remarks", "=", body["remarks"]], ["docstatus", "=", 0]], limit=1)
                           if any(wanted[i]["line"] in have for i in idx) else [])
                    draft = (was[0] if was else door.insert(doctype, body))["name"]
                    out["drafts"] += 1
                change = {"draft": draft}
            except TenantError as e:
                if e.code is None or e.code >= 500:    # no answer is no refusal: it may be made. The next pass looks for it
                    raise
                print(json.dumps({"draft_failed": doctype, "error": str(e), "kind": e.kind}), flush=True)
                change = None
                none.update(idx)
                out["failed"] += 1
            for i in idx:
                if not made[i].get("draft"):
                    door.update(ags.ACTION, made[i]["name"], change or {"note": ags.noted(
                        wanted[i]["note"], "No draft could be made: do it the usual way, then close its to-do.")})
        for i, a in enumerate(wanted):
            self.todo(door, ags.ACTION, made[i]["name"], a["action_owner"], a["act_by"], ags.subject(a, i not in none))
        lines = [dict(ln, note=f"{gone[ln['name']]} {ln.get('note') or ''}".strip()[:140]) if ln.get("name") in gone and ln["name"] not in have
                 else ln for ln in doc.get("lines") or []]
        head, blank = {}, False
        if new >= 3:                           # proposed or changed, and approved, within the quarter hour: written in and valued now
            blank = self.written_in(lines)
            if blank or not doc.get("currency") or any(ags.stale(ln) for ln in lines):
                head = self.valued(door, dict(doc, lines=lines), today)
        # dated the day it was approved: one a store sat on for weeks is among this week's decisions
        door.update(ags.REVIEW, doc["name"], {"actions_made": 1, "review_date": today.isoformat(), **head, **({"lines": lines, "modified": doc["modified"]} if gone or head or blank or late else {})})

    def unfill(self, door, name: str) -> None:
        """A review sent back: the quantities the app wrote in are 0 again, so a line given another treatment is worked out anew."""
        doc = door.doc(ags.REVIEW, name)
        lines = doc.get("lines") or []
        for i, ln in enumerate(lines):
            if ln.get("treatment") in ags.ACTIONABLE or [x["item"] for x in lines].count(ln["item"]) > 1:
                was, ln["qty"] = ln.get("qty"), 0
                now = [dict(x) for x in lines]
                if not any(x is now[i] for x in ags.parts(now)) or ags.filled(now[i])[1] != ags.num(was):
                    ln["qty"] = was                     # somebody typed it
        self.moved(door, ags.REVIEW, name, {"lines": lines, "modified": doc["modified"]})

    def sent_back(self, door, new: bool) -> int:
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
                    if new:
                        self.unfill(door, r["name"])
                    door.insert(TODO, {"allocated_to": user, "reference_type": ags.REVIEW, "reference_name": r["name"],
                                       "priority": "Medium", "description": f"Head office sent back the aged stock review "
                                                                           f"at {r['store']}: change it and propose it again"})
                    made += 1
        return made

    def finish(self, door, action: dict, how: str, new: bool) -> int:
        """The app's own *Done*. The step asks for a mark, so nobody else is offered it, and the site reads it from the record
        as it was last saved: the mark first, then the step. Where the retailer's own step comes first, the mark waits with
        the record, and the next passes only ask again."""
        if new and action.get("checked_move") != ags.DONE and not self.moved(
                door, ags.ACTION, action["name"], {"checked_move": ags.DONE, "done_note": how}):
            return 0
        return self.moved(door, ags.ACTION, action["name"], {"workflow_state": ags.A_DONE, "done_note": how, **({"finished_as": ags.DONE} if new else {})})

    def drafts_submitted(self, door, new: bool) -> int:
        """An action whose draft was submitted with its item on it is Done (the workflow's Done, which the app's role may
        take). One whose item was taken off, none being on the shelf, lets go of the draft and says so: its owner takes *Done*
        or *Cancel*."""
        acts = door.rows(ags.ACTION, ["name", "draft", "store", "item", "note"] + (["checked_move"] if new else []), self.unfinished(new) + [["draft", "is", "set"]])
        row = "`tabStock Entry Detail`"
        on = {}
        for d in self.batched(lambda b: door.rows("Stock Entry", ["name", f"{row}.s_warehouse as store", f"{row}.item_code as item"],
                                                  [["name", "in", b], ["docstatus", "=", 1]]), [a["draft"] for a in acts]):
            on.setdefault(d["name"], set()).add((d.get("store"), d.get("item")))
        done = 0
        for a in acts:
            if (a.get("store"), a.get("item")) in on.get(a["draft"], ()):
                done += self.finish(door, a, f"Stock Entry {a['draft']} submitted", new)
            elif a["draft"] in on:
                self.moved(door, ags.ACTION, a["name"], {"draft": None, "note": ags.noted(a.get("note"), (
                    f"Stock Entry {a['draft']} was submitted without this item: close its to-do if there is nothing left to do, or take Cancel."))})
        return done

    def closed_todos(self, door, new: bool) -> int:
        """An open action with no draft whose to-do its owner closed in Desk is Done (S66's close_findings); one with a
        draft is done when the draft is submitted, so the stock has moved."""
        acts = {a["name"]: a for a in door.rows(ags.ACTION, ["name"] + (["checked_move"] if new else []), self.unfinished(new) + [["draft", "is", "not set"]])}
        finished = {t["reference_name"] for t in self.batched(lambda b: door.rows(
            TODO, ["reference_name"], [["reference_type", "=", ags.ACTION], ["reference_name", "in", b],
                                       ["status", "=", "Closed"]]), acts)}
        return sum(self.finish(door, acts[name], "To-do closed by its owner", new) for name in sorted(finished))

    def dropped(self, door, new: int) -> int:
        """A cancelled action's item comes off its draft, so nobody sends it, and the action lets go of the draft, or the site
        would let nobody delete it. The app may not delete a stock entry, and an empty one cannot be saved: a draft with nothing
        else on it says that it is to be deleted. One submitted before the *Cancel* stands, and the action says so."""
        fields = ["name", "draft", "store", "item", "done_note"]
        acts = {a["name"]: a for of in [["workflow_state", "=", ags.A_CANCELLED]] + ([["finished_as", "=", ags.CANCELLED]] if new else [])
                for a in door.rows(ags.ACTION, fields, [of, ["draft", "is", "set"]])}
        by, stands, on, let_go, row = {}, {}, set(), 0, "`tabStock Entry Detail`"
        for a in acts.values():
            by.setdefault(a["draft"], []).append(a)
        for d in self.batched(lambda b: door.rows("Stock Entry", ["name", "docstatus", f"{row}.s_warehouse as store", f"{row}.item_code as item"],
                                                  [["name", "in", b]]), by):
            stands[d["name"]] = d.get("docstatus")
            on.add((d["name"], d.get("store"), d.get("item")))
        for draft, gone in by.items():
            if stands.get(draft) == 1:
                for a in gone:
                    if not a.get("done_note") and (draft, a["store"], a["item"]) in on:
                        self.moved(door, ags.ACTION, a["name"], {"done_note": f"Cancelled, but {draft} was submitted with this item: the stock has moved. To undo it, move the item back."})
            if stands.get(draft) != 0:
                continue
            said = self.take_off(door, draft, gone)
            for a in gone if said else []:
                let_go += self.moved(door, ags.ACTION, a["name"], {"draft": None, "done_note": said})
        return let_go

    @staticmethod
    def take_off(door, draft: str, gone: list) -> str:
        """These cancelled actions' items off their draft; what the actions then say. Blank: somebody saved the draft at that
        moment, so the next pass does it."""
        doc = door.doc("Stock Entry", draft)
        rows = doc.get("items") or []
        left = ags.taken_off(rows, gone)
        if not left:
            change = {"remarks": f"{ags.DELETE_IT}. {doc.get('remarks') or ''}".strip(), ags.field("note"): ags.DELETE_IT}
            said = f"Cancelled. Nothing else is on the draft {draft}: delete that draft."
        else:
            change, said = {"items": left}, f"Cancelled. Its item was taken off the draft {draft}."
        try:
            if len(left) < len(rows):
                door.update("Stock Entry", draft, {**change, "modified": doc["modified"]})
        except TenantError as e:
            if e.kind == "TimestampMismatchError":
                return ""
            if e.code not in REFUSED:
                raise
            said = f"Cancelled. Take this item off the draft {draft} before anyone submits it."
        return said

    def new_owner(self, door, new: int) -> int:
        """An open action follows its store's reviewer: a store that named someone new hands them its open actions and
        their to-dos (and the overdue e-mail). A transfer stays with whoever approved it."""
        stores = self.stores(door)
        moved = 0
        for a in door.rows(ags.ACTION, ["name", "store", "action_owner", "treatment"] + (["approved_by"] if new >= 4 else []), self.unfinished(new)):
            now = (stores.get(a.get("store")) or {}).get("reviewer") or ""
            if a.get("approved_by") and a.get("treatment") == ags.TRANSFER:
                continue
            if now and now != a.get("action_owner") and self.moved(door, ags.ACTION, a["name"], {"action_owner": now}):
                for t in door.rows(TODO, ["name"], [["reference_type", "=", ags.ACTION], ["reference_name", "=", a["name"]],
                                                    ["status", "=", "Open"]]):
                    door.update(TODO, t["name"], {"allocated_to": now})
                moved += 1
        return moved

    def lateness(self, door, today: datetime.date) -> int:
        """The tick *Late* on an open action the day after its date, and off again once the action is finished."""
        late = door.rows(ags.ACTION, ["name"], self.unfinished(True) + [["late", "=", 0], ["act_by", "is", "set"], ["act_by", "<", today.isoformat()]])
        over = [a for a in door.rows(ags.ACTION, ["name", "workflow_state", "finished_as"], [["late", "=", 1]])
                if a.get("finished_as") or a.get("workflow_state") in (ags.A_DONE, ags.A_CANCELLED)]
        for a in over:
            self.moved(door, ags.ACTION, a["name"], {"late": 0})
        return sum(self.moved(door, ags.ACTION, a["name"], {"late": 1}) for a in late)

    def still_open(self, door) -> None:
        """How many of its actions are still open, on each review whose actions are made: one a pass stopped half way with is left
        alone, since its last save still says who approved it."""
        count: dict = {}
        for a in door.rows(ags.ACTION, ["review"], self.unfinished(True)):
            ags.add(count, a.get("review"), 1)
        was = {r["name"]: r.get("open_actions") for r in door.rows(ags.REVIEW, ["name", "open_actions"], [["actions_made", "=", 1], ["open_actions", ">", 0]])
               + self.batched(lambda b: door.rows(ags.REVIEW, ["name", "open_actions"], [["name", "in", b], ["actions_made", "=", 1]]), count)}
        for name, n in was.items():
            if count.get(name, 0) != (n or 0):
                self.moved(door, ags.REVIEW, name, {"open_actions": count.get(name, 0)})

    def sold_since(self, door, today: datetime.date, stop: float, first: bool = False) -> int:
        """On each finished transfer, what the receiving store sold of the item since it arrived; on each finished markdown, what
        the store sold since. The review counts them all each night, the pass only those not counted yet (``first``). A site
        that is not updated has no place for it. A failure costs these figures alone."""
        try:
            return self.results(door, today, stop, first)
        except TenantError as e:
            if e.code != 417:
                print(json.dumps({"no_sold_since": str(e)}), flush=True)
            return 0

    def results(self, door, today: datetime.date, stop: float, first: bool) -> int:
        oldest = (today - datetime.timedelta(days=ags.MOST_DAYS + ags.SPARE_DAYS)).isoformat()
        acts = {a["name"]: a for done in (["workflow_state", "=", ags.A_DONE], ["finished_as", "=", ags.DONE]) for a in door.rows(
            ags.ACTION, ["name", "store", "item", "treatment", "qty", "to_store", "draft", "modified", "company", *ags.SINCE],
            [done, ["treatment", "in", list(ags.TOLD)], ["modified", ">=", oldest], *([["counted_from", "is", "not set"]] if first else [])])
            if not a.get("counted_from") or str(a["counted_from"]) >= oldest}
        came, by_store = self.arrived(door, {a["draft"] for a in acts.values() if a["treatment"] == ags.TRANSFER and a.get("draft")}), {}
        for a in acts.values():
            a["at"] = a.get("to_store") if a["treatment"] == ags.TRANSFER else a["store"]
            if a["treatment"] == ags.TRANSFER and a.get("draft"):       # from the ledger: a clerk may send fewer, or in two parts
                a["from"], a["units"] = came.get((a["draft"], a["item"], a["at"])) or ("", 0)
            else:                                                       # the first pass after it was finished: that is its last save
                a["from"], a["units"] = str(a.get("counted_from") or a["modified"]), ags.num(a.get("qty")) if a["treatment"] == ags.MARK_DOWN else None
            if a["from"]:
                by_store.setdefault(a["at"], []).append(a)
        sales: dict = {}
        for store, some in by_store.items():
            if time.monotonic() > stop:                                 # not read, so not written: the next night's
                for a in some:
                    del acts[a["name"]]
                continue
            since = min(a["from"] for a in some)
            for r in self.batched(lambda b, store=store, since=since: door.rows(
                    "Stock Ledger Entry", ["item_code", "posting_datetime", "sum(actual_qty) as moved"],
                    [["item_code", "in", b], ["warehouse", "=", store], ["posting_datetime", ">=", since], ["voucher_type", "in", ags.SALES],
                     ["is_cancelled", "=", 0]], group_by="item_code, posting_datetime"), {a["item"] for a in some}):
                sales.setdefault((store, r["item_code"]), []).append(r)

        of = {w["name"]: w.get("company") for w in self.batched(lambda b: door.rows(      # an action made before it carried one
            "Warehouse", ["name", "company"], [["name", "in", b]]), {a["store"] for a in acts.values() if not a.get("company")})}

        def write(a, change):
            return lambda: self.moved(door, ags.ACTION, a["name"], change) if time.monotonic() < stop else 0
        writes = []
        for a in acts.values():
            sold = ags.sold_after(sales.get((a["at"], a["item"])) or [], a["from"]) if a["from"] else 0
            now = {"counted_from": a["from"] or None, "sold_since": sold, "since_then": ags.since_then(a["treatment"], a["units"], sold, a["from"], today)}
            if of.get(a["store"]) and not a.get("company"):
                now["company"] = of[a["store"]]
            if (str(a.get("counted_from") or ""), ags.num(a.get("sold_since")), a.get("since_then")) != (a["from"], sold, now["since_then"]) or "company" in now:
                writes.append(write(a, now))
        return sum(self.together(writes)) if writes else 0

    def arrived(self, door, drafts: set) -> dict:
        """{(draft, item, store): (when its first unit arrived, how many have)}, from the stock ledger. A draft sent through a transit
        warehouse arrives with the entries that receive it, in one part or several; one that a clerk canceled and amended, with its amendment."""
        of: dict = {}
        for link in ("amended_from", "outgoing_stock_entry"):
            of.update({r["name"]: of.get(r[link], r[link]) for r in self.batched(lambda b, link=link: door.rows(
                "Stock Entry", ["name", link], [[link, "in", b], ["docstatus", "=", 1]]), drafts | set(of))})
        came: dict = {}
        for r in self.batched(lambda b: door.rows(
                "Stock Ledger Entry", ["voucher_no", "item_code", "warehouse", "min(posting_datetime) as first_on", "sum(actual_qty) as moved"],
                [["voucher_no", "in", b], ["voucher_type", "=", "Stock Entry"], ["actual_qty", ">", 0], ["is_cancelled", "=", 0]],
                group_by="voucher_no, item_code, warehouse"), drafts | set(of)):
            key = (of.get(r["voucher_no"], r["voucher_no"]), r["item_code"], r["warehouse"])
            was, units = came.get(key) or (str(r["first_on"]), 0)
            came[key] = (min(was, str(r["first_on"])), round(units + ags.num(r["moved"]), ags.ROUND))
        return came

    def close_todos(self, door, new: bool) -> int:
        """The app's open to-dos whose action is finished, or whose review was proposed, are closed."""
        closed = 0
        for doctype, still in ((ags.ACTION, self.unfinished(new)), (ags.REVIEW, [["workflow_state", "in", [ags.R_DRAFT, ags.R_SENT_BACK]]])):
            todos = door.rows(TODO, ["name", "reference_name"], [["reference_type", "=", doctype], ["status", "=", "Open"]])
            live = {r["name"] for r in self.batched(lambda b, doctype=doctype, still=still: door.rows(
                doctype, ["name"], [["name", "in", b], *still]), [t["reference_name"] for t in todos])}
            for t in todos:
                if t.get("reference_name") not in live:      # refused: its record went with an earlier install of the app
                    closed += self.moved(door, TODO, t["name"], {"status": "Closed"})
        return closed

    def pass_all(self, seconds: float = 900, job: str = "pass", by_hand: bool = False) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once). Those with
        work to do share the run's time: for ``review``, the ones whose clock stands at the hour."""
        out, doors = {}, {}
        end = time.monotonic() + max(0.0, seconds - 30)
        claimed = function.Claimed(self.store, seconds, kind=job) if self.app else None

        def free(site):
            if claimed:
                claimed.release(site)

        for site in (claimed.sites() if claimed else [self.site]):
            try:
                doors[site] = self.door(site, claimed)
            except TenantError as e:
                out[site] = {"error": str(e)}
            if not doors.get(site):
                out.setdefault(site, {"state": "not_set_up"})
                free(site)
        due = [s for s in doors if doors[s]]
        if job == "review" and not by_hand and due:
            hours = self.together([lambda s=s: self.local(doors[s]).hour for s in due])
            for site in [s for s, h in zip(due, hours) if h != ags.REVIEW_HOUR]:
                out[site] = {"state": "not_the_hour"}
                due.remove(site)
                free(site)
        for i, site in enumerate(due):
            left = (end - time.monotonic()) / (len(due) - i)     # each an equal share of what is left
            try:
                out[site] = self.review_site(doors[site], left, now=True) if job == "review" else self.pass_site(doors[site], left)
            except TenantError as e:
                out[site] = {"error": str(e)}
            finally:
                free(site)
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
