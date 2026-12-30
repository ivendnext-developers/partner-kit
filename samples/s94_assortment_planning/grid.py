"""S94 — *Assortment planning*: what the page *Range plan* shows, worked out (no framework, no network).

A **reading** is one store's figures for one item group and one set of dates: for each style, or item with no sizes, what the
retailer's own report and stock records say. ``figures`` adds the stores of a cluster together, by the same sums a range
change shows (``rng.shown``). ``Cells`` says how an item stands in a cluster or at a store: in the range or not, its days, and
the changes other people have open on it. The page hands back what it showed (``seen``) with every press, so a cell somebody
else changed meanwhile is said and never overwritten.
"""

from __future__ import annotations

import base64
import datetime
import json
import re
import zlib

import rng
import week

SOLD, DAY, STOCK, COMING, ORDERED, DRY, LOW, HIGH, LEAST, MOST, STOCK_COST = range(11)      # a reading's figures for one style at one store
YES, NO = {"yes", "y", "1", "x", "true", "in"}, {"no", "n", "0", "false", "out"}
MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), start=1)}


# ---- a store's reading ---------------------------------------------------------------------------------------------------


def _short(v: float, places: int = 3):
    v = round(v, places)
    return int(v) if v == int(v) else v


def reading(items: rng.Items, report: dict, held: dict, first: datetime.date, last: datetime.date) -> dict:
    """{style or item: its figures at one store}, those with none left out. ``report`` {item: the report's line}, ``held`` {item:
    (in stock, on order, what that stock is worth)}."""
    out: dict = {}
    for code in {*report, *held}:
        row = items.row.get(code)
        if not row or rng.num(row.get("has_variants")):
            continue
        r, (stock, coming, cost) = report.get(code) or {}, held.get(code, (0.0, 0.0, 0.0))
        f = out.setdefault(row.get("variant_of") or code, [0.0, 0.0, 0.0, 0.0, 0, 0, None, None, None, None, 0.0])
        sold = rng.num(r.get("sold"))
        f[SOLD] += sold
        f[DAY] += rng.pace(r, first, last) if sold > 0 else 0
        f[STOCK] += stock
        f[COMING] += coming
        f[STOCK_COST] += cost
        f[DRY] |= int(bool(r.get("ran_out")))
        if rng.ordered(r):
            f[ORDERED] += 1
            for k, better, v in ((LOW, min, r.get("level_now")), (HIGH, max, r.get("level_now")), (LEAST, min, r.get("qty_now")), (MOST, max, r.get("qty_now"))):
                f[k] = rng.num(v) if f[k] is None else better(f[k], rng.num(v))
    return {k: [_short(f[SOLD]), _short(f[DAY], 4), _short(f[STOCK]), _short(f[COMING]), f[ORDERED], f[DRY], *(_short(v or 0) for v in f[LOW:STOCK_COST]), _short(f[STOCK_COST], 2)] for k, f in out.items() if any(f)}


# what a report's line keeps of itself for the view *Buy*, which works the sizes out as the send does (``buy.First``, ``rng.Plan``)
KEPT = ("sold", "a_day", "in_stock", "ran_out", "level_now", "qty_now", "max_now", "level_new", "qty_new", "max_new", "level_from_sales", "qty_from_sales", "request_type", "first_here", "days_in_stock", "kept_until", "season_over")


def by_size(items: rng.Items, report: dict, first: datetime.date, last: datetime.date) -> dict:
    """One store's report as the view *Buy* needs it: each size's line, its empty ends left off; and for each item group a week's
    sales and how its levels order, from which a store's place in the dealing and its usual way of ordering are told."""
    groups, sizes = {}, {}
    for code, r in report.items():
        got = [int(v) if isinstance(v, bool) else v for v in map(r.get, KEPT)]
        while got and got[-1] in (None, ""):
            got.pop()
        sizes[code] = got
        g = groups.setdefault((items.row.get(code) or {}).get("item_group") or "", [0.0, {}])
        g[0] += rng.over_days(r, first, last) * 7 if rng.num(r.get("sold")) > 0 else 0
        if r.get("level_now") is not None and r.get("request_type"):
            g[1][r["request_type"]] = g[1].get(r["request_type"], 0) + 1
    return {"groups": groups, "sizes": sizes}


