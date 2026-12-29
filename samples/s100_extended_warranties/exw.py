"""S100: what each extended warranty plan covers, worked out from the sales themselves (standard library only).

``wanted`` is the whole rule: it reads a sale, the returns against it and the new sales of its exchanges, and says what the
record of every plan on it should hold. It remembers nothing, so a canceled return, a second exchange or a pass that ran twice
needs no rule of its own: the next look works the same record out again.

Three things it never does:
  * guess which unit a plan covers. The sale itself names the unit's line; where it does not say, a person is asked;
  * move or shorten a plan's dates once a unit is known;
  * touch money. The plan's price, tax and refund are the till's.

A ``book`` answers the questions (``service/app.py`` ``Book``): ``sale(name)``, ``returns(name)``, ``new_sale(key)``,
``item(code)`` and ``serial(number)``.
"""

from __future__ import annotations

import calendar
import datetime

PREFIX = "PP EXW"
RECORD, ROLE, MONTHS, FROM = "", "", "", ""

COVERED, EXPIRED, UNKNOWN, UNIT_BACK, ENDED, CANCELED = (
    "Covered", "Expired", "Unit not known", "Unit returned", "Plan returned", "Sale canceled")
UNDATED = "Last day not known"                   # its unit is known; the product's own warranty days are no number yet
WAITING = (UNKNOWN, UNIT_BACK)                   # a person says which unit, in the record's field for it
RUNNING = (COVERED, *WAITING)                    # what its last day ends
SALE_DAY, MAKERS_END = "Sale day", "End of maker's warranty"

LINK = "custom_cross_sell_parent_line_item_name"  # on a sold line: the line it was offered with, by that line's own name
KEY = "custom_mpos_idempotency_key"               # a till sale's own key
EXCHANGE = "custom_mpos_exchange_key"             # on an exchange's return: the key of the new sale
TODAY = "today:"                                  # what stands before that key when the new sale was priced as of today (27.1.0)
REF, SENT = "custom_mpos_sale_ref", "sent:"          # an exchange sent from a phone to a till: that till's sale has the key here
DAYS = "days:"                                    # in ``waits_for``, before the product whose warranty days a plan waits for
LONGEST = 36500                                   # days: more than that is no period, but a date or a serial number typed in the wrong box
NOT_YET = ("Order", "Quotation", "AR-SO", "AR / Advance Payment")    # a till document that no goods left the store with
STEPS = 20                                        # exchanges of one unit followed, one after another

# What a person reads, and what to do about it. The counter reads it too, so it says whose the step is
TYPE_IT = ("A store manager types {what} serial number in Covers this serial number, and saves. For a product with no serial number, type the number of "
           "the sale it is on.")
ALONE = "This plan was sold by itself, so the sale does not say which unit it covers. " + TYPE_IT.format(what="the unit's")
NO_SERIAL = ("The sale shows no serial number for the unit this plan was sold with. If the unit is collected or delivered later, wait until the "
             "customer has it. " + TYPE_IT.format(what="its"))
UNEVEN = "The sale does not show one unit for each of these plans. " + TYPE_IT.format(what="this one's")
CAME_BACK = "The unit came back on {day} ({note}) and the plan did not. If the customer has no unit now, return the plan at the till too. "
WHICH_NEW = "If the customer has another unit: " + TYPE_IT[0].lower() + TYPE_IT[1:].format(what="its")
NO_DATES = " The dates show once the unit is known."
MOVED = "The customer exchanged {old} for {new} on {day} ({note}), and the plan moved to it."
ENDED_BACK = "The plan came back on {day} ({note}). It covers nothing now."
NOT_SOLD = ("{pick} is not a unit you have sold, or it has come back since, or it is a sale of more than one product with no serial number. Check the number. If its sale is still on its way, wait: "
            "the app looks again by itself.")
OTHERS = "This unit was sold to another customer, or to nobody by name. If it is the wrong one, a store manager changes Covers this serial number and saves."
CHOSEN = "A person said which unit this plan covers. To correct it, a store manager changes Covers this serial number and saves."
NO_UNIT = "Not known yet"
NOT_DAYS = ('This plan starts when the maker\'s warranty ends, and {unit} has "{text}" in Warranty Period (in days), which is not a number of days. Someone with the '
            "role Item Manager opens the product's item ({item}), types digits only there, such as 365, and saves. The app then fills in the dates by itself, within 5 minutes.")


