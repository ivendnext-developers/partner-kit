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
review: both stay drafts for a person to submit, and submitting moves the stock. A transfer is owned by whoever approved it
(head office submits it), every other action by the store's reviewer. An action closes when its draft is
submitted, or when its owner takes *Done*; a cancelled one's item comes off its draft (``taken_off``). What an open transfer or write-off takes is left off the review by quantity
(GOES), and so is what customers have ordered from the store and not had yet: the rest of the item is listed. On a finished transfer the action says what the receiving store sold of the item since it
arrived, on a finished markdown what the store sold since (``since_then``). An item with an open markdown or return, one done in the last DONE_DAYS days (it
takes time to clear the stock) or a *Keep* still in date is left off whole.

Each line also says what the store itself sold in those days and how long its stock lasts at that rate (``weeks_of``), the
day the suggested store last sold the item, and what the line is worth at the store's own shelf price (``price_of``).

The names follow the app's prefix (``use_prefix``): the kit's sample is ``PP AGS``; the App library's app is
``IVENDNEXT AGS``, and its fields on the retailer's Warehouse and Item Group start with the app's id.
"""

from __future__ import annotations

import datetime
import html
import math

MAX_LINES = 200                    # a review lists at most this many items, oldest first; the rest come as these clear
ACT_BY_DAYS = 14                   # a proposed line's act-by date, unless the store changes it
DONE_DAYS = 30                     # an item whose step was done is left off the review this long after its act-by date
MOST_DAYS = 90                     # sales are counted over the item group's days, at most this many
REVIEW_HOUR = 2                    # the scheduled review runs once a day, at this hour on the site's own clock
ROUND = 6
MOST_WEEKS = 999                   # what *Weeks left* says when the store sold none, so those sort first
SPARE_DAYS = 7                     # nights in which a run that was missed can still write a count's last figure
QUIET = 10                         # minutes since the last save before a proposed review is valued again: its reader may be typing
TRANSFER, WRITE_OFF, MARK_DOWN, RETURN, KEEP = "Transfer", "Write off", "Mark down", "Return to supplier", "Keep"
TREATMENTS = (MARK_DOWN, TRANSFER, RETURN, WRITE_OFF, KEEP)
ACTIONABLE = (MARK_DOWN, TRANSFER, RETURN, WRITE_OFF)
GOES = (TRANSFER, WRITE_OFF)                                                        # its draft takes the stock out of the store
LINE_FIELDS = ["item", "item_group", "stock", "aged_qty", "oldest_days"]          # what the service writes on a line
DECIDED = ["treatment", "qty", "to_store", "act_by", "note"]                       # what the store writes
SUGGESTED = ["suggested_store", "sold_there", "could_send"]                        # a store that sells the item (0.2.0)
FIGURES = ["sold_here", "weeks_left", "last_sold_there", "price", "value", "no_value"]   # what the service works out (0.3.0)
WORTH = {TRANSFER: "transfers", MARK_DOWN: "markdowns", RETURN: "returns", WRITE_OFF: "write_offs", KEEP: "kept", "": "not_decided"}
SALES = ["Sales Invoice", "Delivery Note"]                                         # what a sale is in the stock ledger
APPROVED, DONE, CANCELLED = "Approved", "Done", "Cancelled"                        # the finished marks, ``finished_as``
TOLD = (TRANSFER, MARK_DOWN)                                                       # finished, it says what sold since
SINCE = ["counted_from", "sold_since", "since_then"]                               # what the service writes on it (0.5.0)
NOT_ARRIVED = "Nothing has arrived there yet"
DELETE_IT = "Cancelled: delete this draft"                                         # on a draft whose every item was cancelled
NO_REASON = "Head office gave no reason."                                          # on a review sent back before a reason was asked

PREFIX = "PP AGS"
REVIEW = LINE = ACTION = VALUE = REVIEWER = APPROVER = INTEGRATION = APP_ID = ""
R_DRAFT = R_PROPOSED = R_SENT_BACK = R_APPROVED = ""
A_OPEN = A_DONE = A_CANCELLED = ""


def use_prefix(prefix: str) -> None:
    """Every name from the app's prefix: PP AGS (the kit's sample) or IVENDNEXT AGS (the App library's app)."""
    global PREFIX, REVIEW, LINE, ACTION, VALUE, REVIEWER, APPROVER, INTEGRATION, APP_ID
    global R_DRAFT, R_PROPOSED, R_SENT_BACK, R_APPROVED, A_OPEN, A_DONE, A_CANCELLED
    PREFIX = prefix.strip().upper()
    REVIEW, LINE, ACTION, VALUE = f"{PREFIX} Review", f"{PREFIX} Line", f"{PREFIX} Action", f"{PREFIX} Value"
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


def candidates(by_days: dict, days: dict, skip: set, going: dict | None = None, ordered: dict | None = None) -> list:
    """The store's aged items, oldest first, at most MAX_LINES: ``by_days`` {days: the report's rows run with that one
    boundary}; an item counts in the run of its own group's days, with its quantity past them (``range2``), less what an open
    transfer or write-off takes (``going`` {item: units}: the oldest units leave first), and never one that a customer has
    ordered (``ordered`` {item: units}: newer stock serves the orders first, where there is some)."""
    out = {}
    for d, rows in by_days.items():
        for r in rows:
            item, group = r.get("item_code"), r.get("item_group")
            aged = round(min(num(r.get("range2")), num(r.get("qty")) - (ordered or {}).get(item, 0)) - (going or {}).get(item, 0), ROUND)
            if not item or item in skip or days.get(group) != d or aged <= 0:
                continue
            out[item] = {"item": item, "item_group": group, "stock": round(num(r.get("qty")), ROUND),
                         "aged_qty": aged, "oldest_days": int(num(r.get("earliest")))}
    return sorted(out.values(), key=lambda x: (-x["oldest_days"], x["item"]))[:MAX_LINES]


def noted(*words) -> str:
    """These notes as one, the blank ones left out, each a sentence of its own."""
    said = [w for w in (str(x or "").strip() for x in words) if w]
    return " ".join([w if w[-1] in ".!?" else f"{w}." for w in said[:-1]] + said[-1:])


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


def parts(lines: list, fitted: set | None = None) -> list:
    """The lines, an item that was split over several seen as one: a quantity left at 0 is what the item's other lines leave of its
    old stock (the typed ones first, then a transfer's room), and a line they leave nothing goes. ``fitted``, on a draft's
    nightly refresh: a 0 stays 0, or tomorrow it would count as typed, and ``part`` says what it is worth today
    (``value_line``); no line goes but where some was sold: an item whose typed lines were for no more than the store had
    yesterday (it is in ``fitted``) is for no more than it has today, the last lines giving way first."""
    of, gone, night = {}, set(), fitted is not None
    for ln in lines:
        of.setdefault(ln.get("item"), []).append(ln)
    for item, some in of.items():
        if len(some) < 2:
            continue
        old, left = num(some[0].get("aged_qty")), num(some[0].get("stock"))
        for ln in sorted(some, key=lambda x: (0,) if num(x.get("qty")) > 0 else (1, not x.get("treatment"), x.get("treatment") != TRANSFER)):
            qty, blank = filled(ln)[1], num(ln.get("qty")) <= 0
            most = max(0.0, min(old, left)) if blank else max(0.0, left) if night and item in fitted else qty
            if most <= 0 and not (night and blank):
                gone.add(id(ln))
                continue
            if qty > most:
                ln["part" if night and blank else "qty"] = qty = round(most, ROUND)
            old, left = old - qty, left - qty
    return [ln for ln in lines if id(ln) not in gone]


def refresh(kept: list, fresh: list, today: datetime.date, new: bool = False, first: bool = False) -> list:
    """A draft review's lines refreshed: the store's decisions kept on the items still aged, on every line of one that was
    split (``parts``), the figures brought up to
    date, items no longer aged dropped, newly aged ones added (a fortnight to act). ``new``: the site has 0.2.0's fields,
    so a new line's quantity comes at 0 and a decided line keeps the suggestion it was decided on
    (0.1.0 wrote all of the old stock there). ``first``: the first night after that update: the quantities 0.1.0 wrote
    itself are cleared, a manager's own kept."""
    was: dict = {}
    for ln in kept:
        was.setdefault(ln.get("item"), []).append(ln)
    out = []
    for c in fresh:
        for old in was.get(c["item"]) or [None]:
            line = dict(c)
            if old:
                line.update({k: old.get(k) for k in DECIDED}, name=old.get("name"), **{k: old[k] for k in FIGURES if k in old})
                by_app = num(line.get("qty")) == num(old.get("aged_qty")) and line.get("treatment") == TRANSFER
                if new and first and (by_app or not line.get("treatment")):
                    line["qty"] = 0
                elif num(line.get("qty")) > c["stock"] or not (new or num(line.get("qty"))):
                    line["qty"] = c["aged_qty"]
                if new:
                    line.update({k: old.get(k) if line.get("treatment") else None for k in SUGGESTED})
            else:
                line.update(treatment="", qty=0 if new else c["aged_qty"], to_store="", note="")
            if line.get("treatment") not in (None, "", TRANSFER):      # only a transfer goes to another store
                line["to_store"] = ""
            if not line.get("treatment"):           # not decided yet: a fortnight from today, never already past
                line["act_by"] = (today + datetime.timedelta(days=ACT_BY_DAYS)).isoformat()
            out.append(line)
    if not new:
        return out
    return parts(out, {item for item, some in was.items() if sum(num(x.get("qty")) for x in some) <= num(some[0].get("stock"))})


def changed(kept: list, lines: list) -> bool:
    keys = LINE_FIELDS + DECIDED + SUGGESTED + FIGURES
    return [{k: ln.get(k) or "" for k in keys} for ln in kept] != [{k: ln.get(k) or "" for k in keys} for ln in lines]


def unplaced(line: dict, first: bool = False) -> bool:
    """The line may still be given a suggestion: it is not decided, or it is a *Transfer* that names no store yet (or, on
    ``first``, one whose quantity was just cleared). Every other *Transfer* stands as it was marked."""
    if line.get("treatment") != TRANSFER:
        return not line.get("treatment")
    return not (line.get("suggested_store") or (line.get("to_store") and not (first and num(line.get("qty")) <= 0)))


def add(to: dict, key, qty: float) -> None:
    to[key] = to.get(key, 0) + qty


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


def weeks_of(stock: float, sold: float, days: int) -> float:
    """The weeks the store's stock lasts at the rate it sold in those days; MOST_WEEKS at most, and where it sold none."""
    return min(float(MOST_WEEKS), round(stock * days / 7 / sold, 1)) if sold > 0 else float(MOST_WEEKS)


def list_of(own: str, tills: list) -> str:
    """The price list of a store: the one named on its warehouse, which the site gives its POS Profiles; else, where every one
    of them sells from another (a store that sells in another currency), the first by name. ``tills``: [(profile, its list)]."""
    theirs = [plist for _name, plist in sorted(tills) if plist]
    return own if own and (own in theirs or not theirs) else (theirs or [""])[0]


def price_of(rows: list, qty: float, unit: str, today: str) -> float | None:
    """The shelf price of one, for this many: of the item's rows in force on the store's list, in its stock unit (or with no
    unit), the newest *Valid From* whose *Packing Unit* the quantity fits, as the till takes it. None: there is none."""
    mine = [r for r in rows if r.get("uom") in (None, "", unit) and str(r.get("valid_from") or "")[:10] <= today
            and today <= (str(r.get("valid_upto") or "")[:10] or today)]
    for r in sorted(mine, key=lambda r: (str(r.get("valid_from") or ""), r.get("uom") or ""), reverse=True):
        pack = num(r.get("packing_unit"))
        if not pack or round(qty % pack, ROUND) in (0, round(pack, ROUND)):
            return num(r.get("price_list_rate"))
    return None


def value_line(line: dict, plist: str, rows: list, unit: str, today: str) -> None:
    """The line's worth at the shelf price: its quantity's (``filled``), or all of its old stock while it is not decided."""
    qty = filled(line)[1] if line.get("part") is None else line["part"]
    price = price_of(rows, qty, unit, today)
    why = "" if price is not None else "This store has no price list" if not plist else f"No price on {plist} for a quantity of {qty:g}"
    line.update(price=price or 0, value=round((price or 0) * qty, ROUND), no_value=why[:140])


def stale(line: dict) -> bool:
    """The quantity was changed since the line was valued."""
    qty, why = filled(line)[1], line.get("no_value") or ""
    if why:                                 # it had no price for that many: another quantity may fit a pack
        return " for a quantity of " in why and not why.endswith(f" {qty:g}")
    return abs(num(line.get("price")) * qty - num(line.get("value"))) > 0.0001


def actions_of(review: dict, owner: str, blanks: bool = False, stock: dict | None = None, day: str = "", going: dict | None = None,
               approver: str = "", ordered: dict | None = None) -> tuple:
    """(the actions an approved review makes, {line: why it makes none}): one per line that needs doing, owned by the
    store's reviewer, a transfer by the ``approver`` (blank on a site that has no place to keep who approved), with the line's
    note and act-by date. ``blanks``: a blank quantity or store is worked out (0.2.0's rule; on
    0.1.0 a line with no quantity made nothing). ``stock`` {item: on hand now}: a transfer or a write-off is for no more
    than that, less what another open action already takes (``going`` {item: units}) and what customers have ordered
    (``ordered`` {item: units}), and for none left there is no action."""
    out, gone, taken = [], {}, dict(going or {})
    for ln in review.get("lines") or []:
        if ln.get("treatment") not in ACTIONABLE:
            continue
        to, qty = filled(ln) if blanks else (ln.get("to_store") or "", num(ln.get("qty")))
        if qty <= 0:
            continue
        note = ""
        if stock is not None and ln["treatment"] in (TRANSFER, WRITE_OFF):
            other, sold = taken.get(ln["item"], 0), (ordered or {}).get(ln["item"], 0)
            now = max(0.0, num(stock.get(ln["item"])) - other - sold)
            theirs = " and ".join(w for w, units in (("what another draft takes", other), ("what customers have ordered", sold)) if units)
            if now <= 0:
                gone[ln.get("name")] = (f"None left on {day}." if not theirs else f"What is left on {day} is on another draft." if not sold
                                        else f"None left on {day} besides {theirs}.")
                continue
            if now < qty:
                note, qty = f"{qty:g} approved, {now:g} in stock on {day}{f' besides {theirs}' if theirs else ''}.", now
            add(taken, ln["item"], qty)                    # the item's next line, when it was split
        out.append({"store": review["store"], "review": review["name"], "line": ln.get("name"), "item": ln["item"],
                    "treatment": ln["treatment"], "qty": qty, "to_store": to, "note": noted(ln.get("note"), note),
                    "action_owner": approver if approver and ln["treatment"] == TRANSFER else owner, "act_by": ln.get("act_by") or "",
                    "workflow_state": A_OPEN, **({"approved_by": approver} if approver else {})})
    return out, gone


def due_again(lines: list, today: datetime.date) -> bool:
    """A decided line approved after its act-by date is due a fortnight from today: its owner has not had a day to do it, and
    a *Keep* whose date has passed would hold nothing. Whether there was one."""
    late = [ln for ln in lines if ln.get("treatment") and str(ln.get("act_by") or today.isoformat())[:10] < today.isoformat()]
    for ln in late:
        ln["act_by"] = (today + datetime.timedelta(days=ACT_BY_DAYS)).isoformat()
    return bool(late)


def drafts_of(store: str, company: str, review: str, actions: list, today: str) -> list:
    """The drafts for an approved review's actions: one Stock Entry (Material Transfer) per destination store, one
    (Material Issue) for the write-offs, its heading naming the stores. Each is (doctype, body, [action indexes])."""
    out = []
    transfers = {}
    for i, a in enumerate(actions):
        if a["treatment"] == TRANSFER and a.get("to_store"):
            transfers.setdefault(a["to_store"], []).append(i)
    for to, idx in sorted(transfers.items()):
        out.append(("Stock Entry", {
            "stock_entry_type": "Material Transfer", "company": company, "posting_date": today, "docstatus": 0,
            "from_warehouse": store, "to_warehouse": to,
            "remarks": f"Aged stock sent from {store} to {to} ({review})",
            "items": [{"item_code": actions[i]["item"], "qty": actions[i]["qty"], "s_warehouse": store, "t_warehouse": to}
                      for i in idx]}, idx))
    offs = [i for i, a in enumerate(actions) if a["treatment"] == WRITE_OFF]
    if offs:
        out.append(("Stock Entry", {
            "stock_entry_type": "Material Issue", "company": company, "posting_date": today, "docstatus": 0, "from_warehouse": store,
            "remarks": f"Aged stock written off at {store} ({review})",
            "items": [{"item_code": actions[i]["item"], "qty": actions[i]["qty"], "s_warehouse": store} for i in offs]}, offs))
    return out


def taken_off(rows: list, gone: list) -> list:
    """A draft's rows once these cancelled actions' items are off it: every row of them, since whoever packs may have split an
    item over two (by batch, by carton)."""
    off = {(a.get("item"), a.get("store")) for a in gone}
    return [r for r in rows if (r.get("item_code"), r.get("s_warehouse")) not in off]


def sold_after(rows: list, since: str) -> float:
    """The units a store sold from ``since`` on, for MOST_DAYS days, less what came back: ``rows`` are the ledger's own
    (``posting_datetime``, ``moved``), a sale a minus. Never under 0: something sold before can come back after."""
    start = datetime.datetime.fromisoformat(since)
    end = start + datetime.timedelta(days=MOST_DAYS)
    return max(0.0, round(-sum(num(r.get("moved")) for r in rows if start <= datetime.datetime.fromisoformat(str(r["posting_datetime"])) < end), ROUND))


def since_then(treatment: str, units: float | None, sold: float, since: str, today: datetime.date) -> str:
    """A finished action's result in words, the figure first: a list cuts the end off. ``units``: how many arrived, or were
    marked down; None for a transfer with no draft, where no document says that anything came. With no sale yet it is no verdict until a whole day has passed after the first one."""
    if not since:
        return NOT_ARRIVED
    day = datetime.datetime.fromisoformat(since).date()
    did = "marked done by hand" if units is None else f"{units:g} {'arrived' if treatment == TRANSFER else 'marked down'}"
    on = f"{day.day} {day:%b %Y}"
    if not sold and (today - day).days < 2:
        return f"Too early to say; {did} on {on}"
    much = f"{sold:g} sold" if sold else "None sold"
    return f"{much} in {MOST_DAYS} days from {on}; {did}" if (today - day).days >= MOST_DAYS else f"{much} since {on}; {did}"


def subject(action: dict, drafted: bool = True) -> str:
    """The action's to-do, with its note. A draft can wait while the item goes on selling, so whoever submits it checks the shelf first;
    a transfer moves stock into another store, which a stock user who may see both submits. ``drafted``: the site took it."""
    said = html.escape(str(action.get("note") or "").strip())
    return _what(action, drafted) + (f". Note: {said}" if said else "")


def _what(action: dict, drafted: bool) -> str:
    what = f"{action['treatment']}: {action['qty']:g} of {action['item']} at {action['store']}"
    if action.get("to_store"):
        what = f"Transfer {action['qty']:g} of {action['item']} from {action['store']} to {action['to_store']}"
    if action["treatment"] not in (TRANSFER, WRITE_OFF):
        return what
    if not drafted:
        return what + ": no draft could be made, so do it the usual way, then close this to-do"
    if action.get("to_store"):
        return what + ": a stock user who may see both stores checks the quantity on the shelf, then submits the draft"
    return what + ": check the quantity on the shelf, then submit the draft"


def order_of(stores: list, last: dict) -> list:
    """The stores, the one whose review was refreshed longest ago (or never) first, so a short run reaches them all."""
    return sorted(stores, key=lambda s: (str(last.get(s) or ""), s))
