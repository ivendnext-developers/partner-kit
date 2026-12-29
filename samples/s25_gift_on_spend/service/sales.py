"""S25 — what the service reads of the shop's own records, by the fields its rules use and never a record whole: read whole, a sale
brings the customer's phone, e-mail and address with it, and an item its cost, its suppliers and customers' own codes.

An order is counted by its INVOICES. A till order sells nothing yet; when its goods leave, the shop makes a Sales Invoice for them
(``is_consolidated`` 0: the till's hand-over makes it at once, the back office or a Handheld when it bills the delivery). So an
order's spend is, over all its submitted invoices, what they come to less what is still owed on them, less what was paid with
stored value (on the order, at a hand-over, or by a payment of its own), less what was brought back to the till; a credit note made in Desk is an invoice below
zero. An order that waits, or is canceled, has no invoice and earns nothing. Its card belongs to the order as FIRST booked: a
change books a new order beside the old one, and both name the same Sales Order. Needs *Read* on Sales Invoice (the update to
1.3.0); no customer's detail is asked of an invoice.

An exchange made from its receipt is two documents of the till's: a return whose value goes on a store-credit card, and a new sale paid
with that card. Nothing on the new sale names the first one, so the money is followed: the card it was paid with, the return that put
the money there (``swapped_from``), and the sale that return is against. A new sale more than a day after the return is shopping with
store credit, not an exchange.
"""

from __future__ import annotations

import datetime
import json
import urllib.parse

import gcs
from gcs import D
from shop import ShopError

SALE, INVOICE, ORDER, HAND_OVER = "POS Invoice", "Sales Invoice", "Order", "Delivery"
PAYMENT = "AR-SO"           # money taken on an order or a layaway by itself: a till document with no goods, naming the same Sales Order
SO = "custom_sale_order_reference_number"
SPENT, GIVEN = "custom_gift_certificate_no", "custom_store_credit_gift_certificate_no"  # on a payment: the card it was paid with; the card a return's store credit went on, when it had one already
SWAP_HOURS = 24
HEAD = ("name", "creation", "docstatus", "is_return", "return_against", "transaction_mode", "currency", "customer", "customer_name",
        "customer_group", "grand_total", "outstanding_amount", "loyalty_amount", "conversion_rate", "custom_tender_discount_amount",
        "custom_deliver_against", SO)
LINE = ("name", "transaction_mode", "net_amount", "custom_tender_discount_apportioned")
ITEM = ("custom_is_gift_card", "disabled", "custom_recharge", "custom_cashback", "custom_use_as_store_credit", "custom_expiry_days")
CARD = ("name", "balance", "total", "expired")              # of a Gift Card: never whose it is
ROOM = 2400         # bytes of names in one address: a site refuses a request line over 4,094


def read_sale(t, name: str, s: gcs.Settings | None = None) -> dict | None:
    """A till document as ``gcs.py`` judges it: its own fields, its lines, its payments and, when it moves a gift card's value, the
    tax on its lines. With the settings ``s``, one that can earn nothing (a walk-in's, an order) is read no further."""
    rows = t.list(SALE, [["name", "=", name]], [*HEAD, *(f"items.{f} as line_{f}" for f in LINE)])
    if not rows:
        return None
    doc = {f: rows[0].get(f) for f in HEAD}
    doc["items"] = [{f: r.get(f"line_{f}") for f in LINE} for r in rows]
    if s and gcs.why_no_card(doc, s, doc["customer_group"]):
        return doc
    doc["payments"] = t.list(SALE, [["name", "=", name]], ["payments.type as type", "payments.amount as amount", f"payments.{SPENT} as card", f"payments.{GIVEN} as given"])
    if any(i["transaction_mode"] in gcs.GIFT_CARD_LINES for i in doc["items"]):
        doc["item_wise_tax_details"] = t.list(SALE, [["name", "=", name]], ["item_wise_tax_details.item_row as item_row",
                                                                            "item_wise_tax_details.amount as amount"])
    return doc