def use_prefix(prefix: str) -> None:
    """The names of the record type and of the two fields on *Item*, which start with the app's prefix."""
    global PREFIX, RECORD, ROLE, MONTHS, FROM
    low = prefix.lower().replace(" ", "_")
    PREFIX, RECORD, ROLE = prefix, f"{prefix} Extended Warranty", f"{prefix} Integration"
    MONTHS, FROM = f"{low}_months", f"{low}_from"


use_prefix(PREFIX)


def numbers(text) -> list:
    """The serial numbers of a line, as the sale lists them."""
    return [s.strip() for s in str(text or "").splitlines() if s.strip()]


def spoken(note: dict) -> dict:
    """A return, as a sentence names it: the day, then the document."""
    d = day(note["posting_date"])
    return {"day": f"{d.day} {calendar.month_abbr[d.month]} {d.year}", "note": note["name"]}


def day(value) -> datetime.date:
    return datetime.date.fromisoformat(str(value)[:10])


def add_months(start: datetime.date, months: int) -> datetime.date:
    """Whole months on, held to the month's last day (31 January and one month is 28 February)."""
    m = start.month - 1 + months
    year, month = start.year + m // 12, m % 12 + 1
    return datetime.date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def new_sale_key(note: dict) -> str:
    """The key of the exchange's new sale, however it was priced; "" for a plain return, and for an exchange that names none."""
    return str(note.get(EXCHANGE) or "").removeprefix(TODAY)


def count(line: dict) -> int:
    return abs(round(float(line.get("qty") or 0)))


def units(book, line: dict | None) -> list | None:
    """A sold line's units: its one serial number (a till rings a unit a line), or "" for each unit of an item that has none. None where
    that is not clear."""
    if not line:
        return None
    had = numbers(line.get("serial_no"))
    if had:
        return had if len(had) == count(line) == 1 else None
    return None if book.item(line["item_code"]).get("has_serial_no") else [""] * count(line)


def back(book, sale: str) -> list:
    """The returns against a sale, the first one first."""
    return sorted(book.returns(sale), key=lambda n: (str(n["creation"]), n["name"]))


def lines_back(note: dict, line: str) -> list:
    return [r for r in note["items"] if r.get("pos_invoice_item") == line]


def came_back(book, at: dict) -> dict | None:
    """The return this unit came back on. ``at``: the sale it left on, its line, its serial number, and its place on the line
    where it has no number (units with no number are alike, so the last ones are the ones that came back)."""
    gone = 0
    for note in back(book, at["sale"]):
        for r in lines_back(note, at["line"]):
            gone += count(r)
            if (at["serial"] in numbers(r.get("serial_no"))) if at["serial"] else (gone >= at["of"] - at["place"]):
                return note
    return None


def replacement(book, note: dict, item: str, plans: set) -> dict | None:
    """The one new unit an exchange gave for ``item``: the same item or another variant of it, one unit in all, with no plan of its own."""
    key = new_sale_key(note)
    new = book.new_sale(key) if key else None
    if not new or new["docstatus"] != 1:
        return None
    family = book.item(item).get("variant_of") or item
    alike = [r for r in new["items"] if (book.item(r["item_code"]).get("variant_of") or r["item_code"]) == family]
    held = units(book, alike[0]) if len(alike) == 1 else None
    if not held or len(held) != 1 or any(r.get(LINK) == alike[0]["name"] and r["item_code"] in plans for r in new["items"]):
        return None
    return {"sale": new["name"], "line": alike[0]["name"], "serial": held[0], "place": 0, "of": 1, "item": alike[0]["item_code"]}


def still_open(book, note: dict) -> str:
    """The key of an exchange whose new sale is not booked yet, else ""."""
    key = new_sale_key(note)
    return "" if not key or book.new_sale(key) else key


def follow(book, at: dict, plans: set) -> tuple[dict, dict | None, dict | None]:
    """Where the unit is now: (its last place, the last exchange, the return it came back on with nothing in its place)."""
    moved = None
    for _ in range(STEPS):
        note = came_back(book, at)
        if note is None:
            return at, moved, None
        new = replacement(book, note, at["item"], plans)
        if new is None:
            return at, moved, note
        at, moved = {**new, "from": at["serial"]}, note
    return at, moved, None


def period(item: dict) -> int | None:
    """The maker's warranty days on an item, whose field takes any text: 365 and 365.0 are days, nothing is none. None for what is no number of
    days (12 months): iVendNext reads that as 0, but a plan that did would keep the wrong start for good."""
    try:
        days = int(float(str(item.get("warranty_period") or "").strip() or 0))
    except (ValueError, OverflowError):
        return None
    return days if days <= LONGEST else None


