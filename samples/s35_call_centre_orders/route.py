"""S35 — *Send to store*: the pure core (no framework, no network), shared by the service and its tests.

The shop's Desk button on a draft Sales Order sends one signed POST per press (the Desk action extension point,
``desk_action/1``):

    {"point": "desk_action/1", "context": {"v": 1, "action", "label", "user", "lang",
                                           "records": [{"doctype": "Sales Order", "name", "fields": {"name", "territory"}}],
                                           "inputs": {}, "idempotency_key"}}

``verify`` checks the signature the shop puts on every call; ``walk`` walks the order's territory up the tree to the
first territory with a Serving store, and on to the first that says *Ship from* (version 1.2.0);
``need_of``, ``by_distance`` and ``choose`` pick the nearest store that holds every line, when *Ship from* asks for it;
``plan`` decides what changes on the order (the header's warehouse and every
line's, as Desk's own Set Source Warehouse does, and the new store's tax rows, version 1.3.0); ``fee_of``, ``with_fee`` and
``fee_words`` put the district's delivery fee on it (version 1.5.0); ``sent`` and ``already`` build the reply in the extension point's closed vocabulary
(a ``message``, and ``refresh`` once the order changed). ⛔ The answer never writes anything: the service writes the
order itself, with its own API key and its own rights, BEFORE it answers.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

FIELD = "pp_cco_store"   # the Serving store on Territory: the manifest's own field
FROM = "pp_cco_from"     # Ship from on Territory (1.2.0): blank takes the territory above; none above is OWN
FEE = "pp_cco_fee"       # Delivery fee rule on Territory (1.5.0): blank takes the territory above
OWN = "Its own store"                         # 1.0's routing: the territory's Serving store, stock or not
NEAREST = "The nearest store with the stock"  # the territory's store if it holds every line, else the nearest that does
SKEW_S = 300             # a request stamped further than this from our clock is refused (a replay window, not a clock)
DEPTH = 12               # territories walked up at most: a tree deeper than this is not a district tree


def use_prefix(prefix: str):
    """The fields under another prefix: ``ivendnext_cco_store`` and its two neighbours for the App library's app."""
    global FIELD, FROM, FEE
    base = prefix.lower().replace(" ", "_")
    FIELD, FROM, FEE = base + "_store", base + "_from", base + "_fee"


def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the request is the shop's, else why not. The signature is base64 HMAC-SHA256 of
    ``<timestamp>.<raw body>`` with the subscription's secret (the installer handed it back once)."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit()) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig.encode()):
        return "the signature does not match"
    return ""


