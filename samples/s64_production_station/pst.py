"""S64 — *Production station*: the pure core (no framework, no network), shared by the service and its tests.

A processing room's station screen opens by a signed link. A worker taps their name, a category and a price point; the
service makes the tag (the engine's own barcode with the price inside, in this week's colour) and counts it. *Cart full*
posts the cart into stock at no value and moves it to a store. A Desk button, *Work out*, writes who tagged how much and
what each colour week sold. This file holds what needs no shop:

    verify / records_of / message     the signed Desk presses (``desk_action/1``) and their answers
    sign / link_of / code_of          a station's link: the site, the station record and its number, signed
    colour_of / weeks_between         the colour of a day from the rotation (the lead's one-day colour wins on its day)
    price_points / price_of           a category's price points, and the one a tap names (never the page's own figure)
    read_back                         whether the engine read a tag's barcode back as its item and its price
    cart_lines / receipt / transfer   a cart's stock entries: lines by item at no value, the receipt, then the move
    worker_rows / colour_rows         the production report's rows

and, from 0.2.0, a fresh counter's (a station whose *Fresh counter* names one of its settings' counters):

    counters / counter_of / crew      a counter's items, store, main store and the names its staff tap
    recipe_kind / outputs_of          an item's default recipe: one it makes, or a carcass broken into cuts
    made_lines / manufacture          a batch made from the recipe, drawn from and put into the counter's store
    waste                             a Material Issue whose Stock Entry Type is the waste reason the retailer named
    cut_amounts / repack / cut_by_recipe   a carcass broken into cuts: on v15 a Repack with each cut's rate worked
                                      out here; on v16 a Manufacture from the carcass recipe, the engine splitting it
    plan_of / day_lines / need_of     the day's plan from four same weekdays' sales, what was made and wasted, and the
                                      requisition's quantities from the main store

The signing helpers (``verify``, ``records_of``, ``message``, ``num``, ``sign``, ``link_of``, ``code_of``) are S59's
(``samples/s59_kitchen_screen/ksc.py``); a defect here is a defect there.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import math
import time
import urllib.parse

PREFIX = "PP PST"
SKEW_S = 300                 # a press stamped further than this from our clock is refused (a replay window)
SIG_LEN = 22                 # 22 base64url characters: 132 bits of the HMAC
DAYS_MAX = 92                # a production report covers at most this many days (one press reads them)
PRICE_MAX = 99999.99         # the largest price point a tag carries
TAG_MM = ((20, 150, 50), (10, 100, 30))   # (least, most, blank) millimetres: the tag's width, then its height
NAME_MAX = 140
FIELD_COLOUR = "pp_pst_tag_colour"     # the field on Item the manifest adds (its lower-case prefix)
FIELD_CART = "pp_pst_cart"             # the field on Stock Entry the manifest adds
FIELD_STATION = "pp_pst_station"       # a fresh counter's entries: the station that posted them (0.2.0)
FIELD_REQ = "pp_pst_req"               # and the tap that posted them, so a tap sent again posts once
QTY_MAX = 99999.0                      # the most one tap makes, wastes or cuts
WEEKS = 4                              # the plan reads this many same weekdays back
BACK = 8                               # and looks for them among this many: one on which the store sold nothing at all is passed over
DEPTH = 6                              # recipes nested deeper than this are refused (the restaurant sample's)


def use_prefix(prefix: str):
    """The record types under another prefix: *IVENDNEXT PST Station* for the library's app."""
    global PREFIX, FIELD_COLOUR, FIELD_CART, FIELD_STATION, FIELD_REQ
    PREFIX = prefix
    low = prefix.lower().replace(" ", "_")
    FIELD_COLOUR, FIELD_CART = f"{low}_tag_colour", f"{low}_cart"
    FIELD_STATION, FIELD_REQ = f"{low}_station", f"{low}_req"


def dt(name: str) -> str:
    """The app's own record type: ``dt("Station")`` is *PP PST Station*."""
    return f"{PREFIX} {name}"


def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the press is the shop's, else why not. The signature is base64 HMAC-SHA256 of
    ``<timestamp>.<raw body>`` with the subscription's secret (the installer handed it back once)."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit()) or len(ts) > 12 or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig.encode()):
        return "the signature does not match"
    return ""


