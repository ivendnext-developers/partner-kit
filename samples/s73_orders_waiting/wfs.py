"""S73 — *Customer back orders*: the pure core (no network), shared by the service and its tests.

An order taken at the iVendNext POS (*Order* mode, with its deposit) is a Sales Order the till made, linked from
its till order (a POS Invoice in *Order* mode, ``custom_sale_order_reference_number``). The app keeps one *Waiting line*
per undelivered line of such an order, at the store that will hand it over (the order line's warehouse: with an order
filled by another store, that store), and moves it through the app's workflow:

  Waiting              the store does not have the units for it yet.
  Stock was there      the store had the units when the line was first seen: nobody is told (the customer knew).
  In stock             the units have come in since: the store's person is told by e-mail, once.
  Customer told        the store has called the customer (the staff's own step, in Desk).
  Closed               the order line was delivered, cancelled or its order closed (why: ``closed_why``).

The retailer may add states of their own (0.3.0). A line in a state the app does not know is open, and keeps its units and
its place, until the app closes it: *Close* writes ``closed_why`` with the state, so a closed line moved on to a state of
the retailer's stays finished. From such a state the service takes *Close* alone, where the retailer's workflow has it.

Every step but *Customer told* is the service's alone (0.2.0). The Administrator holds every role, so a step with no
condition is offered to them under **Actions**: each needs ``checked_move`` naming it and the line last saved by an
installed app's own user. The site reads a condition on the line as it was before the save, so the service moves a line
in two writes (``mark``): the mark (with any other change), then the step, which clears it.

*Waiting* moves to *In stock* only when it was *Waiting* before, and *In stock* or *Stock was there* goes back to
*Waiting* when the units no longer cover it (sold to a walk-in before the call): a line is announced again when they
do. *Customer told* stays until the order is collected.

Stock at a store for an item is what is on its shelf and nobody's yet, less what other orders hold: the stock
on hand (Bin ``actual_qty``) less what its tills hold (``held_by_tills`` in ``service/app.py``: the last 14 days' sales not yet booked, and goods
paid for and not collected yet, a set's parts among them, at the store they leave), less the units other Sales Orders hold at the store (Bin ``reserved_qty`` beyond the open till orders the app
follows there: a web or Desk order). Open lines take it oldest order first, *Customer told* lines included (their units
are set aside).

The names follow the app's prefix (``use_prefix``): the kit's sample is ``PP WFS``; the App library's app is
``IVENDNEXT WFS``, and its field on the retailer's Warehouse starts with the app's id (``ivendnext_wfs_tell``).
"""

from __future__ import annotations

ROUND = 6
DELIVERED, CANCELLED, ORDER_CLOSED = "Delivered", "Cancelled", "Order closed"
LINE_FIELDS = ["name", "order_line", "sales_order", "item", "qty", "store", "ordered_on", "tell", "workflow_state",
               "closed_why"]
SO_FIELDS = ["name", "status", "docstatus", "customer", "transaction_date",
             "`tabSales Order Item`.name as row", "`tabSales Order Item`.item_code as item_code",
             "`tabSales Order Item`.warehouse as warehouse", "`tabSales Order Item`.stock_qty as stock_qty",
             "`tabSales Order Item`.delivered_qty as delivered_qty",
             "`tabSales Order Item`.conversion_factor as conversion_factor"]
INVOICE_FIELDS = ["name", "set_warehouse", "custom_sale_order_reference_number", "posting_date"]
FIRST_DAYS = 90                    # a first pass looks this far back for orders still open
OVERLAP_DAYS = 1                   # each later pass reads orders from a day before the newest order it follows

MARK = "checked_move"               # 0.2.0: the hidden field each service step's condition reads

PREFIX = "PP WFS"
LINE = STAFF = INTEGRATION = APP_ID = ""
WAITING = HAD = IN_STOCK = TOLD = CLOSED = ""
OPEN: tuple = ()
STEPS: dict = {}                   # the next state: the mark its step's condition names (the action less the prefix)


