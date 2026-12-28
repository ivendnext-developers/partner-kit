"""S72 — the price files: the pure core (no network), shared by the service, its tests and the bench.

A store that asks for one (two ticks on its warehouse) has a CSV file of its prices in a record on the retailer's own site
(``FILE``, one record for each store and kind, changed in place): *Shelf labels* for an electronic label system, *Scales* for
the counter scales. The retailer's own computer collects them with a key (``collect/price_files.py``).

⛔ **The scale file is money.** A scale prints its price into the pack's barcode, and the till charges that price unchecked. So:
  - each price is the store's own till's answer in this pass (``item_prices``), never a price row;
  - only an answer that names the money of the list it used (``price_list_currency``, iVendNext 27.1.0 and later) is taken, and
    only when that money is the till's own: an earlier till may answer another figure than it charges, and nothing tells;
  - an item, or a whole store, for which the app cannot say the price is not in the file, and *Left out* says why.
``scale_store`` says which stores can have a file, ``scale_rows`` which items are in it.

**A file with no rows never reaches a scale:** loaded as the whole list it would clear it. A record whose store never had a file
stays empty; one that had a file keeps its header line alone; the collecting script writes neither (``changed``).

The label file shows a price and charges none. Its rows are the label lists' own (``slp.label_rows``).
"""

from __future__ import annotations

import csv
import datetime
import decimal
import io
import json
import re

import shelf
import slp

LABELS, SCALES = "Shelf labels", "Scales"
KINDS = (SCALES, LABELS)
COLUMNS = {SCALES: ["store", "plu", "item", "barcode", "name", "unit", "price", "currency", "shelf_life_days"],
           LABELS: ["store", "item", "barcode", "name", "unit", "price", "currency"]}
# the stock units a scale can price, as a retailer spells them; any other is left out
UNITS = {**dict.fromkeys(("kg", "kgs", "kilogram", "kilograms"), "kg"), **dict.fromkeys(("lb", "lbs", "pound", "pounds"), "lb"),
         **dict.fromkeys(("nos", "pc", "pcs", "piece", "pieces", "each", "unit"), "pc")}
WHOLE_ON_SITE = {"HUF", "MUR"}       # iVendNext's own number format keeps no decimals for these, though the usual table has two
LINES_MAX = 200                      # lines of *Left out*
GONE_DAYS = 7                        # an item that left a scale file is named this long: the scale may still hold it
RECENT_DAYS, RECENT_MAX = 7, 2000    # label file rows whose price moved lately are compared with today's price again
SCALE_FIELDS = ["name", "item_name", "stock_uom", "sales_uom", "custom_is_weighted_item", "is_stock_item", "shelf_life_in_days",
                "custom_barcode_mask"]                              # + SCALE_NO
FILE = LABEL_TICK = SCALE_TICK = SCALE_NO = ""

NOT_YET = ("No scale file yet. It needs iVendNext release 27.1.0 or later, which answers at the price this store's tills charge. "
           "There is nothing to do here: the file starts by itself after the update.")
NO_TILL = "This store has no till, so there is no scale file."
NO_RIGHT = ("This file is no longer brought up to date: the app's role may not read what it is made from. In Role Permissions Manager, give the app's "
            "role Read on Item, Item Price, Bin, Warehouse, POS Profile and System Settings. The file is then made again within the hour.")
NO_LIST = "This store's tills name no price list, so there is no scale file. Give their POS Profile a Selling Price List."
TWO_LISTS = ("This store's tills do not all sell from one price list in one money ({0}). A scale holds one price, so there is no "
             "scale file. Ask whoever sets up your tills to give them one price list.")
OTHER_MONEY = ("This store's price list is in {0} and its tills sell in {1}. The till converts at the day's rate, so a price on a "
               "scale would not hold: there is no scale file.")
NO_ITEMS = ("No item with a stock record at this store is ticked Is Weighted Item or has a Scale number, so there is nothing for its "
            "scales yet.")
SCALES_OFF = ("Scale file is not ticked on this store, or the store is disabled, so this file is no longer kept. Your scales keep the "
              "prices they hold: take the store out of the collecting script, and clear the scales by hand if they should hold no prices.")
LABELS_OFF = ("Shelf label file is not ticked on this store, or the store is disabled, so this file is no longer kept. Take the store out "
              "of the collecting script.")
NO_LABEL_LIST = "This store has no price list, so there is no shelf label file. Give its POS Profile, or the store, a Selling Price List."
TOO_MANY = ("This site has {0} items on sale, and this app can keep a shelf label file for {1}, so there is none. An electronic label system "
            "of this size needs a connector from a partner.")


