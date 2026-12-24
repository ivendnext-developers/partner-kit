"""S76 — *Customer deliveries*: the delivery slots' pure core (no network), shared by the service and its tests.

**What a store can still take.** The planner keeps a *Window* record for each window (its words, a number for each weekday,
until when it can be booked) and a *Day* record for a day that differs. A store with a window of its own that takes at
least one delivery uses only its own; any other store uses the ones for every store. A place is taken by every slot of that
window and day that is not *Freed*, not ticked *Not needed any more* and not a hold that ran out.

**The last place needs no lock.** The service writes the slot first, then counts the slots of that window and day with a
lower number. The site gives the numbers out one at a time, each held until its record is saved, so a later number always
sees the earlier ones.

**The pass** (``settle``, then ``look``) ties each slot to its sale and says which ones a person should look at. It keeps
nothing between runs: every answer is worked out again from the sales and the slots as they are. A slot's state is the
app's own finding, never a step of a person's, so there is no workflow here: what the planner decides (a day, a window,
*not needed*) is a field.
"""

from __future__ import annotations

import datetime
import re

HELD, BOOKED, NO_SLOT, FREED = "Held", "Booked", "No slot", "Freed"
DETAIL = "Booked delivery"               # the sale detail the till keeps: "Thu 24 Dec, 09:00 to 13:00 · DS-00412"
HOLD_H = 2                               # a hold nobody paid for is freed after this
WEEK = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
HOME = "Home Delivery"                   # a Fulfillment Plan's delivery_mode: the van's
COLLECT = ("Collect at Store", "Curbside")       # a line's custom_mpos_fulfilment_mode: the customer comes for it
SHIP = "Ship to Home"                    # the same field: sent from the store with no plan, so no van day of its own
SHOWN_DAYS = 7                           # the page shows this many days at a time
AHEAD_DAYS = 56                          # how far the page looks for a day with a place

WINDOW = CHANGED = SLOT = NO_SLOT_TICK = ""
WINDOW_FIELDS = ["name", "window", "store", "every_store", "starts_at", "days_before", "book_until", *WEEK]
CHANGED_FIELDS = ["day", "store", "every_store", "places"]
# never the customer's name, phone, town, postcode or address: the site keeps those to itself
SLOT_FIELDS = ["name", "day", "window", "store", "status", "not_needed", "why", "sale_day", "till_sale", "first_day", "held_until", "sale_ref"]
FETCHED = ("customer_name", "phone", "sales_order", "address", "town", "postcode")      # the site fetches them from the sale

W_NO_SLOT, W_WINDOW, W_NO_PLAN, W_CLOSED = "No slot", "Pick a window", "No delivery planned on the sale", "No deliveries on that day"
_NUMBER = re.compile(r"\bDS-\d+\b")


def use_prefix(prefix: str) -> None:
    global WINDOW, CHANGED, SLOT, NO_SLOT_TICK
    WINDOW, CHANGED, SLOT = f"{prefix} Window", f"{prefix} Day", f"{prefix} Slot"
    NO_SLOT_TICK = prefix.lower().replace(" ", "_") + "_no_slot"


# ── small readers ──
def whole(v) -> int:
    try:
        return int(float(v or 0))
    except (TypeError, ValueError):
        return 0


def day_of(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(v or "")[:10])
    except ValueError:
        return None


def time_of(v, blank: datetime.time) -> datetime.time:
    """A time as the site writes it ("9:00:00", "15:00:00.000000"); blank or unreadable: ``blank``."""
    m = re.match(r"(\d{1,2}):(\d{2})", str(v or ""))
    return datetime.time(int(m[1]) % 24, int(m[2])) if m else blank


def moment(v) -> datetime.datetime | None:
    try:
        return datetime.datetime.fromisoformat(str(v)) if v else None
    except ValueError:
        return None


def words_of(d: datetime.date) -> str:
    """Thu 24 Dec: the words of the page, the till's sheet, the receipt and the planner's list."""
    return f"{('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')[d.weekday()]} {d.day} " \
           f"{('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')[d.month - 1]}"


def number_of(name) -> int:
    """412 for DS-00412: numbers are compared as numbers, so DS-100000 comes after DS-99999."""
    m = re.search(r"(\d+)$", str(name or ""))
    return int(m[1]) if m else 0


def number_in(value) -> str:
    """The slot a sale detail names; "" for none."""
    found = _NUMBER.findall(str(value or ""))
    return found[-1] if found else ""


# ── what a store can take ──
def takes(window: dict) -> bool:
    """A window with no number on any weekday is no longer used."""
    return any(whole(window.get(d)) > 0 for d in WEEK)


