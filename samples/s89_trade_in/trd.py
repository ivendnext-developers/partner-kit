"""S89 — *Trade-in*: the pure core (no framework, no network), shared by the service and its tests.

One **trade-in** holds one device a customer hands in at the till: its serial number, the model, the condition and the one
**agreed value**. That figure is the stock receipt's rate, the gift card's total and the balance record's amount; nothing is
read again from the price list once the service has claimed the trade-in.

- ``value`` reads what the cashier typed, in the company's currency's own decimals;
- ``needs_manager`` says when a store manager decides (above the store's limit, above the price list, or no limit set);
- ``card_item_problem``, ``account_of`` and ``location_problem`` say what is missing before a store may buy anything;
- ``model_problem`` says why a price row's stock item cannot be received at the agreed value;
- ``flagged`` finds the return of a first sale that was booked after the phone was taken in.

``verify``, ``check_press`` and ``message`` are the Desk button's, as S70's (``samples/s70_supplier_funding/spf.py``), and
``read_context`` and ``sign`` the page's, as S17's (``samples/s17_partner_page/page.py``): a defect there is a defect here.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import re
import secrets
import time
from decimal import Decimal, InvalidOperation

PREFIX = "PP TRD"
STATES = ("Valued", "Waiting for a manager", "Approved", "Taking in", "Taken in", "Not taken in", "Dropped", "Undo asked", "Undoing", "Undone")
TAKEN, NOT_TAKEN, DROPPED, UNDONE = "Taken in", "Not taken in", "Dropped", "Undone"     # finished_as, written by the workflow
GRADES = (("like_new", "Like new", "No marks, everything works"), ("good", "Good", "Light marks, everything works"), ("worn", "Worn", "Clear marks or a fault"))
STALE_S = 300                   # a claim or a press this old was left behind: nobody is working on it any more
SKEW_S = 300                    # a Desk press stamped further than this from our clock is refused (a replay window)
CONTEXT_SKEW_S = 60
DETAIL_MAX = 140                # a sale detail's length on the till
STANDARD = "Standard Cost"
THE_ONE = "Trade-in settings"      # the one settings record, made by the install: a Desk button cannot sit on a single record type
# a currency's own decimals where they are not two (ISO 4217), as S83's
DECIMALS = {**dict.fromkeys("BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX VND VUV XAF XOF XPF".split(), 0),
            **dict.fromkeys("BHD IQD JOD KWD LYD OMR TND".split(), 3)}
_SERIAL = re.compile(r"[A-Z0-9][A-Z0-9 ./_-]{2,59}")


def use_prefix(prefix: str):
    """The names under another prefix: *IVENDNEXT TRD Trade-in* for the library's app."""
    global PREFIX, TRADE, PRICE, SETTINGS, CREDIT, LINK, LOCATION, LIMIT
    PREFIX, low = prefix, prefix.lower().replace(" ", "_")
    TRADE, PRICE, SETTINGS, CREDIT = (f"{prefix} {x}" for x in ("Trade-in", "Price", "Settings", "Trade-in credit"))
    LINK, LOCATION, LIMIT = f"{low}_trade_in", f"{low}_location", f"{low}_limit"


use_prefix(PREFIX)


def named(word: str) -> str:
    """A state or a step as the site names it."""
    return f"{PREFIX} {word}"


def own(state) -> str:
    """One of the app's own states by its word, or ``""`` for a state of the retailer's: *Approved*, which every site ships, is not ours."""
    s = str(state or "")[len(PREFIX) + 1:] if str(state or "").startswith(PREFIX + " ") else ""
    return s if s in STATES else ""


def words_of(state) -> str:
    """A state as a person reads it: the app's own without the prefix, a retailer's own as it is."""
    s = str(state or "")
    return s[len(PREFIX) + 1:] if s.startswith(PREFIX + " ") else s


# ---- the device and its value --------------------------------------------------------------------------------------

def serial_of(text) -> str:
    """The number as the site stores it (capitals, no space around it), or ``""`` when it cannot be one device's number: the site
    splits a serial at a comma or a new line."""
    s = " ".join(str(text or "").upper().split()) if isinstance(text, (str, int)) else ""
    return s if _SERIAL.fullmatch(s) else ""


