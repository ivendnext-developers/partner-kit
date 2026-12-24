"""S50 — *Account buyers*: who may buy on a customer's account (no framework, no network), shared by the service and its tests.

The retailer keeps one record per account customer (``<prefix> Account Buyers``, named by the customer) with a row for each
person who may buy on that account: a name, and if the retailer wants them a number, a last day and a largest sale. The
cashier types the buyer's name or number in the sale detail the retailer chose (``<prefix> Account Buyers Settings``,
*Buyer is typed in*). ``judge`` answers for a sale to a customer who has a record, at a till that offers a payment method of
type *On Account*:

- the name typed is on that record, not past its last day, and the sale is not over its largest: ``allow``;
- the number typed is: ``ask``, the cashier compares the name with the card (*No* goes back to the basket);
- anything else: ``allow`` with every *On Account* method this till offers left out, and why. Cash and cards stay. Where the
  till offers nothing else, ``refuse`` with the same sentence.

**The match** compares whole texts, tidied the same way on both sides (``tidy``): spaces at the ends dropped, several read as
one, capitals and invisible marks ignored. A number is text, so *0042* is not *42*; an accent counts; nothing near is taken.
**The last day** counts on the store's own calendar. **The largest sale** is compared with the sale's whole total, tax
included, in the sale's own currency. A row that does not carry the sale's own customer is never used.

It judges the name on the sale. The cashier still looks at the person's card.
"""

from __future__ import annotations

import datetime
import unicodedata
from decimal import Decimal, InvalidOperation

from details import plain

EXCLUDE_MAX = 20      # the contract's most methods one answer leaves out
# a left join: one row per person, and one with no person for a record whose table is empty
FIELDS = ("customer", "buyers.buyer as buyer", "buyers.number as number", "buyers.until as until",
          "buyers.largest_sale as largest_sale")
YES, NO = "Yes, it is", "No"


def tidy(value) -> str:
    """What two texts are compared by."""
    text = "".join(ch for ch in str(value or "") if unicodedata.category(ch) != "Cf")
    return unicodedata.normalize("NFC", " ".join(text.split()).casefold())


def _day(value) -> datetime.date | None:
    """A row's last day, ``None`` when blank. Anything else that is not a date is ``ValueError``: never no limit."""
    return datetime.date.fromisoformat(str(value)[:10]) if value else None


def _amount(value) -> Decimal | None:
    """A row's largest sale, ``None`` when blank or 0. Anything else that is not an amount is ``ValueError``."""
    try:
        d = Decimal(str(value or 0))
    except InvalidOperation:
        raise ValueError("a largest sale is not an amount") from None
    if not d.is_finite():
        raise ValueError("a largest sale is not an amount")
    return d if d > 0 else None


def people_of(rows, customer: str) -> list | None:
    """The people on ``customer``'s record, from its list read; ``None`` when there is no record (deleted a moment ago), an
    empty list for a record with no rows (nobody may buy). A row of another customer is left out."""
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("the retailer's buyers are not a list of records")
    mine = [r for r in rows if r.get("customer") == customer]
    if not mine:
        return None
    return [{"buyer": " ".join(str(r["buyer"]).split()), "number": str(r.get("number") or ""), "until": _day(r.get("until")),
             "largest": _amount(r.get("largest_sale"))} for r in mine if tidy(r.get("buyer"))]


def on_account(ctx: dict, methods) -> list:
    """The methods of type *On Account* this till offers, in its order: naming one it does not offer voids the answer."""
    return [t for t in dict.fromkeys(ctx["offered_tenders"]) if t in methods]


def money(minor: int, exponent: int, currency: str = "") -> str:
    """``minor`` units as the till shows an amount: ``NGN 2,000.00``. S46's (``payrules.py``), copied."""
    whole, frac = divmod(abs(minor), 10 ** exponent)
    return f"{plain(currency, 3)} {whole:,}{f'.{frac:0{exponent}d}' if exponent else ''}".strip()


def judge(ctx: dict, detail: str, people: list, methods: list, today) -> dict:
    """The answer for a sale to a customer who has a record. ``methods`` is ``on_account``'s; ``today`` is called for the
    store's own day only when a matched person has a last day."""
    typed = next((a.get("value") for a in ctx["sale_attributes"] if a["name"] == detail), None)
    want = tidy(typed)
    if not want:
        return _without(ctx, methods, f"This account lists who may buy on it. Go back, fill {plain(detail, 40)} in Sale "
                                      "details, and tap Checkout again.")
    found = [p for p in people if want in (tidy(p["buyer"]), tidy(p["number"]))]
    if not found:
        return _without(ctx, methods, f"{plain(typed, 40)} is not on this account's list. Check the name or type their "
                                      "number, or take another payment.")
    if len(found) > 1:
        return _without(ctx, methods, f"Two rows on this account's list match {plain(typed, 30)}. Take another payment, and "
                                      "ask your office to correct the list.")
    who, name = found[0], plain(found[0]["buyer"], 40)
    if who["until"] and today() > who["until"]:
        d = who["until"]
        return _without(ctx, methods, f"{name} could buy on this account until {d.day} {d:%b %Y}. Take another payment, or "
                                      "ask your office.")
    exp, total = ctx["currency_exponent"], ctx["totals"]["grand_minor"]
    if who["largest"] and total > who["largest"] * 10 ** exp:
        most = money(int(who["largest"] * 10 ** exp), exp, ctx.get("currency") or "")
        return _without(ctx, methods, f"{plain(name, 26)} may buy up to {most} a sale on this account. This sale is "
                                      f"{money(total, exp, ctx.get('currency') or '')}. Take another payment.")
    if want != tidy(who["buyer"]):          # the number was typed: the cashier compares the name
        return {"verdict": "ask", "question": plain(f"{plain(typed, 40)} is {name} on this account. Is that the name on their "
                                                    "card?"), "buttons": {"yes": YES, "no": NO}}
    return {"verdict": "allow"}


def _without(ctx: dict, methods: list, words: str) -> dict:
    """On Account left out, in ``words``; a refusal where the till would be left with nothing, or with a list cut short."""
    if set(methods) == set(ctx["offered_tenders"]) or len(methods) > EXCLUDE_MAX:
        return {"verdict": "refuse", "reason": plain(words)}
    return {"verdict": "allow", "exclude_tenders": methods, "reason": plain(words)}


def _whole(n) -> bool:
    return isinstance(n, int) and not isinstance(n, bool)


def check_context(ctx: dict) -> dict:
    """What this rule reads of the call beyond ``details.check_context``, or ``ValueError``."""
    offered, totals, exp = ctx.get("offered_tenders"), ctx.get("totals"), ctx.get("currency_exponent")
    if not isinstance(offered, list) or not all(isinstance(t, str) for t in offered):
        raise ValueError("offered_tenders is a list of text")
    if not _whole(exp) or not 0 <= exp <= 4 or not isinstance(totals, dict) or not _whole(totals.get("grand_minor")):
        raise ValueError("currency_exponent and totals.grand_minor are whole numbers")
    return ctx
