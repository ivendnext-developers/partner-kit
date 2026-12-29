"""S45 — *Recipes and food cost*: the pure core (no framework, no network), shared by the service and its tests.

Four Desk buttons send one signed POST per press each (the Desk action extension point, ``desk_action/1``):

    Issue ingredients   on the shop's settings record (one per company)  → /press/issue
    Work out food cost  on a food cost record (a store and a period)     → /press/foodcost
    Check allergens     on the Item list or an item's form               → /press/allergens
    Check allergens     on a check record made from the checks' own list → /press/menucheck

``verify`` checks the signature the shop puts on every call; ``records_of`` takes a press's records; ``parts_of``
explodes a dish's engine recipe (its BOM) into the stock items it uses; ``group_lines`` puts the day's sold lines into
one issue per store and day; ``issue_doc`` and ``stock_entry`` are the two records the service writes for a group;
``short_of`` names every part a store is short of; ``food_cost`` works out a period's theoretical and actual food cost
from the shop's own ledger; ``allergens_missing`` compares a dish's allergens with its recipe's. ⛔ No answer writes
anything: the service writes through its own API key and its own rights, BEFORE it answers.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import time

PREFIX = "PP RBO"
UNDER = "custom_cross_sell_parent_line_item_name"   # the till's own link from a choice's sale row to its dish's row
FIELD = "pp_rbo"            # the fields the app adds to the shop's records: <FIELD>_allergens on Item, <FIELD>_issue on
                            # Stock Entry
SKEW_S = 300                # a request stamped further than this from our clock is refused (a replay window, not a clock)
MOST_RECORDS = 100          # the Desk action's own limit for a list press
DEPTH = 5                   # recipes inside recipes: deeper than this is refused as a loop
PLACES = 6                  # quantities are kept to six decimals; the shop rounds to its own precision when it books
EU_14 = ["Celery", "Cereals containing gluten", "Crustaceans", "Eggs", "Fish", "Lupin", "Milk", "Molluscs", "Mustard",
         "Tree nuts", "Peanuts", "Sesame", "Soya", "Sulphites"]


def use_prefix(prefix: str):
    """The record types and fields under another prefix: *IVENDNEXT RBO Issue*, ``ivendnext_rbo_allergens`` for the
    library's app."""
    global PREFIX, FIELD
    PREFIX, FIELD = prefix, prefix.lower().replace(" ", "_")


def dt(name: str) -> str:
    """The app's own record type: ``dt("Issue")`` is *PP RBO Issue*."""
    return f"{PREFIX} {name}"


def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the request is the shop's, else why not. The signature is base64 HMAC-SHA256 of
    ``<timestamp>.<raw body>`` with the subscription's secret (the installer handed it back once)."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit()) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig.encode()):
        return "the signature does not match"
    return ""


