"""S63 — the rules: what the check answers at Pay, and what one sale owes the folio. Standard library only, no calls: the
service (``app.py``) and the worker (``worker.py``) do the talking, so every rule here runs in a test with no shop.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

MODE = "Room Charge"             # the tile's name when a store's row names none
TILE = "Custom"                  # the type of a tile a retailer names, as the recipe makes the room's
MONEY = ("Cash", "Credit Card", "Debit Card", "Cheque", "Gift Certificate", "Store Credit")     # the types that never are
ROOM, GUEST, FOLIO, TIP = "Room", "Guest", "Folio", "Tip"          # the sale details the manifest declares
DETAILS_TABLE = "custom_pos_invoice_sale_attribute"                # a sale's details, as POS Invoice holds them
DETAILS_ROW = "POS Invoice Sale Attribute"                          # that table's own record type
_NOT_PLAIN = re.compile(r"[<>\x00-\x1f\x7f  ‪-‮⁦-⁩-]")
_BOUND = re.compile(r"^(\S+) \((.*)\)$", re.S)


def plain(text, limit: int = 140) -> str:
    """Text the till accepts: no markup or control characters, at most ``limit`` characters."""
    return _NOT_PLAIN.sub(" ", str(text or "")).strip()[:limit].strip()


def settings_of(doc: dict | None) -> dict:
    """{store: its row}, from the app's one settings record."""
    out = {}
    for row in (doc or {}).get("stores") or []:
        if row.get("store"):
            out[row["store"]] = {"store": row["store"], "system": row.get("hotel_system") or "",
                                 "connection": row.get("connection") or "", "charge_code": (row.get("charge_code") or "").strip(),
                                 "tip_code": (row.get("tip_code") or "").strip(),
                                 "roundup_code": (row.get("roundup_code") or "").strip(),
                                 "mode": (row.get("mode_of_payment") or "").strip() or MODE}
    return out


def details_of_ctx(ctx: dict) -> dict:
    return {str(r.get("name")): str(r.get("value") or "").strip() for r in ctx.get("sale_attributes") or []}


def details_of_sale(inv: dict) -> dict:
    return {str(r.get("sale_attribute")): str(r.get("attribute_value") or "").strip() for r in inv.get(DETAILS_TABLE) or []}


def tip_of(text: str, decimals: int = 2) -> Decimal | None:
    """The tip typed on the sale: 0 when none, None when it is not an amount. A separator may only start the currency's own
    decimals, so "50,000" is never read as fifty where a currency has two."""
    if not text:
        return Decimal(0)
    whole, sep, frac = text.replace(",", ".").partition(".")
    if not whole.isascii() or not whole.isdigit() or (sep and not (frac.isascii() and frac.isdigit() and len(frac) <= decimals)):
        return None
    try:
        return Decimal(f"{whole}.{frac or 0}")
    except InvalidOperation:
        return None


# ---- the Folio on the sale ------------------------------------------------------------------------------------------
# The Folio detail carries the room and guest it was found for, so a room corrected after the check is looked up again
# and never posted to the first room's guest: "R-1001 (412 Smith)".

def folio_text(folio: str, room: str, guest: str) -> str:
    return plain(f"{folio} ({room} {guest})")


def folio_id(text: str) -> str:
    m = _BOUND.match(text or "")
    return m.group(1) if m else ""


def folio_fits(text: str, room: str, guest: str) -> bool:
    fid = folio_id(text)
    return bool(fid) and text == folio_text(fid, room, guest)


# ---- the check at Pay -----------------------------------------------------------------------------------------------

def _dim(mode: str, reason: str) -> dict:
    return {"verdict": "allow", "exclude_tenders": [mode], "reason": plain(reason)}


def check_return(ctx: dict, mode: str) -> dict:
    """A refund goes on a room only when the room paid the sale. A room charge goes back to the room, and a split's card gets its
    share: every other offered tender is dimmed. Store credit is dimmed with them, which is what refuses an exchange of
    such a sale. A sale the room did not pay (or a refund without its sale) never goes back on a room: Room Charge alone
    is dimmed, and only when the till offers it (naming a tender it did not offer gets the whole answer refused)."""
    return_of = ctx.get("return_of") or {}
    paid_by = set(return_of.get("paid_by") or [])
    if mode not in paid_by:
        if mode not in (ctx.get("offered_tenders") or []):
            return {"verdict": "allow"}
        if return_of.get("channel") == "none":      # a room charge goes back through its sale, whose room was confirmed
            return _dim(mode, f"To put a {mode} back on the room, find its sale in Returns.")
        return _dim(mode, f"{mode} is only for a sale that went on a room. Pay it back another way.")
    off = [t for t in ctx.get("offered_tenders") or [] if t not in paid_by][:20]
    if not off:
        return {"verdict": "allow"}
    return {"verdict": "allow", "exclude_tenders": off, "reason": "This went on a room. Return it and ring it again."}


