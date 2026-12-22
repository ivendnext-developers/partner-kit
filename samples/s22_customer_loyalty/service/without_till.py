"""Which goods of a till's order left WITHOUT the till: a delivery note made in Desk or on a Handheld. ``without_the_till`` is
the whole rule, in one function with its own tests (tests/test_without_till.py). Copy this file into any app that has to know
when the goods of an order left (standard library only).

A till's own hand-over makes a delivery note too, and nothing on a note says who made it. So never sort the notes: for each
line of the Sales Order, take what its notes delivered, less what the till's hand-overs delivered. The rest left without the
till. What it rests on, each measured on release 26.12.0:

- a note's line names the Sales Order and its line (``against_sales_order``, ``so_detail``), and so does a hand-over's
  (a POS Invoice in mode *Delivery*, ``so_detail``). An older order's hand-over can have a line that names none: that whole
  Sales Order is then compared by item, or those goods would count twice;
- quantities are compared in the stock unit (``stock_qty``): a box of six is 1 in ``qty``;
- a hand-over's own note is the first one made after it, so its goods come off that note and a note of the back office keeps
  its goods, and its day, whatever the till hands over later;
- goods brought back to the back office are a note too (``is_return``), and it names the note that it returns
  (``return_against``). A return of a note that the till made is none of this: the till's app reads the till.

Reading the notes needs *Read* on Delivery Note. A delivery by a Sales Invoice with *Update Stock* makes no note, so it is not
seen here.
"""

from __future__ import annotations

import json
import urllib.parse
from decimal import Decimal

NOTE = "Delivery Note"
ROOM = 2400         # bytes of names in one address: a site refuses a request line over 4,094


def without_the_till(notes: list[dict], hand_overs: list[dict]) -> list[dict]:
    """The notes' lines that no hand-over at the till explains, oldest first, each with ``left``: the quantity in the stock
    unit, above 0 for goods delivered, below 0 for goods returned to the back office. Their sum is what left without the till and stayed.

    ``notes``: the submitted delivery notes, a row a line: ``name``, ``creation``, ``is_return``, ``return_against``,
    ``sales_order``, ``so_detail``, ``item_code``, ``stock_qty``, and any more you want back (its day, its price).
    ``hand_overs``: the till's own, a row a line: ``creation``, ``sales_order``, ``so_detail``, ``item_code``, ``stock_qty``."""
    def when(row):
        return str(row.get("creation") or ""), str(row.get("name") or "")
    notes = sorted(notes, key=when)
    out = [dict(n, left=_d(n["stock_qty"])) for n in notes if not n.get("is_return")]
    by_item = {h["sales_order"] for h in hand_overs if not h.get("so_detail")}
    for h in sorted(hand_overs, key=when):
        same = "item_code" if h["sales_order"] in by_item else "so_detail"
        mine = [n for n in out if n["sales_order"] == h["sales_order"] and n[same] == h[same]]
        after = [n for n in mine if when(n)[0] >= when(h)[0]]
        need = _d(h["stock_qty"])
        for n in after + [n for n in reversed(mine) if n not in after]:
            took = min(need, n["left"])
            n["left"], need = n["left"] - took, need - took
    held = {id(n): n["left"] for n in out}
    for r in (n for n in notes if n.get("is_return")):
        need = abs(_d(r["stock_qty"]))
        for n in [n for n in out if n["name"] == r.get("return_against") and (n["so_detail"], n["item_code"]) == (r["so_detail"], r["item_code"])]:
            took = min(need, held[id(n)])
            held[id(n)], need = held[id(n)] - took, need - took
            if took:
                out.append(dict(r, left=-took))
    return [n for n in out if n["left"]]


def delivered(t, sales_orders) -> tuple[dict, list[dict]]:
    """``({Sales Order: its till orders, the latest first}, the lines of without_the_till)``, for the Sales Orders you name: find
    them yourself, as S22's daily job does (the notes changed in the last days name theirs, canceled ones too: a canceled note
    is not in the answer, so take off what you counted for it). A changed order keeps its Sales Order, so an order and those it
    replaced are together. A Sales Order that no till order names is left out: it is not the till's. The order's customer, total
    and tender discount are S22's alone: leave them out of your copy. ``t.list(record type, filters, fields)`` reads the site; the notes are read before the hand-overs, so a hand-over
    booked meanwhile is never missed for its note."""
    orders, notes, hands = {}, [], []
    for some in parts(sales_orders):
        for o in t.list("POS Invoice", [["custom_sale_order_reference_number", "in", some], ["transaction_mode", "=", "Order"],
                                        ["docstatus", "=", 1], ["is_return", "=", 0]],
                        ["name", "creation", "custom_sale_order_reference_number", "customer", "grand_total", "custom_tender_discount_amount"]):
            orders.setdefault(o["custom_sale_order_reference_number"], []).append(o)
    for some in parts(orders):
        notes += t.list(NOTE, [["Delivery Note Item", "against_sales_order", "in", some], ["docstatus", "=", 1]],
                        ["name", "creation", "posting_date", "is_return", "return_against", "items.name as line",
                         "items.against_sales_order as sales_order", "items.so_detail as so_detail", "items.item_code as item_code",
                         "items.stock_qty as stock_qty"])
    noted = {n["sales_order"] for n in notes}
    of = {o["name"]: so for so, those in orders.items() if so in noted for o in those}
    for some in parts(of):
        for h in t.list("POS Invoice", [["custom_deliver_against", "in", some], ["docstatus", "=", 1], ["is_return", "=", 0]],
                        ["name", "creation", "custom_deliver_against", "items.so_detail as so_detail", "items.item_code as item_code",
                         "items.stock_qty as stock_qty"]):
            hands.append(dict(h, sales_order=of[h["custom_deliver_against"]]))
    for those in orders.values():
        those.sort(key=lambda o: (str(o.get("creation") or ""), o["name"]), reverse=True)
    return orders, without_the_till(notes, hands)


def parts(names, room: int = ROOM):
    """The names in lists that fit an address, measured as they are sent (a quote is three bytes, a letter with an accent six
    or more)."""
    some, size = [], 0
    for n in sorted(set(names)):
        n_size = len(urllib.parse.quote_plus(json.dumps(n) + ", "))
        if some and size + n_size > room:
            yield some
            some, size = [], 0
        some.append(n)
        size += n_size
    if some:
        yield some


def _d(x) -> Decimal:
    return x if isinstance(x, Decimal) else Decimal(str(x or 0))
