#!/usr/bin/env python3
"""S94 — *Assortment planning*: the service that works a range change out, and carries it into reorder levels once it is
approved (standard library only).

    POST /rng/send      *Send for approval* on a range change: its lines are checked, and the change is worked out from the
                        retailer's own report *Reorder Levels by Store* (one run for each store, READERS at once). What each
                        store will get is written on its *Store range notice*, and the change goes to its approver. A change
                        for more than a few stores, or one the site is slow to read for, is worked out by the next pass.
    POST /rng/sales     *Read sales* on a store cluster: each store's sales of the category, as a week's sales.
    POST /rng/order     *Draft the order* on a notice: iVendNext's own draft of what the store's levels call for.
    POST /rng/start · /rng/sizes    *Start the levels now* on a change or a notice, *Read the sizes* on a size curve (orders.py)
    POST /rng/open      *Open the range plan* on a cluster or a change: Desk opens the page.
    /rng/plan/ · /rng/look/ · /rng/api/…    the page *Range plan* and its calls (page.py)
    /rng/deliver/       the page *Send to stores*: a delivery split among the stores, and its draft transfers (deliveries.py)
    /rng/week/                    the page *Last week*: how each category and store did, beside last year and the plan (trading.py)
    /rng/otb/ · /rng/otb-look/    the page *Open to buy*: a budget for each category and month, and what is left of it (budgets.py)
    a schedule ``pass`` (every 5 minutes): works out what was sent; an approved change is written into the range; each level
                        starts and each ordering stops on its day, through the report's own writer (``set_reorder_levels``),
                        and only what is read back counts as done; first orders are drafted, never submitted, and followed until
                        their goods arrive (orders.py); a canceled change gives the range back; a store that
                        joined or left a cluster gets a change drafted for it.
    GET  /health        200 {"ok": 1}
    POST /ivendnext/connect · /ivendnext/disconnect   many retailers: the app template's handshake (shops.py)

Every read and write is made as the app's own integration user. It works out no reorder quantity, submits no request and keeps
nothing between passes: what is still to do is read from the retailer's records each time.

ONE RETAILER (env or an env file):
    IVN_SHOP_URL, IVN_SHOP_KEY ("<api key>:<api secret>" of the integration user), and the twelve secrets handed back at
    install: IVN_SEND_SECRET, IVN_SALES_SECRET, IVN_ORDER_SECRET, IVN_OPEN_SECRET, IVN_START_SECRET, IVN_SIZES_SECRET,
    IVN_PLAN_SECRET, IVN_LOOK_SECRET, IVN_DELIVER_SECRET, IVN_OTB_SECRET, IVN_OTB_LOOK_SECRET, IVN_WEEK_SECRET
MANY RETAILERS (the app template's handshake, tools/app_template/service/shops.py; guide chapter 1a):
    IVN_LIBRARY_APP    the App library's id (ivendnext_rng), with IVN_SHOPS_TABLE (CitiXsys hosting) or IVN_SHOPS_FILE.
RNG_PREFIX (default PP RNG; IVENDNEXT RNG for the library's app)

    python3 service/app.py --pass service/.env.local     # one pass, as the hosting's schedule runs it
    python3 service/app.py service/.env.local            # the web server
On CitiXsys hosting it runs as a FUNCTION with a schedule (app.json "runs": "function"; ``lambda_handler`` below).

The door (``Tenant``) is ``retailer.py``'s, the page's own calls are ``page.py``'s, first orders are ``orders.py``'s, goods sent
out ``deliveries.py``'s, open to buy ``budgets.py``'s, the week ``trading.py``'s. The press is S93's
(``samples/s93_sales_vs_last_year/service/app.py``), kit ``main`` ``b658b396``: a defect here is a defect there — report it
on the Partner Programme's board.
"""

from __future__ import annotations

import base64
import datetime
import gzip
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
import buy  # noqa: E402
import rng  # noqa: E402
from orders import MR, FirstOrders, Wrong  # noqa: E402
from buyview import BuyView  # noqa: E402
from page import PAGES, VERBS, RangePlan  # noqa: E402
from deliveries import SendToStores  # noqa: E402
from budgets import OpenToBuy  # noqa: E402
from making import MakeBudget  # noqa: E402
from trading import TradingWeeks  # noqa: E402
from worth import Worth  # noqa: E402
from retailer import PRESS_S, DRAFTER, ITEM_FIELDS, REPORT_S, WRITER, Changed, Late, Site, Tenant, TenantError, by_names, child, tenant_of, together  # noqa: E402, F401

FEW, SMALL = 6, 5_000                # a change for this many stores, and pairs of a store and a size, is worked out while the planner waits
ITEMS = 200                          # items in one call to the report's writer: its own limit
SPARE_S = 60                         # kept at the end of a pass, for what was read to be written
CHANGE_S = 780                       # the longest one change may take to work out
PAIRS_MAX = 150_000                  # pairs of store and size in one change: 149,500 took 440 MB, the stand-in retailer in it, of the function's 512
DUE = 20_000                         # pairs read at once on the day they are due
KEEP_DAYS = 400                      # how long the notices of a finished change stay
PAIR = ["item", "ranged_item", "color", "does", "day", "range_from", "level", "qty", "most", "has_most", "request_type", "result", "why", "had_row", "was_level", "was_qty", "was_most", "tried_on", "style", "already", "request"]
ROUTES = {"/rng/send": "send", "/rng/sales": "sales", "/rng/order": "order", "/rng/open": "open", "/rng/start": "start", "/rng/sizes": "sizes"}

NOT_SET_UP = "The app has no key to this site yet. In the App library open Assortment planning and press Connect again."
REFUSED = "iVendNext refused the app's user. In the App library open Assortment planning and press Connect again."
SLOW = "iVendNext did not answer in time. Try again in a minute."
NOT_SENT = "It is worked out, but this site's workflow no longer lets the app send it. Ask your administrator to look at the step Send for approval."
LATER = "It is being worked out from the sales of {}. It goes to its approver by itself, usually within ten minutes. You can close this."