def check_sale(ctx: dict, mode: str) -> tuple[dict | None, str, str]:
    """(the answer, "", "") when the details settle it, or (None, room, guest) when the hotel system must be asked."""
    if mode not in (ctx.get("offered_tenders") or []):
        return {"verdict": "allow"}, "", ""
    d = details_of_ctx(ctx)
    room, guest = d.get(ROOM, ""), d.get(GUEST, "")
    if not room:
        return _dim(mode, "Type the room and the guest's surname on Sale details."), "", ""
    if not guest:
        return _dim(mode, f"Type the guest's surname for room {room} on Sale details."), "", ""
    if tip_of(d.get(TIP, ""), int(ctx.get("currency_exponent") or 0)) is None:
        return _dim(mode, "The tip on Sale details is not an amount."), "", ""
    if folio_fits(d.get(FOLIO, ""), room, guest):       # asked again on the filled sale: the same answer, no second call
        return {"verdict": "allow", "fill": {FOLIO: d[FOLIO]}}, "", ""
    return None, room, guest


def found(folio: str, room: str, guest: str) -> dict:
    return {"verdict": "allow", "fill": {FOLIO: folio_text(folio, room, guest)}}


def not_confirmed(mode: str, reason: str) -> dict:
    return _dim(mode, reason)


def hotel_down(room: str) -> dict:
    return {"verdict": "ask", "question": plain(f"The hotel system isn't answering. Charge room {room} anyway?")}


# ---- what one sale owes the folio -----------------------------------------------------------------------------------

def share_of(inv: dict, mode: str) -> float:
    """The sale's own Room Charge rows: on a split, only this share reaches the folio. A return's rows are negative.
    A card, cash or another payment of its own type never counts, so a store's row that names *Credit Card* puts no card on
    a folio."""
    return round(sum(float(p.get("amount") or 0) for p in inv.get("payments") or [] if p.get("mode_of_payment") == mode
                     and (mode == MODE or p.get("type") not in MONEY)), 6)


def tile_of(inv: dict) -> str:
    """The tile this sale was paid on, whatever the store's settings say: *Room Charge*, else its first *Custom* one, or ""
    when it has neither. A card or cash is never one, so a guest who typed a room and paid by card is not listed."""
    tiles = [p.get("mode_of_payment") for p in inv.get("payments") or [] if float(p.get("amount") or 0)
             and (p.get("mode_of_payment") == MODE or p.get("type") == TILE)]
    return MODE if MODE in tiles else (tiles or [""])[0]


def work_of(inv: dict, s: dict, leg_tip: float | None = 0.0, roundup: float = 0.0) -> dict | None:
    """The row a Room Charge sale or return writes, or None when it has no Room Charge row. A return posts no tip and no
    round-up: they stay booked, as the till's own tips and round-ups do.

    The tip is ONE of two, never both: ``leg_tip``, the tip the till booked on this sale's Room Charge leg (its tip chip,
    read by the worker from that leg's own tip journal), else the *Tip* sale detail the server typed, and the detail only
    on a sale with no chip tip at all (a detail typed beside a card payer's chip tip is that payer's). On a split, a card
    payer's tip is on the card's journal, so it never reaches the guest's folio.

    ``roundup`` is the charity round-up the till booked on the same leg (its *Round-up* journal, POS build 2.1.0.737 on):
    the guest paid it with the room, so it reaches the folio on its own line. A card payer's round-up stays on the card.

    ``clearing`` is what the sale put on the Room charges clearing account: the Room Charge row plus the leg's chip tip and
    round-up (the till books each from the clearing account: the tip to Tips payable, the round-up to the round-up account).
    The auditor's day entry is its total. A typed detail tip is never in iVendNext's books, so it is not in ``clearing``.
    ``leg_tip`` None: the site has not given the app its journal read yet (an earlier package), so the sale posts the detail
    as 0.1.2 did."""
    amount = share_of(inv, s["mode"])
    if not amount:
        return None
    d, is_return = details_of_sale(inv), bool(inv.get("is_return"))
    room, guest = d.get(ROOM, ""), d.get(GUEST, "")
    unread = leg_tip is None
    leg_tip = 0.0 if is_return or unread else round(float(leg_tip or 0), 6)
    roundup = 0.0 if unread else round(float(roundup or 0), 6)      # a return never carries one (the till refuses it)
    if is_return:
        tip = 0.0
    elif leg_tip:
        tip = leg_tip
    elif float(inv.get("custom_mpos_tip_amount") or 0) and not unread:
        tip = 0.0
    else:
        tip = float(tip_of(d.get(TIP, ""), 3) or 0)
    fits = folio_fits(d.get(FOLIO, ""), room, guest)
    row = {"sale": inv["name"], "status": "Sending", "day": inv.get("posting_date"), "store": s["store"], "room": room,
           "guest": guest, "folio": folio_id(d[FOLIO]) if fits else "", "currency": inv.get("currency"), "amount": amount,
           "tip": tip, "clearing": round(amount + leg_tip + roundup, 6), "return_of": inv.get("return_against") if is_return else None}
    if roundup:                 # a site on an earlier package drops it (no such field); the worker reads it again to resend
        row["roundup"] = roundup
    return row


