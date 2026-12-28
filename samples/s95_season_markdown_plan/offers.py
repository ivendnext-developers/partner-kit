"""S95 — *Season markdown plan*: from an approved plan to the tills, with no call to anything (standard library only).

THE TILLS FOLLOW THE PLAN AS LAST APPROVED. ``freeze`` makes the copy of a plan as somebody approved it; everything the app does to a
till or tells a store reads that copy and never the tables a person edits. ``wanted`` gives the promotions of a copy, one for each
step (in parts of ``ROWS`` rows), each with its own dates, so nothing has to happen on a step's day: a till that is offline that
morning changes price by the dates it already holds.

``in_order`` puts the saves of a changed plan in an order in which, whichever of them fails, every day charges what one of the two
approved plans charges that day.
"""

from __future__ import annotations

import datetime
import hashlib
import json

import mdp

ROWS = 500                       # rows in one promotion: saved in half a second, 40 stores with it, on our test bench
TRIES = 4000                     # looks for an order of saves; past it, the plain one
FIRST, SPAN = 8000, 10           # its place among the chain's offers: before one nobody ordered (9999), the deeper step first
WEEK = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
ONE = datetime.timedelta(days=1)
BUY, GET, AT, DAYS = "table_buy_items", "table_get_items", "table_applicable_source", "table_applicability"
SHAPE = {"promotion_type": "Bonus Buys", "discount_type": "Percent", "discount_percent": 0, "apply_on_item_scan": 1, "minimum_quantity": 1, "minimum_bill_amount": 0, "can_repeat_in_transaction": 1,
         "exclude_discounted_items": 1, "lowest_value": 0, "has_valid_date": 1, "has_valid_time": 0, "buy_optional_count": 1, "get_optional_count": 1, "is_apply_once": 0, "maximum_redemption_count": 0, "get_item_at_fixed_price": 0}


# ---- the plan as it was approved ---------------------------------------------------------------------------------------

def typed(doc: dict) -> str:
    """A mark of everything a person typed on a plan: what was checked is what is set up, or nothing is."""
    lines = sorted([str(ln.get("item")), mdp.Plan.starts(ln), *(mdp.text(ln.get(f"own_{n}")) for n in range(1, mdp.STEPS + 1))] for ln in doc.get("lines") or [])
    steps = [[str(mdp.day(s.get("from_date"))), mdp.num(s.get("percent"))] for s in doc.get("steps") or []]
    return hashlib.sha256(json.dumps([mdp.text(doc.get("plan_title")), str(mdp.day(doc.get("last_day"))), sorted(str(s.get("store")) for s in doc.get("stores") or []), steps, lines]).encode()).hexdigest()[:32]


def read(doc: dict) -> dict:
    """The copy a plan holds, or an empty one."""
    try:
        got = json.loads(doc.get("as_approved") or "{}")
    except ValueError:
        return {}
    return got if isinstance(got, dict) else {}


def freeze(plan: mdp.Plan, work: mdp.Work, got: dict, was: dict, today: datetime.date, by: str) -> dict:
    """The copy of ``plan`` as approved on ``today``, with the lines and stores that were on it before (``past_…``): what they sold is still the plan's. A step that has started keeps its start. Of the steps whose day has passed without
    being on the tills, the latest starts today; one before it is not run."""
    began = {s["n"]: s["first"] for s in was.get("steps") or [] if s.get("first") and mdp.day(s["first"]) <= today}
    steps = [{"n": s.n, "date": s.first.isoformat(), "percent": s.percent, "first": began.get(s.n) or max(s.first, today).isoformat()} for s in plan.steps]
    for a, b in zip(steps, steps[1:]):                    # several days passed before the yes, or a step moved up to the day the one before it began
        if a["first"] >= b["first"]:
            a["first"] = None
    lines, prices = {}, {}
    for ln, row in got["lines"]:
        off = [0.0 if work.not_marked(ln["item"]) else plan.off(ln, s) for s in plan.steps]
        lines[ln["item"]] = off
        prices[ln["item"]] = [row["ticket_price"], *(row[f"price_{s.n}"] for s in plan.steps)]
    past = {k: was.get(k) or {} for k in ("lines", "names", "past_lines", "past_names")}
    return {"past_lines": {i: x for i, x in {**past["past_lines"], **past["lines"]}.items() if i not in lines}, "past_names": {**past["past_names"], **past["names"]},
            "past_stores": [s for s in dict.fromkeys([*(was.get("past_stores") or []), *(was.get("stores") or [])]) if s not in work.stores], "title": mdp.text(plan.doc.get("plan_title")), "stores": list(work.stores), "last": plan.last.isoformat(), "steps": steps, "lines": lines, "prices": prices, "names": {i: work.called(i) for i in lines}, "by": by, "on": today.isoformat(),
            **({"eve": was["eve"]} if "eve" in was else {})}


