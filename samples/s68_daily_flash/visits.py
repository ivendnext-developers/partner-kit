"""S68 — *Store visitors*: how many of a store's visitors bought (the pure core: no framework, no network).

One record a store and day, *PP FLS Store Visitors*, holds what a door counter counted: a row for each hour. An outside system
writes it in one call, or a person loads the counter's file with Data Import. The hourly pass reads the till's sales for that
store and day (``sale_rows``) and ``figures`` puts them beside the visitors: how many bought, and the share. ``week_of`` is the
share over seven days: the sales over the visitors, never an average of seven shares.

**Who bought** is counted on the day the visitor was in the store: a sale, and an order on the day it is placed, whatever is
collected or billed later. A return, an order's hand-over, a quotation and the change of an order placed before are no visit of
a buyer (``NOT_BOUGHT``, ``bought_rows``). The flash counts an order when it is billed, which is right for money.
"""

from __future__ import annotations

import datetime

NOT_BOUGHT = ("Delivery", "Quotation")      # a POS Invoice's transaction_mode: an order's hand-over, a quotation
ORDER = "Order"
WEEK = 7
FILLED = ("visitors", "bought", "share", "week_share", "note")
ROW_FILLED = ("bought", "share")
TWICE = "{0} is there twice. Keep one row for each hour."
NO_TILL = "No till sells from this store, so nobody could be counted as buying. Check the store."
NOT_YET = "This day has not come yet."
OTHER = "another count for this day"           # in the note of each of two counts of one store and day (0.10)
COUNTS = "This store has " + OTHER + ". This one was made last, so it counts. An Accounts Manager deletes the wrong one."
LEFT_OUT = "This store has " + OTHER + ", made later, and that one counts. An Accounts Manager deletes the wrong one."
OUTSIDE = "{0} {1} in hours with no count, so {2} left out."


def _text(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def _int(v) -> int:
    try:
        return int(float(v or 0))
    except (TypeError, ValueError):
        return 0


def day_of(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(v or "")[:10])
    except ValueError:
        return None


def hour_words(h: int) -> str:
    return f"{h:02d}:00"


def pct(part: int, whole: int) -> str:
    """*41.2%*, or nothing where there is nobody to divide by. Words, not a number: Desk shows an empty number as 0, and a day
    nobody has read yet is not 0%."""
    return f"{part / whole * 100:.1f}%" if whole > 0 else ""


def site_days(day: datetime.date, offset: int) -> set:
    """The site's own days a store's day falls on; ``offset``: minutes the store's clock is ahead of the site's."""
    start = datetime.datetime.combine(day, datetime.time()) - datetime.timedelta(minutes=offset)
    return {start.date(), (start + datetime.timedelta(minutes=1439)).date()}


def bought_rows(rows: list, orders: set) -> list:
    """The sales of a visitor who bought: a change of an order (its ``before`` is an order) is the same buyer again."""
    return [r for r in rows if not (r.get("mode") == ORDER and _text(r.get("before")) in orders)]


def by_hour(rows: list, tills: dict, offsets: dict) -> dict:
    """``{(store, its day): {hour: sales}}`` on each store's own clock, from the till's sales one by one (``till``, ``day``,
    ``time``). ``offsets``: {the site's day: {store: minutes ahead}}. A time that cannot be read is left out."""
    out: dict = {}
    for r in rows:
        store, day = tills.get(_text(r.get("till"))), day_of(r.get("day"))
        parts = str(r.get("time") or "").split(":")
        try:
            at = datetime.datetime.combine(day, datetime.time(int(parts[0]), int(parts[1])))
        except (TypeError, ValueError, IndexError):
            continue
        if store:
            at += datetime.timedelta(minutes=offsets.get(day, {}).get(store, 0))
            hours = out.setdefault((store, at.date()), {})
            hours[at.hour] = hours.get(at.hour, 0) + 1
    return out


def which_count(recs) -> dict:
    """{the count's name: whether it counts} for the counts of a store and day that has more than one: the one made last (0.10). A count's
    name holds its day as it was typed, so one loaded from a sheet stood beside one the counter's system sent."""
    held: dict = {}
    for r in recs:
        held.setdefault((r["store"], r["at"]), []).append((str(r.get("creation") or ""), r["name"]))
    return {n: n == max(same)[1] for same in held.values() if len(same) > 1 for _, n in same}


def figures(day: datetime.date, today: datetime.date, hours: list, sold: dict, has_till: bool, counts: bool | None = None) -> dict:
    """What the pass fills on one record: ``FILLED`` (less ``week_share``) and ``hours``, its rows as they stand with ``bought``
    and ``share``. ``hours``: the record's rows (``name``, ``hour``, ``visitors``); ``sold``: {hour: sales} of that store and day.

    An hour with no row has no count: its sales are left out of the share, and said. Until a day can be worked out its share is
    empty, never 0%. ``counts``: whether this one counts, where the store has more than one for the day; else None."""
    names = [_int(r.get("hour")) for r in hours]
    twice = sorted({h for h in names if names.count(h) > 1})
    why = LEFT_OUT if counts is False else TWICE.format(hour_words(twice[0])) if twice else NOT_YET if day > today else "" if has_till else NO_TILL
    lines = []
    for r in hours:
        h, visitors = _int(r.get("hour")), _int(r.get("visitors"))
        got = 0 if why else sold.get(h, 0)
        lines.append({"name": r.get("name"), "hour": str(h), "visitors": visitors, "bought": got, "share": "" if why else pct(got, visitors)})
    visitors, bought = sum(x["visitors"] for x in lines), sum(x["bought"] for x in lines)
    share = "" if why else pct(bought, visitors)
    outside = 0 if why else sum(n for h, n in sold.items() if h not in names)
    if outside and day < today:                 # today's next hours are still to be counted
        why = OUTSIDE.format(outside, "sale was" if outside == 1 else "sales were", "it is" if outside == 1 else "they are")
    return {"visitors": visitors, "bought": bought, "share": share, "note": " ".join(x for x in (why, COUNTS if counts else "") if x), "hours": lines}


def week_of(day: datetime.date, days: dict) -> str:
    """The share over the seven days that end on ``day``: *41.2%*, or *41.2% (5 days)* where only five were counted. ``days``:
    {day: (visitors, bought)} of that store's worked-out days. Empty when ``day`` itself is not worked out."""
    if day not in days:
        return ""
    got = [days[d] for d in (day - datetime.timedelta(days=i) for i in range(WEEK)) if d in days]
    share = pct(sum(b for _v, b in got), sum(v for v, _b in got))
    n = len(got)
    return share + (f" ({n} day{'' if n == 1 else 's'})" if share and n < WEEK else "")


def changed(doc: dict, new: dict) -> bool:
    """Would this save change anything a person reads?"""
    if any((_text(doc.get(k)) or doc.get(k) or "") != (new[k] or "") for k in FILLED if k in new):
        return True
    old = {r.get("name"): r for r in doc.get("hours") or []}
    return any((_int(old.get(r["name"], {}).get("bought")), _text(old.get(r["name"], {}).get("share"))) != (r["bought"], r["share"])
               for r in new["hours"])
