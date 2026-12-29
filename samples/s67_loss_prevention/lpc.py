"""S67 — *Loss prevention*: what the service decides, with no network (standard library only).

The pass turns the day's till records into events (one per refund, void line, manual discount, typed price, no-sale
drawer open, manager approval, voided sale, reprint, item given free, loyalty redemption or points earned), scores them by
the rules, and opens or adds to a case. Once a night it turns the stock counts and write-offs of two months into events of
their own (the stock loss report). This module holds every decision; ``service/app.py`` only reads and writes through the
record API.

The press check (``verify``) is S65's (``samples/s65_cash_office/cof.py``): a defect here is a defect there.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import re
import time
from decimal import Decimal, InvalidOperation

PREFIX = "PP LPC"
RULE = EVENT = CASE = CASE_EVENT = INTEGRATION = ""

# the event kinds (the Select options on the rule and the event, in this order)
REFUND = "Refund"
NO_RECEIPT = "Refund without receipt"
VOID = "Void"
DISCOUNT = "Manual discount"
PRICE = "Price typed"
NO_SALE = "No-sale drawer open"
APPROVAL = "Manager approval"
LOYALTY = "Loyalty redemption"
OUTSIDE = "Outside event"
BY_HAND = "Flagged by hand"
SALE_VOIDED = "Sale voided"
REPRINT = "Receipt reprint"
COMP = "Comp"
EARNED = "Loyalty points earned"
COUNT = "Count difference"
WRITE_OFF = "Write-off"
STOCK_KINDS = (COUNT, WRITE_OFF)                       # read once a night, whether a rule asks or not: they are the report
READ_KINDS = (REFUND, NO_RECEIPT, VOID, SALE_VOIDED, DISCOUNT, PRICE, NO_SALE, APPROVAL, REPRINT, COMP, LOYALTY, EARNED)
KINDS = READ_KINDS + STOCK_KINDS + (OUTSIDE, BY_HAND)  # READ_KINDS: from the till's records, while a rule asks for them

TILL, STOCK = "Till", "Stock"
SOURCES = (TILL, STOCK, "CCTV", "EAS", "Alarm", "Other")
OURS = (TILL, STOCK)                                   # what the app reads itself; any other source is an outside system
PER = {"Cashier": "cashier", "Till": "till", "Store": "store", "Customer": "customer"}
OPEN, INVESTIGATING, CLOSED = "Open", "Investigating", "Closed"

SKEW_S = 300                     # a press stamped further than this from our clock is refused (a replay window)
LOOKBACK_H = 26                  # the pass never reads further back than this
OVERLAP_H = 1                    # it reads again this far behind its newest event: a record committed late is not lost
EVIDENCE_H_MAX = 168             # an open case gathers its subject's events from at most a week back
RESOLVED = ("Approved", "Consumed", "Denied")   # a manager's answer to an approval request
GIVEN = ("Approved", "Consumed")
# an approval row a kind of its own counts, while a rule asks for that kind: {kind: (field, value)}
OWN_KIND = {SALE_VOIDED: ("capability", "void-sale"), REPRINT: ("verb", "reprint"), COMP: ("capability", "check-comp")}
A_QUANTITY = ("check-comp", "void-sent-line")   # approvals whose amount field holds a quantity: never money
JAM_MIN = 30                     # a receipt printed again this soon after its sale is an empty roll or a jam
ORDER, HANDOVER = "Order", "Delivery"           # a till order is judged when it is placed, never at its hand-over
ITEM_RETURN = "Item Return"      # goods taken back with no sale named: lines of an ordinary sale, never a return to the site
PAY_BACK = "AR-SO"               # a payment on an order or a layaway plan; below 0 it is money paid back
# a stock loss's reason (a write-off with a type of its own takes the type's name)
COUNTED, DISPOSAL, OLD_STOCK, SEE_NOTE, NOT_GIVEN = "Count", "Disposal", "Old stock", "See note", "Not given"
CANCELED, NOT_A_LOSS = "Canceled", "Not a loss"
OUT = (CANCELED, NOT_A_LOSS)     # a document that no longer is a loss: its event stays, at 0, and no rule counts it
PLAIN_ISSUE = "Material Issue"
# *Restaurant back office*'s own issue of a day's ingredients, by the remark it writes and knows it by
INGREDIENTS = re.compile(r"^[A-Z0-9 ]+: the ingredients of ")
NIGHT_FROM = 2                   # the stock is read at the first pass from 02:00 on, on the site's clock
# the till's void line, in whichever language the cashier's till wrote it (its own words: es *Anulación:*, fr
# *Annulation :*, ar *إلغاء:*): read by its shape, ``<word>: <item> ×<qty> (<list amount | unpriced …>): <reason>…``.
# No comma before the first colon: from release 27.1.0 *Taken off, coming back: …* is an item the customer was handing back
VOID_LINE = re.compile(r"^[^:×,،\n]{1,30}?\s?:\s(?P<item>.+?) ×(?P<qty>[\d.]+) \((?P<note>.*?)\)\s?:\s(?P<rest>.*)$")
NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
FMT = "%Y-%m-%d %H:%M:%S"
CENT = Decimal("0.01")
ZERO = Decimal("0")


def use_prefix(prefix: str):
    """The record types' names under a prefix: PP LPC (the sample), IVENDNEXT LPC (the App library's app)."""
    global PREFIX, RULE, EVENT, CASE, CASE_EVENT, INTEGRATION
    PREFIX = prefix
    RULE, EVENT, CASE = f"{prefix} Rule", f"{prefix} Event", f"{prefix} Case"
    CASE_EVENT, INTEGRATION = f"{prefix} Case Event", f"{prefix} Integration"


use_prefix(PREFIX)


# ── the press ──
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


def press_of(body: dict) -> tuple[str, str, dict, str]:
    """(the pressed sale, the pressing user, the dialog's inputs, the press's key), or ``ValueError``."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    recs = [r for r in ctx["records"] if isinstance(r, dict)]
    if len(recs) != 1 or recs[0].get("doctype") != "POS Invoice" or not isinstance(recs[0].get("name"), str) \
            or not recs[0]["name"].strip():
        raise ValueError("one sale is pressed at a time")
    user = ctx.get("user") if isinstance(ctx.get("user"), str) else ""
    inputs = ctx.get("inputs") if isinstance(ctx.get("inputs"), dict) else {}
    key = ctx.get("idempotency_key") if isinstance(ctx.get("idempotency_key"), str) else ""
    return recs[0]["name"], user[:140], inputs, key[:80]


