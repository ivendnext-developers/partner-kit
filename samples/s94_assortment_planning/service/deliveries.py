"""S94 — goods sent out to stores: the page *Send to stores* and what the pass does for it. A part of the service (``app.Service``), in a
file of its own; ``send.py`` holds the sums and the words.

    GET  /rng/deliver/                the page, for a planner who sees every store
    POST /rng/api/out_receipts        the receipts at a warehouse in the last 30 days
    POST /rng/api/out_goods           what a receipt brought, or what is there of an item group: what may be sent, and in how many stores' range it is
    POST /rng/api/out_new             a new allocation of the items ticked
    POST /rng/api/out_work            works it out: reads the stores' sales, then stock, and splits each item. The page asks again until it is done
    POST /rng/api/out_show · out_stores    the allocation and its items; the stores of the items on the screen
    POST /rng/api/out_who             what each store gets of the whole delivery and, where it gets nothing, why: read before it is sent
    POST /rng/api/out_picks           the warehouse's list: a line for each store, item, color and size, read as it is copied
    POST /rng/api/out_set             what a person typed or ticked; the items it is about come back
    POST /rng/api/out_send            *Send to the warehouse*
    in the pass   ``send_out``        what was sent under Actions, or cut off: the warehouse's stock is read again, and a draft transfer made for each store.
                                      **Drafts only: the app's user has no right to submit one**
                  ``follow_out``      once a day, and after a transfer has moved: what became of each
                  ``canceled_out``    the drafts of a canceled allocation go; one already submitted is named
"""

from __future__ import annotations

import datetime
import json
import time

import rng
import send
from page import refuse
from retailer import Late, Site, TenantError, by_names, child, together

SE, SED = "Stock Entry", "Stock Entry Detail"
ITEMS_MAX = 500                      # items in one allocation, each size one
STORE_ROWS = 1500                    # stores' lines in one save
PICKS_MAX = 10_000                   # lines of the warehouse's list: a store and a size each
AT_ONCE = 60                         # items worked out together: their stock is read in one go
WORK_S, REPORT_MOST_S, SEND_S = 18.0, 40.0, 25.0      # one call of the page starts new work for this long; the load balancer waits 60 seconds
CLAIM_S = 900                        # the longest a pass lives: a claim older than this was left by one that died
SAID = 100                           # items said by name on the allocation
DUE_DAYS = 60                        # how long a day that has passed is said
KEEP_DAYS = 400                      # how long the items of a finished allocation stay
HEAD = ["name", "allocation_title", "warehouse", "receipt", "share_by", "workflow_state", "asked_by", "worked", "read_on", "decided", "drafting", "checked", "drafted_on", "canceled_on", "carried_out", "followed_on", "how_far", "needs_look", "shared_again", "weights", "rest_on", "creation", "modified"]
ITEM = ["name", "allocation", "item", "item_name", "style", "style_name", "color", "size", "place", "item_group", "from_receipt", "received", "available", "send_percent", "send_now", "send_typed", "least", "most", "in_cases", "case_size", "case_unit", "goes_out", "stays", "wrong", "short", "placed_all", "even", "worked_at"]
STORE = ["store", "ticked", "a_week", "has", "coming", "most", "gets", "typed", "ends_with", "note"]
TYPED = ("send_percent", "send_now", "least", "most", "in_cases")
CHAIN = "Goods are sent out for the whole chain, and your login is kept to some of its stores. Ask a planner who sees them all."
NOT_DRAFT = "This was sent to the warehouse already. To change what a store gets, correct its transfer in iVendNext, or cancel this under Store allocation and make a new one."
LOOKED_AT, LOOK_S = 8, 5.0                                 # allocations whose transfers are read as the page opens, two reads and a save each, and for how long


