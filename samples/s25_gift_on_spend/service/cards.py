"""S25 — issue, release and void the shop's own gift cards. The rules are ``gcs.py``'s; this module only talks to the shop.

A card's life, every step a record in the shop:

1. **Issuing** — the app's ``Card`` record is written FIRST, named by the sale and the card's position (``gcs.card_key``),
   holding the card's number, value, item, threshold and hold. The shop refuses a second record with that name, so a
   replayed event or a crash never earns a second card.
2. **Held** — the engine's own **Gift Card** is made with that number at a balance of **0**: the till and the engine
   refuse a card with nothing on it, so the customer cannot spend it during the hold.
3. **Released** — after the hold, the sale is READ AGAIN (cancelled? returned below what earned this card?) and only then
   does the engine's own **Gift Card Balance** (``GC-BAL-…``, submitted) set the card to its value. ⚠ A Gift Card
   Balance SETS the balance; it does not add. So a card is released only when it has NO submitted Gift Card Balance yet
   and its balance is exactly 0; anything else is ``Review`` (the shop decides), never a second balance.
4. **Voided** — the sale was cancelled, or its returns took its spend below what earned the card: a held card is simply
   never released; a released card still at its full value and never used at the till (the engine's own *redeemed*
   test) is set to 0 by a Gift Card Balance. A card already used is ``Review``: nothing is taken from it.
5. **Given back** — an exchange made from its receipt is a return, then a new sale a moment later. When the return was read
   before the new sale was booked, what it did to the first sale's cards is undone (``give_back``).

Every decision reads the sale's NET spend (``sales.in_the_end``: its spend, less every return booked against it, and what the customer took
instead), whichever event arrives first, so a sale handled after its return (a failed event retried) earns only what the
net still earns. The cards of an exchange belong to the sale it began with; the new sale has none of its own.

Handlers take ``t`` (the shop: ``get``, ``list``, ``insert``, ``update``, ``method``), ``s`` (``gcs.Settings``) and
``now`` (an aware UTC datetime, so the tests own the clock).
"""

from __future__ import annotations

import datetime as _dt
import functools
import json
import secrets

import gcs
import sales
from gcs import D
from shop import Duplicate, ShopError

CARD, SETTINGS = "PP GCS Card", "PP GCS Settings"      # use_prefix() renames them for the library's app
GIFT_CARD, BALANCE, SALE = "Gift Card", "Gift Card Balance", sales.SALE
NIGHTS = 3          # the nightly look at orders goes this many days back: a night that failed is made good by the next
CARD_STATUS = "ivendnext_mpos.api.v1.get_gift_card_status"   # the till's own (its iVendNext name): balance, expired, redeemed
CARD_FIELDS = ["name", "sale", "position", "status", "card_number", "card_value", "card_item", "threshold", "gift_card",
               "creation", "release_after_utc", "note", "void_entry"]
CANCELED, RETURNED = "the sale was cancelled", "a return took the sale's spend below what earned this card"
USED = "already used at the till"
ALONE = ["the first sale earned no card when it could: the new sale stands alone"]


def use_prefix(prefix: str):
    global CARD, SETTINGS
    CARD, SETTINGS = f"{prefix} Card", f"{prefix} Settings"


def load_settings(t, stores=None) -> gcs.Settings:
    """``stores``: how the walk-in customers of the stores are known (``worker.handle`` reads them once a pass)."""
    s = gcs.Settings(t.get(SETTINGS, "Default"))
    s.stores = stores or functools.cache(lambda: sales.store_walk_ins(t))
    return s


