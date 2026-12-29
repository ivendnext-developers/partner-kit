"""S99 — the figures of *Supplier lead times*, worked out from a chain's own orders and receipts. No network, no clock: ``service/app.py`` reads the site and calls this.

THE FIGURE, in the buyer's words. Each line is one test.

  * A delivery took the days from its order's date to its receipt's date.
  * An order is counted once. Goods that came in parts, or at several stores on different days, took the middle of those days, rounded up.
  * Goods received on the day they were ordered, or before it, are paperwork: they are left out.
  * An order whose goods all came by the day the buyer asked for, though later than the lead time on record, was asked for later: it counts as the record.
  * TOO SHORT: the middle of three orders or more is over the record by more than a fifth. With one or two orders of the item, the supplier's other goods must say it
    too (three orders or more in all), and the smaller of the two middles is proposed.
  * TOO LONG: six orders or more, and even the slowest delivery came sooner than the record by more than a fifth. That slowest delivery's days are proposed, because a
    lead time cut too far empties a shelf. None is proposed while an order of the item still owes goods after its day: what has not come is in none of these days (``service/app.py``).
  * An item with no lead time typed is measured against the usual one, and is never proposed a shorter one.
  * The buyer's answer stands: a figure they kept, or typed themselves, is proposed again only once the deliveries have moved by more than a fifth from what they answered.

A supplier's own line (``Summary``) counts the same orders over all its goods.
"""

from __future__ import annotations

import datetime
import math
from collections import Counter, defaultdict
from statistics import median
from typing import NamedTuple

DAYS = 90                            # how far back receipts are read
ENOUGH, SURE = 3, 6                  # orders that call a lead time too short; and too long
USUAL = 7                            # the lead time iVendNext's levels use for an item that has none
SHOWN = 20                           # deliveries listed on a supplier
TOOK = 140                           # the most *Took* holds

PREFIX = SUPPLIER = CHANGE = DELIVERY = ""


def use_prefix(prefix: str) -> None:
    """The names of the app's record types on this site."""
    global PREFIX, SUPPLIER, CHANGE, DELIVERY
    PREFIX, SUPPLIER, CHANGE, DELIVERY = prefix, f"{prefix} Supplier Lead Time", f"{prefix} Lead Time To Correct", f"{prefix} Supplier Delivery"


use_prefix("PP SLT")

# a supplier's state
AS, SLOWER, QUICKER, FEW = "As on record", "Slower than on record", "Quicker than on record", "Too few orders"
# an item's: the first three still wait for something (they begin with To, so the list, sorted by state, has them first), the others are answered
DECIDE, TO_SAVE, NOT_SAVED, SAVED, CHANGED, KEPT = "To decide", "To save", "To put right", "Saved", "Changed since", "Kept"
OPEN = (DECIDE, NOT_SAVED, TO_SAVE)


class Came(NamedTuple):
    """One line of a receipt, beside the order it fills."""
    supplier: str
    order: str
    days: int                        # from the order's date to the receipt's
    on_time: bool                    # by the day the buyer asked for


class Proposal(NamedTuple):
    days: int
    supplier: str
    why: str


class Summary(NamedTuple):
    took: str
    state: str
    takes: str = ""                  # the middle, in days: what stands beside the record in the list


def many(n: int, what: str) -> str:
    return f"{n:,} {what}" if n == 1 else f"{n:,} {what}s"


def longer(days, record) -> bool:
    """By more than a fifth of the record. In whole numbers, so that 12 days against 10 is never over it by a rounding."""
    return days * 5 > record * 6


def sooner(days, record) -> bool:
    return days * 6 < record * 5


def stands(proposed: int, answered: int) -> bool:
    """The buyer's answer to ``answered`` still holds for ``proposed``."""
    return abs(proposed - answered) * 5 <= answered


def orders(came, record: int) -> dict:
    """{an order: (the days it took, whether it was only asked for later than the record)}."""
    parts = defaultdict(set)         # each day it came, once for what was on time and once for what was late
    for c in came:
        if c.days > 0:
            parts[c.order].add((c.days, c.on_time))
    return {o: (math.ceil(median(d for d, _ in days)), all(on_time and d > record for d, on_time in days)) for o, days in parts.items()}


def middle(took: dict, record: int) -> float:
    return median(record if later else days for days, later in took.values())


