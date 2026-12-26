"""S94 — *Assortment planning*: the week (no framework, no network).

What a planner reads on a Monday: each category's week beside the same week last year and beside its plan, which stores it was, which departments a store was; where a season ends at the
pace of the last four weeks on last year; how often a category's stock turns in a year; and which items make most of a category's sales. ``service/trading.py`` reads what it stands on.

The rules, each one a planner can check by hand:
- A week starts on the site's own first day. *The same week last year* is the one 52 weeks before, so that a Saturday stands beside a Saturday.
- **Sales are at selling price, before tax,** as the app *Sales vs last year* reads them: the tills' sales, and the invoices no till made. **A plan, a cost and a stock are at cost.**
- *Same stores* are those that sold something in a week both this year and last: a store that opened since, or was shut, is left out of the comparison on both sides.
- A plan is a month's, for the whole chain. A week of it is the part that the same week had of last year's month; in a first year, its days' share. **What the plan asks of one store** is that store's own
  last year, moved as the plan moves the last year of all the stores that sold in both: planned to sell 5% more than last year, every store is asked for 5% more than its own.
- An order is waited for from the first month with a budget, and for two months without one, as *Make the budget* waits for it.
"""

from __future__ import annotations

import datetime
from collections import Counter, namedtuple

import otb
from intake import OVERDUE
from rng import day, many, named, num

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
YEAR, BACK, AHEAD = 52, 52, 26       # weeks: a year, how far back a week can be looked at, and how far ahead
HEAD = 57                            # weeks of the stock ledger: a year's turn needs 53 week ends, and last year's cost of the last four weeks 56
RATE = 4                             # the weeks a rate is taken from: the one place a forecast could go later
LEAST_OF_LAST = 4                    # last year's same four weeks are something to go by where they sold at least a quarter of what its weeks to come did: else a season's first weeks would be multiplied by ten
NET, UNITS, COST, MOVED, MOVED_UNITS, CAME, CAME_UNITS, NET_HEAD = range(8)      # what one item group's own items did in one week; the last: of its net, that of the days
#                                                                                which, a year on, stand in the first of the two months that the week of then begins in and ends in

# ``start`` the running week's first day, ``goods`` {item group: {how many weeks from the running one: the eight figures above}}, ``shelf`` {item group: [what its stock is worth, how many]},
# ``began`` the day of the first sale that was read
Kept = namedtuple("Kept", "start goods shelf began read_at")


def first_of(d: datetime.date, starts: str) -> datetime.date:
    """The first day of the week a day is in; iVendNext's own default is Sunday."""
    return d - datetime.timedelta(days=(d.weekday() - DAYS.index(starts if starts in DAYS else "Sunday")) % 7)


def said(d: datetime.date) -> str:
    """14 December 2026"""
    return f"{d.day} {d:%B %Y}"


def put(goods: dict, group: str, k: int, what: int, v: float) -> None:
    goods.setdefault(group, {}).setdefault(k, [0.0] * 8)[what] += v


