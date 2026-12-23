"""S83 — *Tip sharing*: the pure core (no framework, no network), shared by the service and its tests.

One *PP TIP Rule* a store says how its tips are shared and who is in the pool; one *PP TIP Sheet* a store and week holds
what each person gets. The app works a sheet out from:

- the till's own tip journals (**Journal Entry**, one for each tipped payment: the sale, the mode of payment, the amount),
  joined to their sale (**POS Invoice**: its till day, its till, who rang it, the server of its check);
- the time clock (**Retail Time Clock Entry**: who, where, when, the hours);
- the till days (**POS Opening Entry**): a tip belongs to the week of its till day, whatever its own date, and a week's
  tips are final once every till day in it is closed, because the site books no sale into a closed day.

``share`` is the arithmetic (whole cents, rounded down, what is left over to the largest part); ``periods`` the weeks a store
has no sheet for yet; ``tips_of`` the join; ``work`` turns all of it into the sheet's fields and rows, with what stops it
(``stops``) and what is worth knowing (``notes``). ``verify``, ``record_of_press`` and ``message`` are the Desk button's, as
S70's (``samples/s70_supplier_funding/spf.py``): a defect there is a defect here.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import time
from decimal import Decimal

PREFIX = "PP TIP"
RULE, SHEET, ROLE = "PP TIP Rule", "PP TIP Sheet", "PP TIP Role"
DRAFT, WAITING, APPROVED = "PP TIP Draft", "PP TIP Waiting for approval", "PP TIP Approved"
HOURS, ROLES = "By hours", "Tip-out by role"
YES, NO, NO_ANSWER = "Yes", "No", "No answer"
SEND_MOVE = "Send"              # the hidden checked_move, between a checked sheet and its step to Waiting for approval
MARK = "finished_as"            # written by the workflow at Approved, and kept in any state of the retailer's own after it
SKEW_S = 300                    # a press stamped further than this from our clock is refused (a replay window)
LISTED_DAYS = 14                # who clocked in or took a tip in the last 14 days is put on the store's rule
READ_WEEKS = 5                  # a complete sheet still in Draft is read again for five weeks after its week; so is a missing one
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
STILL_IN, REVIEW, NO_STORE = "Still clocked in", "Needs review", "No store"
NOBODY = ""                     # in a division: money whose taker has nobody to pass it to
# a currency's own decimals where they are not two (ISO 4217)
DECIMALS = {**dict.fromkeys("BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX VND VUV XAF XOF XPF".split(), 0),
            **dict.fromkeys("BHD IQD JOD KWD LYD OMR TND".split(), 3)}
FIGURES = ("company", "currency", "how_shared", "other_tips", "cash_tips", "cash_left_out", "added_by_hand", "to_share",
           "outside_pool", "shared", "not_shared", "shifts_count", "tips_complete", "what_next", "worth_knowing")
TABLES = ("days", "shares", "shifts")
MONEY = {"other_tips", "cash_tips", "cash_left_out", "added_by_hand", "to_share", "outside_pool", "shared", "not_shared",
         "hours", "part", "by_hand", "total", "open_days", "shifts_count"}


def use_prefix(prefix: str):
    """The record types under another prefix: *IVENDNEXT TIP Sheet* for the library's app."""
    global PREFIX, RULE, SHEET, ROLE, DRAFT, WAITING, APPROVED
    PREFIX, RULE, SHEET, ROLE = prefix, f"{prefix} Rule", f"{prefix} Sheet", f"{prefix} Role"
    DRAFT, WAITING, APPROVED = f"{prefix} Draft", f"{prefix} Waiting for approval", f"{prefix} Approved"


# ---- the press -----------------------------------------------------------------------------------------------------

def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the press is the retailer's, else why not. The signature is base64 HMAC-SHA256 of
    ``<timestamp>.<raw body>`` with the subscription's secret (the installer handed it back once)."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit()) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig.encode()):
        return "the signature does not match"
    return ""


