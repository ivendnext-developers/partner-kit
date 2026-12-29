"""S65 — *Cash office*: the pure core (no framework, no network), shared by the service and its tests.

The retailer's Desk buttons (three since 1.1, five on 1.0) each send one signed POST per press (the Desk action extension point,
``desk_action/1``):

    {"point": "desk_action/1", "context": {"v": 1, "action", "label", "user", "lang",
                                           "records": [{"doctype": "PP COF Safe Day", "name", "fields": {"name"}}],
                                           "inputs": {}, "idempotency_key"}}

``verify`` checks the signature the retailer's site puts on every call; ``record_of`` takes the press's one record;
``safe_lines`` turns a date's till days and closes into the safe's lines; ``work_safe`` adds the day up; ``reviews_of``
makes a variance review for each close with a difference; ``notes_of`` and ``work_banking`` fill and add up the
banking's notes and coins; ``audit_of`` reads the till's spot counts. ⛔ The answer never writes anything: the service
writes the record itself, with its own API key and its own rights, BEFORE it answers.

**Cash limit alerts** (0.5) need no press: a pass every five minutes works out each open till's cash as the till itself does
for its warning, and keeps one row for each time a till is over its level (``drawer_of``, ``limit_state``, ``alert_new``,
``alert_next``).

**The safe's day** for a store and date: *Opening* (the store's last closed safe day's count) plus what came in, less
what went out, read from the store's records dated from that closed day's date to this one's, less what it counted:
  - *Float issued* (out): each till day's cash opening amount, and each *Cash In* whose reason is ticked *Cash to or
    from the safe* (change given out of the safe);
  - *Pick-up* (in): each *Cash Out* on those till days whose reason is ticked;
  - *Till close* (in): each till close submitted, the cash its cashier counted;
  - *Banking* (out): each banking of the store handed over that no safe day has counted out yet, whatever day its
    *Handed over on* names up to this one (``bankings_of``); one that still waits for the crew has a line with no amount;
  - the clerk's own lines (*Petty cash*, *Other in*, *Other out*): kept as typed.
The cash method is the one whose Mode of Payment type is *Cash*. Every other method of the closes is shown in *Method
totals* and never counted in the safe, and so is cash in another currency than the store's (``other_cash``). Amounts are rounded to the cent, half up.

**A shortage kept as owed** (0.6), only for a store that ticked *Keep shortages as owed*: a new review also says what would
be owed, the close's own difference less what the store forgives (``owed_of``), and proposes a name on a day one person
could sell on (``owed_review``). A manager's step keeps it; the service never reads who was named, and moves no review.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import time
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

PREFIX = "PP COF"
FIELD = "pp_cof_"
SAFE = SLINE = MTOT = BANK = BNOTE = AUDIT = ALINE = REV = ALERT = PERSON = ""
S_OPEN = S_CLOSED = B_PREP = B_HANDED = B_CANC = R_OPEN = R_TREAS = R_ACC = ""
FLOAT, PICKUP, CLOSE, BANKING = "Float issued", "Pick-up", "Till close", "Banking"
OWN = ("Petty cash", "Other in", "Other out")          # the clerk's own lines: never replaced by a work-out
OWN_IN = ("Other in",)
WORKED = (FLOAT, PICKUP, CLOSE, BANKING)
ORDER = {k: i for i, k in enumerate(WORKED + OWN)}
SINCE_0_2 = "expenses_over"                # a safe day carrying this field is 0.2's: Close and Hand over are the
#                                        workflow's steps, the till's expenses are read, and the service moves no review
SINCE_0_4 = "lines_worked"               # a safe day carrying this field is 0.4's: its records have the mark below. A
#                                        number field, which the site always sends: it leaves an empty text field out of
#                                        a record it returns, so the mark's own absence says nothing
MARK = "finished_as"                     # 0.4: what a safe day, a banking or a review finished as (Closed, Handed over,
#                                        Cancelled, Accepted). The workflow's own state writes it as the step is taken, a
#                                        step back clears it, and a state the retailer adds leaves it as it is
DAY_DONE, BANK_GONE, BANK_CANC = "Closed", "Handed over", "Cancelled"
REV_ACC, REV_OWED, REV_PAID = "Accepted", "Owed", "Paid"      # 0.6: a review kept as owed carries the mark too
SINCE_0_7 = "waiting"                    # a safe day carrying this field is 0.7's: what is bagged and waits is off its *To bank*
WAITS = "waiting"                        # the row name of a banking's line that waits for the crew: it moves nothing, and tells the
#                                        next safe day that this one's count still held the bag
AGAIN = "again"                          # the row name of a till close counted again, whose cash another safe day has: no amount either
SKEW_S = 300                             # a request stamped further than this from our clock is refused (a replay window)
CENT = Decimal("0.01")
ZERO = Decimal("0")


def use_prefix(prefix: str):
    """Every name under another prefix: *IVENDNEXT COF Safe Day* and ``ivendnext_cof_pickup`` for the library's app."""
    global PREFIX, FIELD, SAFE, SLINE, MTOT, BANK, BNOTE, AUDIT, ALINE, REV, ALERT, PERSON
    global S_OPEN, S_CLOSED, B_PREP, B_HANDED, B_CANC, R_OPEN, R_TREAS, R_ACC
    PREFIX, FIELD = prefix, prefix.lower().replace(" ", "_") + "_"
    SAFE, SLINE, MTOT = f"{prefix} Safe Day", f"{prefix} Safe Line", f"{prefix} Method Total"
    BANK, BNOTE = f"{prefix} Banking", f"{prefix} Banking Note"
    AUDIT, ALINE, REV = f"{prefix} Cash Audit", f"{prefix} Audit Line", f"{prefix} Variance Review"
    ALERT, PERSON = f"{prefix} Cash Limit Alert", f"{prefix} Alert Person"
    S_OPEN, S_CLOSED = f"{prefix} Open", f"{prefix} Closed"
    B_PREP, B_HANDED, B_CANC = f"{prefix} Prepared", f"{prefix} Handed over", f"{prefix} Cancelled"
    R_OPEN, R_TREAS, R_ACC = f"{prefix} To review", f"{prefix} With treasury", f"{prefix} Accepted"


