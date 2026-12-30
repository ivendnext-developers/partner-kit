"""S94 — the budget made: the view *Make the budget* of the page *Open to buy*. A part of the service (``app.Service``), in a file of its own; ``intake.py`` holds the sums and the words.

    POST /rng/api/otb_plan       one company's categories by month, from the running one on: last year at cost, planned sales, the stock at the start, weeks and stock to end with, the planned
                                 intake that follows, what is bought already, and the budget
    POST /rng/api/otb_plan_set   planned sales and weeks typed or pasted; both filled for many categories at once, from last year and one percentage; or the planned intake taken as the budget
    in the pass                  ``plan_in_pass``: the figures beside each plan, once a day

**Last year at cost is what the site's own stock ledger says its sales took out,** by the day the goods left: invoices that move stock, which a till day becomes, and delivery notes; returns come off. No
price of an invoice is in it. The ledger has no index by day, so each read passes over all of it: thirteen months of 3 million lines, with two years of 1.2 million till lines beside them for the view
*By week* (``trading.py``), take 9 to 10 seconds (measured). The day's first reading is therefore kept on a *Range reading* of its own, one for each company, and every press of that day is worked out
from it.
"""

from __future__ import annotations

import datetime
import json
import time

import intake
import otb
import rng
from page import refuse
from retailer import Late, Site, TenantError, together

SLE, SOLD = "Stock Ledger Entry", ["Sales Invoice", "Delivery Note"]
PARTS = (-13, -8, -4, 0)             # thirteen months in three reads side by side; one more than a year tells whether the first of the twelve was a whole one
SIDE_BY_SIDE = 5                     # reads of the ledger and of the sales at once
TIME_FOR_SALES = 120.0               # the pass begins to read them only with this left
OVER = "The budget is made for the running month and later ones. Pick a later month under From."