def runs(copy: dict) -> list:
    """[(step, first day, last day)] of the steps that run, in order."""
    on = [s for s in copy.get("steps") or [] if s.get("first")]
    out = []
    for s, nxt in zip(on, [*on[1:], None]):
        out.append((s, mdp.day(s["first"]), mdp.day(nxt["first"]) - ONE if nxt else mdp.day(copy["last"])))
    return out


def begun(copy: dict, today: datetime.date) -> datetime.date | None:
    """The first day anything of the plan was on the tills, or None before it."""
    firsts = [a for _s, a, _b in runs(copy) if a <= today]
    return min(firsts) if firsts else None


# ---- what stands in the way of a plan that is on the tills, or beside another ------------------------------------------------

def in_the_way(plan: mdp.Plan, work: mdp.Work, was: dict, others: list, today: datetime.date) -> list:
    """The two checks that need an approved plan's copy: a step that has started, and an item on another approved plan.
    ``others``: [(title, copy)]."""
    out, now = [], {s.n: s for s in plan.steps}
    for s in was.get("steps") or []:
        if not s.get("first") or mdp.day(s["first"]) > today:
            continue
        said, mine = mdp.said(mdp.day(s["first"])), now.get(s["n"])
        if not mine:
            out.append(f"Step {s['n']} started on {said}, and it is not on the plan any more. Put it back, or stop the plan.")
        elif mine.first and mine.first.isoformat() != s["date"] and any(x.first and x.first.isoformat() == s["date"] for x in plan.steps):
            out.append(f"Step {s['n']} started on {said}, and it is step {next(x.n for x in plan.steps if x.first and x.first.isoformat() == s['date'])} now. Put back the step you took out before it, or take out the one you added.")
        elif mine.first and mine.first.isoformat() != s["date"]:
            out.append(f"Step {s['n']} started on {said}: its first day can no longer change. Put {mdp.said(mdp.day(s['date']), True)} back. You may change its percentage or its lines, or stop the plan.")
    first = min((s.first for s in plan.steps if s.first), default=None)
    if not first or not plan.last:
        return out
    mine = {}
    for ln in plan.lines:
        mine[ln.get("item")] = ln.get("item")
        for c in work.sizes.get(ln.get("item")) or []:
            mine[c] = ln.get("item")
        if of := work.style_of(ln.get("item")):
            mine[of] = ln.get("item")
    for title, copy in others:
        its = runs(copy)
        if not its or its[0][1] > plan.last or its[-1][2] < max(first, today):
            continue
        at = [s for s in work.stores if s in set(copy["stores"])]
        for item in dict.fromkeys(mine[i] for i in copy["lines"] if i in mine) if at else ():
            out.append(f"{work.called(item)} is also on the plan \"{title}\" at {len(at)} of these stores in these dates. Take it off this plan, or change that one.")
    return out


def _moved(was: str, now: str) -> str:
    return f"{was or 'none'} becomes {now or 'none'}"