use_prefix(PREFIX)


def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the request is the retailer's site's, else why not. The signature is base64 HMAC-SHA256 of
    ``<timestamp>.<raw body>`` with the subscription's secret (the installer handed it back once)."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit() and len(ts) <= 20) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig.encode()):
        return "the signature does not match"
    return ""


def record_of(body: dict, doctype: str) -> tuple[str, str]:
    """(the pressed record's name, the pressing user), or ``ValueError`` — checked before anything is read or written."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    recs = [r for r in ctx["records"] if isinstance(r, dict)]
    if len(recs) != 1 or recs[0].get("doctype") != doctype or not isinstance(recs[0].get("name"), str) \
            or not recs[0]["name"].strip():
        raise ValueError(f"one {doctype} is pressed at a time")
    user = ctx.get("user") if isinstance(ctx.get("user"), str) else ""
    return recs[0]["name"], user[:140]


def day_finished(d: dict) -> bool:
    """A safe day is finished once it was closed, whatever state the retailer moved it on to since. Every other state,
    one the retailer added before *Closed* too, is a day still open: it holds up the next."""
    return d.get("workflow_state") == S_CLOSED or (d.get(MARK) == DAY_DONE and d.get("workflow_state") != S_OPEN)


def banking_gone(b: dict) -> bool:
    """A banking is out of the safe once it was handed over, whatever state the retailer moved it on to since."""
    state = b.get("workflow_state")
    return state == B_HANDED or (b.get(MARK) == BANK_GONE and state not in (B_PREP, B_CANC))


def banking_cancelled(b: dict) -> bool:
    return b.get("workflow_state") == B_CANC or (b.get(MARK) == BANK_CANC and b.get("workflow_state") != B_PREP)


def state_words(state) -> str:
    """A state as Desk shows it: the app's own without its prefix, the retailer's as they named it."""
    return str(state or "").removeprefix(PREFIX + " ")


def date_of(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def money(v) -> Decimal:
    """A figure the site sent (a number, a string, or nothing), rounded to the cent; nothing reads as 0."""
    if v is None or v == "" or isinstance(v, bool):
        return ZERO
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError):
        return ZERO
    return d.quantize(CENT, ROUND_HALF_UP) if d.is_finite() else ZERO


def till_of(day: dict) -> str:
    """How a line names its till: the terminal the day ran on, else its POS Profile."""
    return str(day.get("custom_active_pos_terminal") or day.get("custom_pos_terminal") or day.get("pos_profile") or "")


def cash_modes(modes: list[dict]) -> set[str]:
    """The methods whose Mode of Payment type is Cash (the engine makes the till's drawer one)."""
    return {m["name"] for m in modes if m.get("name") and m.get("type") == "Cash"}


def other_cash(close_rows: list[dict], closes: list[dict], cash: set[str], currencies: dict, defaults: set[tuple]) -> dict:
    """{a cash method in another currency than the store's: that currency}, from the closes' own rows. The till profile's
    default method is always the store's money: the close names its account's currency there, which is the company's."""
    till = {c.get("name"): c.get("pos_profile") for c in closes}
    out = {}
    for r in close_rows:
        profile, mode, cur = till.get(r.get("parent")), r.get("mode_of_payment"), r.get("custom_currency")
        if mode in cash and cur and currencies.get(profile) and cur != currencies[profile] and (profile, mode) not in defaults:
            out[mode] = cur
    return out


def held_in(rows: list[dict]) -> dict[tuple, set]:
    """{what a line counts (``key_of``): the safe days that counted it}. A line that only says something (``WAITS``,
    ``AGAIN``) counts nothing."""
    out: dict[tuple, set] = {}
    for r in rows:
        if r.get("source") and r.get("source_row") not in (WAITS, AGAIN):
            out.setdefault(key_of(r), set()).add(r.get("name"))
    return out


def taken_on(b: dict, since: str, seen: set) -> str:
    """The day the crew took a handed-over banking. *Handed over on* and *Time* start at the moment the banking was made: left
    at that, or before a safe day whose count still held the bag, the date is wrong, and the day *Hand over* was saved stands
    for it. A time later than the making was typed, so its date holds: a bag made and taken on one day, recorded the next."""
    on, saved, made = str(b.get("handed_over_on") or "")[:10], str(b.get("modified") or "")[:10], str(b.get("creation") or "")
    left = on == made[:10] and _clock(b.get("handed_over_at")) <= made[11:19]
    if b.get("workflow_state") == B_HANDED and saved > on and (left or (b.get("name") in seen and on < since)):
        return saved
    return on


def _clock(v) -> str:
    """A time as the site sends it (*9:05:00*, with no leading 0), to compare."""
    return str(v or "").split(".")[0].rjust(8, "0")


def bankings_of(bankings: list[dict], day: str, later: set, since: str, date: str, saved: str, seen: set, held: dict) -> tuple[list, list]:
    """(the bankings that go out of the safe on this safe day, those that still wait in it) of the store's.

    A banking goes out once, on the first safe day after the crew took it: one no other safe day has counted. A date typed
    before ``since`` (the last closed safe day's) proves nothing: it goes out here when that day's count still held it
    (``seen``: its lines say so) or it was handed over after that day was closed (``saved``: when the day was last saved). One
    older than both left before that count, which is short of it already: it is never taken out again. ``held``: ``held_in``
    of the other safe days; ``later``: those after this one. This day's own banking, and a later day's, came after this day's
    count."""
    out, waits = [], []
    for b in bankings:
        if banking_cancelled(b) or not money(b.get("prepared")) or b.get("safe_day") == day or b.get("safe_day") in later:
            continue
        counted, typed = held.get((BANKING, b.get("name"), "")) or set(), str(b.get("handed_over_on") or "")[:10]
        if counted - later:
            continue
        if counted or not banking_gone(b) or taken_on(b, since, seen) > date:
            waits.append(b)
        elif typed >= since or b.get("name") in seen or (b.get("workflow_state") == B_HANDED and str(b.get("modified") or "") > saved):
            out.append(b)
    return out, waits


def bagged(bankings: list[dict], day: dict, later: set, held: dict) -> Decimal:
    """What a closed safe day counted that is in earlier days' bankings: its own banking is not for that money. Worked out
    as the banking is, so one made since the day closed is in it, and one cancelled since is not. One the crew took after
    the day closed was in its count too, whatever date it carries: the day's lines say so, or it was handed over after the
    day was last saved. Not one the crew took before that and whose banking was only made after: the count was without it."""
    out, waits = bankings_of(bankings, day.get("name"), later, "", str(day.get("date") or "")[:10], "", set(), held)
    seen = {x.get("source") for x in day.get("lines") or [] if x.get("source_row") == WAITS}
    closed = str(day.get("modified") or "")

    def after(b):
        taken = f"{str(b.get('handed_over_on') or '')[:10]} {_clock(b.get('handed_over_at'))}"
        return b.get("workflow_state") == B_HANDED and str(b.get("modified") or "") > closed and not taken < closed < str(b.get("creation") or "")
    return sum((money(b.get("prepared")) for b in waits + [b for b in out if b.get("name") in seen or after(b)]), ZERO)


def closes_of(closes: list[dict], cancelled: list[dict], held: dict, date: str) -> tuple[list[dict], dict]:
    """(the closes that are this safe day's, {one counted again after its first close was cancelled: the safe day that
    counted that first one}). The cash of a till day comes into the safe once: the second close adds none. It is dated the
    day it was counted again, and belongs to the day of the first."""
    first: dict[str, list[dict]] = {}
    for c in cancelled:
        first.setdefault(c.get("pos_opening_entry") or "", []).append(c)
    mine, again = [], {}
    for c in closes:
        old = first.get(c.get("pos_opening_entry") or "-") or []
        if min([str(x.get("posting_date") or "")[:10] for x in (c, *old)]) > date:
            continue
        mine.append(c)
        days = sorted(set().union(*(held.get((CLOSE, x.get("name"), "")) or set() for x in old)))
        if days:
            again[c["name"]] = days[0]
    return mine, again


def _line(kind, till, amount, source_type, source, row="", note="", currency=""):
    amount = money(amount)
    inward = kind in (PICKUP, CLOSE) + OWN_IN
    return {"kind": kind, "till": till, "note": note, "amount_in": amount if inward else ZERO,
            "amount_out": ZERO if inward else amount, "source_type": source_type, "source": source,
            "source_row": row, "currency": currency}


def key_of(line: dict) -> tuple:
    """What a worked line counts, once: its kind, its record and its row."""
    return (line.get("kind") or "", line.get("source") or "", line.get("source_row") or "")


def safe_lines(openings: list[dict], opening_rows: list[dict], moves: list[dict], pickups: set[str],
               closes: list[dict], close_rows: list[dict], cash: set[str], bankings: list[dict],
               currency: str = "", counted: set | None = None, waits: list[dict] = (), again: dict | None = None,
               other: dict | None = None) -> tuple[list[dict], list[dict]]:
    """(the safe's worked lines, the other methods' totals) for one store.

    ``openings`` and ``closes`` are the store's submitted till days and closes dated from the last closed safe day's
    date to this one's; ``opening_rows`` their opening amounts (``balance_details``); ``moves`` their cash movements
    (``custom_cash_in_out_detail``); ``close_rows`` the closes' counted methods (``payment_reconciliation``);
    ``bankings`` those that go out of the safe here, ``waits`` those that still wait in it (``bankings_of``); ``again`` the
    closes counted again (``closes_of``): each has a line that says so and no amount; ``other`` the cash methods in another
    currency (``other_cash``), which are not in ``cash``. ``counted`` holds the keys the last closed safe day
    already counted: a line it holds is never counted again, and one that came after it closed (a late close, a
    banking handed over after the clerk closed) is counted here. A ticked reason on a *Cash Out* is a pick-up to the
    safe; on a *Cash In* it is change from the safe, counted with the floats issued."""
    counted, again, other = counted or set(), again or {}, other or {}
    # a till day that names no terminal takes its close's (COFDESKWALK 4: a float read *Store 1 — Checkout*, the
    # profile, beside its close's *Till A*), so the clerk matches each float to its lane
    lane = {c.get("pos_opening_entry"): c.get("custom_pos_terminal") for c in closes
            if c.get("pos_opening_entry") and c.get("custom_pos_terminal")}
    days = {o["name"]: (o if o.get("custom_active_pos_terminal") or o["name"] not in lane
                        else dict(o, custom_active_pos_terminal=lane[o["name"]])) for o in openings if o.get("name")}
    shut = {c["name"]: c for c in closes if c.get("name") and not {(CLOSE, c["name"], ""), (CLOSE, c["name"], AGAIN)} & counted}
    lines = []

    def add(line):
        if key_of(line) not in counted:
            lines.append(line)
    for r in opening_rows:
        o = days.get(r.get("parent"))
        if o and r.get("mode_of_payment") in cash and money(r.get("opening_amount")):
            add(_line(FLOAT, till_of(o), r.get("opening_amount"), "POS Opening Entry", o["name"], currency=currency))
    for m in moves:
        o = days.get(m.get("parent"))
        kind = {"Cash Out": PICKUP, "Cash In": FLOAT}.get(m.get("transaction_type"))
        if o and kind and m.get("reason_code") in pickups and money(m.get("amount")):
            add(_line(kind, till_of(o), m.get("amount"), "POS Opening Entry", o["name"], row=str(m.get("name") or ""),
                      note=str(m.get("reason_code") or ""), currency=currency))
    methods: dict[str, dict] = {}
    for r in close_rows:
        c = shut.get(r.get("parent"))
        if not c:
            continue
        mode = r.get("mode_of_payment") or ""
        if mode in cash:
            add(_line(CLOSE, till_of(c), ZERO if c["name"] in again else r.get("closing_amount"), "POS Closing Entry", c["name"], AGAIN if c["name"] in again else "",
                      note=_fit(f"Counted again: in {again[c['name']]} already", 140) if c["name"] in again else "",
                      currency=currency))
            continue
        if c["name"] in again:
            continue
        t = methods.setdefault(mode, {"mode_of_payment": mode, "expected": ZERO, "counted": ZERO,
                                      "difference": ZERO, "closes": 0, "currency": other.get(mode, currency)})
        t["expected"] += money(r.get("expected_amount"))
        t["counted"] += money(r.get("closing_amount"))
        t["difference"] += money(r.get("closing_amount")) - money(r.get("expected_amount"))
        t["closes"] += 1
    for b in bankings:
        if money(b.get("prepared")):
            add(_line(BANKING, "", b.get("prepared"), BANK, b.get("name") or "",
                      note=str(b.get("deposit_reference") or ""), currency=currency))
    for b in waits:
        lines.append(_line(BANKING, "", ZERO, BANK, b.get("name") or "", row=WAITS, currency=currency,
                           note=f"{_amt(money(b.get('prepared')))} " + ("handed over after this day" if banking_gone(b) else
                                                                        "waits for the crew") + f" ({b.get('name')})"))
    lines.sort(key=lambda x: (ORDER[x["kind"]], x["till"], x["source"], x["source_row"]))
    return lines, [methods[k] for k in sorted(methods)]


def own_lines(doc: dict) -> list[dict]:
    """The clerk's own lines on the safe day, as typed (a worked line is never kept: the work-out makes it again)."""
    out = []
    for r in doc.get("lines") or []:
        if r.get("kind") in OWN:
            out.append({"kind": r["kind"], "till": "", "note": r.get("note") or "",
                        "amount_in": money(r.get("amount_in")), "amount_out": money(r.get("amount_out")),
                        "source_type": "", "source": "", "source_row": "", "currency": r.get("currency") or ""})
    return out


def work_safe(doc: dict, opening, worked: list[dict], methods: list[dict], waiting: Decimal = ZERO) -> dict:
    """What *Work out the safe* writes: the lines (worked, then the clerk's own), the totals, the difference and what
    to bank: what was counted less the float (``to_bank``, by which the workflow sees that neither changed since), and that
    less what is bagged and waits for the crew (``bank_now``). ``opening`` is the last closed safe day's count, or ``None`` on the store's first safe day (the typed
    opening stays)."""
    lines = worked + own_lines(doc)
    lines.sort(key=lambda x: (ORDER.get(x["kind"], 99), x["till"], x["source"], x["source_row"]))
    first = money(doc.get("opening")) if opening is None else money(opening)
    t_in = sum((x["amount_in"] for x in lines), ZERO)
    t_out = sum((x["amount_out"] for x in lines), ZERO)
    expected = first + t_in - t_out
    counted = money(doc.get("counted"))
    counted_in = counted or not expected          # 0 counted on an empty safe is a count; otherwise not typed yet
    difference = counted - expected if counted_in else ZERO
    to_bank = max(counted - money(doc.get("float_kept")), ZERO) if counted_in else ZERO
    lines = [dict(x, worked=x["amount_in"] - x["amount_out"]) for x in lines]    # 0.4: Close waits if a line changes after
    return {"opening": first, "lines": lines, "methods": methods, "total_in": t_in, "total_out": t_out,
            "expected": expected, "difference": difference, "to_bank": to_bank, "waiting": waiting,
            "bank_now": max(to_bank - waiting, ZERO), "counted_in": counted_in,
            "first": opening is None}


def close_refusal(doc: dict, out: dict) -> str:
    """Why *Close the safe day* closes nothing ("" when it may): the safe is counted, and a difference has a reason."""
    if not out["counted_in"]:
        return "Count the safe, type the total in Counted, save, then press Close the safe day."
    if out["difference"] and not str(doc.get("difference_reason") or "").strip():
        return (f"The safe is {'over' if out['difference'] > 0 else 'short'} by {_amt(abs(out['difference']))}: say why in "
                f"Reason for the difference, save, then press Close the safe day.")
    return ""


def expenses_of(rows: list[dict], limit, currency: str = "") -> dict:
    """The till's store expenses of the till days whose closes the safe day counts for the first time (0.2): one line each (``name``, ``posting_date``,
    ``expense_type``, ``amount`` in the company's currency, ``owner`` who paid it out: since 0.3 also as ``paid_by_user``,
    whose name the line shows), their total, the store's limit
    (its *Till expenses above*; 0: none) and how far the total is over it."""
    lines, total = [], ZERO
    for r in sorted(rows, key=lambda x: (str(x.get("posting_date") or ""), x.get("name") or "")):
        amount = money(r.get("amount"))
        if not amount:
            continue
        lines.append({"expense": r.get("name") or "", "posting_date": str(r.get("posting_date") or "")[:10],
                      "expense_type": r.get("expense_type") or "", "cashier": r.get("owner") or "",
                      "paid_by_user": r.get("owner") or "", "amount": amount,
                      "currency": currency})
        total += amount
    cap = money(limit)
    return {"expense_lines": lines, "till_expenses": total, "expenses_limit": cap,
            "expenses_over": total - cap if cap > 0 and total > cap else ZERO}


def reviews_of(closes: list[dict], close_rows: list[dict], existing: set[str], threshold, store: str,
               currency: str = "") -> list[dict]:
    """A variance review for each close with a difference on any method that has none yet (``existing``: the closes
    that have one). Its size is each method's difference without its sign, added up; above ``threshold`` (when it is
    more than 0) it is for treasury."""
    limit = money(threshold)
    rows: dict[str, list[dict]] = {}
    for r in close_rows:
        rows.setdefault(r.get("parent"), []).append(r)
    out = []
    for c in sorted(closes, key=lambda x: x.get("name") or ""):
        name = c.get("name")
        if not name or name in existing:
            continue
        diffs = [(r.get("mode_of_payment") or "", money(r.get("closing_amount")) - money(r.get("expected_amount")))
                 for r in rows.get(name, [])]
        diffs = [(m, d) for m, d in diffs if d]
        if not diffs:
            continue
        size = sum((abs(d) for _, d in diffs), ZERO)
        out.append({"close": name, "store": store, "till": c.get("pos_profile") or "", "terminal": till_of(c),
                    "cashier": c.get("user") or "", "close_date": str(c.get("posting_date") or "")[:10],
                    "difference": sum((d for _, d in diffs), ZERO), "size": size,
                    "details": " · ".join(f"{m} {'+' if d > 0 else ''}{d}" for m, d in sorted(diffs)),
                    "route": "Treasury" if limit > 0 and size > limit else "Store", "currency": currency})
    return out


# ── 0.6: a shortage kept as owed ────────────────────────────────────────────────────────────────────────────────────

SECOND_CURRENCY = "The day differs in a second currency, or a method's currency is not on the close: not worked out."
NOT_COUNTED = "A payment method was not counted: not worked out."
CLOSED_AGAIN = "This till day was closed again: review {} is for the close that was cancelled. {}"
FIRST_THAT = {None: "Accept that one first.", REV_OWED: "Send that one back and accept it first.",
              REV_PAID: "That one is marked paid: have treasury reopen it, send it back and accept it first."}


def keeps_owed(store: dict) -> bool:
    """Whether the store ticked *Keep shortages as owed*; a site not yet updated has no such field."""
    return str(store.get(FIELD + "keep_owed") or 0) not in ("0", "")


def owed_of(rows: list[dict], till_currency: str, forgive, uncounted: set[str]) -> tuple[Decimal, str]:
    """(what is owed if kept, the review's *Why*) for one close, from its own rows: each stored ``difference`` (counted
    less expected), added up as the close's own check does, less what the store forgives. Never worked out where a
    method that differs is in another currency than the till's, or was not counted (the site's own test: marked counted,
    or an amount that is not 0). ``uncounted``: the methods the retailer does not count at all, which close at their
    expected amount and so cannot show a sale rung on the wrong method."""
    differ = [r for r in rows if exact(r.get("difference"))]
    if not any(exact(r.get("difference")) < 0 for r in differ):
        return ZERO, ""                          # nothing is short: an over is never owed, nor taken off an older shortage
    if any(not till_currency or r.get("custom_currency") != till_currency for r in differ):
        return ZERO, SECOND_CURRENCY
    if not all(_marked(r) or exact(r.get("closing_amount")) for r in differ):
        return ZERO, NOT_COUNTED
    short = -sum((exact(r.get("difference")) for r in differ), ZERO)
    if short <= 0:
        return ZERO, ""
    first = max(exact(forgive), ZERO)
    if short <= first:
        return ZERO, f"Short by {_exact(short)}: within the {_exact(first)} this store forgives."
    owed = short - first
    why = f"Short by {_exact(short)}, " + (f"the first {_exact(first)} forgiven: " if first else "nothing forgiven: ")
    why += f"{_exact(owed)} owed if kept."
    blind = sorted({r.get("mode_of_payment") for r in rows if r.get("mode_of_payment") in uncounted
                    and not _marked(r) and exact(r.get("expected_amount"))})
    if blind:
        why += (f" {_and(blind)} {'was' if len(blind) == 1 else 'were'} not counted: check for a sale rung on the wrong "
                "method before you keep this.")
    return owed, why


def _marked(row: dict) -> bool:
    return str(row.get("custom_is_counted") or 0) not in ("0", "")


def owed_before(reviews: list[dict], cancelled: list[dict]) -> dict[str, list[dict]]:
    """{till day: the reviews of its cancelled closes that say something is owed and are not accepted}. A close the back
    office cancelled and made again has a review of its own; the first one stays until a person sends it back."""
    day = {c.get("name"): c.get("pos_opening_entry") for c in cancelled}
    out: dict[str, list[dict]] = {}
    for r in sorted(reviews, key=lambda x: str(x.get("name") or "")):
        if exact(r.get("amount_owed")) > 0 and r.get("workflow_state") != R_ACC and r.get(MARK) != REV_ACC:
            out.setdefault(day.get(r.get("close")) or "", []).append(r)
    return out


def cancelled_words(before: dict[str, list[dict]]) -> str:
    """What the press says while a review with an amount stands for a close that was cancelled since: the new count may add
    up and make no review, so nothing else would say it."""
    out = ""
    for mark, words in ((REV_OWED, "is owed for a cancelled close: send it back and accept it."),
                        (REV_PAID, "was paid for a cancelled close: ask treasury to reopen it."),
                        (None, "is for a cancelled close: accept it, do not keep it as owed.")):
        names = [r["name"] for rows in before.values() for r in rows if (r.get(MARK) or None) == mark]
        out += f"Review {_and(names)} {words} " if names else ""
    return out


def owed_review(review: dict, owed: Decimal, why: str, till_currency: str, opener: str, team, before: list[dict]) -> dict:
    """What a new review of a store that keeps shortages carries besides: the amount and the words, written once, and a
    proposed name. ``team``: the till day's team, "" on a day with none, ``None`` when the day was not found: a name is
    proposed only on a day with no team, which nobody but its opener can sell on. ``before``: this till day's rows of
    ``owed_before``: the words then name the last one first, and nobody is proposed."""
    out = dict(review, amount_owed=owed, **({"why": why} if why else {}))      # no empty text: the field is written once
    if why and till_currency:
        out["currency"] = till_currency
    if not owed:
        return out
    if before:
        b = before[-1]
        out["why"] = CLOSED_AGAIN.format(b.get("name"), FIRST_THAT.get(b.get(MARK) or None, FIRST_THAT[None])) + " " + why
    elif team == "" and opener:
        out["owed_by"] = opener
    return out


def _exact(v: Decimal) -> str:
    """An amount in the words with every decimal it has, two at least: a currency may have three."""
    text = f"{v:,.6f}".rstrip("0")
    whole, _, part = text.partition(".")
    return f"{whole}.{part:0<2}"


def notes_of(denominations: list[dict], current: list[dict], currency: str = "") -> list[dict]:
    """The banking's notes and coins: one row per denomination of the cash method, largest first, each keeping the
    count already typed against it; a row the clerk added by hand with a value is kept too."""
    counts = {money(r.get("value")): int(r.get("count") or 0) for r in current if money(r.get("value"))}
    names = {money(r.get("value")): r.get("denomination") or "" for r in current if money(r.get("value"))}
    seen, out = set(), []
    for d in sorted(denominations, key=lambda x: money(x.get("value")), reverse=True):
        v = money(d.get("value"))
        if not v or v in seen:
            continue
        seen.add(v)
        out.append({"denomination": d.get("description") or d.get("code") or str(v), "value": v,
                    "count": counts.get(v, 0), "currency": currency})
    for v in sorted(set(counts) - seen, reverse=True):
        out.append({"denomination": names[v] or str(v), "value": v, "count": counts[v], "currency": currency})
    for r in out:
        r["count"] = max(r["count"], 0)
        r["amount"] = (r["value"] * r["count"]).quantize(CENT, ROUND_HALF_UP)
    return out


def work_banking(to_bank, others: list[dict], notes: list[dict], waiting: Decimal = ZERO) -> dict:
    """What *Work out the banking* writes: the expected (the safe day's *To bank* less what is in earlier days' bankings,
    ``bagged``, and less its other bankings that are not cancelled), the notes, the prepared total and the difference."""
    expected = max(money(to_bank) - waiting, ZERO) - sum((money(b.get("prepared")) for b in others), ZERO)
    prepared = sum((r["amount"] for r in notes), ZERO)
    return {"expected": expected, "notes": notes, "prepared": prepared, "difference": prepared - expected}


def _crew_missing(doc: dict) -> list[str]:
    return [label for field, label in (("crew_name", "the crew member's name"), ("crew_id", "their ID"),
                                       ("handed_over_on", "the date"), ("handed_over_at", "the time"),
                                       ("receipt", "the signed receipt"))
            if not str(doc.get(field) or "").strip()]


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def handover_missing(doc: dict) -> str:
    """What the hand-over still needs from the crew, in words ("" when it is all in)."""
    missing = _crew_missing(doc)
    return _and(missing) if missing else ""


def banking_next(doc: dict, out: dict) -> str:
    """The next step after *Work out the banking* once counted (0.2, W-of-19-Dec V4): every item Hand over still waits
    for, and only those."""
    need = _crew_missing(doc)
    if out["difference"] and not str(doc.get("difference_reason") or "").strip():
        need.append("the Reason for the difference")
    if need:
        return f"Fill in {_and(need)}, save, then take the next step from Actions (Hand over)."
    return "Take the next step from Actions (Hand over)."        # a step the retailer added may come before it


def handover_refusal(doc: dict, out: dict) -> str:
    """Why *Hand over* hands nothing over ("" when it may): counted, the crew's name, ID, date, time and signed receipt,
    and a difference with a reason (a missing receipt is a normal-day dispute with the crew)."""
    if not out["prepared"]:
        return "Type the count of each note and coin, save, then press Hand over."
    words = handover_missing(doc)
    if words:
        return (f"Before the crew takes it, fill in {words} and save, then press Hand over. Print the Cash collection "
                f"receipt for them to sign.")
    if out["difference"] and not str(doc.get("difference_reason") or "").strip():
        return (f"The banking is {'over' if out['difference'] > 0 else 'short'} by {_amt(abs(out['difference']))} against "
                f"the safe day: say why in Reason for the difference, save, then press Hand over.")
    return ""


def audit_of(counts: list[dict], days: dict[str, dict], safe_expected, safe_counted, currency: str = "") -> dict:
    """What *Work out the audit* writes: each spot count the till's managers made on that date's till days, oldest
    first, and the safe's expected (that date's safe day: what it holds now while open, its figure once closed) against
    the auditor's count; with no safe day, the safe is not compared."""
    tills = []
    for c in sorted(counts, key=lambda x: (str(x.get("counted_at") or ""), x.get("name") or "")):
        o = days.get(c.get("pos_opening_entry"))
        if not o:
            continue
        exp, got = money(c.get("expected_amount")), money(c.get("counted_amount"))
        tills.append({"till": till_of(o), "till_day": o["name"], "counted_by": c.get("counted_by") or "",
                      "counted_at": str(c.get("counted_at") or "")[:19], "expected": exp, "counted": got,
                      "difference": got - exp, "currency": currency})
    expected, counted = money(safe_expected), money(safe_counted)
    compared = safe_expected is not None and counted          # no safe day, or no count: nothing to compare
    return {"tills": tills, "tills_difference": sum((t["difference"] for t in tills), ZERO),
            "safe_expected": expected, "safe_difference": (counted - expected) if compared else ZERO}


# ── 0.5: cash limit alerts ──────────────────────────────────────────────────────────────────────────────────────────
#
# The figure is the till's own. For its warning (*Warning Level*, *Lock Out Level* on the POS Shift Profile) the till
# counts, for the POS Profile's default method when that is Cash and ticked *Affects Tipple Point*:
#     the opening float + that method's payments on the day's sales + Cash In - Cash Out - Expense
# and, from the till's version 3.1 (release 27.1.0), less the change given. A till at or over a level that is more than 0 is over.

OVER, STOPPED, ENDED = "Over the limit", "Takes no cash", "Ended"
TAKEN, UNDER, DAY_CLOSED = "Cash taken out", "Back under the limit", "Day closed"
FOLLOW_DAYS = 3                          # a till day opened longer ago than this was left open (a weekend is not): each pass
#                                        would add up the whole chain's sales since then, so it is not followed


def exact(v) -> Decimal:
    """An amount as the till compares it: not rounded to the cent (a currency may have three places)."""
    if v is None or v == "" or isinstance(v, bool):
        return ZERO
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError):
        return ZERO
    return d.quantize(Decimal("0.000001"), ROUND_HALF_UP) if d.is_finite() else ZERO


