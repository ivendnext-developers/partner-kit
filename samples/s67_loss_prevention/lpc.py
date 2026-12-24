"""S67 — *Loss prevention*: what the service decides, with no network (standard library only).

The pass turns the day's till records into events (one per refund, void line, manual discount, typed price, no-sale
drawer open, manager approval or loyalty redemption), scores them by the rules, and opens or adds to a case. This module
holds every decision; ``service/app.py`` only reads and writes through the record API.

The press check (``verify``) is S65's (``samples/s65_cash_office/cof.py``): a defect here is a defect there.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import re
import time
from decimal import Decimal, InvalidOperation

PREFIX = "PP LPC"
RULE = EVENT = CASE = CASE_EVENT = INTEGRATION = ""

# the event kinds (the Select options on the rule and the event, in this order)
REFUND = "Refund"
NO_RECEIPT = "Refund without receipt"
VOID = "Void"
DISCOUNT = "Manual discount"
PRICE = "Price typed"
NO_SALE = "No-sale drawer open"
APPROVAL = "Manager approval"
LOYALTY = "Loyalty redemption"
OUTSIDE = "Outside event"
BY_HAND = "Flagged by hand"
KINDS = (REFUND, NO_RECEIPT, VOID, DISCOUNT, PRICE, NO_SALE, APPROVAL, LOYALTY, OUTSIDE, BY_HAND)
READ_KINDS = (REFUND, NO_RECEIPT, VOID, DISCOUNT, PRICE, NO_SALE, APPROVAL, LOYALTY)   # read from the till's records

TILL = "Till"
SOURCES = (TILL, "CCTV", "EAS", "Alarm", "Other")
PER = {"Cashier": "cashier", "Till": "till", "Store": "store", "Customer": "customer"}
OPEN, INVESTIGATING, CLOSED = "Open", "Investigating", "Closed"

SKEW_S = 300                     # a press stamped further than this from our clock is refused (a replay window)
LOOKBACK_H = 26                  # the pass never reads further back than this
OVERLAP_H = 1                    # it reads again this far behind its newest event: a record committed late is not lost
EVIDENCE_H_MAX = 168             # an open case gathers its subject's events from at most a week back
RESOLVED = ("Approved", "Consumed", "Denied")   # a manager's answer to an approval request
# the till's void line, in whichever language the cashier's till wrote it (its own words: es *Anulación:*, fr
# *Annulation :*, ar *إلغاء:*): read by its shape, ``<word>: <item> ×<qty> (<list amount | unpriced …>): <reason>…``.
# No comma before the first colon: from release 27.1.0 *Taken off, coming back: …* is an item the customer was handing back
VOID_LINE = re.compile(r"^[^:×,،\n]{1,30}?\s?:\s(?P<item>.+?) ×(?P<qty>[\d.]+) \((?P<note>.*?)\)\s?:\s(?P<rest>.*)$")
NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
FMT = "%Y-%m-%d %H:%M:%S"
CENT = Decimal("0.01")
ZERO = Decimal("0")


def use_prefix(prefix: str):
    """The record types' names under a prefix: PP LPC (the sample), IVENDNEXT LPC (the App library's app)."""
    global PREFIX, RULE, EVENT, CASE, CASE_EVENT, INTEGRATION
    PREFIX = prefix
    RULE, EVENT, CASE = f"{prefix} Rule", f"{prefix} Event", f"{prefix} Case"
    CASE_EVENT, INTEGRATION = f"{prefix} Case Event", f"{prefix} Integration"


use_prefix(PREFIX)


# ── the press ──
def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the request is the retailer's site's, else why not. The signature is base64 HMAC-SHA256 of
    ``<timestamp>.<raw body>`` with the subscription's secret (the installer handed it back once)."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit() and len(ts) <= 20) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig.encode()):
        return "the signature does not match"
    return ""


def press_of(body: dict) -> tuple[str, str, dict, str]:
    """(the pressed sale, the pressing user, the dialog's inputs, the press's key), or ``ValueError``."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    recs = [r for r in ctx["records"] if isinstance(r, dict)]
    if len(recs) != 1 or recs[0].get("doctype") != "POS Invoice" or not isinstance(recs[0].get("name"), str) \
            or not recs[0]["name"].strip():
        raise ValueError("one sale is pressed at a time")
    user = ctx.get("user") if isinstance(ctx.get("user"), str) else ""
    inputs = ctx.get("inputs") if isinstance(ctx.get("inputs"), dict) else {}
    key = ctx.get("idempotency_key") if isinstance(ctx.get("idempotency_key"), str) else ""
    return recs[0]["name"], user[:140], inputs, key[:80]


