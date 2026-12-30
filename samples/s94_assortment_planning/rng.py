"""S94 — *Assortment planning*: the pure core (no framework, no network), shared by the service and its tests.

A **range line** says that a cluster of stores, or one store, sells an item, from when to when. ``Book`` answers the one
question the ordering asks of it: does this store order this item on this day? A **range change** is a list of lines that
add an item or take it out. ``Plan`` opens the lines into pairs of store and item (a cluster into its stores, a style into
its sizes) and says for each pair what will be written on the item's reorder row, and when.

A line may be one color of a style. In one place, a color's own line wins over its style's; a store's own line wins over
its cluster's, whichever of the two names a color.

It never works out how much to reorder. A level, a quantity and a maximum are read from the retailer's own report *Reorder
Levels by Store* (``figure``): for a new item, the similar item's figure at that store (``Likeness.at``). A **first order** is
the planner's own figure: ``buy.py`` splits it.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import html
import json
import re
import time
from collections import namedtuple

PREFIX = CLUSTER = CLUSTER_STORE = RANGE = CHANGE = LINE = NOTICE = NOTICE_LINE = READING = CURVE = CURVE_SIZE = RULE = FIELD = ALLOCATION = ALLOCATION_ITEM = ALLOCATION_STORE = ALLOCATION_TRANSFER = SENT_FROM = FOR_STORE = BUDGET = WEEK = ""
DRAFT = WAITING = APPROVED = REJECTED = CANCELED = SEND = SENT_OUT = SEND_OUT = ""
YES, NO = "Approved", "Canceled"                       # the mark the workflow writes in ``decided``
ADD, OUT, FOLLOW, AS_THE_CHANGE = "Add", "Take out", "Follow its cluster", "As the change says"
JOIN, LEAVE, KEEP = "Join", "Leave", "Keep"
# a pair's result. The first five end it; the last two are tried again each day, for RETRY_DAYS
STARTED, STOPPED, ALREADY, NOT_NEEDED, NO_LEVEL = "Started", "Stopped", "Already ordered", "Not needed", "No level"
NOT_STARTED, NOT_STOPPED = "Not started", "Not stopped"
BUY, FIRST_ONLY, NEVER = "Buy", "First order", "Not asked for"      # what a warehouse buys, and its result; a level the planner did not ask for
PROPOSED, ON = "Waiting for approval", "Approved"      # a notice's status; NO is the third
TRANSFER = "Transfer"

DAYS = 90                      # the sales looked at, where the planner names no dates: the report's own
LEAD_TIME, ORDER_LASTS = 7, 28  # the report's own two numbers, where the site set none
AHEAD = 2                      # days before the lead time: one for the night's draft, one for the buyer to send it
RETRY_DAYS = 14
LEAST_DAYS, SOME, MOST_TIMES = 7, 5, 3      # in stock for fewer days, or sold fewer: too little to say what a day sells while it is there; and a launch sells most in its first weeks
PART = 1000                    # lines on one notice
NAMED = 8                      # things named in one sentence; the count is whole
SKEW_S = 300
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
# the attribute that is a color, by its name in the languages iVendNext speaks: a new season's color is rarely last season's
COLOR = re.compile(r"colou?r|couleur|farbe|\bcor\b|colore|لون", re.I)


def use_prefix(prefix: str) -> None:
    names = {"CLUSTER": "Store Cluster", "CLUSTER_STORE": "Cluster Store", "RANGE": "Range Line", "CHANGE": "Range Change", "LINE": "Range Change Line",
             "NOTICE": "Store Range Notice", "NOTICE_LINE": "Notice Line", "READING": "Range Reading", "CURVE": "Size Curve", "CURVE_SIZE": "Curve Size", "RULE": "Share Rule", "BUDGET": "Category Budget", "WEEK": "Trading Week", "ALLOCATION": "Store Allocation", "ALLOCATION_ITEM": "Store Allocation Item", "ALLOCATION_STORE": "Allocation Store", "ALLOCATION_TRANSFER": "Allocation Transfer", "SENT_OUT": "Sent to the warehouse", "SEND_OUT": "Send to the warehouse", "DRAFT": "Draft", "WAITING": "Waiting for approval", "APPROVED": "Approved",
             "REJECTED": "Rejected", "CANCELED": "Canceled", "SEND": "Send for approval"}
    globals().update({k: f"{prefix} {v}" for k, v in names.items()}, PREFIX=prefix, **{k: f"{prefix.lower().replace(' ', '_')}_{v}" for k, v in (("FIELD", "change"), ("SENT_FROM", "allocation"), ("FOR_STORE", "for_store"))})      # on the retailer's own request, and on its transfer


use_prefix("PP RNG")


# ---- small things ------------------------------------------------------------------------------------------------------


def num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def text(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def day(v) -> datetime.date | None:
    if isinstance(v, datetime.date):
        return v
    try:
        return datetime.date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def said(d) -> str:
    """20 Feb 2027"""
    d = day(d)
    return f"{d.day} {d:%b %Y}" if d else ""


def n(v) -> str:
    v = round(num(v), 3)
    return f"{v:,.0f}" if v == int(v) else f"{v:,.3f}".rstrip("0")


def many(count: int, one: str, more: str = "") -> str:
    return f"{count:,} {one if count == 1 else more or one + 's'}"


def named(names, most: int = NAMED) -> str:
    names = list(names)
    return ", ".join(names[:most]) + (f" and {len(names) - most:,} more" if len(names) > most else "")


def spread(values) -> str:
    low, high = min(values), max(values)
    return n(low) if low == high else f"{n(low)} to {n(high)}"


def fold(v) -> str:
    return text(v).casefold()


def key_of(item: str, cluster: str = "", store: str = "", color: str = "") -> str:
    """One range line for an item (or one color of it) and a cluster, or a store: the name that keeps it one."""
    return hashlib.sha256(json.dumps([item, cluster or "", store or "", *([fold(color)] if color else [])]).encode()).hexdigest()[:40]


def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the press is the retailer's, else why not (S93's)."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit()) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    return "" if hmac.compare_digest(want, sig.encode()) else "the signature does not match"


def pressed(body, doctype: str) -> tuple[str, str]:
    """(the pressed record's name, who pressed), or ``ValueError``. One record a press."""
    ctx = body.get("context") if isinstance(body, dict) and body.get("point") == "desk_action/1" else None
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list) or len(ctx["records"]) != 1:
        raise ValueError("not one record of a desk_action/1 call")
    rec = ctx["records"][0]
    if not isinstance(rec, dict) or rec.get("doctype") != doctype or not isinstance(rec.get("name"), str) or not rec["name"]:
        raise ValueError(f"not a {doctype}")
    return rec["name"], text(ctx.get("user"))


def message(body: str, level: str = "success", title: str = "Assortment planning") -> dict:
    return {"message": {"title": title[:60], "body": body if len(body) <= 280 else body[:279] + "…", "level": level}, "refresh": True}


# ---- the retailer's report -----------------------------------------------------------------------------------------------

Figure = namedtuple("Figure", "level qty most kind store")


def figure(line: dict | None) -> Figure | None:
    """What the report's line says the item's sales at that store call for; None where it sold nothing or gives no figure. A
    line the store no longer orders (stopped, disabled, ended) says it under names of its own. The maximum is the report's:
    None where it gives none."""
    if not line or num(line.get("sold")) <= 0:
        return None
    level, qty, most = line.get("level_new"), line.get("qty_new"), line.get("max_new")
    if level is None:
        level, qty, most = line.get("level_from_sales"), line.get("qty_from_sales"), None
    if level is None or not (num(level) or num(qty)):
        return None
    return Figure(num(level), num(qty), None if most is None else num(most), line.get("request_type") or "Purchase", line.get("store") or "")