class SendToStores:
    """``Service`` gives ``now``."""

    # ---- the page's calls ------------------------------------------------------------------------------------------------

    def out_facts(self, door, seen) -> dict:
        """What the page needs before anything is picked. The last few that were sent are looked at now: the list says what became of them, and the pass looks once a day."""
        if seen.only is not None:
            return {"elsewhere": CHAIN}
        start = time.monotonic()
        for doc in door.rows(rng.ALLOCATION, HEAD, [["drafted_on", "is", "set"], ["carried_out", "=", 0], ["canceled_on", "is", "not set"]], order_by="modified desc", limit=LOOKED_AT):
            if time.monotonic() - start > LOOK_S:
                break
            try:
                self.follow_one(door, seen.site, doc)
            except TenantError:                              # the page opens all the same; the pass looks again tonight
                pass
        depth, stack = [], []
        for g in sorted(seen.groups.values(), key=lambda g: g["lft"]):
            while stack and stack[-1] < g["lft"]:
                stack.pop()
            depth.append([g["name"], len(stack)])
            stack.append(g["rgt"])
        places = seen.site.stores
        return {"elsewhere": "", "today": seen.site.today.isoformat(), "groups": depth, "warehouses": sorted(([w, int(rng.num(x.get("custom_is_retail_store")))] for w, x in places.items() if x.get("warehouse_type") != "Transit" and not rng.num(x.get("is_rejected_warehouse"))), key=lambda w: (w[1], w[0])), "open": SendToStores.out_list(door, seen.site.today)}

    @staticmethod
    def out_list(door, today: datetime.date) -> list:
        """The allocations not sent yet and those not carried out, then the last few that are: [name, title, state, sent, how far, or that it needs a look]."""
        rest = lambda r: f"the rest on {rng.said(r['rest_on'])}" if r.get("rest_on") and (not rng.num(r["carried_out"]) or rng.day(r["rest_on"]) >= today) else ""      # noqa: E731 — a day passed is not said of a delivery that is carried out
        rows = door.rows(rng.ALLOCATION, ["name", "allocation_title", "workflow_state", "decided", "how_far", "carried_out", "needs_look", "rest_on"], [["canceled_on", "is", "not set"], ["decided", "!=", rng.NO]], order_by="modified desc", limit=60)
        return [[r["name"], r["allocation_title"], rng.text(r["workflow_state"]).replace(f"{rng.PREFIX} ", ""), int(bool(r.get("decided"))), "; ".join(filter(None, ["needs a look" if r.get("needs_look") else rng.text(r.get("how_far")).split(" Read at ")[0].rstrip("."), rest(r)]))] for r in sorted(rows, key=lambda r: bool(rng.num(r["carried_out"])))][:30]

    def due_out(self, door, seen, place: str) -> list:
        """What was held back at a warehouse until a day that has come: a sentence each, until it is sent out. Of a receipt the last day somebody gave counts, whichever delivery it stands on; one of goods that were
        there already is said until its day is taken away."""
        today, sent = seen.site.today, [["warehouse", "=", place], ["decided", "=", send.SENT], ["canceled_on", "is", "not set"]]
        rows = door.rows(rng.ALLOCATION, ["name", "allocation_title", "receipt", "rest_on", "creation"], [["rest_on", ">=", (today - datetime.timedelta(days=DUE_DAYS)).isoformat()], *sent], order_by="creation desc, name desc")
        last: dict = {}
        for r in rows:                                       # the newest first
            last.setdefault(r.get("receipt") or r["name"], r)
        due = [r for r in last.values() if rng.day(r["rest_on"]) <= today]
        left = dict(zip([r["name"] for r in due if r.get("receipt")], together([lambda r=r: sum(self.brought(door, seen.site, r["receipt"], place).values()) for r in due if r.get("receipt")], 6)))
        out = []
        for r in due:
            if not r.get("receipt"):
                out.append(f"{r['allocation_title']}: what was held back was to go out on {rng.said(r['rest_on'])}. Send it from What is there now; then open this one and take the day away.")
            elif left[r["name"]]:
                out.append(f"{r['allocation_title']}: the rest was to go out on {rng.said(r['rest_on'])}. {rng.n(left[r['name']])} of receipt {r['receipt']} are still at {place}: pick it below to send them.")
        return out[:LOOKED_AT]

    @staticmethod
    def may_send(seen) -> None:
        if seen.only is not None:
            refuse(CHAIN)

    def page_out_receipts(self, door, seen, body: dict) -> dict:
        self.may_send(seen)
        before, days = set(), {}
        for r in door.rows(rng.ALLOCATION, ["receipt", "rest_on"], [["receipt", "is", "set"], ["decided", "=", send.SENT], ["canceled_on", "is", "not set"]], order_by="creation asc, name asc"):
            before.add(r["receipt"])
            days.update({r["receipt"]: r["rest_on"]} if r.get("rest_on") else {})
        since = seen.site.today - datetime.timedelta(days=DUE_DAYS)
        held, place = {k for k, d in days.items() if rng.day(d) >= since}, self.place_of(seen, body)
        rows = seen.site.receipts(place, held)
        rows = [r for i, r in enumerate(rows) if i < 200 or r[0] in held]      # one with a day for its rest is listed however old it is and however many came since
        return {"receipts": [[*r[:4], int(r[0] in before), r[4], rng.said(days.get(r[0]))] for r in rows], "due": self.due_out(door, seen, place)}

    @staticmethod
    def brought(door, site: Site, receipt: str, warehouse: str, but: str = "") -> dict:
        """What a receipt brought and no allocation of it has sent out: the part held back, the second time. What was drafted counts while its transfer
        stands: one the warehouse deleted is to be sent again. ``but``: the allocation that asks."""
        out, gone = site.received(receipt, warehouse), {r["name"]: bool(r.get("drafted_on")) for r in door.rows(rng.ALLOCATION, ["name", "drafted_on"], [["receipt", "=", receipt], ["decided", "=", send.SENT], ["canceled_on", "is", "not set"], ["name", "!=", but]])}
        sent = by_names(lambda b: door.rows(rng.ALLOCATION_ITEM, ["item", "goes_out as units"], [["allocation", "in", b]]), [a for a, drafted in gone.items() if not drafted])
        sent += by_names(lambda b: door.rows(SE, [f"{child(SED, 'item_code')} as item", f"{child(SED, 'transfer_qty')} as units"], [[rng.SENT_FROM, "in", b], ["docstatus", "<", 2]]), [a for a, drafted in gone.items() if drafted])
        for r in sent:
            if r["item"] in out:
                out[r["item"]] = max(0.0, out[r["item"]] - rng.num(r["units"]))
        goods = {r["name"] for r in by_names(lambda b: door.rows("Item", ["name"], [["name", "in", b], ["is_stock_item", "=", 1]]), out)}      # a delivery charge on the receipt is nothing to send
        return {i: q for i, q in out.items() if q > 0 and i in goods}

    @staticmethod
    def place_of(seen, body: dict) -> str:
        w = rng.text(body.get("warehouse"))
        if w not in seen.site.stores:
            refuse("Pick the warehouse the goods are at.")
        return w

    def page_out_goods(self, door, seen, body: dict) -> dict:
        """What may be sent, a style's sizes of one color together: [style, color, name, [its items], units there or received, units that may go, stores]."""
        self.may_send(seen)
        warehouse, receipt, site = self.place_of(seen, body), rng.text(body.get("receipt")), seen.site
        if receipt:
            brought = self.brought(door, site, receipt, warehouse)
            items = site.items(brought)
        else:
            tops = seen.styles(seen.group(body))
            names = {z for r in tops for z in (seen.sizes.get(r["name"]) or ([] if rng.num(r.get("has_variants")) else [r["name"]]))}
            there = {b["item_code"] for b in by_names(lambda b: door.rows("Bin", ["item_code"], [["warehouse", "=", warehouse], ["actual_qty", ">", 0], ["item_code", "in", b]]), names)}
            row = {r["name"]: r for r in seen.item_rows}
            items, brought = site.items({row[i].get("variant_of") or i for i in there}), dict.fromkeys(there, 0.0)      # a style whole: a size of it may be gone
        codes = [i for i in brought if items.row.get(i) and rng.num(items.row[i].get("is_stock_item"))]
        can, _has = site.goods(codes, warehouse) if codes else ({}, {})
        stores, styles = self.in_range(site, items, codes, warehouse), {items.row[i].get("variant_of") or i for i in codes}
        names, rows = {r["name"]: r.get("item_name") or r["name"] for r in by_names(lambda b: door.rows("Item", ["name", "item_name"], [["name", "in", b]]), styles)}, {}
        for i in sorted(codes):
            style, color = items.row[i].get("variant_of") or i, items.color_of(i)
            r = rows.setdefault((style, rng.fold(color)), [style, color, names.get(style) or style, [], 0.0, 0.0, 0])
            may = min(can[i], brought[i]) if receipt else can[i]
            r[3], r[4], r[5], r[6] = r[3] + [i], r[4] + (brought[i] if receipt else can[i]), r[5] + may, max(r[6], len(stores[i]))
        if not receipt:                                      # a size that is not there beside sizes that are
            for (style, _c), r in rows.items():
                if gone := [z for z in items.opened(style, r[1]) if items.kept(z, site.today) and not can.get(z)] if items.is_style(style) else []:
                    r.append(rng.named((items.size_of(z) or z for z in sorted(gone, key=items.place)), 8))
        return {"goods": sorted((r for r in rows.values() if receipt or r[5] > 0), key=lambda r: (r[2].casefold(), r[1].casefold())), "most": ITEMS_MAX, "none": [] if receipt else self.none_there(door, seen, seen.group(body), warehouse, {r[0] for r in rows.values() if r[5] > 0})}

    @staticmethod
    def none_there(door, seen, group: str, warehouse: str, there: set) -> list:
        """[a style that stores of this warehouse's company have in their range today, and how many stores]: those of which the warehouse has nothing to send. They stand in no list of goods, so it is said."""
        site, styles = seen.site, {r["name"]: r for r in seen.item_rows if not r.get("variant_of")}
        ranged = {r["item"] for r in seen.lines_of(group) if rng.num(r.get("in_range")) and r["item"] in styles} - there
        book, shops = site.book(ranged), [s for s, w in site.stores.items() if rng.num(w.get("custom_is_retail_store")) and w.get("company") == (site.stores.get(warehouse) or {}).get("company") and s != warehouse]
        colors: dict = {}
        for k in book.lines:
            colors.setdefault(k[0], {""}).add(k[1])
        out = [[styles[i].get("item_name") or i, sum(any(book.orders(s, i, site.today, c) for c in colors.get(i, {""})) for s in shops)] for i in ranged]
        return sorted((x for x in out if x[1]), key=lambda x: (-x[1], x[0].casefold()))

    @staticmethod
    def in_range(site: Site, items: rng.Items, codes, warehouse: str) -> dict:
        """{item: {store: (the day it joined, whether it is ticked, what to know)}}: the stores that range it, but one where its ordering is stopped. One that
        another warehouse fills, or that it joins later than its goods need to be on their way, is there to be ticked."""
        styles = {items.row[i].get("variant_of") or i for i in codes}
        book, levels, today = site.book(styles), site.levels({*codes, *styles}), site.today
        company = (site.stores.get(warehouse) or {}).get("company")
        shops = sorted(s for s, w in site.stores.items() if rng.num(w.get("custom_is_retail_store")) and w.get("company") == company and s != warehouse)
        out: dict = {}
        for i in codes:
            style, color, mine = items.row[i].get("variant_of") or i, items.color_of(i), out.setdefault(i, {})
            rows = {r["store"]: r for x in (style, i) for r in levels.get(x, ())}      # a size's own row stands before its style's
            home = items.home_of(i, style, company)
            for s in shops:
                first = book.first_day(s, style, today, color)
                stop = rng.day((rows.get(s) or {}).get("stop"))
                if not first or stop and stop <= today:
                    continue
                late = rng.starts_on(first, site.usual) > today
                mine[s] = (rng.num((rows.get(s) or {}).get("most")), not late and home in ("", warehouse), f"Joins on {rng.said(first)}" if late else f"Filled from {home}" if home not in ("", warehouse) else "")
        return out

    @staticmethod
    def called_after(door, receipt: str) -> str:
        """A delivery's first name: whose goods, of which day, and which part of them. Two parts of one receipt had one name, and the buyer could not tell which was on the trucks."""
        r = next(iter(door.rows("Purchase Receipt", ["supplier_name", "supplier", "posting_date"], [["name", "=", receipt]])), {})
        before = len(door.rows(rng.ALLOCATION, ["name"], [["receipt", "=", receipt]]))      # canceled ones too: no name twice
        whose = rng.text(r.get("supplier_name") or r.get("supplier"))
        part = f"Part {before + 1}: " if before else ""          # first: a list shows some sixteen letters of a name
        return part + (f"{whose[:80]}, {rng.said(r['posting_date'])} ({receipt})" if whose else f"Receipt {receipt}")

    def page_out_new(self, door, seen, body: dict) -> dict:
        """The allocation and its items, as they are ticked; nothing is worked out yet."""
        self.may_send(seen)
        warehouse, receipt, site = self.place_of(seen, body), rng.text(body.get("receipt")), seen.site
        codes = list(dict.fromkeys(c for c in body.get("items") or [] if isinstance(c, str)))
        if not codes:
            refuse("Tick at least one item.")
        if len(codes) > ITEMS_MAX:
            refuse(f"That is {len(codes):,} items, each size one. Send at most {ITEMS_MAX} at once.")
        items = site.items(codes)
        site.ranks(items)
        brought, units = self.brought(door, site, receipt, warehouse) if receipt else {}, site.units(items, codes)
        codes = sorted((c for c in codes if c in items.row and (not receipt or c in brought)), key=lambda c: (items.row[c].get("variant_of") or c, items.color_of(c), items.place(c)))
        called = {r["name"]: r.get("item_name") for r in by_names(lambda b: door.rows("Item", ["name", "item_name"], [["name", "in", b]]), {items.row[c].get("variant_of") for c in codes})}
        title = rng.text(body.get("title")) or (self.called_after(door, receipt) if receipt else f"{rng.text(body.get('group')) or 'Goods'}, {rng.said(site.today)}")
        doc = door.insert(rng.ALLOCATION, {"allocation_title": title[:140], "warehouse": warehouse, "receipt": receipt, "share_by": send.BY_ITEM if body.get("share_by") == send.BY_ITEM else send.BY_CATEGORY, "asked_by": seen.user})
        door.insert_many([{"doctype": rng.ALLOCATION_ITEM, "allocation": doc["name"], "item": c, "style": items.row[c].get("variant_of") or c, "style_name": called.get(items.row[c].get("variant_of")) or "", "color": items.color_of(c), "size": items.size_of(c), "place": n, "from_receipt": int(bool(receipt)), "received": brought.get(c, 0.0),
                           "send_percent": 100, "in_cases": int(c in units), "case_size": units[c][1] if c in units else 0, "case_unit": units[c][0] if c in units else ""} for n, c in enumerate(codes)])
        return {"name": doc["name"]}

    @staticmethod
    def head(door, name: str) -> dict:
        got = door.rows(rng.ALLOCATION, HEAD, [["name", "=", name]]) if name else []
        if not got:
            refuse("This allocation was not found. Pick another, or start a new one.")
        return got[0]

    @staticmethod
    def is_draft(doc: dict) -> bool:
        return doc.get("workflow_state") == rng.DRAFT

    @staticmethod
    def stands(doc: dict) -> str:
        """Why nothing on it can be changed: sent, canceled, or at a step the retailer put in between."""
        if doc.get("decided"):
            return NOT_DRAFT if doc["decided"] == send.SENT else "This was canceled. Start a new one."
        return f"It stands at {rng.text(doc['workflow_state']).replace(rng.PREFIX + ' ', '')}. To change it, open it under Store allocation, in the menu, and take the step under Actions that brings it back to Draft."

    @staticmethod
    def load(door, name: str, items=None) -> list:
        """The items of an allocation, or these of them; their stores are not read (``stores``)."""
        read = lambda more: door.rows(rng.ALLOCATION_ITEM, ITEM, [["allocation", "=", name], *more])      # noqa: E731
        return sorted(({**r, "stores": []} for r in (read([]) if items is None else by_names(lambda b: read([["name", "in", b]]), items))), key=lambda x: (rng.num(x["place"]), x["name"]))

    @staticmethod
    def stores(door, items: list, fields=STORE, *where) -> list:
        """The same items, each with its stores. A large chain's are 150,000 lines in all: those who need them read some items at a time."""
        t, of = rng.ALLOCATION_STORE, {x["name"]: x for x in items}
        for r in by_names(lambda b: door.rows(rng.ALLOCATION_ITEM, ["name as of", *(f"{child(t, f)} as {f}" for f in fields)], [["name", "in", b], *where]), of):
            if r.get("store"):
                of[r.pop("of")]["stores"].append(r)
        for x in items:
            x["stores"].sort(key=lambda s: s["store"])
        return items

    @staticmethod
    def keep(door, items: list) -> None:
        """The items saved, some at a time; the figures alone, never the record's own names."""
        at, size = [], 0
        parts = [at]
        for x in items:
            if at and size + len(x["stores"]) > STORE_ROWS:
                at, size = [], 0
                parts.append(at)
            at.append({"name": x["name"], **{k: x.get(k) for k in ("available", "received", "send_percent", "send_now", "send_typed", "least", "most", "in_cases", "goes_out", "stays", "wrong", "short", "placed_all", "even", "worked_at")}, "stores": [{k: s.get(k) for k in STORE} for s in x["stores"]]})
            size += len(x["stores"])
        for part in parts:
            if part and (lost := door.update_many(rng.ALLOCATION_ITEM, part)):
                raise TenantError(f"{len(lost)} items of an allocation could not be saved", 417)

    @staticmethod
    def brief(x: dict) -> dict:
        """An item as the page shows it, its stores left out."""
        return {k: x.get(k) for k in ITEM if k not in ("allocation", "worked_at", "from_receipt")} | {"may": send.can_send(x) if x.get("worked_at") else 0}

    def out_head(self, door, doc: dict) -> dict:
        transfers = door.doc(rng.ALLOCATION, doc["name"]).get("transfers") or [] if doc.get("decided") else []
        return {**{k: doc.get(k) or "" for k in ("name", "allocation_title", "warehouse", "receipt", "share_by", "how_far", "needs_look", "shared_again")}, "state": rng.text(doc["workflow_state"]).replace(f"{rng.PREFIX} ", ""), "draft": int(self.is_draft(doc)), "worked": int(rng.num(doc.get("worked"))), "rest_on": str(doc.get("rest_on") or "")[:10], "canceled": int(bool(doc.get("canceled_on")) or doc.get("decided") == rng.NO), "read_on": str(doc.get("read_on") or "")[:10],
                "sent": int(doc.get("decided") == send.SENT), "drafted": int(bool(doc.get("drafted_on"))), "transfers": [[r["store"], r.get("transfer") or "", rng.num(r.get("units")), rng.num(r.get("moved")), r.get("state") or ""] for r in transfers]}

    def page_out_show(self, door, seen, body: dict) -> dict:
        self.may_send(seen)
        doc = self.head(door, rng.text(body.get("name")))
        if doc.get("drafted_on") and not rng.num(doc.get("carried_out")) and not doc.get("canceled_on"):
            self.follow_one(door, seen.site, doc)            # looked at now, not as it was this morning
            doc = self.head(door, doc["name"])
        return {"doc": self.out_head(door, doc), "items": [self.brief(x) for x in self.load(door, doc["name"])], "open": self.out_list(door, seen.site.today)}

    def page_out_stores(self, door, seen, body: dict) -> dict:
        self.may_send(seen)
        return {"stores": {x["name"]: [[s[k] for k in STORE] for s in x["stores"]] for x in self.stores(door, self.load(door, rng.text(body.get("name")), self.names_of(body)))}}

    def page_out_who(self, door, seen, body: dict) -> dict:
        """[[a store, what it gets of the whole delivery, has, has coming, why nothing]], those that get most first, and what is said of those that get nothing. The site adds the lines up."""
        self.may_send(seen)
        doc, t, site = self.head(door, rng.text(body.get("name"))), rng.ALLOCATION_STORE, seen.site
        got = {r["store"]: r for r in door.rows(rng.ALLOCATION_ITEM, [f"{child(t, 'store')} as store", *(f"sum({child(t, f)}) as {f}" for f in ("ticked", "typed", "gets", "has", "coming", "a_week")), f"count({child(t, 'store')}) as lines"], [["allocation", "=", doc["name"]]], group_by="store") if r.get("store")}
        idle = {s for s, r in got.items() if not rng.num(r["ticked"])}
        notes = {r["store"]: r["note"] for r in door.rows(rng.ALLOCATION_ITEM, [f"{child(t, 'store')} as store", f"{child(t, 'note')} as note", f"count({child(t, 'store')}) as lines"], [["allocation", "=", doc["name"]], [t, "ticked", "=", 0]], group_by="store, note") if r.get("note")} if idle else {}
        company = (site.stores.get(doc["warehouse"]) or {}).get("company")
        shops = {s for s, w in site.stores.items() if rng.num(w.get("custom_is_retail_store")) and w.get("company") == company and s != doc["warehouse"]}
        rows = [[s, rng.num((r := {**(got.get(s) or {}), "note": notes.get(s)}).get("gets")), rng.num(r.get("has")), rng.num(r.get("coming")), send.nothing_why(r)] for s in sorted(shops | set(got))]
        return {"rows": sorted(rows, key=lambda r: (-r[1], r[0])), "said": send.nothing_said([(r[0], r[4]) for r in rows])}

    def page_out_picks(self, door, seen, body: dict) -> dict:
        """What the warehouse picks by: [[a store, the item, its color, its size, its code, how many]], a store at a time, each item's sizes in their own order. Read when it is asked for: a large chain's are a hundred thousand lines."""
        self.may_send(seen)
        doc, t = self.head(door, rng.text(body.get("name"))), rng.ALLOCATION_STORE
        items, lines = together([lambda: self.load(door, doc["name"]), lambda: door.rows(rng.ALLOCATION_ITEM, ["item", f"{child(t, 'store')} as store", f"{child(t, 'gets')} as gets"], [["allocation", "=", doc["name"]], [t, "gets", ">", 0]], limit=PICKS_MAX + 1)])
        if len(lines) > PICKS_MAX:
            refuse(f"This delivery is more than {PICKS_MAX:,} lines, too many to copy. Each store's transfer lists its own.")
        about = {x["item"]: (send.shoe(x), rng.text(x.get("color")), k, rng.text(x.get("size"))) for k, x in enumerate(items)}
        return {"list": [[s, name, color, size, i, q] for s, (name, color, _k, size), i, q in sorted((r["store"], about[r["item"]], r["item"], rng.num(r["gets"])) for r in lines if r["item"] in about)]}

    @staticmethod
    def names_of(body: dict) -> list:
        return [x for x in body.get("items") or [] if isinstance(x, str)][:100]

    # ---- worked out --------------------------------------------------------------------------------------------------------

    def page_out_work(self, door, seen, body: dict) -> dict:
        """As much as one call may take. ``since``: read and worked out at or after this, a store or an item is not done again; the figures a
        person typed stand."""
        self.may_send(seen)
        doc, start, site = self.head(door, rng.text(body.get("name"))), time.monotonic(), seen.site
        if not self.is_draft(doc):
            refuse(self.stands(doc))
        by = body.get("share_by") if body.get("share_by") in (send.BY_CATEGORY, send.BY_ITEM) else doc["share_by"]
        since, was = rng.text(body.get("since")) or seen.clock(), json.loads(doc.get("weights") or "{}")
        items = self.load(door, doc["name"])
        if not items:
            refuse("It has no items.")
        todo = [x for x in items if rng.text(x.get("worked_at")) < since]
        every = site.items({x["style"] for x in items} | {x["item"] for x in items})
        ranged = self.in_range(site, every, [x["item"] for x in items if x["item"] in every.row], doc["warehouse"])
        stores = {s for x in ranged.values() for s in x}
        mine = {x["item_group"] for x in items if x.get("item_group")}
        weights = was if was.get("since") == since else {"since": since, "by": by, "week": {}, "group": site.group_of(mine)}
        left = sorted(stores - set(weights["week"]))
        about = {r["name"]: r["item_group"] for r in by_names(lambda b: door.rows("Item", ["name", "item_group"], [["item_group", "in", b]]), mine)} if left and by != send.BY_ITEM else {}
        while left and time.monotonic() - start < WORK_S:
            some, left = left[:3], left[3:]
            weights["week"].update(self.weeks(site, some, weights, items, every, about))
        door.update(rng.ALLOCATION, doc["name"], {"weights": json.dumps(weights), "share_by": by, "worked": 0})
        while not left and todo and time.monotonic() - start < WORK_S:
            some, todo = todo[:AT_ONCE], todo[AT_ONCE:]
            can, has = site.goods({x["item"] for x in some}, doc["warehouse"])
            for x in self.stores(door, some):
                x.update(available=can.get(x["item"], 0.0), worked_at=since, stores=self.stores_of(x, ranged.get(x["item"]) or {}, has, weights))
                send.set_send(x)
                send.split(x)
            self.keep(door, some)
            for x in some:
                x["stores"] = []
        done = not left and not todo
        if done:
            door.update(rng.ALLOCATION, doc["name"], {"worked": 1, "read_on": site.today.isoformat()})
        return {"since": since, "stores": [len(stores) - len(left), len(stores)], "items": [len(items) - len(todo), len(items)], "done": int(done)}

    @staticmethod
    def key(x: dict) -> str:
        return json.dumps([x["style"], rng.fold(x.get("color"))])

    def weeks(self, site: Site, stores: list, weights: dict, items: list, every: rng.Items, about: dict) -> dict:
        """{store: {a category of the delivery: a week of what it sold of it}}, or, by the item, {store: {a style and color: a week of it, its sizes together}}. A store's report is run once, for the smallest item
        group that holds the whole delivery, and added up by ``about`` {item: its category}: a truck of six categories takes no longer than one of one."""
        last = site.today - datetime.timedelta(days=1)
        first = last - datetime.timedelta(days=(send.ITEM_DAYS if weights["by"] == send.BY_ITEM else send.CATEGORY_DAYS) - 1)
        lines = site.sold(stores, weights["group"], first, last, set(about) or {z for s in {x["style"] for x in items} for z in every.opened(s)}, time.monotonic() + REPORT_MOST_S)
        if weights["by"] != send.BY_ITEM:
            out = {s: dict.fromkeys(about.values(), 0.0) for s in stores}
            for s, got in lines.items():
                for i, r in got.items():
                    out[s][about[i]] += rng.a_day(r, first, last) * 7 if rng.num(r.get("sold")) > 0 else 0
            return {s: {g: round(w, 3) for g, w in x.items()} for s, x in out.items()}
        options = {self.key(x): x for x in items}
        return {s: {k: round(w, 3) for k, x in options.items() if (w := rng.week_at(x["style"], s, every, lines, first, last, x.get("color") or "", rng.a_day))} for s in stores}

    def stores_of(self, x: dict, ranged: dict, has: dict, weights: dict) -> list:
        """The stores of one item, with what a person ticked and typed before."""
        was, out = {s["store"]: s for s in x["stores"]}, []
        for s, (most, tick, note) in ranged.items():
            w, old = weights["week"].get(s) or {}, was.get(s)
            w = w.get(self.key(x) if weights["by"] == send.BY_ITEM else x.get("item_group") or "")
            there, coming = has.get((x["item"], s)) or (0.0, 0.0)
            out.append({"store": s, "ticked": int(rng.num(old["ticked"])) if old else int(tick), "a_week": rng.num(w), "has": there, "coming": coming, "most": most,
                        "gets": rng.num(old["gets"]) if old else 0.0, "typed": int(rng.num(old["typed"])) if old else 0, "ends_with": 0.0, "note": note})
        return out

    # ---- a person's own figures ----------------------------------------------------------------------------------------------

    def page_out_set(self, door, seen, body: dict) -> dict:
        """What was typed for an item, or for all the sizes on a row; a store ticked or not; a store's own figure. Everything but that last shares the item out again."""
        self.may_send(seen)
        doc = self.head(door, rng.text(body.get("name")))
        if "rest_on" in body and not doc.get("canceled_on"):      # her own note of a day: it stands to be changed after the goods were sent too
            door.update(rng.ALLOCATION, doc["name"], {"rest_on": rng.day(body["rest_on"]).isoformat() if rng.day(body["rest_on"]) else None})
            return {"items": [], "stores": {}, "said": ""}
        if not self.is_draft(doc):
            refuse(self.stands(doc))
        if title := rng.text(body.get("title")):
            door.update(rng.ALLOCATION, doc["name"], {"allocation_title": title[:140]})
        items, told = self.stores(door, self.load(door, doc["name"], self.names_of(body))), []
        put, store = {k: max(0.0, rng.num(v)) for k, v in (body.get("set") or {}).items() if k in TYPED}, rng.text(body.get("store"))
        for x in items:
            if "send_now" in put:
                x["send_typed"] = 1
                if put["send_now"] > rng.num(x["available"]):
                    told.append(f"{send.called(x)}: {rng.n(x['available'])} can be sent, so that is what goes.")
            elif "send_percent" in put:
                x["send_typed"] = 0
            x.update(put)
            if put.get("in_cases"):                          # what was typed one by one is whole cases from now on
                u = send.unit_of(x)
                for s in x["stores"]:
                    s["gets"] = round(rng.num(s["gets"]) / u) * u
            if store and (one := next((s for s in x["stores"] if s["store"] == store), None)):
                if "ticked" in body:
                    if bool(rng.num(one["ticked"])) != bool(body["ticked"]):      # a size that stands so already keeps what was typed
                        one.update(ticked=int(bool(body["ticked"])), typed=0)
                else:
                    told.append(send.typed(x, store, body.get("gets")))
                    continue
            send.set_send(x)
            send.split(x)
        self.keep(door, items)
        return {"items": [self.brief(x) for x in items], "stores": {x["name"]: [[s[k] for k in STORE] for s in x["stores"]] for x in items}, "said": " ".join(t for t in told if t)}

    # ---- sent ------------------------------------------------------------------------------------------------------------------

    def page_out_send(self, door, seen, body: dict) -> dict:
        """The press *Send to the warehouse*: the workflow's own step, then the drafts."""
        self.may_send(seen)
        doc, end = self.head(door, rng.text(body.get("name"))), time.monotonic() + SEND_S
        if not self.is_draft(doc):
            refuse(self.stands(doc))
        if not rng.num(doc.get("worked")):
            refuse("Press Work it out first.")
        items = self.load(door, doc["name"])
        if wrong := [f"{send.called(x)}: {x['wrong']}" for x in items if x.get("wrong")]:
            return {"sent": 0, "said": f"Put {rng.many(len(wrong), 'item')} right first.", "look": wrong[:50]}
        if not any(rng.num(x["goes_out"]) for x in items):
            refuse("No store gets anything yet, so there is nothing to send.")
        if doc.get("rest_on") and not doc.get("receipt") and not any(send.can_send(x) > rng.num(x["goes_out"]) + 1e-6 for x in items):      # she held a part back, and then sent it all
            door.update(rng.ALLOCATION, doc["name"], {"rest_on": None})
        title = rng.text(body.get("title"))
        if title and title != doc["allocation_title"]:
            door.update(rng.ALLOCATION, doc["name"], {"allocation_title": title[:140]})
        try:
            door.call("apply_workflow", doc=json.dumps({"doctype": rng.ALLOCATION, "name": doc["name"]}), action=rng.SEND_OUT)
        except TenantError as e:
            if e.code is None:
                raise
            if not self.is_draft(now := self.head(door, doc["name"])):      # pressed twice
                refuse(self.stands(now))
            return {"sent": 0, "said": "This site's workflow no longer lets the app take the step Send to the warehouse. Open it under Store allocation, in the menu, and take the next step under Actions.", "look": []}
        doc = self.head(door, doc["name"])
        if doc.get("decided") != send.SENT:                  # a step the retailer put in between
            return {"sent": 0, "waits": 1, "said": f"It stands at {rng.text(doc['workflow_state']).replace(rng.PREFIX + ' ', '')}. The transfers are drafted once it is sent to the warehouse: the next step is under Actions, on the record.", "look": []}
        try:
            self.draft_out(door, seen.site, doc, end)
        except (Late, TenantError) as e:
            print(json.dumps({"draft_out": str(e)[:200]}), flush=True)      # the pass goes on with it
        doc = self.head(door, doc["name"])
        look = [w for w in rng.text(doc.get("shared_again")).split("\n") + rng.text(doc.get("needs_look")).split("\n") if w]
        return {"sent": 1, "said": doc["how_far"].split(" Read at ")[0] if doc.get("drafted_on") else "The transfers are being drafted, usually within five minutes. You can close this.", "look": look}

    def send_out(self, door, site: Site, end: float) -> int:
        """The allocations that stand sent and are not drafted yet."""
        todo = door.rows(rng.ALLOCATION, HEAD, [["decided", "=", send.SENT], ["drafted_on", "is", "not set"], ["canceled_on", "is", "not set"]], order_by="modified asc")
        return sum(self.draft_out(door, site, doc, end) for doc in todo)

    def claimed(self, door, doc: dict) -> bool:
        """One at a time: the press and the pass may both find it. The site refuses the second of two that read the same record."""
        now, held = int(self.now()), rng.num(doc.get("drafting"))
        if held and now - held < CLAIM_S:
            return False
        try:
            door.update(rng.ALLOCATION, doc["name"], {"drafting": str(now), "modified": doc["modified"]})
        except TenantError as e:
            if e.kind == "TimestampMismatchError":
                return False
            raise
        return True

    def draft_out(self, door, site: Site, doc: dict, end: float) -> int:
        """The drafts of one allocation, a store at a time; what a cut-off pass made is found by the allocation it names."""
        if not self.claimed(door, doc):
            return 0
        name, count, rows = doc["name"], 0, door.doc(rng.ALLOCATION, doc["name"]).get("transfers") or []
        rows = [{k: r.get(k) for k in ("transfer", "store", "part", "items", "units", "moved", "state", "still")} for r in rows]
        put = lambda **more: door.update(rng.ALLOCATION, name, {"transfers": rows, **more})      # noqa: E731
        try:
            items = self.load(door, name)
            if not rng.num(doc.get("checked")):
                self.read_again(door, site, doc, items)
                put(checked=1)
            self.stores(door, items, ("store", "gets"), [rng.ALLOCATION_STORE, "gets", ">", 0])
            made = {}
            for r in door.rows(SE, ["name", f"{rng.FOR_STORE} as store", f"{child(SED, 'item_code')} as item"], [[rng.SENT_FROM, "=", name], ["docstatus", "<", 2]]):
                made.setdefault((r["store"], r["item"]), r["name"])
            done = {(r["store"], int(rng.num(r["part"]))) for r in rows if r.get("transfer")}
            company = (site.stores.get(doc["warehouse"]) or {}).get("company")
            for store, parts in send.lots(items).items():
                for n, lot in enumerate(parts, start=1):
                    if (store, n) in done:                   # drafted already, whatever became of it since
                        continue
                    if time.monotonic() > end:
                        raise Late
                    row = next((r for r in rows if (r["store"], int(rng.num(r["part"]))) == (store, n)), None)
                    if not row:
                        rows.append(row := {"store": store, "part": n})
                    row.update(items=len(lot), units=round(sum(q for _x, q in lot), 3), moved=0)
                    try:
                        row.update(transfer=made.get((store, lot[0][0]["item"])) or door.insert(SE, send.body(doc, company, store, lot))["name"], state=send.DRAFTED, still=1)
                        count += 1
                    except TenantError as e:
                        if e.code != 417:
                            raise
                        row.update(transfer="", state=f"{send.REFUSED}{e.words or 'iVendNext gave no reason.'}"[:140], still=1)
            if doc.get("receipt") and not self.brought(door, site, doc["receipt"], doc["warehouse"]):      # the last of the receipt: no day stands for a rest there is not
                door.update_many(rng.ALLOCATION, [{"name": r["name"], "rest_on": None} for r in door.rows(rng.ALLOCATION, ["name"], [["receipt", "=", doc["receipt"]], ["warehouse", "=", doc["warehouse"]], ["rest_on", "is", "set"]])])
            put(drafting="", drafted_on=str(doc.get("drafted_on") or "")[:10] or site.today.isoformat(), followed_on=site.today.isoformat(), how_far=self.far(rows, site), needs_look=send.to_look_at(rows, None, site.today), carried_out=int(not any(rng.num(r["still"]) for r in rows)))
        except (Late, TenantError):
            put(drafting="")
            raise
        return count

    def read_again(self, door, site: Site, doc: dict, items: list) -> None:
        """The stock as it is now, the warehouse's and the stores', and what the receipt has left (``send.again``). What changed is said on the allocation
        as each part is saved, so that a call cut off between two parts loses no word."""
        out, todo = [w for w in rng.text(doc.get("shared_again")).split("\n") if w], [x for x in items if rng.num(x["goes_out"]) or rng.num(x["short"])]
        left = self.brought(door, site, doc["receipt"], doc["warehouse"], doc["name"]) if doc.get("receipt") else {}
        while todo:
            some, todo = todo[:AT_ONCE], todo[AT_ONCE:]
            can, has = site.goods({x["item"] for x in some}, doc["warehouse"], doc["name"])
            changed = {}
            for x in self.stores(door, some):
                there = can.get(x["item"], 0.0) if rng.num(x["send_typed"]) or not rng.num(x["from_receipt"]) else min(can.get(x["item"], 0.0), left.get(x["item"], 0.0))
                if said := send.again(x, there, {s: v for (i, s), v in has.items() if i == x["item"]}):
                    changed[x["name"]] = said
            if changed:
                self.keep(door, [x for x in some if x["name"] in changed])
                out += changed.values()
                door.update(rng.ALLOCATION, doc["name"], {"shared_again": "\n".join(out[:SAID]) + (f"\nAnd {len(out) - SAID:,} more items. Each says what it sends, under Store allocation item." if len(out) > SAID else "")})
            for x in some:
                x["stores"] = []

    # ---- what became of them -----------------------------------------------------------------------------------------------------

    def follow_out(self, door, site: Site, end: float) -> int:
        """For each allocation whose transfers are not all in: once a day, and again within one pass of a transfer of it that moved."""
        todo = door.rows(rng.ALLOCATION, HEAD, [["drafted_on", "is", "set"], ["carried_out", "=", 0], ["canceled_on", "is", "not set"]])
        today = lambda d: str(d.get("followed_on") or "")[:10] >= site.today.isoformat()      # noqa: E731
        moved = site.touched(SE, rng.SENT_FROM, [d["name"] for d in todo if today(d)])
        todo = [d for d in todo if not today(d) or d["name"] in moved]
        for doc in todo:
            if time.monotonic() > end:
                raise Late
            if not today(doc) and any(send.REFUSED in rng.text(r.get("state")) for r in door.doc(rng.ALLOCATION, doc["name"]).get("transfers") or []):
                self.draft_out(door, site, doc, end)         # one the site refused is tried again the next day
            self.follow_one(door, site, doc)
        return len(todo)

    def as_read(self, site: Site) -> str:
        """What was read is said with its time: 10 drafts stood on a delivery whose first five were submitted by then."""
        now = datetime.datetime.fromtimestamp(self.now(), site.zone)
        return f"Read at {now:%H:%M} on {rng.said(now.date())}."

    def far(self, rows: list, site: Site) -> str:
        return (send.how_far(rows) + (f" {self.as_read(site)}" if any(rng.num(r["still"]) for r in rows) else ""))[:140]

    def follow_one(self, door, site: Site, doc: dict) -> None:
        now, entries, rows = door.doc(rng.ALLOCATION, doc["name"]), self.entries(door, doc["name"]), []
        after = {e["amended_from"]: n for n, e in entries.items() if e.get("amended_from")}
        for r in now.get("transfers") or []:
            r = {k: r.get(k) for k in ("transfer", "store", "part", "items", "units", "moved", "state", "still")}
            while r.get("transfer") in after:                # canceled and amended: it goes on under its new number
                r["transfer"] = after[r["transfer"]]
            if r.get("transfer"):
                r.update(send.became(entries.get(r["transfer"])))
            rows.append(r)
        door.update(rng.ALLOCATION, doc["name"], {"transfers": rows, "followed_on": site.today.isoformat(), "how_far": self.far(rows, site), "needs_look": send.to_look_at(rows, rng.day(now.get("drafted_on")), site.today), "carried_out": int(not any(rng.num(r["still"]) for r in rows))})

    @staticmethod
    def entries(door, name: str) -> dict:
        """{number: the transfer of this allocation as it stands, with its items}."""
        out: dict = {}
        for r in door.rows(SE, ["name", "docstatus", "amended_from", "add_to_transit as transit", "per_transferred as came", "posting_date as day", f"{child(SED, 'item_code')} as item", f"{child(SED, 'transfer_qty')} as qty"], [[rng.SENT_FROM, "=", name]]):
            e = out.setdefault(r["name"], {**r, "units": 0.0, "items": set()})
            e["units"] += rng.num(r.get("qty"))
            e["items"].add(r.get("item"))
        return out

    def canceled_out(self, door, site: Site, end: float) -> int:
        """The drafts of a canceled allocation go; one already submitted, or one the warehouse added an item to, is named."""
        todo = [d for d in door.rows(rng.ALLOCATION, HEAD, [["decided", "=", rng.NO], ["canceled_on", "is", "not set"]]) if int(self.now()) - rng.num(d.get("drafting")) >= CLAIM_S]      # one still being drafted waits for the next pass
        for doc in todo:
            entries, ours = self.entries(door, doc["name"]), {r["item"] for r in self.load(door, doc["name"])}
            drafts = {n for n, e in entries.items() if rng.num(e["docstatus"]) == 0}
            gone = {n for n in drafts if entries[n]["items"] <= ours}
            for n in sorted(gone):
                door.delete(SE, n)
            left, kept = sorted(n for n, e in entries.items() if rng.num(e["docstatus"]) == 1), sorted(drafts - gone)
            look = [f"{rng.many(len(left), 'transfer')} {'was' if len(left) == 1 else 'were'} submitted before this was canceled: {rng.named(left)}. The goods are the store's."] * bool(left) + [f"{rng.named(kept)}: somebody added an item, so {'it was' if len(kept) == 1 else 'they were'} left. Delete {'it' if len(kept) == 1 else 'them'} if the goods are not to go."] * bool(kept)
            rows = [{**{k: r.get(k) for k in ("transfer", "store", "part", "items", "units", "moved", "state", "still")}, **({"state": send.DELETED} if r.get("transfer") in gone else {}), "still": int(r.get("transfer") in kept)} for r in door.doc(rng.ALLOCATION, doc["name"]).get("transfers") or []]
            door.update(rng.ALLOCATION, doc["name"], {"canceled_on": site.today.isoformat(), "drafting": "", "transfers": rows, "needs_look": "\n".join(look), "how_far": f"Canceled: {rng.many(len(gone), 'draft')} deleted" + (f", {len(left)} submitted before." if left else ".") if entries else "Canceled: no transfer was drafted."})
        return len(todo)

    @staticmethod
    def old_allocations(door, site: Site, end: float) -> int:
        """The items of an allocation finished over a year ago go, as an old change's notices do."""
        before = (site.today - datetime.timedelta(days=KEEP_DAYS)).isoformat()
        done = [r["name"] for q in (["carried_out", "=", 1], ["canceled_on", "is", "set"]) for r in door.rows(rng.ALLOCATION, ["name"], [q, ["creation", "<", before]])]
        old = by_names(lambda b: door.rows(rng.ALLOCATION_ITEM, ["name"], [["allocation", "in", b]]), done)[:50]
        for r in old:
            door.delete(rng.ALLOCATION_ITEM, r["name"])
        return len(old)