def changes(was: dict, now: dict) -> list:
    """What changes from the plan on the tills, for whoever approves it: steps, lines and stores."""
    if not was:
        return []
    out = []
    old, new = ({s["n"]: s for s in c["steps"]} for c in (was, now))
    for n in sorted({*old, *new}):
        a, b = old.get(n), new.get(n)
        if not a or not b:
            out.append(f"Step {n} is {'new: ' + mdp.pct(b['percent']) + ' off from ' + mdp.said(mdp.day(b['date'])) if b else 'taken out'}.")
            continue
        if a["date"] != b["date"]:
            out.append(f"Step {n} starts on {mdp.said(mdp.day(b['date']))}, not {mdp.said(mdp.day(a['date']))}.")
        if a["percent"] != b["percent"]:
            out.append(f"Step {n}: {_moved(mdp.pct(a['percent']), mdp.pct(b['percent']))}.")
    if was["last"] != now["last"]:
        out.append(f"The last day is {mdp.said(mdp.day(now['last']))}, not {mdp.said(mdp.day(was['last']))}.")
    for words, a, b in (("added", was, now), ("taken out", now, was)):
        if more := [s for s in b["stores"] if s not in set(a["stores"])]:
            out.append(f"{mdp.many(len(more), 'store')} {words}: {mdp.names(more, 10)}.")
    for words, a, b in (("added", was, now), ("taken off, back at the ticket price", now, was)):
        if more := [b["names"].get(i) or i for i in b["lines"] if i not in a["lines"]]:
            out.append(f"{mdp.many(len(more), 'line')} {words}: {mdp.names(more, 10)}.")
    for i, off in now["lines"].items():
        had = was["lines"].get(i)
        for s in now["steps"]:
            a = had[s["n"] - 1] if had and s["n"] <= len(had) else None
            b = off[s["n"] - 1]
            if a is None:                                        # a new line, or a new step: its own percentage alone is news
                if b != s["percent"]:
                    out.append(f"{now['names'].get(i) or i} at step {s['n']}: {mdp.pct(b) if b else 'not marked down'}.")
                continue
            follows = s["n"] in old and a == old[s["n"]]["percent"] and b == s["percent"]
            if a != b and not follows:                           # it moved with the step: said once, of the step
                out.append(f"{now['names'].get(i) or i} at step {s['n']}: {_moved(mdp.pct(a) if a else '', mdp.pct(b) if b else '')}.")
    return out or ["Nothing changes at the tills."]


# ---- the promotions ----------------------------------------------------------------------------------------------------

def rows_of(copy: dict, n: int, units: dict) -> dict:
    """{(size, unit): percent} of step ``n``. ``units``: {a line's item: {size: [its units]}}. A till matches the unit by its name, so an
    item sold by the pack has a row for the pack too."""
    return {(c, u): off[n - 1] for item, off in copy["lines"].items() if n <= len(off) and off[n - 1] for c, us in (units.get(item) or {}).items() for u in us}


def _off(rows: dict) -> str:
    """*30% off*, or *30% to 40% off* where the rows differ: from release 27.1.0 a cashier reads it on the item's card, and a shopper on a price checker."""
    least, most = min(rows.values()), max(rows.values())
    return f"{mdp.pct(least) + ' to ' if least != most else ''}{mdp.pct(most)} off"


