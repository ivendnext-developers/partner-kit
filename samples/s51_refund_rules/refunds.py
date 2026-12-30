"""S51 — *Refund rules*: the pure core (no framework, no network), shared by the service and its tests.

A **check before payment** (``check/1``) that judges refunds only. Before the refund choices open on every refund the till
pays (``stage: "return"``), the retailer's server sends the refund, the methods the refund chooser offers
(``offered_tenders``) and the original it refunds (``return_of``: the sale, an order or a layaway plan, with ``paid_by``, the
names of the payment methods that paid it). The retailer keeps one settings record (``<prefix> Settings``, named
``Default``; no record: every rule off) and ``on_check`` answers:

- **Refund by the sale's own methods** (``same_methods``): on a return against a sale, an order or a plan, the methods that
  paid it, the retailer's store credit method and its *Always allowed* methods stay; every other offered method is taken off
  (``exclude_tenders``), and when none would stay the refund is refused;
- **Without its sale, only these methods** (``without_sale``): on a return without its sale, the named methods and the
  store credit method stay, every other offered method is taken off, and when none of them is offered the refund is
  refused. None named: with the methods rule on, the *Always allowed* methods and store credit stay (or a return without
  its receipt would be the way round the rule); with it off, as today.

- **No refund of a line sold at a discount** (``no_discounted``): a return against a sale is refused, naming the first line
  coming back that was sold with a line discount, a coupon, a promotion or a share of a discount off the whole sale, or, from
  release 27.1.0, at a price below its list price (one the cashier typed, or a pricing rule set). An
  order or a layaway plan canceled before its goods were handed over is paid back: nothing sold comes back there;
- **Refund approval in Desk from** (``desk_from``): from this amount the refund is refused until an approved request for
  the sale covers it (the app's own record, ``<prefix> Refund Approval``, with a workflow the retailer may change). The amount
  judged is this refund and the refunds the sale has had already, so a large refund in parts meets the same limit.

``on_approval`` answers the app's second check, *Refund approvals*: from **Manager approves at the till from**
(``till_from``) a manager who is not the cashier signs in at the till. It is a check of its own because an ``approve`` can
carry no methods taken off; the till merges the two answers. An approved request that covers the refund stands in for the
sign-in. A return without its sale from the Desk amount is never refused for it (no request can name its sale): a manager
signs in for it.

The limits are in one currency, ``limit_currency``: a refund in another is not judged by them.

``offered_tenders`` is the POS Profile's whole payment table, a method the store switched off for returns included (the
till grades its rows, never filters them, other than the methods no refund may use): a refusal fires only when none of
those would stay.

Which store's sales a till may refund is the retailer's own setting, not this app's: with *Use inter-store transactions*
off (Retail Setting, the default) a till opens only its own store's sales for a return.

A sale (``stage: "sale"``) and a return whose total is 0 or more are allowed without a rule. An exchange's returned items
are always a return with a negative total (their credit note is checked alone), so they are judged. The store credit method is never taken off, so an exchange, whose returned
items book store credit, goes on.

⛔ No answer moves money: no price, no line, no amount.

``verify`` and ``plain`` are S50's (``samples/s50_required_sale_details/details.py``, S46's before it), copied: a defect
there is a defect here.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

SKEW_S = 300          # a request stamped further than this from our clock is refused (a replay window, not a clock)
TEXT_MAX = 140        # every sentence the till shows: plain text, 1 to 140 characters (the extension points' rule)
EXCLUDE_MAX = 20      # the check takes off 1 to 20 methods (the contract's limit)
LINES_MAX = 500       # the check sends at most 500 lines: a return that arrives with 500 may have more
APPROVED = "Approved"  # what the workflow writes in ``finished_as`` when a Refund approval is approved
NOTHING_SET = "No method is set for a return without its sale. Get a manager."   # yours to reword, as every sentence here


def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the request is the retailer's, else why not. The signature is base64 HMAC-SHA256 of
    ``<timestamp>.<raw body>`` with the subscription's secret (the installer handed it back once)."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit() and len(ts) <= 12) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig.encode()):
        return "the signature does not match"
    return ""


def _texts(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def check_context(body: dict) -> dict:
    """The check's context, or ``ValueError`` — only the shape this app reads, checked before any decision."""
    if not isinstance(body, dict) or body.get("point") != "check/1":
        raise ValueError("not a check/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or ctx.get("stage") not in ("sale", "return"):
        raise ValueError("no context")
    if ctx["stage"] == "sale":
        return ctx
    totals = ctx.get("totals")
    if not isinstance(totals, dict) or not isinstance(totals.get("grand_minor"), int) or isinstance(totals["grand_minor"], bool):
        raise ValueError("a return's totals carry its grand total")
    if not _texts(ctx.get("offered_tenders")):
        raise ValueError("a return names the methods offered")
    ro = ctx.get("return_of")
    if not isinstance(ro, dict) or not isinstance(ro.get("invoice"), str) or not isinstance(ro.get("channel"), str) \
            or not _texts(ro.get("paid_by")):
        raise ValueError("a return names what it refunds and the methods that paid it")
    if not isinstance(ctx.get("lines"), list) or not all(isinstance(ln, dict) for ln in ctx["lines"]):
        raise ValueError("a return lists its lines")
    return ctx


def _methods(rows) -> list:
    """The Modes of Payment of a settings table, in the order kept, each once."""
    out = []
    for r in rows if isinstance(rows, list) else []:
        mop = r.get("mode_of_payment") if isinstance(r, dict) else None
        if isinstance(mop, str) and mop and mop not in out:
            out.append(mop)
    return out


def _amount(value) -> Decimal | None:
    """A limit of the settings record: blank, 0 and anything that is no amount read as no limit."""
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        return None
    return amount if amount.is_finite() and amount > 0 else None


def settings_of(doc) -> dict | None:
    """The retailer's settings from its record (``None``: no record, every rule off). Anything that is not a record is
    ``ValueError``."""
    if doc is None:
        return None
    if not isinstance(doc, dict):
        raise ValueError("the retailer's settings are not a record")
    credit = doc.get("store_credit")
    return {"same_methods": doc.get("same_methods") in (1, "1", True),
            "store_credit": credit if isinstance(credit, str) else "",
            "always": _methods(doc.get("always_allowed")),
            "without_sale": _methods(doc.get("without_sale")),
            "no_discounted": doc.get("no_discounted") in (1, "1", True),
            "till_from": _amount(doc.get("till_from")),
            "desk_from": _amount(doc.get("desk_from")),
            "currency": doc.get("limit_currency") or ""}


MARKS = "‌‍‎‏؜"   # joiners and direction marks Arabic and Persian text carries: the till keeps them


def plain(text, n: int = TEXT_MAX) -> str:
    """Plain text the till accepts: printable (and the marks it allows), no ``<`` or ``>``, at most ``n`` characters."""
    text = "".join(ch for ch in str(text) if ch.isprintable() or ch in MARKS).replace("<", "").replace(">", "").strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def _names(methods) -> str:
    return plain(", ".join(methods), 60)


def minor(amount, exponent: int) -> int:
    """An amount in the currency's smallest unit, as the check sends money."""
    return int((Decimal(str(amount or 0)) * (Decimal(10) ** exponent)).to_integral_value(ROUND_HALF_UP))


def _money(minor_units: int, ctx: dict) -> str:
    e = ctx["currency_exponent"]
    return f"{Decimal(minor_units).scaleb(-e):,.{e}f} {ctx['currency']}"


def went_back(row: dict, exponent: int) -> int:
    """What one booked refund gave the customer, in the smallest unit. The credit note of a canceled order or plan carries the
    whole value of the goods, and its ``custom_ar_payment_total`` all that was held for them: a plan's fee, or money that Desk
    did not pay out, is still in it. What went back is ``paid_amount``, there and on an order's pay-back (*AR-SO*)."""
    return -minor(row.get("paid_amount" if row.get("transaction_mode") in ("Order", "AR-SO") else "grand_total"), exponent)


def pays_back(ctx: dict) -> bool:
    """Whether the call is a return that gives money back: nothing else is judged, or needs a read."""
    return ctx["stage"] == "return" and ctx["totals"]["grand_minor"] < 0


def limit(ctx: dict, settings: dict, name: str) -> int | None:
    """``till_from`` or ``desk_from`` in the refund's smallest unit; ``None``: no limit, or one in another currency."""
    if not settings[name] or settings["currency"] not in ("", ctx["currency"]):
        return None
    return minor(settings[name], ctx["currency_exponent"])


def below_list(ln: dict) -> bool:
    """Whether the line was sold for less than its item's list price: a price the cashier typed, or one a pricing rule set, leaves
    ``discount_minor`` at 0. Release 27.1.0 sends ``list_minor`` on each line; 26.12.0 sends none, and there the line reads as at
    its price."""
    return (ln.get("rate_minor") or 0) < (ln.get("list_minor") or 0)


def discounted(ctx: dict) -> dict | None:
    """The first line coming back that was sold at a discount. A returned line's ``discount_minor`` is below 0 for a line
    discount, a coupon and its share of a discount off the whole sale; the promotion marks are the engine's own."""
    return next((ln for ln in ctx["lines"] if (ln.get("qty_milli") or 0) < 0
                 and ((ln.get("discount_minor") or 0) < 0 or ln.get("promo_qty_milli") or ln.get("is_free_item") or below_list(ln))), None)


def _discount_answer(ctx: dict, settings: dict) -> dict | None:
    if not settings["no_discounted"] or ctx["return_of"]["channel"] in ("none", "layaway"):
        return None
    line = discounted(ctx)
    if line:
        name = plain(line.get("item_name") or line.get("item_code"), 60)
        how = ("at a discount" if (line.get("discount_minor") or 0) < 0 else
               "in a promotion" if line.get("promo_qty_milli") or line.get("is_free_item") else      # the item bought at its price in a promotion, too
               "below its list price")
        return {"verdict": "refuse", "reason": plain(f"{name} was sold {how}, so it is not refunded. Take it off the return.")}
    if len(ctx["lines"]) >= LINES_MAX:
        return {"verdict": "refuse", "reason": "This return has too many lines to check. Bring it back in two returns."}
    return None


def needs_sale(ctx: dict, settings: dict | None) -> bool:
    """Whether the first check's answer needs the sale and what stands on it (``standing``)."""
    if not settings or not pays_back(ctx) or ctx["return_of"]["channel"] == "none":
        return False
    return limit(ctx, settings, "desk_from") is not None or (
        ctx["return_of"]["channel"] == "order" and _discount_answer(ctx, settings) is not None)


def on_check(ctx: dict, settings: dict | None, sale: dict | None = None) -> dict:
    """The first check's answer. ``sale`` (when ``needs_sale``): ``handed_over`` (False: an order canceled before its goods
    were handed over), ``refunded`` (what the sale's earlier refunds gave back) and ``approved`` (the largest approved
    request for it), both in the smallest unit."""
    if not settings or not pays_back(ctx):
        return {"verdict": "allow"}
    if not sale or sale["handed_over"]:
        out = _discount_answer(ctx, settings)
        if out:
            return out
    desk = limit(ctx, settings, "desk_from")
    if desk is not None and sale:
        total = sale["refunded"] - ctx["totals"]["grand_minor"]
        if total >= desk and sale["approved"] < total:
            return {"verdict": "refuse", "reason": plain(
                f"Needs a Refund approval in Desk: sale {ctx['return_of']['invoice']}, amount {_money(total, ctx)}. Ask your manager.")}
    return _methods_answer(ctx, settings)


def on_approval(ctx: dict, settings: dict | None, sale: dict | None = None) -> dict:
    """The second check's answer: a manager signs in at the till. Without ``sale`` a return against one is judged on its own
    amount (the service asks for the sale first; ``None``: the site did not give it)."""
    if not settings or not pays_back(ctx):
        return {"verdict": "allow"}
    till, desk = limit(ctx, settings, "till_from"), limit(ctx, settings, "desk_from")
    own = -ctx["totals"]["grand_minor"]
    if ctx["return_of"]["channel"] == "none":
        limits = [x for x in (till, desk) if x is not None]
        if not limits or own < min(limits):
            return {"verdict": "allow"}
        return {"verdict": "approve", "reason": plain(f"Refunds without a sale from {_money(min(limits), ctx)} need a manager's approval.")}
    total = own + (sale["refunded"] if sale else 0)
    if till is None or total < till or (sale and sale["approved"] >= total):
        return {"verdict": "allow"}
    return {"verdict": "approve", "reason": plain(f"The refunds of this sale come to {_money(total, ctx)}. A manager approves from {_money(till, ctx)}.")}


def _methods_answer(ctx: dict, settings: dict) -> dict:
    """The methods this refund may go back by (1.0's rules)."""
    ro, offered = ctx["return_of"], ctx["offered_tenders"]
    credit = [settings["store_credit"]] if settings["store_credit"] else []     # never taken off: an exchange books it
    if ro["channel"] == "none":
        if settings["without_sale"]:
            keep = list(dict.fromkeys(settings["without_sale"] + credit))
        elif settings["same_methods"]:          # no methods named: the methods rule still holds, or a no-receipt return
            keep = list(dict.fromkeys(settings["always"] + credit))   # would be the way round it (the review's MAJOR)
        else:
            return {"verdict": "allow"}
        if not keep:                            # nothing set for it (a blank store credit method written over the API)
            return {"verdict": "refuse", "reason": NOTHING_SET}
        some = plain(f"Without its sale, refunded only by {_names(keep)}.")
        none = plain(f"A return without its sale is refunded only by {_names(keep)}, not offered at this till.")
    elif settings["same_methods"]:
        keep = list(ro["paid_by"]) + settings["always"] + credit
        some = "Refunded only by the methods your rules keep for this sale."
        none = "None of the methods that paid for this can take its refund here. Get a manager."
    else:
        return {"verdict": "allow"}
    off = [t for t in dict.fromkeys(offered) if t not in keep]
    if not off:
        return {"verdict": "allow"}
    if len(off) == len(dict.fromkeys(offered)):
        return {"verdict": "refuse", "reason": none}
    if len(off) > EXCLUDE_MAX:
        return {"verdict": "refuse", "reason": "This till offers more methods than the refund rules can take off. Get a manager."}
    return {"verdict": "allow", "exclude_tenders": off, "reason": some}
