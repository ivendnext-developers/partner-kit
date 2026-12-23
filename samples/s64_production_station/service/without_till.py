"""Which goods of a till's order left WITHOUT the till: a delivery note made in Desk or on a Handheld. ``without_the_till`` is
the whole rule, copied as it is from samples/s22_customer_loyalty/service/without_till.py (a defect in one is a defect in the
other: mend both). ``delivered`` is this app's own copy of samples/s45_restaurant_back_office's: it finds a sale paid in full
and delivered from its invoice as well as an order, and makes its reads side by side.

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

import concurrent.futures
import json
import urllib.parse
from decimal import Decimal

NOTE, NOTE_LINE = "Delivery Note", "Delivery Note Item"
TILL = "POS Invoice"
ROOM = 2400         # bytes of names in one address: a site refuses a request line over 4,094
AT_ONCE = 8         # reads side by side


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


# what a delivery note's line names, the line it names, and the till sale's field that holds the same name. A note made from an
# order names the Sales Order; one made from the invoice of a sale paid in full, to be handed over later, names that invoice
KINDS = (("against_sales_order", "so_detail", "custom_sale_order_reference_number", [["transaction_mode", "=", "Order"]]),
         ("against_sales_invoice", "si_detail", "consolidated_invoice", [["transaction_mode", "not in", ["Order", "Delivery", "Quotation"]]]))


def delivered(read, named: dict, sales: list | None = None) -> list[dict]:
    """The lines of ``without_the_till`` for the Sales Orders and invoices ``named``: ``{"against_sales_order": the Sales Orders,
    "against_sales_invoice": the invoices}``. One that no till sale names is left out: it is not the till's. In every line
    ``sales_order`` is the Sales Order or the invoice, and ``line`` the note's own line.

    ``read(record type, fields, filters)`` reads the site. ``sales``: the till sales, when the caller knows them (``name``, and
    ``key``: the invoice). The notes are read before the hand-overs, so a hand-over booked meanwhile is never missed for its note.

    A site keeps no index on a sale's invoice, so that field alone reads every sale the chain ever rang: 5 seconds and more at a
    million, whatever days the read is held to. It keeps one on the customer, and iVendNext saves no note whose customer is not its
    invoice's: so an invoice's notes are read first, with their customer, and its sale is looked up by both."""
    def side_by_side(jobs: list) -> list:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(AT_ONCE, len(jobs) or 1)) as pool:
            return list(pool.map(lambda job: job(), jobs))

    def sales_of(by, field, mode, some, buyer=None):
        who = [["customer", "in", sorted({buyer[k] for k in some})]] if buyer else []
        return [dict(o, by=by, key=o[field]) for o in read(
            TILL, ["name", field], who + [[field, "in", some], ["docstatus", "=", 1], ["is_return", "=", 0]] + mode)]

    def notes_of(by, detail, some, more=()):
        rows = read(NOTE, ["name", "creation", "is_return", "return_against", "items.name as line", f"items.{by} as sales_order",
                           f"items.{detail} as so_detail", "items.item_code as item_code", "items.stock_qty as stock_qty"]
                    + (["items.against_sales_order as its_order"] if by != KINDS[0][0] else []) + list(more),
                    [[NOTE_LINE, by, "in", some], ["docstatus", "=", 1]])
        return [n for n in rows if not n.get("its_order")]      # billed first, then delivered: the line names both, and it is the order's

    def hands_of(some):
        return [dict(h, sales_order=of[h["custom_deliver_against"]]) for h in read(
            TILL, ["name", "creation", "custom_deliver_against", "items.name as line", "items.so_detail as so_detail",
                   "items.item_code as item_code", "items.stock_qty as stock_qty"],
            [["custom_deliver_against", "in", some], ["docstatus", "=", 1], ["is_return", "=", 0]])]

    def taken_now(some):        # a sale with one item taken now and another to be handed over later: the till makes a note of
        return [dict(g, sales_order=of[g["name"]], so_detail=None) for g in read(       # the one taken now, at once
            TILL, ["name", "creation", "items.name as line", "items.transaction_mode as mode", "items.item_code as item_code",
                   "items.stock_qty as stock_qty"], [["name", "in", some]]) if (g.get("mode") or "Sale") == "Sale"]

    (by, detail, field, mode), (by_paid, detail_paid, field_paid, mode_paid) = KINDS

    def paid_of(some):          # the invoices' notes, then their sales
        if sales is not None:
            return notes_of(by_paid, detail_paid, some), []
        rows = notes_of(by_paid, detail_paid, some, ["customer"])
        buyer = {n["sales_order"]: n["customer"] for n in rows}
        return rows, [o for part in parts(buyer, beside=buyer) for o in sales_of(by_paid, field_paid, mode_paid, part, buyer)]
    orders = list(parts(named.get(by) or ()))
    got = side_by_side([lambda some=some: (notes_of(by, detail, some), []) for some in orders]
                       + ([lambda some=some: ([], sales_of(by, field, mode, some)) for some in orders] if sales is None else [])
                       + [lambda some=some: paid_of(some) for some in parts(named.get(by_paid) or ())])
    notes = [n for some, _ in got for n in some]
    sales = [dict(o, by=by_paid) for o in sales] if sales is not None else [o for _, some in got for o in some]
    known, noted = {o["key"] for o in sales}, {n["sales_order"] for n in notes}
    of = {o["name"]: o["key"] for o in sales if o["key"] in noted}      # a changed order keeps its Sales Order: all of them
    paid = [o["name"] for o in sales if o["name"] in of and o["by"] == by_paid]
    hands = side_by_side([lambda some=some: hands_of(some) for some in parts(of)] + [lambda some=some: taken_now(some) for some in parts(paid)])
    return without_the_till([n for n in notes if n["sales_order"] in known], [h for some in hands for h in some])


def parts(names, room: int = ROOM, beside: dict | None = None):
    """The names in lists that fit an address, measured as they are sent (a quote is three bytes, a letter with an accent six
    or more). ``beside``: {name: another name sent with it}."""
    some, size = [], 0
    for n in sorted(set(names)):
        n_size = sum(len(urllib.parse.quote_plus(json.dumps(x) + ", ")) for x in ([n, beside[n]] if beside else [n]))
        if some and size + n_size > room:
            yield some
            some, size = [], 0
        some.append(n)
        size += n_size
    if some:
        yield some


def _d(x) -> Decimal:
    return x if isinstance(x, Decimal) else Decimal(str(x or 0))