def makers_end(book, at: dict, sold: datetime.date | None) -> datetime.date | str | None:
    """The last day of the maker's warranty: the item's own days from the day the unit was sold, as iVendNext writes it on the
    serial number when the stock is booked (which can be a day later); else the date the serial number holds. "": the item holds no number of days."""
    days = period(book.item(at["item"]))
    if days and sold:
        return sold + datetime.timedelta(days=days)
    held = book.serial(at["serial"]).get("warranty_expiry_date") if at["serial"] else None
    return day(held) if held else "" if days is None else None


def dates(book, at: dict | None, counts: str, months: int, plan_sold: datetime.date) -> dict | None:
    """The plan's first and last day. It never starts before the day it was sold. None while the maker's days are not known."""
    start = plan_sold
    if counts == MAKERS_END and at:
        unit_sale = book.sale(at["sale"]) if at.get("sale") else None
        end = makers_end(book, at, day(unit_sale["posting_date"]) if unit_sale else None)
        if end == "":
            return None
        start = max(start, end + datetime.timedelta(days=1)) if end else start
    return {"starts": start.isoformat(), "last_day": add_months(start, months).isoformat()}


def ended(book, sale: dict, line: dict) -> dict:
    """Which plans of a line came back: {place on the line: the return}. More than one on a line are for units that are alike, so the last
    ones are the ones that came back, as ``came_back`` has it for the units."""
    over: dict = {}
    for note in back(book, sale["name"]):
        n, live = sum(count(r) for r in lines_back(note, line["name"])), [k for k in range(count(line)) if k not in over]
        over.update({k: note for k in live[max(0, len(live) - n):]})
    return over


def wanted(book, sale: dict, plans: dict, had: dict, today: str) -> dict:
    """{source: what the record of one plan should hold}, for every plan on a sale. ``plans``: {item: {months, counts_from, item_name}}, what
    the retailer set today. ``had``: {source: the record as it is}; a record keeps the months it was made with."""
    out: dict = {}
    if sale.get("is_return") or sale.get("transaction_mode") in NOT_YET:
        return out
    known = set(plans) | {r["plan"] for r in had.values()}
    for line in sale["items"]:
        if line["item_code"] not in known or not count(line) or float(line["qty"]) < 0:       # below 0: a refund with no receipt, booked as a sale
            continue
        parent = next((r for r in sale["items"] if r["name"] == line.get(LINK)), None) if line.get(LINK) else None
        unit = units(book, parent)
        if unit is not None and len(unit) != count(line):
            unit = None
        over = ended(book, sale, line)
        for k in range(count(line)):
            source = f"{line['name']}-{k + 1}"
            rec, term = had.get(source) or {}, plans.get(line["item_code"]) or {}
            months = int(rec.get("months") or term.get("months") or 0)
            if not months:
                continue
            counts = rec.get("counts_from") or term.get("counts_from") or SALE_DAY
            sold = day(sale["posting_date"])
            seller = parent or line
            new = {"plan": line["item_code"], "plan_name": line.get("item_name") or term.get("item_name") or line["item_code"], "months": months, "counts_from": counts,
                   "sale": sale["name"], "sold_on": sold.isoformat(), "customer": sale.get("customer"), "store": seller.get("warehouse") or line.get("warehouse") or sale.get("set_warehouse"),
                   "item": parent["item_code"] if parent else "", "unit_name": (parent.get("item_name") or parent["item_code"]) if parent else NO_UNIT,
                   "serial_no": "", "unit": "", "unit_sale": "", "waits_for": "", "changed_by": "", "moved_from": "", "note": "", "source": source,
                   "pick_seen": rec.get("pick_seen") or "", "chosen": rec.get("chosen") or "", "pick": rec.get("pick") or ""}
            at = {"sale": sale["name"], "line": parent["name"], "serial": unit[k], "place": k, "of": len(unit), "item": parent["item_code"]} if unit else None
            settle(book, new, rec, at, over.get(k), known, parent, sale, sold)
            if new["status"] in RUNNING and new["covered_until"] and new["covered_until"] < today:
                new.update(status=EXPIRED, note="" if new["status"] in WAITING else new["note"])      # nobody has anything left to do
            out[source] = new
    return out


