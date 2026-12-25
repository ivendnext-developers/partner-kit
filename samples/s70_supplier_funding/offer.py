"""S70 — *Promotion funding*: the check before an offer's first day (0.8), the pure core (no framework, no network).

Before a promotion's first day *Work out* has no sales to add up, so it says what the offer will do: what each item sells at
in the offer, what is left after its cost, which items sell below cost, the units it takes to earn the same, and whether the
stock covers what the same days sold a year ago, by store. Every figure is a sum a buyer can check by hand:

- **the price now** is the store's own price list on the offer's first day (``price_on``), as the till picks it: the price for
  everyone, in the unit and for the quantity of one full deal;
- **the price in the offer** is one full deal of the item shared over its units (``deal_price``), measured at the till for each
  kind of offer (README, *How the figures are made*);
- **before tax** is by the share the item's own sales show (``shares_of``): the app reads no tax set-up;
- **the cost** is the store's own valuation rate, else the item's (``spf.costs_of``);
- **the units** are those of the same weekdays a year before (``last_year``), else of as many days up to yesterday.

``check_of`` puts it together, ``summary_of`` says it. It books nothing, and no figure of it goes into a claim.
"""

from __future__ import annotations

import datetime
import math

import spf

YEAR = 364                      # a year back on the same weekday: a weekend's offer is laid beside a weekend
MOST_ROWS = 200                 # rows in each table: the ones to look at come first, and the summary says how many there are
NAMED = 5                       # names in one line of text
RATES = (0.01, 0.005, 0.0025, 0.001, 0.0005, 0.00025, 0.0001, 0.00005, 0.00001)     # the steps a rate of tax is set in, the roundest first
SAME_SHARE = 0.002              # shares of tax this close are one rate (a sale's cents are rounded)
FIELDS = ("check_summary", "check_days", "check_units", "check_margin_now", "check_margin_offer", "check_needed", "check_below",
          "check_left_out", "check_short", "check_like")
TABLES = ("check_items", "check_stores")
NOT_STARTED = "Not started"     # lift_words before the first day
FIXED_TYPE = "Fixed Price"
NO_COST, NO_TAX, MIX = "No cost", "Never sold, so its tax is not known", "Its price depends on what else is in the deal"


def _n(v) -> float:
    return spf._num(v)


def _t(v) -> str:
    return spf._text(v)


# ---- the days ------------------------------------------------------------------------------------------------------

def last_year(start: datetime.date, end: datetime.date) -> tuple[datetime.date, datetime.date]:
    """The same weekdays a year before."""
    back = datetime.timedelta(days=YEAR)
    return start - back, end - back


def lately(start: datetime.date, end: datetime.date, today: datetime.date) -> tuple[datetime.date, datetime.date]:
    """As many days as the offer runs, up to yesterday: what a chain with no sales a year ago is measured on."""
    return today - datetime.timedelta(days=(end - start).days + 1), today - datetime.timedelta(days=1)


# ---- the price -----------------------------------------------------------------------------------------------------

def price_on(rows: list, unit: str, qty: float, stock_unit: str, factor: float, day: str) -> float | None:
    """The price of one ``unit`` when ``qty`` of them are on the line: of the item's rows in force on ``day``, in that unit (or
    with no unit), the newest *Valid From* whose *Packing Unit* the quantity fits; with no row in the unit, the stock unit's
    price times ``factor``. None: there is none. As the till picks it (S43's ``picks``, without a customer's own price)."""
    mine = sorted((r for r in rows if _t(r.get("valid_from"))[:10] <= day and day <= (_t(r.get("valid_upto"))[:10] or day)),
                  key=lambda r: (_t(r.get("valid_from")), _t(r.get("uom"))), reverse=True)
    here = [r for r in mine if _t(r.get("uom")) in ("", unit)]
    if here:
        for r in here:
            pack = _n(r.get("packing_unit"))
            if not pack or round(qty % pack, 3) in (0, round(pack, 3)):
                return _n(r.get("price_list_rate"))
        return None
    stock = [r for r in mine if _t(r.get("uom")) in ("", stock_unit)]
    return _n(stock[0].get("price_list_rate")) * factor if stock else None


def offer_of(master: dict) -> dict:
    """What the deal's price needs of the promotion: its two sides, its fixed price and the items it leaves out."""
    rows = {k: [r for r in master.get(t) or [] if isinstance(r, dict)] for k, t in
            (("buy", "table_buy_items"), ("get", "table_get_items"), ("out", "table_promotion_exclusion_list"))}
    out = {k: {_t(r.get("source")) for r in rows["out"] if _t(r.get("source_type")) == k} for k in ("Item", "Item Group")}
    return {"buy": rows["buy"], "get": rows["get"], "out": out,
            "fixed": _n(master.get("get_item_at_fixed_price")) if master.get("promotion_type") == FIXED_TYPE else None}


