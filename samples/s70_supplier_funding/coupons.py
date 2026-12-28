"""S70 — *Coupon results* (since 0.7): what a coupon did over some days. The pure core, with no network, shared by the service
and its tests; which orders count is ``spf.py``'s.

The till keeps a coupon in three places, and only the first is a count of its uses:

- **on the sale**, one *Transaction Coupon* row for each line it touched: the coupon record's name, its serial number, and
  what it took off, as text. A sale with the coupon on three lines used it once;
- **on the sale that gave it out**, one *Coupon Detail* row for each coupon given (``custom_coupon_issue``);
- **in the Coupon Ledger**, one row for each coupon given out, with a mark once it cannot be used again. A return writes the
  same mark when it takes a coupon back, and a canceled sale leaves its mark there, so the marks are more than the uses.

An order counts once, on the day it was first placed, so the weeks of a campaign add up. A changed order is booked again, and its
coupon rows depend on the release. Release 26.12.0 copies them as they were: their text still says what the coupon took off the
first order, so it is worked out again for the units the order has now. From 27.1.0 the till writes them again: on the lines the
coupon is on now (a size swapped for another it names), with what it takes off them. An order whose goods it no longer names then
has no row, and is no use of it. ``taken_off`` reads both, line by line."""

from __future__ import annotations

import spf

RESULT = "PP SPF Coupon Result"
NOT_COUNTED = "Not counted"
# rows a press reads: past the first it asks for fewer days; past the others it leaves out what became of the coupons given out
MOST_SALES, MOST_GIVEN, MOST_LATER = 10000, 20000, 20000
HALF_CENT = 0.005                   # how near two prices are the same one, as the till compares them
FIGURES = ("used", "sales", "taken_off", "given", "given_used", "taken_back", "on_canceled", "still_out", "summary", "currency",
           "coupon_title")
_text, _num, _date = spf._text, spf._num, spf._date


def use_prefix(prefix: str) -> None:
    global RESULT
    RESULT = f"{prefix} Coupon Result"


def terms_of(doc: dict) -> dict | str:
    """{coupon, start, end}, or the sentence that says what to fix."""
    name, coupon, start, end = _text(doc.get("name")), _text(doc.get("coupon")), _date(doc.get("from_date")), _date(doc.get("to_date"))
    if not coupon or not start or not end:
        return f"{name}: choose the coupon and both dates, then press again."
    if end < start:
        return f"{name}: To is before From. Correct the dates, then press again."
    return {"coupon": coupon, "start": start, "end": end}


# ---- which sales used it -------------------------------------------------------------------------------------------

def _is_change(row: dict) -> bool:
    return _text(row.get("mode")) == "Order" and bool(_text(row.get("previous")))


def unknown_orders(rows: list) -> list:
    """The orders these name as the one they replace, and that are not among them: placed before the days read (or a
    quotation, which is no order)."""
    names = {_text(r.get("name")) for r in rows}
    return sorted({_text(r.get("previous")) for r in rows if _is_change(r)} - names)


def sales_of(rows: list, older: set, window: tuple) -> dict:
    """{sale: {``name``, ``day``, ``store``, ``sales``, ``cut``, ``serials``, ``order``, ``chain``, ``inside``}}, each order as it was last changed.

    ``rows``: one for each sale and serial number (``name``, ``day``, ``mode``, ``previous``, ``store``, ``serial``, ``sales``: the
    sale's total before tax, ``cut``: its coupon rows added up); ``older``: the orders placed before the days read. ``chain``: the
    sale and the orders it replaced, back to the first. ``inside``: it was rung, or first placed, in ``window``."""
    by_name: dict = {}
    for r in rows:
        s = by_name.setdefault(_text(r.get("name")), {
            "name": _text(r.get("name")), "day": _date(r.get("day")), "store": _text(r.get("store")), "sales": _num(r.get("sales")),
            "cut": 0.0, "serials": set(), "order": _text(r.get("mode")) == "Order", "previous": _text(r.get("previous")) if _is_change(r) else ""})
        s["cut"] += _num(r.get("cut"))
        s["serials"] |= {_text(r.get("serial"))} - {""}
    replaced = {s["previous"] for s in by_name.values()}
    out = {}
    for name, s in by_name.items():
        if name in replaced:
            continue
        chain = [name]
        while by_name[chain[-1]]["previous"] in by_name and by_name[chain[-1]]["previous"] not in chain:
            chain.append(by_name[chain[-1]]["previous"])
        first = by_name[chain[-1]]
        out[name] = {**s, "chain": chain, "inside": first["previous"] not in older and bool(first["day"])
                     and window[0] <= first["day"] <= window[1]}
    return out


def _off_one(x: dict, lines: dict, cuts: dict, first: str) -> float:
    """What the coupon takes off one unit of the line ``x``. The coupon's row on the line counts where it says what the line itself
    books. Otherwise the row is an older order's: the line is followed back to the one it was copied from while its price a unit is
    the same, up to the ``first`` order, whose rows are its own. A price that changed on the way is not the coupon's any more."""
    seen: set = set()
    while x and _num(x.get("qty")) > 0:
        qty, cut = _num(x.get("qty")), cuts.get((_text(x.get("parent")), int(_num(x.get("idx"))), _text(x.get("item"))), 0.0)
        booked = _num(x.get("list")) * qty - _num(x.get("amount"))
        if _text(x.get("parent")) == first or (cut and abs(booked - cut) <= HALF_CENT * qty + HALF_CENT + 1e-9):
            return cut / qty
        seen.add(_text(x.get("name")))
        was = lines.get(_text(x.get("source")))
        if not was or _text(was.get("name")) in seen or abs(_num(was.get("rate")) - _num(x.get("rate"))) >= HALF_CENT:
            return 0.0
        x = was
    return 0.0


