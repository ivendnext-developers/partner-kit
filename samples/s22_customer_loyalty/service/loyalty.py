"""S22 — a customer's own loyalty programme: the rules run in YOUR service, the records stay in the SHOP.

Every record this service writes is one of the manifest's record types (``PP LYL …``), written through the record API
with the one integration user's key, so staff see them on the shop's own screens and nothing runs inside the shop.

Every ledger row is NAMED by its unique key (``source_key``: the document and the event). The shop itself refuses a
second row with the same name, and this service treats that refusal as "already done": a replayed event, or a crash
between the shop's write and your own note that you handled it, never writes a second row. The money arithmetic is
``money.py``'s, and only there.

Handlers take ``t`` (the shop: ``get``, ``row``, ``list``, ``insert``, ``update``, ``save``), ``s`` (``Settings``) and ``today``
(an ISO date, so the tests own the clock).

What leaves the shop: a record of the retailer's (a customer, a sale, a delivery note) is read by the fields these rules use
(``read_sale``, ``Shop.row``) and never whole, and a customer is saved with ``Shop.save``, whose answer holds nothing of it: read or
saved the plain way, the shop sends the whole record, the customer's phone, e-mail and address in it. ``get`` and ``update`` are
for the app's own records.

The wallet's pieces here (``member_lock``, the settings' wallet fields, and ``on_sale`` earning nothing on a sale paid
with the wallet) are adapted from CitiXsys's private reference implementation @ 74c99d5; a defect here may be a defect
there — report it on the Partner feedback forms.
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import fcntl
import functools
import hashlib
import json
import os

import money
import outside
import without_till
from shop import Duplicate, ShopError

LEDGER, MEMBER, PLAN, SETTINGS = "PP LYL Ledger", "PP LYL Member", "PP LYL Plan", "PP LYL Settings"
BALANCE = "PP LYL Balance"
SALE, NOTE = "POS Invoice", without_till.NOTE         # what a ledger row is for: a till document, or a delivery note
NOT_SOLD_YET = ("Order", "Quotation")    # a till document's transaction_mode while nothing it lists has been sold
# the fields of a till document that these rules use, and of its lines
HEAD = ("name", "creation", "customer", "docstatus", "is_return", "return_against", "transaction_mode", "posting_date", "grand_total",
        "paid_amount", "conversion_rate", "custom_tender_discount_amount", "custom_deliver_against", "custom_pos_recall_reference",
        "custom_sale_order_reference_number")
LINE = ("name", "idx", "transaction_mode", "amount", "net_amount", "qty", "stock_qty", "so_detail", "pos_invoice_item",
        "custom_tender_discount_apportioned")
CLOSED_DAYS = 8                          # the daily job looks this far back for goods delivered without the till
LOCKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state", "locks")   # set from PP_STATE at start


@contextlib.contextmanager
def member_lock(customer: str):
    """One member's cash back at a time. The till's wallet calls are answered on several threads (and a second process
    may share the state folder), so a file lock there keeps two tills from reading the same balance at once."""
    os.makedirs(LOCKS, exist_ok=True)
    path = os.path.join(LOCKS, hashlib.sha256((customer or "").encode()).hexdigest()[:24])
    with open(path, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def key(*parts) -> str:
    return ":".join(str(p) for p in parts)


def day(d, plus: int = 0) -> str:
    return (_dt.date.fromisoformat(str(d)[:10]) + _dt.timedelta(days=plus)).isoformat()


def insert_once(t, doc: dict) -> bool:
    """True when this call made the row; False when the shop already holds a row with that unique key."""
    try:
        t.insert(doc)
        return True
    except Duplicate:
        return False


class Settings:
    """The programme's settings (``PP LYL Settings`` record ``Default``) and plans (``PP LYL Plan``), edited by the shop
    in Desk and read fresh at every job."""

    def __init__(self, raw: dict, plans: list[dict]):
        # 0 is a real precision (a currency with no decimals), and the shop keeps a number left empty as 0 too, so the two read
        # alike here: the manifest's settings record brings 2, and the field says what 0 does
        self.places = int(raw["currency_precision"]) if raw.get("currency_precision") is not None else 2
        self.currency = raw.get("currency") or ""
        self.return_days = int(raw.get("return_days") or 0)
        self.window_days = int(raw.get("tier_window_days") or 365)
        self.default_plan = raw.get("default_plan")
        self.walk_in = [" ".join(x.split()) for x in (raw.get("walk_in_customers") or "").splitlines() if x.strip()]
        self._walk_in = {x.casefold() for x in self.walk_in}
        self.plans = {p["name"]: p for p in plans}
        self.tier_groups = {p["customer_group"] for p in plans if p.get("customer_group")}
        # the wallet: the cash back as a payment at the till (service/wallet.py)
        self.wallet_mode = raw.get("wallet_mode_of_payment") or ""
        self.max_redemption_percent = money.D(raw.get("max_redemption_percent") or 0)
        self.earn_on_redemption = bool(int(raw.get("earn_on_redemption") or 0))
        # the opt-in adapter to the chain's own loyalty system (service/outside.py): off while the address is empty
        self.loyalty_api = (raw.get("loyalty_api") or "").strip()
        self.loyalty_key = (raw.get("loyalty_api_key") or "").strip()
        self.since = str(raw.get("creation") or "")[:10]    # the install made this record: goods delivered before that day earn nothing
        self._stores = lambda: []                           # load(): each store's own walk-in customer

    @classmethod
    def load(cls, t, stores=None) -> "Settings":
        """``stores``: how the walk-in customers of the stores are known, when a pass has read them already."""
        plans = t.list(PLAN, [["active", "=", 1]], ["name", "customer_group", "rank", "spend_threshold",
                                                    "discount_percent", "cash_back_percent"], order_by="rank asc")
        s = cls(t.get(SETTINGS, "Default") or {}, plans)
        s._stores = stores or (lambda: _store_walk_ins(t))
        return s

    @functools.cached_property
    def stores(self) -> list[str]:
        """Each store's own walk-in customer, read once for a job, when it is first asked for."""
        return self._stores()

    def names(self, customer: str) -> bool:
        """Named in the settings, in any letter case and spacing: the shop itself takes *Walk-in customer* and *Walk-in Customer* for
        one customer."""
        return " ".join(customer.split()).casefold() in self._walk_in

    def is_walk_in(self, customer: str) -> bool:
        """A store's own walk-in customer, or one named in the settings."""
        return self.names(customer) or customer in self.stores

    def plan(self, name) -> dict:
        return self.plans.get(name) or {}

    def money(self, x) -> str:
        return f"{self.currency} {money.rnd(x, self.places):,}".strip()


