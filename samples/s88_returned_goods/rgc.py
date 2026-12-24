"""S88 — *Returned goods check*: the pure core (no network), shared by the service and its tests.

Each returns store has one open *Returned goods sheet*. For each item there, and each lot or serial number where it has them:

    pieces on the sheet = what the store holds − what waits to leave it

*Waits to leave* is the lines of draft stock entries that name one of the app's sheets, and the decided rows of a sheet already
sent on whose draft is not made yet. The till's returns only add the detail: which return a piece came from, when, and why.
The count is the stock's; the name beside a piece is a best reading, since two like pieces with no serial number are the same.

A row is a dict with the fields of the record *Returned goods piece*. The names follow the app's prefix (``use_prefix``).
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import html
import re
import time

PREFIX = "PP RGC"
SHEET = PIECE = CHECKER = INTEGRATION = APP_ID = LINK = OPEN = SENT = ""
MOVE = "Send on"                    # the hidden checked_move, between a checked sheet and its step to Sent on
SKEW_S = 300                        # a press stamped further than this from our clock is refused (a replay window)
MOST_ROWS = 200                     # rows nobody has worked on that a sheet lists
BACK_DAYS = 180                     # how far back a return is looked for
SHELF, REPAIR, SUPPLIER, WRITE_OFF = "Back to shelf", "Repair", "Back to supplier", "Write off"
DRAFTED, MOVED, NOT_MOVED = "Drafted", "Moved", "Not moved"
OTHER_WAY, EMPTIES = "Came in another way, before {0}", "Returnable container"    # the day it was first listed, never a wrong date
LOOKING = "The return is added within 5 minutes"                 # a press that ran out of time to look: the next pass names it
TRANSFER, OFF = "Material Transfer", "Write-off (damaged)"      # the stock entry types; the second is the product's own
PLACES = 6
CRUMB = 0.01                        # a weight the site rounded as it posted: 0.345 kg came back and the store holds 0.35
SITS = {"item", "item_name", "qty", "uom", "serial_or_lot", "reason", "return_no", "here_since", "till_line", "serial_no", "lot", "home_store"}
TYPED = {"finding", "note"}                                     # what a person typed that travels with a piece not sent on: never where
                                                                # it was going, or another outcome would send it there
ROW = (*sorted(SITS), "outcome", *sorted(TYPED), "goes_to", "result", "draft", "not_moved_because", "settled")


def use_prefix(prefix: str) -> None:
    """Every name from the app's prefix: PP RGC (the kit's sample) or IVENDNEXT RGC (the App library's app)."""
    global PREFIX, SHEET, PIECE, CHECKER, INTEGRATION, APP_ID, LINK, OPEN, SENT
    PREFIX = prefix.strip().upper()
    SHEET, PIECE, CHECKER, INTEGRATION, OPEN, SENT = (f"{PREFIX} {s}" for s in ("Sheet", "Piece", "Checker", "Integration", "Open", "Sent on"))
    APP_ID = PREFIX.lower().replace(" ", "_")
    LINK = f"{APP_ID}_sheet"        # the app's field on Stock Entry


use_prefix(PREFIX)


# ---- the press -----------------------------------------------------------------------------------------------------

def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the press is the retailer's, else why not. The signature is base64 HMAC-SHA256 of
    ``<timestamp>.<raw body>`` with the subscription's secret (the installer handed it back once)."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit()) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    return "" if hmac.compare_digest(want, sig.encode()) else "the signature does not match"


def record_of_press(body: dict) -> str:
    """The pressed sheet's name, or ``ValueError``. One sheet a press."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list) or len(ctx["records"]) != 1:
        raise ValueError("one sheet a press")
    rec = ctx["records"][0]
    if not isinstance(rec, dict) or rec.get("doctype") != SHEET or not isinstance(rec.get("name"), str) or not rec["name"]:
        raise ValueError("not a returned goods sheet")
    return rec["name"]


def message(body: str, level: str = "success") -> dict:
    """The answer in the extension point's closed vocabulary (body at most 280)."""
    return {"message": {"title": "Returned goods", "body": cut(body, 280), "level": level}, "refresh": True}


# ---- small readers -------------------------------------------------------------------------------------------------

def text(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def num(v) -> float:
    try:
        return round(float(v or 0), PLACES)
    except (TypeError, ValueError):
        return 0.0


def cut(s: str, most: int) -> str:
    return s if len(s) <= most else s[:most - 1].rstrip() + "…"


def plain(words) -> str:
    """The site's own words on a refusal, as a sentence with no markup."""
    s = html.unescape(re.sub(r"<[^>]*>", " ", re.sub(r"<br\s*/?>", ". ", str(words or ""))))
    return re.sub(r"\s*([.,:;])(\s*\.)*", r"\1", re.sub(r"\s+", " ", s)).strip()


def day(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def day_words(d) -> str:
    d = day(d)
    return f"{d.day} {d:%b %Y}" if d else ""


def g(x: float) -> str:
    return f"{num(x):.6f}".rstrip("0").rstrip(".")


def pieces(n: float) -> str:
    return "1 piece" if num(n) == 1 else f"{g(n)} pieces"


def count(rows: list) -> float:
    """How many pieces ``rows`` are, for a sentence: something weighed is one piece, whatever it weighs."""
    return num(sum(num(r.get("qty")) if num(r.get("qty")).is_integer() else 1 for r in rows))


def names(words: list, most: int = 3) -> str:
    words = words if len(words) <= most else [*words[:most], f"{len(words) - most} more"]
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}" if words else ""


def serials(v) -> list[str]:
    return [s.strip() for s in re.split(r"[\n,]", v or "") if s.strip()] if isinstance(v, str) else []


# ---- one piece -----------------------------------------------------------------------------------------------------

def key(r: dict) -> tuple:
    return text(r.get("item")), text(r.get("serial_no")), text(r.get("lot"))


def touched(r: dict) -> bool:
    """A person worked on it, or it came back with the site's words: it stays on the sheet."""
    return any(text(r.get(f)) for f in ("outcome", "finding", "note", "not_moved_because"))


def add(sums: dict, k: tuple, n: float) -> None:
    sums[k] = num(sums.get(k, 0) + n)


def of(rows: list) -> dict:
    """{piece's key: quantity} of ``rows``."""
    out: dict = {}
    for r in rows:
        add(out, key(r), num(r.get("qty")))
    return out


def left(held: dict, waiting: dict) -> dict:
    return {k: max(num(held.get(k, 0) - waiting.get(k, 0)), 0.0) for k in {*held, *waiting}}


# ---- the list ------------------------------------------------------------------------------------------------------

def carried(r: dict) -> dict:
    """A row nobody decided, or a piece whose stock entry came to nothing, on the store's next sheet: its return, date,
    finding and note stay with it; its outcome is asked again."""
    out = {f: r.get(f) for f in (*SITS, *TYPED) if r.get(f) not in (None, "")}
    if r.get("not_moved_because"):
        out["not_moved_because"] = r["not_moved_because"]
    return out


def looking(r: dict) -> bool:
    return r.get("return_no") == LOOKING


def oldest_first(r: dict) -> tuple:
    """Goods with no return named are older than any that name one."""
    return bool(text(r.get("till_line"))), str(r.get("here_since") or "")


def trim(rows: list, free: dict) -> tuple[list, dict]:
    """(the rows, what is still to be listed): a piece with more rows than there is loses undecided ones, untouched ones
    first, oldest first. A decided row stays, and *Send on* says it is too much."""
    have, rows, missing = of(rows), [dict(r) for r in rows], {}
    for k in {*have, *free}:
        over = num(have.get(k, 0) - free.get(k, 0))
        if over < 0:
            missing[k] = -over
            continue
        for r in sorted((r for r in rows if key(r) == k and not text(r.get("outcome"))), key=lambda r: (touched(r), oldest_first(r))):
            if over <= 0:
                break
            less = min(over, num(r.get("qty")))
            r["qty"], over = num(num(r.get("qty")) - less), num(over - less)
    return [r for r in rows if num(r.get("qty")) > 0 or text(r.get("outcome"))], missing


def name(rows: list, missing: dict, units: dict | None, items: dict, lots: dict, today: datetime.date) -> list:
    """``rows`` and, for each piece in ``missing``, new ones: from the newest return on (``units``: {key: [{till_line, return_no,
    here_since, reason, home_store, qty}]}, what was sent on or is listed already taken off), and the rest as goods that came in
    another way. An untouched row of the same return takes the pieces in. ``units`` None: they were not read in time (``LOOKING``)."""
    rows, late, units = [dict(r) for r in rows], units is None, units or {}

    def found(k: tuple, want: float) -> list:
        out = []
        for u in units.get(k, []):
            n = min(want, num(u["qty"]))
            if n > 0 and num(u["qty"]) >= CRUMB:            # less is what a rounded weight left of an earlier return
                out.append({**{f: u.get(f) or "" for f in ("till_line", "return_no", "here_since", "reason", "home_store")}, "qty": n})
                u["qty"], want = num(u["qty"] - n), num(want - n)
        if out and want < CRUMB * len(out):
            out[-1]["qty"] = num(out[-1]["qty"] + want)
        elif want > 0:
            out.append({"till_line": "", "return_no": EMPTIES if (items.get(k[0]) or {}).get("container") else LOOKING if late else OTHER_WAY.format(day_words(today)), "qty": want})
        return out

    for r in [r for r in rows if looking(r) and not late]:      # somebody worked on it before its returns were found: a row for each
        first, *more = found(key(r), num(r.get("qty")))
        r.update(first)
        rows += [{**{f: v for f, v in r.items() if f != "name"}, **f} for f in more]
    for k, want in sorted(missing.items()):
        item = items.get(k[0]) or {}
        mine = [r for r in rows if key(r) == k]
        if mine and want < CRUMB:
            mine[0]["qty"] = num(num(mine[0].get("qty")) + want)
            continue
        for f in found(k, want):
            same = next((r for r in rows if key(r) == k and (text(r.get("till_line")), r.get("return_no")) == (f["till_line"], f["return_no"]) and not touched(r)), None)
            if same:
                same["qty"] = num(num(same.get("qty")) + f["qty"])
            else:
                rows.append({"item": k[0], "serial_no": k[1], "lot": k[2], "item_name": item.get("item_name") or k[0], "uom": item.get("uom") or "", **f})
    for r in rows:
        r["serial_or_lot"] = lot_words(r, lots)
    return rows


def lot_words(r: dict, lots: dict) -> str:
    """The mark comes first: the column cuts a long number."""
    lot = text(r.get("lot"))
    said = {"recalled": "Recalled", "expired": "Expired"}.get((lots.get(lot) or {}).get("is") or "", "")
    return " · ".join(x for x in (said, text(r.get("serial_no")), lot) if x)


def listed(rows: list) -> tuple[list, int]:
    """(the rows a sheet lists, in item order, and how many are left out): every row a person touched, and the newest others."""
    mine, rest = [r for r in rows if touched(r)], [r for r in rows if not touched(r)]
    rest.sort(key=oldest_first, reverse=True)
    shown = mine + rest[:MOST_ROWS]
    shown.sort(key=lambda r: (text(r.get("item_name")).lower(), *key(r), str(r.get("here_since") or ""), text(r.get("till_line"))))
    return shown, max(len(rest) - MOST_ROWS, 0)


def top_line(shown: int, more: int, held: dict, drafts: list, items: dict, cashier_picks: bool) -> str:
    """What the person should know first. ``drafts``: [{draft, key, qty}], the lines that wait to leave the store."""
    said = [f"{shown} of {shown + more} rows shown, the newest."] if more else []
    asked: dict = {}
    for d in drafts:
        add(asked.setdefault(d["key"], {}), d["draft"], d["qty"])
    for k, by in sorted(asked.items()):
        total, has = num(sum(by.values())), max(held.get(k, 0), 0)
        if total > has:
            what = (items.get(k[0]) or {}).get("item_name") or k[0]
            who = sorted(by)
            asks = f"Draft {who[0]} asks for {g(total)} {what}" if len(who) == 1 else f"Drafts {names(who)} ask for {g(total)} {what} together"
            put = "Correct that line on the draft and save" if has else "Take that line off and save, or delete the draft if it has no other"
            said.append(f"{asks} and the store holds {g(has) if has else 'none'}. {put}, then press Refresh list.")
    if cashier_picks:
        said.append("Only returns the cashier marks Not for sale come here. To check every return, tick Every return starts as Not for sale on the "
                    "till's POS Profile.")
    return "\n".join(said)


# ---- Send on -------------------------------------------------------------------------------------------------------

def decided(rows: list) -> list:
    return [r for r in rows if text(r.get("outcome"))]


def with_stores(rows: list, last: dict, shelf: str) -> list:
    """The rows, each decided one with the store it goes to: the person's own pick, else the till that took the return (*Back to
    shelf*), else the store last picked for that outcome. A write-off goes nowhere."""
    out = []
    for r in rows:
        r, o = dict(r), text(r.get("outcome"))
        if o and looking(r):
            r["return_no"] = None           # it goes before its return was found: a promise is no return
        if o == WRITE_OFF:
            r["goes_to"] = None
        elif o and not text(r.get("goes_to")):
            r["goes_to"] = (text(r.get("home_store")) or shelf if o == SHELF else last.get(o)) or None
        out.append(r)
    return out


def problem(rows: list, free: dict, drafted: dict, lots: dict, stores: dict, store: dict, expired_may_move: bool) -> str:
    """The first thing that stops *Send on*, in the order of the sheet's rows, or ``""``. ``rows`` as ``with_stores`` gives them;
    ``drafted``: what waits in stock entries not submitted; ``store``: the returns store's {name, company}."""
    mine = [(r.get("idx") or i, r) for i, r in enumerate(rows, 1) if text(r.get("outcome"))]
    if not mine:
        return "Pick an outcome for at least one piece."
    for i, r in mine:
        o, to, lot = r["outcome"], text(r.get("goes_to")), text(r.get("lot"))
        if not text(r.get("item")):
            return f"Row {i} names no item. Remove it: the list follows the stock the store holds."
        if num(r.get("qty")) <= 0:
            return f"Row {i}: type how many, or clear its outcome."
        if (lots.get(lot) or {}).get("is") == "recalled":
            return f"Row {i}: lot {lot} is recalled and can't be sent on from here. Clear its outcome."
        if o != SHELF and not text(r.get("finding")):
            return f"Row {i}: say what you found."
        if o == WRITE_OFF:
            continue
        if not to:
            return f"Row {i}: pick the store it goes to."
        w = stores.get(to) or {}
        if to == store["name"] or not w or w.get("company") != store["company"] or num(w.get("is_group")) or num(w.get("disabled")):
            return f"Row {i}: pick a store of {store['company']}, other than this one."
        if (lots.get(lot) or {}).get("is") == "expired" and not num(w.get("is_rejected_warehouse")) and not expired_may_move:
            return f"Row {i}: lot {lot} has expired. Write it off, or pick a store ticked Is Rejected Warehouse."
    want: dict = {}
    for i, r in mine:
        want.setdefault(key(r), []).append((i, num(r["qty"]), r))
    for k, got in want.items():
        n, has = num(sum(q for _, q, _ in got)), free.get(k, 0)
        if n > has:
            at = f"row {got[0][0]}" if len(got) == 1 else f"rows {names([str(i) for i, _, _ in got], 9)}"
            what = " ".join(x for x in (text(got[0][2].get("item_name")) or k[0], k[1] or k[2]) if x)
            more = f" {g(drafted[k])} more {'waits' if drafted[k] == 1 else 'wait'} in stock entries not submitted yet." if drafted.get(k) else ""
            if not has:
                return f"{what} ({at}): you picked {g(n)} and none is free to send. Clear its outcome.{more}"
            return f"{what} ({at}): you picked {g(n)} and only {g(has)} {'is' if has == 1 else 'are'} free to send. Lower to {g(has)}, then press Send on again.{more}"
    return ""


def drafts_of(sheet: str, store: str, company: str, rows: list) -> list:
    """The stock entries for a sheet's decided rows with no Result yet: one for each store the goods go to, then one write-off. Each
    is (its store, or "" for the write-off; the body; the rows). No rate and no date: the site takes both at the submit."""
    by: dict = {}
    for r in rows:
        if text(r.get("outcome")) and not text(r.get("result")):
            by.setdefault("" if r["outcome"] == WRITE_OFF else text(r.get("goes_to")), []).append(r)
    out = []
    for to in sorted(by, key=lambda s: (not s, s)):
        lines = []
        for r in by[to]:
            line = {"item_code": r["item"], "qty": num(r["qty"]), "uom": r.get("uom"), "stock_uom": r.get("uom"), "conversion_factor": 1, "s_warehouse": store,
                    "use_serial_batch_fields": 1}
            line.update({f: v for f, v in (("t_warehouse", to), ("serial_no", text(r.get("serial_no"))), ("batch_no", text(r.get("lot")))) if v})
            lines.append(line)
        said = "\n".join(f"{g(r['qty'])} × {r.get('item_name') or r['item']}: {', '.join(x for x in (text(r.get('finding')), text(r.get('return_no'))) if x)}" for r in by[to])
        out.append((to, {"stock_entry_type": TRANSFER if to else OFF, "purpose": TRANSFER if to else "Material Issue", "company": company, LINK: sheet,
                         "remarks": f"{sheet}\n{said}", "items": lines}, by[to]))
    return out


def sent_words(done: list, refused: list, titles: dict, new: str, there: float) -> str:
    """*Send on*'s answer. ``done``: [(store or "", quantity)]; ``refused``: [(store or "", quantity, the site's words)]."""
    def where(to, n):
        return f"{g(n)} to {titles.get(to) or to}" if to else f"{g(n)} written off"
    n = len(done)
    head = f"{'1 stock entry' if n == 1 else f'{n} stock entries'} drafted"
    if not refused:
        rest = f"{pieces(there)} {'is' if there == 1 else 'are'} on your new sheet, {new}." if there else f"Your new sheet, {new}, is empty."
        said, submit = f"{head}: {names([where(*d) for d in done], 4)}. {{}}{rest}", f"Submit {'it' if n == 1 else 'them'} to move the stock. "
        return said.format(submit if len(said) - 2 + len(submit) <= 280 else "")
    to, qty, words = refused[0]
    what = f"The one to {titles.get(to) or to}" if to else "The write-off"
    also = f" So {'was' if len(refused) == 2 else 'were'} {len(refused) - 1} more." if len(refused) > 1 else ""
    front = f"{head}. " if n else "No stock entry was drafted. "
    mid, end = f"{what} was not: ", f"{also} {'Its' if len(refused) == 1 else 'Their'} {pieces(sum(q for _, q, _ in refused))} {'is' if sum(q for _, q, _ in refused) == 1 else 'are'} on your new sheet, {new}."
    words = cut(plain(words).rstrip("."), max(280 - len(front) - len(mid) - len(end) - 1, 20))
    return f"{front}{mid}{words}{'' if words.endswith('…') else '.'}{end}"


def state_words(sheet: dict) -> str:
    """The sheet's state as Desk shows it: the app's own without its prefix, the retailer's as they named it."""
    return str(sheet.get("workflow_state") or OPEN).removeprefix(PREFIX + " ")[:40]