def records_of(body: dict, doctype: str, most: int = MOST_RECORDS) -> list[str]:
    """The records a press names, in its order, or ``ValueError``: checked before anything is read or written."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    recs = ctx["records"]
    if not 1 <= len(recs) <= most:
        raise ValueError(f"one to {most} records a press")
    out = []
    for rec in recs:
        if not isinstance(rec, dict) or rec.get("doctype") != doctype or not isinstance(rec.get("name"), str) \
                or not rec["name"]:
            raise ValueError(f"not a {doctype}")
        if rec["name"] not in out:
            out.append(rec["name"])
    return out


def num(v) -> float:
    """A number the shop sent, or 0 (never a bool, never text)."""
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


def date_of(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def clock_of(v) -> str:
    """A time of day the shop sent, as ``HH:MM:SS``: the shop's API prints a time's seconds without a leading zero
    (``11:35:9.97``, measured on the bench), so a time is never compared or sent back as the text it came in."""
    t = seconds_of(v)
    return "" if t is None else f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


def moment_of(v) -> str:
    """A date and time the shop sent, as text that sorts (``2026-10-23 11:04:18``), or ``""``."""
    d, _, t = str(v or "").replace("T", " ").partition(" ")
    day = date_of(d)
    return f"{day.isoformat()} {clock_of(t.split('+')[0]) or '00:00:00'}" if day else ""


def booked_from(sale: dict, start: str) -> bool:
    """A sale counts only when it was booked at or after the settings' start (its own date and time, the shop's clock)."""
    return f"{str(sale.get('posting_date'))[:10]} {clock_of(sale.get('posting_time')) or '00:00:00'}" >= start


def seconds_of(v) -> int | None:
    """A time of day the shop sent (``13:05:09.123``, ``9:00:00``) as seconds after midnight, or None."""
    try:
        h, m, *s = str(v).split(":")
        return int(h) * 3600 + int(m) * 60 + int(float(s[0]) if s else 0)
    except (ValueError, IndexError):
        return None


# ── recipes ──────────────────────────────────────────────────────────────────────────────────────────────────────────
class RecipeError(Exception):
    """A recipe the app cannot read: a loop, or recipes nested deeper than ``DEPTH``."""


def parts_of(item: str, qty: float, items: dict, boms: dict, depth: int = 0, seen: tuple = (),
             skip: frozenset = frozenset()) -> tuple[dict, list]:
    """``({stock item: quantity in its stock unit}, [notes])`` for ``qty`` of ``item`` in its stock unit.

    ``items[code]``: ``{"is_stock_item", "default_bom"}``; ``boms[name]``: ``{"quantity", "items": [{"item_code",
    "stock_qty", "bom_no"}]}`` — the engine's own recipe (BOM): ``stock_qty`` of a part makes ``quantity`` of the dish.
    A part that is a stock item is issued as it is (a sauce the kitchen makes and stocks is issued as the sauce). A part
    that is not stocked is opened through its own recipe (the row's ``bom_no``, else the part's default recipe); one with
    no recipe is skipped and named in the notes (water, say). A dish that is itself a stock item is never opened: the
    shop already moves its stock when it books the sale. ``skip``: items left out wherever they appear (a hold), a
    stocked one or a sub-recipe with all it reaches."""
    meta = items.get(item) or {}
    if item in skip:
        return {}, []
    if meta.get("is_stock_item"):
        return {item: qty}, []
    return _open(item, meta.get("default_bom"), qty, items, boms, depth, seen, skip)


def _open(item, bom_name, qty, items, boms, depth, seen, skip=frozenset()):
    if not bom_name:
        return {}, [f"{item}: no recipe"]
    if bom_name in seen or depth >= DEPTH:
        raise RecipeError(f"{item}'s recipe {bom_name} goes round in a loop or deeper than {DEPTH} recipes")
    bom = boms.get(bom_name)
    if not bom or num(bom.get("quantity")) <= 0:
        return {}, [f"{item}: recipe {bom_name} is not active"]
    out, notes = {}, []
    for row in bom.get("items") or []:
        part, per = row.get("item_code"), num(row.get("stock_qty")) / num(bom["quantity"])
        if not part or per <= 0 or part in skip:
            continue
        need = qty * per
        if (items.get(part) or {}).get("is_stock_item"):
            got, why = {part: need}, []
        else:
            got, why = _open(part, row.get("bom_no") or (items.get(part) or {}).get("default_bom"), need, items, boms,
                             depth + 1, seen + (bom_name,), skip)
        for k, v in got.items():
            out[k] = out.get(k, 0.0) + v
        notes += why
    return out, notes


def boms_to_read(codes, items: dict, deep: bool = False) -> list[str]:
    """The recipes the items name directly. For the stock issue only an item that is not stocked is opened (a stocked
    sauce is issued as the sauce); ``deep`` (the allergen check) opens a stocked one's recipe too, because its
    ingredients' allergens are in the dish."""
    return sorted({(items.get(c) or {}).get("default_bom") for c in codes
                   if (deep or not (items.get(c) or {}).get("is_stock_item")) and (items.get(c) or {}).get("default_bom")})


def bom_rows_to_read(boms: dict, items: dict, deep: bool = False) -> list[str]:
    """Recipes named inside the recipes read so far and not read yet (a row's own recipe first, else the part's)."""
    want = set()
    for b in boms.values():
        for row in b.get("items") or []:
            meta = items.get(row.get("item_code")) or {}
            if meta and (deep or not meta.get("is_stock_item")):
                want.add(row.get("bom_no") or meta.get("default_bom"))
    return sorted(x for x in want if x and x not in boms)


# ── when a till line's goods leave ───────────────────────────────────────────────────────────────────────────────────
STILL_HERE = ("Order", "FulFillment", "Quotation")  # a till line's own transaction_mode while its goods are still in the store:
# ordered, or paid for and to be handed over later, or only quoted. The hand-over is a till sale of its own, its lines
# in mode Delivery


def handed_over(line: dict) -> bool:
    """Whether a till line's goods left the store with it: the line's OWN ``transaction_mode`` says so, never its sale's
    header (one sale can hold an item taken now beside another handed over later, and its header reads *Sale*). Count
    the lines this passes and an order, a changed order and a sale paid now and handed over later each count once, on
    the day of the hand-over. A return's line passes: leave out the ones of goods never handed over (``unreturned``)."""
    return (line.get("transaction_mode") or "Sale") not in STILL_HERE


def unreturned(lines: list[dict]) -> dict:
    """``{the till row given back: [the returns' lines]}`` for returned lines of an order or of a paid sale to be handed
    over later: the goods may never have left, and then neither the sale nor its return counts."""
    out: dict = {}
    for ln in lines:
        if ln.get("transaction_mode") == "Sale Return" and ln.get("pos_invoice_item") \
                and ln.get("custom_original_transaction_mode") in STILL_HERE:
            out.setdefault(ln["pos_invoice_item"], []).append(ln)
    return out