def taken_off(sale: dict, lines: list, rows: list, returns: list) -> float:
    """What the coupon took off ``sale``, less the part that belongs to goods given back, for a changed order or a sale with
    a return. ``lines``: the lines of its ``chain`` (``parent``, ``name``, ``idx``, ``item``, ``qty``, ``source``: the line it was copied
    from, and what it books: ``list`` and ``rate`` for one, ``amount``); ``rows``: the coupon's rows on the chain's sales (``parent``,
    ``line``, ``item``, ``cut``); ``returns``: the lines given back (``against``, ``source``, ``qty``)."""
    mine = {_text(x.get("name")): x for x in lines if _text(x.get("parent")) in sale["chain"]}
    cuts: dict = {}
    for r in rows:
        k = (_text(r.get("parent")), int(_num(r.get("line"))), _text(r.get("item")))
        cuts[k] = cuts.get(k, 0.0) + _num(r.get("cut"))
    back: dict = {}
    for r in returns:
        if _text(r.get("against")) == sale["name"]:
            back[_text(r.get("source"))] = back.get(_text(r.get("source")), 0.0) + abs(_num(r.get("qty")))
    return sum(_off_one(x, mine, cuts, sale["chain"][-1]) * max(_num(x.get("qty")) - back.get(_text(x.get("name")), 0.0), 0.0)
               for x in mine.values() if _text(x.get("parent")) == sale["name"])


# ---- the coupons the tills gave out --------------------------------------------------------------------------------

def followed(given: set, used: set, marks: dict, returns: set, known: set) -> dict:
    """What became of the coupons ``given`` out in the days (serial numbers): ``used`` on a sale that counts, whenever; ``back``: taken
    back when the goods that earned it were returned; ``canceled``: used on a sale or an order that was canceled, so it is spent.
    ``marks``: {serial number: the sale its Coupon Ledger row names}; ``returns``: those of these sales that are returns;
    ``known``: those that are still on the site."""
    rest = [marks[s] for s in given - used if marks.get(s)]
    return {"used": len(given & used), "back": sum(m in returns for m in rest), "canceled": sum(m in known - returns for m in rest)}


# ---- the result ----------------------------------------------------------------------------------------------------

def _count(n: int) -> str:
    return f"{n:,}"


def _part(n: int, of: int) -> str:
    """*1,250 (25%)*: under one in a hundred with a decimal, and never *100%* or *0%* for a part that is not."""
    if not of:
        return _count(n)
    pct = n / of * 100
    words = f"{min(max(pct, 0.1), 99.9):.1f}" if 0 < pct < 1 or 99 < pct < 100 else f"{pct:.0f}"
    return f"{_count(n)} ({words}%)"


def result_of(terms: dict, title: str, sales: list, money: dict, given: dict | None) -> dict:
    """The record's figures. ``sales``: the sales that count, each with its ``sales`` and ``cut`` as they stand after returns.
    ``money``: {store: its currency}; stores in two currencies are not added up: each store's row has its own.
    ``given``: None for a coupon the tills never gave out, else ``count`` (or words for it), ``out`` (given out, ever, with no mark: left out for a
    coupon with no serial numbers) and what became of them (``followed``: ``used``, ``back``, ``canceled``), or ``why`` that
    could not be followed."""
    stores: dict = {}
    for s in sales:
        r = stores.setdefault(s["store"], {"store": s["store"] or "No store", "currency": money.get(s["store"], ""), "used": 0, "sales": 0.0, "taken_off": 0.0})
        r["used"] += 1
        r["sales"] += s["sales"]
        r["taken_off"] += s["cut"]
    rows = [{**r, "sales": round(r["sales"], 2), "taken_off": round(r["taken_off"], 2)} for _k, r in sorted(stores.items())]
    one = len(set(money.values())) <= 1
    currency = next(iter(money.values()), "") if one else ""
    cur = f" {currency}" if currency else ""
    out = {"used": len(sales), "sales": round(sum(r["sales"] for r in rows), 2) if one else 0, "taken_off": round(sum(r["taken_off"] for r in rows), 2) if one else 0,
           "stores": rows, "currency": currency, "coupon_title": title[:140],
           "given": NOT_COUNTED, "given_used": NOT_COUNTED, "taken_back": NOT_COUNTED, "on_canceled": NOT_COUNTED, "still_out": NOT_COUNTED}
    s = (f"{terms['coupon']}, {terms['start']} to {terms['end']}: used on {_count(len(sales))} sale{'' if len(sales) == 1 else 's'}"
         + (f", {spf._money(out['sales'])}{cur} before tax, {spf._money(out['taken_off'])}{cur} taken off." if one else
            ". Its stores keep more than one currency, so the amounts are by store, each in its own."))
    if given is None:
        s += " The tills gave none out, so there is no share."
    else:
        out["given"] = given["count"] if isinstance(given["count"], str) else _count(given["count"])
        s += f" Given out by the tills: {out['given']}"
        if given.get("why"):
            s += f"; {given['why']}."
        else:
            out.update(given_used=_part(given["used"], given["count"]), taken_back=_count(given["back"]), on_canceled=_count(given["canceled"]))
            s += f", {out['given_used']} used so far."
        if "out" in given:
            out["still_out"] = _count(given["out"])
            s += f" Still out: {out['still_out']}."
    return {**out, "summary": s}
