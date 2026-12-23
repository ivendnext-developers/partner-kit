"""S82 — *Cycle count planner*: the pure core (no network), shared by the service and its tests.

Each store that names its counters gets one weekly *Count list* at most: negative stock first (at most half the list, the
longest since asked first), then the items with the highest *stock value x weeks since last asked or counted*. A person
releases the list; the service then makes one count request (a draft Stock Reconciliation) that iVendNext Handheld shows
to the store's counters. A request is never a count: every line has a rate of 0 written out, which iVendNext refuses at
submit for everybody. So an item iVendNext would take at no rate (tracked by serial or batch, or provided by a customer)
is never sent.

The names follow the app's prefix (``use_prefix``): the kit's sample is ``PP CCP``; the App library's app is
``IVENDNEXT CCP``, and its fields on the retailer's Warehouse and Stock Reconciliation start with the app's id.
"""

from __future__ import annotations

import datetime

ITEMS_A_WEEK = 25                  # a store that leaves *Items to count a week* blank
WEEKS_MAX = 26                     # an item never asked or counted weighs as one left this long
REST_DAYS = 14                     # an item asked or counted this lately is not proposed again for its value
REQUEST_DAYS = 7                   # a request stays on the Handheld this long, and counts dated in it are its results
RESULT_DAYS = 15                   # a list's results are read again until this long after it was sent (a held count posts late)
LISTS_HOUR = 2                     # the nightly work runs at this hour on the site's own clock, and again the hour after
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
NEGATIVE, VALUE = "Negative stock", "Stock value"
POSTED, NOT_POSTED, NOT_SENT = "Difference posted", "No difference posted", "Not sent"
NO_COUNTER = "Nobody is named to count at this store. An Item Manager fills in Counts go to, on the store (Warehouse)."
NOTHING_LEFT = "None of these items can be counted from a list. Delete this list, and make another if you need one."
RELEASED_MARK = "Released"

PREFIX = "PP CCP"
LIST = LINE = COUNTER = PLANNER = INTEGRATION = APP_ID = ""
PROPOSED = RELEASED = ""


def use_prefix(prefix: str) -> None:
    """Every name from the app's prefix: PP CCP (the kit's sample) or IVENDNEXT CCP (the App library's app)."""
    global PREFIX, LIST, LINE, COUNTER, PLANNER, INTEGRATION, APP_ID, PROPOSED, RELEASED
    PREFIX = prefix.strip().upper()
    LIST, LINE, COUNTER = f"{PREFIX} Count List", f"{PREFIX} Count List Item", f"{PREFIX} Counter"
    PLANNER, INTEGRATION = f"{PREFIX} Planner", f"{PREFIX} Integration"
    APP_ID = PREFIX.lower().replace(" ", "_")
    PROPOSED, RELEASED = f"{PREFIX} Proposed", f"{PREFIX} Released"


use_prefix(PREFIX)


def field(name: str) -> str:
    """The app's field on a record it does not own (Warehouse, Stock Reconciliation): its id first."""
    return f"{APP_ID}_{name}"


def num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def day(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(v or "")[:10])
    except ValueError:
        return None


def moment(v) -> datetime.datetime | None:
    try:
        return datetime.datetime.fromisoformat(str(v or "")[:19])
    except ValueError:
        return None


def week_start(today: datetime.date, first_day: str) -> datetime.date:
    """The week's first day, by the site's *First Day of the Week* (Sunday when never set)."""
    first = DAYS.index(first_day) if first_day in DAYS else 6
    return today - datetime.timedelta(days=(today.weekday() - first) % 7)


def size(v) -> int:
    """*Items to count a week*; blank is 25."""
    return int(num(v)) if num(v) >= 1 else ITEMS_A_WEEK


def not_countable(item: dict, today: datetime.date) -> str:
    """Why an item can't go on a request, or "". ``item`` holds the flags, from its stock record's link or from the item."""
    if num(item.get("has_serial_no")) or num(item.get("has_batch_no")):
        return "tracked by serial or batch"
    if num(item.get("disabled")):
        return "disabled"
    end = day(item.get("end_of_life"))
    if end and end <= today:
        return "past its end of life"
    if num(item.get("is_customer_provided_item")):
        return "provided by a customer"
    if "is_stock_item" in item and (not num(item.get("is_stock_item")) or num(item.get("has_variants"))):
        return "not a stock item"
    return ""


def latest(*dates) -> datetime.date | None:
    return max((d for d in dates if d), default=None)


def propose(negative: list, valued: list, last: dict, many: int, today: datetime.date) -> list:
    """The list's lines. ``negative`` and ``valued``: the store's stock rows ({item, qty, value}) that can be counted;
    ``last``: {item: the day it was last asked or counted}. Negative stock takes at most half (rounded up)."""
    def line(r, why):
        on = last.get(r["item"])
        return {"item": r["item"], "why": why, "stock_value": round(num(r.get("value")), 2),
                "last_asked": on.isoformat() if on else None}

    low = sorted(negative, key=lambda r: (last.get(r["item"]) or datetime.date.min, num(r.get("qty")), r["item"]))
    out = [line(r, NEGATIVE) for r in low[:(many + 1) // 2]]
    taken = {r["item"] for r in negative}

    def score(r):
        on = last.get(r["item"])
        return num(r.get("value")) * (min(WEEKS_MAX, (today - on).days / 7) if on else WEEKS_MAX)
    rest = [r for r in valued if r["item"] not in taken and num(r.get("value")) > 0
            and not (last.get(r["item"]) and (today - last[r["item"]]).days < REST_DAYS)]
    rest.sort(key=lambda r: (-score(r), -num(r.get("value")), r["item"]))
    return out + [line(r, VALUE) for r in rest[:many - len(out)]]


def request_lines(items: list, store: str) -> list:
    """The request's lines, in item group then name order. The quantity is a placeholder that differs from the balance,
    and the rate is 0, written out: iVendNext keeps such a line, and refuses it at submit."""
    items = sorted(items, key=lambda i: (str(i.get("item_group") or ""), str(i.get("item_name") or ""), i["item"]))
    return [{"item_code": i["item"], "warehouse": store, "qty": 2 if num(i.get("qty")) == 1 else 1, "valuation_rate": 0}
            for i in items]


def units(v: float) -> str:
    """A difference as a person reads it: -3, +2.5 (text, so a line nobody counted is blank and never reads 0)."""
    return f"{v:+.3f}".rstrip("0").rstrip(".")


def results(lines: list, counts: list, cleared: bool) -> tuple[list, int]:
    """(the lines with their results, how many have a difference). ``counts``: the submitted counts' rows of the store,
    dated in the list's week ({item, qty, was}). ``cleared``: the request is no longer on the Handheld."""
    moved = {}
    for c in counts:
        diff = num(c.get("qty")) - num(c.get("was"))
        if abs(diff) > 1e-9:
            moved[c["item"]] = moved.get(c["item"], 0.0) + diff
    out, found = [], set()
    for ln in lines:
        ln = dict(ln)
        if not str(ln.get("result") or "").startswith(NOT_SENT):
            if abs(moved.get(ln["item"], 0.0)) > 1e-9:            # a count put right by the next one is no difference
                ln["result"], ln["difference"] = POSTED, units(moved[ln["item"]])
                found.add(ln["item"])
            else:
                ln["result"], ln["difference"] = (NOT_POSTED if cleared else ""), ""
        out.append(ln)
    return out, len(found)