def use_prefix(prefix: str) -> None:
    """The names of ``shelf`` and ``slp`` and this module's, from the app's prefix (``PP SLP``, or ``IVENDNEXT SLP``)."""
    global FILE, LABEL_TICK, SCALE_TICK, SCALE_NO
    shelf.use_prefix(prefix)
    FILE = f"{slp.PREFIX} Price file"
    LABEL_TICK, SCALE_TICK, SCALE_NO = (f"{slp.APP_ID}_{x}" for x in ("label_file", "scale_file", "scale_number"))


use_prefix(slp.PREFIX)


# ── text ──
def one_line(value) -> str:
    return " ".join(str(value or "").split())


def text_of(kind: str, rows: list) -> str:
    out = io.StringIO(newline="")
    csv.writer(out).writerows([COLUMNS[kind], *([r[c] for c in COLUMNS[kind]] for r in rows)])
    return out.getvalue()


def rows_of(text) -> list:
    """The rows of a file as it stands in its record (none for an empty record)."""
    return list(csv.DictReader(io.StringIO(text or "", newline="")))


def places(settings: dict, currency: str) -> int:
    """How many decimals the till keeps of a rate in ``currency``: System Settings' *Currency Precision*, else its *Number
    Format*'s, or, with *Use Number Format from Currency*, the currency's own."""
    said = str(settings.get("currency_precision") if settings.get("currency_precision") is not None else "").strip()
    if said.isdigit():
        return int(said)
    if int(settings.get("use_number_format_from_currency") or 0):
        return 0 if currency in WHOLE_ON_SITE else shelf.decimals(currency)
    form = str(settings.get("number_format") or "") or "#,###.##"
    return 0 if form in ("#,###", "#.###") else len(form) - max(form.rfind("."), form.rfind(",")) - 1


def exact(value) -> decimal.Decimal:
    """A price as the site keeps it (nine decimals), 0 where there is none."""
    try:
        return round(decimal.Decimal(repr(float(value or 0))), 9).normalize()
    except (TypeError, ValueError, decimal.InvalidOperation):
        return decimal.Decimal(0)


def written(price: decimal.Decimal, places_: int, more: bool = False) -> str | None:
    """The price with exactly ``places_`` decimals; None where it has more (``more``: written with all it has)."""
    has = max(0, -price.as_tuple().exponent)
    return None if has > places_ and not more else f"{price:.{max(has, places_)}f}"


def of(name: str) -> str:
    return name + ("'" if name.endswith("s") else "'s")


def and_(names: list) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


# ── the scale file ──
def scale_store(store: str, profiles: list) -> tuple[str, str, str]:
    """(the POS Profile to ask, its currency, "") or ("", "", why there is no file). A scale holds one price, so every enabled
    till of the store sells from one list in one money."""
    mine = sorted((p for p in profiles if p.get("warehouse") == store and not int(p.get("disabled") or 0)), key=lambda p: p["name"])
    if not mine:
        return "", "", NO_TILL
    if len({(p.get("selling_price_list") or "", p.get("currency") or "") for p in mine}) > 1:
        return "", "", TWO_LISTS.format(", ".join(p["name"] for p in mine))
    return mine[0]["name"], mine[0].get("currency") or "", ""


def the_same(value) -> str:
    """A scale number, an item code or a barcode as compared: as typed, or as a number where it is digits only (0101 is 101)."""
    s = str(value or "").strip()
    return str(int(s)) if s.isascii() and s.isdigit() else s.casefold()


def not_on_a_scale(item: dict) -> str:
    """Why the till would not charge this item's price for one of its stock unit off a scale's label, else ""."""
    name, unit = one_line(item.get("item_name") or item["name"]), item.get("stock_uom") or ""
    if not int(item.get("custom_is_weighted_item") or 0):
        if not item.get("custom_barcode_mask"):
            return (f"{name}: not weighed and linked to no barcode mask, so the till would not read the price on its label. Link the item "
                    "to its barcode mask, or take its scale number off.")
        if (item.get("sales_uom") or unit) != unit:
            return (f"{name}: sold by default in {item['sales_uom']}. A scale prices one kilogram, pound or piece: clear its Default Sales "
                    "Unit of Measure, or take its scale number off.")
    if unit.strip().lower() not in UNITS:
        return f"{name}: kept in {unit}. A scale needs kg, lb or a piece: make an item that is kept by the kilogram, or take this one off the scale."
    return ""