class Trading:
    """The weeks of one company. ``open_`` its open to buy, ``planned`` {(category, month): planned sales at cost}."""

    def __init__(self, open_: otb.Open, kept: Kept, planned: dict):
        self.open, self.tree, self.plans, self.start, self.read_at = open_, open_.tree, planned, day(kept.start), kept.read_at
        self.began = day(kept.began)
        self.goods, self.shelf, self.ends, self.parts = {}, {}, {}, {}
        for g, weeks in kept.goods.items():
            for up in self.tree.above.get(g, ()):             # a line keeps the name of a group that was deleted since: it is in none
                mine = self.goods.setdefault(up, {})
                for k, v in weeks.items():
                    mine[int(k)] = [a + b for a, b in zip(mine.get(int(k)) or [0.0] * 8, v)]
        for g, v in kept.shelf.items():
            for up in self.tree.above.get(g, ()):
                self.shelf[up] = [a + b for a, b in zip(self.shelf.get(up) or [0.0, 0.0], v)]
        self.came, self.due = {}, {}                          # {category: {week: [amount, units]}}, of this minute
        for rows, out in ((open_.basis.came_on or {}, self.came), (open_.basis.due_on or {}, self.due)):
            for (g, d), v in rows.items():
                k = max(0, self.week(day(d)))                 # what is due already comes in the running week, if it comes
                if out is self.came and day(d) < self.start or out is self.due and not (otb.month_of(d) >= otb.plus(open_.now, -OVERDUE) or open_.counts_late(otb.month_of(d))):
                    continue
                for up in self.tree.above.get(g, ()):
                    mine = out.setdefault(up, {})
                    mine[k] = [a + b for a, b in zip(mine.get(k) or [0.0, 0.0], v)]

    # ---- the weeks ----

    def week(self, d: datetime.date) -> int:
        return (d - self.start).days // 7

    def first(self, k: int) -> datetime.date:
        return self.start + datetime.timedelta(days=7 * k)

    def last(self, k: int) -> datetime.date:
        return self.first(k + 1) - datetime.timedelta(days=1)

    def of(self, category: str, k: int, what: int) -> float:
        return (self.goods.get(category, {}).get(k) or [0.0] * 8)[what]

    def has_last(self, k: int) -> bool:
        """The chain sold already when the same week a year before began."""
        return bool(self.began) and self.began <= self.first(k - YEAR)

    def last_year(self, category: str, k: int, what: int = NET) -> float | None:
        return self.of(category, k - YEAR, what) if self.has_last(k) else None

    def stock(self, category: str, k: int, units: bool = False) -> float:
        """At cost, on the last day of a week that is over; now, in the running one: the shelves, less what moved after it."""
        at = (category, k, units)
        if at not in self.ends:
            now, what = (self.shelf.get(category) or [0.0, 0.0])[units], MOVED_UNITS if units else MOVED
            for j in range(0, -HEAD, -1):
                self.ends[category, j, units] = now
                now -= self.of(category, j, what)
        return self.ends.get(at, 0.0)

    def arrived(self, category: str, k: int) -> tuple:
        """(at cost, units) of what came in; in the running week as of this minute."""
        return tuple(self.came.get(category, {}).get(0) or (0.0, 0.0)) if not k else (self.of(category, k, CAME), self.of(category, k, CAME_UNITS))

    def to_come(self, category: str, k: int) -> tuple:
        """(at cost, units) still to come in a week, on orders; in the running one, what is late as well."""
        return tuple(self.due.get(category, {}).get(k) or (0.0, 0.0))

    def planned(self, category: str, k: int) -> float | None:
        """The planned sales of a week, at cost: its part of its month's, or of its two months'; None where one of them has no plan."""
        months = Counter(otb.month_of(self.first(k) + datetime.timedelta(days=d)) for d in range(7))
        return None if any((category, m) not in self.plans for m in months) else sum(self.plans[category, m] * self.part(category, m, k) for m in months)

    def part(self, category: str, month: str, k: int) -> float:
        """The part of a month's plan that falls in a week: as last year's sales fell in the month's weeks, so that the week before Christmas is asked for more than the first of December. With no last
        year for one of them, or nothing sold, each day has the same."""
        at = (category, month)
        if at not in self.parts:
            days = Counter(self.week(otb.first_day(month) + datetime.timedelta(days=d)) for d in range(otb.last_day(month).day))
            sold = lambda j: self.of(category, j - YEAR, NET_HEAD) if otb.month_of(self.first(j)) == month else self.of(category, j - YEAR, NET) - self.of(category, j - YEAR, NET_HEAD)      # noqa: E731
            weights = {j: max(0.0, sold(j)) for j in days} if all(self.has_last(j) for j in days) else {}
            weights = weights if sum(weights.values()) > 0 else days
            self.parts[at] = {j: v / sum(weights.values()) for j, v in weights.items()}
        return self.parts[at][k]

    # ---- several weeks together ----

    def sum(self, category: str, weeks, what: int) -> float:
        return sum(self.of(category, k, what) for k in weeks)

    def plan_of(self, category: str, weeks) -> float | None:
        got = [self.planned(category, k) for k in weeks]
        return None if None in got else sum(got)

    def pace(self, category: str, weeks) -> float | None:
        """What the plan asks of these weeks for each 1 of last year: both at cost, both the whole chain's. None with no plan, or no last year."""
        if any(k - YEAR < -HEAD or not self.has_last(k) for k in weeks):
            return None
        plan, was = self.plan_of(category, weeks), self.sum(category, [k - YEAR for k in weeks], COST)
        return plan / was if plan is not None and was > 0 else None

    # ---- where the season ends at this rate ----

    def at_rate(self, category: str, a: int, b: int) -> dict | None:
        """The season from week ``a`` to week ``b`` at the pace of its last four whole weeks; None where it is over, or has no whole week yet. **Each week to come sells what the same week sold last year, moved
        as the last four weeks moved on theirs** (``by`` "last year"): after Christmas the weeks before it say nothing of January. With no last year to go by, or where it sold next to nothing in those four, each week sells
        what the four did on average (``by`` "rate")."""
        whole = range(max(a, -BACK), 0)
        if b < 0 or not whole:
            return None
        rate, ahead = whole[-RATE:], range(b + 1)
        net, cost = (self.sum(category, rate, f) / len(rate) for f in (NET, COST))
        was, then = self.sum(category, [k - YEAR for k in rate], NET) / len(rate), lambda k: max(0.0, self.of(category, k - YEAR, NET))
        known = self.has_last(rate[0]) and was > 0 and net > 0 and was * LEAST_OF_LAST >= sum(map(then, ahead)) / len(ahead) > 0
        part = (lambda k: then(k) / was) if known else lambda k: 1.0      # a week to come beside the average of the four, at selling price and at cost alike
        costs = [cost * part(k) for k in ahead]
        stock = here = self.stock(category, -1) + self.arrived(category, 0)[0]
        out = None
        for k in ahead:
            here += self.to_come(category, k)[0] - costs[k]
            stock += self.to_come(category, k)[0]
            out = k if here < 0 and out is None else out
        ends = stock - sum(costs)

        def lasts(held: float) -> float | None:              # how many of the weeks after the season it covers; more than a year of them, None
            if not known:
                return held / cost if cost > 0 else None
            k, n = b + 1, 0.0
            while held > 0 and n < YEAR:
                c = cost * part(k % YEAR)                    # past a year from now the same weeks come round again
                if c >= held:
                    return n + held / c
                held, k, n = held - c, k + 1, n + 1
            return None if held > 0 else n
        months, m = [], self.open.now
        while otb.last_day(m) <= self.last(b):
            months.append(m)
            m = otb.plus(m, 1)
        bare = [m for m in months if (category, m) not in self.open.budgets]
        more = sum(max(0.0, self.open.at(category, m).open) for m in months if m not in bare)
        return {"weeks": len(rate), "by": "last year" if known else "rate", "moved": round((net / was - 1) * 100, 1) if known else None, "sells": self.sum(category, whole, NET) + sum(net * part(k) for k in ahead), "ends": ends, "worth": lasts(ends),
                "out": self.first(out) if out is not None else None, "more": ends + more if len(bare) < len(months) else None, "more_worth": lasts(ends + more) if len(bare) < len(months) else None, "bare": bare}

    # ---- stock turn ----

    def turn(self, category: str, k: int = -1) -> dict | None:
        """How often a category's stock turned in the year to the end of a week, and over how many weeks where there are fewer."""
        if not self.began:
            return None
        n = min(YEAR, HEAD + k - 1, k - self.week(self.began + datetime.timedelta(days=6)) + 1)      # from the first whole week the chain sold in
        if n < 1:
            return None
        weeks = range(k - n + 1, k + 1)
        got = turned(self.sum(category, weeks, COST), [self.stock(category, j) for j in range(k - n, k + 1)], n, YEAR)
        return got and {**got, "over": n}