def _store_walk_ins(t) -> list[str]:
    """The customer that the till puts on a sale nobody is named on: the *Cash Customer* of the store. None on a site whose app
    has no *Read* on Warehouse yet (installed before 1.7.0 and not updated): the settings' list is then all there is."""
    try:
        return sorted({r["custom_cash_customer"] for r in t.list("Warehouse", [["custom_cash_customer", "is", "set"]], ["custom_cash_customer"])})
    except ShopError as e:
        if e.status != 403:
            raise
        return []


def read_sale(t, s: Settings, name: str) -> dict | None:
    """A till document, by the fields these rules use: its own (``HEAD``), its lines, and, only where they count, its payments (the
    shop takes Member cash) and the tax on its lines (it moves a gift card's value)."""
    rows = t.list(SALE, [["name", "=", name]], [*HEAD, *(f"items.{f} as line_{f}" for f in LINE)])
    if not rows:
        return None
    doc = {f: rows[0].get(f) for f in HEAD}
    doc["items"] = sorted(({f: r.get(f"line_{f}") for f in LINE} for r in rows), key=lambda i: int(i["idx"] or 0))
    if s.wallet_mode and not s.earn_on_redemption:
        doc["payments"] = t.list(SALE, [["name", "=", name]], ["payments.mode_of_payment as mode_of_payment", "payments.amount as amount"])
    if any(i["transaction_mode"] in money.GIFT_CARD_LINES for i in doc["items"]):
        doc["item_wise_tax_details"] = t.list(SALE, [["name", "=", name]], ["item_wise_tax_details.item_row as item_row",
                                                                            "item_wise_tax_details.amount as amount"])
    return doc


def enrol(t, s: Settings, customer: str, today: str) -> str:
    """A new customer joins the default plan and its customer group (the group is what the till's promotion reads)."""
    if not customer or s.is_walk_in(customer) or not s.default_plan:
        return "skipped"
    c = t.row("Customer", customer, ["customer_group"])
    if not c:
        return "no such customer"
    doc = {"doctype": MEMBER, "customer": customer, "plan": s.default_plan, "status": "Active", "enrolled_on": today}
    if c.get("customer_group") and c["customer_group"] not in s.tier_groups:
        doc["group_before"] = c["customer_group"]            # for a walk-in customer named too late (_walk_ins)
    made = insert_once(t, {**doc, "name": customer})
    if not made and member_of(t, customer) is None:       # the record of that name is somebody's who was renamed since: this one gets a name of its own
        made = insert_once(t, {**doc, "name": f"{customer[:120]} · {today}"})
    group = s.plan(s.default_plan).get("customer_group")
    if group and c.get("customer_group") not in s.tier_groups:
        try:
            t.save("Customer", customer, {"customer_group": group})
        except ShopError as e:           # the shop refuses this customer as it stands: it earns, and the daily move tries its group
            if e.status != 417:
                raise
    return "enrolled" if made else "already enrolled"


def member_of(t, customer: str) -> dict | None:
    """The member record of a customer. It is named after the customer as it joined, and keeps that name when somebody renames the
    customer in Desk, or merges it into another: only its ``customer`` moves. So one whose name says somebody else is not taken.
    The manifest's ``autoname`` property lets the name stay behind; where it is missing (installed before 1.8.0 and not updated), the
    shop puts the old name back into ``customer`` at any save, and refuses the save for it (417): such a record can be read only."""
    m = t.get(MEMBER, customer)
    if m and m.get("customer") == customer:
        return m
    named = t.list(MEMBER, [["customer", "=", customer]], ["name"], order_by="creation asc", limit=1)
    return t.get(MEMBER, named[0]["name"]) if named else None


def member(t, s: Settings, customer: str, today: str) -> dict | None:
    if not customer or s.is_walk_in(customer):
        return None
    m = member_of(t, customer)
    if m is None and enrol(t, s, customer, today) != "skipped":
        m = member_of(t, customer)
    return m


