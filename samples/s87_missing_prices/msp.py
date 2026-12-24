"""S87 — *Missing prices*: the pure core (no network), shared by the service and its tests.

An item with no usable price on a store's price list rings at 0 at the till. The till itself is asked which items those are
(``item_prices``, 500 a call); this file says which items are worth asking about (``questions``), what its answer means
(``missing``), and why an item has no price (``why``).

A usable price row (``usable``) is a row of the list that is general (no customer, supplier or lot: ``GENERAL`` in every
read), valid today, for one unit (a packing unit of 0 or 1), and in the item's stock unit, in the unit a tap rings (its
*Default Sales Unit of Measure*), or with no unit. Where Selling Settings' *Use prices from Default Price List as fallback*
is ticked, the default list's rows count too.

A line goes only on an answer about that very item: the till gives it a price, it has a usable row at a price of 0 (free),
or it is no longer for sale in any store of the list. Never because its stock went, and never because a run stopped.

The names follow the app's prefix (``use_prefix``): the kit's sample is ``PP MSP``; the App library's app is ``IVENDNEXT MSP``.
"""

from __future__ import annotations

import datetime
import json
import urllib.parse

NIGHT = range(2, 6)                               # the hours of the site's clock in which the night's check may start
LINES_MAX = 500                                   # lines on one price list at a time
PRICES_MAX = 500                                  # the till's item_prices answers 1 to 500 items a call
MOVED_DAYS = 30                                   # a stock record changed in these days counts as held
CHUNK_BYTES = 2600                                # an `in` list stays under this AS SENT: a site refuses a line over 4,094 bytes
STAMP = "%Y-%m-%d %H:%M:%S.%f"

NONE = "No price on this list"                    # short enough to read whole in the list
DATES = "Ended or not started"
UNIT = "Another unit or pack"
LOTS = "Only for some lots"
NOT_CHECKED = "Not finished last night. It goes first tonight."
FULL = "500 are listed. The rest follow at the next night's check, as these are priced."

# every read of a price asks for rows made for everyone: a customer's or a supplier's own price stays on the site
NO_PARTY = [["customer", "is", "not set"], ["supplier", "is", "not set"]]
GENERAL = NO_PARTY + [["batch_no", "is", "not set"]]
ITEM_FIELDS = ["name", "item_group", "stock_uom", "sales_uom", "is_stock_item"]
PRICE_FIELDS = ["name", "item_code", "uom", "packing_unit"]
# an item the till can sell and prices from a list: not a gift card, not priced at the till, not a choice of another item
FOR_SALE = [["disabled", "=", 0], ["is_sales_item", "=", 1], ["has_variants", "=", 0], ["is_fixed_asset", "=", 0],
            ["custom_is_gift_card", "=", 0], ["custom_change_price", "=", 0], ["custom_mpos_option_only", "=", 0]]

PREFIX = "PP MSP"
LINE = CHECK = CHECK_LIST = ""


def use_prefix(prefix: str) -> None:
    """Name every record type from the app's prefix (``PP MSP``, or ``IVENDNEXT MSP``)."""
    global PREFIX, LINE, CHECK, CHECK_LIST
    PREFIX = prefix.strip() or "PP MSP"
    LINE, CHECK, CHECK_LIST = f"{PREFIX} Missing Price", f"{PREFIX} Check", f"{PREFIX} Check List"


use_prefix(PREFIX)


def num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def chunks(codes, most: int | None = None, by_bytes: bool = True) -> list:
    """``codes`` in groups that stay under ``CHUNK_BYTES`` as the address carries them and at most ``most`` each; a POST body
    is cut by count only (``by_bytes`` False). S72's."""
    out, cur, size = [], [], 0
    for c in codes:
        more = len(urllib.parse.quote_plus(json.dumps(c) + ", "))
        if cur and ((by_bytes and size + more > CHUNK_BYTES) or (most and len(cur) >= most)):
            out.append(cur)
            cur, size = [], 0
        cur.append(c)
        size += more
    return out + ([cur] if cur else [])


# ── the price lists and what their tills sell ───────────────────────────────────────────────────────────────────────

def lists_of(profiles: list, rows: list, groups: list) -> dict:
    """``{price list: {"till": its first profile by name, "stores": {store: its item groups, or None for every group}}}`` from
    the profiles that are not disabled and name a price list. ``rows``: the profiles' own item groups (parent, item_group); a
    group brings those under it (the tree's lft/rgt), and a profile that names none sells every group, as the till reads it."""
    place = {g["name"]: (num(g.get("lft")), num(g.get("rgt"))) for g in groups}
    named = {}
    for r in rows:
        if r.get("item_group"):
            named.setdefault(r.get("parent"), set()).add(r["item_group"])
    out = {}
    for p in sorted(profiles, key=lambda p: p["name"]):
        if not p.get("selling_price_list") or not p.get("warehouse"):
            continue
        sells = None
        if p["name"] in named:
            tops = [place[g] for g in named[p["name"]] if g in place]
            sells = named[p["name"]] | {g for g, (lft, rgt) in place.items() if any(a <= lft and rgt <= b for a, b in tops)}
        mine = out.setdefault(p["selling_price_list"], {"till": p["name"], "stores": {}})
        was = mine["stores"].get(p["warehouse"], set())
        mine["stores"][p["warehouse"]] = None if sells is None or was is None else was | sells
    return out


