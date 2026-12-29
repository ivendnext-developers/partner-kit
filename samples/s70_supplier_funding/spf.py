"""S70 — *Promotion funding*: the pure core (no framework, no network), shared by the service and its tests.

On a promotion the retailer already made (the engine's *Promotion Bonus Buys Master*), one *PP SPF Funding* records who
pays and how: per unit sold, a share of the discount, or a fixed sum, with a cap; or, since 0.2, that nothing is funded
(``OWN``: the retailer's own promotion, judged by its results and clashes alone, never a claim). Its Desk button *Work
out* reads:

- the promotion: its dates, its items (an *Item* or an *Item Group* row on either side) and its stores (*Warehouse* rows;
  none means every store);
- what each till sale gave on it: the engine's *Transaction Promotion Bonus Buys Detail* rows in ``custom_promotions``
  on the submitted **POS Invoices**, each beside the line it names, added up by the record API's own sums (``sums_of``);
- which of those count (0.4), by the till's own rule for what a supplier pays (its *Supplier Promotion Claims* report):
  an order counts once, when it is placed; its delivery is the same goods; a changed order counts as it was last changed
  (``order_changes``); a cancelled one drops out (``cancelled_orders``); and a line sold below the promotion's own price
  (a cashier's markdown, the staff rate) is not the supplier's (``priced_by_the_promotion``);
- the returns of those sales, line by line (a few), so a unit brought back is not claimed;
- the funded items' sales (the till's, and the **Sales Invoices** not made by a till's day close) at the promotion's
  stores in its dates and in as many days just before (the lift);
- every other active promotion (the clashes).

``claim_of`` turns the promotion's rows into the claim (by store and item, the cap applied); ``results_of`` the
results; ``clashes_of`` the clash list; ``summary_of`` says it in one paragraph. ``verify``, ``record_of_press`` and
``message`` are the Desk button's, as S68's (``samples/s68_daily_flash/fls.py``, kit ``main`` ``481fe2f0``): a defect
there is a defect here — report it on the Partner Programme's board.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import time

PREFIX = "PP SPF"
FUNDING, CLAIM, FUNDED_ITEM = "PP SPF Funding", "PP SPF Claim", "PP SPF Funded Item"
DRAFT, SENT, AGREED = "PP SPF Draft", "PP SPF Sent", "PP SPF Agreed"
PROPOSED, AGREED_TERMS, ENDED = "Proposed", "Agreed", "Ended"          # the funding's own status (a field, no workflow)
SEND_MOVE = "Send"                      # 0.5: the claim's hidden checked_move, between a checked claim and its step to Sent
MARK, SENT_AS = "finished_as", "Sent"   # 0.6: what a claim that left finished as, whatever state it went on to since. The
                                        # service writes it with its own step: the site writes a state's Update Field only
                                        # for a step taken in Actions
OWN_STATUS = "Our own promotion"        # 0.4: the status the press writes on the retailer's own promotion
PER_UNIT, SHARE, FIXED = "Per unit sold", "Share of the discount", "Fixed sum"
BASES = (PER_UNIT, SHARE, FIXED)        # how a supplier pays
OWN = "Nothing (our own promotion)"     # 0.2: no supplier pays; the press works out the results and clashes, never a claim
SKEW_S = 300                    # a press stamped further than this from our clock is refused (a replay window)
EVERY_STORE = "Every store"
RESULTS = ("sales", "transactions", "units", "promo_units", "discount", "funding", "net_cost", "cost", "margin", "units_before",
           "lift", "lift_words", "forecast_units", "forecast_funding", "summary", "currency", "start_date", "end_date",
           "promotion_title")
CLAIM_FIGURES = ("units", "discount", "returned_units", "amount_before_cap", "claim_amount", "capped", "currency",
                 "period_from", "period_to", "basis", "rate", "cap", "summary")
CLAIM_NOTES = ("loose_units", "also_claimed")       # 0.11: what to settle before the claim goes; no figure of it is in the amount
CLAIM_TERMS = ("supplier", "promotion", "currency", "period_from", "period_to", "basis", "rate", "cap")     # 0.6: never other than checked


def use_prefix(prefix: str):
    """The record types under another prefix: *IVENDNEXT SPF Funding* for the library's app."""
    global PREFIX, FUNDING, CLAIM, FUNDED_ITEM, DRAFT, SENT, AGREED
    PREFIX, FUNDING, CLAIM, FUNDED_ITEM = prefix, f"{prefix} Funding", f"{prefix} Claim", f"{prefix} Funded Item"
    DRAFT, SENT, AGREED = f"{prefix} Draft", f"{prefix} Sent", f"{prefix} Agreed"


