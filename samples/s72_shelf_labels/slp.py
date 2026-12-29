"""S72 — *Shelf labels*: the pure core (no network), shared by the service and its tests.

Every hour the service gives each store one new label list (the engine's *Item Label Printing*, the same list a goods
receipt fills) holding the items whose price changed for that store, at the price that store's till charges today. The
store prints it with the list's own *Print Labels*, as it prints labels from receiving. Nobody presses anything to make
the list.

What counts as a change for a store (``changes_for``), on the store's price list (``store_list``). Only general rows are
read (``GENERAL``): a row for one customer, one supplier or one lot never leaves the retailer's site.
  - a price row changed since the store's last *Price changes* list (``modified`` after its *Price changes up to*),
    unless it is dated to start on a later day (it counts on its day);
  - a dated row that started after that list's day and by today (``valid_from``);
  - a dated row that ended on or after that list's day and before today (``valid_upto``): the price went back.
A store with no earlier list looks back ``FIRST_LOOK_S`` (a day), so an install never prints every price ever set. A
change on a variant's template lists its variants. A change to the unit's price also lists the pack that rings the
unit's price times its size (``packs_of``): the pack a tap rings, and any pack a shelf price check has met at the store.
And a price made for the store's own walk-in customer counts for the unit a tap rings: of those rows the service asks for the
item and the dates, never the price (``OWN_FIELDS``). Only items the store has a stock record for are listed (``Bin``),
and a price already on the item's newest label of the last days (or on the store's last list) is not listed again.

A store that moves to another price list changes no price row. Each list says the price list it was made from
(``PRICE_LIST``), so the first pass after the move compares the two lists for the whole store (``moved``) and lists every
label whose price is not the same on both. A label that is the same on both is not printed again.

A price can also go back with nothing left to read: a wrong row is deleted, moved to a later day or given to one
customer. So each pass looks again at the labels of the store's lists of the last ``LOOK_AGAIN_DAYS`` days
(``look_again``) and lists each one whose price today is no longer the one on its newest label.

The price on a label (``price_of``): the unit a tap at the till rings (``tap_unit``: the item's *Default Sales Unit of
Measure*, else its stock unit) takes the till's own answer (``item_prices``, the till's pricer: today's dated row, a
variant's template, the default list, the price of the store's own walk-in customer). Each store's own till is asked for
its own items: two stores on one price list can charge two prices, because each has a walk-in customer of its own. Any
other unit takes the dated rule the till's pricer follows: the newest row
whose *from* is today or earlier and whose *to* is blank or today or later, for the unit, else with no unit, else the
stock unit's price times the unit's conversion factor; a variant with none takes its template's. A row with a *Packing Unit* that one unit does not fit is passed over, as the
till passes it over (``fits_one``). No price today: no label.

The shelf price check compares a label with the same price (``shelf.py``), and only where the app can be sure of it
(``sure``): the unit a tap rings always, another unit only where the app's own reading of the rows gives the till's answer
for the unit a tap rings and the walk-in customer has no price of its own on the item.

The names follow the app's prefix (``use_prefix``): the kit's sample is ``PP SLP``; the App library's app is
``IVENDNEXT SLP``, and its field on *Item Label Printing* starts with the app's id (``ivendnext_slp_changes_to``).
"""

from __future__ import annotations

import datetime
import json
import urllib.parse

LIST = "Item Label Printing"
ROWS = "table_printing_detail"
DETAIL = "Item Label Printing Detail"
HH_FORMAT = "custom_hh_default_label_format"     # iVendNext Handheld's per-store label format, where it is installed
WALK_IN = "custom_cash_customer"                 # the store's own walk-in customer, where the till has the field
FIRST_LOOK_S = 86400
LOOK_AGAIN_DAYS = 7                               # labels made in these days are compared with today's price again
LOOK_AGAIN_ROWS = 200_000                         # and at most so many, the newest lists first: a function has 512 MB
OVERLAP_S = 120                                   # a change is read from this long before the last mark
DESC_MAX = 140
CHUNK_BYTES = 2800                                # an `in` list stays under this AS SENT: a site refuses a line over 4,094 bytes
PRICES_MAX = 500                                  # the till's item_prices answers 1 to 500 items a call
PRICE_FIELDS = ["name", "item_code", "uom", "price_list", "price_list_rate", "packing_unit", "currency", "valid_from",
                "valid_upto", "modified"]