def message(body: str, level: str = "success", title: str = "Loss prevention") -> dict:
    return {"message": {"title": title[:60], "body": _fit(body), "level": level}}


# ── figures and times ──
def money(v) -> Decimal:
    if v is None or v == "" or isinstance(v, bool):
        return ZERO
    try:
        d = Decimal(str(v).replace(",", ""))
    except (InvalidOperation, ValueError):
        return ZERO
    return d.quantize(CENT) if d.is_finite() else ZERO


def as_number(d: Decimal) -> float:
    return float(d)


def parse_at(v) -> datetime.datetime | None:
    """The site's own date and time (naive, its clock), from ``YYYY-MM-DD HH:MM:SS[.ffffff]``."""
    if not v:
        return None
    try:
        return datetime.datetime.fromisoformat(str(v)[:19])
    except ValueError:
        return None


def fmt(at: datetime.datetime) -> str:
    return at.strftime(FMT)


def sale_at(sale: dict) -> str:
    """When the sale was rung: its posting date and time (the site's clock)."""
    d, t = str(sale.get("posting_date") or "")[:10], str(sale.get("posting_time") or "00:00:00")
    t = t.split(".")[0]
    if len(t) == 7:          # 9:05:00
        t = "0" + t
    at = parse_at(f"{d} {t}")
    return fmt(at) if at else str(sale.get("creation") or "")[:19]


def since(now: datetime.datetime, newest: str | None) -> str:
    """Where a pass starts reading: an hour behind its newest till event, never more than 26 hours back."""
    floor = now - datetime.timedelta(hours=LOOKBACK_H)
    at = parse_at(newest)
    start = at - datetime.timedelta(hours=OVERLAP_H) if at else floor
    return fmt(max(start, floor))


# ── the till's records as events ──
def _event(kind: str, key: str, at: str, modified, **values) -> dict:
    out = {"kind": kind, "source": TILL, "event_key": key[:140], "at": at, "source_modified": str(modified or "")[:26]}
    for k, v in values.items():
        if v not in (None, ""):
            out[k] = v
    return out


def store_of(sale: dict, profiles: dict) -> str:
    return sale.get("set_warehouse") or profiles.get(sale.get("pos_profile") or "") or ""


def _sale_values(sale: dict, profiles: dict) -> dict:
    """Where and by whom: the store, the till, the cashier, the customer (blank for a walk-in: the service clears it)."""
    return {"store": store_of(sale, profiles), "till": sale.get("custom_pos_terminal") or "",
            "cashier": sale.get("owner") or "", "customer": sale.get("customer") or "", "sale": sale.get("name")}


def without_walk_in(sale: dict, walk_ins: set) -> dict:
    """A sale to a walk-in customer (``Service.store_walk_ins`` and each POS Profile's own) names no customer: a rule per
    customer never counts a store's anonymous sales together."""
    return dict(sale, customer="") if sale.get("customer") in walk_ins else sale