# ---- the press -----------------------------------------------------------------------------------------------------

def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the press is the retailer's, else why not. The signature is base64 HMAC-SHA256 of
    ``<timestamp>.<raw body>`` with the subscription's secret (the installer handed it back once)."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit()) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig.encode()):
        return "the signature does not match"
    return ""


def record_of_press(body: dict, kind: str = "") -> tuple[str, str]:
    """(the pressed record's name, the pressing user), or ``ValueError``. One record a press, of ``kind`` (a funding, or
    the claim for *Check and send*)."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    if len(ctx["records"]) != 1:
        raise ValueError("one record a press")
    rec = ctx["records"][0]
    if not isinstance(rec, dict) or rec.get("doctype") != (kind or FUNDING) or not isinstance(rec.get("name"), str) or not rec["name"]:
        raise ValueError("not a record this button is on")
    user = ctx.get("user")
    return rec["name"], user if isinstance(user, str) else ""


def message(body: str, level: str = "success", title: str = "Promotion funding") -> dict:
    """The answer in the extension point's closed vocabulary (title at most 60, body at most 280)."""
    return {"message": {"title": title[:60], "body": body if len(body) <= 280 else body[:279] + "…", "level": level},
            "refresh": True}


# ---- reading the answers -------------------------------------------------------------------------------------------