def on_sale(t, s: Settings, invoice: str, today: str) -> dict:
    """A booked till document earns once, on what was sold with it. An order sells nothing yet: its goods earn when they
    are handed over, on the hand-over's own value, whatever was paid when. A sale paid in full earns on its day, so
    handing its goods over later adds nothing."""
    inv = read_sale(t, s, invoice)
    if not inv or int(inv.get("docstatus") or 0) != 1:
        return {"result": "not booked"}
    if inv.get("is_return"):
        return on_return(t, s, inv)
    mode, orders = inv.get("transaction_mode") or "Sale", []
    if mode in NOT_SOLD_YET:
        return {"result": "earns when it is handed over"}
    if mode == "Delivery":
        orders = _orders(t, s, inv.get("custom_deliver_against"))
        if not orders:
            return {"result": "its sale earned"}
        _earns_at_the_hand_over(t, s, orders, today)
    elif _nothing_paid(inv):
        return {"result": "not paid yet"}
    got = _earn(t, s, inv, str(inv.get("posting_date"))[:10], today, orders)
    if "row_made" in got:                # a sale that waited in the feed: its return was read before it, and found nothing to take back
        for r in t.list(SALE, [["return_against", "in", [invoice, *(o["name"] for o in orders)]], ["docstatus", "=", 1], ["is_return", "=", 1],
                               ["transaction_mode", "!=", "Order"]], ["name"]):
            on_return(t, s, read_sale(t, s, r["name"]))
    return got


def _earn(t, s: Settings, inv: dict, posted: str, today: str, orders=(), back=0) -> dict:
    """The Earn row of one till document. ``orders``: the orders behind a hand-over, whose payments count as its own;
    ``back``: what was canceled of it (below 0)."""
    invoice = inv["name"]
    m = member(t, s, inv.get("customer"), today)
    if m is None:
        return {"result": "no member"}
    value = money.goods_value(inv) + money.D(back)          # grand total less gift cards: tiers' figure, returns' scale
    base = money.earn_base(inv) + money.D(back)             # less the goods' share of a tender discount
    return _book(t, s, m, SALE, invoice, value, base, posted, any(_paid_with_wallet(s, d) for d in (inv, *orders)))


def _book(t, s: Settings, m: dict, dt: str, name: str, value, base, posted: str, with_wallet: bool) -> dict:
    """Writes the Earn row of one till document or delivery note, once."""
    value = money.rnd(value, s.places)
    if value <= 0:
        return {"result": "nothing to earn"}
    rate = 0 if with_wallet else s.plan(m.get("plan")).get("cash_back_percent") or 0
    amount = money.earned(base, rate, s.places)
    # a sale that earns nothing (paid with Member cash, or a plan with no cash back) still writes its Earn row, at 0 and
    # Cancelled: the row carries the sale's value, so the year's spend and the tiers still count it, and a return of it
    # still finds the row
    made = insert_once(t, {
        "doctype": LEDGER, "source_key": key(dt, name, "earn"), "customer": m["customer"],
        "entry_type": "Earn", "status": "Pending" if amount > 0 else "Cancelled", "amount": amount,
        "earned_amount": amount, "sale_base": value, "against_sale": name,
        "posting_date": posted, "credit_on": day(posted, s.return_days + 1)})
    tell_outside(s, m["customer"], name, value, amount, key(dt, name, "earn"))
    return {"result": "earned" if amount > 0 else "nothing to earn", "earned": str(amount), "row_made": made}


def _orders(t, s: Settings, name) -> list[dict]:
    """The order named, then each order it replaced (a change books a new order that names the one before it, and both
    stay submitted). Empty when the name is no order's: a sale paid in full."""
    out = []
    while name and len(out) < 40 and name not in [o["name"] for o in out]:
        o = read_sale(t, s, name)
        if not o or o.get("transaction_mode") != "Order" or o.get("is_return"):
            break
        out.append(o)
        name = o.get("custom_pos_recall_reference")
    return out


def _visits(t, s: Settings, orders: list[dict]) -> list[dict]:
    """The till's hand-overs of an order."""
    return [read_sale(t, s, r["name"]) for r in t.list("POS Invoice", [
        ["custom_deliver_against", "in", [o["name"] for o in orders]], ["docstatus", "=", 1], ["is_return", "=", 0]])]


def _earns_at_the_hand_over(t, s: Settings, orders: list[dict], today: str):
    """Before 1.4.0 an order earned when money was paid on it. Its goods earn at the hand-over now (and never, when it is
    canceled), so what the order still holds goes back first, once, and each visit and delivery note made before then earns its
    own."""
    if _put_back(t, s, orders, today):
        _earn_notes(t, s, *_delivered(t, orders), today)


def _put_back(t, s: Settings, orders: list[dict], today: str) -> bool:
    if "reversed in full" not in [on_cancel(t, s, o["name"], today)["result"] for o in orders]:
        return False
    for v in _visits(t, s, orders):
        _earn(t, s, v, str(v.get("posting_date"))[:10], today, orders)
    return True


def _may_read_notes(read):
    """``read()``, or None on a site whose app has no *Read* on Delivery Note yet (installed before 1.5.0 and not updated): the
    service then does what it did before."""
    try:
        return read()
    except ShopError as e:
        if e.status != 403:
            raise
        print(json.dumps({"delivery_notes": "no Read on Delivery Note: update the app on this site"}), flush=True)
        return None


def _delivered(t, orders: list[dict]) -> tuple[dict, list[dict]]:
    """An order's goods that left without the till (service/without_till.py)."""
    sales_orders = {o.get("custom_sale_order_reference_number") for o in orders} - {None, ""}
    return _may_read_notes(lambda: without_till.delivered(t, sales_orders)) or ({}, [])