def utc(now: _dt.datetime) -> str:
    return now.astimezone(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _local_plus(creation: str, hours: int) -> str:
    """The shop's own clock: the Card record's ``creation`` (the shop's local time) plus the hold."""
    base = _dt.datetime.fromisoformat(str(creation).split(".")[0])
    return (base + _dt.timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")


def new_number(t) -> str:
    """A 16-digit card number no gift card in the shop holds yet (the engine's own numbers are 16 digits too). From
    ``secrets``: a gift card number is a bearer credential."""
    for _ in range(8):
        n = str(10 ** 15 + secrets.randbelow(9 * 10 ** 15))
        if t.row(GIFT_CARD, n, ["name"]) is None:
            return n
    raise ShopError(0, "no free card number after 8 tries")


def _set(t, rec: dict, **fields) -> dict:
    t.update(CARD, rec["name"], fields)
    return dict(rec, **fields)


def _review(t, rec: dict, why: str) -> str:
    _set(t, rec, status="Review", note=why[:300])
    return "Review"


def _balances(t, number: str) -> list[dict]:
    return t.list(BALANCE, [["gift_card", "=", number], ["docstatus", "=", 1]], fields=["name", "balance"])


def net_spend(t, sale: dict):
    """What the customer paid for the sale in the end (``sales.in_the_end``), at the currency's precision: a gift card line's tax is
    stored unrounded, and the issue and the release must judge the same figure. An order's: what its invoices came to."""
    if sale.get("transaction_mode") == sales.ORDER:
        so = sale.get(sales.SO)
        return gcs.rnd((sales.orders(t, [so]).get(so) or {}).get("spend") or 0, load_settings(t).places)
    return gcs.rnd(sales.in_the_end(t, sale), load_settings(t).places)


# ---------- 1-2 · issue ----------------------------------------------------------------------------------------------

def on_sale(t, s: gcs.Settings, name: str, now: _dt.datetime) -> dict:
    """``sale.booked``: the cards this sale's net spend earns, each issued held. The new sale of an exchange: what the sale it began with
    earns now, its cards given back if its return had taken them, with the app switched off too, as a return takes them."""
    why, sale = s.why_not_ready(), sales.read_sale(t, name, s)
    if not sale:
        return {"result": "the sale is not in the shop"}
    first = sales.first_sale(t, sale)
    if first["name"] != sale["name"]:
        done = judge_first(t, s, first, now, own=gcs.spend(sale))
        if ALONE not in (done, *(done.values() if isinstance(done, dict) else ())):
            return {"result": "an exchange", "cards": done}
    if why:
        return {"result": why}
    order = sales.order_of(t, sale)
    if order and sale.get("transaction_mode") != sales.ORDER:
        return {"result": "an order handed over or paid", "orders": judge_orders(t, s, [order], now)}
    why = gcs.why_no_card(sale, s, _group(t, sale)) or gcs.why_not_item(t.row("Item", s.card_item, sales.ITEM), s)
    if why:
        return {"result": why}
    n = gcs.cards_for(net_spend(t, sale), s)
    return {"result": f"{n} card(s)", "cards": [issue_one(t, s, sale, pos, now) for pos in range(1, n + 1)]}


def _group(t, sale: dict) -> str | None:
    group = sale.get("customer_group")
    if group is None and sale.get("customer"):
        group = (t.row("Customer", sale["customer"], ["customer_group"]) or {}).get("customer_group")
    return group


def judge_first(t, s: gcs.Settings, first: dict, now, own=None):
    """The cards of the sale an exchange began with, by what the customer paid in the end. ``own``: the new sale is booked, and this is the
    money paid on it, so a card that only the return had taken is given back, and a dearer swap can earn one. Without it cards are
    only taken."""
    order = sales.order_of(t, first)
    if order:
        return judge_orders(t, s, [order], now, back=own is None or bool(s.why_not_ready()), own=own)
    why = "nothing is issued" if own is None else s.why_not_ready() or gcs.why_not_item(t.row("Item", s.card_item, sales.ITEM), s)
    o = {"first": first, "last": dict(first, customer_group=_group(t, first)), "spend": sales.in_the_end(t, first)}
    return _judge(t, s, o, t.list(CARD, [["sale", "=", first["name"]]], fields=CARD_FIELDS), now, bool(why), ("Issuing", "Held", "Released"), own, gcs.PLAIN_SALE, RETURNED)


def issue_one(t, s: gcs.Settings, sale: dict, pos: int, now: _dt.datetime) -> str:
    key = gcs.card_key(sale["name"], pos)
    rec = t.get(CARD, key)
    if rec is None:
        try:
            t.insert({"doctype": CARD, "card_key": key, "sale": sale["name"], "customer": sale.get("customer"),
                      "position": pos, "card_number": new_number(t), "card_value": str(s.card_value),
                      "currency": s.currency, "card_item": s.card_item, "threshold": str(s.threshold),
                      "hold_hours": s.hold_hours, "status": "Issuing"})
        except Duplicate:
            pass                                    # another pass wrote it a moment ago: the same card
        rec = t.get(CARD, key)
    if rec.get("status") != "Issuing":
        return rec.get("status")
    number, value = rec["card_number"], D(rec["card_value"])
    gc = t.row(GIFT_CARD, number, sales.CARD)
    if gc is None:
        try:
            t.insert({"doctype": GIFT_CARD, "serial_number": number, "item_code": rec["card_item"],
                      "total": str(value), "balance": "0", "first_name": sale.get("customer_name") or sale.get("customer")})
        except Duplicate:
            pass
        gc = t.row(GIFT_CARD, number, sales.CARD)
    if not gc or D(gc.get("balance")) != 0 or D(gc.get("total")) != value or _balances(t, number):
        return _review(t, rec, "the gift card with this number is not the one this app issued at 0")
    hold = int(rec.get("hold_hours") if rec.get("hold_hours") is not None else s.hold_hours)
    _set(t, rec, status="Held", gift_card=number, release_after=_local_plus(rec["creation"], hold),
         release_after_utc=utc(now + _dt.timedelta(hours=hold)))
    return "Held"


# ---------- 3 · release ----------------------------------------------------------------------------------------------

def _alone(act) -> str | list:
    """One card or order at a time: what the shop refuses on one (its sale was deleted, say: 417) never stops the others, and the next
    pass tries it again. A shop that does not answer stops the pass."""
    try:
        return act()
    except ShopError as e:
        if not e.status:
            raise
        return f"refused {e.status}"


def release_due(t, now: _dt.datetime, tick=lambda: None) -> list[tuple[str, str]]:
    """Every held card whose hold has passed (by this service's clock, in UTC), released once — or voided, when its sale
    has since been cancelled or returned below what earned it. ``tick`` is called per card (the worker's progress)."""
    due = t.list(CARD, [["status", "=", "Held"], ["release_after_utc", "<=", utc(now)]], fields=CARD_FIELDS,
                 order_by="release_after_utc asc")
    out = []
    for r in due:
        tick()
        out.append((r["name"], _alone(lambda r=r: release_one(t, r))))
    return out


def _still_earned(t, rec: dict) -> str:
    """``""`` when the card's sale still earns it; else why not (read now, never from the events)."""
    sale = sales.read_sale(t, rec["sale"]) or {}
    if int(sale.get("docstatus") or 0) != 1:
        return CANCELED
    issued = len(t.list(CARD, [["sale", "=", rec["sale"]]], fields=["name"]))
    if int(rec.get("position") or 0) > gcs.kept(net_spend(t, sale), rec.get("threshold"), issued):
        return RETURNED
    return ""


def release_one(t, rec: dict) -> str:
    gone = _still_earned(t, rec)
    if gone:
        return void_one(t, rec, gone)
    number, value = rec.get("gift_card") or rec["card_number"], D(rec["card_value"])
    gc = t.row(GIFT_CARD, number, sales.CARD)
    if not gc:
        return _review(t, rec, "the gift card is no longer in the shop")
    done = _balances(t, number)
    if done:                                        # a release that landed before its record was updated
        mine = [b for b in done if D(b.get("balance")) == value]
        if len(done) == 1 and mine:
            _set(t, rec, status="Released", balance_entry=mine[0]["name"])
            return "Released"
        return _review(t, rec, "the gift card already has a balance entry this app did not expect")
    if D(gc.get("balance")) != 0:
        return _review(t, rec, "the gift card's balance was changed in the shop during the hold")
    if int(gc.get("expired") or 0):
        return _review(t, rec, "the gift card expired during the hold")
    entry = t.insert({"doctype": BALANCE, "gift_card": number, "balance": str(value), "docstatus": 1})
    _set(t, rec, status="Released", balance_entry=entry)
    return "Released"


# ---------- 4 · void ----------------------------------------------------------------------------------------------

def void_one(t, rec: dict, why: str) -> str:
    status, number, value = rec.get("status"), rec.get("gift_card") or rec.get("card_number"), D(rec.get("card_value"))
    gc = t.row(GIFT_CARD, number, sales.CARD) if number else None
    done = _balances(t, number) if gc else []
    if status in ("Issuing", "Held") and not done:
        if gc and D(gc.get("balance")) != 0:
            return _review(t, rec, f"{why}; the gift card's balance was changed in the shop")
        _set(t, rec, status="Voided", note=f"{why}; never released"[:300])
        return "Voided"
    if not gc:
        return _review(t, rec, f"{why}; the gift card is no longer in the shop")
    used = (t.method(CARD_STATUS, {"gift_card_no": number}) or {}).get("redeemed")
    zeroed = [b for b in done if D(b.get("balance")) == 0]
    if zeroed and not used and D(gc.get("balance")) == 0:   # this void landed before its record was updated (a
        # restart): never used, so the zero entry can only have removed unspent value. A card used and then zeroed by
        # staff is Review below, never taken for this app's own void.
        _set(t, rec, status="Voided", void_entry=zeroed[-1]["name"], note=f"{why}; set to 0"[:300])
        return "Voided"
    if used or D(gc.get("balance")) != value:
        return _review(t, rec, f"{why}; {USED} (balance {gc.get('balance')} of {rec.get('card_value')})")
    entry = t.insert({"doctype": BALANCE, "gift_card": number, "balance": "0", "docstatus": 1})
    _set(t, rec, status="Voided", void_entry=entry, note=f"{why}; set to 0"[:300])
    return "Voided"


def give_back(t, rec: dict) -> str:
    """Undoes what a return did to a card, once its exchange is booked: a card on hold waits again, a released one gets its value back,
    and one the customer had used, from which nothing was taken, leaves the manager's list."""
    number, value = rec.get("gift_card") or rec["card_number"], str(D(rec["card_value"]))
    if rec.get("status") == "Review":
        _set(t, rec, status="Released", note="")
        return "Released"
    if not rec.get("void_entry"):
        _set(t, rec, status="Held", note="")
        return "Held"
    entries = [b["name"] for b in _balances(t, number)]
    entry = entries[-1] if entries and entries[-1] != rec["void_entry"] else None       # given back already: by this before a restart, or by hand
    entry = entry or t.insert({"doctype": BALANCE, "gift_card": number, "balance": value, "docstatus": 1})
    _set(t, rec, status="Released", balance_entry=entry, void_entry="", note="")
    return "Released"


def _taken_back(rec: dict, why: str) -> bool:
    """Whether a return alone took this card, or would have taken it but for its use at the till. (``why`` is an order's words; a release
    writes a sale's for both.)"""
    note = str(rec.get("note") or "")
    return note.startswith((why, RETURNED)) and (rec.get("status") == "Voided" or rec.get("status") == "Review" and USED in note)


def _cards_of(t, sale: str) -> list[dict]:
    rows = t.list(CARD, [["sale", "=", sale]], fields=CARD_FIELDS)
    return sorted(rows, key=lambda r: -int(r.get("position") or 0))       # the last card first


def on_cancel(t, name: str) -> dict:
    """``sale.cancelled``: every card the sale earned. A cancelled RETURN gives no card back (a voided card stays so). The new
    sale of an exchange canceled: the first sale's cards are judged without it."""
    doc = sales.read_sale(t, name) or {}
    if int(doc.get("is_return") or 0):
        return {"result": "a cancelled return: no card is given back"}
    out = [(r["name"], void_one(t, r, CANCELED)) for r in _cards_of(t, name)
           if r.get("status") not in ("Voided", "Review")]
    s = load_settings(t)
    first = sales.first_sale(t, doc) if doc else doc
    if first and first["name"] != name:
        return {"result": "an exchange", "cards": out, "first": judge_first(t, s, first, None)}
    return {"result": f"{len(out)} card(s)", "cards": out}


def on_return(t, name: str, now: _dt.datetime | None = None) -> dict:
    """``return.booked``: the cards the sale no longer earns, once all its returns are taken off its spend (the threshold
    the cards were earned under, written on each card)."""
    ret = t.row(SALE, name, ["is_return", "return_against"]) or {}
    orig, order, s = ret.get("return_against"), sales.order_of(t, ret), load_settings(t)
    if order:                                       # it names the order or its hand-over; the card is the first order's
        return {"result": "goods of an order", "orders": judge_orders(t, s, [order], now, back=True)}
    sale = sales.read_sale(t, orig) if orig else None
    if not sale:
        return {"result": "no card on that sale"}
    first = sales.first_sale(t, sale)
    if first["name"] != orig:                       # goods of an exchange brought back: the first sale's cards
        return {"result": "an exchange", "cards": judge_first(t, s, first, now), "own": judge_first(t, s, sale, now)}
    cards = _cards_of(t, orig)
    if not cards:
        return {"result": "no card on that sale"}
    keep = gcs.kept(net_spend(t, sale), cards[-1].get("threshold"), len(cards))
    out = [(r["name"], void_one(t, r, RETURNED))
           for r in cards if int(r.get("position") or 0) > keep and r.get("status") not in ("Voided", "Review")]
    return {"result": f"keeps {keep} of {len(cards)}", "cards": out}


# ---------- 5 · an order ---------------------------------------------------------------------------------------------

def judge_orders(t, s: gcs.Settings, sales_orders, now: _dt.datetime, back: bool = False, nightly: bool = False, own=None) -> dict:
    """What each of these orders earns by its invoices so far: the cards it has not been given are issued, held; those it no longer
    earns are voided. Asked again, it changes nothing. ``back``: goods came back, so nothing is issued, and the cards are
    judged with the app switched off too, as a sale's are. ``nightly``: an order the
    shop refuses stops no other, and a held card is left to its release, which judges it again: a bill canceled to be corrected may
    be back by then. An event that fails is raised, so the feed brings it again. ``own``: goods of the order were exchanged (``judge_first``)."""
    why = "" if back else s.why_not_ready() or gcs.why_not_item(t.row("Item", s.card_item, sales.ITEM), s)
    if why:
        return {"result": why}
    try:
        got = sales.orders(t, sales_orders)
    except ShopError as e:
        if e.status != 403:
            raise
        print(json.dumps({"orders": "no Read on Sales Invoice: update the app on this site"}), flush=True)
        return {"result": "the app may not read invoices on this site yet"}
    have = {}
    for some in sales.parts(o["first"]["name"] for o in got.values()):
        for r in t.list(CARD, [["sale", "in", some]], fields=CARD_FIELDS):
            have.setdefault(r["sale"], []).append(r)
    out = {}
    for name, o in ((o["first"]["name"], o) for o in got.values()):
        def act(o=o, mine=have.get(name) or []):
            return _judge(t, s, o, mine, now, back, ("Released",) if nightly else ("Issuing", "Held", "Released"), own)
        out[name] = _alone(act) if nightly else act()
    return {name: done for name, done in out.items() if done}


def _judge(t, s: gcs.Settings, o: dict, mine: list[dict], now: _dt.datetime, back: bool, voids: tuple, own=None, mode: str = gcs.ORDER,
           short: str = "the order's invoices no longer reach what earned this card") -> list[str]:
    spent, done = gcs.rnd(o["spend"], s.places), []
    if own is not None and not mine and gcs.cards_for(spent - own, s):      # rung before the app was switched on, or at a higher threshold: a
        return ALONE                                                        # swap never earns what the first sale did not
    mine = sorted(mine, key=lambda r: -int(r.get("position") or 0))
    under = mine[-1].get("threshold") if mine else None      # the threshold its first card was earned with, as a sale's are
    if mine:
        keep = gcs.kept(spent, under, len(mine))
        done += [void_one(t, r, short) for r in mine
                 if int(r.get("position") or 0) > keep and r.get("status") in voids]
        done += [give_back(t, r) for r in mine if own is not None and int(r.get("position") or 0) <= keep and _taken_back(r, short)]
    if not back and not gcs.why_no_card(o["last"], s, o["last"].get("customer_group"), mode):
        made = {int(r.get("position") or 0) for r in mine if r.get("status") != "Issuing"}
        done += [issue_one(t, s, dict(o["last"], name=o["first"]["name"]), n, now) for n in range(1, gcs.cards_for(spent, s, under) + 1) if n not in made]
    return done


def orders_due(t, s: gcs.Settings, now: _dt.datetime) -> dict:
    """Once a day: the orders whose invoices were made or changed in the last days. The back office's deliveries and bills, and a
    balance paid later, come with no event of the till's."""
    if s.why_not_ready():
        return {"result": s.why_not_ready()}
    try:
        return judge_orders(t, s, sales.billed_since(t, (now - _dt.timedelta(days=NIGHTS)).date().isoformat(), s.since or "2000-01-01"), now, nightly=True)
    except ShopError as e:
        if e.status != 403:
            raise
        return {"result": "the app may not read invoices on this site yet"}
