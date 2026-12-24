"""S90 — *Digital codes*: what the app knows without asking anybody (standard library only, nothing of the web).

The names of its records; which batch sells first; what a receipt prints; what a damaged load looks like; what the night's
check finds. The rule that a code is given once and to one line is the service's (``service/app.py``): it lives in the order
of its reads and writes.
"""

from __future__ import annotations

import datetime
import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

PREFIX = "PP DGC"
BATCH = CODE = SALE = REQUEST = STOCK = CHECK = ""


def use_prefix(prefix: str) -> None:
    """The record types of this copy of the app: the sample's ``PP DGC``, the App library's ``IVENDNEXT DGC``, or your own."""
    global PREFIX, BATCH, CODE, SALE, REQUEST, STOCK, CHECK
    PREFIX = prefix
    BATCH, CODE, SALE, REQUEST, STOCK, CHECK = (f"{prefix} {n}" for n in (
        "Code Batch", "Digital Code", "Code Sale", "Code Refund Request", "Code Stock", "Daily Check"))


use_prefix(PREFIX)

# a code's states, a sold line's, and the mark the request's workflow leaves (never a state's name: the retailer may add states)
AVAILABLE, ISSUED, SET_ASIDE, REFUND_ASKED, CANCELLED = "Available", "Issued", "Set aside", "Refund asked", "Cancelled"
CLAIMING, REFUSED, CANCEL_ASKED = "Waiting", "Refused", "Cancel asked"
BLOCKED, NOT_BLOCKED = "Blocked", "Not blocked"

# The words a cashier reads. The till writes a refused line as "Head office could not issue <item>: <reason>. Refund this
# line.", so a reason is a phrase with no full stop. A cancel's sentence is shown alone, for about four seconds.
NONE_LEFT, NOT_FACE, WAS_CANCELLED = "none are left", "its price is not the code's face value", "its code was cancelled"
BLOCK_FIRST = "Head office must have this code blocked first. They have been told. Press Cancel code again later."
CANNOT_BLOCK = "No refund: the vendor can't block this code. Tell the customer."
ON_ITS_WAY = "This code may be on its way. On the sale, press Finish the receipt, then Try again. If it is refused, refund the line."

LINE_MAX = 48                       # characters the till prints on one line
WARN_BELOW = 20
LOOK = 50                           # codes of a load the pass reads
CHECK_DAYS = 3                      # nights a day's sales are checked again: a line may get its code late
WHERE_LINES, DIFFER_LINES = 10, 40
STAMP = "%Y-%m-%d %H:%M:%S"


# ── the till's call ──

def read(body) -> dict:
    """What the service uses of the till's call, or ValueError. The customer's id is in the call and is not read."""
    ctx = body.get("context") if isinstance(body, dict) else None
    if not isinstance(ctx, dict) or ctx.get("call") not in ("issue", "void"):
        raise ValueError("not a fulfil call")
    key = ctx.get("idempotency_key")
    if not isinstance(key, str) or not 3 <= len(key) <= 140:
        raise ValueError("no key")
    if ctx["call"] == "void":
        return {"call": "void", "key": key, "ref": bool(ctx.get("ref")), "sale": str(ctx.get("invoice") or "")}
    line = ctx.get("line")
    if not isinstance(line, dict) or not all(isinstance(v, int) and not isinstance(v, bool) for v in (
            ctx.get("currency_exponent"), line.get("face_minor"), line.get("amount_minor"))) or not all(
            isinstance(v, str) and v for v in (ctx.get("invoice"), ctx.get("currency"), line.get("item_code"))):
        raise ValueError("the line is not whole")
    exponent = ctx["currency_exponent"]
    return {"call": "issue", "key": key, "sale": ctx["invoice"], "line": key.rpartition(":")[2], "store": str(ctx.get("store") or ""),
            "item": line["item_code"], "currency": ctx["currency"], "exponent": exponent, "face_minor": line["face_minor"],
            "face_value": line["face_minor"] / 10 ** exponent, "amount": line["amount_minor"] / 10 ** exponent}