def scale_items(items: list, stocked: set) -> tuple[list, list]:
    """(the store's items that can go on a scale, a line for each that cannot). ``items``: on sale, weighed or with a scale
    number. A stock item needs a stock record at the store; food made at the counter is no stock item and has none."""
    fit, lines = [], []
    for i in sorted((i for i in items if not int(i.get("is_stock_item") or 0) or i["name"] in stocked), key=lambda i: i["name"]):
        why = not_on_a_scale(i)
        if why:
            lines.append(why)
        else:
            fit.append(i)
    return fit, lines


def scale_rows(store: str, fit: list, prices: dict, currency: str, places_: int, barcodes: dict) -> tuple[list, list]:
    """(the file's rows, a line for each item left out). ``prices``: the till's answer, every item of ``fit`` in it."""
    rows, lines = [], []
    for i in fit:
        name, price = one_line(i.get("item_name") or i["name"]), exact(prices[i["name"]])
        if price <= 0:
            lines.append(f"{name}: no price at this store's till.")
            continue
        said = written(price, places_)
        if said is None:
            lines.append(f"{name}: its price, {price:f}, has more than {places_} decimals, which is all your money keeps. Give it a price "
                         "with no more." if places_ else f"{name}: its price, {price:f}, has decimals, and your money keeps none. Give it a "
                         "whole price.")
            continue
        days = int(i.get("shelf_life_in_days") or 0)
        rows.append({"store": store, "plu": one_line(i.get(SCALE_NO)), "item": i["name"], "name": name, "price": said, "currency": currency,
                     "barcode": slp.barcode_of(barcodes, i["name"], i["stock_uom"]), "unit": UNITS[i["stock_uom"].strip().lower()],
                     "shelf_life_days": days if days > 0 else ""})
    out, clash = clashes(rows, barcodes)
    return [r for r in rows if r["item"] not in out], clash + lines


def clashes(rows: list, barcodes: dict) -> tuple[set, list]:
    """(the items that are left out because a scale holds one item a number, a line for each such number): two with one scale
    number, or one whose number is another's item code or barcode. A pack of the one would carry the other's price."""
    out, lines, by_number, codes = set(), [], {}, {}
    for r in rows:
        if r["plu"]:
            by_number.setdefault(the_same(r["plu"]), []).append(r)
        for what, code in [("item code", r["item"]), *(("barcode", b.get("barcode")) for b in barcodes.get(r["item"], ()))]:
            if code:
                codes.setdefault(the_same(code), []).append((r, what))
    for key, mine in by_number.items():
        if len(mine) > 1:
            out |= {r["item"] for r in mine}
            lines.append(f"{and_([r['name'] for r in mine])} have the same scale number, {mine[0]['plu']}. "
                         f"{'Neither' if len(mine) == 2 else 'None of them'} is in the file: give each its own.")
        for r in mine:
            for other, what in codes.get(key, ()):
                if other["item"] != r["item"]:
                    out |= {r["item"], other["item"]}
                    lines.append(f"{of(r['name'])} scale number, {r['plu']}, is {of(other['name'])} {what}. Neither is in the file: change "
                                 "the number.")
    return out, list(dict.fromkeys(lines))


def gone_now(old_rows: list, rows: list, gone: dict, today: datetime.date) -> dict:
    """{item: [its name, the day it left]}: what was in the file and is not in it now, for ``GONE_DAYS`` days."""
    here = {r["item"] for r in rows}
    first = (today - datetime.timedelta(days=GONE_DAYS)).isoformat()
    out = {c: v for c, v in gone.items() if c not in here and v[1] > first}
    return {**out, **{r["item"]: [r["name"], today.isoformat()] for r in old_rows if r["item"] not in here and r["item"] not in out}}


def gone_lines(gone: dict) -> list:
    """The newest first: the scale still holds them."""
    days = sorted({v[1] for v in gone.values()}, reverse=True)
    return [f"Gone on {int(d[8:])} {datetime.date.fromisoformat(d):%b}: take it off the scale: {name}."
            for d in days for name in sorted(n for n, day in gone.values() if day == d)]


# ── the label file ──
def every_pair(codes: set, items: dict, rows: dict, factors: dict, today: datetime.date) -> set:
    """The (item, unit) pairs a store's whole label file asks for: the unit a tap rings, and every other unit with a general
    price row in force on the store's list (a variant's, or its template's)."""
    out = set()
    for code in codes:
        item = items.get(code)
        if item:
            out.add((code, slp.tap_unit(item, factors)))
            out |= {(code, r.get("uom") or item.get("stock_uom") or "") for c in (code, item.get("variant_of") or "") if c
                    for r in slp._in_force(rows.get(c) or [], today)}
    return out


