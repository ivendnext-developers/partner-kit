"""S40 — *Expiry and recall*: the pure core (no framework, no network), shared by the service and its tests.

Seven doors call one service, each signed with its own subscription's secret:

    desk_action/1   Block these batches   on a Recall Notice   {"records": [{"doctype", "name", "fields": {…, "lots": [{"batch"}]}}]}
    desk_action/1   Move to quarantine    on a Recall Notice   the same shape
    desk_action/1   Prepare the disposal  on a Recall Notice   the same shape  } one door, ``dispose``: the
    desk_action/1   Make stock entry      on a Disposal Record {"records": [{"doctype", "name", "fields": {"name"}}]}  } record type says which
    desk_action/1   Refresh               on an Expiry Worklist {"records": [{"doctype", "name", "fields": {"store", "window_days"}}]}
    doccheck/1      a Purchase Receipt's submit                 {"doctype", "event", "name", "user", "fields": {…, "items": […]}}
    doccheck/1      a Stock Entry's submit                      the same shape
    doccheck/1      a Stock Reconciliation's submit             the same shape

``verify`` checks the shop's signature; the ``*_of`` readers take a call apart and refuse a malformed one before anything is
read; ``block_outcome``, ``stock_by_store``, ``customers`` and ``clocks`` decide a recall; ``worklist`` builds the
worklist; ``judge_receipt`` and ``judge_disposal`` answer the two checks. ⛔ Nothing here writes: the service writes the
app's own records and a lot's ``disabled`` itself, with its own key, BEFORE it answers a press; a check's answer writes
nothing but the one field the subscription lets it fill.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import time

from words import say

PREFIX, P = "PP RCL", "pp_rcl"
SKEW_S = 300               # a request stamped further than this from our clock is refused (a replay window)
MOST_LOTS = 100            # lots on one notice that one press handles
TEXT_MAX = 140             # a check's reason, a filled value
BODY_MAX = 280             # a press's answer, as Desk shows it
SALES = ("POS Invoice", "Sales Invoice", "Delivery Note")   # the documents that hand a lot to a customer
CLASSES = ("Class I", "Class II", "Class III")
DEPTHS = ("Consumer", "Retail", "Wholesale")
WITNESS = ("Items with a listed schedule", "Every disposal", "No disposal")
NO_WITNESS = "No disposal"            # the rule until a chain chooses one
DEFAULT_SCHEDULE_FIELD = "pp_rxc_schedules"    # Pharmacy counter's table of schedules on Item


def use_prefix(prefix: str):
    """The app's names under another prefix: ``IVENDNEXT RCL Recall Notice`` and ``ivendnext_rcl_pack_expiry`` for the
    library's app. The schedule field is the shop's setting, not ours, so it does not move."""
    global PREFIX, P
    PREFIX, P = prefix, prefix.lower().replace(" ", "_")


def f(name: str) -> str:
    """A field this app adds to one of the shop's own record types: ``pp_rcl_pack_expiry``."""
    return f"{P}_{name}"


def t(name: str) -> str:
    """One of the app's own record types: ``PP RCL Recall Notice``."""
    return f"{PREFIX} {name}"


def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the request is the shop's, else why not: base64 HMAC-SHA256 of ``<timestamp>.<raw body>`` with the
    subscription's secret."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit()) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig.encode()):
        return "the signature does not match"
    return ""


# ── reading a call ────────────────────────────────────────────────────────────────────────────────────────────────