def records_of(body: dict, doctype: str, most: int = 50) -> list[str]:
    """The records a press names (one from the form, up to ``most`` ticked in the list), or ``ValueError``."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    recs = ctx["records"]
    if not recs or len(recs) > most:
        raise ValueError(f"between 1 and {most} records a press")
    names = []
    for rec in recs:
        if not isinstance(rec, dict) or rec.get("doctype") != doctype or not isinstance(rec.get("name"), str) \
                or not rec["name"] or len(rec["name"]) > NAME_MAX:
            raise ValueError("not a " + doctype)
        names.append(rec["name"])
    return list(dict.fromkeys(names))


def message(body: str, level: str = "success", refresh: bool = True, title: str = "Production station") -> dict:
    body = " ".join(str(body).split())
    out = {"message": {"title": title, "body": body if len(body) <= 280 else body[:279].rstrip() + "…",
                       "level": level}}
    if refresh:                         # Desk takes "refresh" only as true: a false one refuses the whole answer
        out["refresh"] = True
    return out


def num(v) -> int:
    try:
        return int(float(v or 0))
    except (TypeError, ValueError):
        return 0


def money(v) -> float | None:
    """A price to the cent, or None when it is not one a tag can carry (blank, below a cent, too large)."""
    if isinstance(v, bool):
        return None
    try:
        p = round(float(v), 2)
    except (TypeError, ValueError):
        return None
    return p if 0.01 <= p <= PRICE_MAX else None


def text(v, most: int = NAME_MAX) -> str:
    return v.strip()[:most] if isinstance(v, str) else ""


# ── the station's link ───────────────────────────────────────────────────────────────────────────────────────────────

def sign(secret: bytes, site: str, record: str, number: int) -> str:
    mac = hmac.new(secret, f"pst1|{site}|{record}|{number}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).decode()[:SIG_LEN]


def link_of(page: str, site: str, record: str, number: int, secret: bytes) -> str:
    """The station's link: the page, the retailer's site, the station record and its number with their signature, after
    ``#`` (never sent to a server in the address, never in a log, never in another site's referrer)."""
    token = f"{record}.{number}.{sign(secret, site, record, number)}"
    return f"{page.rstrip('/')}/#s={urllib.parse.quote(site, safe='')}&t={urllib.parse.quote(token, safe='')}"


def code_of(site: str, token, secrets: list[bytes]) -> tuple[str, int] | None:
    """(the station record, its number) a link names, when its signature is the retailer's (the current secret or the
    one before): else None, and nothing is read."""
    if not isinstance(token, str) or len(token) > 200:
        return None
    parts = token.rsplit(".", 2)
    if len(parts) != 3 or not parts[0] or not (parts[1].isascii() and parts[1].isdigit()) or len(parts[2]) != SIG_LEN:
        return None
    try:
        record, number, sig = parts[0], int(parts[1]), parts[2]
        if number < 1:
            return None
        return (record, number) if any(hmac.compare_digest(sign(s, site, record, number), sig) for s in secrets) else None
    except ValueError:                  # a digit int() refuses, a character UTF-8 refuses: not the retailer's link
        return None


def made_for(station: dict) -> str:
    """What a link was made for: the station's settings. A link stops working when the station moves to other settings."""
    return hashlib.sha256((station.get("settings") or "").encode()).hexdigest()[:32]


# ── the settings: colours, workers, price points, places ─────────────────────────────────────────────────────────────

def _rows(settings: dict, table: str) -> list[dict]:
    rows = [r for r in settings.get(table) or [] if isinstance(r, dict)]
    return sorted(rows, key=lambda r: r.get("idx") if isinstance(r.get("idx"), int) else 0)