def left_out(offer: dict, item: str, group: str) -> bool:
    return item in offer["out"]["Item"] or group in offer["out"]["Item Group"]


def _must(r: dict) -> bool:
    return _n(r.get("is_mandatory")) == 1


def _on(rows: list, item: str, group: str) -> list:
    return [r for r in rows if (_t(r.get("source_type")), _t(r.get("source_key"))) in (("Item", item), ("Item Group", group))]


def _off(r: dict, price: float, qty: float) -> float:
    """What one row takes off ``qty`` units at ``price``: a percentage of them, or an amount for all of them."""
    if _t(r.get("discount_type")) == "Amount":
        return min(_n(r.get("discount")), qty * price)
    return qty * price * _n(r.get("discount")) / 100


def deal_price(offer: dict, item: str, group: str, unit_of, price, factor) -> tuple | str:
    """(the price of a stock unit without the offer, the same in it), one full deal of ``item`` shared over its units, or why
    there is none. ``unit_of(row)``: the unit the row names, else the item's stock unit; ``price(item, unit, qty)``: the list
    price of one unit on a line of ``qty``, or None; ``factor(unit)``: the stock units in it, or None.

    As the till prices each kind (measured, 0.8): where an item is on both sides, the units it takes to buy are at the list
    price and only the *Get* row's discount counts; a *Buy* row's own discount counts for a named item that is not also on the
    *Get* side; a fixed price is shared over the *Get* rows that are mandatory, in proportion to their prices, and never puts
    a price up. Of several *Get* rows to choose from, the one that leaves the least."""
    buys, gets = _on(offer["buy"], item, group), _on(offer["get"], item, group)
    if offer["fixed"] is not None:
        gets = [r for r in gets if _must(r)]
    buys = [r for r in buys if _must(r)] + [r for r in buys if not _must(r)][:1]
    fixed = gets and offer["fixed"] is not None
    must, may = [r for r in gets if _must(r)], [r for r in gets if not _must(r)]
    found, why = None, ""
    for some in [must + [r] for r in may] or [must]:
        d = _deal(offer, item, group, buys, some, fixed, unit_of, price, factor)
        if isinstance(d, str):
            why = why or d
        elif found is None or d[1] < found[1]:
            found = d
    return found or why


def _deal(offer, item, group, buys, gets, fixed, unit_of, price, factor) -> tuple | str:
    qty: dict = {}
    for r in gets:
        qty[unit_of(r)] = qty.get(unit_of(r), 0.0) + _n(r.get("quantity"))
    for r in buys:
        u, n = unit_of(r), _n(r.get("quantity"))
        if n > 0:
            qty[u] = qty.get(u, 0.0) + n
        elif _n(r.get("amount")) > 0:       # bought by amount: the units that come to it, the discounted ones among them
            one = price(item, u, 1)
            if one:
                qty[u] = max(qty.get(u, 0.0), float(math.ceil(_n(r["amount"]) / one)))
    qty = {u: n for u, n in qty.items() if n > 0} or {unit_of({}): 1.0}
    prices = {u: price(item, u, n) for u, n in qty.items()}
    sizes = {u: factor(u) for u in qty}
    if None in prices.values():
        return "No price"
    if None in sizes.values():
        return f"No {next(u for u, f in sizes.items() if f is None)} among its units"
    listed, units = sum(n * prices[u] for u, n in qty.items()), sum(n * sizes[u] for u, n in qty.items())
    if fixed:
        whole = 0.0                         # the list price of everything the fixed price buys
        for r in (r for r in offer["get"] if _must(r)):
            n = _n(r.get("quantity"))
            if r in gets:
                whole += n * prices[unit_of(r)]
            elif _t(r.get("source_type")) != "Item":
                return MIX
            else:
                other = price(_t(r.get("source_key")), _t(r.get("uom")), n)
                if other is None:
                    return f"No price for {_t(r.get('source_key'))}"
                whole += n * other
        off = max(0.0, 1 - offer["fixed"] / whole) * sum(_n(r.get("quantity")) * prices[unit_of(r)] for r in gets) if whole else 0.0
    elif gets:
        off = sum(_off(r, prices[unit_of(r)], _n(r.get("quantity"))) for r in gets)
    else:
        off = sum(_off(r, prices[unit_of(r)], qty[unit_of(r)]) for r in buys if _t(r.get("source_type")) == "Item")
    return listed / units, max(listed - off, 0.0) / units


