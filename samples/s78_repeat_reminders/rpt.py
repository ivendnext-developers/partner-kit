"""S78 — *Refill reminders*: the pure core (no network), shared by the service and its tests.

An item the retailer marks with *Lasts (days per unit)* (a field the app adds on Item; on a variant's template it covers
the variants that leave it blank; 0.5 for a tablet taken twice a day) is a repeat item. For each customer who buys one at the iVendNext POS (never a store's
walk-in customer, nor one whose record is disabled), the app keeps one *Refill due* record and moves it through the app's workflow:

  Waiting   the customer bought it; it is due on the sale's date + units x days (three boxes last three times as long).
  Due       due within REMIND_BEFORE days: on the store's list, and in one reminder a day if the customer agreed.
  Done      the store has put it aside or spoken to the customer (the staff's own step, in Desk).
  Closed    LAPSE_AFTER days past its date with no new sale (Lapsed), every unit of its last sale returned (Returned), its
            order changed at the till to one without the item (Order changed), or its customer a store's walk-in customer
            (Walk-in customer; one already on a reminder stays as it is).

Every step but *Done* is the service's alone (0.2.0). The Administrator holds every role, so a step with no condition
is offered to them under **Actions**: each needs ``checked_move`` naming it and the record last saved by an installed
app's own user. The site reads a condition on the record as it was before the save, so the service moves a record in two
writes (``writes``): the mark, then the step with every other change, which clears it.

A newer sale of the item to the customer moves the record back to Waiting from any state, with its new date. A changed
*Lasts* dates again every record nobody was reminded of yet (``plan_lasts``). A record at a step the retailer added is
open like any other: it lapses and moves on where the retailer gave that step the app's own *Close* and *Bought again*.
The service makes one *Refill reminder* per customer a day, carrying no item, on the channels the customer's consent allows
(the Consent app, kit S69: its rule, ``answer`` below, decides, newest first); the retailer's own Notification sends it.

The names follow the app's prefix (``use_prefix``): the kit's sample is ``PP RPT``; the App library's app is
``IVENDNEXT RPT``, and its field on the retailer's Item starts with the app's id (``ivendnext_rpt_days``).
"""

from __future__ import annotations

import datetime
import math
import re

REMIND_BEFORE = 3                # days before the due date a record turns Due
LAPSE_AFTER = 30                 # days after it a record with no new sale closes
FIRST_DAYS = 180                 # how far back an item followed for nobody yet is read
OVERLAP_DAYS = 7                 # each later read starts a week before the newest sale followed (a till offline for
                                 # days sends its sales with their own dates)
REMIND_FROM, REMIND_UNTIL = 9, 18   # reminders are made between these hours on the site's clock
PURPOSE = "Repeat purchase reminders"   # the Consent purpose the customer agrees to
CHANNELS = ("SMS", "WhatsApp", "Email")  # Consent's channel names; SMS and WhatsApp go to the mobile
ASKED = ("Phone call",) + CHANNELS       # the channels the list says a customer said no to: the staff call from it
SALE_MODES = ["Sale", "Order"]   # a quote, a delivery visit or a return is not a purchase
LAPSED, RETURNED = "Lapsed", "Returned"
CHANGED, WALK_IN = "Order changed", "Walk-in customer"      # 0.4.0: a site not updated does not know these two
PREVIOUS = "custom_pos_recall_reference"    # on an order: the order it replaces (a change books a new one, and both stay)
SAID_NO = "said_no"              # 0.5.0: on the due record, the channels the customer said no to
MARK = "checked_move"            # 0.2.0: the hidden field each service step's condition reads

DUE_FIELDS = ["name", "customer", "item", "store", "last_sale", "bought_at", "units", "returned", "days_per_unit",
              "due_on", "reminder", "closed_why", "workflow_state"]
SALE_FIELDS = ["name", "customer", "posting_date", "posting_time", "set_warehouse",
               "`tabPOS Invoice Item`.item_code as item_code", "`tabPOS Invoice Item`.stock_qty as stock_qty",
               "`tabPOS Invoice Item`.warehouse as warehouse"]
RETURN_FIELDS = ["name", "customer", "return_against", "`tabPOS Invoice Item`.item_code as item_code",
                 "`tabPOS Invoice Item`.stock_qty as stock_qty"]
CUSTOMER_FIELDS = ["name", "disabled", "custom_phone_no", "mobile_no", "custom_email", "email_id"]

# S49's address readers (samples/s49_post_sale_feedback/feedback.py, kit main 2026-12-16): a defect here is a defect there
PHONE_CHARS = re.compile(r"[+(0-9][0-9 ()-]*")
EMAIL = re.compile(r"[^@\s]{1,64}@[^@\s.]+(\.[^@\s.]+)+")