def swapped_from(t, sale: dict) -> list[dict]:
    """The returns whose store credit paid for this sale, of one earlier sale's goods, brought back by the same customer in the day
    before it: the sale is what they took instead. ``[]`` for any other sale."""
    cards = {p["card"] for p in sale.get("payments") or [] if p.get("card")}
    if not cards or sale.get("transaction_mode") != gcs.PLAIN_SALE:
        return []
    notes = {g["pos_invoice"] for some in parts(cards) for g in t.list("Gift Card", [["name", "in", some]], ["name", "pos_invoice"]) if g.get("pos_invoice")}
    notes |= {r["name"] for some in parts(cards) for r in t.list(SALE, [["customer", "=", sale["customer"]], ["is_return", "=", 1],
                                                                        ["Sales Invoice Payment", GIVEN, "in", some]], ["name", f"payments.{GIVEN} as given"])}
    found = [r for some in parts(notes) for r in t.list(SALE, [["name", "in", some], ["is_return", "=", 1], ["docstatus", "=", 1], ["customer", "=", sale["customer"]]],
                                                        ["name", "creation", "return_against"])
             if r.get("return_against") and datetime.timedelta() <= _at(sale) - _at(r) <= datetime.timedelta(hours=SWAP_HOURS)]
    last = max(found, key=_at, default=None)
    return [r for r in found if r["return_against"] == last["return_against"]]


def _at(doc: dict) -> datetime.datetime:
    return datetime.datetime.fromisoformat(str(doc["creation"]))


def first_sale(t, sale: dict) -> dict:
    """The sale an exchange began with, through every exchange since; the sale itself when it is no exchange. (Goods of an order end the
    search: ``swapped_from`` knows plain sales alone, and an order is judged by its invoices.)"""
    while notes := swapped_from(t, sale):
        sale = read_sale(t, notes[0]["return_against"])
    return sale


def swaps(t, notes: list[dict]) -> list[tuple]:
    """``[(a new sale, what it was paid with the store credit of these returns)]``: what a customer took instead of the goods. ``notes``:
    the returns of one sale, read whole (``read_sale``)."""
    on = {n["name"]: -sum((gcs.D(p["amount"]) for p in n["payments"] if p["type"] == "Store Credit"), D(0)) for n in notes}
    on = {name: credit for name, credit in on.items() if credit > 0}
    if not on:
        return []
    cards = {p["given"] for n in notes for p in n["payments"] if p.get("given")}
    cards |= {g["name"] for some in parts(on) for g in t.list("Gift Card", [["pos_invoice", "in", some]], ["name"])}
    names = {r["name"] for some in parts(cards) for r in t.list(SALE, [["customer", "=", notes[0]["customer"]], ["docstatus", "=", 1], ["is_return", "=", 0],
                                                                       ["Sales Invoice Payment", SPENT, "in", some]], ["name", f"payments.{SPENT} as card"])}
    out = []
    for new in (read_sale(t, n) for n in sorted(names)):
        mine = {r["name"] for r in swapped_from(t, new)} & set(on)
        if mine:                    # a card can hold older credit too: no more than these returns put on it
            out.append((new, min(sum((D(p["amount"]) for p in new["payments"] if p.get("card") in cards), D(0)), sum((on[n] for n in mine), D(0)))))
    return out


def in_the_end(t, sale: dict, credit=0) -> D:
    """What the customer has paid for a sale in the end: its spend, less what came back, and what they took instead, with whatever came
    back or was exchanged of that. ``credit``: what of the sale the store credit of an earlier exchange paid."""
    notes = [read_sale(t, r["name"]) for r in t.list(SALE, [["return_against", "=", sale["name"]], ["is_return", "=", 1], ["docstatus", "=", 1]], ["name"])]
    return gcs.spend(sale, credit) - sum((gcs.return_spend(n) for n in notes), D(0)) + sum((in_the_end(t, new, paid) for new, paid in swaps(t, notes)), D(0))


def store_walk_ins(t) -> frozenset:
    """The customer that the till puts on a sale nobody is named on: the *Cash Customer* of each store, that one field of its Warehouse
    (S22's ``_store_walk_ins``). None on a site whose app has no *Read* on Warehouse yet: the settings' list is then all there is."""
    try:
        return frozenset(r["custom_cash_customer"] for r in t.list("Warehouse", [["custom_cash_customer", "is", "set"]], ["custom_cash_customer"]))
    except ShopError as e:
        if e.status != 403:
            raise
        return frozenset()