def press_of(body: dict, record_type: str) -> tuple[str, dict, str]:
    """(the record's name, its sent fields, the pressing user) of a press on ONE record of ``record_type``, else
    ``ValueError``."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    if len(ctx["records"]) != 1:
        raise ValueError("one record a press")
    rec = ctx["records"][0]
    if not isinstance(rec, dict) or rec.get("doctype") != record_type or not isinstance(rec.get("name"), str) \
            or not rec["name"]:
        raise ValueError(f"not a {record_type}")
    fields = rec.get("fields") if isinstance(rec.get("fields"), dict) else {}
    return rec["name"], fields, ctx.get("user") if isinstance(ctx.get("user"), str) else ""


def record_type_of(body) -> str:
    """The record type a press names (its first record's), ``""`` when it names none: one service answers two buttons."""
    recs = (body.get("context") or {}).get("records") if isinstance(body, dict) and isinstance(body.get("context"), dict) \
        else None
    rec = recs[0] if isinstance(recs, list) and recs else None
    return rec.get("doctype") or "" if isinstance(rec, dict) and isinstance(rec.get("doctype"), str) else ""


def lots_of(fields: dict) -> list[str]:
    """The notice's lots, in its order, once each; ``ValueError`` when there are none or too many."""
    out = []
    for row in fields.get("lots") if isinstance(fields.get("lots"), list) else []:
        b = row.get("batch") if isinstance(row, dict) else None
        if isinstance(b, str) and b.strip() and b.strip() not in out:
            out.append(b.strip())
    if not 1 <= len(out) <= MOST_LOTS:
        raise ValueError("one to 100 lots on a notice")
    return out


def check_of(body: dict, record_type: str) -> dict:
    """The context of a document check on ``record_type``, else ``ValueError``."""
    if not isinstance(body, dict) or body.get("point") != "doccheck/1":
        raise ValueError("not a doccheck/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or ctx.get("doctype") != record_type \
            or not isinstance(ctx.get("fields"), dict):
        raise ValueError(f"not a {record_type} check")
    return ctx


# ── small readers ─────────────────────────────────────────────────────────────────────────────────────────────────


def date_of(v) -> datetime.date | None:
    """A date from ``YYYY-MM-DD`` (a datetime's date part too), else None."""
    if not isinstance(v, str) or len(v) < 10:
        return None
    try:
        return datetime.date.fromisoformat(v[:10])
    except ValueError:
        return None


def whole(v) -> int | None:
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def qty_of(v) -> float:
    """A quantity as sent: thousandths of a unit (2 units arrive as 2000)."""
    return v / 1000 if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


def lines(text) -> list[str]:
    """A settings list, one value per line."""
    return [x.strip() for x in text.splitlines() if x.strip()] if isinstance(text, str) else []


def today_at(hours, now: float | None = None) -> datetime.date:
    t0 = datetime.datetime.fromtimestamp(now if now is not None else time.time(), datetime.timezone.utc)
    return (t0 + datetime.timedelta(hours=hours if isinstance(hours, (int, float)) else 0)).date()


def now_at(hours, now: float | None = None) -> datetime.datetime:
    """The shop's wall clock, as the shop writes a Datetime (no zone)."""
    t0 = datetime.datetime.fromtimestamp(now if now is not None else time.time(), datetime.timezone.utc)
    return (t0 + datetime.timedelta(hours=hours if isinstance(hours, (int, float)) else 0)).replace(tzinfo=None,
                                                                                                       microsecond=0)


def stamp(d: datetime.datetime) -> str:
    return d.strftime("%Y-%m-%d %H:%M:%S")


def fit(text: str, most: int = TEXT_MAX) -> str:
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


# ── a recall ──────────────────────────────────────────────────────────────────────────────────────────────────────


def block_outcome(lot: dict | None, item: dict | None = None) -> str:
    """What *Block these batches* does to one lot: ``block`` (write ``disabled`` 1) · ``already`` (disabled before) ·
    ``no_expiry`` (left as it is: a lot of an item with *Has Expiry Date* and no expiry date is never saved, because the
    shop would write a guessed date into it, or refuse the save) · ``not_found``. A lot of an item that does not track
    expiry is blocked whatever its expiry field holds: the shop writes nothing into it."""
    if not isinstance(lot, dict) or not lot.get("name"):
        return "not_found"
    if lot.get("disabled"):
        return "already"
    if not date_of(lot.get("expiry_date")) and (item is None or item.get("has_expiry_date")):
        return "no_expiry"
    return "block"


OUTCOME_WORDS = {"block": "blocked", "already": "already blocked", "not_found": "not found",
                 "no_expiry": "not blocked: no expiry date (enter the pack's, then press again)",
                 "refused": "not blocked: the shop refused the change", "changed": "not blocked: changed meanwhile, press again"}


def clocks(recall_class: str, received_on, settings: dict) -> tuple[str | None, str | None, str | None]:
    """(start by, complete by, depth) for a class from the settings' clock: hours to start and days to complete from
    when the notice was received. None where the settings give none."""
    n = {"Class I": 1, "Class II": 2, "Class III": 3}.get(recall_class)
    rec = None
    if isinstance(received_on, str) and len(received_on) >= 10:
        try:
            rec = datetime.datetime.fromisoformat(received_on[:19])
        except ValueError:
            rec = None
    if not n or rec is None:
        return None, None, None
    hours, days = whole(settings.get(f"class_{n}_start_hours")), whole(settings.get(f"class_{n}_days"))
    depth = settings.get(f"class_{n}_depth") if settings.get(f"class_{n}_depth") in DEPTHS else None
    start = stamp(rec + datetime.timedelta(hours=hours)) if hours and hours > 0 else None
    done = stamp(rec + datetime.timedelta(days=days)) if days and days > 0 else None
    return start, done, depth


def follow_clock(notice: dict, now: tuple, by_class: list) -> dict:
    """What a press writes of the class's clock onto the notice: *Start by*, *Complete by* and *Depth* (``now``, as
    ``clocks`` gives them), each one while it is blank or still what the app wrote, so a corrected class or received time
    changes it; one a person typed stays. The notice keeps what the app wrote in ``worked_out``, between bars (an empty
    place: a person's own). A notice pressed before the app kept that is the app's when both its dates are one class's clock
    (``by_class``: every class's, from the notice's received time)."""
    have = [str(notice.get("start_by") or "")[:19], str(notice.get("complete_by") or "")[:19], notice.get("depth") or ""]
    if notice.get("worked_out"):
        wrote = (notice["worked_out"].split("|") + ["", "", ""])[:3]
    else:
        wrote = next(([a or "", b or "", d or ""] for a, b, d in by_class
                      if (a or b) and [a or "", b or ""] == have[:2]), ["", "", ""])
    out, mine = {}, []
    for key, old, app, new in zip(("start_by", "complete_by", "depth"), have, wrote, now):
        if old and old != app:
            mine.append("")
            continue
        mine.append(new or "")
        if (new or "") != old:
            out[key] = new or None
    return dict(out, worked_out="|".join(mine))     # a site still on an earlier version ignores a field it lacks


def quarantines(settings: dict) -> set:
    """The shop's quarantine stores, one per line (a chain keeps one per store)."""
    return set(lines(settings.get("quarantine_stores")))


HANDED, OPEN, HELD = "Delivery", "open day", "held"


def read_as(entries: list[dict], tills: dict, no_stock: set) -> list[dict]:
    """The lot ledger's rows, each marked (``state``) with what it says of the packs. Most rows are a move of the stock
    (no mark). The others are documents that name a lot and move nothing themselves:

    - the till's hand-over of an order or of a sale paid earlier (mode *Delivery*): left out, since the delivery note
      made with it carries the same packs;
    - ``OPEN``: a till sale whose day is still open. The customer has the packs, and the day's close books them;
    - ``HELD``: a till sale already posted, or a sales invoice that moves no stock (``no_stock``: their names). It belongs
      to a sale with something still to collect. The packs are in the store (or their delivery note counts them), and the
      shop refuses to move as many as these rows hold.

    ``tills``: a POS sale's name to its ``transaction_mode`` and ``consolidated_invoice``."""
    out = []
    for r in entries:
        kind, name = r.get("voucher_type"), r.get("voucher_no")
        doc = tills.get(name) or {}
        if kind == "POS Invoice" and doc.get("transaction_mode") == HANDED:
            continue
        state = (HELD if doc.get("consolidated_invoice") else OPEN) if kind == "POS Invoice" else \
            HELD if kind == "Sales Invoice" and name in no_stock else None
        out.append(dict(r, state=state))
    return out


def _sums(entries: list[dict], lots: list[str], state: str | None, only=lambda q: True) -> dict:
    """``{(store, lot): quantity}`` of the rows in one ``state``."""
    out = {}
    for r in entries:
        q = r.get("qty")
        if r.get("state") == state and r.get("batch_no") in lots and isinstance(r.get("warehouse"), str) \
                and isinstance(q, (int, float)) and not isinstance(q, bool) and only(q):
            k = (r["warehouse"], r["batch_no"])
            out[k] = round(out.get(k, 0.0) + q, 6)
    return out


def stock_by_store(entries: list[dict], lots: list[str]) -> dict:
    """``{(store, lot): quantity}`` on hand by the lot ledger's rows (``read_as``; one per bundle entry: ``voucher_type``,
    ``warehouse``, ``batch_no``, ``qty``; an outward entry's quantity is negative): the rows that move stock. Only stores
    that still hold some are kept."""
    return {k: v for k, v in _sums(entries, lots, None).items() if v > 1e-9}


def held(entries: list[dict], lots: list[str]) -> dict:
    """``{(store, lot): quantity}`` on hand that the shop lets nobody move: a sale with something still to collect holds
    them. Its refund gives them back (a positive row), so the two cancel out."""
    stock = stock_by_store(entries, lots)
    return {k: min(-q, stock[k]) for k, q in _sums(entries, lots, HELD).items() if q < -1e-9 and k in stock}


def movable(entries: list[dict], lots: list[str], q_stores: set) -> dict:
    """``{(store, lot): quantity}`` a quarantine transfer may take from each selling store: the ledger's stock less what
    a sale still to be collected holds (``held``), and less what a till sale whose day is still open has handed over (its
    own bundle books no stock until the day's sales are merged, and the merge then takes it from the store: moving it too
    would leave the merge short; a till return that day is not counted: it is not on the ledger either). Quarantine
    stores and nothing left are dropped."""
    out = stock_by_store(entries, lots)
    for less in (_sums(entries, lots, OPEN, lambda q: q < 0), {k: -q for k, q in held(entries, lots).items()}):
        for k, q in less.items():
            if k in out:
                out[k] += q
    return {k: round(q, 6) for k, q in out.items() if q > 1e-9 and k[0] not in q_stores}


def by_store(sums: dict) -> dict:
    """``{store: quantity}`` of ``{(store, lot): quantity}``."""
    out = {}
    for (s, _), q in sums.items():
        out[s] = round(out.get(s, 0.0) + q, 6)
    return out


def brought_back(entries: list[dict], lots: list[str]) -> dict:
    """``{(store, lot): quantity}`` given back at a till whose day is still open: in the store, and not on the ledger until
    the day's close, so a transfer cannot take it yet."""
    return _sums(entries, lots, OPEN, lambda q: q > 0)


def quarantine_for(store: str, chosen: str | None, houses: dict, q_stores: set) -> str | None:
    """Where one store's recalled stock goes: the quarantine store named on its progress record, else its company's one
    quarantine store, else, of several, the one under the store's own parent warehouse (a chain keeps one per store).
    ``houses``: store → ``company``, ``parent_warehouse``. None: the person names it on the progress record."""
    if chosen and chosen in q_stores:
        return chosen
    me = houses.get(store) or {}
    same = sorted(q for q in q_stores if (houses.get(q) or {}).get("company") and
                  (houses.get(q) or {}).get("company") == me.get("company"))
    if len(same) > 1 and me.get("parent_warehouse"):
        same = [q for q in same if (houses.get(q) or {}).get("parent_warehouse") == me["parent_warehouse"]]
    return same[0] if len(same) == 1 else None


def customers(entries: list[dict], docs: dict, lots: list[str]) -> list[dict]:
    """The customers a recalled lot reached: one row per sales document and lot, its quantity handed over (a return
    shows as a negative quantity). ``docs`` maps ``(type, name)`` to the document's ``customer``, ``customer_name`` and
    ``posting_date``. A till sale is listed under its POS sale until its day closes, then under the day's merged
    invoice: the shop moves the sale's lot record onto the merged invoice, so one sale is never listed twice (measured
    on our test bench), and an order's hand-over under its delivery note alone (``read_as``). A sale still to be collected
    is not listed: nobody has those packs. A document the service could not read is listed with no customer, never dropped."""
    agg = {}
    for r in entries if isinstance(entries, list) else []:
        if not isinstance(r, dict) or r.get("batch_no") not in lots or r.get("voucher_type") not in SALES \
                or r.get("state") == HELD:
            continue
        q = r.get("qty")
        if not isinstance(q, (int, float)) or isinstance(q, bool) or not isinstance(r.get("voucher_no"), str):
            continue
        key = (r["voucher_type"], r["voucher_no"], r["batch_no"])
        row = agg.setdefault(key, {"qty": 0.0, "store": r.get("warehouse") or ""})
        row["qty"] -= q            # an outward entry is negative: handed over is positive
    out = []
    for (vt, vn, lot), row in sorted(agg.items()):
        if abs(row["qty"]) < 1e-9:
            continue
        doc = docs.get((vt, vn)) if isinstance(docs.get((vt, vn)), dict) else {}
        out.append({"customer": doc.get("customer") or "", "customer_name": fit(str(doc.get("customer_name") or ""), 140),
                    "document_type": vt, "document": vn, "posting_date": doc.get("posting_date") or None,
                    "batch": lot, "qty": round(row["qty"], 6), "store": row["store"]})
    return out


# ── the worklist ──────────────────────────────────────────────────────────────────────────────────────────────────


ACTIONS = ("", "To check", "Marked down", "Returned to supplier", "Moved to quarantine")


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


# the read of the lots' prices asks for the retailer's general rows alone: a price made for one customer or one supplier stays on
# the site, and is not the lot's own price
GENERAL = [["customer", "is", "not set"], ["supplier", "is", "not set"]]


def lot_prices(rows: list[dict], today: datetime.date, home: str | None = None, currency: str | None = None,
               units_: dict | None = None) -> dict:
    """lot → its own selling price valid ``today`` (an Item Price naming the lot: ``batch_no``, ``price_list``,
    ``price_list_rate``, ``currency``, ``uom``, ``packing_unit``, ``valid_from``, ``valid_upto``): the one on ``home``,
    the shop's default selling list, else the lowest of the lists in ``currency`` (the home list's; any, when the shop's
    default is unknown). Of one list's several, the one the till charges for one stock unit (``units_``: lot → its item's
    stock unit): the newest *Valid From*, then a row that names the unit before one that names none. A lot priced only in
    another unit, or only by the pack, shows that price with its unit (``per``).
    Whoever wrote it (a markdown app, or a person on the item's prices), a lot with a price of its own is marked down.
    ``rows`` hold no price made for one customer or one supplier: the read leaves those out (``GENERAL``)."""
    out, best = {}, {}
    for r in rows if isinstance(rows, list) else []:
        rate, lot = r.get("price_list_rate") if isinstance(r, dict) else None, (r or {}).get("batch_no")
        if not lot or not isinstance(rate, (int, float)) or isinstance(rate, bool):
            continue
        if currency and r.get("currency") != currency:
            continue
        frm, upto = date_of(r.get("valid_from")), date_of(r.get("valid_upto"))
        if (frm and frm > today) or (upto and upto < today):
            continue
        uom, stock_uom, pack = r.get("uom") or "", (units_ or {}).get(lot), r.get("packing_unit") or 0
        other = (uom not in ("", stock_uom), pack > 1)          # not a price of one stock unit: shown only when there is none
        rank = (*other, uom if other[0] else "", -frm.toordinal() if frm else 0, not uom, rate)
        have = best.setdefault(lot, {}).get(r.get("price_list"))
        if have is None or rank < have[0]:
            best[lot][r.get("price_list")] = (rank, dict(r, per=(uom or stock_uom) if any(other) else None))
    for lot, lists in best.items():
        out[lot] = min(lists.values(), key=lambda x: (x[1].get("price_list") != home if home else False, x[0][:2],
                                                      x[1]["price_list_rate"]))[1]
    return out


def price_words(row: dict | None) -> str:
    """*KES 680.00 until 23 Dec* (the worklist's *Lot's price*), *KES 680.00 per Box until 23 Dec* where it is not the
    stock unit's; blank for a lot with no price of its own."""
    if not row:
        return ""
    rate = row["price_list_rate"]
    money = f"{row.get('currency') or ''} {rate:,.{2 if round(rate, 2) == rate else 3}f}".strip() + (say(" per {unit}", unit=row["per"]) if row.get("per") else "")
    upto = date_of(row.get("valid_upto"))
    return fit(money + (say(" until {date}", date=day_of(upto)) if upto else ""), 140)   # no year: fits the grid


def action_for(kept, priced: bool) -> str:
    """A row's *Action*: *Marked down* while the lot has a price of its own (unless the person chose a return or
    quarantine), and never *Marked down* while it has none; else what the person chose, or *To check*."""
    if priced and kept in (None, "", "To check", "Marked down"):
        return "Marked down"
    if not priced and kept == "Marked down":
        return "To check"
    return kept or "To check"


def day_of(d: datetime.date) -> str:
    """*23 Dec*."""
    return f"{d.day} {say(MONTHS[d.month - 1])}"


def when_words(left: int, exp: datetime.date | None = None) -> str:
    """The worklist's *When*, with the day it expires (KITAPPSOWED3, the walk of 14 Dec: today's and past lots looked like
    any other row; the pharmacy walk PH-AF2B asked for the date on the row)."""
    on = day_of(exp) if exp else ""
    if left < 0:
        return say("Past its date ({date})", date=on) if on else say("Past its date")
    words = say("Today") if left == 0 else say("Tomorrow") if left == 1 else say("In {n} days", n=left)
    return say("{when}, {date}", when=words, date=on) if on else words      # always the day: a worklist read yesterday still reads true


def refreshed_words(rows: list[dict], where: str) -> str:
    """What *Refresh* answers (KITAPPSOWED3: it said nothing): the count, and how many are past or due today."""
    past = sum(1 for x in rows if x.get("days_left", 0) < 0)
    due = sum(1 for x in rows if x.get("days_left") == 0)
    n = len(rows)
    words = say("Refreshed: 1 lot near expiry{where}" if n == 1 else "Refreshed: {n} lots near expiry{where}", n=n, where=where)
    extra = ([say("1 past its date" if past == 1 else "{n} past their date", n=past)] if past else []) + ([say("{n} due today", n=due)] if due else [])
    return fit(say(", ").join([words, *extra]) + ".", 280)


def worklist(stock: list[dict], batches: dict, items: dict, store: str | None, window: int, today: datetime.date,
             kept: dict, prices: dict | None = None) -> tuple[list[dict], list[dict]]:
    """(near-expiry rows, no-expiry rows). ``stock``: the shop's lot read (``batch_no``, ``warehouse``, ``qty``; it
    already leaves out disabled lots); ``batches``: lot → its ``item``, ``expiry_date``, ``disabled``, ``batch_qty``;
    ``items``: item → ``has_expiry_date``; ``kept``: ``(lot, store)`` → the action the pharmacist chose, kept across
    refreshes; ``prices``: lot → its own selling price row (``lot_prices``), shown and read as *Marked down*. A near-expiry
    row is a lot with stock in the store whose expiry is within ``window`` days (a lot past its date is listed too, with
    negative days left). A no-expiry row is a lot of an item with *Has Expiry Date* and no
    expiry date, disabled or not (the setup script's sweep disables them)."""
    near = []
    for r in stock if isinstance(stock, list) else []:
        if not isinstance(r, dict) or (store and r.get("warehouse") != store):
            continue
        b = batches.get(r.get("batch_no")) or {}
        exp = date_of(b.get("expiry_date"))
        q = r.get("qty")
        if exp is None or not isinstance(q, (int, float)) or q <= 0:
            continue
        left = (exp - today).days
        if left > window:
            continue
        near.append({"batch": r["batch_no"], "item": b.get("item") or "", "item_name": fit(str(b.get("item_name") or b.get("item") or ""), 140),
                     "store": r.get("warehouse") or "",
                     "qty": q, "expiry_date": exp.isoformat(), "days_left": left, "when": when_words(left, exp),
                     "price": price_words((prices or {}).get(r["batch_no"])),
                     "action": action_for(kept.get((r["batch_no"], r.get("warehouse") or "")),
                                          r["batch_no"] in (prices or {}))})
    near.sort(key=lambda x: (x["days_left"], x["store"], x["batch"]))
    gaps = []
    for name, b in sorted(batches.items()):
        if date_of(b.get("expiry_date")) or not (items.get(b.get("item")) or {}).get("has_expiry_date"):
            continue
        gaps.append({"batch": name, "item": b.get("item") or "", "qty": b.get("batch_qty") or 0,
                     "disabled": 1 if b.get("disabled") else 0})
    return near, gaps


def lots_on(line: dict, bundle_lots: dict) -> dict:
    """A document line's lots and the quantity of each, in the STOCK unit: its bundle's entries (``bundle_lots``:
    bundle → {lot: quantity, never signed}), and its own ``batch_no`` with the line's stock quantity (``transfer_qty`` on
    a stock entry, ``stock_qty`` on a receipt; ``qty`` × ``conversion_factor`` otherwise). Empty when it names no lot."""
    out = {}
    for lot, q in (bundle_lots.get(line.get("serial_and_batch_bundle")) or {}).items():
        out[lot] = out.get(lot, 0.0) + abs(q)
    b = line.get("batch_no")
    if isinstance(b, str) and b and b not in out:
        out[b] = stock_qty_of(line)
    return out


def stock_qty_of(line: dict) -> float:
    for k in ("transfer_qty", "stock_qty"):
        if isinstance(line.get(k), (int, float)) and not isinstance(line.get(k), bool):
            return qty_of(line[k])
    cf = line.get("conversion_factor")
    return qty_of(line.get("qty")) * (cf if isinstance(cf, (int, float)) and not isinstance(cf, bool) and cf > 0 else 1)


# ── receiving ─────────────────────────────────────────────────────────────────────────────────────────────────────


def judge_receipt(fields: dict, items: dict, batches: dict, bundle_lots: dict, settings: dict,
                  today: datetime.date) -> list[str]:
    """The receipt's problems, in line order, the missing supplier's note last, as short sentences (empty: it may submit). ``items``: item → its
    ``has_expiry_date`` and the app's two Item fields; ``batches``: lot → ``expiry_date``; ``bundle_lots``: bundle →
    {its lot: quantity}. The lot's own expiry is the one judged; a *Pack expiry* typed on the line must match it, and
    one left blank asks for nothing (the Handheld has no such box, and the lot holds its date). A Letter of
    Undertaking is its days on the line: the fewest days left the letter accepts. Days left are counted from the later
    of the shop's ``today`` and the posting date, so a backdated receipt never lets an expired or short-dated lot in.
    The ERP's receipt is judged the same; only its answer differs (``receipt_answer``)."""
    out = []
    posting = date_of(fields.get("posting_date"))
    since = max(today, posting) if posting else today
    note = []                                              # last, so the check's title and the reason shown agree
    if settings.get("supplier_note_required") and not str(fields.get("supplier_delivery_note") or "").strip():
        note.append(say("Type the supplier's invoice number in Supplier Delivery Note."))
    if fields.get("is_return"):
        return note
    floor = whole(settings.get("min_shelf_days")) or 0
    for i, line in enumerate(fields.get("items") if isinstance(fields.get("items"), list) else [], 1):
        if not isinstance(line, dict):
            continue
        if isinstance(line.get("qty"), (int, float)) and line["qty"] <= 0 and line.get("rejected_qty"):
            continue                                       # every unit rejected: nothing of the lot is received
        code = line.get("item_code")
        item = items.get(code)
        if not isinstance(item, dict):
            out.append(say("Row {i}: the app could not read item {code}.", i=i, code=code))
            continue
        if not item.get("has_expiry_date"):
            continue
        lots = lots_on(line, bundle_lots)
        if not lots:
            out.append(say("Row {i}: name the lot of {code} in Batch No.", i=i, code=code))
            continue
        pack = date_of(line.get(f("pack_expiry")))
        for lot in lots:
            b = batches.get(lot)
            exp = date_of((b or {}).get("expiry_date"))
            if exp is None:
                out.append(say("Row {i}: lot {lot} has no expiry date. Enter the date printed on the pack on the lot.", i=i, lot=lot))
                continue
            if pack is not None and pack != exp:
                out.append(say("Row {i}: lot {lot} expires {exp}, the pack says {pack}. Correct the lot.", i=i, lot=lot, exp=exp, pack=pack))
                continue
            left = (exp - since).days
            if left <= 0:
                out.append(say("Row {i}: lot {lot} expired on {exp}.", i=i, lot=lot, exp=exp))
                continue
            if item.get(f("shelf_life_exempt")):
                continue
            least = whole(item.get(f("min_shelf_days"))) or floor
            if left >= least:
                continue
            lou = whole(line.get(f("lou_days"))) or 0
            if lou > 0:
                if left < lou:
                    out.append(say("Row {i}: lot {lot} has 1 day left; the Letter of Undertaking accepts {lou}." if left == 1 else
                                   "Row {i}: lot {lot} has {left} days left; the Letter of Undertaking accepts {lou}.", i=i, lot=lot, left=left, lou=lou))
                continue
            out.append(say("Row {i}: lot {lot} has 1 day left, under {least}: fill Letter of Undertaking (days), or reject." if left == 1 else
                           "Row {i}: lot {lot} has {left} days left, under {least}: fill Letter of Undertaking (days), or reject.",
                           i=i, lot=lot, left=left, least=least))
    return out + note


def is_erp(user, settings: dict) -> bool:
    """The receipt was posted by one of the ERP connector's own users (the settings' list; case does not matter)."""
    return isinstance(user, str) and user.strip().lower() in {u.lower() for u in lines(settings.get("erp_users"))}


def every_reason(problems: list[str], most: int = TEXT_MAX) -> str:
    """As many of the problems as the shop shows in one reason (140 characters), in order, and how many more: a person
    reads every reason they can fix at once, never a *(+1 more)* they cannot open while there is room."""
    shown = [problems[0]]
    for p in problems[1:]:
        rest = len(problems) - len(shown) - 1
        tail = say(" (+{n} more)", n=rest) if rest else ""
        if len(" ".join(shown + [p])) + len(tail) > most:
            break
        shown.append(p)
    rest = len(problems) - len(shown)
    tail = say(" (+{n} more)", n=rest) if rest else ""
    return fit(" ".join(shown), most - len(tail)) + tail


def receipt_answer(problems: list[str], erp: bool) -> dict:
    """The check's answer: allow · refuse (every problem that fits, and how many more) · for the ERP's own user, fill the
    receipt's *Receiving check* field instead, so an ERP-posted receipt is flagged, never stopped for what it holds."""
    if not problems:
        return {"verdict": "allow"}
    if erp:
        return {"verdict": "fill", "fields": {f("short_dated"): every_reason(problems)}}
    return {"verdict": "refuse", "reason": every_reason(problems)}


# ── disposal ──────────────────────────────────────────────────────────────────────────────────────────────────────


class NoScheduleField(Exception):
    """The item has no field the settings name for its schedules: the disposal is refused loudly, never let through."""


def schedules_of(item_doc: dict, field: str, on: datetime.date | None) -> list[str]:
    """The item's schedules on ``on``: the field may be a table of rows (``schedule``, optional ``effective_from``;
    Pharmacy counter's) or a field naming one schedule. ``NoScheduleField`` when the item carries no such field."""
    if not isinstance(item_doc, dict) or field not in item_doc:
        raise NoScheduleField(field)
    v = item_doc[field]
    if isinstance(v, str):
        return [v] if v.strip() else []
    out = []
    for row in v if isinstance(v, list) else []:
        if not isinstance(row, dict) or not isinstance(row.get("schedule"), str) or not row["schedule"]:
            continue
        frm = date_of(row.get("effective_from"))
        if frm is None or on is None or frm <= on:
            out.append(row["schedule"])
    return out


OWN = " "
TEMPLATE, GROUP = "its template", "its group"      # what stands over an item, beside its own field (a field's name holds no space)


def group_field(field: str) -> str:
    """The item group's own schedule beside the items' table of them: Pharmacy counter's ``x_schedules`` on Item is ``x_schedule`` on
    Item Group. A field of the shop's own has none."""
    return field[:-1] if field.endswith("_schedules") else ""


def schedule_field(settings: dict) -> str:
    return (settings.get("schedule_field") or DEFAULT_SCHEDULE_FIELD).strip()


def witnessed(item_doc: dict, settings: dict, on: datetime.date | None) -> str:
    """Why a disposal of the item needs the visit: ``OWN``, or in words what stands over the item, whose own form then shows no such
    schedule; "" when it needs none."""
    rule = settings.get("witness_rule") or NO_WITNESS
    if rule == NO_WITNESS:
        return ""
    if rule == "Every disposal":
        return OWN
    field, wanted = schedule_field(settings), lines(settings.get("witness_schedules"))
    listed = lambda doc: any(not wanted or s in wanted for s in schedules_of(doc, field, on))       # noqa: E731
    if listed(item_doc):
        return OWN
    if item_doc.get(TEMPLATE) and listed(item_doc[TEMPLATE]):
        return say(" (Its template has the schedule.)")
    return say(" (Its group {group} has the schedule.)", group=item_doc[GROUP]) if item_doc.get(GROUP) else ""


VISIT = "Visit recorded"
LOCK_RULE = "disposal locked once the visit is recorded"      # the manifest's save rule, after the prefix
LOCKED_FIELDS = ("lines", "store", "officer_name", "authority", "visit_date", "signed_form", "prior_notice_on")


def lock_holds(rule: dict | None) -> bool:
    """The save rule really locks the record: on, refusing, in the visit's state, over the lines and the visit, with no
    role let past it. A rule left on but made to flag, or emptied, locks nothing."""
    if not isinstance(rule, dict) or not rule.get("enabled") or (rule.get("mode") or "refuse") != "refuse":
        return False
    states, fields_ = lines(rule.get("states")), lines(rule.get("locked_fields"))
    return f"{PREFIX} Visit recorded" in states and all(k in fields_ for k in LOCKED_FIELDS) \
        and not lines(rule.get("bypass_roles"))


def visit_recorded(rec: dict | None) -> bool:
    return isinstance(rec, dict) and rec.get("workflow_state") == f"{PREFIX} Visit recorded" and all(
        str(rec.get(k) or "").strip() for k in ("officer_name", "authority", "visit_date", "signed_form"))


def stage(rec: dict | None) -> str:
    """Where a disposal record stands: ``""`` before its visit, *Visit recorded*, or a state the customer added."""
    state = (rec or {}).get("workflow_state") or ""
    return "" if state in ("", f"{PREFIX} Draft") else state.removeprefix(f"{PREFIX} ")


def bad_lots(lots, batches: dict, on: datetime.date) -> list[str]:
    """The lots that are blocked (disabled) or past their date on ``on``."""
    out = []
    for lot in lots:
        b = batches.get(lot) or {}
        exp = date_of(b.get("expiry_date"))
        if b.get("disabled") or (exp is not None and exp < on):
            out.append(lot)
    return out


def judge_disposal(fields: dict, item_docs: dict, batches: dict, bundle_lots: dict, record: dict | None,
                   settings: dict, today: datetime.date, used: dict | None = None, locked: bool = True) -> list[str]:
    """The stock entry's problems (empty: it may submit). A line of a witnessed item is a DISPOSAL when the entry is a
    Material Issue, or when it takes stock out of a quarantine store, or a lot that is blocked or past its date, to
    anywhere but a quarantine store (a transfer to a scrap store, a repack, a consumption). A disposal names a Disposal
    Record whose visit is recorded and locked, at the line's store, on or before the posting date, whose lines cover the
    lot and quantity (in the stock unit) less what earlier submitted issues drew on it (``used``: {(item, lot): qty})."""
    posting = date_of(fields.get("posting_date")) or today
    on = max(today, posting)
    q_stores = quarantines(settings)
    rec_name = fields.get(f("disposal_record")) or ""
    covered = {}
    for row in (record or {}).get("lines") or []:
        if isinstance(row, dict):
            k = (row.get("item"), row.get("batch") or "")
            covered[k] = covered.get(k, 0.0) + (row.get("qty") if isinstance(row.get("qty"), (int, float)) else 0)
    for k, q in (used or {}).items():
        covered[k] = covered.get(k, 0.0) - q
    purpose = fields.get("purpose")
    rows_ = [x for x in fields.get("items") or [] if isinstance(x, dict)]
    # stock transformed, not written off: a repack or manufacture whose finished lines are ALL witnessed items (a box
    # into strips of a controlled medicine); one unscheduled finished line would launder the controlled stock out. ⚠ A
    # repack between two witnessed items, or into fewer units, is not judged here: the controlled register records it.
    # With no quarantine store named, stock that sits in an unnamed quarantine store is not known to leave it.
    finished = [x for x in rows_ if x.get("t_warehouse") and not x.get("s_warehouse")]
    made = False
    if purpose in ("Repack", "Manufacture") and finished:
        try:
            made = all(witnessed(item_docs.get(x.get("item_code")) or {}, settings, on) for x in finished)
        except NoScheduleField:
            made = False
    out = []
    for i, line in enumerate(fields.get("items") if isinstance(fields.get("items"), list) else [], 1):
        if not isinstance(line, dict) or not line.get("s_warehouse"):
            continue                                       # nothing leaves a store on this line
        code = line.get("item_code")
        lots = lots_on(line, bundle_lots)
        leaves = line.get("s_warehouse") in q_stores or bad_lots(lots, batches, on)
        # written off: out of a store and into none (an issue, a consumption, a source-only repack), unless the entry
        # turns it into something else (a repack or manufacture with a finished line)
        written_off = not line.get("t_warehouse") and not made
        if not written_off and not (leaves and line.get("t_warehouse") not in q_stores):
            continue
        if line.get("t_warehouse") and any((batches.get(lot) or {}).get("disabled") for lot in lots):
            continue       # a recalled lot moved to a store: the till refuses it in its own words (only to quarantine)
        try:
            why = witnessed(item_docs.get(code) or {}, settings, on)
            if not why:
                continue
        except NoScheduleField as e:
            out.append(say("Row {i}: the app cannot read {code}'s schedules (no field {field}). Install the schedules or "
                           "change the witness rule.", i=i, code=code, field=e))
            continue
        if not q_stores:
            out.append(say("Expiry and recall names no quarantine store: list them in its settings."))
            break
        if not rec_name:
            out.append((say("Row {i}: {code} is disposed of only with the regulator's visit. Name its Disposal Record.", i=i, code=code) + why).rstrip())
            continue
        if not visit_recorded(record):
            own = stage(record) not in ("", VISIT)         # a step the customer added: its people take the next one
            out.append(say("Row {i}: Disposal Record {record} is at {stage}: stock leaves only at Visit recorded.", i=i, record=rec_name, stage=say(stage(record)))
                       if own else say("Row {i}: Disposal Record {record} has no regulator's visit recorded yet.", i=i, record=rec_name))
            continue
        if not locked:
            out.append(say("Disposal records are not locked: switch on the save rule Disposal locked once the visit is recorded."))
            continue
        if record.get("store") and record["store"] != line.get("s_warehouse"):
            out.append(say("Row {i}: Disposal Record {record} is for {store}, not {other}.", i=i, record=rec_name, store=record["store"],
                           other=line.get("s_warehouse")))
            continue
        visit = date_of(record.get("visit_date"))
        if visit is not None and visit > posting:
            out.append(say("Row {i}: the regulator's visit on {visit} is after this disposal's date.", i=i, visit=visit))
            continue
        need = lots or {"": stock_qty_of(line)}
        for lot, q in need.items():
            if covered.get((code, lot), 0.0) + 1e-9 < q:
                out.append(say("Row {i}: Disposal Record {record} does not cover {code} lot {lot} x {qty} (what earlier issues drew on it counted).",
                               i=i, record=rec_name, code=code, lot=lot or say("(none)"), qty=units(q)))
                break
            covered[(code, lot)] = covered.get((code, lot), 0.0) - q     # two lines of one lot draw on one record line
    return out


def erp_stock_answer(problems: list[str]) -> dict:
    """The ERP connector's own stock entry (SAP brings its receipts and its disposals as stock entries, every few minutes
    in the background): never refused, its problems written into the entry's *ERP check* field."""
    if not problems:
        return {"verdict": "allow"}
    return {"verdict": "fill", "fields": {f("erp_check"): every_reason(problems)}}


def judge_count(fields: dict, item_docs: dict, batches: dict, bundle_lots: dict, settings: dict,
                today: datetime.date) -> list[str]:
    """A stock reconciliation's problems: a count never disposes of witnessed stock. A line that lowers a lot held in a
    quarantine store, or a lot that is blocked or past its date, of a witnessed item, is refused (dispose of it by an
    issue naming its Disposal Record)."""
    on = max(today, date_of(fields.get("posting_date")) or today)
    q_stores = quarantines(settings)
    out = []
    for i, line in enumerate(fields.get("items") if isinstance(fields.get("items"), list) else [], 1):
        if not isinstance(line, dict):
            continue
        new, cur = line.get("qty"), line.get("current_qty")
        if not (isinstance(new, (int, float)) and isinstance(cur, (int, float)) and new < cur):
            continue
        lots = lots_on(line, bundle_lots) or lots_on(
            {"serial_and_batch_bundle": line.get("current_serial_and_batch_bundle")}, bundle_lots)
        if line.get("warehouse") not in q_stores and not bad_lots(lots, batches, on):
            continue
        code = line.get("item_code")
        try:
            why = witnessed(item_docs.get(code) or {}, settings, on)
            if not why:
                continue
        except NoScheduleField as e:
            out.append(say("Row {i}: the app cannot read {code}'s schedules (no field {field}). Install the schedules or "
                           "change the witness rule.", i=i, code=code, field=e))
            continue
        out.append((say("Row {i}: a count may not dispose of {code}: issue it naming its Disposal Record.", i=i, code=code) + why).rstrip())
    return out


def disposal_answer(problems: list[str]) -> dict:
    if not problems:
        return {"verdict": "allow"}
    return {"verdict": "refuse", "reason": every_reason(problems)}


# ── the disposal: prepared from a notice, taken off the stock from its record ─────────────────────────────────────────


def disposal_lines(held: dict, lots: dict) -> dict:
    """``{quarantine store: [{"item", "batch", "qty"}]}`` for one disposal record per quarantine store: ``held`` is
    ``{(store, lot): quantity}`` in the stock unit, ``lots`` lot → its ``item``. A lot whose item could not be read is
    left out (the record's line needs its item)."""
    out = {}
    for (store, lot), q in sorted(held.items()):
        item = (lots.get(lot) or {}).get("item")
        if item and q > 1e-9:
            out.setdefault(store, []).append({"item": item, "batch": lot, "qty": round(q, 6)})
    return out


def _lots_words(lines_: list) -> str:
    """*29 of lot X* · *41 of 2 lots* · *5 on 2 lines* (a line with no lot: an item not tracked by lot)."""
    n, lots = units(sum(x["qty"] for x in lines_)), sorted({x["batch"] for x in lines_ if x.get("batch")})
    if lots and all(x.get("batch") for x in lines_):
        return say("{n} of lot {lot}", n=n, lot=lots[0]) if len(lots) == 1 else say("{n} of {lots} lots", n=n, lots=len(lots))
    return say("{n} on 1 line" if len(lines_) == 1 else "{n} on {lines} lines", n=n, lines=len(lines_))


MORE = {"store": (" and 1 more store", " and {n} more stores"), "lot": (" and 1 more lot", " and {n} more lots")}


def few(names: list, sep: str, most: int, what: str = "store") -> str:
    """``names`` joined, or its first ones in ``most`` characters (one at least) *and 28 more stores*; ``most`` 0: all of them."""
    k = len(names)
    while most and k > 1 and len(sep.join(names[:k])) > most:
        k -= 1
    rest = len(names) - k
    return sep.join(names[:k]) + (say(MORE[what][rest > 1], n=rest) if rest else "")


def nothing_left(entries: list, back: dict) -> dict:
    """*No stock of these lots is left, so there is nothing to destroy. Taken off the stock by MAT-STE-00012.* ``back`` (store →
    quantity): packs a customer gave back on a till day still open, which reach the stock at its close."""
    if back:
        return message(say("Prepare the disposal"), say("Given back on a till day still open: {stores}. After the day's close press Move to quarantine, "
                                                       "then Prepare the disposal.", stores=few([f"{s} {units(q)}" for s, q in sorted(back.items())], "; ", 90)),
                       "warning", refresh=False)
    return message(say("Prepare the disposal"), say("No stock of these lots is left, so there is nothing to destroy.")
                   + (say(" Taken off the stock by {entries}.", entries=", ".join(sorted(set(entries)))) if entries else ""), "info", refresh=False)


def prepare_answer(records: list, record_type: str) -> dict:
    """*DSP-00021 is open: set each count to what was destroyed, … Prepared DSP-00021 (Quarantine - WP: 29 of lot X).*
    ``records``: (name, store, its lines, made now, the count it lists, the count the store holds now, its
    ``stage``), in store order; the first is opened. A record prepared earlier whose count is not what the store now
    holds says both, and says when its visit is recorded."""
    first = records[0][0]
    words = [say("{record} is open: its visit is recorded, so press Make stock entry.", record=first) if records[0][6] == VISIT else
             say("{record} is open, at {stage}: Make stock entry shows only at Visit recorded.", record=first, stage=say(records[0][6])) if records[0][6] else
             say("{record} is open: set each line's count to what was destroyed (the counts lock at Record the visit), "
                 "record the regulator's visit, then press Make stock entry.", record=first)]
    made = [f"{n} ({s}: {_lots_words(ls)})" for n, s, ls, new, *_ in records if new]
    kept = [f"{n} ({s}" + (say(": lists {listed}, the store now holds {held}", listed=units(a), held=units(b)) if abs(a - b) > 1e-9 else "")
            + ((say("; visit recorded") if seen == VISIT else say("; at {stage}", stage=say(seen))) if seen else "") + ")"
            for n, s, _, new, a, b, seen in records if not new]
    if made:
        words.append(say("Prepared {records}.", records=", ".join(made)))
    if kept:
        words.append(say("Already prepared, its stock entry not yet made: {records}.", records=", ".join(kept)))
    out = message(say("Prepare the disposal"), " ".join(words), "success", refresh=False)
    out["open_record"] = {"doctype": record_type, "name": first}
    return out


WAY_OUT = "A wrong line after the visit: your administrator deletes this record, then press Prepare the disposal again."


def issue_lines(record: dict, by_lot: set = frozenset()) -> tuple[list, list]:
    """(the record's lines as ``{"item", "batch", "qty"}``, the problems that stop the stock entry). A line counted 0 (a
    lot not destroyed) is left out; a line needs its item and a count not below 0, and a lot unless its item is not
    tracked by lot (``by_lot``: the items that are). A record with no line counted above 0 is a problem."""
    out, problems = [], []
    for i, row in enumerate(record.get("lines") or [], 1):
        if not isinstance(row, dict):
            continue
        q = row.get("qty")
        if not row.get("item") or not isinstance(q, (int, float)) or isinstance(q, bool) or q < 0:
            problems.append(say("line {i} has no item or no count", i=i))
            continue
        if q == 0:
            continue
        if not row.get("batch") and row["item"] in by_lot:
            problems.append(say("line {i} names no lot of {item}", i=i, item=row["item"]))
            continue
        out.append({"item": row["item"], "batch": row.get("batch") or "", "qty": q})
    if not out and not problems:
        problems.append(say("no line has a count above 0"))
    return out, problems


def over_held(lines_: list, store: str, held: dict) -> list:
    """The lots the lines take more of than ``store`` holds (``held``: ``{(store, lot): quantity}`` from the ledger), in
    words: the shop takes a lot below nothing where it allows negative stock, so the app never asks it to."""
    want = {}
    for x in lines_:
        if x["batch"]:
            want[x["batch"]] = want.get(x["batch"], 0.0) + x["qty"]
    return [say("{store} holds {held} of lot {lot}, not {qty}", store=store, held=units(held.get((store, lot), 0.0)), lot=lot, qty=units(q))
            for lot, q in want.items() if q > held.get((store, lot), 0.0) + 1e-9]


def issue_answer(store: str, entry: str | None, lines_: list, unblocked: list, refused: bool = False,
                 timed_out: bool = False) -> dict:
    """*Took 9 of lot X off the stock of Quarantine - WP (MAT-STE-00012).* A lot the app could not block again comes
    first; a post not answered in time may still have booked, so a second press checks."""
    words = []
    if unblocked:
        words.append(say("Lot {lots} is not blocked again: press Block these batches on its notice now.", lots=", ".join(unblocked)))
    if timed_out:
        words.append(say("iVendNext did not answer in time, so it may not have been taken off the stock. Press Make stock "
                         "entry again to check."))
    elif refused or not entry:
        words.append(say("iVendNext refused to take it off the stock. Check that {store} still holds each line's lot and "
                         "count, then press again.", store=store))
    else:
        words.append(say("Took {lots} off the stock of {store} ({entry}).", lots=_lots_words(lines_), store=store, entry=entry))
    level = "warning" if unblocked or refused or timed_out or not entry else "success"
    return message(say("Make stock entry"), " ".join(words), level)


# ── a press's answer (the Desk action's closed vocabulary) ────────────────────────────────────────────────────────


def message(title: str, body: str, level: str = "success", refresh: bool = True) -> dict:
    out = {"message": {"title": fit(title, 60), "body": fit(body, BODY_MAX), "level": level}}
    if refresh:
        out["refresh"] = True
    return out


TRACED = (("{sales} sales to {people} customers", "{sales} sales to 1 customer"), ("1 sale to {people} customers", "1 sale to 1 customer"))


def block_answer(outcomes: dict, stores: int, people: int, depth: str, sales: int | None = None) -> dict:
    """*Blocked 3 lots. 1 already blocked. Stock found in 2 stores; 14 sales to 9 customers.*"""
    words = []
    for k in ("block", "already", "no_expiry", "not_found", "refused", "changed"):
        n = outcomes.get(k, 0)
        if n:
            words.append(say("{n} {outcome}", n=n, outcome=say(OUTCOME_WORDS[k])) if k != "block" else say("Blocked 1 lot" if n == 1 else "Blocked {n} lots", n=n))
    found = say("Stock found in 1 store" if stores == 1 else "Stock found in {n} stores", n=stores) if stores else say("No stock found")
    sales = people if sales is None else sales
    who = (say(TRACED[sales == 1][people == 1], sales=sales, people=people) if depth == "Consumer" else
           say("customers not traced at {depth} depth", depth=say(depth).lower()))
    level = "warning" if any(outcomes.get(k) for k in ("no_expiry", "not_found", "refused", "changed")) else "success"
    return message(say("Recall"), ". ".join(words) + say(". {found}; {who}.", found=found, who=who), level)


def units(q: float) -> str:
    return f"{q:g}"


def moved_words(moved: list[tuple], most: int = 140) -> tuple[str, bool]:
    """*Moved 9 from Westlands - WP, 10 from Nyali - WP into Quarantine - WP*: each store, its count and where it went, in
    at most ``most`` characters, with *and 2 more stores* past that; and whether some are only counted. ``moved``: (store, quarantine store, quantity, …)."""
    items = [(dest, s, q) for s, dest, q, *_ in sorted(moved, key=lambda m: (m[1], m[0]))]

    def text(k):
        by = {}
        for dest, s, q in items[:k]:
            by.setdefault(dest, []).append(say("{n} from {store}", n=units(q), store=s))
        rest = len(items) - k
        return say("Moved ") + "; ".join(", ".join(v) + say(" into {store}", store=d) for d, v in by.items()) + (
            say(", and 1 more store" if rest == 1 else ", and {n} more stores", n=rest) if rest else "")
    k = len(items)
    while k > 1 and len(text(k)) > most:
        k -= 1
    return text(k), k < len(items)


def quarantine_answer(moved: list[tuple], left: list[tuple], unblocked: list[str], open_day: dict | None = None,
                      back: dict | None = None, kept: dict | None = None) -> dict:
    """*Not moved: Nyali: … Moved 9 from Westlands - WP into Quarantine - WP (MAT-STE-00001).* What needs a person comes first, so
    Desk's 280 characters never cut it: ``unblocked`` (lots the app could not block again: the till would sell them),
    ``left`` (store, why: stores with one reason share it), ``kept`` (store → what a sale still to be collected holds: iVendNext refuses to
    move it), ``open_day`` (store → what a till sale on a day still open holds back), ``back`` (store → what a customer gave back on one).
    ``moved``: (store, quarantine store, quantity, stock entry). In a chain, where every name does not fit, a list a person works from
    keeps its first names, the others are a total, and the answer names the record that has every store."""
    why_not = {}
    for s, why in left:
        why_not.setdefault(why, []).append(s)

    def text(most):
        def packs(qs):
            return say("{n} in {stores} stores", n=units(sum(qs.values())), stores=len(qs)) if most and len(qs) > 1 else "; ".join(f"{s} {units(q)}" for s, q in sorted(qs.items()))
        words = []
        if unblocked:
            words.append(say("Lot {lots} is not blocked again: press Block these batches now.", lots=few(unblocked, ", ", most, "lot")))
        if left:
            words.append(say("Not moved: {stores}.", stores="; ".join(f"{few(ss, ', ', most)}: {why}" for why, ss in why_not.items())))
        if kept:
            words.append(say("Reserved by a sale to be collected later, so carry them to quarantine by hand: {stores}.",
                             stores=few([f"{s} {units(q)}" for s, q in sorted(kept.items())], "; ", most)))
        for why, qs in ((say("Sold on a till day still open, so left in place"), open_day), (say("Given back on a till day still open"), back)):
            if qs:
                words.append(f"{why}: {packs(qs)}.")
        if open_day or back:
            words.append(say("Press again after the day's close."))
        some = False
        if moved:
            entries, into = ", ".join(sorted({e for _, _, _, e in moved if e})), sorted({d for _, d, *_ in moved})
            line, some = moved_words(moved) if not most or len(moved) < 2 else (say(
                "Moved {n} from {stores} stores into {store}", n=units(sum(q for _, _, q, _ in moved)), stores=len(moved),
                store=into[0] if len(into) == 1 else say("their quarantine stores")), False)
            words.append(line + (f" ({entries})" if entries else "") + ".")
        if most or some:
            words.append(say("Each store is on Recall store progress."))
        return " ".join(words) or say("No stock of these lots is left outside quarantine.")
    body = text(0)
    for most in (90, 50):
        if len(body) > BODY_MAX:
            body = text(most)
    level = "warning" if unblocked or left or kept else "success"
    return message(say("Move to quarantine"), body, level)