def less_taken(lines: list[dict], visits: list[dict], went: list[dict], order_of: dict, taken: dict) -> set:
    """Takes out of the hand-overs' ``lines`` what an earlier issue took when the order was placed (this app did so
    until 1.3.0), so the same food is never issued twice; returns the hand-overs it touched.

    ``taken``: ``{(order, item): the quantity issued at the placing}``; ``visits``: every hand-over of those orders
    (``name``, ``posting_date``, ``posting_time``, ``custom_deliver_against``) and ``went`` their lines, oldest first
    using it up, the ones an earlier issue names too; ``order_of``: the order a hand-over names, or one it replaced,
    to the order as last changed."""
    left, mine, touched = dict(taken), {(ln.get("parent"), ln.get("name")): ln for ln in lines}, set()
    for v in sorted(visits, key=lambda v: (str(v.get("posting_date"))[:10], clock_of(v.get("posting_time")), v["name"])):
        for w in went:
            key, qty = (order_of.get(v.get("custom_deliver_against")), w.get("item_code")), num(w.get("stock_qty")) or num(w.get("qty"))
            took = min(qty, left.get(key, 0.0))
            if w.get("parent") != v["name"] or took <= 0:
                continue
            left[key] -= took
            ln = mine.get((w["parent"], w.get("name")))
            if ln:
                have = num(ln.get("stock_qty")) or num(ln.get("qty"))
                rest = round(max(0.0, have - took), PLACES)
                ln.update(qty=rest, stock_qty=rest, net_amount=num(ln.get("net_amount")) * rest / (have or 1))
                touched.add(w["parent"])
    return touched


def note_sales(notes: list[dict], of: dict, rung: list[dict]) -> tuple[list, list]:
    """The deliveries no till made, as the till's own sales and lines are: ``(sales, lines)``, one sale a note and order.

    ``notes``: the lines of ``without_till.without_the_till`` (``left`` below 0: brought back to the back office, which gives
    back the sale and not the food); ``of``: the order or invoice → its till sales, the latest first; ``rung``: those sales'
    lines. A choice (*No Cheese*) names the till's row of its dish, so each line carries its own till row (``pos_invoice_item``)
    and ``group_lines`` matches them as it does for a till's hand-over."""
    sales, lines, row = {}, [], {}
    for x in reversed(rung):            # by its line on the Sales Order, else by its item
        row[x["parent"], x.get("item_code")] = x
    for x in rung:
        if x.get("so_detail"):
            row[x["parent"], x["so_detail"]] = x
    for n in notes:
        order, name = of[n["sales_order"]][0], f"{n['name']} {n['sales_order']}"
        sales.setdefault(name, {"name": name, "order": order["name"], "posting_date": n.get("posting_date"),
                                "posting_time": n.get("posting_time"), "owner": n.get("owner"), "custom_deliver_against": order["name"],
                                "set_warehouse": order.get("set_warehouse"), "pos_profile": order.get("pos_profile")})
        x = row.get((order["name"], n.get("so_detail"))) or row.get((order["name"], n["item_code"])) or {}
        qty = float(n["left"])
        lines.append({"parent": name, "name": n["line"], "item_code": n["item_code"], "qty": qty, "stock_qty": qty,
                      "net_amount": abs(num(n.get("net_amount"))) * qty / (abs(num(n.get("stock_qty"))) or 1),
                      "warehouse": n.get("warehouse"), "transaction_mode": "Delivery", "pos_invoice_item": x.get("name"),
                      UNDER: x.get(UNDER)})
    return list(sales.values()), lines


def less_canceled(lines: list[dict], gone: list[dict], canceled: list[dict], took: dict):
    """Takes out of the new deliveries' ``lines`` what an issue took for a note canceled since (the same food, delivered again).

    ``gone``: what left the store for those orders, on notes and at the till (``line``, ``sales_order``, ``item_code``,
    ``qty``); ``took``: ``{a line: the quantity an issue holds for it}``. What the canceled notes of an order took, less what
    deliveries already issued stood in for, comes off the new ones, oldest first."""
    spare: dict = {}
    for n in (n for n in canceled if not n.get("is_return")):
        spare[n["sales_order"], n["item_code"]] = spare.get((n["sales_order"], n["item_code"]), 0.0) + took.get(n["line"], 0.0)
    for n in gone:
        if n.get("line") in took:
            spare[n["sales_order"], n["item_code"]] = spare.get((n["sales_order"], n["item_code"]), 0.0) - max(0.0, n["qty"] - took[n["line"]])
    of = {n["line"]: n["sales_order"] for n in gone if n.get("line")}
    for ln in (ln for ln in lines if ln.get("name") in of):
        key, qty = (of[ln["name"]], ln["item_code"]), num(ln.get("stock_qty")) or num(ln.get("qty"))
        less = min(qty, spare.get(key, 0.0))
        if less > 0:
            spare[key] -= less
            rest = round(qty - less, PLACES)
            ln.update(qty=rest, stock_qty=rest, net_amount=num(ln.get("net_amount")) * rest / qty)


