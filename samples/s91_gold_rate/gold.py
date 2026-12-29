"""S91 — the gold rate's rules: no network, no clock, no site. ``service/app.py`` reads and writes; everything it decides is here.

A PRICE is rate × weight + making charge, rounded once, to the step and in the direction the retailer set; a second unit's is
the piece's price × that unit's factor. Decimal arithmetic throughout.

A DAY'S PRICE is one *Item Price* row for each item, list and unit, for everyone, with both dates that day. iVendNext takes,
among the rows in force, the one that starts last, so on its day the app's row comes before an old one with no dates. ``plan``
says which rows to write, and which to end once those are written and read back: in the other order an item would stand at 0.

ENDED means out of date, never deleted (an offline till keeps a deleted row): both dates moved to a past day no other row of
that item, list and unit starts on, because iVendNext refuses two rows that start on one day and does not look at the end.

EVERY SENTENCE FOR THE TILL is 1 to 140 plain characters. The till throws a whole answer away over one text outside that,
and the sale would go through (``said``).
"""

from __future__ import annotations

import datetime
import re
import unicodedata
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal, InvalidOperation

PREFIX = "PP GLD"
RATE = SETTINGS = PURITY = DRAFT = CONFIRMED = F_PURITY = F_MAKING = ""


def use_prefix(prefix: str) -> None:
    """The names of a copy under another prefix (the App library's is IVENDNEXT GLD)."""
    global PREFIX, RATE, SETTINGS, PURITY, DRAFT, CONFIRMED, F_PURITY, F_MAKING
    PREFIX, low = prefix, prefix.lower().replace(" ", "_")
    RATE, SETTINGS, PURITY = f"{prefix} Gold Rate", f"{prefix} Gold Pricing Settings", f"{prefix} Gold Purity"
    DRAFT, CONFIRMED = f"{prefix} Draft", f"{prefix} Confirmed"
    F_PURITY, F_MAKING = f"{low}_purity", f"{low}_making_charge"


use_prefix(PREFIX)

# The digits after the point where they are not 2 (ISO 4217): the till counts money in the same units.
DIGITS = {**dict.fromkeys("BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX UYI VND VUV XAF XOF XPF".split(), 0),
          **dict.fromkeys("BHD IQD JOD KWD LYD OMR TND".split(), 3), **dict.fromkeys("CLF UYW".split(), 4)}
GRAM = {"gram", "grams", "g", "gm"}
FAR = Decimal(1) / 20               # a rate this far from the last one is not checked without the person's tick
ROUNDING = {"Nearest": ROUND_HALF_UP, "Up": ROUND_CEILING, "Down": ROUND_FLOOR}
TEXT = 140                          # the longest text the till shows
SHOWN = 50                          # codes a record names for each reason


def dec(value) -> Decimal:
    try:
        got = Decimal(str(value if value not in (None, "") else 0))
    except InvalidOperation:
        return Decimal(0)
    return got if got.is_finite() else Decimal(0)


def num(value: Decimal) -> str:
    """A number for a person: no trailing zeros, no exponent."""
    text = f"{value:,.6f}".rstrip("0").rstrip(".")
    return text or "0"


def digits(currency: str) -> int:
    return DIGITS.get(currency, 2)


def day(value) -> str:
    return str(value or "")[:10]


# ── the settings ──

class Terms:
    """The retailer's settings, read: the lists to write, their currency, the rounding, and what stops the app (``stop``)."""

    def __init__(self, settings: dict, lists: dict[str, dict]):
        self.notes, self.stop = [], ""
        named = list(dict.fromkeys(r.get("price_list") for r in settings.get("price_lists") or [] if r.get("price_list")))
        usable = []
        for n in named:
            p = lists.get(n)
            if not p or not p.get("enabled") or not p.get("selling"):
                self.notes.append(f"{n} is not a selling price list that is switched on: not written.")
            else:
                usable.append(n)
        self.currency = lists[usable[0]]["currency"] if usable else ""
        self.lists = [n for n in usable if lists[n]["currency"] == self.currency]
        self.notes += [f"{n} is in {lists[n]['currency']}; gold is priced in {self.currency}: not written." for n in usable if n not in self.lists]
        self.other_currency = {n: p["currency"] for n, p in lists.items() if self.currency and p.get("currency") != self.currency}
        self.unit = Decimal(1).scaleb(-digits(self.currency))
        self.step = dec(settings.get("rounding_step")) or self.unit
        self.rounding = settings.get("rounding") if settings.get("rounding") in ROUNDING else "Nearest"
        if not self.lists:
            self.stop = "No price list is named in Gold pricing settings. An administrator adds them there."
        elif self.step < 0 or self.step % self.unit:
            self.stop = f"The rounding step in Gold pricing settings, {num(self.step)}, is finer than {self.currency} allows: use {num(self.unit)} or a multiple of it. No price is written until then."

    def says(self) -> str:
        return "\n".join(([self.stop] if self.stop else []) + self.notes)


