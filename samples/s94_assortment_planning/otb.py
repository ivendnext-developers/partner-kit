"""S94 — *Assortment planning*: open to buy (no framework, no network).

For a category and a month: **the budget, less what has arrived, less what is ordered and still to come, less what is late.** A category is
an item group with everything under it. The budget is what a person typed on a *Category budget*; the rest is read from the retailer's own
orders and receipts (``service/budgets.py`` reads them, as a ``Basis``). ``Open`` works each figure out, ``against`` says what a range
change would buy against it. Every sum here is one a buyer can check by hand, and nothing here stops an order.
"""

from __future__ import annotations

import datetime
import re
from collections import namedtuple

from rng import MONTHS, day, many, n, named, num, text

# ``arrived`` and ``due`` {(item group, month): amount}, both of the group's own lines alone; ``past`` {a month that is over: {order: what is still to come on its
# lines due then}}; ``planned`` [Buy]; ``read_at`` the site's clock; ``came_on`` and ``due_on`` {(item group, day): [amount, units]}, the same two by the day, for the weeks (``week.py``)
Basis = namedtuple("Basis", "since arrived due past planned read_at came_on due_on", defaults=(None, None))
Buy = namedtuple("Buy", "change group month value item units")      # one line that buys; ``value`` None: the item has no buying price
Cell = namedtuple("Cell", "budget arrived to_come late open planned after")      # ``budget``, ``open``, ``after`` None where the month has no budget


# ---- months and money ----------------------------------------------------------------------------------------------------


def month_of(d) -> str:
    """2027-03"""
    d = day(d)
    return f"{d:%Y-%m}" if d else ""


def first_day(month: str) -> datetime.date:
    return datetime.date.fromisoformat(f"{month}-01")


def plus(month: str, k: int) -> str:
    y, m = map(int, month.split("-"))
    m += k - 1
    return f"{y + m // 12:04}-{m % 12 + 1:02}"


def last_day(month: str) -> datetime.date:
    return first_day(plus(month, 1)) - datetime.timedelta(days=1)


def said(month: str) -> str:
    """March 2027"""
    return f"{first_day(month):%B %Y}"


def money(v) -> str:
    v = round(num(v))
    return f"{v:,.0f}" if v else "0"      # never -0


def figure(words) -> float | None:
    """An amount as a person writes it or a spreadsheet pastes it: 120,000 and 120000.00 and 120 000 are all 120,000; None where it is none. The last group
    of three figures is thousands whichever sign stands before it, since nobody budgets in thousandths."""
    if isinstance(words, str) and re.search(r"[\t\n]", words.strip()):      # several cells of a spreadsheet are no one figure
        return None
    t = re.sub(r"[\s\u00a0\u202f']", "", text(words) if isinstance(words, str) else str(words if words is not None else ""))
    t = re.sub(r"^(?:Rs?\.?|[A-Za-z]{2,3}|[^\w.,+()%=-])|(?:[A-Za-z]{2,3}|[^\w.,()%-])$", "", t)      # $, €, R or USD beside it; a k or an m after it is no figure of ours, nor is (500)
    if month_typed(words) or not re.fullmatch(r"\d+(?:[.,]\d+)*", t):      # Apr 2027 is a heading, not 2,027 in some money
        return None
    parts, signs = re.split(r"[.,]", t), re.findall(r"[.,]", t)
    if not signs:
        return float(t)
    cents = parts.pop() if len(parts[-1]) != 3 else ""
    if len(cents) > 2 or any(len(p) not in (2, 3) for p in parts[1:]) or parts[1:] and len(parts[-1]) != 3 or cents and signs[:-1] and signs[-1] in signs[:-1] or len(set(signs[:len(parts) - 1])) > 1 or len(parts) > 1 and len(parts[0]) > 3:
        return None
    return float("".join(parts) + (f".{cents}" if cents else ""))