def message(body: str, level: str = "success", title: str = "Loss prevention") -> dict:
    return {"message": {"title": title[:60], "body": _fit(body), "level": level}}


# ── figures and times ──
def money(v) -> Decimal:
    if v is None or v == "" or isinstance(v, bool):
        return ZERO
    try:
        d = Decimal(str(v).replace(",", ""))
    except (InvalidOperation, ValueError):
        return ZERO
    return d.quantize(CENT) if d.is_finite() else ZERO


def as_number(d: Decimal) -> float:
    return float(d)


def parse_at(v) -> datetime.datetime | None:
    """The site's own date and time (naive, its clock), from ``YYYY-MM-DD HH:MM:SS[.ffffff]``."""
    if not v:
        return None
    try:
        return datetime.datetime.fromisoformat(str(v)[:19])
    except ValueError:
        return None


def fmt(at: datetime.datetime) -> str:
    return at.strftime(FMT)


def sale_at(sale: dict) -> str:
    """When the sale was rung, or the stock document booked: its posting date and time (the site's clock). The site writes
    five past one as ``1:05:00`` or ``1:5:0``."""
    d, t = str(sale.get("posting_date") or "")[:10], str(sale.get("posting_time") or "00:00:00").split(".")[0]
    at = parse_at(f"{d} " + ":".join(x.zfill(2) for x in t.split(":")))
    return fmt(at) if at else str(sale.get("creation") or "")[:19]


def since(now: datetime.datetime, newest: str | None) -> str:
    """Where a pass starts reading: an hour behind its newest till event, never more than 26 hours back."""
    floor = now - datetime.timedelta(hours=LOOKBACK_H)
    at = parse_at(newest)
    start = at - datetime.timedelta(hours=OVERLAP_H) if at else floor
    return fmt(max(start, floor))


# ── the till's records as events ──
def _event(kind: str, key: str, at: str, modified, **values) -> dict:
    out = {"kind": kind, "source": TILL, "event_key": key[:140], "at": at, "source_modified": str(modified or "")[:26]}
    for k, v in values.items():
        if v not in (None, ""):
            out[k] = v
    return out


def store_of(sale: dict, profiles: dict) -> str:
    return sale.get("set_warehouse") or profiles.get(sale.get("pos_profile") or "") or ""


def _sale_values(sale: dict, profiles: dict) -> dict:
    """Where and by whom: the store, the till, the cashier, the customer (blank for a walk-in: the service clears it)."""
    return {"store": store_of(sale, profiles), "till": sale.get("custom_pos_terminal") or "",
            "cashier": sale.get("owner") or "", "customer": sale.get("customer") or "", "sale": sale.get("name")}