PREFIX = "PP RPT"
DUE = REMINDER = STAFF = INTEGRATION = APP_ID = ""
WAITING = DUE_STATE = DONE = CLOSED = ""
STEPS: dict = {}                 # the next state: the mark its step's condition names (the action less the prefix)


def use_prefix(prefix: str) -> None:
    """Every name from the app's prefix: PP RPT (the kit's sample) or IVENDNEXT RPT (the App library's app)."""
    global PREFIX, DUE, REMINDER, STAFF, INTEGRATION, APP_ID, WAITING, DUE_STATE, DONE, CLOSED
    PREFIX = prefix.strip().upper()
    DUE, REMINDER = f"{PREFIX} Item Due", f"{PREFIX} Reminder"
    STAFF, INTEGRATION = f"{PREFIX} Staff", f"{PREFIX} Integration"
    APP_ID = PREFIX.lower().replace(" ", "_")
    WAITING, DUE_STATE, DONE, CLOSED = (f"{PREFIX} Waiting", f"{PREFIX} Due", f"{PREFIX} Done", f"{PREFIX} Closed")
    STEPS.clear()
    STEPS.update({DUE_STATE: "Due soon", WAITING: "Bought again", CLOSED: "Close"})


use_prefix(PREFIX)


def field() -> str:
    """The app's field on Item: its id first."""
    return f"{APP_ID}_days"


def num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def phone_of(v) -> str:
    """The first number a phone field holds, at most 20 characters; fewer than six digits is no number."""
    m = PHONE_CHARS.search(v) if isinstance(v, str) else None
    s = m.group(0).strip()[:20].strip() if m else ""
    return s if sum(c.isdigit() for c in s) >= 6 else ""


def email_of(v) -> str:
    s = v.strip() if isinstance(v, str) else ""
    return s if len(s) <= 140 and EMAIL.fullmatch(s) else ""