def month_typed(words) -> str:
    """A month as a spreadsheet's heading writes it: 2027-03, 2027-03-01, Mar 2027, March 27, 03/2027; blank where it is none."""
    t = text(words)
    if m := re.fullmatch(r"(\d{4})-(\d{1,2})(?:-\d{1,2})?", t):
        y, k = int(m[1]), int(m[2])
    elif m := re.fullmatch(r"(\d{1,2})[/.](\d{4})", t):
        y, k = int(m[2]), int(m[1])
    elif m := re.fullmatch(r"([A-Za-z]{3,9})\.?[\s'-]*(\d{4}|\d{2})", t):
        k = next((i for i, w in enumerate(MONTHS, start=1) if len(m[1]) >= 3 and w.casefold().startswith(m[1].casefold())), 0)
        y = int(m[2]) + (2000 if len(m[2]) == 2 else 0)
    else:
        return ""
    return f"{y:04}-{k:02}" if 1 <= k <= 12 and 2000 <= y <= 2100 else ""


# ---- the categories ------------------------------------------------------------------------------------------------------


class Tree:
    """The item groups, each with the ones above it. ``rows`` [{name, lft, rgt}]."""

    def __init__(self, rows: list):
        self.order, self.above, stack = [], {}, []      # above {a group: itself, then the group it is in, and so on up}
        for g in sorted(rows, key=lambda g: num(g["lft"])):
            while stack and stack[-1][1] < num(g["lft"]):
                stack.pop()
            self.order.append(g["name"])
            self.above[g["name"]] = [g["name"], *(x[0] for x in reversed(stack))]
            stack.append((g["name"], num(g["rgt"])))
        self.place = {g: i for i, g in enumerate(self.order)}

    def depth(self, group: str) -> int:
        return len(self.above[group]) - 1

    def under(self, group: str) -> list:
        """The group with everything under it."""
        return [g for g in self.order if group in self.above[g]]

    def up(self, values: dict) -> dict:
        """{(a group, month): amount}, each group with everything under it."""
        out: dict = {}
        for (group, month), v in values.items():
            for g in self.above.get(group, ()):              # a line keeps the name of a group that was deleted since: it is in none
                out[g, month] = out.get((g, month), 0.0) + v
        return out

    def tops(self, groups) -> list:
        """Of these groups, the highest in each branch: a total adds these, so that nothing is added to its own parent."""
        groups = set(groups)
        return [g for g in self.order if g in groups and not groups & set(self.above[g][1:])]


# ---- the figures ---------------------------------------------------------------------------------------------------------


def to_come(line: dict) -> float:
    """What is still to come on an order's line, at its net amount: the part not received. One received in full, or over it, has none."""
    qty = num(line.get("qty"))
    return num(line.get("amount")) * max(0.0, qty - num(line.get("got"))) / qty if qty > 0 else 0.0


