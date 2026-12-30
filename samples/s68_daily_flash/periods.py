"""S68 — *Sales against target*: a week's, a month's or a season's sales of each store against its targets and last year (the pure core).

One record a company and period, *PP FLS Period*. The app makes each week's and each month's by itself, a week from the day the
site's own setting starts one, a month as the retailer's trading calendar has it where the site keeps one (0.9: ``calendar_of``); a season is a record someone makes with a name and two dates. The figures are the daily flashes' own (their store lines), added up as they stand, approved or
not yet: nothing is read from the sales again. ``figures`` compares only what can be compared: the sales of the days that had a
target with those targets (*Of target*, and *Behind or ahead* in money), and the stores are written furthest behind first. *At this
rate* is the whole period's target times the share so far: arithmetic, not a forecast. *Last two weeks* (0.8) is each store's share in the
two last whole weeks, read from the weeks' own records. *Same stores* adds up the flashes' like-for-like
lines, so a store counts on the days it sold both this year and last, and a day it was shut counts on neither side.
"""

from __future__ import annotations

import datetime

import fls

HEADS = ("currency", "sales", "target", "vs_target", "target_whole", "to_sell", "days_held", "days_over", "summary", "against", "at_rate",
         "last_year", "vs_last_year", "same_sales", "same_last_year", "vs_same", "kind", "stores_behind", "two_weeks")
COLUMNS = ("store", "sales", "target", "vs_target", "target_whole", "to_sell", "area", "against", "at_rate", "last_year", "vs_last_year", "two_weeks")
SINCE_0_5 = {"area", "against", "at_rate", "last_year", "vs_last_year", "same_sales", "same_last_year", "vs_same"}      # a site not yet
#                                                                  updated has none of these fields, and drops them on a save
SINCE_0_6 = {"kind", "stores_behind"}
WEEK, MONTH, SEASON = "Week", "Month", "Season"
TRADING = (28, 35, 42)      # the days of a trading period: four weeks or five, and a year's 53rd week joins its last
BY_MONTH = "Calendar months"         # the trading calendar's pattern where the retailer set none
WEEKS = 8                 # the week of yesterday and the seven before it: a store's trend is there on the day of the update
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
NO_TARGET, NOT_YET, NO_LAST_YEAR = "No target", "No target yet", "No last year"      # words, where a number would read 0
NO_FIGURE = "No figure"   # a note on a store the period holds no line of
NONE = "None"             # no share in either of the last two weeks: never empty, so a period worked out before 0.8 is told by it
BACKWARDS = "The last day is before the first: correct the dates."
EMPTY = "No daily flash is held for these days yet."


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _r(x: float) -> float:
    return round(x, 6)


def pct(part: float, whole: float) -> str:
    return f"{part / whole * 100:.1f}%" if whole else ""


def month_of(day: datetime.date) -> tuple:
    """(*December 2026*, its first day, its last)."""
    first = day.replace(day=1)
    last = (first + datetime.timedelta(days=32)).replace(day=1) - datetime.timedelta(days=1)
    return f"{MONTHS[day.month - 1]} {day.year}", first, last


def calendar_of(answer: dict) -> tuple:
    """(the day its weeks start on, its period as ``month_of`` gives a month, or None) from the site's answer to *trading_day*. None on
    calendar months, which this app names itself, in one language whoever asks."""
    day = lambda x: datetime.date.fromisoformat(str(x)[:10])        # noqa: E731
    p = answer.get("period") or {}
    return DAYS[day(answer["week"]["start"]).weekday()], (
        None if answer.get("pattern") in (None, "", BY_MONTH) else (p["label"], day(p["start"]), day(p["end"])))


def weeks_of(day: datetime.date, starts: str) -> list:
    """The week ``day`` is in and the ones before it, newest first, each as (*Week of 21 Dec 2026*, its first day, its last).
    ``starts``: the day a week starts on, as the site's System Settings name it (iVendNext's own default is Sunday)."""
    back = (day.weekday() - DAYS.index(starts if starts in DAYS else "Sunday")) % 7
    firsts = [day - datetime.timedelta(days=back + 7 * i) for i in range(WEEKS)]
    return [(f"Week of {short(f)}", f, f + datetime.timedelta(days=6)) for f in firsts]


