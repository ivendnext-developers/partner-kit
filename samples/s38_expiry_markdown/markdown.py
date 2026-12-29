"""S38 — *Mark down*: the pure core (no framework, no network), shared by the service and its tests.

The shop's Desk button on the Batch list (and a lot's form) sends one signed POST per press (the Desk action extension
point, ``desk_action/1``):

    {"point": "desk_action/1", "context": {"v": 1, "action", "label", "user", "lang",
                                           "records": [{"doctype": "Batch", "name", "fields": {"name", "item", "expiry_date"}}, …],
                                           "inputs": {}, "idempotency_key"}}

``verify`` checks the signature the shop puts on every call; ``lots_of`` takes the press's lots; ``groups_of`` and
``steps_for`` read the shop's markdown steps on its item group tree (the nearest group with a step wins); ``pct_for``
picks the step a lot has reached by its days left; ``plan`` decides each lot's writes to the shop's own Item Price rows
(a lot's own price, valid until its expiry date, noted as the app's own); ``answer`` builds the reply in the extension
point's closed vocabulary. ⛔ The answer never writes anything: the service writes the prices itself, with its own API
key and its own rights, BEFORE it answers.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import json
import time
import urllib.parse
from decimal import ROUND_FLOOR, Decimal

PREFIX = "PP EXM"
DAYS, PCT = ("pp_exm_days_1", "pp_exm_days_2"), ("pp_exm_pct_1", "pp_exm_pct_2")
SKEW_S = 300             # a request stamped further than this from our clock is refused (a replay window, not a clock)
MOST_LOTS = 100          # the Desk action's own limit for a list press
# every read of a price asks for the shop's general rows alone, a lot's own among them: a price made for one customer or one
# supplier stays on the site
GENERAL = [["customer", "is", "not set"], ["supplier", "is", "not set"]]
NAMES_BYTES, LISTS_BYTES = 2000, 1000     # an `in` list's names, and its price lists, AS SENT: a site refuses an address over
                                          # 4,094 bytes


def use_prefix(prefix: str):
    """The fields and the note under another prefix: ``ivendnext_exm_days_1`` and *IVENDNEXT EXM: …* for the library's app."""
    global PREFIX, DAYS, PCT
    PREFIX = prefix
    p = prefix.lower().replace(" ", "_")
    DAYS, PCT = (f"{p}_days_1", f"{p}_days_2"), (f"{p}_pct_1", f"{p}_pct_2")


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