# ── an item's price ──

class Item:
    """What the service reads of an item that has a purity."""

    def __init__(self, row: dict, units: dict[str, Decimal]):
        self.code, self.purity = row["name"], row.get(F_PURITY) or ""
        self.weight, self.weight_unit, self.making = dec(row.get("weight_per_unit")), row.get("weight_uom") or "", dec(row.get(F_MAKING))
        self.weighed, self.disabled, self.template = (bool(row.get(k)) for k in ("custom_is_weighted_item", "disabled", "has_variants"))
        self.stock = row["stock_uom"]
        self.units = {**units, self.stock: Decimal(1)}

    def why_not(self) -> str:
        """Why the app gives this item no price; "" when it does."""
        if self.disabled:
            return "disabled"
        if self.template:
            return "a template: its variants are priced one by one"
        if self.weighed:
            return "sold by weight"
        if self.weight <= 0:
            return "its weight is 0"
        if self.weight_unit.strip().lower() not in GRAM:
            return f"weight in {self.weight_unit}, rate per gram" if self.weight_unit else "no weight unit, rate per gram"
        return ""


def piece(rate: Decimal, item: Item, terms: Terms) -> Decimal:
    """One piece's price: rounded once, to the step."""
    raw = rate * item.weight + item.making
    return (raw / terms.step).to_integral_value(rounding=ROUNDING[terms.rounding]) * terms.step


def prices(rate: Decimal, item: Item, terms: Terms) -> dict[str, Decimal]:
    """The item's price in each of its units; {} where it would be 0 or less."""
    one = piece(rate, item, terms)
    got = {unit: (one * factor).quantize(terms.unit, rounding=ROUND_HALF_UP) for unit, factor in item.units.items() if factor > 0}
    return got if one > 0 and all(p > 0 for p in got.values()) else {}


# ── the rows of one item on one list ──

def _ends(row: dict) -> str:
    return day(row.get("valid_upto")) or "9999-12-31"


def _single(row: dict) -> bool:
    return bool(row.get("valid_from")) and day(row["valid_from"]) == day(row.get("valid_upto"))


def _before(first: str, taken: set) -> str:
    """The latest day before ``first`` that no row starts on."""
    at = datetime.date.fromisoformat(first)
    while True:
        at -= datetime.timedelta(days=1)
        if at.isoformat() not in taken:
            taken.add(at.isoformat())
            return at.isoformat()


def plan(rows: list[dict], wanted: dict[tuple[str, str], Decimal], units, today: str, gone: bool = False, withdrawn=()) -> tuple[list, list]:
    """(what to write first, what to end after it is read back) for one item on one list. Each is (row name or None, fields).

    ``rows``: every row for everyone. ``wanted``: {(unit, day): price} from today on. ``gone``: the app priced this item and
    no longer does. ``withdrawn``: later days whose rate was taken back. A row whose unit has left the item cannot be saved: it
    is left as it is."""
    write, end, kept = [], [], set()
    for (unit, on), price in sorted(wanted.items()):
        mine = [r for r in rows if r["uom"] == unit and r["name"] not in kept]
        starts = sorted((r for r in mine if day(r.get("valid_from")) == on), key=lambda r: (dec(r.get("packing_unit")) != 0, r["name"]))
        spare = sorted((r for r in mine if _single(r) and day(r["valid_from"]) < today), key=lambda r: (day(r["valid_from"]), r["name"]))
        row = (starts or spare or [None])[0]
        body = {"price_list_rate": float(price), "valid_from": on, "valid_upto": on, "packing_unit": 0}
        if row is None:
            write.append((None, {"uom": unit, **body}))
            continue
        kept.add(row["name"])
        if not holds(row, price, on):
            write.append((row["name"], body))
    days = {d for _, d in wanted}
    for unit in units:
        taken = {day(r.get("valid_from")) for r in rows if r["uom"] == unit} | {d for u, d in wanted if u == unit}
        for r in rows:
            if r["uom"] != unit or r["name"] in kept or _ends(r) < today:
                continue
            start = day(r.get("valid_from"))
            if days and today not in days and start <= today:       # today is not the app's: the row it had stays until tonight
                if _ends(r) > today:
                    end.append((r["name"], {"valid_upto": today}))
            elif days or (gone and _single(r)) or (_single(r) and start in withdrawn):
                past = _before(today, taken)
                end.append((r["name"], {"valid_from": past, "valid_upto": past}))
    return write, end