def short(day: datetime.date) -> str:
    return f"{day.day} {MONTHS[day.month - 1][:3]} {day.year}"


def last_two(upto: datetime.date, starts: str) -> list:
    """The two last whole weeks that ended by ``upto``, the older first."""
    return [w for w in weeks_of(upto, starts) if w[2] <= upto][1::-1]


def shares_of(period: dict) -> dict:
    """{store: its share of target} of one week's record, and the company's under ""."""
    return {"": period.get("vs_target"), **{x.get("store"): x.get("vs_target") for x in period.get("lines") or []}}


def add_weeks(new: dict, weeks: list) -> None:
    """*Last two weeks* on a period's figures and on each line: *82.7%, then 74.8%*. ``weeks``: (its name, ``shares_of`` it) for each, the older
    first; a week the app holds no record of, and one with no target for the store, reads *none*."""
    def both(store):
        got = [x if "%" in (x or "") else "none" for x in (shares.get(store) for _, shares in weeks)]
        return ", then ".join(got) if any(x != "none" for x in got) else NONE
    for x in new["lines"]:
        x["two_weeks"] = both(x["store"])
    new["two_weeks"] = both("")
    if new["two_weeks"] != NONE:
        new["summary"] += " Of target in the last two whole weeks: " + ", ".join(f"{shares.get('') if '%' in (shares.get('') or '') else 'none'} in the {name[0].lower()}{name[1:]}" for name, shares in weeks) + "."


def starts_on(first: datetime.date, starts: str) -> bool:
    """Whether a week that begins on ``first`` begins on the site's own first day."""
    return DAYS[first.weekday()] == (starts if starts in DAYS else "Sunday")


def kind_of(first: datetime.date, last: datetime.date, starts: str, ours: bool, now: tuple | None = None, yesterday: datetime.date | None = None) -> str:
    """What a period is: seven days that the app made, or that start on the site's own first day; a whole calendar month; or any other
    dates. So a sale of seven days from a Friday that someone named stays a season. ``now``: the trading calendar's period of yesterday,
    where the retailer keeps one. What runs now is the month only if it is that period, or a calendar month where there is none, or a store
    would be behind in two months at once after the calendar changed. One that is over stays what it was, the app's own trading periods too."""
    if (last - first).days == 6 and (ours or starts_on(first, starts)):
        return WEEK
    running = yesterday is None or last >= yesterday
    if now and running:
        return MONTH if (first, last) == now[1:] else SEASON
    return MONTH if (first, last) == month_of(first)[1:] or (ours and not running and (last - first).days + 1 in TRADING) else SEASON


def growth(now: float, before: float) -> str:
    return f"{(now - before) / before * 100:+.1f}%" if before > 0 else ""


def areas_of(warehouses: list) -> dict:
    """{store: the name of the group it sits in}, from the company's warehouses, groups and stores alike (``name``, ``warehouse_name``,
    ``parent_warehouse``, ``is_group``). A store right under the company's top group has no area: every store would read the same."""
    groups = {w["name"]: w for w in warehouses if w.get("is_group")}
    out = {}
    for w in warehouses:
        if not w.get("is_group"):
            g = groups.get(w.get("parent_warehouse")) or {}
            out[w["name"]] = (g.get("warehouse_name") or g.get("name") or "") if g.get("parent_warehouse") else ""
    return out


