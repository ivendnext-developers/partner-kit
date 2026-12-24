"""S75 — *Aged stock*: the pure core (no network), shared by the service and its tests.

Each store with a reviewer named on its warehouse gets one *Review* a day at most: its lines are the items that have sat
longer than their item group's *Aged after (days)* (the item's group, else the nearest group above it with a figure),
with the store's stock, the quantity older than that and the oldest unit's age, read from the site's own *Stock Ageing*
report run with one age boundary (``range2`` is the quantity past it). Each line also suggests a store that sells the
item (``share``): what it sold in the item group's own days (at most MOST_DAYS), less what it holds and has coming, is
its room, and each store's room is given out once over the whole chain, the oldest stock first. The store manager picks a treatment per line and
takes *Propose* (a blank quantity or store is worked out: ``filled``); head office takes *Approve* or *Send back* (the workflow, never the service). Each approved line that
needs doing becomes an *Action* with an owner, an act-by date and a to-do (S66's finding, made once); a transfer is
drafted as a Stock Entry (Material Transfer) per destination store, a write-off as one Stock Entry (Material Issue) per
review: both stay drafts for a person to submit, and submitting moves the stock. An action closes when its draft is
submitted, or when its owner takes *Done*. An item with an open action, a step done in the last DONE_DAYS days (a
markdown or a return takes time to clear the stock) or a *Keep* still in date is left off the review.

The names follow the app's prefix (``use_prefix``): the kit's sample is ``PP AGS``; the App library's app is
``IVENDNEXT AGS``, and its fields on the retailer's Warehouse and Item Group start with the app's id.
"""

from __future__ import annotations

import datetime
import math

MAX_LINES = 200                    # a review lists at most this many items, oldest first; the rest come as these clear
ACT_BY_DAYS = 14                   # a proposed line's act-by date, unless the store changes it
DONE_DAYS = 30                     # an item whose step was done is left off the review this long after its act-by date
MOST_DAYS = 90                     # sales are counted over the item group's days, at most this many
REVIEW_HOUR = 2                    # the scheduled review runs once a day, at this hour on the site's own clock
ROUND = 6
TRANSFER, WRITE_OFF, MARK_DOWN, RETURN, KEEP = "Transfer", "Write off", "Mark down", "Return to supplier", "Keep"
TREATMENTS = (MARK_DOWN, TRANSFER, RETURN, WRITE_OFF, KEEP)
ACTIONABLE = (MARK_DOWN, TRANSFER, RETURN, WRITE_OFF)
LINE_FIELDS = ["item", "item_group", "stock", "aged_qty", "oldest_days"]          # what the service writes on a line
DECIDED = ["treatment", "qty", "to_store", "act_by", "note"]                       # what the store writes
SUGGESTED = ["suggested_store", "sold_there", "could_send"]                        # a store that sells the item (0.2.0)
SALES = ["Sales Invoice", "Delivery Note"]                                         # what a sale is in the stock ledger
APPROVED, DONE, CANCELLED = "Approved", "Done", "Cancelled"                        # the finished marks, ``finished_as``

PREFIX = "PP AGS"
REVIEW = LINE = ACTION = REVIEWER = APPROVER = INTEGRATION = APP_ID = ""
R_DRAFT = R_PROPOSED = R_SENT_BACK = R_APPROVED = ""
A_OPEN = A_DONE = A_CANCELLED = ""


def use_prefix(prefix: str) -> None:
    """Every name from the app's prefix: PP AGS (the kit's sample) or IVENDNEXT AGS (the App library's app)."""
    global PREFIX, REVIEW, LINE, ACTION, REVIEWER, APPROVER, INTEGRATION, APP_ID
    global R_DRAFT, R_PROPOSED, R_SENT_BACK, R_APPROVED, A_OPEN, A_DONE, A_CANCELLED
    PREFIX = prefix.strip().upper()
    REVIEW, LINE, ACTION = f"{PREFIX} Review", f"{PREFIX} Line", f"{PREFIX} Action"
    REVIEWER, APPROVER, INTEGRATION = f"{PREFIX} Reviewer", f"{PREFIX} Approver", f"{PREFIX} Integration"
    APP_ID = PREFIX.lower().replace(" ", "_")
    R_DRAFT, R_PROPOSED, R_SENT_BACK, R_APPROVED = (f"{PREFIX} {s}" for s in ("Draft", "Proposed", "Sent back", "Approved"))
    A_OPEN, A_DONE, A_CANCELLED = (f"{PREFIX} {s}" for s in ("Open", "Done", "Cancelled"))