def holds(row: dict, price: Decimal, on: str) -> bool:
    """Is this row the app's price for that day, as the site holds it?"""
    return (dec(row.get("price_list_rate")) == price and day(row.get("valid_from")) == on == day(row.get("valid_upto"))
            and dec(row.get("packing_unit")) == 0)


# ── a Gold rate ──

def in_force(record: dict) -> bool:
    """A rate counts in *Confirmed*, and in any state of the retailer's own after it: the workflow's mark says it was there."""
    state = record.get("workflow_state")
    return state == CONFIRMED or (bool(record.get("confirmed_as")) and state != DRAFT)


def as_checked(record: dict) -> bool:
    """Are the record's rows the ones the service checked? The same test as Confirm's condition."""
    rows = record.get("rates") or []
    return bool(rows) and len(rows) == int(record.get("checked_rows") or 0) and all(
        dec(r.get("rate")) > 0 and dec(r.get("rate")) == dec(r.get("checked_rate")) and r.get("purity") == r.get("checked_purity") for r in rows)


def change(rate: Decimal, last: Decimal) -> str:
    """How far a rate is from the last one, in words."""
    if rate == last:
        return "the same as the last rate"
    by = abs(rate - last) / last * 100
    return f"{'up' if rate > last else 'down'} {by.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)}%"


FIX = " Fix the figure and save. If it is right, tick This change is right and save."
LOOK = " If that is right, tick This change is right and save. If not, fix the figure and save."


def how_far(rate: Decimal, last: Decimal) -> str:
    if 8 < rate / last < 12:
        return "about ten times"
    if 8 < last / rate < 12:
        return "about a tenth of"
    return f"{change(rate, last)} on"


def far_words(purity: str, rate: Decimal, last: Decimal, again: bool = False) -> str:
    return f"{purity} is {how_far(rate, last)} the last confirmed rate{' before today' if again else ''}, {num(last)}.{FIX}"


def karats(purity: str) -> Decimal:
    """The karats a purity's name says (24K, 22 kt, 18 carat); 0 for any other name."""
    said_ = re.fullmatch(r"\s*(\d{1,2}(?:\.\d+)?)\s*(?:k|kt|ct|karat|carat)\s*", purity, re.IGNORECASE)
    return dec(said_[1]) if said_ and dec(said_[1]) <= 24 else Decimal(0)


def by_fineness(purity: str, rates: dict[str, Decimal]) -> tuple[str, Decimal]:
    """(the finest other purity with a rate, what that rate makes this one: 22K is 22/24 of 24K); ("", 0) when there is none."""
    other = max((p for p in rates if p != purity and karats(p) and rates[p] > 0), key=karats, default="")
    fine = rates[other] * karats(purity) / karats(other) if other else Decimal(0)
    return (other, fine) if fine else ("", Decimal(0))


def first_words(purity: str, rate: Decimal) -> str:
    """A purity's first rate, by its figure: what a tick must have been told of. ``check`` says more after it."""
    return f"{purity} has no last rate to compare {num(rate)} with."