def num(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def minor(value, exponent: int) -> int:
    """A money value in whole minor units, as the till counts it."""
    try:
        return int((Decimal(str(value or 0)) * 10 ** exponent).to_integral_value(ROUND_HALF_UP))
    except InvalidOperation:
        return -1


def is_face(batch: dict, line: dict) -> bool:
    """A code is given only when the line's own list price is the batch's face value, in the same money."""
    return batch.get("currency") == line["currency"] and minor(batch.get("face_value"), line["exponent"]) == line["face_minor"]


# ── which batch sells, and what the receipt prints ──

def in_date(batch: dict, today: str) -> bool:
    return not batch.get("use_by") or str(batch["use_by"]) >= today


def sells(batch: dict, today: str) -> bool:
    """May this batch sell today? Not one that was stopped, is past its date, or that the pass has not looked at yet."""
    return not num(batch.get("stop_selling")) and in_date(batch, today) and bool(batch.get("looked_until"))


def in_order(batches: list, today: str) -> list:
    """The batches that may sell, the earliest use-by date first, those with none last, then the oldest."""
    return sorted((b for b in batches if sells(b, today)), key=lambda b: (str(b.get("use_by") or "9999-12-31"), str(b.get("creation") or ""), b["name"]))


def plain(value, most: int = LINE_MAX) -> str:
    """``value`` trimmed if the till would print it, else "". One line it would not print refuses the whole answer, after the
    code was claimed. The same rule as the till's: no angle bracket, no control, private or direction character."""
    text = value.strip() if isinstance(value, str) else ""
    if not 1 <= len(text) <= most or set(text) & set("<>\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"):
        return ""
    return "" if any(unicodedata.category(c) in ("Cc", "Zl", "Zp", "Co", "Cs") for c in text) else text


def right_length(code: dict, batch: dict) -> bool:
    """A code to sell: as long as its batch says, and one the till can print."""
    return len(str(code.get("code") or "")) == int(num(batch.get("code_length"))) and bool(plain(code.get("code")))


def answer(code: dict, batch: dict) -> dict:
    """The till's answer for a code that was given: ``ref`` is its record's name, never the code."""
    lines = [plain(code["code"]), plain(f"Serial {code.get('serial') or ''}") if plain(code.get("serial")) else "",
             f"Use by {batch['use_by']}" if batch.get("use_by") else "", *(plain(batch.get(f"how_{n}")) for n in (1, 2, 3))]
    return {"verdict": "issued", "ref": code["name"], "lines": [x for x in lines if x]}


def refuse(reason: str) -> dict:
    return {"verdict": "refuse", "reason": reason}


# ── a load ──

_AGAIN = "Have an administrator delete this batch's Available codes, load the file again with the code column as text, then untick Stop selling."
_EXPONENT = re.compile(r"\d+(,\d+)?E[+-]\d+", re.I)       # with its sign: a vendor's own code may be 1204E6 and more letters


def look(values: list, length: int) -> str:
    """What is wrong with a load, from its newest codes, in words that say what to do next; "" when it may sell."""
    n = len(values)
    wrong = sum(len(v) != length for v in values)
    long_ones = [v for v in values if len(v) >= 16 and v.isdigit()]
    if any(_EXPONENT.fullmatch(v) for v in values):
        return f"A code of this load reads as a number a spreadsheet shortened (with an E in it). {_AGAIN}"
    if len(long_ones) >= 10 and all(v.endswith("0") for v in long_ones):
        return f"Every long code of this load ends in 0: a spreadsheet changes the last digits of a number longer than 15 digits. {_AGAIN}"
    if n and wrong == n:
        return (f"None of the {n} codes looked at has {length} characters. If the codes are right, correct Code length, then untick Stop "
                f"selling. If a spreadsheet changed them: {_AGAIN[0].lower()}{_AGAIN[1:]}")
    if wrong:
        return f"{wrong} of the {n} codes looked at do not have {length} characters: a spreadsheet drops the zeros a code starts with. {_AGAIN}"
    return ""


ODD_CODE = ("A code of another length than Code length came up for sale and was set aside. Count the characters on the vendor's copy: "
            "correct Code length if it is wrong, and the code sells again; else ask the vendor for another code.")


# ── the counts and the price ──

COUNTS = {AVAILABLE: "left_now", ISSUED: "given", REFUND_ASKED: "refund_asked", CANCELLED: "cancelled", SET_ASIDE: "set_aside"}
PAST = "expired"                    # Available codes of a batch past its date: never written on a code, so a corrected date sells again


def nothing() -> dict:
    return dict.fromkeys((*COUNTS.values(), PAST), 0)


def counts(groups: list, batches: dict, today: str) -> dict:
    """{item: (its six counts, how many of them may sell today)} from the codes counted by batch, item and status."""
    out: dict = {}
    for g in groups:
        if not g.get("item") or g.get("status") not in COUNTS:
            continue
        six, free = out.setdefault(g["item"], (nothing(), [0]))
        n, b = int(num(g.get("codes"))), batches.get(g["batch"]) or {"stop_selling": 1}
        six[PAST if g["status"] == AVAILABLE and not in_date(b, today) else COUNTS[g["status"]]] += n
        if g["status"] == AVAILABLE and sells(b, today):
            free[0] += n
    return {item: (six, free[0]) for item, (six, free) in out.items()}


THREE_PLACES = {"BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"}


def places(currency: str) -> int:
    return 3 if currency in THREE_PLACES else 2


def where(told: list, face, currency: str) -> str:
    """The tills' prices that are not the face value, one line each. ``told``: (price list, store, price, its money)."""
    odd = [f"{pl}, {store}: " + (f"{num(rate):.{places(money)}f} {money}" if num(rate) else "no price")
           for pl, store, rate, money in sorted(told, key=lambda t: (str(t[0]), str(t[1])))
           if money != currency or minor(rate, 3) != minor(face, 3)]
    if not odd:
        return ""
    more = [f"and {len(odd) - WHERE_LINES} more"] if len(odd) > WHERE_LINES else []
    return "\n".join([f"The codes' face value is {num(face):.{places(currency)}f} {currency}.", *odd[:WHERE_LINES], *more])


# ── the night's check ──

def paid(line: dict, currency: str) -> float:
    """What the customer paid for the line. A discount on the whole sale leaves the line's amount as it was and spreads its own
    share over the lines, before tax; so the line is cut in the proportion its amount before tax was."""
    net, share = num(line.get("net")), num(line.get("share"))
    return round(num(line["amount"]) * net / (net + share), places(currency)) if share and net + share else num(line["amount"])


NEVER_GIVEN = (REFUSED, CANCELLED)


NO_DAY = {"sold_lines": 0, "codes_given": 0, "lines_refused": 0, "lines_waiting": 0, "returned_lines": 0, "below_lines": 0, "below_total": 0.0, "currency": ""}


def day_check(lines: list, sales: dict, codes: dict, marks: dict, since: dict, unbooked: list, strays: list, now: str) -> dict:
    """{(item, day): the *Daily code check* it should show}, for the days with something to show.

    ``lines``: the till's lines of code items; ``sales``: *Code sale* by line key, and by its line; ``codes``: a code's status
    by its record's name; ``marks``: a refund request's mark by the code's record; ``since``: when each item became a code
    item; ``unbooked``: Code sales whose sale has no such line; ``strays``: codes no Code sale holds."""
    out: dict = {}
    late = (datetime.datetime.strptime(now[:19], STAMP) - datetime.timedelta(days=1)).strftime(STAMP)

    def day(item, date):
        return out.setdefault((item, str(date)[:10]), {**NO_DAY, "differs": []})

    def loose(sale):
        """Money went back, or the sale is gone, and a customer may still hold its code."""
        return (sale and sale["state"] not in NEVER_GIVEN and marks.get(sale.get("digital_code")) != BLOCKED)
    for r in lines:
        back = bool(num(r["is_return"]))
        sale = sales.get(r["returned_line"]) if back else sales.get(f"{r['invoice']}:{r['line']}")
        if not sale and str(r["creation"])[:19] < str(since.get(r["item"]) or "9999")[:19]:
            continue                                                        # sold before it was a code item
        d = day(r["item"], r["day"])
        key = sale["line_key"] if sale else f"{r['invoice']}:{r['line']}"
        if back:
            if r["docstatus"] == 1:
                d["returned_lines"] += 1
                if loose(sale):
                    d["differs"].append(f"{key}: returned, and the vendor has not blocked its code.")
            continue
        if r["docstatus"] != 1:
            if loose(sale):
                d["differs"].append(f"{key}: the sale was cancelled, and the vendor has not blocked its code.")
            continue
        d["sold_lines"] += 1
        state = sale["state"] if sale else CLAIMING
        if state in (ISSUED, CANCEL_ASKED) or (state == CANCELLED and codes.get(sale.get("digital_code")) == CANCELLED):
            d["codes_given"] += 1
            short = round(num(sale.get("face_value")) - paid(r, sale.get("currency") or ""), 3)
            if state != CANCELLED and short > 0.005:
                d["below_lines"] += 1
                d["below_total"] = round(d["below_total"] + short, 3)
                d["currency"] = sale.get("currency") or ""
        elif state in NEVER_GIVEN:
            d["lines_refused"] += 1
        else:
            d["lines_waiting"] += 1
            if str(r["creation"])[:19] < late:
                d["differs"].append(f"{key}: paid more than a day ago, with no code and no refusal.")
    for s in unbooked:
        day(s["item"], s["creation"])["differs"].append(f"{s['line_key']}: given or asked for, and the sale has no such line.")
    for c in strays:
        day(c["item"], c["issued_on"])["differs"].append(f"{c['line_key']}: digital code {c['name']} is marked as given to this line, and its code sale does not say so.")
    return {k: shown(d) for k, d in out.items()}


def shown(d: dict) -> dict:
    said = d["differs"]
    more = [f"and {len(said) - DIFFER_LINES} more"] if len(said) > DIFFER_LINES else []
    body = {k: v for k, v in d.items() if k != "differs"}
    return {**body, "what_differs": "\n".join([*said[:DIFFER_LINES], *more]), "needs_look": int(bool(said or d["below_lines"]))}


def worth_a_record(body: dict) -> bool:
    return bool(body["needs_look"] or body["lines_refused"] or body["lines_waiting"] or body["returned_lines"])
