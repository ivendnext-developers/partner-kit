"""S94 — *Assortment planning*: the budget made (no framework, no network).

What a planner works out in a spreadsheet before a season, for a category and a month: **planned intake = planned sales + the stock to end the month with - the stock at its start.** Everything
is at cost. ``Plan`` works it out month after month from the running one; ``service/making.py`` reads what it stands on (``Sales``) and keeps what a person typed (``Typed``) on the *Category budget*.

The rules, each one a buyer can check by hand:
- *Last year* is what the sales of the same month a year ago took out of stock, at cost. The month the chain began in counts only where it sold from the first week.
- *Stock to end with* is the planned sales of the weeks that follow the month, day by day: 4 weeks after February are 28 of March's 31 days. A month after it with no planned sales counts as last
  year's, moved as the last planned month before it is planned on its own (8% up, where July is planned 8% up); where there is none, at the rate of the last month there was.
- A month starts with what the one before it ends with: its start, and what comes in, less what it sells. **What comes in is the planned intake, or what is ordered already where that is more.** In the
  running month it is what arrived and is ordered, an overdue order with it (since the first month with a budget, or up to two months without one), and what is still open of its budget; its start is no plan, it is what the shelves held.
- A category that has more than it needs has a planned intake of 0, and the month after starts with what is over.
"""

from __future__ import annotations

import math
import re
from collections import namedtuple

import otb
from rng import num, text

# ``last`` {(item group, month): cost of its sales}, ``start`` {item group: stock at the running month's first day}, ``sold`` {item group: cost of its sales since}, each of the group's own items
# alone; ``first`` the day of the first sale among those months; ``weeks`` what the same reading says by the week, packed (``service/trading.py``)
Sales = namedtuple("Sales", "last start sold first read_at weeks", defaults=(None,))
Typed = namedtuple("Typed", "sales weeks")                    # what a person gave; None where nothing was
Month = namedtuple("Month", "last sales start weeks ends intake bought sold why ahead", defaults=("",))      # ``ahead``: what the months nobody has planned yet count as, where its weeks run into them
FIRST_WEEK, WEEKS_MOST, PERCENT_MOST = 7, 52, 1000
OVERDUE = 2                          # months before the running one whose orders are still waited for, budget or none
YEAR = 12
GROWTH_MOST = 1.5                    # a month planned at more than half as much again as its last year says nothing of the months after it: a category that has just begun
IN_SEASON = 0.25                     # nor does one that sold next to nothing last year: less than so much of the category's average month


def whole(v: float) -> float:
    """To the nearest whole amount, a half up: nobody plans in cents."""
    return float(math.floor(v + 0.5))


def percent(words) -> float | None:
    """5, +5%, -3 or 2,5; None where it is none."""
    t = re.sub(r"[\s\u00a0%]", "", text(words)).replace("\u2212", "-").replace(",", ".")
    return float(t) if re.fullmatch(r"[+-]?\d{1,4}(?:\.\d{1,2})?", t) and -100 <= float(t) <= PERCENT_MOST else None


def weeks(words) -> float | None:
    """8, 6.5 or 6,5; 0 for a season that ends with nothing; None where it is none."""
    t = text(words).replace(",", ".")
    return float(t) if re.fullmatch(r"\d{1,2}(?:\.\d{1,2})?", t) and float(t) <= WEEKS_MOST else None


def changed(last: float, by: float) -> float:
    return max(0.0, whole(last * (1 + by / 100)))


