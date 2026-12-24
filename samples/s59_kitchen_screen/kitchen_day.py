"""S59 — *Kitchen day*: yesterday's kitchen of one store, worked out from the till's own rows (no framework, no network).

    shift_of     how far the store's clock is from the site's, in minutes
    due          the days still to make, oldest first
    window       a day's first and last moment, on the site's clock (the till stamps its rows with it)
    figures      the record's figures, from the kitchen orders' rows, the tickets' taps and the dishes given free

A day runs from 05:00 to 05:00 on the store's clock, so a kitchen that closes at one in the morning has one Friday.
A ticket is timed only when a cook tapped it Ready; every figure in minutes comes from those tickets alone, and the
record says how many they are. ⛔ Nothing here reads who tapped, sent or took a dish off.
"""

from __future__ import annotations

import datetime
import json
import zoneinfo
from decimal import ROUND_HALF_UP, Decimal

CUT_H = 5                # a kitchen's day starts and ends at 05:00
MADE_H = 6               # its record is made from 06:00: the last tickets have an hour to be tapped
BACK_DAYS = 7            # days made late, after an outage or for a store new to the app
TAKEN, FREE = "Taken off", "Given free"
NO_REASON = "voided"     # the till's own word when nobody typed a reason


def when(v) -> datetime.datetime | None:
    try:
        return datetime.datetime.fromisoformat(str(v))
    except ValueError:
        return None