def check(record: dict, last: dict[str, Decimal], count: dict[str, int], costs: dict[str, tuple[str, Decimal]] | None = None, again: bool = False) -> dict:
    """What the service writes on a Draft: each row's checked figures, last rate, items and words; how many rows were checked;
    the problems, one a line; and the tick, which passes only the figures the record already names (one far from the last, or a
    purity's first), and is taken off at every check, so that it never passes a slip nobody was told of. ``costs``: one item of
    each purity and its price at the rate typed. ``again``: a rate of today that was confirmed and is being corrected."""
    rows, problems, tick = [], [], bool(record.get("change_is_right"))
    seen = [r.get("purity") for r in record.get("rates") or []]
    for r in record.get("rates") or []:
        purity, rate, before = r.get("purity") or "", dec(r.get("rate")), last.get(r.get("purity"))
        ok, words = True, "not checked: see below"
        if rate <= 0:
            ok = False
            problems.append(f"{purity} has no rate. Type one, or delete the row.")
        elif seen.count(purity) > 1:
            ok = False
            problem = f"{purity} is on two rows. Delete one."
            problems += [problem] if problem not in problems else []
        elif before and abs(rate - before) <= before * FAR:
            words = change(rate, before)
        else:
            other, fine = ("", Decimal(0)) if before else by_fineness(purity, last)
            source = f"the last {other} rate"
            if not before and not fine:                      # the first day: the rows can only be held against each other, and that passes none
                here, beside = by_fineness(purity, {x.get("purity") or "": dec(x.get("rate")) for x in record["rates"]})
                source = f"the {here} rate here"
            else:
                beside = fine
            told = far_words(purity, rate, before, again) if before else first_words(purity, rate)
            passed = dec(r.get("checked_rate")) == rate and r.get("checked_purity") == purity
            if fine and abs(rate - fine) <= fine * FAR:
                words = f"the first rate, in line with {other}"
            elif passed or (tick and told in (record.get("says") or "")):     # only a figure the person was told of
                words = f"{change(rate, before) if before else 'the first rate'}, said to be right"
            else:
                ok = False
                if not before:
                    code, price = (costs or {}).get(purity) or ("", 0)
                    told += f" It is {how_far(rate, beside)} {num(beside.quantize(Decimal('0.01')))}, which {source} makes it." if beside and abs(rate - beside) > beside * FAR else ""
                    told += (f" {code} would cost {price:,}." if code else "") + LOOK
                problems.append(told)
        rows.append({"name": r["name"], "checked_rate": float(rate) if ok else 0, "checked_purity": purity if ok else "",
                     "last_rate": float(before or 0), "items": count.get(purity, 0), "words": sentence(words)})
    if not rows:
        problems.append("Add a row for each purity, with its rate per gram.")
    problems += [f"No rate for {p}: {plural(n, 'item')} will have no price that day." for p, n in sorted(count.items()) if n and p not in seen]
    return {"rates": rows, "checked_rows": sum(1 for r in rows if r["checked_purity"]), "change_is_right": 0, "problems": problems}


def sentence(words: str) -> str:
    return words[:1].upper() + words[1:]


def plural(n: int, noun: str) -> str:
    return f"{n:,} {noun}{'' if n == 1 else 's'}"


def by_reason(why: dict[str, str]) -> str:
    """The items not priced, one reason a line, with the first codes of each."""
    reasons: dict[str, list] = {}
    for code in sorted(why):
        reasons.setdefault(why[code], []).append(code)
    return "\n".join(f"{plural(len(codes), 'item')} not priced: {reason}. {some(codes)}" for reason, codes in sorted(reasons.items()))


def some(codes: list) -> str:
    more = len(codes) - SHOWN
    return ", ".join(codes[:SHOWN]) + (f" and {more:,} more" if more > 0 else "")


# ── at Pay ──

def plain(text) -> str:
    """The text with nothing the till refuses: markup, control, separator, direction, private-use and surrogate characters."""
    out = "".join(c for c in str(text or "") if c not in "<>" and c not in "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
                  and unicodedata.category(c) not in ("Cc", "Zl", "Zp", "Co", "Cs"))
    return " ".join(out.split())