def in_words(took: dict, record: int | None = None) -> str:
    """How long these orders took, as the buyer can count them on the receipts. ``record``: say what the orders asked for later count as."""
    days = sorted(d for d, later in took.values() if not later)
    later = len(took) - len(days)
    if not days:
        return f"{many(later, 'order')} came by the later day you asked for"
    span = many(days[0], "day") if days[0] == days[-1] else f"{days[0]} to {days[-1]} days"
    half = "" if days[0] == days[-1] or len(days) < ENOUGH else f", half of them {math.ceil(median(days))} or more"
    more = f"; {later} more came by the later day you asked for" + (f" and {'counts' if later == 1 else 'count'} as {record}" if record else "") if later else ""
    return f"{many(len(days), 'order')} took {span}{half}{more}"


def proposal(record: int, came, all_goods, names=None) -> Proposal | None:
    """What an item's lead time should be, and why; None where the record stands. ``came``: the item's own deliveries. ``all_goods``: a supplier's ``orders`` over all
    its goods, for a record. ``names``: {supplier: the name people know}. The reason does not name the supplier: it stands beside it."""
    name = lambda who: (names or {}).get(who) or who                                                # noqa: E731
    by = {who: took for who in {c.supplier for c in came} if (took := orders((c for c in came if c.supplier == who), record))}
    if not by:
        return None
    # the supplier who brings it most often; the slower of two who bring it as often
    who = max(by, key=lambda w: (len(by[w]), middle(by[w], record), name(w)))
    days, others = middle(by[who], record), None
    if len(by[who]) < ENOUGH:
        others = all_goods(who, record)
        if len(others) < ENOUGH:
            return None
        days = min(days, middle(others, record))
    if longer(days, record):
        why = f"{in_words(by[who], record)}." + (f" All its goods: {in_words(others, record)}." if others else "")
        return Proposal(math.ceil(days), who, why)
    slowest, count = max(c.days for c in came), sum(len(took) for took in by.values())
    if count < SURE or not sooner(slowest, record):
        return None
    everyone = {(w, o): x for w, took in by.items() for o, x in took.items()}
    more = f", {many(len(by) - 1, 'other supplier')} included" if len(by) > 1 else ""
    return Proposal(slowest, who, f"{in_words(everyone)}{more}. No delivery took longer than {many(slowest, 'day')}.")


def summary(came, record: int, back: int = 0) -> Summary:
    """A supplier's line: what its orders took over all its goods, and what that says of the record most of its items hold. ``back``: how many
    of its items would be proposed a shorter lead time but for an overdue order; said where the field has room for it."""
    s = _summary(came, record)
    more = f"; {many(back, 'shorter lead time')} {'waits' if back == 1 else 'wait'}: an order is overdue"
    return s._replace(took=s.took + more) if back and len(s.took + more) <= TOOK else s


def _summary(came, record: int) -> Summary:
    took = orders(came, record)
    if not took:
        return Summary("Received the day it was ordered: not counted" if came else f"No delivery in the last {DAYS} days", FEW)
    words = in_words(took, record)
    if len(took) < ENOUGH:
        return Summary(words, FEW, str(math.ceil(middle(took, record))))
    takes = str(math.ceil(middle(took, record)))
    if longer(middle(took, record), record):
        return Summary(words, SLOWER, takes)
    quick = len(took) >= SURE and sooner(max(c.days for c in came), record)
    return Summary(words, QUICKER if quick else AS, takes)


def how(received, late, short) -> str:
    """What became of one delivery, in the words the supplier's two counts have."""
    return "Never came" if not received else ", ".join(w for w, on in (("late", late), ("short", short)) if on).capitalize() or "On time"


def most(records) -> int:
    """The lead time most items hold; the longer of two that as many hold."""
    count = Counter(records)
    return max(count, key=lambda r: (count[r], r)) if count else 0


# ── an item's record, from one night to the next ─────────────────────────────────────────────────────────────────────

ANSWERED = (SAVED, CHANGED, KEPT)
TYPED = "Somebody typed another lead time on the item, and it stands. To use the proposed one after all, press the button on this item alone."
STYLE_BACK = " Its style was saved since, which put the style's own lead time back on it: set the same on the style to keep it."


