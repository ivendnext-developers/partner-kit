"""S94 — *Assortment planning*: first orders (no framework, no network).

A line of a range change that adds an item may carry a **first order**: a quantity for each store of a cluster, which the
planner types, or a total for the cluster that ``share.py`` divides among its stores (``First._shared``). ``Curve`` says which part of it each size gets: what the similar item's sizes sold in those stores, or the
planner's own shares. ``deal`` hands the units out one at a time across the cluster, so that the cluster's total for each size
comes out right and not each store's alone. ``First`` puts the quantities on the pairs of a plan (``rng.Plan``), rounds what is
bought to what a supplier sells, and works out what a warehouse that fills the stores must buy. ``became`` reads what became
of a drafted request. Every sum here is one a buyer can check by hand.

Nothing here orders by itself: the service drafts a request, and a person submits it. A pair with a first order starts its
reorder level only once those goods have arrived (``waits``), so the two never order the same thing.
"""

from __future__ import annotations

import datetime
import json
import math
import re
from fractions import Fraction

import rng
import share
from rng import NO_FIRST, TRANSFER, many, n, named, num, said, text

NONE, SAME, SHARED = "None", "The same for each store", "By share"
BY_CATEGORY, BY_SIMILAR = "This category's weekly sales", "The similar item's weekly sales"      # what a store's part follows
OF_A_RULE = ("share_by", "least_a_store", "most_a_store", "held_back")      # a line's own, filled in from the share rule it names
TO_BUY, TO_MOVE = "Purchase", "Material Transfer"            # the two kinds of request, as iVendNext names them
LINES = 500                                                  # lines on one request: a save of 500 takes 2.4 s, of 2,000 takes 7.3
FEW_SOLD = 10                                                # fewer sold than this for each size it has: too few to trust, and nothing is corrected
LEAST_SOLD, MOST_TIMES, NEARLY = 5, 3, 99                   # a size that sold fewer is marked and not corrected; none counts for more than so many times what it sold (a launch sells most in its first weeks); in stock this much of the time (%), it was there
DRAFTED, DELETED, ON_ROAD = "Drafted", "Deleted", "On its way"
NOT_DRAFTED = "Not drafted: "
HERE = "another line of this change"


def asks(line: dict) -> bool:
    return line["does"] == rng.ADD and text(line.get("first_order")) in (SAME, SHARED)


def by_share(line: dict) -> bool:
    return asks(line) and text(line["first_order"]) == SHARED


def of_rule(line: dict, rule: dict) -> dict:
    """What a line takes from the share rule it names: each of the four figures that is blank, or that an earlier rule filled in. One that
    was typed over stands, a nought too; and a rule changed later changes no line that has its figures already (``rule_filled``)."""
    was = json.loads(line.get("rule_filled") or "{}")
    if was.get("rule") == rule["name"]:
        return {}
    clean = lambda k, v: text(v) if k == "share_by" else num(v)      # noqa: E731
    got = {k: clean(k, rule.get(k)) for k in OF_A_RULE}
    return {**{k: v for k, v in got.items() if not (mine := clean(k, line.get(k))) or k in was and mine == was[k]}, "rule_filled": json.dumps({"rule": rule["name"], **got})}


def held_of(line: dict) -> tuple[int, int]:
    """(what is sent of a total, what is held back of it: rounded down to a whole unit)."""
    total = int(num(line.get("share_total")))
    held = int(total * share.exact(line.get("held_back")) / 100)
    return total - held, held


def typed(words) -> dict | str:
    """{a size: how many} as a person writes it (7: 1, 8: 2, 9: 3); a sentence where it cannot be read."""
    left, out = text(words), {}
    while left:
        m = re.match(r"([^:;\n]+?)\s*:\s*(\d+)\s*(?:[,;\n]\s*|$)", left)
        if not m:
            return f"{left[:30]} was not understood: write each size and its number, as 7: 1, 8: 2"
        if rng.fold(m[1]) in out:
            return f"size {m[1]} is there twice"
        out[rng.fold(m[1])] = int(m[2])
        left = left[m.end():].strip()
    return out


def sizes_said(sizes) -> str:
    """The same, as the app writes it. ``sizes`` [(a size, how many)]."""
    return ", ".join(f"{word}: {n(q)}" for word, q in sizes)


def in_packs(line: dict) -> bool:
    return bool(num(line.get("in_packs")))


def one_store(line: dict) -> tuple[float, dict]:
    """(what one store gets, in packs where the line is in packs, else in units; the sizes a person typed, for one pack or for one
    store). Sizes typed for a store are its quantity: a number beside them that says otherwise is not read."""
    sizes = typed(line.get("by_size"))
    sizes = sizes if isinstance(sizes, dict) else {}
    return (num(line.get("a_store_gets")) if in_packs(line) or not sizes else float(sum(sizes.values()))), sizes


def pack_of(line: dict, words: list, curve: Curve | None) -> list:
    """What one pack holds of each of these sizes: what the planner typed, else its units shared by the size curve as one store's
    are. ``words`` the sizes, in their order; one blank word for an item with none."""
    _q, sizes = one_store(line)
    if sizes:
        return [sizes.get(rng.fold(w), 0) for w in words]
    units = int(num(line.get("pack_size")))
    return deal([curve.of(w) for w in words], [units])[0] if curve else [units]


# ---- the size curve ------------------------------------------------------------------------------------------------------


def share_typed(v) -> Fraction | None | str:
    """A share as a person writes it (10, 12.5, 12,5, 10%): None where there is none, a sentence where it is no share."""
    t = text(v if isinstance(v, str) else "" if v is None else str(v)).replace("%", "").strip().replace(",", ".")
    if not t:
        return None
    try:
        got = Fraction(t).limit_denominator(1000)
    except (ValueError, ZeroDivisionError):
        return f"{t[:20]} is no share: write a number from 0 to 100"
    return got if 0 <= got <= 100 else f"{t[:20]} is no share: write a number from 0 to 100"