def label_file_rows(store: str, labels: list, items: dict, rows: dict, factors: dict, money: str, places_: int) -> dict:
    """{(item, unit): the file's row} of ``slp.label_rows``' labels. ``money``: the till's currency where its answer named the
    list's and the two are one, else "". A unit the till was not asked takes the rows' price: it has that currency only where
    the rows say the same."""
    out = {}
    for x in labels:
        item = items[x["item"]]
        same = slp.rung(item, x["uom"], factors) or all(
            (r.get("currency") or money) == money for c in (x["item"], item.get("variant_of") or "") for r in rows.get(c) or ())
        out[(x["item"], x["uom"])] = {
            "store": store, "item": x["item"], "barcode": x["bar_code"], "name": one_line(x["description"]), "unit": x["uom"],
            "price": written(exact(x["price"]), places_, more=True), "currency": money if same else ""}
    return out


def by_pair(rows: list) -> dict:
    return {(r["item"], r["unit"]): r for r in rows}


def in_order(rows: dict) -> list:
    return [rows[k] for k in sorted(rows)]


def moved(old: dict, new: dict, recent: dict, today: datetime.date) -> list:
    """[[item, unit, price, day]]: the label file's rows whose price moved in the last days, the newest ``RECENT_MAX``. The
    next passes compare them with today's price again: a wrong price that is deleted leaves nothing else to tell by."""
    first = (today - datetime.timedelta(days=RECENT_DAYS)).isoformat()
    kept = {k: v for k, v in recent.items() if v[1] > first}
    for k in {*old, *new} if old else ():
        price = slp.money((new.get(k) or {}).get("price"))
        if price != slp.money((old.get(k) or {}).get("price")):
            kept[k] = (price, today.isoformat())
    newest = sorted(kept.items(), key=lambda x: (x[1][1], x[0]), reverse=True)[:RECENT_MAX]
    return [[c, u, p, d] for (c, u), (p, d) in sorted(newest)]


def recent_of(state: dict) -> dict:
    try:
        return {(c, u): (p, d) for c, u, p, d in state.get("recent") or []}
    except (TypeError, ValueError):                      # another version's notes: the morning's file needs none
        return {}


def unpriced(names: dict, count: int) -> list:
    """*Left out* of a label file: how many items have a stock record and no price, and the first of them by name."""
    if not count:
        return []
    head = f"{count} item{'' if count == 1 else 's'} with a stock record here {'has' if count == 1 else 'have'} no price, so not in the file:"
    return [head] + [f"{n}: no price." for n in sorted(names.values())] + ([f"and {count - len(names)} more"] if count > len(names) else [])


# ── the record ──
_COUNTS = re.compile(r"^and \d+ more$|^\d+ items? with a stock record here ha(s|ve) no price, so not in the file:$")


def left_out(lines: list) -> str:
    return "\n".join(lines[:LINES_MAX] + ([f"and {len(lines) - LINES_MAX} more"] if len(lines) > LINES_MAX else []))


def gained(old: str, new: str) -> bool:
    """A line of *Left out* is new (a count that moved is not one): the person in *Tell* gets the bell."""
    return bool({x for x in (new or "").split("\n") if x and not _COUNTS.match(x)} - set((old or "").split("\n")))


def state_of(record: dict) -> dict:
    """The record's own notes: ``gone`` (a scale file), ``whole``, ``recent``, ``none`` and ``count`` (a label file)."""
    got = record.get("state")
    try:
        got = json.loads(got) if isinstance(got, str) else got
    except ValueError:
        got = None
    return got if isinstance(got, dict) else {}


def changed(old: dict, kind: str, rows: list, lines: list, state: dict, now: datetime.datetime) -> dict | None:
    """What to write in the record, or None when nothing moved. ``old``: the record as it stands. It is written when its text,
    *Left out* or its notes differ, and once each morning, so *Made at* moves while the service runs. A store that never had a
    file keeps an empty record; one that had a file and has no rows now keeps the header line alone."""
    had = bool(old.get("made_at"))
    text = text_of(kind, rows) if rows or had else ""
    left = left_out(lines)
    made = slp.when(old.get("made_at"))
    if text == (old.get("price_file") or "") and left == (old.get("left_out") or "") and state == state_of(old) and not (
            had and made.date() < now.date()):
        return None
    out = {"price_file": text, "item_rows": len(rows), "left_out": left, "left_out_count": len(lines), "state": json.dumps(state, ensure_ascii=False)}
    if text:
        out["made_at"] = now.strftime("%Y-%m-%d %H:%M:%S")
    if gained(old.get("left_out") or "", left):
        out["left_out_at"] = now.strftime(slp.STAMP)
    return out