def has_level(line: dict | None) -> bool:
    return bool(line) and bool(num(line.get("level_now")) or num(line.get("qty_now")))


def no_longer_ordered(line: dict | None) -> bool:
    """The report gives what its sales would call for of an item a store has stopped, and of one whose level it leaves as it was set
    until a day (``kept_until``: a season's, or one that started again): that one is ordered."""
    return bool(line) and line.get("level_from_sales") is not None and not line.get("kept_until")


def pace(line: dict, first: datetime.date, last: datetime.date) -> float:
    """What an item sells a day while the store has it, on the dates a planner compares with: ``over_days``; or, where the store was
    without it for a third of them or more, its sold over the days it had some, and never more than three times ``over_days``."""
    had, sold, days = num(line.get("days_in_stock")), num(line.get("sold")), days_here(line, first, last)
    return sold / (max(had, days / MOST_TIMES) if had >= LEAST_DAYS and sold >= SOME and 3 * had <= 2 * days else days)


def over_days(line: dict, first: datetime.date, last: datetime.date) -> float:
    """What it sold a day over those dates, each day counted alike, from the day it came. What a store weighs beside another, and what
    ``buy.cleared`` gives a rate of. Never the report's ``a_day``: from release 27.1.0 that is what will sell from the last day on, 0
    where a season is over by then."""
    return num(line.get("sold")) / days_here(line, first, last)


def days_here(line: dict, first: datetime.date, last: datetime.date) -> int:
    """The days of those dates from the one it first came to the store."""
    return (last - max(first, day(line.get("first_here")) or first)).days + 1


def a_day(line: dict, first: datetime.date, last: datetime.date) -> float:
    """A day's sales from now on, to share out a delivery by. Of one no longer ordered there, or left as it was set until a day, the
    report says it under a name of its own; of one in its first weeks at the store, not at all: ``over_days``."""
    said_ = next((line[k] for k in ("a_day", "a_day_from_sales") if line.get(k) is not None), None)
    return over_days(line, first, last) if said_ is None else num(said_)


def ordered(line: dict | None) -> bool:
    """The store orders it today: a level or a quantity that is not zero, and no stop."""
    return has_level(line) and not no_longer_ordered(line)


# ---- the items -----------------------------------------------------------------------------------------------------------


class Items:
    """The items a change is about, with their sizes. ``rows`` as the record API answers them, ``attributes`` one row for
    each size and attribute, ``homes`` each item's usual warehouse by company."""

    def __init__(self, rows: list, attributes: list = (), homes: list = ()):
        self.row = {r["name"]: r for r in rows}
        self.sizes, self.attr, self.home, self.rank = {}, {}, {}, {}      # rank {(attribute, value): its place in the attribute's own order}
        for r in rows:
            if r.get("variant_of"):
                self.sizes.setdefault(r["variant_of"], []).append(r["name"])
        for a in sorted(attributes, key=lambda a: num(a.get("idx"))):
            if text(a.get("attribute")):
                self.attr.setdefault(a["name"], {})[text(a["attribute"])] = text(a.get("value"))
        for h in homes:
            if h.get("warehouse"):
                self.home[(h["name"], h.get("company"))] = h["warehouse"]

    def called(self, item: str) -> str:
        return text((self.row.get(item) or {}).get("item_name")) or item

    def is_style(self, item: str) -> bool:
        return bool(num((self.row.get(item) or {}).get("has_variants")))

    def kept(self, item: str, today: datetime.date) -> bool:
        """May still be ordered: not disabled, not past its end of life, kept in stock."""
        r = self.row.get(item) or {}
        end = day(r.get("end_of_life"))
        return bool(r) and not num(r.get("disabled")) and bool(num(r.get("is_stock_item"))) and not (end and end <= today)

    def opened(self, item: str, color: str = "") -> list:
        """A style into its sizes, or those of one color; an item with none is itself."""
        sizes = sorted(self.sizes.get(item) or []) if self.is_style(item) else [item]
        return [z for z in sizes if fold(self.color_of(z)) == fold(color)] if color else sizes

    def color_of(self, item: str) -> str:
        return next((v for a, v in self.attr.get(item, {}).items() if COLOR.search(a)), "")

    def colors(self, style: str) -> dict:
        """{a color as it compares: as it is written}"""
        return {fold(c): c for z in self.opened(style) if (c := self.color_of(z))}

    def size_of(self, item: str) -> str:
        """Everything but the color that tells a style's items apart, in the style's own order: 9, or 32 / 34."""
        return " / ".join(v for a, v in self.attr.get(item, {}).items() if not COLOR.search(a))

    def place(self, item: str) -> tuple:
        """Where a size stands among the sizes: by the attributes' own order; one they do not list, by its number, then by its name."""
        out = []
        for a, v in self.attr.get(item, {}).items():
            if not COLOR.search(a):
                n_ = re.match(r"\d+(?:\.\d+)?", v)
                out.append((self.rank.get((a.casefold(), v.casefold()), 10**6), float(n_[0]) if n_ else 10**6, v))
        return tuple(out)

    def named_as(self, line: dict) -> str:
        """What a line is about: Trail Runner 2, Slate"""
        return self.called(line["item"]) + (f", {line['color']}" if line.get("color") else "")

    def size_words(self, item: str) -> str:
        """Black 9: the color first."""
        return " ".join(v for _a, v in sorted(self.attr.get(item, {}).items(), key=lambda x: (not COLOR.search(x[0]), x[0]))) or item

    def home_of(self, item: str, style: str, company: str) -> str:
        return self.home.get((item, company)) or self.home.get((style, company)) or ""


class Likeness:
    """Which item each new size starts like, in a group of stores.

    The similar item's same size and color. **A color the similar item was never made in** starts from the same size of the
    similar item's color that sold most in these stores, and ``words`` says so. A size it was never made in, or that sold
    nowhere here, has no figure. A style may be its own similar item: a color made after it was planned starts the same way.
    ``color``: the similar color the planner named; then no other is looked at, and there is nothing to say."""

    def __init__(self, items: Items, report: dict, similar: str, stores, color: str = ""):
        self.items, self.report, self.similar, self.stores, self.words, self._known, self.color = items, report, similar, sorted(stores), {}, {}, color
        self.have = {i: self._folded(i) for i in items.opened(similar, color)} if similar and items.is_style(similar) else {}
        by: dict = {}                                        # {the color attribute: {color: units sold here}}
        for i, h in self.have.items():
            for a in h:
                if COLOR.search(a):
                    c = by.setdefault(a, {})
                    c[h[a]] = c.get(h[a], 0) + sum(num((report.get(s, {}).get(i) or {}).get("sold")) for s in self.stores)
        self.colors = {a: set(c) for a, c in by.items()}
        self.best = {a: min(c, key=lambda v: (-c[v], v)) for a, c in by.items() if max(c.values()) > 0}

    def _folded(self, item: str) -> dict:
        return {a.casefold(): v.casefold() for a, v in self.items.attr.get(item, {}).items()}

    def match(self, item: str) -> str:
        """The similar item, or its size, that this item or size starts like; blank when there is none."""
        if item not in self._known:
            self._known[item] = self._match(item)
        return self._known[item]

    def _match(self, item: str) -> str:
        mine = self._folded(item)
        if not mine or not self.have:                        # an item with no sizes starts like an item with no sizes
            return "" if mine or self.have else self.similar
        same = next((i for i, h in self.have.items() if h == mine), "")
        if same and (same != item or any(figure(self.report.get(s, {}).get(item)) for s in self.stores)):
            return same                                      # its own style's: itself, once it sells
        for a, v in self.best.items():
            if a in mine:
                like = next((i for i, h in self.have.items() if h == {**mine, a: v}), "")
                if like and like != item:
                    ours, theirs = (next(w for k, w in self.items.attr[i].items() if k.casefold() == a) for i in (item, like))
                    if not self.color:
                        self.words.setdefault((ours, theirs, mine[a] in self.colors[a]), []).append(item)
                    return like
        return ""

    def at(self, store: str, like: str) -> Figure | None:
        """The figure at this store; where it did not sell here, the lowest of the other stores of the group, its level and
        its quantity from the same store."""
        here = figure(self.report.get(store, {}).get(like))
        if here:
            return here
        others = [f for s in self.stores if s != store and (f := figure(self.report.get(s, {}).get(like)))]
        return min(others, key=lambda f: (f.level, f.qty, f.store)) if others else None


