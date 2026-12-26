"""S94 — open to buy: the page *Open to buy*, the *Category budgets* the pass keeps in step, and the line on a range change. A part of the service
(``app.Service``), in a file of its own; ``otb.py`` holds the sums and the words.

    GET  /rng/otb/ · /rng/otb-look/   the page: for those who type budgets, and for those who read them. Which of the two a person may open is the site's own rule
    POST /rng/api/otb_read            one company's categories by month: budget, arrived, still to come, late, open, planned
    POST /rng/api/otb_set             budgets typed or pasted: saved at once; the figures come back
    POST /rng/api/beside              what the change on the page *Range plan* would buy against the budgets, before it is sent
    POST /rng/api/otb_lines           the orders, receipts or buys behind one figure, read then and there
    the view *Make the budget*, on the same page, is in ``making.py``
    at the send   ``against_budget``  what a change buys against the budgets it touches, before its approver sees it
    in the pass   ``keep_budgets``    once a day, and within five minutes of a budget somebody typed or imported in Desk: each budget's figures, and that line on the
                                      changes that wait for approval

**Everything is read whole each time:** 12,000 open order lines take 0.1 s and a year of 394,000 receipt lines 1.2 s (measured), so there is no night's figure to bring up to date. A
figure is typed many times a minute, so what was read stays in this process for ten minutes and a typed budget is set against it.
"""

from __future__ import annotations

import datetime
import json
import time

import intake
import otb
import rng
from page import refuse
from retailer import Late, Site, TenantError, by_names, child, together

PO, POI, PR, PRI, PI, PII, MR, MRI = "Purchase Order", "Purchase Order Item", "Purchase Receipt", "Purchase Receipt Item", "Purchase Invoice", "Purchase Invoice Item", "Material Request", "Material Request Item"
OPEN = [["docstatus", "=", 1], ["status", "!=", "Closed"], ["per_received", "<", 100]]      # one on hold still counts, as the product counts stock on order
PAGE = 2000                          # order lines in one read
KEPT_S = 600                         # how long a reading answers for typed budgets
MONTHS_MOST, SET_MOST, LINES_MOST = 12, 1000, 200
BACK = 2                             # months before the running one that a late receipt or a return may still change
TIME_TO_READ = 2.5                   # with less than this left of a press, the line on the change is the next pass's
CHAIN = "This page is for the whole chain, and your login is kept to some of its stores. Ask a planner who sees them all."
ROW = ["name", "item_group", "month", "company", "budget", "budget_read", "read_at", "modified", "no_budget", "planned_sales", "weeks_to_end", "plan_typed", "first_budget", "first_on"]
FROM = {"arrived", "to_come", "late", "planned", "older"}


def own(company: str) -> list:
    """The papers of one company; not a move between its own warehouses, which iVendNext can write as an order and a receipt from itself."""
    return [["company", "=", company], ["represents_company", "!=", company]]