def rate_said(r: dict | None, category: str) -> list:
    """The two sentences under a category's weeks."""
    if not r:
        return []
    worth = lambda v: f", {_one(v)} weeks' worth" if v is not None else ", more than a year's worth" if r["by"] == "last year" else ""      # noqa: E731
    several = r["weeks"] > 1
    if r["by"] == "last year":                               # the last four weeks beside the same four of last year, carried over last year's weeks to come
        beside = f"{abs(r['moved']):g}% {'above' if r['moved'] > 0 else 'below'}" if r["moved"] else "level with"
        rate = f"At the pace of {'the last ' + many(r['weeks'], 'week') if several else 'last week'}, {beside} the same week{'s' * several} last year"
    else:
        rate = f"At the rate of the last {many(r['weeks'], 'week')}" if several else "At last week's rate"
    out = [f"{rate}, {category} sells {otb.money(r['sells'])} this season at selling price, and "
           + (f"runs out in the week of {said(r['out'])}: it is {otb.money(-r['ends'])} short at cost by the end." if r["out"] and r["ends"] < 0 else f"ends it with {otb.money(r['ends'])} of stock at cost{worth(r['worth'])}.")]
    if r["out"] and r["ends"] >= 0:
        out.append(f"Before that it runs out in the week of {said(r['out'])}: what is ordered comes too late for that week.")
    if r["more"] is not None and round(r["more"] - r["ends"]):
        out.append(f"If everything still open to buy is bought as well: " + (f"{otb.money(r['more'])}{worth(r['more_worth'])}." if r["more"] >= 0 else f"still {otb.money(-r['more'])} short.")
                   + (f" {named(otb.said(m) for m in r['bare'])} {'has' if len(r['bare']) == 1 else 'have'} no budget, so nothing is counted for {'it' if len(r['bare']) == 1 else 'them'}." if r["bare"] else ""))
    return out