def wanted(name: str, copy: dict, units: dict, had: dict, today: datetime.date) -> dict:
    """{a promotion's id: what it must hold}, for each step that is not over. ``had``: the plan's promotions as they stand. An item keeps
    the part it is in, and a promotion its place in the chain's order of offers."""
    out = {}
    for s, first, last in runs(copy):
        if last < today or last < first:
            continue
        rows, start = rows_of(copy, s["n"], units), f"{name}-S{s['n']}-"
        of = {c: pid for pid, w in had.items() if pid.startswith(start) for c, _u in w["rows"]}
        parts: dict = {}
        by: dict = {}
        for (c, u), p in sorted(rows.items()):
            by.setdefault(c, {})[(c, u)] = p
        for c, its in sorted(by.items(), key=lambda x: (x[0] not in of, x[0])):       # those that have a part first
            pid = of.get(c)
            if not pid or len(parts.get(pid) or {}) + len(its) > ROWS:
                k = 1
                while len(parts.get(pid := f"{start}{k}") or {}) + len(its) > ROWS:
                    k += 1
            parts.setdefault(pid, {}).update(its)
        for pid, its in parts.items():
            out[pid] = {"id": pid, "description": f"{copy['title'][:100]}: {_off(its)}", "start_date": first.isoformat(), "end_date": last.isoformat(), "active": 1,
                        "sequence_number": had[pid]["sequence_number"] if pid in had else FIRST + round((100 - s["percent"]) * SPAN), "stores": frozenset(copy["stores"]), "rows": its}
    return out


def _get(c: str, u: str, p: float) -> dict:
    return {"source_type": "Item", "source_type_internal": "Item", "source_key": c, "uom": u, "quantity": 1, "discount_type": "Percent", "discount": p, "is_mandatory": 0}


def body(w: dict) -> dict:
    """A promotion as the record API takes it: any item bought, the named items marked down, at its stores, between its dates. BOTH dates
    always: a save that names one alone is refused (HTTP 500)."""
    return {**{k: w[k] for k in ("id", "description", "start_date", "end_date", "active", "sequence_number")}, **SHAPE,
            AT: [{"source_type": "Warehouse", "source": s} for s in sorted(w["stores"])],
            DAYS: [{"day": d, "enabled": 1, "start_time": "00:00:00", "end_time": "23:59:59"} for d in WEEK],
            BUY: [{"source_type": "", "source_key": "", "quantity": 1, "is_mandatory": 0, "discount_type": "Percent", "discount": 0}],
            GET: [_get(c, u, p) for (c, u), p in sorted(w["rows"].items())]}


def untick(w: dict) -> dict:
    return {"active": 0, "start_date": w["start_date"], "end_date": w["end_date"]}


def _hour(t) -> str:
    return ":".join(x.zfill(2) for x in str(t or "").split(".")[0].split(":"))


def stands(doc: dict) -> dict:
    """A promotion as the site holds it, in ``wanted``'s own shape, with ``odd`` where a person changed something that no step needs
    changed: its days, its hours, what must be bought."""
    get, buy, days = doc.get(GET) or [], doc.get(BUY) or [], doc.get(DAYS) or []
    whole = all(mdp.num(r.get("quantity")) == 1 and r.get("source_type") == "Item" and r.get("discount_type") == "Percent" and not mdp.num(r.get("is_mandatory")) for r in get)
    any_item = len(buy) == 1 and not buy[0].get("source_key") and not buy[0].get("source_type") and mdp.num(buy[0].get("quantity")) == 1 and not mdp.num(buy[0].get("is_mandatory"))
    all_week = {r.get("day") for r in days if mdp.num(r.get("enabled")) and _hour(r.get("start_time")) == "00:00:00" and _hour(r.get("end_time")) == "23:59:59"} == set(WEEK)
    shape = all((mdp.num(doc.get(k)) == v if isinstance(v, int) else doc.get(k) == v) for k, v in SHAPE.items())
    at = [r for r in doc.get(AT) or [] if r.get("source_type") == "Warehouse"]
    return {"id": doc["name"], "description": doc.get("description") or "", "start_date": str(doc.get("start_date") or "")[:10], "end_date": str(doc.get("end_date") or "")[:10], "active": int(mdp.num(doc.get("active"))),
            "sequence_number": int(mdp.num(doc.get("sequence_number"))), "stores": frozenset(r["source"] for r in at), "rows": {(r.get("source_key"), r.get("uom")): mdp.num(r.get("discount")) for r in get},
            "odd": not (whole and any_item and all_week and shape and len(at) == len(doc.get(AT) or []))}


def same(had: dict, want: dict) -> bool:
    return not had.get("odd") and all(had[k] == want[k] for k in ("description", "start_date", "end_date", "active", "stores", "rows"))