# of a price made for a store's own walk-in customer: whose, which item and when. Never the price: the till says it
OWN_FIELDS = ["customer", "item_code", "uom", "valid_from", "valid_upto", "modified"]
# every read of a price asks for general rows alone: a customer's, a supplier's or a lot's own price stays on the site
GENERAL = [["customer", "is", "not set"], ["supplier", "is", "not set"], ["batch_no", "is", "not set"]]
ITEM_FIELDS = ["name", "item_name", "stock_uom", "sales_uom", "disabled", "variant_of", "has_variants", "has_serial_no",
               "custom_is_weighted_item"]
WAREHOUSE_FIELDS = ["name", "disabled", "custom_is_retail_store", "custom_selling_price_list"]   # + FORMAT_FIELD
PROFILE_FIELDS = ["name", "warehouse", "selling_price_list", "disabled"]
STAMP = "%Y-%m-%d %H:%M:%S.%f"          # to the microsecond, as the site keeps a time

PREFIX = "PP SLP"
INTEGRATION = LABELS = APP_ID = FIELD = PRICE_LIST = FORMAT_FIELD = ""


def use_prefix(prefix: str) -> None:
    """Name every role and field from the app's prefix (``PP SLP``, or ``IVENDNEXT SLP``)."""
    global PREFIX, INTEGRATION, LABELS, APP_ID, FIELD, PRICE_LIST, FORMAT_FIELD
    PREFIX = prefix.strip() or "PP SLP"
    INTEGRATION, LABELS = f"{PREFIX} Integration", f"{PREFIX} Labels"
    APP_ID = PREFIX.lower().replace(" ", "_")
    FIELD, PRICE_LIST, FORMAT_FIELD = f"{APP_ID}_changes_to", f"{APP_ID}_price_list", f"{APP_ID}_label_format"


use_prefix(PREFIX)


def when(value) -> datetime.datetime | None:
    """A site's date-and-time text (``2026-12-15 09:00:00.123456``) as a naive local time, else None."""
    if isinstance(value, datetime.datetime):
        return value
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.datetime.fromisoformat(text.replace("T", " "))
    except ValueError:
        return None


def day(value) -> datetime.date | None:
    if isinstance(value, datetime.date) and not isinstance(value, datetime.datetime):
        return value
    text = str(value or "").strip()[:10]
    try:
        return datetime.date.fromisoformat(text) if text else None
    except ValueError:
        return None


def chunks(codes: list, most: int | None = None, by_bytes: bool = True) -> list:
    """``codes`` in groups that stay under ``CHUNK_BYTES`` as the address carries them (a quote is three bytes there)
    and at most ``most`` each; a POST body is cut by count only (``by_bytes`` False)."""
    out, cur, size = [], [], 0
    for c in codes:
        more = len(urllib.parse.quote_plus(json.dumps(c) + ", "))
        if cur and ((by_bytes and size + more > CHUNK_BYTES) or (most and len(cur) >= most)):
            out.append(cur)
            cur, size = [], 0
        cur.append(c)
        size += more
    return out + ([cur] if cur else [])


def store_list(store: dict, profiles: list) -> tuple[str, str]:
    """The store's price list and the POS Profile whose till charges it: the list its enabled profiles sell from (the
    Warehouse's own *Selling Price List* when a profile uses it, else the first profile's by name), else the
    Warehouse's own list with no profile. ("", "") when neither names one."""
    mine = sorted((p for p in profiles if p.get("warehouse") == store["name"] and not int(p.get("disabled") or 0)
                   and p.get("selling_price_list")), key=lambda p: p["name"])
    own = store.get("custom_selling_price_list") or ""
    if mine:
        chosen = own if own in {p["selling_price_list"] for p in mine} else mine[0]["selling_price_list"]
        return chosen, next(p["name"] for p in mine if p["selling_price_list"] == chosen)
    return own, ""