def figures(name: str, first: datetime.date, last: datetime.date, yesterday: datetime.date, currency: str, sold: list,
            on_target: list, whole: list, days: int, same: list | None = None, areas: dict | None = None, more: str = "") -> dict:
    """The record's fields, but for its kind, and its lines. ``sold``: by store, the flashes' ``sales``, ``target`` and ``last_year`` added up over the
    period's days so far; ``on_target``: by store, the ``sales`` of the days that had a target; ``whole``: by store, the ``amount`` of
    every target of the period; ``days``: how many days so far have a flash; ``same``: by store, the ``sales`` and ``last_year`` of its
    like-for-like days; ``areas``: {store: its area}; ``more``: the sentence on days with more than one target (``fls.more_than_one``)."""
    if last < first:
        return {**{k: "" if k in ("currency", "vs_target", "vs_last_year", "vs_same", "kind") else 0 for k in HEADS}, "summary": BACKWARDS, "lines": []}
    none = {"sales": 0.0, "target": 0.0, "last_year": 0.0, "on": 0.0, "whole": 0.0}
    by = {r["store"]: {**none, **{k: _num(r.get(k)) for k in ("sales", "target", "last_year")}} for r in sold if r.get("store")}
    for rows, key, field in ((on_target, "on", "sales"), (whole, "whole", "amount")):
        for r in rows:
            if r.get("store"):
                by.setdefault(r["store"], dict(none))[key] += _num(r.get(field))
    over = last <= yesterday

    def against(v):         # what the days with a target sold, less those targets; and where the period ends at that rate, or ended
        rate = v["sales"] if over else round(v["whole"] * v["on"] / v["target"]) if v["target"] else 0
        return {"vs_target": pct(v["on"], v["target"]), "against": _r(v["on"] - v["target"]) if v["target"] else 0.0,
                "at_rate": _r(rate), "vs_last_year": growth(v["sales"], v["last_year"])}
    lines = []
    for s, v in sorted(by.items(), key=lambda x: (not x[1]["target"], x[1]["on"] - x[1]["target"] if x[1]["target"] else 0, x[0])):
        if any(v.values()):
            f = against(v)
            lines.append({"store": s, "sales": _r(v["sales"]), "target": _r(v["target"]), **f, "vs_target": f["vs_target"] or (NOT_YET if v["whole"] else NO_TARGET),
                          "target_whole": _r(v["whole"]), "to_sell": 0.0 if over or not v["whole"] else _r(max(v["whole"] - v["sales"], 0)),
                          "area": (areas or {}).get(s, ""), "last_year": _r(v["last_year"]), "vs_last_year": f["vs_last_year"] or NO_LAST_YEAR})
    total = {k: sum(v[k] for v in by.values()) for k in none}
    alike = {k: sum(_num(r.get(k)) for r in same or []) for k in ("sales", "last_year")}
    out = {"currency": currency, "sales": _r(total["sales"]), "target": _r(total["target"]), **against(total),
           "target_whole": _r(total["whole"]), "to_sell": _r(sum(x["to_sell"] for x in lines)),
           "days_held": days, "days_over": max((min(last, yesterday) - first).days + 1, 0), "last_year": _r(total["last_year"]),
           "same_sales": _r(alike["sales"]), "same_last_year": _r(alike["last_year"]), "vs_same": growth(alike["sales"], alike["last_year"]), "lines": lines,
           "stores_behind": sum(1 for x in lines if x["against"] <= -0.005)}
    out["summary"] = (summary_of(name, out, (last - first).days + 1) if days else EMPTY) + more
    return out


def more_than_one(pairs: list, yesterday: datetime.date) -> str:
    """The sentence on a period with more than one target for a store and day. ``pairs``: (store, day), the days in order; more than a
    sentence names are said by day, since a whole file loaded twice is there for every store. A flash already made may still hold both,
    and once the wrong target is deleted nothing names its day: so the reader notes the days first."""
    days = list(dict.fromkeys(datetime.date.fromisoformat(d) for _, d in pairs))
    names = [f"{s} on {short(datetime.date.fromisoformat(d))}" for s, d in pairs] if len(pairs) <= fls.NAMED else [short(d) for d in days]
    delete = "An Accounts Manager deletes the wrong one in Daily flash target"
    made = bool(days) and days[0] <= yesterday
    return fls.more_than_one(names, f"Note the days. {delete}; then press Work out again on each flash already made for them, an approved one reopened first." if made else f"{delete}.")