use_prefix(PREFIX)


def field(name: str) -> str:
    """The app's field on a record it does not own (Warehouse, Item Group): its id first."""
    return f"{APP_ID}_{name}"


def num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def days_of(groups: list) -> dict:
    """{item group: its Aged after (days)}: the group's own figure, else the nearest group above it with one (by the
    tree's lft/rgt); a group with none above is left out (not reviewed)."""
    has = [g for g in groups if int(num(g.get(field("days")))) > 0]
    out = {}
    for g in groups:
        above = [h for h in has if num(h.get("lft")) <= num(g.get("lft")) and num(g.get("rgt")) <= num(h.get("rgt"))]
        if above:
            out[g["name"]] = int(num(max(above, key=lambda h: num(h.get("lft")))[field("days")]))
    return out


def candidates(by_days: dict, days: dict, skip: set) -> list:
    """The store's aged items, oldest first, at most MAX_LINES: ``by_days`` {days: the report's rows run with that one
    boundary}; an item counts in the run of its own group's days, with its quantity past them (``range2``)."""
    out = {}
    for d, rows in by_days.items():
        for r in rows:
            item, group = r.get("item_code"), r.get("item_group")
            aged = round(num(r.get("range2")), ROUND)
            if not item or item in skip or days.get(group) != d or aged <= 0:
                continue
            out[item] = {"item": item, "item_group": group, "stock": round(num(r.get("qty")), ROUND),
                         "aged_qty": aged, "oldest_days": int(num(r.get("earliest")))}
    return sorted(out.values(), key=lambda x: (-x["oldest_days"], x["item"]))[:MAX_LINES]


def deciding(r: dict) -> bool:
    """A review not approved yet, in one of the app's states or in one the retailer added to the workflow."""
    return r.get("workflow_state") in (R_DRAFT, R_PROPOSED, R_SENT_BACK) or not (approved(r) or num(r.get("actions_made")))


def approved(r: dict) -> bool:
    """Head office approved it: it stands at *Approved*, or at a state the retailer added after it (the workflow wrote the
    mark, and clears it on the way back)."""
    state = r.get("workflow_state")
    return state == R_APPROVED or (r.get("finished_as") == APPROVED and state not in (R_DRAFT, R_PROPOSED, R_SENT_BACK))


def filled(line: dict) -> tuple:
    """(the store, the quantity) a decided line stands for. *To store* left blank is the suggested store. *Quantity* left
    at 0 is what that store could take, or, for anything else, all of the old stock."""
    suggested = line.get("suggested_store") or ""
    to = (line.get("to_store") or suggested) if line.get("treatment") == TRANSFER else ""
    qty = num(line.get("qty"))
    if qty <= 0:
        qty = min(num(line.get("could_send")), num(line.get("aged_qty"))) if to and to == suggested else 0
    return to, qty if qty > 0 else num(line.get("aged_qty"))


