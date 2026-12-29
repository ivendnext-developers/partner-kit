"""S25 — what a booked sale earned, said at the till: the answer to the extension point ``earn/1``
(``contracts/pages/earn.md``).

After a sale is booked the shop asks once: ``POST /ivendnext/earn`` with ``{"point": "earn/1", "context": {...}}``. This
module judges that sale with the SAME rules the card is issued by (``gcs.why_no_card``, ``gcs.why_not_item``,
``gcs.spend``, ``gcs.cards_for``), read from the shop with the shop's key, so the line the customer reads and the card the feed then
makes agree (unless the retailer changes the settings in the minute between the two). It books nothing: the card is still made from the feed's ``sale.booked`` (``cards.on_sale``).

The lines print on the customer's receipt: the customer's words, at most 48 plain characters each, the amount with its
currency. A reason that is the shop's business (switched off, another currency, an excluded group) answers ``none``
with no line, so nothing prints.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time

import cards
import gcs
import sales

PATH = "/ivendnext/earn"
READ_S = 1.2          # each read from the shop: settings, sale, payments, card item fit the 5 seconds the subscription allows
SKEW_S = 300          # a call more than five minutes old is refused
MAX_LINE = 48
WALK_IN = "No gift card: no customer on this sale."
NONE = {"verdict": "none"}


def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the call is the shop's, else why not: base64 HMAC-SHA256 of ``<timestamp>.<raw body>`` with the
    subscription's secret (S44's ``draw.verify``, the same contract)."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit()) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig.encode()):
        return "the signature does not match"
    return ""


def money(currency: str, amount, places: int) -> str:
    return f"{currency} {gcs.rnd(amount, places):,.{places}f}"


def _fit(*options: str) -> str:
    """The first wording that fits the receipt's line."""
    return next((o for o in options if len(o) <= MAX_LINE), options[-1][:MAX_LINE])


def answer(t, context: dict) -> dict:
    """The ``earn`` answer for the sale the context names, read fresh from shop ``t``."""
    s = cards.load_settings(t, frozenset)      # the till itself says whose sale is nobody's: no read of the stores here
    if s.why_not_ready():
        return NONE
    if context.get("walk_in"):        # the till's own anonymous customer: no named customer could claim a card
        return {"verdict": "none", "lines": [WALK_IN]}
    sale = sales.read_sale(t, context.get("invoice") or "", s)
    if not sale:
        return NONE
    if sales.swapped_from(t, sale):  # an exchange earns with the sale it began with, which this line cannot say in a few words
        return NONE
    group = context.get("customer_group") or sale.get("customer_group")
    if group is None and sale.get("customer"):
        group = (t.row("Customer", sale["customer"], ["customer_group"]) or {}).get("customer_group")
    why = gcs.why_no_card(sale, s, group)
    if why == "a walk-in":
        return {"verdict": "none", "lines": [WALK_IN]}
    if why or gcs.why_not_item(t.row("Item", s.card_item, sales.ITEM), s):
        return NONE
    spent = gcs.spend(sale)          # the feed's net_spend: a sale just booked has no return against it yet
    n = gcs.cards_for(spent, s)
    value = money(s.currency, s.card_value, s.places)
    if n:
        first = (_fit(f"You earned 1 gift card, {value}.", "You earned 1 gift card.") if n == 1 else
                 _fit(f"You earned {n} gift cards, {value} each.", f"You earned {n} gift cards."))
        lines = [first]
        if s.hold_hours:
            lines.append(f"Usable after {s.hold_hours} hour{'' if s.hold_hours == 1 else 's'}.")
        return {"verdict": "earned", "lines": lines}
    short = gcs.rnd(s.threshold, s.places) - gcs.rnd(spent, s.places)
    return {"verdict": "none", "lines": [_fit(f"Spend {money(s.currency, short, s.places)} more for one.",
                                              "Spend a little more for a gift card.")]}