class Service(RangePlan, BuyView, SendToStores, OpenToBuy, MakeBudget, TradingWeeks, Worth, FirstOrders):
    def __init__(self, conf: dict, tenant=None, store=None, tenants=tenant_of, now=time.time):
        self.app = oneshop.value(conf, oneshop.MANY)
        prefix = (conf.get("RNG_PREFIX") or "").strip()
        if self.app and not prefix:      # the library's record types are not the sample's: every read would 404
            raise SystemExit("IVN_LIBRARY_APP is set but RNG_PREFIX is not (IVENDNEXT RNG for the App library's app)")
        rng.use_prefix(prefix or "PP RNG")
        self.tenants, self.now, self.kept, self.looked = tenants, now, {}, {}      # kept: open to buy's last readings, for the budgets typed after them; looked: which stores sold a week, for the next press
        if self.app:                                    # many retailers: each connects itself
            self.store = store or shops.open_store(conf)
        else:                                           # one retailer, from the settings
            one = oneshop.settings(conf, ["IVN_SHOP_URL", "IVN_SHOP_KEY", "IVN_SEND_SECRET", "IVN_SALES_SECRET", "IVN_ORDER_SECRET", "IVN_OPEN_SECRET", "IVN_START_SECRET", "IVN_SIZES_SECRET", "IVN_PLAN_SECRET", "IVN_LOOK_SECRET", "IVN_DELIVER_SECRET", "IVN_OTB_SECRET", "IVN_OTB_LOOK_SECRET", "IVN_WEEK_SECRET"])
            self.site = (urllib.parse.urlsplit(one["IVN_SHOP_URL"]).netloc or "").lower()
            self.secrets = {k: one[f"IVN_{k.upper()}_SECRET"] for k in (*ROUTES.values(), *PAGES.values())}
            self.tenant = tenant or tenant_of(one["IVN_SHOP_URL"], one["IVN_SHOP_KEY"])

    def page_sites(self) -> list:
        return self.store.sites() if self.app else [self.site]

    def retailer(self, site, key: str = "", store=None) -> tuple[list, object | None]:
        """(the secrets a press on ``key`` may be signed with, the retailer's door: None until it handed over a key)."""
        if not self.app:
            return ([self.secrets[key].encode()] if key else [], self.tenant) if site == self.site else ([], None)
        site = shops.site_of(site)
        record = (store or self.store).get(site) if site else None
        users = sorted(k for k in (record or {}).get("secrets") or {} if k.startswith("user:"))
        return shops.secrets_for(record, f"{self.app}:sub:{key}") if key else [], self.tenants(record["url"], record["secrets"][users[0]]) if record and users else None

    # ---- a change is sent ------------------------------------------------------------------------------------------------

    @staticmethod
    def lines(door, change: str) -> list:
        """The change's lines. A line that names a store is about that store alone: a cluster beside it counts only where the app
        put it there, for a store that joined the cluster or left it."""
        fields = ["name", "item", "color", "cluster", "store", "does", "from_date", "stop_on", "last_day", "similar_item", "similar_color", "moved", "filled", "sizes", "modified",
                  "first_order", "a_store_gets", "in_packs", "pack_size", "by_size", "for_warehouse", "filled_from", "size_curve", "level_too", "share_total", "share_rule", "rule_filled", *buy.OF_A_RULE]
        rows = sorted(door.rows(rng.LINE, fields, [["range_change", "=", change]], order_by="creation asc, name asc"), key=lambda x: bool(x.get("color")))      # a style before its colors: *take it out, keep Slate* reads the same in either order
        for x in rows:
            if x.get("store") and not rng.num(x.get("moved")):
                x["cluster"] = ""
        return rows

    def send(self, door, name: str, user: str, within: float = PRESS_S) -> tuple[str, str]:
        """The planner's press. The change waits for its approver once it is worked out: ``within`` the seconds she waits, or by the
        next pass."""
        start, doc = time.monotonic(), door.doc(rng.CHANGE, name)
        state = rng.text(doc.get("workflow_state"))
        if state != rng.DRAFT:
            if state == rng.REJECTED:
                return "It was rejected. Take Edit and send again, under Actions, first.", "warning"
            return f"It stands at {state.replace(rng.PREFIX + ' ', '')}, so it was sent already. To change it, take the step under Actions that brings it back to Draft.", "warning"
        if rng.num(doc.get("asked")):
            return LATER.format("its stores"), "info"
        site, lines = Site(door, self.now()), self.lines(door, name)
        if not lines:
            return "It has no lines yet. Press + beside Range change line: an item, a cluster or a store, and what to do.", "warning"
        items = site.items(self.named(site, lines))
        wrong = self.wrong(doc, lines, items, site)
        if wrong:
            return self.put_right(door, name, wrong)
        stores = {s for x in lines for s in rng.scope(x, site.clusters)}
        size, noted = self.size_of(lines, items, site), self.noted(doc, lines)
        if too_many := self.too_many(doc, lines, items, site):
            return too_many, "warning"
        # from here a pass that looks in leaves it alone: its notices are being written
        doc = {**doc, **door.update(rng.CHANGE, name, {"asked_by": user, "needs_look": "", "progress": f"Being worked out from the sales of {rng.many(len(stores), 'store')}"})}
        if (noted or len(stores) <= FEW * within / PRESS_S and size <= SMALL) and time.monotonic() - start < within / 2:
            try:
                # Desk waits ten seconds: a site that takes more than half of the press to read would take the rest and more to write
                return self.work_out(door, site, doc, lines, items, start + within, start + within / 2 if within <= PRESS_S else None)
            except Late:
                pass
        door.update(rng.CHANGE, name, {"asked": 1})
        return LATER.format(rng.many(len(stores), "store")), "info"

    @staticmethod
    def size_of(lines: list, items: rng.Items, site: Site) -> int:
        return sum(len(rng.scope(x, site.clusters)) * len(items.opened(x["item"], x.get("color") or "")) for x in lines)

    def too_many(self, doc: dict, lines: list, items: rng.Items, site: Site) -> str:
        size = self.size_of(lines, items, site)
        return f"It is about {size:,} pairs of a store and a size, too many for one change. Send it for fewer clusters or fewer items at a time." if size > PAIRS_MAX and not self.noted(doc, lines) else ""

    @staticmethod
    def wrong(doc: dict, lines: list, items: rng.Items, site: Site) -> list:
        """What must be put right before anything is read: the range's own lines, then the first orders on them."""
        return rng.problems(lines, items, site.clusters, site.stores, site.today) or buy.problems(lines, items, site.clusters, site.stores, {}, bool(rng.num(doc.get("starting_range"))), site.today)

    @staticmethod
    def put_right(door, name: str, wrong: list) -> tuple[str, str]:
        door.update(rng.CHANGE, name, {"asked": 0, "progress": "", "needs_look": "\n".join(wrong[:50])})
        return f"Put {rng.many(len(wrong), 'line')} right first. " + " ".join(wrong[:3]) + (" The rest are under Needs a look." if len(wrong) > 3 else ""), "warning"

    @staticmethod
    def noted(doc: dict, lines: list) -> bool:
        """A starting range the page made: each line has its figures from the reading the planner saw, so no sales are read. One
        that was changed in Desk since, to another item or cluster, has lost them."""
        return bool(rng.num(doc.get("starting_range"))) and all(json.loads(x.get("filled") or "{}").get("noted") == rng.key_of(x["item"], x.get("cluster"), x.get("store")) for x in lines)

    @staticmethod
    def named(site: Site, lines: list) -> set:
        """The items these lines are about, with those they start like: for a store that follows its cluster again, what the cluster's own
        lines start like."""
        back = {x["item"] for x in lines if x["does"] == rng.FOLLOW}
        return {x["item"] for x in lines} | {x["similar_item"] for x in lines if x.get("similar_item")} | {x["similar_item"] for x in (site.book(back).lines.values() if back else ()) if x.get("similar_item") and not x.get("store")}

    @staticmethod
    def follows(site: Site, lines: list) -> dict:
        """{a line that has a store follow its cluster again: what those clusters have there now}: compared again at the approval."""
        back = [x for x in lines if x["does"] == rng.FOLLOW]
        book = site.book({x["item"] for x in back}) if back else None
        return {x["name"]: sorted([c, rng.fold(y.get("color")), str(y.get("from_date") or "")[:10], str(y.get("stop_on") or "")[:10], str(y.get("to_date") or "")[:10], int(book.live(y, site.today))]
                                  for y in book.lines.values() if y["item"] == x["item"] and (c := y.get("cluster")) in book.member.get(x["store"], ())) for x in back}

    @staticmethod
    def prepared(site: Site, doc: dict, lines: list, items: rng.Items) -> tuple[list, dict]:
        """The lines ready to be worked out: their days filled in, their colors as the item spells them. And {a line's name: the days a
        person gave}."""
        for x in lines:                                      # a day this app filled in before, and nobody changed since
            for k, v in json.loads(x.get("filled") or "{}").items():
                if str(x.get(k) or "") == v:
                    x[k] = None
            x["start_levels"] = doc.get("start_levels", 1)
            x["color"] = items.colors(x["item"]).get(rng.fold(x.get("color")), "")
            if x.get("similar_color"):
                x["similar_color"] = items.colors(x["similar_item"]).get(rng.fold(x["similar_color"]), x["similar_color"]) if x.get("similar_item") else ""
        typed = {x["name"]: {k for k in ("from_date", "stop_on") if x.get(k)} for x in lines}

        def lead(item):                                      # the longest its supplier takes for any of its sizes
            return max((int(rng.num((items.row.get(z) or {}).get("lead_time_days"))) for z in items.opened(item)), default=0) or site.usual
        return [rng.dated(x, site.today, lead(x["item"]), site.lasts) for x in lines], typed

    def work_out(self, door, site: Site, doc: dict, lines: list, items: rng.Items, end: float, read_by: float | None = None) -> tuple[str, str]:
        """The change opened into pairs, each store's notice written, and the change sent to its approver. ``read_by``: what is not read by then is left to the pass."""
        name, read = doc["name"], {(x["name"], x["modified"]) for x in lines}
        try:
            r = self.reckoned(door, site, doc, lines, items, read_by or end, lambda k, of: door.update(rng.CHANGE, name, {"progress": f"Reading sales: {k} of {rng.many(of, 'store')}"}))
        except Wrong as e:
            return self.put_right(door, name, e.lines)
        lines, typed, first, last, report, held, plan, first_, options = r
        start, noted = plan is None, self.noted(doc, lines)
        if first_ and first_.wrong:                          # a total its least and most do not let it share out
            return self.put_right(door, name, list(first_.wrong.values()))
        if time.monotonic() >= (read_by or end):
            raise Late
        if {(x["name"], x["modified"]) for x in self.lines(door, name)} != read:
            raise Changed
        self.drop_notices(door, name)
        body, look = [], self.to_look_at(doc, lines, items, plan, options, rng.text(doc.get("asked_by")))
        for x in [] if noted else lines:
            figs, days = rng.shown(x["item"], rng.scope(x, site.clusters), items, report, first, last, x["color"]), {k: x[k].isoformat() if x[k] else None for k in ("from_date", "stop_on", "last_day")}
            auto = {k: days[k] for k in ("from_date", "stop_on") if days[k] and k not in typed[x["name"]]}
            row = {"name": x["name"], "cluster": x.get("cluster") or None, "color": x["color"], **days, "filled": json.dumps(auto), "stores": len(rng.scope(x, site.clusters)), "sizes": json.dumps(items.opened(x["item"], x["color"])), "size_curve": x.get("curve") or x.get("size_curve") or None, **x.get("by_rule", {}), **figs,
                   **({"a_store_gets": gets} if buy.asks(x) and not buy.by_share(x) and (gets := buy.one_store(x)[0]) != rng.num(x.get("a_store_gets")) else {})}      # sizes typed for a store say its quantity
            if plan:
                y = plan.of_line[x["name"]]
                row.update({k: y[k] for k in ("with_level", "without_level", "level_least", "level_most", "qty_least", "qty_most", "on_order")}, what_happens="\n".join([y["words"], *y["look"], *rng.not_bought(plan, [x])]),
                           **({"in_stock": y["in_stock"]} if x["does"] == rng.OUT else {}))
            else:
                row["what_happens"] = "The starting range: no level starts and none stops."
            body.append(row)
        if lost := door.update_many(rng.LINE, body):
            raise TenantError(f"{len(lost)} lines of {name} could not be saved", 417)
        if plan:
            self.write_notices(door, site, doc, plan, items, held, end - 2 if read_by else None)
        drafts = first_.change(plan) if first_ else {"first_orders": "", "submit_by": None, "to_draft": 0}
        budget = self.against_budget(door, site, name, end) if drafts["to_draft"] else {"against_budget": "", "budget_on": ""}      # its notices say what it buys
        days = rng.first_days(plan)
        door.update(rng.CHANGE, name, {
            "sales_from": first.isoformat(), "sales_to": last.isoformat(), "totals": rng.totals(lines, site.clusters, options),
            "starts_on": days[rng.JOIN], "stops_on": days[rng.LEAVE], "clusters_then": json.dumps({"lines": len(lines), "follows": self.follows(site, lines), "stores": {c: sorted(site.clusters[c]) for c in {x["cluster"] for x in lines if x.get("cluster")}}}),
            **drafts, **budget, "first_look": "",
            "needs_look": rng.first_of(rng.worst_first(look)), "what_it_does": rng.change_words(plan, lines) if plan else "",
            "how_ordered": "The starting range: no level starts, none stops, and no store gets a notice." if start else rng.how_ordered(site.submits, site.drafts)})
        if {(x["name"], x["item"], x["does"]) for x in self.lines(door, name)} != {(x["name"], x["item"], x["does"]) for x in lines}:
            raise Changed                                    # one was added or taken out while the notices were written
        sent = True
        try:
            door.call("apply_workflow", doc=json.dumps({"doctype": rng.CHANGE, "name": name}), action=rng.SEND)
        except TenantError as e:
            if e.code is None:
                raise
            sent = False
        door.update(rng.CHANGE, name, {"asked": 0, "progress": "", **({} if sent else {"needs_look": rng.first_of([NOT_SENT, *look])})})
        if not sent:
            return NOT_SENT, "warning"
        need = len(dict.fromkeys(look))
        return "Worked out and sent for approval." + (f" {rng.many(need, 'thing')} {'needs' if need == 1 else 'need'} a look: read {'it' if need == 1 else 'them'} on the change." if need else ""), "warning" if need else "success"

    def reckoned(self, door, site: Site, doc: dict, lines: list, items: rng.Items, read_by: float, told=None, page=None) -> tuple:
        """What a change comes to, with nothing written: (its lines ready, the days a person gave, the first and the last day of the sales, the stores' report, what is held, the plan, its first
        orders, the clusters' options); no plan for a starting range, which writes down what the stores already sell. ``Wrong``: a line to be put right first. ``page``: for the planner who looks before she
        sends: ``page(stores, codes)`` gives the sales as her page read them, or None where it has not; a size curve is not made for it."""
        today = site.today
        last = rng.day(doc.get("sales_to")) or today - datetime.timedelta(days=1)
        first = rng.day(doc.get("sales_from")) or last - datetime.timedelta(days=rng.DAYS - 1)
        last = max(first, min(last, today - datetime.timedelta(days=1)))
        lines, typed = self.prepared(site, doc, lines, items)
        codes = {z for i in self.named(site, lines) for z in (i, *items.opened(i))}
        book, start = site.book({x["item"] for x in lines}), bool(rng.num(doc.get("starting_range")))
        stores = {s for x in lines for s in rng.scope(x, site.clusters)}
        for x in lines:                                      # a new item may start from the other stores of the group
            if x["does"] != rng.OUT:
                stores |= site.clusters.get(x.get("cluster") or "", set()).union(*(site.clusters[c] for c in book.member.get(x.get("store") or "", ())))
        stores &= set(site.stores)
        group = site.group_of({items.row[i].get("item_group") for i in codes if i in items.row})
        leaving = {z for x in lines if x["does"] != rng.ADD for z in items.opened(x["item"])}
        held, levels, orders = ({}, {}, {}) if start else together([lambda: site.held(codes), lambda: site.levels(codes), lambda: site.orders(leaving, stores)])
        report = {} if self.noted(doc, lines) else (page and page(stores, codes, first, last)) or site.sold(stores, group, first, last, codes, read_by, (lambda k: told(k, len(stores))) if told and len(stores) > FEW else None)
        wrong: dict = {}
        first_ = None if start else self.first_basis(door, site, doc, lines, items, report, first, last, set(), wrong) if page else self.first_basis(door, site, doc, lines, items, report, first, last)
        plan = None if start else rng.Plan(lines, items, site.clusters, site.stores, book, report, held, today, site.usual, levels, orders, last, site.mostly, first_)
        if wrong or page and first_ and first_.wrong:
            raise Wrong([f"{k}: {w}" for k, w in wrong.items()] + (list(first_.wrong.values()) if first_ else []))
        return lines, typed, first, last, report, held, plan, first_, site.options(lines)

    @staticmethod
    def to_look_at(doc: dict, lines: list, items: rng.Items, plan: rng.Plan | None, options: dict, who: str = "") -> list:
        """What a person should read before the yes: ``who`` planned it, for those who did not."""
        look = buy.not_asked(lines, items) + rng.over(options)
        return rng.not_bought(plan, lines, who) + look + [w for x in lines for w in plan.of_line[x["name"]]["look"]] if plan else look

    @staticmethod
    def drop_notices(door, change: str) -> None:
        """The notices of an earlier working out, which nobody approved."""
        old = door.rows(rng.NOTICE, ["name"], [["range_change", "=", change], ["status", "=", rng.PROPOSED]])
        for r in old:
            door.delete(rng.NOTICE, r["name"])

    @staticmethod
    def write_notices(door, site: Site, doc: dict, plan: rng.Plan, items: rng.Items, held: dict, write_by: float | None = None) -> None:
        """One after the other: a site makes two of one record type at once wait for each other (measured: a deadlock). ``write_by``: those of a press not written by then are left to the pass, which writes them all again."""
        for store, pairs in sorted(plan.pairs.items()):
            words, cut = rng.notice_words(pairs, items, held, store), rng.parts(pairs, items)
            for i, part in enumerate(cut, start=1):
                if write_by and time.monotonic() >= write_by:
                    raise Late
                door.insert(rng.NOTICE, {"store": store, "range_change": doc["name"], "change_title": doc.get("change_title"), "status": rng.PROPOSED, "part": i, "parts": len(cut),
                             "store_email": (site.stores.get(store) or {}).get("email_id") or "", **(words if i == 1 else {"summary": "", "joins": 0, "leaves": 0}),
                             "lines": [{"item": p["item"], "ranged_item": p["ranged_item"], "does": p["does"], "day": p["day"], "range_from": p.get("range_from"),
                                        **{k: p[k] or None if k in ("first_by", "first_submit", "first_from") else p[k] for k in ("color", "size", "level", "qty", "most", "has_most", "request_type", "starts_like", "result", "why", "had_row", "was_level", "was_qty", "was_most", "style", "already", *rng.NO_FIRST)}} for p in part]})

    # ---- the pass --------------------------------------------------------------------------------------------------------

    def pass_site(self, door, seconds: float = 900) -> dict:
        """Everything a retailer has waiting, each piece on its own: one that fails is tried again by the next pass."""
        end, out = time.monotonic() + seconds, {}
        site = Site(door, self.now())
        for job in (self.taken_back, self.canceled, self.approved, self.follow_first, self.draft_first, self.carry_out, self.canceled_out, self.send_out, self.follow_out, self.past, self.moved_stores, self.read_asked, self.read_curves, self.work_asked, self.follow_moved, self.keep_budgets, self.keep_weeks, self.keep_worth, self.old_notices, self.old_readings, self.old_allocations):
            if time.monotonic() > end - SPARE_S:
                out["later"] = job.__name__
                break
            try:
                if done := job(door, site, end - SPARE_S):
                    out[job.__name__] = done
            except (TenantError, Late) as e:
                out[job.__name__] = f"{type(e).__name__} {e}"[:200]
        return out

    def work_asked(self, door, site: Site, end: float) -> int:
        """The changes sent and not yet worked out, the oldest first."""
        count = 0
        for r in door.rows(rng.CHANGE, ["name"], [["progress", "is", "set"], ["workflow_state", "!=", rng.DRAFT]]):      # sent, and cut off before this was cleared
            door.update(rng.CHANGE, r["name"], {"asked": 0, "progress": ""})
        for r in door.rows(rng.CHANGE, ["name"], [["asked", "=", 1], ["workflow_state", "=", rng.DRAFT]], order_by="modified asc"):
            left = end - time.monotonic()
            doc, lines = door.doc(rng.CHANGE, r["name"]), self.lines(door, r["name"])
            items = site.items(self.named(site, lines))
            wrong = self.wrong(doc, lines, items, site) if lines else ["It has no lines."]
            try:
                if wrong:
                    door.update(rng.CHANGE, r["name"], {"asked": 0, "progress": "", "needs_look": "\n".join(wrong[:50])})
                else:
                    self.work_out(door, site, doc, lines, items, time.monotonic() + min(left, CHANGE_S))
                    count += 1
            except Changed:                                  # it is still asked for: the next pass reads the new line
                continue
            except Late:
                if left < CHANGE_S:
                    break                                    # the next pass starts with it, with all the time one may take
                door.update(rng.CHANGE, r["name"], {"asked": 0, "progress": "", "needs_look": "The sales of so many stores could not be read in one go. Send it for fewer clusters at a time."})
            except TenantError as e:
                if e.code is None or e.code >= 500:
                    raise
                door.update(rng.CHANGE, r["name"], {"asked": 0, "progress": "", "needs_look": f"It could not be worked out: {e.words or e}"})
        return count

    def taken_back(self, door, site: Site, end: float) -> int:
        """A change taken back or rejected: its stores' notices go."""
        waiting = {}
        for r in door.rows(rng.NOTICE, ["name", "range_change"], [["status", "=", rng.PROPOSED]]):
            waiting.setdefault(r["range_change"], []).append(r["name"])
        back = by_names(lambda b: door.rows(rng.CHANGE, ["name"], [["name", "in", b], ["workflow_state", "in", [rng.DRAFT, rng.REJECTED]], ["asked", "=", 0], ["progress", "is", "not set"]]), waiting)
        for x in [x for r in back for x in waiting[r["name"]]]:
            door.delete(rng.NOTICE, x)
        if back:
            self.others_again(door)
        return len(back)

    def approved(self, door, site: Site, end: float) -> int:
        """Each approved change, whatever step of the retailer's own it stands at since: the range is written, then its
        notices go to the stores."""
        todo = door.rows(rng.CHANGE, ["name", "starting_range", "needs_look", "clusters_then"], [["decided", "=", rng.YES], ["approved_on", "is", "not set"]], order_by="modified asc")
        for r in todo:
            lines, start, then = self.lines(door, r["name"]), bool(rng.num(r.get("starting_range"))), json.loads(r.get("clusters_then") or "{}")
            once_more = self.followed_since(door, site, lines, then.get("follows") or {})      # before this change's own lines are in the range
            self.write_range(door, site, r["name"], lines)
            # one at a time: a notice of 1,000 lines is saved whole, and one already told is not read again
            for x in door.rows(rng.NOTICE, ["name", "store", "joins", "leaves", "part"], [["range_change", "=", r["name"]], ["status", "=", rng.PROPOSED]]):
                if time.monotonic() > end:
                    raise Late
                told = rng.num(x.get("joins")) or rng.num(x.get("leaves"))      # nothing a store would see: no e-mail
                door.update(rng.NOTICE, x["name"], {"status": rng.ON, "store_email": ((site.stores.get(x["store"]) or {}).get("email_id") or "") if told or x["part"] != 1 else ""})
            if not start:
                self.joined_since(door, site, lines, then.get("stores") or {})
            words = {"carried_out": 1, "how_far": "Carried out: the starting range is written down."} if start else {}
            if once_more:
                words["needs_look"] = "\n".join(x for x in (once_more, r.get("needs_look")) if x)
            if (gone := then.get("lines", 0) - len(lines)) > 0:       # Desk lets a planner delete a line of a change that was sent
                words["needs_look"] = "\n".join(x for x in (f"{rng.many(gone, 'line')} deleted after it was sent: nothing happens for {'it' if gone == 1 else 'them'}, whatever a store's notice says.", words.get("needs_look") or r.get("needs_look")) if x)
            door.update(rng.CHANGE, r["name"], {"approved_on": site.today.isoformat(), **words})
        return len(todo)

    def followed_since(self, door, site: Site, lines: list, then: dict) -> str:
        """A store was to follow its cluster again, and what the cluster has changed while that waited for its approver: this change's
        levels and stops are of before. The same is drafted once more, on the range as it stands now."""
        now, late = self.follows(site, lines), {}
        for x in lines:
            if x["does"] == rng.FOLLOW and x["name"] in then and then[x["name"]] != now[x["name"]]:
                late.setdefault(x["store"], []).append(x)
        out = []
        for store, xs in sorted(late.items()):
            title = f"{store} follows its cluster again, once more"[:140]
            if not door.rows(rng.CHANGE, ["name"], [["change_title", "=", title], ["workflow_state", "=", rng.DRAFT], ["asked", "=", 0]], limit=1):      # one that a cut-off pass made is there
                name = door.insert(rng.CHANGE, {"change_title": title, "reason": "Drafted because what its cluster has changed while the first change waited for its approver. Press Send for approval."})["name"]
                door.insert_many([{"doctype": rng.LINE, "range_change": name, "does": rng.FOLLOW, "item": x["item"], "color": x.get("color") or "", "store": store} for x in xs])
            out.append(f"{store}: what its cluster has for {rng.named(sorted({x['item'] for x in xs}))} changed after this was sent, so its reorder levels may be of before. A change is drafted that puts them right: {title}. Send it.")
        return "\n".join(out)

    def joined_since(self, door, site: Site, lines: list, then: dict) -> None:
        """A store that joined a cluster while the change waited for its approver has no notice in it: it gets a change of its
        own, as a store that joins later does."""
        late: dict = {}
        for c, stores in then.items():
            for s in site.clusters.get(c, set()) - set(stores):
                late.setdefault(s, set()).add(c)
        if late:
            now = site.book({x["item"] for x in lines})
            for s, clusters in sorted(late.items()):
                here = {(x["item"], rng.fold(x.get("color"))) for x in lines if x["does"] == rng.ADD and x.get("cluster") in clusters and not x.get("store") and now.orders(s, x["item"], site.today, x.get("color") or "")}
                self.draft_move(door, s, clusters, site, now, {}, sorted(here), [])

    @staticmethod
    def before(line: dict) -> dict:
        """A range line as it stands, with what stood before it, five changes back: a cancel gives back one after the other."""
        out = {k: line.get(k) for k in ("in_range", "from_date", "to_date", "stop_on", "similar_item", "similar_color", "range_change", "sizes")}
        top, older = out, json.loads(line.get("was") or "null")
        top["was"] = older
        for _ in range(4):
            if not older:
                return out
            top, older = older, older.get("was")
        top["was"] = None
        return out

    def write_range(self, door, site: Site, change: str, lines: list) -> None:
        """The change's lines into the range, each once: a line this change wrote already is left."""
        have = {rng.Book.key(r): r for r in by_names(lambda b: door.rows(rng.RANGE, ["name", "item", "color", "cluster", "store", "in_range", "from_date", "to_date", "stop_on", "similar_item", "similar_color", "range_change", "was", "sizes"],
                                                                        [["item", "in", b]]), {x["item"] for x in lines})}
        figs = {r["name"]: r for r in door.rows(rng.LINE, ["name", "sold", "stores_sold", "a_week", "in_stock", "stores_ordering", "sizes"], [["range_change", "=", change]])}
        new, old, book = [], [], rng.Book(site.clusters, have.values())
        if gone := [y for x in lines if x["does"] == rng.FOLLOW for y in book.own(x)]:      # noted before they go, for a cancel to give them back
            (c,) = door.rows(rng.CHANGE, ["name", "own_lines"], [["name", "=", change]])
            kept = json.loads(c.get("own_lines") or "[]")
            door.update(rng.CHANGE, change, {"own_lines": json.dumps(kept + [{**{k: v for k, v in y.items() if k != "name"}, "pair_key": rng.key_of(y["item"], "", y["store"], y.get("color"))} for y in gone])})
            for name in sorted({y["name"] for y in gone}):
                door.delete(rng.RANGE, name)
        for x in [y for x in lines if x["does"] != rng.FOLLOW and not (x.get("cluster") and x.get("store")) for y in book.covered(x)]:      # a style taken out whole takes its colors' lines with it
            where = rng.Book.key(x)                          # by name, not by key: an item may be renamed
            was = have.get(where)
            if was and was.get("range_change") == change:
                continue
            body = {**rng.after(was, x), **{k: figs[x["name"]].get(k) for k in ("sold", "stores_sold", "a_week", "in_stock", "stores_ordering", "sizes")}, "read_on": site.today.isoformat(), "range_change": change,
                    "was": json.dumps(self.before(was)) if was else ""}
            body = {**{k: v for k, v in body.items() if k != "name"}, "pair_key": rng.key_of(x["item"], x.get("cluster"), x.get("store"), x.get("color"))}
            old.append({"name": was["name"], **body}) if was else new.append({"doctype": rng.RANGE, **body})
        if lost := door.update_many(rng.RANGE, old):
            raise TenantError(f"{len(lost)} range lines could not be saved", 417)
        door.insert_many(new)

    def canceled(self, door, site: Site, end: float) -> int:
        """A change canceled before its first day: the range is as it was, and its stores are told."""
        todo = door.rows(rng.CHANGE, ["name", "approved_on", "own_lines"], [["decided", "=", rng.NO], ["canceled_on", "is", "not set"]])
        for r in todo:
            put, gone = [], []
            for x in door.rows(rng.RANGE, ["name", "was"], [["range_change", "=", r["name"]]]):
                was = json.loads(x.get("was") or "null")
                put.append({"name": x["name"], **was, "was": json.dumps(was["was"]) if was.get("was") else ""}) if was else gone.append(x["name"])
            if lost := door.update_many(rng.RANGE, put):
                raise TenantError(f"{len(lost)} range lines could not be put back", 417)
            for x in gone:
                door.delete(rng.RANGE, x)
            own = {x["pair_key"]: x for x in json.loads(r.get("own_lines") or "[]")}      # the stores' own lines it took away: each back, unless a later change gave the store another
            there = {x["pair_key"] for x in by_names(lambda b: door.rows(rng.RANGE, ["pair_key"], [["pair_key", "in", b]]), own)}
            door.insert_many([{"doctype": rng.RANGE, **x} for k, x in own.items() if k not in there])
            left = self.cancel_first(door, r["name"])
            if not r.get("approved_on"):                     # canceled before any store was told
                self.drop_notices(door, r["name"])
            door.update_many(rng.NOTICE, [{"name": x["name"], "status": rng.NO} for x in door.rows(rng.NOTICE, ["name"], [["range_change", "=", r["name"]], ["status", "=", rng.ON]])])
            door.update(rng.CHANGE, r["name"], {"canceled_on": site.today.isoformat(), "how_far": "Canceled: no level was started and none was stopped.", "first_look": left, "to_draft": 0})
        if todo:
            self.others_again(door)
        return len(todo)

    # ---- the levels, each on its day -------------------------------------------------------------------------------------

    def due(self, door, change: str, today: datetime.date, approved: datetime.date | None = None) -> list:
        """The pairs of an approved change to do now, one item's stores together: those never tried whose day has come, and
        those that could not be done, once a day."""
        t = rng.NOTICE_LINE
        fields = ["name as notice", "store", f"{child(t, 'name')} as line", *(f"{child(t, f)} as {f}" for f in PAIR)]
        # a style after its sizes: once the style's row is written, a size with none of its own reads it
        mine, by = [["range_change", "=", change], ["status", "=", rng.ON], [t, "waits", "=", 0], [t, "day", "<=", today.isoformat()]], ", ".join(f"{child(t, f)} asc" for f in ("style", "item", "day"))
        floor = today - datetime.timedelta(days=rng.RETRY_DAYS)      # from its day, or from the approval that came later
        again = ([] if approved and approved >= floor else [["day", ">=", floor.isoformat()]]) + [["tried_on", "<", today.isoformat()], ["result", "in", [rng.NOT_STARTED, rng.NOT_STOPPED]]]
        return door.rows(rng.NOTICE, fields, mine + [[t, "result", "is", "not set"]], order_by=by, limit=DUE) or door.rows(rng.NOTICE, fields, mine + [[t, *f] for f in again], order_by=by, limit=DUE)

    def carry_out(self, door, site: Site, end: float) -> dict:
        out = {}
        for c in door.rows(rng.CHANGE, ["name", "begun", "how_far", "approved_on", "needs_look"], [["decided", "=", rng.YES], ["approved_on", "is", "set"], ["carried_out", "=", 0]], order_by="approved_on desc, name desc"):      # the last word first: of two that start one item, the later's figure stands
            when, notes = rng.day(c.get("approved_on")), set()
            pairs, worked = self.due(door, c["name"], site.today, when), False
            if pairs and not rng.num(c.get("begun")):        # from here on it cannot be canceled
                door.update(rng.CHANGE, c["name"], {"begun": 1})
                if door.doc(rng.CHANGE, c["name"]).get("decided") != rng.YES:
                    continue
            seen: set = set()
            while pairs and time.monotonic() <= end and not {p["line"] for p in pairs} <= seen:
                seen |= {p["line"] for p in pairs}
                codes, some = list(dict.fromkeys(p["item"] for p in pairs)), {}
                for p in pairs:
                    some.setdefault(p["item"], []).append(p)
                for i in range(0, len(codes), ITEMS):
                    if time.monotonic() > end:
                        break
                    worked = True
                    for result, k in self.write_levels(door, site, [p for code in codes[i:i + ITEMS] for p in some[code]], notes).items():
                        out[result] = out.get(result, 0) + k
                pairs = self.due(door, c["name"], site.today, when)
            if new := {x for x in notes if x not in (c.get("needs_look") or "")}:      # what the report's writer says to a person
                door.update(rng.CHANGE, c["name"], {"needs_look": "\n".join([*filter(None, [c.get("needs_look")]), *sorted(new)])})
            if worked or not rng.text(c.get("how_far")):
                self.how_far(door, c["name"])
        return out

    def write_levels(self, door, site: Site, pairs: list, notes: set) -> dict:
        """At most ITEMS items' pairs: each checked against the range as it stands, sent to the report's own writer, read
        back, and marked with what was read. Nothing is marked from the writer's word alone."""
        today, book = site.today, site.book({p["ranged_item"] for p in pairs})
        again = {p["item"] for p in pairs if p["does"] == rng.LEAVE and (d := book.first_day(p["store"], p["ranged_item"], today, p.get("color") or "")) and d > today}
        lead = {r["name"]: int(rng.num(r.get("lead_time_days"))) or site.usual for r in by_names(lambda b: door.rows("Item", ["name", "lead_time_days"], [["name", "in", b]]), again)}
        send, coming = [], {k: other for k, (other, starts) in site.open_firsts({p["item"] for p in pairs if p["does"] == rng.JOIN and not p.get("request")}).items() if starts}
        for p in pairs:
            first = book.first_day(p["store"], p["ranged_item"], today, p.get("color") or "")      # None: no line of the range has it in
            if p["does"] == rng.JOIN:
                late = first and not p.get("request") and first > (rng.day(p.get("range_from")) or first)      # one whose first order is there starts now, whatever a later change says
                why = "A later change took it out of this store's range." if not first else f"A later change starts it on {rng.said(first)}." if late else rng.WAITS_IN.format(coming[p["item"], p["store"]])[:140] if not p.get("request") and (p["item"], p["store"]) in coming else ""
            else:                                            # back in range, unless that is a season still to come
                why = "It is in this store's range again." if first and rng.starts_on(first, lead.get(p["item"], site.usual)) <= today else ""
            if why:
                p.update(result=rng.NOT_NEEDED, why=why)
            else:
                send.append(p)
        send = self._last_word(send)
        said = self.tell(door, [rng.row_for(p, p["store"]) for p in send], notes)
        rows, two = self.read_back(site, send)
        # changed since the change was worked out: look at the row as it is now, and send it once more
        left = [p for p in send if not rng.done(p, rows.get((p["item"], p["store"])), today) and (p["item"], p["store"]) not in two]
        more = []
        for p in left:
            now = rows.get((p["item"], p["store"])) or {}
            if p["does"] == rng.JOIN and not rng.num(p["style"]) and not rng.day(now.get("stop")) and (rng.num(now.get("level")) or rng.num(now.get("qty"))):
                p.update(result=rng.ALREADY, why=f"It has a level of {rng.n(now['level'])} already, set after this change was sent.")
            else:                                            # what was there last is what is written down
                p.update(had_row=int(bool(now)), was_level=rng.num(now.get("level")), was_qty=rng.num(now.get("qty")), was_most=rng.num(now.get("most")))
                more.append(p)
        if more:
            for p in more:
                said.pop((p["item"], p["store"]), None)
            said.update(self.tell(door, [rng.row_for(p, p["store"], again=True) for p in more], notes))
            again, two_ = self.read_back(site, more)
            rows.update(again)
            two |= two_
        for p in send:
            if p.get("result") in (rng.ALREADY,):
                continue
            k, join = (p["item"], p["store"]), p["does"] == rng.JOIN
            if k not in two and rng.done(p, rows.get(k), today):
                kept = rng.num(p.get("already")) and k in said           # it stood as it was: nothing was written
                p.update(result=rng.ALREADY if kept else rng.STARTED if join else rng.STOPPED, why="")
            else:
                p.update(result=rng.NOT_STARTED if join else rng.NOT_STOPPED,
                         why=("Two levels at this store: take one off the item, and it is tried again tomorrow." if k in two else said.get(k) or "iVendNext did not write it. It is tried again tomorrow.")[:140])
        self.mark(door, pairs, today)
        out: dict = {}
        for p in pairs:
            out[p["result"]] = out.get(p["result"], 0) + 1
        return out

    @staticmethod
    def _last_word(pairs: list) -> list:
        """A start and a stop of one pair, both due (a season that came and went while the app was away): the range decides,
        so only one of them passed the check above. Of two alike, the later."""
        pairs.sort(key=lambda p: rng.num(p["style"]))
        last = {(p["item"], p["store"]): p for p in pairs}
        for p in pairs:
            if last[(p["item"], p["store"])] is not p:
                p.update(result=rng.NOT_NEEDED, why="A later line of the range does it.")
        return list(last.values())

    @staticmethod
    def tell(door, rows: list, notes: set) -> dict:
        """The rows sent to the report's own writer; {(item, store): why it was not written}."""
        if not rows:
            return {}
        answer = door.call(WRITER, rows=rows)
        if not isinstance(answer, dict) or not isinstance(answer.get("rows"), list):
            raise TenantError(f"POST {WRITER} -> an answer that says nothing of the rows")
        notes |= {answer["note"]} if rng.text(answer.get("note")) else set()
        return {(r.get("item_code"), r.get("store")): rng.text(r.get("why")) for r in answer["rows"] if not r.get("written")}

    @staticmethod
    def read_back(site: Site, pairs: list) -> tuple[dict, set]:
        """({(item, store): the row there now}, the pairs with two rows). A size with no row at a store its style is stopped at
        is stopped too, and one ordered already by its style's row stands on that row."""
        rows, two, leaves = {}, set(), [p for p in pairs if p["does"] == rng.LEAVE]
        stands = [p for p in pairs if p["does"] == rng.JOIN and rng.num(p.get("already"))]
        for item, found in site.levels({p["item"] for p in pairs} | {p["ranged_item"] for p in leaves + stands}, {p["store"] for p in pairs}).items():
            for r in found:
                two |= {(item, r["store"])} if (item, r["store"]) in rows else set()
                rows[(item, r["store"])] = r
        for p in leaves:
            if (style := rows.get((p["ranged_item"], p["store"]))) and style.get("stop"):
                rows.setdefault((p["item"], p["store"]), style)
        for p in stands:
            if style := rows.get((p["ranged_item"], p["store"])):
                rows.setdefault((p["item"], p["store"]), style)
        return rows, two

    @staticmethod
    def mark(door, pairs: list, today: datetime.date) -> None:
        """What became of each pair, on its notice. A notice is saved whole, as it was read."""
        by: dict = {}
        for p in pairs:
            by.setdefault(p["notice"], {})[p["line"]] = p

        for name, mine in by.items():
            doc = door.doc(rng.NOTICE, name)
            for ln in doc.get("lines") or []:
                if p := mine.get(ln["name"]):
                    ln.update({k: p[k] for k in ("result", "why", "had_row", "was_level", "was_qty", "was_most")}, tried_on=today.isoformat())
            door.update(rng.NOTICE, name, {"lines": doc["lines"], "modified": doc["modified"]})

    @staticmethod
    def how_far(door, change: str) -> None:
        t = f"`tab{rng.NOTICE_LINE}`"
        which = ("does", "already", "waits", "first_open", "result")
        rows = door.rows(rng.NOTICE, [*(f"{t}.{k} as {k}" for k in which), f"min({t}.day) as day", f"count({t}.name) as pairs"], [["range_change", "=", change], ["status", "=", rng.ON]], group_by=", ".join(f"{t}.{k}" for k in which))
        pending = [(rng.KEEP if rng.num(r.get("already")) else r["does"], r["day"]) for r in rows if r.get("does") and not r.get("result") and not rng.num(r.get("waits"))]
        waits, coming = (sum(int(rng.num(r["pairs"])) for r in rows if rng.num(r.get(k))) for k in ("waits", "first_open"))
        trouble = sum(int(rng.num(r["pairs"])) for r in rows if r.get("result") in (rng.NOT_STARTED, rng.NOT_STOPPED))
        asked = [rng.num(r["docstatus"]) for r in door.rows(MR, ["name", "docstatus"], [[rng.FIELD, "=", change], ["docstatus", "<", 2]])] if coming else []
        begun = any(r.get("result") in (rng.STARTED, rng.STOPPED) for r in rows)
        door.update(rng.CHANGE, change, {"how_far": rng.carried(pending, trouble, waits, coming, (asked.count(0), asked.count(1)), begun)[:140], "carried_out": int(not pending and not trouble and not waits and not coming)})

    @staticmethod
    def old_notices(door, site: Site, end: float) -> int:
        """The notices of a change finished over a year ago go: the site writes every record of an app to one file before each
        update, and a season's notices are the most of it."""
        before = (site.today - datetime.timedelta(days=KEEP_DAYS)).isoformat()
        done = [r["name"] for q in (["carried_out", "=", 1], ["canceled_on", "is", "set"]) for r in door.rows(rng.CHANGE, ["name"], [q, ["approved_on", "<", before]])]
        old = by_names(lambda b: door.rows(rng.NOTICE, ["name"], [["range_change", "in", b]]), done)
        for r in old[:50]:
            door.delete(rng.NOTICE, r["name"])
        return len(old[:50])

    @staticmethod
    def past(door, site: Site, end: float) -> int:
        """The range lines whose last day has gone by are out of range."""
        rows = door.rows(rng.RANGE, ["name", "in_range", "to_date", "stop_on"], [["in_range", "=", 1], ["stop_on", "<=", site.today.isoformat()]])
        over = [r["name"] for r in rows if rng.ended(r, site.today)]
        door.update_many(rng.RANGE, [{"name": x, "in_range": 0} for x in over])
        return len(over)

    # ---- a store that joins a cluster, or leaves one -----------------------------------------------------------------------

    def moved_stores(self, door, site: Site, end: float) -> int:
        """A store added to a cluster, or taken out of one, gets a change drafted: what joins its range and what leaves.
        Nothing happens to its ordering until that change is approved."""
        was, moved = {}, {}
        for c, stores in site.clusters.items():
            known = site.known[c]
            was[c] = set(json.loads(known)) & set(site.stores) if known else set(stores)
            for s in stores ^ was[c]:
                moved.setdefault(s, set()).add(c)
        new = [c for c in site.clusters if not site.known[c]]
        if moved:
            fields = ["item", "color", "cluster", "store", "in_range", "stop_on", "from_date", "to_date", "similar_item", "similar_color"]
            full = [r for c in {c for cs in moved.values() for c in cs} | {c for s in moved for c in (k for k, v in site.clusters.items() if s in v)}
                    for r in door.rows(rng.RANGE, fields, [["cluster", "=", c]])]
            full += by_names(lambda b: door.rows(rng.RANGE, fields, [["store", "in", b]]), moved)
            before, now = rng.Book(was, full), rng.Book(site.clusters, full)
            for s in sorted(moved):
                had, has = before.of_store(s, site.today), now.of_store(s, site.today)
                self.draft_move(door, s, moved[s], site, now, was, sorted(has - had), sorted(had - has))
        for c in {c for cs in moved.values() for c in cs} | set(new):
            door.update(rng.CLUSTER, c, {"known_stores": json.dumps(sorted(site.clusters[c]))})
        return len(moved)

    @staticmethod
    def draft_move(door, store: str, moved: set, site: Site, now: rng.Book, was: dict, joins: list, leaves: list) -> None:
        if not joins and not leaves:
            return
        into, out_of = sorted(c for c in moved if store in site.clusters[c]), sorted(c for c in moved if store in was.get(c, ()))
        title = f"{store} " + ", ".join([f"joins {c}" for c in into] + [f"leaves {c}" for c in out_of])
        have = door.rows(rng.CHANGE, ["name"], [["change_title", "=", title[:140]], ["workflow_state", "=", rng.DRAFT], ["asked", "=", 0]], limit=1)
        name = have[0]["name"] if have else door.insert(rng.CHANGE, {
            "change_title": title[:140], "reason": f"Drafted because {store} was moved. Nothing changes in its ordering until this is approved. Check the days, then press Send for approval."})["name"]
        there = {(x["item"], rng.fold(x.get("color")), x["does"]) for x in door.rows(rng.LINE, ["item", "color", "does"], [["range_change", "=", name]])}     # one that a cut-off pass began
        # the cluster that brings the item, or that the store left: one that has it in its range
        source = {i: next((c for c in cs if rng.Book.live(now.line(i[0], c, "", i[1]), site.today)), cs[0]) for names, cs in ((joins, into), (leaves, out_of)) for i in names}
        docs = []
        for i in joins:                                      # as its cluster has it: the similar item it started like, and the days still to come
            if (*i, rng.ADD) not in there:
                x = now.line(i[0], source[i], "", i[1]) or {}
                docs.append({"does": rng.ADD, "item": i[0], "color": x.get("color") or "", "cluster": source[i], "similar_item": x.get("similar_item") or None, "similar_color": x.get("similar_color") or "",
                             **{k: d.isoformat() for k, f in (("from_date", "from_date"), ("stop_on", "stop_on"), ("last_day", "to_date")) if (d := rng.day(x.get(f))) and d > site.today}})
        docs += [{"does": rng.OUT, "item": i[0], "color": (now.line(i[0], source[i], "", i[1]) or {}).get("color") or "", "cluster": source[i]} for i in leaves if (*i, rng.OUT) not in there]
        door.insert_many([{"doctype": rng.LINE, "range_change": name, "store": store, "moved": 1, **d} for d in docs])

    # ---- the cluster's figures ---------------------------------------------------------------------------------------------

    def sales(self, door, name: str, user: str) -> tuple[str, str]:
        """The press *Read sales*: each store's sales of the cluster's category."""
        start, site = time.monotonic(), Site(door, self.now())
        stores = site.clusters.get(name) or set()
        if not stores:
            return "It has no stores yet. Add them, save, and press again.", "warning"
        if len(stores) <= FEW and time.monotonic() - start < PRESS_S / 2:
            try:
                self.read_cluster(door, site, name, start + PRESS_S)
                return f"Read the sales of {rng.many(len(stores), 'store')}.", "success"
            except Late:
                pass
        door.update(rng.CLUSTER, name, {"asked": 1})
        return f"The sales of {rng.many(len(stores), 'store')} are being read, usually within ten minutes. They will stand beside each store.", "info"

    @staticmethod
    def read_cluster(door, site: Site, name: str, end: float) -> None:
        doc = door.doc(rng.CLUSTER, name)
        last = min(rng.day(doc.get("sales_to")) or site.today, site.today - datetime.timedelta(days=1))
        first = min(rng.day(doc.get("sales_from")) or last - datetime.timedelta(days=rng.DAYS - 1), last)
        got = site.sold({x["store"] for x in doc.get("stores") or [] if x.get("store") in site.stores}, doc.get("item_group") or "", first, last, None, end)
        for x in doc.get("stores") or []:
            x.update(rng.store_week(got.get(x.get("store"), {}), first, last))
        door.update(rng.CLUSTER, name, {"stores": doc["stores"], "asked": 0, "sales_from": first.isoformat(), "sales_to": last.isoformat(), "read_on": site.today.isoformat(), "modified": doc["modified"]})

    def read_asked(self, door, site: Site, end: float) -> int:
        asked = door.rows(rng.CLUSTER, ["name"], [["asked", "=", 1]], order_by="modified asc")
        for r in asked:
            self.read_cluster(door, site, r["name"], end)
        return len(asked)

    # ---- a store's order -------------------------------------------------------------------------------------------------

    def order(self, door, name: str, user: str) -> tuple[str, str]:
        """The press *Draft the order*: iVendNext's own draft of everything the store's levels call for today."""
        doc = door.doc(rng.NOTICE, name)
        store = doc["store"]
        if doc.get("status") != rng.ON:
            return "This change was canceled: nothing changes at the store." if doc.get("status") == rng.NO else "This change is not approved yet, so nothing has changed at the store.", "warning"
        made, waits, wrong, end = [], {}, [], time.monotonic() + PRESS_S
        for kind in ("Purchase", rng.TRANSFER):
            try:
                got = door.call(DRAFTER, max(1.0, end - time.monotonic()), store=store, request_type=kind) or {}
            except TenantError as e:
                if e.code != 417:
                    raise
                wrong.append(e.words or "iVendNext refused the draft.")
                continue
            if got.get("skipped"):
                return "This site submits its own requests from reorder levels every day, so there is nothing to draft.", "info"
            for d in got.get("drafts") or []:
                if d.get("store") == store:
                    made += [f"{d['draft']} ({rng.many(len(d['lines']), 'item')})"] if d.get("new") else []
                    waits.update({x["item_code"]: d["draft"] for x in d.get("not_drafted_today") or []})
                    left = [x["why_not"] for x in d.get("not_drafted") or [] if x.get("why_not")]
                    wrong += [d["refused"]] if d.get("refused") else [f"{rng.many(len(left), 'item')}, {left[0]}"] if left else []
        lines = doc.get("lines") or []
        asked = 0
        for ln in lines:                                     # an item that waits for a draft somebody has not sent yet
            why = f"Started, not yet asked for: the draft {waits[ln['item']]} is still open." if ln["result"] == rng.STARTED and ln["item"] in waits else ""
            if ln["result"] == rng.STARTED and (ln.get("why") or "") != why:
                ln["why"] = why
                asked = 1
        if asked:
            door.update(rng.NOTICE, name, {"lines": lines, "modified": doc["modified"]})
        said = [f"Drafted for {store}: {', '.join(made)}. Find it under Material Request, check it and submit it."] if made else []
        if waits:
            said.append(f"{rng.many(len(waits), 'item')} {'waits' if len(waits) == 1 else 'wait'} for the draft {next(iter(waits.values()))}, which is still open: submit it or delete it, then press again.")
        said += [f"Not drafted: {w}." for w in (x.rstrip(".") for x in wrong[:1])]
        said = said or [f"{store} needs nothing today: every item is above its reorder level or already asked for."]
        later, bare = [ln["day"] for ln in lines if ln["does"] == rng.JOIN and not ln.get("result") and not rng.num(ln.get("style")) and not rng.num(ln.get("waits"))], sum(ln.get("result") == rng.NO_LEVEL and not rng.num(ln.get("first_qty")) for ln in lines)
        if first := sum(bool(rng.num(ln.get("waits"))) for ln in lines):
            said.append(f"{rng.many(first, 'level')} {'waits' if first == 1 else 'wait'} for {'its' if first == 1 else 'their'} first order, which has a request of its own.")
        if later:
            said.append(f"This notice's new levels start on {rng.said(min(later))}: press again then.")
        if bare:
            said.append(f"{rng.many(bare, 'item')} on it {'has' if bare == 1 else 'have'} no level: order {'it' if bare == 1 else 'them'} by hand.")
        return " ".join(said), "warning" if wrong or waits else "success"

    # ---- every call --------------------------------------------------------------------------------------------------------

    def press(self, key: str, headers, raw: bytes) -> tuple[int, dict]:
        try:
            secrets, door = self.retailer(headers.get(shops.SITE_HEADER) if self.app else self.site, key)
        except Exception:               # noqa: BLE001 — the shops store did not answer: nothing was checked
            return 503, {"error": "unavailable"}
        ts, sig = headers.get("X-iVendNext-Timestamp"), headers.get("X-iVendNext-Signature")
        if not secrets or all(rng.verify(ts, sig, raw, s.decode()) for s in secrets):
            return 401, {"error": "the signature does not match"}   # the same words for a site the app does not know
        if testcall.is_test(headers):               # checked as a real call; the extension point itself does not run
            return testcall.answer(key)
        try:
            told = json.loads(raw)
            if key == "open":
                one = told["context"]["records"]
                if len(one) != 1:
                    return 200, rng.message("Tick one change, then press again.", "warning")
                host = (headers.get("X-Forwarded-Host") or headers.get("Host") or "").split(",")[0].strip()
                name, _user = rng.pressed(told, rng.CLUSTER if one[0].get("doctype") == rng.CLUSTER else rng.CHANGE)
                return 200, self.open_page(host, {"doctype": one[0]["doctype"], "name": name})
            kind = {"send": rng.CHANGE, "sales": rng.CLUSTER, "order": rng.NOTICE, "sizes": rng.CURVE, "start": rng.CHANGE}[key]
            on_notice = key == "start" and [r.get("doctype") for r in told["context"]["records"]] == [rng.NOTICE]
            name, user = rng.pressed(told, rng.NOTICE if on_notice else kind)
        except (ValueError, KeyError, TypeError, AttributeError) as e:         # json's own errors are ValueErrors too
            return 400, {"error": str(e) if isinstance(e, ValueError) else "not a press"}
        if door is None:
            return 200, rng.message(NOT_SET_UP, "warning")
        try:
            return 200, rng.message(*(self.start(door, name, user, True) if on_notice else getattr(self, key)(door, name, user)))
        except TenantError as e:
            print(json.dumps({"press_failed": key, "error": str(e), "kind": e.kind}), flush=True)
            if e.kind == "TimestampMismatchError":
                return 200, rng.message("Someone saved it a moment ago. Press again.", "warning")
            return 200, rng.message(REFUSED if e.code in (401, 403) else SLOW if e.code is None else f"iVendNext refused it: {e.words or f'HTTP {e.code}'}", "warning")

    def pass_all(self, seconds: float = 900) -> dict:
        """One scheduled pass over every connected retailer (each claimed, so two copies never work one at once). Each gets
        the time one large change may take, never a share: a change is worked out in one go. The first differs each time."""
        out, end = {}, time.monotonic() + max(1.0, seconds - 20)
        claimed = function.Claimed(self.store, seconds) if self.app else None
        sites = claimed.sites() if claimed else [self.site]
        turn = int(self.now() // 300) % len(sites) if sites else 0
        for site in sites[turn:] + sites[:turn]:
            try:
                left = end - time.monotonic()
                if left < SPARE_S * 1.5:
                    out[site] = {"state": "later"}
                    continue
                _, door = self.retailer(site, store=claimed) if claimed else self.retailer(site)
                out[site] = self.pass_site(door, left) if door else {"state": "not_set_up"}
            except TenantError as e:
                out[site] = {"error": str(e)}
            except Exception as e:      # noqa: BLE001 — one retailer's odd record never stops the next one's levels
                out[site] = {"error": type(e).__name__}
            finally:
                if claimed:
                    claimed.release(site)
        print(json.dumps({"pass": out}), flush=True)
        return out

    def handle(self, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
        """Every call: (status, body, headers). The web server and the function entry both use it."""
        path = path.split("?", 1)[0]
        if method == "GET":
            if path == "/health":
                return _json(200, {"ok": 1})
            page = self.page_static(path)
            return (200, *page) if page else _json(404, {"error": "not found"})
        if method == "POST" and self.app and path in (shops.CONNECT, shops.DISCONNECT):
            return _json(*shops.handle(self.store, self.app, path, headers, raw))
        if method == "POST" and path in ROUTES:
            return _json(*self.press(ROUTES[path], headers, raw))
        if method == "POST" and path.rstrip("/") in PAGES and testcall.is_test(headers):
            return _json(*self.page_test(PAGES[path.rstrip("/")], headers, raw))
        if method == "POST" and path.startswith("/rng/api/") and path[9:] in ("open", *VERBS):
            return _zipped(*_json(200, self.api(path[9:], raw)), headers)
        return _json(404, {"error": "not found"})


def _json(code: int, body: dict) -> tuple[int, bytes, dict]:
    return code, json.dumps(body).encode(), {"Content-Type": "application/json", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}


def _zipped(code: int, body: bytes, hdrs: dict, headers) -> tuple[int, bytes, dict]:
    """A large answer, zipped: a category of 5,000 items is over the 1 MB a function may answer with."""
    if len(body) < 4096 or "gzip" not in (headers.get("Accept-Encoding") or ""):
        return code, body, hdrs
    return code, gzip.compress(body, 5), {**hdrs, "Content-Encoding": "gzip"}


def handle(svc: Service, method: str, path: str, headers, raw: bytes) -> tuple[int, bytes, dict]:
    """One call, and one log line (the route, the status and the time; never the body or a key)."""
    t0 = time.monotonic()
    code, body, hdrs = svc.handle(method, path, headers, raw)
    print(json.dumps({"route": path.split("?", 1)[0][:20], "status": code, "ms": int((time.monotonic() - t0) * 1000)}), flush=True)
    return code, body, hdrs


def make_server(svc: Service, port: int):
    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def _answer(self, method: str):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)) if method == "POST" else b""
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
        return {"schedule": str(event["ivn_schedule"]), "shops": len(_KEPT["svc"].pass_all(left))}
    method, path, headers, raw = function.request(event)
    code, body, hdrs = handle(_KEPT["svc"], method, path, headers, raw)
    zipped = "Content-Encoding" in hdrs
    return {"statusCode": code, "statusDescription": f"{code} {'OK' if code == 200 else 'Error'}", "isBase64Encoded": zipped, "headers": hdrs, "body": base64.b64encode(body).decode() if zipped else body.decode("utf-8")}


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
    svc = Service(conf)
    if once:                                          # one pass, as the hosting's schedule runs it
        svc.pass_all()
        return
    srv = make_server(svc, int(conf.get("PORT") or 8080))
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
    print(json.dumps({"listening": srv.server_address[1], "prefix": rng.PREFIX}), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