def again(p: Proposal, typed: int, more: str = "") -> dict:
    """A figure to decide, asked for the first time or once more."""
    return {"supplier": p.supplier, "on_record": typed, "proposed": p.days, "why": p.why + more, "keep": 0, "state": DECIDE, "note": "", "saved_by": "", "saved_on": None}


def settle(row: dict | None, typed: int | None, p: Proposal | None, today: str, style: int | None = None) -> dict | None:
    """What an item's record should say now: {} where it stands, None where there should be none, else the fields to write. ``typed``: the lead time on the item (None: no
    such item any more). ``style``: the lead time its style puts on it at each save, where the site copies it."""
    if row is None:
        return again(p, typed) if p else None
    if typed is None:
        return None
    if row["state"] == TO_SAVE:
        return {}                                    # its save comes first
    answered, state, keep = row["proposed"], row["state"], bool(row.get("keep"))
    here = {} if row["on_record"] == typed else {"on_record": typed}
    if state in (DECIDE, NOT_SAVED) and keep:
        state = KEPT
    elif state == KEPT and not keep:
        state = DECIDE
    if state == SAVED:
        if typed == answered:
            if p:
                return again(p, typed)               # the deliveries have moved since it was saved
            return None if str(row.get("saved_on") or today)[:10] < days_before(today, DAYS) else {}
        if style is not None and typed == style:
            return again(p, typed, STYLE_BACK) if p else None
        state = CHANGED
    elif state in (DECIDE, NOT_SAVED, CHANGED) and typed == answered:
        return None                                  # somebody typed the very figure: nothing is left to correct
    elif state in (DECIDE, NOT_SAVED) and typed != row["on_record"]:
        state = CHANGED
    if state in (CHANGED, KEPT):
        if p and not stands(p.days, answered):
            return again(p, typed)
        return {**here, **({} if state == row["state"] else {"state": state, "note": TYPED if state == CHANGED else ""})}
    if not p:
        return None
    if (p.days, p.supplier, p.why) != (answered, row.get("supplier"), str(row.get("why") or "").removesuffix(STYLE_BACK)):
        return again(p, typed)
    return {} if state == row["state"] else {"state": state}


def days_before(day: str, n: int) -> str:
    return (datetime.date.fromisoformat(day) - datetime.timedelta(days=n)).isoformat()


# ── what a press says ────────────────────────────────────────────────────────────────────────────────────────────────

BODY = 280                           # the most a Desk message holds


class Tally:
    """What became of the items of one press, or of one pass."""

    def __init__(self):
        self.saved = self.stood = self.kept = self.later = 0
        self.changed: list = []      # names of the items left as somebody typed them
        self.refused: list = []      # names of the items the site did not save
        self.styles: list = []       # styles whose next save puts their own figure back

    def message(self) -> dict:
        """The title, the sentences that fit, the most needed first, and the level."""
        done = self.saved + self.stood + self.later
        said = []
        if self.saved or self.later:
            first = f"Saved on {many(self.saved, 'item')}" if self.saved else ""
            rest = (f"the other {self.later:,} {'is' if self.later == 1 else 'are'} saved within five minutes" if first
                    else f"{many(self.later, 'item')} {'is' if self.later == 1 else 'are'} saved within five minutes") if self.later else ""
            said.append("; ".join(x for x in (first, rest) if x) + ".")
        if self.refused:
            said.append(f"Not saved (open to read why): {named(self.refused)}.")
        if self.changed:
            said.append(f"Left (another typed since): {named(self.changed)}.")
        if self.styles:
            said.append(f"Set it on the style too: {named(self.styles)}.")
        if self.stood:
            said.append(f"{self.stood:,} stood there already.")
        if self.kept:
            said.append(f"{self.kept:,} passed over: you keep your figure.")
        body = ""
        for s in said or ["No item here waits for a lead time."]:
            if len(body) + len(s) + 1 <= BODY:
                body = f"{body} {s}".strip()
        level = "warning" if self.refused or self.changed else "success" if done else "info"
        title = "Lead times saved" if self.saved or self.stood else "Lead times are being saved" if done else "No lead time saved"
        return {"title": title, "body": body, "level": level}


def named(names, most: int = 1) -> str:
    names = sorted(set(names))
    short = ", ".join(n if len(n) <= 28 else n[:27].rstrip() + "…" for n in names[:most])
    return short + (f" and {len(names) - most:,} more" if len(names) > most else "")