def lots_of(body: dict) -> list[str]:
    """The lots the press names, in its order, or ``ValueError`` — checked before anything is read or written."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    recs = ctx["records"]
    if not 1 <= len(recs) <= MOST_LOTS:
        raise ValueError("one to 100 lots a press")
    out = []
    for rec in recs:
        if not isinstance(rec, dict) or rec.get("doctype") != "Batch" or not isinstance(rec.get("name"), str) \
                or not rec["name"]:
            raise ValueError("not a lot")
        if rec["name"] not in out:
            out.append(rec["name"])
    return out


def _whole(v) -> int | None:
    """A whole number the shop typed, or None (blank, 0 counts as a value only for days)."""
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def chunks(names, most: int) -> list[list]:
    """``names`` in groups that stay under ``most`` bytes as an address carries them (a quote is three bytes there)."""
    out, size = [], 0
    for n in names:
        more = len(urllib.parse.quote_plus(json.dumps(n) + ", "))
        if not out or size + more > most:
            out.append([])
            size = 0
        out[-1].append(n)
        size += more
    return out


def steps_of(row: dict) -> list[tuple[int, float]]:
    """An item group's own steps: ``[(days before expiry, percent off)]``. A step needs both: its days and a percent above 0
    and below 100. The site keeps blank days as 0, so a first step with 0 days is a half-filled one, and no step (1.1.17:
    until then it began on the expiry date itself, and could put the last step's price up again that day). The last step
    may start on the expiry date: 0 days, or blank."""
    out = []
    for d, p, fewest in zip(DAYS, PCT, (1, 0)):
        days, pct = _whole(row.get(d)), row.get(p)
        if days is not None and days >= fewest and isinstance(pct, (int, float)) and not isinstance(pct, bool) and 0 < pct < 100:
            out.append((days, float(pct)))
    return out


def half_set(row: dict) -> bool:
    """The group's one markdown is a first one with a percent and no days: somebody set it and it is not ready. Its lots get
    none, and never the steps of the group above, which can be deeper; the press says what is missing."""
    pct = row.get(PCT[0])
    return not steps_of(row) and not _whole(row.get(DAYS[0])) and isinstance(pct, (int, float)) and not isinstance(pct, bool) and 0 < pct < 100


def groups_of(records) -> dict:
    """The shop's item groups: ``{name: (lft, rgt, steps)}``, the steps None where they are half set (``half_set``). Anything that is not a list of records with whole ``lft``
    and ``rgt`` is read as no groups (no lot is marked down)."""
    if not isinstance(records, list):
        return {}
    return {r["name"]: (r["lft"], r["rgt"], None if half_set(r) else steps_of(r)) for r in records
            if isinstance(r, dict) and isinstance(r.get("name"), str) and _whole(r.get("lft")) is not None
            and _whole(r.get("rgt")) is not None}


def steps_for(item_group: str, groups: dict) -> list[tuple[int, float]]:
    """The steps of ``item_group`` or of the nearest group above it that has any: the tree nests by lft/rgt, so the
    largest lft among the groups holding it is the nearest. None when the nearest is half set."""
    g = groups.get(item_group)
    if not g:
        return []
    above = [(lft, steps) for lft, rgt, steps in groups.values() if steps != [] and lft <= g[0] and g[1] <= rgt]
    return max(above, key=lambda a: a[0])[1] or [] if above else []


def pct_for(steps: list[tuple[int, float]], days_left: int) -> float | None:
    """The percent off for a lot with ``days_left`` before its expiry date: the step with the fewest days that the lot has
    reached (5 days 25% and 2 days 50%: 3 days left is 25%, 1 day left is 50%). None before the first step, and for a lot
    past its date."""
    if days_left < 0:
        return None
    reached = [(days, pct) for days, pct in steps if days_left <= days]
    return min(reached)[1] if reached else None


def today_at(hours: float, now: float | None = None) -> datetime.date:
    """The shop's own date, ``hours`` from UTC (blank: UTC)."""
    t = datetime.datetime.fromtimestamp(now if now is not None else time.time(), datetime.timezone.utc)
    return (t + datetime.timedelta(hours=hours or 0)).date()


def date_of(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(v) if isinstance(v, str) else None
    except ValueError:
        return None


# the framework's own number formats and their digits (``get_number_format_info``): a currency's digits are its number
# format's, never its fraction units (the yen counts 100 sen and shows none, the rial none and no units at all)
DIGITS = {"#,###.##": 2, "#.###,##": 2, "# ###.##": 2, "# ###,##": 2, "#'###.##": 2, "#, ###.##": 2, "#,##,###.##": 2,
          "#,###.###": 3, "#.###": 0, "#,###": 0, "#.########": 8}


def exponent_of(number_format) -> int:
    """A currency's digits from its number format, as the shop shows it (unknown or blank: 2, the framework's). The shop
    rounds a line to its currency precision setting, which can be fewer digits: the README says so."""
    return DIGITS.get(number_format, 2) if isinstance(number_format, str) else 2


def marked(rate, pct: float, exponent: int) -> float:
    """The item's price less ``pct`` percent, rounded DOWN to the currency's smallest unit, so the customer never pays more
    than the step promises."""
    grain = Decimal(1).scaleb(-exponent)
    v = (Decimal(str(rate)) * (Decimal(100) - Decimal(str(pct))) / Decimal(100)).quantize(grain, rounding=ROUND_FLOOR)
    return float(v)


def note_for(pct: float) -> str:
    p = int(pct) if float(pct).is_integer() else pct
    return f"{PREFIX}: {p}% off until it expires"


def own(row: dict) -> bool:
    """The app's own row: its note starts with the prefix. A price the shop typed for a lot is never the app's."""
    return isinstance(row.get("note"), str) and row["note"].startswith(PREFIX + ": ")


def _blank(v) -> bool:
    return v in (None, "")


def _key(row: dict) -> tuple:
    return row.get("uom") or "", row.get("packing_unit") or 0


def base_rows(rows: list[dict], item: str, today: datetime.date) -> dict:
    """The item's own price on the list, valid today, one for each unit it is priced in: ``{(uom, packing unit): row}``.
    The price that ONE unit takes: the latest ``valid_from`` with no *Packing Unit* above 1. A price by the pack counts
    only where the unit has no other, and then the smallest pack's.

    Never two for one unit (1.1.14): the lot's rows all start on the day of the press, and the till looks a lot's price up
    without asking its *Packing Unit*, so with two of them one piece could ring at the price by the pack.
    ``rows`` are general ones (``GENERAL``): no customer's and no supplier's price is among them."""
    best = {}
    for r in rows:
        if r.get("item_code") != item or not _blank(r.get("batch_no")) \
                or not isinstance(r.get("price_list_rate"), (int, float)):
            continue
        frm, upto = date_of(r.get("valid_from")), date_of(r.get("valid_upto"))
        if (frm and frm > today) or (upto and upto < today):
            continue
        uom, pack = _key(r)
        rank = (-pack if pack > 1 else 0, frm or datetime.date.min)
        if uom not in best or best[uom][0] < rank:
            best[uom] = (rank, r)
    return {_key(r): r for _, r in best.values()}


def due_of(lot: dict, item: dict | None, groups: dict) -> tuple[datetime.date, float, int] | None:
    """For a lot *not yet due* (APPDESKWORDS): (the day its first markdown starts, that step's percent, its days left), so
    the press can say when; None when its item group has no markdown steps or the lot has no expiry date."""
    expiry = date_of(lot.get("expiry_date"))
    steps = steps_for((item or {}).get("item_group") or "", groups)
    if not expiry or not steps:
        return None
    days, pct = max(steps)
    return expiry - datetime.timedelta(days=days), pct, days


def due_lines(waiting) -> list[str]:
    """One line per lot not yet due: ``waiting`` holds ``(lot, item name, due_of(...) or None, why)``."""
    out = []
    for lot, item, due, why in waiting:
        label = f"{lot} ({item})" if item and item != lot else lot
        if why:
            out.append(f"{label}: {why}.")
        elif due:
            day, pct, days = due
            out.append(f"{label}: due on {day_text(day.isoformat())} ({pct:g}% off at {_n(days, 'day', 'days')} left).")
        else:
            out.append(f"{label}: no markdown on its item group, or a first one with no days.")
    return out


def plan(lot: dict, item: dict | None, rows: list[dict], groups: dict, today: datetime.date, price_list: str,
         exponent: int, others: tuple = ()) -> tuple[str, list]:
    """(the lot's outcome, the writes): ``("create", body)``, ``("update", row, body)`` or ``("delete", row)``.

    Outcomes: ``marked`` (written) · ``already`` (at its step) · ``removed`` (the app's price taken off: past its date,
    no stock, or no longer in a step) · ``not_due`` · ``own_price`` (a price the shop typed: left as it is) · ``no_price``
    (the item has no price on the list) · ``not_tracked`` (gone, or its item is not one the shop prices by lot).

    ``rows`` holds the item's prices on ``price_list`` and on ``others``, the shop's other selling lists in its currency (a
    member, regional, trade or payer list). The shop prices a sale from the customer's own list only, so the lot gets its
    own price on each of them too: the same step's percent off that list's own price for the item. A list with no price
    for the item gets nothing; a lot price the shop typed on one of them leaves that list as it is."""
    name = lot.get("name")

    def on(pl):
        return [r for r in rows if (r.get("price_list") or price_list) == pl]

    main = on(price_list)
    lot_rows = [r for r in main if r.get("batch_no") == name]
    if any(not own(r) for r in lot_rows):
        return "own_price", []
    mine = [r for r in rows if r.get("batch_no") == name and own(r)]      # every list's: taken off together
    expiry = date_of(lot.get("expiry_date"))
    if not item or not expiry or item.get("name") != lot.get("item"):
        return ("removed" if mine else "not_tracked"), [("delete", r) for r in mine]
    qty = lot.get("batch_qty")
    pct = pct_for(steps_for(item.get("item_group") or "", groups), (expiry - today).days)
    if pct is None or lot.get("disabled") or (isinstance(qty, (int, float)) and qty <= 0):
        return ("removed" if mine else "not_due"), [("delete", r) for r in mine]
    base = base_rows(main, lot["item"], today)
    if not base:
        return ("removed" if mine else "no_price"), [("delete", r) for r in mine]
    upto, note = expiry.isoformat(), note_for(pct)
    prices = {k: marked(b["price_list_rate"], pct, exponent) for k, b in base.items()}
    writes = _sync(lot, [r for r in lot_rows if own(r)], base, prices, upto, note, today, price_list)
    for pl in others:
        theirs = on(pl)
        lot_pl = [r for r in theirs if r.get("batch_no") == name]
        if pl == price_list or any(not own(r) for r in lot_pl):
            continue
        # a list with a price by the pack alone: one unit rings at the store's price there (the till's own fallback), so the lot
        # takes the store's price less the step's percent, never the pack's
        base_pl = {}
        for k, b in base_rows(theirs, lot["item"], today).items():
            k, b = next(((x, y) for x, y in base.items() if k[1] > 1 >= x[1] and x[0] == k[0]), (k, b))
            base_pl[k] = b
        want = {k: marked(b["price_list_rate"], pct, exponent) for k, b in base_pl.items()}
        writes += _sync(lot, lot_pl, base_pl, want, upto, note, today, pl)
    marked_now = any(w[0] in ("create", "update") for w in writes)
    return ("marked" if marked_now else "already"), writes


def _sync(lot: dict, mine: list[dict], base: dict, prices: dict, upto: str, note: str, today: datetime.date,
          price_list: str) -> list:
    """The writes that leave the app's rows for ``lot`` on one list at ``prices``: ``{(uom, packing unit): price}``."""
    writes, by_key = [], {}
    for r in mine:
        if _key(r) in by_key or _key(r) not in prices:     # a second row for one unit, or a unit no longer priced: off
            writes.append(("delete", r))
        else:
            by_key[_key(r)] = r
    for k, price in sorted(prices.items()):
        want = {"price_list_rate": price, "valid_upto": upto, "note": note}
        r = by_key.get(k)
        if r is None:
            writes.append(("create", dict(want, item_code=lot["item"], price_list=price_list, uom=k[0],
                                          packing_unit=k[1], batch_no=lot["name"], valid_from=today.isoformat())))
            continue
        # release 26.12.0's price lookup takes a lot's row before the item's own, whichever is newer; an earlier one took the
        # newest valid_from first, so a lot's row older than the item's own is moved to today with the new price
        older = (date_of(r.get("valid_from")) or datetime.date.min) < (date_of(base[k].get("valid_from")) or datetime.date.min)
        if older or any(r.get(f) != v for f, v in want.items()):
            writes.append(("update", r, dict(want, valid_from=today.isoformat(), modified=r.get("modified"))))
    return writes


def _fit(text: str, most: int = 280) -> str:
    """The extension point's limit on a message's body (280): cut, never refused."""
    return text if len(text) <= most else text[: most - 1] + "…"


def _n(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


WORDS = [("marked", "Marked down {}.", "lot", "lots"), ("already", "{} already marked down before this press.", "lot", "lots"),
         ("removed", "Took the markdown off {}.", "lot", "lots"), ("not_due", "{} not yet due.", "lot", "lots"),
         ("past", "{} past its expiry date: take it off the shelf.", "lot", "lots"),
         ("no_steps", "{} whose item group has no markdown, or a first one with no days: ask whoever sets your prices.", "lot", "lots"),
         ("idle", "{} disabled or with no stock: nothing to mark down.", "lot", "lots"),
         ("own_price", "{} with a price of the shop's own, left as it is.", "lot", "lots"),
         ("no_price", "{} whose item has no price on the list.", "lot", "lots"),
         ("not_tracked", "{} not found.", "lot", "lots"), ("changed", "{} changed meanwhile: press again.", "lot", "lots"),
         ("refused", "{} the shop would not save.", "lot", "lots")]


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def day_text(v) -> str:
    """A date as every reader of every date format reads it: 31 Dec 2026."""
    d = date_of(v)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}" if d else ""


def was_price(item_code: str, rows: list[dict], price_list: str, today: datetime.date, unit, stock_uom: str | None = None):
    """The item's own price on ``price_list`` in the unit ``shown_price`` names (None: the stock unit): what the lot rang
    at before its markdown, so the answer reads *old → new*. None when there is none."""
    base = base_rows([r for r in rows if (r.get("price_list") or price_list) == price_list], item_code, today)
    for (uom, packing), r in base.items():
        if (unit is None and uom == stock_uom and not packing) or (unit is not None and uom == unit):
            return r.get("price_list_rate")
    return None


def shown_price(name: str, rows: list[dict], writes: list, price_list: str, stock_uom: str | None = None):
    """``(rate, valid_upto, unit)``: the lot's own price on ``price_list`` once ``writes`` have landed, in the item's stock
    unit where it has one (``unit`` None), else in its first unit (``unit`` names it), so the press can say what the lot
    now rings at; None when it has none."""
    def on_list(r):
        return (r.get("price_list") or price_list) == price_list
    final = [dict(r) for r in rows if r.get("batch_no") == name and on_list(r) and own(r)]
    for w in writes:
        if w[0] == "create":
            if on_list(w[1]):
                final.append(dict(w[1]))
        elif w[0] == "update":
            for r in final:
                if r.get("name") == w[1].get("name"):
                    r.update(w[2])
        else:
            final = [r for r in final if r.get("name") != w[1].get("name")]
    if not final:
        return None
    final.sort(key=lambda r: (r.get("uom") != stock_uom, bool(r.get("packing_unit")), str(r.get("uom") or "")))
    row = final[0]
    unit = None if row.get("uom") == stock_uom and not row.get("packing_unit") else row.get("uom")
    return row.get("price_list_rate"), row.get("valid_upto"), unit


def price_lines(shown, currency: str, exponent: int) -> list[str]:
    """One line per lot the press left marked down: its name, its item and the price it now rings at, until when."""
    out = []
    for row in shown:
        lot, item, rate, upto, unit = row[:5]
        was = row[5] if len(row) > 5 else None
        since = day_text(row[6]) if len(row) > 6 else ""   # a lot this press found marked down already: since when
        if not isinstance(rate, (int, float)) or isinstance(rate, bool):
            continue
        label = f"{lot} ({item})" if item and item != lot else lot
        until = day_text(upto)
        money = f"{currency} {rate:,.{exponent}f}".strip()
        if isinstance(was, (int, float)) and not isinstance(was, bool) and was != rate:
            money = f"{currency} {was:,.{exponent}f} → {rate:,.{exponent}f}".strip()
        per = f" per {unit}" if unit else ""
        out.append(f"{label}: {money}{per}" + (f" since {since}" if since else "") +
                   (f"{',' if since else ''} until {until}." if until else "."))
    return out


def _more(n: int) -> str:
    return f"And {n} more: press Mark down on one lot to read its price."


def answer(outcomes: dict, done: int, total: int, swept: int = 0, shown=(), currency: str = "", exponent: int = 2,
           waiting=()) -> dict:
    """The reply once the press's writes are made: a count per outcome, the lots left for another press, the expired
    markdowns removed, and each marked-down lot's own price now (as many as fit; ``shown`` holds ``(lot, item name,
    rate, valid_upto, unit)``). ``refresh`` reloads the list or the lot."""
    parts = [w.format(_n(outcomes[k], one, many)) for k, w, one, many in WORDS if outcomes.get(k)]
    if done < total:
        parts.insert(0, f"Did {done} of {total} lots. Press Mark down again for the rest." if done else
                     "Some prices are written, not all. Press Mark down again to finish.")     # one lot, many price lists
    if swept:
        parts.append(f"Removed {_n(swept, 'expired markdown', 'expired markdowns')}.")
    lines = price_lines(shown, currency, exponent) + due_lines(waiting)   # the prices first: they are what the press did
    for i, line in enumerate(lines):          # whole lines only: what does not fit is counted, never cut mid-price
        rest = len(lines) - i - 1
        more = " " + _more(rest) if rest else ""
        if len(" ".join(parts + [line])) + len(more) > 280:
            parts.append(_more(len(lines) - i))
            break
        parts.append(line)
    # one price wherever the lot is stocked; the lot's own form names the stores, said last so the prices fit first
    # (KITAPPSOWED3, the walk of 14 Dec: "at every store", but which?)
    where = "A lot's Stock Levels, on its form, show every store that has it."
    if outcomes.get("marked") and len(" ".join(parts + [where])) <= 280:
        parts.append(where)
    warn = done < total or outcomes.get("changed") or outcomes.get("refused") or outcomes.get("no_price") or outcomes.get("no_steps")
    return {"refresh": True, "message": {"title": "Mark down", "body": _fit(" ".join(parts) or "Nothing to do."),
                                         "level": "warning" if warn else "success"}}
