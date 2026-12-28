"""S32 — *Coupon rules*: the pure core (no framework, no network), shared by the service and its tests.

A **check before payment** (``check/1``): when the cashier presses Pay, the shop's server sends its own priced basket,
whose ``coupon_codes`` names each coupon on the sale (the Coupon record's name, its ``id``). The shop keeps one rule
record per coupon (``<prefix> Rule``, named by the coupon). ``on_check`` refuses a coupon whose rule says:

- **only for one customer group**, when the sale's customer is not in that group (exactly that group: a parent group
  does not reach its children, as the product's own item groups);
- **first purchase only**, when the customer has bought before (``prior_sales``: the service looks for the customer's
  submitted sales in the shop; an order canceled since is none, 1.2.7, ``standing``), or when the sale names no customer. The till always names one (its walk-in customer
  when the cashier has added none, who has usually bought before), so the refusal says to add the new customer. A changed
  order is not a second purchase (1.2.6): from release 27.1.0 the till names the order that a change replaces
  (``changes_order``), and ``bought_before`` asks what the customer bought before that order was first placed. Nor is an
  exchange (1.4.0): the till names the sale that the new goods replace (``exchange_of``), and ``bought_before_sale`` asks what
  the customer bought before that one;
- **only for the customers of a segment** (1.4.0), when the sale's customer is not a *Segment member* of the list that the rule
  names (the app *Customer segments*). The service asks for a number, never for a member: no name, phone or e-mail reaches it;
- **once for each customer** (1.4.0), when an earlier sale or order of that customer carries the coupon (``used_before``). An
  order counts once however it is changed, and not once it is canceled; a sale returned whole still counts, as for a first
  purchase; what an exchange replaces does not count beside its replacement;
- **a sale needed for each use** (1.1.0): on a sale (``stage`` ``sale``), every coupon whose rule names an amount
  takes that much of the sale before its discounts (``before_discounts``, 1.2.3: the total as rounded for payment, tax
  included, with every discount the check is sent added back, so a coupon never counts against its own minimum; an
  exchange's replacement is its own sale, judged at its own total); when their sum is more than that, the coupons are
  refused. The amount is read in the sale's own currency, rounded up to its minor unit. The check sees each coupon once (``coupon_codes`` is a set of names) and never a coupon's own
  amount, so the cap is per coupon: a coupon of 100 for each 1,000 spent is a rule of 1,000 on each such coupon, and
  two of them need a sale of 2,000.

A coupon with no rule record, or with its rule switched off, is never refused; a sale with no coupon is allowed without
reading the shop. Every rule but the sale needed is judged on whatever stage the check sends. No coupon reaches a
return at the till today: a return's coupons are cleared, and a coupon cannot ride beside a returned item
(``item_return.py``). Should one arrive on the ``return`` stage, a coupon that needs a sale is refused there (a
backstop: on a refund its discount would be paid out as money).

⛔ No answer moves money: no price, no line, no payment. A refused sale is not paid: the till goes back to the basket,
the cashier removes the coupon and presses Pay again. The door before any money refuses a sale without an allowing answer
for exactly this basket, so an allowed coupon cannot be followed by another line or coupon without asking again.

``verify`` and ``plain`` are S23's (``samples/s23_till_guard/guard.py``), copied: a defect there is a defect here.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time
from decimal import ROUND_CEILING, Decimal, InvalidOperation

ORDER, HAND_OVER = "Order", "Delivery"     # a till document's transaction_mode: an order; goods of an order, or of a sale, handed over later
SKEW_S = 300          # a request stamped further than this from our clock is refused (a replay window, not a clock)
TEXT_MAX = 140        # every sentence the till shows: plain text, 1 to 140 characters (the extension points' rule)
# What the cashier does next, the end of each refusal: one place to reword it (the tests look for these, not the sentences)
IN_GROUP = "Remove it, or add a customer in that group."
ADD_CUSTOMER = "Add the customer to the sale first."
NEW_CUSTOMER = "Remove it, or add the new customer."
ADD_TO_SALE = "Remove a coupon, or add to the sale."
SENT_TO = "Remove it, or add the customer it was sent to."
USED = "Remove it, or add the customer."     # the till's walk-in is a customer too, until the cashier adds one
TELL_OFFICE = "Remove it and tell the office."
ON_REFUND = "cannot be used on a refund. Remove it."
ON_REFUND_MANY = "cannot be used on a refund. Remove them."
RULE_FIELDS = ("name", "coupon", "enabled", "first_purchase_only", "customer_group", "spend_per_use", "segment", "once_per_customer")   # the manifest's fields (test_manifest pins them); the read takes every field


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


def _text_or_none(value) -> bool:
    return value is None or isinstance(value, str)


def check_context(body: dict) -> dict:
    """The check's context, or ``ValueError`` — only the shape this app reads, checked before any decision."""
    if not isinstance(body, dict) or body.get("point") != "check/1":
        raise ValueError("not a check/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or ctx.get("stage") not in ("sale", "return"):
        raise ValueError("no context")
    codes = ctx.get("coupon_codes")
    if not isinstance(codes, list) or not all(isinstance(c, str) for c in codes):
        raise ValueError("coupon_codes is a list of text")
    if not (_text_or_none(ctx.get("customer")) and _text_or_none(ctx.get("customer_group"))):
        raise ValueError("customer and customer_group are text")
    if not _text_or_none(ctx.get("changes_order")):
        raise ValueError("changes_order names an order")
    back = ctx.get("exchange_of")
    if back is not None and not (isinstance(back, dict) and _text_or_none(back.get("invoice"))):
        raise ValueError("exchange_of names a sale")
    exp, totals = ctx.get("currency_exponent"), ctx.get("totals")
    if not _whole(exp) or not 0 <= exp <= 4 or not isinstance(totals, dict) or not _whole(totals.get("grand_minor")):
        raise ValueError("currency_exponent and totals.grand_minor are whole numbers")
    lines = ctx.get("lines")
    if (not _whole(totals.get("discount_minor")) or not isinstance(lines, list)
            or not all(isinstance(ln, dict) and _whole(ln.get("discount_minor")) for ln in lines)):
        raise ValueError("totals.discount_minor and each line's discount_minor are whole numbers")
    return ctx


def _whole(n) -> bool:
    return isinstance(n, int) and not isinstance(n, bool)


def _amount(value) -> Decimal:
    """A rule's *Sale needed for each use*, in the sale's currency: 0 when blank, absent (a retailer on 1.0.1, whose
    record has no such field), not a number or not above 0."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return Decimal(0)
    try:
        d = Decimal(str(value))
    except InvalidOperation:
        return Decimal(0)
    return d if d.is_finite() and d > 0 else Decimal(0)


def rules_of(records) -> dict:
    """The shop's rules, from its own Rule records: ``{coupon: {"first": bool, "group": str, "spend": Decimal,
    "list": str, "once": bool}}`` for each switched-on record that names a coupon. A site not updated yet has no field for the last two. A record with no rule set refuses nothing. Anything that is not a list of
    records is ``ValueError`` (the service then answers 503: nothing was judged)."""
    if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
        raise ValueError("the shop's rules are not a list of records")
    out = {}
    for r in records:
        coupon = r.get("coupon")
        if not r.get("enabled") or not isinstance(coupon, str) or not coupon:
            continue
        group, segment = r.get("customer_group"), r.get("segment")
        out[coupon] = {"first": bool(r.get("first_purchase_only")), "group": group if isinstance(group, str) else "",
                       "spend": _amount(r.get("spend_per_use")), "list": segment.strip() if isinstance(segment, str) else "",
                       "once": bool(r.get("once_per_customer"))}
    return out


def plain(text, n: int = TEXT_MAX) -> str:
    """Plain text the till accepts: printable, no ``<`` or ``>``, at most ``n`` characters."""
    text = "".join(ch for ch in str(text) if ch.isprintable()).replace("<", "").replace(">", "").strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def money(minor: int, exponent: int, currency: str = "") -> str:
    """``minor`` units as the till shows an amount: ``AED 1,450.00``."""
    whole, frac = divmod(abs(minor), 10 ** exponent)
    text = ("-" if minor < 0 else "") + f"{whole:,}" + (f".{frac:0{exponent}d}" if exponent else "")
    return f"{plain(currency, 3)} {text}".strip()


def before_discounts(ctx: dict) -> int:
    """The sale before its line discounts, in minor units: ``totals.grand_minor`` with each line's ``discount_minor``
    added back. A coupon books its cut into its lines' discount and the check is never sent a coupon's own amount, so the
    line discounts are added back and a coupon never counts against its own minimum. Still counted off: a line a promotion
    marked as its own (``is_free_item`` 1, or ``promo_qty_milli`` above 0: a free article, a two-for-one) and the sale's
    own discount (``totals.discount_minor``), which a coupon never writes. Tax stays in, as it is on the total; the tax a
    line discount took off is not added back. A line priced above its list (a negative discount) adds nothing."""
    cut = sum(max(0, ln["discount_minor"]) for ln in ctx["lines"]
              if not ln.get("is_free_item") and not ln.get("promo_qty_milli"))
    return ctx["totals"]["grand_minor"] + cut


def over_cap(ctx: dict, rules: dict, mine: list) -> dict | None:
    """The refusal when the sale's capped coupons need more than the sale before its discounts, else ``None``. On the ``return``
    stage a capped coupon is always refused, a backstop: no coupon reaches a return at today's till, and there the total
    is what the customer is paid back, never a sale."""
    capped = [c for c in mine if rules[c].get("spend")]
    if not capped:
        return None
    exp = ctx["currency_exponent"]
    need = sum(int((rules[c]["spend"] * 10 ** exp).to_integral_value(ROUND_CEILING)) for c in capped)   # a minimum: up
    total = before_discounts(ctx)
    refund = ctx["stage"] != "sale"
    if not refund and need <= total:
        return None
    cur = ctx.get("currency") or ""
    one = len(capped) == 1
    if refund:
        tail = f" a sale of {money(need, exp, cur)} and {ON_REFUND if one else ON_REFUND_MANY}"
    else:
        tail = f" a sale of {money(need, exp, cur)} before discounts; this sale is {money(total, exp, cur)}. {ADD_TO_SALE}"
    names = ", ".join(plain(c, 20) for c in capped)
    lead = f"Coupon {names} needs" if one else f"Coupons {names} need"
    if len(lead + tail) > TEXT_MAX:     # long names: the amounts and the instruction stay whole
        lead = "This coupon needs" if one else f"These {len(capped)} coupons need"
    return {"verdict": "refuse", "reason": plain(lead + tail)}


def standing(orders: list) -> list:
    """The orders among ``orders`` (the customer's till documents of mode *Order*, returns included) that still stand. Every
    version of a changed order stays submitted, and each names the one it replaced (``custom_pos_recall_reference``): the last
    counts. A canceled order stays submitted too: its cancel is a return of mode *Order* against it. An order with a line left
    stands."""
    kept = [o for o in orders if not o.get("is_return")]
    replaced = {o.get("custom_pos_recall_reference") for o in kept}
    canceled: dict = {}
    for r in orders:
        if r.get("is_return"):
            of = r.get("return_against")
            canceled[of] = canceled.get(of, 0) + abs(float(r.get("total_qty") or 0))
    return [o for o in kept if o["name"] not in replaced
            and (o["name"] not in canceled or canceled[o["name"]] < float(o.get("total_qty") or 0) - 0.0005)]


def bought_before(orders: list, others: list, order: str = "") -> bool:
    """Whether the customer has bought before: an order that stands (``standing``), or one of ``others``, their oldest other
    purchases at the till and in the back office. With ``order``, the order that a change now replaces: whether they had bought
    before they first placed it. All its versions are one purchase."""
    before = standing(orders) + others
    of = {o["name"]: o for o in orders if not o.get("is_return")}
    if order not in of:
        return bool(before)

    def placed(o: dict) -> str:
        for _ in of:
            o = of.get(o.get("custom_pos_recall_reference"), o)
        return str(o.get("creation"))
    return any(placed(o) < placed(of[order]) for o in before)


def bought_before_sale(docs: list, others: list, sale: str) -> bool:
    """For an exchange: whether the customer had bought before ``sale``, the one that the new goods replace. ``docs``: their
    oldest till documents, returns among them; ``others``: their oldest sale of the back office. The sale is followed back to
    where it began: goods handed over to their order, a changed order to its first version, and the new goods of an earlier
    exchange to the sale they replaced."""
    of = {d["name"]: d for d in docs if not d.get("is_return")}
    orders = {o["name"] for o in standing([d for d in docs if d.get("transaction_mode") == ORDER])}
    bought = [d for d in of.values() if d.get("transaction_mode") != HAND_OVER and (d.get("transaction_mode") != ORDER or d["name"] in orders)]
    if sale not in of:
        return bool(bought or others)
    came_from, trail = replaced_by_exchange(list(of.values()), docs), [sale]
    while len(trail) <= len(of):
        d = of[trail[-1]]
        back = next((n for n in (d.get("custom_deliver_against"), d.get("custom_pos_recall_reference"), came_from.get(d["name"])) if n in of), None)
        if not back or back in trail:
            break
        trail.append(back)
    began = str(of[trail[-1]].get("creation"))
    return any(d["name"] not in trail and str(d.get("creation")) < began for d in bought + others)


def replaced_by_exchange(sales: list, docs: list) -> dict:
    """``{an exchange's new sale: the document that its goods replaced}``. The return in an exchange carries the key that the new
    sale is booked under (from 27.1.0 behind the word *today:* where the store prices new goods at today's price)."""
    keys = {d["custom_mpos_idempotency_key"]: d["name"] for d in sales if d.get("custom_mpos_idempotency_key")}
    notes = [(str(r.get("custom_mpos_exchange_key") or "").removeprefix("today:"), r.get("return_against")) for r in docs if r.get("is_return")]
    return {keys[key]: of for key, of in notes if key in keys}


def still_counts(docs: list, leave_out: str = "") -> tuple[list, bool]:
    """From a customer's till documents that carry a coupon (``docs``): those that may be an earlier use of it, and whether one of
    them is for certain. ``leave_out``: the order that a change replaces, or the sale or hand-over that an exchange gives back.
    Goods handed over later are their order's use, or their sale's. A sale is a use at once; an order only while it stands, and
    beside an exchange a sale may be what an earlier exchange replaced: ``used_before`` then looks at what came after."""
    source = {d["name"]: d.get("custom_deliver_against") for d in docs if d.get("transaction_mode") == HAND_OVER}
    leave_out = source.get(leave_out) or leave_out
    left = [d for d in docs if d["name"] not in source and d["name"] != leave_out]
    return left, not leave_out and any(d.get("transaction_mode") != ORDER for d in left)


def used_before(left: list, docs: list, later: list) -> bool:
    """Whether one of ``left`` (``still_counts``) is a use. ``later``: the orders that replaced one of ``docs``, and the returns
    against one, a cancel among them."""
    orders = {o["name"] for o in standing([d for d in left + later if d.get("transaction_mode") == ORDER])}
    source = {d["name"]: d.get("custom_deliver_against") for d in docs if d.get("transaction_mode") == HAND_OVER}
    replaced = {source.get(n) or n for n in replaced_by_exchange(docs, later).values()}
    return any(d["name"] not in replaced and (d.get("transaction_mode") != ORDER or d["name"] in orders) for d in left)


def on_check(ctx: dict, rules: dict, look) -> dict:
    """The answer for one check. Every group rule first, then the sale-needed cap (neither reads anything). Then what the shop
    has to be asked, all at once: ``look(asks)`` gives a function for each ask, in their order, that answers it or raises.

    - ``("list", segment)``: ``None`` when the customer is on it, else whether anybody is;
    - ``("once", coupon)``: whether the customer has used it;
    - ``("first",)``: whether they have bought before.

    The first refusal is the answer, whatever a later ask failed with; else allow."""
    mine = [c for c in ctx["coupon_codes"] if c in rules]     # in the sale's order (sorted, by the contract)
    for c in mine:
        group = rules[c]["group"]
        if group and (ctx.get("customer_group") or "") != group:
            return {"verdict": "refuse", "reason": plain(
                f"Coupon {plain(c, 30)} is only for customers in {plain(group, 30)}. " + IN_GROUP)}
    capped = over_cap(ctx, rules, mine)
    if capped:
        return capped
    asks = {("list", rules[c]["list"]): None for c in mine if rules[c]["list"]}
    asks.update({("once", c): None for c in mine if rules[c]["once"]})
    asks.update({("first",): None for c in mine if rules[c]["first"]})
    if not asks:
        return {"verdict": "allow"}
    named = bool(ctx.get("customer"))
    told = dict(zip(asks, look(list(asks)))) if named else {}

    def refuse(c: str, n: int, why: str, step: str) -> dict:
        return {"verdict": "refuse", "reason": plain(f"Coupon {plain(c, n)} {why} " + step)}
    for c in [c for c in mine if rules[c]["list"]]:       # ⛔ never the segment's name: it says something about the customer at the counter
        anybody = told[("list", rules[c]["list"])]() if named else True
        if anybody is not None:
            return (refuse(c, 40, "is only for the customers it was sent to.", SENT_TO) if anybody else
                    refuse(c, 30, "is for a customer list that has nobody on it.", TELL_OFFICE))
    for c in [c for c in mine if rules[c]["once"]]:
        if not named:
            return refuse(c, 40, "is once for each customer.", ADD_CUSTOMER)
        if told[("once", c)]():
            return refuse(c, 30, "is once for each customer, and this customer has used it.", USED)
    for c in [c for c in mine if rules[c]["first"]][:1]:
        if not named:
            return refuse(c, 40, "is for a first purchase only.", ADD_CUSTOMER)
        if told[("first",)]():
            return refuse(c, 30, "is for a first purchase only; this customer has bought before.", NEW_CUSTOMER)
    return {"verdict": "allow"}


# ---------- the button *Check the list*, on a rule in Desk ----------

LIST_TITLE = "Check the list"
NOT_READ = ("Coupon rules may not read your lists yet. Install Customer segments if you have not. Then, in Role Permissions Manager, choose Segment "
            "member and give the role Coupon rules service Read. Still the same? Press Connect again on the app's package.")
NO_LIST = "This rule names no segment: any customer can use the coupon, as far as a list goes."


def list_answer(segment: str, members: int) -> dict:
    """What *Check the list* says of the segment on a rule: how many can use the coupon, or what to put right."""
    name = plain(segment, 60)
    if not members:
        return message(f"Nobody is on {name}, so nobody can use this coupon. Check the name, letter for letter. A segment in Draft has no "
                       "customers; an Active one has them within the hour.")
    who = "1 customer is" if members == 1 else f"{members:,} customers are"
    return message(f"{who} on {name}, and only they can use this coupon. Pause the segment on the day you send the code: while it is Active, "
                   "customers join and leave it.", "success")


def message(body: str, level: str = "warning") -> dict:
    return {"message": {"title": LIST_TITLE, "body": plain(body, 280), "level": level}}