def day_of(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(text(v)[:10])
    except ValueError:
        return None


def colours(settings: dict) -> list[str]:
    """The rotation's colours, in the lead's order, each once."""
    return list(dict.fromkeys(c for c in (text(r.get("colour"), 40) for r in _rows(settings, "colours")) if c))


def colour_of(settings: dict, day: datetime.date) -> tuple[str, datetime.date] | None:
    """(the colour of ``day``, the first day of that colour's week), or None when the rotation is not set. The colours
    turn each week from *First colour week starts*: colours[(whole weeks since then) mod n]. The lead's *Colour for one
    day* wins on its *On* date alone, and its week starts that day."""
    one, on = text(settings.get("day_colour"), 40), day_of(settings.get("day_colour_on"))
    if one and on == day:
        return one, day
    cs, first = colours(settings), day_of(settings.get("first_week"))
    if not cs or first is None:
        return None
    weeks = (day - first).days // 7
    return cs[weeks % len(cs)], first + datetime.timedelta(days=7 * weeks)


def weeks_between(settings: dict, frm: datetime.date, to: datetime.date) -> list[tuple[str, datetime.date]]:
    """Every colour week of the rotation that overlaps ``frm``..``to``, oldest first, and the lead's one-day colour when
    its day is in the range: [(colour, first day)]."""
    out = []
    cs, first = colours(settings), day_of(settings.get("first_week"))
    if cs and first is not None:
        start = first + datetime.timedelta(days=7 * ((frm - first).days // 7))
        while start <= to:
            out.append((cs[((start - first).days // 7) % len(cs)], start))
            start += datetime.timedelta(days=7)
    one, on = text(settings.get("day_colour"), 40), day_of(settings.get("day_colour_on"))
    if one and on is not None and frm <= on <= to and (one, on) not in out:
        out.append((one, on))
    return sorted(out, key=lambda w: (w[1], w[0]))


def sold_window(week_start: datetime.date, n_colours: int, today: datetime.date) -> tuple[datetime.date, datetime.date]:
    """The days a colour week's pieces are counted as sold: from its first day until the colour's next turn (first day +
    7 x the number of colours - 1), or today, whichever is earlier."""
    end = week_start + datetime.timedelta(days=7 * max(n_colours, 1) - 1)
    return week_start, min(end, today)


def workers(settings: dict) -> list[str]:
    """The active workers' names, in the lead's order, each once."""
    names = (text(r.get("worker_name"), 80) for r in _rows(settings, "workers") if num(r.get("active")))
    return list(dict.fromkeys(n for n in names if n))


def price_points(settings: dict) -> dict:
    """{category: [prices]} in the lead's order: each category once, each of its prices once, to the cent."""
    out: dict = {}
    for r in _rows(settings, "price_points"):
        cat, p = text(r.get("category")), money(r.get("price"))
        if cat and p is not None:
            prices = out.setdefault(cat, [])
            if p not in prices:
                prices.append(p)
    return out


def price_of(points: dict, category, sent) -> float | None:
    """The settings' own price point a tap names, or None. The page's figure only picks one: the price written on the
    tag is the settings'."""
    p = money(sent)
    if p is None or not isinstance(category, str) or category not in points:
        return None
    return next((q for q in points[category] if abs(q - p) < 0.005), None)


def places(settings: dict) -> list[dict]:
    """The places a cart can go: [{"warehouse", "label"}], each warehouse once."""
    out, seen = [], set()
    for r in _rows(settings, "places"):
        wh = text(r.get("warehouse"))
        if wh and wh not in seen:
            seen.add(wh)
            out.append({"warehouse": wh, "label": text(r.get("label"), 60) or wh})
    return out


def tag_size(settings: dict) -> dict:
    out = {}
    for key, field, (lo, hi, blank) in (("width_mm", "tag_width_mm", TAG_MM[0]), ("height_mm", "tag_height_mm", TAG_MM[1])):
        n = num(settings.get(field))
        out[key] = blank if not n else max(lo, min(hi, n))
    return out


# ── a tag ────────────────────────────────────────────────────────────────────────────────────────────────────────────

def item_for(rows: list, colour: str) -> dict | None:
    """The category's item whose *Tag colour* is ``colour`` (rows of Item with ``name``, the tag colour field,
    ``custom_barcode_mask`` and ``barcode``, one row per barcode): the first by item code, with all its barcodes."""
    found: dict = {}
    for r in rows:
        if not isinstance(r, dict) or not isinstance(r.get("name"), str) or not r["name"] \
                or text(r.get(FIELD_COLOUR), 40).lower() != colour.lower():
            continue
        it = found.setdefault(r["name"], {"name": r["name"], "mask": text(r.get("custom_barcode_mask")), "barcodes": []})
        bar = text(r.get("barcode"))
        if bar and bar not in it["barcodes"]:
            it["barcodes"].append(bar)
    return found[min(found)] if found else None


def read_back(resolved, item: dict, price: float) -> bool:
    """Whether the engine's barcode reader read a tag's barcode as its item and its price to the cent: what the till
    will charge. A site whose labels carry a price their scan does not read back (before the engine's label fix of
    12 October 2026) answers another price, and the tag is refused."""
    if not isinstance(resolved, dict) or not resolved.get("barcode_masked") or resolved.get("error"):
        return False
    code, bar = text(resolved.get("item_code")), text(resolved.get("item_barcode"))
    same = (code and code == item["name"]) or (bar and bar in item["barcodes"])
    try:
        got = round(float(resolved.get("scanned_price") or 0), 2)
    except (TypeError, ValueError):
        return False
    return bool(same) and abs(got - price) < 0.005


# ── a cart ───────────────────────────────────────────────────────────────────────────────────────────────────────────

def cart_lines(tags: list) -> list[tuple[str, int]]:
    """[(item, quantity)] of a cart's tags, one line per item, by item code: a voided tag is never received."""
    out: dict = {}
    for t in tags:
        if not isinstance(t, dict) or num(t.get("void")) or not isinstance(t.get("item"), str) or not t["item"]:
            continue
        q = num(t.get("quantity"))
        if q > 0:
            out[t["item"]] = out.get(t["item"], 0) + q
    return sorted(out.items())


def receipt(company: str, room: str, cart: str, lines: list, uoms: dict) -> dict:
    """The cart's Material Receipt into the processing room, at no value, naming the cart; submitted as it is made."""
    return {"stock_entry_type": "Material Receipt", "purpose": "Material Receipt", "company": company,
            "to_warehouse": room, FIELD_CART: cart, "docstatus": 1, "remarks": f"Production cart {cart}",
            "items": [{"item_code": i, "qty": q, "uom": uoms[i], "stock_uom": uoms[i], "conversion_factor": 1,
                       "t_warehouse": room, "basic_rate": 0, "allow_zero_valuation_rate": 1} for i, q in lines]}


def transfer(company: str, room: str, to: str, cart: str, lines: list, uoms: dict) -> dict:
    """The same lines moved from the processing room to the place chosen, naming the cart; submitted as it is made."""
    return {"stock_entry_type": "Material Transfer", "purpose": "Material Transfer", "company": company,
            "from_warehouse": room, "to_warehouse": to, FIELD_CART: cart, "docstatus": 1,
            "remarks": f"Production cart {cart}",
            "items": [{"item_code": i, "qty": q, "uom": uoms[i], "stock_uom": uoms[i], "conversion_factor": 1,
                       "s_warehouse": room, "t_warehouse": to, "allow_zero_valuation_rate": 1} for i, q in lines]}


def finished(cart: dict) -> bool:
    """A cart is done when it was sent, or received and kept where it was received (its *Open for* cleared). It never
    reads today's settings, so a room changed later never moves a kept cart."""
    state = cart.get("state")
    return state == "Sent" or (state == "Received" and not cart.get("open_for"))


def req_of(v) -> str | None:
    """A tap's own request id (the page makes one per tap and sends the same one again after a lost answer), or None."""
    return v if isinstance(v, str) and 8 <= len(v) <= 40 and all(c.isalnum() or c == "-" for c in v) else None


# ── the production report ────────────────────────────────────────────────────────────────────────────────────────────

def worker_rows(groups: list) -> list[dict]:
    """One row per day, station and worker: pieces (the non-void tags' quantity), hours (the clock hours in which the
    worker tagged) and pieces per hour. ``groups`` are rows of (tagged_on, station, worker, hour, pieces)."""
    acc: dict = {}
    for g in groups:
        if not isinstance(g, dict):
            continue
        key = (text(g.get("tagged_on"))[:10], text(g.get("station")), text(g.get("worker"), 80))
        if not all(key) or num(g.get("pieces")) <= 0:
            continue
        a = acc.setdefault(key, {"pieces": 0, "hours": set()})
        a["pieces"] += num(g.get("pieces"))
        a["hours"].add(num(g.get("hour")))
    rows = []
    for (day, station, worker), a in sorted(acc.items()):
        hours = len(a["hours"])
        rows.append({"day": day, "station": station, "worker": worker, "pieces": a["pieces"], "hours": hours,
                     "per_hour": round(a["pieces"] / hours, 1) if hours else 0.0})
    return rows


def colour_rows(weeks: list, tagged: dict, sold: dict) -> list[dict]:
    """One row per colour week: tagged (non-void pieces of that week), sold (that colour's units the till sold in the
    week's window) and sell-through (sold ÷ tagged, as a percent to one place; blank when nothing was tagged)."""
    rows = []
    for colour, start in weeks:
        key = (colour, start.isoformat())
        t, s = tagged.get(key, 0), sold.get(key, 0.0)
        rows.append({"colour": colour, "week_start": start.isoformat(), "tagged": t, "sold": round(s, 3),
                     "sell_through": round(100.0 * s / t, 1) if t > 0 else None})
    return rows


def day_text(d: datetime.date, fmt: str = "") -> str:
    """A date as the site writes dates (System Settings' Date Format, such as mm-dd-yyyy); a format without a yyyy, an
    mm and a dd (blank), as yyyy-mm-dd."""
    f = fmt if fmt and all(k in fmt for k in ("yyyy", "mm", "dd")) else "yyyy-mm-dd"
    return f.replace("yyyy", f"{d.year:04d}").replace("mm", f"{d.month:02d}").replace("dd", f"{d.day:02d}")


def summary_of(rows: list, crows: list, frm: datetime.date, to: datetime.date, fmt: str = "") -> str:
    pieces = sum(r["pieces"] for r in rows)
    people = len({r["worker"] for r in rows})
    s = (f"{day_text(frm, fmt)} to {day_text(to, fmt)}: {pieces} piece{'' if pieces == 1 else 's'} tagged by {people} "
         f"worker{'' if people == 1 else 's'}.")
    if crows:
        tagged, sold = sum(r["tagged"] for r in crows), sum(r["sold"] for r in crows)
        s += f" Colour weeks: {tagged} tagged, {sold:g} sold."
    return s


# ── a fresh counter (0.2.0): the bakery, the deli, the butchery ──────────────────────────────────────────────────────

def amount(v) -> float | None:
    """A quantity a tap names (a count or a weight, to three places), or None when it is not one (blank, nothing,
    below a thousandth, too large)."""
    if isinstance(v, bool):
        return None
    try:
        q = round(float(v), 3)
    except (TypeError, ValueError):
        return None
    return q if 0.001 <= q <= QTY_MAX else None


def counters(settings: dict) -> dict:
    """{counter: {"item_group", "warehouse", "main_store", "crew", "orders"}} from the settings' *Fresh counters* rows, each
    counter once (the first row of a name wins). ``crew``: the names its staff tap (blank: the settings' workers)."""
    out: dict = {}
    for r in _rows(settings, "counters"):
        name, group, wh = text(r.get("counter"), 80), text(r.get("item_group")), text(r.get("warehouse"))
        if name and group and wh and name not in out:
            crew = [n for n in (text(x, 80) for x in str(r.get("crew") or "").splitlines()) if n]
            out[name] = {"item_group": group, "warehouse": wh, "main_store": text(r.get("main_store")),
                         "crew": list(dict.fromkeys(crew)), "orders": bool(num(r.get("shows_orders")))}
    return out


def counter_of(settings: dict, station: dict) -> dict | None:
    """The counter a station works at, or None for a tagging station (its *Fresh counter* blank) or a counter the
    settings no longer name."""
    name = text(station.get("counter"), 80)
    if not name:
        return None
    c = counters(settings).get(name)
    return dict(c, name=name) if c else None


def crew(settings: dict, counter: dict) -> list[str]:
    return counter["crew"] or workers(settings)


def _table(bom: dict) -> list:
    """A recipe's other outputs: v16's *Secondary items*, else v15's *Scrap items*."""
    rows = bom.get("secondary_items")
    if rows is None:
        rows = bom.get("scrap_items")
    return [r for r in rows or [] if isinstance(r, dict) and text(r.get("item_code"))]


def recipe_kind(bom: dict | None) -> str:
    """``"make"`` for a recipe the counter makes (ingredients into one item), ``"cut"`` for a carcass broken into cuts
    (one input and at least one other output), ``""`` for none the station can use (not submitted, not active)."""
    if not isinstance(bom, dict) or num(bom.get("docstatus")) != 1 or not num(bom.get("is_active")) \
            or amount(bom.get("quantity")) is None:
        return ""
    parts = [r for r in bom.get("items") or [] if isinstance(r, dict) and text(r.get("item_code"))]
    if not parts:
        return ""
    return "cut" if len(parts) == 1 and _table(bom) else "make"


def v16(bom: dict) -> bool:
    """Whether the site's recipes carry co-products with their cost share (v16): then a breakdown is the engine's own
    Manufacture from the recipe; on v15 it is a Repack whose cut rates this app works out."""
    return "secondary_items" in bom


def outputs_of(bom: dict) -> list[dict]:
    """A carcass recipe's cuts, the recipe's own item first: [{"item", "row", "type", "valuation", "share"}] (v16's
    secondary row, its kind, how the recipe values it and its cost share; blank for the main cut and on v15). Each item
    once."""
    out = [{"item": text(bom.get("item")), "row": "", "type": "", "valuation": "", "share": 0.0, "manual_rate": 0.0}]
    for r in _table(bom):
        new = v16(bom)
        out.append({"item": text(r.get("item_code")), "row": text(r.get("name")) if new else "",
                    "type": text(r.get("secondary_item_type"), 40) if new else "",
                    "valuation": text(r.get("valuation_type"), 40) if new else "",
                    "share": float(r.get("cost_allocation_per") or 0) if new else 0.0,
                    "manual_rate": (float(r.get("base_cost") or r.get("cost") or 0) / float(r.get("stock_qty") or 1))
                    if new and float(r.get("stock_qty") or 0) > 0 else 0.0})
    seen, kept = set(), []
    for o in out:
        if o["item"] and o["item"] not in seen:
            seen.add(o["item"])
            kept.append(o)
    return kept


def carcass_of(bom: dict) -> str:
    return text(((bom.get("items") or [{}])[0] or {}).get("item_code"))


def made_lines(bom: dict, made: float, items: dict | None = None, boms: dict | None = None) -> list[tuple[str, float, str]]:
    """[(ingredient, quantity in its stock unit, its stock unit)] for ``made`` of the recipe's item: each row's stock
    quantity times made / the recipe's quantity (the engine's own sum when it checks a batch against its recipe). An ingredient that
    is not stocked (``items``, as ``parts_of`` takes them) is opened through its own recipe, or left out where it has none, as the
    requisition does: the engine refuses an entry that names one, and its own Manufacture leaves it out too."""
    per = made / float(bom["quantity"])
    out: dict = {}
    for r in bom.get("items") or []:
        code = text(r.get("item_code"))
        q = float(r.get("stock_qty") or r.get("qty") or 0) * per
        if not code or q <= 0:
            continue
        meta = (items or {}).get(code)
        if meta and not num(meta.get("is_stock_item")):
            sub = dict(items, **{code: dict(meta, default_bom=text(r.get("bom_no")) or meta.get("default_bom"))})
            rows = [(p, n, text((items.get(p) or {}).get("stock_uom"))) for p, n in parts_of(code, q, sub, boms or {}).items()]
        else:
            rows = [(code, q, text(r.get("stock_uom")) or text(r.get("uom")))]
        for c, n, u in rows:
            have = out.get(c)
            out[c] = (have[0] + n if have else n, have[1] if have else u)
    return [(c, round(q, 6), u) for c, (q, u) in out.items()]


def batch_of(good: float, loss_pc) -> tuple[float, float]:
    """(the batch the engine checks, the process loss) for ``good`` units made by a recipe whose *Process Loss %* is
    ``loss_pc``: the engine's own flow draws for the batch and puts the batch less the loss into stock, and refuses a
    batch unless its quantity is exactly the good units plus the loss, each at three places (so the batch is nudged by a
    thousandth when a float sum misses by one)."""
    p = float(loss_pc or 0)
    if not 0 < p < 100:
        return good, 0.0
    batch = round(good / (1 - p / 100), 3)
    for step in (0, 0.001, -0.001, 0.002, -0.002):
        b = round(batch + step, 3)
        loss = round(b - good, 3)
        if loss > 0 and round(good, 3) + loss == b:
            return b, loss
    return batch, round(batch - good, 3)


def _entry(kind: str, company: str, station: str, req: str, remarks: str, items: list, **more) -> dict:
    return dict({"stock_entry_type": kind, "purpose": kind, "company": company, FIELD_STATION: station,
                 FIELD_REQ: req, "remarks": remarks, "items": items}, **more)


def _line(item: str, qty: float, uom: str, **more) -> dict:
    return dict({"item_code": item, "qty": qty, "uom": uom, "stock_uom": uom, "conversion_factor": 1}, **more)


def manufacture(company: str, wh: str, station: str, req: str, worker: str, bom: dict, made: float, uom: str,
                items: dict | None = None, boms: dict | None = None) -> dict:
    """A batch made at the counter: the engine's own Manufacture from the item's default recipe, the ingredients drawn
    from the counter's store and the batch put into it, submitted as it is made. No rate is set: the engine values the
    batch at its ingredients' stock value (``get_basic_rate_for_manufactured_item``). A recipe with a *Process Loss %*
    draws for the batch that makes ``made`` good units, as the engine's own flow does (``batch_of``)."""
    batch, loss = batch_of(made, bom.get("process_loss_percentage"))
    lines = [_line(c, q, u, s_warehouse=wh) for c, q, u in made_lines(bom, batch, items, boms)]
    lines.append(_line(text(bom.get("item")), made, uom, t_warehouse=wh, is_finished_item=1, bom_no=bom["name"]))
    more = {"process_loss_qty": loss} if loss else {}
    return _entry("Manufacture", company, station, req, f"Production station {station}: {worker}", lines,
                  bom_no=bom["name"], fg_completed_qty=batch, from_bom=1, use_multi_level_bom=0, docstatus=1,
                  from_warehouse=wh, to_warehouse=wh, **more)


def waste(company: str, wh: str, station: str, req: str, worker: str, item: str, qty: float, uom: str,
          reason: str) -> dict:
    """What a counter threw away: a Material Issue from its store whose type is the waste reason the retailer named
    (a Stock Entry Type whose purpose is Material Issue), submitted as it is made; the engine values it."""
    e = _entry("Material Issue", company, station, req, f"Production station {station}: {worker}, {reason}",
               [_line(item, qty, uom, s_warehouse=wh)], docstatus=1, from_warehouse=wh)
    e["stock_entry_type"] = reason
    return e


def cut_amounts(cost: float, cuts: list) -> dict:
    """{cut: its share of ``cost``, to the cent} for ``cuts`` [(item, weight, selling price)]: each cut's share of
    weight x price, rounded so the shares add up to ``cost`` exactly (the cent left over goes to the largest share). A
    cut with no price (bone and trim) has no value. When no cut has a price (the chain prices its cuts on another
    list), the cost is split by weight instead: the carcass's cost never leaves stock unvalued."""
    basis = {i: w * p for i, w, p in cuts if w > 0 and p and p > 0} or {i: w for i, w, _ in cuts if w > 0}
    total = sum(basis.values())
    out = {i: 0.0 for i, w, _ in cuts if w > 0}
    if total <= 0:
        return out
    cents = round(cost * 100)
    shares = {i: int(round(cents * b / total)) for i, b in basis.items()}
    left = cents - sum(shares.values())
    if left:
        big = max(shares, key=lambda i: (basis[i], i))
        shares[big] += left
    for i, c in shares.items():
        out[i] = c / 100
    return out


def repack(company: str, wh: str, station: str, req: str, worker: str, carcass: tuple, cuts: list,
           amounts: dict) -> dict:
    """v15: a carcass broken into cuts as a Repack (the carcass out of the counter's store, each cut into it), each cut
    with *Set Basic Rate Manually* at its share of the carcass's cost (``cut_amounts``); a cut of no value is allowed a
    zero rate. ``carcass``: (item, weight, unit); ``cuts``: [(item, weight, unit)]. Made as a draft: the service reads
    the carcass's cost off it, works the rates out and submits it."""
    items = [_line(carcass[0], carcass[1], carcass[2], s_warehouse=wh)]
    for item, w, uom in cuts:
        items.append(_line(item, w, uom, t_warehouse=wh, **_rate(amounts.get(item, 0.0), w)))
    return _entry("Repack", company, station, req, f"Production station {station}: {worker}, carcass broken into cuts",
                  items, docstatus=0, from_warehouse=wh, to_warehouse=wh)


def _rate(a: float, w: float) -> dict:
    """A cut's row: its share ``a`` of the cost set by hand (v15 computes no Basic Amount for a row set by hand, so it is
    sent too, and the entry's totals read right), or no value, allowed."""
    if a > 0 and w > 0:
        return {"set_basic_rate_manually": 1, "basic_rate": a / w, "basic_amount": a, "amount": a,
                "allow_zero_valuation_rate": 0}
    # a cut of no value is set by hand too, at 0: the engine refuses a Repack with several outputs unless every one is
    return {"set_basic_rate_manually": 1, "basic_rate": 0, "basic_amount": 0, "amount": 0, "allow_zero_valuation_rate": 1}


def with_rates(doc: dict, amounts: dict) -> list:
    """A draft Repack's rows with each cut's rate set from ``amounts`` (its share of the cost the engine read)."""
    rows = []
    for r in doc.get("items") or []:
        r = dict(r)
        if r.get("t_warehouse") and not r.get("s_warehouse"):
            r.update(_rate(amounts.get(r.get("item_code"), 0.0), float(r.get("qty") or 0)))
        rows.append(r)
    return rows


def cut_by_recipe(company: str, wh: str, station: str, req: str, worker: str, bom: dict, used: float,
                  weights: dict, uoms: dict) -> dict:
    """v16: a carcass broken into cuts as the engine's own Manufacture from the carcass recipe: the carcass out, the
    recipe's item as the finished good and each other cut on its recipe row with the row's own valuation type, so the
    engine splits the cost by each row's cost share and sets no rate here; a cut whose share is nothing is allowed a
    zero rate. A recipe with a process loss gets the batch size the engine checks against
    (the finished good plus the loss)."""
    outs = outputs_of(bom)
    main = outs[0]["item"]
    fg = weights[main]
    batch, loss = batch_of(fg, bom.get("process_loss_percentage"))
    items = [_line(carcass_of(bom), used, uoms[carcass_of(bom)], s_warehouse=wh)]
    items.append(_line(main, fg, uoms[main], t_warehouse=wh, is_finished_item=1, bom_no=bom["name"]))
    for o in outs[1:]:
        w = weights.get(o["item"], 0.0)
        if w > 0:
            more = {"valuation_type": o["valuation"]} if o["valuation"] else {}
            if o["valuation"] == "Manual":                 # the recipe's own rate for this cut, as the engine sets it
                more.update(set_basic_rate_manually=1, basic_rate=o["manual_rate"])
            elif o["share"] <= 0 and o["valuation"] in ("", "% of Component Cost"):
                more["allow_zero_valuation_rate"] = 1      # bone and trim: no share of the cost, so no value
            items.append(_line(o["item"], w, uoms[o["item"]], t_warehouse=wh, secondary_item_type=o["type"],
                               bom_secondary_item=o["row"], **more))
    more = {"process_loss_qty": loss} if loss else {}
    return _entry("Manufacture", company, station, req,
                  f"Production station {station}: {worker}, carcass broken into cuts", items, bom_no=bom["name"],
                  fg_completed_qty=batch, from_bom=1, use_multi_level_bom=0, docstatus=1, from_warehouse=wh,
                  to_warehouse=wh, **more)


# ── the day: the plan, what was made and wasted, the requisition ──

def same_weekdays(day: datetime.date, today: datetime.date) -> list[datetime.date]:
    """The last ``BACK`` same weekdays before ``day`` that are over (before ``today`` too), newest first."""
    skip = max(0, (day - today).days // 7)       # a day planned a week ahead: today is its weekday, and still selling
    return [day - datetime.timedelta(days=7 * (k + skip)) for k in range(1, BACK + 1)]


def open_days(days: list, sold_on: set) -> tuple[list, list]:
    """(the days the plan reads, the shut ones it passed over) of ``days``, newest first: the last ``WEEKS`` on which goods left the
    store (``sold_on``). A store new enough to have fewer is planned from those it has."""
    read = [d for d in days if d in sold_on][:WEEKS]
    return read, [d for d in days if read and d > read[-1] and d not in sold_on]


STILL_HERE = ("Order", "FulFillment", "Quotation")  # a till line's own transaction_mode while its goods are still in the store:
# ordered, or paid for and to be handed over later, or only quoted. The hand-over is a till sale of its own, its lines in
# mode Delivery. S45's rule (samples/s45_restaurant_back_office/backoffice.py, ``handed_over`` and ``unreturned``)


def plan_of(sold: dict, days: int = WEEKS) -> dict:
    """{item: what to make}: the average of the units of the ``days`` weekdays read (``sold``: their sum by item; a day the store was
    open and sold none counts as 0), to one place; nothing for an item of which no more left than came back."""
    return {i: round(q / days, 1) for i, q in sorted(sold.items()) if q > 0}


def done_of(rows: list, counter_wh: str) -> tuple[dict, dict]:
    """({item: made}, {item: wasted}) from the day's stock-entry rows the counter's stations posted (rows of
    ``purpose``, ``item``, ``qty``, ``s``, ``t``): what went into the counter's store from a Manufacture or a Repack
    (cuts included), and what left it in a Material Issue."""
    made, wasted = {}, {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        item, q = text(r.get("item")), float(r.get("qty") or 0)
        if not item or q <= 0:
            continue
        if r.get("purpose") in ("Manufacture", "Repack") and r.get("t") == counter_wh and not r.get("s"):
            made[item] = made.get(item, 0.0) + q
        elif r.get("purpose") == "Material Issue" and r.get("s") == counter_wh:
            wasted[item] = wasted.get(item, 0.0) + q
    return made, wasted


def day_lines(plan: dict, made: dict, wasted: dict, ordered: dict | None = None) -> list[dict]:
    """The day's lines, by item: planned, made, wasted (an item made or wasted with no plan is a line too). ``ordered`` (0.7.0, a counter
    that shows its orders): what customers ordered for the day, beside the plan and never in it; an item only ordered is a line too."""
    items = sorted(set(plan) | set(made) | set(wasted) | set(ordered or {}))
    return [{"item": i, "planned": plan.get(i, 0.0), "made": round(made.get(i, 0.0), 3), "wasted": round(wasted.get(i, 0.0), 3),
             **({} if ordered is None else {"ordered": round(ordered.get(i, 0.0), 3)})} for i in items]


def short_of(lines: list) -> dict:
    """{item: still to make}: planned less made, where that is more than nothing."""
    out = {}
    for r in lines:
        left = float(r.get("planned") or 0) - float(r.get("made") or 0)
        if text(r.get("item")) and left > 0:
            out[r["item"]] = round(left, 3)
    return out


class RecipeError(Exception):
    """A recipe the app cannot read: a loop, or recipes nested deeper than ``DEPTH``."""


def parts_of(item: str, qty: float, items: dict, boms: dict, depth: int = 0, seen: tuple = ()) -> dict:
    """{stock item: quantity in its stock unit} to make ``qty`` of ``item`` from its default recipe: a stocked part as
    it is, a part that is not stocked opened through its own recipe (one with none is left out). The restaurant
    sample's ``parts_of`` (``samples/s45_restaurant_back_office/backoffice.py``), opening the made item itself (it is
    stocked); a defect here is a defect there. ``items[code]``: {"is_stock_item", "default_bom"}; ``boms[name]``:
    {"quantity", "items": [{"item_code", "stock_qty", "bom_no"}]}."""
    bom_name = (items.get(item) or {}).get("default_bom")
    if not bom_name:
        return {}
    if bom_name in seen or depth >= DEPTH:
        raise RecipeError(f"{item}'s recipe {bom_name} goes round in a loop or deeper than {DEPTH} recipes")
    bom = boms.get(bom_name)
    if not bom or not amount(bom.get("quantity")):
        return {}
    out: dict = {}
    qty = batch_of(qty, bom.get("process_loss_percentage"))[0]     # a recipe with a loss draws for more
    for row in bom.get("items") or []:
        part = text(row.get("item_code"))
        per = float(row.get("stock_qty") or row.get("qty") or 0) / float(bom["quantity"])
        if not part or per <= 0:
            continue
        need = qty * per
        meta = items.get(part) or {}
        if num(meta.get("is_stock_item")):
            got = {part: need}
        else:
            sub = dict(items, **{part: dict(meta, default_bom=text(row.get("bom_no")) or meta.get("default_bom"))})
            got = parts_of(part, need, sub, boms, depth + 1, seen + (bom_name,))
        for k, v in got.items():
            out[k] = out.get(k, 0.0) + v
    return out


def need_of(short: dict, items: dict, boms: dict, on_hand: dict, whole: frozenset = frozenset()) -> dict:
    """{part: quantity to ask the main store for}: the parts of what is still to make, less what the counter's store
    holds, to three places, rounded up to a whole one for a part whose unit is counted whole (``whole``: the items
    whose stock unit has *Must be Whole Number*); nothing for a part the counter already has enough of."""
    want: dict = {}
    for item, q in short.items():
        for part, n in parts_of(item, q, items, boms).items():
            want[part] = want.get(part, 0.0) + n
    out = {}
    for part, n in sorted(want.items()):
        left = round(n - max(float(on_hand.get(part) or 0), 0.0), 3)
        if left > 0:
            out[part] = float(math.ceil(left - 1e-9)) if part in whole else left
    return out


def requisition(company: str, main: str, wh: str, needed_by: str, day_name: str, need: dict, uoms: dict) -> dict:
    """The requisition from the main store: a Material Request (Material Transfer) of ``need`` into the counter's
    store, needed by ``needed_by``, submitted as it is made, naming the production day in its title."""
    return {"material_request_type": "Material Transfer", "company": company, "schedule_date": needed_by,
            "set_from_warehouse": main, "set_warehouse": wh,
            "title": f"Production day {day_name}"[:140], "docstatus": 1,
            "items": [{"item_code": i, "qty": q, "uom": uoms[i], "stock_uom": uoms[i], "conversion_factor": 1,
                       "schedule_date": needed_by, "warehouse": wh, "from_warehouse": main} for i, q in need.items()]}