def label_format(store: dict, formats: list) -> str:
    """The store's label stock: the app's own *Shelf label format* on the store, else the Handheld's *Default Label
    Format*, else the site's only label format for items, else "" (no list for the store: the pass names it)."""
    if store.get(FORMAT_FIELD):
        return store[FORMAT_FIELD]
    if store.get(HH_FORMAT):
        return store[HH_FORMAT]
    items = [f["name"] for f in formats if (f.get("label_type") or "Item") == "Item"]
    return items[0] if len(items) == 1 else ""


def stores(warehouses: list, profiles: list, formats: list) -> list:
    """Every store the pass looks at, with its list, profile and format: a warehouse that is not disabled and that an
    enabled POS Profile sells from or that is marked a retail store."""
    selling = {p.get("warehouse") for p in profiles if not int(p.get("disabled") or 0)}
    out = []
    for w in sorted(warehouses, key=lambda w: w.get("name") or ""):
        if not w.get("name") or int(w.get("disabled") or 0) or not (
                int(w.get("custom_is_retail_store") or 0) or w["name"] in selling):
            continue
        price_list, profile = store_list(w, profiles)
        out.append({"name": w["name"], "price_list": price_list, "profile": profile,
                    "format": label_format(w, formats), "walk_in": w.get(WALK_IN) or ""})
    return out


def since_of(last, now: datetime.datetime) -> datetime.datetime:
    """Where the store's next list starts: its last list's *Price changes up to*, else a day ago."""
    return when(last) or now - datetime.timedelta(seconds=FIRST_LOOK_S)


def changes_for(rows: list, since: datetime.datetime, today: datetime.date) -> set:
    """The (item, unit) pairs whose price on a label may now be wrong, from the list's price rows. A row's change is
    read from ``OVERLAP_S`` before the last list's mark: a save stamped just before a pass and kept just after it is
    not lost (what the last list already holds at the same price is dropped, ``label_rows``)."""
    first, edge = since.date(), since - datetime.timedelta(seconds=OVERLAP_S)
    out = set()
    for r in rows:
        if not r.get("item_code"):
            continue
        start, end = day(r.get("valid_from")), day(r.get("valid_upto"))
        # a row dated for a later day waits for its day: today's label would show a price the till does not charge yet
        changed = (when(r.get("modified")) or datetime.datetime.min) > edge and (start is None or start <= today)
        started = start is not None and first < start <= today
        ended = end is not None and first <= end < today
        if changed or started or ended:
            out.add((r["item_code"], r.get("uom") or ""))
    return out


def changed_since(since: datetime.datetime) -> list:
    """The or-filters of a read of the price rows changed, started or ended since ``since`` (``changes_for`` judges each)."""
    return [["modified", ">", (since - datetime.timedelta(seconds=OVERLAP_S)).strftime(STAMP)],
            ["valid_from", ">", since.date().isoformat()], ["valid_upto", ">=", since.date().isoformat()]]


def by_item(rows: list, key: str = "item_code") -> dict:
    """Rows grouped by their item, read once: a pass looks each item up, never scans every row again."""
    out: dict = {}
    for r in rows:
        if r.get(key):
            out.setdefault(r[key], []).append(r)
    return out


def with_variants(pairs: set, variants: dict) -> set:
    """A price on a template prices its variants (the till falls back to the template's row): each variant's pair."""
    return pairs | {(v, uom) for code, uom in pairs for v in variants.get(code, ())}


def _in_force(rows: list, today: datetime.date) -> list:
    return [r for r in rows if (day(r.get("valid_from")) or datetime.date.min) <= today
            and (day(r.get("valid_upto")) or datetime.date.max) >= today]


def _newest(rows: list):
    best = max(rows, key=lambda r: (day(r.get("valid_from")) or datetime.date.min,
                                    when(r.get("modified")) or datetime.datetime.min))
    return best.get("price_list_rate")


def fits_one(row: dict) -> bool:
    """One unit rings this row's price: a row with a *Packing Unit* counts for whole packs only (10: for 10, 20 or 30)."""
    pack = money(row.get("packing_unit"))
    return not pack or 1 % pack == 0