# ── the day's sales, one issue per store and day ─────────────────────────────────────────────────────────────────────
def day_part_of(sold_at, parts: list[dict]) -> str:
    """The shop's name for the part of the day a sale was rung in (*Breakfast*, *Lunch*), from its day parts; a part
    whose end is before its start runs past midnight (*Late*, 22:00 to 02:00). Blank when none covers the time."""
    t = seconds_of(sold_at)
    if t is None:
        return ""
    for p in parts or []:
        a, b = seconds_of(p.get("from_time")), seconds_of(p.get("to_time"))
        if a is None or b is None or not p.get("day_part"):
            continue
        if (a <= t < b) if a < b else (t >= a or t < b):
            return p["day_part"]
    return ""


def holds_of(rows) -> dict:
    """``{hold choice: {ingredients it leaves out}}`` from the settings' hold rows (*No Onion* → *Onion Slice*)."""
    out: dict = {}
    for r in rows or []:
        if isinstance(r, dict) and r.get("hold") and r.get("ingredient"):
            out.setdefault(r["hold"], set()).add(r["ingredient"])
    return out


def check_of(sale: dict, checks: dict) -> dict:
    """The table's or tab's check a sale paid (the till's ``custom_mpos_check``), or ``{}`` for a counter sale."""
    return checks.get(sale.get("custom_mpos_check")) or {} if sale.get("custom_mpos_check") else {}


def store_of(sale: dict, line: dict, profile_stores: dict) -> str:
    """The store a line was sold from: the line's own, else the sale's, else its till's profile's."""
    return line.get("warehouse") or sale.get("set_warehouse") or profile_stores.get(sale.get("pos_profile")) or ""


def group_lines(sales: list[dict], lines: list[dict], items: dict, profile_stores: dict, day_parts: list[dict],
                kitchen: str = "", checks: dict | None = None) -> dict:
    """``{(store, posting date): {"store", "issue_from", "posting_date", "posting_time", "sales", "lines", "checks"}}``
    — every line of every sale, so a sale is claimed once whatever it sold. ``lines`` rows carry what the sales report
    reads: the sale, the item, its quantity in the stock unit, the amount net of tax, who rang it (the check's server
    for a table's or tab's check, else whoever booked the sale), when, its day part, whether the dish has a recipe, and
    the till's row and the dish row a choice is rung under (a hold leaves its ingredient out of that dish). ``checks``
    rows are one per sale: its check's place, covers and server, when the check opened, the service mode and the tip;
    a check's covers and its one table turn count on its first sale only. A line whose goods are still in the store
    (``handed_over``) is left out, its sale named all the same; one marked ``left_out`` too."""
    by_sale = {s["name"]: s for s in sales}
    checks = checks or {}
    out: dict = {}
    counted: set = set()
    paid: dict = {}                     # a check → when its last sale of this press was rung
    for s in sales:
        if s.get("custom_mpos_check"):
            paid[s["custom_mpos_check"]] = max(paid.get(s["custom_mpos_check"], ""), moment_of(f"{str(s.get('posting_date'))[:10]} {s.get('posting_time')}"))
    # a hand-over's choice still names the ORDER's row of its dish: here it is under the hand-over's own row of it
    row_of = {(ln.get("parent"), ln["pos_invoice_item"]): ln.get("name") for ln in lines if ln.get("pos_invoice_item")}
    rowed: set = set()                  # a sale's check row once, on its first store-day (its tip is the sale's, not a line's)
    for ln in lines:
        sale = by_sale.get(ln.get("parent"))
        if not sale:
            continue
        store = store_of(sale, ln, profile_stores)
        key = (store, str(sale.get("posting_date"))[:10])
        g = out.setdefault(key, {"store": store, "issue_from": kitchen or store, "posting_date": key[1],
                                 "posting_time": "00:00:00", "sales": [], "lines": [], "checks": []})
        chk = check_of(sale, checks)
        server = chk.get("server") or sale.get("owner") or ""
        if sale["name"] not in g["sales"]:
            g["sales"].append(sale["name"])
        if sale["name"] not in rowed:
            rowed.add(sale["name"])
            first = bool(chk) and sale["custom_mpos_check"] not in counted
            if first:
                counted.add(sale["custom_mpos_check"])
            g["checks"].append({"sale": sale.get("order") or sale["name"], "check": sale.get("custom_mpos_check") if chk else None,
                                "place": chk.get("place_label") or chk.get("label") or "", "server": server,
                                "covers": int(num(chk.get("covers"))) if first else 0,
                                "turn": int(first and bool(chk.get("place"))), "opened_at": chk.get("opened_at"),
                                "minutes": minutes_at(chk, paid.get(sale["custom_mpos_check"])) if first else 0,
                                "service_mode": (sale.get("custom_mpos_service_mode") or chk.get("service_mode") or "")[:140],
                                "tip": round(num(sale.get("custom_mpos_tip_amount")), 2)})
        t = clock_of(sale.get("posting_time")) or "00:00:00"
        if (seconds_of(t) or 0) > (seconds_of(g["posting_time"]) or 0):
            g["posting_time"] = t
        if not handed_over(ln) or ln.get("left_out"):
            continue
        meta = items.get(ln.get("item_code")) or {}
        qty = num(ln.get("stock_qty")) or num(ln.get("qty"))
        under = ln.get(UNDER) or ""
        g["lines"].append({"sale": sale.get("order") or sale["name"], "item_code": ln.get("item_code"), "qty": qty,
                           "amount": round(num(ln.get("net_amount")), 2), "server": server,
                           "sold_at": t, "day_part": day_part_of(t, day_parts),
                           "has_recipe": int(not meta.get("is_stock_item") and bool(meta.get("default_bom"))),
                           "row": ln.get("name") or "", "under": row_of.get((ln.get("parent"), under)) or under})
    return out


