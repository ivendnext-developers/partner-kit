"""S61 — *Consignment payouts*: the pure core (no framework, no network), shared by the service and its tests.

The retailer's two Desk buttons on a draft payout (the Desk action extension point, ``desk_action/1``) each send one
signed POST per press:

    {"point": "desk_action/1", "context": {"v": 1, "action", "label", "user", "lang",
                                           "records": [{"doctype": "PP CSG Payout", "name", "fields": {"name"}}],
                                           "inputs": {}, "idempotency_key"}}

``verify`` checks the signature the retailer's site puts on every call; ``payout_of`` takes the press's one payout;
``work_out`` turns the consignor's items, their sale lines, those sales' headers and the lines other payouts already hold
into the payout's lines; ``check_to_pay`` compares a payout's lines with what a work-out gives now, before the service
marks it paid; the ``*_answer`` functions build the reply in the extension point's closed vocabulary. ⛔ The answer never
writes anything: the service writes the payout itself, with its own API key and its own rights, BEFORE it answers.

**A supplier as consignor** (1.2.0): a consignor may name a Supplier and take *Cost per unit sold* terms instead of *Share of
the sale*. Its line is then paid at the agreed cost, the supplier's buying Item Price for the item in the item's stock unit
and the company's currency, valid on the sale's date (the price for one unit; of those the latest *Valid from* wins), times the units sold in the stock unit
(``stock_qty``); a return's units are negative. **A return is taken back at what its sale was paid at** (a cost since
1.6.1, a share since 1.6.3): paid 40.00 at 40%, the share now 50%, the return takes off 40.00. The sale line's tax (``tax_amount``, in the company's currency) is shown
beside each line and is never part of what is owed. Terms left blank are a share, as before.

A **sold line** is a line of a submitted till sale (POS Invoice) or of a submitted Desk invoice that is not the till
day's combined invoice (Sales Invoice, ``is_consolidated`` 0: the combined invoice repeats the till's lines), in the
payout's company, dated from the consignor's *Consigned since* to the payout's *Up to*. Its amount is ``base_net_amount``: after discounts, before tax, in the
company's currency. A return's line is negative. A sale's line (its ``sale_row``) on any payout that is not Cancelled is never put on another.
**An order is paid once, when its goods are handed over** (1.5.0). The till books an order as a POS Invoice in mode *Order*, a
change of it as another, and the hand-over as a third in mode *Delivery*; none of them is the sale (``NOT_SOLD``). The
hand-over also books a Sales Invoice of its own (``is_consolidated`` 0): that is the sale, and its line is the one paid. A
sale paid in full at the till and handed over later has no such invoice: the sale's own line is paid, on its own day. The
product's own rule: its till day's closing and its *Total POS Sales* count the same lines.
**Settled by balance:** for each sale line this consignor was paid on (lines of their PAID payouts in the company), the
parts add up to what they were paid on it. When the sale is cancelled, or the line was never a sale (a till order or its
delivery, which the versions before 1.5.0 paid beside the invoice), and that balance is not 0, one line settles it:
*Taken back* (the balance, negative) or *Correction* (positive: a take-back was paid and the payout that paid the sale
was cancelled since, or a paid return's own invoice was cancelled). Its key (``sale_line``) is the sale line's with ``/``
and the count of paid lines after it: unique within a payout (two payouts may reuse one; nothing keys on it across
payouts, where ``sale_row`` is the hold).
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import time
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

PREFIX = "PP CSG"
CONSIGNOR, PAYOUT, LINE = "PP CSG Consignor", "PP CSG Payout", "PP CSG Payout Line"
FIELD = "pp_csg_"                       # the prefix of the two fields on Item: <FIELD>consignor, <FIELD>share
DRAFT, PAID, CANCELLED = "PP CSG Draft", "PP CSG Paid", "PP CSG Cancelled"
PAYING = "PP CSG Paying"             # 1.3.0: an accounts role's Pay step; the service's check then moves it on
PAID_MOVE, NOT_PAID = "Paid", "Not paid"   # 1.4.0: the checked_move the service writes before its own step
HOOK = "PP CSG Pay check"            # the step's webhook: its name is its secret's name at connect
LOCK_RULE = "PP CSG payout locked once paid"
SALE_TYPES = ("POS Invoice", "Sales Invoice")
ORDER, DELIVERY = "Order", "Delivery"
NOT_SOLD = (ORDER, DELIVERY, "Quotation")  # a POS Invoice's transaction_mode: an order (and its changes and its cancel), its
                                         # hand-over, a quotation. What the hand-over sold is on its own Sales Invoice
SALE, RETURN, TAKEN_BACK, CORRECTION = "Sale", "Return", "Taken back", "Correction"
SHARE_TERMS, COST_TERMS = "Share of the sale", "Cost per unit sold"
SETTLE_DAYS = 120                        # a paid payout's counted lines are checked for this many days after its pay
SKEW_S = 300                             # a request stamped further than this from our clock is refused (a replay window)
MOST_LINES = 500                         # a payout's lines, oldest first; the rest wait for the next payout
CENT = Decimal("0.01")
LINE_FIELDS = ("sale_type", "sale", "sale_row", "sale_line", "kind", "posting_date", "item_code", "item_name", "qty",
               "sale_amount", "share", "payout", "unit_cost", "tax_amount")
COMPARED = ("sale_type", "sale", "sale_row", "kind", "item_code", "sale_amount", "share", "payout", "unit_cost")


def use_prefix(prefix: str):
    """Every name under another prefix: *IVENDNEXT CSG Payout* and the field ``ivendnext_csg_consignor`` for the library's app."""
    global PREFIX, CONSIGNOR, PAYOUT, LINE, FIELD, DRAFT, PAID, CANCELLED, PAYING, HOOK, LOCK_RULE
    PREFIX = prefix
    CONSIGNOR, PAYOUT, LINE = f"{prefix} Consignor", f"{prefix} Payout", f"{prefix} Payout Line"
    FIELD = prefix.lower().replace(" ", "_") + "_"
    DRAFT, PAID, CANCELLED = f"{prefix} Draft", f"{prefix} Paid", f"{prefix} Cancelled"
    PAYING, HOOK = f"{prefix} Paying", f"{prefix} Pay check"
    LOCK_RULE = f"{prefix} payout locked once paid"