class Curve:
    """Each size's share of a buy. ``rows`` [{size, sold, came (the stores it ever came to), dry (those where it ran out), there (how much
    of the time it was in stock, in per cent), of (how many days were looked at; 0 where the site does not say), yours (a share a person
    typed)}], in the sizes' own order. A size's share is what it sold over what all the sizes sold, one that was out of stock for a
    part of the time counted for all of it, up to three times what it sold (``counted``); a typed share is kept, and the others share what is left in proportion."""

    def __init__(self, rows: list, stores: int = 0, called: str = "its size curve"):
        self.rows, self.stores, self.called, self.wrong = rows, stores, called, []
        self.sold = sum(num(r.get("sold")) for r in rows)
        self.enough = self.sold >= FEW_SOLD * sum(num(r.get("sold")) > 0 or not text(r.get("yours")) for r in rows)      # sold in all, to go by; a size somebody typed in that sold none is not asked for its ten
        self.counted = [self._counted(r) for r in rows]
        left, typed = Fraction(100), {}
        for i, r in enumerate(rows):
            got = share_typed(r.get("yours"))
            if isinstance(got, str):
                self.wrong.append(f"size {r['size']}: {got}")
            elif got is not None:
                typed[i] = min(got, left)
                r["cut"] = got > left                        # typed shares cannot pass 100 together: this one is what was left
                left -= typed[i]
        free = {i: q for i, q in enumerate(self.counted) if i not in typed and q > 0}
        total = sum(free.values())
        self.share = [typed[i] if i in typed else left * free[i] / total if i in free else Fraction(0) for i in range(len(rows))]
        self.typed = set(typed)
        self.at = {rng.fold(r["size"]): i for i, r in enumerate(rows)}

    def of(self, size: str) -> Fraction:
        i = self.at.get(rng.fold(size))
        return self.share[i] if i is not None else Fraction(0)

    @staticmethod
    def short(r: dict) -> bool:
        """It sold, and was out of stock for a part of the time."""
        return num(r.get("sold")) > 0 and num(r.get("of")) > 0 and 0 < num(r.get("there")) < 100

    def _counted(self, r: dict) -> Fraction:
        """What a size counts as: its sold over how much of the time it was in stock, so many times over at most. Too few sold: what it sold."""
        sold, there = (Fraction(str(round(num(r.get(k)), 3))) for k in ("sold", "there"))
        return sold * min(100 / there, MOST_TIMES) if self.short(r) and self.enough and sold >= LEAST_SOLD else sold

    def corrected(self, i: int) -> bool:
        return i not in self.typed and self.counted[i] > Fraction(str(round(num(self.rows[i].get("sold")), 3)))

    def low(self, size: str) -> bool:
        """Its share is too low: it was out of stock for a part of the time, that is not corrected, and nobody has typed a share for it."""
        i = self.at.get(rng.fold(size))
        if i is None or i in self.typed or self.corrected(i):
            return False
        r = self.rows[i]
        return self.short(r) if num(r.get("of")) else num(r.get("dry")) > 0 and num(r.get("sold")) > 0

    def there(self, i: int) -> str:
        return f"in stock {n(num(self.rows[i].get('there')))}% of the time"

    def few(self) -> bool:
        return self.sold > 0 and not self.enough and not self.typed

    def note(self, i: int) -> str:
        """What a person must know of a size before trusting its share."""
        r = self.rows[i]
        came, dry, sold = int(num(r.get("came"))), int(num(r.get("dry"))), num(r.get("sold"))
        if i in self.typed:
            return "Cut to what was left: the shares you typed come to more than 100." if r.get("cut") else "Your share."
        if self.corrected(i):
            return f"{self.there(i).capitalize()}, so {n(sold)} sold counts as {n(round(float(self.counted[i]), 1))}{f': {MOST_TIMES} times what it sold, the most it can' if num(r.get('there')) * MOST_TIMES < 100 else ''}."
        if sold > 0 and num(r.get("of")):
            why = "Too few of it sold" if self.enough else "Too few sold of all sizes together"
            return f"{self.there(i).capitalize()}, so this share is too low. {why} to correct it: raise it yourself." if self.short(r) else ""
        if sold > 0:
            return f"Ran out in {dry} of {many(max(came, dry), 'store')}, so this share is too low. Raise it yourself: it is not corrected." if dry else ""
        if came and num(r.get("of")) and not num(r.get("there")):
            return "In stock on none of these days, so nothing is known. Type a share to plan it."
        return f"Received in {many(came, 'store')}, sold none. None planned: type a share to keep it." if came else "Never received here, so nothing is known. Type a share to plan it."

    def words(self) -> str:
        """The curve as a whole, in a sentence."""
        if self.wrong:
            return "; ".join(self.wrong) + "."
        if not self.sold and not self.typed:
            return "Nothing was sold in these stores and dates, so there is no split. Type the shares, or pick a size curve that has some."
        return f"Only {n(self.sold)} sold: too few to trust these sizes. Read its whole category, or type the shares." if self.few() else ""

    def figures(self) -> list:
        """The rows as the record keeps them."""
        total = sum(self.counted)
        from_sales = [float(100 * q / total) if total else 0 for q in self.counted]
        return [{"size": r["size"], "sold": num(r.get("sold")), "stores_in": int(num(r.get("came"))), "stores_dry": int(num(r.get("dry"))), "in_stock": num(r.get("there")), "days_of": int(num(r.get("of"))), "from_sales": round(from_sales[i], 1),
                 "yours": text(r.get("yours")), "share": round(float(self.share[i]), 1), "note": self.note(i)[:140]} for i, r in enumerate(self.rows)]


def of_record(rows: list | None) -> list:
    """The rows as a kept size curve has them, for ``Curve``."""
    return [{"size": r["size"], "sold": r.get("sold"), "came": r.get("stores_in"), "dry": r.get("stores_dry"), "there": r.get("in_stock"), "of": r.get("days_of"), "yours": r.get("yours")} for r in rows or []]


def curve_rows(items: rng.Items, sizes, report: dict, came: dict, stores, days: int, yours: dict | None = None) -> list:
    """The sizes of these items (one color of a style, all its colors together, or a whole category) in some stores: what each
    sold, the stores it ever came to, those where it ran out, how much of the time it was in stock (``there``, in per cent). ``came`` {item: the
    stores it ever came to}; ``days`` how many the report looked at; ``yours`` the shares a person typed before, by size, which stand.

    **How much of the time a size was there** is, for one store, its days in stock over the days that store had any size of the same style and
    color: a style that came half way through the dates was short of nothing. Over the stores it is one average, in which a store counts by what
    it sold of that style: a flagship's empty shelf costs more than a kiosk's. The sales are divided by it once. Divided store by store, one pair
    sold on the one day a small store had it would count as ninety. A store that sold none of a size and has no reorder level for it has no line in
    the report: it counts as having had it, so an edge size sent to a few stores is corrected too little and never too much. Where the report of one store does not say the days (an older release), nothing is corrected."""
    by: dict = {}
    for z in sizes:
        word = items.size_of(z)
        if word:
            by.setdefault(rng.fold(word), [items.place(z), word, []])[2].append(z)
    out, yours, line = [], dict(yours or {}), lambda s, z: report.get(s, {}).get(z) or {}      # noqa: E731
    style = lambda z: ((items.row.get(z) or {}).get("variant_of") or z, items.color_of(z))      # noqa: E731
    units, most, known = {}, {}, True                        # {a style and color: {store: what it sold there}}, the same: the most days a size of it was there
    for z in sizes:
        for s in stores:
            r, k = line(s, z), style(z)
            if num(r.get("sold")) > 0:
                known = known and r.get("days_in_stock") is not None
                units.setdefault(k, {})[s] = units.get(k, {}).get(s, 0.0) + num(r["sold"])
            most.setdefault(k, {})[s] = max(most.get(k, {}).get(s, 0.0), num(r.get("days_in_stock")))
    for k, (_place, word, codes) in sorted(by.items(), key=lambda x: x[1][0]):
        lines = {s: [r for z in codes if (r := report.get(s, {}).get(z))] for s in stores}
        sold, all_, had = [z for z in codes if any(num(line(s, z).get("sold")) > 0 for s in stores)], 0.0, 0.0
        for z in sold if known else ():
            for s, q in units[style(z)].items():
                got = line(s, z).get("days_in_stock")
                all_, had = all_ + q, had + (q if got is None else q * num(got) / (most[style(z)][s] or 1.0))
        here = [line(s, z) for z in codes for s in set(stores) & set(came.get(z, ()))]
        never = not sold and here and all(r.get("days_in_stock") == 0 for r in here)      # it has been here, and was not on these days
        there = round(100 * had / all_, 1) if all_ else 0.0
        out.append({"size": word, "sold": sum(num(r.get("sold")) for rs in lines.values() for r in rs), "came": len(set(stores) & set().union(*(came.get(z, ()) for z in codes))),
                    "dry": sum(any(r.get("ran_out") and num(r.get("sold")) > 0 for r in rs) for rs in lines.values()), "there": 100.0 if there >= NEARLY else there, "of": days if all_ or never else 0, "yours": yours.pop(k, "")})
    return out + [{"size": word, "sold": 0, "came": 0, "dry": 0, "yours": v} for word, v in yours.items() if text(v)]      # a size a person wrote in


# ---- a week's sales, without a clearance -------------------------------------------------------------------------------------

FULL_OF, CLEAR = 0.1, 0.7                # an item's full price: that of the dearest tenth it sold; a clearance: 70% of it or less


