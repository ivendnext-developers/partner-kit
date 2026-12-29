"""The price-change applier: what it works out and writes for one request (standard library only, no network).

This is the service of the App library's *Price approvals* (``ivendnext_apr``) and *Store price requests*
(``ivendnext_aps``), which keep the request shape of S14 0.3 (an *Approved* state, then *Price set*). The kit's S14
sample itself sets its price with iVendNext's own approval task since 0.4.0; this folder is for the listed copies, which
also run on sites where that task does not (v15), and which date a price and count the tills that took it.

For one request, read through ``door`` (``app.Door``, or a test's fake), in its state:

  REQUESTED                  the figures: price now, cost from a buying list, margin at the new price, units sold in the
                             last four weeks and the margin change at those units, and the change in percent from the
                             shelf price on the day the new price starts (``shelf``), with any offer it ends; in the
                             store app, a price below its item group's margin floor, or on a price list another store
                             also sells from, says it goes to head office. The margin and its change are without the
                             tax in the price (``Applier.tax``): the cost has none. Where that tax cannot be read they
                             are left blank and the request says so, and a group's floor then sends it to head office. A till
                             order counts once in the units (``Applier.units``).
  APPROVED (company app),    the price written on its list from the day it takes effect (a new Item Price row; the row
  HEAD OFFICE APPROVED,      in force before ends the day before; a row already dated that day is updated), then the
  STORE APPROVED (store app) request moved to Price set. A store-approved price below the floor, on a list another store
                             sells from, or outside the approver's own rule (another store than the rule's, or a change
                             beyond its limit; the approver named as their user record names them), waits for head office
                             instead, and says why; once waiting, it waits for head office whoever saves it. From Store
                             Approved the move takes two writes: the price and the figures with the mark ``checked_move``
                             (``MARK``), then the step, which clears it. The store app's two Store Approved -> Price set
                             steps need that mark and the request last saved by an installed app's own user
                             (``SET_FROM_STORE``), so no person's step skips the check, the minute before the first pass
                             included. Every other write clears a mark left behind.

An item with variants takes no price on the site: its request says so, before the yes and after it, and none is written.

The price approved last for an item, a list, a unit and a day is the one that stands, whatever order the saves and their
retries come in (``Applier.replaced``): each price row the service writes says in its note which request set it and when that
one was approved, so a request whose own save failed never writes over a newer one's price, nor over a price changed in Desk
since. It is moved to Price set too, and says which price took its place.

``rollout`` counts, for each request set in the last 30 days, the tills selling from its price list (in either app: a price
list has no store) that have been in touch with the site since the price was written (``Retail Device Trust.last_contact``:
any contact, not the price delta itself). A till that was replaced stays enrolled for good, so one not in touch for those 30
days is left out, and the request says how many are.

It asks for no customer's name: a price row marked for one customer or one lot is left out by the read itself (``GENERAL``,
``COSTS``), and of an item, a store and a sale it asks for the fields it uses, never the whole record.

Money is ``Decimal`` from end to end.
"""

from __future__ import annotations

import datetime as _dt
import json
import re
import urllib.parse
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

WAIT = "Waiting for head office"
DECIDES = "Head office approves it."
STYLE = ("No price can be set for {}: it comes in variants, and iVendNext keeps a price for each variant. Reject this request "
         "and raise one for each.")
NOTHING = "Nothing"                # the approval rule's ``zero_limit`` (ivendnext_aps 1.6.0): what a limit of 0 lets the manager approve
MARK = "Price set"                 # checked_move: the check found nothing to hold, and the price is written
# The condition on both of the store app's Store Approved -> Price set steps (ivendnext_aps 1.4.0): read on the request as
# it was before the save, so only the service's second write meets it (the first wrote the mark, as the app's own user).
SET_FROM_STORE = ('doc.checked_move == "Price set" and (doc.modified_by or "").lower().endswith(("@integration.example", '
                  '"@integration.invalid"))')
APP_USERS = ("@integration.example", "@integration.invalid")       # how an installed app's own user signs in
GOES = "Goes to head office"
NEWER = "A newer price took its place"
FINISHED = ("Price ", NEWER)       # how the service's last word on a request starts, written with its price or in place of it
FOUR_WEEKS = 28
ROLLOUT_DAYS = 30
NET = "On Net Total"
UNREAD = "The margin could not be worked out without tax"
NO_COST = "No buying price{} is in force for this item, so it has no margin."
NO_SALE = "no sale yet shows whether these prices include tax"
# A sale's own tax rows, one answer row each: no customer's name, no amount
TAX_ROWS = ["name", "company", "tax_category", "set_warehouse", "taxes.charge_type", "taxes.account_head", "taxes.rate",
            "taxes.included_in_print_rate", "taxes.set_by_item_tax_template"]
# A till order is several POS Invoices: the order, each change of it (a new order that names the one it replaces; both
# stay booked), its cancel and its hand-over. What it sold is on the hand-over's, or the back office's, own Sales Invoice.
NOT_SOLD = ["Order", "Delivery", "Quotation"]
PREVIOUS = "custom_pos_recall_reference"
NAMES_BYTES = 2000                 # an ``in`` list is read in parts: a site refuses an address over about 4,000 bytes
NAMES_SHOWN = 20
FIGURES = ("price_now", "cost", "margin_pct", "units_4w", "margin_change")
# A site keeps 0 for a figure left blank, so each of these marks (1: not worked out) hides its figure on the form, from
# ivendnext_apr 1.2.0 and ivendnext_aps 1.5.0. A request on an earlier version has no such field, and none is written.
NOT_KNOWN = {"no_margin": "margin_pct", "no_margin_change": "margin_change"}
PRICE_FIELDS = ["name", "uom", "price_list_rate", "valid_from", "valid_upto", "currency", "packing_unit"]
# What ``Applier.replaced`` reads of the list's own rows: which request set each, when that was approved, who saved it last
SET_BY = [*PRICE_FIELDS, "note", "creation", "modified", "modified_by"]
APPROVED = re.compile(r"(.+), approved (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d[.\d]*)$")
# A price row marked for one customer, one supplier or one lot never leaves the retailer's site: the read leaves it out. A
# cost is often one supplier's price, so the cost's read (``COSTS``) keeps suppliers' rows, and asks for no supplier's name.
COSTS = [["customer", "is", "not set"], ["batch_no", "is", "not set"]]
GENERAL = [*COSTS, ["supplier", "is", "not set"]]
# Of an item and of a store, these fields alone: their whole records name customers (Item: Customer Items; POS Profile: its
# customer) and the store's users
ITEM_FIELDS = ["stock_uom", "item_group", "has_variants", "uoms.uom", "uoms.conversion_factor"]
STORE_FIELDS = ["name", "company", "taxes_and_charges", "tax_category", "warehouse", "selling_price_list"]