# ---- the range -----------------------------------------------------------------------------------------------------------


class Book:
    """The range as it stands. A store's own line wins over its clusters'; of its clusters, one that has the item in is enough.
    In one place, the line of a color wins over the style's."""

    def __init__(self, clusters: dict, lines: list = ()):
        self.clusters = clusters                             # {cluster: {store}}
        self.member: dict = {}
        for c, stores in clusters.items():
            for s in stores:
                self.member.setdefault(s, []).append(c)
        self.lines = {self.key(r): dict(r) for r in lines}

    @staticmethod
    def key(r: dict) -> tuple:
        return r["item"], fold(r.get("color")), r.get("cluster") or "", r.get("store") or ""

    def line(self, item: str, cluster: str = "", store: str = "", color: str = "") -> dict | None:
        return self.lines.get((item, fold(color), cluster or "", store or ""))

    def _at(self, item: str, color: str, cluster: str = "", store: str = "") -> dict | None:
        """The line that decides in one place: the color's, else the style's."""
        return (self.line(item, cluster, store, color) if color else None) or self.line(item, cluster, store)

    @staticmethod
    def live(line: dict | None, on: datetime.date) -> bool:
        stop = day((line or {}).get("stop_on"))
        return bool(line) and bool(num(line.get("in_range"))) and not (stop and stop <= on)

    def rules(self, store: str, item: str, color: str = "") -> list:
        """The lines that decide for this store, for the style or for one color of it: its own, else its clusters'."""
        own = self._at(item, color, "", store)
        return [own] if own else [x for c in self.member.get(store, ()) if (x := self._at(item, color, c))]

    def decides(self, line: dict, store: str, color: str = "") -> bool:
        """This line of a change is one that decides for this store; a line for one store of a cluster stands for the cluster's."""
        return bool(line.get("cluster") and line.get("store")) or any(self.key(x) == self.key(line) for x in self.rules(store, line["item"], color))

    def orders(self, store: str, item: str, on: datetime.date, color: str = "") -> bool:
        """The store orders the item on this day, or will once it joins: in range, and its ordering not stopped."""
        return any(self.live(x, on) for x in self.rules(store, item, color))

    def first_day(self, store: str, item: str, on: datetime.date, color: str = "") -> datetime.date | None:
        """The first day the item is in this store's range, of the lines that still have it in; None where none has."""
        return min((day(x.get("from_date")) or on for x in self.rules(store, item, color) if self.live(x, on)), default=None)

    def of_store(self, store: str, on: datetime.date) -> set:
        """{(item, a color's own line or blank)} that this store orders."""
        here = {(i, k) for i, k, c, s in self.lines if s == store or c and c in self.member.get(store, ())}
        return {(i, k) for i, k in here if self.orders(store, i, on, k)}

    def covered(self, line: dict) -> list:
        """The lines of the range that this line of a change writes: its own; a style taken out whole takes its colors' lines in that
        place with it."""
        i, k, c, s = self.key(line)
        colors = [x["color"] for (i_, k_, c_, s_), x in self.lines.items() if (i_, c_, s_) == (i, c, s) and k_] if line["does"] == OUT and not k else []
        return [line, *({**line, "color": x} for x in sorted(colors))]

    def own(self, line: dict) -> list:
        """The lines a store has of its own for this item, or for one color of it: what *Follow its cluster* takes away."""
        i, k, _c, s = self.key(line)
        return [x for (i_, k_, _c_, s_), x in self.lines.items() if i_ == i and s_ == s and not _c_ and k_ in ((k,) if k else (k_,))]

    def take(self, line: dict) -> None:
        """The range as it will be once this line of a change is approved. A line for one store of a cluster (a store that
        joined it or left it) decides nothing: the cluster's own lines say what the store sells."""
        if line["does"] == FOLLOW:
            for x in self.own(line):
                del self.lines[self.key(x)]
            return
        for x in self.covered(line):
            self.lines[self.key(x)] = after(self.lines.get(self.key(x)), x)


def after(was: dict | None, line: dict) -> dict:
    """A range line once this line of a change is approved."""
    was = was or {}
    base = {"item": line["item"], "color": line.get("color") or "", "cluster": line.get("cluster") or "", "store": line.get("store") or "", "stop_on": line.get("stop_on") or None, "to_date": line.get("last_day") or None}
    if line["does"] == ADD:
        return {**was, **base, "in_range": 1, "from_date": line.get("from_date"), "similar_item": line.get("similar_item") or was.get("similar_item") or "",
                "similar_color": line.get("similar_color") or ("" if line.get("similar_item") else was.get("similar_color") or "")}
    return {**was, **base, "in_range": int(num(was.get("in_range")))}      # it stays in range until its last day: ``ended``


def ended(line: dict, today: datetime.date) -> bool:
    """A line still marked in range whose last day has passed or, with none given, whose ordering has stopped."""
    last, stop = day(line.get("to_date")), day(line.get("stop_on"))
    return bool(num(line.get("in_range"))) and bool(last < today if last else stop and stop <= today)


def scope(line: dict, clusters: dict) -> list:
    """The stores a line of a change is about."""
    return [line["store"]] if line.get("store") else sorted(clusters.get(line.get("cluster") or "", ()))


def problems(lines: list, items: Items, clusters: dict, stores: dict, today: datetime.date) -> list:
    """What must be put right before the change can be sent, each naming its line."""
    out, seen = [], {}
    for x in lines:
        i, what, row, color, twin_color = x["item"], items.named_as(x), items.row.get(x["item"]), x.get("color") or "", x.get("similar_color") or ""
        at = x.get("store") or x.get("cluster") or ""
        twin = seen.setdefault((i, fold(color), x.get("cluster") or "", x.get("store") or ""), x["name"])
        start, last, stop, like = day(x.get("from_date")), day(x.get("last_day")), day(x.get("stop_on")), items.row.get(x.get("similar_item") or "") or {}
        add = x["does"] == ADD
        wrong = (f"name a cluster or a store for {what}" if not at
                 else f"name the store that follows its cluster again for {what}" if x["does"] == FOLLOW and not x.get("store")
                 else f"the item {i} was not found" if not row
                 else f"{what} is one size. Range its style, {row['variant_of']}, and all its sizes follow" if row.get("variant_of")
                 else f"{what} at {at} is also on {twin}. Keep one of the two" if twin != x["name"]
                 else f"{x['store']} is a group of stores or is switched off" if x.get("store") and x["store"] not in stores
                 else f"the cluster {x['cluster']} was not found" if x.get("cluster") and x["cluster"] not in clusters
                 else f"{at} has no stores yet" if not scope(x, clusters)
                 else f"{items.called(i)} has no sizes yet. Make its sizes first" if add and items.is_style(i) and not items.opened(i)
                 else f"{items.called(i)} is not made in {color}" + (f": it is made in {named(sorted(items.colors(i).values()))}" if items.colors(i) else ", or in any color: leave Color blank") if color and not items.opened(i, color)
                 else f"{what} is disabled, past its end of life or not kept in stock, so nothing can order it" if add and not any(items.kept(z, today) for z in items.opened(i, color))
                 else f"the similar item {x['similar_item']} is one size. Name its style, {like['variant_of']}" if like.get("variant_of")
                 else f"{what} and the similar item {x['similar_item']}: one has sizes and the other has none. Name one that is made the same way" if like and add and items.is_style(i) != items.is_style(x["similar_item"])
                 else f"the similar item {x['similar_item']} is not made in {twin_color}" if like and add and twin_color and not items.opened(x["similar_item"], twin_color)
                 else f"the last day of {what} is before its first" if start and last and last < start
                 else f"the ordering of {what} would stop before it is in range" if add and stop and stop <= (start or today) else "")
        if wrong:
            out.append(f"{x['name']}: {wrong}.")
    return out