def refresh(kept: list, fresh: list, today: datetime.date, new: bool = False, first: bool = False) -> list:
    """A draft review's lines refreshed: the store's decisions kept on the items still aged, the figures brought up to
    date, items no longer aged dropped, newly aged ones added (a fortnight to act). ``new``: the site has 0.2.0's fields,
    so a new line's quantity comes blank and a line marked *Transfer* keeps the store and the figure it was marked with
    (0.1.0 wrote all of the old stock there). ``first``: the first night after that update: the quantities 0.1.0 wrote
    itself are cleared, a manager's own kept."""
    was = {ln.get("item"): ln for ln in kept}
    out = []
    for c in fresh:
        old = was.get(c["item"])
        line = dict(c)
        if old:
            line.update({k: old.get(k) for k in DECIDED}, name=old.get("name"))
            by_app = num(line.get("qty")) == num(old.get("aged_qty")) and line.get("treatment") == TRANSFER
            if new and first and (by_app or not line.get("treatment")):
                line["qty"] = 0
            elif num(line.get("qty")) > c["stock"] or not (new or num(line.get("qty"))):
                line["qty"] = c["aged_qty"]
            if new:
                keeps = line.get("treatment") == TRANSFER
                line.update({k: old.get(k) if keeps else None for k in SUGGESTED})
        else:
            line.update(treatment="", qty=0 if new else c["aged_qty"], to_store="", note="")
        if not line.get("treatment"):           # not decided yet: a fortnight from today, never already past
            line["act_by"] = (today + datetime.timedelta(days=ACT_BY_DAYS)).isoformat()
        out.append(line)
    return out


def changed(kept: list, lines: list) -> bool:
    keys = LINE_FIELDS + DECIDED + SUGGESTED
    return [{k: ln.get(k) or "" for k in keys} for ln in kept] != [{k: ln.get(k) or "" for k in keys} for ln in lines]


def unplaced(line: dict, first: bool = False) -> bool:
    """The line may still be given a suggestion: it is not decided, or it is a *Transfer* that names no store yet (or, on
    ``first``, one whose quantity was just cleared). Every other *Transfer* stands as it was marked."""
    if line.get("treatment") != TRANSFER:
        return not line.get("treatment")
    return not (line.get("suggested_store") or (line.get("to_store") and not (first and num(line.get("qty")) <= 0)))


def add(taken: dict, item: str, store: str, qty: float) -> None:
    taken[(item, store)] = taken.get((item, store), 0) + qty


def share(wants: list, days: dict, sold: dict, held: dict, most: dict, company_of: dict, taken: dict) -> None:
    """Each store's room for an item given out once over the whole chain, the oldest stock first; written on the lines.

    ``wants``: [(the sending store, its company, the line)]; ``days`` {item group: Aged after (days)}; ``sold`` {days
    counted: {(item, store): units}}; ``held`` {(item, store): on hand, requested and on order}; ``most`` {(item, store):
    the store's maximum}; ``company_of`` {a store that sells: its company}; ``taken`` {(item, store): units already
    promised}. A line gets the store that sold the most of those with room left (then the one holding less, then by
    name), at most its old stock; with no room anywhere, none. A store that sells what it has itself sends none: two stores
    would each be told to send to the other. A line that names its own *To store* is only offered it."""
    left, sellers = {}, {}
    for d, by in sold.items():
        for (item, store), units in by.items():
            if units > 0 and store in company_of:
                sellers.setdefault((d, item), []).append((-units, held.get((item, store), 0), store))
    for store, company, line in sorted(wants, key=lambda w: (-num(w[2].get("oldest_days")), w[0], w[2]["item"])):
        item, d = line["item"], counted(days.get(line.get("item_group")) or 0)
        line.update(dict.fromkeys(SUGGESTED))
        if 0 < held.get((item, store), 0) <= sold.get(d, {}).get((item, store), 0):
            continue
        for units, has, to in sorted(sellers.get((d, item)) or []):
            if to == store or company_of[to] != company or line.get("to_store") not in (None, "", to):
                continue
            key = (item, to)
            if key not in left:
                room = min(-units, most[key]) if most.get(key) else -units
                left[key] = room - has - taken.get(key, 0)
            can = math.floor(round(min(left[key], num(line.get("aged_qty"))), ROUND))
            if can > 0:
                left[key] -= can
                line.update(suggested_store=to, sold_there=round(-units, ROUND), could_send=can)
                break


