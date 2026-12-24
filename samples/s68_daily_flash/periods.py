"""S68 — *Sales against target*: a month's or a season's sales of each store against its targets (the pure core).

One record a company and period, *PP FLS Period*. The app makes each month's by itself; a season is a record someone makes with
a name and two dates. The figures are the daily flashes' own (their store lines), added up as they stand, approved or
not yet: nothing is read from the sales again. ``figures`` compares only what can be compared: the sales of the days that had a
target with those targets. What is still to sell is the target of the whole period (*PP FLS Target*) less all its sales.
"""

from __future__ import annotations

import datetime

HEADS = ("currency", "sales", "target", "vs_target", "target_whole", "to_sell", "days_held", "days_over", "summary")
COLUMNS = ("store", "sales", "target", "vs_target", "target_whole", "to_sell")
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
    names = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
    return f"{names[day.month - 1]} {day.year}", first, last


def figures(name: str, first: datetime.date, last: datetime.date, yesterday: datetime.date, currency: str, sold: list,
            on_target: list, whole: list, days: int) -> dict:
    """The record's fields and its lines. ``sold``: by store, the flashes' ``sales`` and ``target`` added up over the period's days
    so far; ``on_target``: by store, the ``sales`` of the days that had a target; ``whole``: by store, the ``amount`` of every
    target of the period; ``days``: how many days so far have a flash."""
    if last < first:
        return {**{k: "" if k in ("currency", "vs_target") else 0 for k in HEADS}, "summary": BACKWARDS, "lines": []}
    by = {r["store"]: {"sales": _num(r.get("sales")), "target": _num(r.get("target")), "on": 0.0, "whole": 0.0} for r in sold if r.get("store")}
    for rows, key, field in ((on_target, "on", "sales"), (whole, "whole", "amount")):
        for r in rows:
            if r.get("store"):
                by.setdefault(r["store"], {"sales": 0.0, "target": 0.0, "on": 0.0, "whole": 0.0})[key] += _num(r.get(field))
    lines = [{"store": s, "sales": _r(v["sales"]), "target": _r(v["target"]), "vs_target": pct(v["on"], v["target"]),
              "target_whole": _r(v["whole"]), "to_sell": _r(max(v["whole"] - v["sales"], 0)) if v["whole"] else 0.0}
             for s, v in sorted(by.items()) if any(v.values())]
    over = max((min(last, yesterday) - first).days + 1, 0)
    total = {k: sum(v[k] for v in by.values()) for k in ("sales", "target", "on")}
    out = {"currency": currency, "sales": _r(total["sales"]), "target": _r(total["target"]), "vs_target": pct(total["on"], total["target"]),
           "target_whole": _r(sum(x["target_whole"] for x in lines)), "to_sell": _r(sum(x["to_sell"] for x in lines)),
           "days_held": days, "days_over": over, "lines": lines}
    out["summary"] = summary_of(name, out, (last - first).days + 1) if days else EMPTY
    return out


def summary_of(name: str, f: dict, length: int) -> str:
    cur = f" {f['currency']}" if f["currency"] else ""
    over = f["days_over"] >= length
    s = f"{name}{'' if over else ', day %d of %d' % (f['days_over'], length)}: sales {f['sales']:,.2f}{cur}"
    s += f", {f['vs_target']} of the target on the days that had one" if f["vs_target"] else ", with no target" + ("" if over else " so far")
    s += f"; {f['to_sell']:,.2f}{cur} {'short of the whole target' if over else 'still to sell'}." if f["to_sell"] else (
        "; sales have reached the whole target." if f["target_whole"] else ".")
    gap = f["days_over"] - f["days_held"]
    return s + (f" {gap} day{' has' if gap == 1 else 's have'} no daily flash." if gap > 0 else "")


def changed(doc: dict, new: dict) -> bool:
    def same(a, b):
        return abs(_num(a) - b) < 0.005 if isinstance(b, (int, float)) else (a or "") == b
    if not all(same(doc.get(k), new[k]) for k in HEADS):
        return True
    old = doc.get("lines") or []
    return len(old) != len(new["lines"]) or any(not all(same(o.get(c), n[c]) for c in COLUMNS) for o, n in zip(old, new["lines"]))