def without_walk_in(sale: dict, walk_ins: set) -> dict:
    """A sale to a walk-in customer (``Service.store_walk_ins`` and each POS Profile's own) names no customer: a rule per
    customer never counts a store's anonymous sales together."""
    return dict(sale, customer="") if sale.get("customer") in walk_ins else sale


def refund_events(sale: dict, profiles: dict, lines: list[dict] | None = None) -> list[dict]:
    """The money or the goods' value a cashier gave back: one *Refund*, and a *Refund without receipt* beside it when no sale
    is named. ``sale``: a submitted return; a sale with ``lines`` taken back with no sale (``ITEM_RETURN``: beside goods the
    customer buys, the sale's own total is the difference, so the lines count); or a payment on an order below 0
    (``PAY_BACK``). A canceled order or layaway plan is a return of all its goods, whatever was paid: it counts what was
    paid back (``paid_amount``, a plan's fee off it), and nothing where nothing was."""
    mode, against = sale.get("transaction_mode"), sale.get("return_against") or ""
    canceled = bool(sale.get("is_return")) and mode == ORDER
    if canceled or mode == PAY_BACK:
        amount = as_number(abs(money(sale.get("paid_amount"))))
        if not amount:
            return []
    elif lines:
        goods, back = sum((abs(money(ln.get("amount"))) for ln in lines), ZERO), -money(sale.get("grand_total"))
        amount = as_number(max(goods, back) if mode == ITEM_RETURN else goods)      # alone, the total has the tax on top
    else:
        amount = as_number(abs(money(sale.get("grand_total"))))
    v, paid = _sale_values(sale, profiles), f"{sale.get('currency') or ''} {amount:.2f}".strip()
    if canceled:
        detail = f"Paid back on canceled {against}: {paid}"
    elif mode == PAY_BACK:
        detail = f"Paid back on an order or a layaway plan: {paid}"
    elif lines:                                     # beside dearer goods, the sale itself shows money paid in
        detail = f"Goods taken back with no sale named: {paid}"
    else:
        detail = f"Refund of {paid}" + (f" against {against}" if against else "")
    out = [_event(REFUND, f"POS Invoice/{sale['name']}/refund", sale_at(sale), sale.get("modified"), amount=amount,
                  detail=detail, **v)]
    if not against and mode != PAY_BACK:
        out.append(_event(NO_RECEIPT, f"POS Invoice/{sale['name']}/no-receipt", sale_at(sale), sale.get("modified"),
                          amount=amount, detail="Returned with no receipt", **v))
    return out


def void_lines(remarks: str | None) -> list[dict]:
    """The till's void remark lines: ``Void: <item> ×<qty> (<list amount or unpriced>): <reason>; by <who>; <how>``."""
    out = []
    for line in (remarks or "").splitlines():
        m = VOID_LINE.match(line.strip())
        if not m:
            continue
        nums = NUMBER.findall(m.group("note"))      # the list amount, or the amount the cashier reported
        out.append({"line": line.strip()[:140], "item": m.group("item"),
                    "amount": as_number(abs(money(nums[-1]))) if nums else 0.0})
    return out


def void_events(sale: dict, profiles: dict) -> list[dict]:
    v = _sale_values(sale, profiles)
    return [_event(VOID, f"POS Invoice/{sale['name']}/void/{i}", sale_at(sale), sale.get("modified"),
                   amount=line["amount"], detail=line["line"], **v)
            for i, line in enumerate(void_lines(sale.get("remarks")), 1)]


def handed_over(sale: dict) -> bool:
    """A till order's goods handed over: a sale of its own to the site, with the order's own discounts and prices on it."""
    return sale.get("transaction_mode") == HANDOVER and not sale.get("is_return")


def replaces(sale: dict) -> str:
    """The till order a changed order takes the place of (both stay booked), or ``""``. An order made from a quotation names
    the quotation there: no order of that name is found, so the whole of it counts."""
    return (sale.get("custom_pos_recall_reference") or "") if sale.get("transaction_mode") == ORDER else ""


def typed(line: dict) -> Decimal:
    """The price the cashier typed. The till writes it as the line's own price, and keeps the list price beside it; a till
    before release 26.12.0 wrote it in ``custom_mpos_typed_rate``."""
    return money(line.get("custom_mpos_typed_rate")) or money(line.get("price_list_rate"))


def _off_list(line: dict) -> Decimal:
    """What a typed price took off a line's list price."""
    cut = money(line.get("custom_mpos_list_rate")) - typed(line)
    return cut * abs(money(line.get("qty")) or Decimal(1)) if cut > 0 else ZERO


