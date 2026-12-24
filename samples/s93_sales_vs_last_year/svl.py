"""S93 — *Sales vs last year*: the pure core (no framework, no network), shared by the service and its tests.

A comparison (*Sales against last year*, ``PP SVL Comparison``) names a store or a group of stores, up to 12 months, an item
group if wanted, and what its lines show. For each month M, and for the same month a year before:

    sales = the till's sales + the invoices + the old system's rows        each before tax, after discounts, returns off

**A month counts only when it can be compared:** it is over, and sales are held for it and for the same month a year before,
at the stores asked for. Any other month is left out of both sides and named, so a part year never reads as growth.

``asked`` reads the record; ``place`` finds its stores; ``months_of`` decides which months count; ``Tally`` adds up the
grouped answers as they come; ``result`` makes the lines and the sentence that says what was compared.

What counts as a sale is S68's (``samples/s68_daily_flash/fls.py``, ``NOT_SOLD`` and the invoices' store), so the two apps
agree, but for opening invoices, which the flash counts: a till order counts when it is handed over or billed, never when it is placed. ``verify`` and ``message`` are S54's
(``samples/s54_sell_through/sst.py``). A defect in either is a defect there: report it on the Partner Programme's board.
"""

from __future__ import annotations

import base64
import calendar
import datetime
import hashlib
import hmac
import time

PREFIX = "PP SVL"
COMPARISON, OLD = "PP SVL Comparison", "PP SVL Old System Sales"
SKEW_S = 300                    # a press stamped further than this from our clock is refused (a replay window)
MONTHS_MAX = 12
LINES_MAX = 1000                # lines on one comparison, the last of them the others added up (S54's proven save)
NOT_SOLD = ("Order", "Delivery", "Quotation")      # S68's: what an order sold is on its Sales Invoice
NO_STORE = "No store"           # an invoice with no Set Source Warehouse, nor on the invoice it credits
ITEM, GROUP, STORE, MONTH = "Item", "Item group", "Store", "Month"
DRAFT, WORKING, DONE = "Draft", "Working", "Done"
NEW, GONE, NO_ITEM, NO_CODE = "Not sold a year before", "Not sold now", "No item here", "No item code"
LATE_START = 4                  # a store whose month begins later than this day, with no old rows in it, holds a part of it
THREE_DECIMALS = {"BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"}
NAMED_MAX = 5                   # stores or months the sentence names before it only counts them


def use_prefix(prefix: str):
    """The record types under another prefix: *IVENDNEXT SVL Comparison* for the library's app."""
    global PREFIX, COMPARISON, OLD
    PREFIX, COMPARISON, OLD = prefix, f"{prefix} Comparison", f"{prefix} Old System Sales"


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


def pressed(body: dict) -> str:
    """The pressed comparison's name, or ``ValueError``. One a press."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    if len(ctx["records"]) != 1:
        raise ValueError("one comparison a press")
    rec = ctx["records"][0]
    if not isinstance(rec, dict) or rec.get("doctype") != COMPARISON or not isinstance(rec.get("name"), str) or not rec["name"]:
        raise ValueError("not a comparison")
    return rec["name"]


def message(body: str, level: str = "success", title: str = "Sales against last year") -> dict:
    """The answer in the extension point's closed vocabulary (title at most 60, body at most 280)."""
    return {"message": {"title": title[:60], "body": body if len(body) <= 280 else body[:279] + "…", "level": level},
            "refresh": True}