# ---- the tax -------------------------------------------------------------------------------------------------------

def share_of(net: float, gross: float, lines: float) -> float:
    """The part of a price that is before tax, from what ``lines`` sale lines came to. Each line's net is rounded to the cent (and
    a sale's last one carries what is left over), so the sums point at a rate and do not give it: 2 at 100.00 with 15% come to
    173.91. The roundest rate they allow is the rate; with none, what they give."""
    slack = min(0.01 * max(lines, 1), net / 2)
    low, high, seen = gross / (net + slack) - 1, gross / (net - slack) - 1, gross / net - 1
    for step in RATES:
        rate = round(seen / step) * step
        if low <= rate <= high:
            return 1 / (1 + rate)
    return net / gross


def shares_of(*reads: list):
    """``share(item, store)``: the part of a price that is before tax, from sales with no discount on the whole sale (``item``,
    ``store``, ``net``, ``gross``, ``lines``: how many lines they are, else one), the first read that has the item at the store, then anywhere; an item that never sold
    takes the others' share when they all have one; else None. Each read is asked before the next."""
    by_store, by_item, every = {}, {}, []
    for rows in reads:
        sums: dict = {}
        for r in rows:
            if isinstance(r, dict) and _n(r.get("gross")) > 0 and _n(r.get("net")) > 0:
                for k in ((_t(r.get("item")), _t(r.get("store"))), _t(r.get("item"))):
                    s = sums.setdefault(k, [0.0, 0.0, 0.0])
                    for i, v in enumerate((_n(r["net"]), _n(r["gross"]), _n(r.get("lines")) or 1.0)):
                        s[i] += v
        for k, s in sums.items():
            (by_store if isinstance(k, tuple) else by_item).setdefault(k, share_of(*s))
            if not isinstance(k, tuple):
                every.append(s)
    shares = [share_of(*s) for s in every]
    one = share_of(*(sum(s[i] for s in every) for i in range(3))) if shares and max(shares) - min(shares) <= SAME_SHARE else None
    return lambda item, store: by_store.get((item, store)) or by_item.get(item) or one


# ---- the check -----------------------------------------------------------------------------------------------------

def below(price: float, cost: float) -> bool:
    """A cent under, or for goods that cost less than a unit of money half a percent: never the rounding of a tax share."""
    return cost - price >= min(0.005, cost * 0.005) - 1e-9


def _some(names: list) -> str:
    return ", ".join(names[:NAMED]) + (f" and {len(names) - NAMED} more" if len(names) > NAMED else "")


def _of(n: int, m: int) -> str:
    return "" if m <= 1 or n >= m else f" at {n} of {m} stores"


def _q(x: float) -> str:
    return f"{x:,.2f}".rstrip("0").rstrip(".")


def _pct(part: float, whole: float) -> str:
    return f" ({part / whole * 100:.0f}%)" if whole else ""


def needed_of(units: float, now: float, there: float, basis: str, by_units: float, cap: float) -> tuple:
    """(the units that earn in the offer what ``units`` earn now, in words). ``now``, ``there``: the margin on ``units`` without
    the offer and in it, before the supplier's money; ``by_units``: that money on ``units`` (a fixed sum: the sum)."""
    if units <= 0:
        return None, ""
    if now <= 0:
        return None, "These units earn nothing now"
    if basis == spf.FIXED:
        times = (now - by_units) / there if there > 0 else None
    else:
        times = now / (there + by_units) if there + by_units > 0 else None
        if cap and (times is None or times * by_units > cap):       # past its cap the supplier pays no more
            times = (now - cap) / there if there > 0 else None
    if times is None:
        return None, "No number of units: each one sold loses money"
    if times <= 0:
        return 0, "None: the supplier's money covers it"
    n = math.ceil(round(times * units, 2))
    return n, f"{n:,} units ({(n - units) / units * 100:+,.0f}%)"