def counts_change(version) -> bool:
    """True where the till's warning counts the cash handed over, before the change it gave back. A till with no build
    number (a test site, on the code after the release) and every later version take the change off."""
    try:
        parts = [int(x) for x in str(version or "").split(".")]
    except ValueError:
        return False
    if len(parts) < 4 or parts[:2] > [3, 0]:
        return False
    return parts[:2] < [3, 0] or parts[3] > 0      # 3.0 is release 26.12 and its fix releases (3.0.1 is 26.12.1)


def levels_of(day: dict, profiles: dict[str, dict]) -> tuple[Decimal, Decimal]:
    """(Warning Level, Lock Out Level) of a till day: its team's shift profile, else its opener's, as the till picks it.
    (0, 0) when none is known: a day opened before the app noted it, or a profile since deleted, which the till skips too."""
    name = day.get(FIELD + "team_profile") or day.get(FIELD + "cashier_profile")
    p = profiles.get(name) or {}
    return exact(p.get("warning_level")), exact(p.get("lock_out_level"))


def limit_state(cash: Decimal, levels: tuple[Decimal, Decimal]) -> str:
    """*Takes no cash*, *Over the limit* or "" (under)."""
    warning, lock = levels
    if lock > 0 and cash >= lock:
        return STOPPED
    return OVER if warning > 0 and cash >= warning else ""


