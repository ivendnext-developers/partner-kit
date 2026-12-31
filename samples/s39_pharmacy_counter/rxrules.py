"""S39 — *Pharmacy counter*: the pure core (no framework, no network), shared by the service and its tests.

Three extension points, one app (the third, 0.2.5's scan capture, is ``dose_answer`` below):

- **a check before payment** (``check/1``), as two subscriptions of one service: the dispensary's (down answer
  ``refuse``) and the front of the shop's (``allow_and_flag``). At Pay, and at a return's confirm, ``decide`` refuses the
  first line a rule stops, in the order of ``RULES``.
- **a document check** (``doccheck/1``, submit) on Sales Order, Delivery Note and Sales Invoice: the same rules on the
  Desk, once per document chain. A document whose medicine lines all come from a linked parent (an order's delivery, a
  delivery's invoice) is allowed at once: the chain's first document checked and reserved.

What a rule needs is the shop's own data: drug schedules (``<prefix> Drug Schedule``) linked to items, one dated link per
classification axis (the strictest applies); prescriptions and pharmacists (records in the shop); the patient's identity
and consent on their ``<prefix> Patient`` record. Nothing is hard-coded per market.

**Dispensings.** Every sale that dispenses against a prescription, or sells a schedule with a frequency cap, is one
``<prefix> Dispensing`` record in the shop, named ``<patient key>~<0001…>`` (an opaque key per customer): the patient's
next number. The service inserts
it after the rules allow the sale; of two tills that read the same last number, one insert fails on the name and that
till decides again. A dispensing counts from the moment it is reserved, and stops counting only when the shop says so
(``resolve``): the sale was never booked and its POS day is closed, its booked sale or Desk document was cancelled or
deleted. Never on a timer: a check's approval does not expire. A give-back (a return where the schedule allows it) is a
dispensing with negative quantities that counts only once its return is booked.

**An exchange and a changed order** (1.4.1, from release 27.1.0, whose till names both). An exchange asks about the new
goods while the old ones still count: what its return will give back (``given_back``, the rule a return itself follows) comes
off first. A change asks while the order it replaces still stands: that order's dispensing is left out, and the new one
names it, so once the change is saved the old one is released (``settle``). A till before that release says neither: an
exchange there is answered as before, and which order a change is of is read from its lines (``changed_order``).

**An order at the till** (1.4.2). The till books an order placed for delivery or pickup, and a layaway, with no sale
reference. ``settle`` finds each reservation its order (``matched``), so it counts for as long as the order stands: what its
Sales Order still holds, whoever took a line off, at the till or on the Desk. Canceled, it is released at once.

**In place of the medicine prescribed** (1.6.0). Where every schedule of a medicine that asks for a prescription also ticks
*Substitution allowed*, and so does every such schedule of the medicine prescribed, a pharmacist may sell it for one on the
prescription that has the same active ingredients, strength and dosage form (``substitutes.key``, ``shop["same"]``). It uses up the prescription's own line, and the dispensing keeps both names.

⛔ No answer moves money or writes a sale: the only record that one writes is the app's own Dispensing.

``verify`` and ``plain`` are S37's (``samples/s37_age_check/agecheck.py``), copied: a defect there is a defect here.
``nearest_group`` reads the group tree as S37's ``age_of`` does.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import json
import re
import time

from words import say

SKEW_S = 300          # a request stamped further than this from our clock is refused (a replay window, not a clock)
TEXT_MAX = 140        # every sentence the till or the Desk shows: plain text, 1 to 140 characters
SEQ_WIDTH = 4         # <customer>~0001: the patient's dispensings, in the order they were taken
REFS_MAX = 5          # prescription numbers one sale may name

# the sale details (till) and the fields (Desk) this app reads; "<prefix> <suffix>" and "<prefix>_<field>"
RX, PRESCRIBER, LICENCE, DIRECTIONS = "Rx Number", "Prescriber", "Prescriber Licence", "Directions"
RX_DATE = "Rx Date"     # 0.1.3: the date the prescription was written, for a register that books it
ADDRESS = "Prescriber Address"   # 0.2.4: the prescriber's address, kept on the prescription (Kenya's Prescription Book)
DESK_FIELDS = {RX: "rx_number", PRESCRIBER: "prescriber", LICENCE: "prescriber_licence", DIRECTIONS: "directions",
               RX_DATE: "rx_date", ADDRESS: "prescriber_address"}
# the patient's fields a schedule may need set, on their <prefix> Patient record: the schedule's tick → the record's field →
# the words the cashier reads. The last is the patient's consent to keep their prescription records, dated (who gave it is a field of its own)
IDENTITY = (("needs_id_number", "id_number", "national or residence ID"),
            ("needs_birth_date", "birth_date", "date of birth"),
            ("needs_authority", "authority", "authority to possess"),
            ("needs_consent", "consent_date", "consent to keep their records"))
ID_REFUSAL = "needs the customer's {words}. Add it on their patient record on the Desk."   # whole at 140 (a test)
DATED = ("consent_date",)   # set AND on or before today: a consent dated ahead is a mis-keyed one, not a consent
# 1.5.0: the ticks that say who may sell, which make a schedule a class, and what a schedule with none of them adds to the class.
# The manifest's *Added to the medicine's class* section shows itself by the same lists (a test)
CLASS_TICKS = ("needs_prescription", "pharmacist_only", "any_cashier")
ADDED_TICKS = ("dispensary_only", "needs_directions", "one_drug_per_rx", *(tick for tick, _, _ in IDENTITY), "own_sale_without_rx", "register_books_rx_date")
ADDED_LIMITS = ("validity_days", "max_fills", "max_occasions", "qty_cap", "freq_qty", "freq_days")
DESK_TYPES = ("Sales Order", "Delivery Note", "Sales Invoice")
# a Desk line made from a linked parent: (the parent's name, its ROW reference). A line is linked only when the row
# reference is set: the engine then holds the line to that row's item; a parent name alone could be typed onto any line
PARENT_FIELDS = (("against_sales_order", "so_detail"), ("against_sales_invoice", "si_detail"), ("sales_order", "so_detail"),
                 ("delivery_note", "dn_detail"))

RESERVED, DISPENSED, RELEASED, RETURNED = "Reserved", "Dispensed", "Released", "Returned"


# ── the call ──────────────────────────────────────────────────────────────────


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


def plain(text, n: int = TEXT_MAX) -> str:
    """Plain text the till accepts: printable, no ``<`` or ``>``, at most ``n`` characters."""
    text = "".join(ch for ch in str(text) if ch.isprintable()).replace("<", "").replace(">", "").strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _text(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def sale_context(body: dict) -> dict:
    """A till check (``check/1``) as the rules read it, or ``ValueError``. Quantities stay in the line's unit here; the
    service converts them to the item's stock unit (``to_stock``)."""
    if not isinstance(body, dict) or body.get("point") != "check/1":
        raise ValueError("not a check/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or ctx.get("stage") not in ("sale", "return"):
        raise ValueError("no context")
    lines, attrs = ctx.get("lines"), ctx.get("sale_attributes")
    if not isinstance(lines, list) or not all(
            isinstance(x, dict) and isinstance(x.get("item_code"), str) and x["item_code"]
            and isinstance(x.get("item_group"), str) and _number(x.get("qty_milli")) for x in lines):
        raise ValueError("lines are rows of item_code, item_group and qty_milli")
    if not isinstance(attrs, list) or not all(
            isinstance(a, dict) and isinstance(a.get("name"), str) and isinstance(a.get("value"), str) for a in attrs):
        raise ValueError("sale_attributes are rows of name and value")
    for k in ("sale_ref", "operator", "customer", "pos_profile", "pos_opening"):
        if not isinstance(ctx.get(k) or "", str):
            raise ValueError(f"{k} is text")
    ret = ctx.get("return_of")
    if ret is not None and not (isinstance(ret, dict) and isinstance(ret.get("invoice") or "", str)):
        raise ValueError("return_of names the original sale")
    swap = ctx.get("exchange_of")
    if swap is not None and not (isinstance(swap, dict) and isinstance(swap.get("invoice"), str) and isinstance(
            swap.get("lines"), list) and all(isinstance(x, dict) and isinstance(x.get("item_code"), str) and x["item_code"]
                                             and isinstance(x.get("item_group"), str) and _number(x.get("qty_milli"))
                                             for x in swap["lines"])):
        raise ValueError("exchange_of names the original sale and the lines coming back")
    if not isinstance(ctx.get("changes_order") or "", str):
        raise ValueError("changes_order names an order")
    if not _text(ctx.get("sale_ref")):
        raise ValueError("no sale_ref: a reservation could never be matched to its booking")
    return {"source": "till", "stage": ctx["stage"], "moves_stock": True, "sale_ref": _text(ctx.get("sale_ref")),
            "operator": _text(ctx.get("operator")), "customer": _text(ctx.get("customer")),
            "pos_profile": _text(ctx.get("pos_profile")), "pos_opening": _text(ctx.get("pos_opening")),
            "return_of": _text((ret or {}).get("invoice")), "doctype": "", "name": "",
            "changes": _text(ctx.get("changes_order")), "swap_of": _text((swap or {}).get("invoice")),
            "back": [{"item": x["item_code"], "group": x["item_group"], "qty": x["qty_milli"] / 1000, "uom": _text(x.get("uom"))}
                     for x in (swap or {}).get("lines") or [] if x["qty_milli"] < 0],
            "details": {a["name"]: a["value"].strip() for a in attrs},
            "lines": [{"n": x.get("line_no") if isinstance(x.get("line_no"), int) else i + 1, "item": x["item_code"],
                       "group": x["item_group"], "qty": x["qty_milli"] / 1000, "uom": _text(x.get("uom")), "linked": False}
                      for i, x in enumerate(lines)]}


def desk_context(body: dict, prefix: str) -> dict:
    """A Desk document check (``doccheck/1``) as the rules read it, or ``ValueError``. Quantities are the lines'
    ``stock_qty`` (the item's stock unit already), signed as the document books them (a return's are negative)."""
    if not isinstance(body, dict) or body.get("point") != "doccheck/1":
        raise ValueError("not a doccheck/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or ctx.get("event") not in ("submit", "validate"):
        raise ValueError("no context")
    if ctx.get("doctype") not in DESK_TYPES:
        raise ValueError("this app checks sales orders, deliveries and sales invoices")
    f = ctx.get("fields")
    if not isinstance(f, dict) or not isinstance(f.get("customer"), str) or not isinstance(f.get("items"), list):
        raise ValueError("the document's customer and items")
    if not isinstance(ctx.get("name"), str) or not ctx["name"]:
        raise ValueError("the document's name")
    p = field_prefix(prefix)
    lines = []
    for i, x in enumerate(f["items"]):
        if isinstance(x, dict) and not x.get("item_code"):
            continue                # 1.4.2: a line of words alone (an opening invoice's): it sells no medicine
        if not (isinstance(x, dict) and isinstance(x.get("item_code"), str) and x["item_code"]
                and _number(x.get("stock_qty"))):
            raise ValueError("items are rows of item_code and stock_qty")
        parent = next((_text(x.get(k)) for k, row in PARENT_FIELDS if _text(x.get(k)) and _text(x.get(row))), "")
        lines.append({"n": i + 1, "item": x["item_code"], "group": _text(x.get("item_group")),
                      "qty": x["stock_qty"] / 1000, "uom": "", "linked": bool(parent), "parent": parent})
    is_return = bool(f.get("is_return"))
    details = {suffix: _text(f.get(f"{p}_{field}")) for suffix, field in DESK_FIELDS.items()}
    # 0.1.3: a subscription that sends the prescription's date may be answered with it (its fill list names it); one
    # still on 0.1.2's settings does not send it, and would refuse a fill whole
    moves = ctx["doctype"] == "Delivery Note" or bool(f.get("update_stock"))
    return {"source": "desk", "stage": "return" if is_return else "sale", "event": ctx["event"], "moves_stock": moves,
            "sale_ref": f"{ctx['doctype']}:{ctx['name']}", "operator": _text(ctx.get("user")),
            "customer": f["customer"].strip(), "pos_profile": "", "pos_opening": "",
            "return_of": _text(f.get("return_against")), "doctype": ctx["doctype"], "name": ctx["name"],
            "details": {f"{prefix} {k}": v for k, v in details.items()}, "lines": lines,
            "fillable": f"{p}_{DESK_FIELDS[RX_DATE]}" in f}


def field_prefix(prefix: str) -> str:
    return prefix.lower().replace(" ", "_")


# ── the shop's data ───────────────────────────────────────────────────────────


def _flag(v) -> bool:
    return v in (1, True, "1")


def _whole(v) -> int:
    return int(v) if _number(v) and v >= 0 and v == int(v) else 0


def _amount(v) -> float:
    return float(v) if _number(v) and v > 0 else 0.0


def schedules_of(records) -> dict:
    """``{name: rule}`` from the shop's Drug Schedule records. Anything that is not a list of named records is
    ``ValueError`` (the service then answers 503: nothing was judged). A number that is not a whole, positive one reads 0
    (no limit), so a schedule never limits by accident.

    ``adds`` (1.5.0): a schedule that asks something but not who may sell (``CLASS_TICKS``), such as *no more than 20 in one
    sale*, is added to an item's class and never takes its place, whatever axis it was given. A site still on a manifest before
    0.5.0 sends no ``any_cashier``, the tick that says otherwise, so there every schedule counts as a class, as it did.
    ``limit``: it ticks none of ``ADDED_TICKS`` either, so its return boxes have no say (``strictest``)."""
    if not isinstance(records, list) or not all(isinstance(r, dict) and isinstance(r.get("name"), str) and "needs_prescription" in r
                                                for r in records):          # names alone would read as general sale
        raise ValueError("the shop's drug schedules are not a list of records")
    out = {}
    for r in records:
        more = any(_flag(r.get(k)) for k in ADDED_TICKS)
        adds = "any_cashier" in r and not any(_flag(r.get(k)) for k in CLASS_TICKS) and (
            more or any(_amount(r.get(k)) for k in ADDED_LIMITS))
        out[r["name"]] = {
            "adds": adds, "limit": adds and not more,
            "name": r["name"], "axis": _text(r.get("axis")) or r["name"],
            "rx": _flag(r.get("needs_prescription")), "pharmacist": _flag(r.get("pharmacist_only")),
            "dispensary": _flag(r.get("dispensary_only")), "validity": _whole(r.get("validity_days")),
            "max_fills": _whole(r.get("max_fills")), "qty_cap": _amount(r.get("qty_cap")),
            "freq_qty": _amount(r.get("freq_qty")), "freq_days": _whole(r.get("freq_days")),
            "ids": tuple(f for tick, f, _ in IDENTITY if _flag(r.get(tick))),
            "returnable": _flag(r.get("returnable")), "gives_back": _flag(r.get("return_gives_back")),
            "directions": _flag(r.get("needs_directions")),
            "own_sale": _flag(r.get("own_sale_without_rx")), "rx_date": _flag(r.get("register_books_rx_date")),
            "max_occasions": _whole(r.get("max_occasions")), "one_drug": _flag(r.get("one_drug_per_rx")),
            "substitute": _flag(r.get("substitution_allowed")), "knows": "substitution_allowed" in r,    # 1.6.0: a site before it has neither tick nor facts
        }
    return out


def groups_of(records, prefix: str) -> dict:
    """The shop's item groups: ``{name: (lft, rgt, schedule or "", needs directions)}``."""
    p = field_prefix(prefix)
    if not isinstance(records, list) or not all(
            isinstance(r, dict) and isinstance(r.get("name"), str) and isinstance(r.get("lft"), int)
            and isinstance(r.get("rgt"), int) for r in records):
        raise ValueError("the shop's item groups are not a list of records")
    return {r["name"]: (r["lft"], r["rgt"], _text(r.get(f"{p}_schedule")), _flag(r.get(f"{p}_needs_directions")))
            for r in records}


def groups_over(group: str, groups: dict) -> list:
    """The group's own row, then each group's above it, the nearest first. The tree nests by lft/rgt, so the largest lft that
    contains the group is the nearest."""
    g = groups.get(group)
    return sorted((row for row in groups.values() if row[0] <= g[0] and g[1] <= row[1]), reverse=True) if g else []


def nearest_group(group: str, groups: dict, pick) -> object:
    """The nearest group, the group itself first, for which ``pick(row)`` is truthy: its value, else ``None``."""
    return next((pick(row) for row in groups_over(group, groups) if pick(row)), None)


def items_of(records, prefix: str) -> dict:
    """``{item_code: {"template", "stock_uom", "directions"}}`` from the shop's Item records."""
    p = field_prefix(prefix)
    if not isinstance(records, list) or not all(isinstance(r, dict) and isinstance(r.get("name"), str) for r in records):
        raise ValueError("the shop's items are not a list of records")
    return {r["name"]: {"template": _text(r.get("variant_of")), "stock_uom": _text(r.get("stock_uom")),
                        "directions": _text(r.get(f"{p}_directions"))} for r in records}


def item_schedules_of(rows, today: datetime.date) -> dict:
    """``{item_code: [(schedule, effective_from)]}`` from the item's schedule rows; a row effective after today is left
    out (a reclassification takes effect on its own date). A row with no date is effective from always."""
    if not isinstance(rows, list) or not all(isinstance(r, dict) and isinstance(r.get("parent"), str) for r in rows):
        raise ValueError("the items' schedule rows are not a list of records")
    out: dict = {}
    for r in rows:
        name, since = _text(r.get("schedule")), _date(r.get("effective_from")) or datetime.date.min
        if name and since <= today:
            out.setdefault(r["parent"], []).append((name, since))
    return out


def conversions_of(rows) -> dict:
    """``{(item_code, uom): factor}`` from the items' unit rows (UOM Conversion Detail)."""
    if not isinstance(rows, list) or not all(isinstance(r, dict) and isinstance(r.get("parent"), str) for r in rows):
        raise ValueError("the items' units are not a list of records")
    return {(r["parent"], _text(r.get("uom"))): float(r["conversion_factor"]) for r in rows
            if _number(r.get("conversion_factor")) and r["conversion_factor"] > 0 and _text(r.get("uom"))}


def _date(v) -> datetime.date | None:
    if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v.strip()[:10]):
        try:
            return datetime.date.fromisoformat(v.strip()[:10])
        except ValueError:
            return None
    return None


def today_at(hours: float, now: float | None = None) -> datetime.date:
    """The shop's own date: UTC plus the shop's hours from UTC (S37's)."""
    t = datetime.datetime.fromtimestamp(now if now is not None else time.time(), datetime.timezone.utc)
    return (t + datetime.timedelta(hours=hours)).date()


def settings_of(record) -> dict:
    """The shop's settings, from its record *Default* (``None``: not made yet, so UTC and no walk-in customer named; the
    stores' own walk-in customers are read beside it)."""
    r = record if isinstance(record, dict) else {}
    hours = r.get("hours_from_utc")
    walk = r.get("walk_in_customers") if isinstance(r.get("walk_in_customers"), str) else ""
    return {"hours": float(hours) if _number(hours) and -14 <= hours <= 14 else 0.0,
            "walk_ins": {w.strip() for w in walk.splitlines() if w.strip()}}


# ── which schedules an item is under ─────────────────────────────────────────


def schedules_for(item: str, group: str, items: dict, item_rows: dict, groups: dict, schedules: dict) -> list:
    """The schedules an item is under today. Its class is ONE PER AXIS: the item's own row effective most recently on that axis;
    for an axis it has none on, its template's (a variant does not copy a field its Item Variant Settings do not list); for an
    axis neither has, the nearest item group's that has a class. So a variant's own quantity cap never hides its template's
    prescription class. A schedule name the shop no longer holds is left out.

    1.5.0: a schedule that only ``adds`` hides no class, on the item, its template or a group: a group's limit counts with the
    nearest class above it. It gives way only as it always did: to a class nearer the item on its axis, to a newer row on its
    axis (one with no date counts from always, so to none), and to a nearer group's class."""
    levels = [item_rows.get(item) or [], item_rows.get((items.get(item) or {}).get("template") or "") or []]
    for row in groups_over(group, groups):
        if row[2] in schedules:
            levels.append([(row[2], datetime.date.min)])
            if not schedules[row[2]]["adds"]:
                break
    classes: dict = {}
    added: dict = {}
    for rows in levels:                  # the nearest to the item first
        latest: tuple = ({}, {})         # this level's newest class, and its newest addition, on each axis
        for name, since in rows:
            if name in schedules:
                on = latest[schedules[name]["adds"]]
                axis = schedules[name]["axis"]
                if axis not in on or since >= on[axis][1]:
                    on[axis] = (name, since)
        for axis, (n, since) in latest[1].items():
            if axis not in classes and (axis not in latest[0] or since == datetime.date.min or since >= latest[0][axis][1]):
                added.setdefault(axis, n)
        for axis, (n, _) in latest[0].items():
            classes.setdefault(axis, n)
    return [schedules[n] for n in sorted({*classes.values(), *added.values()})]


def strictest(rules: list) -> dict | None:
    """One rule from an item's schedules, the strictest of each: a need is any schedule's; a limit (validity, fills, caps)
    the least that is set; returnable and give-back only when every schedule says so (1.5.0: one that is only a ``limit``
    has a say only where the item has nothing else). ``None``: no schedule."""
    if not rules:
        return None
    asked = [r for r in rules if not r["limit"]] or rules

    def least(k):
        vals = [r[k] for r in rules if r[k]]
        return min(vals) if vals else 0

    capped = [r for r in rules if r["freq_qty"] and r["freq_days"]]
    return {"schedules": sorted(r["name"] for r in rules),
            "rx": any(r["rx"] for r in rules), "pharmacist": any(r["pharmacist"] for r in rules),
            "dispensary": any(r["dispensary"] for r in rules), "directions": any(r["directions"] for r in rules),
            "validity": least("validity"), "max_fills": least("max_fills"), "qty_cap": least("qty_cap"),
            "max_occasions": least("max_occasions"), "one_drug": any(r["one_drug"] for r in rules),
            "freq": sorted(((r["name"], r["freq_qty"], r["freq_days"]) for r in capped)),
            "ids": tuple(f for _, f, _ in IDENTITY if any(f in r["ids"] for r in rules)),
            "returnable": all(r["returnable"] for r in asked), "gives_back": all(r["gives_back"] for r in asked),
            "own_sale": any(r["own_sale"] for r in rules), "rx_date": any(r["rx_date"] for r in rules),
            "bars": any(r["rx"] and not r["substitute"] for r in rules)}         # 1.6.0: a prescription for it is filled with it alone


def to_stock(line: dict, items: dict, conversions: dict) -> float | None:
    """The line's quantity in the item's stock unit: the till sends the line's own unit. ``None``: a unit the item does
    not convert (the rules then refuse the line rather than guess)."""
    uom = line.get("uom") or ""
    stock = (items.get(line["item"]) or {}).get("stock_uom") or ""
    if not uom or uom == stock:
        return line["qty"]
    f = conversions.get((line["item"], uom)) or conversions.get(((items.get(line["item"]) or {}).get("template") or "", uom))
    return line["qty"] * f if f else None


# ── prescriptions and dispensings ────────────────────────────────────────────


def refs_of(value: str) -> list:
    """The prescription numbers a sale names: one detail, several numbers separated by commas or semicolons (a paper
    number may hold a space, "KNH 12345")."""
    return [r.strip() for r in re.split(r"[,;]+", value or "") if r.strip()][:REFS_MAX]


def fingerprint(rx: dict) -> str:
    """What a dispensing froze of its prescription: patient, date written, fills, retained, and each item's quantity."""
    items = sorted((i["item"], round(i["qty"], 6)) for i in rx["items"])
    raw = json.dumps([rx["customer"], rx["date_written"], rx["fills"], rx["retained"], items])
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def prescriptions_of(records, item_rows) -> dict:
    """``{name: prescription}`` from the shop's Prescription records and their item rows."""
    if not isinstance(records, list) or not all(isinstance(r, dict) and isinstance(r.get("name"), str) for r in records):
        raise ValueError("the shop's prescriptions are not a list of records")
    if not isinstance(item_rows, list) or not all(isinstance(r, dict) and isinstance(r.get("parent"), str)
                                                  for r in item_rows):
        raise ValueError("the prescriptions' items are not a list of records")
    out = {}
    for r in records:
        out[r["name"]] = {
            "name": r["name"], "reference": _text(r.get("reference")), "customer": _text(r.get("customer")),
            "date_written": _text(r.get("date_written"))[:10], "fills": _whole(r.get("fills_authorised")) or 1,
            "retained": _flag(r.get("retained")), "active": _text(r.get("status")) in ("", "Active"),
            "prescriber": _text(r.get("prescriber")), "licence": _text(r.get("prescriber_licence")),
            "address": _text(r.get("prescriber_address")),
            "items": [{"item": _text(i.get("item_code")), "qty": _amount(i.get("qty")),
                       "directions": _text(i.get("directions"))} for i in item_rows if i["parent"] == r["name"]]}
    return out


def find_rx(ref: str, customer: str, rxs: dict) -> tuple[dict | None, str]:
    """A number the sale names → the prescription and ``""``, or ``None`` and why not. The record's own name first; else
    its paper reference, when exactly one prescription of this customer carries it."""
    if ref in rxs:
        return rxs[ref], ""
    same = [r for r in rxs.values() if r["reference"] == ref and r["customer"] == customer]
    if len(same) == 1:
        return same[0], ""
    if len(same) > 1:
        return None, say("Prescription {ref} is on more than one record. Use the record's number.", ref=ref)
    return None, say("No prescription {ref} was found.", ref=ref)


def dispensings_of(records) -> list:
    """The patient's dispensings, from the shop's Dispensing records (their lines are JSON the service wrote)."""
    if not isinstance(records, list) or not all(isinstance(r, dict) and isinstance(r.get("name"), str) for r in records):
        raise ValueError("the shop's dispensings are not a list of records")
    out = []
    for r in records:
        try:
            body = json.loads(r.get("lines_json") or "{}")
        except ValueError:
            body = {}
        lines = body.get("lines") if isinstance(body, dict) else None
        out.append({"name": r["name"], "seq": _whole(r.get("seq")), "status": _text(r.get("status")) or RESERVED,
                    "customer": _text(r.get("customer")),
                    "source": _text(r.get("source")), "sale_ref": _text(r.get("sale_ref")),
                    "document_type": _text(r.get("document_type")), "document": _text(r.get("document")),
                    "pos_opening": _text(r.get("pos_opening")), "pos_invoice": _text(r.get("pos_invoice")),
                    "park": _text(r.get("park")),
                    "day": _date(r.get("day")) or datetime.date.min,
                    "lines": [x for x in lines or [] if isinstance(x, dict) and _number(x.get("qty"))],
                    "fingerprints": body.get("fingerprints") if isinstance(body.get("fingerprints"), dict) else {},
                    "made": _text(r.get("creation")), "summary": _text(r.get("summary")), "booked_as": "", "less": False,
                    "taken_off": body.get("taken_off") is True,
                    "order": _text(body.get("order")), "instead_of": _names(body.get("instead_of")),
                    "swap_of": _text(body.get("swap_of")), "swap_from": _names(body.get("swap_from"))})
    return out


def _names(v) -> list:
    return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []


def order_ends(orders: dict) -> dict:
    """``{order: the order it is today}`` and how far along its changes each one is: a changed order is a new document that
    names the one it replaced (``was``), on every release; both stay submitted."""
    after = {o["was"]: n for n, o in sorted(orders.items(), key=lambda x: (x[1]["docstatus"] == 1, x[1]["made"]))
             if o["was"] in orders}
    ends = {}
    for n in orders:
        last, seen = n, {n}
        while after.get(last) and after[last] not in seen:
            last = after[last]
            seen.add(last)
        ends[n] = (last, len(seen))
    return ends


def matched(dispensings: list, orders: dict) -> list:
    """1.4.2: ``[(reservation, order)]`` for orders booked with no sale reference: a reservation of the same POS day, made
    before the order was, for the order's own quantities. Each order takes one: the fullest that fits, then the newest. An
    order that found none looks at the patient's other days: a layaway's cash deposit is taken at another till, on its day."""
    out, left = [], list(dispensings)

    def fits(d, o, any_day=False):
        got: dict = {}
        for x in d["lines"]:
            got[x.get("item")] = got.get(x.get("item"), 0.0) + x["qty"]
        return len(got) if d["customer"] == o["customer"] and (any_day or d["pos_opening"] and d["pos_opening"] == o["opening"]) and (
            not d["made"] or not o["made"] or d["made"] <= o["made"]) and got and all(
            q > 0 and abs(o["items"].get(i, 0.0) - q) < 2e-3 for i, q in got.items()) else 0
    todo = sorted(orders.items(), key=lambda x: (x[1]["docstatus"] != 1, x[1]["made"], x[0]))
    for any_day in (False, True):
        for n, o in list(todo):
            best = max((d for d in left if fits(d, o, any_day)), key=lambda d: (fits(d, o, any_day), d["seq"]), default=None)
            if best:
                left.remove(best)
                todo.remove((n, o))
                out.append((best, n))
    return out


def settle(dispensings: list, shop: dict) -> None:
    """1.4.2: which document each till dispensing was booked as (``booked_as``), and what still stands of an order, before
    ``resolve``. ``shop["sales"]`` holds the booked sales by their reference; ``shop["orders"]`` the patient's till orders:
    ``{name: {docstatus, customer, key, ref, opening, was, made, items, stands, given}}`` (``stands``: what its Sales Order
    still holds, ``given``: what of it was handed over; ``None``: not shown to the app, so all of it stands).

    Of an order and its changes one dispensing counts, the furthest along; the others are released (``shop["replaced"]``),
    and so is a change that nobody saved, once another is."""
    orders, sales = shop.get("orders") or {}, shop["sales"]
    keys = {o["key"]: n for n, o in sorted(orders.items(), key=lambda x: x[1]["docstatus"] == 1) if o["key"]}
    live = [d for d in dispensings if d["source"] != "desk" and d["sale_ref"]
            and shop.get("newest", {}).get(d["sale_ref"], d["name"]) == d["name"] and not any(x["qty"] < 0 for x in d["lines"])]
    for d in live:
        k = sale_key(d["sale_ref"])
        if k not in sales and k in keys:             # a changed order is booked under its change's own key
            sales[k] = (keys[k], orders[keys[k]]["docstatus"])
    booked = {sales[sale_key(d["sale_ref"])][0] for d in live if sale_key(d["sale_ref"]) in sales}
    free = {n: o for n, o in orders.items() if n not in booked and not o["ref"] and o["was"] not in orders}
    for d, n in matched([d for d in live if sale_key(d["sale_ref"]) not in sales and not d["order"]], free):
        sales[sale_key(d["sale_ref"])] = (n, orders[n]["docstatus"])
    shop["replaced"], shop["ends"], furthest = set(), order_ends(orders), {}
    for d in live:
        d["booked_as"] = (sales.get(sale_key(d["sale_ref"])) or ("",))[0]
        if d["booked_as"] in orders:
            last, left = shop["ends"][d["booked_as"]][0], -shop["ends"][d["booked_as"]][1]
            if last not in furthest or left > furthest[last][0]:
                if last in furthest:
                    shop["replaced"].add(furthest[last][1])
                furthest[last] = (left, d["name"])
            else:
                shop["replaced"].add(d["name"])
    standing = {d["name"] for d in live if d["booked_as"]}
    for d in live:
        if d["booked_as"]:
            shop["replaced"].update(n for n in d["instead_of"] if n not in standing)
        if d["booked_as"] in orders and d["name"] not in shop["replaced"]:
            last = shop["ends"][d["booked_as"]][0]
            o, was = orders[last], d["lines"]
            if o["stands"] is not None:
                room, d["lines"] = dict(o["stands"]), [dict(x) for x in was]
                for x in d["lines"]:
                    take = max(0.0, min(x["qty"], room.get(x.get("item"), 0.0)))
                    room[x.get("item")] = room.get(x.get("item"), 0.0) - take
                    x["qty"] = x["qty"] if x["qty"] - take < 2e-3 else take
                d["lines"] = [x for x in d["lines"] if x["qty"] > 1e-9]
                d["less"] = d["lines"] != was
                for x in d["lines"]:
                    if not o["given"].get(x.get("item")):
                        x["waits"] = last             # none of this medicine was handed over yet


def changed_order(wanted: dict, orders: dict) -> str:
    """1.4.2: the order a change is of, when the till does not say (before release 27.1.0): of the patient's orders that
    still wait for goods, the one closest to what the change leaves (``wanted``: ``{item: stock quantity}``): the fewest items that
    differ (a change mostly touches one line), then the least quantity, then the newest."""
    ends = order_ends(orders)
    open_ = [n for n, o in orders.items() if o["docstatus"] == 1 and ends[n][0] == n and (o["stands"] is None or any(
        q - o["given"].get(i, 0.0) > 1e-9 for i, q in o["stands"].items()))]

    def apart(n):
        have = orders[n]["items"] if orders[n]["stands"] is None else orders[n]["stands"]
        off = [gap for i in set(wanted) | set(have) if (gap := abs(wanted.get(i, 0.0) - have.get(i, 0.0))) > 1e-6]
        return len(off), sum(off)
    return min(sorted(open_, key=lambda n: orders[n]["made"], reverse=True), key=apart, default="")


def counts(d: dict) -> bool:
    """Whether a dispensing counts: a dispensing (positive) until it is released; a give-back (negative) only once its
    return is booked."""
    give_back = any(x["qty"] < 0 for x in d["lines"])
    return d["status"] == RETURNED if give_back else d["status"] in (RESERVED, DISPENSED)


def resolve(d: dict, shop: dict) -> str:
    """The status the shop's own records give a dispensing (``shop`` is what the service read back):

    - ``sales``: ``{sale_ref (stripped, lower-cased): (pos_invoice, docstatus)}`` — booked till sales by their reference;
    - ``returns``: ``{key: (pos_invoice, docstatus)}`` — till returns by their key (the refund's own ``sale_ref``);
    - ``closed_days``: the POS days that are closed;
    - ``documents``: ``{"<doctype>:<name>": docstatus}`` — the Desk documents that still exist.

    - ``newest``: ``{sale_ref: dispensing name}`` — the newest dispensing of each sale or document; an older one was
      replaced on a later press of Pay or submit and is released, whatever its sale did.
    - ``parks_gone``: the parks (sales sent to a till) a dispensing names that are gone (0.1.5): a sent sale voided.

    The status is worked out from the shop every time, so one set by hand (the pharmacist-in-charge may release a stuck
    reservation) never outlives what the shop shows: a released dispensing whose sale is booked reads *Dispensed* again.
    A dispensing whose sale or document the shop cannot place yet stays as it is: it keeps counting (a dispensing), keeps
    not counting (a give-back), or stays released by hand."""
    give_back = any(x["qty"] < 0 for x in d["lines"])
    newest = shop.get("newest")
    if newest is not None and newest.get(d["sale_ref"], d["name"]) != d["name"]:
        return RELEASED                                         # replaced by a later press of Pay or a later submit
    if d["name"] in shop.get("replaced", ()):
        return RELEASED                                         # 1.4.1: the order was changed since
    if d.get("taken_off") or (d.get("less") and not d["lines"]):
        return RELEASED                                         # 1.4.2: its medicine was taken off, or its order canceled
    if d["source"] == "desk":
        found = shop["documents"].get(d["sale_ref"])
        status, owner = found if isinstance(found, tuple) else (found, None)
        if found is not None and owner is not None and d.get("customer") and owner != d["customer"]:
            return RELEASED                                     # its name was taken by another customer's document
        if status == "hidden":
            return d["status"]                                  # the shop would not show it: never read as gone
        if status is None or status == 2:                       # deleted, or cancelled
            return RELEASED
        if status == 1:
            return RETURNED if give_back else DISPENSED
        return d["status"]                                      # a draft: as it was
    if give_back:
        booked = shop["returns"].get(d["sale_ref"])
    else:
        booked = shop["sales"].get(d["sale_ref"].strip().lower())
    if booked and booked[1] == 1:
        if d.get("order") and not d["lines"]:
            return RELEASED                                     # 1.4.1: the changed order holds nothing more, or was canceled
        return RETURNED if give_back else DISPENSED
    if booked and booked[1] == 2:
        return RELEASED
    if d.get("park") and d["park"] in shop.get("parks_gone", ()):
        return RELEASED                                         # 0.1.5: its sent sale was voided at the till, never booked
    if d["pos_opening"] and d["pos_opening"] in shop["closed_days"]:
        return RELEASED                                         # never booked, and its day is closed
    return d["status"]


# ── the rules ────────────────────────────────────────────────────────────────


def licensed(ph: dict | None, today: datetime.date) -> bool:
    """Whether a Pharmacist record may sell a pharmacist-only line today: active, not a delegate, its licence in date."""
    return bool(ph and ph["active"] and not ph.get("delegate") and ph["valid_until"] and ph["valid_until"] >= today)


def sale_key(ref: str) -> str:
    """A sale reference as the till stamps it on a sale (stripped, lower case)."""
    return (ref or "").strip().lower()


def pick_sent(sent: list, lines: list, rules: list, qty: list) -> tuple[dict | None, bool]:
    """0.1.5: of the sales sent to this till that this cashier rang up for this customer (``sent``, newest first: each
    ``{"name", "sale_ref", "pharmacist", "items": {item: stock qty}}``), the one this sale is, and whether it holds at
    least this sale's quantity of each pharmacist-only item. Only a park sharing an item with the sale is one: the newest
    that covers it, else the newest that shares one."""
    sold = {x["item"] for x in lines if x["qty"] > 0}
    need: dict = {}
    for i, x in enumerate(lines):
        if rules[i] and rules[i]["pharmacist"] and x["qty"] > 0 and qty[i] is not None:
            need[x["item"]] = need.get(x["item"], 0.0) + qty[i]
    mine = [c for c in sent if sold & set(c["items"])]
    covers = lambda c: all(c["items"].get(k, 0.0) + 1e-9 >= v for k, v in need.items())   # noqa: E731
    best = next((c for c in mine if covers(c)), mine[0] if mine else None)
    return best, bool(best) and covers(best)


def _refuse(line: dict | None, text: str) -> dict:
    head = say("Line {n}: {item}: ", n=line["n"], item=plain(line["item"], 24)) if line else ""
    return {"verdict": "refuse", "reason": plain(head + text)}


def needs_name(rule: dict | None) -> bool:
    """Whether a line under ``rule`` is sold only to a named customer: a prescription, a cap per patient, an identity field."""
    return bool(rule and (rule["rx"] or rule["freq"] or rule["ids"]))


def given_back(lines: list, sources: list, given: dict) -> list:
    """What goods coming back give back of the dispensings they came from (``sources``), where their schedule says so: rows
    as a dispensing records them, below zero, each with ``from``. ``lines``: ``(item, quantity above zero, rule)``. Never
    more than was dispensed less ``given`` (``{(dispensing, item): quantity}``, added to here)."""
    out = []
    for item, left, r in lines:
        if not r or not r["gives_back"] or left is None:
            continue
        for d in sources:
            for x in d["lines"]:
                if x.get("item") == item and x["qty"] > 0 and left > 1e-9:
                    take = min(left, x["qty"] - given.get((d["name"], item), 0.0))
                    if take <= 1e-9:
                        continue
                    out.append({"item": item, "qty": -take, "rx": x.get("rx", ""), "schedules": x.get("schedules") or [],
                                "from": d["name"], **({"for": x["for"]} if x.get("for") else {})})
                    given[(d["name"], item)] = given.get((d["name"], item), 0.0) + take
                    left -= take
    return out


def _given(dispensings: list, statuses: tuple, but: str = "") -> dict:
    """What earlier returns gave back, ``{(dispensing, item): quantity}``, those of the sale ``but`` left out."""
    out: dict = {}
    for d in dispensings:
        if d["sale_ref"] != but and d["status"] in statuses:
            for x in d["lines"]:
                if x["qty"] < 0 and x.get("from"):
                    out[(x["from"], x.get("item"))] = out.get((x["from"], x.get("item")), 0.0) - x["qty"]
    return out


def decide(ctx: dict, route: str, shop: dict, today: datetime.date, prefix: str) -> dict:
    """The answer for one sale, return or Desk document, and what to record. ``shop`` holds what the service read:

    ``rules`` (per line, ``strictest`` or ``None``) · ``qty`` (per line, in the stock unit, or ``None``) · ``items`` ·
    ``group_directions`` (per line) · ``walk_in`` (bool) · ``pharmacist`` (the operator's record or ``None``) ·
    ``customer_fields`` · ``rxs`` · ``dispensings`` (the patient's, resolved) · ``returned_from`` (the dispensings of
    the sale or document a return takes back) · ``same`` (1.6.0: ``{item: key}`` of the lines on no
    prescription and of the medicines prescribed) and ``barred`` (those of them that a schedule keeps to the medicine prescribed). From a till of release 27.1.0 (1.4.1): ``back`` (an exchange's goods coming
    back: ``(item, stock quantity, rule)``) and ``swap_from`` (the dispensings they came from) · ``instead_of`` (the
    dispensings of the order a change replaces).

    Returns ``{"verdict": …, ["reason": …], "record": None | {"lines": [...], "fingerprints": {...}}}``. ``record`` is the
    dispensing to reserve when the answer is allow."""
    lines, rules, qty = ctx["lines"], shop["rules"], shop["qty"]
    detail = lambda suffix: ctx["details"].get(f"{prefix} {suffix}", "")   # noqa: E731
    on_desk = ctx["source"] == "desk"
    # a Desk line made from a linked parent was checked, and reserved, when the chain's first document was submitted;
    # a line going back is judged whatever it came from
    live = [i for i, x in enumerate(lines) if not (x["linked"] and x["qty"] > 0)]
    sold = [i for i in live if lines[i]["qty"] > 0]
    back = [i for i in live if lines[i]["qty"] < 0]

    for i in live:
        if rules[i] and qty[i] is None:
            return _refuse(lines[i], say("its unit {uom} has no conversion to the stock unit.", uom=plain(lines[i]["uom"], 12)))

    # 1 · dispensed medicine is not taken back (P5, VR-11)
    for i in back:
        if rules[i] and not rules[i]["returnable"] and not shop.get("cancels"):    # 1.4.2: an order's goods never left the store
            return _refuse(lines[i], say("Dispensed medicine cannot be taken back."))

    # 2 · the front of the shop sells no prescription, pharmacist-only or dispensary medicine (VR-07)
    if route == "front":
        for i in sold:
            r = rules[i]
            if r and (r["rx"] or r["pharmacist"] or r["dispensary"]):
                return _refuse(lines[i], say("Sell this at the dispensary."))

    # 3 · pharmacist only (VR-06), from the app's own Pharmacist record, its licence in date (F12). 0.1.5: a sale a
    # pharmacist rang and sent to this till, which this cashier rang up (``sent``: the park), is the pharmacist's sale:
    # judged on the pharmacist who sent it, for no more of each pharmacist-only item than they sent
    sent, covered = pick_sent(shop.get("sent") or [], lines, rules, qty) if not on_desk and ctx["stage"] == "sale" \
        else (None, False)
    by_sender = False
    for i in sold:
        if rules[i] and rules[i]["pharmacist"]:
            ph = shop["pharmacist"]
            if licensed(ph, today):
                break
            if sent and covered and licensed(sent["pharmacist"], today):
                by_sender = True
                break
            if ph and ph["active"] and not ph.get("delegate"):
                until = ph["valid_until"].isoformat() if ph["valid_until"] else say("a date not set")
                return _refuse(lines[i], say("Only a pharmacist may sell this: your licence ran out on {until}.", until=until))
            if sent and not licensed(sent["pharmacist"], today):
                return _refuse(lines[i], say("Only a pharmacist may sell this: the one who sent it can't today. Void it; ask "
                                             "a pharmacist to ring it up."))
            if sent:
                return _refuse(lines[i], say("Only a pharmacist may sell this: it is more than the pharmacist sent. Take the "
                                             "extra off, or ask a pharmacist."))
            if on_desk:
                return _refuse(lines[i], say("Only a pharmacist may sell this. Ask a pharmacist to submit it."))
            return _refuse(lines[i], say("Only a pharmacist may sell this. Ask a pharmacist to ring it up; they can send it "
                                         "to this till."))

    # 4 · a named customer for a prescription or a frequency cap (VR-34); 5 · the patient's identity (VR-08)
    for i in sold:
        r = rules[i]
        if needs_name(r) and shop["walk_in"]:
            return _refuse(lines[i], say("needs a named customer, not a walk-in sale."))
        for _tick, field, words in IDENTITY:
            if r and field in r["ids"] and not shop["customer_fields"].get(field):
                return _refuse(lines[i], say(ID_REFUSAL, words=say(words)))

    # 6 · the quantity cap per sale, in the stock unit (VR-09)
    per_item: dict = {}
    for i in sold:
        if rules[i]:
            per_item[lines[i]["item"]] = per_item.get(lines[i]["item"], 0.0) + qty[i]
    for i in sold:
        r = rules[i]
        if r and r["qty_cap"] and per_item[lines[i]["item"]] > r["qty_cap"] + 1e-9:
            return _refuse(lines[i], say("No more than {qty} may be sold at once.", qty=_fmt(r["qty_cap"])))

    # 7 · prescriptions (VR-01 to VR-05, VR-33, and the freeze after the first dispense)
    # the sent sale's own reservation is this sale's (0.1.5): it is taken over, never counted against it
    taken = sale_key(sent["sale_ref"]) if sent else ""
    instead_of = {d["name"] for d in shop.get("instead_of") or []}      # 1.4.1: the order a change replaces
    # 1.4.1: goods given back come off only while the dispensing they came from counts: that of an order placed for delivery is
    # released when its POS day closes, and a give-back left standing alone would make room for as much again
    gone = {d["name"] for d in shop["dispensings"] if d["status"] == RELEASED}
    counted = [dict(d, lines=[x for x in d["lines"] if x.get("from") not in gone])
               for d in shop["dispensings"] if counts(d) and d["sale_ref"] != ctx["sale_ref"]
               and not (taken and sale_key(d["sale_ref"]) == taken) and d["name"] not in instead_of]
    # 1.4.1: what an exchange's return is about to give back, off what still counts: this exchange's own unbooked return is
    # left aside, so Pay pressed again is answered the same
    returned, day_of = _given(shop["dispensings"], (RETURNED,)), {d["name"]: d["day"] for d in counted}
    coming = given_back([x for x in shop.get("back") or [] if x[2] and x[2]["returnable"]],
                        [d for d in shop.get("swap_from") or [] if d["name"] in day_of], returned)
    # a dispensing that an exchange takes back whole is no longer an occasion of its prescription: its replacement, on that
    # same prescription, is. An exchange taken up again after its return was booked is asked without that return: this sale's
    # own earlier reservation remembers where the goods came from
    own = next((d for d in shop["dispensings"] if d["sale_ref"] == ctx["sale_ref"] and d.get("swap_of")), None)
    swapped = {d["name"] for d in shop.get("swap_from") or []} | set(own["swap_from"] if own else ())
    replaced = lambda d, rx: bool(own and d["name"] in own["swap_from"]) or any(   # noqa: E731
        x["from"] == d["name"] and x["rx"] == rx for x in coming) or any(
        d["name"] in (c.get("swap_from") or ()) and any(x.get("rx") == rx for x in c["lines"]) for c in counted)
    undone = lambda d, rx: replaced(d, rx) and all(   # noqa: E731
        x["qty"] <= returned.get((d["name"], x.get("item")), 0.0) + 1e-9 for x in d["lines"] if x.get("rx") == rx)
    all_days = {d["name"]: d["day"] for d in shop["dispensings"]}
    record_lines, fps, recorded = [], {}, set()
    rx_lines = [i for i in sold if rules[i] and rules[i]["rx"]]
    named = refs_of(detail(RX))
    found, why = [], ""
    for ref in named:
        rx, why = find_rx(ref, ctx["customer"], shop["rxs"])
        if not rx:
            break
        found.append(rx)
    # 1.6.0: a line that is on none of these prescriptions, and has the facts of a medicine that is: sold in its place
    same, listed, instead, barred = shop.get("same") or {}, [it["item"] for x in found for it in x["items"]], {}, set()
    for x in lines:
        if x["qty"] > 0 and same.get(x["item"]) and x["item"] not in listed:
            alike = [n for n in listed[::-1] if same.get(n) == same[x["item"]]]
            may = [n for n in alike if not {n, x["item"]} & (shop.get("barred") or set())]
            instead.update({x["item"]: n for n in may})
            if alike and not may:
                barred.add(x["item"])
    prescribed = lambda item: instead.get(item, item)   # noqa: E731
    for i in rx_lines:
        line, r = lines[i], rules[i]
        if not named:
            return _refuse(line, say("needs a prescription. Add a prescription number field.") if on_desk else
                           say("needs a prescription. Add the prescription number in Sale details."))
        if why:
            return _refuse(line, why)
        rx = next((x for x in found if any(it["item"] == prescribed(line["item"]) for it in x["items"])), None)
        if line["item"] in barred:
            return _refuse(line, say("is not the one prescribed, and its drug schedule allows no other maker's."))
        if not rx:
            return _refuse(line, say("is not on the prescription this sale names."))
        if line["item"] in instead and not licensed(shop["pharmacist"], today):
            if not (sent and licensed(sent["pharmacist"], today) and sent["items"].get(line["item"], 0.0) + 1e-9 >= sum(
                    qty[j] for j in rx_lines if lines[j]["item"] == line["item"])):
                return _refuse(line, say("Only a pharmacist may sell this in place of {item}.", item=plain(instead[line["item"]], 24)))
            by_sender = True
        if rx["customer"] != ctx["customer"]:
            return _refuse(line, say("Prescription {rx} is for another patient.", rx=rx["name"]))
        if not rx["active"]:
            return _refuse(line, say("Prescription {rx} is cancelled.", rx=rx["name"]))
        written = _date(rx["date_written"])
        if not written:
            return _refuse(line, say("Prescription {rx} has no date written.", rx=rx["name"]))
        if written > today:
            return _refuse(line, say("Prescription {rx} is dated {date}, after today.", rx=rx["name"], date=written.isoformat()))
        if r["validity"] and today >= written + datetime.timedelta(days=r["validity"]):
            last = written + datetime.timedelta(days=r["validity"] - 1)
            return _refuse(line, say("Prescription {rx} was valid until {date}.", rx=rx["name"], date=last.isoformat()))
        fp = fingerprint(rx)
        # 1.4.2: an order that still waits has dispensed nothing: its prescription may be corrected, and the order changed
        first = min((d for d in shop["dispensings"] if d["status"] in (DISPENSED, RETURNED)
                     and not (d["lines"] and all(x.get("waits") for x in d["lines"] if x.get("rx") == rx["name"]))
                     and rx["name"] in d["fingerprints"]), key=lambda d: d["seq"], default=None)
        if first and first["fingerprints"][rx["name"]] != fp:
            return _refuse(line, say("Prescription {rx} was changed after it was dispensed. Enter a new one.", rx=rx["name"]))
        fills = rx["fills"]
        if r["max_fills"]:
            fills = min(fills, r["max_fills"])
        if rx["retained"]:
            fills = 1
        mine = [d for d in counted if any(x.get("rx") == rx["name"] and x["qty"] > 0 for x in d["lines"])
                and not undone(d, rx["name"])]
        # 0.1.5: what an unpaid sale holds comes back when its day closes; a voided one, sooner, by hand
        held = say("Prescription {rx} is held by an unpaid sale. If voided, the pharmacist in charge frees it on the Desk.", rx=rx["name"]) \
            if any(d["status"] == RESERVED and d["source"] != "desk" for d in mine) else ""
        order = next((x["waits"] for d in mine for x in d["lines"] if x.get("rx") == rx["name"] and x.get("waits")), "")
        if order and not held:        # 1.4.2: a fill waiting on an order at the till
            held = say("Prescription {rx} is on order {order}: hand that over, or cancel it.", rx=rx["name"], order=order)
        if (rx["retained"] and mine) or (r["max_occasions"] and len(mine) >= r["max_occasions"]):
            return _refuse(line, held or say("Prescription {rx} has nothing left to dispense.", rx=rx["name"]))
        if r["one_drug"] and len({it["item"] for it in rx["items"]}) > 1:
            return _refuse(line, say("Prescription {rx} names more than one drug; this class allows one per prescription.", rx=rx["name"]))
        per_fill = sum(it["qty"] for it in rx["items"] if it["item"] == prescribed(line["item"]))
        dispensed = sum(x["qty"] for x in [x for d in counted for x in d["lines"]] + coming
                        if x.get("rx") == rx["name"] and (x.get("for") or x.get("item")) == prescribed(line["item"]))
        left = per_fill * fills - dispensed
        if left <= 1e-9:
            return _refuse(line, held or say("Prescription {rx} has nothing left to dispense.", rx=rx["name"]))
        want = sum(qty[j] for j in rx_lines if prescribed(lines[j]["item"]) == prescribed(line["item"]))
        if r["qty_cap"] and want > r["qty_cap"] + 1e-9:         # 1.6.0: two makers' of one medicine are one medicine
            return _refuse(line, say("No more than {qty} may be sold at once.", qty=_fmt(r["qty_cap"])))
        if want > min(left, per_fill) + 1e-9:
            return _refuse(line, say("Prescription {rx} has only {qty} of this left.", rx=rx["name"], qty=_fmt(min(left, per_fill))))
        fps[rx["name"]] = fp
        record_lines.append({"item": line["item"], "qty": qty[i], "rx": rx["name"], "schedules": r["schedules"],
                             **({"for": instead[line["item"]]} if line["item"] in instead else {})})
        recorded.add(i)

    # 7b · a register books the sale's prescription number for the whole sale: where the sale names a prescription, a line
    # whose schedule is sold in its own sale when not prescribed, and that no named prescription covers, is refused
    if named:
        for i in sold:
            r = rules[i]
            if r and r["own_sale"] and prescribed(lines[i]["item"]) not in listed:
                return _refuse(lines[i], say("Sell this in a sale of its own: it is not on the prescription this sale names."))

    # 7c · the prescription's date on the sale, for a register that books it: the date the named prescriptions were
    # written. The Desk's answer fills its field. 0.1.4: the till's answer fills the sale detail, on the dispensary's
    # filling address (``fillable``: its subscription lists the detail; never on a return), so nobody types it there.
    # On a till asked at 0.1.3's address the cashier types it: a date that is not the prescription's is refused, and an
    # empty one where a schedule says its register books the date (the refusal shows the date to type)
    # the patient's prescriptions that cover a line of the sale (a linked Desk line's too): a number named for nothing
    # here never adds a date
    fill, items_here = {}, {prescribed(x["item"]) for x in lines if x["qty"] > 0}
    covering = [x for x in found if x["customer"] == ctx["customer"] and any(it["item"] in items_here for it in x["items"])]
    days = sorted({x["date_written"] for x in covering}) if named and not why \
        and all(_date(x["date_written"]) for x in covering) else []
    typed, needed = detail(RX_DATE), any(rules[i]["rx_date"] for i in rx_lines)
    if rx_lines and len(days) > 1 and (typed or needed):
        return _refuse(lines[rx_lines[0]], say("Prescriptions {rxs} were written on different days. Sell each in a sale of its own.",
                                              rxs=", ".join(x["name"] for x in covering)))
    if len(days) == 1 and on_desk and ctx.get("fillable"):   # a linked document's too, filled again from the prescription
        fill = {f"{field_prefix(prefix)}_{DESK_FIELDS[RX_DATE]}": days[0]}
    elif len(days) == 1 and ctx.get("fillable") and typed in ("", days[0]):   # the till: the sale detail by its name
        fill = {f"{prefix} {RX_DATE}": days[0]}
        # 0.1.6: the prescriber and the licence too, where the address lists them (an insurer's claim names both), from
        # the one prescriber the covering prescriptions name, never over what the pharmacist typed
        who = {(x["prescriber"], x.get("licence") or "") for x in covering}
        # (the two as a pair: one the pharmacist typed stops both, so a claim never names one doctor with another's licence)
        if PRESCRIBER in (ctx.get("fill_names") or ()) and len(who) == 1 and not (detail(PRESCRIBER) or detail(LICENCE)):
            (doctor, licence), = who
            for key, value in ((PRESCRIBER, doctor), (LICENCE, licence)):
                if value:
                    fill[f"{prefix} {key}"] = value
        # 0.2.4: the prescriber's address too, where the address lists it, from that same prescriber's prescriptions
        # (one address among them), never over what the pharmacist typed, and never beside a prescriber they typed
        where = {x.get("address") or "" for x in covering} - {""}
        if ADDRESS in (ctx.get("fill_names") or ()) and len(who) == 1 and len(where) == 1 \
                and not (detail(PRESCRIBER) or detail(LICENCE) or detail(ADDRESS)):
            fill[f"{prefix} {ADDRESS}"] = where.pop()
    elif len(days) == 1 and ctx.get("fillable") and rx_lines:
        # a date typed and wrong is refused, as before: at an order's or a layaway's placement a fill is not written, so
        # a wrong typed date would book (on a sale nobody types it now: it is filled)
        return _refuse(lines[rx_lines[0]], say("Prescription {rx} was written on {date}. Correct the date in Sale details.",
                                              rx=covering[0]["name"], date=days[0]))
    elif len(days) == 1 and rx_lines and not on_desk and typed != days[0] and (typed or needed):
        return _refuse(lines[rx_lines[0]], say("needs the prescription's date in Sale details: {date}.", date=days[0]) if not typed else
                       say("Prescription {rx} was written on {date}. Correct the date in Sale details.", rx=covering[0]["name"], date=days[0]))

    # 8 · directions and a doctor's name, per product group or schedule
    for i in sold:
        if (rules[i] and rules[i]["directions"]) or shop["group_directions"][i]:
            line, asked_for = lines[i], prescribed(lines[i]["item"])
            rx = next((x for x in found if any(it["item"] == asked_for for it in x["items"])), None)
            doctor = detail(PRESCRIBER) or (rx["prescriber"] if rx else "")
            words = detail(DIRECTIONS) or next((it["directions"] for it in (rx["items"] if rx else [])
                                                if it["item"] == asked_for and it["directions"]), "") \
                or (shop["items"].get(line["item"]) or {}).get("directions", "")
            if not doctor:
                return _refuse(line, say("needs the doctor's name in Sale details.") if not on_desk
                               else say("needs the prescriber's name."))
            if not words:
                return _refuse(line, say("needs directions for use in Sale details.") if not on_desk
                               else say("needs directions for use."))

    # 9 · the frequency cap per patient (VR-10), reserved with the sale
    for i in sold:
        r = rules[i]
        if not r or not r["freq"]:
            continue
        for name, cap, days in r["freq"]:
            since = today - datetime.timedelta(days=days - 1)
            # 1.4.2: goods given back make room only while the dispensing they came from is inside the days too
            had, waits = 0.0, {}
            for d in counted:
                for x in d["lines"]:
                    if name in (x.get("schedules") or []) and (d["day"] if x["qty"] > 0 else all_days.get(
                            x.get("from"), d["day"] if not x.get("from") else datetime.date.min)) >= since:
                        had += x["qty"]
                        if x.get("waits"):
                            waits[x["waits"]] = waits.get(x["waits"], 0.0) + x["qty"]
            had += sum(x["qty"] for x in coming if day_of[x["from"]] >= since and name in x["schedules"])
            now = sum(qty[j] for j in sold if rules[j] and name in rules[j]["schedules"] and qty[j] is not None)
            if had + now > cap + 1e-9:
                order = next((o for o, q in waits.items() if had - q + now <= cap + 1e-9), "")
                if order:             # 1.4.2: the patient's own order holds it: say which, and what to do
                    return _refuse(lines[i], say("The patient's order {order} uses up the limit: hand that over instead, or cancel it. ({schedule})", order=order, schedule=name))
                until = min((d["day"] for d in counted if d["day"] >= since), default=today) + datetime.timedelta(days=days)
                return _refuse(lines[i], plain(say("The patient has reached the limit for {schedule} until {date}.", schedule=name, date=until.isoformat()), 100))
        if i not in recorded:                  # by line, never by item and quantity: two equal lines are two lines
            record_lines.append({"item": lines[i]["item"], "qty": qty[i], "rx": "", "schedules": r["schedules"]})
            recorded.add(i)

    # 9b · 0.1.5: a sale paid on the check of the pharmacist who sent it records its pharmacist-only lines too, so the
    # dispensing names both people and its park: one sent sale is paid once (a park another sale already took is not sent)
    if by_sender:
        for i in sold:
            if rules[i] and rules[i]["pharmacist"] and i not in recorded:
                record_lines.append({"item": lines[i]["item"], "qty": qty[i], "rx": "", "schedules": rules[i]["schedules"]})
                recorded.add(i)

    # 10 · a return gives back what its dispensing took, where its schedule says so (FR-K1-08): only a return that moves
    # stock back (a money-only credit note returns no medicine), and never twice for one dispensed quantity
    if back and ctx.get("moves_stock", True) and not shop.get("cancels"):     # an order canceled is read from its Sales Order
        record_lines += given_back([(lines[i]["item"], -qty[i] if qty[i] is not None else None, rules[i]) for i in back],
                                   shop["returned_from"], _given(shop["dispensings"], (RESERVED, RETURNED), ctx["sale_ref"]))

    record = None
    if record_lines or instead_of:      # 1.4.1: a change that leaves no such medicine still replaces the order. 0.1.3: what the prescriptions register prints of the dispensing, beside its lines
        used = [x for x in found if any(ln.get("rx") == x["name"] for ln in record_lines)]
        dose = []
        for ln in record_lines:          # the dose: the prescriber's own directions, never the sale's or the item's
            x = next((x for x in used if x["name"] == ln.get("rx")), None)
            words = next((it["directions"] for it in x["items"] if it["item"] == (ln.get("for") or ln["item"]) and it["directions"]), "") \
                if x else ""
            if words:
                dose.append(f"{ln['item']}: {words}")
        record = {"lines": record_lines, "fingerprints": fps,
                  "prescriber": plain("; ".join(dict.fromkeys(x["prescriber"] for x in used if x["prescriber"])), 1000),
                  "directions": plain("; ".join(dict.fromkeys(dose)), 4000)}
        if ctx.get("changes"):      # 1.4.1: once this change is saved, the order's earlier dispensings are released
            record.update(order=ctx["changes"], instead_of=sorted(instead_of))
        if swapped:       # 1.4.1: where the goods coming back were dispensed, for their return and for this sale asked again
            record.update(swap_of=ctx.get("swap_of") or own["swap_of"], swap_from=sorted(swapped))
        if sent:          # 0.1.5: the sale a pharmacist sent here, whose reservation this one takes over
            record.update(sent=sent, by_sender=by_sender)
    if fill and on_desk:
        return {"verdict": "fill", "fields": fill, "record": record}
    if fill:          # check/1: an allow that fills; the till asks again on the filled sale, answered the same
        return {"verdict": "allow", "fill": fill, "record": record}
    return {"verdict": "allow", "record": record}


def _fmt(n: float) -> str:
    return str(int(n)) if n == int(n) else f"{n:g}"


def same_record(d: dict, record: dict) -> bool:
    """Whether an existing reservation already holds exactly what this answer would record (Pay pressed again)."""
    key = lambda xs: sorted((x.get("item"), round(x["qty"], 6), x.get("rx", "")) for x in xs)   # noqa: E731
    return d["status"] == RESERVED and key(d["lines"]) == key(record["lines"])


def patient_key(customer: str) -> str:
    """An opaque key for the patient: the record's name never carries the patient's name (it would land in the shop's
    access logs and Desk addresses). Equal for one customer, so it is still the per-patient lock."""
    return hashlib.sha256(customer.encode()).hexdigest()[:16]


def next_name(customer: str, dispensings: list) -> tuple[str, int]:
    """The patient's next dispensing name and number: ``<opaque patient key>~<0001…>``."""
    seq = max((d["seq"] for d in dispensings), default=0) + 1
    return f"{patient_key(customer)}~{seq:0{SEQ_WIDTH}d}", seq


def summary(lines: list) -> str:
    """The dispensing's lines as the Desk list and the prescriptions register show them; a medicine sold in place of the one
    prescribed names both."""
    return plain("; ".join(f"{x['item']} {_fmt(x['qty'])}" + (f" in place of {x['for']}" if x.get("for") else "")
                           + (f" ({x['rx']})" if x.get("rx") else "") for x in lines), 140)


# ── the dose from the prescription, at the scan (0.2.5) ──────────────────────
# The scan capture (``capture/1``, event scan) is the one moment a kit app may put a value on a new line, and it sends
# the sale's customer and the item, never the sale details (the Rx number is typed later, at Pay). So the dose comes
# from the customer's newest active prescription that lists the item; a line made by a scan is new, so there is never
# a typed dose under it. Only a pharmacist on the app's list is answered with one (``Service.dose``). The till shows
# it on a sheet before the line goes on: *Add with these details* adds both, *Don't add it* leaves the item off. Another
# dose is typed over the line's *Dose* once the line is on.

DOSE = "Dose"          # the line detail the dispensing label prints ({detail.Dose}); the shop makes it before installing
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
DOSE_DAYS = 400        # a prescription written longer ago than this is never read for a dose (a prescription's life)


def scan_context(body: dict) -> dict:
    """A scan capture as the dose reads it (``event``, ``customer``, ``operator``, ``item``), or ``ValueError``. Any
    other event has nothing to fill: its ``item`` is empty."""
    if not isinstance(body, dict) or body.get("point") != "capture/1":
        raise ValueError("not a capture/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1:
        raise ValueError("no context")
    if ctx.get("event") != "scan":
        return {"event": _text(ctx.get("event")), "customer": "", "operator": "", "item": ""}
    line = ctx.get("line")
    if not isinstance(line, dict) or not isinstance(line.get("item_code"), str) or not line["item_code"]:
        raise ValueError("the line names no item")
    for k in ("customer", "operator"):
        if not isinstance(ctx.get(k) or "", str):
            raise ValueError(f"{k} is text")
    return {"event": "scan", "customer": _text(ctx.get("customer")), "operator": _text(ctx.get("operator")),
            "item": line["item_code"]}


def _newest_first(rx_headers) -> list:
    """The active prescriptions, the newest written first (the same day: by name)."""
    return sorted((r for r in rx_headers if _text(r.get("status")) in ("", "Active")),
                  key=lambda r: (_text(r.get("date_written"))[:10], r["name"]), reverse=True)


def _directions(rows) -> str:
    """One prescription's directions for one medicine: each row's lines on one line, each distinct direction once, joined
    by "; " (a tapering dose lists the medicine twice)."""
    each = [" ".join(_text(i.get("directions")).split()) for i in rows]
    return "; ".join(dict.fromkeys(w for w in each if w))


def dose_answer(rx_headers: list, rx_items: list, item: str, instead_of: str = "") -> dict:
    """The scan's answer: the newest active prescription that lists ``item`` gives the line its *Dose*, from its own
    directions for that item (a tapering dose, the item listed twice: each distinct direction, joined by "; "), with a
    sentence naming the prescription, its date and its prescriber. Nothing when no prescription lists the item, or the
    newest that does has no directions for it (an older prescription's dose is never put on a newer one's line); a
    sentence alone when the directions do not fit a line detail whole (never cut short on a label). ``instead_of``
    (1.6.0): the name of ``item`` where another maker's was scanned; the sentence then says which one was prescribed. The number is
    the one on the paper (*Prescription's own number*), else the record's."""
    listed = {i.get("parent") for i in rx_items if i.get("item_code") == item}
    rxs = _newest_first(r for r in rx_headers if r.get("name") in listed)
    if not rxs:
        return {"verdict": "allow"}
    rx = rxs[0]
    words = _directions(i for i in rx_items if i.get("parent") == rx["name"] and i.get("item_code") == item)
    if not words:
        return {"verdict": "allow"}
    name = plain(_text(rx.get("reference")) or rx["name"], 40)
    written = _date(rx.get("date_written"))
    name_on = say("{rx} of {day} {month} {year}", rx=name, day=written.day, month=say(MONTHS[written.month - 1]), year=written.year) if written else name
    if len(words) > TEXT_MAX or plain(words) != words:
        return {"verdict": "notice", "message": plain(say("The directions on {rx} do not fit the line's Dose. Type them on the line.", rx=name))}
    who = _text(rx.get("prescriber"))
    lead = say("In place of {item}. ", item=plain(instead_of, 40)) if instead_of else ""
    return {"verdict": "notice", "message": plain(lead + (say("Directions from prescription {rx}, {who}.", rx=name_on, who=who) if who else say("Directions from prescription {rx}.", rx=name_on))),
            "line_attributes": [{"name": DOSE, "value": words}]}



# ── the doses on customer select (1.3.0; POS build 2.1.0.749 and later) ─────
# A pharmacist rings the medicines first and puts the patient on after: the scan capture above was asked with no customer,
# so it had no prescription to read. The customer-select capture is asked when the patient is put on; the request names
# no lines, so the answer names every medicine on the patient's prescriptions by item, and the till fills only the rung
# lines of those items whose *Dose* is still empty, after the pharmacist sees them (*Add with these details*).

DOSE_ROWS = 10        # a select's answer carries 1 to 10 line values (capture/1, ``line_attributes_by_item``)


def select_context(body: dict) -> dict:
    """A customer-select capture as the doses read it (``event``, ``customer``, ``operator``), or ``ValueError``. Any other
    event has nothing to answer: its ``customer`` is empty."""
    if not isinstance(body, dict) or body.get("point") != "capture/1":
        raise ValueError("not a capture/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1:
        raise ValueError("no context")
    if ctx.get("event") != "customer_select":
        return {"event": _text(ctx.get("event")), "customer": "", "operator": ""}
    who = ctx.get("customer")
    if not isinstance(who, dict) or not isinstance(who.get("customer") or "", str):
        raise ValueError("the customer is not named")
    if not isinstance(ctx.get("operator") or "", str):
        raise ValueError("operator is text")
    return {"event": "customer_select", "customer": _text(who.get("customer")), "operator": _text(ctx.get("operator"))}


def doses_answer(rx_headers: list, rx_items: list) -> dict:
    """The select's answer: for each medicine on the patient's active prescriptions, the newest prescription that lists it
    gives its *Dose*, as ``dose_answer`` reads it (each distinct direction, joined by "; "), named by item; at most
    DOSE_ROWS medicines, the newest prescriptions' first. A medicine whose newest prescription has no directions for it,
    or whose directions do not fit a line detail whole, is left out (never an older prescription's dose, never cut
    short). Nothing to fill: ``allow`` alone, and the till opens nothing."""
    seen, rows = set(), []
    for rx in _newest_first(rx_headers):
        mine = [i for i in rx_items if i.get("parent") == rx["name"] and isinstance(i.get("item_code"), str)]
        for item in dict.fromkeys(i["item_code"] for i in mine):
            if item in seen:
                continue
            seen.add(item)
            words = _directions(i for i in mine if i["item_code"] == item)
            if not words or len(words) > TEXT_MAX or plain(words) != words or not item.strip() or len(item) > TEXT_MAX:
                continue
            rows.append({"item_code": item, "name": DOSE, "value": words})
            if len(rows) == DOSE_ROWS:
                return {"verdict": "allow", "line_attributes": rows}
    return {"verdict": "allow", "line_attributes": rows} if rows else {"verdict": "allow"}

# ── after the keeping period (0.1.4) ─────────────────────────────────────────
# The Records Officer's act, never a timer: on a <prefix> Erasure, *List patients due* puts on it each patient whose
# newest prescription, dispensing or patient record is older than the keeping period (the shop's own number, in its
# settings), and *Erase these patients* deletes each one's dispensings, prescriptions and patient record after checking
# again that nothing newer came since. The record keeps who pressed, when, the period and each patient's outcome.

DRAFT, LISTED, ERASED = "Draft", "Listed", "Erased"
LIST_MAX = 100        # patients one press lists (a desk action's own limit on the records it sends)
MOVED = ("id_number", "birth_date", "authority", "consent_date", "consent_by")   # 0.1.1's Customer fields, <prefix>_<field>
KEPT_NEWER = "Kept: a record dated {day} is inside the period"
KEPT_UNDATED = "Kept: a record with no date is inside the period"
KEPT_MOVED = "Kept: clear the five (moved) fields on the customer, then list them on a new erasure"
ERASED_ROW = "Erased"
# a delete through the API keeps a copy of each record in the Desk's Deleted Documents; the framework deletes its change
# history after the delete (a job queued on commit)
COPIES_KEPT = "A copy of each stays in Deleted Documents until your System Manager deletes it."


def keep_years_of(record) -> int:
    """The settings' keeping period in whole years, or 0 when it is not set (then nobody is due)."""
    v = record.get("keep_years") if isinstance(record, dict) else None
    return v if _number(v) and v == int(v) and 0 < v <= 100 else 0


def cut_off(today: datetime.date, years: int) -> datetime.date:
    """A patient is due when their newest record is dated before this day: today, ``years`` back (29 Feb → 28 Feb)."""
    try:
        return today.replace(year=today.year - years)
    except ValueError:
        return today.replace(year=today.year - years, day=28)


def newest_of(*reads) -> dict:
    """Each customer's newest record over several grouped reads (rows of ``customer`` and ``last``). A record with no
    date is never old enough: it reads as the latest possible day."""
    out: dict = {}
    for rows in reads:
        for r in rows:
            c = r.get("customer") if isinstance(r, dict) else None
            if isinstance(c, str) and c:
                d = _date(r.get("last")) or datetime.date.max
                out[c] = max(out.get(c, d), d)
    return out


def press_context(body: dict, record_type: str) -> tuple[str, str, dict]:
    """A Desk button's press (``desk_action/1``) on one ``record_type`` record: (its name, the user who pressed, the
    dialog's inputs), or ``ValueError``."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1:
        raise ValueError("no context")
    recs = ctx.get("records")
    if not (isinstance(recs, list) and len(recs) == 1 and isinstance(recs[0], dict)
            and recs[0].get("doctype") == record_type and isinstance(recs[0].get("name"), str) and recs[0]["name"]):
        raise ValueError(f"one {record_type} record")
    user, inputs = ctx.get("user"), ctx.get("inputs") or {}
    if not isinstance(user, str) or not user or not isinstance(inputs, dict):
        raise ValueError("a user and inputs")
    return recs[0]["name"], user, inputs


def message(body: str, level: str = "success", refresh: bool = False) -> dict:
    """A Desk button's answer: one message (title at most 60, body at most 280), the form reloaded when it changed."""
    out = {"message": {"title": say("Pharmacy counter"), "body": plain(body, 280), "level": level}}
    if refresh:
        out["refresh"] = True
    return out
