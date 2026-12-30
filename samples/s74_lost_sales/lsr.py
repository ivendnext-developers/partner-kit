"""S74 — *Lost sales report*: the pure core (no framework, no network), shared by the service and its tests.

When an item is out of stock, the till's sheet offers *Not today*: one tap saves the item a customer asked for and left
without, as a *Lost Sale* row (one field, ``item_code``). With a sale open the row rides the sale
(``POS Invoice.custom_lost_sale``); with no sale open it is saved on the cashier's open POS day
(``POS Opening Entry.custom_lost_sale``). A run, *PP LSR Run*, names a period and the stores; the service counts the
taps and writes one record, *PP LSR Line*, per store, week and item, with the stock beside it:

- **Times asked:** the taps on the store's submitted sales that are not returns, in *Sale* or *Order* mode (a quote is
  not a sale; a return copies its sale's rows), plus the taps on its POS days (*Of which, no sale open*);
- **the store** of a tap is its till's (its POS Profile's) store; **the week** is the week of the sale's or the POS day's
  date, starting on the site's own *First Day of the Week* (System Settings; Sunday when unset);
- **On hand now** is what the store could still sell: the store's stock record (Bin ``actual_qty``),
  less the units held for orders (``reserved_stock``), less what its tills sold and the stock record does not show yet: a
  company that posts at the day's close, goods paid for and collected later. **None here** when it is 0 or less;
- **On order** and **Requested** are the stock record's (``ordered_qty``, ``indented_qty``) today.

``count`` turns the record API's grouped answers into counts by week and item, ``lines`` into the records to write;
``period`` and ``stores_of`` resolve a run left blank; ``verify``, ``run_of_press`` and ``message`` are the Desk
button's, as S68's (``samples/s68_daily_flash/fls.py``, kit ``main`` ``5302ef07``): a defect there is a defect here —
report it on the Partner Programme's board.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import json
import time

PREFIX = "PP LSR"
RUN, LINE, STORE = "PP LSR Run", "PP LSR Line", "PP LSR Store"
DRAFT, WORKING, DONE = "Draft", "Working", "Done"     # the run's Status, set only by the service
SALE_MODES = ["Sale", "Order"]  # a customer asking at the counter; a quote, a delivery or a return is not
WEEKS = 4                       # a run with no dates: the last four whole weeks
SKEW_S = 300                    # a press stamped further than this from our clock is refused (a replay window)
CHUNK_BYTES = 1000              # an `in` list's JSON stays under this: the longest read of what the tills hold, which names the store twice, then fits the site's 4,094 bytes
DAYS = {"Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3, "Friday": 4, "Saturday": 5, "Sunday": 6}
DEFAULT_FIRST_DAY = "Sunday"    # the site's own default when System Settings names no first day


def use_prefix(prefix: str):
    """The record types under another prefix: *IVENDNEXT LSR Run* for the library's app."""
    global PREFIX, RUN, LINE, STORE
    PREFIX, RUN, LINE, STORE = prefix, f"{prefix} Run", f"{prefix} Line", f"{prefix} Store"


# ---- the press -----------------------------------------------------------------------------------------------------

def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the press is the retailer's, else why not. The signature is base64 HMAC-SHA256 of
    ``<timestamp>.<raw body>`` with the subscription's secret (the installer handed it back once)."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit()) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig.encode()):
        return "the signature does not match"
    return ""


def run_of_press(body: dict) -> tuple[str, str]:
    """(the pressed run's name, the pressing user), or ``ValueError``. One run a press."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    if len(ctx["records"]) != 1:
        raise ValueError("one run a press")
    rec = ctx["records"][0]
    if not isinstance(rec, dict) or rec.get("doctype") != RUN or not isinstance(rec.get("name"), str) or not rec["name"]:
        raise ValueError("not a lost sales run")
    user = ctx.get("user")
    return rec["name"], user if isinstance(user, str) else ""


def message(body: str, level: str = "success", title: str = "Lost sales") -> dict:
    """The answer in the extension point's closed vocabulary (title at most 60, body at most 280)."""
    return {"message": {"title": title[:60], "body": body if len(body) <= 280 else body[:279] + "…", "level": level},
            "refresh": True}


# ---- reading the answers -------------------------------------------------------------------------------------------