def said(words: str, line: dict, **more) -> str:
    """A sentence about a line that the till will show: the item by its name where the whole sentence then fits, else by its
    code, cut to fit."""
    more = {k: plain(v) for k, v in more.items()}
    for name in (plain(line.get("item_name")), plain(line.get("item_code"))):
        text = words.format(item=name, **more)
        if name and len(text) <= TEXT:
            return text
    name = plain(line.get("item_code")) or "This line"
    over = len(words.format(item=name, **more)) - TEXT
    if over > 0:
        name = name[:max(1, len(name) - over - 1)] + "…"
    return words.format(item=name, **more)[:TEXT]


BACK = "{item} is priced by the day's gold rate. Find its sale and return it against that."
NO_PRICE = "{item} has no gold price: {why}. Ask head office."
NO_RATE = "There is no gold rate for {purity} today. Ask head office to confirm today's rate, then press Checkout again."
WRITING = "Today's gold prices are still being written. Wait a few minutes, then press Checkout again."
OTHER = "{item} is not at today's gold price: this sale's price list has its own price. Ask head office."
NAMED = "{item}: not today's gold price. Ring it again. If refused again, a customer or batch price is on record: ask head office."
STALE = "{item} is not at today's gold price. Ring it again as a new line, or in a new sale. If refused again, ask head office."
ALLOW = {"verdict": "allow"}


def before_discount(line: dict) -> tuple[Decimal, int]:
    """(the line's price before its own discounts, how many units of money rounding may have moved it): its rate plus its
    discount over its quantity. Rate and discount each reach us rounded, so a discounted line may read one unit off."""
    qty, off = Decimal(int(line.get("qty_milli") or 0)) / 1000, int(line.get("discount_minor") or 0)
    if not off or not qty:
        return Decimal(int(line.get("rate_minor") or 0)), 0
    return (int(line["rate_minor"]) + off / qty).to_integral_value(rounding=ROUND_HALF_UP), 1


def lines_of(context: dict, entries: dict[str, dict], today: str, lost: bool = False) -> list[dict]:
    """The lines the app answers for: gold it has priced once. None of a return against its sale: that refunds what was paid. ``lost``: the
    site refuses the app, so gold it never could price (a piece that came in since) counts too."""
    if context.get("stage") == "return" and (context.get("return_of") or {}).get("channel") != "none":
        return []
    gold = ((ln, entries.get(ln.get("item_code"))) for ln in context.get("lines") or [] if not ln.get("is_free_item"))
    return [ln for ln, e in gold if e and (e.get("first", "9999") <= today or lost and not e.get("why"))]


def came_back(lines: list[dict]) -> dict | None:
    """The refusal of gold brought back without its sale, which needs no rate."""
    return next((refuse(BACK, ln) for ln in lines if int(ln.get("qty_milli") or 0) < 0), None)


def judge(context: dict, book: dict, entries: dict[str, dict], today: str) -> dict:
    """The answer at Pay. ``book``: the day's rates and how far the write has got. ``entries``: what the app holds of each gold
    item on the sale ({} for any other)."""
    lines = lines_of(context, entries, today)
    if back := came_back(lines):                                # goods back come first: that is the reason that helps
        return back
    now = (book.get("days") or {}).get(today) or {}
    for ln in lines:
        entry = entries[ln["item_code"]]
        if context.get("currency") != book.get("currency"):
            return refuse(NO_PRICE, ln, why=f"this sale is in {context.get('currency')}")
        if entry.get("why"):
            return refuse(NO_PRICE, ln, why=entry["why"])
        held = (entry.get("days") or {}).get(today)
        if held is None:
            if entry["purity"] not in (now.get("rates") or {}):
                return refuse(NO_RATE, ln, purity=entry["purity"])
            if now.get("writing"):
                return refuse(WRITING, ln)
            return refuse(NO_PRICE, ln, why="it could not be written")
        if ln.get("uom") not in held:
            return refuse(NO_PRICE, ln, why=f"none for {ln.get('uom')}")
        price, slack = before_discount(ln)
        if abs(price - held[ln["uom"]]) <= slack:
            continue
        if now.get("writing"):
            return refuse(WRITING, ln)
        return refuse(OTHER if context.get("price_list") in entry.get("other", ()) else NAMED if entry.get("named") else STALE, ln)
    return ALLOW


def refuse(words: str, line: dict, **more) -> dict:
    return {"verdict": "refuse", "reason": said(words, line, **more)}