def windows_for(windows: list, store: str) -> list:
    """The windows a store offers: its own, else the ones for every store, by their start."""
    used = [w for w in windows if takes(w)]
    own = [w for w in used if not whole(w.get("every_store")) and w.get("store") == store]
    return sorted(own or [w for w in used if whole(w.get("every_store"))],
                  key=lambda w: (time_of(w.get("starts_at"), datetime.time()), w["name"]))


def places(window: dict, day: datetime.date, store: str | None, changed: list) -> int:
    """How many deliveries the window takes on that day at that store: a changed day's number (the store's own row before
    one for every store), else the weekday's. A window no longer used takes none."""
    if not takes(window):
        return 0
    rows = [c for c in changed if day_of(c.get("day")) == day]
    own = [c for c in rows if store and not whole(c.get("every_store")) and c.get("store") == store]
    for c in own + [c for c in rows if whole(c.get("every_store"))]:
        return whole(c.get("places"))
    return whole(window.get(WEEK[day.weekday()]))


def can_book(window: dict, day: datetime.date, now: datetime.datetime) -> bool:
    """Whether the window can still be booked for that day, by the till's own clock (``now``, with no zone)."""
    last = datetime.datetime.combine(day - datetime.timedelta(days=whole(window.get("days_before"))),
                                     time_of(window.get("book_until"), datetime.time(23, 59, 59)))
    return now < last


def takes_place(slot: dict, now: datetime.datetime) -> bool:
    """``now``: the site's own clock, as ``held_until`` is written."""
    if slot.get("status") == FREED or whole(slot.get("not_needed")):
        return False
    until = moment(slot.get("held_until"))
    return not (slot.get("status") == HELD and until and until < now)


def days_open(windows: list, changed: list, slots: list, store: str, first: datetime.date, many: int,
              till_now: datetime.datetime, site_now: datetime.datetime, sale_ref: str = "") -> list:
    """The days from ``first`` a store can still be booked for, each with its windows and the places left. A day with no
    window, a closed day and a window past its time are left out. A hold of this very sale is not counted: a second press
    moves it."""
    offered, taken = windows_for(windows, store), {}
    for s in slots:
        if takes_place(s, site_now) and not (sale_ref and s.get("status") == HELD and s.get("sale_ref") == sale_ref):
            k = (s.get("window"), day_of(s.get("day")))
            taken[k] = taken.get(k, 0) + 1
    out = []
    for i in range(many):
        d = first + datetime.timedelta(days=i)
        rows = [{"window": w["name"], "words": w.get("window") or "", "left": max(0, n - taken.get((w["name"], d), 0))}
                for w in offered for n in [places(w, d, store, changed)] if n > 0 and can_book(w, d, till_now)]
        if rows:
            out.append({"day": d.isoformat(), "words": words_of(d), "windows": rows})
    return out


def free(day: dict) -> bool:
    return any(w["left"] > 0 for w in day["windows"])


def beaten(mine: str, slots: list, now: datetime.datetime, sale_ref: str = "") -> int:
    """How many places were taken before this slot's own number."""
    return sum(1 for s in slots if number_of(s["name"]) < number_of(mine) and takes_place(s, now)
               and not (sale_ref and s.get("status") == HELD and s.get("sale_ref") == sale_ref))


def told(day: datetime.date, words: str, planned: list) -> dict:
    """The till's own sheet after a tap. ``planned``: the days the till sent with the sale's lines (from release 27.1.0)."""
    if day in planned:
        then = "The sale is planned for that day."
    elif planned:
        then = f"The sale is planned for {words_of(min(planned))}. Change it to {words_of(day)} in Order & delivery."
    else:
        then = f"Now set the delivery date to {words_of(day)} in Order & delivery."
    return {"title": "Delivery slot", "body": f"Held: {words_of(day)}, {words}. {then}", "level": "info"}


def detail(day: datetime.date, words: str, name: str) -> str:
    """The sale detail; the till keeps 140 characters and the number is what ties the slot to its sale."""
    tail = f" · {name}"
    return f"{words_of(day)}, {words}"[:140 - len(tail)] + tail