def _off_line(line: dict) -> Decimal:
    return _by_hand(line) * abs(money(line.get("qty")) or Decimal(1))


def _by_hand(line: dict) -> Decimal:
    return abs(money(line.get("discount_amount")))


def not_judged(lines: list[dict], before: list[dict], figure) -> list[dict]:
    """Of a changed order's lines, those the order before it did not have at the same item and figure (S3's rule,
    ``judged_before``): what was given when the order was placed counts once, on that day."""
    had = {(ln.get("item_code"), figure(ln)) for ln in before}
    return [ln for ln in lines if (ln.get("item_code"), figure(ln)) not in had]


def _more(fresh: list[dict], lines: list[dict], before: list[dict], off) -> Decimal:
    """What the sale gives on the items of its ``fresh`` lines, less what the order before gave on them: 10 off that became
    15 is 5 more."""
    total = ZERO
    for item in {ln.get("item_code") for ln in fresh}:
        now, was = (sum((off(ln) for ln in part if ln.get("item_code") == item), ZERO) for part in (lines, before))
        total += max(now - was, ZERO)
    return total


def _stamp(sale: dict | None) -> tuple:
    return tuple(money((sale or {}).get(f)) for f in ("custom_mpos_sale_discount_pct", "custom_mpos_sale_discount_amt"))


def discount_event(sale: dict, lines: list[dict], profiles: dict, before: tuple | None = None) -> dict | None:
    """A sale with a discount the cashier gave: the till's whole-sale discount (its own stamp,
    ``custom_mpos_sale_discount_pct`` or ``_amt``: a basket promotion sets the sale's discount too, never the stamp) and
    each line marked *Manual Discount*. ``before``: the order a changed order replaces, and its own such lines."""
    was, had = before or (None, [])
    stamped = any(v > 0 for v in _stamp(sale)) and _stamp(sale) != _stamp(was)
    total = abs(money(sale.get("discount_amount"))) if stamped else ZERO
    if stamped and any(v > 0 for v in _stamp(was)):
        total = max(total - abs(money(was.get("discount_amount"))), ZERO)
    fresh = not_judged(lines, had, _by_hand)
    total += _more(fresh, lines, had, _off_line)
    lines = fresh
    if not stamped and not lines:
        return None
    parts = []
    if stamped:
        parts.append("a sale discount")
    if lines:
        parts.append(f"{len(lines)} line{'s' if len(lines) != 1 else ''} discounted by hand")
    return _event(DISCOUNT, f"POS Invoice/{sale['name']}/discount", sale_at(sale), sale.get("modified"),
                  amount=as_number(total.quantize(CENT)), detail="Manual discount: " + " and ".join(parts),
                  **_sale_values(sale, profiles))


def price_event(sale: dict, lines: list[dict], profiles: dict, before: tuple | None = None) -> dict | None:
    """A sale with a price the cashier typed: the amount below list over its typed lines. ``before``: as for a discount."""
    had = before[1] if before else []
    fresh = not_judged(lines, had, typed)
    if not fresh:
        return None
    below = _more(fresh, lines, had, _off_list)
    lines = fresh
    return _event(PRICE, f"POS Invoice/{sale['name']}/price", sale_at(sale), sale.get("modified"),
                  amount=as_number(below.quantize(CENT)),
                  detail=f"{len(lines)} price{'s' if len(lines) != 1 else ''} typed at the till",
                  **_sale_values(sale, profiles))


def drawer_event(row: dict, terminals: dict) -> dict:
    till = row.get("pos_terminal") or ""
    reason = row.get("reason_code") or ""
    return _event(NO_SALE, f"Cash Drawer Log/{row['name']}", str(row.get("cash_drawer_opening_date") or row.get("creation")
                                                                  or "")[:19], row.get("modified"),
                  cashier=row.get("cashier") or "", till=till, store=terminals.get(till, ""), amount=0.0,
                  detail="No-sale drawer open" + (f": {reason}" if reason else ""))


def request_event(row: dict) -> dict | None:
    """A manager's answer to a till's approval request (a markdown, an open price, a void beyond authority …)."""
    if row.get("status") not in RESOLVED:
        return None
    amount = abs(money(row.get("discount_value"))) or abs(money(row.get("line_amount")))
    if row.get("capability") in A_QUANTITY:
        amount = ZERO
    who = row.get("resolved_approver") or ""
    detail = f"{row.get('request_type') or 'Approval'}: {row.get('status')}" + (f" by {who}" if who else "")
    if row.get("item_code"):
        detail += f" ({row['item_code']})"
    return _event(APPROVAL, f"Retail Override Request/{row['name']}",
                  str(row.get("resolved_on") or row.get("creation") or "")[:19], row.get("modified"),
                  cashier=row.get("requested_by") or "", store=row.get("store") or "", amount=as_number(amount),
                  detail=detail[:140])