def to_write(had: dict, want: dict, today: datetime.date) -> list:
    """The ids that differ: one to make or put right, or one still ticked that the copy does not name (a step that is over is left as it
    ran)."""
    return [p for p in sorted({*had, *want}) if (not same(had[p], want[p]) if p in had and p in want else p in want or (had[p]["active"] and had[p]["end_date"] >= today.isoformat()))]


# ---- the order of the saves ----------------------------------------------------------------------------------------------

def _alike(had: dict, want: dict) -> tuple[dict, dict]:
    """The same promotions with one store and one row for all those that no save tells apart, so that a large plan is as quick to look
    through as a small one."""
    every = [*had.values(), *want.values()]
    stores = {tuple(s in w["stores"] for w in every): s for s in set().union(*(w["stores"] for w in every))}
    rows = {tuple(w["rows"].get(r) for w in every): r for r in set().union(*(w["rows"] for w in every))}
    keep_s, keep_r = set(stores.values()), set(rows.values())

    def few(x):
        return {p: {**w, "stores": w["stores"] & keep_s, "rows": {r: v for r, v in w["rows"].items() if r in keep_r}} for p, w in x.items()}
    return few(had), few(want)


def charged(live: dict, d: str) -> dict:
    """{(store, size, unit): the percent a till takes off on a day}: the offer with the lowest number, as a till picks it."""
    out: dict = {}
    for w in sorted((w for w in live.values() if w["active"] and w["start_date"] <= d <= w["end_date"]), key=lambda w: (-w["sequence_number"], w["id"])):
        for s in w["stores"]:
            out.update({(s, *r): p for r, p in w["rows"].items()})
    return out


def in_order(had: dict, want: dict, today: datetime.date) -> list:
    """The ids to write, in an order in which whatever fails, every day from today on charges what one of the two approved plans charges
    that day. Where none is found: what is made or made longer first, the deepest first; what is shortened or unticked last."""
    change = to_write(had, want, today)
    if len(change) < 2:
        return change
    a, b = _alike(had, want)
    now, end = today.isoformat(), max(w["end_date"] for w in (*a.values(), *b.values()))
    marks = sorted({now, *(d for w in (*a.values(), *b.values()) for d in (w["start_date"], (mdp.day(w["end_date"]) + ONE).isoformat() if w["end_date"] else now) if now <= d <= end)})       # days between two marks are alike
    was, will = {d: charged(a, d) for d in marks}, {d: charged(b, d) for d in marks}
    tries = [TRIES]

    def holds(live) -> bool:
        tries[0] -= 1
        for d in marks:
            on = charged(live, d)
            if any(on.get(k) not in (was[d].get(k), will[d].get(k)) for k in {*on, *was[d], *will[d]}):
                return False
        return True

    def walk(live, left):
        if not left:
            return []
        for p in left:
            if tries[0] <= 0:
                return None
            nxt = {**live, p: b[p] if p in b else {**a[p], "active": 0}}
            if holds(nxt) and (rest := walk(nxt, [x for x in left if x != p])) is not None:
                return [p, *rest]
        return None
    longer = {p for p in change if p in want and (p not in had or not had[p]["active"] or want[p]["end_date"] > had[p]["end_date"] or want[p]["start_date"] < had[p]["start_date"])}
    plain = sorted(change, key=lambda p: (p not in longer, p not in want, -max((want.get(p) or had[p])["rows"].values(), default=0), p))
    return walk(a, plain) or plain


# ---- the other offers on the same goods ------------------------------------------------------------------------------------