def dated_price(rows: list, uom: str, stock: str, factor, today: datetime.date):
    """The till pricer's rule for ONE of an item's unit on one list, from that item's rows: the newest general row in
    force today for the unit that one unit fits, else one with no unit; for a unit that is not the stock unit and has no
    row at all, the stock unit's price times the unit's conversion factor (its packing is not asked, as at the till). None
    when nothing is in force, or when the unit's rows are all by the pack: the till then has no price for one."""
    live = _in_force(rows, today)
    for match in ((uom,), ("",)):
        mine = [r for r in live if (r.get("uom") or "") in match]
        if mine:
            mine = [r for r in mine if fits_one(r)]
            return _newest(mine) if mine else None
    if uom != stock and factor:
        base = [r for r in live if (r.get("uom") or "") == stock]
        if base:
            return money(_newest(base)) * float(factor)
    return None


def moved(old: list, new: list, today: datetime.date) -> set:
    """The (item, unit) pairs whose price in force for one of the unit is not the same on two price lists (``old`` and ``new``,
    their rows): what a store that moved from one to the other must look at. A unit with no price on one of them is among
    them, since the till may take its price from somewhere else."""
    def prices(rows):
        out: dict = {}
        for r in _in_force(rows, today):
            if r.get("item_code") and fits_one(r):
                out.setdefault((r["item_code"], r.get("uom") or ""), []).append(r)
        return {pair: money(_newest(rs)) for pair, rs in out.items()}
    was, now = prices(old), prices(new)
    return {pair for pair in was.keys() | now.keys() if was.get(pair) != now.get(pair)}


def tap_unit(item: dict, factors: dict) -> str:
    """The unit a tap at the till rings, which is the one ``item_prices`` prices: the item's *Default Sales Unit of
    Measure* when the till sells in it (not weighed, not serial-numbered, in the item's own unit table), else its stock
    unit. The till's rule, as S80's ``unit_of`` reads it (a set keeps its stock unit too, and has no stock record, so
    it is never on a list)."""
    stock, sales = item.get("stock_uom") or "", (item.get("sales_uom") or "").strip()
    if not sales or int(item.get("has_serial_no") or 0) or int(item.get("custom_is_weighted_item") or 0):
        return stock
    return sales if (item["name"], sales) in factors else stock


def rung(item: dict, uom: str, factors: dict) -> bool:
    """The till's own answer prices this unit: it is the one a tap rings (a row with no unit is the stock unit's)."""
    return bool(item.get("stock_uom")) and (uom or item["stock_uom"]) == tap_unit(item, factors)


def price_of(item: dict, uom: str, till_prices: dict, rows: dict, factors: dict, today: datetime.date):
    """The price on the label: the till's own for the unit a tap rings (0 there means no price), else the dated rule on
    the item's rows, else on its template's rows (a variant priced at its template)."""
    if rung(item, uom, factors) and item["name"] in till_prices:
        rate = till_prices[item["name"]]
        return rate if rate else None
    stock = item.get("stock_uom") or ""
    factor = factors.get((item["name"], uom)) or factors.get((item.get("variant_of") or "", uom))
    for code in (item["name"], item.get("variant_of") or ""):
        if code and rows.get(code):
            got = dated_price(rows[code], uom, stock, factor, today)
            if got is not None:
                return got
    return None


def by_the_unit(item: dict, uom: str, rows: dict, today: datetime.date) -> bool:
    """The unit rings the stock unit's price times its size today (``dated_price``'s last step, on the item's rows, else on
    its template's), so the stock unit's change is its change too."""
    for code in (item["name"], item.get("variant_of") or ""):
        units = {r.get("uom") or "" for r in _in_force(rows.get(code) or [], today)}
        if units & {uom, item.get("stock_uom") or ""}:
            return uom not in units
    return False