def override_log_event(row: dict, openings: dict, terminals: dict, profiles: dict) -> dict:
    """An approval given when an offline till's queue was posted (the engine's Manager Override Log)."""
    op = openings.get(row.get("reference_name") or "") if row.get("reference_doctype") == "POS Opening Entry" else None
    op = op or {}
    till = op.get("custom_active_pos_terminal") or ""
    store = terminals.get(till) or profiles.get(op.get("pos_profile") or "") or ""
    cashier = op.get("custom_current_cashier") or op.get("user") or ""
    detail = f"{row.get('pos_command') or 'Override'} by {row.get('user') or 'a manager'}"
    if row.get("description"):
        detail += f": {row['description']}"
    return _event(APPROVAL, f"Manager Override Log/{row['name']}", str(row.get("posting_date") or row.get("creation")
                                                                       or "")[:19], row.get("modified"),
                  cashier=cashier, till=till, store=store, amount=0.0, detail=detail[:140])


def is_own_kind(row: dict, kinds) -> bool:
    """An approval that a kind of its own counts while a rule asks for it: never a *Manager approval* beside it."""
    return row.get("status") in GIVEN and any(kind in kinds and row.get(field) == value
                                              for kind, (field, value) in OWN_KIND.items())


def one_reason(rows: list[dict]) -> list[dict]:
    """A kept voided sale comes back once for each of its reason rows (once with none): one of each, with its own
    *Void Sale* reason."""
    out: dict = {}
    for r in rows:
        if r["name"] not in out or r.get("reason_type") == "Void Sale":
            out[r["name"]] = r
    return list(out.values())


def sale_voided_events(drafts: list[dict], approvals: list[dict], profiles: dict) -> list[dict]:
    """The sales voided whole. The till keeps one as a draft while *Save Voided Transaction* is on; an approval row beside
    it names the draft. One event for each void, under the approval's own key where there is one: an approval written as a
    *Manager approval* before a rule asked for this kind is never counted again."""
    kept = {d["name"]: d for d in drafts}
    asked = {r["consumed_invoice"]: r for r in approvals if r.get("consumed_invoice")}
    out = []
    for d in drafts:
        r = asked.get(d["name"])
        code = d.get("reason_code") if d.get("reason_type") == "Void Sale" else ""
        said = (d.get("said") or "") if d.get("reason_type") == "Void Sale" else ""
        detail = " ".join(x for x in (f"Approved by {r.get('resolved_approver') or 'a manager'}." if r else "", said) if x)
        out.append(_event(SALE_VOIDED, f"Retail Override Request/{r['name']}" if r else f"POS Invoice/{d['name']}/sale-voided",
                          sale_at(d), d.get("modified"), amount=as_number(abs(money(d.get("grand_total")))),
                          reason=str(code or "")[:140], detail=_fit(detail, 140), **_sale_values(d, profiles)))
    for r in approvals:
        if r.get("consumed_invoice"):
            continue                    # its draft is above, or this pass did not read it: the next one finds both
        out.append(_event(SALE_VOIDED, f"Retail Override Request/{r['name']}",
                          str(r.get("resolved_on") or r.get("creation") or "")[:19], r.get("modified"),
                          cashier=r.get("requested_by") or "", store=r.get("store") or "", amount=0.0,
                          detail=_fit(f"Approved by {r.get('resolved_approver') or 'a manager'}. Not kept: Save Voided "
                                      "Transaction was off", 140)))
    return out


def reprint_events(logs: list[dict], sales: dict, profiles: dict) -> list[dict]:
    """The receipts somebody printed again, one event for each sale, person and day. The till writes a row for each press,
    whether paper came out or not. A press within ``JAM_MIN`` minutes of the sale is left out."""
    out: dict = {}
    for r in sorted(logs, key=lambda r: str(r.get("printed_on") or r.get("creation") or "")):
        sale, at = sales.get(r.get("pos_invoice")), str(r.get("printed_on") or r.get("creation") or "")[:19]
        rung, pressed = parse_at(sale_at(sale)) if sale else None, parse_at(at)
        if not sale or not pressed or (rung and pressed - rung < datetime.timedelta(minutes=JAM_MIN)):
            continue
        who = r.get("cashier") or ""
        key = f"Reprint/{sale['name']}/{who}/{at[:10]}"
        if key not in out:
            v = dict(_sale_values(sale, profiles), cashier=who, till="")     # the till that rang it, not the one that printed
            mgr = r.get("manager") if r.get("manager") != who else ""         # the Desk POS names the cashier where none signed in
            out[key] = _event(REPRINT, key, at, r.get("modified"), amount=as_number(abs(money(sale.get("grand_total")))),
                              detail=_fit("Reprint pressed" + (f", allowed by {mgr}" if mgr else ""),
                                          140), **v)
    return list(out.values())