def _one(v: float) -> str:
    return f"{v:,.1f}"


def turned(cost: float, ends: list, periods: int, year: int) -> dict | None:
    """Stock turn, a year: the cost of what was sold ÷ the average of the stock at the period ends, one more than there are periods; fewer than a year's are brought to a year."""
    average = sum(ends) / len(ends)
    return {"turn": cost / average * year / periods, "cost": cost, "average": average} if average > 0 else None


# ---- which stores, and which departments of a store ------------------------------------------------------------------------


class Where:
    """Some weeks by item group and store, this year and last. ``cells`` {(item group, store, 0 this year or 1 last, week): [net, units]}; ``shelf`` {(item group, store): [worth, units]} now."""

    def __init__(self, trading: Trading, weeks: list, cells: dict, shelf: dict):
        self.t, self.weeks, self.cells, self.shelf, self.paces, self.whole = trading, weeks, cells, shelf, {}, {}
        sold = {(s, y, k) for (_g, s, y, k) in cells}
        self.same = {(s, k) for s, y, k in sold if s and (s, 1 - y, k) in sold}      # stores that sold in that week both years
        self.stores = sorted({s for s, _y, _k in sold})

    def pace(self, category: str) -> float | None:
        """What the plan asks for each 1 of last year of the stores that sold in both. What was planned for stores that opened since is theirs, by their part of this year's sales, and what one that shut sold
        is nobody's: else the growth of a new store would be asked of the old ones."""
        if category not in self.paces:
            whole, f = self.t.pace(category, self.weeks), self.departments().get(category)
            self.paces[category] = whole * (f[4] / f[0]) / (f[5] / f[2]) if whole is not None and f and f[0] > 0 and f[2] > 0 and f[5] > 0 else whole
        return self.paces[category]

    def add(self, keep) -> dict:
        """{what ``keep`` calls a cell, None to leave it out: [this year's net and units, last year's, the same stores' net this year and last, the weeks compared]}"""
        out: dict = {}
        for (g, s, y, k), (net, units) in self.cells.items():
            for name in keep(g, s):
                a = out.setdefault(name, [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, set()])
                a[2 * y] += net
                a[2 * y + 1] += units
                if (s, k) in self.same:
                    a[4 + y] += net
                    a[6].add(k)
        return out

    def departments(self, store: str | None = None) -> dict:
        """{category: its figures}, of the chain or of one store."""
        up = self.t.tree.above
        if store is None:
            self.whole = self.whole or self.add(lambda g, s: up.get(g, ()))
            return self.whole
        return self.add(lambda g, s: up.get(g, ()) if s == store else ())

    def by_store(self, category: str | None = None) -> dict:
        """{store: its figures}, of everything or of one category with what is under it."""
        up = self.t.tree.above
        return self.add(lambda g, s: (s,) if category is None or category in up.get(g, ()) else ())

    def stock_by(self, keep) -> dict:
        """The stock now, by what ``keep`` calls it: {name: [worth, units]}."""
        out: dict = {}
        for (g, s), v in self.shelf.items():
            for name in keep(g, s):
                out[name] = [a + b for a, b in zip(out.get(name) or [0.0, 0.0], v)]
        return out

    def planned_in(self, category: str | None) -> list:
        """The categories by whose plans one is measured: itself; where it has none, the highest under it that have one. None: the whole chain."""
        return self.t.tree.tops(g for g in self.t.tree.order if (category is None or category in self.t.tree.above[g]) and self.pace(g) is not None)

    def asked(self, category: str | None = None) -> dict:
        """{store: (what the plan asked of it, what it sold)} in one category, or in all, over the weeks it can be compared in."""
        up, out, tops = self.t.tree.above, {}, set(self.planned_in(category))
        for (s, g), f in self.add(lambda g, s: ((s, t) for t in up.get(g, ()) if t in tops)).items():
            if f[6]:
                was = out.get(s) or (0.0, 0.0)
                out[s] = (was[0] + f[5] * self.pace(g), was[1] + f[4])
        return out

    def asked_in(self, store: str) -> dict:
        """The same of one store: {category: (what the plan asked, what it sold)}."""
        mine, out = self.departments(store), {}
        for g in mine:
            got = [(mine[t][5] * self.pace(t), mine[t][4]) for t in self.planned_in(g) if t in mine and mine[t][6]]
            if got:
                out[g] = tuple(map(sum, zip(*got)))
        return out