def shift_of(zone, as_of, utc: datetime.datetime) -> int:
    """Minutes to add to the site's clock (``as_of``, its time now) for the store's own. 0 without a zone of its own."""
    site = when(as_of)
    if not (isinstance(zone, str) and zone.strip() and site):
        return 0
    try:
        here = utc.replace(tzinfo=datetime.timezone.utc).astimezone(zoneinfo.ZoneInfo(zone.strip())).utcoffset()
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return 0
    ahead = round((site - utc).total_seconds() / 900) * 15          # zones step by a quarter of an hour
    return int(here.total_seconds() // 60) - ahead


def due(latest: datetime.date | None, here: datetime.datetime) -> list[datetime.date]:
    """The days to make at ``here`` (the store's clock), oldest first: every day since the store's latest record, at most
    ``BACK_DAYS`` of them."""
    last = (here - datetime.timedelta(hours=MADE_H)).date() - datetime.timedelta(days=1)
    first = last - datetime.timedelta(days=BACK_DAYS - 1)
    if latest:
        first = max(first, latest + datetime.timedelta(days=1))
    return [first + datetime.timedelta(days=n) for n in range((last - first).days + 1)]


def window(day: datetime.date, shift: int) -> tuple[str, str]:
    start = datetime.datetime.combine(day, datetime.time(CUT_H)) - datetime.timedelta(minutes=shift)
    return start.isoformat(sep=" "), (start + datetime.timedelta(days=1)).isoformat(sep=" ")


def one(x: float) -> float:
    """One decimal, a half rounded up, as a person rounds."""
    return float(Decimal(str(round(x, 6))).quantize(Decimal("0.1"), ROUND_HALF_UP))


def _text(v, most: int = 140) -> str:
    return " ".join(str(v or "").split())[:most]


def _qty(v) -> float:
    try:
        return round(float(v or 0), 3)
    except (TypeError, ValueError):
        return 0.0


def event_of(row: dict) -> dict:
    """One line of a check's history (``check_void_line``, ``check_comp_line``): only what the record needs of it."""
    try:
        d = json.loads(row.get("detail") or "{}")
    except ValueError:
        d = {}
    d = d if isinstance(d, dict) else {}
    reason = _text(d.get("reason"))
    return {"check": row.get("check"), "free": row.get("verb") == "check_comp_line", "line": d.get("line"),
            "order": d.get("kitchen_order"), "sent": d.get("sent") is True, "at": when(row.get("creation")),
            "reason": "" if reason.lower() == NO_REASON else reason}


def reasons_of(events: list[dict]) -> dict:
    """{(kitchen order, check line): the reason} of the dishes taken off tables' checks. The till asks for none (release
    26.12.0): one is there when an app that voids a line for its user gave it."""
    return {(e["order"], e["line"]): e["reason"] for e in events if not e["free"]}


def _clock(t: datetime.datetime, shift: int) -> datetime.datetime:
    return t + datetime.timedelta(minutes=shift)


def _mean(minutes: list[float]) -> str:
    """The average, as text: blank when nothing was timed, never a fast 0.0."""
    return f"{one(sum(minutes) / len(minutes)):.1f}" if minutes else ""


def _summary(minutes: list[float], late_after: int) -> tuple[int, int]:
    return len(minutes), sum(m >= late_after for m in minutes)


def figures(rows: list[dict], taps: list[dict], free: list[dict], reasons: dict, late_after: int, shift: int) -> dict:
    """The day's figures.

    ``rows``: the kitchen orders' lines sent in the day (``name`` is the order). ``taps``: the tickets tapped Ready.
    ``free``: the dishes given free after sending ({at, station, item_code, item_name, qty, uom, reason}).
    A ticket the till's printer reported unprinted is no ticket: its dishes go on the next one."""
    ready = {(t.get("kitchen_order"), t.get("ticket")): when(t.get("ready_at")) for t in taps}
    tickets, offline, dishes = {}, 0.0, []
    whole = {(r.get("name"), r.get("ticket"), r.get("signature")) for r in rows
             if r.get("kind") == "Void" and not r.get("option_of")}
    for r in rows:
        at = when(r.get("sent_at"))
        if not at:
            continue
        if r.get("kind") == "Void":
            if r.get("option_of") and (r.get("name"), r.get("ticket"), r["option_of"]) in whole:
                continue                # a choice leaves with its dish: one line, the dish's
            dishes.append({"when": at, "station": r.get("station"), "code": r.get("item_code"), "name": r.get("item_name"),
                           "qty": r.get("qty"), "uom": r.get("uom"), "what": TAKEN,
                           "reason": reasons.get((r.get("name"), r.get("check_line")), "") if r.get("check_line") else ""})
        elif r.get("state") == "failed":
            continue
        elif not r.get("ticket"):       # sent while the till was offline: it never reached a screen
            offline += 0 if r.get("option_of") else _qty(r.get("qty"))
        else:
            key = (r.get("name"), r["ticket"])
            t = tickets.setdefault(key, {"station": _text(r.get("station")), "at": at})
            t["at"] = min(t["at"], at)
    dishes += [{"when": f["at"], "station": f.get("station"), "code": f.get("item_code"), "name": f.get("item_name"),
                "qty": f.get("qty"), "uom": f.get("uom"), "what": FREE, "reason": f.get("reason") or ""} for f in free]

    cells: dict = {}
    for key, t in tickets.items():
        hour = _clock(t["at"], shift).replace(minute=0, second=0, microsecond=0)
        cell = cells.setdefault((t["station"], hour), {"tickets": 0, "minutes": []})
        cell["tickets"] += 1
        done = ready.get(key)
        if done and done >= t["at"]:
            cell["minutes"].append((done - t["at"]).total_seconds() / 60)
    every = [m for c in cells.values() for m in c["minutes"]]
    timed, late = _summary(every, late_after)
    stations = []
    for (station, hour), c in sorted(cells.items()):
        n, slow = _summary(c["minutes"], late_after)
        stations.append({"station": station, "hour": hour.strftime("%H:%M"), "tickets": c["tickets"], "timed": n,
                         "average": _mean(c["minutes"]),
                         "slowest": f"{one(max(c['minutes'])):.1f}" if n else "", "late": slow})
    return {"late_after": late_after, "tickets": len(tickets), "timed": timed, "late": late,
            "average": float(_mean(every) or 0), "offline_dishes": round(offline, 3), "stations": stations,
            "dishes": [{"at": _clock(d["when"], shift).strftime("%H:%M"), "station": _text(d["station"]),
                        "dish": _text(d["name"] or d["code"]), "item_code": _text(d["code"]), "qty": _qty(d["qty"]),
                        "uom": _text(d["uom"]), "what": d["what"], "reason": _text(d["reason"])}
                       for d in sorted(dishes, key=lambda d: d["when"])]}


def empty(f: dict) -> bool:
    return not (f["tickets"] or f["offline_dishes"] or f["dishes"])


def week_average(days: list[dict]) -> float:
    """The average over the days before, each ticket counting once (a busy day weighs more than a quiet one)."""
    n = sum(int(d.get("timed") or 0) for d in days)
    return one(sum(float(d.get("average") or 0) * int(d.get("timed") or 0) for d in days) / n) if n else 0