def dated(line: dict, today: datetime.date, lead: int, lasts: int) -> dict:
    """A line's days, those left blank filled in: *From* is today; a leave's ordering stops today or, where a last day is
    given, one order's worth of days and the lead time before it."""
    out = {**line, "from_date": day(line.get("from_date")), "stop_on": day(line.get("stop_on")), "last_day": day(line.get("last_day")), "suggested": ""}
    if out["does"] == ADD:
        out["from_date"] = out["from_date"] or today
    if not out["stop_on"] and (out["does"] == OUT or out["last_day"]):
        first = out["from_date"] + datetime.timedelta(days=1) if out["does"] == ADD else today
        out["stop_on"] = first
        if out["last_day"]:
            out["stop_on"] = max(out["last_day"] - datetime.timedelta(days=lead + lasts), first)
            out["suggested"] = f"An order placed on {said(out['stop_on'])} arrives {lead} days later and is meant to last {lasts}, up to its last day, {said(out['last_day'])}."
    return out


def starts_on(start: datetime.date, lead: int) -> datetime.date:
    """The day a level is written, so that the goods are there on the first day."""
    return start - datetime.timedelta(days=lead + AHEAD)


# ---- the plan ------------------------------------------------------------------------------------------------------------


NO_FIRST = {"first_qty": 0.0, "first_kind": "", "first_from": "", "first_unit": "", "first_factor": 0.0, "first_by": "", "first_submit": "", "first_state": "", "first_open": 0, "first_need": 0.0, "waits": 0}
WAITS_IN = "Its first order here is in {}, which starts its level."


class Pair(dict):
    """One size at one store. What a first order would add is read as nothing where there is none, and takes no room: one change may
    hold 150,000 of these."""

    def __missing__(self, key):
        return NO_FIRST[key]