def decimals(currency: str) -> int:
    return DECIMALS.get(currency or "", 2)


def value(typed, currency: str) -> Decimal | None:
    """The agreed value, or None when it is not an amount above 0 in the currency's own decimals."""
    try:
        v = Decimal(str(typed).strip())
    except (InvalidOperation, ValueError):
        return None
    if not v.is_finite() or v <= 0 or v >= Decimal(10) ** 9 or v != v.quantize(Decimal(1).scaleb(-decimals(currency))):
        return None
    return v


def number(x) -> Decimal:
    try:
        return Decimal(str(x or 0))
    except InvalidOperation:
        return Decimal(0)


def grades(row: dict) -> list[dict]:
    """The conditions the buying team priced on a row, each with its value."""
    return [{"grade": label, "about": about, "value": str(number(row.get(field)))} for field, label, about in GRADES if number(row.get(field)) > 0]


def listed(row: dict, grade: str) -> Decimal:
    return next((number(row.get(field)) for field, label, _ in GRADES if label == grade), Decimal(0))


def needs_manager(agreed, on_list, limit) -> bool:
    """A store manager decides above the store's limit and above the price list. No limit set reads 0, so there each one does."""
    return number(agreed) > min(number(limit), number(on_list))


def card_number() -> str:
    """16 digits from a secure random source, never starting with 0 (a sheet would drop it)."""
    return str(secrets.randbelow(9 * 10 ** 15) + 10 ** 15)


# ---- what is missing before a store may take a device in -----------------------------------------------------------

def card_item_problem(item: dict | None) -> str:
    """The gift card item's settings, read again at every take-in: the site copies them onto each card."""
    if not item:
        return "Choose the gift card item for trade-in credit in Trade-in settings."
    on = lambda f: bool(int(number(item.get(f))))                                                # noqa: E731
    name = item.get("item_name") or item.get("name")
    wrong = [w for bad, w in (
        (on("disabled"), "switch it on"), (not on("custom_is_gift_card"), "tick Is Gift Card"), (not on("custom_allow_multiple_redemptions"), "tick Allow Multiple Redemptions"),
        (int(number(item.get("custom_expiry_days"))) != 0, "set Expiry Days to 0"), (on("custom_recharge"), "untick Recharge"), (on("custom_cashback"), "untick Cashback"),
        (on("custom_use_as_store_credit"), "untick Use as Store Credit")) if bad]
    return f"On the gift card item {name}: {', '.join(wrong)}." if wrong else ""


def account_of(methods: list[dict], company: str) -> tuple[str, str]:
    """``(the one account, "")``: a card is spent at any store, and each store's till books it on that store's own gift card
    method, so the receipt credits the right account only when they all share one. Else ``("", what is wrong)``."""
    mine = [m for m in methods if m.get("company") == company]
    got = sorted({m.get("account") or "" for m in mine})
    if not mine or got == [""]:
        return "", f"Give a gift card payment method an account for {company} (Mode of Payment, type Gift Certificate)."
    if len(got) > 1:
        return "", f"The gift card payment methods of {company} use more than one account. Give them all the same one."
    return got[0], ""


def location_problem(store: dict, location: dict | None, sells_from: set) -> str:
    """The trade-in location named on the store. Never the place a till sells from: its count would be wrong."""
    name = store.get(LOCATION)
    if not name:
        return "names no Trade-in location"
    if not location or location.get("disabled"):
        return f"its trade-in location {name} is switched off"
    if location.get("is_group"):
        return f"its trade-in location {name} is a group: name a location in it"
    if location.get("company") != store.get("company"):
        return f"its trade-in location {name} belongs to another company"
    return f"its trade-in location {name} is where a till sells from: make one of its own" if name in sells_from else ""