def counted(days: int) -> int:
    """The days sales are counted over: long enough for goods that are slow by nature, never past MOST_DAYS."""
    return min(days, MOST_DAYS)


def actions_of(review: dict, owner: str, blanks: bool = False, stock: dict | None = None, day: str = "") -> tuple:
    """(the actions an approved review makes, {line: why it makes none}): one per line that needs doing, owned by the
    store's reviewer, with the line's act-by date. ``blanks``: a blank quantity or store is worked out (0.2.0's rule; on
    0.1.0 a line with no quantity made nothing). ``stock`` {item: on hand now}: a transfer or a write-off is for no more
    than that, and for none left there is no action."""
    out, gone = [], {}
    for ln in review.get("lines") or []:
        if ln.get("treatment") not in ACTIONABLE:
            continue
        to, qty = filled(ln) if blanks else (ln.get("to_store") or "", num(ln.get("qty")))
        if qty <= 0:
            continue
        note = ""
        if stock is not None and ln["treatment"] in (TRANSFER, WRITE_OFF):
            now = max(0.0, num(stock.get(ln["item"])))
            if now <= 0:
                gone[ln.get("name")] = f"None left on {day}."
                continue
            if now < qty:
                note, qty = f"{qty:g} approved, {now:g} in stock on {day}.", now
        out.append({"store": review["store"], "review": review["name"], "line": ln.get("name"), "item": ln["item"],
                    "treatment": ln["treatment"], "qty": qty, "to_store": to, "note": note,
                    "action_owner": owner, "act_by": ln.get("act_by") or "", "workflow_state": A_OPEN})
    return out, gone


def drafts_of(store: str, company: str, review: str, actions: list, today: str) -> list:
    """The drafts for an approved review's actions: one Stock Entry (Material Transfer) per destination store, one
    (Material Issue) for the write-offs. Each is (doctype, body, [action indexes])."""
    out = []
    transfers = {}
    for i, a in enumerate(actions):
        if a["treatment"] == TRANSFER and a.get("to_store"):
            transfers.setdefault(a["to_store"], []).append(i)
    for to, idx in sorted(transfers.items()):
        out.append(("Stock Entry", {
            "stock_entry_type": "Material Transfer", "company": company, "posting_date": today, "docstatus": 0,
            "remarks": f"Aged stock sent from {store} to {to} ({review})",
            "items": [{"item_code": actions[i]["item"], "qty": actions[i]["qty"], "s_warehouse": store, "t_warehouse": to}
                      for i in idx]}, idx))
    offs = [i for i, a in enumerate(actions) if a["treatment"] == WRITE_OFF]
    if offs:
        out.append(("Stock Entry", {
            "stock_entry_type": "Material Issue", "company": company, "posting_date": today, "docstatus": 0,
            "remarks": f"Aged stock written off at {store} ({review})",
            "items": [{"item_code": actions[i]["item"], "qty": actions[i]["qty"], "s_warehouse": store} for i in offs]}, offs))
    return out


def subject(action: dict, drafted: bool = True) -> str:
    """The action's to-do. A draft can wait while the item goes on selling, so whoever submits it checks the shelf first;
    a transfer moves stock into another store, which a stock user who may see both submits. ``drafted``: the site took it."""
    what = f"{action['treatment']}: {action['qty']:g} of {action['item']} at {action['store']}"
    if action.get("to_store"):
        what = f"Transfer {action['qty']:g} of {action['item']} from {action['store']} to {action['to_store']}"
    if action["treatment"] not in (TRANSFER, WRITE_OFF):
        return what
    if not drafted:
        return what + ": no draft could be made, so do it the usual way, then take Done on the step"
    if action.get("to_store"):
        return what + ": a stock user who may see both stores checks the quantity on the shelf, then submits the draft"
    return what + ": check the quantity on the shelf, then submit the draft"


def order_of(stores: list, last: dict) -> list:
    """The stores, the one whose review was refreshed longest ago (or never) first, so a short run reaches them all."""
    return sorted(stores, key=lambda s: (str(last.get(s) or ""), s))