def behind_said(rows: list, category: str, store: str) -> str:
    """What one store lost or gained on last year in a category, and which styles it was. ``rows`` [(a style's name, sales, last year's)]."""
    by = sum(a - b for _n, a, b in rows)
    lost = sorted(((a - b, name) for name, a, b in rows if round(a - b) < 0))[:2]
    if not any(b for _n, _a, b in rows):
        return f"{store} sold nothing of {category} in these weeks last year."
    which = " and ".join(f"{name}, {otb.money(-v)} less" for v, name in lost)
    if round(by) < 0:
        return f"{store} sold {otb.money(-by)} less than last year in {category}. Most of it: {which}."
    return f"{store} sold {f'{otb.money(by)} more than' if round(by) else 'as much as'} last year in {category}." + (f" Behind all the same: {which}." if which else "")


def change(now: float, was: float) -> float | None:
    """This year against last, in per cent."""
    return round((now - was) / was * 100, 1) if was > 0 else None


# ---- which items make the sales ------------------------------------------------------------------------------------------

A, B, C, NONE = "A", "B", "C", "No sales"
FIRST, SECOND = 80, 95               # per cent of a category's sales


def classes(values: dict) -> dict:
    """{item: its class} within one category, by sales value, the largest first; ``values`` {item: (sales value, units)}. An item is A while those before it make less than 80% of the sales,
    B while they make less than 95%, then C. One that sold nothing, or less than nothing after returns, has no class."""
    sold = sorted((i for i, (v, _u) in values.items() if v > 0), key=lambda i: (-values[i][0], -values[i][1], i))
    total, before, out = sum(values[i][0] for i in sold), 0.0, {i: NONE for i in values}
    for i in sold:
        share = round(before / total * 100, 6)
        out[i] = A if share < FIRST else B if share < SECOND else C
        before += values[i][0]
    return out


def sold_through(sold: float, stock: float) -> float | None:
    """Of what there was to sell, the part that sold: sold ÷ (sold + in stock), as the app *Sell-through by size* has it."""
    return round(100 * sold / (sold + max(stock, 0.0)), 1) if sold > 0 else 0.0 if stock > 0 else None


def margin(net: float, cost: float) -> float | None:
    """In per cent; none where no cost is known: a till's sale counts at once, and its cost when its day is closed."""
    return round((net - cost) / net * 100, 1) if net > 0 and cost > 0 else None


def unit_price(row: dict) -> tuple[float, float]:
    """(what one unit sold for, what it cost) on average in the chain. ``row`` {net, units, cost, cost_units}."""
    return num(row["net"]) / row["units"] if row.get("units", 0) > 0 else 0.0, num(row["cost"]) / row["cost_units"] if row.get("cost_units", 0) > 0 else 0.0