# ── the pass: a sale as the pass knows it ──
def sales_of(rows: list, days: list, details: list, returned: list) -> dict:
    """{name: sale} from the lists read: ``rows`` one for each line, ``days`` one for each plan row, ``details`` the
    *Booked delivery* details, ``returned`` the lines of the returns against them."""
    out: dict = {}
    for r in rows:
        s = out.setdefault(r["name"], {"name": r["name"], "store": r.get("set_warehouse") or "", "mode": r.get("transaction_mode") or "",
                                       "replaces": r.get("custom_pos_recall_reference") or "", "number": "", "lines": [], "layaway": False})
        if r.get("line"):
            s["lines"].append({"line": r["line"], "idx": whole(r.get("idx")), "item": r.get("item_code") or "", "qty": float(r.get("qty") or 0),
                               "plan": r.get("custom_fulfillment_option") or "", "collect": r.get("custom_mpos_fulfilment_mode") in COLLECT, "ship": r.get("custom_mpos_fulfilment_mode") == SHIP,
                               "from": r.get("target_warehouse") or r.get("custom_mpos_fulfilment_store") or "",
                               "returned": bool(whole(r.get("custom_is_fulfillment_returned"))), "day": None})
    for d in details:
        if d["name"] in out:
            out[d["name"]]["number"] = number_in(d.get("value")) or out[d["name"]]["number"]
    for d in days:
        for ln in out.get(d["name"], {}).get("lines", []):
            if ln["idx"] == whole(d.get("row_no")):
                ln["day"] = day_of(d.get("delivery_date"))
    back: dict = {}
    for r in returned:
        k = (r.get("return_against"), r.get("item_code") or "")
        back[k] = back.get(k, 0.0) + abs(float(r.get("qty") or 0))
    # an order's line has no mark of its return: the quantities on its returns say it. A paid sale's line to deliver has the
    # engine's own, so of two alike, one to deliver and one carried out, the one brought back is never taken for the other
    for s in out.values():
        for ln in sorted(s["lines"], key=lambda x: (not x["returned"], x["idx"])):
            k = (s["name"], ln["item"])
            if (ln["returned"] or s["mode"] == "Order" or not ln["plan"]) and ln["qty"] > 0 and back.get(k, 0) >= ln["qty"] - 1e-6:
                back[k] -= ln["qty"]
                ln["returned"] = True
    return out


def by_van(sale: dict, plans: dict) -> list:
    """The lines still to be delivered to the customer. A line handed over at the till counts still: the van has yet to go."""
    if sale["layaway"]:                    # collected when it is paid off, whatever plan the till put on its lines
        return []
    return [ln for ln in sale["lines"] if ((plans.get(ln["plan"]) or {}).get("mode") == HOME or ln["ship"]) and not ln["collect"] and not ln["returned"]]


def over(sale: dict) -> bool:
    """Nothing is left to deliver because the goods came back or the customer collects them, not because a delivery was
    never planned."""
    return sale["layaway"] or not [ln for ln in sale["lines"] if not ln["returned"]] or any(ln["plan"] or ln["collect"] for ln in sale["lines"])


def needs_slot(sale: dict, left: list, plans: dict, windows: list) -> bool:
    """A van delivery sold with no slot is listed only where slots are used: the store has a window; the plan is not one
    that goes without; and, where the store runs its own windows, the goods leave from that store."""
    mine = windows_for(windows, sale["store"])
    if not mine or not sale["store"]:
        return False
    shared = bool(whole(mine[0].get("every_store")))
    return any((plans.get(ln["plan"]) or {}).get("mode") == HOME and not plans[ln["plan"]].get("no_slot") and (shared or ln["from"] in ("", sale["store"])) for ln in left)


def chain(name: str, sales: dict) -> list:
    """The orders a changed order replaced, the newest first."""
    out, at = [], (sales.get(name) or {}).get("replaces")
    while at and at not in out and at != name:
        out.append(at)
        at = (sales.get(at) or {}).get("replaces")
    return out


def _day_on_sale(slot: dict | None, left: list) -> datetime.date | None:
    """The sale's day for this slot: the slot's own day, or the one first booked, when a line has it; else the earliest."""
    days = [ln["day"] for ln in left if ln["day"]]
    for d in (day_of((slot or {}).get("day")), day_of((slot or {}).get("first_day"))):
        if d in days:
            return d
    return min(days) if days else None


def why_of(slot: dict, no_plan: bool, today: datetime.date) -> str:
    """The one reason to look at a slot that its own record and its sale give; ``look`` adds what a full window gives."""
    day, on_sale = day_of(slot.get("day")), day_of(slot.get("sale_day"))
    says = f"The sale says {words_of(on_sale)}" if on_sale and on_sale != day and day == day_of(slot.get("first_day")) else ""      # not when the planner moved it
    if slot["status"] not in (BOOKED, NO_SLOT) or not day:
        return ""
    if day < today:                        # its day went by and the sale was given a later one: no list of the days to come has it
        return says if slot["status"] == BOOKED and not no_plan and on_sale and on_sale >= today else ""
    if slot["status"] == NO_SLOT:
        return W_NO_SLOT
    if not slot.get("window"):
        return W_WINDOW
    if no_plan:
        return W_NO_PLAN
    return says