def cleared(rows: list, last: datetime.date) -> dict | None:
    """The days on which an item was sold off, and what its sales are worth as a rate without them; None where there were none, or nothing else. ``rows`` [{item, day, net, units}], what some
    stores sold of its sizes, a row for each price; ``item`` with its company, for each size has a full price of its own. A day counts as sold off where most of what it sold went at ``CLEAR`` of
    the full price or less; a day that sold none is as the last one that did. Hand sum: the units of the other days, over the other days."""
    sold: dict = {}
    for r in rows:
        if num(r["net"]) > 0 and num(r["units"]) > 0:
            sold.setdefault(r["item"], []).append((num(r["net"]) / num(r["units"]), num(r["units"]), rng.day(r["day"])))
    by: dict = {}
    for got in sold.values():
        got.sort(key=lambda x: -x[0])
        left = FULL_OF * sum(u for _p, u, _d in got)
        full = next(p for p, u, _d in got if (left := left - u) <= 1e-9)
        for p, u, d in got:
            a = by.setdefault(d, [0.0, 0.0])
            a[0] += u
            a[1] += u * (p <= CLEAR * full + 1e-9)
    if not by:
        return None
    d, off, on, units = min(by), [], False, 0.0
    days = (last - d).days + 1
    while d <= last:
        on = by[d][1] * 2 > by[d][0] if d in by else on
        if on:
            off.append(d)
            units += by.get(d, [0.0])[0]
        d += datetime.timedelta(days=1)
    whole = sum(a[0] for a in by.values())
    if not off or len(off) == days or units >= whole:
        return None
    return {"rate": (whole - units) / (days - len(off)) / (whole / days), "units": units, "since": off[0], "until": off[-1], "days": len(off)}


def pace_said(week: float) -> str:
    """A week's sales as it is shown: 3.7, and 0.14 for a slow one, which 0.1 would misstate by half."""
    return n(round(week, 1 if week >= 1 else 2))


def cut_words(cut: dict) -> str:
    """1 Aug 2026 to 31 Aug 2026, sold mostly at 30% off or more"""
    apart = f"{many(cut['days'], 'day')} between " if cut["days"] < (cut["until"] - cut["since"]).days + 1 else ""
    return f"{apart}{said(cut['since'])}{' and ' if apart else ' to '}{said(cut['until'])}, sold mostly at {round(100 - CLEAR * 100)}% off or more"


def deal(shares: list, wants: list) -> list:
    """Units handed out one at a time, store after store in the order given, each to the size furthest behind its share of
    everything handed out so far, this unit included; a tie goes to the larger share, then to the smaller size. Every store gets
    exactly what it wants, and the total for each size comes within about one unit of its share."""
    total = sum(shares)
    scale = math.lcm(*(s.denominator for s in shares), 1)
    w = [int(s * scale) for s in shares]                     # whole numbers from here on, so a tie is a tie
    all_, live, has, out, count = int(total * scale), [i for i, s in enumerate(shares) if s > 0], [0] * len(shares), [], 0
    for want in wants:
        got = [0] * len(shares)
        for _ in range(int(want)):
            count += 1
            i = max(live, key=lambda i: (count * w[i] - has[i] * all_, w[i], -i))
            has[i] += 1
            got[i] += 1
        out.append(got)
    return out


# ---- the quantities --------------------------------------------------------------------------------------------------------


def bought(qty: float, least: float, factor: float) -> float:
    """What a supplier is asked for: raised to the item's least order, then rounded up to whole buying units. ``factor`` 0: it is
    bought in the unit it is stocked in."""
    qty = max(qty, least)
    return round(math.ceil(round(qty / factor, 6)) * factor, 3) if factor and factor > 0 else qty


def not_asked(lines: list, items: rng.Items) -> list:
    """A quantity somebody typed, or imported, where no first order was asked for."""
    return [f"{items.named_as(x)} at {x.get('store') or x.get('cluster')}: {n(num(x[k]))} {what} stands on its line, and its First order is None, so nothing is drafted. Set it to {way}, or clear the quantity."
            for x in lines if x["does"] == rng.ADD and not asks(x) for k, what, way in (("a_store_gets", "a store", SAME), ("share_total", "in all", SHARED)) if num(x.get(k)) > 0]


def problems(lines: list, items: rng.Items, clusters: dict, stores: dict, curves: dict, starting: bool, today: datetime.date) -> list:
    """What stops a first order from being worked out, each naming its line."""
    out = []
    for x in lines:
        if not asks(x):
            continue
        (q, sizes), packs, shared = one_store(x), in_packs(x), by_share(x)
        q = num(x.get("share_total")) if shared else q
        what, item, more, home = items.named_as(x), x["item"], num(x.get("for_warehouse")), x.get("filled_from") or ""
        c, sized, says = curves.get(x["name"]), items.is_style(item), typed(x.get("by_size"))
        kept = [z for z in items.opened(item, x.get("color") or "") if items.kept(z, today)]
        made = {rng.fold(w): w for z in kept if (w := items.size_of(z))}
        strange = [w for w in sizes if w not in made]
        company = {(stores.get(s) or {}).get("company") for s in rng.scope(x, clusters)}
        wrong = ("a starting range writes down what the stores sell already, so it carries no first order" if starting
                 else f"{items.called(item)} is made in {many(len(items.colors(item)), 'color')}: {named(sorted(items.colors(item).values()))}. A first order is given color by color: name one" if sized and not x.get("color") and len(items.colors(item)) > 1
                 else f"{what} is shared, and {'a pack is' if packs else 'typed sizes are'} the same for each store: {'untick In packs' if packs else 'clear Size by size'}, or choose {SAME}" if shared and (packs or text(x.get("by_size")))
                 else f"say how many of {what} the cluster gets in all, under Total for the cluster, or set its first order to None" if shared and (q <= 0 or more < 0)
                 else f"{what}: a total is shared in whole units" if shared and q != int(q)
                 else f"{what}: all of it is held back, so nothing is left to send. Hold back less than 100%, or set its first order to None" if shared and held_of(x)[0] <= 0
                 else f"{what}: what is held back is a share of the total, from 0 to 100" if shared and num(x.get("held_back")) < 0
                 else f"{what}: its most a store, {n(num(x.get('most_a_store')))}, is under its least, {n(num(x.get('least_a_store')))}" if shared and 0 < num(x.get("most_a_store")) < num(x.get("least_a_store"))
                 else f"{what}, Size by size: {says}" if isinstance(says, str)
                 else f"{what} is not made in size {named(strange)}, or no longer: it is made in {named(made[w] for w in sorted(made, key=lambda w: w.zfill(9)))}" if strange and made
                 else f"{what} has no sizes: leave Size by size blank" if strange
                 else f"say how many packs of {what} a store gets, or set its first order to None" if packs and q <= 0
                 else f"say how many of {what} a store gets, or set its first order to None" if q <= 0 or more < 0
                 else f"{what}: say how many units are in a pack, or type what one pack holds, size by size" if packs and not sum(sizes.values()) and num(x.get("pack_size")) <= 0
                 else f"{what}: a store gets whole packs" if packs and (q != int(q) or more != int(more))
                 else f"{what}: a first order is in whole units" if sized and (q != int(q) or more != int(more))
                 else f"{home} is a group of warehouses or is switched off" if home and home not in stores
                 else f"{home} is another company's warehouse, so it cannot fill these stores" if home and company != {stores[home].get("company")}
                 else "" if sizes                               # the sizes are typed: no curve is needed
                 else f"{what}, {c.called}: {c.words()}" if c and (c.wrong or not sum(c.share))
                 else f"{what}: none of its sizes has a share on {c.called}. Type a share, or pick another curve" if c and not any(c.of(items.size_of(z)) for z in kept) else "")
        if wrong:
            out.append(f"{x['name']}: {wrong}".rstrip(".") + ".")
    return out