def earn_delivered(t, s: Settings, today: str) -> list[str]:
    """The goods of a till's order that were delivered without the till, by a delivery note made in Desk or on a Handheld: no
    till document tells of them, so this runs daily over the notes changed in the last days. Each note earns once, on its own
    value and day, whatever is still owed on the order. A note canceled, or returned in Desk, gives back its share.

    An order that closed with no note and no hand-over (delivered by an invoice that moved the stock) earns from the order, as
    every order did before 1.5.0 on a site that has not been updated."""
    since = day(today, -CLOSED_DAYS)
    closed = {r["name"]: r.get("custom_sale_order_reference_number") for r in t.list("POS Invoice", [
        ["transaction_mode", "=", "Order"], ["status", "=", "Closed"], ["docstatus", "=", 1], ["is_return", "=", 0],
        ["modified", ">=", since], ["modified", "<", day(today, -1)]], ["name", "custom_sale_order_reference_number"])}
    notes = _may_read_notes(lambda: t.list(NOTE, [["Delivery Note Item", "against_sales_order", "is", "set"], ["docstatus", "in", [1, 2]],
                                                  ["modified", ">=", since]],
                                           ["name", "docstatus", "is_return", "items.against_sales_order as sales_order"]))
    if notes is None:
        return _earn_closed(t, s, list(closed), today)
    # what was canceled first, a return before its note: a return booked again then finds what it can take back
    for is_return, name in sorted({(0 if n["is_return"] else 1, n["name"]) for n in notes if n["docstatus"] == 2}):
        if is_return == 0:
            _undo_return(t, s, name)
        else:
            on_cancel(t, s, name, today, NOTE)
    done = []
    for some in without_till.parts({n["sales_order"] for n in notes} | {so for so in closed.values() if so}):
        orders, lines = without_till.delivered(t, some)
        done += _earn_notes(t, s, orders, lines, today)
    noted = set()
    for some in without_till.parts(so for so in closed.values() if so):
        noted |= {r["sales_order"] for r in t.list(NOTE, [["Delivery Note Item", "against_sales_order", "in", some], ["docstatus", "=", 1]],
                                                   ["items.against_sales_order as sales_order"])}
    return done + _earn_closed(t, s, [n for n, so in closed.items() if so not in noted], today)


def _notes(t, names) -> dict:
    """``{note: its figures}``, for ``money.part_value``: the totals, each line's net amount and its tax. Never the whole note: that
    would bring the customer's address and phone, which nothing here uses."""
    docs = {}
    for some in without_till.parts(names):
        for r in t.list(NOTE, [["name", "in", some], ["docstatus", "=", 1]],
                        ["name", "customer", "posting_date", "grand_total", "conversion_rate", "items.name as line", "items.net_amount as net_amount"]):
            docs.setdefault(r["name"], dict(r, items=[], item_wise_tax_details=[]))["items"].append({"name": r["line"], "net_amount": r["net_amount"]})
        for r in t.list(NOTE, [["name", "in", some], ["docstatus", "=", 1]],
                        ["name", "item_wise_tax_details.item_row as item_row", "item_wise_tax_details.amount as tax"]):
            if r["name"] in docs and r["item_row"]:
                docs[r["name"]]["item_wise_tax_details"].append({"item_row": r["item_row"], "amount": r["tax"]})
    return docs


def _earn_notes(t, s: Settings, orders: dict, lines: list[dict], today: str) -> list[str]:
    """Each delivery note's own Earn row, on the goods of till orders that left on it without the till, then what came back.
    ``orders``, ``lines``: ``without_till.delivered``'s. An order that already earned as a whole (before 1.5.0) earns nothing
    more: its later returns come off that row."""
    told = not s.loyalty_api                                # a chain's own loyalty system hears each row again, in case it was down
    orders = {so: those for so, those in orders.items() if so in {ln["sales_order"] for ln in lines}}
    names = [o["name"] for those in orders.values() for o in those]
    rows = set()
    for some in without_till.parts([key(SALE, n, x) for n in names for x in ("earn", "cancel")]
                                   + [key(NOTE, ln["name"], "earn") for ln in lines]):
        rows |= {r["name"] for r in t.list(LEDGER, [["name", "in", some]], ["name"])}
    whole = {}                                              # {Sales Order: the till order whose own row stands}
    for so, those in orders.items():
        for o in those:
            if key(SALE, o["name"], "earn") in rows:
                if key(SALE, o["name"], "cancel") in rows:
                    _settle_pending(t, o["name"])           # a night stopped between the two writes ends here
                elif o is those[0]:
                    whole[so] = o["name"]
                else:                                       # replaced by a change: its goods earn as they are delivered
                    _put_back(t, s, _orders(t, s, o["name"]), today)
    done, fresh, back = [], {}, {}
    for ln in lines:                                        # what left on each note, and what came back on each
        if ln["left"] < 0:
            back.setdefault(ln["name"], []).append(ln)
        elif ln["sales_order"] not in whole and str(ln["posting_date"])[:10] >= s.since and not (told and key(NOTE, ln["name"], "earn") in rows):
            fresh.setdefault(ln["name"], []).append(ln)
    docs = _notes(t, fresh)
    for name, mine in fresh.items():
        doc = docs.get(name)
        m = member(t, s, doc.get("customer"), str(doc["posting_date"])[:10]) if doc else None
        if m is None:
            continue
        value = money.part_value(doc, mine)
        off = money.D(0)                                    # what the order's payment took off for paying a certain way
        for so in {ln["sales_order"] for ln in mine}:
            o = orders[so][0]
            if money.D(o.get("custom_tender_discount_amount")) > 0 and money.D(o["grand_total"]) > 0:
                off += money.part_value(doc, [ln for ln in mine if ln["sales_order"] == so]) * money.D(o["custom_tender_discount_amount"]) / money.D(o["grand_total"])
        paid = [d for ln in mine for d in _orders(t, s, orders[ln["sales_order"]][0]["name"])] if s.wallet_mode else []
        if _book(t, s, m, NOTE, name, value, value - off, str(doc["posting_date"])[:10], any(_paid_with_wallet(s, d) for d in paid)).get("row_made"):
            done.append(name)
        rows.add(key(NOTE, name, "earn"))
    for some in without_till.parts(names):                  # a return at the till booked before the note earned found no row
        for r in t.list("POS Invoice", [["return_against", "in", some], ["docstatus", "=", 1], ["is_return", "=", 1], ["transaction_mode", "!=", "Order"]],
                        ["name", "grand_total"]):
            taken = t.list(LEDGER, [["name", "like", key(SALE, r["name"], "return") + ":%"]], ["sale_base"])
            if sum((-money.D(x["sale_base"]) for x in taken), money.D(0)) < abs(money.D(r["grand_total"])):
                on_return(t, s, read_sale(t, s, r["name"]))
    for name, those in back.items():
        note, doc = those[0]["return_against"], None
        for dt, sale, mine in ((NOTE, note, [ln for ln in those if ln["sales_order"] not in whole]),
                               *((SALE, o, [ln for ln in those if ln["sales_order"] == so]) for so, o in whole.items())):
            this_key = key(NOTE, name, "return") if dt == NOTE else key(NOTE, name, "return", sale)
            if not mine or (dt == NOTE and key(NOTE, note, "earn") not in rows):
                continue
            if told and t.get(LEDGER, this_key):
                _settle_pending(t, sale, dt)                # a night stopped between the two writes ends here
            else:
                doc = doc or _notes(t, [name])[name]
                _give_back(t, s, doc, sale, abs(money.part_value(doc, mine)), this_key, dt)
    return done


