"""S77 — *Bought together*: the pure core (no network), shared by the service and its tests.

A **main item** is an enabled item in an item group ticked *Suggest companions for its items* (``pp_btg_main``), or in
a group under one. A **basket** is a submitted till sale (POS Invoice) in *Sale* or *Order* mode that is not a return.
The service counts, for each main item and week (Monday to Sunday, by the sale's posting date), the baskets that hold
it and, for every other item in them, the baskets that hold both: one *Tally* per main item and week, kept on the
retailer's own site, at most ``TOP`` (100) companions each. Each basket is read once (the run that read it marks where it read
up to) and counts once into a tally (a tally carries the end of the last read it took, so a pass stopped half way never
counts a basket twice). An order the till changed or cancelled after it was counted is put right when the change is read
(``put_right``): the till books a change as a new order beside the old one, so the old one comes off its week; a cancel
takes off what it cancelled.

Over the last ``WEEKS`` weeks a companion is **suggested** for a main item when it was bought with it in at least
``FEWEST`` baskets, in at least ``SHARE`` % of the main item's baskets, and at least ``TIMES`` times as often as in all
baskets (a carrier bag is in nearly every basket, so it never is); never the item itself, one already on the item's
companion rows, one suggested before in any state, or one the till will not offer (``why_not``). At most ``MOST``
suggestions stand open per main item, the most bought first.

The merchandiser's yes is the app's workflow (*Suggested* → *Accept* or *Reject*); the service then adds an accepted
companion to the item's companion rows (the till's *Goes well with*), at the till's own price, never added by itself,
and moves it to *Offered*, or to *Not added* with the reason.

The names follow the app's prefix (``use_prefix``): the kit's sample is ``PP BTG``; the App library's app is
``IVENDNEXT BTG``, and its field on Item Group starts with the app's id (``ivendnext_btg_main``).
"""

from __future__ import annotations

import datetime

WEEKS = 13                 # the weeks a suggestion's figures cover; older tallies and runs are deleted
TOP = 100                  # companions a tally keeps, the most bought (a grocery basket's staples fill the first 20)
MOST = 3                   # suggestions open (Suggested) per main item
FEWEST = 5                 # baskets with both
SHARE = 5.0                # % of the main item's baskets
TIMES = 2.0                # times as often as in all baskets
COUNT_HOUR = 1             # the daily count runs at this hour on the site's own clock
BEHIND_DAYS = 2            # ...and at any pass while the last count read up to more than this many days ago
MARGIN_MINUTES = 10        # a count reads sales made up to this long ago (a sale is saved whole by then)
MODES = ["Sale", "Order"]  # a quote and an order's delivery visit are not baskets
ROWS = "custom_cross_selling_product_details"      # the item's companion rows (the engine's field on Item)
ROW = "Cross Selling Product Detail"               # ...and the record type of one row
OFFER_FIELDS = ["name", "disabled", "is_sales_item", "has_variants", "has_serial_no", "has_batch_no",
                "custom_is_gift_card", "custom_is_product_bundle", "custom_is_weighted_item"]
DONE, FAILED = "Done", "Failed"
FIGURES = ("together", "baskets", "share", "times")

PREFIX = "PP BTG"
TALLY = TALLY_LINE = SUGGESTION = RUN = MERCHANDISER = INTEGRATION = APP_ID = ""
SUGGESTED = ACCEPTED = REJECTED = OFFERED = NOT_ADDED = ""


def use_prefix(prefix: str) -> None:
    """Every name from the app's prefix: PP BTG (the kit's sample) or IVENDNEXT BTG (the App library's app)."""
    global PREFIX, TALLY, TALLY_LINE, SUGGESTION, RUN, MERCHANDISER, INTEGRATION, APP_ID
    global SUGGESTED, ACCEPTED, REJECTED, OFFERED, NOT_ADDED
    PREFIX = prefix.strip().upper()
    TALLY, TALLY_LINE, SUGGESTION, RUN = (f"{PREFIX} Tally", f"{PREFIX} Tally Line", f"{PREFIX} Suggestion",
                                          f"{PREFIX} Run")
    MERCHANDISER, INTEGRATION = f"{PREFIX} Merchandiser", f"{PREFIX} Integration"
    APP_ID = PREFIX.lower().replace(" ", "_")
    SUGGESTED, ACCEPTED, REJECTED = f"{PREFIX} Suggested", f"{PREFIX} Accepted", f"{PREFIX} Rejected"
    OFFERED, NOT_ADDED = f"{PREFIX} Offered", f"{PREFIX} Not added"


use_prefix(PREFIX)


def field(name: str) -> str:
    """The app's own field on a retailer's record type (on Item Group: ``pp_btg_main``)."""
    return f"{APP_ID}_{name}"


