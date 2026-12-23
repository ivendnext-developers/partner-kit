"""S72 — the shelf price check: the pure core (no network), shared by the service, its page's tests and the bench.

Staff walk an aisle, scan each shelf label and see the price the till charges for it before promotions. One tap says the
label is right; if it is wrong, they type what it says. **Done** gives the round's pass rate and one label list to print.

  - A **round** (``ROUND``) is one person's walk at one store. It starts at its first check and ends at **Done**, or two
    hours after its last check reached iVendNext (``ROUND_ENDS_S``), when the hourly pass ends it the same way.
  - A **check** (``CHECK``) is one label looked at. Every scan is one label: the same item on two shelves is two labels, and
    one of them may be wrong. A slip is put right with **Take back** on that check, never by scanning again.
  - **What the rate counts** (``tally``): right ÷ (right + wrong). A missing label, a promotion's or markdown's tag, and a
    label whose price at the till is not known for certain are counted beside the rate, never in it. It is the rate of the
    labels they chose to check, not of the store. A wrong label stays counted after it is printed again.
  - **The list** (``wanted``, ``to_print``) holds the wrong and missing labels that stand, at the till's price at Done.
    ⛔ It leaves *Price changes up to* blank: the hourly pass starts each store's next list where that field ends, so a
    round's list that filled it would hide every price changed before it.
"""

from __future__ import annotations

import datetime
import re

import slp

RIGHT, WRONG, MISSING, TAG, UNKNOWN = "Right", "Wrong", "No label", "Promotion or markdown tag", "Not compared"
ANSWERS = (RIGHT, WRONG, MISSING, TAG, UNKNOWN)
PRICE_RE = re.compile(r"^\s*(\d{1,9}([.,]\d{1,4})?)\s*$")
SCAN_MAX = 140                       # as long as an item's code may be
WARN_LOW, WARN_HIGH = 0.5, 2.0       # the page asks once when the label is under half or over double the till's price
LATE_DAYS = 7                        # a check stamped up to this many days ago keeps its own time; older: now
ROUND_ENDS_S = 2 * 3600              # the pass ends a round this long after its last check arrived
NAMED = 8                            # items named in a round's note
# the coins of a currency: two decimals, but for these (ISO 4217)
WHOLE = set("BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX VND VUV XAF XOF XPF".split())
THREE = set("BHD IQD JOD KWD LYD OMR TND".split())
NO_PRICE = "No price at the till: tell the pricing team."
CANNOT_TELL = "iVendNext cannot give this app the till's price for this unit. To check it, scan it at a till."
NO_FORMAT = ("No label list was made: this store has no label format. Ask whoever looks after iVendNext to set Shelf label "
             "format on the store.")

ROUND = CHECK = LIST_FIELD = ""
FIGURES = ("compared", "right_labels", "wrong_labels", "charged_more", "charged_less", "no_label", "tags", "not_compared",
           "right_pct", "charged_more_pct")


def use_prefix(prefix: str) -> None:
    """The names of ``slp`` and this module's, from the app's prefix (``PP SLP``, or ``IVENDNEXT SLP``)."""
    global ROUND, CHECK, LIST_FIELD
    slp.use_prefix(prefix)
    ROUND, CHECK, LIST_FIELD = f"{slp.PREFIX} Shelf check", f"{slp.PREFIX} Shelf check item", f"{slp.APP_ID}_shelf_check"


use_prefix(slp.PREFIX)


class Refusal(Exception):
    """A check the service will not keep, in words the person reads."""


