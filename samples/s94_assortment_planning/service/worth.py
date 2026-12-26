"""S94 — what each item is worth in its category: its sales value, margin, class, sell-through and stock at cost, beside its choice in the grid of *Range plan* and on its *Range line*, where the
report *ABC classes* reads them. A part of the service (``app.Service``), in a file of its own; ``week.py`` holds the sums.

    POST /rng/api/worth    a category's sales value and cost by item over the days on the screen, for the whole chain: read once a day for each, after the stores' own figures
    in the pass            ``keep_worth``: the figures on the range lines of a category that was read since

The units are each store's own, from the report the page reads already. **A unit is worth what it sold for on average in the chain over the same days,** before tax: so a cluster's value and margin
are at the chain's average price, and the page says so.
"""

from __future__ import annotations

import datetime
import time

import grid
import otb
import rng
import week
from page import refuse
from retailer import Late, Site, TenantError, batches, child, together
from trading import INVOICE, TILL, TradingWeeks

SOLD = ["Sales Invoice", "Delivery Note"]
NOT_READ = "Not read yet: pick it under Item group on Range plan"
WHOLE = "every store"                # the reading of a whole chain, beside each store's own


def placed(group: str, rows: list) -> list:
    """Each line with its place in *ABC classes*, which sorts by one field: the category, then what sold most in the chain, an item's clusters together."""
    return [{"name": x["name"], "class_place": f"1 {group[:130]} {i:05}"} for i, x in enumerate(sorted(rows, key=lambda x: (-(rng.num(x.get("sales_in_chain")) or rng.num(x["sales_value"])), x.get("item") or "", -rng.num(x["sales_value"]), x["name"])))]