class First:
    """The first orders of one change, put on the pairs of its plan.

    ``weeks`` {store: a week's sales of the category}; ``curves`` {a line's name: its ``Curve``}; ``units`` {item: (its buying unit,
    how many are in one)}; ``supplied`` the items with a usual supplier; ``taken`` {(item, warehouse): what open transfers still take
    from it}, ``asked`` {(item, warehouse): what is on purchase requests nobody submitted yet}; ``open`` {(item, store): (the change whose
    first order has not arrived there, whether that one starts the level)}; ``prices`` {item: its list price}; ``costs`` ({item: what one costs to buy, as open to buy counts it}, the money); ``week_of`` {a line's name: a week's sales of its similar item
    in a store that sells it}; ``draft`` it is worked out for the page, where a share is typed beside the figures; ``like`` {the name of a line shared by
    its similar item's sales: {store: a week of them}}. ``wrong`` {a line's name: why its total cannot be shared out}, once the plan is made."""

    def __init__(self, weeks: dict, curves: dict, units: dict, supplied: dict, taken: dict, asked: dict, open_: dict, prices: dict, currency: str, week_of: dict, draft: bool = False, like: dict | None = None, costs: tuple | None = None, cuts: dict | None = None):
        self.draft, self.like, self.wrong = draft, like or {}, {}
        self.weeks, self.curves, self.units, self.supplied, self.taken, self.asked, self.open = weeks, curves, units, supplied, taken, asked, open_
        self.prices, self.currency, self.week_of = prices, currency, week_of
        self.costs, self.cost_money = costs or ({}, "")
        self.cuts = cuts or {}                                # {a line's name: the clearance left out of its week's sales}
        self.packs: dict = {}                                # {a line in packs: {item: how many one pack holds}}
        self.need: dict = {}                                 # {warehouse: {item: [units to send, the line, the day it is needed, units to keep there]}}
        self.stats = {"units": 0.0, "stores": set(), "value": 0.0, "priced": True, "cost": 0.0, "costed": True, "bought": 0.0, "to_buy": 0.0, "buy_cost": 0.0}

    # ---- one line ----

    def line(self, plan: rng.Plan, line: dict, joins: list) -> dict | None:
        if not asks(line):
            return None
        items, item, more, (q, sizes_) = plan.items, line["item"], num(line.get("for_warehouse")), one_store(line)
        by: dict = {}
        for p in joins:
            if plan.now.decides(line, p["store"], p["color"]):      # a store with a line of its own takes its own quantity
                by.setdefault(p["store"], {})[p["item"]] = p
        joins = [p for ps in by.values() for p in ps.values()]
        if not joins:
            return None
        order = sorted(by, key=lambda s: (-num(self.weeks.get(s)), s))
        codes, curve = sorted({p["item"] for p in joins}, key=items.place), self.curves.get(line["name"])
        words = [items.size_of(z) for z in codes]
        line_packs = q                                       # packs a store, where the line is in packs
        shared = self._shared(plan, line, order, by, codes) if by_share(line) else None
        if by_share(line) and not shared:
            return None                                      # ``wrong`` says why
        if shared:                                           # each store its own quantity; what is held back, or no store may take, is dealt last
            more += shared["held"] + shared["left"]
            wants = list(shared["gets"].values())
            q = sum(wants) / len(wants)
            dealt = deal([curve.of(w) for w in words], [*wants, more]) if curve else [[v] for v in (*wants, more)]
        elif in_packs(line):                                   # every store the same pack, so many times
            pack = pack_of(line, words, curve)
            dealt = [[q * k for k in pack]] * len(order) + [[more * k for k in pack]]
            q, more = q * sum(pack), more * sum(pack)
            self.packs[line["name"]] = dict(zip(codes, pack))
        elif sizes_:                                         # typed for one store: what is bought beyond that follows the same sizes
            fixed = pack_of(line, words, None)
            dealt = [fixed] * len(order) + (deal([Fraction(k) for k in fixed], [more]) if any(fixed) else [[0.0] * len(fixed)])
        else:
            dealt = deal([curve.of(w) for w in words], [q] * len(order) + [more]) if curve else [[q]] * len(order) + [[more]]
        home = line.get("filled_from") or ""
        planned = made = sent = 0.0
        already, waiting, sizes, no_home, homes, buyers, movers, short = set(), {}, dict.fromkeys(codes, 0.0), 0, set(), set(), set(), 0.0
        for store, got in zip(order, dealt):
            for z, units in zip(codes, got):
                p = by[store].get(z)
                planned += units
                sizes[z] += units
                if not units or not p:
                    continue
                if p["already"]:
                    already.add(store)
                    continue
                if (z, store) in self.open:
                    other, starts = self.open[(z, store)]
                    waiting.setdefault(other, set()).add(store)
                    if starts and not p["result"]:           # else that one brings the goods alone, and this line's level starts on its day
                        p.update(result=rng.NOT_NEEDED, why=rng.WAITS_IN.format(other)[:140])
                    continue
                self._pair(plan, line, p, units)
                self.open[(z, store)] = (HERE, bool(p["waits"]))      # a store of two clusters gets it once
                sent += units
                made += p["first_qty"]
                if p["first_kind"] == TO_MOVE:
                    movers.add(store)
                    homes |= {p["first_from"]} - {""}
                    no_home += not p["first_from"]
                    if p["first_from"]:
                        self._needs(p["first_from"], z, units, line)
                else:
                    buyers.add(store)
                    least = num((items.row.get(z) or {}).get("min_order_qty"))
                    short = max(short, least if least > units else 0.0)
        broken = {s for s, ps in by.items() for z, k in self.packs.get(line["name"], {}).items() if k and s in buyers and num((ps.get(z) or {"first_qty": 0})["first_qty"]) != line_packs * k} if in_packs(line) else set()
        kept = homes | ({home} if home else set()) or ({w for p in joins if (w := self._supply(plan, line, p)[1])} if more else set())      # also where every store orders it already
        if more:
            for z, units in zip(codes, dealt[-1]) if kept else ():
                self._needs(sorted(kept)[0], z, 0.0, line, units)
        self.stats["units"] += made
        self.stats["stores"] |= buyers | movers
        price = [self.prices.get(z) for z in codes]
        value = sum(p["first_qty"] * num(self.prices.get(p["item"])) for ps in by.values() for p in ps.values()) if all(price) else 0
        cost = sum(p["first_qty"] * num(self.costs.get(p["item"])) for ps in by.values() for p in ps.values()) if all(self.costs.get(z) for z in codes) else 0
        direct = [p for ps in by.values() for p in ps.values() if p["first_kind"] == TO_BUY]
        buys, buys_cost = sum(p["first_qty"] for p in direct), sum(p["first_qty"] * num(self.costs.get(p["item"])) for p in direct)      # what a warehouse buys for it is added in ``warehouses``
        self.stats["to_buy"] += buys
        self.stats["buy_cost"] += buys_cost
        self.stats["cost"] += cost
        self.stats["costed"] = self.stats["costed"] and bool(cost or not made)
        self.stats["value"] += value
        self.stats["priced"] = self.stats["priced"] and bool(value or not made)
        free = curve if not sizes_ else None                 # the sizes are typed: what the curve says of them is not used
        look = self._shared_look(plan, line, shared, len(order), kept, no_home) if shared else []
        return {"words": self._words(plan, line, items, q, planned, sent, made, self._money(value, cost), codes, sizes, already, waiting, len(order), movers, buyers, homes, short, shared, free),
                "look": look + self._look(plan, line, by, free, codes, num(line.get("for_warehouse")) if shared else more, kept, no_home, joins) + [f"{items.named_as(line)}: what {many(len(broken), 'store')} {'buys' if len(broken) == 1 else 'buy'} is not whole packs, because some of its sizes are ordered there already, or are raised to what the supplier sells. Look at {'that request' if len(broken) == 1 else 'those requests'} before {'it is' if len(broken) == 1 else 'they are'} submitted."] * bool(broken), "none": {z for z, w in zip(codes, words) if free and not free.of(w)},
                "a_store": q, "units": planned, "sent": sent, "made": made, "value": value, "cost": cost, "buys": buys, "buys_cost": buys_cost, "stores": len(order), "sizes": [[w, sizes[z]] for w, z in zip(words, codes)],
                "by": [[s, got] for s, got in zip(order, dealt)], "held": dealt[-1] if more else [],
                "share": [[s, round(w, 1), v] for (s, v), w in zip(shared["gets"].items(), shared["weeks"])] if shared else [], "held_back": shared["held"] if shared else 0, "left": shared["left"] if shared else 0}

    @staticmethod
    def _supply(plan: rng.Plan, line: dict, p: dict) -> tuple[str, str, bool]:
        """(how one pair is ordered, the warehouse it is moved from, blank where none is named; whether it is moved at all)."""
        row = plan.items.row.get(p["item"]) or {}
        kind = p["request_type"] or plan.mostly.get(p["store"]) or (TRANSFER if text(row.get("default_material_request_type")) == TO_MOVE else "Purchase")
        source = line.get("filled_from") or plan.items.home_of(p["item"], line["item"], (plan.stores.get(p["store"]) or {}).get("company"))
        move = kind == TRANSFER and source != p["store"]
        return kind, source if move else "", move

    def _shared(self, plan: rng.Plan, line: dict, order: list, by: dict, codes: list) -> dict | None:
        """A total shared among the stores this line decides for (``share.out``): by a week of each one's sales, in whole buying units where a
        store buys an item that has no sizes. None, and ``wrong`` says it, where the least cannot be met."""
        items, what, least, most = plan.items, plan.items.named_as(line), num(line.get("least_a_store")), num(line.get("most_a_store"))
        send, held = held_of(line)
        weeks = self.like.get(line["name"], {}) if text(line.get("share_by")) == BY_SIMILAR else self.weeks
        factor = self.units.get(codes[0], ("", 0.0))[1] if len(codes) == 1 and any(not self._supply(plan, line, p)[2] for ps in by.values() for p in ps.values()) else 0
        unit = factor if factor > 1 else 1
        got = share.out(send, {s: num(weeks.get(s)) for s in order}, least, most, unit=unit)
        if got.short:
            each = math.ceil(least / unit) * unit
            self.wrong[line["name"]] = (f"{line['name']}: {what} cannot be shared out. {many(len(order), 'store')} with a least of {n(each)}{f', in whole units of {n(unit)},' if each != least else ''} "
                                        f"{'needs' if len(order) == 1 else 'need'} {n(each * len(order))}, more than the {n(send)} being sent. Lower the least, {'send more, or hold back less' if held else 'or send more'}.")
            return None
        return {"gets": got.gets, "left": got.left + send % unit, "held": held, "send": send, "weeks": [num(weeks.get(s)) for s in order], "even": got.even and len(order) > 1, "unit": unit, "odd": send % unit, "none": any(not num(weeks.get(s)) for s in order)}

    def _shared_look(self, plan: rng.Plan, line: dict, shared: dict, stores: int, kept: set, no_home: int) -> list:
        """What a rule leaves over is never bought, or left out, without a word."""
        what, out, most, left, held = plan.items.named_as(line), [], num(line.get("most_a_store")), shared["left"], shared["held"]
        at, whose = named(sorted(kept)[:1]), self._whose(line, plan.items)
        if shared["even"]:
            out.append(f"{what}: no store here sold {'any of ' + whose if text(line.get('share_by')) == BY_SIMILAR else 'any of this category'} in these days, so it is shared evenly.")
        if held and not kept and not no_home:
            out.append(f"{what}: the {n(held)} held back are not ordered. These stores buy direct, so there is no warehouse to hold them: name one under Filled from, or hold back nothing.")
        full = left - shared["odd"]
        if full > 0 and most and most < shared["unit"]:
            out.append(f"{what}: its most a store, {n(most)}, is less than one whole unit of {n(shared['unit'])}, so no store gets any. Raise it.")
        elif full > 0:
            placed = sum(shared["gets"].values())
            enough = math.floor((placed - 1) / (1 - share.exact(line.get("held_back")) / 100)) + 1      # the smallest total that sends just that
            out.append(f"{what}: {n(full)} could not be placed: every store{' that sells it' if shared['none'] and not shared['even'] and text(line.get('share_by')) == BY_SIMILAR else ' with sales' if shared['none'] and not shared['even'] else ''} is at its most of {n(most)}. "
                       + (f"They are bought and stay at {at}. Make the total {n(enough)} to buy only what the stores get" + (" and what is held back." if held else ".") if kept else "They are not ordered."))
        if shared["odd"]:
            out.append(f"{what}: {n(shared['odd'])} of the total are less than a whole unit of {n(shared['unit'])}, so no store gets them" + (f": they stay at {at}." if kept else " and they are not ordered."))
        return out

    @staticmethod
    def _whose(line: dict, items: rng.Items) -> str:
        like, color = (line["similar_item"], line.get("similar_color") or "") if line.get("similar_item") else (line["item"], line.get("color") or "")
        return f"{items.called(like)}{', ' + color if color else ''}"

    def _pair(self, plan: rng.Plan, line: dict, p: dict, units: float) -> None:
        """One size at one store: bought or moved, how many, and by when."""
        store, z, items, row = p["store"], p["item"], plan.items, plan.items.row.get(p["item"]) or {}
        kind, source, move = self._supply(plan, line, p)
        unit, factor = self.units.get(z, ("", 0.0))
        need = line["from_date"]
        lead = plan._lead(row, TRANSFER if move else "Purchase")
        p.update(NO_FIRST, first_kind=TO_MOVE if move else TO_BUY, first_from=source if move else "", first_qty=units if move else bought(units, num(row.get("min_order_qty")), factor), first_unit="" if move else unit,
                 first_factor=1.0 if move or not factor else factor, first_by=max(need, plan.today).isoformat(), first_submit=max(need - datetime.timedelta(days=lead), plan.today).isoformat(), first_open=1,
                 waits=int(rng.wants_level(line) and not p["result"] and not p["already"]), request_type=p["request_type"] or kind)

    def _needs(self, warehouse: str, item: str, units: float, line: dict, keep: float = 0.0) -> None:
        if units or keep:
            at = self.need.setdefault(warehouse, {}).setdefault(item, [0.0, line, line["from_date"], 0.0])
            at[0] += units
            at[3] += keep
            if line["from_date"] < at[2]:
                at[1:3] = [line, line["from_date"]]

    def _money(self, value: float, cost: float) -> str:
        """28,512 USD at list price, 14,256 USD at cost: the budget is kept at cost."""
        return ", ".join([f"{n(round(value, 2))} {self.currency} at list price"] * bool(value) + [f"{n(round(cost, 2))} {self.cost_money} at cost"] * bool(cost))

    def _colors_together(self, plan: rng.Plan, line: dict, q: float, stores: int) -> tuple[float, int]:
        """(what a store gets of a style's colors together, how many of them have a first order here): two colors of one style share the customers that the similar item's colors shared, so three weeks of each are not
        three weeks. A color set beside one color of the similar item stands by itself."""
        others = [x for x in plan.lines if x is not line and line.get("color") and x.get("color") and not line.get("similar_color") and not x.get("similar_color") and asks(x) and x["item"] == line["item"]
                  and (x.get("cluster"), x.get("store"), x.get("similar_item")) == (line.get("cluster"), line.get("store"), line.get("similar_item"))] if line.get("similar_item") else []
        return q + sum(held_of(x)[0] / stores if by_share(x) else one_store(x)[0] * ((sum(one_store(x)[1].values()) or num(x.get("pack_size"))) if in_packs(x) else 1) for x in others), 1 + len(others)

    def _words(self, plan, line, items, q, planned, sent, made, value, codes, sizes, already, waiting, stores, movers, buyers, homes, short, shared=None, curve=None) -> list:
        out, week, packs = [], num(self.week_of.get(line["name"])), num(line.get("a_store_gets")) if in_packs(line) else 0
        gets = f"{many(int(packs), 'pack')} of {n(q / packs)}, {n(q)}" if packs else n(q)
        if shared:
            low, high = min(shared["gets"].values()), max(shared["gets"].values())
            by = "evenly" if shared["even"] else f"by their weekly sales of {self._whose(line, items) if text(line.get('share_by')) == BY_SIMILAR else 'this category'}"
            head = f"First order: {n(planned)} shared among {many(stores, 'store')} {by}, {n(low)}{f' to {n(high)}' if high > low else ''} a store" + (f", in whole units of {n(shared['unit'])}" if shared["unit"] > 1 else "")
        out.append((head if shared else f"First order: {gets} for " + ("1 store" if stores == 1 else f"each of {many(stores, 'store')}, {n(planned)} in all"))
                   + (f" ({sizes_said((items.size_of(z), sizes[z]) for z in codes)})" if any(items.size_of(z) for z in codes) else "") + ".")
        if shared and shared["held"]:
            out.append(f"{n(shared['held'])} of the {n(num(line['share_total']))} held back.")
        if week:
            like, color = (line["similar_item"], line.get("similar_color") or "") if line.get("similar_item") else (line["item"], line.get("color") or "")
            whose = f"{items.called(like)}{', ' + color if color else ', all its colors together,' if len(items.colors(like)) > 1 else ''}"
            q, colors = self._colors_together(plan, line, q, stores)
            how_long = "Less than a week" if q < 0.95 * week else "About a week" if q < 1.5 * week else f"About {n(round(q / week))} weeks"
            out.append((f"With its {colors} colors here, {how_long.lower()}" if colors > 1 else how_long) + f" of sales: {whose} sells {pace_said(week)} a week in a store that has it" + (f", with {cut_words(cut)}, left out." if (cut := self.cuts.get(line["name"])) else "."))
        if already or waiting:
            gone = len(already | set().union(*waiting.values()))
            why = [f"{many(len(already), 'store')} {'orders' if len(already) == 1 else 'order'} it already"] if already else []
            why += [f"{many(len(s), 'store')} {'has' if len(s) == 1 else 'have'} a first order in {t}" + (" that has not arrived" if t != HERE else "") for t, s in sorted(waiting.items())]
            out.append(f"{' and '.join(why)}: {n(sent)} of the {n(planned)} are drafted." if gone else "")
        if made > sent:
            unit = max((self.units.get(z, ("", 0.0))[1] for z in codes), default=0.0)
            why = [f"whole units of {n(unit)}"] * (unit > 1) + [f"the item's least order of {n(short)}"] * bool(short)
            out.append(f"{n(made)} for {n(sent)} planned: {n(made - sent)} added in the stores that buy, to reach {' and '.join(why) or 'what the supplier sells'}.")
        here = {rng.fold(items.size_of(z)) for z in codes}
        if curve and (fixed := [i for i, r in enumerate(curve.rows) if curve.corrected(i) and rng.fold(r["size"]) in here]):
            out.append("Corrected for the time out of stock: " + named(f"size {curve.rows[i]['size']} ({curve.there(i)})" for i in fixed) + ".")
        if value:
            out.append(f"{value}.")
        if movers:
            out.append(f"{many(len(movers), 'store')} {'is' if len(movers) == 1 else 'are'} filled" + (f" from {named(sorted(homes))}" if homes else " by transfer") + (f"; {many(len(buyers), 'store')} {'buys' if len(buyers) == 1 else 'buy'} direct" if buyers else "") + ".")
        return [x for x in out if x]

    def _look(self, plan, line, by, curve, codes, more, kept, no_home, joins) -> list:
        items, what, today = plan.items, plan.items.named_as(line), plan.today
        mine, out = [p for p in joins if p["first_qty"]], []
        back = lambda them: f"type a share beside {them}" if self.draft else f"take the change back, type a share on {curve.called}, and send it again"      # noqa: E731
        late = sorted({p["store"] for p in mine if rng.day(p["first_submit"]) == today and line["from_date"] < today + datetime.timedelta(days=plan._lead(items.row.get(p["item"]) or {}, TRANSFER if p["first_kind"] == TO_MOVE else "Purchase"))})
        if late:
            out.append(f"{what}: in range from {said(line['from_date'])}, which is too soon for its first order to arrive in time in {many(len(late), 'store')}: submit it today.")
        if curve:
            if curve.few():
                out.append(f"{what}: its sizes are split by only {n(curve.sold)} sold: too few to trust. See {curve.called}.")
            here = {rng.fold(items.size_of(z)) for z in codes}
            dry = [r["size"] for r in curve.rows if rng.fold(r["size"]) in here and curve.low(r["size"])]
            ran = f"{'was' if len(dry) == 1 else 'were'} out of stock for a part of the time and {'is' if len(dry) == 1 else 'are'} not corrected" if any(num(r.get("of")) for r in curve.rows) else "ran out in some of these stores"
            none = [items.size_of(z) for z in codes if not curve.of(items.size_of(z))]
            if dry:
                out.append(f"{what}: {'size' if len(dry) == 1 else 'sizes'} {named(dry)} {ran}, so {'its share is' if len(dry) == 1 else 'their shares are'} too low. To raise {'it' if len(dry) == 1 else 'them'}, {back('it' if len(dry) == 1 else 'them')}.")
            if none:
                out.append(f"{what}: none planned of {'size' if len(none) == 1 else 'sizes'} {named(none)}. " + ("" if self.draft else f"{curve.called[:1].upper()}{curve.called[1:]} says why. ") + f"To plan {'it' if len(none) == 1 else 'them'}, {back('it' if len(none) == 1 else 'them')}.")
        soon = [p for p in mine if p["waits"] and p["first_qty"] <= p["level"]] if rng.wants_level(line) else []
        if soon:
            p = min(soon, key=lambda p: (items.place(p["item"]), p["store"]))
            size = f"{items.size_of(p['item'])} at " if items.size_of(p["item"]) else ""
            out.append(f"{what}: in {many(len({p['store'] for p in soon}), 'store')} the first quantity{' of some sizes' if curve and len(soon) < len(mine) else ''} is not above the starting level, so the first reorder follows as soon as the goods arrive. {size}{p['store']}: first {n(p['first_qty'])}, level {n(p['level'])}, reorders {n(p['qty'])}.")
        if no_home:
            out.append(f"{what} names no usual warehouse, and some of these stores are filled by transfer: name the warehouse under Filled from, or whoever sends it chooses one and nothing is bought for it.")
        direct = {p["store"] for p in mine if p["first_kind"] == TO_BUY} - {line.get("filled_from")}
        if direct and line.get("filled_from"):
            out.append(f"{what}: {many(len(direct), 'store')} {'buys' if len(direct) == 1 else 'buy'} direct, so {line['filled_from']} sends {'it' if len(direct) == 1 else 'them'} nothing. A store's reorder levels say how it is supplied: Purchase, or Material Transfer.")
        if more and not kept and not no_home:
            out.append(f"{what}: the {n(more)} for the warehouse are not ordered. These stores buy direct: name a warehouse under Filled from to buy them.")
        bare = sorted({p["item"] for p in mine if p["first_kind"] == TO_BUY} - set(self.supplied))
        return out + self._bare(items, what, bare, codes)

    @staticmethod
    def _bare(items, what, bare, codes) -> list:
        which = what if len(bare) == len(codes) else f"{what}, {named(items.size_words(z) for z in bare)}"
        return [f"{which} has no usual supplier on the item, its group or its brand: PO Builder will leave it out of the orders. Put a supplier on it."] if bare else []

    # ---- what the warehouses buy ----

    def warehouses(self, plan: rng.Plan) -> None:
        """For each warehouse that fills stores: what it must buy so that it can send, less what it has and has coming."""
        items = plan.items
        for wh, wants in sorted(self.need.items()):
            by: dict = {}
            for z, (send, line, start, keep) in sorted(wants.items(), key=lambda x: (x[1][1]["name"], items.place(x[0]))):
                h, row, units = plan.held.get((z, wh)) or {}, items.row.get(z) or {}, send + keep
                there, coming, taken = num(h.get("in_stock")), num(h.get("on_order")) + num(self.asked.get((z, wh))), num(self.taken.get((z, wh)))
                free = min(units, max(0.0, there + coming - taken))
                unit, factor = self.units.get(z, ("", 0.0))
                buy = bought(units - free, num(row.get("min_order_qty")), factor) if units > free else 0.0
                need = start - datetime.timedelta(days=plan.usual + rng.AHEAD)
                if buy:
                    p = plan._pair(line, wh, z, rng.BUY, max(need, plan.today), result=rng.FIRST_ONLY)
                    p.update(first_kind=TO_BUY, first_qty=buy, first_need=units - free, first_unit=unit, first_factor=factor or 1.0, first_by=max(need, plan.today).isoformat(), first_open=1, request_type="Purchase",
                             first_submit=max(need - datetime.timedelta(days=plan._lead(row, "Purchase")), plan.today).isoformat())
                    self.stats["bought"] += buy
                    self.stats["to_buy"] += buy
                    self.stats["buy_cost"] += buy * num(self.costs.get(z))
                    self.stats["costed"] = self.stats["costed"] and bool(self.costs.get(z))
                a = by.setdefault(line["name"], {"line": line, "units": 0.0, "send": 0.0, "free": 0.0, "there": 0.0, "coming": 0.0, "taken": 0.0, "buy": 0.0, "cost": 0.0, "level": False, "bare": [], "late": need < plan.today, "all": [], "by": {}})
                for k, v in (("units", units), ("send", send), ("free", free), ("there", there), ("coming", coming), ("taken", taken), ("buy", buy), ("cost", buy * num(self.costs.get(z)))):
                    a[k] += v
                a["all"].append(z)
                a["by"][z] = buy
                a["level"] |= any(r["store"] == wh and (num(r.get("level")) or num(r.get("qty"))) for r in plan.levels.get(z, ()))
                a["bare"] += [z] if buy and z not in self.supplied else []
            for a in by.values():
                plan.of_line[a["line"]["name"]]["bought"] = plan.of_line[a["line"]["name"]].get("bought", 0.0) + a["buy"]
                plan.of_line[a["line"]["name"]]["bought_cost"] = plan.of_line[a["line"]["name"]].get("bought_cost", 0.0) + a["cost"]
                self._warehouse_words(plan, wh, a)

    def _warehouse_words(self, plan, wh: str, a: dict) -> None:
        line, x = a["line"], plan.of_line[a["line"]["name"]]
        what = plan.items.named_as(line)
        keep = a["units"] - a["send"]
        what_for = f"{n(a['send'])} to send and {n(keep)} to keep" if a["send"] and keep else f"to send {n(a['send'])}" if a["send"] else f"to keep {n(keep)}"
        x["words"] += (f" {wh} buys {n(a['buy'])}{': ' if a['send'] and keep else ' '}{what_for}." if a["buy"] else f" {wh} has enough{': ' if a['send'] and keep else ' '}{what_for}, so nothing is bought.")
        if a["free"] and a["buy"]:
            x["look"].append(f"{wh} has {n(a['there'])} of {what}" + (f" and {n(a['coming'])} on the way" if a["coming"] else "") + (f", of which {n(a['taken'])} are promised to stores" if a["taken"] else "") + f": {n(a['free'])} {'is' if a['free'] == 1 else 'are'} taken off its buy.")
        if a["buy"] > a["units"] - a["free"] + 1e-6:
            x["words"] += f" {n(a['buy'] - a['units'] + a['free'])} more, to reach what the supplier sells."
        pack = self.packs.get(line["name"])
        if pack and a["buy"] and len({a["by"].get(z, 0) / k for z, k in pack.items() if k} | {0 for z, q in a["by"].items() if q and not pack.get(z)}) > 1:
            x["look"].append(f"{what}: the {n(a['buy'])} that {wh} buys are not whole packs of {n(sum(pack.values()))}, because of what it has already or what the supplier sells. Look at its request before it is submitted.")
        if a["late"] and a["buy"]:
            x["look"].append(f"{what}: {wh} needed it before today to fill these stores in time. Submit its buy today.")
        if not a["level"] and rng.wants_level(line):
            x["look"].append(f"{wh} has no reorder level for {what}: after this first order nothing reorders it for the warehouse. Add to And for the warehouse, or set its level.")
        x["look"] += self._bare(plan.items, f"{what} for {wh}", a["bare"], a["all"])

    # ---- the change as a whole ----

    def change(self, plan: rng.Plan) -> dict:
        """What the approver reads of the first orders before the press, and how many requests will be drafted."""
        pairs = [(s, p) for s, ps in plan.pairs.items() for p in ps if p["first_qty"]]
        if not pairs:
            return {"first_orders": "", "submit_by": None, "to_draft": 0}
        kinds = {TO_BUY: 0, TO_MOVE: 0}
        for s, ps in plan.pairs.items():
            for some in ([p for p in ps if p["does"] == rng.JOIN], [p for p in ps if p["does"] == rng.BUY]):      # a store that fills others: its own request, and one to send on
                for (kind, _from), parts in requests(some, plan.items).items():
                    kinds[kind] += len(parts)
        by = min(p["first_submit"] for _s, p in pairs)
        s = self.stats
        said_ = [f"{n(s['units'])} {'unit' if s['units'] == 1 else 'units'} for {many(len(s['stores']), 'store')}" + (f", {worth}" if (worth := self._money(s["value"] * s["priced"], s["cost"] * s["costed"])) else "") + "."]
        if s["bought"]:
            said_.append(f"{n(s['bought'])} bought for the warehouses that fill them.")
        if not s["to_buy"]:
            said_.append("Nothing is to be bought: the warehouses have it.")
        elif s["bought"] or s["to_buy"] != s["units"]:
            money = self._money(0, s["buy_cost"] * s["costed"])      # with what a warehouse holds back, and without what it has already
            said_.append(f"To buy in all: {n(s['to_buy'])} {'unit' if s['to_buy'] == 1 else 'units'}" + (f", {money}" if money else "") + ".")
        said_.append(f"{many(sum(kinds.values()), 'draft request')}: " + " and ".join(f"{k} to {w}" for k, w in ((kinds[TO_BUY], "buy"), (kinds[TO_MOVE], "move")) if k) + ". Your buyer submits them: nothing is ordered before that.")
        said_.append(f"Submit the first by {said(by)}.")
        return {"first_orders": "\n".join(said_), "submit_by": by, "to_draft": 1}