def num(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def decimals(currency) -> int:
    return 0 if currency in WHOLE else 3 if currency in THREE else 2


def typed_price(value) -> float:
    """The price a person typed from a label (``19.99`` or ``19,99``); refused when it is not a price."""
    m = PRICE_RE.match(value) if isinstance(value, str) else None
    p = float(m.group(1).replace(",", ".")) if m else 0.0
    if not p > 0:
        raise Refusal("Type the price on the label, for example 19.99.")
    return p


def scan_text(value) -> str:
    s = value.strip() if isinstance(value, str) else ""
    return s if len(s) <= SCAN_MAX and s.isprintable() else ""


def checked_at(stamp, now: datetime.datetime) -> datetime.datetime:
    """When the check was made, on the site's clock (``now``'s zone). The page sends UTC (``…Z``). Taken when it is a real
    time up to ``LATE_DAYS`` ago and not ahead of the site's clock; else the site's now."""
    here = now.replace(tzinfo=None)
    try:
        t = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(now.tzinfo).replace(tzinfo=None)
    except (AttributeError, ValueError):
        return here
    return min(t, here) if t >= here - datetime.timedelta(days=LATE_DAYS) else here


def same(a, b, currency) -> bool:
    """Two prices are one, to the currency's smallest coin."""
    d = decimals(currency)
    return round(num(a) + 1e-9, d) == round(num(b) + 1e-9, d)


def judge(answer: str, till: float | None, label: float, currency) -> dict:
    """What a check says: its answer as counted, both prices and the till's price less the label's. ``till`` None: the till's
    price is not known, so nothing is compared, whatever was tapped, but a missing label and a promotion's tag stay so."""
    out = {"answer": answer, "till_price": till or 0, "label_price": 0, "difference": 0}
    if answer in (MISSING, TAG):
        return out
    if not till:
        return dict(out, answer=UNKNOWN, label_price=label if answer == WRONG else 0)
    if answer == RIGHT:
        return dict(out, label_price=till)
    if answer == WRONG:
        if same(till, label, currency):                      # what they typed is what the till charges
            return dict(out, answer=RIGHT, label_price=label)
        return dict(out, label_price=label, difference=round(till - label, 4))
    return dict(out, answer=UNKNOWN)


def standing(checks: list) -> list:
    return [c for c in checks if not int(c.get("taken_back") or 0)]


def tally(checks: list) -> dict:
    """The round's figures, from the checks that stand."""
    mine = standing(checks)
    n = {a: sum(c.get("answer") == a for c in mine) for a in ANSWERS}
    more = sum(c.get("answer") == WRONG and num(c.get("difference")) > 0 for c in mine)
    compared = n[RIGHT] + n[WRONG]
    pct = lambda x: round(100 * x / compared, 1) if compared else 0    # noqa: E731
    return {"compared": compared, "right_labels": n[RIGHT], "wrong_labels": n[WRONG], "charged_more": more,
            "charged_less": n[WRONG] - more, "no_label": n[MISSING], "tags": n[TAG], "not_compared": n[UNKNOWN],
            "right_pct": pct(n[RIGHT]), "charged_more_pct": pct(more)}


def wanted(checks: list) -> dict:
    """{(item, unit): the prices typed from its wrong labels, None for a missing one}: one entry for each label that stands
    to be printed. The same item wrong on the shelf and at the aisle's end is two labels."""
    out: dict = {}
    for c in standing(checks):
        if c.get("item") and c.get("answer") in (WRONG, MISSING):
            out.setdefault((c["item"], c.get("unit") or ""), []).append(c.get("label_price") if c["answer"] == WRONG else None)
    return out


def to_print(want: dict, prices: dict, held: dict, currency) -> tuple[dict, dict]:
    """(what the round's new list holds, (item, unit) to (price, quantity); the labels it cannot print, (item, unit) to
    why). ``prices``: (item, unit) to the till's price now, 0 for none, None where the app cannot tell. ``held``: what the
    round's earlier lists already hold, by quantity, so Done twice prints a label once. A label whose typed price is the
    till's by now is left out."""
    rows, left = {}, {}
    for pair, typed in want.items():
        price = prices.get(pair)
        if not price:
            left[pair] = CANNOT_TELL if price is None else NO_PRICE
            continue
        n = sum(t is None or not same(t, price, currency) for t in typed) - held.get(pair, 0)
        if n > 0:
            rows[pair] = (price, n)
    return rows, left


def note_of(left: dict, names: dict, no_format: bool) -> str:
    """What the round's own note says of the labels no list holds."""
    out = [NO_FORMAT] if no_format else []
    for why, words in ((NO_PRICE, "No price at the till, tell the pricing team: "), (CANNOT_TELL, "Print at a till: ")):
        mine = [f"{names.get(c) or c} ({u})" for (c, u), w in sorted(left.items()) if w == why]
        if mine:
            out.append(words + ", ".join(mine[:NAMED]) + (f" and {len(mine) - NAMED} more" if len(mine) > NAMED else "") + ".")
    return " ".join(out)


def round_list(store: dict, rows: list, name: str) -> dict:
    """The round's label list. ⛔ *Price changes up to* stays blank (the module's words say why)."""
    return {"format": store["format"], "warehouse": store["name"], "source": "None", LIST_FIELD: name, slp.ROWS: rows}