def lines_of(row: dict, s: dict) -> list[dict]:
    """The folio's lines: the charge, the tip on the store's tip code and the round-up on its round-up code, each on the
    charge code when its own is blank (so the folio always carries what the guest paid with the room)."""
    lines = [{"kind": "charge", "code": s["charge_code"], "amount": float(row["amount"]), "label": "Restaurant charge"}]
    if float(row.get("tip") or 0):
        lines.append({"kind": "tip", "code": s["tip_code"] or s["charge_code"], "amount": float(row["tip"]), "label": "Tip"})
    if float(row.get("roundup") or 0):
        lines.append({"kind": "roundup", "code": s.get("roundup_code") or s["charge_code"], "amount": float(row["roundup"]),
                      "label": "Round-up for charity"})
    return lines


def stays(row: dict) -> str:
    """What a cancel or a refused return says stays booked beside the charge, from what the row holds: the till booked a
    chip tip to Tips payable and a round-up to the round-up account, each from the clearing account. "" when neither."""
    roundup = round(float(row.get("roundup") or 0), 6)
    tip = round(float(row.get("clearing") or 0) - float(row.get("amount") or 0) - roundup, 6)
    kinds = [w for w, v in (("its tip, to Tips payable", tip), ("its round-up, to the round-up account", roundup)) if v > 0]
    if not kinds:
        return ""
    return " What the till booked beside the charge stays booked from the clearing account (" + " and ".join(kinds) + \
        "): settle that part."


def left_on_bill(original: dict) -> str:
    """What a posted return says when its sale put a tip or a round-up on the guest's bill: a return takes off neither. "" when
    it put none there. The amounts are the sale's own row's, as its lines were posted (``lines_of``). What the till booked for
    them (``clearing`` above the charge) is on the clearing account too; a tip typed on *Sale details* never was."""
    def amount(v):                      # 20.00, and 1.255 where a currency has three decimals
        text = f"{float(v):,.3f}"
        return text[:-1] if text.endswith("0") else text
    words = {"tip": "tip", "roundup": "round-up"}
    kinds = [k for k in words if float(original.get(k) or 0)]
    if not kinds:
        return ""
    booked = {"tip": float(original.get("clearing") or 0) - float(original.get("amount") or 0) - float(original.get("roundup") or 0) > 0.0005,
              "roundup": True}
    theirs = [k for k in kinds if booked[k]]
    them = lambda ks: "it" if len(ks) == 1 else "them"          # noqa: E731
    said = f"The sale's {' and '.join(f'{words[k]} of {amount(original[k])}' for k in kinds)} {'is' if len(kinds) == 1 else 'are'} still on the guest's " \
           f"bill: a return does not take {them(kinds)} off. If the room was wrong, take {them(kinds)} off there"
    if not theirs:
        return said + "."
    whose = f"the {words[theirs[0]]}'s" if len(theirs) < len(kinds) else "its" if len(kinds) == 1 else "their"
    return said + f", cancel {whose} Journal Entry, and leave {them(theirs)} out of the day's clearing entry."


def return_gate(original: dict | None) -> tuple[str, str]:
    """What a return may do while its sale's own post stands as it does: ("go", "") · ("Waiting", why) · ("Refused", why)."""
    if not original:            # its sale has no record: lost before 0.1.8, or rung before the app was installed
        return "Refused", "Its sale has no record here, so we did not take this off. If the sale is on the folio, take this amount off there."
    status = original.get("status")
    if status in ("Waiting", "Sending"):
        return "Waiting", "Waiting for its sale to reach the folio first."
    if status == "Refused":
        why = "Its sale is on the auditor's list. If it is on the folio, take this amount off there. On the clearing account the sale and its return cancel out: no entry, unless the sale is in a day's clearing entry; then reverse that part."
        why += stays(original)
        return "Refused", why
    return "go", ""
