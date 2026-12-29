"""S80 — *Competitor prices*: the pure core (no network), shared by the service and its tests.

A **check** is one item's shelf price at a competitor, seen by a person in the competitor's store (or online, written
by a partner's data service over the record API). When it reaches iVendNext the service works it out: our own price
for the same item at the person's store (the till's own list price, read with ``item_prices``), our cost there, the
gap and both margins, without the tax in the price (``work_out``, ``tax_in``): the cost has none. Of one week's checks of an item at a store against a competitor, only the newest
is **in the index** (``newest``). Each week's **index** (``index_rows``) is, for a store and a competitor, our total ÷
their total × 100 over the checks in the index that have both prices, are stocked there and are not their promotion;
the chain's row adds every store's of one currency. Above 100, we are dearer.

The names follow the app's prefix (``use_prefix``): the kit's sample is ``PP CPC``; the App library's app is
``IVENDNEXT CPC``.
"""

from __future__ import annotations

import datetime
import re

IN_STORE, ONLINE = "In store", "Online"
SOURCES = (IN_STORE, ONLINE)
NO_PRICE = "No price of ours: the store's till has no price for this item."
NO_TILL = "No price of ours: the store has no till profile."
LATE_PRICE = "Our price is the one of the day this check reached iVendNext."
NO_MARGIN = "No margin worked out"
OTHER_UNIT = ("Not compared: the code scanned is for another unit ({0}), and our price is for one {1}. To compare, scan the item again "
              "with a signal and type their price for one {1}.")
OTHER_CURRENCY = "the store's tills sell in {0} and the cost is kept in {1}"
NET = "On Net Total"
PRICE_RE = re.compile(r"^\s*(\d{1,9}([.,]\d{1,4})?)\s*$")
SCAN_MAX = 64
WARN_LOW, WARN_HIGH = 0.5, 2.0       # the page asks once when theirs is under half or over double ours
LATE_DAYS = 7                        # a check stamped up to this many days ago keeps its own date; older: today

PREFIX = "PP CPC"
COMPETITOR = "Competitor"            # the engine's own list of competitors (CRM), which the pricing team keeps
CHECK = INDEX = PRICING = INTEGRATION = APP_ID = ""


def use_prefix(prefix: str) -> None:
    """Name the app's record types and roles from its prefix (``PP CPC``, or ``IVENDNEXT CPC``)."""
    global PREFIX, CHECK, INDEX, PRICING, INTEGRATION, APP_ID
    PREFIX = prefix.strip() or "PP CPC"
    CHECK, INDEX = f"{PREFIX} Check", f"{PREFIX} Index"
    PRICING, INTEGRATION = f"{PREFIX} Pricing", f"{PREFIX} Integration"
    APP_ID = PREFIX.lower().replace(" ", "_")


use_prefix(PREFIX)


class Unread(Exception):
    """Why the tax in a price is not known for sure: the check then keeps no margin and says this."""


class Refusal(Exception):
    """A check the service will not keep, in words the checker reads."""