def ranges(stores: dict) -> list:
    """The stores of one list, those that sell the same item groups together: ``[(groups or None, [store, …])]``."""
    same = {}
    for store, sells in stores.items():
        same.setdefault(None if sells is None else frozenset(sells), []).append(store)
    return [(k, sorted(v)) for k, v in sorted(same.items(), key=lambda x: sorted(x[1]))]


def in_range(item: dict, stores: dict) -> bool:
    return any(sells is None or item.get("item_group") in sells for sells in stores.values())


# ── the price rows ──────────────────────────────────────────────────────────────────────────────────────────────────

def usable(row: dict, item: dict) -> bool:
    """One unit of the item can ring this row (a general row, valid today: the read asked for those alone)."""
    return num(row.get("packing_unit")) in (0, 1) and (row.get("uom") or "") in (
        "", item.get("stock_uom") or "", item.get("sales_uom") or "")


def sure(item: dict, rows: dict) -> bool:
    """The rows alone say the till has a price, so there is no need to ask: a usable row in the stock unit or with no unit, and
    no row by the pack beside it (the till's pricer stops at one that a single unit does not fit). ``rows``: {item code: its
    general rows valid today}."""
    mine = rows.get(item["name"]) or []
    return (any(usable(r, item) and (r.get("uom") or "") in ("", item.get("stock_uom") or "") for r in mine)
            and not any(num(r.get("packing_unit")) > 1 for r in mine))


def priced_by_rows(item: dict, rows: dict) -> bool:
    """A usable row: what decides where the till answered for another price list."""
    return any(usable(r, item) for r in rows.get(item["name"]) or [])


def by_item(rows: list) -> dict:
    out = {}
    for r in rows:
        out.setdefault(r.get("item_code"), []).append(r)
    return out


def questions(items: dict, rows: dict, stores: dict, moved: set, held: dict, listed) -> list:
    """The items to ask the till about, in order: those listed already, whatever their stock and rows; then those the rows do
    not already price, at the most stores first, then the most on hand. ``items``: the items for sale by code; ``moved``: the
    stock items with a balance, an order or a movement at a store of this list that sells them; ``held``: {item: (stores,
    on hand)}. An item that keeps no stock is always a question."""
    first = [c for c in sorted(listed) if c in items and in_range(items[c], stores)]
    skip = set(first)
    rest = [c for c, i in items.items() if c not in skip and (c in moved if num(i.get("is_stock_item")) else True)
            and in_range(i, stores) and not sure(i, rows)]
    return first + sorted(rest, key=lambda c: (*(-n for n in stock_of(items[c], stores, held)), c))


def stock_of(item: dict, stores: dict, held: dict) -> tuple:
    """(stores, on hand) of one item on this list. For one that keeps no stock: the stores whose tills sell its group, and 0."""
    if num(item.get("is_stock_item")):
        return held.get(item["name"], (0, 0.0))
    return sum(sells is None or item.get("item_group") in sells for sells in stores.values()), 0.0


def missing(item: dict, answer, free: set, here: bool, rows: dict) -> bool | None:
    """True: the item has no price on this list. False: it has one. None: not said. ``answer``: what the till gave (None: left
    out). ``here``: the till answered for this list; else the rows decide, since it spoke of its walk-in customer's list.
    ``free``: the items with a usable row at a price of 0."""
    if answer is None:
        return None
    if not here:
        return not priced_by_rows(item, rows)
    return not num(answer) and item["name"] not in free


def why(rows: list, today: str) -> str:
    """Why an item has no price, from its rows of the list made for no customer and no supplier. The first that
    fits: a row valid today (so it is for another unit or quantity) · a lot's row valid today · a row not valid today · none."""
    now = [r for r in rows if valid(r, today)]
    if any(not r.get("batch_no") for r in now):
        return UNIT
    if now:
        return LOTS
    return DATES if any(not r.get("batch_no") for r in rows) else NONE


def valid(row: dict, today: str) -> bool:
    """A blank date is no limit."""
    a, b = str(row.get("valid_from") or "")[:10], str(row.get("valid_upto") or "")[:10]
    return (not a or a <= today) and (not b or b >= today)


def link(item: dict, price_list: str, rows: list) -> str:
    """The address that opens a new Item Price in iVendNext Desk with the item, a unit and the list filled in. The unit is the one
    whose price clears the line: the stock unit, or, where that has its price already (``rows``: the item's general rows valid
    today) and a row by the pack hides it, the unit a tap rings."""
    stock = item.get("stock_uom") or ""
    priced = any(usable(r, item) and (r.get("uom") or "") in ("", stock) for r in rows)
    return "/app/item-price/new?" + urllib.parse.urlencode(
        {"item_code": item["name"], "uom": (item.get("sales_uom") if priced else "") or stock, "price_list": price_list},
        quote_via=urllib.parse.quote)


# ── when ────────────────────────────────────────────────────────────────────────────────────────────────────────────

def night_due(now: datetime.datetime, last: str) -> bool:
    """The night's check starts at the first call between 02:00 and 06:00 on the site's clock with none made today."""
    return now.hour in NIGHT and str(last or "")[:10] != now.date().isoformat()


def in_turn(lists, last: list) -> list:
    """The price lists in the order they are checked: those the last check did not reach first. ``last``: its rows."""
    late = {r.get("price_list") for r in last if r.get("note") == NOT_CHECKED}
    return sorted(lists, key=lambda x: (x not in late, x))
