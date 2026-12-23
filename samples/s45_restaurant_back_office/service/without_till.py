"""Which goods of a till's order left WITHOUT the till: a delivery note made in Desk or on a Handheld. ``without_the_till`` is
the whole rule, copied as it is from samples/s22_customer_loyalty/service/without_till.py (a defect in one is a defect in the
other: mend both). ``delivered`` is this app's own copy: it asks for the store, the price and the time too, finds a sale paid in
full and delivered from its invoice as well as an order, and hands back the canceled notes.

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


# what a delivery note's line names, the line it names, and the till sale's field that holds the same name. A note made from an
# order names the Sales Order; one made from the invoice of a sale paid in full, to be handed over later, names that invoice
KINDS = (("against_sales_order", "so_detail", "custom_sale_order_reference_number", [["transaction_mode", "=", "Order"]]),
         ("against_sales_invoice", "si_detail", "consolidated_invoice", [["transaction_mode", "not in", ["Order", "Delivery", "Quotation"]]]))


def delivered(t, named: dict) -> tuple[dict, list[dict], list[dict], list[dict]]:
    """``({Sales Order or invoice: its till sales, the latest first}, the lines of without_the_till, the canceled notes' lines,
    the till's hand-overs' lines)``.

    ``named``: ``{"against_sales_order": the Sales Orders, "against_sales_invoice": the invoices}`` to look at. A changed order
    keeps its Sales Order, so an order and those it replaced are together. One that no till sale names is left out: it is not the
    till's. In every line ``sales_order`` is the Sales Order or the invoice, and ``so_detail`` its line there.
    ``t.list(record type, filters, fields)`` reads the site; the notes are read before the hand-overs, so a hand-over booked
    meanwhile is never missed for its note."""
    sales, notes, hands = {}, [], []

    def sales_of(field, mode, keys, buyer=None):
        for some in parts(keys, beside=buyer):
            held = [["customer", "in", sorted({buyer[k] for k in some})]] if buyer else []
            for o in t.list("POS Invoice", held + [[field, "in", some], ["docstatus", "=", 1], ["is_return", "=", 0]] + mode,
                            ["name", "creation", field, "set_warehouse", "pos_profile"]):
                sales.setdefault(o[field], []).append(o)

    def notes_of(by, detail, keys, more=()):
        return [n for some in parts(keys) for n in t.list(
            NOTE, [["Delivery Note Item", by, "in", some], ["docstatus", ">", 0]],
            ["name", "creation", "docstatus", "posting_date", "posting_time", "owner", "is_return", "return_against", "items.name as line",
             f"items.{by} as sales_order", f"items.{detail} as so_detail", "items.item_code as item_code", "items.stock_qty as stock_qty",
             "items.net_amount as net_amount", "items.warehouse as warehouse", *more])]
    (by, detail, field, mode), (by_paid, detail_paid, field_paid, mode_paid) = KINDS
    sales_of(field, mode, named.get(by) or ())
    notes += notes_of(by, detail, [k for k in named.get(by) or () if k in sales])
    # a site keeps no index on a sale's invoice, so that field alone reads every sale the chain ever rang: 7 seconds at a million.
    # It keeps one on the customer, and iVendNext saves no note whose customer is not its invoice's. So the notes come first here
    paid = [n for n in notes_of(by_paid, detail_paid, named.get(by_paid) or (), ["customer", "items.against_sales_order as its_order"])
            if not n.get("its_order")]                      # billed first, then delivered: the line names both, and it is the order's
    buyer = {n["sales_order"]: n["customer"] for n in paid}
    sales_of(field_paid, mode_paid, buyer, buyer)
    notes += [n for n in paid if n["sales_order"] in sales]
    noted = {n["sales_order"] for n in notes}
    of = {o["name"]: key for key, those in sales.items() if key in noted for o in those}
    for some in parts(of):
        for h in t.list("POS Invoice", [["custom_deliver_against", "in", some], ["docstatus", "=", 1], ["is_return", "=", 0]],
                        ["name", "creation", "custom_deliver_against", "items.name as line", "items.so_detail as so_detail", "items.item_code as item_code",
                         "items.stock_qty as stock_qty"]):
            hands.append(dict(h, sales_order=of[h["custom_deliver_against"]]))
    # a sale with one item taken now and another to be handed over later: the till makes a note of the one taken now, at once
    now = {name: key for name, key in of.items() if key in buyer}
    for some in parts(now):
        for g in t.list("POS Invoice", [["name", "in", some]], ["name", "creation", "items.transaction_mode as mode",
                                                                "items.item_code as item_code", "items.stock_qty as stock_qty"]):
            if (g.get("mode") or "Sale") == "Sale":
                hands.append(dict(g, sales_order=now[g["name"]], so_detail=None))
    for those in sales.values():
        those.sort(key=lambda o: (str(o.get("creation") or ""), o["name"]), reverse=True)
    return sales, without_the_till([n for n in notes if n.get("docstatus") == 1], hands), [n for n in notes if n.get("docstatus") == 2], hands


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