class OpenToBuy:
    """``Service`` gives ``now``."""

    # ---- what is read ----------------------------------------------------------------------------------------------------

    @staticmethod
    def otb_services(door) -> set:
        """What is bought and never kept in stock: a repair, a delivery charge. It is billed, and is no goods to wait for or to count as arrived."""
        return {r["name"] for r in door.rows("Item", ["name"], [["is_stock_item", "=", 0], ["has_variants", "=", 0], ["is_purchase_item", "=", 1]])}

    @staticmethod
    def otb_arrived(door, company: str, first: datetime.date, last: datetime.date, services: set, groups=None, by=("category", "day")) -> list:
        """What came in, a row for each item group and day: receipts, and suppliers' invoices that book goods in themselves. A return counts as minus, but not one of rejected
        goods: they never counted as arrived. Services on the same papers are taken off again. ``groups``: of these alone, a row for each paper."""
        def read(dt: str, table: str, more: list, *some) -> list:
            return door.rows(dt, [*({"category": f"{child(table, 'item_group')} as category", "day": "posting_date as day", "name": "name"}[k] for k in by), f"sum({child(table, 'base_net_amount')}) as amount", f"sum({child(table, 'stock_qty')}) as units"],
                             [["docstatus", "=", 1], *own(company), ["posting_date", ">=", first.isoformat()], ["posting_date", "<=", last.isoformat()], *more, *some], group_by=", ".join(by))
        which = [(PR, PRI, [[PRI, "return_qty_from_rejected_warehouse", "=", 0]]), (PI, PII, [["update_stock", "=", 1]])]
        goods = together([lambda w=w: read(*w) for w in which]) if groups is None else [by_names(lambda b, w=w: read(*w, [w[1], "item_group", "in", b]), groups) for w in which]
        off = [r for w in which for r in by_names(lambda b, w=w: read(*w, [w[1], "item_code", "in", b]), services) if groups is None or r["category"] in groups]
        return [r for part in goods for r in part] + [{**r, "amount": -rng.num(r["amount"]), "units": -rng.num(r["units"])} for r in off]

    @staticmethod
    def otb_coming(door, company: str, services: set, *where) -> list:
        """The lines of the orders that are submitted, not closed and not all received; a page at a time, by the line's own name."""
        out, last = [], ""
        fields = ["name", "status", "supplier_name", *(f"{child(POI, f)} as {a}" for f, a in (("name", "line"), ("item_code", "item"), ("item_group", "category"), ("schedule_date", "due"), ("qty", "qty"), ("received_qty", "got"), ("base_net_amount", "amount"), ("stock_qty", "units")))]
        while True:
            got = door.rows(PO, fields, [*OPEN, *own(company), [POI, "name", ">", last], *where], order_by=f"{child(POI, 'name')} asc", limit=PAGE)
            out += got
            if len(got) < PAGE:
                return [{**r, "left": v} for r in out if r["item"] not in services and (v := otb.to_come(r)) > 0]
            last = got[-1]["line"]

    @staticmethod
    def otb_buys(door, site: Site, company: str) -> list:
        """The first orders of range changes that are not on an order yet, a row each: what the app's requests still ask for, drafts and submitted alike; and, where there is no request yet,
        what a change that waits for approval, or was approved a moment ago, will ask for."""
        t = rng.NOTICE_LINE
        asked, noted = together([
            lambda: door.rows(MR, ["name", "docstatus", f"{rng.FIELD} as range_change", *(f"{child(MRI, f)} as {a}" for f, a in (("item_code", "item"), ("schedule_date", "day"), ("stock_qty", "qty"), ("ordered_qty", "ordered")))],
                              [[rng.FIELD, "is", "set"], ["docstatus", "<", 2], ["material_request_type", "=", "Purchase"], ["status", "not in", ["Stopped", "Cancelled"]], ["per_ordered", "<", 100], ["company", "=", company]]),
            lambda: door.rows(rng.NOTICE, ["store", "range_change", "status", *(f"{child(t, f)} as {a}" for f, a in (("item", "item"), ("first_by", "day"), ("first_qty", "qty")))],
                              [["status", "in", [rng.PROPOSED, rng.ON]], [t, "first_qty", ">", 0], [t, "first_kind", "=", "Purchase"], [t, "first_open", "=", 1], [t, "request", "is", "not set"]])])
        # one that was taken back or rejected: its notices go with the next pass
        back = {r["name"] for r in by_names(lambda b: door.rows(rng.CHANGE, ["name"], [["name", "in", b], ["workflow_state", "in", [rng.DRAFT, rng.REJECTED]], ["progress", "is", "not set"]]), {r["range_change"] for r in noted if r["status"] == rng.PROPOSED})}
        out = [{"change": r["range_change"], "item": r["item"], "day": r["day"], "units": units, "request": r["name"], "state": "Submitted" if rng.num(r["docstatus"]) else "Draft"} for r in asked if (units := rng.num(r["qty"]) - rng.num(r["ordered"])) > 1e-6]
        return out + [{"change": r["range_change"], "item": r["item"], "day": r["day"], "units": rng.num(r["qty"]), "request": "", "state": "Waiting for approval" if r["status"] == rng.PROPOSED else "Being drafted"} for r in noted
                      if r["range_change"] not in back and (site.stores.get(r["store"]) or {}).get("company") == company]

    @staticmethod
    def otb_priced(door, site: Site, company: str, items: set) -> tuple[dict, dict]:
        """({item: its item group}, {item: what one stock unit costs to buy, None where nothing says}): the site's buying price list, in the company's money, else
        the last purchase price (iVendNext keeps no price for a style, only for its sizes). A price of one supplier's counts where the list has none for all; whose it is is not read."""
        if not items:
            return {}, {}
        lst, money = door.doc("Buying Settings", "Buying Settings").get("buying_price_list"), OpenToBuy.otb_currency(door, company)
        row = {r["name"]: r for r in by_names(lambda b: door.rows("Item", ["name", "item_group", "stock_uom", "last_purchase_rate"], [["name", "in", b]]), items)}
        rows: dict = {}
        for whose in ("not set", "set"):
            for r in by_names(lambda b, w=whose: door.rows("Item Price", ["item_code", "uom", "price_list_rate", "valid_from", "valid_upto"], [["item_code", "in", b], ["price_list", "=", lst], ["currency", "=", money], ["supplier", "is", w], ["customer", "is", "not set"], ["batch_no", "is", "not set"]]), set(row) - set(rows)) if lst else ():
                rows.setdefault(r["item_code"], []).append(r)
        t, factors = "UOM Conversion Detail", {}
        for r in by_names(lambda b: door.rows("Item", ["name", f"{child(t, 'uom')} as uom", f"{child(t, 'conversion_factor')} as factor"], [["name", "in", b]]), rows):
            factors.setdefault(r["name"], {})[r.get("uom")] = r.get("factor")
        return {i: r.get("item_group") for i, r in row.items()}, {i: otb.price(rows.get(i, []), r.get("last_purchase_rate"), factors.get(i, {}), r.get("stock_uom") or "", site.today) for i, r in row.items()}

    @staticmethod
    def otb_currency(door, company: str) -> str:
        return next((r.get("default_currency") or "" for r in door.rows("Company", ["name", "default_currency"], [["name", "=", company]])), "")

    def otb_basis(self, door, site: Site, company: str, since: str) -> otb.Basis:
        """What one company's figures are worked out from, for the months from ``since``."""
        clock = self.otb_clock(site)
        services = self.otb_services(door)
        came, lines, buys = together([lambda: self.otb_arrived(door, company, otb.first_day(since), site.today, services), lambda: self.otb_coming(door, company, services), lambda: self.otb_buys(door, site, company)])
        groups, cost = self.otb_priced(door, site, company, {b["item"] for b in buys})
        arrived, due, past, now = {}, {}, {}, otb.month_of(site.today)
        days: tuple = ({}, {})                               # what came and what is due, by the day
        more = lambda to, k, *v: to.__setitem__(k, [a + b for a, b in zip(to.get(k) or [0.0, 0.0], v)])      # noqa: E731
        for r in came:
            k = (r["category"], otb.month_of(r["day"]))
            arrived[k] = arrived.get(k, 0.0) + rng.num(r["amount"])
            more(days[0], (r["category"], str(r["day"])[:10]), rng.num(r["amount"]), rng.num(r["units"]))
        for r in lines:
            m = otb.month_of(r["due"])
            due[r["category"], m] = due.get((r["category"], m), 0.0) + r["left"]
            more(days[1], (r["category"], str(r["due"])[:10]), r["left"], rng.num(r["units"]) * (1 - rng.num(r["got"]) / rng.num(r["qty"])))
            if m < now:
                orders = past.setdefault(m, {})
                orders[r["name"]] = orders.get(r["name"], 0.0) + r["left"]
        planned = [otb.Buy(b["change"], groups.get(b["item"]) or "", otb.month_of(b["day"]) or now, b["units"] * cost[b["item"]] if cost.get(b["item"]) else None, b["item"], b["units"]) for b in buys]
        return otb.Basis(since, arrived, due, past, planned, clock, *days)

    def otb_clock(self, site: Site) -> str:
        return datetime.datetime.fromtimestamp(self.now(), site.zone).strftime("%Y-%m-%d %H:%M")

    def otb_kept(self, door, site: Site, company: str, since: str, fresh: bool = False) -> otb.Basis:
        """The reading of the last ten minutes, where this process has one that goes back as far; else a new one."""
        k = (getattr(door, "base", ""), company)
        at, got = self.kept.get(k, (0.0, None))
        if fresh or not got or got.since > since or time.monotonic() - at > KEPT_S:
            got = self.otb_basis(door, site, company, since)
            self.kept = {x: v for x, v in self.kept.items() if time.monotonic() - v[0] <= KEPT_S} | {k: (time.monotonic(), got)}
        return got

    @staticmethod
    def budget_rows(door, **where) -> list:
        return door.rows(rng.BUDGET, ROW, [[k, "=", v] for k, v in where.items()], order_by="creation asc")

    @staticmethod
    def by_month(rows: list) -> dict:
        """{(category, month): its rows}, the earlier first."""
        out: dict = {}
        for r in rows:
            if m := otb.month_of(r.get("month")):
                out.setdefault((r["item_group"], m), []).append(r)
        return out

    @staticmethod
    def budgets_of(rows: list) -> dict:
        """{(category, month): its budget}, a row that holds a plan alone left out. Of two rows for one month, the later one stands: a revised file imported again, each month by its last day."""
        return {k: rng.num(r["budget"]) for k, got in OpenToBuy.by_month(rows).items() if not intake.unset(r := intake.joined(got))}

    @staticmethod
    def firsts_of(rows: list) -> dict:
        """{(category, month): the first budget it had}, of those that have one."""
        return {k: rng.num(r["first_budget"]) for k, got in OpenToBuy.by_month(rows).items() if (r := intake.joined(got)).get("first_on")}

    # ---- the page's calls --------------------------------------------------------------------------------------------------

    @staticmethod
    def otb_firms(seen) -> set:
        """The companies this person may see whole."""
        firms = {w.get("company") for w in seen.site.stores.values()} - {None, ""}
        return firms if seen.only is None else {c for c in firms if all(s in seen.only for s, w in seen.site.stores.items() if w.get("company") == c)}

    def otb_facts(self, door, seen) -> dict:
        """The companies, each with its money, those that have budgets first; and the page's first months."""
        firms = self.otb_firms(seen)
        if not firms:
            return {"elsewhere": CHAIN}
        money = {r["name"]: r.get("default_currency") or "" for r in door.rows("Company", ["name", "default_currency"], [])}
        with_ = {r["company"] for r in door.rows(rng.BUDGET, ["company"], [])}
        count = {c: sum(w.get("company") == c for w in seen.site.stores.values()) for c in firms}
        now = otb.month_of(seen.site.today)
        return {"elsewhere": "", "companies": [[c, money.get(c, "")] for c in sorted(firms, key=lambda c: (c not in with_, -count[c], c))], "month": now, "months": [[m, otb.said(m)] for m in (otb.plus(now, k) for k in range(-12, 13))]}

    def otb_firm(self, door, seen, body: dict) -> str:
        c = rng.text(body.get("company"))
        if c not in self.otb_firms(seen):
            refuse(CHAIN if seen.only is not None else "Pick a company.")
        return c

    @staticmethod
    def otb_span(body: dict, now: str) -> list:
        m = otb.month_typed(body.get("from")) or otb.plus(now, -1)
        return [otb.plus(m, k) for k in range(min(MONTHS_MOST, max(1, int(rng.num(body.get("months")) or 6))))]

    def page_otb_read(self, door, seen, body: dict) -> dict:
        company, now = self.otb_firm(door, seen, body), otb.month_of(seen.site.today)
        months, rows = self.otb_span(body, now), self.budget_rows(door, company=company)
        return self.otb_told(seen, months, self.otb_kept(door, seen.site, company, min(months[0], now), fresh=True), self.budgets_of(rows), self.firsts_of(rows))

    @staticmethod
    def otb_told(seen, months: list, basis: otb.Basis, budgets: dict, firsts: dict) -> dict:
        """The figures as the page draws them: a cell is [budget, arrived, still to come, late, open, planned, open after what is planned, what the budgets under it add to, how it stands, the first budget where it was another], a
        total's has what can still be bought after those; none where there is nothing to say. Beside a row its budgets added up: a category with none of its own, those of the categories under it."""
        tree = otb.Tree(list(seen.groups.values()))
        o = otb.Open(tree, basis, budgets, seen.site.today)
        cents = lambda c: [None if v is None else round(v, 2) for v in c]      # noqa: E731
        first = lambda g, m: firsts.get((g, m), budgets[g, m])      # noqa: E731
        moved = lambda gs, m: round(sum(first(g, m) for g in gs), 2) if any(round(first(g, m) - budgets[g, m], 2) for g in gs) else None      # noqa: E731
        out = []
        for g in tree.order:
            cells = []
            for m in months:
                c, inner = o.at(g, m), o.inside(g, m)
                cells.append([*cents(c), inner, o.stands(g, m) if c.budget is not None else "", moved([g], m) if c.budget is not None else None] if c.budget is not None or inner is not None or any(round(v, 2) for v in (c.arrived, c.to_come, c.late, c.planned)) else 0)
            mine = [v for c in cells if c and (v := c[0] if c[0] is not None else c[7]) is not None]
            out.append([g, tree.depth(g), cells, round(sum(mine), 2) if mine else None])
        totals = [[*cents(c), None, "", moved(tree.tops(g for g, x in budgets if x == m), m), *cents([o.still(m)])] if (c := o.total(m)) else 0 for m in months]
        count, amount = o.older()
        return {"months": [[m, otb.said(m), (m > o.now) - (m < o.now)] for m in months], "rows": out, "totals": totals, "first": o.first, "older": [count, round(amount, 2)] if count else None, "read_at": basis.read_at}

    def page_otb_set(self, door, seen, body: dict) -> dict:
        """Budgets typed (``cells`` [category, month, words, what the page showed]) or pasted (``paste`` {rows, categories, months}). One that cannot be read is left as it was, and so is one that somebody else changed
        since the page showed it. An emptied cell takes the budget away."""
        company, now = self.otb_firm(door, seen, body), otb.month_of(seen.site.today)
        months, rows, wrong, cells = self.otb_span(body, now), self.budget_rows(door, company=company), [], []
        if isinstance(p := body.get("paste"), dict):
            cells, wrong = self.pasted_cells(seen, p)
        else:
            cells = [[x[0], otb.month_typed(x[1]), rng.text(x[2]), x[3]] for x in body.get("cells") or [] if isinstance(x, list) and len(x) == 4 and x[0] in seen.groups and otb.month_typed(x[1])]
        new, said = self.typed_over(cells, budgets := self.budgets_of(rows), otb.figure, "budget", otb.unread)
        budgets = {k: v for k, v in {**budgets, **new}.items() if v is not None}
        basis = self.otb_kept(door, seen.site, company, min(months[0], now))
        self.save_budgets(door, seen.site, company, new, {}, self.by_month(rows), otb.Open(otb.Tree(list(seen.groups.values())), basis, budgets, seen.site.today), basis)
        self.say_what_waits(door, seen.site, company, new, budgets)
        return {"set": len(new), "said": [f"{w}." for w in wrong] + said, **self.otb_told(seen, months, basis, budgets, self.firsts_of(self.budget_rows(door, company=company)))}

    @staticmethod
    def pasted_cells(seen, p: dict) -> tuple[list, list]:
        """([[category, month, words, None]] of a block pasted from a spreadsheet, what was left out)."""
        block = [[c if isinstance(c, str) else "" for c in r] for r in p.get("rows") or [] if isinstance(r, list)][:SET_MOST]
        put, wrong = otb.pasted(block, [g for g in p.get("categories") or [] if g in seen.groups], [m for m in map(otb.month_typed, p.get("months") or []) if m], list(seen.groups))
        return [[g, m, w, None] for g, m, w in put], wrong

    @staticmethod
    def typed_over(cells: list, have: dict, read, one: str, unread, most: int = 0) -> tuple[dict, list]:
        """({(category, month): the figure a person gave, None where the cell was emptied}, what is said of the others). ``cells`` [category, month, words, what the page showed]; ``have`` what stands."""
        if len(cells) > (most or SET_MOST):
            refuse(f"That is {len(cells):,} {one}s. Paste at most {SET_MOST:,} at a time.")
        new, bad, clash = {}, [], []
        for g, m, words, was in cells:
            v, now = read(words), have.get((g, m))
            if words and v is None:
                bad.append((g, m, words))
            elif was is not None and (now is None) != (was == "") or was not in (None, "") and round(rng.num(was), 2) != round(now or 0.0, 2):
                clash.append((g, m))
            else:
                new[g, m] = v if words else None
        said = [unread(bad)] * bool(bad)
        if clash:
            said.append(f"Somebody else changed {rng.many(len(clash), one)} since this page was read: {rng.named(f'{g}, {otb.said(m)}' for g, m in clash)}. The page shows what is there now: look, and type yours again.")
        return new, said

    def say_what_waits(self, door, site: Site, company: str, new: dict, budgets: dict) -> None:
        """Budgets were typed: the changes that wait for approval say what they buy against them."""
        if new:
            try:
                self.say_again(door, site, company, budgets)
            except TenantError as e:                         # the budget is saved: what waits is said by the next pass, which finds it a day old at the latest
                print(json.dumps({"budget_not_said": e.code or 0}), flush=True)

    def save_budgets(self, door, site: Site, company: str, new: dict, plans: dict, have: dict, o: otb.Open, basis: otb.Basis, plan: intake.Plan | None = None) -> None:
        """``new`` {(category, month): a budget, None where it was taken away} and ``plans`` {the same: what is typed of its plan}, on the one row of each. A row that is left with neither goes."""
        fresh, old, gone, today = [], [], [], site.today.isoformat()
        for k in {**new, **plans}:
            rows = have.get(k, [])
            was = intake.joined(rows)
            v = new[k] if k in new else rng.num(was["budget"]) if rows and not intake.unset(was) else None
            typed = plans.get(k) or intake.typed(was)
            if v is None and typed == intake.Typed(None, None):
                gone += rows
                continue
            gone += rows[:-1]                                # of two rows of one month the later stands, with what the earlier held of the plan
            first = {f: was[f] for f in ("first_budget", "first_on") if len(rows) > 1 and was.get("first_on")}
            body = {"month": otb.first_day(k[1]).isoformat(), "budget": v or 0, "no_budget": int(v is None), **intake.plan_body(typed), **first, **intake.first_budget(was, v, today),
                    **(self.otb_beside(o, k, basis) if k[1] >= basis.since else {"read_at": ""}), **self.plan_beside(plan, k, v is None)}
            old.append({"name": rows[-1]["name"], **body}) if rows else fresh.append({"doctype": rng.BUDGET, "item_group": k[0], "company": company, **body})
        if plan:                                             # what a month ends with is what the next one starts with
            for k, rows in have.items():
                if k not in new and k not in plans and k[0] in {g for g, _m in (*new, *plans)} and k[1] >= plan.now and intake.typed(was := intake.joined(rows)) != intake.Typed(None, None):
                    old.append({"name": rows[-1]["name"], **self.plan_beside(plan, k, intake.unset(was))})
        if old and (lost := door.update_many(rng.BUDGET, old)):
            raise TenantError(f"{len(lost)} budgets could not be saved", 417)
        door.insert_many(fresh)
        for r in gone:
            door.delete(rng.BUDGET, r["name"])

    @staticmethod
    def otb_beside(o: otb.Open, k: tuple, basis: otb.Basis) -> dict:
        """What a budget's record keeps beside it."""
        c = o.at(*k)
        return {"arrived": round(c.arrived, 2), "still_to_come": round(c.to_come, 2), "late": round(c.late, 2), "open_to_buy": round(c.open or 0, 2), "planned": round(c.planned, 2), "open_after": round(c.after or 0, 2),
                "stands": "No budget yet" if c.budget is None else o.stands(*k), "budget_read": c.budget or 0, "read_at": basis.read_at}

    def page_otb_lines(self, door, seen, body: dict) -> dict:
        """What stands behind one figure: orders as [number, supplier, due, on hold, late, still to come], papers as [number, day, amount], buys as [request or change, day, items, units, value, how it stands]."""
        company, now, what = self.otb_firm(door, seen, body), otb.month_of(seen.site.today), body.get("what")
        g, m = rng.text(body.get("category")), otb.month_typed(body.get("month")) or now
        if (order := rng.text(body.get("order"))) and g in seen.groups:
            return self.order_lines(door, seen, company, order, otb.Tree(list(seen.groups.values())).under(g))
        if what not in FROM or g not in seen.groups and what != "older":
            refuse("Press a figure of a category.")
        mine, site = otb.Tree(list(seen.groups.values())).under(g) if g in seen.groups else [], seen.site
        first = min((x for _g, x in self.budgets_of(self.budget_rows(door, company=company))), default="")
        if what == "arrived":
            by: dict = {}
            for r in self.otb_arrived(door, company, otb.first_day(m), min(otb.last_day(m), site.today), self.otb_services(door), mine, ("name", "category", "day")):
                by[r["name"], str(r["day"])[:10]] = by.get((r["name"], str(r["day"])[:10]), 0.0) + rng.num(r["amount"])
            rows = sorted(([n, d, round(v, 2)] for (n, d), v in by.items() if round(v, 2)), key=lambda r: (r[1], r[0]), reverse=True)
        elif what == "planned":
            buys = self.otb_buys(door, site, company)
            groups, cost = self.otb_priced(door, site, company, {b["item"] for b in buys})
            by = {}
            for b in buys:
                if groups.get(b["item"]) in mine and max(otb.month_of(b["day"]) or now, now) == m:
                    x = by.setdefault((b["change"], b["request"], b["state"]), [b["request"], "", str(b["day"] or "")[:10], 0, 0.0, 0.0, b["state"], 0])
                    x[3], x[4], x[5], x[7] = x[3] + 1, x[4] + b["units"], x[5] + b["units"] * (cost.get(b["item"]) or 0), x[7] + (not cost.get(b["item"]))
                    x[2] = min(x[2], str(b["day"] or "")[:10])
            titles = {r["name"]: r.get("change_title") or r["name"] for r in by_names(lambda b: door.rows(rng.CHANGE, ["name", "change_title"], [["name", "in", b]]), {k[0] for k in by})}
            for (change, _r, _s), x in by.items():
                x[1] = titles.get(change, change)
            rows = sorted(by.values(), key=lambda x: (x[2], x[1], x[0]))
        else:
            services = self.otb_services(door)
            before, today = otb.first_day(now).isoformat(), site.today.isoformat()
            if what == "older":
                got = self.otb_coming(door, company, services, [POI, "schedule_date", "<", min(otb.first_day(first).isoformat(), before) if first else before])
            else:
                since = (otb.first_day(min(first or now, now)) if what == "late" else max(otb.first_day(m), site.today) if m == now else otb.first_day(m)).isoformat()      # what is late has a figure of its own: a list adds up to the one that was pressed
                until = (site.today - datetime.timedelta(days=1) if what == "late" else otb.last_day(m)).isoformat()
                got = by_names(lambda b: self.otb_coming(door, company, services, [POI, "item_group", "in", b], [POI, "schedule_date", ">=", since], [POI, "schedule_date", "<=", until]), mine)
            by = {}
            for r in got:
                d = str(r["due"])[:10]
                x = by.setdefault((r["name"], d), [r["name"], r.get("supplier_name") or "", d, int(r["status"] == "On Hold"), int(d < today), 0.0])
                x[5] += r["left"]
            rows = sorted(([*x[:5], round(x[5], 2)] for x in by.values()), key=lambda x: (x[2], x[0]))
        return {"lines": rows[:LINES_MOST], "more": max(0, len(rows) - LINES_MOST), "all": round(sum(r[5 if what != "arrived" else 2] for r in rows), 2)}

    def order_lines(self, door, seen, company: str, order: str, groups: list) -> dict:
        """What is still to come on one order, of a category: [style, size, the day it is due, units, amount]. Which boots are late, and are the nines in it?"""
        got = [r for r in self.otb_coming(door, company, self.otb_services(door), ["name", "=", order]) if r["category"] in groups]
        items = seen.site.items({r["item"] for r in got})
        seen.site.ranks(items)
        style = {r["name"]: r.get("item_name") for r in by_names(lambda b: door.rows("Item", ["name", "item_name"], [["name", "in", b]]), {x.get("variant_of") for x in items.row.values()} - {None, ""})}
        of = lambda i: (items.row.get(i) or {}).get("variant_of") or ""      # noqa: E731
        rows = sorted(([style.get(of(r["item"])) or items.called(r["item"]), items.size_words(r["item"]) if of(r["item"]) else "", str(r["due"])[:10], round(rng.num(r["units"]) * (1 - rng.num(r["got"]) / rng.num(r["qty"])), 3), round(r["left"], 2)] for r in sorted(got, key=lambda r: items.place(r["item"]))), key=lambda x: (x[2], x[0], x[1].split(" ")[0]))
        return {"lines": rows[:LINES_MOST], "more": max(0, len(rows) - LINES_MOST), "units": round(sum(r[3] for r in rows), 3), "all": round(sum(r[4] for r in rows), 2)}

    # ---- a change against the budget -----------------------------------------------------------------------------------------

    def against_budget(self, door, site: Site, change: str, end: float) -> dict:
        """What the change says of the budgets it touches, once its notices are written. One that could not be read in time, or at all, never holds a change up: the next pass writes it."""
        try:
            companies = sorted({r["company"] for r in door.rows(rng.BUDGET, ["company"], [])})
            if not companies:
                return {"against_budget": "", "budget_on": self.otb_clock(site)}
            if end - time.monotonic() < TIME_TO_READ:
                return {"against_budget": "", "budget_on": ""}
            out = []
            for c in companies:
                rows, now = self.budget_rows(door, company=c), otb.month_of(site.today)
                out += self.words_for(door, site, c, self.otb_basis(door, site, c, now), self.budgets_of(rows), {change}, len(companies) > 1)[change]
            if out:
                self.others_again(door, change)
            return {"against_budget": self.dated_words(out, site), "budget_on": self.otb_clock(site)}
        except TenantError as e:
            print(json.dumps({"budget_not_read": e.code or 0}), flush=True)
            return {"against_budget": "", "budget_on": ""}

    def page_beside(self, door, seen, body: dict) -> dict:
        """What a change that is still being made buys against the budgets, in the words it will say once it is sent. ``buys`` [company, item, month, units], as ``buyview.split`` gave them; priced here as every buy is, in the company's own money.
        A person kept to some stores is told nothing: a budget is the whole chain's."""
        said, site, change = [], seen.site, rng.text(body.get("change")) or "-"
        firms, now = {r["company"] for r in door.rows(rng.BUDGET, ["company"], [])}, otb.month_of(site.today)
        buys = [x for x in body.get("buys") or [] if isinstance(x, list) and len(x) == 4 and all(isinstance(v, str) for v in x[:3]) and otb.month_typed(x[2])][:SET_MOST * 20]
        if seen.only is None:
            for c in sorted(firms & {x[0] for x in buys}):
                basis, budgets = self.otb_kept(door, site, c, now, fresh=bool(body.get("fresh"))), self.budgets_of(self.budget_rows(door, company=c))      # read anew as the view opens, and kept for what she types then
                groups, cost = self.otb_priced(door, site, c, {x[1] for x in buys if x[0] == c})
                mine = [otb.Buy(change, groups.get(i) or "", otb.month_typed(m), rng.num(q) * cost[i] if cost.get(i) else None, i, rng.num(q)) for f, i, m, q in buys if f == c]
                basis = basis._replace(planned=[b for b in basis.planned if b.change != change] + mine)
                o = otb.Open(otb.Tree(list(seen.groups.values())), basis, budgets, site.today)
                words = self.words_for(door, site, c, basis, budgets, {change}, len(firms) > 1)[change] + [f"{c}: {w}" if len(firms) > 1 else w for w in otb.unbudgeted(o, change, self.otb_currency(door, c))]
                said += words + [f"Orders and receipts as of {rng.said(basis.read_at)}, {basis.read_at[11:]}."] * bool(words)
        return {"said": said}

    def others_again(self, door, but: str = "") -> None:
        """A change was sent, taken back, rejected or canceled: more is open now, or less, for the others that wait. The next pass says it on them."""
        door.update_many(rng.CHANGE, [{"name": c["name"], "budget_on": ""} for c in self.otb_waiting(door) if c["name"] != but and c.get("budget_on")])

    def dated_words(self, words: list, site: Site) -> str:
        clock = self.otb_clock(site)
        return "\n".join([*words[:20], f"Orders and receipts as of {rng.said(clock)}, {clock[11:]}."]) if words else ""

    def words_for(self, door, site: Site, company: str, basis: otb.Basis, budgets: dict, changes: set, named: bool = False) -> dict:
        """{a change: its sentences} against one company's budgets."""
        tree = otb.Tree(door.rows("Item Group", ["name", "lft", "rgt"], []))
        o, money = otb.Open(tree, basis, budgets, site.today), self.otb_currency(door, company)
        bare = {b.item for b in basis.planned if b.value is None and b.change in changes}
        row = {r["name"]: r for r in by_names(lambda b: door.rows("Item", ["name", "item_name", "variant_of"], [["name", "in", b]]), bare)}
        names = {r["name"]: r.get("item_name") for r in by_names(lambda b: door.rows("Item", ["name", "item_name"], [["name", "in", b]]), {r["variant_of"] for r in row.values() if r.get("variant_of")})}
        style = {i: r.get("variant_of") or i for i, r in row.items()}      # a style's sizes are said once, by its name
        one = otb.Open(tree, basis._replace(planned=[b._replace(item=style.get(b.item, b.item)) for b in basis.planned]), budgets, site.today) if bare else o
        return {c: [f"{company}: {w}" if named else w for w in otb.against(one, c, money, lambda i: names.get(i) or (row.get(i) or {}).get("item_name") or i)] for c in changes}

    WAITING = [["to_draft", "=", 1], ["approved_on", "is", "not set"], ["canceled_on", "is", "not set"], ["asked", "=", 0], ["progress", "is", "not set"]]

    def otb_waiting(self, door) -> list:
        """The changes with first orders that an approver may be reading now."""
        return [r for r in door.rows(rng.CHANGE, ["name", "against_budget", "budget_on"], [*self.WAITING, ["workflow_state", "not in", [rng.DRAFT, rng.REJECTED]]])]

    def say_again(self, door, site: Site, company: str, budgets: dict) -> None:
        """A budget was typed while changes wait for approval: what they say is said again, from a reading of this minute: the page's own may be older than the change. A site with budgets for two
        companies is said again by the pass, both together."""
        changes = {c["name"]: c for c in self.otb_waiting(door)}
        if not changes:
            return
        if {r["company"] for r in door.rows(rng.BUDGET, ["company"], [])} - {company}:
            door.update_many(rng.CHANGE, [{"name": c, "budget_on": ""} for c in changes])
            return
        self.write_words(door, site, changes, self.words_for(door, site, company, self.otb_basis(door, site, company, otb.month_of(site.today)), budgets, set(changes)))

    def write_words(self, door, site: Site, changes: dict, words: dict) -> None:
        """A change's sentences, where they are not what it says already, or not of today: each save is a line in its history."""
        for name, said in words.items():
            was = rng.text(changes[name].get("against_budget"))
            if said[:20] != was.split("\n")[:-1] or str(changes[name].get("budget_on") or "")[:10] != self.otb_clock(site)[:10]:
                door.update(rng.CHANGE, name, {"against_budget": self.dated_words(said, site), "budget_on": self.otb_clock(site)})

    # ---- the pass --------------------------------------------------------------------------------------------------------------

    def keep_budgets(self, door, site: Site, end: float) -> int:
        """The figures beside each budget: of the running month, the two before it and every later one, once a day; and of one that was typed or imported in Desk since."""
        rows, now, clock = self.budget_rows(door), otb.month_of(site.today), self.otb_clock(site)
        new = lambda r: not r.get("read_at") or round(rng.num(r["budget"]), 2) != round(rng.num(r.get("budget_read")), 2)      # noqa: E731 — typed or imported in Desk since
        waiting = {c["name"]: c for c in self.otb_waiting(door)}
        if not any(map(new, rows)):                          # a new budget is said on every one of them; else each once a day
            waiting = {k: c for k, c in waiting.items() if not c.get("budget_on") or str(c["budget_on"])[:10] < clock[:10]}
        if not rows:
            door.update_many(rng.CHANGE, [{"name": c, "against_budget": "", "budget_on": clock} for c in waiting])
            return 0
        rows = self.one_a_month(door, rows)
        old, done = otb.plus(now, -BACK), 0
        companies, said = sorted({r["company"] for r in rows if r.get("company")}), {c: [] for c in waiting}
        tree = otb.Tree(door.rows("Item Group", ["name", "lft", "rgt"], []))
        for company in companies:
            if time.monotonic() > end:
                raise Late
            mine = [r for r in rows if r["company"] == company and otb.month_of(r.get("month"))]
            changed = [r for r in mine if new(r)]
            daily = [r for r in mine if otb.month_of(r["month"]) >= old and str(r.get("read_at") or "")[:10] < clock[:10]]
            if not (changed or daily or waiting):
                continue
            todo = {r["name"]: r for r in (*daily, *(x for x in mine if changed and otb.month_of(x["month"]) >= old), *changed)}      # a first budget for an earlier month changes what is late
            basis, budgets = self.otb_kept(door, site, company, min([now, *(otb.month_of(r["month"]) for r in todo.values())]), fresh=True), self.budgets_of(mine)
            o = otb.Open(tree, basis, budgets, site.today)
            plan, body = self.plan_in_pass(door, site, company, o, mine, end) if any(otb.month_of(r["month"]) >= now for r in daily) else None, []
            for r in todo.values():
                m = otb.month_of(r["month"])
                body.append({"name": r["name"], "month": otb.first_day(m).isoformat(), "no_budget": int(intake.unset(r)), **intake.first_budget(r, None if intake.unset(r) else rng.num(r["budget"]), clock[:10]), **self.otb_beside(o, (r["item_group"], m), basis), **self.plan_beside(plan, (r["item_group"], m), intake.unset(r))})
                if not plan and intake.unset(r) and r.get("read_at"):      # what the day's first pass said of its plan stays
                    body[-1].pop("stands")
            if lost := door.update_many(rng.BUDGET, body):
                raise TenantError(f"{len(lost)} budgets could not be saved", 417)
            done += len(body)
            for c, words in self.words_for(door, site, company, basis, budgets, set(said), len(companies) > 1).items():
                said[c] += words
        self.write_words(door, site, waiting, said)
        return done

    @staticmethod
    def one_a_month(door, rows: list) -> list:
        """One row for each category, month and company: the later one, with what the one it takes the place of held of the plan; and that one goes."""
        by: dict = {}
        for r in rows:
            by.setdefault((r["item_group"], otb.month_of(r.get("month")), r["company"]), []).append(r)
        out = []
        for got in by.values():
            one = intake.joined(got)
            if len(got) > 1:
                door.update(rng.BUDGET, one["name"], {k: one[k] for k in ("budget", "no_budget", "planned_sales", "weeks_to_end", "plan_typed", "first_budget", "first_on", "budget_read", "read_at") if one.get(k) is not None})
                for r in got[:-1]:
                    door.delete(rng.BUDGET, r["name"])
            out.append(one)
        return out