def record_of_press(body: dict) -> tuple[str, str]:
    """(the pressed sheet's name, the pressing user), or ``ValueError``. One sheet a press."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    if len(ctx["records"]) != 1:
        raise ValueError("one sheet a press")
    rec = ctx["records"][0]
    if not isinstance(rec, dict) or rec.get("doctype") != SHEET or not isinstance(rec.get("name"), str) or not rec["name"]:
        raise ValueError("not a tip sheet")
    user = ctx.get("user")
    return rec["name"], user if isinstance(user, str) else ""


def message(body: str, level: str = "success", title: str = "Tip sheet") -> dict:
    """The answer in the extension point's closed vocabulary (title at most 60, body at most 280)."""
    return {"message": {"title": title[:60], "body": body if len(body) <= 280 else body[:279] + "…", "level": level},
            "refresh": True}


# ---- small readers -------------------------------------------------------------------------------------------------

def text(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def day(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(v or "")[:10])
    except ValueError:
        return None


def day_words(d: datetime.date) -> str:
    return f"{d:%A} {d.day} {d:%B}"


def places(currency: str, settings: dict) -> tuple[int, int]:
    """(the site's decimals for money, the currency's own, never more than the site's). The site's are its *Currency
    Precision*, else its number format's: what the till rounds a tip to."""
    said = text(str(settings.get("currency_precision") if settings.get("currency_precision") is not None else ""))
    form = text(settings.get("number_format")) or "#,###.##"
    site = int(said) if said.isdigit() else (0 if form in ("#,###", "#.###") else len(form) - max(form.rfind("."), form.rfind(",")) - 1)
    return site, min(site, DECIMALS.get(currency, 2))


# ---- who gets what -------------------------------------------------------------------------------------------------

def divide(amount: int, weights: dict, step: int = 1) -> tuple[dict, int]:
    """(each one's part, what nobody could take): ``amount`` in proportion to ``weights`` (whole numbers over nothing), each
    part rounded down to ``step``, what is left over to the largest part, on a tie to the first by sign-in name."""
    weights = {k: w for k, w in weights.items() if w > 0}
    total = sum(weights.values())
    if not total or not amount:
        return {}, amount
    out = {k: amount * w // (total * step) * step for k, w in weights.items()}
    out[min(out, key=lambda k: (-out[k], k))] += amount - sum(out.values())
    return out, 0


def share(how: str, hours: dict, pool: dict, role: dict, taken: dict, parts=(), lines=(), site: int = 2, own: int = 2) -> dict:
    """What each person gets of a week's tips.

    ``hours``, ``pool`` (Yes, No, or no answer yet), ``role`` and ``taken`` (the tips to share each took) are by person;
    ``parts`` the rule's (role, percent) rows; ``lines`` the lines added by hand, (person or nothing, amount); ``site`` and
    ``own`` the decimals the site keeps and the currency has.

    By hours, the week's tips are divided by the hours of everyone in the pool. By role: (1) tips taken by someone who is
    not in the pool go, by hours, to the people in it whose role gets no percent; (2) each role gets its percent of all the
    tips, whoever took them, by hours among its people; (3) the rest goes to the people in the pool who took tips, in
    proportion to what they took plus what (1) gave them. Money with nobody to go to stays on *Not shared*. A line with no
    person adds to the week's tips; a line with one is paid out of *Not shared*."""
    unit, step = 10 ** site, 10 ** (site - own)

    def whole(x) -> int:
        return int((Decimal(str(num(x))) * unit).to_integral_value(rounding="ROUND_HALF_UP"))

    took = {p: whole(v) for p, v in taken.items() if whole(v)}
    worked = {p: round(num(h) * 100) for p, h in hours.items() if num(h) > 0 and pool.get(p) == YES}
    extra = sum(whole(a) for p, a in lines if not p)
    tips = sum(took.values()) + extra
    outside = sum(v for p, v in took.items() if pool.get(p) != YES)
    percent = {r: Decimal(str(num(x))) for r, x in parts if r and num(x) > 0}
    given: dict = {}
    empty: list = []
    if how == HOURS:
        given, _ = divide(tips, worked, step)
    elif sum(percent.values()) <= 100:
        passed, lost = divide(outside, {p: h for p, h in worked.items() if role.get(p) not in percent}, step)
        rest = tips
        for r, x in percent.items():
            part = int(tips * x / 100 // step) * step
            rest -= part
            people, left = divide(part, {p: h for p, h in worked.items() if role.get(p) == r}, step)
            if left:
                empty.append(r)
            for p, v in people.items():
                given[p] = given.get(p, 0) + v
        weights = {p: took.get(p, 0) + passed.get(p, 0) for p in {*took, *passed} if pool.get(p) == YES}
        weights[NOBODY] = lost
        for p, v in divide(rest, weights, step)[0].items():
            if p != NOBODY:
                given[p] = given.get(p, 0) + v
    by_hand: dict = {}
    for p, a in lines:
        if p:
            by_hand[p] = by_hand.get(p, 0) + whole(a)
    totals = {p: given.get(p, 0) + by_hand.get(p, 0) for p in {*given, *by_hand}}

    def money(x: int) -> float:
        return round(x / unit, site)

    return {"part": {p: money(v) for p, v in given.items()}, "by_hand": {p: money(v) for p, v in by_hand.items()},
            "totals": {p: money(v) for p, v in totals.items()}, "to_share": money(tips), "added": money(extra),
            "outside": money(outside), "shared": money(sum(totals.values())), "not_shared": money(tips - sum(totals.values())),
            "empty_roles": sorted(empty), "percents": float(sum(percent.values()))}


# ---- the weeks -----------------------------------------------------------------------------------------------------

def week_start(d: datetime.date, first: int) -> datetime.date:
    return d - datetime.timedelta(days=(d.weekday() - first) % 7)


def first_day(rule: dict) -> int:
    said = text(rule.get("week_starts_on"))
    return DAYS.index(said) if said in DAYS else 0


def first_sheet(rule: dict, today: datetime.date) -> datetime.date:
    """The day a store's first sheet starts: the first whole week that starts on or after the day the rule was made (earlier days
    were already paid). The rule keeps it, and once that day has come another first day of the week does not move it."""
    kept = day(rule.get("first_sheet_from"))
    if kept and kept <= today:
        return kept
    made = day(rule.get("creation")) or today
    return made + datetime.timedelta(days=(first_day(rule) - made.weekday()) % 7)


def periods(sheets: list, start: datetime.date, first: int, today: datetime.date) -> list:
    """The weeks up to today that no sheet covers, as (from, to). ``sheets``: the store's own (from, to), in any state. A week
    ends the day before the next one starts or the day before the next sheet, so a changed first day counts no day twice."""
    one = datetime.timedelta(days=1)
    sheets = sorted(s for s in sheets if s[0] and s[1])
    d = max(start, week_start(today - datetime.timedelta(weeks=READ_WEEKS), first))
    out = []
    while d <= today:
        over = [b for a, b in sheets if a <= d <= b]
        if over:
            d = max(over) + one
            continue
        end = min([week_start(d, first) + 6 * one] + [a - one for a, _ in sheets if a > d])
        out.append((d, end))
        d = end + one
    return out


# ---- the join ------------------------------------------------------------------------------------------------------

def tips_of(sales: list, journals: list, days: dict, stores: dict, cash: set) -> tuple[list, list]:
    """(the tips, the journals whose sale is not among ``sales``). ``sales`` (name, opening, till, rang, server, on_date),
    ``journals`` (sale, mode, amount), ``days`` {till day: its own date}, ``stores`` {till profile: its store}, ``cash`` the modes
    of payment of type Cash. A tip is the server's on the check it paid, else whoever rang the sale's. What one person took
    in one way on one date of one till day comes as one row: a chain's day is 15,000 tips and a few hundred rows."""
    by_name = {s["name"]: s for s in sales if s.get("name")}
    sums: dict = {}
    loose = []
    for j in journals:
        s = by_name.get(text(j.get("sale")))
        if not s:
            loose.append(j)
        elif s.get("opening") in days and s.get("till") in stores:
            k = (stores[s["till"]], days[s["opening"]], text(s.get("on_date"))[:10], text(s.get("server")) or text(s.get("rang")), text(j.get("mode")) in cash)
            sums[k] = round(sums.get(k, 0.0) + num(j.get("amount")), 6)
    return [dict(zip(("store", "day", "on", "person", "cash"), k), amount=v) for k, v in sums.items() if v], loose


def taken_from(tips: list) -> tuple[dict, dict]:
    """({person: {other, cash, on: the dates of the sales}}, {date: {other, cash}}) of one store's week."""
    people: dict = {}
    by_day: dict = {}
    for t in tips:
        kind = "cash" if t["cash"] else "other"
        p = people.setdefault(t["person"], {"other": 0.0, "cash": 0.0, "on": set()})
        d = by_day.setdefault(t["day"], {"other": 0.0, "cash": 0.0})
        p[kind] = round(p[kind] + t["amount"], 6)
        d[kind] = round(d[kind] + t["amount"], 6)
        p["on"].add(t["on"])
    return people, by_day


def taken_on(sheet: dict) -> tuple[dict, dict]:
    """The same, as the sheet holds it: what a press goes by, which reads no sale."""
    people = {r["person"]: {"other": num(r.get("other_tips")), "cash": num(r.get("cash_tips")), "on": set(filter(None, text(r.get("tip_dates")).split(",")))}
              for r in sheet.get("shares") or [] if r.get("person") and (num(r.get("other_tips")) or num(r.get("cash_tips")))}
    return people, {str(r.get("day"))[:10]: {"other": num(r.get("other_tips")), "cash": num(r.get("cash_tips"))} for r in sheet.get("days") or []}


def seen(openings: list) -> str:
    """The till days of a week in one word: another closing, or another till day, gives another word."""
    rows = sorted(f"{o.get('name')} {o.get('pos_closing_entry') or ''}" for o in openings)
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()[:16] if rows else ""


# ---- the sheet -----------------------------------------------------------------------------------------------------

def names_words(names: list, most: int = 4) -> str:
    names = list(names)
    if len(names) > most:
        return ", ".join(names[:most]) + f" and {len(names) - most} more"
    return " and ".join([", ".join(names[:-1]), names[-1]]) if len(names) > 1 else "".join(names)


def _s(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def pct(x: float) -> str:
    return f"{x:g}%"


def work(sheet: dict, rule: dict, taken: dict, by_day: dict, shifts: list, openings: list, today: datetime.date, currency: str,
         settings: dict, company: str = "", final: str = "", listed: set | None = None) -> dict:
    """The sheet's fields and rows, worked out afresh; ``stops`` and ``people`` beside them, for the button.

    ``taken`` and ``by_day``: ``taken_from`` or ``taken_on``; ``shifts``: the week's at this store and those with no store;
    ``openings``: the week's till days at this store; ``final``: ``seen`` of the till days the tips were read after, once the
    week had ended and every one was closed; ``listed``: everyone on any store's rule."""
    end = day(sheet.get("week_to"))
    ended = bool(end and today > end)
    site, own = places(currency, settings)
    how = rule.get("how") if rule.get("how") in (HOURS, ROLES) else HOURS
    parts = [(text(r.get("tip_role")), num(r.get("percent"))) for r in rule.get("roles") or []] if how == ROLES else []
    on_rule = {r["person"]: r for r in rule.get("people") or [] if r.get("person")}
    pool = {p: text(r.get("in_pool")) for p, r in on_rule.items()}
    role = {p: text(r.get("tip_role")) for p, r in on_rule.items()}
    names = {p: text(r.get("person_name")) or p for p, r in on_rule.items()}
    share_cash = num(rule.get("share_cash"))

    hours: dict = {}
    covered: dict = {}
    wrong, strangers = [], 0
    for s in shifts:
        who, at = text(s.get("person")), text(s.get("store"))
        if not at:
            if who in pool:
                if pool[who] != NO:
                    wrong.append((s, NO_STORE))
            elif who not in (listed or set()):
                strangers += 1
            continue
        hours[who] = round(hours.get(who, 0.0) + num(s.get("hours")), 2)
        covered.setdefault(who, []).append((text(s.get("clock_in"))[:10], text(s.get("clock_out"))[:10] or "9999"))
        if pool.get(who) != NO:                 # the hours of someone who is not in the pool move no amount
            if text(s.get("status")) == "Clocked in" and not (ended or text(s.get("clock_in"))[:10] < f"{today}"):
                pass                            # on duty now: nothing to put right yet
            elif text(s.get("status")) == "Clocked in":
                wrong.append((s, STILL_IN))
            elif num(s.get("needs_review")):
                wrong.append((s, REVIEW))

    lines = [(text(r.get("person")), num(r.get("amount"))) for r in sheet.get("by_hand") or []]
    counted = {p: t["other"] + (t["cash"] if share_cash else 0) for p, t in taken.items()}
    got = share(how, hours, pool, role, counted, parts, lines, site, own)

    def money(x: float) -> str:
        return f"{x:,.{own}f}" if round(x, own) == round(x, site) else f"{x:,.{site}f}"

    everyone = sorted({*hours, *taken, *(p for p, _ in lines if p)})
    rows = [{"person": p, "tip_role": role.get(p, "") if pool.get(p) == YES else "", "in_pool": pool.get(p) or NO_ANSWER,
             "hours": hours.get(p, 0.0), "other_tips": taken.get(p, {}).get("other", 0.0), "cash_tips": taken.get(p, {}).get("cash", 0.0),
             "part": got["part"].get(p, 0.0), "by_hand": got["by_hand"].get(p, 0.0), "total": got["totals"].get(p, 0.0), "currency": currency,
             "tip_dates": ",".join(sorted(taken.get(p, {}).get("on", ())))} for p in everyone]
    still = [o for o in openings if text(o.get("status")) != "Closed"]
    dates = sorted({*by_day, *(str(o.get("posting_date"))[:10] for o in still)})
    out = {"company": company or sheet.get("company"), "currency": currency, "how_shared": how_words(how, parts, share_cash),
           "other_tips": round(sum(t["other"] for t in taken.values()), site), "cash_tips": round(sum(t["cash"] for t in taken.values()), site),
           "cash_left_out": 0.0 if share_cash else round(sum(t["cash"] for t in taken.values()), site),
           "added_by_hand": got["added"], "to_share": got["to_share"], "outside_pool": got["outside"], "shared": got["shared"],
           "not_shared": got["not_shared"], "shifts_count": len(wrong), "tips_complete": final,
           "days": [{"day": d, "other_tips": by_day.get(d, {}).get("other", 0.0), "cash_tips": by_day.get(d, {}).get("cash", 0.0),
                     "open_days": sum(1 for o in still if str(o.get("posting_date"))[:10] == d)} for d in dates],
           "shares": rows,
           "shifts": [{"shift": s.get("name"), "person": text(s.get("person")), "clocked_in": text(s.get("clock_in"))[:19], "why": why} for s, why in wrong]}

    # what stops it, in the order a manager puts it right
    stop = []
    if not ended:
        stop.append(f"The week ends on {day_words(end)}. The figures grow until then: press Check and send after that day.")
    elif still:
        tills = [f"{(text(o.get('till')) or text(o.get('pos_profile')))[:40]}, {day_words(day(o.get('posting_date')))}" for o in still]
        more = f" and {len(tills) - 2} more" if len(tills) > 2 else ""
        stop.append(f"{_s(len(still), 'till day is', 'till days are')} still open: {'; '.join(tills[:2])}{more}. "
                    f"Close {'it' if len(still) == 1 else 'them'}, then press Check and send again in an hour.")
    elif not final:
        stop.append("The last till day's tips are still coming in. Press Check and send again in an hour.")
    if ended and wrong:
        stop.append(f"{_s(len(wrong), 'shift needs', 'shifts need')} you: see Shifts to put right. Enter the missing Clocked out time, or correct "
                    "the time or the store. Untick Needs review, then press Check and send.")
    answer = [p for p in everyone if (hours.get(p) or p in taken) and pool.get(p) not in (YES, NO)]
    if answer:
        stop.append(f"{names_words([names.get(p, p) for p in answer])} {'needs' if len(answer) == 1 else 'need'} a Yes or No under In the "
                    "pool, in the Tip rule.")
    placed = [p for p in everyone if how == ROLES and (hours.get(p) or p in taken) and pool.get(p) == YES and not role.get(p)]
    if placed:
        stop.append(f"{names_words([names.get(p, p) for p in placed])} {'needs' if len(placed) == 1 else 'need'} a tip role, in the Tip rule.")
    if ended and how == HOURS and not any(hours.get(p) and pool.get(p) == YES for p in everyone):
        stop.append("Nobody in the pool has hours this week. Add the shifts in Retail Time Clock Entry, then press again.")
    if got["percents"] > 100:
        stop.append(f"The percents under Roles that get a share add up to {pct(got['percents'])}. Lower them in the Tip rule.")
    if got["not_shared"] < 0:
        stop.append(f"The lines added by hand give out {money(-got['not_shared'])} more than there is. For a tip the till did not take, "
                    "leave Staff member empty. To move money between people, add a minus line too.")
    below = [p for p in sorted(got["totals"]) if got["totals"][p] < 0]
    if below:
        stop.append(f"{names.get(below[0], below[0])}'s total is {money(got['totals'][below[0]])}. Make the minus line smaller.")

    # what is said, and stops nothing
    said = []
    if got["not_shared"] > 0 and got["percents"] <= 100:
        why = f" {names_words(got['empty_roles'])} {'has' if len(got['empty_roles']) == 1 else 'have'} a part and nobody with hours: if they worked, add their shift instead." if got["empty_roles"] else ""
        said.append(f"{money(got['not_shared'])} is on Not shared.{why} To give it to someone, add a line by hand with their name.")
    for p in sorted(taken):
        if pool.get(p) == NO:
            continue
        missing = [d for d in sorted(taken[p]["on"]) if not any(a <= d <= b for a, b in covered.get(p, []))]
        if missing:
            said.append(f"{names.get(p, p)} took tips on {names_words([day_words(day(d)) for d in missing], 2)} and has no shift then.")
    if how == ROLES:
        for p in everyone:
            if hours.get(p) and pool.get(p) == YES and role.get(p) and not got["totals"].get(p) and role[p] not in dict(parts):
                said.append(f"{names.get(p, p)} has {hours[p]:g} hours and gets nothing: {names.get(p, p)} took no tips, and {role[p]} is not under Roles that get a share.")
    absent = [names[p] for p in sorted(pool) if pool[p] == YES and not hours.get(p)] if ended else []
    if absent:
        said.append(f"In the pool with no hours this week: {names_words(absent)}. If they worked, add the shift in Retail Time Clock Entry.")
    if strangers:
        said.append(f"{_s(strangers, 'shift', 'shifts')} this week {'names' if strangers == 1 else 'name'} no store, and "
                    f"{'its person is' if strangers == 1 else 'their people are'} on no Tip rule: look in Retail Time Clock Entry.")
    out["what_next"] = "\n".join(stop) or "Look the shares over, then press Check and send."
    out["worth_knowing"] = "\n".join(said)
    return {"body": out, "stops": stop, "paid": sum(1 for v in got["totals"].values() if v), "money": money}


def how_words(how: str, parts: list, share_cash) -> str:
    said = HOURS if how == HOURS else f"{ROLES}: {', '.join(f'{r} {pct(x)}' for r, x in parts) or 'no role has a part'}; the rest to whoever took the tips"
    return said + ("" if share_cash else ". Cash tips left out")


def _same(k: str, a, b) -> bool:
    if k in MONEY:
        return abs(num(a) - num(b)) < 0.0005
    a, b = ("" if v is None else str(v).strip() for v in (a, b))
    return a[:19] == b[:19] if k == "clocked_in" else a == b


def changed(sheet: dict, body: dict) -> bool:
    """Whether the sheet would read otherwise: an unchanged pass writes nothing."""
    if any(not _same(k, sheet.get(k), body[k]) for k in FIGURES):
        return True
    for t in TABLES:
        old, new = sheet.get(t) or [], body[t]
        if len(old) != len(new) or any(not _same(k, o.get(k), v) for o, n in zip(old, new) for k, v in n.items()):
            return True
    return False


def moved(sheet: dict, body: dict) -> bool:
    """Whether a person's amount, or what is on *Not shared*, is another than the sheet shows."""
    was, now = ({r["person"]: num(r.get("total")) for r in d.get("shares") or [] if num(r.get("total"))} for d in (sheet, body))
    return any(abs(was.get(p, 0) - now.get(p, 0)) >= 0.0005 for p in {*was, *now}) or not _same("not_shared", sheet.get("not_shared"), body["not_shared"])


def state_words(sheet: dict) -> str:
    """The sheet's state as Desk shows it: the app's own without its prefix, the retailer's as they named it."""
    return str(sheet.get("workflow_state") or DRAFT).removeprefix(PREFIX + " ")[:40]


# ---- the rule ------------------------------------------------------------------------------------------------------

def rule_update(rule: dict, people: set, today: datetime.date) -> dict:
    """What the app adds to a store's rule, or {}: everyone who worked or took a tip there and is not on it, with no answer,
    and the day its first sheet starts (settled once that day has come)."""
    out: dict = {}
    have = rule.get("people") or []
    new = sorted(p for p in people - {r.get("person") for r in have} if p)
    if new:
        out["people"] = [{k: r.get(k) for k in ("name", "person", "in_pool", "tip_role")} for r in have] + [{"person": p} for p in new]
    if first_sheet(rule, today) != day(rule.get("first_sheet_from")):
        out["first_sheet_from"] = first_sheet(rule, today).isoformat()
    return out