def _earn_closed(t, s: Settings, names: list[str], today: str) -> list[str]:
    """Orders iVendNext closed (delivered and paid) a day or more ago, so the cancellation that closed one has been read from
    the feed: each earns once, on its value less what was canceled or returned of it. One handed over at the till earned then."""
    done = []
    for i in range(0, len(names), 50):                      # a site refuses a request line over 4,094 bytes
        some = names[i:i + 50]
        # nothing names an order before its own day; the shop keeps no index on one of the fields, so the read is held to its days
        first = min(str(r["posting_date"])[:10] for r in t.list("POS Invoice", [["name", "in", some]], ["posting_date"]))

        def naming(field, is_return):
            return t.list("POS Invoice", [[field, "in", some], ["posting_date", ">=", first], ["docstatus", "=", 1], ["is_return", "=", is_return]],
                          ["name", field, "transaction_mode", "grand_total"])
        # handed over at the till, or replaced by a changed order
        gone = {r[f] for f in ("custom_deliver_against", "custom_pos_recall_reference") for r in naming(f, 0)}
        back = naming("return_against", 1)
        for name in (n for n in some if n not in gone):
            orders = _orders(t, s, name)
            _earns_at_the_hand_over(t, s, orders[1:], today)
            mine = [r for r in back if r["return_against"] == name]
            canceled = sum((money.D(r["grand_total"]) for r in mine if r["transaction_mode"] == "Order"), money.D(0))
            if _earn(t, s, orders[0], today, today, orders, canceled).get("row_made"):
                done.append(name)
            for r in mine:                                  # a return booked before the order earned: its event found no row
                if r["transaction_mode"] != "Order":
                    on_return(t, s, read_sale(t, s, r["name"]))
    return done


def _nothing_paid(inv: dict) -> bool:
    """A booked sale with a total and nothing received on it: cash back is earned on money the customer paid."""
    return inv.get("paid_amount") is not None and money.D(inv.get("paid_amount")) <= 0 < money.D(inv.get("grand_total"))


def tell_outside(s: Settings, customer: str, ref: str, value, earned, idem: str):
    """The opt-in adapter (``outside.py``): the chain's own loyalty system hears each change of what the customer earned,
    once (``idem`` is the ledger row's unique key). Down: raises, so the feed retries the event. Refused for good: noted by
    its status, and the event is done."""
    if not s.loyalty_api:
        return
    try:
        outside.of(s).post_earned(customer, ref, str(value), str(earned), s.currency, idem=idem)
    except outside.LoyaltyRefused as e:
        print(json.dumps({"loyalty_system": "refused", "status": e.status}), flush=True)


def _paid_with_wallet(s: Settings, inv: dict) -> bool:
    """A sale paid partly or wholly with the cash back earns nothing, unless the settings say it does
    (``earn_on_redemption``)."""
    if s.earn_on_redemption or not s.wallet_mode:
        return False
    return any(p.get("mode_of_payment") == s.wallet_mode and money.D(p.get("amount")) > 0
               for p in inv.get("payments") or [])


def _reversals(t, sale: str, but: str) -> list[dict]:
    return [r for r in t.list(LEDGER, [["against_sale", "=", sale], ["entry_type", "in", ["Return", "Cancel"]]],
                              ["name", "entry_type", "status", "amount", "sale_base"]) if r["name"] != but]


def _settle_pending(t, sale: str, dt: str = SALE):
    """A Pending earning holds what is still to be credited: what it earned less the reversals netted against it.
    Recomputed from the rows every time, so the replay after a crash heals it. A Credited one only grows back, when a return
    netted before the credit is canceled after it."""
    earn = t.get(LEDGER, key(dt, sale, "earn"))
    if not earn:
        return
    netted = sum((-money.D(r["amount"]) for r in _reversals(t, sale, "") if r["status"] == "Netted"), money.D(0))
    left = money.D(earn["earned_amount"]) - netted
    status = "Credited" if earn.get("status") == "Credited" else "Pending" if left > 0 else "Cancelled"
    if (money.D(earn["amount"]), earn["status"]) != (max(left, money.D(0)), status):
        t.update(LEDGER, earn["name"], {"amount": max(left, money.D(0)), "status": status})