def beside(copy: dict, places: dict, others: list, codes: set, groups: dict, today: datetime.date) -> list:
    """[{"title", "words", "stores", "key"}]: each other active offer on these goods, at one of these stores, on a day a step runs, and
    which of the two a till gives. ``places``: {step: its number in the chain's order}; ``groups``: {size: its item group}."""
    out, its = [], [(s, a, b) for s, a, b in runs(copy) if b >= today]
    kinds = set(groups.values())
    for o in others:
        a, b = o["start"] or datetime.date.min, o["end"] or datetime.date.max
        on = [s for s, first, last in its if first <= b and a <= last]
        at = [s for s in copy["stores"] if s in o["stores"]]
        goods = {c for c in codes if c in o["items"]} | ({c for c in codes if groups.get(c) in o["groups"]} if kinds & o["groups"] else set())
        if not on or not at or not (goods or o["bill"]):
            continue
        when = f"from {mdp.said(o['start'])} to {mdp.said(o['end'])}" if o["start"] and o["end"] else "with no dates"
        first = []
        if o["bill"]:
            does = "leaves out discounted items, so the step's price stands" if o["spares"] else "comes off the whole bill, on top of the step's price"
        else:
            first = [s["n"] for s in on if o["place"] < places[s["n"]]]
            does = "stands after the plan: the till gives the step's price" if not first else \
                f"stands before {'step' if len(first) == 1 else 'steps'} {mdp.names([str(n) for n in first], 4)}: where a sale meets its conditions the till gives that offer, not the step's price"
        out.append({"title": o["title"], "key": o["name"], "stores": at, "words": f"{o['title']}, {when}", "does": does, "ends": b.isoformat(), "mark": [o["name"], a.isoformat(), b.isoformat(), o["bill"], o["spares"], bool(first)]})
    return sorted(out, key=lambda o: o["key"])


# ---- what a store is told ----------------------------------------------------------------------------------------------------

def notice(copy: dict, store: str, work: mdp.Work, hand: dict, offers: list, refused: dict, today: datetime.date) -> dict:
    """One store's notice: every line's price at that store's own list from each date, and the units it has. ``refused``: {step: lines the
    tills will not take}, where the site refuses a sale below cost."""
    its = [(s, a, b) for s, a, b in runs(copy) if b >= today]
    plist, prices, say = work.stores[store]["price_list"], work.prices, work.money.say

    def at(codes, d, p):
        got = sorted({round(work._till(x, p), 6) for c in codes if (x := prices.on(c, plist, max(d, today)))})
        return "" if not got else say(got[0]) if say(got[0]) == say(got[-1]) else f"{say(got[0])} to {say(got[-1])}"
    lines, out_ = [], []
    for item, off in copy["lines"].items():
        codes = work.sizes.get(item) or []
        if why := work.not_marked(item):
            out_.append(f"{work.called(item)}: {why[0].lower()}{why[1:]}")
            continue
        lines.append({"item": item, "item_name": work.called(item)[:140], "ticket_price": at(codes, today, 0), "units": mdp.units(sum(max(0.0, hand.get((c, store), 0.0)) for c in codes)),
                      **{f"price_{s['n']}": at(codes, a, off[s["n"] - 1]) if off[s["n"] - 1] else "same" for s, a, _b in its}})
    more = [f"{o['words']}: {o['does']}." for o in offers if store in o["stores"]]
    more += [f"From {mdp.said(a)} a till may refuse {mdp.names([work.called(i) for i in refused[s['n']]], 10)}, or the day may not close, because your site refuses a sale below cost. Ask your head office before that day." for s, a, _b in its if refused.get(s["n"])]
    body_ = {"lines": sorted(lines, key=lambda x: x["item_name"]), "last_day": mdp.dated(mdp.day(copy["last"])), "made_day": mdp.said(today, True), "not_marked": "\n".join(out_), "other_offers": "\n".join(more), **{f"date_{s['n']}": mdp.dated(a) for s, a, _b in its}}
    body_["marks"] = json.dumps({"last": copy["last"], "steps": {str(s["n"]): s["first"] for s in copy["steps"]}, "lines": {x["item"]: [x["item_name"], {str(s["n"]): x[f"price_{s['n']}"] for s, _a, _b in its}] for x in lines},
                                 "offers": [o["mark"] for o in offers if store in o["stores"]]}, ensure_ascii=False)
    return body_