def minutes_at(chk: dict, paid: str) -> int:
    """Whole minutes from opening a table's check to its last payment, or 0 where that is no time at a table: a tab, a check
    still open, under a minute, or over ten hours (a check opened for a booking, or left open overnight)."""
    a = moment_of(chk.get("opened_at"))
    if not (a and paid and chk.get("place") and str(chk.get("status") or "").lower() == "closed"):
        return 0
    m = int((datetime.datetime.fromisoformat(paid) - datetime.datetime.fromisoformat(a)).total_seconds() // 60)
    return m if 1 <= m <= 600 else 0


def average_said(minutes, tables) -> str:
    """*52 min*, as text, so a report's *Totals* row does not add averages up; blank with no table timed."""
    return f"{round(num(minutes) / num(tables))} min" if num(tables) else ""


def day_averages(rows: list[dict]) -> dict:
    """``{issue: the day's average}`` for the issues that read another: all of a store's issues of a day show the one average."""
    sums: dict = {}
    for r in rows:
        key = (r.get("store"), str(r.get("posting_date"))[:10])
        m, t = sums.get(key, (0.0, 0.0))
        sums[key] = (m + num(r.get("table_minutes")), t + num(r.get("tables_timed")))
    said = {r["name"]: average_said(*sums[r.get("store"), str(r.get("posting_date"))[:10]]) for r in rows}
    return {r["name"]: said[r["name"]] for r in rows if said[r["name"]] != (r.get("table_average") or "")}


def sharing_sales(groups: dict) -> list[list]:
    """The groups' keys in sets a press writes together, oldest day first: the store-days that share a sale (one whose
    lines left two stores) are one set, so a press never claims a sale at one store and stops before the other."""
    order = sorted(groups, key=lambda k: (k[1], k[0]))
    owner, sets = {}, []
    for key in order:
        joined = [x for x in sets if any(owner.get(s) is x for s in groups[key]["sales"])]
        mine = [key] + [k for x in joined for k in x]
        sets = [x for x in sets if all(x is not y for y in joined)] + [mine]
        for k in mine:
            for s in groups[k]["sales"]:
                owner[s] = mine
    return sorted((sorted(x, key=order.index) for x in sets), key=lambda x: order.index(x[0]))


def need_of(group: dict, items: dict, boms: dict, holds: dict | None = None) -> tuple[dict, list]:
    """What a group's dishes took from stock: ``({part: quantity}, notes)``. Returned lines (a negative quantity) take
    nothing back: the food was made. A hold (``holds``: a choice → the ingredients it leaves out, from the settings) is
    rung under a dish's row, as many as the dishes it is on: that many of the dish, and of each choice rung under the
    same dish (a burger chosen inside a meal), are worked out without the ingredient (a stocked one, or a sub-recipe
    with all it reaches), and the difference is not issued. It comes off the dish's own row first, then the sale's
    other rows of that dish (a promotion splits a line in two), never below nothing. The hold itself issues nothing
    unless it has a recipe of its own."""
    holds = holds or {}
    lines = [ln for ln in group["lines"] if ln["qty"] > 0]
    got: dict = {}
    need, notes, dishes = {}, [], []
    for ln in lines:
        if not ln["has_recipe"]:        # a dish rung before its recipe was made: its sale is taken, so say so
            note = f"{ln['item_code']}: sold with no recipe"
            if ln["item_code"] not in holds and not (items.get(ln["item_code"]) or {}).get("is_stock_item") \
                    and note not in dishes:
                dishes.append(note)
            continue
        got[id(ln)], why = parts_of(ln["item_code"], ln["qty"], items, boms)
        notes += [w for w in why if w not in notes]
    by_row = {ln["row"]: ln for ln in lines if ln.get("row")}
    on: dict = {}                       # a dish row → (the most dishes a hold on it covers, every ingredient left out)
    for h in lines:
        if h.get("under") in by_row and h.get("item_code") in holds:
            n, skip = on.get(h["under"], (0.0, frozenset()))
            on[h["under"]] = (max(n, h["qty"]), skip | frozenset(holds[h["item_code"]]))
    for row, (n, skip) in on.items():
        dish = by_row[row]
        for t in [dish] + [x for x in lines if x.get("under") == row and id(x) in got]:
            if id(t) not in got:
                continue
            many = n * t["qty"] / dish["qty"]
            full, _ = parts_of(t["item_code"], many, items, boms)
            less, _ = parts_of(t["item_code"], many, items, boms, skip=skip)
            rows = [t] + [y for y in lines if y is not t and id(y) in got and not y.get("under")
                          and y.get("sale") == t.get("sale") and y["item_code"] == t["item_code"]]
            for part, q in full.items():
                saved = q - less.get(part, 0.0)
                for x in rows:
                    if saved <= 1e-9:
                        break
                    take = min(saved, got[id(x)].get(part, 0.0))
                    got[id(x)][part] = got[id(x)].get(part, 0.0) - take
                    saved -= take
    for parts in got.values():
        for k, v in parts.items():
            need[k] = need.get(k, 0.0) + v
    return {k: round(v, PLACES) for k, v in sorted(need.items()) if round(v, PLACES) > 0}, notes + dishes


def taken_before(name: str, amends: dict, claimed: set) -> bool:
    """Whether a sale amended in Desk amends, at any remove, a sale an issue already names (``amends``: sale → the
    sale it amends, cancelled ones included). Its ingredients went with that issue; a change in quantity is the shop's
    own stock entry."""
    seen = set()
    while name and name not in seen:
        seen.add(name)
        name = amends.get(name)
        if name in claimed:
            return True
    return False


def issue_doc(company: str, group: dict, need: dict, items: dict, notes: list) -> dict:
    """The app's own record of one group, written BEFORE the stock entry: it claims the group's sales, so a sale is
    never issued twice, and it holds the parts, so a press after a crash finishes the same issue."""
    timed = [c["minutes"] for c in group.get("checks") or [] if c.get("minutes")]
    return {"company": company, "store": group["store"], "issue_from": group["issue_from"],
            "posting_date": group["posting_date"], "posting_time": group["posting_time"],
            "status": "Pending" if need else "Nothing to issue", "sales": "\n".join(group["sales"]),
            "sale_count": len(group["sales"]), "food_sales": round(sum(ln["amount"] for ln in group["lines"]), 2),
            "covers": sum(c["covers"] for c in group.get("checks") or []),
            "turns": sum(c["turn"] for c in group.get("checks") or []),
            "tips": round(sum(c["tip"] for c in group.get("checks") or []), 2),
            "table_minutes": sum(timed), "tables_timed": len(timed), "table_average": average_said(sum(timed), len(timed)),
            "note": "; ".join(notes)[:500],
            "lines": group["lines"], "checks": group.get("checks") or [],
            "parts": [{"item_code": k, "qty": v, "uom": (items.get(k) or {}).get("stock_uom")} for k, v in need.items()]}


def less_counted(issue: dict, counts: dict, need, now: bool = False) -> tuple[list, str]:
    """An issue's parts less what a stock count already left out: ``(parts, words for the issue)``.

    A count says what is on the shelf, so what the kitchen used before it is off the books already, and taking it again
    would take it twice. Of a part counted since the day began, only what was sold after its last count is left to take
    (``need(lines)``: what those lines' dishes take); a part that nobody counted is taken whole. ``counts``: part → the
    moments it was counted in the issue's store. An entry dated at the day's last sale (not ``now``) stands before a later
    count, which the shop then keeps, or refuses the entry for (a part kept by lot): only the counts up to that sale matter to it."""
    day, close = str(issue["posting_date"])[:10], issue.get("posting_time") or "00:00:00"
    last = moment_of(f"{day} {close}")
    parts, known, after = [], [], {}
    for p in issue["parts"]:
        at = max((m for m in counts.get(p["item_code"], ()) if now or m <= last), default="")
        if at and at not in after:
            after[at] = need([ln for ln in issue["lines"] if moment_of(f"{day} {ln.get('sold_at') or close}") > at])
        qty = min(num(p["qty"]), after[at].get(p["item_code"], 0.0)) if at else num(p["qty"])
        if qty > 0:
            parts.append(dict(p, qty=qty))
        if qty < num(p["qty"]):
            known.append(f"{p['item_code']} {round(num(p['qty']) - qty, PLACES):g}")
    more = f" and {len(known) - 6} more" if len(known) > 6 else ""
    return parts, f"Not taken off, because a stock count had already left it out: {', '.join(known[:6])}{more}" if known else ""


def stock_entry(company: str, issue: dict, now: bool = False) -> dict:
    """The shop's own Material Issue for an issue's parts, from its store, submitted in the same call (``docstatus`` 1:
    one write, all or nothing): dated at the time of the day's last sale, or, ``now``, left to the shop to date at the
    moment it books it (the stock came in after the sales, so the sales' own time is short of it, or the shop keeps
    back-dated entries to a role). No account is sent:
    the shop books each row as it books any issue, to the ingredient's own expense account (its Item Defaults, else its
    Item Group's, else the company's stock adjustment account), so a shop that wants its cost of goods sold sets that
    account on its ingredients."""
    rows = []
    for p in issue["parts"]:
        row = {"item_code": p["item_code"], "qty": p["qty"], "s_warehouse": issue["issue_from"]}
        if p.get("uom"):
            row.update(uom=p["uom"], stock_uom=p["uom"], conversion_factor=1)
        rows.append(row)
    when = {} if now else {"posting_date": issue["posting_date"], "posting_time": issue["posting_time"],
                           "set_posting_time": 1}
    return {"stock_entry_type": "Material Issue", "purpose": "Material Issue", "company": company, **when,
            "from_warehouse": issue["issue_from"], f"{FIELD}_issue": issue["name"],
            "remarks": f"{PREFIX}: the ingredients of {issue['sale_count']} sales at {issue['store']} on "
                       f"{issue['posting_date']} ({issue['name']})" + (", booked at the time of the press" if now else ""),
            "items": rows, "docstatus": 1}


def ours_by_remarks(remarks) -> bool:
    """A Material Issue the app made, known by the remarks it wrote (``stock_entry``), when its link field is gone."""
    return isinstance(remarks, str) and remarks.startswith(f"{PREFIX}: the ingredients of ")


def short_of(parts: list[dict], on_hand: dict) -> list[tuple[str, float, float]]:
    """``[(part, needed, on hand)]`` for every part the store has less of than the issue needs."""
    out = []
    for p in parts:
        have = num(on_hand.get(p["item_code"]))
        if have + 1e-9 < num(p["qty"]):
            out.append((p["item_code"], num(p["qty"]), have))
    return out


def short_note(short: list, store: str) -> str:
    def q(x):
        return f"{x:g}"
    named = ", ".join(f"{p} (needs {q(n)}, has {q(h)})" for p, n, h in short[:6])
    more = f" and {len(short) - 6} more" if len(short) > 6 else ""
    return (f"Not issued: {store} is short of {named}{more}. Receive or count them, then press Issue ingredients "
            "again.")


# ── food cost ────────────────────────────────────────────────────────────────────────────────────────────────────────
SOLD = ("Sales Invoice", "POS Invoice", "Delivery Note")


def food_cost(ledger: list[dict], ours: set, other_issues: set, counts: list[dict], sales_amount: float,
              uoms: dict) -> dict:
    """A period's food cost at one store, from the shop's own stock ledger rows (``item_code``, ``actual_qty``,
    ``stock_value_difference``, ``voucher_type``, ``voucher_no``) and its stock counts' rows at that store
    (``item_code``, ``qty`` counted, ``current_qty`` the books held, ``amount_difference``).

    Per item, what left the store: **by recipe** (the app's issues, ``ours``), **sold as it is** (a drink sold from
    stock), **other issues** (waste, staff meals: the shop's own Material Issues), and the **count difference** (what
    the shop's counts found missing; found extra counts back). Theoretical = by recipe + sold as it is; actual = all
    four. Receipts and transfers are not use and are left out."""
    rows: dict = {}

    def add(item, col, qty, value):
        r = rows.setdefault(item, {"item_code": item, "uom": uoms.get(item) or "", "recipe_qty": 0.0, "sold_qty": 0.0,
                                   "other_qty": 0.0, "count_qty": 0.0, "recipe_value": 0.0, "sold_value": 0.0,
                                   "other_value": 0.0, "count_value": 0.0})
        r[f"{col}_qty"] += qty
        r[f"{col}_value"] += value

    for e in ledger:
        vt, vn = e.get("voucher_type"), e.get("voucher_no")
        q, v = -num(e.get("actual_qty")), -num(e.get("stock_value_difference"))
        if vt == "Stock Entry" and vn in ours:
            add(e["item_code"], "recipe", q, v)
        elif vt == "Stock Entry" and vn in other_issues:
            add(e["item_code"], "other", q, v)
        elif vt in SOLD:
            add(e["item_code"], "sold", q, v)
    for c in counts:        # the count's own difference is stored as text: counted less what the books held, both numbers
        add(c["item_code"], "count", num(c.get("current_qty")) - num(c.get("qty")), -num(c.get("amount_difference")))
    lines, theo, act = [], 0.0, 0.0
    for item in sorted(rows):
        r = rows[item]
        r["actual_qty"] = r["recipe_qty"] + r["sold_qty"] + r["other_qty"] + r["count_qty"]
        t = r["recipe_value"] + r["sold_value"]
        a = t + r["other_value"] + r["count_value"]
        r.update(theoretical_value=t, actual_value=a, variance_value=a - t)
        theo, act = theo + t, act + a
        lines.append({k: (round(x, PLACES) if k.endswith("_qty") else round(x, 2)) if isinstance(x, float) else x
                      for k, x in r.items() if k not in ("recipe_value", "sold_value", "other_value", "count_value")})
    pct = (lambda x: round(100 * x / sales_amount, 2) if sales_amount > 0 else 0.0)
    return {"lines": lines, "food_sales": round(sales_amount, 2), "theoretical_cost": round(theo, 2),
            "actual_cost": round(act, 2), "theoretical_pct": pct(theo), "actual_pct": pct(act)}


# ── allergens ────────────────────────────────────────────────────────────────────────────────────────────────────────
def words_of(text) -> list[str]:
    """A field's allergens as the shop wrote them: comma, semicolon or one per line; *Contains:* dropped."""
    if not isinstance(text, str):
        return []
    t = text.replace(";", ",").replace("\n", ",")
    if t.lower().startswith("contains:"):
        t = t[len("contains:"):]
    out = []
    for w in t.split(","):
        w = " ".join(w.split())
        if w and w.lower() not in [x.lower() for x in out]:
            out.append(w)
    return out


def allergens_missing(dish: str, items: dict, boms: dict, allergens: dict) -> tuple[list[str], list[str]]:
    """``(allergens of the recipe's parts the dish does not name, the parts they come from)`` — over every part the
    recipe reaches at every depth, a stocked sauce's own recipe included. ``allergens[code]`` is the item's own field."""
    have = {w.lower() for w in words_of(allergens.get(dish))}
    missing, sources = [], []
    for part in sorted(recipe_items(dish, items, boms)):
        for w in words_of(allergens.get(part)):
            if w.lower() not in have:
                if w.lower() not in [m.lower() for m in missing]:
                    missing.append(w)
                if part not in sources:
                    sources.append(part)
    return missing, sources


def recipe_items(item: str, items: dict, boms: dict, depth: int = 0, seen: tuple = (), bom_name: str | None = None) -> set:
    """Every item a recipe names, at every depth: a part's own recipe is the row's ``bom_no``, else the part's default
    recipe, stocked or not (the service reads them with ``deep``)."""
    bom_name = bom_name or (items.get(item) or {}).get("default_bom")
    if not bom_name or bom_name not in boms:
        return set()
    if bom_name in seen or depth >= DEPTH:
        raise RecipeError(f"{item}'s recipe {bom_name} goes round in a loop or deeper than {DEPTH} recipes")
    out = set()
    for row in boms[bom_name].get("items") or []:
        part = row.get("item_code")
        if part:
            out.add(part)
            out |= recipe_items(part, items, boms, depth + 1, seen + (bom_name,), row.get("bom_no"))
    return out


def variant_gap(item: str, items: dict, allergens: dict) -> str | None:
    """The template a variant left its allergens on: the till reads the item sold, and a field an app adds to Item
    reaches a variant only if the shop's Item Variant Settings copy it."""
    meta = items.get(item) or {}
    tpl = meta.get("variant_of")
    if tpl and not words_of(allergens.get(item)) and words_of(allergens.get(tpl)):
        return tpl
    return None


def unknown_words(text, known: list[str]) -> list[str]:
    """Allergens a field names that are not on the shop's list (a typo would hide an allergen from the check)."""
    k = {w.lower() for w in known}
    return [w for w in words_of(text) if w.lower() not in k] if k else []


# ── answers ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def fit(text: str, most: int = 280) -> str:
    """The extension point's limit on a message's body (280): cut, never refused."""
    return text if len(text) <= most else text[: most - 1] + "…"


def n(k: int, one: str, many: str) -> str:
    return f"{k} {one if k == 1 else many}"


def message(title: str, body: str, level: str = "success", refresh: bool = True) -> dict:
    out = {"message": {"title": title, "body": fit(body or "Nothing to do."), "level": level}}
    if refresh:
        out["refresh"] = True
    return out