def _take_back(t, dt, sale, this_key, entry_type, amount, base, customer, posted) -> bool:
    """While the earning is still Pending the reversal is NETTED against it (it reduces it); after it was credited, the
    reversal is a negative Credited row."""
    earn = t.get(LEDGER, key(dt, sale, "earn"))
    pending = earn.get("status") in ("Pending", "Cancelled")
    made = insert_once(t, {"doctype": LEDGER, "source_key": this_key, "customer": customer, "entry_type": entry_type,
                           "status": "Netted" if pending else "Credited", "amount": -amount,
                           "sale_base": -money.D(base), "against_sale": sale, "posting_date": posted})
    if pending:
        _settle_pending(t, sale, dt)
    return made


def on_return(t, s: Settings, ret: dict) -> dict:
    """A return names the sale, or, for goods an order handed over, the ORDER (never the hand-over): its value goes back to
    the hand-overs that earned on it."""
    sale, worth = ret.get("return_against"), abs(money.D(ret.get("grand_total")))
    this_key = key(SALE, ret["name"], "return")
    orders = _orders(t, s, sale)
    if not orders:
        return _give_back(t, s, ret, sale, worth, this_key)
    if ret.get("transaction_mode") == "Order":              # the order is canceled: its goods never left
        _earns_at_the_hand_over(t, s, orders, str(ret.get("posting_date"))[:10])
        return {"result": "an order canceled"}
    earned = [o["name"] for o in orders if t.get(LEDGER, key(SALE, o["name"], "earn"))]
    done = []
    for (dt, name), part in _by_hand_over(t, s, orders, ret, worth).items():
        its_key = key(this_key, name)
        if earned and not t.get(LEDGER, key(dt, name, "earn")):
            done.append(_give_back(t, s, ret, earned[0], part, its_key))    # the order itself earned on it
        else:
            done.append(_give_back(t, s, ret, name, part, its_key, dt))
    return {"result": done[0]["result"] if done else "nothing to take back", "amount": str(sum((money.D(d.get("amount")) for d in done), money.D(0)))}


def _by_hand_over(t, s: Settings, orders: list[dict], ret: dict, worth) -> dict:
    """``{(record type, name) of a hand-over or a delivery note: its part of the return's value}``. A returned line and the
    hand-over's line name the same line of the order; a line handed over in several visits is shared by their quantities, among
    those made before the return. The goods are the till's own as far as it handed any over and has not taken them back yet;
    only the rest comes off the delivery notes. A line that nothing handed over is the order's own."""
    def then(doc):
        return str(doc.get("creation") or "") <= str(ret.get("creation") or "~")
    took_by = {}
    of = {i["name"]: i.get("so_detail") for o in orders for i in o.get("items") or [] if i.get("name")}
    for v in _visits(t, s, orders):
        if then(v):
            took_by[SALE, v["name"]] = [(x.get("pos_invoice_item"), None, money.D(x.get("stock_qty") or x.get("qty"))) for x in v.get("items") or []]
    for ln in _delivered(t, orders)[1]:
        if ln["left"] > 0 and then(ln):
            took_by.setdefault((NOTE, ln["name"]), []).append((None, ln["so_detail"], ln["left"]))
    lines, earlier = ret.get("items") or [{}], {}
    if any(dt == NOTE for dt, _n in took_by):               # what the till took back before this return, a line of the order
        for r in t.list("POS Invoice", [["return_against", "in", [o["name"] for o in orders]], ["docstatus", "=", 1], ["is_return", "=", 1],
                                        ["transaction_mode", "!=", "Order"]], ["name", "creation", "items.pos_invoice_item as line", "items.stock_qty as qty"]):
            if r["name"] != ret["name"] and then(r):
                earlier[r["line"]] = earlier.get(r["line"], money.D(0)) + abs(money.D(r["qty"]))
    total, parts = sum((abs(money.D(ln.get("amount"))) for ln in lines), money.D(0)), {}
    for ln in lines:
        at, so = ln.get("pos_invoice_item"), ln.get("so_detail") or of.get(ln.get("pos_invoice_item"))
        took = {who: sum((q for line, so_line, q in ls if (line == at if so_line is None else so_line == so)), money.D(0)) for who, ls in took_by.items()}
        took = {n: q for n, q in took.items() if q > 0} or {(SALE, orders[0]["name"]): money.D(1)}
        value = worth * abs(money.D(ln.get("amount"))) / total if total else worth / len(lines)
        hands, notes = ({n: q for n, q in took.items() if (n[0] == NOTE) == is_note} for is_note in (False, True))
        qty = abs(money.D(ln.get("stock_qty") or ln.get("qty"))) or money.D(1)
        till = money.D(0) if not hands else qty if not notes else min(qty, max(sum(hands.values()) - earlier.get(at, money.D(0)), money.D(0)))
        for those, its in ((hands, till), (notes, qty - till)):
            for n, q in those.items() if its > 0 else ():
                parts[n] = parts.get(n, money.D(0)) + value * its / qty * q / sum(those.values())
    names = list(parts)
    for n in names[:-1]:
        parts[n] = money.rnd(parts[n], s.places)
    parts[names[-1]] = worth - sum((parts[n] for n in names[:-1]), money.D(0))      # to the cent, the whole return
    return parts