def day_of(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def at_of(date, time) -> str:
    """A sale's moment as 'YYYY-MM-DD HH:MM:SS' (the site sends a time as '9:05:22' or '09:05:22.123456')."""
    t = str(time or "0:00:00").split(".")[0]
    parts = (t.split(":") + ["0", "0"])[:3]
    try:
        hh, mm, ss = (int(p) for p in parts)
    except ValueError:
        hh = mm = ss = 0
    return f"{str(date)[:10]} {hh:02d}:{mm:02d}:{ss:02d}"


def days_of(items: list, variants: list) -> dict:
    """{item: days one unit lasts}: the items marked, and each variant of a marked template that leaves it blank."""
    f = field()
    out = {r["name"]: num(r.get(f)) for r in items if r.get("name") and num(r.get(f)) > 0}
    for v in variants:
        own, parent = num(v.get(f)), v.get("variant_of")
        if v.get("name") and (own > 0 or parent in out):
            out[v["name"]] = own if own > 0 else out[parent]
    return out


def due_on(at: str, units: float, days: float) -> str:
    """The sale's date + units x days, as 'YYYY-MM-DD', to the nearest day: a half day counts as a whole one (5 tablets
    taken twice a day last 2.5 days: due in 3)."""
    start = day_of(at) or datetime.date.today()
    return (start + datetime.timedelta(days=max(0, math.floor(round(units * days, 6) + 0.5)))).isoformat()


def newest_sales(rows: list, walk_ins: set, days: dict) -> dict:
    """{(customer, item): the newest sale}: {sale, at, store, units}. A sale's lines of one item add up (in the stock
    unit); a walk-in's sale, a sale with no customer and an item not followed are left out."""
    by_sale: dict = {}
    for r in rows:
        cust, item = r.get("customer"), r.get("item_code")
        if not cust or cust in walk_ins or item not in days or not r.get("name"):
            continue
        k = (cust, item, r["name"])
        s = by_sale.setdefault(k, {"sale": r["name"], "at": at_of(r.get("posting_date"), r.get("posting_time")),
                                   "store": r.get("warehouse") or r.get("set_warehouse") or "", "units": 0.0})
        s["units"] = round(s["units"] + num(r.get("stock_qty")), 6)
    out: dict = {}
    for (cust, item, _), s in by_sale.items():
        if s["units"] <= 0:
            continue
        best = out.get((cust, item))
        if best is None or (s["at"], s["sale"]) > (best["at"], best["sale"]):
            out[(cust, item)] = s
    return out


def records_by_key(rows: list) -> dict:
    """{(customer, item): record}: the newest record where two exist (a merge of two customers leaves two)."""
    out: dict = {}
    for r in rows:
        k = (r.get("customer"), r.get("item"))
        if k not in out or str(r.get("bought_at") or "") > str(out[k].get("bought_at") or ""):
            out[k] = r
    return out


def plan_sales(newest: dict, records: dict, days: dict, today: datetime.date) -> tuple[list, list]:
    """(inserts, updates): a new record for a customer and item with none, and a record moved on by a newer sale.
    A sale whose due date went LAPSE_AFTER days ago makes no record; a sale older than the record's, or its own, nothing."""
    inserts, updates = [], []
    for (cust, item), s in sorted(newest.items(), key=lambda kv: (kv[1]["at"], kv[1]["sale"])):
        d = days[item]
        due = due_on(s["at"], s["units"], d)
        body = {"last_sale": s["sale"], "bought_at": s["at"], "store": s["store"], "units": s["units"], "returned": 0,
                "days_per_unit": d, "due_on": due}
        rec = records.get((cust, item))
        if rec is None:
            if day_of(due) + datetime.timedelta(days=LAPSE_AFTER) < today:
                continue
            inserts.append(dict(body, customer=cust, item=item, workflow_state=WAITING))
            continue
        if s["sale"] == rec.get("last_sale") or s["at"] <= str(rec.get("bought_at") or ""):
            continue
        change = dict(body, reminder="", closed_why="")
        if rec.get("workflow_state") != WAITING:
            change["workflow_state"] = WAITING
        updates.append((rec["name"], change))
    return inserts, updates


def plan_returns(records: list, returns: list) -> list:
    """[(name, change)]: each record's units returned against its last sale (all the returns of that sale, read
    afresh, so a return read twice is counted once); every unit back closes it (Returned), else its date moves in."""
    back: dict = {}
    for r in returns:
        k = (r.get("return_against"), r.get("item_code"))
        back[k] = round(back.get(k, 0.0) - num(r.get("stock_qty")), 6)    # a return's quantities are negative
    out = []
    for rec in records:
        returned = max(0.0, back.get((rec.get("last_sale"), rec.get("item")), 0.0))
        if round(num(rec.get("returned")), 6) == returned:
            continue
        left = round(num(rec.get("units")) - returned, 6)
        change = {"returned": returned}
        if left <= 0:
            if rec.get("workflow_state") != CLOSED:
                change.update(workflow_state=CLOSED, closed_why=RETURNED)
        else:
            change["due_on"] = due_on(str(rec.get("bought_at") or ""), left, num(rec.get("days_per_unit")))
        out.append((rec["name"], change))
    return out


def plan_changed(records: list, replaced: set, last: dict) -> list:
    """[(name, change)]: a record still on an order that a later one replaced closes (Order changed): the new order does not
    hold its item, or its sale would have moved the record on. One whose newer sale is read but not written yet waits."""
    return [(r["name"], {"workflow_state": CLOSED, "closed_why": CHANGED}) for r in records
            if r.get("last_sale") in replaced and r.get("workflow_state") != CLOSED and not r.get("closed_why")
            and (last.get((r.get("customer"), r.get("item"))) or {}).get("at", "") <= str(r.get("bought_at") or "")]


def plan_walk_ins(records: list, walk_ins: set) -> list:
    """[(name, change)]: a store's walk-in customer's record closes (Walk-in customer); one on a reminder stays as it is."""
    return [(r["name"], {"workflow_state": CLOSED, "closed_why": WALK_IN}) for r in records
            if r.get("customer") in walk_ins and r.get("workflow_state") != CLOSED and not r.get("closed_why")
            and not r.get("reminder")]


def plan_lasts(records: list, days: dict, today: datetime.date) -> list:
    """[(name, change)]: the item's *Lasts* was changed after the sale (a mistype put right): a Waiting record, or a Due
    one on no reminder yet, is dated again from its own sale and the units left. One no longer due soon goes back to
    Waiting. A record already on a reminder, Done or Closed never changes. The Due ones first: those are on a list now."""
    out = []
    soon = today + datetime.timedelta(days=REMIND_BEFORE)
    for r in sorted(records, key=lambda r: r.get("workflow_state") != DUE_STATE):
        d, left = days.get(r.get("item")), round(num(r.get("units")) - num(r.get("returned")), 6)
        if not d or same_days(d, r.get("days_per_unit")) or left <= 0 or r.get("reminder") \
                or r.get("workflow_state") not in (WAITING, DUE_STATE):
            continue
        change = {"days_per_unit": d, "due_on": due_on(str(r.get("bought_at") or ""), left, d)}
        if r["workflow_state"] == DUE_STATE and day_of(change["due_on"]) > soon:
            change["workflow_state"] = WAITING
        out.append((r["name"], change))
    return out


def same_days(a, b) -> bool:
    return round(num(a), 6) == round(num(b), 6)


def plan_dates(waiting: list, overdue: list, today: datetime.date) -> list:
    """[(name, change)]: a Waiting record due within REMIND_BEFORE days turns Due (never on the day it was bought);
    a record LAPSE_AFTER days past its date closes (Lapsed): Due, Done or at a step the retailer added, but not one the
    retailer moved on after it was closed (it keeps why it closed)."""
    out = []
    soon = today + datetime.timedelta(days=REMIND_BEFORE)
    for r in waiting:
        due, bought = day_of(r.get("due_on")), day_of(r.get("bought_at"))
        if r.get("workflow_state") == WAITING and due and due <= soon and bought and bought < today:
            out.append((r["name"], {"workflow_state": DUE_STATE}))
    for r in overdue:
        due = day_of(r.get("due_on"))
        ours = r.get("workflow_state") in (DUE_STATE, DONE)
        if (ours or not r.get("closed_why")) and due and due + datetime.timedelta(days=LAPSE_AFTER) < today:
            out.append((r["name"], {"workflow_state": CLOSED, "closed_why": LAPSED}))
    return out


def in_hours(hour: int) -> bool:
    return REMIND_FROM <= hour < REMIND_UNTIL


# S69's rule (samples/s69_consent/ask.py ``answer``, kit main 2026-12-16), copied so a partner's copy of this sample runs on
# its own: a defect here is a defect there
def answer(purpose: dict | None, consents: list[dict]) -> tuple[bool, str]:
    """The answer and its reason from what the two reads returned (``consents`` newest first)."""
    if purpose is None:
        return False, "no such purpose"
    if str(purpose.get("needs_no_consent")) == "1":
        return True, "needs no consent"
    if not consents:
        return False, "no record"
    if consents[0].get("status") == "Given":
        return True, "given"
    return False, "withdrawn"


def consent_of(purpose: dict | None, consents: list) -> dict:
    """{(customer, channel): yes} from the purpose and the customers' consents for it (newest first, as read)."""
    newest: dict = {}
    for c in consents:
        newest.setdefault((c.get("customer"), c.get("channel")), []).append(c)
    if purpose is not None and str(purpose.get("needs_no_consent")) == "1":
        return {"*": True}
    return {k: answer(purpose, rows)[0] for k, rows in newest.items()}


def said_no(consents: list) -> dict:
    """{customer: the channels their newest consent withdraws, the call first} (``consents`` newest first, as read)."""
    newest: dict = {}
    for c in consents:
        newest.setdefault((c.get("customer"), c.get("channel")), c.get("status"))
    out: dict = {}
    for ch in ASKED:
        for (cust, channel), status in newest.items():
            if channel == ch and status == "Withdrawn":
                out.setdefault(cust, []).append(ch)
    return {cust: ", ".join(chs) for cust, chs in out.items()}


def plan_reminders(due: list, reminded_today: set, customers: dict, allowed: dict, today: datetime.date):
    """([(customer, reminder body, [due record names])], counts): one reminder per customer with a Due record not yet
    on one and not past its date, and no reminder today, on the channels the customer allows and has an address for."""
    by_cust: dict = {}
    for r in due:
        d = day_of(r.get("due_on"))
        if r.get("workflow_state") == DUE_STATE and not r.get("reminder") and d and d >= today and r.get("customer"):
            by_cust.setdefault(r["customer"], []).append(r)
    out, counts = [], {"reminders": 0, "already_today": 0, "no_consent": 0, "no_address": 0, "disabled": 0}
    everyone = allowed.get("*", False)
    for cust in sorted(by_cust):
        if cust in reminded_today:
            counts["already_today"] += 1
            continue
        c = customers.get(cust)
        if not c or str(c.get("disabled")) == "1":
            counts["disabled"] += 1
            continue
        mobile = phone_of(c.get("custom_phone_no")) or phone_of(c.get("mobile_no"))
        email = email_of(c.get("custom_email")) or email_of(c.get("email_id"))
        agreed = [ch for ch in CHANNELS if everyone or allowed.get((cust, ch))]
        if not agreed:
            counts["no_consent"] += 1
            continue
        reach = [ch for ch in agreed if (email if ch == "Email" else mobile)]
        if not reach:
            counts["no_address"] += 1
            continue
        recs = sorted(by_cust[cust], key=lambda r: (str(r.get("bought_at") or ""), r["name"]))
        body = {"customer": cust, "store": recs[-1].get("store") or "", "date": today.isoformat(),
                "mobile": mobile if ("SMS" in reach or "WhatsApp" in reach) else "",
                "email": email if "Email" in reach else "", "channels": ", ".join(reach)}
        out.append((cust, body, [r["name"] for r in recs]))
        counts["reminders"] += 1
    return out, counts


def writes(change: dict, marked=None) -> list:
    """A planned change as the writes that make it: a state change is two, the mark its step's condition reads, then the
    step with every other change, clearing the mark; any other change is one, clearing a mark a lost answer left behind
    (``marked``: the mark the record was read with)."""
    state = change.get("workflow_state")
    if state:
        return [{MARK: STEPS[state]}, dict(change, **{MARK: None})]
    return [dict(change, **{MARK: None})] if marked else [change]