class Open:
    """Open to buy, for one company. ``budgets`` {(category, month): amount}; ``today`` the site's day."""

    def __init__(self, tree: Tree, basis: Basis, budgets: dict, today: datetime.date):
        self.tree, self.basis, self.budgets, self.now = tree, basis, budgets, month_of(today)
        self.first = min((m for _g, m in budgets), default="")      # the first month with a budget: what was due before it is not counted
        self.arrived, self.due = tree.up(basis.arrived), tree.up({k: v for k, v in basis.due.items() if k[1] >= self.now})      # in a month that is over nothing comes any more: it is late
        overdue = [(g, self.now, v[0]) for (g, d), v in (basis.due_on or {}).items() if month_of(d) == self.now and day(d) < today]      # due this month, and its day is gone: a planner asked which orders are late is told of these too
        self.late = tree.up(_sum([*((g, self.now, v) for (g, m), v in basis.due.items() if self.counts_late(m)), *overdue]))
        for k, v in tree.up(_sum(overdue)).items():
            self.due[k] -= v
        self.planned = tree.up(_sum((b.group, self.month_planned(b), b.value) for b in basis.planned if b.value))

    def counts_late(self, month: str) -> bool:
        return bool(self.first) and self.first <= month < self.now

    def month_planned(self, buy: Buy) -> str:
        """A buy that was to come in a month that is over comes in the running one, if it comes."""
        return max(buy.month, self.now)

    def older(self) -> tuple[int, float]:
        """(how many orders, what is still to come on them) of those due before the first month with a budget: not counted."""
        old = [orders for m, orders in self.basis.past.items() if not self.counts_late(m)]
        return len(set().union(*old)) if old else 0, sum(v for orders in old for v in orders.values())

    def at(self, category: str, month: str) -> Cell:
        k = (category, month)
        return self._cell(self.budgets.get(k), *(x.get(k, 0.0) for x in (self.arrived, self.due, self.late, self.planned)))

    @staticmethod
    def _cell(budget, arrived, to_come_, late, planned) -> Cell:
        open_ = None if budget is None else budget - arrived - to_come_ - late
        return Cell(budget, arrived, to_come_, late, open_, planned, None if open_ is None else open_ - planned)

    def total(self, month: str) -> Cell | None:
        """The highest category with a budget in each branch, added up; None where the month has no budget."""
        cells = [self.at(g, month) for g in self.tree.tops(g for g, m in self.budgets if m == month)]
        return self._cell(*(sum(getattr(c, k) for c in cells) for k in ("budget", "arrived", "to_come", "late", "planned"))) if cells else None

    def still(self, month: str) -> float | None:
        """What can still be bought: the same categories, what is open in each once the buys that are planned are ordered; those that have something open alone, so that one bought over takes nothing from the
        others. None for a month that is over, or has no budget."""
        cells = [self.at(g, month).after for g in self.tree.tops(g for g, m in self.budgets if m == month)]
        return sum(max(0.0, v) for v in cells) if cells and month >= self.now else None

    def inside(self, category: str, month: str) -> float | None:
        """What the budgets of the categories under this one add to; None where none has one."""
        mine = self.tree.tops(g for g, m in self.budgets if m == month and g != category and category in self.tree.above.get(g, ()))
        return sum(self.budgets[g, month] for g in mine) if mine else None

    def stands(self, category: str, month: str) -> str:
        """23,200 open; 5,312 over; 3,000 left over: a month that is over cannot be spent."""
        c = self.at(category, month)
        return f"{money(-c.open)} over" if round(c.open) < 0 else f"{money(c.open)} {'left over' if month < self.now else 'open'}"


def _sum(rows) -> dict:
    out: dict = {}
    for g, m, v in rows:
        out[g, m] = out.get((g, m), 0.0) + v
    return out


# ---- a change against the budget -----------------------------------------------------------------------------------------


def against(open_: Open, change: str, currency: str, called) -> list:
    """What a range change buys against each budget it touches, a sentence each: its own group's and every one above it. Other changes' plans are taken off what
    is open first. ``called`` what an item is called. Nothing is said of a month with no budget: an empty budget is not a budget of nothing."""
    mine, bare = {}, {}
    for b in open_.basis.planned:
        if b.change != change:
            continue
        for g in open_.tree.above.get(b.group, ()):
            k = (g, open_.month_planned(b))
            if k not in open_.budgets:
                continue
            mine.setdefault(k, 0.0)
            if b.value is None:
                bare.setdefault(b.item, {})[k] = bare.get(b.item, {}).get(k, 0.0) + b.units
            else:
                mine[k] += b.value
    out = []
    for (g, m), buys in sorted(mine.items(), key=lambda x: (x[0][1], open_.tree.place[x[0][0]])):
        if not round(buys, 2):
            continue
        left = open_.at(g, m).after + buys                   # this change's own is in what is planned
        over = buys - left
        others = " after what other changes plan" if round(open_.at(g, m).planned - buys) > 0 else ""      # the page shows what is open before any plan
        out.append(f"{g}, {said(m)}: this change buys {money(buys)} {currency}. " + (f"{money(left)} is open{others}." if round(left) >= 0 else f"It is {money(-left)} over already{others}.")
                   + (f" It passes the budget by {money(over)}." if round(over) > 0 else f" It fits: {money(-over)} stays open."))
    for item, at in sorted(bare.items()):
        units = sum(max(q for (_g, m), q in at.items() if m == month) for month in {m for _g, m in at})      # once, whichever levels have a budget
        out.append(f"{called(item)} has no buying price: the {'one' if units == 1 else n(units)} it would buy {'is' if units == 1 else 'are'} not counted. Put a price on the site's buying price list.")
    return out


