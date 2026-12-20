"""The price-change applier: what it works out and writes for one request (standard library only, no network).

This is the service of the App library's *Price change approvals* (``ivendnext_apr``) and *Price change approvals across
stores* (``ivendnext_aps``), which keep the request shape of S14 0.3 (an *Approved* state, then *Price set*). The kit's S14
sample itself sets its price with iVendNext's own approval task since 0.4.0; this folder is for the listed copies, which
also run on sites where that task does not (v15), and which date a price and count the tills that took it.

For one request, read through ``door`` (``app.Door``, or a test's fake), in its state:

  REQUESTED                  the figures: price now, cost from a buying list, margin at the new price, units sold in the
                             last four weeks and the margin change at those units, and the change in percent; in the
                             store app, a price below its item group's margin floor, or on a price list another store
                             also sells from, says it goes to head office.
  APPROVED (company app),    the price written on its list from the day it takes effect (a new Item Price row; the row
  HEAD OFFICE APPROVED,      in force before ends the day before; a row already dated that day is updated), then the
  STORE APPROVED (store app) request moved to Price set. A store-approved price below the floor, on a list another store
                             sells from, or a change beyond the approver's limit (the approver named as their user record
                             names them), waits for head office instead, and says why; once waiting, it waits for head
                             office whoever saves it. From Store Approved the move takes two writes: the price and the
                             figures with the mark ``checked_move`` (``MARK``), then the step, which clears it. The store
                             app's two Store Approved -> Price set steps need that mark and the request last saved by an
                             installed app's own user (``SET_FROM_STORE``), so no person's step skips the check, the
                             minute before the first pass included. Every other write clears a mark left behind.

``rollout`` counts, for each request set in the last 30 days, the tills selling from its price list (in either app: a price
list has no store) that have been in touch with the site since the price was written (``Retail Device Trust.last_contact``:
any contact, not the price delta itself).

Money is ``Decimal`` from end to end.
"""

from __future__ import annotations

import datetime as _dt
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

WAIT = "Waiting for head office"
MARK = "Price set"                 # checked_move: the check found nothing to hold, and the price is written
# The condition on both of the store app's Store Approved -> Price set steps (ivendnext_aps 1.4.0): read on the request as
# it was before the save, so only the service's second write meets it (the first wrote the mark, as the app's own user).
SET_FROM_STORE = ('doc.checked_move == "Price set" and (doc.modified_by or "").lower().endswith(("@integration.example", '
                  '"@integration.invalid"))')
GOES = "Goes to head office"
FOUR_WEEKS = 28
ROLLOUT_DAYS = 30
NAMES_SHOWN = 20
FIGURES = ("price_now", "cost", "margin_pct", "units_4w", "margin_change")
PRICE_FIELDS = ["name", "item_code", "uom", "price_list", "price_list_rate", "valid_from", "valid_upto", "currency",
                "customer", "supplier", "batch_no", "buying", "selling"]


def D(v) -> Decimal | None:
    """A figure as a Decimal through its text; blank is None (never 0: no cost is not a cost of nothing)."""
    if v in (None, ""):
        return None
    try:
        return Decimal(str(v))
    except InvalidOperation:
        return None