def num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def stamp(v) -> str:
    """A moment as the site writes one, to the microsecond, so two compare as text."""
    s = str(v or "")[:26]
    return s + ".000000" if len(s) == 19 else s


def week_of(day) -> str:
    """The Monday of the day's week."""
    d = datetime.date.fromisoformat(str(day)[:10])
    return (d - datetime.timedelta(days=d.weekday())).isoformat()


def main_groups(groups: list) -> set:
    """The item groups whose items are main items: every group ticked, and every group under one (its nested set)."""
    ticked = [(num(g.get("lft")), num(g.get("rgt"))) for g in groups if num(g.get(field("main")))]
    return {g["name"] for g in groups if g.get("name") and any(a <= num(g.get("lft")) and num(g.get("rgt")) <= b
                                                               for a, b in ticked)}


def baskets_of(rows: list) -> dict:
    """{sale: {"made", "day", "items"}} from list rows of sales with their lines' item codes."""
    out = {}
    for r in rows:
        if not r.get("name"):
            continue
        b = out.setdefault(r["name"], {"made": stamp(r.get("creation")), "day": str(r.get("posting_date") or "")[:10],
                                       "items": set()})
        if r.get("item_code"):
            b["items"].add(r["item_code"])
    return out


def put_right(changes: list, cancels: list, orders: list, back: list, first: str) -> dict:
    """What changed and cancelled orders do to the counts, as baskets for ``count`` with ``n`` 1 or -1, made when the order
    was changed or cancelled and dated by the order's own day (its week holds it).

    ``changes``: the orders that replace another (``name``, ``creation``, ``sale``: the order replaced, which comes off; the
    new one is a basket of its own); ``cancels``: the returns that cancel an order (the same fields; what is left of the
    order stays); ``orders``: the lines of the orders they name (``name``, ``creation``, ``posting_date``, ``item_code``,
    ``qty``), orders alone; ``back``: every line cancelled of them (``name``: the cancel, ``sale``, ``creation``,
    ``item_code``, ``qty``, below 0). An order made before ``first``, the first day the counts cover, is in none of them."""
    of: dict = {}
    for r in orders:
        if r.get("name") and stamp(r.get("creation")) >= stamp(first):
            o = of.setdefault(r["name"], {"day": str(r.get("posting_date") or "")[:10], "units": {}})
            o["units"][r.get("item_code")] = o["units"].get(r.get("item_code"), 0) + num(r.get("qty"))

    def left(sale, upto):                   # the order's items once the cancels ``upto`` (a moment, a name) are taken off
        units = dict(of[sale]["units"])
        for r in back:
            if r.get("sale") == sale and (stamp(r.get("creation")), r.get("name")) <= upto:
                units[r.get("item_code")] = units.get(r.get("item_code"), 0) + num(r.get("qty"))
        return {i for i, q in units.items() if i and q > 0.0005}

    out = {}
    for cancel, r in [(False, c) for c in changes] + [(True, c) for c in cancels]:
        sale, made = r.get("sale"), stamp(r.get("creation"))
        if sale not in of:
            continue
        basket = {"made": made, "day": of[sale]["day"]}
        out[(r["name"], "off")] = {**basket, "items": left(sale, (made, "")), "n": -1}
        if cancel:
            out[(r["name"], "left")] = {**basket, "items": left(sale, (made, r["name"])), "n": 1}
    return out


def count(baskets: dict, mains: set, since: dict) -> dict:
    """{(main item, week): {"baskets": n, "with": {companion: n}}}: each basket once into each main item it holds,
    each other item once a basket (a basket of ``put_right`` by its ``n``); a basket made before the tally's own *Counted
    up to* (``since``) is left out."""
    out = {}
    for b in baskets.values():
        if not b["day"]:
            continue
        week = week_of(b["day"])
        for m in sorted(b["items"] & mains):
            key = (m, week)
            if b["made"] < stamp(since.get(key)):
                continue
            t = out.setdefault(key, {"baskets": 0, "with": {}})
            t["baskets"] += b.get("n", 1)
            for c in b["items"] - {m}:
                t["with"][c] = t["with"].get(c, 0) + b.get("n", 1)
    return out


def merge(lines: list, adds: dict, top: int = TOP) -> list:
    """A tally's companion lines with a count added: the ``top`` most bought kept (ties by name, so a rerun agrees), none
    that was bought in no basket."""
    have = {}
    for ln in lines or []:
        if ln.get("companion"):
            have[ln["companion"]] = have.get(ln["companion"], 0) + int(num(ln.get("together")))
    for c, n in adds.items():
        have[c] = have.get(c, 0) + n
    best = sorted(((c, n) for c, n in have.items() if n > 0), key=lambda kv: (-kv[1], kv[0]))[:top]
    return [{"companion": c, "together": n} for c, n in best]