def order_of(t, doc: dict | None) -> str:
    """The Sales Order behind a till order, its hand-over, a payment on it, or a return of either; "" for any other sale."""
    if doc and int(doc.get("is_return") or 0) and doc.get("return_against"):
        doc = t.row(SALE, doc["return_against"], ["transaction_mode", SO])
    return (doc.get(SO) or "") if doc and doc.get("transaction_mode") in (ORDER, HAND_OVER, PAYMENT) else ""


def billed_since(t, day: str, first_day: str) -> list[str]:
    """The Sales Orders on the invoices made or changed (paid, credited, canceled) since ``day``."""
    return sorted({r["so"] for r in t.list(INVOICE, [["is_consolidated", "=", 0], ["docstatus", "in", [1, 2]], ["modified", ">=", day],
                                                     ["posting_date", ">=", first_day], ["Sales Invoice Item", "sales_order", "is", "set"]],
                                           ["items.sales_order as so"]) if r.get("so")})


def orders(t, sales_orders) -> dict:
    """``{Sales Order: {"first": the till order as first booked, "last": as it stands, "spend": what counts of it}}``. A Sales
    Order that no till order names is left out."""
    out, of = {}, {}
    for some in parts(sales_orders):
        for o in t.list(SALE, [[SO, "in", some], ["transaction_mode", "in", [ORDER, PAYMENT]], ["docstatus", "=", 1], ["is_return", "=", 0]], HEAD,
                        order_by="creation asc"):
            of[o["name"]] = o[SO]
            if o["transaction_mode"] == ORDER:
                out.setdefault(o[SO], {"first": o, "spend": D(0)})["last"] = o
    of = {name: so for name, so in of.items() if so in out}
    for doc in [d for some in parts(of) for d in t.list(SALE, [["custom_deliver_against", "in", some], ["docstatus", "=", 1],
                                                               ["is_return", "=", 0]], ["name", "custom_deliver_against"])]:
        of[doc["name"]] = of[doc["custom_deliver_against"]]
    invoices = set()
    for some in parts(out):
        invoices |= {r["name"] for r in t.list(INVOICE, [["Sales Invoice Item", "sales_order", "in", some], ["is_consolidated", "=", 0],
                                                         ["docstatus", "=", 1]], ["name"])}
    bills = {}
    for some in parts(invoices):
        for r in t.list(INVOICE, [["name", "in", some]], ["name", "is_return", "grand_total", "outstanding_amount", "items.sales_order as so",
                                                         "items.net_amount as net", "items.transaction_mode as mode"]):
            bills.setdefault(r["name"], []).append(r)
    for lines in bills.values():                # one invoice can bill several orders: each counts its own lines' share of it
        head, net = lines[0], sum((D(ln["net"]) for ln in lines), D(0))
        worth = D(head["grand_total"]) - (D(0) if int(head["is_return"] or 0) else max(D(head["outstanding_amount"]), D(0)))
        for ln in lines:
            if ln["so"] in out and net and ln["mode"] not in gcs.GIFT_CARD_LINES:
                out[ln["so"]]["spend"] += worth * D(ln["net"]) / net
    for some in parts(of):
        for d in t.list(SALE, [["name", "in", some]], ["name", "loyalty_amount"]):
            out[of[d["name"]]]["spend"] -= D(d["loyalty_amount"])
        for p in t.list(SALE, [["name", "in", some]], ["name", "payments.type as type", "payments.amount as amount"]):
            if p["type"] in gcs.NO_EARN_TENDERS:
                out[of[p["name"]]]["spend"] -= max(D(p["amount"]), D(0))
        for r in t.list(SALE, [["return_against", "in", some], ["is_return", "=", 1], ["docstatus", "=", 1], ["transaction_mode", "!=", ORDER]],
                        ["name", "return_against"]):             # an order's cancellation is a return too: its goods never left
            note = read_sale(t, r["name"])
            out[of[r["return_against"]]]["spend"] += sum((in_the_end(t, new, paid) for new, paid in swaps(t, [note])), D(0)) - gcs.return_spend(note)
    return out


def parts(names, room: int = ROOM):
    """The names in lists that fit an address, measured as they are sent (copied from S22's ``without_till.parts``)."""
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