def check_of(offer: dict, terms: dict, items: dict, stores: list, prices: dict, lists: dict, factors: dict, share, costs: dict,
             stock: dict, sold: dict, like: dict | None, day: str, currency: str, mine: list | None = None) -> dict:
    """The check's figures and its two tables.

    ``items``: {item: its Item row}, of which ``mine`` are the funding's (None: all; a fixed price is shared with the others);
    ``prices``: {(price list, item): its Item Price rows}; ``lists``: {store: its price list};
    ``factors``: {(item, unit): stock units}; ``share``: ``shares_of``; ``costs``: ``spf.costs_of``; ``stock``: {(item, store):
    (on hand, on order)}; ``sold``, ``like``: {(item, store): units} of the days it is measured on and of the last like
    promotion (None: none is named); ``day``: the offer's first day."""
    deals: dict = {}

    def deal(item, plist):
        if (item, plist) not in deals:
            row = items[item]
            own = lambda i: _t((items.get(i) or {}).get("stock_uom"))  # noqa: E731
            size = lambda i, u: 1.0 if u in ("", own(i)) else factors.get((i, u))  # noqa: E731

            def price(i, unit, qty):
                rows = [r for r in prices.get((plist, i)) or [] if _t(r.get("currency")) in ("", currency)]
                return price_on(rows, unit or own(i), qty, own(i), size(i, unit) or 0.0, day) or None
            deals[item, plist] = deal_price(offer, item, _t(row.get("item_group")), lambda r: _t(r.get("uom")) or own(item), price,
                                            lambda u: size(item, u))
        return deals[item, plist]

    def cell(item, store):
        """One item at one store: its unit figures, or why there are none."""
        c = {"store": store, "units": max(sold.get((item, store), 0.0), 0.0), "why": ""}
        c["hand"], c["order"] = stock.get((item, store), (0.0, 0.0))
        plist, cost = lists.get(store) or "", costs.get((item, store)) or costs.get((item, ""))
        d = deal(item, plist) if plist else "No price list"
        part = None if isinstance(d, str) else share(item, store)
        if isinstance(d, str):
            c["why"] = f"No price on {plist}" if d == "No price" else d
        elif part is None:
            c["why"] = NO_TAX
        else:
            c.update(now=d[0] * part, there=d[1] * part)
        if not c["why"] and not cost:
            c["why"] = NO_COST                  # its prices still show
        elif not c["why"]:
            c.update(cost=cost, paid={
                spf.PER_UNIT: terms["rate"], spf.SHARE: (d[0] - d[1]) * terms["rate"] / 100}.get(terms["basis"], 0.0))
        return c

    names = [i for i in sorted(items if mine is None else mine) if i in items and not left_out(offer, i, _t(items[i].get("item_group")))]
    by_store = {s: {"store": s, "units_before": 0.0, "on_hand": 0.0, "on_order": 0.0, "like_units": 0.0, "short": []} for s in stores}
    lines, total = [], {"units": 0.0, "now": 0.0, "there": 0.0, "paid": 0.0, "sales_now": 0.0, "sales_there": 0.0}
    for item in names:
        row = items[item]
        kept = row.get("is_stock_item") is None or _n(row.get("is_stock_item")) == 1
        met = [s for s in stores if sold.get((item, s), 0) > 0 or sum(stock.get((item, s), (0, 0))) > 0]
        cells = [cell(item, s) for s in met or stores]
        good = [c for c in cells if not c["why"]]
        for c in good:
            for k, v in (("units", 1), ("now", c["now"] - c["cost"]), ("there", c["there"] - c["cost"]), ("paid", c["paid"]),
                         ("sales_now", c["now"]), ("sales_there", c["there"])):
                total[k] += v * c["units"]
        short = []
        for c in cells:
            b = by_store[c["store"]]
            b["units_before"] += c["units"]
            b["on_hand"] += c["hand"]
            b["on_order"] += c["order"]
            miss = c["units"] - max(c["hand"], 0.0) - c["order"]
            if kept and (miss > 0.0005 or (not met and miss > -0.0005)):
                short.append(c["store"])
                b["short"].append((-miss, f"{item} ({_q(miss)})" if miss > 0.0005 else item))
        for s in stores if like else ():
            by_store[s]["like_units"] += like.get((item, s), 0.0)
        low = min(good, key=lambda c: (c["there"] - c["cost"], c["store"])) if good else None
        under = [c for c in good if below(c["there"], c["cost"])]
        words, why = [], sorted({c["why"] for c in cells} - {""})
        if under:
            covered = all(c["there"] + c["paid"] >= c["cost"] - 0.005 for c in under)
            words.append("Below cost" + _of(len(under), len(cells)) + (", covered by the supplier" if covered else ""))
        if why:
            words.append(f"{why[0]}{_of(sum(1 for c in cells if c['why']), len(cells))}")
        if short:
            words.append("No stock" if not met else "Short" + (_of(len(short), len(cells)) or ("" if len(cells) == 1 else " at every store")))
        units = sum(c["units"] for c in cells)
        shown = low or next((c for c in cells if "now" in c), {})
        lines.append({"item": item, "item_name": _t(row.get("item_name")) or item, "units_before": spf._r(units),
                      "price_now": spf._r(shown.get("now", 0.0)), "price_offer": spf._r(shown.get("there", 0.0)), "currency": currency,
                      "cost": spf._r(low["cost"]) if low else 0.0,
                      "margin_now": spf._r(low["now"] - low["cost"]) if low else 0.0,
                      "margin_offer": spf._r(low["there"] - low["cost"] + low["paid"]) if low else 0.0,
                      "store": low["store"] if low and len(good) > 1 else "", "look": ". ".join(words)[:140],
                      "_": (0 if under else 1 if why else 2 if short else 3, -units, item)})
    lines.sort(key=lambda x: x["_"])
    under, out = [x for x in lines if x["_"][0] == 0], [x for x in lines if not x["cost"]]
    paid = terms["rate"] if terms["basis"] == spf.FIXED else total["paid"]
    money = min(paid, terms["cap"]) if terms["cap"] else paid
    cap = 0.0 if terms["basis"] == spf.FIXED else terms["cap"]
    _count, needed = needed_of(total["units"], total["now"], total["there"], terms["basis"],
                               money if terms["basis"] == spf.FIXED else paid, cap)
    for b in by_store.values():
        if lines and b["on_hand"] <= 0 and b["on_order"] <= 0 and not b["short"]:
            b["short"].append((0.0, "None of these items is in stock"))
    rows = sorted(by_store.values(), key=lambda b: (-len(b["short"]), b["store"]))
    return {"check_units": spf._r(sum(b["units_before"] for b in rows)),
            "check_margin_now": spf._r(total["now"]), "check_margin_offer": spf._r(total["there"] + money) if total["units"] else 0.0,
            "check_needed": needed, "check_below": len(under), "check_left_out": len(out),
            "check_short": sum(1 for b in rows if b["short"]),
            "check_items": [{k: v for k, v in x.items() if k != "_"} for x in lines[:MOST_ROWS]],
            "check_stores": [{**{k: spf._r(v) if isinstance(v, float) else v for k, v in b.items()}, "short": len(b["short"]),
                              "short_items": _some([w for _m, w in sorted(b["short"])])[:500]} for b in rows[:MOST_ROWS]],
            "_": {"under": [x["item_name"] for x in under], "out": len(out), "short": [b["store"] for b in rows if b["short"]], "stores": len(rows),
                  "items": len(lines), "pct_now": _pct(total["now"], total["sales_now"]),
                  "pct_there": _pct(total["there"] + money, total["sales_there"]), "counted": total["units"]}}