class Plan:
    """A change opened into pairs of store and item.

    ``report`` {store: {item: the report's line}} for the dates; ``held`` {(item, store): {in_stock, on_order}}; ``levels``
    {item: [{store, level, qty, stop, kind}]}, every reorder row an item has; ``orders`` {(item, store): the numbers of the open
    requests and orders that hold it}; ``usual`` the site's usual lead time; ``mostly`` {store: how most of its levels order};
    ``first`` works out the first orders (``buy.First``), None where no line has one."""

    def __init__(self, lines: list, items: Items, clusters: dict, stores: dict, book: Book, report: dict, held: dict, today: datetime.date,
                 usual: int = LEAD_TIME, levels: dict | None = None, orders: dict | None = None, last: datetime.date | None = None,
                 mostly: dict | None = None, first=None):
        self.items, self.clusters, self.stores, self.report, self.held, self.today, self.usual, self.levels = items, clusters, stores, report, held, today, usual, levels or {}
        self.orders, self.last, self.mostly, self.first = orders or {}, last or today, mostly or {}, first      # the last day of the sales looked at
        self.was = Book(clusters, book.lines.values())       # the range as it stands
        self.now = book                                      # and with every line of the change taken in
        self.lines = lines
        for x in lines:
            self.now.take(x)
        self.pairs: dict = {}                                # {store: [pair]}
        self.of_line = {x["name"]: self._line(x) for x in lines}
        if first:
            first.warehouses(self)

    def group(self, line: dict) -> set:
        """The stores whose sales a new item may start from: its cluster's, or those of the store's clusters."""
        if line.get("cluster"):
            return set(self.clusters.get(line["cluster"], ())) | set(scope(line, self.clusters))
        return {line["store"]}.union(*(self.clusters[c] for c in self.now.member.get(line["store"], ())))

    def _pair(self, line: dict, store: str, item: str, does: str, on, **more) -> dict:
        r = self.report.get(store, {}).get(item) or {}
        p = Pair({"line": line["name"], "item": item, "ranged_item": line["item"], "does": does, "day": on.isoformat(), "level": 0.0, "qty": 0.0, "most": 0.0, "has_most": 0,
             "request_type": r.get("request_type") or "", "result": "", "why": "", "starts_like": "", "style": 0, "already": 0,
             "color": "" if more.get("style") else self.items.color_of(item), "size": "" if more.get("style") else self.items.size_of(item), "named": self.items.named_as(line),
             "had_row": int(r.get("level_now") is not None), "was_level": num(r.get("level_now")), "was_qty": num(r.get("qty_now")), "was_most": num(r.get("max_now")),
             "store": store, "last_day": line["last_day"].isoformat() if line.get("last_day") else "", **more})
        self.pairs.setdefault(store, []).append(p)
        return p

    def _row(self, item: str, store: str) -> dict:
        return next((r for r in self.levels.get(item, ()) if r["store"] == store), {})

    def _line(self, line: dict) -> dict:
        """What this line will do when the change is approved: its pairs, its figures and its words."""
        if line["does"] == FOLLOW:
            return self._follow(line)
        item, color, stores = line["item"], line.get("color") or "", scope(line, self.clusters)
        whole, by = self.items.is_style(item) and not color, {}
        for z in self.items.opened(item, color):
            by.setdefault(self.items.color_of(z), []).append(z)
        by = by or {"": []}
        out = {"joins": [], "leaves": [], "stands": 0, "stores": len(stores), "apart": set(), "first": None}
        add = line["does"] == ADD
        like, own = ((Likeness(self.items, self.report, i, self.group(line), c) for i, c in ((line.get("similar_item") or "", line.get("similar_color") or ""), (item, ""))) if add else (None, None))
        for store in stores:
            mine = {c: zs for c, zs in by.items() if not (add and self._apart(line, c))}      # a color with a line of its own here follows that one
            out["apart"] |= set(by) - set(mine)
            if add:
                here = [c for c in mine if self.now.orders(store, item, self.today, c)]
                if mine and not here:
                    out["stands"] += 1                       # the store's own line keeps it out
                    continue
                out["joins"] += [self._join(line, store, z, like, own) for c in here for z in mine[c] if self.items.kept(z, self.today)]
                if whole and self._row(item, store).get("stop"):      # its style was stopped here: a size made later would be too
                    self._pair(line, store, item, JOIN, line["from_date"], style=1, had_row=1)
            if line.get("stop_on"):
                stops = [c for c in mine if not self.now.orders(store, item, line["stop_on"], c)]
                if mine and not stops:
                    out["stands"] += 1                       # its own line, or another of its clusters, keeps it in
                    continue
                out["leaves"] += [p for c in stops for z in mine[c] if (p := self._leave(line, store, z))]
                if whole and stops:                          # a size made later is stopped with its style
                    row = self._row(item, store)
                    self._pair(line, store, item, LEAVE, max(line["stop_on"], self.today), style=1, had_row=int(bool(row)), was_level=num(row.get("level")), was_qty=num(row.get("qty")))
        if add and out["joins"]:
            if self.first:
                out["first"] = self.first.line(self, line, out["joins"])
            if not wants_level(line):
                for p in out["joins"]:
                    if not p["result"] and not p["already"]:
                        p.update(result=NEVER, why="No reorder level was asked for.", waits=0)
        return self._words(line, out, like)

    def _follow(self, line: dict) -> dict:
        """A store's own line goes, and its clusters' lines decide for it again: what they have in joins there, on their day or
        today, and stops when theirs stops; what they do not have stops today."""
        item, store, color, by = line["item"], line["store"], line.get("color") or "", {}
        out = {"joins": [], "leaves": [], "stands": 0, "stores": 1, "apart": set(), "first": None}
        what, clusters = self.items.named_as(line), named(self.now.member.get(store, ()))
        for z in self.items.opened(item, color):
            by.setdefault(self.items.color_of(z), []).append(z)
        like, days, group = None, {}, self.group(line)
        for c, sizes in by.items():
            rule = min((x for x in self.now.rules(store, item, c) if self.live(x, self.today)), key=lambda x: day(x.get("from_date")) or self.today, default=None)
            if rule:
                sub = {**line, "does": ADD, "from_date": max(day(rule.get("from_date")) or self.today, self.today), "stop_on": day(rule.get("stop_on")), "last_day": day(rule.get("to_date"))}
                like, own = (Likeness(self.items, self.report, i, group, k) for i, k in ((rule.get("similar_item") or "", rule.get("similar_color") or ""), (item, "")))
                days = {k: sub[k] for k in ("from_date", "last_day")}
                out["joins"] += [self._join(sub, store, z, like, own) for z in sizes if self.items.kept(z, self.today)]
            else:
                sub = {**line, "does": OUT, "stop_on": self.today}
            if sub["stop_on"]:
                days["stop_on"] = sub["stop_on"]
                out["leaves"] += [p for z in sizes if (p := self._leave(sub, store, z))]
        if not wants_level(line):
            for p in out["joins"]:
                if not p["result"] and not p["already"]:
                    p.update(result=NEVER, why="No reorder level was asked for.")
        row = self._row(item, store) if self.items.is_style(item) and not color else {}
        if out["joins"] and row.get("stop"):                 # its style was stopped here: a size made later would be too
            self._pair(line, store, item, JOIN, days["from_date"], style=1, had_row=1)
        elif not out["joins"] and self.items.is_style(item) and not color:
            self._pair(line, store, item, LEAVE, self.today, style=1, had_row=int(bool(row)), was_level=num(row.get("level")), was_qty=num(row.get("qty")))
        got = self._words({**line, "does": ADD if out["joins"] else OUT, "stop_on": None, **days, "similar_item": like.similar if like else ""}, out, like)
        own = "Its own line goes: " if self.was.own(line) else ""
        return {**got, "words": f"{own}{store} follows {clusters or 'no cluster'} for {what} again. {got['words']}"}

    @staticmethod
    def live(line: dict, on: datetime.date) -> bool:
        return Book.live(line, on)

    def _apart(self, line: dict, color: str) -> bool:
        """This color has a line of its own where a line for the style whole stands."""
        return bool(color and not line.get("color") and self.now.line(line["item"], line.get("cluster") or "", "" if line.get("cluster") else line.get("store") or "", color))

    def _join(self, line: dict, store: str, item: str, like: Likeness, own: Likeness) -> dict:
        start, row, color = line["from_date"], self.items.row.get(item) or {}, self.items.color_of(item)
        ranged = {"range_from": start.isoformat()}
        ends = self.was.first_day(store, line["item"], self.today, color) and not self.was.orders(store, line["item"], start, color)      # an earlier change stops it before this one starts it
        if ordered(self.report.get(store, {}).get(item)) and not ends:
            r = self.report[store][item]                     # looked at again on the day: a stop may come before this change is approved
            kind = r.get("request_type") or "Purchase"
            return self._pair(line, store, item, JOIN, max(starts_on(start, self._lead(row, kind)), self.today), already=1, request_type=kind, level=num(r.get("level_now")), qty=num(r.get("qty_now")),
                              most=num(r.get("max_now")), has_most=int(num(r.get("max_now")) > 0), **ranged)
        source = like.match(item)
        if (self.items.row.get(source) or {}).get("stock_uom") != row.get("stock_uom"):
            source = ""
        f = like.at(store, source) if source else None
        if not f:                                            # an item with sales of its own is its own similar item
            source, f = item, own.at(store, item)
        if not f:
            return self._pair(line, store, item, JOIN, max(start, self.today), result=NO_LEVEL, why="No starting level: nothing will be ordered for it.", **ranged)
        # how this store is supplied with it, or with the item it is like
        kind = next((k for i in (item, source) if (k := (self.report.get(store, {}).get(i) or {}).get("request_type"))), "") or line.get("first_order") not in (None, "", "None") and self.mostly.get(store) or f.kind
        size = f" ({self.items.size_words(source)})" if self.items.attr.get(source) else ""
        why = f"As {self.items.called(source)}{size} sold " + ("here" if f.store == store else f"at {f.store}")
        return self._pair(line, store, item, JOIN, max(starts_on(start, self._lead(row, kind)), self.today), level=f.level, qty=f.qty, most=f.most or 0.0, has_most=int(f.most is not None),
                          request_type=kind, starts_like=why[:140], returns=int(source == item), **ranged)

    def _lead(self, row: dict, kind: str) -> int:
        """An item's own lead time is its supplier's, so goods moved from a warehouse never take it."""
        return (kind != TRANSFER and int(num(row.get("lead_time_days")))) or self.usual

    def _leave(self, line: dict, store: str, item: str) -> dict | None:
        """A pair whose ordering stops: every one the store has a level for, sells, still holds or was about to start, so that
        no press of the report's button brings it back. One the store never had, or has stopped already, has nothing to stop."""
        r, h = self.report.get(store, {}).get(item), self.held.get((item, store)) or {}
        here = r and (has_level(r) or not no_longer_ordered(r)) or not r and (num(h.get("in_stock")) or num(h.get("on_order")))
        if line["does"] == OUT and not here and not self.was.orders(store, line["item"], self.today, self.items.color_of(item)):
            return None
        return self._pair(line, store, item, LEAVE, max(line["stop_on"], self.today))

    # ---- what the approver reads ----

    def _words(self, line: dict, out: dict, like: Likeness | None) -> dict:
        items, item, joins, leaves = self.items, line["item"], out["joins"], out["leaves"]
        what = items.named_as(line)
        none, already = [p for p in joins if p["result"] == NO_LEVEL], [p for p in joins if p["already"]]
        start = [p for p in joins if not p["result"] and not p["already"]]
        waits, soon = [p for p in start if p["waits"]], [p for p in start if not p["waits"]]
        at = lambda ps: len({p["store"] for p in ps})        # noqa: E731
        w, look, stock, coming = [], [], 0.0, 0.0
        if line["does"] == ADD:
            w.append(f"In range in {many(at(joins), 'store')} from {said(line['from_date'])}.")
            if out["first"]:
                w += out["first"]["words"]
                look += out["first"]["look"]
                none = [p for p in none if p["item"] not in out["first"]["none"]]      # the size curve says why, once
            for ps in (soon, waits):
                if ps:
                    days = sorted({p["day"] for p in ps})
                    w.append(f"Reorder levels of {spread([p['level'] for p in ps])} and order quantities of {spread([p['qty'] for p in ps])}{' a size' if items.is_style(item) else ''} start in "
                             f"{many(at(ps), 'store')} " + ("once their first order has arrived." if ps is waits else f"on {said(days[0])}" + (f" to {said(days[-1])}" if len(days) > 1 else "") + "."))
            if joins and not wants_level(line):
                w.append("No reorder level starts: none was asked for.")
            if start:
                least = num((items.row.get(item) or {}).get("min_order_qty"))
                if any(p["qty"] < least and p["request_type"] != TRANSFER for p in start):
                    w.append(f"Its supplier's least order is {n(least)}, more than some of these quantities.")
            if already:
                w.append(f"{many(at(already), 'store')} {'orders' if at(already) == 1 else 'order'} it already, and nothing changes there.")
            look += self._none(line, [p for p in none if not p["first_qty"]]) + self._none(line, [p for p in none if p["first_qty"]], True)
            got, one = {p["item"] for p in start}, "" if whole_line(line) else what
            for (ours, theirs, made), z in like.words.items():
                if (count := len(got & set(z))) and line["similar_item"] == item:
                    look.append(f"{one or f'{what}, {ours}'}: it has no sales yet, so {many(count, 'size')} {'starts' if count == 1 else 'start'} from {theirs}, the color that sold most in these stores.")
                elif count:
                    look.append(f"{one or f'{what}, {ours}'}: {items.called(line['similar_item'])} was not made in it{' in this size' if made and count == 1 else ' in these sizes' if made else ''}, so {many(count, 'size')} "
                                f"{'starts' if count == 1 else 'start'} from {theirs}, the color that sold most in these stores.")
            dry = {} if out["first"] else self._from_warehouse(line, start)      # a line with a first order says itself what its warehouse buys
            look += [f"{many(len(dry['']), 'store')} of these {'is' if len(dry['']) == 1 else 'are'} filled by transfer, and {what} names no usual warehouse: whoever sends it chooses one."] if '' in dry else []
            out["not_bought"] = {home: s for home, s in dry.items() if home}
            if self.last < self.today - datetime.timedelta(days=ORDER_LASTS) and (left := {p["store"] for p in start if p.get("returns") and num((self.held.get((p["item"], p["store"])) or {}).get("in_stock")) > 0}):
                look.append(f"{what}: {many(len(left), 'store')} still {'holds' if len(left) == 1 else 'hold'} some from before. Reorder Levels by Store leaves its level alone for the first weeks. If it has not sold there by then, the report offers to lower it: leave those lines unticked.")
        if line.get("stop_on"):
            stock, coming = (sum(num((self.held.get((p["item"], p["store"])) or {}).get(k)) for p in leaves) for k in ("in_stock", "on_order"))
            numbers = sorted({x for p in leaves for x in self.orders.get((p["item"], p["store"]), ())})
            w.append(f"Ordering stops in {many(at(leaves), 'store')} on {said(line['stop_on'])}: {n(stock)} in stock and {n(coming)} on order there today." + (f" Open: {named(numbers)}." if numbers else "") if leaves
                     else "No store has a reorder level for it or sold it, so no ordering stops.")
            w += [line["suggested"]] if line.get("suggested") else []
            look += self._last_store(line, leaves)
        gone = sorted(c for c in out["apart"] if line["does"] == ADD and not Book.live(self.now.line(item, line.get("cluster") or "", "" if line.get("cluster") else line.get("store") or "", c), max(line["from_date"], self.today)))
        if gone and whole_line(line):
            look.append(f"{what}: {named(gone)} {'was' if len(gone) == 1 else 'were'} taken out here and {'stays' if len(gone) == 1 else 'stay'} out. To bring {'it' if len(gone) == 1 else 'one'} back, add a line that names the color.")
        out["apart"] -= set(gone)
        if out["apart"] and whole_line(line):
            w.append(f"{named(sorted(out['apart']))} {'has a line' if len(out['apart']) == 1 else 'have lines'} of {'its' if len(out['apart']) == 1 else 'their'} own here, which {'stands' if len(out['apart']) == 1 else 'stand'}.")
        if out["stands"]:
            one = out["stands"] == 1
            w.append(f"{many(out['stands'], 'store')} {'has' if one else 'have'} it from {'its' if one else 'their'} own range line or another cluster, which stands.")
        figs = {f"{k}_{b}": f([p[k] for p in start], default=0) for k in ("level", "qty") for b, f in (("least", min), ("most", max))}
        return {**out, "words": " ".join(w), "look": look, "in_stock": stock, "on_order": coming, "with_level": at(start), "without_level": at(none), **figs}

    def _none(self, line: dict, none: list, after: bool = False) -> list:
        """What gets no starting level, in words that cannot be missed. ``after``: a first order brings it all the same."""
        what, by = self.items.named_as(line), {}
        for p in none:
            by.setdefault(p["item"], set()).add(p["store"])
        groups: dict = {}
        for i, stores in sorted(by.items()):
            groups.setdefault(frozenset(stores), []).append(i)
        kept = [z for z in self.items.opened(line["item"], line.get("color") or "") if self.items.kept(z, self.today)]
        out = []
        for stores, sizes in groups.items():
            which = what if len(sizes) == len(kept) else f"{what}, {named(self.items.size_of(z) if line.get('color') else self.items.size_words(z) for z in sizes)}"
            hint = "" if line.get("similar_item") else " Name a similar item, or set its levels by hand."
            if any((self.report.get(s, {}).get(z) or {}).get("season_over") for s in stores for z in self.items.opened(line.get("similar_item") or line["item"], line.get("similar_color") or "")):
                hint = " What it starts like had ended its season by the last of the days compared: compare with days that end while it still sold, or set its levels by hand."
            out.append(f"{which}: no starting level in {many(len(stores), 'store')}. " + ("After the first order nothing reorders" if after else "Nothing will be ordered for") + f" {'it' if len(sizes) == 1 or which == what else 'them'} there.{hint}")
        return out

    def _from_warehouse(self, line: dict, start: list) -> dict:
        """{a warehouse nobody was told to buy the item for, blank where the item names none: the stores it fills}."""
        dry = {}
        for p in start:
            if p["request_type"] == TRANSFER:
                home = self.items.home_of(p["item"], line["item"], (self.stores.get(p["store"]) or {}).get("company"))
                h = self.held.get((p["item"], home)) or {}
                if not home or not (num(self._row(p["item"], home).get("level")) or num(h.get("in_stock")) or num(h.get("on_order"))):
                    dry.setdefault(home, set()).add(p["store"])
        return dry

    def _last_store(self, line: dict, leaves: list) -> list:
        """The warehouse that filled the last stores to order an item goes on being bought for."""
        gone, homes, what = {(p["item"], p["store"]) for p in leaves}, set(), self.items.named_as(line)
        for p in leaves:
            home = p["request_type"] == TRANSFER and self.items.home_of(p["item"], line["item"], (self.stores.get(p["store"]) or {}).get("company"))
            if home and num(self._row(p["item"], home).get("level")) and (p["item"], home) not in gone and not any(
                    r["kind"] == TRANSFER and num(r["level"]) and (p["item"], r["store"]) not in gone for r in self.levels.get(p["item"], ())):
                homes.add(home)
        return [f"No store will order {what} from {h} any more, and {h} still has a level for it. To stop it there too, add a line: Take out, store {h}." for h in sorted(homes)]


