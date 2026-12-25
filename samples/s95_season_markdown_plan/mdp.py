"""S95 — *Season markdown plan*: the plan's sums and its checks, with no call to anything (standard library only).

A plan names stores, up to four steps (a first day and a percentage off the ticket price) and up to 300 lines (a style, or an
item with no sizes). ``Work`` takes what was read of the retailer's site and gives every figure of the plan:

    on hand, at cost and at ticket prices · sold, sold through, a week, weeks of stock · the till price from each step's
    first day · what the stock on hand would bring at each step · what that takes off · how it stands against cost

``put_right`` is what stands in the way of a plan's approval, each worded as what to do. From an approved plan to the tills: ``offers.py``.

THE TILL'S PRICE IS THE TILL'S ARITHMETIC. A till takes the percentage off the item's price in the unit it is sold in and rounds
the PRICE, not the discount, to the site's money places by the site's rounding method (``rounded``: the three methods a site can
have, as the site works them out, in the same floating point). $19.99 at 50% is $10.00, never $9.99.

Nothing here is a forecast and nothing is suggested: every figure is a count, a price, or one multiplied by the other.

``tax_in`` and ``_template`` are S80's (``samples/s80_competitor_prices/cpc.py``), kit ``main`` ``7e8a9dd2``: a defect here is a
defect there. Report it on the Partner Programme's board.
"""

from __future__ import annotations

import datetime
import math
from decimal import ROUND_HALF_UP, Decimal, localcontext

STEPS, LINES_MAX = 4, 300
SOLD_WEEKS, RATE_WEEKS = 13, 4                 # sold is counted from 13 weeks before the first step, or before today until it starts; a week's rate from the last 4
SAID = 50                                      # lines of what stands in the way; the rest are counted
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = "January February March April May June July August September October November December".split()
LEGACY, BANKERS, COMMERCIAL = "Banker's Rounding (legacy)", "Banker's Rounding", "Commercial Rounding"
NET = "On Net Total"                           # the only kind of tax row whose percent can be taken out of a price

IN_PARTS = "Not marked down: sold in parts of a unit, and a till marks down whole units only"
GIFT_CARD = "Not marked down: a gift card"
NONE_SOLD = "none sold in 4 weeks"
NO_TAX_KNOWN = "prices include tax: not worked out"

PREFIX = "PP MDP"
PLAN = STORE = STEP = LINE = NOTICE = NOTICE_LINE = ""
DRAFT = WAITING = APPROVED = STOPPED = ENDED = ""
# the plan's hidden *stage*. The workflow writes ASKS and STOP on the state a person's step reaches, and nothing on the first one; the rest is the service's own. So a state
# the retailer adds, before or after these, changes nothing in what the app knows
ASKS, HELD, LIVE, STOP, STOPPED_AS, ENDED_AS = "Approved", "Held", "On the tills", "Stopped", "Stopped, off the tills", "Ended, off the tills"
CURRENT, REPLACED = "Current", "Replaced"      # a store's notice


def use_prefix(prefix: str) -> None:
    global PREFIX, PLAN, STORE, STEP, LINE, NOTICE, NOTICE_LINE, DRAFT, WAITING, APPROVED, STOPPED, ENDED
    PREFIX = prefix.strip() or "PP MDP"
    PLAN, STORE, STEP, LINE, NOTICE, NOTICE_LINE = (f"{PREFIX} {x}" for x in ("Plan", "Plan Store", "Plan Step", "Plan Line", "Notice", "Notice Line"))
    DRAFT, WAITING, APPROVED, STOPPED, ENDED = (f"{PREFIX} {x}" for x in ("Draft", "Waiting for approval", "Approved", "Stopped", "Ended"))


use_prefix(PREFIX)


class Unread(Exception):
    """Why the tax in a price is not known for sure: no figure is worked out without it."""


# ---- small things ------------------------------------------------------------------------------------------------------