def unbudgeted(open_: Open, change: str, currency: str) -> list:
    """The months in which a change buys a category that has no budget, nor any category above it: a sentence each."""
    bare: dict = {}
    for b in open_.basis.planned:
        m = open_.month_planned(b)
        if b.change == change and b.value and not any((g, m) in open_.budgets for g in open_.tree.above.get(b.group, ())):
            bare[m, b.group] = bare.get((m, b.group), 0.0) + b.value
    return [f"{g}, {said(m)}: this change buys {money(v)} {currency}, and there is no budget yet. Make one under Open to buy, in the menu." for (m, g), v in sorted(bare.items())]


def price(rows: list, last: float, factors: dict, unit: str, today: datetime.date) -> float | None:
    """The buying price of one stock unit: from the price list, the newest in force, a price for the stock unit before one for a buying unit, which is divided by
    the units in it; where the list has none, the last purchase price. ``rows`` of one item, in the company's money; ``factors`` {unit: how many are in one}."""
    best = None
    for r in rows:
        since, until, each = day(r.get("valid_from")), day(r.get("valid_upto")), 1.0 if (r.get("uom") or unit) == unit else num(factors.get(r["uom"]))
        if num(r.get("price_list_rate")) <= 0 or not each or since and since > today or until and until < today:
            continue
        k = (each == 1.0, since or datetime.date.min)
        if best is None or k > best[0]:
            best = (k, num(r["price_list_rate"]) / each)
    return best[1] if best else (num(last) or None)


def pasted(rows: list, categories: list, months: list, every: list) -> tuple[list, list]:
    """A block of a spreadsheet, as cells [(category, month, words)] and what was left out. ``rows`` its cells as text; ``categories`` and ``months`` those on the
    screen from the cell it was pasted into; ``every`` all the categories. A first column of names is read by name, and a first row of months by month. **Where the
    names or the months cannot be read, nothing is guessed from their places:** a figure on the wrong category reads as well as one on the right."""
    rows, by, wrong, out = [[_cell(c) for c in r] for r in rows], {g.casefold(): g for g in every}, [], []
    rows = [r for r in rows if any(r)]
    if not rows:
        return [], []
    head = rows[0] if len(rows) > 1 and any(rows[0]) and all(figure(c) is None for c in rows[0]) else None
    body = rows[1:] if head else rows
    first = [r[0] for r in body if r[0]]
    named_ = bool(first) and all(figure(c) is None for c in first)      # a column of words, not of figures
    at = months
    if head:
        heads = head[named_:]
        at = [_month(c, months) for c in heads]
        if not any(at):
            return [], [f"The first row has no month this page knows ({named([c[:20] for c in heads if c], 3)}). Write the months as Feb 2027, or paste the figures alone"]
        wrong += [f"{c[:30]} is no month: its column was left out" for c, m in zip(heads, at) if c and not m]
    for i, r in enumerate(body):
        category, cells = (by.get(r[0].casefold(), ""), r[1:]) if named_ else (categories[i] if i < len(categories) else "", r)
        if not category:
            if any(cells):
                wrong.append(f"There is no category called {r[0][:60]}" if named_ and r[0] else "A row has no name" if named_ else "More rows were pasted than there are categories below that cell")
            continue
        if any(cells[len(at):]):
            wrong.append("More columns were pasted than there are months on the screen")
        out += [(category, m, c) for c, m in zip(cells, at) if m and c]
    return out, list(dict.fromkeys(wrong))


def _cell(c) -> str:
    """A cell's words; an accountant's dash is an empty cell."""
    t = text(c)
    return "" if t in ("-", "\u2013", "\u2014") else t


def _month(words: str, months: list) -> str:
    """A heading's month; one with no year (Feb) is the first from the cell it was pasted into."""
    return month_typed(words) or next((m for m in (plus(months[0], k) for k in range(12)) if month_typed(f"{words} {m[:4]}") == m), "") if months else month_typed(words)


def unread(cells: list) -> str:
    """The cells that could not be read, for the person who typed them."""
    return f"{many(len(cells), 'figure')} could not be read and {'was' if len(cells) == 1 else 'were'} left as {'it was' if len(cells) == 1 else 'they were'}: {named(f'{g}, {said(m)} ({w[:20]})' for g, m, w in cells)}. Write an amount, as 120,000." if cells else ""