def first_days(plan: Plan | None) -> dict:
    """{JOIN: the day the first level starts, LEAVE: the day the first ordering stops}, None where none does."""
    return {w: min((p["day"] for ps in plan.pairs.values() for p in ps if p["does"] == w and not p["result"] and not p["already"] and not p["waits"]), default=None) if plan else None for w in (JOIN, LEAVE)}


def not_bought(plan: Plan, lines: list, who: str = "") -> list:
    """The items of these lines that their stores' warehouse was never told to buy, all of a warehouse's in one sentence: how many stores wait for each, and who planned them."""
    by: dict = {}
    for x in lines:
        for home, stores in plan.of_line[x["name"]].get("not_bought", {}).items():
            by.setdefault(home, {}).setdefault(plan.items.named_as(x), set()).update(stores)
    out = []
    for home, items in sorted(by.items()):
        one, waits = len(items) == 1, [f"{what} for {many(len(s), 'store')}" for what, s in sorted(items.items())]
        out.append(f"{NOT_BOUGHT}: {named(waits)}. {home} has none of {'it' if one else 'them'} in stock or on order and no level for {'it' if one else 'them'}, and no first order is asked for here"
                   + (f". Planned by {who}." if who else ".") + f" Give {'it' if one else 'each'} a first order, or buy {'it' if one else 'them'} for the warehouse.")
    return out