def money(v: Decimal | None, places: int = 2) -> str | None:
    return None if v is None else str(v.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def day(v) -> str:
    return str(v or "")[:10]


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

    def stamp(self, request: str) -> str:
        """The note on a price row the service wrote: which request set it."""
        return f"{self.prefix} {request}"


# ---------------------------------------------------------------------------------------------------- the arithmetic
def margin_pct(rate: Decimal | None, cost: Decimal | None) -> Decimal | None:
    """The margin on the selling price, in percent: (price - cost) / price."""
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
    """One value as the site holds it and as the service would write it: 12.5 and "12.50" are the same price."""
    da, db = D(a), D(b)
    if da is not None and db is not None:
        return da == db
    return str(a if a is not None else "") == str(b if b is not None else "")


def per_unit(rows: list[dict], unit: str | None, uoms: list[dict]) -> Decimal | None:
    """The cost of one stock unit from the buying rows in force (newest first): a row in the stock unit, else the newest
    row in another unit divided by that unit's conversion factor on the item (a case of 12 at 120 is 10 a unit)."""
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

    def figures(self, req: dict, item: dict, today: str) -> dict:
        """Price now, cost, margin, units in the last four weeks and the margin change at those units."""
        rate = D(req.get("new_rate"))
        plist = req["price_list"]
        currency = (self.door.doc("Price List", plist) or {}).get("currency")
        sell = [r for r in self.door.rows("Item Price", PRICE_FIELDS, [["price_list", "=", plist], ["item_code", "=", req["item"]]])
                if not (r.get("customer") or r.get("supplier") or r.get("batch_no"))]
        unit = item.get("stock_uom")
        now_rows = [r for r in in_force(sell, today) if r.get("uom") == unit] if unit else in_force(sell, today)
        now = D(now_rows[0]["price_list_rate"]) if now_rows else None
        buy = [r for r in self.door.rows("Item Price", PRICE_FIELDS, [["item_code", "=", req["item"]], ["buying", "=", 1]])
               if not (r.get("customer") or r.get("batch_no")) and (not currency or r.get("currency") == currency)]
        cost = per_unit(in_force(buy, today), unit, item.get("uoms") or [])
        units = self.units(req, today)
        out = {"price_now": money(now), "cost": money(cost), "margin_pct": money(margin_pct(rate, cost)),
               "units_4w": money(units, 3) if units is not None else None,
               "margin_change": money((rate - now) * units) if (rate is not None and now is not None and units is not None) else None}
        return out

    def units(self, req: dict, today: str) -> Decimal | None:
        """Units of the item sold in the four weeks before ``today``, returns netted: in the store app at the request's
        store's till; in the company app at every till and invoice selling from the request's price list."""
        since = str(_dt.date.fromisoformat(today) - _dt.timedelta(days=FOUR_WEEKS))
        till = [["POS Invoice Item", "item_code", "=", req["item"]], ["docstatus", "=", 1], ["posting_date", ">=", since],
                ["posting_date", "<", today]]
        till.append(["pos_profile", "=", req["store"]] if self.shape.stores else ["selling_price_list", "=", req["price_list"]])
        total = Decimal(0)
        for r in self.door.rows("POS Invoice", ["sum(`tabPOS Invoice Item`.stock_qty) as qty"], till):
            total += D(r.get("qty")) or 0
        if not self.shape.stores:          # a Desk invoice; an invoice a till's day close made is the till's sales again
            for r in self.door.rows("Sales Invoice", ["sum(`tabSales Invoice Item`.stock_qty) as qty"],
                                    [["Sales Invoice Item", "item_code", "=", req["item"]], ["docstatus", "=", 1],
                                     ["posting_date", ">=", since], ["posting_date", "<", today], ["is_consolidated", "=", 0],
                                     ["selling_price_list", "=", req["price_list"]]]):
                total += D(r.get("qty")) or 0
        return total

    def below_floor(self, req: dict, item: dict, figures: dict) -> str | None:
        """Why a store's yes is not enough (store app only): a margin below the floor, or a change beyond the limit."""
        if not self.shape.stores:
            return None
        got = floor_for(item.get("item_group") or "", self.parents(), self.floors())
        m = D(figures.get("margin_pct"))
        if got and (m is None or m < got[1]):
            return (f"the margin {m}% is below the {pct(got[1])}% floor for {got[0]}" if m is not None
                    else f"{got[0]} has a {pct(got[1])}% floor and the item has no cost on a buying price list")
        return None

    def other_stores(self, req: dict) -> str | None:
        """Why a store's yes is not enough (store app only), a price list having no store: the request's list is not the one
        its store sells from (its POS Profile's), or another store also sells from it (an enabled POS Profile with another
        warehouse; another counter of the same store is the store), so the price would change elsewhere too."""
        if not self.shape.stores:
            return None
        plist, own = req.get("price_list"), req.get("store") or ""
        mine = (self.door.doc("POS Profile", own) or {}) if own else {}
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

    def over_limit(self, req: dict, figures: dict) -> str | None:
        """The approver's own limit (the Approval Rule of the person who approved for the store)."""
        rules = self.door.rows(self.shape.rule, ["*"], [["user", "=", req.get("modified_by") or ""]])   # "*": a site on 1.3.0
        lim = D(rules[0].get("limit_pct")) if rules and rules[0].get("level") == "Store" else None   # has no user_name
        change = change_pct(D(req.get("new_rate")), D(figures.get("price_now")))
        if lim and change is not None and change > lim:
            who = rules[0].get("user_name") or req["modified_by"]       # the name the user record holds, fetched on the rule
            return f"a change of {change}% is above {who}'s limit of {pct(lim)}%"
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
        item = self.door.doc("Item", req["item"]) or {}
        figs = self.figures(req, item, today)
        if state == self.shape.requested:
            why = "; ".join(w for w in (self.below_floor(req, item, figs), self.other_stores(req)) if w)
            change = change_pct(D(req.get("new_rate")), D(figs.get("price_now")))
            moves = f" A change of {change}% from {figs['price_now']}." if change is not None else ""
            note = (f"{GOES}: {why}. Head office approves it." if why else "") + moves
            return self._write(req, dict(figs, service_note=note.strip()), "worked out")
        if self.shape.apply_from[state] == "store":
            if (req.get("service_note") or "").startswith(WAIT):   # held for head office: a later save by anyone sets
                self._write(req, figs, "waiting")                   # nothing; head office reads the figures as they are
                return "waiting"
            why = self.below_floor(req, item, figs) or self.other_stores(req) or self.over_limit(req, figs)
            if why:
                return self._write(req, dict(figs, service_note=f"{WAIT}: {why}. Head office approves it."), "held")
        eff = max(day(req.get("effective_from")) or today, today)
        row = self.write_price(req, item, eff)
        done = dict(figs, price_set_on=row.get("modified"),
                    service_note=f"Price {money(D(req['new_rate']))} written on {req['price_list']} from {eff} ({row['name']}).")
        if self.shape.apply_from[state] == "store":          # the step's condition needs the mark, written by this user first
            change = {k: v for k, v in done.items() if not same(req.get(k), v)}
            self.door.update(self.shape.request, req["name"], dict(change, checked_move=MARK))   # always: a save meanwhile
            self.door.update(self.shape.request, req["name"], {"workflow_state": self.shape.applied, "checked_move": None})
            return "set"                                                                    # made someone else the saver
        return self._write(req, dict(done, workflow_state=self.shape.applied), "set")

    def _write(self, req: dict, fields: dict, what: str) -> str:
        if req.get("checked_move") and "checked_move" not in fields:   # a mark a lost step left: never on a held request
            fields = dict(fields, checked_move=None)
        change = {k: v for k, v in fields.items() if not same(req.get(k), v)}
        if change:
            self.door.update(self.shape.request, req["name"], change)
        return what if change else "unchanged"

    def write_price(self, req: dict, item: dict, eff: str) -> dict:
        """The price on its list from ``eff``: a new row (or the row already dated that day), and the row in force before
        ended the day before. Only general rows of the item's unit are touched (no customer, supplier or lot)."""
        rows = [r for r in self.door.rows("Item Price", PRICE_FIELDS, [["price_list", "=", req["price_list"]], ["item_code", "=", req["item"]]])
                if not (r.get("customer") or r.get("supplier") or r.get("batch_no"))]
        uom = item.get("stock_uom") or (in_force(rows, eff) or [{}])[0].get("uom")   # the price is per stock unit, as
        mine = [r for r in rows if r.get("uom") == uom]                               # the request's price now is
        dated = [r for r in mine if day(r.get("valid_from")) == eff]
        body = {"price_list_rate": money(D(req["new_rate"])), "note": self.shape.stamp(req["name"])}
        if dated:
            row = self.door.update("Item Price", dated[0]["name"], body)
        else:
            row = self.door.insert("Item Price", dict(body, item_code=req["item"], price_list=req["price_list"], uom=uom,
                                                      valid_from=eff))
        upto = str(_dt.date.fromisoformat(eff) - _dt.timedelta(days=1))
        for r in mine:
            if r["name"] != row["name"] and day(r.get("valid_from")) < eff and (not r.get("valid_upto") or day(r["valid_upto"]) >= eff):
                self.door.update("Item Price", r["name"], {"valid_upto": upto})
        return row

    # -- every pass: the tills that have taken each price set lately
    def rollout(self, since: str) -> dict:
        """For each request set on or after ``since``, its tills in touch since the price was written and those not."""
        reqs = self.door.rows(self.shape.request, ["name", "price_list", "price_set_on", "rollout_done", "rollout_waiting",
                                                   "rollout_detail"],
                              [["workflow_state", "=", self.shape.applied], ["price_set_on", ">=", since]])
        if not reqs:
            return {"requests": 0, "written": 0}
        tills = self.door.rows("Retail Device Trust", ["name", "device_label", "claimed_terminal", "outlet_profile", "last_contact"],
                               [["status", "=", "Enrolled"]])
        lists = {r["name"]: r.get("selling_price_list") for r in          # a price list has no store: the price reaches
                 self.door.rows("POS Profile", ["name", "selling_price_list"], [])}   # every till selling from it
        written = 0
        for req in reqs:
            stores = {p for p, pl in lists.items() if pl == req["price_list"]}
            mine = [t for t in tills if t.get("outlet_profile") in stores]
            done = [t for t in mine if str(t.get("last_contact") or "") >= str(req["price_set_on"])]
            waiting = [(t.get("outlet_profile"), t.get("device_label") or t.get("claimed_terminal") or t["name"])
                       for t in mine if t not in done]
            if self._write(req, {"rollout_done": len(done), "rollout_waiting": len(waiting), "rollout_detail": names(waiting)},
                           "counted") == "counted":
                written += 1
        return {"requests": len(reqs), "written": written}