# ---- the words -----------------------------------------------------------------------------------------------------

def days_words(window: tuple, a_year_ago: bool) -> str:
    """The days the units are from, for the form."""
    what = "The same weekdays last year" if a_year_ago else "Nothing sold in these days last year: the last days instead"
    return f"{what}, {window[0]} to {window[1]}"


def summary_of(check: dict, window: tuple, a_year_ago: bool, on_offer: list, currency: str) -> str:
    """What to look at, the worst first: the answer of the press is cut at 280 characters."""
    x, cur, s = check["_"], f" {currency}" if currency else "", []
    if x["under"]:
        s.append(f"{len(x['under'])} of {x['items']} items sell{'s' if len(x['under']) == 1 else ''} below cost: {_some(x['under'])}.")
    if x["counted"]:
        s.append(f"On the {_q(x['counted'])} units of {'the same days last year' if a_year_ago else 'the last days'} you would earn "
                 f"{spf._money(check['check_margin_offer'])}{cur}{x['pct_there']} in the offer and {spf._money(check['check_margin_now'])}{cur}{x['pct_now']} "
                 f"without it. To earn the same: {check['check_needed'][:1].lower() + check['check_needed'][1:]}.")
    if x["short"]:
        s.append(f"Short of stock at {len(x['short'])} of {x['stores']} stores: {_some(x['short'])}.")
    if x["out"]:
        s.append(f"{x['out']} item{' has' if x['out'] == 1 else 's have'} no margin here: see By item for why.")
    if not check["check_units"]:
        s.append("Nothing sold in these days last year or lately, so only the figures by item are here.")
    if on_offer:
        s.append(f"Some of last year's units sold on another promotion: {_some(on_offer)}.")
    if x["items"] > MOST_ROWS or x["stores"] > MOST_ROWS:
        s.append(f"The tables hold {MOST_ROWS} rows, the ones to look at first.")
    return " ".join(s) or "Nothing to look at."