def refund_events(sale: dict, profiles: dict) -> list[dict]:
    """A submitted return: one *Refund*, and a *Refund without receipt* beside it when it names no sale."""
    amount = as_number(abs(money(sale.get("grand_total"))))
    v = _sale_values(sale, profiles)
    cur = sale.get("currency") or ""
    out = [_event(REFUND, f"POS Invoice/{sale['name']}/refund", sale_at(sale), sale.get("modified"), amount=amount,
                  detail=f"Refund of {cur} {amount:.2f}".replace("  ", " ")
                  + (f" against {sale['return_against']}" if sale.get("return_against") else ""), **v)]
    if not sale.get("return_against"):
        out.append(_event(NO_RECEIPT, f"POS Invoice/{sale['name']}/no-receipt", sale_at(sale), sale.get("modified"),
                          amount=amount, detail="Returned with no receipt", **v))
    return out


def void_lines(remarks: str | None) -> list[dict]:
    """The till's void remark lines: ``Void: <item> ×<qty> (<list amount or unpriced>): <reason>; by <who>; <how>``."""
    out = []
    for line in (remarks or "").splitlines():
        m = VOID_LINE.match(line.strip())
        if not m:
            continue
        nums = NUMBER.findall(m.group("note"))      # the list amount, or the amount the cashier reported
        out.append({"line": line.strip()[:140], "item": m.group("item"),
                    "amount": as_number(abs(money(nums[-1]))) if nums else 0.0})
    return out


def void_events(sale: dict, profiles: dict) -> list[dict]:
    v = _sale_values(sale, profiles)
    return [_event(VOID, f"POS Invoice/{sale['name']}/void/{i}", sale_at(sale), sale.get("modified"),
                   amount=line["amount"], detail=line["line"], **v)
            for i, line in enumerate(void_lines(sale.get("remarks")), 1)]


def discount_event(sale: dict, lines: list[dict], profiles: dict) -> dict | None:
    """A sale with a discount the cashier gave: the till's whole-sale discount (its own stamp,
    ``custom_mpos_sale_discount_pct`` or ``_amt``: a basket promotion sets the sale's discount too, never the stamp) and
    each line marked *Manual Discount*."""
    stamped = money(sale.get("custom_mpos_sale_discount_pct")) > 0 or money(sale.get("custom_mpos_sale_discount_amt")) > 0
    total = abs(money(sale.get("discount_amount"))) if stamped else ZERO
    for ln in lines:
        total += abs(money(ln.get("discount_amount"))) * abs(money(ln.get("qty")) or Decimal(1))
    if not stamped and not lines:
        return None
    parts = []
    if stamped:
        parts.append("a sale discount")
    if lines:
        parts.append(f"{len(lines)} line{'s' if len(lines) != 1 else ''} discounted by hand")
    return _event(DISCOUNT, f"POS Invoice/{sale['name']}/discount", sale_at(sale), sale.get("modified"),
                  amount=as_number(total.quantize(CENT)), detail="Manual discount: " + " and ".join(parts),
                  **_sale_values(sale, profiles))


def price_event(sale: dict, lines: list[dict], profiles: dict) -> dict | None:
    """A sale with a price the cashier typed: the amount below list over its typed lines."""
    if not lines:
        return None
    below = ZERO
    for ln in lines:
        cut = money(ln.get("custom_mpos_list_rate")) - money(ln.get("custom_mpos_typed_rate"))
        if cut > 0:
            below += cut * abs(money(ln.get("qty")) or Decimal(1))
    return _event(PRICE, f"POS Invoice/{sale['name']}/price", sale_at(sale), sale.get("modified"),
                  amount=as_number(below.quantize(CENT)),
                  detail=f"{len(lines)} price{'s' if len(lines) != 1 else ''} typed at the till",
                  **_sale_values(sale, profiles))


def drawer_event(row: dict, terminals: dict) -> dict:
    till = row.get("pos_terminal") or ""
    reason = row.get("reason_code") or ""
    return _event(NO_SALE, f"Cash Drawer Log/{row['name']}", str(row.get("cash_drawer_opening_date") or row.get("creation")
                                                                  or "")[:19], row.get("modified"),
                  cashier=row.get("cashier") or "", till=till, store=terminals.get(till, ""), amount=0.0,
                  detail="No-sale drawer open" + (f": {reason}" if reason else ""))