def comp_event(row: dict) -> dict:
    """Items given free on an open check. The person on the event is the one who allowed it, not the waiter whose till it
    was. No amount: the row holds the quantity alone."""
    free = abs(money(row.get("line_amount")))
    detail = f"{free.normalize():f} given free" + (f", asked by {row['requested_by']}" if row.get("requested_by") else "")
    return _event(COMP, f"Retail Override Request/{row['name']}",
                  str(row.get("resolved_on") or row.get("creation") or "")[:19], row.get("modified"),
                  cashier=row.get("resolved_approver") or "", store=row.get("store") or "", amount=0.0,
                  detail=_fit(detail, 140))


def earned_event(row: dict, sale: dict | None, profiles: dict) -> dict | None:
    """Points put into a customer's account by a sale: the redemption's reader with the sign turned round. Points a return
    gives back are none, and points with no till sale behind them are not the till's."""
    points = money(row.get("loyalty_points"))
    if points <= 0 or not row.get("customer") or not sale or sale.get("is_return") \
            or row["customer"] != sale.get("customer"):       # a referral's bonus sits on the friend's sale: nobody's own
        return None
    where = {k: v for k, v in _sale_values(sale, profiles).items() if k != "customer"}
    return _event(EARNED, f"Loyalty Journal/{row['name']}", str(row.get("creation") or "")[:19], row.get("modified"),
                  customer=row["customer"], amount=as_number(points), detail=f"{points:.0f} loyalty points earned", **where)


def loyalty_event(row: dict, sale: dict | None = None, profiles: dict | None = None) -> dict | None:
    """Points taken out of a customer's account on a sale. A return's negative row takes back the points its sale earned
    (the loyalty app's clawback): that is no redemption, so a row whose sale is a return is left out."""
    points = money(row.get("loyalty_points"))
    if points >= 0 or not row.get("customer") or (sale and sale.get("is_return")):
        return None
    where = {k: v for k, v in _sale_values(sale, profiles or {}).items() if k != "customer"} if sale else {}
    if not sale and row.get("transaction_type") == "POS Invoice":
        where["sale"] = row.get("transaction_id") or ""
    return _event(LOYALTY, f"Loyalty Journal/{row['name']}", str(row.get("creation") or "")[:19], row.get("modified"),
                  customer=row["customer"], amount=as_number(abs(points)),
                  detail=f"{abs(points):.0f} loyalty points redeemed", **where)


def hand_event(sale: dict, profiles: dict, why: str, clip: str, user: str, key: str, at: str) -> dict:
    out = _event(BY_HAND, f"hand/{sale['name']}/{key or at}", at, "", amount=as_number(abs(money(sale.get("grand_total")))),
                 detail=_fit(f"Flagged by {user}: {why}", 140), **_sale_values(sale, profiles))
    out["source_modified"] = ""
    if clip:
        out["clip"] = clip[:500]
    return out


# ── the stock's losses, read once a night ──
def months(now: datetime.datetime) -> list[tuple[str, str]]:
    """This month and the one before, in weeks, the newest first: ``[(first day, last day)]``."""
    first = (now.date().replace(day=1) - datetime.timedelta(days=1)).replace(day=1)
    out, end = [], now.date()
    while end >= first:
        start = max(end - datetime.timedelta(days=6), first)
        out.append((start.isoformat(), end.isoformat()))
        end = start - datetime.timedelta(days=1)
    return out


def selling_store(store: str, returns: dict) -> str:
    """The store that took the goods back, for a returns store that one selling store alone names."""
    own = returns.get(store) or set()
    return next(iter(own)) if len(own) == 1 else store


def plain(html: str) -> str:
    """A comment's words, without the marks Desk keeps around them."""
    return " ".join(re.sub(r"<[^>]+>", " ", str(html or "")).replace("&nbsp;", " ").replace("&amp;", "&").split())


def is_loss(entry: dict, not_losses: set) -> bool:
    """A stock issue that is a loss: not a day's ingredients, not a repair's parts, not of a type the retailer ticked."""
    return not INGREDIENTS.match(entry.get("remarks") or "") and not entry.get("repair") \
        and entry.get("stock_entry_type") not in not_losses


