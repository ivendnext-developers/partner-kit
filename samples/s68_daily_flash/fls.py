"""S68 — *Daily flash report*: the pure core (no framework, no network), shared by the service and its tests.

One record a company and day, *PP FLS Report*, holds yesterday's flash: sales by store, till, channel and tender
against the day's target, last year (the same weekday 364 days back) and the like-for-like stores, and every till day
not closed, named. The service works it out on a schedule and on the Desk button *Work out again*, from:

- the record API's own sums on the day's submitted **POS Invoices** by till (the till channel) and **Sales Invoices** not
  made by a till's close, nor an opening invoice, by store (the invoices channel), the day and the same weekday last year. **An order counts once,
  on its invoice** (0.3): the till books an order, each change of it and its hand-over as POS Invoices with the same goods
  (``NOT_SOLD``: left out), and what it sold is on the Sales Invoice its hand-over makes, or the back office bills it with;
- the engine's **Tender Collection Report** (*Report By* POS), through ``run_report``: each till's takings by tender;
- **POS Opening Entry** and **POS Closing Entry**: a till day still open, or its closing still Queued or Failed;
- the tills (**POS Profile**: store, company; a till on the flash is the **POS Terminal** a sale or till day names, else its profile), the company's stores (**Warehouse**) and the day targets (*PP FLS Target*).

``figures`` turns those answers into the report's fields and rows; ``summary_of`` says it in one paragraph (the e-mail's
words); ``verify``, ``report_of_press`` and ``message`` are the Desk button's, as S54's (``samples/s54_sell_through/
sst.py``, kit ``main`` ``0543346e``): a defect there is a defect here — report it on the Partner Programme's board.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import time
import zoneinfo

PREFIX = "PP FLS"
REPORT, TARGET = "PP FLS Report", "PP FLS Target"
VISITORS, PERIOD, STORE_LINE = "PP FLS Store Visitors", "PP FLS Period", "PP FLS Store Line"     # since 0.4
STORE, NOTE = "PP FLS Store", "PP FLS Store Note"
DRAFT, APPROVED, REOPENED = "PP FLS Draft", "PP FLS Approved", "PP FLS Reopened"
SKEW_S = 300                    # a press stamped further than this from our clock is refused (a replay window)
LAST_YEAR_DAYS = 364            # the same weekday, 52 weeks back
MARK, WAS_APPROVED, WAS_REOPENED = "finished_as", "Approved", "Reopened"   # the workflow writes it at each of the two, and
                                # it stays whatever state of the retailer's own follows (0.3; before it: only ``reopened``)
NOT_SOLD = ("Order", "Delivery", "Quotation")  # a POS Invoice's transaction_mode: an order (a change of it and its cancel
                                # too), its hand-over, a quotation. What an order sold is on its Sales Invoice
TENDER_REPORT = "Tender Collection Report"
NO_STORE = "No store"           # an invoice with no Set Source Warehouse, nor on the invoice it credits
TILL, INVOICES = "Till", "Invoices"
WHY_OPEN, WHY_WAITING, WHY_FAILED = "Still open", "Closing queued", "Closing failed"
NOT_CLOSED = {"Queued": WHY_WAITING, "Failed": WHY_FAILED}
FIGURES = ("sales", "till_sales", "invoice_sales", "target", "vs_target", "last_year", "vs_last_year", "lfl_sales",
           "lfl_last_year", "vs_lfl", "takings", "tills_not_closed", "stores", "summary", "currency", "capture")
TABLES = ("store_lines", "till_lines", "tender_lines", "open_tills", "cashier_lines", "hour_lines")
LATER = {"capture", "cashier_lines", "hour_lines", "compared"}   # the fields 0.2 and 0.5 added: a record of an earlier version has none
NAMED = 5                       # so many stores or days are named in a sentence, the rest are counted
QUARTERS = ("q1", "q2", "q3", "q4")     # an hour's four quarters: :00 to :14, :15 to :29, :30 to :44, :45 to :59


def use_prefix(prefix: str):
    """The record types under another prefix: *IVENDNEXT FLS Report* for the library's app."""
    global PREFIX, REPORT, TARGET, VISITORS, PERIOD, STORE_LINE, STORE, NOTE, DRAFT, APPROVED, REOPENED
    PREFIX, REPORT, TARGET = prefix, f"{prefix} Report", f"{prefix} Target"
    VISITORS, PERIOD, STORE_LINE = f"{prefix} Store Visitors", f"{prefix} Period", f"{prefix} Store Line"
    STORE, NOTE = f"{prefix} Store", f"{prefix} Store Note"        # 0.7
    DRAFT, APPROVED, REOPENED = f"{prefix} Draft", f"{prefix} Approved", f"{prefix} Reopened"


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


