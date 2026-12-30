"""S94 — first orders: a range change's first quantities as draft requests, and what becomes of them. A part of the service
(``app.Service``), in a file of its own; ``buy.py`` holds the sums and the words.

    at the send      each line with a first order gets the figures of its share rule and its size curve (made here the first time, and reused), what a store gets of
                     each size is fixed on the store's notice, and what a warehouse must buy on the warehouse's own
    at the approval  ``draft_first``: one draft request a store to buy, one a warehouse to move from, and one a warehouse for what it
                     buys. **Drafts only: the app's user has no right to submit one**
    once a day, and after one has moved    ``follow_first``: what became of each. The day its goods have arrived, the item's reorder level may start
    POST /rng/start  *Start the levels now*, on a change or a notice: for a level whose first order was deleted, closed with none
                     delivered, or submitted with nothing arrived a week after its day. Nothing else starts it
    POST /rng/sizes  *Read the sizes*, on a size curve
"""

from __future__ import annotations

import datetime
import time

import buy
import rng
from retailer import PRESS_S, REQUESTS, Late, Site, TenantError, Wrong, batches, by_names, child, together
from trading import INVOICE, TILL

FIRST = ["item", "ranged_item", "color", "does", "result", "waits", *(k for k in rng.NO_FIRST if k != "waits"), "request", "arrived"]
MR, MRI, PO, POI = "Material Request", "Material Request Item", "Purchase Order", "Purchase Order Item"
NOTICES = 5                          # notices read at once: up to a thousand lines each
MOVED_S = 60                         # how long one pass goes on beginning to read changes again whose requests have moved
KEEP_LOOK_DAYS = 14                  # what a person should look at stays this long on a change that is carried out
SOLD_OFF_S, HALF = 600, 1200         # how long a reading of what was sold off answers; and the items' and the stores' names of its address, side by side
FEW_STORES = 6                       # a size curve of this many stores is read while the planner waits


