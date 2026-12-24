"""S86 — *Compare items*: the pure core (no network), shared by the service and its tests.

The details a retailer types on an item, one a line, and how a variant takes its template's; the units on hand; which
alternatives open beside the item scanned, and in which order."""

from __future__ import annotations

import re
import unicodedata

PREFIX = "PP CMP"
SHOWN_MAX = 3                      # columns on the page
SCAN_MAX = 140                     # an item's code may be this long
WORDS_MAX = 8
YES = "Yes"
AFTER_NAME = re.compile("[:\uff1a\t]")      # a colon, a full-width one, or the tab between two cells pasted from a sheet


def use_prefix(prefix: str) -> None:
    """Name the app's own field and role from its prefix (``PP CMP``, or ``IVENDNEXT CMP``)."""
    global PREFIX, APP_ID, DETAILS
    PREFIX = prefix.strip() or "PP CMP"
    APP_ID = PREFIX.lower().replace(" ", "_")
    DETAILS = f"{APP_ID}_details"


use_prefix(PREFIX)


def num(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def typed(value) -> str | None:
    """What was scanned or typed in the page's box; None when it is nothing usable."""
    s = value.strip() if isinstance(value, str) else ""
    return s if 0 < len(s) <= SCAN_MAX and not any(unicodedata.category(c) == "Cc" for c in s) else None


def words(text: str) -> list[str]:
    """The words a name must hold, each of them, in any order."""
    return list(dict.fromkeys(text.split()))[:WORDS_MAX]


def key(name) -> str:
    """Two names are one row whatever their capitals and spaces: *Screen size*, *screen  Size*."""
    return "".join(str(name or "").split()).casefold()


def details(text) -> list[tuple[str, str]]:
    """The lines a retailer typed, as (name, value): the name stands before the first colon (or the tab
    of two pasted cells). A line with no value is
    left out (a supplier's sheet has gaps); a line with no colon reads *Yes*; one name typed twice has both values."""
    out: dict[str, tuple[str, list[str]]] = {}
    for line in str(text or "").splitlines():
        name, *rest = (" ".join(p.split()) for p in AFTER_NAME.split(line, maxsplit=1))
        value = rest[0] if rest else YES
        if not name or not value:
            continue
        values = out.setdefault(key(name), (name, []))[1]
        if value not in values:
            values.append(value)
    return [(name, ", ".join(values)) for name, values in out.values()]


def details_of(own, template, attributes: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """An item's details: its template's lines, each replaced by the item's own line of that name, then the item's others.
    A line named as one of the variant's attributes (*Storage*) is left out: the attribute is shown."""
    mine = {key(n): (n, v) for n, v in details(own)}
    shown = {key(n) for n, _ in attributes}
    rows = [mine.pop(key(n), (n, v)) for n, v in details(template)] + list(mine.values())
    return [(n, v) for n, v in rows if key(n) not in shown]


def warranty(value) -> int:
    """The item's *Warranty Period (in days)*, a text box: a whole number above 0, else 0 (*1 year* is none)."""
    s = str(value or "").strip()
    return int(s) if s.isascii() and s.isdigit() and len(s) <= 6 else 0


def unit_of(item: dict, table=None) -> str:
    """The unit a tap on the item rings at the till: its Default Sales UoM when the item's own unit table (``table``, the
    units in it) has it, else its stock unit, as a weighed or a serial-numbered item and a set always is."""
    stock, sales = item.get("stock_uom") or "", (item.get("sales_uom") or "").strip()
    whole = int(item.get("has_serial_no") or 0) or int(item.get("custom_is_weighted_item") or 0) or not int(item.get("is_stock_item") or 0)
    return stock if whole or not sales or (table is not None and sales not in table) else sales


def on_hand(actual, sold, reserved) -> float:
    """The till's own figure: the shelf, less what the tills sold and the site has not yet booked, less what orders hold."""
    return max(0.0, round(num(actual) - num(sold) - num(reserved), 3))


def linked(item: str, own: list[dict], back: list[dict], of_template: list[dict]) -> dict[str, float]:
    """{alternative: match factor} of an item: the rows that start from it and the two-way rows that lead back to it, the
    higher factor where both do; with none of its own, the rows its template starts."""
    out: dict[str, float] = {}
    pairs = [(r.get("alternative_item_code"), r) for r in own] + [(r.get("item_code"), r) for r in back]
    for code, r in pairs or [(r.get("alternative_item_code"), r) for r in of_template]:
        if isinstance(code, str) and code and code != item:
            out[code] = max(out.get(code, 0.0), num(r.get("custom_match_factor")))
    return out


def closest(factors: dict[str, float], units: dict[str, float]) -> list[str]:
    """The alternatives in the till's order: the higher match factor, then more units here, then the code."""
    return sorted(factors, key=lambda c: (-factors[c], -units.get(c, 0.0), c))