def drawer_of(floats: list[dict], moves: list[dict], method: str, paid, change, before_change: bool) -> dict:
    """The day's cash by its rows: ``counted``, what the till compares with its levels, and ``drawer``, less the change."""
    cash = sum((exact(r.get("opening_amount")) for r in floats if r.get("mode_of_payment") == method), ZERO) + exact(paid)
    for m in moves:
        sign = {"Cash In": 1, "Cash Out": -1, "Expense": -1}.get(m.get("transaction_type"), 0)
        cash += sign * exact(m.get("amount"))
    drawer = cash - exact(change)
    return {"counted": cash if before_change else drawer, "drawer": drawer}


def sums_of(paid: list[dict], back: list[dict], day: str, method: str) -> tuple[Decimal, Decimal]:
    """(cash paid, change given) of one till day for its cash ``method``. The change is every sale's, one paid in foreign
    cash too, less that of the sales another cash method of the same account took: the till counts it to that method."""
    cash = change = ZERO
    for b in back:
        if b.get("till_day") == day:
            change += exact(b.get("given")) - sum((exact(p.get("given")) for p in paid if p.get("till_day") == day
                                                   and p.get("method") != method and p.get("account") == b.get("account")), ZERO)
    for p in paid:
        if p.get("till_day") == day and p.get("method") == method:
            cash += exact(p.get("paid"))
    return cash, change