def news(had: str, now: str, today: datetime.date) -> str:
    """What is new on a store's notice against the last one it had, as what to do, or blank where nothing is. A step or an offer that is over is no news."""
    try:
        a, b = json.loads(had or "{}"), json.loads(now)
    except ValueError:
        a = {}
    if not a.get("lines"):
        return "The plan was changed: read the dates and the prices again."
    day, out = today.isoformat(), []
    live = {n for x in b["lines"].values() for n in x[1]}
    on = max((n for n in live if b["steps"][n] <= day), default="")
    if gone := [x[0] for i, x in a["lines"].items() if i not in b["lines"]]:
        out.append(f"Back at the ticket price, so take their signs down today: {mdp.names(gone, 300)}." if on else f"Not marked down any more: {mdp.names(gone, 300)}.")
    if new := [x[0] for i, x in b["lines"].items() if i not in a["lines"]]:
        out.append(f"New on the list: {mdp.names(new, 300)}." + (" Put their signs up today." if on else ""))
    both = [(x[0], a["lines"][i][1], x[1]) for i, x in b["lines"].items() if i in a["lines"]]
    if on and (moved := [name for name, x, y in both if on in x and x[on] != y[on]]):
        out.append(f"New prices from today, so put new signs up now: {mdp.names(moved, 300)}.")
    if a["last"] != b["last"] or {n: a["steps"].get(n) for n in live} != {n: b["steps"][n] for n in live} or set(a["steps"]) != set(b["steps"]):
        out.append("The dates were changed: read them again.")
    if any(x.get(n) != y[n] for _n, x, y in both for n in live if n != on):
        out.append("Prices of a later step were changed.")
    if [o for o in a.get("offers") or [] if o[2] >= day] != b["offers"]:
        out.append("Another promotion on these goods was changed, added or taken off.")
    return " ".join(out)


# ---- the results ------------------------------------------------------------------------------------------------------------

def step_of(pid: str, name: str) -> int:
    return int(pid[len(name) + 2:].split("-")[0]) if pid.startswith(f"{name}-S") and pid[len(name) + 2:].split("-")[0].isdigit() else 0


def whole(copy: dict) -> dict:
    """The copy with every line and store that was ever on the plan, for what they sold."""
    n = len(copy["steps"])
    return {**copy, "lines": {**{i: (off + [0.0] * n)[:n] for i, off in (copy.get("past_lines") or {}).items()}, **copy["lines"]}, "stores": [*copy["stores"], *(copy.get("past_stores") or [])]}