class MakeBudget:
    # ---- what is read --------------------------------------------------------------------------------------------------------

    def sales_read(self, door, site: Site, company: str) -> intake.Sales:
        """Thirteen months of the stock ledger, by item group, day and kind of paper: what sales took out by month, for the budget; and with it, from the same reading, what the weeks need
        (``trading.py``)."""
        now, clock = otb.month_of(site.today), self.otb_clock(site)
        mine = [["is_cancelled", "=", 0], ["company", "=", company]]
        starts = [otb.first_day(otb.plus(now, k)) for k in PARTS]
        cuts = [min(starts[0], self.weeks_from(site)), *starts[1:]]

        def part(a: datetime.date, b: datetime.date | None) -> list:
            days = ["posting_date", "between", [a.isoformat(), (b - datetime.timedelta(days=1)).isoformat()]] if b else ["posting_date", ">=", a.isoformat()]
            return door.rows(SLE, ["item_code.item_group as category", "posting_date as day", "voucher_type as kind", "sum(stock_value_difference) as amount", "sum(actual_qty) as units"], [*mine, days], group_by="category, day, kind")
        shelf, sold_, came, *parts = together([
            lambda: door.rows("Bin", ["item_code.item_group as category", "sum(stock_value) as amount", "sum(actual_qty) as units"], [["warehouse.company", "=", company]], group_by="category"),
            lambda: self.sold_or_none(door, site, company), lambda: self.otb_arrived(door, company, self.weeks_from(site), site.today, self.otb_services(door)),
            *(lambda a=a, b=b: part(a, b) for a, b in zip(cuts, [*cuts[1:], None]))], SIDE_BY_SIDE)
        last, start, sold, began = {}, {}, {}, ""
        for r in shelf:
            start[r["category"]] = start.get(r["category"], 0.0) + rng.num(r["amount"])
        for r in (r for p in parts for r in p):
            g, d, amount = r["category"], str(r["day"])[:10], rng.num(r["amount"])
            if d >= starts[-1].isoformat():                  # the shelves now, less what moved since the first: what they held then
                start[g] = start.get(g, 0.0) - amount
            if r["kind"] not in SOLD:
                continue
            began = min(began or d, d)
            if d >= starts[-1].isoformat():
                sold[g] = sold.get(g, 0.0) - amount
            elif d >= starts[0].isoformat():
                last[g, d[:7]] = last.get((g, d[:7]), 0.0) - amount
        return intake.Sales(last, start, sold, began, clock, self.weeks_kept(site, shelf, sold_, came, [r for p in parts for r in p], clock) if sold_ is not None else None)

    def sold_or_none(self, door, site: Site, company: str) -> list | None:
        """The weeks' sales; none where the tills' sales could not be read: a budget is made without them."""
        try:
            return self.sold_by_day(door, site, company)
        except TenantError as e:
            print(json.dumps({"tills_not_read": e.code or 0}), flush=True)
            return None

    def sales_of(self, door, site: Site, company: str, fresh: bool = False) -> intake.Sales:
        """The day's reading, where there is one; else a new one, kept for the day."""
        key, today = rng.key_of("sales at cost", company), site.today.isoformat()
        kept = next(iter(door.rows(rng.READING, ["name", "read_at", "figures"], [["pair_key", "=", key]])), None)
        if kept and not fresh and str(kept.get("read_at") or "")[:10] == today and kept.get("figures"):
            x = json.loads(kept["figures"])
            return intake.Sales({(g, m): v for g, m, v in x["last"]}, x["start"], x["sold"], x["first"], kept["read_at"])
        s = self.sales_read(door, site, company)
        row = {"compared": f"Sales at cost, {company}"[:140], "read_at": s.read_at, "figures": json.dumps({"last": [[g, m, round(v, 2)] for (g, m), v in s.last.items()], "start": s.start, "sold": s.sold, "first": s.first}), "size_figures": s.weeks, "written_on": None}
        door.update(rng.READING, kept["name"], row) if kept else door.insert(rng.READING, {**row, "pair_key": key})
        return s

    def typed_of(self, rows: list) -> dict:
        """{(category, month): what is typed of its plan}, of those that have any."""
        return {k: t for k, got in self.by_month(rows).items() if (t := intake.typed(intake.joined(got))) != intake.Typed(None, None)}

    # ---- the page's calls --------------------------------------------------------------------------------------------------------

    def plan_months(self, body: dict, now: str) -> list:
        return [m for m in self.otb_span(body, now) if m >= now] or refuse(OVER)

    def page_otb_plan(self, door, seen, body: dict) -> dict:
        company, now = self.otb_firm(door, seen, body), otb.month_of(seen.site.today)
        months, rows = self.plan_months(body, now), self.budget_rows(door, company=company)
        basis, sales = together([lambda: self.otb_kept(door, seen.site, company, now, fresh=True), lambda: self.sales_of(door, seen.site, company, bool(body.get("fresh")))])
        return self.plan_told(seen, months, self.plan_from(seen, basis, sales, rows), self.firsts_of(rows))

    def plan_from(self, seen, basis: otb.Basis, sales: intake.Sales, rows: list) -> intake.Plan:
        return intake.Plan(otb.Open(otb.Tree(list(seen.groups.values())), basis, self.budgets_of(rows), seen.site.today), sales, self.typed_of(rows))

    @staticmethod
    def plan_told(seen, months: list, p: intake.Plan, firsts: dict) -> dict:
        """The plan as the page draws it: a cell is [last year, planned sales, stock at the start, weeks to end with, stock to end with, planned intake, bought already, sold so far, budget, the first
        budget where it was another, what the planned sales under it add to, and the planned intakes, what is still to be given, what months nobody has planned yet count as]; none where there is nothing to say."""
        cents = lambda *vs: [None if v is None else round(v, 2) for v in vs]      # noqa: E731
        out, tree = [], p.open.tree
        for g in tree.order:
            cells = []
            for m in months:
                x, b, inner = p.at(g, m), p.open.budgets.get((g, m)), p.inside(g, m) or (None, None)
                first = firsts.get((g, m)) if b is not None else None
                cells.append([*cents(x.last, x.sales, x.start, x.weeks, x.ends, x.intake, x.bought, x.sold, b, None if first is None or not round(first - b, 2) else first, *inner), x.why, x.ahead]
                             if any(v is not None for v in (x.sales, x.weeks, b, inner[0])) or x.last is not None and g in p.sells or any(round(v or 0, 2) for v in (x.start, x.bought)) else 0)
            out.append([g, tree.depth(g), cells])
        totals = [cents(*t) if (t := p.total(m)) else 0 for m in months]
        return {"months": [[m, otb.said(m), int(m > p.now)] for m in months], "rows": out, "totals": totals, "since": p.told_first(), "older": [p.older[0], round(p.older[1], 2)] if p.older else None, "read_at": p.open.basis.read_at, "sales_at": p.read_at}

    def page_otb_plan_set(self, door, seen, body: dict) -> dict:
        """One of: ``cells`` [category, month, sales or weeks, words, what the page showed] · ``paste``, planned sales as on *Open to buy* · ``fill`` {categories, percent, weeks} · ``budgets``
        [category, month, words, what the page showed], the planned intake as she read it."""
        company, now, site = self.otb_firm(door, seen, body), otb.month_of(seen.site.today), seen.site
        months, rows, new, plans, said = self.plan_months(body, now), self.budget_rows(door, company=company), {}, {}, []
        typed, budgets = self.typed_of(rows), self.budgets_of(rows)
        basis, sales = self.otb_kept(door, site, company, now), self.sales_of(door, site, company)
        give = lambda k, **what: plans.__setitem__(k, (plans.get(k) or typed.get(k) or intake.Typed(None, None))._replace(**what))      # noqa: E731
        ok = lambda x, size: isinstance(x, list) and len(x) == size and x[0] in seen.groups and (otb.month_typed(x[1]) or "") >= now      # noqa: E731
        if isinstance(p := body.get("fill"), dict):
            said = self.filled(p, [g for g in p.get("categories") or [] if g in seen.groups], months, self.plan_from(seen, basis, sales, rows), give)
        elif body.get("budgets"):
            cells = [[x[0], otb.month_typed(x[1]), rng.text(x[2]), x[3]] for x in body["budgets"] if ok(x, 4)]
            new, said = self.typed_over(cells, budgets, otb.figure, "budget", otb.unread, len(cells))      # what the page offered, however much
        else:
            cells, wrong = [], []
            if isinstance(p := body.get("paste"), dict):
                cells, wrong = self.pasted_cells(seen, p)
                if over := sorted({m for _g, m, _w, _x in cells if m < now}):
                    wrong.append(f"{rng.named(otb.said(m) for m in over)} {'is' if len(over) == 1 else 'are'} over: nothing is planned there")
                cells = [["sales", c] for c in cells if c[1] >= now]
            else:
                cells = [[x[2], [x[0], otb.month_typed(x[1]), rng.text(x[3]), x[4]]] for x in body.get("cells") or [] if ok(x, 5) and x[2] in ("sales", "weeks")]
            for what, read, one, unread in (("sales", otb.figure, "planned figure", otb.unread), ("weeks", intake.weeks, "number of weeks", lambda bad: f"Write the weeks as a number from 0 to {intake.WEEKS_MOST}, as 8 or 6.5: {rng.named(w[:20] for _g, _m, w in bad)} was left out.")):
                got, more = self.typed_over([c for w, c in cells if w == what], {k: v for k, t in typed.items() if (v := getattr(t, what)) is not None}, read, one, unread)
                for k, v in got.items():
                    give(k, **{what: v})
                said += more
            said = [f"{w}." for w in wrong] + said
        after = {**typed, **plans}
        budgets = {k: v for k, v in {**budgets, **new}.items() if v is not None}
        plan = intake.Plan(otb.Open(otb.Tree(list(seen.groups.values())), basis, budgets, site.today), sales, after)
        if new or plans:
            self.save_budgets(door, site, company, new, plans, self.by_month(rows), plan.open, basis, plan)
            self.say_what_waits(door, site, company, new, budgets)
        # the weeks are given to every category shown. One with no plan of its own counts only where it sold and nothing under it is planned: an empty item group has nothing to count, a department is worked out from its categories
        counts = lambda g, m, t: t.weeks and (t.sales is not None or g in plan.sells and plan.inside(g, m) is None)      # noqa: E731
        if isinstance(body.get("fill"), dict) and (runs := sorted({r for (g, m), t in plans.items() if m in months and counts(g, m, t) for r in plan.unplanned(g, m, t.weeks)})):
            said.append(f"Weeks that run past {otb.said(otb.plus(runs[0], -1))} count last year's sales, moved as you planned it: press a category to see by how much.")
        return {"set": len(new) + len(plans), "said": said, **self.plan_told(seen, months, plan, self.firsts_of(self.budget_rows(door, company=company)))}

    @staticmethod
    def filled(p: dict, groups: list, months: list, plan: intake.Plan, give) -> list:
        """Planned sales from last year and one percentage, and the weeks to end with, for these categories in the months on the screen; what could not be filled is said."""
        by, w = intake.percent(p.get("percent")), intake.weeks(p.get("weeks"))
        for words, v, what in ((p.get("percent"), by, "the change as a percentage, as 5 or -3"), (p.get("weeks"), w, f"the weeks as a number from 0 to {intake.WEEKS_MOST}")):
            if rng.text(words) and v is None:
                refuse(f"{rng.text(words)[:20]} could not be read. Write {what}.")
        if by is None and w is None:
            refuse("Type a percentage first: 0 plans the same as last year. Or the weeks of stock to end with.")
        ahead, m = [], plan.now                              # the months between this one and the first on the screen: each month starts with what the one before it ends with
        while m < months[0]:
            ahead, m = [*ahead, m], otb.plus(m, 1)
        said, none, bare = [], [m for m in months if not plan.has_last(m)], [g for g in groups if g not in plan.sells]
        over, before, gaps, nought = 0, set(), set(), set()
        for g in groups:
            for m in (*ahead, *months):
                was, typed = plan.sales(g, m), plan.typed.get((g, m)) or intake.Typed(None, None)
                if by is not None and plan.has_last(m) and g not in bare and (m in months or was is None):
                    v = intake.changed(plan.last_year(g, m), by)
                    over += was is not None and was != v
                    before |= {m} & set(ahead)
                    if m in months and not v and not plan.last_year(g, m):      # 100% less is her own nought
                        nought.add(g)
                    give((g, m), sales=v)
                elif m in ahead and was is None and g not in bare:
                    gaps.add(m)
                if w is not None and m > plan.now and (m in months or typed.weeks is None):
                    over += typed.weeks is not None and typed.weeks != w
                    give((g, m), weeks=w)
        if over:
            said.append(f"{rng.many(over, 'figure')} that {'was' if over == 1 else 'were'} there before {'was' if over == 1 else 'were'} written over.")
        span = lambda ms: otb.said(min(ms)) + (f" to {otb.said(max(ms))}" if len(ms) > 1 else "")      # noqa: E731
        if before:
            said.append(f"{span(before)} had no planned sales and {'was' if len(before) == 1 else 'were'} filled too: each month starts with what the one before it ends with.")
        if gaps - before:
            said.append(f"{span(gaps - before)} {'has' if len(gaps - before) == 1 else 'have'} no planned sales yet, and nothing can be worked out before {'it does' if len(gaps - before) == 1 else 'they do'}: pick {otb.said(min(gaps - before))} under From.")
        if nought:
            said.append(f"{rng.named(sorted(nought))} sold nothing in some of these months last year, so 0 is planned there. Type over it where that is wrong.")
        if by is not None and none:
            said.append(f"{rng.named(otb.said(m) for m in none)} {'has' if len(none) == 1 else 'have'} no whole month a year earlier to start from: type the planned sales.")
        if by is not None and bare and len(none) < len(months):
            said.append(f"{rng.named(bare)} sold nothing in the last year: type the planned sales of any you will sell.")
        return said

    # ---- what the record keeps ----------------------------------------------------------------------------------------------------

    @staticmethod
    def plan_beside(plan: intake.Plan | None, k: tuple, no_budget: bool) -> dict:
        """What a row keeps beside what was typed of its plan."""
        if not plan or k[1] < plan.now or k not in plan.typed:
            return {}
        x = plan.at(*k)
        return {"last_year": round(x.last or 0, 2), "stock_at_start": round(x.start or 0, 2), "planned_intake": x.intake or 0, **({"stands": f"No budget yet: {otb.money(x.intake)} is planned to come in"} if no_budget and x.intake is not None else {})}

    def plan_in_pass(self, door, site: Site, company: str, o: otb.Open, rows: list, end: float) -> intake.Plan | None:
        """The plan of one company, for the figures its rows keep; none where nothing is planned. Sales that could not be read hold no budget up."""
        typed = {k: t for k, t in self.typed_of(rows).items() if k[1] >= o.now}
        if not typed:
            return None
        if end - time.monotonic() < TIME_FOR_SALES:
            raise Late
        try:
            return intake.Plan(o, self.sales_of(door, site, company), typed)
        except TenantError as e:
            print(json.dumps({"sales_not_read": e.code or 0}), flush=True)
            return None