def settle(sales: dict, slots: dict, plans: dict, windows: list, now: datetime.datetime, asked: set) -> tuple[list, dict]:
    """``(new slots, {slot: what its state is now})``. ``slots`` as read; ``asked`` the sales read for, so one that is not in
    ``sales`` is gone. Matching, in this order: the number in the sale detail; a slot that names this sale; a slot that names
    an order this one replaced. So an order keeps one place however often it changes, and a day the planner set stays."""
    today, new, after = now.date(), [], {n: dict(s) for n, s in slots.items()}
    replaced = {s["replaces"] for s in sales.values() if s["replaces"]}
    by_sale: dict = {}
    for s in slots.values():
        if s.get("till_sale"):
            by_sale.setdefault(s["till_sale"], []).append(s["name"])
    done, claimed = set(), set()
    for sale in sorted(sales.values(), key=lambda s: s["name"]):
        if sale["name"] in replaced:
            continue
        older = chain(sale["name"], sales)
        named = [n for ref in [sale["name"], *older] for n in sorted(by_sale.get(ref, []), key=lambda n: (slots[n]["status"] == FREED, number_of(n)))]
        hit = sale["number"] if sale["number"] in slots else ""
        if hit and slots[hit].get("till_sale") not in ("", None, sale["name"], *older):
            hit = ""                       # the number of another customer's slot, typed or copied by hand
        hit = next((n for n in [hit, *named] if n and n not in claimed), "")
        left = by_van(sale, plans)
        for n in named:
            if n != hit:
                after[n]["status"] = FREED
                done.add(n)
        if not hit:
            day = _day_on_sale(None, left) or today
            if left and day >= today and needs_slot(sale, left, plans, windows):
                new.append({"day": day.isoformat(), "first_day": day.isoformat(), "sale_day": day.isoformat(), "store": sale["store"], "status": NO_SLOT,
                            "why": W_NO_SLOT, "till_sale": sale["name"]})
            continue
        s, was = after[hit], slots[hit]
        done.add(hit)
        claimed.add(hit)
        first_seen = was.get("till_sale") != sale["name"] and was.get("till_sale") not in older
        s["till_sale"] = sale["name"]
        if whole(s.get("not_needed")):
            s["status"] = FREED
        elif left:
            s["status"] = NO_SLOT if was["status"] == NO_SLOT and not s.get("window") else BOOKED
            on_sale = _day_on_sale(s, left)
            s["sale_day"] = on_sale.isoformat() if on_sale else s.get("sale_day")
        elif over(sale):
            s["status"] = FREED
        elif was["status"] != FREED or first_seen:      # a slot and no delivery planned: the customer waits at home, so it stays
            s["status"], s["no_plan"] = BOOKED, True
    for n, s in after.items():
        if n in done:
            continue
        until = moment(s.get("held_until"))
        if whole(s.get("not_needed")):
            s["status"] = FREED
        elif s.get("till_sale"):
            if s["till_sale"] in asked:                  # its sale is no longer there
                s["status"] = FREED
        elif s["status"] == NO_SLOT or (s["status"] == HELD and until and until < now):
            s["status"] = FREED                          # a hold that ran out; a new slot whose sale was never written on it
        elif s["status"] == FREED and not s.get("sale_ref") and not s.get("sale_day"):
            s["status"] = BOOKED                         # added by the planner by hand, and the tick taken off again
    return new, after


def look(after: dict, taken: list, windows: list, changed: list, today: datetime.date) -> tuple[dict, list]:
    """``({slot: why}, [(window, day, store, the words, how many of the last ones)])``: the reasons the records give, then the
    windows that hold more than they take, whose slots are still to be read (``store`` None: at every store; 0: all of them).
    ``taken``: how many slots each window, day and store holds, counted by the site."""
    by, total, full = {w["name"]: w for w in windows}, {}, []
    for r in taken:
        w, d, n = by.get(r.get("window")), day_of(r.get("day")), whole(r.get("n"))
        if not w or not d or d < today:
            continue
        if places(w, d, r.get("store"), changed) == 0:
            full.append((w["name"], d, r.get("store"), W_CLOSED, 0))
        else:
            total[(w["name"], d)] = total.get((w["name"], d), 0) + n
    for (name, d), n in total.items():
        w = by[name]
        most = places(w, d, None if whole(w.get("every_store")) else w.get("store"), changed)
        if n > most > 0:
            full.append((name, d, None, f"{n} of {most} in this window", n - most))
    return {n: why_of(s, bool(s.get("no_plan")), today) for n, s in after.items()}, full


def last_of(rows: list, many: int) -> list:
    """The slots an overfull window is shown on: the last ones booked into it (0: every one)."""
    names = sorted((s["name"] for s in rows if s.get("status") == BOOKED), key=number_of)
    return names[-many:] if many else names