def request_event(row: dict) -> dict | None:
    """A manager's answer to a till's approval request (a markdown, an open price, a void beyond authority …)."""
    if row.get("status") not in RESOLVED:
        return None
    amount = abs(money(row.get("discount_value"))) or abs(money(row.get("line_amount")))
    who = row.get("resolved_approver") or ""
    detail = f"{row.get('request_type') or 'Approval'}: {row.get('status')}" + (f" by {who}" if who else "")
    if row.get("item_code"):
        detail += f" ({row['item_code']})"
    return _event(APPROVAL, f"Retail Override Request/{row['name']}",
                  str(row.get("resolved_on") or row.get("creation") or "")[:19], row.get("modified"),
                  cashier=row.get("requested_by") or "", store=row.get("store") or "", amount=as_number(amount),
                  detail=detail[:140])


def override_log_event(row: dict, openings: dict, terminals: dict, profiles: dict) -> dict:
    """An approval given when an offline till's queue was posted (the engine's Manager Override Log)."""
    op = openings.get(row.get("reference_name") or "") if row.get("reference_doctype") == "POS Opening Entry" else None
    op = op or {}
    till = op.get("custom_active_pos_terminal") or ""
    store = terminals.get(till) or profiles.get(op.get("pos_profile") or "") or ""
    cashier = op.get("custom_current_cashier") or op.get("user") or ""
    detail = f"{row.get('pos_command') or 'Override'} by {row.get('user') or 'a manager'}"
    if row.get("description"):
        detail += f": {row['description']}"
    return _event(APPROVAL, f"Manager Override Log/{row['name']}", str(row.get("posting_date") or row.get("creation")
                                                                       or "")[:19], row.get("modified"),
                  cashier=cashier, till=till, store=store, amount=0.0, detail=detail[:140])


def loyalty_event(row: dict, sale: dict | None = None, profiles: dict | None = None) -> dict | None:
    """Points taken out of a customer's account on a sale. A return's negative row takes back the points its sale earned
    (the loyalty app's clawback): that is no redemption, so a row whose sale is a return is left out."""
    points = money(row.get("loyalty_points"))
    if points >= 0 or not row.get("customer") or (sale and sale.get("is_return")):
        return None
    where = {k: v for k, v in _sale_values(sale, profiles or {}).items() if k != "customer"} if sale else {}
    if not sale and row.get("transaction_type") == "POS Invoice":
        where["sale"] = row.get("transaction_id") or ""
    return _event(LOYALTY, f"Loyalty Journal/{row['name']}", str(row.get("creation") or "")[:19], row.get("modified"),
                  customer=row["customer"], amount=as_number(abs(points)),
                  detail=f"{abs(points):.0f} loyalty points redeemed", **where)


def hand_event(sale: dict, profiles: dict, why: str, clip: str, user: str, key: str, at: str) -> dict:
    out = _event(BY_HAND, f"hand/{sale['name']}/{key or at}", at, "", amount=as_number(abs(money(sale.get("grand_total")))),
                 detail=_fit(f"Flagged by {user}: {why}", 140), **_sale_values(sale, profiles))
    out["source_modified"] = ""
    if clip:
        out["clip"] = clip[:500]
    return out


# ── rules and cases ──
def rule_ok(rule: dict) -> bool:
    return bool(rule.get("enabled")) and rule.get("kind") in KINDS and rule.get("per") in PER \
        and int(rule.get("at_least") or 0) >= 1 and int(rule.get("within_hours") or 0) >= 1


def met(rule: dict, count: int, total) -> bool:
    return count >= int(rule.get("at_least") or 1) and money(total) >= money(rule.get("amount_at_least"))


def window_start(now: datetime.datetime, hours) -> str:
    return fmt(now - datetime.timedelta(hours=int(hours or 0)))


def rule_line(rule: dict, count: int, total) -> str:
    line = f"{rule.get('title') or rule['name']}: {count} in {int(rule.get('within_hours') or 0)} h"
    if money(rule.get("amount_at_least")) > 0:
        line += f", {money(total):.2f} in all"
    return line + f" (+{int(rule.get('score') or 0)})"