def num(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def text(value) -> str:
    return " ".join(str(value or "").split())


def day(value) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def said(d: datetime.date, year: bool = False) -> str:
    return f"{d.day} {MONTHS[d.month - 1]}" + (f" {d.year}" if year else "")


def dated(d: datetime.date) -> str:
    """A day as a store reads it: *Monday 4 January 2027*."""
    return f"{DAYS[d.weekday()]} {said(d, True)}"


def many(n: int, what: str) -> str:
    return f"{n:,} {what}{'' if n == 1 else 's'}"


def names(what: list, most: int = 3) -> str:
    what = list(what)
    rest = len(what) - most
    if rest > 0:
        return f"{', '.join(what[:most])} and {rest} more"
    return " and ".join(what) if len(what) < 3 else f"{', '.join(what[:-1])} and {what[-1]}"


def pct(x: float) -> str:
    return f"{round(x, 2):g}%"


def own(line: dict, n: int) -> float | None:
    """A line's own percentage at step ``n`` as it was typed (*40*, *40%*, *12,5*): 0 where nothing was, None where it is no
    percentage from 1 to 99. A typed 0 is one of those: it would read as *follow the step*, and she meant none."""
    s = text(line.get(f"own_{n}")).removesuffix("%").strip().replace(",", ".")
    try:
        return (x if 1 <= (x := float(s)) <= 99 else None) if s else 0.0
    except ValueError:
        return None


def units(x: float) -> str:
    return f"{round(x, 3):,.3f}".rstrip("0").rstrip(".") or "0"


# ---- the site's rounding -----------------------------------------------------------------------------------------------

def rounded(x: float, places: int, method: str = LEGACY) -> float:
    """``x`` to ``places``, as the site rounds money (its *Rounding Method*); the same floating point, so the same cent."""
    if method == COMMERCIAL:                              # half away from zero
        if not x:
            return 0.0
        eps = math.ulp(abs(x))
        if eps >= 10.0 ** -places / 4:
            with localcontext() as c:
                c.prec, c.rounding = 60, ROUND_HALF_UP
                return float(Decimal(x).quantize(Decimal(1).scaleb(-places)))
        return round(x + math.copysign(eps, x), places)
    many_ = 10 ** places
    if method == BANKERS:                                 # half to the even one
        n = round(abs(x) * many_, 12)
        if not n:
            return 0.0
        low, eps = math.floor(n), 2.0 ** (math.log(n, 2) - 52.0)
        n = (low if low % 2 == 0 else low + 1) if eps < 0.5 and abs(n - low - 0.5) < eps else round(n)
        return math.copysign(n / many_, x)
    n = round(x * many_ if places else x, 8)              # the older one: half up, and to the even whole number at no places
    low = math.floor(n)
    if n - low == 0.5:
        n = low + 1 if places or low % 2 else low
    else:
        n = round(n)
    return n / many_ if places else float(n)


class Money:
    """How the site writes and rounds an amount of the plan's currency."""

    def __init__(self, currency: str = "", symbol: str = "", places: int = 2, method: str = LEGACY, after: bool = False):
        self.currency, self.places, self.method, self.after = currency, places, method, after
        self.symbol = symbol or f"{currency} "

    def off(self, price: float, percent: float) -> float:
        """What a till charges for a price with ``percent`` off: the price is rounded, never the discount."""
        return rounded(price * (1 - percent / 100.0), self.places, self.method) if percent else price

    def say(self, x) -> str:
        s = f"{abs(rounded(float(x), self.places, self.method)):,.{self.places}f}"
        return ("-" if x < 0 else "") + (f"{s} {self.symbol.strip()}" if self.after else f"{self.symbol}{s}")


# ---- the price in force ------------------------------------------------------------------------------------------------

class Prices:
    """The general prices of the plan's items (no customer's, supplier's or lot's), and the one in force on a day, as the
    product picks it: the item's own unit before any other, the newest *Valid from*, and never one whose *Packing Unit* a single
    unit does not fit. ``fallback``: the list a site falls back to for an item its own list does not price, else blank."""

    def __init__(self, rows: list, items: dict, fallback: str = ""):
        self.items, self.fallback, self.by, self._at = items, fallback, {}, {}
        for r in rows:
            if num(r.get("price_list_rate")) > 0:         # a price of nothing is no ticket price
                self.by.setdefault((r["item_code"], r["price_list"]), []).append(r)

    def on(self, item: str, plist: str, d: datetime.date) -> tuple[float, float] | None:
        """(the price, how many stock units it is for) on day ``d``, or None."""
        key = (item, plist, d)
        if key not in self._at:
            self._at[key] = self._pick(self.by.get((item, plist)) or [], item, d) or \
                (self._pick(self.by.get((item, self.fallback)) or [], item, d) if self.fallback and self.fallback != plist else None)
        return self._at[key]

    def _pick(self, rows: list, item: str, d: datetime.date) -> tuple[float, float] | None:
        rows = [r for r in rows if (day(r.get("valid_from")) or d) <= d <= (day(r.get("valid_upto")) or d)]
        if not rows:
            return None
        rows.sort(key=lambda r: (str(r.get("valid_from") or "")[:10], r.get("uom") or ""), reverse=True)
        it = self.items.get(item) or {}
        unit, factors = it.get("stock_uom") or "", it.get("factors") or {}
        mine = [r for r in rows if (r.get("uom") or unit) == unit]
        if mine:
            r = next((r for r in mine if num(r.get("packing_unit")) <= 1), None)
            return (num(r["price_list_rate"]), 1.0) if r else None
        others = {r["uom"]: r for r in reversed(rows) if num(factors.get(r["uom"])) > 0 and num(r.get("packing_unit")) <= 1}      # the newest of each unit
        if not others:
            return None
        u = it.get("sales_uom") if it.get("sales_uom") in others else min(others, key=lambda u: (num(factors[u]), u))
        return num(others[u]["price_list_rate"]), num(factors[u])

    def changes(self, item: str, plist: str, first: datetime.date, last: datetime.date) -> list:
        """[(day, price for one stock unit or None)]: each day after ``first`` and up to ``last`` on which the price in force changes."""
        rows = (self.by.get((item, plist)) or []) + ((self.by.get((item, self.fallback)) or []) if self.fallback else [])
        on = {day(r.get("valid_from")) for r in rows} | {d + datetime.timedelta(days=1) for r in rows if (d := day(r.get("valid_upto")))}
        out, was = [], self.on(item, plist, first)
        for d in sorted(d for d in on if d and first < d <= last):
            now = self.on(item, plist, d)
            if now != was:
                out.append((d, now))
                was = now
        return out


# ---- the tax in a price ------------------------------------------------------------------------------------------------

def _template(rows: list, company: str, store: str, d: str, category: str, price: float, templates: dict) -> str | None:
    """The Item Tax Template iVendNext takes from one item's (or one item group's) own tax rows: of the rows for this
    company, store, day and price, the newest *Valid From*, a row with a price band before one without, the store's own
    row before one for every store; and only a row of this tax category."""
    ok = [r for r in rows if (templates.get(r.get("item_tax_template")) or {}).get("company") == company
          and r.get("custom_warehouse") in (None, "", store) and str(r.get("valid_from") or "")[:10] <= d
          and (not num(r.get("maximum_net_rate")) or num(r.get("minimum_net_rate")) <= price <= num(r["maximum_net_rate"]))
          and (r.get("tax_category") or "") == category]
    ok.sort(key=lambda r: not r.get("custom_warehouse"))
    ok.sort(key=lambda r: (str(r.get("valid_from") or "")[:10], num(r.get("maximum_net_rate")) > 0), reverse=True)
    return ok[0]["item_tax_template"] if ok else None


def tax_in(price: float, place: dict, ladder: list, templates: dict, d: str) -> float:
    """The percent of tax in ``price`` at a store, as its till taxes the line: the item's own tax, else its item groups'
    up the tree (``ladder``), else the store warehouse's default, over the store's own template (``place["rows"]``).
    ``templates``: each enabled Item Tax Template named, as {company, taxes: {account: percent}}. ``Unread`` when more
    than one answer is possible: a tax that goes by the customer's tax category or the sale's service mode, or by a price
    the tax itself moves."""
    heads = [r for r in place["rows"] if int(num(r.get("included_in_print_rate")))]
    if any(r.get("charge_type") != NET for r in heads):
        raise Unread("a tax in the price is worked out on another tax")
    accounts = {r.get("account_head") for r in place["rows"]}

    def percent(category: str, at: float) -> float:
        name = next((t for t in (_template(rows, place["company"], place["store"], d, category, at, templates)
                                 for rows in ladder) if t), None) or place.get("fallback")
        own = (templates.get(name) or {}).get("taxes") or {}
        if any(pc and account not in accounts for account, pc in own.items()):
            raise Unread("an item's tax is not among the store's own taxes")
        return round(sum(own.get(r["account_head"], num(r.get("rate"))) for r in heads), 6)

    categories = set(place["categories"])                    # the till profile's own, and each of its service modes'
    if "" in categories:                                     # no category of the store's own: the customer's address may bring one
        categories |= {r.get("tax_category") or "" for rows in ladder for r in rows}
    found = {percent(c, price) for c in categories}
    if len(found) > 1:
        raise Unread("an item's tax goes by the tax category of the sale")
    tax = found.pop()
    if any(num(r.get("maximum_net_rate")) for rows in ladder for r in rows) and \
            {percent(c, price / (1 + tax / 100)) for c in categories} != {tax}:
        raise Unread("an item's tax goes by its price")
    return tax


class Taxes:
    """The tax in a price at a store. ``tills``: {store: [(company, its template's rows or None where the till profile names none
    and one could still bring a tax in the price, the tax categories a sale there can have)]}; ``ladders``: {item: its own tax rows,
    then its groups' up the tree}; ``default``: {store: the Item Tax Template of its warehouse}."""

    def __init__(self, tills: dict, ladders: dict, templates: dict, default: dict):
        self.tills, self.ladders, self.templates, self.default, self._kept = tills, ladders, templates, default, {}
        self.held = any(rows is None or any(int(num(r.get("included_in_print_rate"))) for r in rows) for t in tills.values() for _c, rows, _k in t)

    def at(self, item: str, store: str, price: float, d: datetime.date) -> float:
        if not self.held:
            return 0.0                                       # no till of these stores has a tax in its prices
        ladder = self.ladders.get(item) or []
        banded = any(num(r.get("maximum_net_rate")) for rows in ladder for r in rows)
        key = (id(ladder), store, d, price if banded else None)
        if key not in self._kept:
            try:
                found = set()
                for company, rows, categories in self.tills.get(store) or []:
                    if rows is None:
                        raise Unread("a store's till profile names no tax template")
                    found.add(tax_in(price, {"company": company, "store": store, "categories": categories, "rows": rows,
                                             "fallback": self.default.get(store)}, ladder, self.templates, d.isoformat()))
                if len(found) != 1:
                    raise Unread("a store's tills are taxed differently" if found else "a store has no till profile")
                self._kept[key] = found.pop()
            except Unread as e:
                self._kept[key] = e
        if isinstance(got := self._kept[key], Unread):
            raise got
        return got


# ---- weeks -------------------------------------------------------------------------------------------------------------

def last_weeks(today: datetime.date, first_day: str, weeks: int = RATE_WEEKS) -> tuple[datetime.date, datetime.date]:
    """(first, last) day of the last ``weeks`` whole weeks before ``today``, a week starting on the site's own first day."""
    start = DAYS.index(first_day) if first_day in DAYS else 6                # a site that names none starts on a Sunday
    this = today - datetime.timedelta(days=(today.weekday() - start) % 7)
    return this - datetime.timedelta(weeks=weeks), this - datetime.timedelta(days=1)


def weeks_left(last: datetime.date | None, today: datetime.date) -> float:
    return max(0.0, round(((last - today).days + 1) / 7, 1)) if last else 0.0


# ---- the plan as it was typed ------------------------------------------------------------------------------------------

class Step:
    def __init__(self, n: int, row: dict):
        self.n, self.row, self.first, self.percent, self.last = n, row, day(row.get("from_date")), num(row.get("percent")), None


class Plan:
    """What a person typed: the steps with the last day each runs to, and each line's percentage at each step."""

    def __init__(self, doc: dict):
        self.doc, self.last = doc, day(doc.get("last_day"))
        self.steps = [Step(n, r) for n, r in enumerate(doc.get("steps") or [], start=1)]
        for a, b in zip(self.steps, self.steps[1:]):
            a.last = b.first - datetime.timedelta(days=1) if b.first else None
        if self.steps:
            self.steps[-1].last = self.last
        self.lines = doc.get("lines") or []

    @staticmethod
    def starts(line: dict) -> int:
        return int(num(line.get("starts_at"))) or 1

    def off(self, line: dict, step: Step) -> float:
        """The percentage off for a line at a step: its own if it has one, else the step's; none before the step it starts at."""
        if step.n < self.starts(line):
            return 0.0
        return own(line, step.n) or step.percent


def too_many(plan: Plan) -> str:
    return f"The plan has {len(plan.lines)} lines. A plan holds {LINES_MAX}: put the others on a second plan."


def put_right(plan: Plan, work: "Work") -> list:
    """What stands in the way of a plan's approval: each would put a wrong price on a till, or a wrong sum in front of
    whoever approves it. Read again at every *Work out*, so a planner meets it while she can still mend it."""
    out, steps, called = [], plan.steps, work.called
    if not steps:
        out.append("The plan has no step. Add one: its first day and its percentage off the ticket price.")
    if len(steps) > STEPS:
        out.append(f"The plan has {len(steps)} steps. A plan holds {STEPS}: take out the others.")
    if not plan.last:
        out.append("The plan has no last day. Give it one: the last day of the last step.")
    elif plan.last < work.today:
        out.append(f"The last day, {said(plan.last, True)}, has passed. Give the plan a later one.")
    if not plan.lines:
        out.append("The plan has no lines. Add them by hand, paste a column of item codes, or press Add lines.")
    for a, b in zip([None, *steps], steps):
        if not b.first:
            out.append(f"Step {b.n} has no first day. Give it one.")
        elif a and a.first and b.first <= a.first:
            out.append(f"Step {b.n} starts on or before step {a.n}. Give it a later date.")
        if not 1 <= b.percent <= 99:
            out.append(f"Step {b.n} has {'no percentage' if not b.percent else pct(b.percent)}. Type one between 1 and 99.")
        elif a and b.percent < a.percent:
            out.append(f"Step {b.n} is {pct(b.percent)} and step {a.n} is {pct(a.percent)}. A later step cannot be less: prices would go back up. Raise step {b.n} or lower step {a.n}.")
    if steps and steps[-1].first and plan.last and plan.last < steps[-1].first:
        out.append(f"The last day is before the first day of step {steps[-1].n}. Give the plan a later last day.")
    seen: dict = {}
    for ln in plan.lines:
        item, name = ln.get("item"), called(ln.get("item"))
        if item in seen:
            out.append(f"{name} is on two lines. Take one off.")
        seen[item] = ln
        if (of := work.style_of(item)) and any(x.get("item") == of for x in plan.lines):
            out.append(f"{name} is a size of {called(of)}, which is on the plan too. Take one of the two off.")
        if steps and Plan.starts(ln) > len(steps):
            out.append(f"{name} starts at step {Plan.starts(ln)}, and the plan has {many(len(steps), 'step')}. Give it an earlier one.")
        was = None
        for s in steps:
            mine = own(ln, s.n)
            if mine is None:
                out.append(f"{name} has {text(ln.get(f'own_{s.n}'))} at step {s.n}. Type a percentage between 1 and 99, or clear it. To hold it back from the first steps, use Starts at.")
            elif mine and s.n < Plan.starts(ln):
                out.append(f"{name} starts at step {Plan.starts(ln)} and has {pct(mine)} at step {s.n}. Clear the percentage, or start it earlier.")
            p = plan.off(ln, s)
            if was and p and p < was[1] and (mine or was[2]):             # both the steps' own: said once, of the steps
                out.append(f"{name} is {pct(was[1])} at step {was[0]} and {pct(p)} at step {s.n}. A later step cannot be less: its price would go back up. Raise step {s.n} or lower step {was[0]}.")
            was = (s.n, p, mine) if p else was
        for n in range(len(steps) + 1, STEPS + 1):
            if text(ln.get(f"own_{n}")):
                out.append(f"{name} has {text(ln.get(f'own_{n}'))} at step {n}, and the plan has {many(len(steps), 'step')}. Clear it, or add the step.")
    if len(work.currencies) > 1:
        out.append(f"These stores sell in {len(work.currencies)} currencies ({names(sorted(work.currencies))}). Make a plan for each.")
    if not work.stores:
        out.append("None of these stores is a selling store with a price list. Pick others.")
    for item, at in work.no_price().items():
        out.append(f"{called(item)} has no price on the price list of {names(at)}. Give it a price there, or take the line or the store{'s' if len(at) > 1 else ''} off this plan.")
    return out


def first_of(lines: list, most: int = SAID) -> str:
    lines = list(dict.fromkeys(lines))
    return "\n".join(lines[:most] + ([f"And {len(lines) - most} more."] if len(lines) > most else []))


# ---- the sums ----------------------------------------------------------------------------------------------------------

def _d(x: float) -> Decimal:
    return Decimal(repr(float(x)))


class Work:
    """Every figure of a plan. ``facts`` holds what was read of the site:

    stores    {store: {"price_list", "currency", "cost_currency"}} the plan's stores, in its order
    items     {item: {"item_name", "stock_uom", "sales_uom", "factors": {unit: stock units in one}, "last_purchase_rate",
              "valuation_rate", "gift_card", "in_parts", "variant_of"}} every line's item and every size of it
    sizes     {a line's item: [the items it is counted in]}: a style's sizes, or the item itself
    hand, cost, sold, rate   {(item, store): units in stock less what tills have sold and not posted; the store's cost of one;
              units sold in the plan's days; units sold in the last four weeks}
    ordered, elsewhere       {item: units on order for these stores; units on hand in every other warehouse}
    prices, taxes            ``Prices``, ``Taxes``
    """

    def __init__(self, plan: Plan, facts: dict, money: Money, today: datetime.date):
        self.plan, self.money, self.today = plan, money, today
        for k in ("stores", "items", "sizes", "hand", "cost", "sold", "rate", "ordered", "elsewhere", "prices", "taxes"):
            setattr(self, k, facts[k])
        self.lists: dict = {}
        for s, x in self.stores.items():
            self.lists.setdefault(x["price_list"], []).append(s)
        self.currencies = {x["currency"] for x in self.stores.values() if x["currency"]}
        self.same_money = all(x["cost_currency"] in ("", x["currency"]) for x in self.stores.values())
        self.days = {s.n: max(s.first or today, today) for s in plan.steps}      # a step under way, or over, is priced as it is today
        self.know: list = []

    def called(self, item) -> str:
        return text((self.items.get(item) or {}).get("item_name")) or str(item or "A line")

    def style_of(self, item) -> str | None:
        return (self.items.get(item) or {}).get("variant_of")

    def not_marked(self, item) -> str:
        """Why no step takes anything off this line, or blank."""
        every = [self.items.get(c) or {} for c in [item, *(self.sizes.get(item) or [])]]
        return GIFT_CARD if any(x.get("gift_card") for x in every) else IN_PARTS if any(x.get("in_parts") for x in every) else ""

    def no_price(self) -> dict:
        """{item: the stores whose list has no price for it, on today or on a step's first day}: a size that has stock there, or every
        size of the line."""
        out: dict = {}
        for ln in self.plan.lines:
            codes = self.sizes.get(ln.get("item")) or []
            for plist, stores in self.lists.items():
                for d in dict.fromkeys([self.today, *self.days.values()]):
                    bare = [c for c in codes if not self.prices.on(c, plist, d)]
                    if not bare:
                        continue
                    at = stores if len(bare) == len(codes) else [s for s in stores if any(self.hand.get((c, s), 0.0) > 0 for c in bare)]
                    if at:
                        had = out.setdefault(ln["item"], [])
                        had += [s for s in at if s not in had]
        return out

    # ---- one line ----

    def _ticket(self, codes: list, d: datetime.date, percent: float = 0.0) -> str:
        """The price of one unit on a day, where sizes and stores agree; else from the lowest to the highest."""
        got = sorted({round(self._till(p, percent), 6) for c in codes for plist in self.lists if (p := self.prices.on(c, plist, d))})
        say = self.money.say
        return "" if not got else say(got[0]) if say(got[0]) == say(got[-1]) else f"{say(got[0])} to {say(got[-1])}"

    def _till(self, price: tuple, percent: float) -> float:
        """What a till takes for one stock unit: the percentage off the price of the unit it is priced in, that price rounded."""
        return self.money.off(price[0], percent) / price[1]

    def line(self, ln: dict) -> dict:
        """The figures of one line, as its columns take them, and what each step adds to the plan's totals (``steps``)."""
        item, codes = ln["item"], self.sizes.get(ln["item"]) or []
        held = [(c, s, h) for c in codes for s in self.stores if (h := self.hand.get((c, s), 0.0)) > 0]       # a store below nought holds none
        hand, sold = sum(h for _c, _s, h in held), sum(self.sold.get((c, s), 0.0) for c in codes for s in self.stores)
        a_week = sum(self.rate.get((c, s), 0.0) for c in codes for s in self.stores) / RATE_WEEKS
        cost, bare = Decimal(0), 0.0
        for c, s, h in held:
            rate = self.cost.get((c, s)) or num(self.items[c].get("valuation_rate"))
            cost += _d(h) * _d(rate)
            bare += 0 if rate else h
        if bare:
            self.know.append(f"{units(bare)} of {self.called(item)} have no cost in iVendNext and count as nothing at cost.")
        by_list: dict = {}                                # {(size, price list): its units there}
        for c, s, h in held:
            k = (c, self.stores[s]["price_list"])
            by_list[k] = by_list.get(k, 0.0) + h

        def worth(d, percent) -> Decimal:
            return sum((_d(h) * _d(self._till(p, percent)) for (c, plist), h in by_list.items() if (p := self.prices.on(c, plist, d))), Decimal(0))
        left, why = weeks_left(self.plan.last, self.today), self.not_marked(item)
        at_ticket = worth(self.today, 0)
        whole = sold + hand
        out = {"on_hand": hand, "cost_value": cost, "ticket_price": self._ticket(codes, self.today), "ticket_value": at_ticket, "sold": sold,
               "sold_through": f"{max(0.0, sold) / whole * 100:.1f}%" if whole > 0 else "", "through": sold / whole if whole > 0 else None,
               "a_week": round(a_week, 2), "weeks_of_stock": f"{hand / a_week:.1f}" if a_week > 0 else NONE_SOLD if hand else "",
               "to_be_gone": round(hand / left, 1) if left else 0.0,
               "on_order": sum(self.ordered.get(c, 0.0) for c in codes), "elsewhere": sum(self.elsewhere.get(c, 0.0) for c in codes), "steps": {}}
        words = []
        for s in self.plan.steps[:STEPS]:
            p, d = 0.0 if why else self.plan.off(ln, s), self.days[s.n]
            price = self._ticket(codes, d, p)
            step = {"percent": p, "value": worth(d, p), "price": price, "below": 0.0, "net": None if self.money.currency and not self.same_money else Decimal(0),
                    "own": bool(p and p != s.percent), "changes": []}
            for c, st, h in held:
                got = self.prices.on(c, self.stores[st]["price_list"], d)
                if not got or step["net"] is None:
                    continue
                till = self._till(got, p)
                try:
                    net = till / (1 + self.taxes.at(c, st, till, d) / 100)
                except Unread as e:
                    step["net"], step["below"] = None, 0.0           # never a count of some of its stores
                    self.know.append(f"Prices include tax, and {e}: no step is set against cost, and what sells below cost is not counted.")
                    continue
                step["net"] += _d(h) * _d(net)
                cost_, bought = self.cost.get((c, st)) or num(self.items[c].get("valuation_rate")), num(self.items[c].get("last_purchase_rate"))
                step["below"] += h if net < max(cost_, bought) - 1e-9 else 0
            if s.first and s.last and p:                  # a dated price already saved to start inside the step
                for plist in self.lists:
                    for d_, now in {x for c in codes for x in self.prices.changes(c, plist, d, s.last)}:
                        step["changes"].append((d_, plist, None if now is None else self._till(now, 0), None if now is None else self._till(now, p)))
            out["steps"][s.n] = step
            if s.first:
                words.append(f"From {said(s.first)}: " + (f"{pct(p)} off, {price or 'no price'}" if p else f"no change yet, {price or 'no price'}"))
        out["till_prices"] = why or "\n".join(words)
        return out

    # ---- the whole plan ----

    def run(self) -> dict:
        """{"head", "steps": [...], "lines": [...]}: the plan's figure fields and nothing a person typed, the lines slowest sold
        through first (one with nothing sold and nothing in stock stands last)."""
        say, places = self.money.say, self.money.places

        def m(x):
            return float(round(x, max(places, 2)))
        got = [(ln, self.line(ln)) for ln in self.plan.lines if ln.get("item")]
        got.sort(key=lambda x: (x[1]["through"] is None, x[1]["through"] or 0))
        total = {k: sum((f[k] for _ln, f in got), Decimal(0) if k.endswith("value") else 0.0) for k in ("on_hand", "sold", "cost_value", "ticket_value")}
        steps = []
        for s in self.plan.steps[:STEPS]:
            its = [(ln, f["steps"][s.n]) for ln, f in got]
            value, nets, on = sum((x["value"] for _l, x in its), Decimal(0)), [x["net"] for _l, x in its], [x for _l, x in its if x["percent"]]
            net = None if None in nets else sum(nets, Decimal(0)) - total["cost_value"]
            below = [x["below"] for _l, x in its if x["below"]] if net is not None else []
            unsure = NO_TAX_KNOWN if net is None and self.same_money else ""
            out = {"to_date": s.last.isoformat() if s.last else None, "lines_on": len(on), "own_lines": sum(x["own"] for x in on), "stock_value": m(value), "taken_off": m(total["ticket_value"] - value),
                   "against_cost": unsure if net is None else f"{say(abs(net))} {'over' if net >= 0 else 'under'}",
                   "below_cost": f"{many(len(below), 'line')}, {units(sum(below))} units" if below else unsure, "below_lines": len(below), "below_units": sum(below),
                   "price_changes": first_of([f"{self.called(ln['item'])}: from {said(d)} its price on {plist} {'is ' + say(now) if now is not None else 'ends'}" + (f", and the till charges {say(till)}" if now is not None else "")
                                              for ln, x in its for d, plist, now, till in sorted(x["changes"], key=lambda c: (c[0], c[1]))], 20)}
            steps.append(out)
        left = weeks_left(self.plan.last, self.today)
        whole = total["sold"] + total["on_hand"]
        head = {"on_hand": total["on_hand"], "sold": total["sold"], "sold_through": f"{max(0.0, total['sold']) / whole * 100:.1f}%" if whole > 0 else "",
                "cost_value": m(total["cost_value"]), "ticket_value": m(total["ticket_value"]), "weeks_left": left, "currency": self.money.currency or None}
        lines = []
        for ln, f in got:
            row = {k: f[k] for k in ("on_hand", "sold", "sold_through", "a_week", "weeks_of_stock", "to_be_gone", "on_order", "elsewhere", "ticket_price", "till_prices")}
            row.update(cost_value=m(f["cost_value"]), ticket_value=m(f["ticket_value"]))
            for n in range(1, STEPS + 1):
                x = f["steps"].get(n)
                row.update({f"price_{n}": x["price"] if x else "", f"value_{n}": m(x["value"]) if x else 0.0, f"below_{n}": x["below"] if x else 0.0})
            lines.append((ln, row))
        if not self.same_money:
            self.know.append("The stores keep their stock's cost in another currency than they sell in, so nothing is set against cost.")
        return {"head": head, "steps": steps, "lines": lines}