def whole_line(line: dict) -> bool:
    return not line.get("color")


def wants_level(line: dict) -> bool:
    """A reorder level is asked for: by the line, or by its change where the line leaves it to that."""
    says = text(line.get("level_too"))
    return bool(num(line.get("start_levels", 1))) if says in ("", AS_THE_CHANGE) else says == "Yes"


def week_at(item: str, store: str, items: Items, report: dict, first: datetime.date, last: datetime.date, color: str = "", rate=pace) -> float:
    """A week of an item's sales at one store, its sizes together. ``rate``: ``over_days`` for a store's weight, ``a_day`` for what it will sell."""
    return 7 * sum(rate(r, first, last) for z in items.opened(item, color) if (r := report.get(store, {}).get(z)) and num(r.get("sold")) > 0)


def shown(item: str, stores, items: Items, report: dict, first: datetime.date, last: datetime.date, color: str = "") -> dict:
    """The figures beside an item in some stores: sold; the stores that sold it; a week in those stores; in stock; the
    stores that order it; the stores where it ran out. A style is its sizes together."""
    sold = week = stock = 0.0
    sellers = orders = dry = 0
    for s in stores:
        got = [r for z in items.opened(item, color) if (r := report.get(s, {}).get(z))]
        units = sum(num(r.get("sold")) for r in got)
        sold, stock = sold + units, stock + sum(num(r.get("in_stock")) for r in got)
        week += week_at(item, s, items, report, first, last, color)
        sellers += units > 0
        orders += any(ordered(r) for r in got)
        dry += any(r.get("ran_out") for r in got)
    return {"sold": round(sold, 3), "stores_sold": sellers, "a_week": round(week / sellers, 1) if sellers else 0.0, "in_stock": round(stock, 3), "stores_ordering": orders, "ran_out": dry}


def store_week(lines: dict, since: datetime.date, last: datetime.date) -> dict:
    """One store's sales of a category: sold, and a week's sales with each item counted from the day the store first had it.
    ``first_stocked`` is the day the store was first stocked, where everything it sold came inside the dates."""
    got = [r for r in lines.values() if num(r.get("sold")) > 0]
    came = [day(r.get("first_here")) for r in got]
    first = min(came) if got and all(came) else None
    weeks = round(((last - first).days + 1) / 7) if first else 0
    return {"sold": round(sum(num(r["sold"]) for r in got), 3), "a_week": round(sum(over_days(r, since, last) for r in got) * 7, 1), "first_stocked": first.isoformat() if first else None,
            "note": f"First stocked {many(max(1, weeks), 'week')} ago" if first else ""}


# ---- the notice ----------------------------------------------------------------------------------------------------------


def parts(pairs: list, items: Items) -> list:
    """A store's pairs cut into notices of ``PART`` lines, an item's sizes in their own order: 8, 9, 10."""
    pairs = sorted(pairs, key=lambda p: (p["does"] != JOIN, p["ranged_item"], p["color"], not p["style"], items.place(p["item"]), p["item"], p["day"]))
    return [pairs[i:i + PART] for i in range(0, len(pairs), PART)]


