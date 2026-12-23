"""S79 — *Customer segments*: the pure core (no network), shared by the service and its tests.

For each named customer who buys at the iVendNext POS (never a store's walk-in customer) the app keeps one *Customer
activity*: the customer group, the home store (the store with most visits in the last 365 days), the last visit, and
visits and net spend in the last 90 and 365 days. The service works it out once a night from the till's sales.

A *Customer segment* is a rule over that activity, from a closed list of conditions (``filters_of``): last visit between
two numbers of days ago; visits in 90 or 365 days, at least and at most; net spend in 90 or 365 days, at least and at
most; home stores; customer groups; and, where the Consent app is installed, consent given for a purpose and channel.
No personal attribute (a birth date, a gender) can be chosen. The segment moves by the app's workflow:

  Draft     being written: the manager presses Count to see how many customers fit; it has no members.
  Active    the hourly pass keeps its *Segment member* records: one per customer who fits.
  Paused    its members are kept as they are (a list that no longer changes), but for a customer without the consent
            it asks for: they leave at the night's pass. A step the retailer adds is kept the same way.

Back to draft takes the members away, so the segment can be deleted. The site filters its own activity rows, so a
segment's members and its Count are each one filtered read.

The names follow the app's prefix (``use_prefix``): the kit's sample is ``PP SEG``; the App library's app is
``IVENDNEXT SEG``.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import time

WINDOWS = (90, 365)              # the periods visits and spend are counted over, in days
WORK_HOUR = 2                    # the night's work starts at this hour on the site's clock
SALE_MODES = ["Sale", "Order"]   # as the engine counts a sale; a quote, a delivery or a return is not a visit
PREVIOUS = "custom_pos_recall_reference"    # on an order: the order it replaces (a change books a new one, and both stay)
SKEW_S = 300                     # a press stamped further than this from our clock is refused (a replay window)
CONSENT_CHANNELS = ("Email", "SMS", "WhatsApp", "Phone call", "Post", "App notification", "Data sharing")  # S69's

ACTIVITY_FIELDS = ["name", "customer", "customer_group", "home_store", "last_visit", "visits_90", "visits_365",
                   "spend_90", "spend_365"]
MEMBER_FIELDS = ["name", "segment", "customer", "modified"]
HELD_FIELDS = ["name", "consent_purpose", "consent_channel", "size_now", "still_to_come", "note"]
CUSTOMER_FIELDS = ["name", "customer_group", "disabled", "modified"]
# one grouped read per period (kit recipes/bulk_reads.md): never an alias that is one of the database's own words
SALE_FIELDS = ["customer", "pos_profile", "count(name) as sale_count", "sum(base_net_total) as net_total",
               "max(posting_date) as last_day"]
ORDER_FIELDS = ["name", "customer", "pos_profile", "posting_date", "base_net_total"]
CANCEL_FIELDS = ["return_against", "customer", "posting_date", "base_net_total"]
SEEN_FIELDS = ["name", "customer", "posting_date"]
RETURN_FIELDS = ["customer", "sum(base_net_total) as net_total"]

PREFIX = "PP SEG"
ACTIVITY = SEGMENT = MEMBER = SETTINGS = MANAGER = INTEGRATION = ""
DRAFT = ACTIVE = PAUSED = ""


def use_prefix(prefix: str) -> None:
    """Every name from the app's prefix: PP SEG (the kit's sample) or IVENDNEXT SEG (the App library's app)."""
    global PREFIX, ACTIVITY, SEGMENT, MEMBER, SETTINGS, MANAGER, INTEGRATION, DRAFT, ACTIVE, PAUSED
    PREFIX = prefix.strip().upper()
    ACTIVITY, SEGMENT, MEMBER, SETTINGS = (f"{PREFIX} Activity", f"{PREFIX} Segment", f"{PREFIX} Member",
                                           f"{PREFIX} Settings")
    MANAGER, INTEGRATION = f"{PREFIX} Manager", f"{PREFIX} Integration"
    DRAFT, ACTIVE, PAUSED = f"{PREFIX} Draft", f"{PREFIX} Active", f"{PREFIX} Paused"


use_prefix(PREFIX)


def num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def whole(v) -> int:
    return int(num(v))


def tick(v) -> bool:
    return str(v) in ("1", "True", "true")


def day_of(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def period_of(v) -> int:
    """A segment's period ('90 days' or '365 days') in days; anything else is the year."""
    n = whole(str(v or "").split(" ")[0]) if str(v or "").split(" ")[0].isdigit() else 0
    return n if n in WINDOWS else 365


# ---- the night's work: one activity per customer -------------------------------------------------------------------

def cancelled(orders: list, cancels: list) -> list:
    """The orders cancelled whole. The till books a cancel as a return in the mode *Order* that names the order, and the
    order stays submitted. One cancelled in part (the rest was handed over) is still a visit, at what is left of it."""
    back: dict = {}
    for r in cancels:
        back[r.get("return_against")] = back.get(r.get("return_against"), 0.0) + num(r.get("base_net_total"))
    return [o for o in orders if o.get("name") in back and abs(num(o.get("base_net_total")) + back[o["name"]]) < 0.015]


def taken_off(orders: list, since: str) -> list:
    """The orders that are no visit, as rows of ``activity``'s sales that take them off again: those a later one replaced
    (the till books a changed order as a new one and both stay submitted: one purchase, at its last value, on the day
    of the change) and those cancelled whole."""
    return [{"customer": r.get("customer"), "pos_profile": r.get("pos_profile"), "sale_count": -1,
             "net_total": -num(r.get("base_net_total"))} for r in orders if str(r.get("posting_date") or "")[:10] > since]


def cancels_off(cancels: list, gone: set, since: str) -> list:
    """The cancels of the orders ``gone``, as rows of ``activity``'s returns that take them off again with their order."""
    return [{"customer": r.get("customer"), "net_total": -num(r.get("base_net_total"))} for r in cancels
            if r.get("return_against") in gone and str(r.get("posting_date") or "")[:10] > since]


def in_doubt(worked: dict, orders: list) -> set:
    """The customers whose last visit, as the grouped reads gave it, is the day of an order cancelled whole."""
    return {o["customer"] for o in orders if (worked.get(o.get("customer")) or {}).get("last_visit")
            == str(o.get("posting_date") or "")[:10]}


def seen_again(worked: dict, asked: set, sales: list, gone: set, since: str) -> dict:
    """Puts right the last visit of the customers ``asked`` from every sale of theirs, without the orders ``gone``.
    Answers {customer: the day} for those with no visit since ``since``, taken out of ``worked``: the day of an older
    sale, or None for a customer whose cancelled order is all there is."""
    last: dict = {}
    for r in sales:
        if r.get("name") not in gone:
            last[r.get("customer")] = max(last.get(r.get("customer"), ""), str(r.get("posting_date") or "")[:10])
    older = {}
    for c in asked:
        if last.get(c, "") > since:
            worked[c]["last_visit"] = last[c]
        else:
            older[c] = last.get(c)
            worked.pop(c)
    return older


def activity(sales: dict, returns: dict, store_of: dict) -> dict:
    """{customer: the worked-out fields} from the grouped reads: ``sales[days]`` rows of (customer, pos_profile,
    sale_count, net_total, last_day) and ``returns[days]`` rows of (customer, net_total), for each period. A return's
    net total is negative, so it comes off the spend; it is not a visit. The home store is the store whose tills the
    customer visited most in the year (the latest visit, then the name, decides a tie)."""
    out: dict = {}
    year = max(WINDOWS)
    for days in WINDOWS:
        for r in sales.get(days) or []:
            c = r.get("customer")
            if not c:
                continue
            a = out.setdefault(c, {"last_visit": None, "stores": {}, **{f"visits_{d}": 0 for d in WINDOWS},
                                   **{f"spend_{d}": 0.0 for d in WINDOWS}})
            a[f"visits_{days}"] += whole(r.get("sale_count"))
            a[f"spend_{days}"] += num(r.get("net_total"))
            if days == year:
                last = str(r.get("last_day") or "")[:10]
                a["last_visit"] = max(a["last_visit"] or "", last) or None
                store = store_of.get(r.get("pos_profile")) or ""
                if store:
                    n, seen = a["stores"].get(store, (0, ""))
                    a["stores"][store] = (n + whole(r.get("sale_count")), max(seen, last))
    for days in WINDOWS:                            # after every period's sales: a return is no visit of its own
        for r in returns.get(days) or []:
            c = r.get("customer")
            if c in out:
                out[c][f"spend_{days}"] += num(r.get("net_total"))
    for a in out.values():
        stores = {s: v for s, v in a.pop("stores").items() if v[0] > 0}     # not a store whose only order was taken off
        a["home_store"] = max(stores, key=lambda s: (stores[s][0], stores[s][1], s)) if stores else None
        for d in WINDOWS:
            a[f"spend_{d}"] = round(a[f"spend_{d}"], 2)
    return out


def _same(k: str, old, new) -> bool:
    if k.startswith(("visits_", "spend_")):
        return round(num(old), 2) == round(num(new), 2)
    return (str(old or "")[:10] if k == "last_visit" else (old or "")) == (new or "")


def plan_activity(worked: dict, existing: list, customers: dict, today: datetime.date,
                  older: dict | None = None) -> tuple[list, list, list, set]:
    """(inserts, updates, deletes, kept): a row for each customer worked out with none; only the changed fields of a
    row that has one; the rows of a customer disabled (the till's erase), gone or left out of ``customers`` (a store's
    walk-in customer), and a second row of one customer (a merge moves one customer's rows onto another's); ``kept``
    the customers left with a row. A customer with no sale in the year keeps their row, their last visit and home
    store, with their counts at 0; ``older`` (``seen_again``) puts that last visit right, or takes the row away."""
    rows: dict = {}
    deletes = []
    for r in sorted(existing, key=lambda r: str(r.get("name") or "")):
        c = r.get("customer")
        if not c or c in rows:
            deletes.append(r["name"])
        else:
            rows[c] = r
    inserts, updates, kept = [], [], set()
    zero = {**{f"visits_{d}": 0 for d in WINDOWS}, **{f"spend_{d}": 0.0 for d in WINDOWS}}
    for c in sorted(set(worked) | set(rows)):
        cust = customers.get(c)
        if cust is None or tick(cust.get("disabled")) or (older or {}).get(c, "") is None:
            if c in rows:
                deletes.append(rows[c]["name"])
            continue
        kept.add(c)
        old = rows.get(c)
        new = dict(worked.get(c) or zero, customer_group=cust.get("customer_group") or None)
        if c in (older or {}):
            new["last_visit"] = older[c]
        if old is None:
            inserts.append(dict(new, customer=c, worked_out_on=today.isoformat()))
            continue
        change = {k: v for k, v in new.items() if not _same(k, old.get(k), v)}
        if change:
            updates.append((old["name"], dict(change, worked_out_on=today.isoformat())))
    return inserts, updates, deletes, kept


def plan_refresh(members: list, customers: dict, kept: set) -> tuple[list, list]:
    """(deletes, saves): every segment's members, each night. A member whose customer has no activity left (erased,
    gone) is deleted, Paused segments included; so is a second member of one customer in one segment (a merge). A
    member whose customer changed after it was saved is saved again, so the site fetches the new phone and e-mail."""
    seen, deletes, saves = set(), [], []
    for m in sorted(members, key=lambda m: str(m.get("name") or "")):
        c, k = m.get("customer"), (m.get("segment"), m.get("customer"))
        if c not in kept or k in seen:
            deletes.append(m["name"])
            continue
        seen.add(k)
        if str((customers.get(c) or {}).get("modified") or "") > str(m.get("modified") or ""):
            saves.append((m["name"], {"customer": c}))
    return deletes, saves


def plan_withdrawn(members: list, name: str, yes: set | None) -> set:
    """The names of a kept list's members whose customer's consent is not given (``yes`` as ``consented`` answers: None
    for everyone): withdrawn, or never given for the purpose and channel the segment names that night."""
    return set() if yes is None else {m["name"] for m in members
                                      if m.get("segment") == name and m.get("customer") not in yes}


def night_due(settings: dict, clock: datetime.datetime) -> bool:
    """The night's work runs once a day from WORK_HOUR on the site's clock, at once on a site never worked out, and
    again at the next pass while a night's work is unfinished (it is marked done only when nothing is left)."""
    done = day_of((settings or {}).get("worked_out_on"))
    return done is None or (done < clock.date() and clock.hour >= WORK_HOUR)


# ---- a segment ------------------------------------------------------------------------------------------------------

def filters_of(seg: dict, today: datetime.date) -> list:
    """The segment's conditions as filters on *Customer activity* (the record API's list filters). A figure 'at most'
    left at 0 sets no upper limit."""
    out = []
    if tick(seg.get("by_last_visit")):
        lo, hi = whole(seg.get("last_visit_min_days")), whole(seg.get("last_visit_max_days"))
        out.append(["last_visit", "<=", (today - datetime.timedelta(days=max(0, lo))).isoformat()])
        if hi > 0:
            out.append(["last_visit", ">=", (today - datetime.timedelta(days=hi)).isoformat()])
    for what, cast in (("visits", whole), ("spend", num)):
        if tick(seg.get(f"by_{what}")):
            field = f"{what}_{period_of(seg.get(f'{what}_period'))}"
            out.append([field, ">=", cast(seg.get(f"{what}_min"))])
            if cast(seg.get(f"{what}_max")) > 0:
                out.append([field, "<=", cast(seg.get(f"{what}_max"))])
    stores = sorted({r.get("store") for r in seg.get("home_stores") or [] if isinstance(r, dict) and r.get("store")})
    if stores:
        out.append(["home_store", "in", stores])
    groups = sorted({r.get("customer_group") for r in seg.get("customer_groups") or []
                     if isinstance(r, dict) and r.get("customer_group")})
    if groups:
        out.append(["customer_group", "in", groups])
    return out


# S69's consent rule (samples/s69_consent/ask.py ``answer``, kit main 2026-12-16), copied here because a copy made by
# `ivn new` takes only its own folder: a defect here is a defect there; report it on the Partner Programme's board.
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


def consented(purpose: dict | None, consents: list) -> set | None:
    """The customers whose newest consent for the purpose (on the channel read) is Given; None for everyone (a purpose
    that needs no consent). ``consents`` newest first, as read, for the segment's one channel."""
    if purpose is not None and str(purpose.get("needs_no_consent")) == "1":
        return None
    newest: dict = {}
    for c in consents:
        newest.setdefault((c.get("customer"), c.get("channel")), []).append(c)
    return {cust for (cust, _), rows in newest.items() if cust and answer(purpose, rows)[0]}


def plan_members(want: set, have: list) -> tuple[list, list]:
    """(customers to add, member names to delete): the members kept equal to the customers who fit; a second member
    of one customer goes too."""
    seen, drop = set(), []
    for m in sorted(have, key=lambda m: str(m.get("name") or "")):
        c = m.get("customer")
        if c not in want or c in seen:
            drop.append(m["name"])
        else:
            seen.add(c)
    return sorted(want - seen), drop


def segment_change(seg: dict, size: int, still: int, note: str, stamp: str, moved: bool = False) -> dict:
    """What the pass writes on the segment, only when something it shows changed or a member came or went (each save of
    the segment ends a manager's open edit of it). ``stamp`` is the site's own time."""
    new = {"size_now": size, "still_to_come": still, "note": note}
    change = {k: v for k, v in new.items() if (seg.get(k) or (0 if k != "note" else "")) != v}
    return dict(change, refreshed_at=stamp) if change or moved else {}


# ---- the press: Count -----------------------------------------------------------------------------------------------

def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the press is the retailer's, else why not. The signature is base64 HMAC-SHA256 of
    ``<timestamp>.<raw body>`` with the subscription's secret (the installer handed it back once). S74's."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit()) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig.encode()):
        return "the signature does not match"
    return ""


def segment_of_press(body: dict) -> str:
    """The pressed segment's name, or ``ValueError``. One segment a press."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    if len(ctx["records"]) != 1:
        raise ValueError("one segment a press")
    rec = ctx["records"][0]
    if not isinstance(rec, dict) or rec.get("doctype") != SEGMENT or not isinstance(rec.get("name"), str) or not rec["name"]:
        raise ValueError("not a customer segment")
    return rec["name"]


def message(body: str, level: str = "success", title: str = "Customer segments") -> dict:
    """The answer in the extension point's closed vocabulary (title at most 60, body at most 280)."""
    return {"message": {"title": title[:60], "body": body if len(body) <= 280 else body[:279] + "…", "level": level}}


def reversed_bounds(seg: dict) -> list:
    """The ticked conditions whose 'at most' is set below their 'at least': such a rule fits nobody."""
    pairs = (("by_last_visit", "last_visit_min_days", "last_visit_max_days", "last visit"),
             ("by_visits", "visits_min", "visits_max", "visits"), ("by_spend", "spend_min", "spend_max", "net spend"))
    return [w for t, lo, hi, w in pairs if tick(seg.get(t)) and 0 < num(seg.get(hi)) < num(seg.get(lo))]


def count_words(name: str, n: int, seg: dict, worked_out_on) -> str:
    """Count's answer: how many customers fit now, as of which night, and what it leaves out."""
    words = f"{n:,} customer fits {name} now." if n == 1 else f"{n:,} customers fit {name} now."
    if worked_out_on:
        words += f" Figures as of {str(worked_out_on)[:10]}."
    for w in reversed_bounds(seg):
        words += f" Check {w}: its 'at most' is below its 'at least'."
    if (seg.get("consent_purpose") or "").strip():
        words += " Before consent: once Active, its members are only those who gave it."
    if not worked_out_on:
        words += " Customers' activity is still being worked out for the first time: press again in an hour."
    return words