def use_prefix(prefix: str) -> None:
    """Every name from the app's prefix: PP WFS (the kit's sample) or IVENDNEXT WFS (the App library's app)."""
    global PREFIX, LINE, STAFF, INTEGRATION, APP_ID, WAITING, HAD, IN_STOCK, TOLD, CLOSED, OPEN
    PREFIX = prefix.strip().upper()
    LINE, STAFF, INTEGRATION = f"{PREFIX} Waiting Line", f"{PREFIX} Staff", f"{PREFIX} Integration"
    APP_ID = PREFIX.lower().replace(" ", "_")
    WAITING, HAD, IN_STOCK = f"{PREFIX} Waiting", f"{PREFIX} Stock was there", f"{PREFIX} In stock"
    TOLD, CLOSED = f"{PREFIX} Customer told", f"{PREFIX} Closed"
    OPEN = (WAITING, HAD, IN_STOCK, TOLD)
    STEPS.clear()
    STEPS.update({IN_STOCK: "Came in", HAD: "Had stock", WAITING: "Gone again", CLOSED: "Close"})


use_prefix(PREFIX)


def field(name: str) -> str:
    """The app's field on a record it does not own (Warehouse): its id first."""
    return f"{APP_ID}_{name}"


def num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def to_deliver(row: dict) -> float:
    """What is still to hand over on an order line, in the item's stock unit."""
    return round(num(row.get("stock_qty")) - num(row.get("delivered_qty")) * (num(row.get("conversion_factor")) or 1.0), ROUND)


def orders(rows: list) -> dict:
    """The Sales Order read (one row per order line, the child's fields named) as {order: {fields, "lines": {row: row}}}."""
    out: dict = {}
    for r in rows:
        o = out.setdefault(r["name"], {k: r.get(k) for k in ("status", "docstatus", "customer", "transaction_date")}
                           | {"lines": {}})
        if r.get("row"):
            o["lines"][r["row"]] = r
    return out


def standing(lines: list, so: dict) -> list:
    """The open lines still to hand over, each with what is left of it now. A line whose order is *On Hold* takes no part:
    iVendNext reserves nothing for it, and it stays where it is until the hold is lifted."""
    return [dict(ln, qty=to_deliver(so[ln["sales_order"]]["lines"][ln["order_line"]]))
            for ln in lines if not closing(ln, so.get(ln["sales_order"])) and so[ln["sales_order"]]["status"] != "On Hold"]


def new_lines(invoices: list, so: dict, kept: set, stock_items: set, tells: dict) -> list:
    """A new Waiting line for each undelivered stock line of a till order not yet followed (``kept``: order lines),
    oldest order first, so a pass cut short leaves no older order behind the newest one it followed."""
    out = []
    for inv in sorted(invoices, key=lambda i: (str(i.get("posting_date") or ""), str(i.get("name") or ""))):
        order = so.get(inv.get("custom_sale_order_reference_number") or "")
        if not order or order["docstatus"] != 1 or order["status"] in ("Closed", "Completed"):
            continue
        for row, r in order["lines"].items():
            left = to_deliver(r)
            if row in kept or left <= 0 or r.get("item_code") not in stock_items:
                continue
            kept.add(row)
            out.append({"order_line": row, "sales_order": inv["custom_sale_order_reference_number"],
                        "till_order": inv["name"], "customer": order["customer"], "item": r["item_code"], "qty": left,
                        "store": r.get("warehouse") or "", "selling_store": inv.get("set_warehouse") or "",
                        "ordered_on": str(order.get("transaction_date") or ""),
                        "tell": tells.get(r.get("warehouse") or "", ""), "workflow_state": WAITING})
    return out


def closing(line: dict, order: dict | None) -> str:
    """Why an open line closes now, or "" while its order line is still to hand over."""
    if not order or order["docstatus"] == 2:
        return CANCELLED
    if order["status"] == "Closed":
        return ORDER_CLOSED
    row = order["lines"].get(line["order_line"])
    if row is None:                       # an order cancelled in part at the till drops its undelivered rows
        return CANCELLED
    if to_deliver(row) <= 0 or order["status"] == "Completed":
        return DELIVERED
    return ""


