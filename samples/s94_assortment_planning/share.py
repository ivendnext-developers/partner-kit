"""S94 — a quantity shared among stores by what each one sells (no framework, no network).

``out`` is the one place this is worked out. Each store gets its weight's part of what is sent, never under a least and never over a
most, and **the stores in between all get the same multiple of their weight**: the one multiple that makes the total come out.
It is exact, not searched for step by step: the sum only grows with the multiple, and between two stores reaching their least or
their most it grows evenly.

A first order calls it for stores that have none of the item yet (``buy.First``). For goods that go out later, ``has`` says what
each store holds or has coming: what is sent and what they have are then shared out together, no store is asked to send any back,
and what comes out is what each still gets. ``tops`` is a store's own maximum, where it keeps one.
"""

from __future__ import annotations

import math
from collections import namedtuple
from fractions import Fraction

from rng import num

# gets {store: how many}; left: what no store may take, each being at its most; short: how many more it would take to give every
# store the least (then nobody gets any); even: no store has a weight, so all count the same
Shared = namedtuple("Shared", "gets left short even")


def exact(v) -> Fraction:
    return Fraction(str(round(num(v), 6)))


def out(send, weights: dict, least=0, most=0, has: dict | None = None, tops: dict | None = None, unit=1) -> Shared:
    """``send`` shared among the stores of ``weights`` {store: a week of its sales}. ``most`` 0: there is none. ``unit``: how many go together,
    as in a case of 12: whole cases then, a least rounded up to them and a most down, a part case a store has counted as one."""
    unit = exact(unit) or Fraction(1)
    whole, has, tops = int(exact(send) // unit), has or {}, tops or {}
    weight = {s: max(exact(w), Fraction(0)) for s, w in weights.items()}
    even = not any(weight.values())
    if even:
        weight = dict.fromkeys(weight, Fraction(1))
    there = {s: max(0, math.ceil(exact(has.get(s)) / unit)) for s in weight}
    low, high = {}, {}
    for s in weight:
        caps = [math.floor(exact(v) / unit) for v in ([most] if num(most) > 0 else []) + ([tops[s]] if s in tops else [])]
        top = min(caps, default=None)
        low[s] = max(there[s], math.ceil(exact(least) / unit) if top is None else min(math.ceil(exact(least) / unit), top))
        high[s] = None if top is None else max(there[s], top)
    pool = whole + sum(there.values())
    if (short := sum(low.values()) - pool) > 0:
        return Shared({}, 0, _plain(short * unit), even)

    def ends(m) -> dict:
        """What each store ends with at a multiple of the weights; None: at the largest there is."""
        return {s: low[s] if not w or m is not None and w * m <= low[s] else high[s] if high[s] is not None and (m is None or w * m >= high[s]) else w * m for s, w in weight.items()}
    grows = [s for s, w in weight.items() if w]
    if all(high[s] is not None for s in grows) and sum(ends(None).values()) <= pool:
        got = ends(None)
    else:
        turns = sorted({Fraction(0), *(Fraction(v) / weight[s] for s in grows for v in (low[s], high[s]) if v is not None)})
        a, b = 0, len(turns)                                 # the last turn at which the total is not passed
        while b - a > 1:
            mid = (a + b) // 2
            a, b = (mid, b) if sum(ends(turns[mid]).values()) <= pool else (a, mid)
        at = turns[a]
        pace = sum(weight[s] for s in grows if weight[s] * at >= low[s] and (high[s] is None or weight[s] * at < high[s]))
        got = ends(at + (pool - sum(ends(at).values())) / pace) if pace else ends(at)
    gets = {s: got[s] - there[s] for s in weight}
    units = {s: math.floor(v) for s, v in gets.items()}
    parts = sorted((s for s in gets if gets[s] > units[s]), key=lambda s: (units[s] - gets[s], -weight[s], s))      # whole units: the largest parts first
    for s in parts[:int(sum(gets.values())) - sum(units.values())]:
        units[s] += 1
    return Shared({s: _plain(v * unit) for s, v in units.items()}, _plain((whole - sum(units.values())) * unit), 0, even)


def _plain(v: Fraction):
    return int(v) if v == int(v) else float(v)