class Plan:
    """The budget made, for one company. ``open_`` its open to buy, ``typed`` {(category, month): Typed}."""

    def __init__(self, open_: otb.Open, sales: Sales, typed: dict):
        self.open, self.typed, self.now, self.first = open_, typed, open_.now, sales.first
        self.read_at = sales.read_at
        up = lambda d: {g: v for (g, _m), v in open_.tree.up({(g, ""): v for g, v in d.items()}).items()}      # noqa: E731
        self.last, self.start, self.sold = open_.tree.up(sales.last), up(sales.start), up(sales.sold)
        self.sells = {g for g, _m in self.last}
        # *Late* on Open to buy begins with the first budget, for years of orders nobody closed are no goods to wait for; those of the last two months are
        waited = [m for m in (otb.plus(self.now, -k) for k in range(1, OVERDUE + 1)) if not open_.counts_late(m)]
        self.overdue = up({g: sum(open_.basis.due.get((g, m), 0.0) for m in waited) for g in {g for g, m in open_.basis.due if m in waited}})
        old = [orders for m, orders in open_.basis.past.items() if not open_.counts_late(m) and m not in waited]
        self.older = (len(set().union(*old)), sum(v for orders in old for v in orders.values())) if old else None
        self.kept: dict = {}

    def has_last(self, month: str) -> bool:
        """Whether the month a year before this one is over, and one the chain sold in from its first week."""
        was = otb.plus(month, -YEAR)
        began = otb.month_of(self.first) if self.first else ""
        return bool(began) and otb.plus(self.now, -YEAR) <= was < self.now and (began < was or began == was and otb.day(self.first).day <= FIRST_WEEK)

    def last_year(self, category: str, month: str) -> float | None:
        return self.last.get((category, otb.plus(month, -YEAR)), 0.0) if self.has_last(month) else None

    def sales(self, category: str, month: str) -> float | None:
        return (self.typed.get((category, month)) or Typed(None, None)).sales

    def growth(self, category: str, month: str) -> tuple[str, float]:
        """(the last planned month before one that is not, what it asks for each 1 of its last year); 1 where it has no last year, or is planned at a multiple of it. A month out of season is passed over: sandals
        planned at nothing for December say nothing of March."""
        average = sum(v for (g, _m), v in self.last.items() if g == category) / YEAR
        before = max((m for (g, m), t in self.typed.items() if g == category and t.sales is not None and self.now <= m < month and (self.last_year(g, m) or 0.0) >= IN_SEASON * average), default="")
        was = self.last_year(category, before) if before else None
        return before, by if was and (by := (self.sales(category, before) or 0.0) / was) <= GROWTH_MOST else 1.0

    def counted(self, category: str, month: str) -> float | None:
        """What a month with no planned sales counts as: last year's, moved as the last planned month before it."""
        was = self.last_year(category, month)
        return None if was is None else round(was * self.growth(category, month)[1], 6)

    def unplanned(self, category: str, month: str, w: float) -> list:
        """The months with no planned sales that the ``w`` weeks after a month run into, of those that last year answers for."""
        left, out = w * 7, []
        while left > 1e-9:
            month = otb.plus(month, 1)
            out += [month] if self.sales(category, month) is None and self.has_last(month) else []
            left -= otb.last_day(month).day
        return out

    def ahead(self, category: str, month: str, w: float) -> str:
        """August 2027 and September 2027 are not planned yet: they count as last year's, 8% up, as July 2027 is planned."""
        ms = self.unplanned(category, month, w)
        if not ms:
            return ""
        (ref, by), one = self.growth(category, ms[0]), len(ms) == 1
        p = round((by - 1) * 100, 1)
        how = f"{num(abs(p)):g}% {'up' if p > 0 else 'down'}" if p else ""
        return f"{' and '.join(map(otb.said, ms)) if len(ms) < 3 else f'{otb.said(ms[0])} to {otb.said(ms[-1])}'} {'is' if one else 'are'} not planned yet: {'it counts' if one else 'they count'} as last year's{f', {how}, as {otb.said(ref)} is planned' if how else ''}."

    def ends_with(self, category: str, month: str, w: float) -> float:
        """The planned sales of the ``w`` weeks after a month."""
        rate = (self.sales(category, month) or 0.0) / otb.last_day(month).day
        left, out = w * 7, 0.0
        while left > 1e-9:
            month = otb.plus(month, 1)
            days = otb.last_day(month).day
            v = self.sales(category, month)
            v = self.counted(category, month) if v is None else v
            rate = rate if v is None else max(0.0, v) / days
            out += rate * min(left, days)
            left -= days
        return out

    def at(self, category: str, month: str) -> Month:
        """One month of the plan, the running one or a later."""
        k = (category, month)
        if k not in self.kept:
            m = self.now
            while m < month and (category, m) in self.kept:
                m = otb.plus(m, 1)
            while m <= month:                                # month after month, never one inside the other
                self.kept[category, m] = self._month(category, m)
                m = otb.plus(m, 1)
        return self.kept[k]

    def _month(self, g: str, m: str) -> Month:
        c, t = self.open.at(g, m), self.typed.get((g, m)) or Typed(None, None)
        bought, last = c.arrived + c.to_come + c.late + (self.overdue.get(g, 0.0) if m == self.now else 0.0), self.last_year(g, m)
        if m == self.now:
            why = "" if t.sales is not None else f"Give {otb.said(m)} its planned sales first: {otb.said(otb.plus(m, 1))} starts with what it ends with."
            return Month(last, t.sales, self.start.get(g, 0.0), None, None, None, bought, self.sold.get(g, 0.0), why)
        start, ends, got, why = self.left(g, otb.plus(m, -1)), None, None, ""
        if t.weeks is not None and t.sales is not None:
            ends = self.ends_with(g, m, t.weeks)
        if start is None:
            why = self.missing(g, m)
        elif t.sales is None:
            why = "Give it its planned sales."
        elif t.weeks is None:
            why = "Say how many weeks of stock to end with."
        else:
            got = max(0.0, whole(t.sales + ends - start))
        return Month(last, t.sales, start, t.weeks, ends, got, bought, 0.0, why, self.ahead(g, m, t.weeks) if ends is not None else "")

    def left(self, g: str, m: str) -> float | None:
        """What a month ends with; None where its sales are not planned, or those of one before it."""
        x = self.at(g, m)
        if x.start is None or x.sales is None:
            return None
        comes = max(x.bought, x.intake) if x.intake is not None else x.bought + self.still_open(g, m)
        return max(0.0, x.start + comes - max(x.sales, x.sold))

    def still_open(self, g: str, m: str) -> float:
        """What is open of a category's budget; where it has none of its own, of the budgets under it: a department then ends its month with what its categories end theirs with."""
        o, tree = self.open, self.open.tree
        mine = [g] if (g, m) in o.budgets else tree.tops(x for x, y in o.budgets if y == m and g in tree.above.get(x, ()))
        return sum(max(0.0, o.at(x, m).open) for x in mine)

    def missing(self, g: str, month: str) -> str:
        """The first month before this one that has no planned sales."""
        m = self.now
        while m < month and self.sales(g, m) is not None:
            m = otb.plus(m, 1)
        return f"Give {otb.said(m)} its planned sales first: each month starts with what the one before it ends with."

    def inside(self, category: str, month: str) -> tuple | None:
        """What the planned sales and the planned intakes of the categories under this one add to; None where none has any. One of them with too much does not help another, as it does in the
        category's own: the two can differ."""
        tree = self.open.tree
        mine = tree.tops(g for (g, m), t in self.typed.items() if m == month and t.sales is not None and g != category and category in tree.above.get(g, ()))
        return self._sums(mine, month) if mine else None

    def total(self, month: str) -> tuple | None:
        """(planned sales, planned intake) of the highest category with planned sales in each branch, so that nothing is counted twice; None where no category has any."""
        tops = self.open.tree.tops(g for (g, m), t in self.typed.items() if m == month and t.sales is not None)
        return self._sums(tops, month) if tops else None

    def _sums(self, groups: list, month: str) -> tuple:
        """(the planned sales, the planned intakes) of these added up; no sum of intakes while one of them has none: it would read as nothing to buy."""
        intakes = [self.at(g, month).intake for g in groups]
        return sum(self.sales(g, month) for g in groups), None if None in intakes else sum(intakes)

    def told_first(self) -> str:
        """What a chain in its first year is told: from which month last year answers, and what to do until then."""
        if not self.first:
            return "No sales are kept in iVendNext before this month, so there is no last year to start from. Type the planned sales, at cost, or paste them from a spreadsheet."
        began = otb.month_of(self.first)
        if began <= otb.plus(self.now, -YEAR - 1):
            return ""                                        # there was a month before the first that is asked for: every month has its last year
        since = began if otb.day(self.first).day <= FIRST_WEEK else otb.plus(began, 1)
        d = otb.day(self.first)
        return f"Sales are kept in iVendNext since {d.day} {d:%B %Y}, so last year answers from {otb.said(otb.plus(since, YEAR))}. Until then type the planned sales, at cost, or paste them from a spreadsheet." if since > otb.plus(self.now, -YEAR) else ""