class Worth:
    @staticmethod
    def one_money(door, site: Site, stores) -> tuple[list, str]:
        """(every company that keeps its books in the money of these stores, that money); no money where they keep them in more than one: a sum of two is no figure."""
        firms, kept = {(site.stores.get(s) or {}).get("company") for s in stores}, Worth.moneys(door, site)
        money = {kept[f] for f in firms if kept.get(f)}
        return (sorted(f for f, m in kept.items() if m in money), next(iter(money))) if len(money) == 1 else ([], "")

    @staticmethod
    def moneys(door, site: Site) -> dict:
        """{a company with a store or a warehouse: the money it keeps its books in}"""
        firms = {w.get("company") for w in site.stores.values()}
        return {r["name"]: r.get("default_currency") or "" for r in door.rows("Company", ["name", "default_currency"], []) if r["name"] in firms}

    def worth_read(self, door, groups: list, companies: list, first: datetime.date, last: datetime.date) -> dict:
        """{item: [net, units, cost, units that cost it]} of what these companies sold of a category between two days: what was paid from the sales, what it cost from the stock ledger."""
        parts, span = batches(groups), ["posting_date", "between", [first.isoformat(), last.isoformat()]]
        line = lambda kind: TradingWeeks.sales_of_kind(kind, "")[0]      # noqa: E731
        sold = [lambda c=c, k=k, b=b: self.sales_rows(door, k, c, first, last, {"item": child(line(k), "item_code")}, [["item_group", "in", b]]) for c in companies for k in (TILL, INVOICE) for b in parts]
        took = [lambda c=c, b=b: door.rows("Stock Ledger Entry", ["item_code as item", "sum(stock_value_difference) as amount", "sum(actual_qty) as units"], [["is_cancelled", "=", 0], ["company", "=", c], ["voucher_type", "in", SOLD], span, ["item_code.item_group", "in", b]], group_by="item") for c in companies for b in parts]
        got, out = together([*sold, *took], 4), {}
        for i, rows in enumerate(got):
            for r in rows:
                x = out.setdefault(r["item"], [0.0] * 4)
                if i < len(sold):
                    x[0], x[1] = x[0] + rng.num(r["net"]), x[1] + rng.num(r["units"])
                else:
                    x[2], x[3] = x[2] - rng.num(r["amount"]), x[3] - rng.num(r["units"])
        return out

    def page_worth(self, door, seen, body: dict) -> dict:
        """Read once a day for a category and its days; ``again``: now."""
        group, period = seen.group(body), seen.period(body)
        stores = {s for c in seen.named_clusters(body) for s in seen.site.clusters[c]}
        firms, money = self.one_money(door, seen.site, stores)
        if not money:
            refuse("These stores keep their books in more than one money, so their sales value is not added up.")
        have = self.worth_row(seen, group, period, money, ["name", "read_at"])
        if not have or have["read_at"] < f"{seen.site.today.isoformat()} 00:00:00" or body.get("again"):
            seen.styles(group)
            style, out = {r["name"]: r.get("variant_of") or r["name"] for r in seen.item_rows}, {}
            for i, v in self.worth_read(door, seen.under(group), firms, period[1], period[2]).items():
                if i in style:
                    out[style[i]] = [a + b for a, b in zip(out.get(style[i]) or [0.0] * 4, v)]
            row = {"item_group": group, "compared": period[0], "sales_from": period[1].isoformat(), "sales_to": period[2].isoformat(), "read_at": seen.clock(), "figures": grid.pack({k: [round(x, 4) for x in v] for k, v in out.items()}), "size_figures": money, "written_on": None}
            try:
                door.update(rng.READING, have["name"], row) if have else door.insert(rng.READING, {**row, "pair_key": rng.key_of(WHOLE, group, period[0], money)})
            except TenantError as e:                         # somebody else read it a moment ago
                if e.kind not in ("UniqueValidationError", "DuplicateEntryError", "DoesNotExistError") and e.code != 409:
                    raise
        return {}

    @staticmethod
    def worth_row(seen, group: str, period: tuple, money: str, fields: list) -> dict | None:
        return next(iter(seen.door.rows(rng.READING, fields, [["pair_key", "=", rng.key_of(WHOLE, group, period[0], money)]])), None)

    def worth_of(self, door, seen, group: str, period: tuple, stores) -> tuple[dict | None, str, str]:
        """({style: [net, units, cost, units that cost it]} of the chain, None where it is not read; the money; when it was read)."""
        _firms, money = self.one_money(door, seen.site, stores)
        row = self.worth_row(seen, group, period, money, ["read_at", "figures"]) if money else None
        return (grid.unpack(row["figures"]) if row else None), money, (row or {}).get("read_at") or ""

    # ---- the pass ---------------------------------------------------------------------------------------------------------------------

    def keep_worth(self, door, site: Site, end: float) -> int:
        """What a category's last reading says of each item of its range, written on the range lines of the clusters and stores whose sales were read for the same days."""
        done = 0
        for r in door.rows(rng.READING, ["name", "item_group", "compared", "sales_from", "sales_to", "read_at", "figures", "size_figures"], [["written_on", "is", "not set"], ["store", "is", "not set"], ["item_group", "is", "set"]], order_by="read_at asc"):
            if time.monotonic() > end:
                raise Late
            tree = otb.Tree(door.rows("Item Group", ["name", "lft", "rgt"], []))
            kept = self.moneys(door, site)                   # a store with its books in another money has a reading of its own
            figs = {x["store"]: x["figures"] for x in door.rows(rng.READING, ["store", "figures"], [["item_group", "=", r["item_group"]], ["compared", "=", r["compared"]], ["store", "is", "set"]]) if kept.get((site.stores.get(x["store"]) or {}).get("company")) == r["size_figures"]}
            chain, places = grid.unpack(r["figures"]), {**{("cluster", c): ss for c, ss in site.clusters.items() if ss and ss <= set(figs)}, **{("store", s): {s} for s in figs}}
            lines = [x for b in batches(tree.under(r["item_group"]) if r["item_group"] in tree.above else []) for x in door.rows(rng.RANGE, ["name", "item", "color", "cluster", "store"], [["item_group", "in", b], ["in_range", "=", 1]])]
            old, at, whole = [], {}, len(tree.above.get(r["item_group"], ())) == 1
            # *All item groups* read in one go is a class for each department, not one list with the whole chain's best sellers on top
            dept = {i["name"]: (tree.above.get(i["item_group"]) or [i["item_group"]])[:-1][-1:] for b in batches(tree.under(r["item_group"])) for i in door.rows("Item", ["name", "item_group"], [["item_group", "in", b], ["variant_of", "is", "not set"]])} if whole else {}
            within = lambda i: (dept.get(i) or [r["item_group"]])[0]      # noqa: E731, B023
            for x in lines:
                where = ("store", x["store"]) if x.get("store") else ("cluster", x.get("cluster"))
                if x.get("color") or where not in places:      # a color's own sales are not read apart
                    continue
                if where not in at:
                    sold = grid.figures(places[where], figs, {})
                    at[where] = {i: f for d in {within(i) for i in sold} for i, f in grid.worth({i: f for i, f in sold.items() if within(i) == d}, {i: v for i, v in chain.items() if within(i) == d}).items()}
                f, v = at[where].get(x["item"]) or [0, None, None, week.NONE, 0, week.NONE], chain.get(x["item"]) or [0]
                old.append({"name": x["name"], "currency": r["size_figures"], "item": x["item"], "sales_value": f[0], "sales_in_chain": round(max(0.0, v[0]), 2), "margin": f[1] or 0, "sell_through": f[2] or 0, "class_here": f[3], "stock_at_cost": f[4], "class_in_chain": f[5], "classed_in": within(x["item"]), "worth_from": str(r["sales_from"])[:10], "worth_to": str(r["sales_to"])[:10]})
            place = {x["name"]: x["class_place"] for d in {x["classed_in"] for x in old} for x in placed(d, [x for x in old if x["classed_in"] == d])}
            old = [{**{k: v for k, v in x.items() if k != "item"}, "class_place": place[x["name"]]} for x in old]
            if old and (lost := door.update_many(rng.RANGE, old)):
                raise TenantError(f"{len(lost)} range lines could not be saved", 417)
            door.update(rng.READING, r["name"], {"written_on": site.today.isoformat()})
            done += len(old)
        return done + self.not_read(door)

    @staticmethod
    def not_read(door) -> int:
        """*ABC classes* holds the categories somebody has read on *Range plan*. Of what is not read one line says so, and stands first: one for a department none of whose categories is read, else one for the
        category. It goes once it is read. A class written before this version has no place yet: it gets one."""
        plain, by = [["in_range", "=", 1], ["color", "is", "not set"]], {}
        for r in door.rows(rng.RANGE, ["item_group", "class_here", "count(name) as lines"], plain, group_by="item_group, class_here"):
            by.setdefault(r["item_group"], set()).add(r.get("class_here") or "")
        bare, tree = {g for g, classes in by.items() if g and classes <= {"", NOT_READ}}, otb.Tree(door.rows("Item Group", ["name", "lft", "rgt"], []))
        want: dict = {}                                      # {what is said not to be read: its categories}
        for g in sorted(bare):
            up = [a for a in tree.above.get(g, [g])[:-1] or [g] if all(x in bare for x in by if a in tree.above.get(x, ()))] or [g]
            want.setdefault(up[-1], set()).add(g)
        out, have = [], set()
        for r in door.rows(rng.RANGE, ["name", "item_group", "classed_in", "color", "in_range"], [["class_here", "=", NOT_READ]], order_by="name asc"):
            if rng.num(r["in_range"]) and not r.get("color") and r["item_group"] in want.get(r["classed_in"], ()) and r["classed_in"] not in have:
                have.add(r["classed_in"])
            else:
                out.append({"name": r["name"], "class_here": "", "classed_in": None, "class_place": ""})
        for w in sorted(set(want) - have):
            r = door.rows(rng.RANGE, ["name"], [["item_group", "=", min(want[w])], *plain], order_by="name asc", limit=1)[0]
            out.append({"name": r["name"], "class_here": NOT_READ, "classed_in": w, "class_place": f"0 {w}"[:140]})
        old: dict = {}
        for r in door.rows(rng.RANGE, ["name", "classed_in", "sales_value"], [["class_here", "is", "set"], ["class_here", "!=", NOT_READ], ["class_place", "is", "not set"]]):
            old.setdefault(r["classed_in"] or "", []).append(r)
        out += [x for g, rows in old.items() for x in placed(g, rows)]
        if old:                                              # and what the chain sold of it, from the readings that are kept
            door.update_many(rng.READING, [{"name": r["name"], "written_on": None} for r in door.rows(rng.READING, ["name"], [["store", "is", "not set"], ["item_group", "is", "set"], ["written_on", "is", "set"]])])
        if out and (lost := door.update_many(rng.RANGE, list({x["name"]: x for x in out}.values()))):
            raise TenantError(f"{len(lost)} range lines could not be saved", 417)
        return len(out)