def requests(pairs: list, items: rng.Items | None = None) -> dict:
    """{(the kind, the warehouse it is moved from): [the lines of one request, …]}: at most LINES on one, a category at a time, each
    item once. ``pairs`` one store's."""
    out: dict = {}
    group = lambda p: text((items.row.get(p["item"]) or {}).get("item_group")) if items else ""      # noqa: E731
    for p in sorted((p for p in pairs if num(p["first_qty"])), key=lambda p: (group(p), p["ranged_item"], p["item"])):
        lots = out.setdefault((p["first_kind"], p.get("first_from") or ""), [[]])
        if len(lots[-1]) == LINES:
            lots.append([])
        lots[-1].append(p)
    return out


def body(kind: str, source: str, store: str, company: str, lines: list, title: str, change: str, today: datetime.date) -> dict:
    """One draft request. **Its header names no store**, the lines do: iVendNext's own daily draft for a store waits while a draft
    whose header names that store is open. A day that has passed since is today: a request dated before today is refused."""
    day = lambda v: max(rng.day(v) or today, today)          # noqa: E731
    by = min(day(p["first_submit"]) for p in lines)
    rows = []
    for p in lines:
        factor = num(p.get("first_factor")) or 1.0
        rows.append({"item_code": p["item"], "qty": round(num(p["first_qty"]) / factor, 3), "warehouse": store, "schedule_date": day(p["first_by"]).isoformat(),
                     **({"uom": p["first_unit"], "conversion_factor": factor} if p.get("first_unit") else {}), **({"from_warehouse": source} if source else {})})
    return {"material_request_type": kind, "company": company, "transaction_date": today.isoformat(), "schedule_date": min(r["schedule_date"] for r in rows), rng.FIELD: change,
            "title": f"{store}: {'to send on, ' if lines[0].get('does') == rng.BUY else ''}submit by {said(by)}, {title}"[:140], "items": rows}      # the store first: a list shows some twelve letters of it


