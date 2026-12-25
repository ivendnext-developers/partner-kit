"""S70 — *After the offer* (0.9): the result by store, the same days last year, and who used it, counted. The pure core (no framework, no
network), shared by the service and its tests; which sales count is ``spf.py``'s.

- **Last year** is the same weekdays 52 weeks before (``offer.last_year``), beside the days just before: a season sells more by itself, so
  garden furniture in May always beats April. Last year's May says what the offer did.
- **By store** adds up the same rows as the totals (``spf.results_of``), so the stores' units, sales, discount and margin come to them.
- **Customers** are a number the retailer's site counts. No name, number or e-mail of a customer is asked for, or reaches the service. A
  store's walk-in account is nobody: the sales on it are counted apart.

It books nothing, and no figure of it goes into a claim.
"""

from __future__ import annotations

import spf

FIELDS = ("units_last_year", "lift_year_words", "year_days", "promo_sales", "customers", "nameless")
TABLES = ("result_stores",)
NONE_THEN, NO_STORE, NO_COST = "No sales last year", "No store", "No margin: a unit sold here has no cost"
AGAIN = "Press Work out"         # last year did not come in time
ITSELF = "On offer then too"      # an offer that has run for over a year: last year's days are its own, so there is nothing to compare
NAMED = 5                       # promotions named in one line of text


def not_yet(words: str) -> dict:
    """The fields before the first day."""
    return {"units_last_year": 0.0, "lift_year_words": words, "year_days": "", "promo_sales": 0, "customers": 0, "nameless": 0, "result_stores": []}


def against(now: float, then: float) -> str:
    pct = spf._pct(now, then)
    return NONE_THEN if pct is None else spf.lift_words(pct)


# ---- which sales used it -------------------------------------------------------------------------------------------

def not_counted(rows: list, gone: set, replaced: set, changes: list, placed: dict, late: set, window: tuple) -> list:
    """The sales that carry the promotion's rows in its days and are not to be counted: the canceled orders, and the ones a changed
    order replaced, whose last version counts. The site counts the sales of the promotion's days, so an order changed after its last
    day (``late``) is counted by the version it had in them: that one stays in.

    ``rows``: the promotion's rows on the named sales (``parent``); ``changes``, ``placed``: as ``spf.order_changes`` reads them."""
    on_it = {spf._text(r.get("parent")) for r in rows}
    by_name = {spf._text(c.get("name")): c for c in changes if spf._text(c.get("previous"))}
    stays = set()
    for name in (late - gone) & on_it:
        at, seen = spf._text(by_name[name]["previous"]), {name}
        while at and at not in seen:
            seen.add(at)
            up = by_name.get(at)
            day = spf._date(up.get("day") if up else placed.get(at))
            if at in on_it and day and window[0] <= day <= window[1]:
                stays.add(at)
                break
            at = spf._text(up["previous"]) if up else ""
    return sorted(((gone | replaced) & on_it) - stays)


def used(by_store: list, named_by_store: list, named: list) -> dict:
    """What the site counted: ``by_store`` (``store``, ``sales``: every sale that used it), ``named_by_store`` (``store``, ``customers``)
    and ``named`` (one row: ``sales``, ``customers``), both without the walk-in accounts. A customer who used it at two stores is one
    in the total and one in each store."""
    stores: dict = {}
    for r in by_store:
        stores.setdefault(spf._text(r.get("store")) or NO_STORE, [0, 0])[0] += int(spf._num(r.get("sales")))
    for r in named_by_store:
        stores.setdefault(spf._text(r.get("store")) or NO_STORE, [0, 0])[1] += int(spf._num(r.get("customers")))
    sales, one = sum(s for s, _c in stores.values()), (named or [{}])[0]
    return {"stores": stores, "promo_sales": sales, "customers": int(spf._num(one.get("customers"))), "nameless": max(sales - int(spf._num(one.get("sales"))), 0)}


# ---- the result ----------------------------------------------------------------------------------------------------