def sized(got: dict, wanted: set, store: str) -> dict:
    """{item: the report's line} again, of the items wanted."""
    return {i: {**dict(zip(KEPT, got["sizes"][i])), "item_code": i, "store": store} for i in wanted if i in got["sizes"]}


def about_store(got: dict, groups: set) -> tuple[float, str]:
    """(a week's sales of these item groups, how most of the store's levels in them order), as ``Site.sold`` tells them."""
    week, kinds = 0.0, {}
    for g, (w, ks) in got["groups"].items():
        if g in groups:
            week += w
            for k, c in ks.items():
                kinds[k] = kinds.get(k, 0) + c
    return week, min(kinds, key=lambda k: (-kinds[k], k), default="")


def pack(figs: dict) -> str:
    return base64.b64encode(zlib.compress(json.dumps(figs, separators=(",", ":")).encode(), 6)).decode()


def unpack(text: str | None) -> dict:
    return json.loads(zlib.decompress(base64.b64decode(text))) if text else {}


def figures(stores, readings: dict, own: dict) -> dict:
    """{item: [sold, stores that sold it, a week in those stores, in stock, on order, stores that order it, stores where it ran
    out, stores that order it and have no line of their own, what its stock is worth at cost, how much of it sold through in per cent]} for a group of stores. ``readings`` {store: its reading, packed: one
    is opened at a time, for all of a large chain's at once would fill the function's memory}, ``own`` {item: the stores with a
    line of their own}."""
    acc: dict = {}
    for s in sorted(stores):
        for item, r in unpack(readings.get(s)).items():
            a = acc.setdefault(item, [0, 0, 0.0, 0, 0, 0, 0, 0, 0.0])
            a[0] += r[SOLD]
            if r[SOLD] > 0:
                a[1] += 1
                a[2] += r[DAY] * 7
            a[3] += r[STOCK]
            a[4] += r[COMING]
            a[5] += r[ORDERED] > 0
            a[6] += r[DRY]
            a[7] += r[ORDERED] > 0 and s not in own.get(item, ())
            a[8] += r[STOCK_COST] if len(r) > STOCK_COST else 0
    for a in acc.values():
        a.append(week.sold_through(a[0], a[3]))
        a[8] = round(a[8])
        a[2] = _short(a[2] / a[1], 1) if a[1] else 0
        a[0], a[3], a[4] = (_short(a[k]) for k in (0, 3, 4))
    return acc


def worth(figs: dict, chain: dict) -> dict:
    """{item: [its sales value in these stores, its margin, how much of it sold through, its class here, what its stock is worth, its class in the chain]}: its units here at what one sold for on average
    in the chain. ``figs`` from ``figures``, ``chain`` {item: [net, units, cost, units that cost it]}."""
    one = {i: week.unit_price(dict(zip(("net", "units", "cost", "cost_units"), v))) for i, v in chain.items()}
    value = {i: (round(max(0.0, f[0]) * one.get(i, (0.0, 0.0))[0], 2), f[0]) for i, f in figs.items()}
    here, everywhere = week.classes(value), week.classes({i: (v[0], v[1]) for i, v in chain.items()})
    return {i: [value[i][0], week.margin(*one[i]) if i in one else None, f[9], here[i], f[8], everywhere.get(i, week.NONE)] for i, f in figs.items()}


# ---- how an item stands --------------------------------------------------------------------------------------------------


def stands(line: dict | None, today: datetime.date):
    """A range line as the page reads it: None not in range, 1 in range, else [in range, from, ordering stops, last day], each day
    only where it still says something."""
    if not line:
        return None
    inside, start, stop, last = int(rng.num(line.get("in_range")) and not rng.ended(line, today)), rng.day(line.get("from_date")), rng.day(line.get("stop_on")), rng.day(line.get("to_date"))
    start = start.isoformat() if inside and start and start > today else ""
    stop = stop.isoformat() if stop and (inside or stop > today) else ""
    last = last.isoformat() if last and inside else ""
    return [inside, start, stop, last] if start or stop or last else inside or None