def stands(payout: dict) -> str:
    """Where a payout stands, whatever steps the retailer added to the workflow (1.6.0). A state of theirs after *Paid* is
    still Paid: the payout carries what the service wrote as it paid it (*Lines paid*), with no check under way (``checked_move`` empty). Any other state of theirs comes back by its name: that payout is open."""
    st = payout.get("workflow_state") or DRAFT
    if st not in (DRAFT, PAYING, PAID, CANCELLED) and payout.get("lines_paid") and not payout.get("checked_move"):
        return PAID
    return st


def is_open(payout: dict) -> bool:
    """Not finished: never a list of the open states, so a payout in a state the app does not know keeps its place."""
    return stands(payout) not in (PAID, CANCELLED)


def step_name(state: str) -> str:
    """A state as Desk shows it: *Paying*, or the retailer's own name."""
    return state.removeprefix(PREFIX + " ")


def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the request is the retailer's site's, else why not. The signature is base64 HMAC-SHA256 of
    ``<timestamp>.<raw body>`` with the subscription's secret (the installer handed it back once)."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit() and len(ts) <= 20) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig.encode()):
        return "the signature does not match"
    return ""


def verify_hook(raw: bytes, signature: str | None, secret: str) -> str:
    """``""`` when a webhook's call is the retailer's site's: base64 HMAC-SHA256 of the raw body with the webhook's secret
    (the kit's receiver, samples/s1_warranty/service/receiver.py: a defect there is a defect here)."""
    if not signature:
        return "no signature"
    want = base64.b64encode(hmac.new(secret.encode(), raw, hashlib.sha256).digest())
    return "" if hmac.compare_digest(want, signature.strip().encode()) else "the signature does not match"