def result_of(during: list, before: list, year: dict | None, window: tuple, others: list, lines: list, uses: dict | None, costs: dict, stores: list, currency: str, start=None,
              running: bool = False) -> dict:
    """The fields and the table. ``start``: the promotion's first day; ``running``: today is one of its days. ``year`` or
    ``uses`` None: they did not come in time, and the rest is there all the same. The stores that did worst against last year come first. ``during``, ``before``, ``costs``: as ``spf.results_of`` reads them; ``year``: {(item, store): units} of
    ``window``, the same days last year; ``others``: the other promotions some of them sold on; ``lines``: ``spf.claim_of``'s (what the promotion gave, by store
    and item); ``uses``: ``used``'s answer; ``stores``: the promotion's (none: every store that sold any of it)."""
    at: dict = {}
    late, year, uses = year is None, year or {}, uses or used([], [], [])

    def row(store):
        return at.setdefault(spf._text(store) or NO_STORE, {"units": 0.0, "units_before": 0.0, "units_last_year": 0.0, "sales": 0.0, "discount": 0.0, "promo_units": 0.0, "rows": []})
    for s in stores:
        row(s)
    for r in during:
        x = row(r.get("store"))
        x["units"] += spf._num(r.get("units"))
        x["sales"] += spf._num(r.get("sales"))
        x["rows"].append(r)
    for r in before:
        row(r.get("store"))["units_before"] += spf._num(r.get("units"))
    for (_item, s), units in year.items():
        row(s)["units_last_year"] += units
    for r in lines:
        x = row(r.get("store"))
        x["promo_units"] += spf._num(r.get("units"))
        x["discount"] += spf._num(r.get("discount"))
    for s in uses["stores"]:
        row(s)
    itself = bool(start) and start <= window[1]
    against_then = lambda now, then: AGAIN if late else ITSELF if itself else against(now, then)  # noqa: E731
    table = []
    for s, x in sorted(at.items()):
        cost, priced = spf.cost_of(x["rows"], costs)
        sales, customers = uses["stores"].get(s, (0, 0))
        table.append({"store": s, **{k: spf._r(x[k]) for k in ("units", "units_before", "units_last_year", "sales", "discount", "promo_units")},
                      "margin": spf._r(x["sales"] - cost) if priced else 0.0, "promo_sales": sales, "customers": customers,
                      "lift_words": spf.lift_words(spf._pct(x["units"], x["units_before"])), "lift_year_words": against_then(x["units"], x["units_last_year"]),
                      "note": "" if priced else NO_COST, "currency": currency})
    if not itself:                      # by the change on last year, the lowest first; a store with nothing to compare after them
        table.sort(key=lambda r: (r["units_last_year"] <= 0, r["units"] / r["units_last_year"] if r["units_last_year"] > 0 else 0, r["store"]))
    now, then = sum(x["units"] for x in at.values()), sum(year.values())
    return {"units_last_year": spf._r(then), "lift_year_words": against_then(now, then), 
            "year_days": "" if late else days_words(window, during, year, others, start if itself else None, running),
            **{k: uses[k] for k in ("promo_sales", "customers", "nameless")}, "result_stores": table}


def days_words(window: tuple, during: list, year: dict, others: list, start=None, running: bool = False) -> str:
    """Last year's days, and what makes them hard to compare: this offer on them already (``start``: its first day), goods and stores that sold
    none then, a store that sells none now, and another promotion."""
    days = f"{window[0]}, the same weekday" if window[0] == window[1] else f"{window[0]} to {window[1]}, the same weekdays"
    then = {k for k, v in year.items() if v > 0}
    if start:
        return f"{days}. This promotion already ran on some of them: it began on {start}."
    if not then:
        return f"{days}: nothing sold then."
    now = {(spf._text(r.get("item")), spf._text(r.get("store"))) for r in during if spf._num(r.get("units")) > 0}
    new = [(len({k[i] for k in now} - {k[i] for k in then}), what) for i, what in ((1, "store"), (0, "item"))]
    says = " and ".join(f"{n:,} {what}{'' if n == 1 else 's'}" for n, what in new if n)
    gone = len({s for _i, s in then} - {s for _i, s in now})
    s = f"{days}." + (" Today is not over, so this year reads low until it is." if running else "") + (f" Sold now and not then: {says}." if says else "") + (f" Sold then and not now: {gone:,} store{'' if gone == 1 else 's'}." if gone else "")
    if others:
        s += f" Some of last year's units sold on another promotion: {', '.join(others[:NAMED])}" + (f" and {len(others) - NAMED} more" if len(others) > NAMED else "") + "."
    return s


# ---- the words -----------------------------------------------------------------------------------------------------

NOT_IN_TIME = " %s did not come in time: press Work out again."


def words_of(res: dict, no_year: bool = False, no_uses: bool = False) -> dict:
    """What the summary and the answer say of it (``spf.summary_of``): ``year``, ``new`` and ``used``. ``res``: ``result_of``'s answer; ``no_year``,
    ``no_uses``: what did not come in time."""
    table = res["result_stores"]
    new = sum(1 for r in table if r["units"] > 0 and r["units_last_year"] <= 0)
    year = "" if res["lift_year_words"] in (NONE_THEN, ITSELF, AGAIN) else res["lift_year_words"]
    bare = sum(1 for r in table if r["note"])
    return {"year": year, "new": f" ({new:,} store{'' if new == 1 else 's'} sold none then)" if new else "",
            "used": used_words(res) + (f" No margin at {bare:,} of {len(table):,} stores: a unit sold there has no cost, so Margin reads 0." if bare else "")
            + (NOT_IN_TIME % ("Last year and who used it" if no_year and no_uses else "Last year" if no_year else "Who used it") if no_year or no_uses else "")}


def used_words(res: dict) -> str:
    """Who used it: the customers as a number."""
    sales, people, nameless = res["promo_sales"], res["customers"], res["nameless"]
    if not sales:
        return ""
    s = f" Used on {sales:,} sale{'' if sales == 1 else 's'}"
    if not people:
        return s + ", none with a customer named."
    by = f"by {people:,} customer{'' if people == 1 else 's'}"
    return s + (f": {sales - nameless:,} {by}, {nameless:,} with no customer." if nameless else f" {by}.")