def together(states: list):
    """What several lines say of one store: in range if one of them has it in; its ordering stops when the last of those does."""
    full = [[1, "", "", ""] if x == 1 else x for x in states if x]
    inside = [x for x in full if x[0]]
    if not inside:
        return full[0] if full else None
    out = [1, "" if any(not x[1] for x in inside) else min(x[1] for x in inside), *("" if any(not x[k] for x in inside) else max(x[k] for x in inside) for k in (2, 3))]
    return out if any(out[1:]) else 1


class Cells:
    """How items stand in clusters and at stores. ``changes`` {name: a change not carried into the range yet}, ``lines`` their lines."""

    def __init__(self, book: rng.Book, changes: dict, lines: list, today: datetime.date, mine: str = ""):
        self.book, self.today, self.open, self.apart, self.coming = book, today, {}, {}, {}      # coming: {(a style, a cluster): its colors that another open change adds there}
        for x in book.lines.values():
            if x.get("color"):
                self.apart.setdefault(x["item"], []).append(x)
        for x in lines:
            c = changes.get(x.get("range_change"))
            if c and x["range_change"] != mine and x.get("color") and x["does"] == rng.ADD and not x.get("store"):
                self.coming.setdefault((x["item"], x.get("cluster") or ""), set()).add(x["color"])
            if c and x["range_change"] != mine and not x.get("color"):      # a color's line says nothing of the style whole: ``colors``
                where = ("", x["store"]) if x.get("store") else (x.get("cluster") or "", "")
                self.open.setdefault((x["item"], *where), []).append([rng.text(c.get("asked_by")), 2 if x["does"] == rng.FOLLOW else int(x["does"] == rng.ADD), *(str(x.get(k) or "")[:10] for k in ("from_date", "stop_on", "last_day")), 2 if c.get("decided") == rng.YES else int(c["workflow_state"] != rng.DRAFT), rng.text(c.get("change_title")), rng.text(x.get("similar_item"))])

    def cluster(self, item: str, cluster: str) -> list:
        return [stands(self.book.line(item, cluster), self.today), self.open.get((item, cluster, "")) or []]

    def store(self, item: str, store: str) -> list:
        """What decides at this store, and every open change that touches it: its own and its clusters'."""
        return [together([stands(x, self.today) for x in self.book.rules(store, item)]),
                [w for k in (("", store), *((c, "") for c in sorted(self.book.member.get(store, ())))) for w in self.open.get((item, *k), [])]]

    def colors(self, item: str, cluster: str = "", store: str = "") -> list:
        """The colors in range here by a line of their own."""
        places = [(c, "") for c in self.book.member.get(store, ())] if store else [(cluster, "")]
        return sorted({x["color"] for x in self.apart.get(item, ()) if ((x.get("cluster") or "", x.get("store") or "") in places or store and x.get("store") == store) and self.book.live(x, self.today) and (not store or self.book.orders(store, item, self.today, x["color"]))})

    def of(self, item: str, cluster: str, store: str) -> list:
        return self.store(item, store) if store else self.cluster(item, cluster)


def same(seen, now: list) -> bool:
    return json.dumps(seen) == json.dumps(now)


def is_open(change: dict) -> bool:
    """A change that may still reach the range: in a draft, or sent and at whatever step the retailer's workflow has. One that was
    rejected or canceled is not."""
    return change.get("workflow_state") != rng.REJECTED and change.get("decided") != rng.NO and not change.get("approved_on")


# ---- a spreadsheet's rows ------------------------------------------------------------------------------------------------


def a_day(text: str, shows: str = "") -> datetime.date | None | str:
    """A date as a spreadsheet shows it; None where there is none; a sentence where it can be read two ways, or not at all. ``shows`` how the site itself writes a date (*mm-dd-yyyy*): 3/1/2027 is
    read as the site would write it."""
    t = rng.text(text)
    if not t:
        return None
    if m := re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T].*)?", t):
        y, mo, d = map(int, m.groups())
    elif m := re.fullmatch(r"(\d{1,2})[ -]([A-Za-z]{3,9})\.?,?[ -](\d{2,4})", t):
        d, mo, y = int(m[1]), MONTHS.get(m[2][:3].lower(), 0), int(m[3])
    elif m := re.fullmatch(r"([A-Za-z]{3,9})\.? (\d{1,2}),? (\d{4})", t):
        d, mo, y = int(m[2]), MONTHS.get(m[1][:3].lower(), 0), int(m[3])
    elif m := re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})", t):
        one, two, y = map(int, m.groups())
        if one <= 12 and two <= 12 and shows[:2] in ("mm", "dd"):
            one, two = (two, one) if shows[:2] == "mm" else (one, two)
        elif one <= 12 and two <= 12 and one != two:
            return f"the date {t} can be read two ways: write it as {y + 2000 if y < 100 else y}-{two:02}-{one:02} or {y + 2000 if y < 100 else y}-{one:02}-{two:02}"
        d, mo = (one, two) if two <= 12 else (two, one)
    else:
        return f"the date {t[:20]} was not understood: write it as 2027-03-01"
    try:
        return datetime.date(y + 2000 if y < 100 else y, mo, d)
    except ValueError:
        return f"the date {t[:20]} was not understood: write it as 2027-03-01"