def first_budget(row: dict, v: float | None, today: str) -> dict:
    """The first budget of a category and month, kept beside the working one: as it stood at the end of the day it was first given, so that a slip put right the same day is not what is kept.
    ``row`` what stands (none for a new one), ``v`` the budget it gets now."""
    on = str(row.get("first_on") or "")[:10]
    if v is None and on == today:                            # typed on the wrong category, and taken away again
        return {"first_budget": 0, "first_on": None}
    return {"first_budget": v, "first_on": today} if v is not None and on in ("", today) else {}


def unset(row: dict) -> bool:
    """A row that holds a plan and no budget yet. One imported with planned sales and a budget of 0 is such a row too, until somebody has seen its budget read."""
    return not num(row.get("budget")) and bool(num(row.get("no_budget")) or num(row.get("planned_sales")) and not text(row.get("read_at")))


def typed(row: dict) -> Typed:
    """What a row holds of a plan. The site keeps an empty number as 0, so ``plan_typed`` says which 0 a person gave."""
    given = text(row.get("plan_typed")).split()
    one = lambda f, k: num(row.get(f)) if num(row.get(f)) or k in given else None      # noqa: E731
    return Typed(one("planned_sales", "sales"), one("weeks_to_end", "weeks"))


def plan_body(t: Typed) -> dict:
    return {"planned_sales": t.sales or 0, "weeks_to_end": t.weeks or 0, "plan_typed": " ".join(k for k, v in (("sales", t.sales), ("weeks", t.weeks)) if v is not None)}


def joined(rows: list) -> dict:
    """The rows of one category and month as one: the later budget stands, with what only an earlier row holds: a plan, and the first budget."""
    out: dict = {}
    for r in rows:
        plan = Typed(*(b if b is not None else a for a, b in zip(typed(out), typed(r))))
        budget = {k: out.get(k) for k in ("budget", "no_budget", "budget_read", "read_at")} if out and unset(r) else {"no_budget": int(unset(r))}
        out = {**r, **plan_body(plan), **budget, **({k: out[k] for k in ("first_budget", "first_on")} if out.get("first_on") else {})}
    return out
