"""S79 — *Customer segments*: the pure core (no network), shared by the service and its tests.

For each named customer who buys at the iVendNext POS (never a store's walk-in customer) the app keeps one *Customer
activity*: the customer group, the home store (the store with most visits in the last 365 days), the last visit, and
visits and net spend in the last 90 and 365 days. The service works it out once a night from the till's sales. From the
loyalty records it adds whether the customer is a loyalty member, their level and the day their next points expire; a
member who never bought at a till has an activity too.

A *Customer segment* is a rule over that activity, from a closed list of conditions (``filters_of``): last visit between
two numbers of days ago; visits in 90 or 365 days, at least and at most; net spend in 90 or 365 days, at least and at
most; home stores; customer groups; loyalty member, loyalty levels and points expiring in the next days; and, where the
Consent app is installed, consent given for a purpose and channel.
No personal attribute (a birth date, a gender) can be chosen. The segment moves by the app's workflow:

  Draft     being written: the manager presses Count to see how many customers fit; it has no members.
  Active    the hourly pass keeps its *Segment member* records: one per customer who fits.
  Paused    its members are kept as they are (a list that no longer changes), but for a customer without the consent
            it asks for: they leave at the night's pass. A step the retailer adds is kept the same way.

Back to draft takes the members away, so the segment can be deleted. The site filters its own activity rows, so a
segment's members and its Count are each one filtered read.

*What they buy* adds up, on a press, what a segment's customers bought at the tills of a store or a group of stores, by
item group: the last 365 days beside one month of last year (``spent``).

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

NEVER = "9999-12-31"             # the expiry day of points that never expire
LOYALTY_FIELDS = ["loyalty_member", "loyalty_level", "points_expire_on"]        # on the activity, of a site updated to 0.4.0
ACTIVITY_FIELDS = ["name", "customer", "customer_group", "home_store", "last_visit", "visits_90", "visits_365",
                   "spend_90", "spend_365"]
MEMBER_FIELDS = ["name", "segment", "customer", "modified"]
HELD_FIELDS = ["name", "consent_purpose", "consent_channel", "size_now", "still_to_come", "note"]
CUSTOMER_FIELDS = ["name", "customer_group", "disabled", "modified"]
MEMBER_OF = ["custom_loyalty_member", "custom_loyaltyprogram", "custom_current_level"]      # and these, on a site updated to 0.4.0
# one grouped read per period (kit recipes/bulk_reads.md): never an alias that is one of the database's own words
SALE_FIELDS = ["customer", "pos_profile", "count(name) as sale_count", "sum(base_net_total) as net_total",
               "max(posting_date) as last_day"]
ORDER_FIELDS = ["name", "customer", "pos_profile", "posting_date", "base_net_total"]
CANCEL_FIELDS = ["return_against", "customer", "posting_date", "base_net_total"]
SEEN_FIELDS = ["name", "customer", "posting_date"]
RETURN_FIELDS = ["customer", "sum(base_net_total) as net_total"]
LINE = "`tabPOS Invoice Item`"
BOUGHT_FIELDS = ["items.item_group as item_group", f"sum({LINE}.base_net_amount) as net_total"]
MONTHS = ("This month", "Next month")       # the month *What they buy* sets beside the year: the same one, last year
GROUPS_SHOWN = 99                # the item groups shown one by one; what is left is added up in one line

PREFIX = "PP SEG"
ACTIVITY = SEGMENT = MEMBER = SETTINGS = BOUGHT = MANAGER = INTEGRATION = ""
DRAFT = ACTIVE = PAUSED = ""


def use_prefix(prefix: str) -> None:
    """Every name from the app's prefix: PP SEG (the kit's sample) or IVENDNEXT SEG (the App library's app)."""
    global PREFIX, ACTIVITY, SEGMENT, MEMBER, SETTINGS, BOUGHT, MANAGER, INTEGRATION, DRAFT, ACTIVE, PAUSED
    PREFIX = prefix.strip().upper()
    ACTIVITY, SEGMENT, MEMBER, SETTINGS, BOUGHT = (f"{PREFIX} Activity", f"{PREFIX} Segment", f"{PREFIX} Member",
                                                   f"{PREFIX} Settings", f"{PREFIX} Bought")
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


# ---- the loyalty records: a member, a level, the next points to expire ----------------------------------------------

def grace_of(program: dict) -> int:
    """The days past its expiry day a point still counts at the till: the program's grace, where it allows one."""
    return max(0, whole(program.get("grace_period_allowed_for_points_expiry_date_override"))) if tick(
        program.get("points_expiry_override_allowed")) else 0


def next_to_expire(lots: list) -> str | None:
    """The first day a member has fewer points left than now, from (expiry day, points added up) of the points that still
    count; None where that never comes. The till's own sum: points spent are a row below zero with an expiry day of its
    own, so a day on which as many spent points go as earned ones takes nothing. Nothing held, nothing to lose."""
    if sum(num(p) for _, p in lots) < 0.005:
        return None
    gone = 0.0
    for day, points in sorted((str(d)[:10], num(p)) for d, p in lots):
        gone += points
        if gone > 0.005:
            return day if day < NEVER else None
    return None


def level_by_points(points, levels: list) -> str | None:
    """The level the till gives a member with so many points: the highest of the program's whose start they reach."""
    reached = [r for r in levels if num(r.get("minimum_value_to_attain_this_level")) <= max(num(points), 0.0)]
    return max(reached, key=lambda r: num(r.get("minimum_value_to_attain_this_level")))["name"] if reached else None


def last_day(expires: str | None, grace: int) -> str | None:
    """The last day the till takes points that expire on ``expires``."""
    day = day_of(expires)
    return (day + datetime.timedelta(days=grace)).isoformat() if day else None


def _same(k: str, old, new) -> bool:
    if k.startswith(("visits_", "spend_")):
        return round(num(old), 2) == round(num(new), 2)
    if k == "loyalty_member":
        return tick(old) == tick(new)
    return (str(old or "")[:10] if k in ("last_visit", "points_expire_on") else (old or "")) == (new or "")


def plan_activity(worked: dict, existing: list, customers: dict, today: datetime.date,
                  older: dict | None = None, loyal: dict | None = None) -> tuple[list, list, list, set]:
    """(inserts, updates, deletes, kept): a row for each customer worked out with none; only the changed fields of a
    row that has one; the rows of a customer disabled (the till's erase), gone or left out of ``customers`` (a store's
    walk-in customer), and a second row of one customer (a merge moves one customer's rows onto another's); ``kept``
    the customers left with a row. A customer with no sale in the year keeps their row, their last visit and home
    store, with their counts at 0; ``older`` (``seen_again``) puts that last visit right, or takes the row away.
    ``loyal`` ({member: their level and the day their next points expire}; None where the loyalty records were not read)
    fills the loyalty fields, and gives a member who never bought at a till a row with no last visit."""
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
    for c in sorted(set(worked) | set(rows) | set(loyal or {})):
        cust = customers.get(c)
        member = c in loyal if loyal is not None else tick((rows.get(c) or {}).get("loyalty_member"))
        no_visit = (older or {}).get(c, "") is None or (c not in worked and not (rows.get(c) or {}).get("last_visit", "-"))
        if cust is None or tick(cust.get("disabled")) or (no_visit and not member):
            if c in rows:
                deletes.append(rows[c]["name"])
            continue
        kept.add(c)
        old = rows.get(c)
        new = dict(worked.get(c) or zero, customer_group=cust.get("customer_group") or None)
        if c in (older or {}):
            new.update({"last_visit": older[c]} if older[c] else {"last_visit": None, "home_store": None})
        if loyal is not None:
            new.update(loyal.get(c) or dict.fromkeys(LOYALTY_FIELDS, None), loyalty_member=int(c in loyal))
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


def updated(settings: dict) -> bool:
    """Whether the site has 0.4.0: a tick box answers 0 or 1 on it, and is not there before the update."""
    return (settings or {}).get("loyalty_read") is not None


def night_due(settings: dict, clock: datetime.datetime) -> bool:
    """The night's work runs once a day from WORK_HOUR on the site's clock, at once on a site never worked out or one just
    updated, whose loyalty records were never read, and again at the next pass while a night's work is unfinished (it is
    marked done only when nothing is left)."""
    done = day_of((settings or {}).get("worked_out_on"))
    if updated(settings) and not tick(settings["loyalty_read"]) and not settings.get("loyalty_note"):
        return True
    return done is None or (done < clock.date() and clock.hour >= WORK_HOUR)


# ---- a segment ------------------------------------------------------------------------------------------------------

def names_in(seg: dict, table: str, field: str) -> list:
    """The records a segment's table names, each once."""
    return sorted({r.get(field) for r in seg.get(table) or [] if isinstance(r, dict) and r.get(field)})


def asks_loyalty(seg: dict) -> bool:
    """Whether a segment has one of the three loyalty conditions."""
    return bool(tick(seg.get("loyalty_member")) or tick(seg.get("by_points_expiring")) or names_in(seg, "loyalty_levels", "loyalty_level"))


def filters_of(seg: dict, today: datetime.date) -> list:
    """The segment's conditions as filters on *Customer activity* (the record API's list filters). A figure 'at most'
    left at 0 sets no upper limit. A member who never bought at a till fits only a segment with a loyalty condition, and
    never one by last visit."""
    out = [] if asks_loyalty(seg) and not tick(seg.get("by_last_visit")) else [["last_visit", "is", "set"]]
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
    if tick(seg.get("loyalty_member")):
        out.append(["loyalty_member", "=", 1])
    if tick(seg.get("by_points_expiring")):
        end = today + datetime.timedelta(days=max(0, whole(seg.get("points_expire_days"))))
        out += [["points_expire_on", ">=", today.isoformat()], ["points_expire_on", "<=", end.isoformat()]]
    for table, field, of in (("home_stores", "store", "home_store"), ("customer_groups", "customer_group", "customer_group"),
                             ("loyalty_levels", "loyalty_level", "loyalty_level")):
        if names_in(seg, table, field):
            out.append([of, "in", names_in(seg, table, field)])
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


# ---- What they buy ---------------------------------------------------------------------------------------------------

def month_asked(choice: str, today: datetime.date) -> datetime.date:
    """The first day of the month to set beside the year: this month or the next one, a year ago."""
    n = today.year * 12 + today.month - 1 + (choice == MONTHS[1]) - 12
    return datetime.date(n // 12, n % 12 + 1, 1)


def month_end(first: datetime.date) -> datetime.date:
    return (first + datetime.timedelta(days=31)).replace(day=1) - datetime.timedelta(days=1)


def month_name(first: datetime.date) -> str:
    return first.strftime("%B %Y")


def tills_under(store: str, stores: list, tills: list) -> tuple[list, bool]:
    """(the tills of a store or of every store under a group, whether that is every till there is). The store tree's own
    left and right numbers say what is under what."""
    tree = {w["name"]: (whole(w.get("lft")), whole(w.get("rgt"))) for w in stores if w.get("name")}
    if store not in tree:
        return [], False
    lo, hi = tree[store]
    mine = sorted(t["name"] for t in tills if t.get("name") and t.get("warehouse") in tree
                  and (t["warehouse"] == store or lo <= tree[t["warehouse"]][0] and tree[t["warehouse"]][1] <= hi))
    return mine, len(mine) == sum(1 for t in tills if t.get("name"))


def add_up(tally: dict, rows: list, at: int) -> None:
    """Adds a read's rows (item group, net total) to {item group: [the year, the month]}."""
    for r in rows:
        tally.setdefault(r.get("item_group") or "No item group", [0.0, 0.0])[at] += num(r.get("net_total"))


def spent(tally: dict) -> tuple[list, float, float]:
    """(the lines, the largest year first; the year's total; the month's). A group that came to nothing in both is left out,
    and past GROUPS_SHOWN the others are one line, so the lines always add up to the totals."""
    got = sorted(((g, round(y, 2), round(m, 2)) for g, (y, m) in tally.items() if round(y, 2) or round(m, 2)), key=lambda x: (-x[1], -x[2], x[0]))
    year, month = round(sum(x[1] for x in got), 2), round(sum(x[2] for x in got), 2)
    if len(got) > GROUPS_SHOWN + 1:
        rest = got[GROUPS_SHOWN:]
        got = got[:GROUPS_SHOWN] + [(f"{len(rest)} more item groups", round(sum(x[1] for x in rest), 2), round(sum(x[2] for x in rest), 2))]
    return [{"item_group": g, "spent_year": y, "share_pct": round(100 * y / year, 1) if year > 0 else 0, "spent_month": m} for g, y, m in got], year, month


def bought_words(doc: dict) -> str:
    """The answer to *What they buy*, once it is worked out: the first two groups of each period."""
    def first(key):
        top = sorted((r for r in doc["lines"] if num(r[key]) > 0), key=lambda r: -num(r[key]))[:2]
        return " and ".join(r["item_group"] for r in top)
    words = f"In the last 365 days most on {first('spent_year')}." if first("spent_year") else "Nothing bought there in the last 365 days."
    return words + (f" In {doc['month_shown']} most on {first('spent_month')}." if first("spent_month") else f" Nothing in {doc['month_shown']}.")


# ---- the presses -----------------------------------------------------------------------------------------------------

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


def asked_of_press(body: dict) -> tuple[str, str]:
    """(the store or group of stores, the month) typed in the dialog of *What they buy*, or ``ValueError``."""
    got = body["context"].get("inputs")
    store, month = (got.get("store"), got.get("month")) if isinstance(got, dict) else (None, None)
    if not isinstance(store, str) or not store or month not in (None, *MONTHS):
        raise ValueError("no store")
    return store, month or MONTHS[0]


def message(body: str, level: str = "success", title: str = "Customer segments") -> dict:
    """The answer in the extension point's closed vocabulary (title at most 60, body at most 280)."""
    return {"message": {"title": title[:60], "body": body if len(body) <= 280 else body[:279] + "…", "level": level}}


def reversed_bounds(seg: dict) -> list:
    """The ticked conditions whose 'at most' is set below their 'at least': such a rule fits nobody."""
    pairs = (("by_last_visit", "last_visit_min_days", "last_visit_max_days", "last visit"),
             ("by_visits", "visits_min", "visits_max", "visits"), ("by_spend", "spend_min", "spend_max", "net spend"))
    return [w for t, lo, hi, w in pairs if tick(seg.get(t)) and 0 < num(seg.get(hi)) < num(seg.get(lo))]


def count_words(name: str, n: int, seg: dict, worked_out_on, loyalty: str = "") -> str:
    """Count's answer: how many customers fit now, as of which night, and what it leaves out. ``loyalty``: why a loyalty
    condition has nothing to read yet."""
    words = f"{n:,} customer fits {name} now." if n == 1 else f"{n:,} customers fit {name} now."
    if worked_out_on:
        words += f" Figures as of {str(worked_out_on)[:10]}."
    for w in reversed_bounds(seg):
        words += f" Check {w}: its 'at most' is below its 'at least'."
    if (seg.get("consent_purpose") or "").strip():
        words += " Before consent: once Active, its members are only those who gave it."
    if not worked_out_on:
        words += " Customers' activity is still being worked out for the first time: press again in an hour."
    elif loyalty:
        words += f" {loyalty}"
    return words