def answer(text: str) -> bool | None | str:
    """Yes, No, blank (None), or what was written."""
    t = rng.text(text).casefold()
    return None if not t else True if t in YES else False if t in NO else rng.text(text)


def pasted(rows: list, heads: list, items: dict, cells: Cells, today: datetime.date, mine: dict | None = None, shows: str = "") -> dict:
    """What a spreadsheet asks for that the range does not say yet. ``heads`` [(cluster, store)] for its columns, ``items`` {code in
    lower case: the item}, by its name as well; a row is [code, [an answer for each column], similar item, date, last day]; ``mine`` {(item, cluster, store): the
    line this change has there}, taken off (``drop``) where the sheet now says what the range does. Nothing is guessed: what cannot
    be read is named, and the rest goes in."""
    put, kept, wrong, drop = [], 0, [], []
    for code, says, like, when, until in rows:
        it, on, last, twin = items.get(rng.text(code).casefold()), a_day(when, shows), a_day(until, shows), items.get(rng.text(like).casefold())
        said = (f"the item {rng.text(code)[:60]} was not found" if it is None
                else f"{rng.text(code)[:60]} is the name of more than one item: write its code" if not it
                else f"{it['name']}: {last}" if isinstance(last, str)
                else f"{it['name']}: its last day is before its first" if last and not isinstance(on, str) and last < (on or today)
                else f"{it['name']} is one size: use its style, {it['variant_of']}" if it.get("variant_of")
                else f"{it['name']}: {on}" if isinstance(on, str)
                else f"{it['name']}: the similar item {rng.text(like)[:60]} was not found" if rng.text(like) and twin is None
                else f"{it['name']}: {rng.text(like)[:60]} is the name of more than one item: write its code" if rng.text(like) and not twin
                else f"{it['name']}: the similar item {twin['name']} is one size: use its style, {twin['variant_of']}" if twin and twin.get("variant_of") else "")
        if said:
            wrong.append(said)
            continue
        for (cluster, store), v in zip(heads, map(answer, says)):
            if v is None:
                continue
            if isinstance(v, str):
                wrong.append(f"{it['name']} at {store or cluster}: write Yes or No, not {v[:20]}")
                continue
            now, others = cells.of(it["name"], cluster, store)
            if others:
                wrong.append(f"{it['name']} at {store or cluster} is in another change, {others[0][6]}, so it was left as it is")
                continue
            inside, stops = (bool(now), "") if not isinstance(now, list) else (bool(now[0]), now[2])
            if v and inside and last and not stops:      # in the range already: what the sheet adds is its last day
                put.append({"item": it["name"], "cluster": cluster, "store": store, "does": rng.OUT, "from_date": None, "stop_on": None, "last_day": last.isoformat(), "similar_item": None})
                continue
            if v == inside and not (v and stops) or not v and inside and stops and not on:      # No to what leaves already, on its day
                line = (mine or {}).get((it["name"], "" if store else cluster, store))
                if line:
                    drop.append(line)
                kept += 1
                continue
            put.append({"item": it["name"], "cluster": cluster, "store": store, "does": rng.ADD if v else rng.OUT, "from_date": (on or today).isoformat() if v else None,
                        "stop_on": None if v else (on or today).isoformat(), "last_day": last.isoformat() if v and last else None, "similar_item": twin["name"] if v and twin else None})
    return {"put": put, "same": kept, "wrong": wrong, "drop": drop}