def standing(lines: list, store: str) -> tuple:
    """(behind or ahead, of target) of one store among a period's lines."""
    x = next((x for x in lines or [] if x.get("store") == store), {})
    return _num(x.get("against")), x.get("vs_target") or NO_FIGURE


def then_of(period: dict, store: str) -> dict:
    """What a note on ``store`` was written against: the figures of the period's record as it stood, which are *now*'s too until they move,
    and the last day they count."""
    against, share = standing(period.get("lines"), store)
    first, days = str(period.get("from_date") or "")[:10], int(_num(period.get("days_over")))
    upto = (datetime.date.fromisoformat(first) + datetime.timedelta(days=days - 1)).isoformat() if first and days and share != NO_FIGURE else None
    return {"against": against, "vs_target": share, "counted_to": upto, "against_now": against, "vs_target_now": share, "then_words": in_words(against, share, False), "now_words": in_words(against, share), "filed": 1}


def in_words(against: float, share: str, both: bool = True) -> str:
    """A note's figure for the list, where a number not filled in yet would read 0: *25,243 behind, 78.3%*, or the money alone."""
    if "%" not in (share or ""):
        return share or NO_FIGURE
    money = f"{f'{abs(against):,.0f}' if abs(against) >= 0.5 else 'Less than 1'} {'ahead' if against > 0 else 'behind'}" if abs(against) >= 0.005 else "Just on it"
    return f"{money}, {share}" if both else money


def summary_of(name: str, f: dict, length: int) -> str:
    cur = f" {f['currency']}" if f["currency"] else ""
    over = f["days_over"] >= length
    s = f"{name}{', finished' if over else ', day %d of %d' % (f['days_over'], length)}: sales {f['sales']:,.2f}{cur}"
    if f["vs_target"]:
        gap = f["against"]
        s += f", {f['vs_target']} of the target on the days that had one, " + (
            f"{abs(gap):,.2f}{cur} {'ahead' if gap > 0 else 'behind'}" if abs(gap) >= 0.005 else "just on it")
        s += f". Stores behind: {f['stores_behind']} of {sum(1 for x in f['lines'] if x['target'])}"
        if not over:
            gap = f["at_rate"] - f["target_whole"]
            s += f". At this rate it ends at {f['at_rate']:,.0f}{cur}, " + (
                f"{abs(gap):,.0f}{cur} {'ahead of' if gap > 0 else 'behind'} its" if abs(gap) >= 0.5 else "just on its") + f" target of {f['target_whole']:,.2f}{cur}"
    else:
        s += ", with no target" + ("" if over else " so far")
    if f["vs_last_year"]:
        s += f". On last year {f['vs_last_year']}" + (f", same stores {f['vs_same']}" if f["vs_same"] else "")
    gap = f["days_over"] - f["days_held"]
    return s + "." + (f" {gap} day{' has' if gap == 1 else 's have'} no daily flash." if gap > 0 else "")


def changed(doc: dict, new: dict) -> bool:
    """Whether the new figures differ from the record's. A site not yet updated has no field of 0.5's or 0.6's, and its periods would be written
    again every hour: it is told by a number field, which a record holds as 0 where a text one that is empty is left out."""
    skip = set() if "last_year" in doc else SINCE_0_5
    skip = skip if "stores_behind" in doc else skip | SINCE_0_6
    skip = skip if "two_weeks" in new else skip | {"two_weeks"}       # the caller adds it where the site has the field

    def same(a, b):
        return abs(_num(a) - b) < 0.005 if isinstance(b, (int, float)) else (a or "") == b
    if not all(same(doc.get(k), new[k]) for k in HEADS if k not in skip):
        return True
    old = doc.get("lines") or []
    return len(old) != len(new["lines"]) or any(not all(same(o.get(c), n[c]) for c in COLUMNS if c not in skip) for o, n in zip(old, new["lines"]))