def available(bins: list, held: list, lines: list) -> dict:
    """{(item, store): units}: stock on hand, less the till's sales not yet booked (``held``: the engine's own reads),
    less what other orders hold (the Sales Orders' reservation beyond ``lines``, the lines still to hand over: one just
    collected holds nothing, and counted here it would hide another order's hold)."""
    ours: dict = {}
    for ln in lines:
        k = (ln["item"], ln["store"])
        ours[k] = ours.get(k, 0.0) + num(ln["qty"])
    out: dict = {}
    for b in bins:
        k = (b.get("item_code"), b.get("warehouse"))
        others = max(0.0, num(b.get("reserved_qty")) - ours.get(k, 0.0))
        out[k] = out.get(k, 0.0) + num(b.get("actual_qty")) - others
    for s in held:
        k = (s.get("item_code"), s.get("warehouse"))
        out[k] = out.get(k, 0.0) - num(s.get("qty"))
    return out


def covered(lines: list, stock: dict) -> dict:
    """{line name: covered}: at each store, each item's units go to its open lines oldest order first."""
    out, used = {}, {}
    for ln in sorted(lines, key=lambda x: (str(x.get("ordered_on") or ""), str(x.get("name") or ""))):
        k = (ln["item"], ln["store"])
        used[k] = round(used.get(k, 0.0) + num(ln["qty"]), ROUND)
        out[ln["name"]] = used[k] <= round(stock.get(k, 0.0), ROUND)
    return out


def next_state(state: str, is_covered: bool, first_seen: bool) -> str:
    """The line's next state from its stock, or "" to stay. Staff's *Customer told* is never undone by the service."""
    if state == WAITING and is_covered:
        return HAD if first_seen else IN_STOCK
    if state in (IN_STOCK, HAD) and not is_covered:
        return WAITING
    return ""


def plan(lines: list, so: dict, stock: dict, tells: dict, fresh: set) -> list:
    """The writes for the open lines: [(name, {fields})], only what changes. ``fresh``: lines first seen this pass."""
    out = []
    for ln in lines:
        why = closing(ln, so.get(ln["sales_order"]))
        if why:
            out.append((ln["name"], {"workflow_state": CLOSED, "closed_why": why}))
    still = standing(lines, so)
    cover = covered(still, stock)
    was = {x["name"]: x for x in lines}
    for ln in still:
        before = was[ln["name"]]
        change = {}
        if round(num(before["qty"]), ROUND) != ln["qty"]:
            change["qty"] = ln["qty"]
        tell = tells.get(ln["store"], "")
        if (before.get("tell") or "") != tell:
            change["tell"] = tell
        nxt = next_state(ln["workflow_state"], cover[ln["name"]], ln["name"] in fresh)
        if nxt:
            change["workflow_state"] = nxt
        if before.get("closed_why") and ln["workflow_state"] in OPEN:
            change["closed_why"] = None    # a closed line the retailer's own step sent back: open again
        if not nxt and before.get(MARK):   # a mark a lost answer left behind, its step no longer due: cleared
            change[MARK] = None
        if change:
            out.append((ln["name"], change))
    return out


def mark(change: dict) -> list:
    """A planned change as the writes that make it: a state change is two (the mark, then the step, clearing the mark);
    anything else is one. The other changed fields ride the step, except into *In stock*: there they go first, so the
    store's person named in the same pass gets the one *Order in stock* e-mail on the step. A field changed on a line
    still *In stock* would send *newly named* about stock that is leaving, so a step out of it carries them."""
    state = change.get("workflow_state")
    if not state:
        return [change]
    lead = ("workflow_state", "closed_why") if state == IN_STOCK else tuple(change)
    first = {k: v for k, v in change.items() if k not in lead}
    step = {k: v for k, v in change.items() if k in lead}
    return [dict(first, **{MARK: STEPS[state]}), dict(step, **{MARK: None})]