def model_problem(item: dict | None, today_iso: str = "") -> str:
    """Why this stock item cannot be received at the agreed value (``""``: it can)."""
    if not item:
        return "is not there any more"
    if int(number(item.get("disabled"))):
        return "is switched off. Ask the back office to switch the item on again"
    end = str(item.get("end_of_life") or "")[:10]
    if end and today_iso and end <= today_iso:
        return "is past its end of life. Ask the back office to change the item's date"
    if not int(number(item.get("is_stock_item"))) or not int(number(item.get("has_serial_no"))):
        return "is not a stock item with serial numbers"
    # release 27.1.0: such an item enters stock at its standard rate, not at the agreed value, and books a gain nobody made
    if item.get("valuation_method") == STANDARD:
        return "is valued at standard cost and cannot be traded in"
    return ""


# ---- the flag ------------------------------------------------------------------------------------------------------

def serials_in(text) -> set:
    return {s.strip().upper() for s in str(text or "").replace(",", "\n").split("\n") if s.strip()}


def flagged(trades: list[dict], returns: list[dict], sold: dict) -> dict:
    """{trade-in: the return} for each device whose sale from BEFORE the trade-in was returned AFTER it. ``returns`` are the till
    returns' lines (``name``, ``against``, ``at``, ``serial_no``); ``sold`` is {sale: when it was made}."""
    out = {}
    for r in sorted(returns, key=lambda r: str(r.get("at"))):
        first = str(sold.get(r.get("against")) or "")
        for t in trades:
            made = str(t.get("creation") or "")
            if t["name"] not in out and t.get("serial") in serials_in(r.get("serial_no")) and first and first < made < str(r.get("at")):
                out[t["name"]] = r["name"]
    return out


def on_the_sale(trades: list[dict]) -> list[dict]:
    """The page's one answer: each trade-in of this sale and its card's number, as two sale details of at most 140 characters."""
    names, cards = [], []
    for t in trades:
        n, c = names + [t["name"]], cards + [t["card_number"]]
        if max(len(", ".join(n)), len(", ".join(c))) > DETAIL_MAX:
            break
        names, cards = n, c
    return [{"sale_attribute": TRADE, "attribute_value": ", ".join(names)}, {"sale_attribute": CREDIT, "attribute_value": ", ".join(cards)}]


# ---- the page's context and its answer -----------------------------------------------------------------------------

def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def read_context(ctx, secret: str, now: float) -> tuple[dict | None, str]:
    """``(payload, "")`` for a context the site signed with ``secret`` that has not run out, else ``(None, why)``.
    ⛔ The signature is checked BEFORE the payload is parsed, over the bytes as they came (S17)."""
    if not isinstance(ctx, str) or ctx.count(".") != 1 or len(ctx) > 65536:
        return None, "unknown"
    body, sig = ctx.split(".")
    try:
        raw, got = _unb64(body), _unb64(sig)
    except (binascii.Error, ValueError):
        return None, "unknown"
    if not hmac.compare_digest(hmac.new(secret.encode(), raw, hashlib.sha256).digest(), got):
        return None, "unknown"
    try:
        payload = json.loads(raw)
    except ValueError:
        return None, "unknown"
    if not isinstance(payload, dict) or payload.get("v") != 1 or not isinstance(payload.get("nonce"), str):
        return None, "unknown"
    if not isinstance(payload.get("exp"), int) or now > payload["exp"] or payload.get("iat", 0) > now + CONTEXT_SKEW_S:
        return None, "late"
    return payload, ""


def sign(secret: str, timestamp: str, body: bytes) -> str:
    return base64.b64encode(hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).digest()).decode()


# ---- the Desk button -----------------------------------------------------------------------------------------------

def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the press is the retailer's, else why not."""
    if not timestamp or not signature or not str(timestamp).isdigit():
        return "unsigned"
    if abs((time.time() if now is None else now) - int(timestamp)) > SKEW_S:
        return "too old"
    return "" if hmac.compare_digest(sign(secret, str(timestamp), raw), signature) else "wrong signature"


def check_press(body) -> None:
    """The press is on the settings record. Raises ValueError for anything else."""
    records = ((body or {}).get("context") or {}).get("records") if isinstance(body, dict) else None
    if not isinstance(records, list) or len(records) != 1 or not isinstance(records[0], dict) or records[0].get("doctype") != SETTINGS:
        raise ValueError(f"the press names no {SETTINGS}")


def message(body: str, level: str = "info") -> dict:
    return {"message": {"title": "Trade-in", "body": body[:280], "level": level}, "refresh": True}