def text(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


# ---- months: each is its first day ---------------------------------------------------------------------------------

def month_on(day: datetime.date, more: int = 0) -> datetime.date:
    """The first day of ``day``'s month, ``more`` months on."""
    n = day.year * 12 + day.month - 1 + more
    return datetime.date(n // 12, n % 12 + 1, 1)


def year_before(month: datetime.date) -> datetime.date:
    return month_on(month, -12)


def month_end(month: datetime.date) -> datetime.date:
    return month.replace(day=calendar.monthrange(month.year, month.month)[1])


def key(month: datetime.date) -> str:
    """As the old system's file has it: ``2026-07``."""
    return f"{month.year:04}-{month.month:02}"


def last_over(today: datetime.date) -> datetime.date:
    """The last month that is over in every time zone: from the 2nd of the next one, by UTC's date."""
    return month_on(today - datetime.timedelta(days=1), -1)


def words(month: datetime.date) -> str:
    return f"{calendar.month_name[month.month]} {month.year}"


def _listed(names: list) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def period(months: list) -> str:
    """*March 2027* · *April to June 2027* · *April to June 2027 and August 2027*: each run of months once."""
    runs: list = []
    for m in sorted(months):
        if runs and month_on(runs[-1][1], 1) == m:
            runs[-1][1] = m
        else:
            runs.append([m, m])
    said = [words(a) if a == b else f"{calendar.month_name[a.month] if a.year == b.year else words(a)} to {words(b)}" for a, b in runs]
    return _listed(said)


class Ask:
    def __init__(self, name, store, item_group, show_by, months, today):
        self.name, self.store, self.item_group, self.show_by, self.months, self.today = name, store, item_group, show_by, months, today
        # what the grouped answers must be split by, beside the item
        self.bucket = show_by if show_by in (STORE, MONTH) else ""
        # by store or by month alone, each sale's own total answers; anything about items needs the sales' lines
        self.lines = show_by in (ITEM, GROUP) or bool(item_group)


def _date(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(v or "")[:10])
    except ValueError:
        return None


def asked(doc: dict, today: datetime.date) -> Ask | str:
    """The comparison as the service uses it, or the sentence that says what to do (shown to the person who pressed)."""
    store = text(doc.get("store"))
    if not store:
        return "Choose the store, or a group of stores, then press Compare."
    first, last, over = _date(doc.get("first_month")), _date(doc.get("last_month")), last_over(today)
    last = month_on(last) if last else (over if not first or month_on(first) <= over else month_on(first))
    first = month_on(first) if first else last
    if first > last:
        return "First month is after Last month. Put them in order, then press Compare."
    n = (last.year - first.year) * 12 + last.month - first.month + 1
    if n > MONTHS_MAX:
        return f"That is {n} months. Choose at most {MONTHS_MAX}, then press Compare."
    if first > over:
        return f"{words(first)} is not over yet. Compare it from 2 {calendar.month_name[month_on(first, 1).month]}."
    show = text(doc.get("show_by")) or ITEM
    return Ask(doc.get("name") or "", store, text(doc.get("item_group")), show if show in (ITEM, GROUP, STORE, MONTH) else ITEM,
               [month_on(first, i) for i in range(n)], today)


# ---- the stores asked for ------------------------------------------------------------------------------------------

def under(rows: list, top: str, parent: str) -> set:
    """``top`` and everything under it, from rows of ``name`` and ``parent``."""
    kids: dict = {}
    for r in rows:
        kids.setdefault(text(r.get(parent)), []).append(r.get("name"))
    out, todo = {top}, [top]
    while todo:
        for k in kids.get(todo.pop(), []):
            if k and k not in out:
                out.add(k)
                todo.append(k)
    return out


class Place:
    """The stores asked for: ``stores`` by name, ``tills`` {till: its store}, and ``whole`` when it is the whole company,
    which also takes the invoices that name no store."""

    def __init__(self, company, stores, tills, whole, label, only_company, called, every_till):
        self.company, self.stores, self.tills, self.whole, self.label = company, stores, tills, whole, label
        self.only_company = only_company       # the site has one company: its old rows need no list of stores
        self.called = called                   # {store: the name people call it by}
        self.every_till = every_till           # a group that holds every store: its sales are read without naming the tills

    def store_of(self, r: dict) -> str | None:
        """An invoice row's store (its own, else the one on the invoice it credits), or None when it is not asked for."""
        s = text(r.get("store")) or text(r.get("against_store"))
        return s if s in self.stores else (NO_STORE if self.whole and not s else None)


def place(ask: Ask, warehouses: list, profiles: list) -> Place | str:
    """The stores a comparison names. The company's top warehouse group is the whole company, as on the daily flash."""
    mine = {r["name"]: r for r in warehouses if r.get("name")}
    top = mine.get(ask.store)
    if not top:
        return f"{ask.store} was not found. Choose the store again, then press Compare."
    company = text(top.get("company"))
    whole = bool(num(top.get("is_group"))) and not text(top.get("parent_warehouse"))
    own = [r for r in warehouses if text(r.get("company")) == company]
    stores = {r["name"] for r in own} if whole else under(own, ask.store, "parent_warehouse")
    tills = {p["name"]: text(p.get("warehouse")) or NO_STORE for p in profiles
             if p.get("name") and text(p.get("company")) == company and (whole or text(p.get("warehouse")) in stores)}
    called = {r["name"]: text(r.get("warehouse_name")) or r["name"] for r in own}
    label = "all stores" if whole else called[ask.store] + (" and the stores under it" if num(top.get("is_group")) else "")
    return Place(company, stores, tills, whole, label, len({text(r.get("company")) for r in warehouses}) < 2, called,
                 len(tills) == sum(text(p.get("company")) == company for p in profiles))


# ---- which months can be compared ----------------------------------------------------------------------------------

class Totals:
    """What each month holds before any item is read: by month and store, iVendNext's own sales and the old system's."""

    def __init__(self):
        self.own: dict = {}         # {(month, store): sales}
        self.old: dict = {}
        self.sales: dict = {"till": {}, "invoices": {}}        # {day: how many}, to size the reads that follow
        self.first: dict = {}       # {(month, store): iVendNext's first day of sales in it}

    def add_own(self, kind: str, day, store: str | None, sales, count) -> None:
        d = _date(day)
        if not d:
            return
        self.sales[kind][d] = self.sales[kind].get(d, 0) + int(num(count))
        if store is not None:
            k = (month_on(d), store)
            self.own[k] = self.own.get(k, 0.0) + num(sales)
            self.first[k] = min(d, self.first.get(k, d))

    def add_old(self, month: str, store: str, sales) -> None:
        d = _date(text(month) + "-01")
        if d:
            self.old[(d, store)] = self.old.get((d, store), 0.0) + num(sales)

    def months(self, which: dict) -> set:
        return {m for m, _ in which}

    def held(self) -> set:
        return self.months(self.own) | self.months(self.old)

    def stores(self, month) -> set:
        """The stores that sold in ``month``, in either system."""
        return {s for d in (self.own, self.old) for m, s in d if m == month} - {NO_STORE}


def months_of(ask: Ask, totals: Totals) -> tuple[list, list] | str:
    """(the months that count, [(why, the months left out for it)]), or what to say when none counts."""
    held, over = totals.held(), last_over(ask.today)
    late = [m for m in ask.months if m > over]
    rest = [m for m in ask.months if m <= over]
    no_before = [m for m in rest if year_before(m) not in held]
    no_now = [m for m in rest if m not in held and m not in no_before]
    good = [m for m in rest if m not in no_before and m not in no_now]
    if not good:
        if no_before:
            return (f"Nothing is held for {period([year_before(m) for m in no_before])} at the stores asked for. Load it from your old "
                    "system, or choose a month with a year of sales behind it.")
        return f"No sales are held for {period(no_now)} here. Choose another month or store."
    return good, [(why, ms) for why, ms in (("not over yet", late), ("nothing is held for the year before", no_before),
                                            ("no sales are held", no_now)) if ms]


def spans(days: dict, months: list, most: int, by_month: bool) -> list:
    """The days of ``months`` cut into runs [(first, last)] of at most ``most`` sales each (a day is never cut), so that no read
    is long however big the chain. ``by_month``: a run never crosses a month's end. A month with no sale is not read; in any other
    every day is, because a day that sold only gifts and even swaps has a total of 0 and is not counted in ``days``."""
    out: list = []
    for m in sorted(months):
        every = [m + datetime.timedelta(days=i) for i in range(calendar.monthrange(m.year, m.month)[1])]
        if not any(days.get(d) for d in every):
            continue
        for d in every:
            n = days.get(d, 0)
            last = out[-1] if out else None
            joined = last and month_on(last[1], 1) >= m and not (by_month and last[1] < m)
            if joined and last[2] + n <= most:
                last[1], last[2] = d, last[2] + n
            else:
                out.append([d, d, n])
    return [(a, b) for a, b, _ in out]


# ---- adding up -----------------------------------------------------------------------------------------------------

def same(code) -> str:
    """An item is matched by its code, without spaces at the ends and whatever the case."""
    return str(code or "").strip().casefold()


class Tally:
    """The grouped answers added up as they come: {(bucket, item): [quantity, sales, quantity before, sales before]}. The
    bucket is a store or a month where the lines show those, else blank."""

    def __init__(self):
        self.sums: dict = {}
        self.codes: dict = {}       # {item: its code as written}
        self.old: dict = {}         # {item: the old system's sales, both years}

    def add(self, before: bool, bucket, code, quantity, sales) -> None:
        k = (bucket, same(code))
        s = self.sums.setdefault(k, [0.0, 0.0, 0.0, 0.0])
        s[2 if before else 0] += num(quantity)
        s[3 if before else 1] += num(sales)
        if k[1]:
            self.codes.setdefault(k[1], str(code).strip())

    def old_code(self, code, sales) -> None:
        k = same(code)
        self.codes.setdefault(k, str(code).strip())
        self.old[k] = self.old.get(k, 0.0) + num(sales)


# ---- the result ----------------------------------------------------------------------------------------------------

def _line(name, code, s, note="", item=False) -> dict:
    q, m, q0, m0 = (round(x, 4) for x in s)
    return {"line_name": name[:140], "code": code[:140], "by_item": int(item), "quantity": q if item else 0, "quantity_before": q0 if item else 0,
            "sales": m, "sales_before": m0, **_change(m, m0),
            "note": note or (NEW if not m0 and not q0 else GONE if not m and not q else "")}


def _change(now: float, before: float) -> dict:
    return {"change": round(now - before, 4), "change_pct": round(100.0 * (now - before) / before, 1) if before > 0 else 0,
            "has_change_pct": int(before > 0)}


def result(ask: Ask, at: Place, tally: Tally, totals: Totals, months: list, left_out: list, items: dict, groups: set | None, currency: str) -> dict:
    """What the service writes on the comparison. ``items``: {item: its Item row (``name``, ``item_name``, ``item_group``)};
    ``groups``: the item group asked for and those under it, or None for every item."""
    acc: dict = {}
    for (bucket, k), s in tally.sums.items():
        item = items.get(k)
        if groups is not None and (item or {}).get("item_group") not in groups:
            continue
        what = {ITEM: k, GROUP: (item or {}).get("item_group") or ""}.get(ask.show_by, bucket)
        a = acc.setdefault(what, [0.0, 0.0, 0.0, 0.0])
        for i in range(4):
            a[i] += s[i]
    lines = []
    for what, s in acc.items():
        if not any(round(x, 4) for x in s):
            continue
        if ask.show_by == ITEM:
            item = items.get(what)
            code = (item or {}).get("name") or tally.codes.get(what, what)
            # an invoice's typed line names no item; an old code that is none is said so
            lines.append(_line((item or {}).get("item_name") or code or NO_CODE, code, s, "" if item or not what else NO_ITEM, item=True))
        elif ask.show_by == GROUP:
            lines.append(_line(what or NO_ITEM, "", s, "" if what else NO_ITEM))
        elif ask.show_by == STORE:
            lines.append(_line(at.called.get(what, what), "", s))
        else:
            lines.append({**_line(words(what), "", s), "_month": what})
    if ask.show_by == MONTH:
        lines.sort(key=lambda r: r.pop("_month"))
    else:
        lines.sort(key=lambda r: (-abs(r["change"]), r["line_name"], r["code"]))
    cut = 0
    if len(lines) > LINES_MAX:
        rest = lines[LINES_MAX - 1:]
        lines, cut = lines[:LINES_MAX - 1], len(rest)
        others = _line(f"{cut:,} others", "", [sum(r[f] for r in rest) for f in ("quantity", "sales", "quantity_before", "sales_before")],
                       " ", item=ask.show_by == ITEM)
    if ask.show_by != MONTH:
        lines.sort(key=lambda r: (r["change"], r["line_name"], r["code"]))           # the largest fall first
    if cut:
        lines.append({**others, "note": ""})
    now, before = (round(sum(s[i] for s in acc.values()), 4) for i in (1, 3))
    for r in lines:
        r["currency"] = currency
    return {"first_month": ask.months[0].isoformat(), "last_month": month_end(ask.months[-1]).isoformat(), "status": DONE, "currency": currency,
            "sales": now, "sales_before": before, **_change(now, before), "lines": lines,
            "compared": sentence(ask, at, tally, totals, months, left_out, items, now, before, currency, cut)}


def money(x: float, currency: str) -> str:
    return f"{x:,.{3 if currency in THREE_DECIMALS else 2}f}"


def _some(names: list, more: str) -> str:
    names = sorted(names)
    return _listed(names if len(names) <= NAMED_MAX else [*names[:NAMED_MAX], f"{len(names) - NAMED_MAX} more {more}"])


def sentence(ask, at, tally, totals, months, left_out, items, now, before, currency, cut) -> str:
    """What the figures and the lines show, in words a buyer reads: it stays true whatever is typed on the form after it."""
    was = [year_before(m) for m in months]
    about = f", {ask.item_group} and the groups under it" if ask.item_group else ""
    out = [f"{period(months)} against {period(was)}, {at.label}{about}.",
           f"Sales {money(now, currency)} against {money(before, currency)} {currency}.".replace(" .", ".")]
    old, own = {m for m in totals.months(totals.old) if m in was}, {m for m in totals.months(totals.own) if m in was}
    if old and not own:
        out.append("All of the year before came from the old system.")
    elif old:
        out.append("The year before came partly from the old system.")
    # a store that changed or opened within the month, with no old rows for its first days: the month it has is a part of one
    part = [f"{at.called.get(s, s)} from {d.day} {words(m)}" for (m, s), d in sorted(totals.first.items(), key=lambda x: (x[1], x[0][1]))
            if m in {*months, *was} and (m, s) not in totals.old and d.day > LATE_START and s != NO_STORE]
    if part:
        out.append(f"A part of a month is held for {_some(part, 'stores')}.")
    both = sorted({m for m, _ in totals.old.keys() & totals.own.keys()} & {*months, *was})          # at one store, never two that changed apart
    if both:
        out.append(f"Both systems sold in {period(both)}: right for the month you changed over, a sign of a wrong file in any other.")
    one: dict = {}
    for m in months:            # month by month: a store whose old rows begin late sold in both years, and still reads as growth
        for s in totals.stores(m) ^ totals.stores(year_before(m)):
            one.setdefault(at.called.get(s, s), []).append(m)
    if one:
        out.append(f"Sold in only one of the two years: {_some([s + (f' ({period(ms)})' if len(ms) < len(months) else '') for s, ms in one.items()], 'stores')}.")
    unknown = [k for k in tally.old if k not in items]
    if unknown:
        n, worth = len(unknown), money(sum(tally.old[k] for k in unknown), currency)
        what = f"{n:,} old code{'' if n == 1 else 's'} ({worth}) {'is not an item' if n == 1 else 'are not items'} in iVendNext"
        out.append(f"{what}, so {'it has' if n == 1 else 'they have'} no item group and {'is' if n == 1 else 'are'} not counted." if ask.item_group else f"{what}.")
    if left_out:
        out.append("Left out: " + "; ".join(f"{period(ms)}, {why}" for why, ms in left_out) + ".")
    if cut:
        out.append(f"The {LINES_MAX - 1:,} largest changes show; {cut:,} others are added up in one line.")
    return " ".join(out)