def report_of_press(body: dict) -> tuple[str, str]:
    """(the pressed report's name, the pressing user), or ``ValueError``. One report a press."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    if len(ctx["records"]) != 1:
        raise ValueError("one report a press")
    rec = ctx["records"][0]
    if not isinstance(rec, dict) or rec.get("doctype") != REPORT or not isinstance(rec.get("name"), str) or not rec["name"]:
        raise ValueError("not a daily flash")
    user = ctx.get("user")
    return rec["name"], user if isinstance(user, str) else ""


def message(body: str, level: str = "success", title: str = "Daily flash") -> dict:
    """The answer in the extension point's closed vocabulary (title at most 60, body at most 280)."""
    return {"message": {"title": title[:60], "body": body if len(body) <= 280 else body[:279] + "…", "level": level},
            "refresh": True}


# ---- reading the answers -------------------------------------------------------------------------------------------

def _text(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def one_a_day(rows: list) -> tuple[list, list]:
    """(one target for each store and day, [(store, day)] of those that have more). A target's name holds its day as it was typed, so one
    from a sheet (*2027-06-10 00:00:00*) stood beside one from a text file (0.10). The one changed last counts, whole; none is deleted here."""
    held, more = {}, set()
    for r in sorted(rows, key=lambda r: (str(r.get("modified") or ""), str(r.get("name") or ""))):
        k = (_text(r.get("store")), str(r.get("target_date") or "")[:10])
        if k in held:
            more.add(k)
        held[k] = r
    return list(held.values()), sorted(more, key=lambda k: (k[1], k[0]))


def more_than_one(names: list, then: str = "An Accounts Manager deletes the wrong one in Daily flash target; then press Work out again.") -> str:
    """The sentence on the flash and on *Sales against target* that names what has more than one target, or nothing. ``then``: what to do."""
    if not names:
        return ""
    rest = f" and {len(names) - NAMED:,} more" if len(names) > NAMED else ""
    return f" More than one target: {', '.join(names[:NAMED])}{rest}. The one changed last counts. {then}"


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def day_of(doc: dict) -> tuple[datetime.date, str] | str:
    """(the report's day, its company), or the sentence that says what to fix."""
    name = doc.get("name") or ""
    company = _text(doc.get("company"))
    try:
        day = datetime.date.fromisoformat(_text(doc.get("flash_date"))[:10])
    except ValueError:
        return f"{name}: fill the date, then press again."
    if not company:
        return f"{name}: fill the company, then press again."
    return day, company


def last_year(day: datetime.date) -> datetime.date:
    return day - datetime.timedelta(days=LAST_YEAR_DAYS)


def _key(c) -> str:
    """A report column's name: its fieldname (``run_report`` answers every column as a dict), else its label."""
    if isinstance(c, dict):
        c = c.get("fieldname") or c.get("label") or ""
    return c.strip().lower().replace(" ", "_") if isinstance(c, str) else ""


def table(answer, report: str) -> list[dict]:
    """A report's rows as dicts by column name, whether it answered them as lists or as dicts (S54's ``_table``)."""
    msg = answer.get("message") if isinstance(answer, dict) and "message" in answer else answer
    if not isinstance(msg, dict) or not isinstance(msg.get("result"), list):
        raise ValueError(f"{report} answered no rows")
    cols = [_key(c) for c in msg.get("columns") or []]
    out = []
    for r in msg["result"]:
        if isinstance(r, dict):
            out.append({_key(k): v for k, v in r.items()})
        elif isinstance(r, (list, tuple)) and cols:
            out.append(dict(zip(cols, r)))
    return out


def tills_of(rows: list, company: str) -> dict:
    """{till: its store} for the company's tills (POS Profile ``name``, ``warehouse``, ``company``)."""
    return {r["name"]: _text(r.get("warehouse")) or NO_STORE for r in rows
            if isinstance(r, dict) and r.get("name") and _text(r.get("company")) == company}


def cash_of(profiles: list, stores: list, company: str) -> dict:
    """{till: the customers a sale there is left on when the cashier names nobody}: its store's cash customer
    (Warehouse ``custom_cash_customer``) and the default customer of every POS Profile of that store, as the till itself
    tells a walk-in (``is_store_walk_in``). Another store's cash customer is an ordinary customer here."""
    mine = [r for r in profiles if isinstance(r, dict) and r.get("name") and _text(r.get("company")) == company]
    by_store: dict = {}
    for r in stores:
        if isinstance(r, dict) and r.get("name") and _text(r.get("custom_cash_customer")):
            by_store.setdefault(r["name"], set()).add(_text(r["custom_cash_customer"]))
    for r in mine:
        if _text(r.get("customer")):
            by_store.setdefault(_text(r.get("warehouse")), set()).add(_text(r["customer"]))
    return {r["name"]: by_store.get(_text(r.get("warehouse")), set()) for r in mine}


def store_offsets(stores: list, site_zone, day: datetime.date) -> dict:
    """{store: minutes to add to the site's clock} for a store whose own time zone (Warehouse ``custom_mpos_time_zone``,
    the till's receipts' zone) differs from the site's, on ``day``."""
    noon = datetime.datetime.combine(day, datetime.time(12))
    site = noon.replace(tzinfo=site_zone).utcoffset()
    out = {}
    for r in stores:
        name, zone = (r.get("name"), _text(r.get("custom_mpos_time_zone"))) if isinstance(r, dict) else (None, "")
        if not (name and zone):
            continue
        try:
            here = noon.replace(tzinfo=zoneinfo.ZoneInfo(zone)).utcoffset()
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            continue
        if here != site:
            out[name] = int((here - site).total_seconds() // 60)
    return out


def _hour_and_quarter(t, shift: int = 0) -> tuple[int, int] | None:
    """(hour, quarter 0 to 3) of a sale's ``posting_time`` (``9:05:01``, ``09:05:01.123456``), moved by ``shift``
    minutes to the store's own clock, or None."""
    parts = str(t or "").split(":")
    try:
        h, m = int(parts[0]), int(parts[1])
    except (ValueError, IndexError):
        return None
    if not (0 <= h < 24 and 0 <= m < 60):
        return None
    at = (h * 60 + m + shift) % 1440
    return at // 60, at % 60 // 15


def people_and_hours(sale_rows: list, tills: dict, cash: dict, offsets: dict | None = None) -> dict:
    """Who named the customer, and how busy each store's tills were, from the day's till sales one by one
    (``till``, ``terminal``, ``cashier``, ``customer``, ``posting_time``, ``is_return``).

    *Customer named*: a sale (never a refund) whose customer is not its till's cash customer nor blank, as a share of
    the sales, by store and cashier. *Till use*: the sales and refunds rung in each quarter of each hour of the store's
    own clock (``offsets``), by store, and how many tills rang in that hour: a till is the POS Terminal the sale names,
    else its POS Profile. Only counts are kept: no customer is written on the flash."""
    people: dict = {}
    hours: dict = {}
    for r in sale_rows:
        till = _text(r.get("till"))
        if till not in tills:              # another company's sale
            continue
        store = tills[till]
        if r.get("is_return") not in (1, "1", True):
            p = people.setdefault((store, _text(r.get("cashier"))), [0, 0])
            p[0] += 1
            customer = _text(r.get("customer"))
            if customer and customer not in cash.get(till, ()):
                p[1] += 1
        hq = _hour_and_quarter(r.get("posting_time"), (offsets or {}).get(store, 0))
        if hq:
            h = hours.setdefault((store, hq[0]), {"q": [0, 0, 0, 0], "tills": set()})
            h["q"][hq[1]] += 1
            h["tills"].add(_text(r.get("terminal")) or till)
    cashier_lines = [{"store": st, "cashier": who, "sales": v[0], "named": v[1], "capture": _pct(v[1], v[0])}
                     for (st, who), v in sorted(people.items())]
    by_store: dict = {}
    for (st, _), v in people.items():
        t = by_store.setdefault(st, [0, 0])
        t[0] += v[0]
        t[1] += v[1]
    hour_lines = []
    for (st, h), v in sorted(hours.items()):
        line = {"store": st, "hour": f"{h:02d}:00", "sales": sum(v["q"]), "tills": len(v["tills"])}
        line.update(zip(QUARTERS, v["q"]))
        hour_lines.append(line)
    sold = sum(v[0] for v in by_store.values())
    return {"cashier_lines": cashier_lines, "hour_lines": hour_lines,
            "store_capture": {st: _pct(v[1], v[0]) for st, v in by_store.items()},
            "capture": _pct(sum(v[1] for v in by_store.values()), sold)}


def not_closed(openings: list, closings: list, day: datetime.date) -> list[dict]:
    """The till days of ``day`` not closed, and every earlier till day still not closed: a till day whose closing is
    still Queued or Failed, or a till day still Open with no closing. A closing's merge leaves its till day Open until it
    succeeds (the merge marks it Queued, and only a merge that worked closes the till day), so the closing decides first.
    ``openings`` are POS Opening Entry rows (``name``, ``pos_profile``, ``user``, ``status``, ``period_start_date``, and
    ``custom_shift_start_on_terminal``: the till day's POS Terminal, which a suspend or a closing leaves in place);
    ``closings`` POS Closing Entry rows still Queued or Failed (``name``, ``status``, ``pos_opening_entry``)."""
    closing = {}
    for c in closings:
        if isinstance(c, dict) and c.get("pos_opening_entry"):
            closing[c["pos_opening_entry"]] = _text(c.get("status"))
    out = []
    for o in openings:
        if not isinstance(o, dict) or not o.get("name"):
            continue
        started = _text(o.get("period_start_date"))[:10]
        status = _text(o.get("status"))
        if closing.get(o["name"]) in NOT_CLOSED:
            why = NOT_CLOSED[closing[o["name"]]]
        elif status == "Open":
            why = WHY_OPEN
        else:
            continue
        if started > day.isoformat():         # opened after the day: not the day's
            continue
        out.append({"till": _text(o.get("pos_profile")),
                    "terminal": _text(o.get("custom_shift_start_on_terminal")),
                    "cashier": _text(o.get("user")),
                    "opened": _text(o.get("period_start_date"))[:19], "why": why, "opening_entry": o["name"]})
    return sorted(out, key=lambda r: (r["till"], r["opened"], r["opening_entry"]))


def _pct(part: float, whole: float) -> float | None:
    return round(part / whole * 100, 1) if whole else None


def _growth(now: float, before: float) -> float | None:
    return round((now - before) / before * 100, 1) if before else None


def _invoice_store(r: dict) -> str:
    """An invoice's store: its Set Source Warehouse; a credit note, which iVendNext makes with none, its invoice's."""
    return _text(r.get("store")) or _text(r.get("against_store")) or NO_STORE


def _r(x: float) -> float:
    return round(x, 6)          # the site rounds to its currency's places on save


def figures(day: datetime.date, company: str, currency: str, tills: dict, stores: set, till_rows: list,
            invoice_rows: list, ly_till_rows: list, ly_invoice_rows: list, tender_rows: list, targets: list,
            open_tills: list, sale_rows: list | None = None, cash: dict | None = None,
            offsets: dict | None = None) -> dict:
    """The report's fields and rows.

    ``till_rows``: POS Invoice sums by till and terminal (``till``: the POS Profile, ``terminal``, ``net``, ``tax``, ``gross``, ``count``); ``invoice_rows``: Sales
    Invoice sums by store (``store``, ``against_store``: the store of the invoice a credit note names, ``net``, ``count``); the same two for last year; ``tender_rows``: the Tender
    Collection Report's rows (``store``, ``pos``, ``tender``, ``sales``, ``refund``, ``net``); ``targets``: PP FLS Target
    rows (``store``, ``amount``, ``last_year``: the store's sales on last year's same weekday, imported for the days before
    iVendNext held any, ``name``, ``modified``) of the day, of which one a store counts (``one_a_day``); ``tills``: {till: store} of the company; ``stores``: the company's stores;
    ``sale_rows``, ``cash`` and ``offsets``: the day's till sales one by one, each till's cash customers and each store's
    clock against the site's (``people_and_hours``)."""
    by_store: dict = {}

    def store_row(s):
        return by_store.setdefault(s, {"store": s, "till_sales": 0.0, "invoice_sales": 0.0, "transactions": 0,
                                       "target": None, "last_year": 0.0, "ly_sold": False})

    by_till: dict = {}                 # (store, till): a till is the POS Terminal its sales name, else their POS Profile
    for r in till_rows:
        till = _text(r.get("till"))
        if till not in tills:              # another company's till
            continue
        s = store_row(tills[till])
        s["till_sales"] += _num(r.get("net"))
        s["transactions"] += int(_num(r.get("count")))
        line = by_till.setdefault((tills[till], _text(r.get("terminal")) or till), [0.0, 0.0, 0.0, 0])
        line[0] += _num(r.get("net"))
        line[1] += _num(r.get("tax"))
        line[2] += _num(r.get("gross"))
        line[3] += int(_num(r.get("count")))
    for r in invoice_rows:
        s = store_row(_invoice_store(r))
        s["invoice_sales"] += _num(r.get("net"))
        s["transactions"] += int(_num(r.get("count")))
    for r in ly_till_rows:
        till = _text(r.get("till"))
        if till in tills and _num(r.get("net")):
            s = store_row(tills[till])
            s["last_year"] += _num(r.get("net"))
            s["ly_sold"] = True
    for r in ly_invoice_rows:
        if _num(r.get("net")):
            s = store_row(_invoice_store(r))
            s["last_year"] += _num(r.get("net"))
            s["ly_sold"] = True
    targets, more = one_a_day(targets)
    for r in targets:
        store = _text(r.get("store"))
        if store in stores or store in by_store:
            s = store_row(store)
            s["target"], s["ly_imported"] = _num(r.get("amount")), _num(r.get("last_year"))
    more = [store for store, _ in more if store in by_store]
    for s in by_store.values():        # a chain's first year: last year's sales from before iVendNext, imported with
        if not s["ly_sold"] and s.get("ly_imported"):      # the target, count only where iVendNext holds none
            s["last_year"], s["ly_sold"] = s["ly_imported"], True

    ph = people_and_hours(sale_rows or [], tills, cash or {}, offsets)
    store_lines = []
    total = {"sales": 0.0, "till_sales": 0.0, "invoice_sales": 0.0, "target": 0.0, "on_target": 0.0, "last_year": 0.0,
             "lfl_sales": 0.0, "lfl_last_year": 0.0}
    for name in sorted(by_store):
        s = by_store[name]
        sales = s["till_sales"] + s["invoice_sales"]
        lfl = 1 if sales and s["ly_sold"] and name != NO_STORE else 0      # invoices with no store are not a store
        none = [w for w, there in (("no target", s["target"]), ("no last year", s["last_year"])) if not there]    # its share reads 0%
        store_lines.append({"store": name, "till_sales": _r(s["till_sales"]), "invoice_sales": _r(s["invoice_sales"]),
                            "sales": _r(sales), "target": _r(s["target"]) if s["target"] is not None else None,
                            "vs_target": _pct(sales, s["target"]) if s["target"] else None,
                            "last_year": _r(s["last_year"]), "vs_last_year": _growth(sales, s["last_year"]),
                            "like_for_like": lfl, "transactions": s["transactions"],
                            "capture": ph["store_capture"].get(name), "compared": ", ".join(none).capitalize()})
        total["sales"] += sales
        total["till_sales"] += s["till_sales"]
        total["invoice_sales"] += s["invoice_sales"]
        total["last_year"] += s["last_year"]
        if s["target"]:
            total["target"] += s["target"]
            total["on_target"] += sales
        if lfl:
            total["lfl_sales"] += sales
            total["lfl_last_year"] += s["last_year"]

    by_tender: dict = {}               # (store, tender) -> [takings, refunds]: a chain's stores, not its 750 tills
    for r in tender_rows:
        till = _text(r.get("pos"))
        if till not in tills:          # another company's till
            continue
        t = by_tender.setdefault((tills[till], _text(r.get("tender"))), [0.0, 0.0])
        t[0] += _num(r.get("net"))     # the money kept: the report takes the change given off the cash itself (26.12.0)
        t[1] += _num(r.get("refund"))
    tender_lines = [{"store": st, "tender": tn, "takings": _r(v[0]), "refunds": _r(v[1])}
                    for (st, tn), v in sorted(by_tender.items())]
    takings = sum(v[0] for v in by_tender.values())
    till_lines = [{"store": st, "till": tl, "sales": _r(v[0]), "tax": _r(v[1]), "gross": _r(v[2]), "transactions": v[3]}
                  for (st, tl), v in sorted(by_till.items())]
    mine = []                          # each till day of the company's tills, named by its terminal, else its profile
    for t in open_tills:
        if t["till"] in tills:
            mine.append({**{k: v for k, v in t.items() if k != "terminal"}, "store": tills[t["till"]],
                         "till": _text(t.get("terminal")) or t["till"]})
    mine.sort(key=lambda r: (r["store"], r["till"], r["opened"], r["opening_entry"]))

    out = {"flash_date": day.isoformat(), "company": company, "currency": currency,
           "sales": _r(total["sales"]), "till_sales": _r(total["till_sales"]),
           "invoice_sales": _r(total["invoice_sales"]), "target": _r(total["target"]),
           "vs_target": _pct(total["on_target"], total["target"]), "last_year": _r(total["last_year"]),
           "vs_last_year": _growth(total["sales"], total["last_year"]), "lfl_sales": _r(total["lfl_sales"]),
           "lfl_last_year": _r(total["lfl_last_year"]), "vs_lfl": _growth(total["lfl_sales"], total["lfl_last_year"]),
           "takings": _r(takings), "tills_not_closed": len(mine),
           "stores": sum(1 for s in store_lines if s["sales"] and s["store"] != NO_STORE),
           "capture": ph["capture"], "store_lines": store_lines, "till_lines": till_lines,
           "tender_lines": tender_lines, "open_tills": mine, "cashier_lines": ph["cashier_lines"],
           "hour_lines": ph["hour_lines"]}
    out["summary"] = summary_of(out) + more_than_one(more)
    return out


def _money(x: float) -> str:
    return f"{x:,.2f}"


def summary_of(f: dict) -> str:
    """The flash in one paragraph: the e-mail's words and the list's."""
    cur = f.get("currency") or ""
    s = f"Sales {_money(f['sales'])} {cur}".rstrip() + f" in {f['stores']} store{'' if f['stores'] == 1 else 's'}" if f["sales"] or f["stores"] else "Nothing was sold this day"
    if f["invoice_sales"]:
        s += f" (till {_money(f['till_sales'])}, invoices {_money(f['invoice_sales'])})"
    parts = []
    if f["vs_target"] is not None:
        parts.append(f"{f['vs_target']:g}% of target")
    if f["vs_last_year"] is not None:
        parts.append(f"{f['vs_last_year']:+g}% on last year")
    if f["vs_lfl"] is not None:
        parts.append(f"{f['vs_lfl']:+g}% like-for-like")
    s += (": " + ", ".join(parts) if parts else "") + "."
    if f.get("capture") is not None:
        s += f" A customer was named on {f['capture']:g}% of till sales."
    n = f["tills_not_closed"]
    if n:
        names = ", ".join(f"{t['till']} ({t['why'].lower()})" for t in f["open_tills"][:5])
        more = f" and {n - 5} more" if n > 5 else ""
        s += f" {n} till{' was' if n == 1 else 's were'} not closed: {names}{more}."
    else:
        s += " Every till was closed."
    return s


def _same(a, b) -> bool:
    if isinstance(a, (int, float)) or isinstance(b, (int, float)):     # the site keeps a blank number as 0
        return abs(_num(a) - _num(b)) < 0.005
    return (a or "") == (b or "")


def changed(doc: dict, new: dict) -> bool:
    """Whether the new figures differ from the record's (so an unchanged pass writes nothing, and the Version log keeps
    only real changes). A field a later version added that the record does not have is left out: a retailer still on the earlier one has no place
    for it, and its flash would otherwise be written again every hour."""
    for k in FIGURES:
        if (k in doc or k not in LATER) and not _same(doc.get(k), new.get(k)):
            return True
    for k in TABLES:
        if k not in doc and k in LATER:
            continue
        old, now = doc.get(k) or [], new.get(k) or []
        if len(old) != len(now):
            return True
        for o, n in zip(old, now):
            if any(not _same(o.get(c), v) for c, v in n.items() if c in o or c not in LATER):
                return True
    return False


def next_version(doc: dict) -> dict:
    """The first work-out after an approval is the next version: {version, the marks taken off} to write, else {}. The
    workflow writes the mark, so a flash that the retailer's own steps brought back to *Draft* is the next version too,
    never the approved one written over."""
    marked = doc.get(MARK) in (WAS_APPROVED, WAS_REOPENED)      # a site before 0.3 has no such field: only ``reopened``
    if not marked and doc.get("reopened") not in (1, "1", True):
        return {}
    return {"flash_version": int(_num(doc.get("flash_version")) or 1) + 1, "reopened": 0, **({MARK: ""} if marked else {})}