def settle(book, new: dict, rec: dict, at: dict | None, plan_back: dict | None, plans: set, parent: dict | None, sale: dict, sold: datetime.date) -> None:
    """One plan's status, unit, dates and words, written into ``new``."""
    held = {"starts": rec["starts"], "last_day": rec["last_day"]} if rec.get("last_day") else None
    first, by_hand = at, False
    if at:
        at, moved, unit_back = follow(book, at, plans)
        put(new, at, book)
        if moved:
            new.update(moved_from=at.get("from") or "", changed_by=moved["name"], note=MOVED.format(old=at.get("from") or "the unit", new=at["serial"] or "another one", **spoken(moved)))
        new["status"] = COVERED
        if unit_back:
            new.update(status=UNIT_BACK, changed_by=unit_back["name"], waits_for=still_open(book, unit_back),
                       note=CAME_BACK.format(**spoken(unit_back)) + WHICH_NEW)
    else:
        new.update(status=UNKNOWN, note=ALONE if not parent else UNEVEN if numbers(parent.get("serial_no")) else NO_SERIAL)
    if new["status"] in WAITING:
        by_hand = new["status"] == UNKNOWN
        picked = chosen(book, new, plans)
        first = first or picked                      # the unit it was sold with dates it, never the one that took its place
    if sale["docstatus"] != 1:
        new.update(status=CANCELED, note="", waits_for="")
    elif plan_back:
        new.update(status=ENDED, changed_by=plan_back["name"], note=ENDED_BACK.format(**spoken(plan_back)), waits_for="")
    if new["status"] == UNKNOWN and new["counts_from"] == MAKERS_END:
        new.update(starts="", last_day="", covered_until="", note=new["note"] + NO_DATES)      # the unit says when the maker's warranty ends
        return
    # a plan keeps its dates once a unit is known; only a person who corrects their answer sets them again, never the unit it moved to
    corrected = by_hand and rec.get("status") == COVERED and new["chosen"] != (rec.get("chosen") or "")
    known = held if held and not corrected else dates(book, first, new["counts_from"], new["months"], sold)
    new.update(known or {"starts": "", "last_day": ""})
    if not known and new["status"] == COVERED:
        it = book.item(first["item"])
        new.update(status=UNDATED, waits_for=DAYS + first["item"], note=(new["note"] + " " if new["note"] else "") + NOT_DAYS.format(
            unit=it.get("item_name") or first["item"], item=first["item"], text=str(it["warranty_period"]).strip()[:40]))
    # what the counter reads out: a plan that came back covered until that day, one whose sale was canceled never did
    new["covered_until"] = "" if new["status"] == CANCELED else str(plan_back["posting_date"])[:10] if new["status"] == ENDED else new["last_day"]


def put(new: dict, at: dict, book) -> None:
    item = book.item(at["item"])
    new.update(serial_no=at["serial"], unit=at["serial"], unit_sale=at.get("sale") or "", item=at["item"], unit_name=item.get("item_name") or at["item"])


def chosen(book, new: dict, plans: set) -> dict | None:
    """A person's answer: the unit they typed, when it is one you have sold and not taken back. It then counts as any unit does, returns included.
    Another customer's is taken too, and said: the laptop is often sold with nobody named, and the plan later to its owner."""
    pick, before = new["pick"].strip(), new["chosen"]
    new.update(pick_seen=pick, chosen="")
    if not pick:
        return None
    at = left = book.unit_of(pick, new["sale"])         # ``left``: as it was sold, before any exchange: the plan's dates are its
    if at:
        theirs = at["customer"] == new["customer"]
        at, moved, unit_back = follow(book, at, plans) if at.get("line") else (at, None, None)
        if unit_back is None:
            put(new, at, book)
            new.update(status=COVERED, waits_for="", chosen=pick, note=MOVED.format(old=at.get("from") or "the unit", new=at["serial"] or "another one", **spoken(moved)) if moved else CHOSEN if theirs else OTHERS)
            if moved:
                new.update(moved_from=at.get("from") or "", changed_by=moved["name"])
            return left
        if before == pick:                              # it was theirs, and has come back since
            new["chosen"] = pick
            put(new, at, book)
            new.update(status=UNIT_BACK, changed_by=unit_back["name"], waits_for=still_open(book, unit_back), note=CAME_BACK.format(**spoken(unit_back)) + WHICH_NEW)
            return left
    new.update(pick_seen="", note=NOT_SOLD.format(pick=pick) + " " + new["note"])      # looked at again at each pass: its sale may not be here yet
    return None