def taken_since(moves: list[dict], seen: int) -> dict:
    """The *Cash Out* rows after the first ``seen`` of the day: their sum, when the day was last saved and who recorded the
    last one. Counted by the row's place, so no clock is compared. ⚠ A movement keeps no time of its own: the site gives
    each row the day's own opening time as its creation, and every row the time of the day's last save as ``modified``. Read
    at the first pass that sees a new Cash Out, that is its time, or within the five minutes since the last pass."""
    outs = [m for m in sorted(moves, key=lambda x: int(x.get("idx") or 0))[seen:] if m.get("transaction_type") == "Cash Out"]
    if not outs:
        return {}
    return {"taken_out": sum((exact(m.get("amount")) for m in outs), ZERO), "at": _stamp(outs[-1].get("modified")),
            "recorded_by": outs[-1].get("created_by") or None}


def _stamp(v) -> str | None:
    """A date and time to the second, in the site's own form."""
    return str(v)[:19].replace("T", " ") if v else None


def _when(v) -> datetime.datetime | None:
    try:
        return datetime.datetime.fromisoformat(str(v)[:19]) if v else None
    except ValueError:
        return None


def limit_words(state: str, fig: dict, levels: tuple[Decimal, Decimal]) -> str:
    """What the message says: the count, the level and, where it differs, the cash in the drawer."""
    warning, lock = levels
    text = (f"The till has counted {_amt(fig['counted'])} in cash. Its Lock Out Level is {_amt(lock)}: it takes no more cash "
            "until some is taken out." if state == STOPPED else
            f"The till has counted {_amt(fig['counted'])} in cash. Its Warning Level is {_amt(warning)}"
            + (f", and at {_amt(lock)} it takes no more cash." if lock > 0 else "."))
    if fig["drawer"] != fig["counted"]:
        text += f" The till counts cash before change: less the change given, the drawer holds {_amt(fig['drawer'])}."
    return text