def packs_of(pairs: set, items: dict, met: set, rows: dict, factors: dict, today: datetime.date) -> set:
    """The packs whose label the unit's change puts out of date: of each item in ``pairs`` whose stock unit changed, the
    pack a tap rings, and the packs a shelf price check has met at the store (``met``: (item, unit)), where the pack
    rings the unit's price times its size. A pack nobody has met on a shelf (a supplier's outer case) gets no label."""
    out, seen = set(), {}
    for code, uom in met:
        seen.setdefault(code, set()).add(uom)
    for code, uom in pairs:
        item = items.get(code)
        if item and (uom or item.get("stock_uom")) == item.get("stock_uom"):
            packs = ({tap_unit(item, factors)} | seen.get(code, set())) - {"", item.get("stock_uom")}
            out |= {(code, u) for u in packs if by_the_unit(item, u, rows, today)}
    return out - pairs


def sure(item: dict, uom: str, till_prices: dict, rows: dict, own: list, factors: dict, today: datetime.date,
         currency: str = "") -> bool:
    """Whether ``price_of`` is the till's price for certain. The unit a tap rings: when the till answered. Any other unit:
    when the rows give the till's own answer for the unit a tap rings (else something the app cannot read is at work: the
    default list, a list of the walk-in customer's own, another currency) and no price of the walk-in customer's own
    (``own``: those rows of the item and its template) is in force. Neither, where the price list is in another currency than
    the till's (``currency``) and the till's answer is the list's own figure: release 26.12.0 does not convert it."""
    if item["name"] not in till_prices:
        return False
    read = price_of(item, tap_unit(item, factors), {}, rows, factors, today)
    same = abs(money(read) - money(till_prices[item["name"]])) < 0.0005
    if same and read and currency and any((r.get("currency") or currency) != currency for code in (item["name"], item.get("variant_of") or "")
                                          for r in _in_force(rows.get(code) or [], today)):
        return False
    return rung(item, uom, factors) or (same and not _in_force(own, today))


def barcode_of(barcodes: dict, item: str, uom: str) -> str:
    """The item's barcode for the unit, else its barcode with no unit, else blank (as the label form reads it)."""
    mine = [b for b in barcodes.get(item, ()) if b.get("barcode")]
    for b in mine:
        if (b.get("uom") or "") == uom and uom:
            return b["barcode"]
    for b in mine:
        if not b.get("uom"):
            return b["barcode"]
    return ""


def money(value) -> float:
    try:
        return round(float(value), 6)
    except (TypeError, ValueError):
        return 0.0


def label_rows(pairs: set, items: dict, stocked: set, till_prices: dict, rows: dict, barcodes: dict, factors: dict,
               today: datetime.date, already: set = frozenset()) -> list:
    """One row an item and unit the store stocks, with a price today: quantity 1, the price, the barcode. A label the store
    already has at the same price (``already``) is left out; one row per item and unit."""
    out, seen = [], set()
    for code, uom in sorted(pairs):
        item = items.get(code)
        if not item or int(item.get("disabled") or 0) or int(item.get("has_variants") or 0) or code not in stocked:
            continue
        unit = uom or item.get("stock_uom") or ""
        if (code, unit) in seen:
            continue
        seen.add((code, unit))
        price = price_of(item, unit, till_prices, rows, factors, today)
        if price is None or money(price) <= 0 or (code, unit, money(price)) in already:
            continue
        out.append({"item": code, "description": (item.get("item_name") or code)[:DESC_MAX], "uom": unit,
                    "quantity_to_print": 1, "price": money(price), "bar_code": barcode_of(barcodes, code, unit)})
    return out


def held(last_rows: list) -> set:
    """What a store's last list holds: (item, unit, price)."""
    return {(r.get("item"), r.get("uom") or "", money(r.get("price"))) for r in last_rows if r.get("item")}


def look_again(pairs: set, shelf: dict, items: dict) -> dict:
    """The store's labels of the last days (``shelf``: (item, unit) to the price on its newest label) that none of its
    changes names: each is listed only where its price today is no longer that one."""
    named = {(c, u or (items.get(c) or {}).get("stock_uom") or "") for c, u in pairs}
    return {pair: price for pair, price in shelf.items() if pair not in named}


def new_list(store: dict, rows: list, up_to: datetime.datetime) -> dict:
    """The store's new label list: never changed after it is made, so a printed list never grows."""
    return {"format": store["format"], "warehouse": store["name"], "source": "None", FIELD: up_to.strftime(STAMP),
            PRICE_LIST: store["price_list"], ROWS: rows}