# ---- what became of it -----------------------------------------------------------------------------------------------------


def became(first: dict, got: dict | None, orders: list, came: float = 0.0) -> dict:
    """What became of one drafted line: its state in words, how much arrived, whether more may still come (``first_open``).

    ``got`` its line on the request as it stands {docstatus, status, transfer_status, asked, ordered, received}, None where the
    request or the line is gone; ``orders`` the lines of purchase orders that point to it [{docstatus, status, asked, received}];
    ``came`` what the stock ledger shows brought to the store by transfer, for one that travels in two steps. Closing an order
    leaves the request as it was, so the orders' own state is read."""
    if not got:
        return {"first_state": DELETED, "arrived": 0.0, "first_open": 0}
    if num(got["docstatus"]) == 0:
        return {"first_state": DRAFTED, "arrived": 0.0, "first_open": 1}
    if num(got["docstatus"]) == 2:
        return {"first_state": "Canceled", "arrived": 0.0, "first_open": 0}
    asked, ordered, stopped = num(got["asked"]), num(got["ordered"]), got.get("status") == "Stopped"
    if first["first_kind"] == TO_MOVE:
        arrived = min(ordered, came) if got.get("transfer_status") == "In Transit" else ordered      # a transfer writes what was sent, never what was received
        still = 0.0 if stopped else asked - ordered
        still += ordered - arrived
        word = f"{ON_ROAD}: {n(ordered - arrived)}" if ordered > arrived else ""
    else:
        arrived = num(got["received"])
        still = 0.0 if stopped else max(0.0, asked - ordered)
        still += sum(max(0.0, num(o["asked"]) - num(o["received"])) for o in orders if num(o["docstatus"]) == 1 and o["status"] not in ("Closed", "Cancelled", "Completed"))
        word = f"Ordered {n(ordered)}" + (f" of {n(asked)}" if ordered < asked else "") if ordered else ""
    if arrived >= asked - 1e-6:
        return {"first_state": f"Arrived {n(arrived)}", "arrived": arrived, "first_open": 0}
    if still <= 1e-6:
        return {"first_state": f"{'Stopped' if stopped else 'Closed'} with {n(asked - arrived)} not delivered", "arrived": arrived, "first_open": 0}
    return {"first_state": (f"Arrived {n(arrived)} of {n(asked)}" + (f". {word}" if word.startswith(ON_ROAD) else "")) if arrived else word or "Submitted", "arrived": arrived, "first_open": 1}