def reason_of(entry: dict, note: str) -> str:
    """Why goods were written off, in a short list a chart can group by; the words themselves go in *Detail*."""
    kind, remarks = entry.get("stock_entry_type") or "", entry.get("remarks") or ""
    if kind and kind != PLAIN_ISSUE:
        return kind[:140]
    if remarks.startswith("Disposal "):
        return DISPOSAL
    if remarks.startswith("Aged stock written off "):
        return OLD_STOCK
    return SEE_NOTE if remarks or note else NOT_GIVEN


def _stock_event(kind: str, doctype: str, doc: dict, store: str, **values) -> dict:
    return dict({"kind": kind, "source": STOCK, "event_key": f"{doctype}/{doc['name']}/{doc['store']}"[:140],
                 "at": sale_at(doc), "store": store,
                 "document_type": doctype, "document": doc["name"]}, **values)


def write_off_event(entry: dict, note: str, returns: dict) -> dict:
    """What one write-off took out of one store, at the value the site gave it. *Cashier* stays blank on every stock event:
    a case gathers what names its person, and a store's losses are not those of whoever entered them."""
    by = f"entered by {entry.get('owner') or 'the site'}"
    words = plain(entry.get("remarks") or note)
    return _stock_event(WRITE_OFF, "Stock Entry", entry, selling_store(entry["store"], returns),
                        amount=as_number(money(entry.get("value"))), loss=as_number(money(entry.get("value"))),
                        reason=reason_of(entry, note),
                        detail=f"{_fit(words, 138 - len(by))}; {by}" if words else by[:1].upper() + by[1:])


def count_event(part: dict, returns: dict) -> dict:
    """What one count found in one store: *Short* and *Over* apart, and the loss they leave (below 0: stock found)."""
    short, over = money(part.get("short")), money(part.get("over"))
    return _stock_event(COUNT, "Stock Reconciliation", part, selling_store(part["store"], returns),
                        amount=as_number(short - over), loss=as_number(short - over), short=as_number(short),
                        over=as_number(over), reason=COUNTED,
                        detail=_fit(f"Counted; entered by {part.get('owner') or 'the site'}", 140))


def counted(rows: list[dict]) -> list[dict]:
    """The counts' sums by count and store, their losses and their gains read apart (``value`` below 0 and above), as one."""
    out: dict = {}
    for r in rows:
        if not r.get("store"):
            continue
        part = out.setdefault((r["name"], r["store"]), dict(r, short=ZERO, over=ZERO))
        value = money(r.get("value"))
        part["short" if value < 0 else "over"] += abs(value)
    return list(out.values())


FIGURES = ("amount", "loss", "short", "over")
KEPT = FIGURES + ("reason", "detail", "store")         # what a night puts right on an event it wrote


def night_changes(found: dict, events: list[dict], canceled: set) -> tuple[list[dict], list[tuple[str, dict]]]:
    """What a night writes: the new events, and ``(event, what changed)`` for those whose document moved (stock valued
    again after a late receipt) or is a loss no longer. ``found``: {key: event}; ``canceled``: the documents canceled."""
    have = {e["event_key"]: e for e in events}
    new = [e for k, e in sorted(found.items()) if k not in have]
    moved = []
    for key, e in sorted(have.items()):
        want = found.get(key)
        if want is None:
            want = {**dict.fromkeys(FIGURES, 0.0),
                    "reason": CANCELED if e.get("document") in canceled else NOT_A_LOSS}
        change = {f: want[f] for f in KEPT if f in want
                  and (money(want[f]) != money(e.get(f)) if f in FIGURES
                       else (want[f] or "") != (e.get(f) or ""))}
        if change:
            moved.append((e["name"], change))
    return new, moved


# ── rules and cases ──
def rule_ok(rule: dict) -> bool:
    return bool(rule.get("enabled")) and rule.get("kind") in KINDS and rule.get("per") in PER \
        and int(rule.get("at_least") or 0) >= 1 and int(rule.get("within_hours") or 0) >= 1


def met(rule: dict, count: int, total) -> bool:
    return count >= int(rule.get("at_least") or 1) and money(total) >= money(rule.get("amount_at_least"))


def window_start(now: datetime.datetime, hours) -> str:
    return fmt(now - datetime.timedelta(hours=int(hours or 0)))