def payout_of(body: dict) -> tuple[str, str]:
    """(the payout's name, the pressing user), or ``ValueError`` — checked before anything is read or written."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    if len(ctx["records"]) != 1:
        raise ValueError("one payout a press")
    rec = ctx["records"][0]
    if not isinstance(rec, dict) or rec.get("doctype") != PAYOUT or not isinstance(rec.get("name"), str) or not rec["name"]:
        raise ValueError("not a payout")
    user = ctx.get("user")
    return rec["name"], user if isinstance(user, str) else ""


def consignor_of(body: dict) -> tuple[str, str]:
    """(the consignor's name, the pressing user) from a press of *Work out a payout* on a consignor, or ``ValueError``."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    if len(ctx["records"]) != 1:
        raise ValueError("one consignor a press")
    rec = ctx["records"][0]
    if not isinstance(rec, dict) or rec.get("doctype") != CONSIGNOR or not isinstance(rec.get("name"), str) or not rec["name"]:
        raise ValueError("not a consignor")
    user = ctx.get("user")
    return rec["name"], user if isinstance(user, str) else ""


def owed_words(v, currency: str = "") -> str:
    """An amount as the payout's summary says it: *6,400.00 KES*."""
    return f"{float(v or 0):,.2f} {currency}".strip()


def date_of(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def day_words(d: datetime.date) -> str:
    return f"{d.day} {d.strftime('%b')} {d.year}"


def asked_on(d: datetime.date) -> str:
    """The end of the summary of a draft that *Work out a payout* dated itself."""
    return f" Sales up to {day_words(d)}, the day it was last asked for."


def dated_by_the_button(payout: dict, ours: tuple) -> bool:
    """Whether *Sales up to* is still the day *Work out a payout* gave the draft (1.6.3), so its next press may move it to
    today: the summary names that day, or (a draft of an earlier version) an installed app's user, ``ours``, made it and it has
    the day it was made on, a day more or less for the site's clock. A day a person gave the draft is theirs."""
    day, made = date_of(payout.get("up_to")), date_of(payout.get("creation"))
    return bool(day) and (asked_on(day) in str(payout.get("summary") or "") or bool(
        made and abs((made - day).days) <= 1 and str(payout.get("owner") or "").lower().endswith(ours)))


def money(v) -> Decimal | None:
    """An amount as the site sent it, exactly (never through a float's rounding), or None when it is not one."""
    if isinstance(v, bool) or not isinstance(v, (int, float, str, Decimal)):
        return None
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def share_of(v) -> Decimal | None:
    """A share in percent: above 0 and at most 100; blank or 0 is None (the consignor's own share applies)."""
    d = money(v) if v not in (None, "") else Decimal(0)
    if d is None or d < 0 or d > 100:
        raise ValueError
    return d if d > 0 else None


def payout_amount(amount: Decimal, share: Decimal) -> Decimal:
    """The consignor's part of one line, to the cent, half away from zero (a return's part is the same, negative)."""
    return (amount * share / 100).quantize(CENT, rounding=ROUND_HALF_UP)


def is_cost(terms) -> bool:
    """The consignor is paid an agreed cost per unit sold, not a share (blank terms are a share)."""
    return str(terms or "").strip() == COST_TERMS


def cost_amount(qty: Decimal, unit_cost: Decimal) -> Decimal:
    """What one line owes at the agreed cost: the units sold times the cost, to the cent, half away from zero."""
    return (qty * unit_cost).quantize(CENT, rounding=ROUND_HALF_UP)


def cost_on(prices: list[dict], day: datetime.date, uom: str, currency: str) -> tuple[Decimal | None, str]:
    """(the agreed cost per stock unit on ``day``, or None and why). ``prices``: the supplier's buying Item Prices for one
    item. A price counts in the item's stock unit (or with no unit) and in the company's currency, valid on the day.
    **What one unit costs** (1.6.1): a price with no *Packing Unit* above 1 comes first, as the site's own price lookup
    takes it for one unit, and of those the latest *Valid from*. A price by the pack counts only on a day with no
    price for one unit, and then the smallest pack's. Two that differ, for the same pack and from the same day: none."""
    valid, other_money = [], False
    for p in prices:
        start, end = date_of(p.get("valid_from")), date_of(p.get("valid_upto"))
        rate = money(p.get("price_list_rate"))
        if rate is None or rate < 0 or (start and start > day) or (end and end < day):
            continue
        if p.get("uom") and uom and p.get("uom") != uom:
            continue
        if currency and p.get("currency") and p.get("currency") != currency:
            other_money = True
            continue
        pack = money(p.get("packing_unit") or 0) or 0
        valid.append(((-pack if pack > 1 else 0, start or datetime.date.min), rate))
    if not valid:
        return None, "currency" if other_money else "none"
    top = max(s for s, _ in valid)
    rates = {r for s, r in valid if s == top}
    return (rates.pop(), "") if len(rates) == 1 else (None, "two")


def _key(row: dict) -> str:
    return str(row.get("sale_line") or "")


def _row(row: dict) -> str:
    return str(row.get("sale_row") or row.get("sale_line") or "").split("/")[0]


def holds_of(rows: list[dict], states: dict[str, str], this: str) -> dict[str, str]:
    """The sale lines other payouts hold: ``{sale_row: the holding payout}``, a PAID payout first. A Cancelled payout
    holds none, and this payout's own lines are not a hold on itself."""
    out = {}
    for r in rows:
        p, k = r.get("parent"), _row(r)
        st = states.get(p)
        if not k or not p or p == this or st is None or st == CANCELLED:
            continue
        if k not in out or st == PAID:
            out[k] = p
    return out


def work_out(consignor_share, items: dict, lines: list[dict], heads: dict, holds: dict, settled: list[dict],
             company: str, up_to: datetime.date, since: datetime.date | None = None, terms: str = "",
             prices: dict | None = None, currency: str = "", taxes: dict | None = None,
             supplier: str = "") -> tuple[list[dict], str]:
    """(every line the consignor is owed now, oldest first; or ``[]`` and the words saying why not).

    ``items``: ``{item code: {"item_name", "share"}}`` (the consignor's items, their own share as the site holds it);
    ``lines``: sale lines, each ``{"sale_type", "name", "parent", "item_code", "item_name", "qty", "base_net_amount"}``;
    ``heads``: ``{(sale type, sale): {"docstatus", "company", "posting_date", "is_return", "is_consolidated",
    "transaction_mode"}}`` (the mode on a POS Invoice only), for these lines' sales and the settled lines' sales; ``holds``: ``holds_of`` for these lines (any consignor's payouts);
    ``settled``: the lines of THIS consignor's PAID payouts in the company; ``since``: the consignor's *Consigned since*,
    before which no sale is theirs (an item named to them later keeps its earlier sales off their payouts).
    ``terms``: the consignor's terms; at *Cost per unit sold*, ``prices`` is ``{item code: [the supplier's buying Item
    Prices]}``, each line's ``stock_qty`` counts the units and ``items`` carry ``stock_uom``; ``currency`` is the
    company's; ``taxes``: ``{sale line: its tax in the company's currency}``, shown and never owed. A return's line carries
    ``paid_share`` or ``paid_cost``: what a paid payout paid its sale at. A sale on no paid payout has neither, so it and its
    return both take what is agreed now."""
    cost, prices, taxes = is_cost(terms), prices or {}, taxes or {}
    shares = {}
    if cost:
        if not supplier:
            return [], ("Choose the supplier on the consignor first: at Cost per unit sold, the supplier's buying prices "
                        "are the agreed costs.")
        shares = {code: Decimal(0) for code in items}
    else:
        try:
            own = share_of(consignor_share)
        except ValueError:
            return [], "The consignor's share must be a percent above 0 and at most 100."
        if own is None:
            return [], "The consignor has no share yet: fill it on the consignor, then work the payout out again."
        for code, it in items.items():
            try:
                shares[code] = share_of((it or {}).get("share")) or own
            except ValueError:
                return [], f"The consignor's share on item {code} must be a percent from 0 to 100."
    out, missing = [], []
    for ln in lines:                 # what sold: each submitted line once, in the window, on no other payout
        code, typ = ln.get("item_code"), ln.get("sale_type")
        head = heads.get((typ, ln.get("parent")))
        day = date_of((head or {}).get("posting_date"))
        if code not in shares or typ not in SALE_TYPES or not head or not ln.get("name") or not day:
            continue
        if head.get("docstatus") != 1 or head.get("company") != company or day > up_to or (since and day < since) \
                or (typ == "Sales Invoice" and head.get("is_consolidated")) or head.get("transaction_mode") in NOT_SOLD:
            continue
        key = str(ln["name"])
        amount = money(ln.get("base_net_amount"))
        if key in holds or amount is None:
            continue
        share, unit_cost, qty = shares[code], None, ln.get("qty") or 0
        # 1.6.3: a return takes back what its sale was PAID at, whatever the share, the price or the terms are now
        paid_share, paid_cost = money(ln.get("paid_share")), money(ln.get("paid_cost"))
        if paid_cost or (cost and not paid_share):     # a return is priced on the day its units were sold (its sale's date)
            units = money(ln.get("stock_qty") if ln.get("stock_qty") not in (None, "") else ln.get("qty"))
            uom = (items.get(code) or {}).get("stock_uom") or ""
            priced = date_of(ln.get("origin_date")) or date_of(head.get("origin_date")) or day
            unit_cost, why = (paid_cost, "") if paid_cost else cost_on(prices.get(code) or [], priced, uom, currency)
            if units is None or unit_cost is None:
                missing.append((code, priced, uom, why))
                continue
            part, qty, share = cost_amount(units, unit_cost), float(units), Decimal(0)
        else:
            share = paid_share or share
            part = payout_amount(amount, share)
        tax = money(taxes.get(key))
        out.append({"sale_type": typ, "sale": ln["parent"], "sale_row": key, "sale_line": key,
                    "kind": RETURN if head.get("is_return") else SALE, "posting_date": day.isoformat(),
                    "item_code": code, "item_name": ln.get("item_name") or (items.get(code) or {}).get("item_name") or "",
                    "qty": qty, "sale_amount": amount, "share": share, "payout": part,
                    "unit_cost": unit_cost, "tax_amount": tax.quantize(CENT) if tax is not None else None})
    if missing:
        return [], _no_cost(missing, supplier, currency)
    paid: dict[str, list[dict]] = {}
    for r in settled:                # what this consignor was paid, sale line by sale line
        if _row(r):
            paid.setdefault(_row(r), []).append(r)
    for key, got in paid.items():    # the balance of a cancelled sale, or of a line that never was one, settled once,
        first = got[0]               # whatever the item or window now
        head = heads.get((first.get("sale_type"), first.get("sale")))
        ordered = (head or {}).get("transaction_mode") in NOT_SOLD
        if not head or (head.get("docstatus") != 2 and not ordered):
            continue
        part = sum((money(r.get("payout")) or Decimal(0) for r in got), Decimal(0))
        if part == 0:
            continue
        sold = sum((money(r.get("sale_amount")) or Decimal(0) for r in got), Decimal(0))
        out.append({"sale_type": first.get("sale_type"), "sale": first.get("sale"), "sale_row": key,
                    "sale_line": f"{key}/{len(got)}", "kind": TAKEN_BACK if part > 0 else CORRECTION,
                    "posting_date": str(first.get("posting_date") or "")[:10], "item_code": first.get("item_code"),
                    "item_name": first.get("item_name") or "", "qty": 0, "sale_amount": -sold,
                    "share": money(first.get("share")) or Decimal(0), "payout": -part,
                    "unit_cost": money(first.get("unit_cost")) or None, "tax_amount": None, "ordered": ordered})
    out.sort(key=lambda r: (r["posting_date"], r["sale_type"], r["sale"], r["sale_line"]))
    return out, ""


def _no_cost(missing: list[tuple], supplier: str, currency: str) -> str:
    """The words for every item a work-out could not price, the first ten named (one fix for all of them)."""
    firsts: dict[str, tuple] = {}
    for m in missing:
        firsts.setdefault(m[0], m)
    rows = list(firsts.values())
    if len(rows) > 1:
        named = ", ".join(f"{c} on {d.isoformat()}" for c, d, _, _ in rows[:10])
        more = f" and {len(rows) - 10} more" if len(rows) > 10 else ""
        return (f"{len(rows)} items have no single buying price from {supplier} in {currency or 'the company currency'} "
                f"on the day they sold: {named}{more}. Add each in Item Price (Buying, supplier {supplier}, per the "
                f"item's stock unit, valid from on or before that day), then work the payout out again.")
    code, day, uom, why = rows[0]
    unit = f" per {uom}" if uom else ""
    if why == "two":
        return (f"Item {code} has two different buying prices from {supplier} from the same day, valid on {day.isoformat()}, "
                f"with the same Packing Unit. Keep one of the two (Item Price), then work the payout out again.")
    if why == "currency":
        return (f"Item {code}'s buying price from {supplier} on {day.isoformat()} is not in {currency}, the company's "
                f"currency. Add one in {currency}{unit} (Item Price), then work the payout out again.")
    return (f"Item {code} sold on {day.isoformat()} has no buying price from {supplier}{unit} that day: the agreed cost. "
            f"Add it (Item Price, Buying, supplier {supplier}, no Batch No, valid from on or before that day), then work the payout "
            f"out again.")


def handed_over(line: dict, days: list, returned) -> str | None:
    """The day a till order's returned line was handed over: the day its units were sold, so the day its agreed cost is of.
    ``days``: ``{"line": the order's line, "day"}`` of every hand-over; the latest on or before the return wins (an order
    handed over in visits)."""
    end = date_of(returned)
    mine = sorted(str(d["day"])[:10] for d in days if d.get("line") and d.get("line") == line.get("pos_invoice_item")
                  and date_of(d.get("day")) and (not end or date_of(d["day"]) <= end))
    return mine[-1] if mine else None


def window_from(mine: list[dict], cancelled_lines: list[dict]) -> datetime.date | None:
    """The day from which sale lines can still be owed, or None (read them all, as before 1.2.0). The latest PAID payout
    that held every owed line (``settled_to``, written by *Pay*) settles every line made before that day. A payout cancelled
    on or after that day, paid or dropped, may free lines that one never saw: the window then starts at their oldest date
    too. (By its day, never by the last payout's own ``modified``, which a step after *Paid* rewrites: 1.6.0.)"""
    done = [p for p in mine if p.get("workflow_state") == PAID and date_of(p.get("settled_to"))]
    if not done:
        return None
    last = max(done, key=lambda p: (date_of(p.get("settled_to")), str(p.get("modified") or "")))
    start = date_of(last["settled_to"])
    later = {p.get("name") for p in mine if p.get("workflow_state") == CANCELLED
             and str(p.get("modified") or "")[:10] >= start.isoformat()}
    for r in cancelled_lines:
        d = date_of(r.get("posting_date"))
        if r.get("parent") in later and d and d < start:
            start = d
    return start


def changed_since_paid(paid: list[dict], settled: list[dict]) -> list[str]:
    """The paid payouts whose lines are no longer the number *Pay* counted (``lines_paid``): a line removed or added
    after it was paid would free a paid sale or hide one. A payout paid before the count existed (0) is not judged."""
    have: dict[str, int] = {}
    for r in settled:
        have[r.get("parent")] = have.get(r.get("parent"), 0) + 1
    return sorted(p["name"] for p in paid if (p.get("lines_paid") or 0) and have.get(p["name"], 0) != p["lines_paid"])


def totals(rows: list[dict]) -> tuple[Decimal, Decimal]:
    return sum((r["sale_amount"] for r in rows), Decimal(0)), sum((r["payout"] for r in rows), Decimal(0))


def as_written(rows: list[dict]) -> list[dict]:
    """The payout's table rows as the service writes them (amounts as plain numbers the site stores to the cent)."""
    return [{k: (float(r[k]) if isinstance(r[k], Decimal) else r[k]) for k in LINE_FIELDS} for r in rows]


def check_to_pay(payout: dict, owed: list[dict], holds: dict, lock: dict | None) -> str:
    """``""`` when the payout may be marked paid, else the words saying why not. ``owed`` is what a work-out gives now
    (every line, uncapped); ``holds`` the lines other payouts hold; ``lock`` the payout lock's row or None."""
    if not is_open(payout):
        return "Only a draft payout can be paid. This one is already paid or cancelled."
    rows = [r for r in payout.get("lines") or [] if isinstance(r, dict)]
    if not rows:
        return "This payout has no lines. Work it out first."
    if not payout.get("paid_with") or not date_of(payout.get("paid_on")):
        return "Fill Paid with and Paid on first."
    if not lock or not lock.get("enabled") or lock.get("mode") != "refuse":
        return (f"Switch on the rule {LOCK_RULE} (Retail Save Rule, refuse) first: it keeps a paid payout as it was paid.")
    keys = [_key(r) for r in rows]
    if len(set(keys)) != len(keys) or not all(keys):
        return "A sale line is on this payout twice. Work it out again."
    now = {r["sale_line"]: r for r in owed}
    for r in rows:
        k = _key(r)
        if r.get("kind") in (SALE, RETURN) and _row(r) in holds:
            return f"A line is also on payout {holds[_row(r)]}. Drop one of them, then work this one out again."
        want = now.get(k)
        if not want:
            return "A line is no longer owed (its sale or item changed, or it was cancelled). Work the payout out again."
        if not all(_same(r.get(f), want.get(f), f) for f in COMPARED):
            return "A line has changed since the payout was worked out. Work it out again, check it, then pay."
    sold, part = totals([now[k] for k in keys])
    total, sales = money(payout.get("payout_total")), money(payout.get("sales_total"))
    if total is None or total.quantize(CENT) != part or sales is None or sales.quantize(CENT) != sold:
        return "The payout's totals are not the sums of its lines. Work it out again."
    if part < 0:
        return ("What is taken back and returned is more than the sales: nothing is owed yet. When more has sold, set "
                "Sales up to later and work it out again.")
    return ""


def _same(got, want, field: str = "") -> bool:
    """One field of a stored line against the work-out's: money to the cent, anything else as text. A blank agreed cost
    and 0 are one (a share's line has none; a payout worked out before 1.2.0, or a site on it, stores none)."""
    if field == "unit_cost":
        return (money(got) or Decimal(0)).quantize(CENT) == (want or Decimal(0)).quantize(CENT)
    if isinstance(want, Decimal):
        g = money(got)
        return g is not None and g.quantize(CENT) == want.quantize(CENT)
    return str(got or "") == str(want or "")


def _fit(text: str, most: int = 280) -> str:
    return text if len(text) <= most else text[: most - 1] + "…"


def _n(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


def message(body: str, level: str = "success", refresh: bool = False, title: str = "Consignment payouts") -> dict:
    out = {"message": {"title": title, "body": _fit(body), "level": level}}
    if refresh:
        out["refresh"] = True
    return out


def summary_of(rows: list[dict], left: int, currency: str = "", cost: bool = False, supplier: str = "") -> str:
    """The words written on the payout and said to the user after *Work out the payout*."""
    if not rows:
        return "Nothing owed: no sold line of this consignor's items is waiting to be paid up to this date."
    sales, part = totals(rows)
    cur = f" {currency}" if currency else ""
    early = [r for r in rows if r.get("ordered")]        # what a version before 1.5.0 paid on till orders and hand-overs
    n = {k: sum(1 for r in rows if r["kind"] == k and not r.get("ordered")) for k in (SALE, RETURN, TAKEN_BACK, CORRECTION)}
    kinds = [_n(n[k], one, many) for k, one, many in ((SALE, "sale", "sales"), (RETURN, "return", "returns"),
             (TAKEN_BACK, "paid sale taken back", "paid sales taken back"),
             (CORRECTION, "correction", "corrections")) if n[k]]
    if early:
        kinds.append(_n(len(early), "till order line put right", "till order lines put right"))
    owed = (f"owed to {supplier} at the agreed cost {part:,.2f}{cur}" if cost
            else f"the consignor's share {part:,.2f}{cur}")
    body = f"{_n(len(rows), 'line', 'lines')}: {', '.join(kinds)}. Sold for {sales:,.2f}{cur}; {owed}."
    net = totals(early)[1]
    if net:
        body += (f" {'Takes off' if net < 0 else 'Gives back'} {abs(net):,.2f}{cur} for till orders earlier payouts paid too "
                 f"early or twice: an order is paid once, when it is handed over.")
    tax = sum((r["tax_amount"] for r in rows if r.get("tax_amount") is not None), Decimal(0))
    if supplier and tax:
        body += f" Tax on these sales {tax:,.2f}{cur}, not part of the payout."
    if left:
        body += f" {_n(left, 'older line waits', 'more lines wait')} for the next payout (at most {MOST_LINES} a payout)."
    if part < 0:                     # first, so a press's shortened answer still says it
        body = ("Nothing to pay yet: what is taken back and returned is more than what sold. When more has sold, set Sales up "
                "to later and work it out again. ") + body
    return body


def paid_answer(part, currency: str = "") -> dict:
    cur = f" {currency}" if currency else ""
    return message(f"Paid: {Decimal(str(part)):,.2f}{cur}. The payout is locked; its lines will never be paid again.",
                   refresh=True)