def alert_new(day: dict, store: str, company: str, state: str, fig: dict, levels, moves: list[dict], people: list[str],
              now: float) -> dict:
    """The row for a till that is over with no row open for its day. The site stamps *Over since* on its own clock
    (the field's default); ``seen_at`` is the same moment on the service's, so a later time needs no time zone."""
    return {"store": store, "company": company, "till": till_of(day), "till_day": day["name"],
            "on_till": day.get("custom_current_cashier") or day.get("user"), "state": state,
            "warning_level": levels[0], "lock_out_level": levels[1], "counted": fig["counted"], "in_drawer": fig["drawer"],
            "most": fig["counted"], "summary": limit_words(state, fig, levels), "moves_before": len(moves),
            "seen_at": int(now), "told": [{"user": u} for u in people]}


def alert_next(row: dict, fig: dict | None, levels, moves: list[dict], closed: bool, now: float) -> dict:
    """What changes on an open row, or {}: nothing is written while nothing changed. ``fig`` None: the day closed (or its
    levels are gone). A till back under its level because of a new *Cash Out* ended when that was recorded."""
    out, took = {}, taken_since(moves, int(row.get("moves_before") or 0))
    state = limit_state(fig["counted"], levels) if fig and not closed else ""
    fresh = took and exact(took["taken_out"]) != exact(row.get("taken_out"))
    if fresh:
        out.update(taken_out=took["taken_out"], recorded_by=took["recorded_by"])
        if not row.get("taken_out_at"):              # the first one's time, written once
            out["taken_out_at"] = took["at"]
    if fig and exact(fig["counted"]) > exact(row.get("most")) and state:
        out["most"] = fig["counted"]
    if state:
        if state != row.get("state"):
            out["state"] = state
            if state == STOPPED:
                out["summary"] = limit_words(state, fig, levels)
        return out
    since = _when(row.get("over_since"))
    gone = max(now - float(row.get("seen_at") or now), 0)
    end = since + datetime.timedelta(seconds=int(gone)) if since else None
    if closed:
        how = DAY_CLOSED
    elif fresh:
        how, end = TAKEN, _when(took["at"]) or end
    else:
        how = UNDER
    if since and end:
        end = max(end, since)
        out.update(ended_at=_stamp(end.isoformat()), minutes=int((end - since).total_seconds() // 60))
    out.update(state=ENDED, how=how)
    return out


def as_written(obj):
    """Decimals as floats for the record API (a figure already rounded to the cent)."""
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, dict):
        return {k: as_written(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [as_written(v) for v in obj]
    return obj


def _n(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


def _fit(text: str, most: int = 280) -> str:
    return text if len(text) <= most else text[: most - 1] + "…"


def _amt(v, currency: str = "") -> str:
    """An amount in the words, with no currency code: the form shows its own sign (*Sh*), and the walk met *KES* beside it
    (COFDESKWALK polish). ``currency`` is kept for the callers' shape."""
    return f"{Decimal(str(v)):,.2f}"


def safe_summary(out: dict, reviews: int, treasury: int, currency: str = "") -> str:
    """The words written on the safe day and said to the clerk after *Work out the safe*."""
    n = {k: sum(1 for x in out["lines"] if x["kind"] == k and x["source_row"] != WAITS) for k in WORKED + OWN}
    kinds = [_n(n[k], one, many) for k, one, many in (
        (FLOAT, "float issued", "floats issued"), (PICKUP, "pick-up", "pick-ups"), (CLOSE, "till close", "till closes"),
        (BANKING, "banking", "bankings"), ("Petty cash", "petty cash line", "petty cash lines"),
        ("Other in", "other in", "others in"), ("Other out", "other out", "others out")) if n[k]]
    text = (f"Expected {_amt(out['expected'], currency)} (opening {_amt(out['opening'])}, in {_amt(out['total_in'])}, "
            f"out {_amt(out['total_out'])}).")
    if not out["counted_in"]:
        text += " Count the safe and type it in Counted."
    elif not out["difference"]:
        text += " The count adds up."
    else:
        d = out["difference"]
        text += f" The count is {'over' if d > 0 else 'short'} by {_amt(abs(d), currency)}."
    text += " " + (", ".join(kinds) + "." if kinds else "No till day or banking in this store on this date.")
    if out.get("expenses_over"):
        # a fact only: the summary stays on a closed day, so the next step is said in the answer (W-of-19-Dec V7)
        text += f" Till expenses {_amt(out['till_expenses'])}, over the store limit by {_amt(out['expenses_over'])}."
    if reviews:
        text += " " + _n(reviews, "new variance review", "new variance reviews")
        text += f", {treasury} for treasury." if treasury else "."
    if out["waiting"]:
        text += f" {_amt(out['waiting'])} is bagged and waits for the crew."
    return _fit(text)


def worked_words(out: dict, counted, close: bool = False, doc: dict | None = None) -> str:
    """The answer to *Work out the safe* once a count is in, and to *Close the safe day* (KITAPPSOWED3, the walk of 14 Dec:
    the form changed with no word): what came out, then the next step."""
    d = out["difference"]
    state = "it adds up" if not d else f"{'over' if d > 0 else 'short'} by {_amt(abs(d))}"
    if close:
        if not out["to_bank"]:          # the float keeps it all: no banking to make (KITAPPSOWED3 review)
            return _fit(f"Closed: counted {_amt(counted)}, {state}. Nothing to bank.")
        return _fit(f"Closed: counted {_amt(counted)}, {state}. To bank {_amt(out['to_bank'])}: press + beside Banking at "
                    "the top of this form.")
    if (doc is not None and d and out.get("first") and not money(doc.get("opening"))
            and not str(doc.get("difference_reason") or "").strip()):
        # the store's first safe day with no Opening typed: the difference is the missing opening (W-of-19-Dec V3)
        return _fit(f"Worked out: expected {_amt(out['expected'])}, counted {_amt(counted)}. This store's first safe day: "
                    "type the Opening (what the safe held before these till days), save, then press Work out the safe "
                    "again. If the safe was empty, give the Reason for the difference instead.")
    bank = f"To bank {_amt(out['to_bank'])}"
    if out["waiting"] and doc is not None:       # 0.7: what is bagged is not asked for again
        bank = (f"To bank now {_amt(out['bank_now'])} ({_amt(out['waiting'])} is bagged already)" if SINCE_0_7 in doc
                else f"{bank} ({_amt(out['waiting'])} of it is bagged already)")
        if d < 0:                    # the usual cause: the crew took a bag and nobody chose Hand over
            bank = f"{_amt(out['waiting'])} is bagged: if the crew took a bag, set the day and time on its banking and hand it over"
    if doc is not None and SINCE_0_2 in doc:     # 0.2: Close is the workflow's step; say what it still needs
        need = []
        if d and not str(doc.get("difference_reason") or "").strip():
            need.append("Reason for the difference")
        if out.get("expenses_over") and not str(doc.get("expense_reason") or "").strip():
            need.append(f"Reason for the expenses (over the limit by {_amt(out['expenses_over'])})")
        then = ("Fill in " + " and ".join(need) + ", save, then take the next step from Actions (Close the day)." if need else
                "Take the next step from Actions (Close the day).")
        return _fit(f"Worked out: expected {_amt(out['expected'])}, counted {_amt(counted)}, {state}. "
                    f"{bank}. {then}")
    return _fit(f"Worked out: expected {_amt(out['expected'])}, counted {_amt(counted)}, {state}. "
                f"{bank} once you close the day.")


def message(body: str, level: str = "success", refresh: bool = False, title: str = "Cash office") -> dict:
    out = {"message": {"title": title, "body": _fit(body), "level": level}}
    if refresh:
        out["refresh"] = True
    return out