def stock_days(rule: dict) -> int:
    """A rule on stock losses counts whole days: they are read the night after, when a shift's hours are long over."""
    return -(-int(rule.get("within_hours") or 0) // 24)


def rule_start(rule: dict, now: datetime.datetime) -> str:
    """From when a rule counts: its hours back from now; on stock losses, from the start of the day so many days ago."""
    if rule.get("kind") in STOCK_KINDS:
        return f"{(now - datetime.timedelta(days=stock_days(rule))).date().isoformat()} 00:00:00"
    return window_start(now, rule.get("within_hours"))


def rule_line(rule: dict, count: int, total) -> str:
    days = stock_days(rule)
    line = f"{rule.get('title') or rule['name']}: {count} in " + (f"{days} day{'s' if days != 1 else ''}"
                                                                  if rule.get("kind") in STOCK_KINDS else f"{int(rule.get('within_hours') or 0)} h")
    if money(rule.get("amount_at_least")) > 0:
        line += f", {money(total):.2f} in all"
    return line + f" (+{int(rule.get('score') or 0)})"


def row_of(event: dict) -> dict:
    """An event as a row on its case."""
    return {"event": event["name"], "kind": event.get("kind"), "at": event.get("at"),
            "amount": event.get("amount") or 0, "sale": event.get("sale") or None, "clip": event.get("clip") or None,
            "detail": (event.get("detail") or "")[:140]}


class Case:
    """A case as the pass holds it: what was read, what it adds; ``body()`` is the write (``None``: nothing changed)."""

    def __init__(self, doc: dict | None = None, per: str = "", subject: str = ""):
        self.doc = doc or {}
        self.new = doc is None
        self.per = self.doc.get("per") or per
        self.subject = self.doc.get(PER.get(self.per, "")) or subject
        self.rows = list(self.doc.get("events") or [])
        self.have = {r.get("event") for r in self.rows}
        self.rules = [r for r in (self.doc.get("rules_met") or "").split("\n") if r]
        self.why = [w for w in (self.doc.get("why") or "").split("\n") if w]
        self.score = int(self.doc.get("score") or 0)
        self.owner = self.doc.get("case_owner") or ""
        self.store = self.doc.get("store") or ""
        self.changed = False

    def add(self, events: list[dict]) -> int:
        added = 0
        for e in sorted(events, key=lambda e: (str(e.get("at") or ""), e["name"])):
            if e["name"] in self.have:
                continue
            self.rows.append(row_of(e))
            self.have.add(e["name"])
            added += 1
            if not self.store and e.get("store"):
                self.store = e["store"]
        self.changed |= bool(added)
        return added

    def meet(self, rule: dict, count: int, total) -> bool:
        if not self.owner and rule.get("cases_go_to"):      # an owner set on the rule later reaches its open case
            self.owner = rule["cases_go_to"]
            self.changed = True
        if rule["name"] in self.rules:
            return False
        self.rules.append(rule["name"])
        self.why.append(rule_line(rule, count, total))
        self.score += int(rule.get("score") or 0)
        if not self.owner and rule.get("cases_go_to"):
            self.owner = rule["cases_go_to"]
        self.changed = True
        return True

    def note(self, line: str):
        self.why.append(_fit(line, 280))
        self.changed = True

    def body(self, now: str) -> dict | None:
        if not self.changed:
            return None
        out = {"score": self.score, "why": "\n".join(self.why)[:2000], "rules_met": "\n".join(self.rules),
               "events": [{k: v for k, v in r.items() if k in ("name", "event", "kind", "at", "amount", "sale", "clip",
                                                               "detail")} for r in self.rows]}
        if self.owner and not self.doc.get("case_owner"):
            out["case_owner"] = self.owner
        if self.store and not self.doc.get("store"):
            out["store"] = self.store
        if self.new:
            out.update({"per": self.per, PER[self.per]: self.subject, "status": OPEN, "opened_at": now})
        else:
            out["modified"] = self.doc.get("modified")
        return out


def subject_store(events: list[dict]) -> str:
    """A case's store: that of its subject's latest event that names one."""
    for e in sorted(events, key=lambda e: str(e.get("at") or ""), reverse=True):
        if e.get("store"):
            return e["store"]
    return ""


def after_close(events: list[dict], closed_at: str | None) -> list[dict]:
    """The events a new case may count: those after the subject's last case closed. A stock loss is read the night after it
    was booked, so it counts from the time it was written: nobody had seen it when the case was closed."""
    if not closed_at:
        return events
    return [e for e in events if str(e.get("creation" if e.get("kind") in STOCK_KINDS else "at") or "") > str(closed_at)]


def totals(events: list[dict]) -> tuple[int, Decimal]:
    return len(events), sum((money(e.get("amount")) for e in events), ZERO)


# ── words ──
def _fit(text: str, most: int = 280) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def opened_words(case_name: str, new: bool, cashier: str) -> str:
    if new:
        return f"Case {case_name} opened for {cashier}, with this sale on it."
    return f"This sale is on {cashier}'s open case {case_name}."