def D(v) -> Decimal | None:
    """A figure as a Decimal through its text; blank is None (never 0: no cost is not a cost of nothing)."""
    if v in (None, ""):
        return None
    try:
        return Decimal(str(v))
    except InvalidOperation:
        return None


class Unread(Exception):
    """The tax in a price cannot be read; ``str(e)`` is why, in words for the request."""


def money(v: Decimal | None, places: int = 2) -> str | None:
    return None if v is None else str(v.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def price(v: Decimal | None) -> str | None:
    """A price as a person reads it: 11.00, and 0.375 where a currency has three decimals (never 0.38)."""
    return None if v is None else money(v) if D(money(v, 3)) == D(money(v)) else money(v, 3)


def day(v) -> str:
    return str(v or "")[:10]


def parts(names) -> list[list[str]]:
    """The names in lists short enough for an address, by their length as sent (an Arabic letter is eight bytes)."""
    out: list[list[str]] = []
    size = 0
    for n in sorted(names):
        more = len(urllib.parse.quote(json.dumps(n))) + 6
        if not out or size + more > NAMES_BYTES:
            out.append([])
            size = 0
        out[-1].append(n)
        size += more
    return out


def before(v) -> str:
    """The day before."""
    return str(_dt.date.fromisoformat(day(v)) - _dt.timedelta(days=1))


def pct(v: Decimal) -> str:
    """A percent as a person writes it: 15, 12.5 (never 15.0)."""
    return f"{v.normalize():f}"


class Shape:
    """The names of one listed copy: ``prefix`` IVENDNEXT APR (company) or IVENDNEXT APS (``stores``)."""

    def __init__(self, prefix: str, stores: bool):
        self.prefix, self.stores = prefix, stores
        self.request = f"{prefix} Price Change Request"
        self.requested, self.applied = f"{prefix} Requested", f"{prefix} Applied"
        self.rule, self.floor = f"{prefix} Approval Rule", f"{prefix} Margin Floor"
        if stores:
            self.apply_from = {f"{prefix} Store Approved": "store", f"{prefix} Head Office Approved": "head"}
        else:
            self.apply_from = {f"{prefix} Approved": "head"}

    def stamp(self, request: str, approved: str) -> str:
        """The note on a price row the service wrote: which request set it, and when that request was approved, to the
        microsecond (``APPROVED`` reads it back)."""
        return f"{self.prefix} {request}, approved {approved}"


# ---------------------------------------------------------------------------------------------------- the arithmetic
def without_tax(rate: Decimal | None, tax: Decimal) -> Decimal | None:
    """A price less the ``tax`` percent in it: 26.90 at 15 is 23.39 (kept whole, never rounded to a cent here)."""
    return None if rate is None else rate / (1 + tax / 100)


def margin_pct(rate: Decimal | None, cost: Decimal | None) -> Decimal | None:
    """The margin on the selling price, in percent: (price - cost) / price, the price given without tax as the cost is."""
    if rate is None or cost is None or rate <= 0:
        return None
    return ((rate - cost) / rate * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def change_pct(rate: Decimal | None, now: Decimal | None) -> Decimal | None:
    if rate is None or now is None or now <= 0:
        return None
    return (abs(rate - now) / now * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def in_force(rows: list[dict], on: str) -> list[dict]:
    """The rows in force on a day, newest start first (as the engine prices a sale)."""
    ok = [r for r in rows if day(r.get("valid_from")) <= on and (not r.get("valid_upto") or day(r["valid_upto"]) >= on)]
    return sorted(ok, key=lambda r: (day(r.get("valid_from")), r["name"]), reverse=True)


def shelf(rows: list[dict], on: str) -> tuple[dict, list[dict]]:
    """The shelf price in force on a day, and the offers running over it, newest first ({} and none for no price). An offer has
    an end day of its own while an older price runs on past it, or while a dearer one ends the same day (a sale to the end of a
    dated list) or only because the next price starts the day after (``write_price`` ends all that run then). A last day over a
    year away is how some retailers write *no end*."""
    never = str(_dt.date.fromisoformat(on) + _dt.timedelta(days=366))
    eves = {before(r["valid_from"]) for r in rows if r.get("valid_from")}

    def end(r):
        return day(r.get("valid_upto")) or never
    then = in_force(rows, on)
    at = then[0] if then else {}
    for r in then[1:]:
        if end(at) < never and (end(at) < end(r) or end(r) in {end(at), *eves} and D(at["price_list_rate"]) < D(r["price_list_rate"])):
            at = r
    return at, then[:then.index(at)] if at else []


def packed(row: dict) -> bool:
    """A price by the pack: its *Packing Unit* is 10, say, so it counts for 10, 20 or 30 units and never for one."""
    return bool(D(row.get("packing_unit")))


def lineage(group: str, parents: dict[str, str]) -> list[str]:
    out = []
    while group and group not in out:
        out.append(group)
        group = parents.get(group) or ""
    return out


def floor_for(group: str, parents: dict[str, str], floors: dict[str, Decimal]) -> tuple[str, Decimal] | None:
    """The nearest group's floor (the item's own group first, then each parent), or None."""
    for g in lineage(group, parents):
        if g in floors:
            return g, floors[g]
    return None


def same(a, b) -> bool:
    """One value as the site holds it and as the service would write it: 12.5 and "12.50" are the same price, and a figure
    left blank is the 0 the site keeps for it."""
    da, db = D(a), D(b)
    if da == 0 and b in (None, ""):
        return True
    if da is not None and db is not None:
        return da == db
    return str(a if a is not None else "") == str(b if b is not None else "")


def per_unit(rows: list[dict], unit: str | None, uoms: list[dict]) -> Decimal | None:
    """The cost of one stock unit from the buying rows in force (newest first): a row in the stock unit, else the newest
    row in another unit divided by that unit's conversion factor on the item (a case of 12 at 120 is 10 a unit). A price
    by the pack counts only where the item has no other."""
    rows = [r for r in rows if not packed(r)] or rows
    for r in rows:
        if not unit or r.get("uom") == unit:
            return D(r["price_list_rate"])
    factors = {u.get("uom"): D(u.get("conversion_factor")) for u in uoms}
    for r in rows:
        f = factors.get(r.get("uom"))
        if f and f > 0 and D(r["price_list_rate"]) is not None:
            return (D(r["price_list_rate"]) / f).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    return None


def names(tills: list[tuple[str, str]]) -> str:
    """The tills still to take a price, by store (a till's own label is often a device's, the same at every store):
    ``Store 1: Till 2, Mac (BYOD) ×3; Store 2: Till 1``, the first NAMES_SHOWN stores, then how many more."""
    by: dict[str, dict[str, int]] = {}
    for store, label in tills:
        by.setdefault(store or "No store", {}).setdefault(label, 0)
        by[store or "No store"][label] += 1
    parts = [f"{s}: " + ", ".join(f"{l} ×{n}" if n > 1 else l for l, n in sorted(ls.items())) for s, ls in sorted(by.items())]
    shown = "; ".join(parts[:NAMES_SHOWN])
    return shown + (f"; and {len(parts) - NAMES_SHOWN} more stores" if len(parts) > NAMES_SHOWN else "")


# ---------------------------------------------------------------------------------------------------- one request
class Applier:
    def __init__(self, door, shape: Shape, me: str):
        self.door, self.shape, self.me = door, shape, me
        self._parents: dict[str, str] | None = None
        self._floors: dict[str, Decimal] | None = None
        self._sales: dict[str, list[dict]] = {}

    # -- the reads, each once per pass where it can be
    def parents(self) -> dict[str, str]:
        if self._parents is None:
            self._parents = {r["name"]: r.get("parent_item_group") or "" for r in
                             self.door.rows("Item Group", ["name", "parent_item_group"], [])}
        return self._parents

    def floors(self) -> dict[str, Decimal]:
        if self._floors is None:
            self._floors = {} if not self.shape.stores else {
                r["item_group"]: D(r.get("min_margin_pct")) for r in
                self.door.rows(self.shape.floor, ["item_group", "min_margin_pct"], []) if D(r.get("min_margin_pct")) is not None}
        return self._floors

    def item(self, code: str) -> dict:
        """The item's stock unit, its group and its other units ({} for one the site does not give): one answer row a unit,
        or one with a blank unit."""
        got = self.door.rows("Item", ITEM_FIELDS, [["name", "=", code]])
        return {"stock_uom": got[0].get("stock_uom"), "item_group": got[0].get("item_group"), "has_variants": got[0].get("has_variants"),
                "uoms": [{"uom": r.get("uom"), "conversion_factor": r.get("conversion_factor")} for r in got]} if got else {}

    def store(self, name: str | None) -> dict:
        """The request's store (a POS Profile): its list, its warehouse and how it is taxed ({} for none)."""
        return (self.door.rows("POS Profile", STORE_FIELDS, [["name", "=", name]]) or [{}])[0] if name else {}

    # -- the tax in a price
    def places(self, req: dict) -> list[dict]:
        """Where the request's price is charged, one entry for each way of taxing it: the request's store in the store app,
        else the enabled stores selling from the list; a list no till sells from is its Desk invoices' (no names)."""
        fields = ["name", "company", "taxes_and_charges", "tax_category", "warehouse"]
        if self.shape.stores:
            mine = self.store(req.get("store"))
            stores = [mine] if mine else []
        else:
            stores = self.door.rows("POS Profile", fields, [["selling_price_list", "=", req["price_list"]], ["disabled", "=", 0]])
        ways: dict[tuple, dict] = {}
        for p in stores:
            key = (p.get("company"), p.get("taxes_and_charges") or "", p.get("tax_category") or "")
            ways.setdefault(key, {k: p.get(k) for k in fields[1:]} | {"names": []})["names"].append(p["name"])
        return [dict(w, price_list=req["price_list"]) for w in ways.values()] or [{"names": [], "price_list": req["price_list"]}]

    def last_sale(self, place: dict) -> list[dict]:
        """The tax rows of the newest taxed sale charged this way, which say whether prices hold their tax (the retailer's
        tax settings are not the app's to read); where no sale carries a tax row, its newest sale alone, with no account.
        Unread when it has no sale yet."""
        head, company = place.get("taxes_and_charges"), place.get("company")
        key = repr((company, head)) if place["names"] else place["price_list"]
        if key not in self._sales:
            if place["names"]:
                dt, where = "POS Invoice", [["company", "=", company],
                                            ["taxes_and_charges", "=", head] if head else ["taxes_and_charges", "is", "not set"]]
            else:
                dt, where = "Sales Invoice", [["selling_price_list", "=", place["price_list"]], ["is_consolidated", "=", 0]]
            where = [["docstatus", "=", 1], ["is_return", "=", 0], *where]
            # "is set" leaves out a sale with no tax rows: the site answers it as one row of blanks
            got = self.door.rows(dt, TAX_ROWS, [*where, ["Sales Taxes and Charges", "account_head", "is", "set"],
                                                ["Sales Taxes and Charges", "charge_type", "!=", "Actual"]],
                                 order="creation desc", limit=20)
            self._sales[key] = ([r for r in got if r["name"] == got[0]["name"]] if got else
                                self.door.rows(dt, ["name", "company", "tax_category", "set_warehouse"], where,
                                               order="creation desc", limit=1))
        if not self._sales[key]:
            raise Unread(NO_SALE)
        return self._sales[key]

    def last_lines(self, place: dict, item: str) -> list[dict]:
        """The rates this item's newest sale line was taxed at, at each store: a store's own fallback tax is named nowhere
        else the app may read, and each store may have its own."""
        cat = place.get("tax_category")
        dt, where = (("POS Invoice", [["pos_profile", "=", place["names"][0]] if self.shape.stores else
                                      ["selling_price_list", "=", place["price_list"]],
                                      ["tax_category", "=", cat] if cat else ["tax_category", "is", "not set"]])
                     if place["names"] else
                     ("Sales Invoice", [["selling_price_list", "=", place["price_list"]], ["is_consolidated", "=", 0]]))
        got = self.door.rows(dt, ["name", "pos_profile", "items.item_tax_rate"], [["docstatus", "=", 1], ["is_return", "=", 0],
                             *where, [f"{dt} Item", "item_code", "=", item]], order="creation desc", limit=200)
        newest: dict[str, dict] = {}
        for r in got:
            if not place["names"] or r.get("pos_profile") in place["names"]:
                newest.setdefault(r.get("pos_profile") or "", json.loads(r.get("item_tax_rate") or "{}"))
        if not newest:
            raise Unread("the item names no tax and has not been sold yet")
        return list(newest.values())

    def tax_at(self, place: dict, item: str, rate: Decimal) -> Decimal:
        """The percent of tax in this price there, as the till taxes the line: the item's own rate for each account its
        tax names (iVendNext's own pick), and the store's own tax rows for every other account."""
        rows = self.last_sale(place)
        taxed = [r for r in rows if r.get("account_head")]
        held = [r for r in taxed if int(r.get("included_in_print_rate") or 0)]
        if taxed and not held:
            return Decimal(0)                                    # tax is added to these prices
        if any(r.get("charge_type") != NET for r in held):
            raise Unread("a tax in the price is worked out on another tax")
        own = self.door.item_tax(item, rate, place.get("company") or rows[0].get("company"),
                                 place.get("warehouse") or rows[0].get("set_warehouse"),
                                 place.get("tax_category") if place["names"] else rows[0].get("tax_category"))
        if not taxed:                                            # nothing sold here has been taxed yet
            if any(D(pc) for pc in own.values()):
                raise Unread(NO_SALE)
            return Decimal(0)
        heads = [r for r in held if not int(r.get("set_by_item_tax_template") or 0)]
        return max(self.held(o, heads, taxed) for o in ([own] if own or heads else self.last_lines(place, item)))

    @staticmethod
    def held(own: dict, heads: list[dict], taxed: list[dict]) -> Decimal:
        """The percent in the price, from the item's rates by account and the store's own rows in the price."""
        total = sum((D(r.get("rate")) or Decimal(0) for r in heads if r["account_head"] not in own), Decimal(0))
        for account, pc in own.items():
            pc = D(pc) or Decimal(0)                             # "N/A": the tax does not apply to this item
            holds = {int(r.get("included_in_print_rate") or 0) for r in taxed if r["account_head"] == account} or \
                    {int(r.get("included_in_print_rate") or 0) for r in taxed}
            if pc and len(holds) > 1:
                raise Unread("some of the store's taxes are in the price and some are added to it")
            total += pc if holds == {1} else 0
        return total

    def tax(self, req: dict, rate: Decimal, approved: bool = False) -> Decimal:
        """The percent of tax in ``rate``, the highest where the list's stores tax it differently (the thinnest margin);
        a store whose tax cannot be read is left out while another's can. Unread when none can. A site that does not answer
        is asked again next pass, except on an ``approved`` price, which is written without its margin."""
        got, why = [], None
        for place in self.places(req):
            try:
                got.append(self.tax_at(place, req["item"], rate))
            except Unread as e:
                why = e
            except Exception as e:  # noqa: BLE001
                if not approved and str(e)[:3] not in ("403", "404", "417"):
                    raise
                why = Unread("iVendNext did not give the item's tax")
        if not got:
            raise why
        return max(got)

    def figures(self, req: dict, item: dict, today: str, approved: bool = False, sell: list[dict] | None = None,
                was: Decimal | None = None) -> tuple[dict, str]:
        """Price now, cost, margin, units in the last four weeks and the margin change at those units, both margins
        without the tax in the price (the change from ``was``, what the new price is measured from: today's price when not
        given), and which of the two is not known; and what the request says of that tax, or of a missing cost ("" when there
        is nothing to say)."""
        rate = D(req.get("new_rate"))
        plist = req["price_list"]
        currency = (self.door.doc("Price List", plist) or {}).get("currency")
        sell = self.selling(req) if sell is None else sell
        unit = item.get("stock_uom")
        now_rows = [r for r in in_force(sell, today) if not packed(r) and (not unit or r.get("uom") == unit)]
        now = D(now_rows[0]["price_list_rate"]) if now_rows else None
        was = now if was is None else was
        buy = [r for r in self.door.rows("Item Price", PRICE_FIELDS, [["item_code", "=", req["item"]], ["buying", "=", 1], *COSTS])
               if not currency or r.get("currency") == currency]
        cost = per_unit(in_force(buy, today), unit, item.get("uoms") or [])
        units = self.units(req, today)
        net, net_was, says = None, None, ""
        if rate is not None and not (cost is None and was is None):
            try:
                tax = self.tax(req, rate, approved)
                tax_was = tax if was in (None, rate) else self.tax(req, was, approved)       # a tax may go by the price
                net, net_was = without_tax(rate, tax), without_tax(was, tax_was)
                says = f"The margin is without the {pct(tax)}% tax in the price." if tax else ""
            except Unread as e:
                says = f"{UNREAD}: {e}. Check it by hand before you approve."
        if cost is None:
            says = NO_COST.format(f" in {currency}" if currency else "")
        out = {"price_now": price(now), "cost": price(cost), "margin_pct": money(margin_pct(net, cost)),
               "units_4w": money(units, 3),
               "margin_change": money((net - net_was) * units) if net is not None and net_was is not None else None}
        return out | {k: int(out[f] is None) for k, f in NOT_KNOWN.items() if k in req}, says

    def units(self, req: dict, today: str) -> Decimal:
        """Units of the item sold in the four weeks before ``today``, returns netted, a till order counted once. In the
        store app: at the request's store's till, an order on the day it was placed (``ordered``), since a Sales Invoice
        names no till. In the company app: at every till and on every invoice selling from the request's price list, an
        order when it is invoiced (its hand-over makes that invoice, or the back office does)."""
        since = str(_dt.date.fromisoformat(today) - _dt.timedelta(days=FOUR_WEEKS))
        days = [["docstatus", "=", 1], ["posting_date", ">=", since], ["posting_date", "<", today]]

        def sold(dt: str, where: list) -> Decimal:
            got = self.door.rows(dt, [f"sum(`tab{dt} Item`.stock_qty) as qty"],
                                 [[f"{dt} Item", "item_code", "=", req["item"]], *days, *where])
            return sum((D(r.get("qty")) or Decimal(0) for r in got), Decimal(0))

        till = [["transaction_mode", "not in", NOT_SOLD]]
        if self.shape.stores:
            return sold("POS Invoice", [*till, ["pos_profile", "=", req["store"]]]) + self.ordered(req, since, today)
        plist = [["selling_price_list", "=", req["price_list"]]]       # an invoice a till's day close made is its sales again
        return sold("POS Invoice", till + plist) + sold("Sales Invoice", [["is_consolidated", "=", 0], *plist])

    def ordered(self, req: dict, since: str, today: str) -> Decimal:
        """Units of the item on the orders placed at the request's store's till in those days, each order once: as it stands
        now, on the day it was first placed, less what was cancelled (at any till: a store's other counter may cancel it). An
        order changed or cancelled today is read too."""
        def orders(fields: list, where: list) -> list[dict]:
            return self.door.rows("POS Invoice", fields, [["docstatus", "=", 1], ["transaction_mode", "=", "Order"], *where])

        def named(fields: list, field: str, names, *where) -> list[dict]:
            return [r for part in parts(names) for r in orders(fields, [[field, "in", part], *where])]

        item, lately = ["POS Invoice Item", "item_code", "=", req["item"]], ["posting_date", ">=", since]

        units: dict[str, Decimal] = {}
        placed: dict[str, str] = {}
        before: dict[str, str] = {}                      # the order one replaced (or its quotation) -> the order as it is now
        for r in orders(["name", "posting_date", PREVIOUS, "items.stock_qty"],
                        [item, ["pos_profile", "=", req["store"]], ["is_return", "=", 0], lately]):
            units[r["name"]] = units.get(r["name"], Decimal(0)) + (D(r.get("stock_qty")) or Decimal(0))
            placed[r["name"]] = day(r.get("posting_date"))
            if r.get(PREVIOUS):
                before[r[PREVIOUS]] = r["name"]
        # a later order took its place, with or without this item (its day keeps the site from reading every sale ever rung)
        for r in named([PREVIOUS], PREVIOUS, units, ["is_return", "=", 0], lately):
            units.pop(r[PREVIOUS], None)
        before = {old: now for old, now in before.items() if now in units}
        while before:                                    # back to the day each was first placed
            earlier = {}
            for r in named(["name", "posting_date", PREVIOUS], "name", before, ["is_return", "=", 0]):
                now = before[r["name"]]
                placed[now] = day(r.get("posting_date"))
                if r.get(PREVIOUS):
                    earlier[r[PREVIOUS]] = now
            before = earlier
        for r in named(["return_against", "items.stock_qty"], "return_against", units, item, ["is_return", "=", 1], lately):
            units[r["return_against"]] += D(r.get("stock_qty")) or Decimal(0)                                      # below 0
        return sum((q for n, q in units.items() if since <= placed[n] < today), Decimal(0))

    def moves(self, req: dict, item: dict, sell: list[dict], today: str, eff: str) -> tuple[Decimal | None, str, list[dict]]:
        """What the new price is measured from: the shelf price on the day it starts, never an offer's (the day after the offer
        customers pay the shelf price); where none is in force that day, the last there was. Its rate, its words, and the offers
        that the new price ends."""
        rows = [r for r in sell if not packed(r) and r.get("uom") == (item.get("stock_uom") or r.get("uom"))]
        base, offers = shelf(rows, eff)
        last = "" if base else max((day(r["valid_upto"]) for r in rows if r.get("valid_upto") and day(r["valid_upto"]) < eff), default="")
        if last:
            base = shelf(rows, last)[0]
        rate, now = D(base.get("price_list_rate")), in_force(rows, today)[:1]
        words = price(rate) or ""
        if words and not (now and D(now[0]["price_list_rate"]) == rate):
            words += f", the price until {last}" if last else ", the price without the offer" if offers or eff == today else f", the price on {eff}"
        return rate, words, offers

    @staticmethod
    def named(offers: list[dict]) -> str:
        return "the offer of " + " and of ".join(f"{price(D(r['price_list_rate']))} (until {day(r['valid_upto'])})" for r in offers)

    def by_the_pack(self, req: dict, item: dict, sell: list[dict], eff: str, sure: bool) -> str:
        """What the request says when its list also has a price by the pack for the same unit, in force on the day the new
        price starts (``eff``; not ``sure`` yet while a request without a day waits for its yes). The till takes the newest
        price that fits the quantity, so the new one then counts for a pack too. The pack's own row is left as it is: it is
        not this request's to change."""
        rows: dict[Decimal, dict] = {}
        for r in in_force(sell, eff):           # the newest for each size of pack
            if packed(r) and r.get("uom") == item.get("stock_uom"):
                rows.setdefault(D(r["packing_unit"]), r)
        if not rows:
            return ""
        said = f"{req['price_list']} also prices by quantity: " + ", ".join(
            f"{price(D(r['price_list_rate']))} each in {pct(n)}s" for n, r in sorted(rows.items())) + " (Packing Unit)."
        ties = [pct(n) for n, r in sorted(rows.items()) if day(r.get("valid_from")) == eff]      # the product settles no order there
        if len(ties) < len(rows):
            said += (f" From {eff if sure else 'the day the new price starts'} those quantities sell at the new price. To bring one back, "
                     f"add a new Item Price with its Packing Unit and a Valid From after {eff if sure else 'that day'}.")
        for n in ties:
            said += f" The price in {n}s also starts on {eff}, and the till may take either: move its Valid From to a later day."
        return said

    def selling(self, req: dict, fields: list = PRICE_FIELDS) -> list[dict]:
        """The item's prices on the request's list, those for everyone."""
        return self.door.rows("Item Price", fields, [["price_list", "=", req["price_list"]], ["item_code", "=", req["item"]], *GENERAL])

    def below_floor(self, req: dict, item: dict, figures: dict) -> str | None:
        """Why a store's yes is not enough (store app only): a margin below the floor, or a change beyond the limit."""
        if not self.shape.stores:
            return None
        got = floor_for(item.get("item_group") or "", self.parents(), self.floors())
        m = D(figures.get("margin_pct"))
        if got and (m is None or m < got[1]):
            return (f"the margin {m}% is below the {pct(got[1])}% floor for {got[0]}" if m is not None
                    else f"{got[0]} has a {pct(got[1])}% floor and " + ("there is no margin to check it by"
                                                                       if figures.get("cost") is None else "the margin is not known"))
        return None

    def other_stores(self, req: dict) -> str | None:
        """Why a store's yes is not enough (store app only), a price list having no store: the request's list is not the one
        its store sells from (its POS Profile's), or another store also sells from it (an enabled POS Profile with another
        warehouse; another counter of the same store is the store), so the price would change elsewhere too."""
        if not self.shape.stores:
            return None
        plist, own = req.get("price_list"), req.get("store") or ""
        mine = self.store(own)
        why = [] if mine.get("selling_price_list") == plist else [f"{own or 'the store'} does not sell from {plist}"]
        rows = self.door.rows("POS Profile", ["name", "selling_price_list", "warehouse", "disabled"],
                              [["selling_price_list", "=", plist]])
        here = mine.get("warehouse")
        others = sorted({r.get("warehouse") or r["name"] for r in rows if r["name"] != own and not r.get("disabled")
                         and not (here and r.get("warehouse") == here)})   # a store is its warehouse: two tills, one store
        if others:
            shown = ", ".join(others[:3]) + (f" and {len(others) - 3} more" if len(others) > 3 else "")
            why.append(f"{plist} is also the price at {len(others)} other {'store' if len(others) == 1 else 'stores'} ({shown})")
        return "; ".join(why) or None

    def over_rule(self, req: dict, item: dict, sell: list[dict], change: Decimal | None, words: str, eff: str) -> str | None:
        """What the approver's own rule (the Approval Rule of the person who approved for the store) leaves to head office:
        another store than the rule's, or a change beyond its limit. A limit left blank is a 0 on the site, so the rule's form
        asks what a 0 means (``zero_limit``); a rule saved before it asked has no answer, and no limit, as it had."""
        rules = self.door.rows(self.shape.rule, ["*"], [["user", "=", req.get("modified_by") or ""]])   # "*": a site on 1.3.0
        if not rules or rules[0].get("level") != "Store":                                              # has no user_name
            return None
        rule = rules[0]
        who = rule.get("user_name") or req["modified_by"]           # the name the user record holds, fetched on the rule
        at, lim = rule.get("store"), D(rule.get("limit_pct"))
        if at and at != req.get("store"):                           # a store is its warehouse: its other till is the same store
            own, asked = self.store(at).get("warehouse"), self.store(req.get("store")).get("warehouse")
            if not own or own != asked:
                return f"{who} approves for {at}, not for {req.get('store')}"
        if not lim:
            return f"{who}'s approval rule allows no price change" if rule.get("zero_limit") == NOTHING else None
        if not words:                                               # a first price has nothing to compare with; these two are none
            sold = in_force(sell, eff)
            other = sorted({r["uom"] for r in sold if not packed(r) and r.get("uom") and r["uom"] != item.get("stock_uom")})
            if other or any(packed(r) for r in sold):
                return f"the item has a price {'by the ' + ' and the '.join(other) if other else 'for packs'} only, so the change in percent is not known"
        if change is not None and change > lim:
            return f"a change of {change}%{f' from {words},' if ',' in words else ''} is above {who}'s limit of {pct(lim)}%"
        return None

    def handle(self, name: str) -> str:
        """One request, read again in its state now. Answers what was done, in a word."""
        req = self.door.doc(self.shape.request, name)
        if not req:
            return "gone"
        state = req.get("workflow_state")
        if state != self.shape.requested and state not in self.shape.apply_from:
            return "nothing"
        today = day(req.get("modified"))                    # the site's own day: the save that sent the event
        eff = max(day(req.get("effective_from")) or today, today)
        item = self.item(req["item"])
        if state != self.shape.requested:
            if self.own(req) and (req.get("service_note") or "").startswith(FINISHED):
                return self._applied(req, {})               # price and figures written, the step alone was lost
            newer = None if self.waits(req) else self.replaced(req, item, eff)
            if newer:
                return self._applied(req, {"service_note": newer}, "replaced")
        sell = self.selling(req)
        pack = self.by_the_pack(req, item, sell, eff, bool(req.get("effective_from")) or state != self.shape.requested)
        was, words, offers = self.moves(req, item, sell, today, eff)
        figs, says = self.figures(req, item, today, self.shape.apply_from.get(state) == "head", sell, was)
        change = change_pct(D(req.get("new_rate")), was)
        moves = f"A change of {change}% from {words}." if change is not None else ""
        ends = (f"It ends {self.named(offers)}. To let {'it' if len(offers) == 1 else 'them'} finish, do not approve this yet: ask for Takes effect on to be "
                f"{_dt.date.fromisoformat(max(day(r['valid_upto']) for r in offers)) + _dt.timedelta(days=1)}.") if offers else ""

        def note(*said) -> str:
            return " ".join(x for x in said if x)

        if int(item.get("has_variants") or 0):                      # the site refuses it a price: nothing to write, or to try again
            return self._write(req, dict(figs, service_note=STYLE.format(req["item"])), "worked out" if state == self.shape.requested else "held")
        if state == self.shape.requested:
            why = "; ".join(w for w in (self.below_floor(req, item, figs), self.other_stores(req)) if w)
            return self._write(req, dict(figs, service_note=note(f"{GOES}: {why}. {DECIDES}" if why else "", moves, ends, says, pack)), "worked out")
        if self.shape.apply_from[state] == "store":
            if self.waits(req):                                      # held for head office: a later save by anyone sets
                self._write(req, dict(figs, service_note=note(*self.decide_by(self.since(req, figs, change, words), moves), ends, says, pack)), "waiting")
                return "waiting"                                     # nothing; head office reads the figures as they are
            why = self.below_floor(req, item, figs) or self.other_stores(req) or self.over_rule(req, item, sell, change, words, eff)
            if why:
                return self._write(req, dict(figs, service_note=note(*self.decide_by(f"{WAIT}: {why}. {DECIDES}", moves), ends, says, pack)), "held")
        row = self.write_price(req, item, eff)
        if D(req.get("price_now")) and D(req["new_rate"]) == was:
            figs = {}                                        # written by an earlier pass, its last save lost: as the approver read them
        done = dict(figs, price_set_on=row.get("modified"),
                    service_note=f"Price {price(D(req['new_rate']))} written on {req['price_list']} from {eff} ({row['name']})."
                                 + (f" It ended {self.named(offers)}." if offers else "")
                                 + (f" {pack}" if pack else ""))
        return self._applied(req, done)

    def own(self, row: dict) -> bool:
        """Last saved by the service itself."""
        return (row.get("modified_by") or "").lower() == self.me.lower()

    def waits(self, req: dict) -> bool:
        """A store's yes that waits for head office (store app only)."""
        return self.shape.apply_from.get(req["workflow_state"]) == "store" and (req.get("service_note") or "").startswith(WAIT)

    @staticmethod
    def decide_by(why: str, moves: str) -> tuple[str, str]:
        """Why a request waits, and the change in percent where that does not say it: head office decides by it."""
        return why, "" if "a change of" in why else moves

    @staticmethod
    def since(req: dict, figures: dict, change: Decimal | None, words: str) -> str:
        """Why a waiting request waits, as it was said when it was held; and the percent now, where a change since (of its
        price, most often) has made it another one."""
        held = req["service_note"].partition(DECIDES)[0] + DECIDES
        said = re.search(r"(a change of|the margin) (-?[\d.]+)%", held)
        now = {"a change of": change, "the margin": D(figures.get("margin_pct"))}[said[1]] if said else None
        if now is None or now == D(said[2]):
            return held
        return f"{held} As it stands now: {said[1]} {now}%{f' from {words}' if said[1] == 'a change of' else ''}."

    def _applied(self, req: dict, done: dict, what: str = "set") -> str:
        """The request finished: ``done`` written on it, and the step to Price set."""
        if self.shape.apply_from[req["workflow_state"]] != "store":
            return self._write(req, dict(done, workflow_state=self.shape.applied), what)
        if done:                                             # the step's condition needs the mark, written by this user first
            change = {k: v for k, v in done.items() if not same(req.get(k), v)}
            self.door.update(self.shape.request, req["name"], dict(change, checked_move=MARK))   # always: a save meanwhile
        self.door.update(self.shape.request, req["name"], {"workflow_state": self.shape.applied, "checked_move": None})
        return what                                                                         # made someone else the saver

    def _write(self, req: dict, fields: dict, what: str) -> str:
        if req.get("checked_move") and "checked_move" not in fields:   # a mark a lost step left: never on a held request
            fields = dict(fields, checked_move=None)
        change = {k: v for k, v in fields.items() if not same(req.get(k), v)}
        if change:
            self.door.update(self.shape.request, req["name"], change)
        return what if change else "unchanged"

    def mine(self, rows: list[dict], item: dict, eff: str) -> list[dict]:
        """Of a list's rows, those of one unit of the item: the ones a request may write or end."""
        rows = [r for r in rows if not packed(r)]
        uom = item.get("stock_uom") or (in_force(rows, eff) or [{}])[0].get("uom")   # the price is per stock unit, as
        return [r for r in rows if r.get("uom") == uom]                               # the request's price now is

    def replaced(self, req: dict, item: dict, eff: str) -> str | None:
        """What the request says when a newer price has its place already, so its own is not written: the row dated its day
        was set by a request approved after it, or the price in force that day was changed after its approval (``changed``)
        by anybody but this service or the other of the two apps, whose notes read the same. A change made before the
        request's own day does not count: the request's price starts after it. None: this request's price is the newest."""
        top = in_force(self.mine(self.selling(req, SET_BY), item, eff), eff)[:1]
        if not top:
            return None
        row, at = top[0], str(req["modified"])
        now, asked, saved = price(D(row["price_list_rate"])), price(D(req["new_rate"])), str(row.get("modified") or "")
        dated, by = day(row.get("valid_from")) == eff, APPROVED.match(row.get("note") or "")
        ours = self.own(row) or (by and (row.get("modified_by") or "").lower().endswith(APP_USERS))
        if dated and by and by[2] > at:
            who = f"set by request {by[1].removeprefix(self.shape.prefix).strip()}, approved later ({by[2][:16]})" + ("" if ours else f", and saved in Item Price on {saved[:16]}")
        elif not ours and saved > at and (dated or day(saved) >= eff) and now != asked and self.changed(req, row):
            who = f"changed in Item Price on {saved[:16]}, after this request was approved"
        else:
            return None
        return (f"{NEWER}: {now} on {req['price_list']}, {who}."
                + (f" The {asked} asked for here is not the price: raise a new request if you still want it." if now != asked else ""))

    def changed(self, req: dict, row: dict) -> bool:
        """Whether a row saved since the approval holds another price, or was only saved again (a nightly import saves every row
        as it is): it differs from the request's price now, or this request's own price was on it. A request approved before
        its figures were worked out has no price now: then only a row added since counts."""
        if row.get("note") == self.shape.stamp(req["name"], str(req["modified"])):
            return True
        was = D(req.get("price_now"))
        return price(D(row["price_list_rate"])) != price(was) if was else str(row.get("creation") or "") > str(req["modified"])

    def write_price(self, req: dict, item: dict, eff: str) -> dict:
        """The price on its list from ``eff``: a new row (or the row already dated that day), and the row in force before
        ended the day before. A price that the shelf price replaced long ago, and that nobody ended, ends where the shelf price
        started, so that it is never taken for one an offer runs over (``shelf``). Only general rows of the item's unit are
        touched (no customer, supplier or lot, and no price by the pack)."""
        mine = self.mine(self.selling(req), item, eff)
        uom = mine[0]["uom"] if mine else item.get("stock_uom")
        dated = [r for r in mine if day(r.get("valid_from")) == eff]
        rate = D(req["new_rate"])                                                      # as it was typed, never rounded
        body = {"price_list_rate": money(rate) if rate == D(money(rate)) else str(rate), "note": self.shape.stamp(req["name"], str(req["modified"]))}
        if dated:
            row = self.door.update("Item Price", dated[0]["name"], dict(body, valid_upto=None))   # an offer's own end day goes
        else:
            row = self.door.insert("Item Price", dict(body, item_code=req["item"], price_list=req["price_list"], uom=uom,
                                                      valid_from=eff))
        base = shelf(mine, eff)[0]
        for r in in_force(mine, eff):
            if day(r.get("valid_from")) < eff:
                stale = day(r.get("valid_from")) < day(base.get("valid_from")) < eff
                self.door.update("Item Price", r["name"], {"valid_upto": before(base["valid_from"] if stale else eff)})
        return row

    # -- every pass: the tills that have taken each price set lately
    def rollout(self, since: str) -> dict:
        """For each request set on or after ``since``, its tills in touch since the price was written and those not. Found by
        the service's own mark, not by its state: a retailer may add a step of their own after *Price set*. One whose last
        step was lost is counted once it is taken: a count saved on it would hide that a person saved it since (``own``)."""
        reqs = self.door.rows(self.shape.request, ["name", "price_list", "price_set_on", "rollout_done", "rollout_waiting",
                                                   "rollout_detail"],
                              [["price_set_on", ">=", since], ["workflow_state", "not in", sorted(self.shape.apply_from)]])
        if not reqs:
            return {"requests": 0, "written": 0}
        tills = self.door.rows("Retail Device Trust", ["name", "device_label", "claimed_terminal", "outlet_profile", "last_contact"],
                               [["status", "=", "Enrolled"]])
        lists = {r["name"]: r.get("selling_price_list") for r in          # a price list has no store: the price reaches
                 self.door.rows("POS Profile", ["name", "selling_price_list"], [])}   # every till selling from it
        written = 0
        for req in reqs:
            stores = {p for p, pl in lists.items() if pl == req["price_list"]}
            sells = [t for t in tills if t.get("outlet_profile") in stores]
            mine = [t for t in sells if str(t.get("last_contact") or "") >= since]          # ``since`` is before every price here
            gone = len(sells) - len(mine)
            at = sorted({t["outlet_profile"] for t in sells if t not in mine})
            at = ", ".join(at[:3]) + (f" and {len(at) - 3} more" if len(at) > 3 else "")
            left = f"{gone} {'till' if gone == 1 else 'tills'} at {at} not in touch for {ROLLOUT_DAYS} days {'is' if gone == 1 else 'are'} not counted" if gone else ""
            done = [t for t in mine if str(t.get("last_contact") or "") >= str(req["price_set_on"])]
            waiting = [(t.get("outlet_profile"), t.get("device_label") or t.get("claimed_terminal") or t["name"])
                       for t in mine if t not in done]
            if self._write(req, {"rollout_done": len(done), "rollout_waiting": len(waiting), "rollout_detail": "; ".join(x for x in (names(waiting), left) if x)},
                           "counted") == "counted":
                written += 1
        return {"requests": len(reqs), "written": written}