def num(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def their_price(value) -> float:
    """Their price as typed (``19.99`` or ``19,99``); refused when it is not a price."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        p = float(value)
    else:
        m = PRICE_RE.match(value) if isinstance(value, str) else None
        if not m:
            raise Refusal("Type their price, for example 19.99.")
        p = float(m.group(1).replace(",", "."))
    if not 0 < p < 1e9:
        raise Refusal("Type their price, for example 19.99.")
    return round(p, 4)


def scan_text(value) -> str | None:
    s = value.strip() if isinstance(value, str) else ""
    return s if 0 < len(s) <= SCAN_MAX and s.isprintable() else None


def week_of(day: datetime.date) -> datetime.date:
    """The week's Monday: the index's week."""
    return day - datetime.timedelta(days=day.weekday())


def checked_at(stamp, now: datetime.datetime) -> tuple[datetime.datetime, bool]:
    """(when the check was made on the site's clock, whether it is the device's own stamp). The page sends UTC
    (``…Z``), read on the site's clock (``now``'s zone), so a store in another zone counts its checks in their own week;
    a stamp with no zone (a partner's row) is the site's time. Taken when it is a real time up to ``LATE_DAYS`` ago and
    not ahead of the site's clock by more than ten minutes; else the site's now."""
    try:
        if isinstance(stamp, str) and len(stamp) >= 16:
            t = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00") if stamp.endswith("Z") else stamp[:19])
            if t.tzinfo is not None:
                t = t.astimezone(now.tzinfo or datetime.timezone.utc).replace(tzinfo=None)
        else:
            t = None
    except ValueError:
        t = None
    here = now.replace(tzinfo=None)
    if t and here - datetime.timedelta(days=LATE_DAYS) <= t <= here + datetime.timedelta(minutes=10):
        return min(t, here), True
    return here, False


def unit_of(item: dict) -> tuple[str, float]:
    """(the unit a tap on the item rings at the till, its conversion factor to the stock unit): the item's Default
    Sales UoM when the till rings it (not weighed, not serial-numbered, in the item's own unit table), else the stock
    unit. The till's rule (``_default_line_uom``); a sales unit its line fence refuses otherwise is left to the stock
    unit too, so the cost is then the stock unit's."""
    stock = item.get("stock_uom") or ""
    sales = (item.get("sales_uom") or "").strip()
    if not sales or sales == stock or int(item.get("has_serial_no") or 0) or int(item.get("custom_is_weighted_item") or 0):
        return stock, 1.0
    for row in item.get("uoms") or []:
        if row.get("uom") == sales and num(row.get("conversion_factor")) > 0:
            return sales, num(row.get("conversion_factor"))
    return stock, 1.0


def _template(rows: list[dict], company: str, store: str, day: str, category: str, price: float, templates: dict) -> str | None:
    """The Item Tax Template iVendNext takes from one item's (or one item group's) own tax rows: of the rows for this
    company, store, day and price, the newest *Valid From*, a row with a price band before one without, the store's own
    row before one for every store; and only a row of this tax category."""
    ok = [r for r in rows if (templates.get(r.get("item_tax_template")) or {}).get("company") == company
          and r.get("custom_warehouse") in (None, "", store) and str(r.get("valid_from") or "")[:10] <= day
          and (not num(r.get("maximum_net_rate")) or num(r.get("minimum_net_rate")) <= price <= num(r["maximum_net_rate"]))
          and (r.get("tax_category") or "") == category]
    ok.sort(key=lambda r: not r.get("custom_warehouse"))
    ok.sort(key=lambda r: (str(r.get("valid_from") or "")[:10], num(r.get("maximum_net_rate")) > 0), reverse=True)
    return ok[0]["item_tax_template"] if ok else None


def tax_in(price: float, place: dict, ladder: list[list[dict]], templates: dict, day: str) -> float:
    """The percent of tax in ``price`` at a store, as its till taxes the line: the item's own tax, else its item groups'
    up the tree (``ladder``), else the store warehouse's default, over the store's own template (``place["rows"]``).
    ``templates``: each enabled Item Tax Template named, as {company, taxes: {account: percent}}. ``Unread`` when more
    than one answer is possible: a tax that goes by the customer's tax category or the sale's service mode, or by a price
    the tax itself moves."""
    heads = [r for r in place["rows"] if int(r.get("included_in_print_rate") or 0)]
    if any(r.get("charge_type") != NET for r in heads):
        raise Unread("a tax in the price is worked out on another tax")
    accounts = {r.get("account_head") for r in place["rows"]}

    def percent(category: str, at: float) -> float:
        name = next((t for t in (_template(rows, place["company"], place["store"], day, category, at, templates)
                                 for rows in ladder) if t), None) or place.get("fallback")
        own = (templates.get(name) or {}).get("taxes") or {}
        if any(pc and account not in accounts for account, pc in own.items()):
            raise Unread("the item's tax is not among the store's own taxes")
        return round(sum(own.get(r["account_head"], num(r.get("rate"))) for r in heads), 6)

    categories = set(place["categories"])                    # the till profile's own, and each of its service modes'
    if "" in categories:                                     # no category of the store's own: the customer's address may bring one
        categories |= {r.get("tax_category") or "" for rows in ladder for r in rows}
    found = {percent(c, price) for c in categories}
    if len(found) > 1:
        raise Unread("the item's tax goes by the tax category of the sale")
    tax = found.pop()
    if any(num(r.get("maximum_net_rate")) for rows in ladder for r in rows) and \
            {percent(c, price / (1 + tax / 100)) for c in categories} != {tax}:
        raise Unread("the item's tax goes by its price")
    return tax


def _pct(price: float, cost: float, tax: float | None):
    """The margin on the price without the ``tax`` percent in it, or None: no price, no cost, or the tax not known."""
    if tax is None:
        return None
    price = price / (1 + tax / 100)
    return round((price - cost) / price * 100, 2) if price > 0 and cost > 0 else None


def work_out(theirs: float, ours: float, cost_per_stock_unit: float, factor: float, *, promotion: bool,
             not_stocked: bool, taxes: tuple = (None, None), other_unit: bool = False) -> dict:
    """The figures a check keeps: ours and theirs for one unit, the gap (theirs − ours), the item index (ours ÷ theirs
    × 100), both margins without the tax in each price (``taxes``: ours, theirs; None, not known: no margin), and the counts the week's index sums. ``other_unit``:
    their price is for another unit than ours, so nothing is compared. Nothing is a price of ours: ``ours`` is the till's."""
    ours = round(num(ours), 4)
    theirs = 0.0 if not_stocked else round(num(theirs), 4)
    cost = round(num(cost_per_stock_unit) * (factor or 1.0), 4)
    both = ours > 0 and theirs > 0 and not other_unit
    counted = both and not promotion and not not_stocked
    return {
        "our_price": ours, "their_price": theirs, "cost": cost if cost > 0 else 0,
        "gap": round(theirs - ours, 4) if both else 0,
        "item_index": round(ours / theirs * 100, 1) if both else 0,
        "our_margin": _pct(ours, cost, taxes[0]), "margin_at_theirs": _pct(theirs, cost, taxes[1]),
        "margin_known": int(cost > 0 and None not in taxes),
        "counted": int(counted), "dearer_here": int(counted and ours > theirs),
        "cheaper_here": int(counted and ours < theirs), "same_price": int(counted and ours == theirs),
        "no_price": int(ours <= 0 and not not_stocked),
        "our_counted": ours if counted else 0, "their_counted": theirs if counted else 0,
    }


def not_compared(row: dict) -> bool:
    """A check kept for the wrong unit (``work_out``'s ``other_unit``): it has both prices and no item index, which no other
    check with both prices has. It never stands in the index, so it takes no right check's place there."""
    return num(row.get("our_price")) > 0 and num(row.get("their_price")) > 0 and not num(row.get("item_index"))


def newest(rows: list[dict]) -> str | None:
    """Of one week's checks of one item at one store against one competitor, the one in the index: the newest by
    ``checked_at``, then by name (a later check made in the same second); never one for another unit (``not_compared``)."""
    rows = [r for r in rows if r.get("name") and not not_compared(r)]
    if not rows:
        return None
    return max(rows, key=lambda r: (str(r.get("checked_at") or ""), str(r.get("name"))))["name"]


SUMS = ("counted", "our_counted", "their_counted", "dearer_here", "cheaper_here", "same_price", "their_promotion",
        "not_stocked", "no_price")
FIGURES = ("items_compared", "our_total", "their_total", "price_index", "dearer_here", "cheaper_here", "same_price",
           "promotions", "not_stocked", "no_price")


def index_key(week: str, competitor: str, store: str = "", currency: str = "") -> str:
    """An index row's name: one per week, store and competitor, and one per week, competitor and currency for the
    whole chain."""
    if store:
        return f"{week} · {store} · {competitor}"
    return f"{week} · Whole chain · {competitor}" + (f" · {currency}" if currency else "")


def _figures(s: dict) -> dict:
    ours, theirs = round(num(s.get("our_counted")), 2), round(num(s.get("their_counted")), 2)
    return {"items_compared": int(num(s.get("counted"))), "our_total": ours, "their_total": theirs,
            "price_index": round(ours / theirs * 100, 1) if theirs > 0 else 0,
            "dearer_here": int(num(s.get("dearer_here"))), "cheaper_here": int(num(s.get("cheaper_here"))),
            "same_price": int(num(s.get("same_price"))), "promotions": int(num(s.get("their_promotion"))),
            "not_stocked": int(num(s.get("not_stocked"))), "no_price": int(num(s.get("no_price")))}


def index_rows(week: str, grouped: list[dict]) -> dict:
    """{key: index row} for one week, from the week's checks in the index summed by store, competitor and currency
    (``grouped``: one row each, the sums named as ``SUMS``). The chain's rows add the stores' of one currency."""
    out, chain = {}, {}
    for g in grouped:
        store, comp, cur = g.get("store") or "", g.get("competitor") or "", g.get("currency") or ""
        if not store or not comp:
            continue
        out[index_key(week, comp, store)] = dict(_figures(g), week=week, store=store, competitor=comp, currency=cur,
                                                  whole_chain=0, index_key=index_key(week, comp, store))
        c = chain.setdefault((comp, cur), {k: 0.0 for k in SUMS})
        for k in SUMS:
            c[k] += num(g.get(k))
    for (comp, cur), s in chain.items():
        key = index_key(week, comp, "", cur)
        out[key] = dict(_figures(s), week=week, store=None, competitor=comp, currency=cur, whole_chain=1, index_key=key)
    return out


def changed(kept: dict, new: dict) -> bool:
    """Whether an index row's figures differ from what is kept (a figure compared as a number, 0.01 apart)."""
    return any(abs(num(kept.get(k)) - num(new.get(k))) > 0.005 for k in FIGURES)


def warning(theirs: float, ours: float) -> str:
    """The one question the page asks before a save: their price looks mistyped against ours. Empty when it does not."""
    if ours <= 0 or theirs <= 0:
        return ""
    if theirs < ours * WARN_LOW:
        return f"Check the price: {theirs:,.2f} is less than half ours ({ours:,.2f}). Save anyway?"
    if theirs > ours * WARN_HIGH:
        return f"Check the price: {theirs:,.2f} is more than double ours ({ours:,.2f}). Save anyway?"
    return ""