def on_road(p: dict) -> bool:
    """Some of a transfer has left the warehouse and is not in the store yet."""
    return ON_ROAD in text(p.get("first_state"))


def lost(p: dict) -> bool:
    """A level that waits for goods that will not come: the draft was deleted, or the request or its order was ended with none
    delivered. Nothing starts it but a person's press."""
    return bool(num(p.get("waits"))) and not num(p.get("first_open")) and not num(p.get("arrived")) and bool(p.get("first_state"))


def may_start(p: dict, today: datetime.date) -> bool:
    """A person may hand this level over: its first order is lost, or was submitted and its goods are not all
    there a week after their day."""
    need = rng.day(p.get("first_by"))
    return lost(p) or bool(num(p.get("waits")) and p.get("request") and p.get("first_state") != DRAFTED and need and need <= today - datetime.timedelta(days=7))


def to_look_at(rows: list, called, today: datetime.date, ranged=lambda p: True, late: int = 0) -> str:
    """What a buyer or a planner should do about the first orders today, a line for each kind. ``rows`` the notices' lines with their
    store; ``called`` what a line's item is called, with its color; ``ranged`` whether a line's item is still in its store's range; ``late`` how many days after the
    first was to be submitted the change was approved."""
    later: dict = {}                                         # {how it is ordered: {a draft that can still wait: (its day, its store)}}
    soon, week, gone, short, bad, out_, skipped, some = {}, {}, {}, {}, {}, {}, {}, set()      # ``some``: requests of which something has arrived
    for p in rows:
        by, need, state, what = rng.day(p.get("first_submit")), rng.day(p.get("first_by")), text(p.get("first_state")), called(p)
        some |= {p["request"]} if num(p.get("arrived")) else set()
        still, came, joins = bool(num(p.get("first_open"))), num(p.get("arrived")), p.get("does") != rng.BUY
        if state.startswith(NOT_DRAFTED):
            skipped.setdefault((what, state[len(NOT_DRAFTED):]), set()).add(p["store"])
        elif still and not p.get("request"):
            state and bad.setdefault(state, set()).add(p["store"])
        elif still and joins and not came and not ranged(p):
            out_.setdefault((what, state == DRAFTED), set()).add(p["request"])
        elif state == DRAFTED:
            if by and by <= today + datetime.timedelta(days=7):
                soon.setdefault(p["request"], by)
            elif by:
                later.setdefault(p.get("first_kind") or TO_BUY, {}).setdefault(p["request"], (by, p["store"]))
        elif still and need and need <= today - datetime.timedelta(days=7):
            week.setdefault(p["request"], p["store"])
        elif not still and not came and state and (num(p.get("waits")) or p.get("result") in (rng.NEVER, rng.FIRST_ONLY, rng.NO_LEVEL)):      # not one a person has started since
            gone.setdefault((what, state.split(" with ")[0].lower(), bool(num(p.get("waits"))), joins), set()).add(p["store"])
        elif "not delivered" in state and came:
            short.setdefault(what, set()).add(p["store"])
    out = []
    if soon:
        out.append(f"Submit {many(len(soon), 'first order')} by {said(min(soon.values()))}: {named(sorted(soon))}." + (f" The change was approved {many(late, 'day')} after the first was to be submitted, so goods may come after their first day." if late > 0 else ""))
    for (what, draft), names in sorted(out_.items()):
        out.append(f"{what} is not in the range any more. " + (f"Take its lines off {named(sorted(names))} if the goods are not wanted." if draft else f"Its lines on {named(sorted(names))} were submitted: tell whoever sends them if the goods are not wanted."))
    silent, part = ({k: s for k, s in week.items() if (k in some) == yes} for yes in (False, True))
    if silent:
        out.append(f"Submitted, and nothing arrived a week after its day: {named(f'{k} for {s}' for k, s in sorted(silent.items()))}.")
    if part:
        out.append(f"Only some arrived, a week after its day: {named(f'{k} for {s}' for k, s in sorted(part.items()))}. Stop it if no more is coming.")
    for (what, how, waits, joins), stores in sorted(gone.items()):
        out.append(f"{what} at {named(sorted(stores))}: its first order was {how}, and none arrived." + (" Press Start the levels now, or leave it." if waits else "") if joins
                   else f"{named(sorted(stores))}: its buy of {what} was {how}, and none arrived. The stores it fills still wait for it.")
    for kind, how in ((TO_BUY, "buy"), (TO_MOVE, "move")):   # a buyer asks for the number and the day long before the week it is due
        if some_ := sorted((by, r, s) for r, (by, s) in later.get(kind, {}).items()):
            out.append(f"Drafted, to {how}: " + (", ".join(f"{r} for {s} by {said(by)}" for by, r, s in some_) if len(some_) <= 3 else f"{n(len(some_))} requests, the first by {said(some_[0][0])}: {named(sorted(r for _b, r, _s in some_))}") + ".")
    out += [f"{what} at {named(sorted(stores))}: closed with some not delivered." for what, stores in sorted(short.items())]
    out += [f"{what} at {named(sorted(stores))}: not drafted. {why[:1].upper()}{why[1:]}." for (what, why), stores in sorted(skipped.items())]
    out += [f"Not drafted for {named(sorted(stores))}: {why}." for why, stores in sorted(bad.items())]
    return "\n".join(out[:50])