def _text(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def _num(v) -> float:
    """A number, or 0. The sale's promotion rows keep their amounts as text."""
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _date(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(_text(str(v or ""))[:10])
    except ValueError:
        return None


def terms_of(doc: dict) -> dict | str:
    """The funding's terms ({promotion, supplier, basis, rate, cap, items}), or the sentence that says what to fix. On
    our own promotion (``OWN``) no supplier pays: no supplier, rate or cap is needed, and none is kept."""
    name = doc.get("name") or ""
    promotion, supplier, basis = _text(doc.get("promotion")), _text(doc.get("supplier")), _text(doc.get("basis"))
    if not promotion:
        return f"{name}: choose the promotion, then press again."
    items = sorted({_text(r.get("item")) for r in doc.get("items") or [] if isinstance(r, dict) and _text(r.get("item"))})
    if basis == OWN:
        return {"promotion": promotion, "supplier": "", "basis": OWN, "rate": 0.0, "cap": 0.0, "items": items}
    if not supplier:
        return f"{name}: choose the supplier who pays, then press again."
    if basis not in BASES:
        return f"{name}: choose how the supplier pays, then press again."
    rate = {PER_UNIT: _num(doc.get("per_unit")), SHARE: _num(doc.get("share")), FIXED: _num(doc.get("fixed_sum"))}[basis]
    if rate <= 0:
        what = {PER_UNIT: "the amount a unit", SHARE: "the share of the discount", FIXED: "the fixed sum"}[basis]
        return f"{name}: fill {what}, then press again."
    return {"promotion": promotion, "supplier": supplier, "basis": basis, "rate": rate,
            "cap": max(_num(doc.get("cap")), 0.0), "items": items}


def promotion_of(master: dict, today: datetime.date) -> dict | str:
    """The promotion's dates and whether it has ended, or the sentence that says what to fix. The engine's own master:
    ``has_valid_date``, ``start_date``, ``end_date``, ``description``."""
    name = _text(master.get("name"))
    start, end = _date(master.get("start_date")), _date(master.get("end_date"))
    if master.get("has_valid_date") not in (1, "1", True) or not start or not end:
        return (f"The promotion {name} has no start and end dates: give it its dates (Has Effective Date) so its sales and "
                "its claim have a period, then press again.")
    if end < start:
        return f"The promotion {name} ends before it starts: correct its dates, then press again."
    return {"name": name, "title": _text(master.get("description")) or name, "start": start, "end": end,
            "ended": end < today, "active": master.get("active") in (1, "1", True)}


def sides(rows: list) -> tuple[set, set]:
    """({item codes}, {item groups}) of a promotion's buy and get rows (``source_type``, ``source_key``). A coupon or
    a gift card on the get side is not an item."""
    items, groups = set(), set()
    for r in rows:
        if not isinstance(r, dict):
            continue
        kind, key = _text(r.get("source_type")), _text(r.get("source_key"))
        if key and kind == "Item":
            items.add(key)
        elif key and kind == "Item Group":
            groups.add(key)
    return items, groups


def promoted_items(rows: list, group_items: dict, funded: list) -> list:
    """The items the funding counts: the promotion's items (an Item Group row stands for every item filed directly
    under it, as the engine matches it), narrowed to the funding's own items when it lists any. ``group_items``:
    {item: its item group} of the items in the promotion's groups."""
    items, groups = sides(rows)
    items |= {i for i, g in group_items.items() if g in groups}
    return sorted(items & set(funded)) if funded else sorted(items)


def stores_of(rows: list) -> list:
    """The promotion's stores (``source_type`` Warehouse, ``source``); an empty list means every store."""
    return sorted({_text(r.get("source")) for r in rows
                   if isinstance(r, dict) and _text(r.get("source_type")) == "Warehouse" and _text(r.get("source"))})


# ---- which sales count (0.4) ---------------------------------------------------------------------------------------

NOT_A_SALE = ("Delivery", "Quotation")      # POS Invoice transaction_mode: a delivery hands over an order's goods (the
# order is the sale, and carries the same promotion rows); a quotation sells nothing


def priced_by_the_promotion(line: dict, cut: float) -> bool:
    """Whether the line sold at the promotion's own price: what it sits below its list price (or the price typed below
    it) is what the promotion took off, to a cent a unit. A later cut that priced the line from the list (a cashier's
    markdown, the staff rate) leaves it deeper: the promotion gave nothing, and no supplier pays. The till's own rule
    (its ``promotion_funding.py``). ``line``: ``qty``, ``rate``, ``list_rate``, ``typed_rate``, ``rules``; ``cut``: the
    promotion's discount on the whole line. A coupon on top of the promotion also fails it, as it does at the till: the
    claim is then short, never too high."""
    listed, typed, qty = _num(line.get("list_rate")), _num(line.get("typed_rate")), abs(_num(line.get("qty")))
    if 0 < typed < listed and not _text(line.get("rules")):
        listed = typed
    return listed > 0 and abs((listed - _num(line.get("rate"))) * qty - cut) <= 0.01 * (qty + 1) + 1e-9


def sums_of(shapes: list) -> list:
    """The promotion's rows that count, added up by store and item, from the till's sales read as *shapes*: one row for
    every distinct pair of a promotion row (``store``, ``item``, ``line``: the line's idx, ``units``, ``discount``) and
    a line (``idx``, ``line_item``, ``qty``, ``rate``, ``list_rate``, ``typed_rate``, ``rules``), with ``n``, the sales
    that have it (-1 for a sale ``put_right`` takes out). A shape pairs a row with every line of its sale, so only the line
    the row names counts."""
    out: dict = {}
    for r in shapes:
        if not isinstance(r, dict) or int(_num(r.get("line"))) != int(_num(r.get("idx"))) \
                or _text(r.get("item")) != _text(r.get("line_item")) \
                or not priced_by_the_promotion(r, _num(r.get("discount"))):
            continue
        s = out.setdefault((_text(r.get("store")), _text(r.get("item"))), [0.0, 0.0])
        s[0] += _num(r.get("units")) * _num(r.get("n"))
        s[1] += _num(r.get("discount")) * _num(r.get("n"))
    return [{"store": store, "item": item, "units": u, "discount": d} for (store, item), (u, d) in sorted(out.items())]


def order_changes(changes: list, placed: dict, during: tuple, before: tuple) -> dict:
    """What changed orders do to the sums. The till books a change as a new order that names the one it replaces, and
    both stay submitted, so the replaced one is taken out. ``changes``: the orders that replace another (``name``,
    ``previous``, ``day``); ``placed``: {order: the day} of the first orders; ``during``, ``before``: the (first, last)
    day of the promotion and of the days before it.

    ``{"out": the replaced orders, "during": […], "before": […]}``: the last two are the orders changed after the
    promotion ended. Their own day is past it, so a read by day misses them: each counts in the days it was placed (or
    changed before) in, the promotion's days first."""
    by_name = {_text(c.get("name")): c for c in changes if isinstance(c, dict) and _text(c.get("previous"))}
    replaced = {_text(c["previous"]) for c in by_name.values()}
    late: dict = {"during": set(), "before": set()}
    for name, c in by_name.items():
        day = _date(c.get("day"))
        if name in replaced or not day or day <= during[1]:
            continue
        days, at, seen = [], _text(c["previous"]), {name}
        while at and at not in seen:
            seen.add(at)
            up = by_name.get(at)
            days.append(_date(up.get("day")) if up else _date(placed.get(at)))
            at = _text(up["previous"]) if up else ""
        for window, (first, last) in (("during", during), ("before", before)):
            if any(d and first <= d <= last for d in days):
                late[window].add(name)
                break
    return {"out": sorted(replaced), "during": sorted(late["during"]), "before": sorted(late["before"])}


def cancelled_orders(cancels: list, ordered: list) -> set:
    """The orders cancelled whole (as far as the funded items go) with the returns that cancelled them: neither counts.
    ``cancels``: the till's cancel returns (``name``, ``sale``: the order, ``item``, ``units``, below 0); ``ordered``: the same
    orders' lines (``name``, ``item``, ``units``). An order cancelled in part keeps counting, its return taken off."""
    left: dict = {}
    for r in ordered:
        k = (_text(r.get("name")), _text(r.get("item")))
        left[k] = left.get(k, 0.0) + _num(r.get("units"))
    for r in cancels:
        k = (_text(r.get("sale")), _text(r.get("item")))
        if k in left:
            left[k] += _num(r.get("units"))
    kept = {order for (order, _item), units in left.items() if units > 0.0005}
    gone = {order for order, _item in left} - kept
    return gone | {_text(r.get("name")) for r in cancels if _text(r.get("sale")) in gone}


def put_right(lines: list, rows: list, out: set, late: dict, during: tuple, before: tuple, items: list, stores: list) -> dict:
    """What the replaced and cancelled orders take out of the sums by day, and the orders changed after the promotion
    put in: ``{"shapes", "during", "before"}``, rows to add to the sums (what is taken out below 0), and
    ``"transactions"``, the sales to add to the count.

    ``lines``: every line of those sales (``parent``, ``day``, ``is_return``, ``idx``, ``item``, ``store``, ``sales`` and
    the prices ``priced_by_the_promotion`` reads); ``rows``: their promotion rows (``parent``, ``line``, ``store``,
    ``item``, ``units``, ``discount``); ``out``: the sales to take out, each only where its day put it in; ``late``:
    ``order_changes``'s ``during`` and ``before``; ``items``, ``stores``: what the sums read (no stores: every store)."""
    ans: dict = {"shapes": [], "during": [], "before": []}
    counted: dict = {}
    mine, rows_at = set(items), {}
    for r in rows:
        rows_at.setdefault((_text(r.get("parent")), int(_num(r.get("line")))), []).append(r)
    for x in lines:
        name, day = _text(x.get("parent")), _date(x.get("day"))
        if _text(x.get("item")) not in mine:
            continue
        if name in out:
            where = [w for w, (first, last) in (("during", during), ("before", before)) if day and first <= day <= last]
            sign = -1
        else:
            where, sign = [w for w in ("during", "before") if name in late[w]], 1
        sold = _num(x.get("is_return")) == 0
        for w in where:
            if not stores or _text(x.get("store")) in stores:
                ans[w].append({"item": x.get("item"), "store": x.get("store"), "units": sign * _num(x.get("qty")),
                               "stock": sign * _num(x.get("qty") if x.get("stock") is None else x["stock"]), "sales": sign * _num(x.get("sales"))})
                if w == "during" and sold:
                    counted[name] = sign
            if w == "during" and sold:
                ans["shapes"] += [{**x, **r, "line_item": x.get("item"), "n": sign}
                                  for r in rows_at.get((name, int(_num(x.get("idx")))), [])]
    ans["transactions"] = sum(counted.values())
    return ans


# ---- the claim's state (0.6: the retailer may add states of their own) ------------------------------------------------

def in_draft(claim: dict) -> bool:
    return claim.get("workflow_state") in (None, "", DRAFT)


def finished(claim: dict) -> bool:
    """A claim is finished once it was sent, whatever state the retailer moved it on to since. Back in *Draft* it is not:
    **Reopen** leaves the mark, and the next press clears it. Every other state is a claim still to be sent."""
    return claim.get("workflow_state") in (SENT, AGREED) or (bool(claim.get(MARK)) and not in_draft(claim))


def state_words(claim: dict) -> str:
    """The claim's state as Desk shows it: the app's own without its prefix, the retailer's as they named it."""
    return str(claim.get("workflow_state") or DRAFT).removeprefix(PREFIX + " ")[:40]


# ---- the claim -----------------------------------------------------------------------------------------------------

def returned(returns: list, lines: list, rows: list, promotion: str) -> dict:
    """{(store, item): [units, discount]} brought back of what the promotion gave, from:

    ``returns``: the return lines (``return_against``, ``source_line``: the sold line's name, ``qty``: negative);
    ``lines``: the sold lines of those sales (``parent``, ``name``, ``idx``, ``qty`` and the prices
    ``priced_by_the_promotion`` reads);
    ``rows``: those sales' promotion rows (``parent``, ``line``: the sold line's idx, ``promotion``, ``store``, ``item``,
    ``units``, ``discount``).
    A return of part of a line takes back that part of what the promotion gave on it; a return line with no sold line
    named takes nothing back, and so does a line the promotion did not price (it was never claimed)."""
    by_line = {_text(r.get("name")): r for r in lines if isinstance(r, dict)}
    rows_at: dict = {}
    for r in rows:
        if isinstance(r, dict) and _text(r.get("promotion")) == promotion:
            rows_at.setdefault((_text(r.get("parent")), int(_num(r.get("line")))), []).append(r)
    back: dict = {}
    for ret in returns:
        line = by_line.get(_text(ret.get("source_line")))
        if not line or _text(line.get("parent")) != _text(ret.get("return_against")):
            continue
        sold = _num(line.get("qty"))
        if sold <= 0:
            continue
        part = min(abs(_num(ret.get("qty"))) / sold, 1.0)   # a buy-X-get-Y return that claws back the free item's
        # discount through the bought item's line is not seen here: the claim keeps that discount (README, Limits)
        for r in rows_at.get((_text(line.get("parent")), int(_num(line.get("idx")))), []):
            if not priced_by_the_promotion(line, _num(r.get("discount"))):      # each row alone, as sums_of counts it
                continue
            b = back.setdefault((_text(r.get("store")), _text(r.get("item"))), [0.0, 0.0])
            b[0] += _num(r.get("units")) * part
            b[1] += _num(r.get("discount")) * part
    return back


def _r(x: float) -> float:
    return round(x, 6)          # the site rounds to its currency's places on save


def claim_of(terms: dict, sums: list, back: dict, items: list) -> dict:
    """The claim: its lines by store and item, and its figures.

    ``sums``: the promotion's rows on the till's sales added up by store and item (``store``, ``item``, ``units``,
    ``discount``); ``back``: ``returned``'s answer; ``items``: the funded items (a row of another item is the
    promotion's, not this supplier's; a row with no item, a sale-level discount, is never a line). Per unit sold:
    units × the amount; a share of the discount: the discount × the share; a fixed sum: the sum, with no amount by line;
    our own promotion: nothing (the units and discount still feed the results).
    Each line's amount is rounded to the cent and the claim is their sum, so the statement adds up as printed. The cap,
    when there is one, is applied to the whole claim, and its lines keep what each would have been."""
    lines: dict = {}
    wanted = set(items)
    for r in sums:
        if not isinstance(r, dict):
            continue
        store, item = _text(r.get("store")) or EVERY_STORE, _text(r.get("item"))
        if item not in wanted:
            continue
        line = lines.setdefault((store, item), {"store": store, "item": item, "units": 0.0, "discount": 0.0,
                                                "returned_units": 0.0, "amount": 0.0})
        line["units"] += _num(r.get("units"))
        line["discount"] += _num(r.get("discount"))
    for (store, item), (units, discount) in back.items():
        line = lines.get((store or EVERY_STORE, item))
        if line:
            line["units"] -= units
            line["discount"] -= discount
            line["returned_units"] += units
    basis, rate = terms["basis"], terms["rate"]
    for line in lines.values():
        line["amount"] = round({PER_UNIT: line["units"] * rate, SHARE: line["discount"] * rate / 100, FIXED: 0.0,
                                OWN: 0.0}[basis], 2)
    out_lines = [{k: (_r(v) if isinstance(v, float) else v) for k, v in line.items()}
                 for _, line in sorted(lines.items())]
    before = rate if basis == FIXED else sum(x["amount"] for x in lines.values())
    capped = bool(terms["cap"]) and before > terms["cap"]
    return {"lines": out_lines, "units": _r(sum(x["units"] for x in lines.values())),
            "discount": _r(sum(x["discount"] for x in lines.values())),
            "returned_units": _r(sum(x["returned_units"] for x in lines.values())),
            "amount_before_cap": _r(before), "claim_amount": _r(min(before, terms["cap"]) if capped else before),
            "capped": 1 if capped else 0, "basis": basis, "rate": rate, "cap": terms["cap"]}


# ---- before the claim goes (0.11) ------------------------------------------------------------------------------------

def notes_of(loose: list, fundings: list, mine: str, funded: list, stores: list, promoted_by: str) -> dict:
    """What the buyer settles before the claim goes, never in its amount: ``loose_units``, the units that came back at the
    promotion's stores in its days on a till sale that names no sale (*Return items without the sale*), so nobody can say
    what they sold at; and ``also_claimed``, who else bills this promotion's goods: another funding of it whose supplier
    agreed, and the till's own claims report where the promotion names a supplier itself (``promoted_by``).

    ``loose``: the lines below 0 added up by ``store`` (``units``); ``fundings``: the promotion's fundings, a row for each of its
    items (``name``, ``supplier``, ``basis``, ``status``, ``item``: none for every item); ``funded``: this funding's own items (none: all)."""
    units = -sum(_num(r.get("units")) for r in loose if not stores or _text(r.get("store")) in stores)
    by: dict = {}
    for r in fundings:
        if _text(r.get("name")) != mine and r.get("status") in (AGREED_TERMS, ENDED) and r.get("basis") in BASES:
            by.setdefault((_text(r.get("name")), _text(r.get("supplier"))), set()).add(_text(r.get("item")))
    names = [f"{name} ({supplier})" for (name, supplier), items in sorted(by.items())
             if not funded or not items - {""} or items & set(funded)]
    if promoted_by:
        names.append(f"the promotion's own Funded By Supplier ({promoted_by})")
    return {"loose_units": _r(max(units, 0.0)), "also_claimed": "; ".join(names)[:500]}


def notes_words(notes: dict) -> str:
    """The same in the press's answer, after the claim."""
    n, said = notes.get("loose_units") or 0, ""
    if notes.get("also_claimed"):
        first, *more = notes["also_claimed"].split("; ")
        said = f"Billed twice? See also {first}{f' and {len(more)} more' if more else ''}. "
    if n:
        said += f"{_units(n)} unit{'' if n == 1 else 's'} came back without {'its' if n == 1 else 'their'} sale: not taken off. "
    return said


# ---- the results ---------------------------------------------------------------------------------------------------

def _pct(now: float, before: float) -> float | None:
    return round((now - before) / before * 100, 1) if before else None


NOTHING_BEFORE = "No sales before"      # 0.3: the lift in words; a Percent field cannot be blank (it reads 0%)


def lift_words(lift: float | None) -> str:
    """The lift as the list and the form show it: ``+12.5%``, ``+1,999,900%``, or *No sales before* when nothing sold
    in the days before, so there is nothing to compare (the number field would read 0%). A drop under 0.05% reads
    ``+0%``, never ``-0%``."""
    if lift is None:
        return NOTHING_BEFORE
    s = f"{round(lift, 1) + 0.0:+,.1f}"
    return (s[:-2] if s.endswith(".0") else s) + "%"


def costs_of(bins: list, items: list) -> dict:
    """{(item, store): the unit cost}: the store's own valuation rate (Bin ``item_code``, ``warehouse``,
    ``valuation_rate``), and {(item, ""): the item's own} (Item ``name``, ``valuation_rate``) where a store has none."""
    out = {}
    for r in items:
        if isinstance(r, dict) and _num(r.get("valuation_rate")) > 0:
            out[(_text(r.get("name")), "")] = _num(r.get("valuation_rate"))
    for r in bins:
        if isinstance(r, dict) and _num(r.get("valuation_rate")) > 0:
            out[(_text(r.get("item_code")), _text(r.get("warehouse")))] = _num(r.get("valuation_rate"))
    return out


def cost_of(rows: list, costs: dict) -> tuple[float, bool]:
    """(what the units of these sale lines cost, whether each unit has a cost). A valuation rate is for one stock unit, so the
    cost is on ``stock`` (0.11: a box of six is six), the units as sold where a row has none."""
    cost, priced = 0.0, True
    for r in rows:
        rate = costs.get((_text(r.get("item")), _text(r.get("store")))) or costs.get((_text(r.get("item")), ""))
        n = _num(r.get("units") if r.get("stock") is None else r["stock"])
        if rate:
            cost += n * rate
        elif n:
            priced = False
    return cost, priced


def results_of(during: list, before: list, transactions: int, costs: dict, claim: dict, like: dict | None, paid: float | None = None) -> dict:
    """The promotion's results for the funded items at its stores.

    ``during``: the funded items' sale lines added up by item and store (``item``, ``store``, ``units`` as sold, ``stock``: the
    same in stock units, ``sales``: before tax), returns taken off, till and online together; ``before``: the same in as many days before (``units``);
    ``transactions``: the sales with a funded item; ``costs``: ``costs_of``'s answer (the cost of a unit is the
    store's valuation rate, else the item's, at the time of the press); ``claim``: ``claim_of``'s answer; ``like``: the
    last like promotion's funding (its ``units`` and ``funding``), or None; ``paid`` (0.10.1): what the supplier pays on
    these items alone, where the claim holds goods the offer has left out since (None: the claim). The margin is left blank
    when a unit sold has no cost."""
    rows = [r for r in during if isinstance(r, dict)]
    sales = sum(_num(r.get("sales")) for r in rows)
    units = sum(_num(r.get("units")) for r in rows)
    cost, priced = cost_of(rows, costs)
    units_before = sum(_num(r.get("units")) for r in before if isinstance(r, dict))
    funding = claim["claim_amount"]
    return {"sales": _r(sales), "transactions": int(transactions), "units": _r(units),
            "promo_units": claim["units"],
            "discount": claim["discount"], "funding": funding, "net_cost": _r(claim["discount"] - funding),
            "cost": _r(cost) if priced and rows else None,
            "margin": _r(sales - cost + (funding if paid is None else paid)) if priced and rows else None,
            "units_before": _r(units_before), "lift": _pct(units, units_before),
            "lift_words": lift_words(_pct(units, units_before)),
            "forecast_units": _r(_num((like or {}).get("units"))) if like else None,
            "forecast_funding": _r(_num((like or {}).get("funding"))) if like and claim["basis"] != OWN else None}


def window_before(start: datetime.date, end: datetime.date) -> tuple[datetime.date, datetime.date]:
    """As many days just before the promotion as it has run (up to today while it runs): its lift is measured on them."""
    days = (end - start).days + 1
    return start - datetime.timedelta(days=days), start - datetime.timedelta(days=1)


# ---- the clashes ---------------------------------------------------------------------------------------------------

def clashes_of(promotion: dict, items: list, item_groups: dict, stores: list, others: list) -> list:
    """Every other active promotion on a funded item, at one of this promotion's stores, on a day they share.

    ``others``: [{name, title, start, end (dates, or None for a promotion with no dates: every day), items, groups,
    stores}]; ``item_groups``: {item: its group} of the funded items. Every store on either side meets every store."""
    out = []
    mine = set(items)
    my_groups = {item_groups.get(i) for i in items if item_groups.get(i)}
    for o in others:
        if o["name"] == promotion["name"]:
            continue
        start, end = o.get("start") or datetime.date.min, o.get("end") or datetime.date.max
        if end < promotion["start"] or start > promotion["end"]:
            continue
        shared = sorted((mine & set(o.get("items") or [])) | {i for i in items if item_groups.get(i) in set(o.get("groups") or [])})
        if not shared and not (my_groups & set(o.get("groups") or [])):
            continue
        theirs = set(o.get("stores") or [])
        at = sorted(set(stores) & theirs) if stores and theirs else sorted(stores or theirs)
        if stores and theirs and not at:
            continue
        out.append({"promotion": o["name"], "title": (o.get("title") or o["name"])[:140],
                    "starts": start.isoformat() if o.get("start") else None,
                    "ends": end.isoformat() if o.get("end") else None,
                    "items": ", ".join(shared)[:500] or ", ".join(sorted(my_groups & set(o.get("groups") or [])))[:500],
                    "stores": ", ".join(at)[:500] if at else EVERY_STORE})
    return sorted(out, key=lambda r: (r["starts"] or "", r["promotion"]))


# ---- the words -----------------------------------------------------------------------------------------------------

def _money(x: float) -> str:
    return f"{x:,.2f}"


def _units(x: float) -> str:
    return _money(x).rstrip("0").rstrip(".")


def summary_of(promotion: dict, res: dict, claim: dict, clashes: list, currency: str, days_before: int, after: dict | None = None,
               gave: float = 0.0) -> str:
    """The results and the claim in one paragraph: the funding's and the list's words. ``days_before``: the days the
    lift is measured on (the days the promotion has run, up to its end); ``after`` (0.9, ``result.words_of``): ``year``, the change on last
    year's same days (``new``: the stores that had none), and ``used``, who used it. With it what cannot be read elsewhere in the answer comes first, which is cut at 280 characters: on
    our own promotion the net cost only repeats the discount. ``gave`` (0.10.1): the units on the promotion of goods it has left out since,
    which the units sold do not hold."""
    units = _units if after else _money
    left = f", {units(gave)} of them goods it now leaves out" if gave > 0.0005 else ""
    cur = f" {currency}" if currency else ""
    s = (f"{units(res['units'])} units sold ({units(res['promo_units'])} on the promotion{left}), {_money(res['sales'])}{cur} before tax, "
         f"{_money(res['discount'])}{cur} discount given")
    if res["lift"] is not None:
        s += f", {lift_words(res['lift'])} units on the " + ("day before" if days_before == 1 else f"{days_before} days before")
    if after and after["year"]:
        s += f" and {after['year']}" if res["lift"] is not None else f", {after['year']} units"
        s += f" on last year{after['new']}"
    own = f"No supplier funds it: net cost {_money(res['net_cost'])}{cur}"
    if after and claim["basis"] == OWN:
        return s + (f", margin {_money(res['margin'])}{cur}." if res["margin"] is not None else ".") + clash_words(clashes) + after["used"] + f" {own}."
    if claim["basis"] == OWN:           # no supplier pays: the promotion's cost is the discount it gave
        s += f". {own}"
        if res["margin"] is not None:
            s += f", margin {_money(res['margin'])}{cur}"
        s += "."
    else:
        s += f". Funding {_money(res['funding'])}{cur}"
        if claim["capped"]:
            s += f" (capped: {_money(claim['amount_before_cap'])} before the cap)"
        s += f", net cost {_money(res['net_cost'])}{cur}."
    return s + clash_words(clashes) + (after["used"] if after else "")


def clash_words(clashes: list) -> str:
    if not clashes:
        return ""
    return f" {len(clashes)} other promotion{' clashes' if len(clashes) == 1 else 's clash'}: " + \
        ", ".join(c["promotion"] for c in clashes[:3]) + (f" and {len(clashes) - 3} more" if len(clashes) > 3 else "") + "."


def not_started(promotion: dict, clashes: list) -> str:
    """The results' summary before the first day (0.8): the check has the figures."""
    return f"It starts {promotion['start']}: nothing has sold on it yet. What it will do is under Before the first day." + clash_words(clashes)


def claim_summary(promotion: dict, terms: dict, claim: dict, currency: str) -> str:
    cur = f" {currency}" if currency else ""
    how = {PER_UNIT: f"{_money(terms['rate'])}{cur} a unit on {_money(claim['units'])} units",
           SHARE: f"{terms['rate']:g}% of {_money(claim['discount'])}{cur} discount",
           FIXED: "a fixed sum"}[terms["basis"]]
    s = f"{terms['supplier']} pays {how} for {promotion['title']}, {promotion['start']} to {promotion['end']}"
    if claim["returned_units"]:
        s += f" ({_money(claim['returned_units'])} units returned taken off)"
    s += f": {_money(claim['claim_amount'])}{cur}"
    if claim["capped"]:
        s += f", capped at {_money(terms['cap'])}{cur}"
    return s + "."


def _same(a, b) -> bool:
    if isinstance(a, (int, float)) or isinstance(b, (int, float)):     # the site keeps a blank number as 0
        return abs(_num(a) - _num(b)) < 0.005
    return (a or "") == (b or "")


# Fields a site still on an earlier version lacks (lift_words since 0.3, promo_units since 0.4). The service always sends them, and such a site drops them from
# the save. The record API leaves a blank field out of a read, so such a field has a default (never blank once the site
# has it) and is compared only when the record carries it: a site not yet updated keeps its answers (an unchanged press
# still writes nothing).
NEWER = ("lift_words", "promo_units")


def changed(doc: dict, new: dict, fields, tables) -> bool:
    """Whether the new figures differ from the record's (so an unchanged press writes nothing)."""
    for k in fields:
        if k in NEWER and k not in doc:
            continue
        if k in new and not _same(doc.get(k), new.get(k)):
            return True
    for k in tables:
        old, now = doc.get(k) or [], new.get(k) or []
        if len(old) != len(now):
            return True
        for o, n in zip(old, now):
            if any(not _same(o.get(c), v) for c, v in n.items()):
                return True
    return False