def _give_back(t, s: Settings, ret: dict, sale, this, this_key: str, dt: str = SALE) -> dict:
    """Takes back a return's share of what one document earned."""
    earn = t.get(LEDGER, key(dt, sale, "earn")) if sale else None
    if not earn:
        return {"result": "the sale earned nothing"}
    prior = _reversals(t, sale, this_key)
    # never more than is left of what it earned on: a return can hold goods of the same line delivered without the till
    this = min(this, max(money.D(earn["sale_base"]) + sum((money.D(r["sale_base"]) for r in prior), money.D(0)), money.D(0)))
    returned_before = sum((-money.D(r["sale_base"]) for r in prior if r["entry_type"] == "Return"), money.D(0))
    already = sum((-money.D(r["amount"]) for r in prior), money.D(0))
    amount = money.reversal(earn["earned_amount"], earn["sale_base"], returned_before, this, already, s.places)
    made = _take_back(t, dt, sale, this_key, "Return", amount, this, ret.get("customer"), str(ret.get("posting_date"))[:10])
    tell_outside(s, ret.get("customer"), ret["name"], -this, -amount, this_key)
    return {"result": "reversed", "amount": str(amount), "row_made": made}


def _undo_return(t, s: Settings, note: str):
    """A return note canceled in Desk: the goods are with the customer after all, so its row gives nothing back any more."""
    for r in t.list(LEDGER, [["name", "like", key(NOTE, note, "return") + "%"]], ["name", "against_sale", "customer", "status", "amount", "sale_base"]):
        if r["status"] != "Cancelled":
            tell_outside(s, r["customer"], note, -money.D(r["sale_base"]), -money.D(r["amount"]), key(r["name"], "cancel"))
            t.update(LEDGER, r["name"], {"amount": 0, "sale_base": 0, "status": "Cancelled"})
        for dt in (SALE, NOTE):
            _settle_pending(t, r["against_sale"], dt)


def on_cancel(t, s: Settings, invoice: str, today: str, dt: str = SALE) -> dict:
    earn = t.get(LEDGER, key(dt, invoice, "earn"))
    if not earn:
        return {"result": "the sale earned nothing"}
    this_key = key(dt, invoice, "cancel")
    others = _reversals(t, invoice, this_key)
    already = sum((-money.D(r["amount"]) for r in others), money.D(0))
    # a partial return already took its part out of the year's spend, so the cancellation takes out only the rest
    # (cancelling a return leaves its Return row, and the sale is cancelled after it)
    returned = sum((-money.D(r["sale_base"]) for r in others if r["entry_type"] == "Return"), money.D(0))
    base = max(money.D(earn["sale_base"]) - returned, money.D(0))
    amount = money.cancellation(earn["earned_amount"], already, s.places)
    made = _take_back(t, dt, invoice, this_key, "Cancel", amount, base, earn["customer"], today)
    tell_outside(s, earn["customer"], invoice, -base, -amount, this_key)
    return {"result": "reversed in full", "amount": str(amount), "row_made": made}


def credit_due(t, s: Settings, today: str) -> list[str]:
    done = []
    for r in t.list(LEDGER, [["entry_type", "=", "Earn"], ["status", "=", "Pending"], ["credit_on", "<=", today]],
                    ["name", "against_sale", "customer"]):
        if s.is_walk_in(r["customer"]):                      # nobody's: what it earned before it was named stays as it is
            continue
        _settle_pending(t, r["against_sale"], NOTE if r["name"].startswith(NOTE + ":") else SALE)      # a return whose own settle was lost is netted before the credit
        r = t.get(LEDGER, r["name"]) or {}
        if r.get("status") != "Pending" or money.D(r.get("amount")) <= 0:
            continue
        t.update(LEDGER, r["name"], {"status": "Credited"})
        done.append(r["name"])
    return done


def spend(t, s: Settings, customer: str, today: str):
    rows = t.list(LEDGER, [["customer", "=", customer], ["entry_type", "in", ["Earn", "Return", "Cancel"]],
                           ["posting_date", ">", day(today, -s.window_days)]], ["sale_base"])
    return sum((money.D(r["sale_base"]) for r in rows), money.D(0))


def tier_for(s: Settings, spent) -> str | None:
    best = None
    for p in sorted(s.plans.values(), key=lambda p: p.get("rank") or 0):
        if money.D(p.get("spend_threshold")) <= spent:
            best = p["name"]
    return best


def _walk_ins(t, s: Settings) -> tuple[set, list[dict]]:
    """Every member that is a store's own walk-in customer, or that the settings name as one, whatever its status: ``(their names, what was done)``. While its
    customer group is a plan's (one switched off counts too: its promotion may still run), it leaves that group: for the one it had
    before it joined, when the member record says which (from 1.6.0 on) and the shop still takes it, else for the group of the plan
    with no spend, until a person puts its own back. A group that is no plan's is left as it is. The member is made Inactive, so a
    name lost from the list moves nobody up again."""
    named = {r["name"]: r["customer"] for some in without_till.parts([*s.walk_in, *s.stores])
             for r in t.list(MEMBER, [["customer", "in", some]], ["name", "customer"])}
    groups = {p["customer_group"] for p in t.list(PLAN, [], ["customer_group"]) if p.get("customer_group")} if named else set()
    first, done = s.plan(tier_for(s, 0) or s.default_plan).get("customer_group"), []
    for name, customer in sorted(named.items()):
        try:
            m = t.get(MEMBER, name) or {}
            now, before = (t.row("Customer", customer, ["customer_group"]) or {}).get("customer_group"), m.get("group_before")
            if now in groups:
                if before and before not in groups and _takes_group(t, customer, before):
                    done.append({"customer": customer, "walk_in": "group put back"})
                else:
                    if first and first != now:
                        t.save("Customer", customer, {"customer_group": first})
                    done.append({"customer": customer, "walk_in": "put its group back by hand"})
            if m.get("status") == "Active":
                t.update(MEMBER, name, {"status": "Inactive"})
                done.append({"customer": customer, "walk_in": "taken off the plans"})
        except ShopError as e:           # the shop refuses this one: the next night tries again, the others go on
            done.append({"customer": customer, "refused": e.status})
    return set(named), done