def order_of(body: dict) -> str:
    """The one Sales Order the press names, or ``ValueError`` — checked before anything is read or written."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    if len(ctx["records"]) != 1:            # the button is on the form only: one order a press
        raise ValueError("one order a press")
    rec = ctx["records"][0]
    if not isinstance(rec, dict) or rec.get("doctype") != "Sales Order" or not isinstance(rec.get("name"), str) \
            or not rec["name"]:
        raise ValueError("not a sales order")
    return rec["name"]


def walk(territory: str, read) -> tuple:
    """(the store, the territory that names it, Ship from, Delivery fee rule) for ``territory``: its own Serving store, else the
    nearest one above it; the walk goes on above the store until a territory says Ship from and one names a Delivery fee rule.
    (None, None, …) when no territory up the tree names a store, or the tree loops or runs deeper than ``DEPTH``. ``read(name)`` gives one territory as a dict, or ``{}`` when it is gone (the
    walk ends there). A retailer not yet updated has neither field: every territory reads blank, and the answer is OWN and no rule."""
    seen, name, store, named_by, how, fee = set(), territory, None, None, "", None
    while name and name not in seen and len(seen) < DEPTH and not (store and how and fee):
        seen.add(name)
        row = read(name) or {}
        if not store and row.get(FIELD):
            store, named_by = row[FIELD], name
        how = how or (row.get(FROM) if row.get(FROM) in (OWN, NEAREST) else "")
        fee = fee or row.get(FEE) or None
        name = row.get("parent_territory")
    return store, named_by, how or OWN, fee


def _n(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def need_of(order: dict, non_stock=frozenset()) -> dict:
    """{item: the stock it needs, in the item's stock unit} for the lines a store ships from its own stock: a stock item's
    line (its ``stock_qty``) and a bundle's parts (``packed_items``, in the stock unit too). A supplier-delivered line or
    part, a service, a part named in ``non_stock`` and a bundle's own line (not a stock item; its parts are counted) need
    none. The same item on two lines is added up."""
    need: dict = {}
    for ln in order.get("items") or []:
        if ln.get("delivered_by_supplier") or not ln.get("is_stock_item", 1) or not ln.get("item_code"):
            continue
        q = ln.get("stock_qty")
        q = _n(q) if q is not None else _n(ln.get("qty")) * (_n(ln.get("conversion_factor")) or 1.0)
        need[ln["item_code"]] = need.get(ln["item_code"], 0.0) + q
    for p in order.get("packed_items") or []:
        if p.get("item_code") and not p.get("delivered_by_supplier") and p["item_code"] not in non_stock:
            need[p["item_code"]] = need.get(p["item_code"], 0.0) + _n(p.get("qty"))
    return {k: v for k, v in need.items() if v > 0}


def _up(name: str, tree: dict) -> list:
    """``name`` and the territories above it, nearest first (a loop or a tree deeper than DEPTH ends the list)."""
    out = []
    while name and name not in out and len(out) < DEPTH:
        out.append(name)
        name = (tree.get(name) or {}).get("parent_territory")
    return out


def by_distance(territory: str, tree: dict) -> list:
    """Every Serving store in the tree, nearest to ``territory`` first. ``tree`` is {name: {parent_territory, Serving
    store}}. Near is the shop's own tree: the stores under the order's territory, then under its parent (a neighbouring
    district), then under the territory above that, out to the whole tree; within one step the store named higher up comes
    first, then by the territory's name. A store named on two territories counts once, at its nearest."""
    mine = _up(territory, tree)
    keyed = []
    for name, row in tree.items():
        if not (row or {}).get(FIELD):
            continue
        up = _up(name, tree)
        step = next((i for i, t in enumerate(mine) if t in up), len(mine))   # how far up the order's tree they meet
        below = up.index(mine[step]) if step < len(mine) else len(up)        # how far below the meeting point it is
        keyed.append(((step, below, name), row[FIELD]))
    out = []
    for _, store in sorted(keyed):
        if store not in out:
            out.append(store)
    return out


def holds(store: str, need: dict, stock: dict) -> bool:
    """``store`` holds every line: for each item, what is in the store less what submitted orders already reserve."""
    return all(stock.get((item, store), 0.0) >= q - 1e-9 for item, q in need.items())


def choose(home: str | None, near: list, need: dict, stock: dict) -> str | None:
    """The store to ship from: the territory's own store when it holds every line, else the nearest that does; None when
    no store holds every line (the caller keeps the territory's own store, as 1.1 did)."""
    if home and holds(home, need, stock):
        return home
    return next((s for s in near if holds(s, need, stock)), None)


def routed(order: dict, store: str) -> bool:
    """The order already ships from ``store``: its header and every line. Every line, a supplier's too, as Desk's own Set
    Source Warehouse does: the shop clears the header on save when the lines' warehouses differ, so a line left on another
    warehouse would empty the header, drop the order from the store's list and make every press write it again."""
    return order.get("set_warehouse") == store and all(
        ln.get("warehouse") == store for t in ("items", "packed_items") for ln in order.get(t) or [])


def can_ship(warehouse: dict, order: dict) -> bool:
    """The Serving store can take this order's lines: a warehouse, not a group, not disabled, of the order's company.
    The shop saves a DRAFT with any of these wrong and refuses it only at submit, so the service checks first."""
    return (not warehouse.get("is_group") and not warehouse.get("disabled")
            and warehouse.get("company") == order.get("company"))


OLD_STORE = ("actual_qty", "projected_qty")   # the old store's stock figures on a line: left out, the save fills the new


def _moved(row: dict, store: str) -> dict:
    return {**{k: v for k, v in row.items() if k not in OLD_STORE}, "warehouse": store}


# ── the sales tax at the new store (1.3.0) ──────────────────────────────────
# iVendNext keeps an order's tax in two places. Each line has its Item Tax Template and that template's rates by tax
# account (``item_tax_rate``); the order has one tax row for each account, and an account with no row is not charged. The
# save works out the amounts and moves the lines to the new store's templates, but it never adds a row: Desk's form does,
# as each line is entered. So an order moved to a store with another tax account needs that account's row in the same write.


def rates(line: dict) -> dict:
    """{tax account: rate} of a line's template; an account the template marks *not applicable* is left out."""
    try:
        got = json.loads(line.get("item_tax_rate") or "{}")
    except (TypeError, ValueError):
        return {}
    return {a: float(v) for a, v in got.items() if isinstance(v, (int, float))} if isinstance(got, dict) else {}


def unpaid(order: dict) -> list:
    """The tax accounts that the order's lines are taxed on and that have no row on the order: tax nobody is charged."""
    rows = {t.get("account_head") for t in order.get("taxes") or []}
    out: list = []
    for ln in order.get("items") or []:
        out += [a for a, v in rates(ln).items() if v and a not in rows and a not in out]
    return out


def by_the_form(row: dict) -> bool:
    """A tax row as Desk's form adds it: a percentage row at rate 0, so that each line's own rate is charged. The row's own
    mark (``set_by_item_tax_template``) says nothing: the form sets it, and the saved row has it off."""
    return row.get("charge_type") == "On Net Total" and not _n(row.get("rate"))


def lost(order: dict) -> bool:
    """The order lost tax in a move (this app did that before 1.3.0): a line's account has no row, though the order has a
    row that Desk's form added. An order with no such row is another thing: someone took them off, so it is left alone."""
    return bool(unpaid(order)) and any(by_the_form(t) for t in order.get("taxes") or [])


def tax_rows(order: dict, lines: list) -> list | None:
    """The order's tax rows for ``lines`` (as they will be at the new store): every row it has, and one more for each account
    that has none, as Desk's form adds it: at rate 0, so the save takes each line's own rate. Whether the price holds the
    tax is copied from the rows of the accounts the lines are taxed on now, else from another percentage row; with none, the
    site's own default fills it.
    A rate typed on the old store's row would charge that store's tax for good: it goes to 0, the lines having their own
    (a row of the chain's own tax table, ``taxes_and_charges``, is a tax of every store and stays). None: nothing to change,
    or the order was already short of a row that nobody's form added: it is not for this app to charge tax on it."""
    rows = order.get("taxes") or []
    was, now = {a for ln in order.get("items") or [] for a in rates(ln)}, {a for ln in lines for a in rates(ln)}
    mine = [t for t in rows if by_the_form(t) or t.get("account_head") in was] or [
        t for t in rows if t.get("charge_type") == "On Net Total"]
    if unpaid(order) and not lost(order):
        return None
    old = [t for t in rows if _n(t.get("rate")) and t.get("account_head") in was - now and not order.get("taxes_and_charges")]
    have, new = {t.get("account_head") for t in rows}, []
    for ln in lines:
        for account in rates(ln):
            if account not in have:
                have.add(account)
                new.append({"charge_type": "On Net Total", "account_head": account, "description": account, "rate": 0,
                            "category": "Total", "add_deduct_tax": "Add", "set_by_item_tax_template": 1,
                            **({k: mine[0].get(k) for k in ("included_in_print_rate", "cost_center")} if mine else {})})
    return [{**t, "rate": 0} if t in old else t for t in rows] + new if new or old else None


def taxed(order: dict, line: dict) -> bool:
    """The line is charged tax today: its template has a rate on an account the order has a row for."""
    rows = {t.get("account_head") for t in order.get("taxes") or []}
    return any(v and a in rows for a, v in rates(line).items())


def typed(order: dict) -> list:
    """The tax rows with a rate of their own on the goods. A tax *On Previous Row Amount* is on another row: on a delivery fee, say."""
    return [t for t in order.get("taxes") or [] if _n(t.get("rate")) and t.get("charge_type") != "On Previous Row Amount"]


def untaxed(order: dict) -> dict | None:
    """The first line sold with no tax set for it, on an order whose tax rows charge no rate of their own: Desk leaves it
    untaxed, while a till falls back to the template on the store's Warehouse."""
    if typed(order):
        return None
    return next((ln for ln in order.get("items") or [] if ln.get("item_code") and _n(ln.get("amount")) and not ln.get("item_tax_template")), None)


def plan(order: dict, store: str, tax: dict | None = None) -> dict:
    """The write that sends ``order`` to ``store``: the header's warehouse, and every line as it was read with its
    warehouse changed (and the old store's stock figures left out: the save fills them only when empty). A table is
    written whole (a row left out is deleted), so EVERY line goes back. ``tax`` is {line name: its Item Tax Template and
    rates at the new store}, as iVendNext answers them; the tax rows the new store needs go in the same write."""
    lines = [{**_moved(ln, store), **(tax or {}).get(ln.get("name"), {})} for ln in order.get("items") or []]
    out = {"set_warehouse": store, "items": lines}
    rows = tax_rows(order, lines)
    if rows:
        out["taxes"] = rows
    if order.get("packed_items"):   # a bundle's parts: the shop fills a packed row's warehouse only when it is empty,
        out["packed_items"] = [_moved(p, store) for p in order["packed_items"]]   # so they would stay behind
    return out


# ── the delivery fee (1.5.0) ────────────────────────────────────────────────
# iVendNext works a fee out itself: a save of an order that names one of Desk's own Shipping Rules adds that rule's charge row, or
# corrects it. A rule left on the order is copied to each delivery note and invoice and charged there again in full, so an order
# delivered in two parts would be billed twice; the row alone is shared between them. So the press leaves the rule on for one save,
# then takes it off: the row stays. The app works no amount out.
RULE = ["name", "label", "disabled", "shipping_rule_type", "company", "account", "cost_center", "calculate_based_on", "shipping_amount"]


def unusable(rule: dict | None, order: dict) -> str:
    """Why a Shipping Rule may not go on this order, or "". None: it is gone; empty: the app may not read it. The site would take
    a disabled rule, and another company's too, whose account then stops every later save of the order."""
    if rule is None:
        return "no longer there"
    if not rule:
        return "not readable by the app"
    if rule.get("disabled"):
        return "disabled"
    if rule.get("shipping_rule_type") != "Selling":
        return "not a Selling rule"
    return "" if rule.get("company") == order.get("company") else "another company's"


def fee_of(order: dict, named: str | None, rules: dict) -> dict:
    """What this press does about the fee. ``named``: the district's rule; ``rules``: {name: that rule and the order's own, as read}.
    ``why``: *set* (the district's rule goes on for one save) · *kept* (a rule the agent chose: its fee stays, the rule comes off) ·
    *none* (the agent chose a rule of 0, the no-fee rule: it stays, and no press adds a fee) · *unused* (a rule the site would charge
    wrongly) · *uncovered* (other districts have a rule, this one has none)."""
    own = order.get("shipping_rule")
    if own and not unusable(rules.get(own), order):     # the agent's own choice; the district's own on it is a press cut short
        if rules[own].get("calculate_based_on") == "Fixed" and not _n(rules[own].get("shipping_amount")):
            return {"why": "none", "rule": own}
        if own != named:
            return {"why": "kept", "rule": own, "row": rules[own], "next": bool(named) and not unusable(rules.get(named), order)}
    rule = named or own
    if not rule:
        return {"why": "uncovered"}
    bad = unusable(rules.get(rule), order)
    return {"why": "unused", "rule": rule, "bad": bad} if bad else {"why": "set", "rule": rule, "row": rules[rule]}


def refused(fee: dict) -> dict:
    """``fee`` when the site would not save the order with its rule: the order goes without it."""
    return {"why": "refused", "rule": fee["rule"]}


def charges(order: dict, account: str | None = None) -> list:
    """The order's fixed charge rows (on ``account``, or all): a delivery fee is one of them."""
    return [t for t in order.get("taxes") or [] if t.get("charge_type") == "Actual" and account in (None, t.get("account_head"))]


def with_fee(body: dict, order: dict, fee: dict | None) -> dict:
    """``body`` (what the press writes, or nothing) with the fee's rule put on, or taken off when it may not be used. The one charge
    row that the rule will fill takes the rule's name when it has another (the district changed): the site changes its amount alone.
    A rule with no cost center fills the row on the company's own."""
    if not fee or fee["why"] in ("none", "uncovered"):
        return body
    if fee["why"] in ("unused", "refused"):
        return {**body, "shipping_rule": ""} if order.get("shipping_rule") else body
    row, out = fee["row"], {**body, "shipping_rule": fee["rule"]}
    was = charges(order, row.get("account"))
    if len(was) == 1 and row.get("cost_center") in (None, "", was[0].get("cost_center")) and was[0].get("description") != row.get("label"):
        out["taxes"] = [{**t, "description": row.get("label")} if t.get("name") == was[0].get("name") and t.get("name") else t
                        for t in body.get("taxes") or order["taxes"]]
    return out


def money(v) -> str:
    """An amount as a person reads it: two decimals, three for a currency that has them."""
    return f"{_n(v):.2f}" if round(_n(v), 2) == round(_n(v), 3) else f"{_n(v):.3f}"


def fee_words(fee: dict | None, order: dict, saved: dict, off: bool = True) -> dict:
    """What the agent reads about the fee: ``do`` (what they must do next), ``said`` (the fee), ``moved`` (the fee changed the
    total). ``order`` as it was, ``saved`` as it is; ``off``: no rule of this press is left on it."""
    if not fee:
        return {}
    why, rule = fee["why"], fee.get("rule")

    def named(rows):
        return " and ".join(f"{t.get('description') or t.get('account_head')} {money(t.get('tax_amount'))}" for t in rows)
    if why in ("set", "kept"):
        account = fee["row"].get("account")
        was, now = charges(order, account), charges(saved, account)
        if now:
            amount, before = sum(_n(t.get("tax_amount")) for t in now), sum(_n(t.get("tax_amount")) for t in was)
            other = [t for t in charges(saved) if t not in now and _n(t.get("tax_amount"))]
            do = "" if off else "The delivery fee is on the order. Press Send to store once more before you submit it. "
            if len(now) > 1:
                do += f"This order has two charges on the delivery fee's account: {named(now)}. Delete the one that is not the delivery fee. "
            if len(now) > 1:        # which of them is the fee, the agent must say: no amount is read out
                said = ""
            elif why == "kept":
                said = f"The fee of {rule}, which you chose, was kept: {money(amount)}. " + ("The next press sets the district's fee. " if fee["next"] and off else "")
            elif before and amount != before:
                said = f"Delivery fee is now {money(amount)} (was {money(before)}). "
            else:
                said = f"Delivery fee {money(amount)} ({rule}). "
            more = f"It also carries {named(other)}: delete it if it is a delivery fee too. " if other else ""
            if not was:             # the fee is new beside another charge: two fees, if the agent does not look
                do, more = do + more, ""
            return {"do": do, "said": said + more,
                    "moved": amount != before}
        why = "refused"         # the site took the save and charged nothing: never said as a fee
    left = [t for t in charges(saved) if _n(t.get("tax_amount"))]
    if why == "none":
        return {"do": "", "said": f"This order has your rule {rule}: no delivery fee. " + (
            f"It carries {named(left)}: delete it if it is an old delivery fee. " if left else ""), "moved": False}
    add = f"It carries {named(left)}: check that it is the right delivery fee" if left else "Add the fee yourself"
    if why == "uncovered":
        do = f"No delivery fee rule covers {order.get('territory')}. {add}, and ask your manager to set Delivery fee rule on the district. "
    else:
        do = (f"The delivery fee was not added: the rule {rule} is {fee['bad']}. " if why == "unused" else
              f"The delivery fee was not added: iVendNext would not take the rule {rule} on this order. ") + f"{add}, and tell your manager. "
    return {"do": do, "said": "", "moved": False}


def _fit(text: str, most: int = 280) -> str:
    """The extension point's limit on a message's body (280): a long store or territory name is cut, never refused."""
    return text if len(text) <= most else text[: most - 1] + "…"


def _lines(n: int) -> str:
    return f"{n} line{'s' if n != 1 else ''}"


TOTALS = ("grand_total", "rounded_total")


def total_moved(before: dict, after: dict) -> tuple | None:
    """(was, now) when the shop's save changed what the customer pays: a store's own item tax or a price limited to a
    warehouse applies when the warehouse changes. None when the totals are as they were (or the shop did not say)."""
    for k in TOTALS:
        if k in after and before.get(k) != after.get(k):
            return before.get(k), after.get(k)
    return None


def _for(order: dict, named_by: str) -> str:
    return (f"the store for {named_by}" if named_by == order.get("territory")
            else f"the store for {named_by}, which {order.get('territory')} is part of")


STOCKED = "nearest"     # ``why`` for a store chosen because it holds the stock (its own store short of it)
OWN_OUT = "own-out"     # ``why`` for a store chosen for its stock when its own store cannot ship (group, disabled, other company)
SHORT = "short"         # ``why`` when no store holds every line and the territory's own store is kept


NO_TAX = "This order carries no sales tax. If the customer owes tax, delete its lines and add them again before you submit it. "
SHORT_OF_TAX = "Its sales tax is not complete. Do not submit it: press Send to store again. "


def _tax_note(order: dict) -> str:
    """What the agent must know about the tax of an order as saved: "" when each line's tax is on it."""
    if lost(order):
        return SHORT_OF_TAX
    lines = order.get("items") or []
    if unpaid(order) and not any(taxed(order, ln) for ln in lines):
        return NO_TAX
    named = {a for ln in lines for a in rates(ln)}      # a rate typed on a row of its own: another store's tax, or a fee
    extra = next((t for t in typed(order) if t.get("account_head") not in named), None)
    return (f"It charges {extra['account_head']} at {_n(extra['rate']):g}%, typed on the order. If that is another store's tax, correct it and "
            "save. ") if extra and not order.get("taxes_and_charges") else ""


def not_set(store: str, item: str) -> str:
    """The note for an order with no tax on ``item`` at a store whose tills charge it."""
    return (f"There is no sales tax on {item}: {store}'s tills charge it, but it is not set on the item or its item group. Ask your "
            "manager before you submit this order. ")


def _total(moved: tuple | None, fee: dict, blame: str = "") -> str:
    """The new total; ``blame`` says why it moved, and is left out when the fee moved it."""
    if not moved:
        return ""
    was, now = map(money, moved) if fee else moved
    return f"Its total is now {now} (was {was})" + (". " if fee.get("moved") or not blame else blame)


def sent(order: dict, store: str, named_by: str | None, saved: dict | None = None, why: str = "", note: str = "", fee: dict | None = None) -> dict:
    """The reply once the order was written: the form reloads and shows the store. If the save changed the total (the
    store's own tax or prices), the agent is told before the customer hangs up. ``why``: STOCKED when the store was chosen
    for its stock (``named_by`` is then the territory whose store had not got it, or None), SHORT when no store holds
    every line and the territory's own store took it. ``fee``: ``fee_words``."""
    fee, short, n = fee or {}, "", len(order.get("items") or [])
    if why in (STOCKED, OWN_OUT):
        body = f"This order and its {_lines(n)} now ship from {store}, the nearest store with every line in stock"
        if named_by:
            body += f" (the store for {named_by} {'has not' if why == STOCKED else 'cannot ship it'})."
        else:
            body += "."
    elif why == SHORT:
        short = "No store has every line in stock. "
        body = f"This order and its {_lines(n)} now ship from {store}, {_for(order, named_by)}."
    else:
        body = f"This order and its {_lines(n)} now ship from {store}, {_for(order, named_by)}."
    moved = total_moved(order, saved or {})
    note = note or _tax_note(saved or {})
    do = fee.get("do", "")
    total = _total(moved, fee, ": the store's own tax or prices apply. ")
    body = note + do + (short + fee["said"] + total if fee else total + short) + body
    return {"refresh": True, "message": {"title": "Check the sales tax" if note else "Check the delivery fee" if do else "Sent to store", "body": _fit(body),
                                         "level": "warning" if note or do or (moved and not fee.get("moved")) or why in (SHORT, OWN_OUT) else "success"}}


def put_right(order: dict, store: str, saved: dict, fee: dict | None = None) -> dict:
    """The reply when an order that already ships from its store had lost its tax, and has it again."""
    fee, note, moved = fee or {}, _tax_note(saved), total_moved(order, saved)
    body = note or "This store's sales tax was missing from the order, and it is on it now. "
    body = fee.get("do", "") + body + fee.get("said", "") + _total(moved, fee) + f"It ships from {store}, as before."
    return {"refresh": True, "message": {"title": "Check the sales tax" if note else "Check the delivery fee" if fee.get("do") else "Sales tax added", "body": _fit(body),
                                         "level": "warning"}}


def already(store: str, named_by: str | None, why: str = "", order: dict | None = None, note: str = "", fee: dict | None = None,
            was: dict | None = None) -> dict:
    """The reply when the order already ships from its store. ``was``: the order before a save that this press made for the
    fee alone; with none, nothing was written."""
    fee, note = fee or {}, note or _tax_note(order or {})
    if why in (STOCKED, OWN_OUT):
        body = f"This order already ships from {store}, the nearest store with every line in stock. "
    else:
        body = f"This order already ships from {store}, the store for {named_by}. "
        if why == SHORT:            # a call-back to see whether the stock came in: it has not
            body = "No store has every line in stock. " + body
    do, moved = fee.get("do", ""), total_moved(was, order or {}) if was else None
    body = note + do + fee.get("said", "") + _total(moved, fee) + body + ("" if was else "Nothing changed.")
    return {**({"refresh": True} if was else {}),
            "message": {"title": "Check the sales tax" if note and was else "Check the delivery fee" if do else "Already with its store", "body": _fit(body.rstrip()),
                        "level": "warning" if note or do or why == SHORT else "info"}}