def _table(head: list, rows: list) -> str:
    e = html.escape
    return "<table class=\"table table-bordered\"><tr>" + "".join(f"<th>{e(h)}</th>" for h in head) + "</tr>" + "".join("<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in r) + "</tr>" for r in rows) + "</table>"


def notice_words(pairs: list, items: Items, held: dict, store: str) -> dict:
    """What a store reads: what joins its range and from when, what leaves and when its ordering stops, and what is there."""
    joins, leaves = {}, {}
    for p in pairs:
        if not p["style"] and p["does"] != BUY:
            (joins if p["does"] == JOIN else leaves).setdefault((p["range_from"] if p["does"] == JOIN else p["day"], p["named"], p["ranged_item"]), []).append(p)
    off = any(p["last_day"] for p in pairs)                  # a day it must be off the shelf by
    sent = any(p["first_qty"] for p in pairs if p["does"] == JOIN)
    body, rows = "", []
    for (start, what, i), ps in sorted(joins.items()):
        on = [p for p in ps if not p["result"] and not p["already"]]
        bare = sum(p["result"] == NO_LEVEL for p in ps)
        firsts = [n(sum(p["first_qty"] for p in ps)) if any(p["first_qty"] for p in ps) else ""] if sent else []
        when = lambda on: "once the first order has arrived" if all(p["waits"] for p in on) else f"from {said(min(p['day'] for p in on if not p['waits']))}" + ("; the rest once the first order has arrived" if any(p["waits"] for p in on) else "")      # noqa: E731
        rows.append([what, said(start), *firsts, f"level {spread([p['level'] for p in on])} and order {spread([p['qty'] for p in on])}{' a size' if items.is_style(i) else ''}, {when(on)}" + (f"; {many(bare, 'size')} with no level" if bare else "") if on
                     else "ordered here already" if any(p["already"] for p in ps) else "none: a one-off buy" if any(p["result"] == NEVER for p in ps) else "no level: nothing is ordered by itself", *([said(ps[0]["last_day"])] if off else [])])
    if rows:
        body += "<h4>Joins your range</h4>" + _table(["Item", "In range from", *(["First order"] if sent else []), "Reorder levels", *(["Off the shelf by"] if off else [])], rows)
    comes = {(what, i) for _d, what, i in joins}                     # what joins for a season and stops at its end does not leave the range today
    if ends := sorted((stop, what) for stop, what, i in leaves if (what, i) in comes):
        body += "<h4>Ordering stops at the end of the season</h4>" + _table(["Item", "Ordering stops on"], [[what, said(stop)] for stop, what in ends])
    leaves = {k: ps for k, ps in leaves.items() if k[1:] not in comes}      # red in for blue: blue leaves
    rows = [[what, said(stop), *(n(sum(num((held.get((p["item"], store)) or {}).get(k)) for p in ps)) for k in ("in_stock", "on_order")), *([said(ps[0]["last_day"])] if off else [])] for (stop, what, _i), ps in sorted(leaves.items())]
    if rows:
        body += "<h4>Leaves your range</h4>" + _table(["Item", "Ordering stops on", "In stock today", "On order", *(["Off the shelf by"] if off else [])], rows)
    rows = {}
    for p in (p for p in pairs if p["does"] == BUY):
        rows.setdefault((p["first_submit"], p["named"]), []).append(p["first_qty"])
    if rows:
        body += "<h4>First orders to buy for this warehouse</h4>" + _table(["Item", "Quantity", "Submit by"], [[what, n(sum(qs)), said(by)] for (by, what), qs in sorted(rows.items())])
    return {"summary": body, "joins": len({i for _d, _w, i in joins}), "leaves": len({i for _d, _w, i in leaves})}


def change_words(plan: Plan, lines: list) -> str:
    """The change in one table: each line and what it does. The first 200; the list has them all."""
    rows = [[f"{x['does']} {plan.items.named_as(x)}: {x.get('store') or x.get('cluster')}", plan.of_line[x["name"]]["words"]] for x in lines[:200]]
    return _table(["Line", "What happens when it is approved"], rows) + (f"<p>And {len(lines) - 200:,} more: open Range change lines.</p>" if len(lines) > 200 else "")


NOT_BOUGHT = "In the plan, not bought"
NOTHING_COMES = ("Nothing will be ordered", NOT_BOUGHT, "not ordered", "Not drafted", "names no usual warehouse", "leave it out of the orders")
SMALL = re.compile(r"^(?P<what>.+): in (?P<stores>[\d,]+) stores? the first quantity(?: of some sizes)? is not above the starting level")


def worst_first(look: list) -> list:
    """What an approver should read first: goods that will not come. And a small thing that many lines share is said once, last."""
    small = [m for x in look if (m := SMALL.match(x))]
    if len(small) > 1:
        by: dict = {}                                        # one color may stand on a line for each of several clusters; a store of two of them gets it from one
        for m in small:
            by[m["what"]] = by.get(m["what"], 0) + int(m["stores"].replace(",", ""))
        look = [x for x in look if not SMALL.match(x)] + [f"The first quantity of some sizes is not above the starting level, so the first reorder follows as soon as the goods arrive: {named(f'{what} in ' + many(k, 'store') for what, k in sorted(by.items()))}."]
    return sorted(look, key=lambda x: 0 if any(w in x for w in NOTHING_COMES) else 2 if SMALL.match(x) or x.startswith("The first quantity of some sizes") else 1)


def first_of(sentences: list, most: int = 50) -> str:
    """The first of many sentences, and how many more there are: a field holds only so much."""
    lines = list(dict.fromkeys(sentences))
    return "\n".join(lines[:most]) + (f"\nAnd {len(lines) - most:,} more: each line says its own, under What happens." if len(lines) > most else "")


def options_on(lines, on: datetime.date) -> int:
    """How many options a cluster's range lines hold on a day: a style planned whole is one; planned color by color, each color is one."""
    return len({(x["item"], fold(x.get("color"))) for x in lines if num(x.get("in_range")) and not ended(x, on) and (day(x.get("from_date")) or on) <= on})


def options_said(count: int, most: int, on: datetime.date | None) -> str:
    """38 of the 40 options set for it; 42 options on 1 Mar 2027, 2 over the 40 set for it"""
    when = f" on {said(on)}" if on else ""
    return f"{many(count, 'option')}{when}, {count - most:,} over the {most:,} set for it" if count > most else f"{count:,} of the {many(most, 'option')} set for it{when}"


def over(options: dict) -> list:
    """It is said, never refused."""
    return [f"{c}: {options_said(*got)}." for c, got in sorted(options.items()) if got[0] > got[1]]


def totals(lines: list, clusters: dict, options: dict | None = None) -> str:
    """Main street (22 stores): 12 items join, 3 leave. 38 of the 40 options set for it."""
    by, most = {}, {}
    for x in lines:
        where = x.get("store") or f"{x['cluster']} ({many(len(clusters.get(x['cluster'], ())), 'store')})"
        if not x.get("store") and (got := (options or {}).get(x["cluster"])):
            most[where] = f" {options_said(*got)}."
        by.setdefault(where, (set(), set(), set()))[(ADD, OUT, FOLLOW).index(x["does"])].add(x["item"])      # a shoe planned in two colors is one item, as its stores' notices count it
    return "\n".join(f"{k}: " + ", ".join([f"{many(a, 'item')} {'joins' if a == 1 else 'join'}"] * bool(a) + [f"{many(b, 'item')} {'leaves' if b == 1 else 'leave'}"] * bool(b)
                                       + [f"{many(c, 'item')} {'follows' if c == 1 else 'follow'} its cluster again"] * bool(c)) + "." + most.get(k, "") for k, (a, b, c) in sorted((k, map(len, v)) for k, v in by.items()))


SUBMITS = "This site submits its own requests from reorder levels: what the new levels call for is submitted too."
DRAFTS = "This site drafts each store's order every morning from its reorder levels (Replenishment). A buyer checks each draft and sends it."
BY_HAND = "Nothing orders from reorder levels on this site by itself. Draft each store's order from its notice, or order as you do today."


def how_ordered(submits: bool, drafts: bool) -> str:
    """What turns a level into an order here. A site that submits its own requests comes first: *Replenishment* drafts nothing there."""
    return f"{SUBMITS if submits else DRAFTS if drafts else BY_HAND} Approved after a day it names, what was due that day is done at once."


def carried(pending: list, trouble: int, waits: int = 0, coming: int = 0, requests: tuple = (0, 0), begun: bool = False) -> str:
    """How far an approved change is, in words: *Under way* from its first drafted request or its first level on. ``pending`` the pairs not done yet, as (does, day); KEEP a store that orders the
    item already, looked at again on the day. ``waits`` the levels that wait for their first order, ``coming`` the lines
    of first orders whose goods have not all arrived, ``requests`` (its requests that are still drafts, those submitted), ``begun`` a level has started or stopped."""
    drafts, sent = requests if coming else (0, 0)
    asked = (f"{many(sent, 'request')} submitted, {drafts:,} still {'a draft' if drafts == 1 else 'drafts'}" if drafts and sent else f"{many(drafts, 'request')} drafted for a buyer to submit" if drafts
             else f"{many(sent, 'request')} submitted, goods still to come" if sent else "its first orders are still to be drafted" if coming else "")
    orders = [x for x in (asked, f"{many(waits, 'level')} {'waits' if waits == 1 else 'wait'} for {'its' if waits == 1 else 'their'} first order" if waits else "") if x]
    head = "Under way" if begun or drafts or sent else "Not yet"
    if orders and not pending:
        return f"{head}: {', '.join(orders)}."
    if pending:
        first = {k: min(str(d) for w, d in pending if w == k) for k in {w for w, _d in pending}}
        words = [f"{what} on {said(first[k])}" for k, what in ((JOIN, "reorder levels start"), (LEAVE, "ordering stops")) if k in first] or [f"the stores that order it already are looked at again on {said(first[KEEP])}"]
        long, brief = (f"{head}: {', '.join([*orders[:1], ' and '.join(words), *orders[1:]])}." for orders, words in ((orders, words), ([x.replace(" for a buyer to submit", "").replace(", goods still to come", "") for x in orders[:1]], [x.replace("reorder levels", "levels") for x in words])))
        return long if len(long) <= 140 else brief      # the field holds 140: with both days it was cut inside a word
    if trouble:
        return f"Not finished: {many(trouble, 'line')} could not be done: the store notices say why. Tried daily for {RETRY_DAYS} days; after that, make a new change."
    return "Carried out."


# ---- the day a level is written --------------------------------------------------------------------------------------------


def row_for(pair: dict, store: str, again: bool = False) -> dict:
    """What ``set_reorder_levels`` is sent for a pair, with the row as it was last read: one changed since is refused by the
    site, and read again. ``again``: sent once more, whatever a size reads from its style's row."""
    had = {"level_now": num(pair["was_level"]), "qty_now": num(pair["was_qty"])} if num(pair["had_row"]) else {} if again else {"level_now": None, "qty_now": None}
    out = {"item_code": pair["item"], "store": store, "level_new": num(pair["level"]), "qty_new": num(pair["qty"]), "not_ordered_from": None, **had, **({"max_now": num(pair["was_most"])} if had else {})}
    if pair["does"] == LEAVE:
        return {**out, "level_new": 0, "qty_new": 0, "not_ordered_from": str(pair["day"])}
    # the store's maximum comes with the level: where the figure has none, an old one goes, or it would cut the order
    out["max_new"] = num(pair["most"]) if num(pair["has_most"]) else 0
    return {**out, "request_type": pair["request_type"]} if pair.get("request_type") else out


def done(pair: dict, row: dict | None, today: datetime.date) -> bool:
    """The item's row at the store, read back, says what this pair was to do."""
    if not row:
        return False
    stop, same = day(row.get("stop")), lambda a, b: abs(num(a) - num(b)) < 1e-6
    if pair["does"] == LEAVE:
        return bool(stop) and stop <= today and same(row["level"], 0) and same(row["qty"], 0)
    return not stop and same(row["level"], pair["level"]) and same(row["qty"], pair["qty"])