def row_of(event: dict) -> dict:
    """An event as a row on its case."""
    return {"event": event["name"], "kind": event.get("kind"), "at": event.get("at"),
            "amount": event.get("amount") or 0, "sale": event.get("sale") or None, "clip": event.get("clip") or None,
            "detail": (event.get("detail") or "")[:140]}


class Case:
    """A case as the pass holds it: what was read, what it adds; ``body()`` is the write (``None``: nothing changed)."""

    def __init__(self, doc: dict | None = None, per: str = "", subject: str = ""):
        self.doc = doc or {}
        self.new = doc is None
        self.per = self.doc.get("per") or per
        self.subject = self.doc.get(PER.get(self.per, "")) or subject
        self.rows = list(self.doc.get("events") or [])
        self.have = {r.get("event") for r in self.rows}
        self.rules = [r for r in (self.doc.get("rules_met") or "").split("\n") if r]
        self.why = [w for w in (self.doc.get("why") or "").split("\n") if w]
        self.score = int(self.doc.get("score") or 0)
        self.owner = self.doc.get("case_owner") or ""
        self.store = self.doc.get("store") or ""
        self.changed = False

    def add(self, events: list[dict]) -> int:
        added = 0
        for e in sorted(events, key=lambda e: (str(e.get("at") or ""), e["name"])):
            if e["name"] in self.have:
                continue
            self.rows.append(row_of(e))
            self.have.add(e["name"])
            added += 1
            if not self.store and e.get("store"):
                self.store = e["store"]
        self.changed |= bool(added)
        return added

    def meet(self, rule: dict, count: int, total) -> bool:
        if not self.owner and rule.get("cases_go_to"):      # an owner set on the rule later reaches its open case
            self.owner = rule["cases_go_to"]
            self.changed = True
        if rule["name"] in self.rules:
            return False
        self.rules.append(rule["name"])
        self.why.append(rule_line(rule, count, total))
        self.score += int(rule.get("score") or 0)
        if not self.owner and rule.get("cases_go_to"):
            self.owner = rule["cases_go_to"]
        self.changed = True
        return True

    def note(self, line: str):
        self.why.append(_fit(line, 280))
        self.changed = True

    def body(self, now: str) -> dict | None:
        if not self.changed:
            return None
        out = {"score": self.score, "why": "\n".join(self.why)[:2000], "rules_met": "\n".join(self.rules),
               "events": [{k: v for k, v in r.items() if k in ("name", "event", "kind", "at", "amount", "sale", "clip",
                                                               "detail")} for r in self.rows]}
        if self.owner and not self.doc.get("case_owner"):
            out["case_owner"] = self.owner
        if self.store and not self.doc.get("store"):
            out["store"] = self.store
        if self.new:
            out.update({"per": self.per, PER[self.per]: self.subject, "status": OPEN, "opened_at": now})
        else:
            out["modified"] = self.doc.get("modified")
        return out


def subject_store(events: list[dict]) -> str:
    """A case's store: that of its subject's latest event that names one."""
    for e in sorted(events, key=lambda e: str(e.get("at") or ""), reverse=True):
        if e.get("store"):
            return e["store"]
    return ""


def after_close(events: list[dict], closed_at: str | None) -> list[dict]:
    """The events a new case may count: those after the subject's last case closed."""
    if not closed_at:
        return events
    return [e for e in events if str(e.get("at") or "") > str(closed_at)]


def totals(events: list[dict]) -> tuple[int, Decimal]:
    return len(events), sum((money(e.get("amount")) for e in events), ZERO)


# ── words ──
def _fit(text: str, most: int = 280) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def opened_words(case_name: str, new: bool, cashier: str) -> str:
    if new:
        return f"Case {case_name} opened for {cashier}, with this sale on it."
    return f"This sale is on {cashier}'s open case {case_name}."