class FirstOrders:
    """``Service`` gives ``now``."""

    # ---- at the send -----------------------------------------------------------------------------------------------------

    def first_basis(self, door, site: Site, doc: dict, lines: list, items: rng.Items, report: dict, first, last, page: set | None = None, wrong_: dict | None = None) -> buy.First | None:
        """Everything a first order is worked out from; None where no line has one. ``page``: for the page, which saves nothing here: the
        lines whose sizes are shown in full, for which it is read where a size ever came. A line that cannot be worked out is then
        left out, and ``wrong_`` {its name: why}."""
        asked = [x for x in lines if buy.asks(x)]
        if not asked:
            return None
        site.ranks(items)
        self.by_rules(door, asked)
        curves = self.curves(door, site, asked, items, report, first, last, page)
        wrong = buy.problems(lines, items, site.clusters, site.stores, curves, bool(rng.num(doc.get("starting_range"))), site.today)
        if page is not None:
            wrong_.update(w.split(": ", 1) for w in wrong)
            for x in asked:
                x["first_order"] = "" if x["name"] in wrong_ else x["first_order"]
            asked = [x for x in asked if x["name"] not in wrong_]
        elif wrong:
            door.update_many(rng.LINE, [{"name": x["name"], "size_curve": x["curve"]} for x in asked if x.get("curve")])      # where she types the shares
            raise Wrong(wrong)
        codes = {z for x in asked for z in items.opened(x["item"], x.get("color") or "")}
        stores = {s for x in asked for s in rng.scope(x, site.clusters)}
        units, supplied, (taken, waiting), (prices, money), open_, costs = together([lambda: site.units(items, codes), lambda: site.supplied(items, codes), lambda: site.requested(codes), lambda: site.prices(codes, stores),
                                                                              lambda: site.open_firsts(codes, doc["name"]), lambda: self.costs_of(door, site, codes, stores)])
        week, by_store, cuts = {}, {}, {}
        for name, (pace, cut) in self.paces(door, site, asked, items, report, first, last).items():
            week[name], cuts[name] = pace, cut
        for x in asked:
            like, color = self.like_of(x)
            if buy.by_share(x) and rng.text(x.get("share_by")) == buy.BY_SIMILAR:
                by_store[x["name"]] = {s: rng.week_at(like, s, items, report, first, last, color, rng.over_days) for s in rng.scope(x, site.clusters)}
        return buy.First(site.weeks, curves, units, supplied, taken, waiting, open_, prices, money, week, page is not None, by_store, costs, cuts)

    # ---- a week's sales, without a clearance ---------------------------------------------------------------------------------

    def pace_of(self, door, site: Site, items: rng.Items, like: str, color: str, stores: set, report: dict, first, last) -> tuple[float, dict | None]:
        """(a week of an item's sales in a store that sold it, the days it was sold off left out; those days). A buy for so many weeks is for weeks at full price."""
        cut = self.sold_off(door, site, [(items.opened(like, color), stores)], first, last)[0]
        # its rate leaves out the empty days after a sell-off too: they are never taken out twice
        weeks = [w for s in stores if (w := rng.week_at(like, s, items, report, first, last, color, rng.over_days if cut else rng.pace)) > 0]
        return round(sum(weeks) / len(weeks) * (cut["rate"] if cut else 1), 4) if weeks else 0.0, cut

    def sold_off(self, door, site: Site, asked: list, first, last) -> list:
        """What ``buy.cleared`` says of each (items, stores) asked: their sales by item, day and price, added up by the site. The items of the same stores are read together, so that a change of two hundred lines
        in five clusters is five readings. Kept in this process for ten minutes: a planner types many quantities."""
        base, now = door.base, time.monotonic()
        key = lambda codes, stores: (base, "sold off", tuple(sorted(codes)), tuple(sorted(stores)), first, last)      # noqa: E731
        have, new = {k: v for k, v in self.looked.items() if now - v[0] <= SOLD_OFF_S}, {}
        for codes, stores in asked:
            if key(codes, stores) not in have:
                new.setdefault(tuple(sorted(stores)), {})[tuple(sorted(codes))] = codes
        line = {kind: self.sales_of_kind(kind, "")[0] for kind in (TILL, INVOICE)}
        for stores, wanted in new.items():
            reads = [(c, k, i, s) for c in sorted({(site.stores.get(s) or {}).get("company") for s in stores} - {None, ""}) for k in line for i in batches({z for codes in wanted for z in codes}, HALF) for s in batches(stores, HALF)]
            rows = together([lambda c=c, k=k, i=i, s=s: [{**r, "item": (c, r["code"])} for r in self.sales_rows(door, k, c, first, last, {"code": child(line[k], "item_code"), "day": "posting_date", "price": child(line[k], "base_net_rate")}, [["item_code", "in", i], ["warehouse", "in", s]])]
                             for c, k, i, s in reads], 6)
            by: dict = {}
            for r in (r for part in rows for r in part):
                by.setdefault(r["code"], []).append(r)
            for codes in wanted:
                have[key(codes, stores)] = (now, buy.cleared([r for z in codes for r in by.get(z, ())], last))
        self.looked = {**self.looked, **have} if new else self.looked
        return [have[key(codes, stores)][1] for codes, stores in asked]

    @staticmethod
    def like_of(line: dict) -> tuple[str, str]:
        """(the item whose sales a line goes by, the color of it)."""
        return (line["similar_item"], line.get("similar_color") or "") if line.get("similar_item") else (line["item"], line.get("color") or "")

    def paces(self, door, site: Site, lines: list, items: rng.Items, report: dict, first, last) -> dict:
        """{a line's name: ``pace_of`` what it goes by}, read together."""
        at = {x["name"]: (self.like_of(x), self.curve_stores(site, self.place(site, x))) for x in lines}
        self.sold_off(door, site, [(items.opened(*like), stores) for like, stores in at.values()], first, last)
        return {n: self.pace_of(door, site, items, *like, stores, report, first, last) for n, (like, stores) in at.items()}

    def costs_of(self, door, site: Site, codes: set, stores: set) -> tuple[dict, str]:
        """({item: what one costs to buy}, the money), as open to buy counts a buy; nothing where the stores keep their books in more than one money."""
        firms, money = self.one_money(door, site, stores)
        return (self.otb_priced(door, site, firms[0], codes)[1], money) if money else ({}, "")

    @staticmethod
    def by_rules(door, lines: list) -> None:
        """A line that names a share rule takes the rule's figures once, where it has none of its own (``buy.of_rule``)."""
        named = [x for x in lines if buy.by_share(x) and x.get("share_rule")]
        rules = {r["name"]: r for r in by_names(lambda b: door.rows(rng.RULE, ["name", *buy.OF_A_RULE], [["name", "in", b]]), {x["share_rule"] for x in named})}
        for x in named:
            if x["share_rule"] in rules:
                x["by_rule"] = buy.of_rule(x, rules[x["share_rule"]])
                x.update(x["by_rule"])

    @staticmethod
    def place(site: Site, line: dict) -> dict:
        """Where a line's sizes are read: its cluster's stores, or those of the store's cluster; a store in none, alone."""
        cluster = line.get("cluster") or next((c for c in sorted(site.clusters) if line["store"] in site.clusters[c]), "")
        return {"cluster": cluster, "store": "" if cluster else line["store"]}

    def curves(self, door, site: Site, lines: list, items: rng.Items, report: dict, first, last, page: set | None = None) -> dict:
        """{a line's name: its size curve}, for the lines of a style. The one the planner picked; else the line's own: made here the
        first time from the similar item's sales or, without one, the item's own, and read again at each send, where the shares a person
        typed on it stand. **Each line has one of its own**, so a share typed for one color or one cluster moves no other. ``page``: nothing
        is saved, and where a size ever came is read for these lines alone."""
        # a style made in colors alone has nothing to split: a bag, a scarf
        sized, out, came = [x for x in lines if any(items.size_of(z) for z in items.opened(x["item"], x.get("color") or ""))], {}, {}
        mine = {r["pair_key"]: r["name"] for r in by_names(lambda b: door.rows(rng.CURVE, ["name", "pair_key"], [["pair_key", "in", b]]), {x["name"] for x in sized})}
        for x in sized:
            own = mine.get(x["name"])
            doc = door.doc(rng.CURVE, own) if own else {}
            stands = doc.get("item_group") or doc.get("copied_from")      # its own, read from a whole category or copied from another
            if x.get("size_curve") and x["size_curve"] != own or stands:
                doc = doc if stands and x.get("size_curve") in (own, None, "") else door.doc(rng.CURVE, x["size_curve"])
                c = buy.Curve(buy.of_record(doc.get("sizes")), called="its size curve" if doc["name"] == own else f"the size curve {doc.get('curve_title') or doc['name']}")
                if not c.rows:
                    c.wrong.append("it has no sizes yet: open it and press Read the sizes")
                elif page is None and any(rng.num(r.get("share")) != f["share"] or rng.text(r.get("note")) != f["note"] for r, f in zip(doc["sizes"], c.figures())):
                    door.update(rng.CURVE, doc["name"], {"modified": doc["modified"], **self.read_out(c)})      # a share typed since: it shows what is used
            else:
                source, color = (x["similar_item"], x.get("similar_color") or "") if x.get("similar_item") else (x["item"], x.get("color") or "")
                where = self.place(site, x)
                same = (doc.get("item"), rng.fold(doc.get("color")), doc.get("cluster") or "", doc.get("store") or "") == (source, rng.fold(color), where["cluster"], where["store"])
                yours = {rng.fold(r["size"]): r.get("yours") for r in doc.get("sizes") or []} if same else {}
                sizes, stores = items.opened(source, color), self.curve_stores(site, where)
                if (source, color) not in came and (page is None or x["name"] in page):
                    came[source, color] = site.came(sizes, last)
                c = buy.Curve(buy.curve_rows(items, sizes, report, came.get((source, color), {}), stores, (last - first).days + 1, yours), len(stores))
                if page is not None:
                    x["curve"], out[x["name"]] = own or "", c
                    continue
                body = {"curve_title": f"{items.named_as(x)} at {x.get('store') or x.get('cluster')}"[:140], "item": source, "color": color, "cluster": where["cluster"] or None, "store": where["store"] or None, "sales_from": first.isoformat(), "sales_to": last.isoformat(),
                        "read_on": site.today.isoformat(), **self.read_out(c)}
                doc = door.update(rng.CURVE, own, {"modified": doc["modified"], **body}) if own else door.insert(rng.CURVE, {"pair_key": x["name"], **body})
                doc = {"name": own, **(doc or {})}
            x["curve"], out[x["name"]] = doc["name"], c
        return out

    @staticmethod
    def read_out(curve: buy.Curve) -> dict:
        return {"sizes": curve.figures(), "sold": curve.sold, "what_to_know": curve.words()}

    # ---- a size curve --------------------------------------------------------------------------------------------------------

    def sizes(self, door, name: str, user: str) -> tuple[str, str]:
        """The press *Read the sizes*: what each size sold; the shares a person typed stand, and the others share what is left."""
        end = time.monotonic() + PRESS_S
        site, doc = Site(door, self.now()), door.doc(rng.CURVE, name)
        if not doc.get("item") and not doc.get("item_group"):
            return "Name what to read it from first: an item, or a whole category. Save, and press again.", "warning"
        stores = self.curve_stores(site, doc)
        if not stores:
            return "Name a cluster, or one store. Save, and press again.", "warning"
        if len(stores) <= FEW_STORES:
            try:
                curve = self.read_curve(door, site, doc, end)
                return f"Read: {rng.n(curve.sold)} sold in {rng.many(len(stores), 'store')}." + (f" {curve.words()}" if curve.words() else ""), "warning" if curve.words() else "success"
            except Late:
                pass
        door.update(rng.CURVE, name, {"asked": 1})
        return f"The sales of {rng.many(len(stores), 'store')} are being read, usually within ten minutes. They will stand beside each size.", "info"

    @staticmethod
    def curve_stores(site: Site, doc: dict) -> set:
        return set(site.clusters.get(doc["cluster"], ())) if doc.get("cluster") else {doc["store"]} & set(site.stores) if doc.get("store") else set()

    def read_curve(self, door, site: Site, doc: dict, end: float) -> buy.Curve:
        last = min(rng.day(doc.get("sales_to")) or site.today, site.today - datetime.timedelta(days=1))
        first = min(rng.day(doc.get("sales_from")) or last - datetime.timedelta(days=rng.DAYS - 1), last)
        whole = doc.get("item_group")                        # a category typed on it wins over the item: that one sold too few
        items = site.group_items(whole) if whole else site.items({doc["item"]})
        site.ranks(items)
        sizes, stores = [z for zs in items.sizes.values() for z in zs] if whole else items.opened(doc["item"], doc.get("color") or ""), self.curve_stores(site, doc)
        report = site.sold(stores, site.group_of({(items.row.get(z) or {}).get("item_group") for z in sizes}), first, last, set(sizes), end)
        curve = buy.Curve(buy.curve_rows(items, sizes, report, site.came(sizes, last), stores, (last - first).days + 1, {rng.fold(r["size"]): r.get("yours") for r in doc.get("sizes") or []}), len(stores))
        door.update(rng.CURVE, doc["name"], {"asked": 0, "sales_from": first.isoformat(), "sales_to": last.isoformat(), "read_on": site.today.isoformat(), "modified": doc["modified"], **self.read_out(curve)})
        return curve

    def read_curves(self, door, site: Site, end: float) -> int:
        asked = door.rows(rng.CURVE, ["name"], [["asked", "=", 1]], order_by="modified asc")
        for r in asked:
            self.read_curve(door, site, door.doc(rng.CURVE, r["name"]), end)
        return len(asked)

    # ---- the drafts ------------------------------------------------------------------------------------------------------------

    @staticmethod
    def first_rows(door, *where) -> list:
        """The lines of approved notices with a first order, each with its notice and its store."""
        t = rng.NOTICE_LINE
        return door.rows(rng.NOTICE, ["name as notice", "store", "range_change", f"{child(t, 'name')} as line", *(f"{child(t, f)} as {f}" for f in FIRST)],
                         [["status", "=", rng.ON], [t, "first_qty", ">", 0], *where])

    @staticmethod
    def put_lines(door, rows: list, end: float | None = None) -> set:
        """What changed on the lines of notices, a notice saved whole as it was read. ``rows`` [(notice, line, {field: value})]. ``end``: none is begun after it, but for the first. The notices saved."""
        by: dict = {}
        saved = set()
        for notice, line, new in rows:
            by.setdefault(notice, {}).setdefault(line, {}).update(new)
        for notice, mine in by.items():
            if end and saved and time.monotonic() >= end:
                break
            doc = door.doc(rng.NOTICE, notice)
            for ln in doc.get("lines") or []:
                ln.update(mine.get(ln["name"], {}))
            door.update(rng.NOTICE, notice, {"lines": doc["lines"], "modified": doc["modified"]})
            saved.add(notice)
        return saved

    def draft_first(self, door, site: Site, end: float) -> int:
        """The approved first orders as draft requests, a store at a time, and after them what the warehouses buy to fill the stores. One
        that a cut-off pass made already is found by the change it names, and taken; one the site refused is tried again the next day."""
        count, t, groups = 0, rng.NOTICE_LINE, {}
        todo = [[t, "first_open", "=", 1], [t, "request", "is", "not set"]]
        for c in door.rows(rng.CHANGE, ["name", "change_title"], [["decided", "=", rng.YES], ["approved_on", "is", "set"], ["to_draft", "=", 1]], order_by="approved_on asc, name asc"):
            name = c["name"]
            book = site.book({r["item"] for r in door.rows(rng.LINE, ["item"], [["range_change", "=", name]])})
            for does in (rng.JOIN, rng.BUY):
                which = [*todo, [t, "does", "=", does]]
                for store in sorted({r["store"] for r in door.rows(rng.NOTICE, ["store"], [["range_change", "=", name], ["status", "=", rng.ON], *which])}):
                    if time.monotonic() > end:
                        raise Late
                    count += self.draft_store(door, site, c, store, self.first_rows(door, ["range_change", "=", name], ["store", "=", store], *which), groups, book)
            door.update(rng.CHANGE, name, {"to_draft": 0, "followed_on": site.today.isoformat()})
            self.look_again(door, site, name)
        return count

    def draft_store(self, door, site: Site, change: dict, store: str, rows: list, groups: dict, book: rng.Book) -> int:
        """One store's drafts, or one warehouse's. ``groups`` {item: its category and least order}, kept from store to store."""
        name, codes, new, todo, count, today = change["name"], {p["item"] for p in rows}, [], [], 0, site.today
        groups.update({r["name"]: r for r in by_names(lambda b: door.rows("Item", ["name", "item_group", "min_order_qty"], [["name", "in", b]]), codes - set(groups))})
        joins = rows[0]["does"] == rng.JOIN
        # a store that fills others has two requests, its own and what it sends on: each finds its own again
        others = {r["request"] for r in self.first_rows(door, ["range_change", "=", name], ["store", "=", store], [rng.NOTICE_LINE, "request", "is", "set"]) if (r["does"] == rng.JOIN) != joins}
        made = {(r["type"], r["item"]): r["name"] for r in door.rows(MR, ["name", "material_request_type as type", f"{child(MRI, 'item_code')} as item"], [[rng.FIELD, "=", name], ["docstatus", "<", 2], [MRI, "warehouse", "=", store]]) if r["name"] not in others}
        taken, undrafted = site.open_firsts(codes, name, store) if joins else {}, {} if joins else self.undrafted(door, name, store)
        for p in rows:
            days = {k: max(d, today).isoformat() for k in ("first_by", "first_submit") if (d := rng.day(p.get(k)))}      # approved after its day: from today
            p.update(days)
            if (was := made.get((p["first_kind"], p["item"]))):
                new.append((p["notice"], p["line"], {"request": was, "first_state": buy.DRAFTED, **days}))
                continue
            why, more = "", {}
            if joins and not book.first_day(store, p["ranged_item"], today, p.get("color") or ""):
                why, more = "it is not in this store's range", {} if p["result"] else {"result": rng.NOT_NEEDED, "why": "It is not in this store's range any more."}
            elif joins and (p["item"], store) in taken:      # approved since this one was worked out
                other, starts = taken[p["item"], store]
                why, more = f"{other} has its first order here", {"result": rng.NOT_NEEDED, "why": rng.WAITS_IN.format(other)[:140]} if starts and not p["result"] else {}
            elif (less := undrafted.get(p["item"], 0.0)):    # stores it was to fill get none from this change
                left = rng.num(p["first_need"]) - less
                p["first_qty"] = buy.bought(left, rng.num(groups.get(p["item"], {}).get("min_order_qty")), rng.num(p["first_factor"]) if p.get("first_unit") else 0.0) if left > 1e-6 else 0.0
                why, days = "" if p["first_qty"] else "the stores it was to fill get none from this change", {**days, **({"first_qty": p["first_qty"], "first_need": left} if p["first_qty"] else {})}
            if why:
                new.append((p["notice"], p["line"], {"first_state": f"{buy.NOT_DRAFTED}{why}"[:140], "first_open": 0, "waits": 0, **more}))
            else:
                todo.append(p)
                new.append((p["notice"], p["line"], days))
        for (kind, source), lots in buy.requests(todo, rng.Items(groups.values())).items():
            for lot in lots:
                try:
                    got = door.insert(MR, buy.body(kind, source, store, (site.stores.get(store) or {}).get("company"), lot, change.get("change_title") or name, name, today))["name"]
                    told = {"request": got, "first_state": buy.DRAFTED}
                    count += 1
                except TenantError as e:
                    if e.code != 417:
                        raise
                    told = {"first_state": f"iVendNext refused the request: {e.words or 'it gave no reason'}"[:140]}
                new += [(p["notice"], p["line"], told) for p in lot]
        self.put_lines(door, new)
        return count

    def undrafted(self, door, change: str, warehouse: str) -> dict:
        """{item: what this warehouse was to send to stores whose first order is not drafted after all}."""
        t, out = rng.NOTICE_LINE, {}
        for p in self.first_rows(door, ["range_change", "=", change], [t, "first_from", "=", warehouse], [t, "first_open", "=", 0], [t, "request", "is", "not set"]):
            out[p["item"]] = out.get(p["item"], 0.0) + rng.num(p["first_qty"])
        return out

    # ---- what became of them -----------------------------------------------------------------------------------------------------

    def follow_first(self, door, site: Site, end: float) -> int:
        """Once a day, for each approved change with first orders that is not carried out yet."""
        rows = self.followed(door)
        for r in door.rows(rng.CHANGE, ["name"], [["carried_out", "=", 1], ["first_look", "is", "set"], ["followed_on", "<", (site.today - datetime.timedelta(days=KEEP_LOOK_DAYS)).isoformat()]]):
            door.update(rng.CHANGE, r["name"], {"first_look": ""})      # what to do today, of a change long done
        todo = sorted((r["name"], rng.day(r["approved_on"])) for r in rows if str(r.get("followed_on") or "")[:10] != site.today.isoformat())
        for name, since in todo:
            if time.monotonic() > end:
                raise Late
            self.follow_change(door, site, name, since)
        return len(todo)

    @staticmethod
    def followed(door) -> list:
        return door.rows(rng.CHANGE, ["name", "followed_on", "approved_on", "modified"], [["decided", "=", rng.YES], ["approved_on", "is", "set"], ["submit_by", "is", "set"], ["carried_out", "=", 0]], order_by="modified asc")

    def follow_moved(self, door, site: Site, end: float) -> int:
        """Again within one pass, those of which a request was submitted, ordered or received since (``Site.touched``). After everything somebody waits for, and none is begun after a minute: a season's change of
        hundreds of stores is a long read. The one saved longest ago first: reading it saves it, so the next pass goes on with the others."""
        rows, stop, count = {r["name"]: rng.day(r["approved_on"]) for r in self.followed(door)}, min(end, time.monotonic() + MOVED_S), 0
        moved = site.touched(MR, rng.FIELD, rows)
        for name in (r for r in rows if r in moved):
            if time.monotonic() > stop:
                break
            self.follow_change(door, site, name, rows[name], again=True)
            count += 1
        return count

    def follow_change(self, door, site: Site, change: str, since: datetime.date, again: bool = False) -> None:
        """A few notices at a time: a season's change has a hundred thousand lines."""
        t, today, arrived, undrafted = rng.NOTICE_LINE, site.today, False, False
        for names in self.notices(door, change):
            rows = self.first_rows(door, ["name", "in", names], [t, "first_open", "=", 1])
            new, seen = [], self.requests_now(door, {p["request"] for p in rows if p.get("request")})
            for p in rows:                                   # a request canceled and amended goes on under its new number
                if p.get("request") in seen["amended"]:
                    p["request"] = seen["amended"][p["request"]]
                    new.append((p["notice"], p["line"], {"request": p["request"]}))
            road = {p["item"] for p in rows if (g := seen["lines"].get((p.get("request"), p["item"], p["store"]))) and g.get("transfer_status") == "In Transit"}
            came = site.moved_in(road, since) if road else {}
            for p in rows:
                if not p.get("request"):
                    undrafted = True
                    continue
                got = seen["lines"].get((p["request"], p["item"], p["store"]))
                now = buy.became(p, got, seen["orders"].get(got["line"], []) if got else [], came.get((p["item"], p["store"]), 0.0))
                if rng.num(p["waits"]) and now["arrived"] > 0 and not buy.on_road(now):      # its goods are there: from now the level orders it. None still on the road, which iVendNext's own order would not count
                    now.update(waits=0, day=today.isoformat())
                arrived |= now["arrived"] > 0
                if any(p.get(k) != v for k, v in now.items()):
                    new.append((p["notice"], p["line"], now))
            self.put_lines(door, new)
            self.no_longer_ranged(door, site, names)
        door.update(rng.CHANGE, change, {"followed_on": today.isoformat(), **({"begun": 1} if arrived else {}), **({"to_draft": 1} if undrafted and not again else {})})      # goods are in a store: it can be canceled no more
        self.look_again(door, site, change)

    @staticmethod
    def notices(door, change: str) -> list:
        """The names of a change's approved notices, a few together."""
        names = [r["name"] for r in door.rows(rng.NOTICE, ["name"], [["range_change", "=", change], ["status", "=", rng.ON]], order_by="name asc")]
        return [names[i:i + NOTICES] for i in range(0, len(names), NOTICES)]

    @staticmethod
    def requests_now(door, names: set) -> dict:
        """The requests as they stand, read through their parents: {lines {(request, item, store): its line}, orders {the request's
        line: the order lines that point to it}, amended {a canceled request: the one made from it}}."""
        fields = ["name", "docstatus", "status", "transfer_status", *(f"{child(MRI, f)} as {a}" for f, a in (("name", "line"), ("item_code", "item"), ("warehouse", "store"), ("stock_qty", "asked"), ("ordered_qty", "ordered"), ("received_qty", "received")))]
        few = lambda xs: [b[i:i + REQUESTS] for b in batches(xs) for i in range(0, len(b), REQUESTS)]      # noqa: E731
        read = lambda xs: [r for part in together([lambda b=b: door.rows(MR, fields, [["name", "in", b]]) for b in few(xs)], 4) for r in part]      # noqa: E731
        rows = read(names)
        amended = {r["amended_from"]: r["name"] for r in by_names(lambda b: door.rows(MR, ["name", "amended_from"], [["amended_from", "in", b], ["docstatus", "<", 2]]), {r["name"] for r in rows if rng.num(r["docstatus"]) == 2})}
        rows += read(set(amended.values()))
        lines: dict = {}
        for r in rows:
            k = (r["name"], r["item"], r["store"])
            if k in lines:                                   # split over two lines by a buyer: together they are the one
                lines[k].update({f: rng.num(lines[k][f]) + rng.num(r[f]) for f in ("asked", "ordered", "received")})
            else:
                lines[k] = r
        orders: dict = {}
        for b in few({r["name"] for r in rows}):
            for o in door.rows(PO, ["docstatus", "status", *(f"{child(POI, f)} as {a}" for f, a in (("material_request_item", "line"), ("stock_qty", "asked"), ("received_qty", "got"), ("conversion_factor", "factor")))], [[POI, "material_request", "in", b], ["docstatus", "<", 2]]):
                orders.setdefault(o["line"], []).append({**o, "received": rng.num(o["got"]) * (rng.num(o["factor"]) or 1.0)})
        return {"lines": lines, "orders": orders, "amended": amended}

    def no_longer_ranged(self, door, site: Site, names: list) -> None:
        """A level that waits for goods that will not come, of an item a later change took out: there is nothing to start any more."""
        rows = [p for p in self.first_rows(door, ["name", "in", names], [rng.NOTICE_LINE, "waits", "=", 1], [rng.NOTICE_LINE, "first_open", "=", 0]) if buy.lost(p)]
        if rows:
            book = site.book({p["ranged_item"] for p in rows})
            self.put_lines(door, [(p["notice"], p["line"], {"waits": 0, "result": rng.NOT_NEEDED, "why": "A later change took it out of this store's range."})
                                  for p in rows if not book.first_day(p["store"], p["ranged_item"], site.today, p.get("color") or "")])

    def look_again(self, door, site: Site, change: str) -> None:
        """What a person should do about the first orders today, and how far the change is."""
        lines = door.rows(rng.LINE, ["item", "item_name", "color"], [["range_change", "=", change]])
        names, whole = {r["item"]: r.get("item_name") or r["item"] for r in lines}, {r["item"] for r in lines if not r.get("color")}
        called = lambda p: names.get(p["ranged_item"], p["ranged_item"]) + (f", {p['color']}" if p.get("color") and p["ranged_item"] not in whole else "")      # noqa: E731
        rows, book, today = (p for some in self.notices(door, change) for p in self.first_rows(door, ["name", "in", some])), site.book(set(names)), site.today
        (c,) = door.rows(rng.CHANGE, ["approved_on", "submit_by"], [["name", "=", change]])
        late = (rng.day(c["approved_on"]) - by).days if (by := rng.day(c.get("submit_by"))) and c.get("approved_on") else 0
        look = buy.to_look_at(rows, called, today, lambda p: book.first_day(p["store"], p["ranged_item"], today, p.get("color") or ""), late)
        door.update(rng.CHANGE, change, {"first_look": look and f"{look}\n{self.as_read(site)}"})      # what was submitted in the minutes since still stands in it
        self.how_far(door, change)

    # ---- a person's press ----------------------------------------------------------------------------------------------------------

    def start(self, door, name: str, user: str, notice: bool = False) -> tuple[str, str]:
        """The press *Start the levels now*: the levels whose first order is not coming, handed over to the reorder levels: a store at a time,
        as many as the first half of the press takes. Desk waits ten seconds."""
        half = time.monotonic() + PRESS_S / 2
        site = Site(door, self.now())
        waits = lambda: self.first_rows(door, ["name" if notice else "range_change", "=", name], [rng.NOTICE_LINE, "waits", "=", 1])      # noqa: E731
        found = waits()
        if found and not any(buy.may_start(p, site.today) for p in found):      # looked at once a day: a draft deleted this morning is found now
            (c,) = door.rows(rng.CHANGE, ["name", "approved_on"], [["name", "=", found[0]["range_change"]]])
            self.follow_change(door, site, c["name"], rng.day(c["approved_on"]) or site.today)
            found = waits()
        waits, mine = found, [p for p in found if buy.may_start(p, site.today)]
        if not mine:
            return (f"{rng.many(len(waits), 'level')} here {'waits' if len(waits) == 1 else 'wait'} for {'its' if len(waits) == 1 else 'their'} first order to arrive, and start{'s' if len(waits) == 1 else ''} then. "
                    "This press is for a first order that was deleted, closed with none delivered, or submitted with nothing arrived a week after the day it was needed." if waits else "No level here waits for a first order."), "info"
        saved = self.put_lines(door, [(p["notice"], p["line"], {"waits": 0, "day": site.today.isoformat()}) for p in mine], half)
        mine, left = [p for p in mine if p["notice"] in saved], len(mine) - sum(p["notice"] in saved for p in mine)
        for change in {p["range_change"] for p in mine}:
            door.update(rng.CHANGE, change, {"carried_out": 0})
            self.look_again(door, site, change)
        return f"{rng.many(len(mine), 'level')} {'starts' if len(mine) == 1 else 'start'} within five minutes, and {'orders its item' if len(mine) == 1 else 'order their items'} from then on.{f' {left:,} more are left: press Start the levels now again.' if left else ''}", "warning" if left else "success"

    # ---- a change canceled ------------------------------------------------------------------------------------------------------------

    def cancel_first(self, door, change: str) -> str:
        """The drafts of a canceled change go; a request already submitted, or one a buyer has added to, is named for the buyer."""
        rows, now = self.first_rows(door, ["range_change", "=", change]), {}
        for r in door.rows(MR, ["name", "docstatus", f"{child(MRI, 'item_code')} as item"], [[rng.FIELD, "=", change], ["docstatus", "<", 2]]) if rows else ():
            now.setdefault(r["name"], (rng.num(r["docstatus"]), set()))[1].add(r["item"])
        ours = {p["item"] for p in rows}
        gone = {k for k, (state, items) in now.items() if state == 0 and items <= ours}
        for k in sorted(gone):
            door.delete(MR, k)
        self.put_lines(door, [(p["notice"], p["line"], {"first_open": 0, "waits": 0, "first_state": "Still open: the change was canceled" if p.get("request") in now and p["request"] not in gone else buy.DELETED}) for p in rows if p.get("request") or rng.num(p.get("first_open"))])
        self.start_without(door, change, {(p["item"], p["store"]) for p in rows})
        left = sorted(k for k, (state, _i) in now.items() if state == 1)
        kept = sorted(k for k, (state, _i) in now.items() if state == 0 and k not in gone)
        return "\n".join([f"{rng.many(len(left), 'request')} {'was' if len(left) == 1 else 'were'} submitted before this was canceled: {rng.named(left)}. Stop {'it' if len(left) == 1 else 'them'} if the goods are not wanted."] * bool(left)
                         + [f"{rng.named(kept)}: somebody added lines to {'this draft' if len(kept) == 1 else 'these drafts'}, so {'it was' if len(kept) == 1 else 'they were'} left. Delete {'it' if len(kept) == 1 else 'them'} if the goods are not wanted."] * bool(kept))

    def start_without(self, door, change: str, gone: set) -> None:
        """Levels of other changes that left the start to a first order of this one, which is canceled: they start on their own day."""
        t, by = rng.NOTICE_LINE, {}
        title = rng.text(door.doc(rng.CHANGE, change).get("change_title")) or change
        for p in by_names(lambda b: door.rows(rng.NOTICE, ["name as notice", "store", "range_change", *(f"{child(t, f)} as {a}" for f, a in (("name", "line"), ("item", "item"), ("ranged_item", "ranged_item"), ("why", "why")))],
                                              [["status", "=", rng.ON], ["range_change", "!=", change], [t, "result", "=", rng.NOT_NEEDED], [t, "item", "in", b]]), {i for i, _s in gone}):
            if (p["item"], p["store"]) in gone and rng.text(p.get("why")) == rng.WAITS_IN.format(title)[:140]:
                by.setdefault(p["range_change"], []).append(p)
        for other, rows in by.items():
            self.put_lines(door, [(p["notice"], p["line"], {"result": "", "why": ""}) for p in rows])
            look = f"{title} was canceled, and its first orders with it: the levels of {rng.named(sorted({p['ranged_item'] for p in rows}))} at {rng.named(sorted({p['store'] for p in rows}))} start on their own day. For a first order, send a new change."
            door.update(rng.CHANGE, other, {"carried_out": 0, "needs_look": "\n".join(x for x in (look, door.doc(rng.CHANGE, other).get("needs_look")) if x)})
            self.how_far(door, other)