def results(copy: dict, name: str, sales: list, rung: dict, hand: dict, work: mdp.Work, upto: datetime.date) -> dict:
    """What each step sold and what is left, as recorded facts. ``sales``: the tills' lines an offer of the plan priced ({"offer", "item",
    "store", "units", "sales", "discount"}); ``rung``: {(size, store): units the tills sold in the plan's days, with a step or without}; ``hand``: what the stores hold
    now. A step's figures hold the lines and stores taken off since; what is left, and the check, are of the plan as it ended. Units and sales are the
    sale line's, because a till that sells more than 30 units of a line records 30."""
    of = {c: i for i, cs in work.sizes.items() for c in cs or []}
    stores, eve = set(copy["stores"]), copy.get("eve") or {}
    zero = lambda: {"units": 0.0, "sales": 0.0, "discount": 0.0}      # noqa: E731
    steps, away = {s["n"]: zero() for s in copy["steps"]}, 0.0
    lines = {i: {"steps": {}, "on": 0.0, "rung": 0.0, "left": 0.0, "cost": 0.0} for i in copy["lines"]}
    for r in sales:
        n, i = step_of(r["offer"], name), of.get(r["item"])
        if n not in steps:
            continue
        into = [steps[n]]
        if i in lines:
            into.append(lines[i]["steps"].setdefault(n, zero()))
        if i in lines and r["store"] in stores:
            lines[i]["on"] += mdp.num(r["units"])
        else:
            away += mdp.num(r["units"])
        for x in into:
            for k in x:
                x[k] += mdp.num(r[k])
    for (c, s), n in rung.items():
        if of.get(c) in lines and s in stores:
            lines[of[c]]["rung"] += n
    at: dict = {}
    for (c, s), n in hand.items():
        if of.get(c) in lines and s in stores and n:
            x = lines[of[c]]
            x["left"] += n
            x["cost"] += max(0.0, n) * (work.cost.get((c, s)) or mdp.num(work.items[c].get("valuation_rate")))
            at[s] = at.get(s, 0.0) + n
    say, units, tax = work.money.say, mdp.units, ", tax included" if work.taxes.held else ""
    out = {"steps": steps, "lines": {}}
    began = {i: sum(x for s, x in (eve.get(i) or {}).items() if s in stores) for i in lines}
    for i, x in lines.items():
        x["bare"] = max(0.0, x["rung"] - x["on"])
        words = [f"Step {n}: {units(v['units'])} sold, {say(v['sales'])}, {say(v['discount'])} discount given{tax}" for n, v in sorted(x["steps"].items())]
        words += [f"Sold in the plan's days with no step on the line: {units(x['bare'])}"]
        if eve:
            other = x["left"] - began[i] + x["on"] + x["bare"]
            words += [f"On hand when it began {units(began[i])}, other stock movements {'+' if other >= 0 else '-'}{units(abs(other))}"]
        words += [f"Left {units(x['left'])}, {say(x['cost'])} at cost"]
        out["lines"][i] = {"result": "\n".join(words), "sold_on_steps": sum(v["units"] for v in x["steps"].values()), "left_units": x["left"], "left_cost": x["cost"]}
    all_ = {k: sum(v[k] for v in steps.values()) for k in zero()}
    on, bare, left, cost = (sum(x[k] for x in lines.values()) for k in ("on", "bare", "left", "cost"))
    out.update(left=left, cost=cost)
    ran = [(s["n"], a, min(b, upto)) for s, a, b in runs(copy) if a <= upto]
    ran += [(n, None, None) for n, v in steps.items() if v["units"] and n not in {r[0] for r in ran}]      # one that was cut short on the day the next began
    words = [f"Step {n}{', ' + mdp.said(a) + (' to ' + mdp.said(b) if b > a else '') if a else ''}: {units(steps[n]['units'])} units sold, {say(steps[n]['sales'])} of sales without tax, {say(steps[n]['discount'])} discount given{tax}." for n, a, b in sorted(ran)]
    if words:
        words += [f"In all: {units(all_['units'])} units, {say(all_['sales'])} of sales without tax, {say(all_['discount'])} discount given{tax}."] if len(words) > 1 else []
        words += [f"Of these, {units(away)} units were of lines or at stores taken off the plan since: the figures below leave those lines and stores out."] if away else []
        words += [f"Sold at the tills in the plan's days with no step on the line: {units(bare)} units."]
        if eve:
            other = left - sum(began.values()) + on + bare
            words += [f"{units(sum(began.values()))} on hand when it began, less {units(on)} and {units(bare)} sold, {'and' if other >= 0 else 'less'} {units(abs(other))} of other stock movements, is {units(left)} left. Other movements are goods received, moved, brought back, written off or counted, and any sale not rung at a till."]
        words += [f"Left: {units(left)} units, {say(cost)} at cost, in {mdp.many(sum(1 for n in at.values() if n > 0), 'store')}."]
        if some := sorted(((n, s) for s, n in at.items() if n > 0), key=lambda x: (-x[0], x[1])):
            words += ["Left by store: " + ", ".join(f"{s} {units(n)}" for n, s in some[:60]) + (f" and {len(some) - 60} more" if len(some) > 60 else "") + "."]
    out["words"] = "\n".join(words) if words else "No step had started, so nothing was sold on it."
    return out