def _takes_group(t, customer: str, group: str) -> bool:
    """False when the shop refuses the customer in this group (417: renamed or deleted since), or keeps the one it has."""
    why = _move_group(t, customer, group)
    if why not in ("", 417, LOCKED):
        raise ShopError(why, "on Customer")
    return not why


LOCKED = "locked"


def _move_group(t, customer: str, group: str):
    """Puts the customer in the group, unless it is there, and answers what stopped it: ``""`` nothing, the shop's status, ``"unreachable"``, or
    ``LOCKED``. A retailer may keep **Customer Group** for its managers (a permission level on the field). The shop then answers
    this app's save as done, puts the old group back, and leaves the field out of what this app reads: so read it back."""
    def now():
        return t.row("Customer", customer, ["customer_group"])
    was = now()
    if was is not None and "customer_group" not in was:
        return LOCKED
    if (was or {}).get("customer_group") == group:
        return ""
    try:
        t.save("Customer", customer, {"customer_group": group})
    except ShopError as e:
        return e.status or "unreachable"         # 0: the shop did not answer, which is not nothing
    return "" if (now() or {}).get("customer_group") == group else LOCKED


def _marked(t) -> set | None:
    """The members whose record says that the shop kept their group. None on a site whose member record has no such field yet
    (installed before 1.8.0 and not updated): nothing is marked there."""
    try:
        return {r["name"] for r in t.list(MEMBER, [["group_held", "=", 1]], ["name"])}
    except ShopError:
        return None


def evaluate_tiers(t, s: Settings, today: str) -> list[dict]:
    """Upgrade or drop each member to what the spend window's spend reaches, by moving the customer's group first:
    the plan moves only once the group has, so the till key's plan and the till's promotion never disagree. Where the shop keeps
    the group, the member record says so (``group_held``) until a later night moves it. One exception: on a site not updated, a renamed
    member's group moves and its plan waits for the update (``member_of``)."""
    walk_ins, moved = _walk_ins(t, s)                       # first: every anonymous sale of a store is priced by its walk-in customer's group
    marked = _marked(t)
    for m in t.list(MEMBER, [["status", "=", "Active"]], ["name", "customer", "plan"]):
        if m["name"] in walk_ins:
            continue
        target = tier_for(s, spend(t, s, m["customer"], today)) or s.default_plan
        group = s.plan(target).get("customer_group")
        why = _move_group(t, m["customer"], group) if group else ""
        try:
            if marked is not None and why in ("", LOCKED, 403, 417) and bool(why) != (m["name"] in marked):     # not for a busy shop
                t.update(MEMBER, m["name"], {"group_held": int(bool(why))})
            if why:                      # the shop refuses this customer, or keeps its group: it stays as it is, the others still move
                moved.append({"customer": m["customer"], "refused": why})
                continue
            if m["plan"] != target:
                t.update(MEMBER, m["name"], {"plan": target})
                moved.append({"customer": m["customer"], "from": m["plan"], "to": target})
        except ShopError as e:
            if e.status != 417:
                raise
            moved.append({"customer": m["customer"], "refused": e.status})        # a renamed member, on a site not updated (member_of)
    return moved


def balance(t, customer: str):
    rows = t.list(LEDGER, [["customer", "=", customer], ["status", "in", ["Credited", "Pending"]]], ["amount", "status"])
    credited = sum((money.D(r["amount"]) for r in rows if r["status"] == "Credited"), money.D(0))
    pending = sum((money.D(r["amount"]) for r in rows if r["status"] == "Pending"), money.D(0))
    return credited, pending


def daily_balances(t, s: Settings, today: str) -> list[str]:
    """One balance row per member for the day that ended (the kit's *balance report* recipe): the opening is that
    member's last row's closing, the closing is the member cash they can spend now (``balance``'s credited part), the
    change is the difference. Named ``balance:<customer>:<day>``, so a second run of the daily job writes nothing.
    A Report Builder report over these rows, filtered by date, reads the opening of the first day and the closing of
    the last. Bound: the closing is taken when the job runs (the first pass after 02:00 UTC), so a move made between
    midnight and the run counts in the day that ended."""
    ended, made = day(today, -1), []
    for m in t.list(MEMBER, [["status", "=", "Active"]], ["customer"]):
        c = m["customer"]
        last = t.list(BALANCE, [["customer", "=", c], ["balance_date", "<", ended]], ["balance_date", "closing"],
                      order_by="balance_date desc", limit=1)
        opening = money.D(last[0]["closing"]) if last else money.D(0)
        closing = balance(t, c)[0]
        doc = {"doctype": BALANCE, "balance_key": key("balance", c, ended), "customer": c, "balance_date": ended,
               "opening": money.rnd(opening, s.places), "change": money.rnd(closing - opening, s.places),
               "closing": money.rnd(closing, s.places)}
        if insert_once(t, doc):
            made.append(doc["balance_key"])
    return made