def figures(rows: list) -> dict:
    """{main item: {"baskets": n, "with": {companion: n}}} over the tallies read (list rows: one per tally line, the
    tally's own fields repeated; a tally with no lines comes once with no companion)."""
    seen, out = set(), {}
    for r in rows:
        m = r.get("main_item")
        if not m or not r.get("name"):
            continue
        f = out.setdefault(m, {"baskets": 0, "with": {}})
        if r["name"] not in seen:
            seen.add(r["name"])
            f["baskets"] += int(num(r.get("baskets")))
        c = r.get("companion")
        if c and c != m:
            f["with"][c] = f["with"].get(c, 0) + int(num(r.get("together")))
    return out


def near(f: dict) -> list:
    """The companions that pass the first two bars (``FEWEST`` baskets, ``SHARE`` %): the ones whose all-basket count
    is read for the third."""
    b = f["baskets"]
    return sorted(c for c, n in f["with"].items() if b and n >= FEWEST and 100.0 * n / b >= SHARE)


def measure(f: dict, companion: str, lines_of: dict, all_baskets: int) -> dict:
    """A companion's figures for a main item: baskets with both, the main item's baskets, the share and the times."""
    b, n = f["baskets"], f["with"].get(companion, 0)
    share = 100.0 * n / b if b else 0.0
    rate = num(lines_of.get(companion)) / all_baskets if all_baskets else 0.0
    times = (n / b) / rate if b and rate else 0.0
    return {"together": n, "baskets": b, "share": round(share, 2), "times": round(times, 2)}


def passes(m: dict) -> bool:
    return m["together"] >= FEWEST and m["share"] >= SHARE and m["times"] >= TIMES


def why_not(item) -> str:
    """Why the till would not offer this companion (``_companion_child``'s refusals, in words), or ""."""
    if not item:
        return "The companion is no longer an item in iVendNext."
    for key, words in (("disabled", "it is disabled"), ("has_variants", "it is a template with variants"),
                       ("custom_is_gift_card", "it is a gift card"), ("has_serial_no", "it has serial numbers"),
                       ("has_batch_no", "it has batches"), ("custom_is_weighted_item", "it is sold by weight"),
                       ("custom_is_product_bundle", "it is a set")):
        if num(item.get(key)):
            return f"The till does not offer it as a companion: {words}."
    if not num(item.get("is_sales_item")):
        return "The till does not offer it as a companion: it is not a sales item."
    return ""


def plan(main: str, f: dict, lines_of: dict, all_baskets: int, existing: list, on_item: set, items: dict):
    """For one main item: (new suggestions' bodies, [(name, changed figures)] for those still Suggested).

    ``existing`` is every suggestion for the main item, in any state; ``items`` the companions' Item rows (for
    ``why_not``)."""
    mine = {s["companion"]: s for s in existing if s.get("companion")}
    changes = []
    for c, s in sorted(mine.items()):
        if s.get("workflow_state") != SUGGESTED:
            continue
        m = measure(f, c, lines_of, all_baskets)
        diff = {k: v for k, v in m.items() if abs(num(s.get(k)) - num(v)) > 0.005}
        if diff:
            changes.append((s["name"], diff))
    room = MOST - sum(1 for s in mine.values() if s.get("workflow_state") == SUGGESTED)
    fresh = []
    ranked = sorted((measure(f, c, lines_of, all_baskets) | {"companion": c} for c in near(f)),
                    key=lambda m: (-m["together"], -m["times"], m["companion"]))
    for m in ranked:
        if room <= 0:
            break
        c = m["companion"]
        if c == main or c in mine or c in on_item or not passes(m) or why_not(items.get(c)):
            continue
        fresh.append({"main_item": main, "companion": c, **{k: m[k] for k in FIGURES}})
        room -= 1
    return fresh, changes


def companion_row(companion: str) -> dict:
    """A companion row as a merchandiser types one: one unit, the till's own price, offered, never added by itself."""
    return {"item_code": companion, "qty": 1, "price_type": "System Generated", "auto_add_to_transaction": 0}


def additions(rows: list, accepted: list, items: dict):
    """For one main item's accepted suggestions: (the companion rows to save, or None when none is new; the
    suggestions offered; the suggestions not added with why). Every row already there is sent back as it was (the
    till's option rows included), the new ones after them."""
    have = {r.get("item_code") for r in rows or []}
    new, offered, refused = [], [], []
    for s in accepted:
        c = s.get("companion")
        why = why_not(items.get(c))
        if why:
            refused.append((s, why))
        elif c in have:
            offered.append(s)
        else:
            have.add(c)
            new.append(companion_row(c))
            offered.append(s)
    return (list(rows or []) + new if new else None), offered, refused