def _text(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _date(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(_text(v)[:10])
    except ValueError:
        return None


def first_weekday(name) -> int:
    """The site's *First Day of the Week* as Python's weekday number (Monday 0); Sunday when unset or unknown."""
    return DAYS.get(_text(name).capitalize(), DAYS[DEFAULT_FIRST_DAY])


def week_of(day: datetime.date, first: int) -> datetime.date:
    """The first day of the week ``day`` falls in."""
    return day - datetime.timedelta(days=(day.weekday() - first) % 7)


def period(doc: dict, today: datetime.date, first: int) -> tuple[datetime.date, datetime.date] | str:
    """(From, To) of a run, in whole weeks, or the sentence that says what to fix. To left blank: the last day of the last
    whole week; From left blank: the first day of the fourth week up to To's week. Both blank: the last four whole weeks.
    A given From is taken back to its week's first day and a given To on to its week's last (a day not yet come holds no
    tap), so a run never writes a part of a week over another run's whole week."""
    name = doc.get("name") or ""
    given_from, given_to = _date(doc.get("from_date")), _date(doc.get("to_date"))
    if _text(doc.get("from_date")) and not given_from or _text(doc.get("to_date")) and not given_to:
        return f"{name}: a date cannot be read. Fix it, then press again."
    to = given_to or week_of(today, first) - datetime.timedelta(days=1)
    start = given_from or week_of(to, first) - datetime.timedelta(days=7 * (WEEKS - 1))
    if start > to:
        return f"{name}: From is after To. Fix the dates, then press again."
    return week_of(start, first), week_of(to, first) + datetime.timedelta(days=6)


def stores_of(warehouses: list, profiles: list) -> list[str]:
    """Every store, by name: a warehouse that is not a group and not disabled, and that is marked a retail store or that
    an enabled POS Profile sells from (S72's rule: the mark is not set on every site)."""
    selling = {p.get("warehouse") for p in profiles if isinstance(p, dict) and not int(p.get("disabled") or 0)}
    out = set()
    for w in warehouses:
        if not isinstance(w, dict) or not w.get("name") or int(w.get("disabled") or 0) or int(w.get("is_group") or 0):
            continue
        if int(w.get("custom_is_retail_store") or 0) or w["name"] in selling:
            out.add(w["name"])
    return sorted(out)


def tills_of(store: str, profiles: list) -> list[str]:
    """The store's tills: every POS Profile that sells from it, a disabled one too (its past sales were the store's)."""
    return sorted({p["name"] for p in profiles if isinstance(p, dict) and p.get("name") and p.get("warehouse") == store})


def chunks(codes: list) -> list:
    """``codes`` in groups whose JSON stays under ``CHUNK_BYTES``."""
    out, cur = [], []
    for c in codes:
        if cur and len(json.dumps(cur + [c])) > CHUNK_BYTES:
            out.append(cur)
            cur = []
        cur.append(c)
    return out + ([cur] if cur else [])


def count(sale_rows: list, day_rows: list, first: int, start: datetime.date, end: datetime.date) -> dict:
    """{(week, item): [times asked, of which no sale open]} from the grouped answers (each row: ``posting_date``,
    ``item_code``, ``taps``). A row with no item (a sale with no tap: the table is joined) or outside the period is left
    out."""
    out: dict = {}
    for rows, kind in ((sale_rows, 0), (day_rows, 1)):
        for r in rows or []:
            if not isinstance(r, dict):
                continue
            item, day, taps = _text(r.get("item_code")), _date(r.get("posting_date")), int(_num(r.get("taps")))
            if not item or day is None or not start <= day <= end or taps <= 0:
                continue
            c = out.setdefault((week_of(day, first), item), [0, 0])
            c[0] += taps
            if kind:
                c[1] += taps
    return out


def lines(run: str, store: str, counts: dict, items: list, bins: list, sold: list | None = None) -> list[dict]:
    """The run's records for one store: by week, then most asked first, then the item. Stock is today's, for the store.
    ``sold``: the rows (``item_code``, ``qty``) that the store's tills hold; a return is a minus."""
    names = {r.get("name"): r for r in items if isinstance(r, dict)}
    stock = {r.get("item_code"): r for r in bins if isinstance(r, dict)}
    off: dict = {}
    for r in sold or []:
        off[r.get("item_code")] = off.get(r.get("item_code"), 0) + _num(r.get("qty"))
    out = []
    for (week, item), (asked, no_sale) in sorted(counts.items(), key=lambda kv: (kv[0][0], -kv[1][0], kv[0][1])):
        it, b = names.get(item) or {}, stock.get(item) or {}
        on_hand = round(_num(b.get("actual_qty")) - _num(b.get("reserved_stock")) - (off.get(item, 0) if b else 0), 6)     # a set has no stock record: its parts are what is held
        out.append({"run": run, "store": store, "week": week.isoformat(), "item": item,
                    "item_name": _text(it.get("item_name")) or item, "item_group": _text(it.get("item_group")) or None,
                    "times_asked": asked, "no_sale_open": no_sale, "on_hand": on_hand,
                    "on_order": _num(b.get("ordered_qty")), "requested": _num(b.get("indented_qty")),
                    "none_here": 1 if on_hand <= 0 else 0})
    return out


def _n(x: int, one: str, many: str) -> str:
    return f"{x:,} {one if x == 1 else many}"


def left_words(done: int, total: int) -> str:
    """A run not finished: how far it got and how many stores are left."""
    return (f"{done} of {_n(total, 'store', 'stores')} worked out; {total - done} left. The rest are worked out within "
            "15 minutes, or press again.")


def done_words(stores: int, totals: dict, start, end) -> str:
    """A finished run, in one sentence (the run's *What happened* and the press's answer)."""
    lines_, taps, day = (int(_num(totals.get(k))) for k in ("line_count", "tap_count", "day_count"))
    if not lines_:
        return (f"Done: {_n(stores, 'store', 'stores')}, {start} to {end}. No Not today was tapped there in that "
                "period.")
    return (f"Done: {_n(stores, 'store', 'stores')}, {_n(lines_, 'line', 'lines')}, asked {_n(taps, 'time', 'times')} "
            f"({day:,} with no sale open), {start} to {end}. Open Lost sales by store and week.")
