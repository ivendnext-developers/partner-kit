"""S23 — *Checkout limits*: the pure core (no framework, no network), shared by the service and its tests.

Two extension points, one app:

- **a check before payment** (``check/1``): when the cashier presses Pay, the shop's server sends its own priced basket.
  ``on_check`` refuses a line priced at or below the shop's placeholder price (a free line, priced 0, is never refused),
  refuses a line holding more of one item than the shop allows (line by line: a promotion may split one item across
  lines), refuses a sale selling more lines than the shop allows, and asks the cashier (``ask``, the default) — or calls
  a manager (``approve``), if the shop chose it — for a line priced below its item's lowest price (the retailer's own
  price list of lowest prices, per item and unit: ``lowest_prices``) or a sale at or above the shop's approval amount.
  An exchange is judged on the difference the customer pays (``to_pay``), where the till says that it is one: from release
  27.1.0 (``exchange_of``). Before it the new goods of an exchange made from its receipt come as any sale, and are judged as one.
  Between the two comes *Limit per customer* (1.8.0): the most of each listed item that one customer may buy in so many days, at
  all the retailer's tills (``over_limit``; what the customer holds already is ``held``).
  Otherwise, if the shop set a question for the walk-in (``walk_in_question``) and the sale's customer is the store's walk-in,
  it asks that (``ask``); else it allows.
- **a capture on scan** (``capture/1``): the product calls it only for an item whose *Confirm at the till when scanned*
  field is ticked (the manifest's filter), before its line goes on the sale. ``on_scan`` answers ``confirm`` with the
  shop's question: a beep and a yes/no. If the shop switched on *Warn of a shorter-dated batch* instead,
  ``on_scan_shelf`` answers ``notice`` when the store holds a batch of the item that expires sooner: the item goes on
  with no tap and the till shows the sentence (from POS build 2.0.0.654; an older build refuses ``notice``).

The rules come from the shop's own settings record (``settings_of``), each off until the shop sets it. The rules are
about selling: what a sale or a return takes back (a negative quantity) is never judged, and what a return sells (an
exchange rung without its sale) is judged by the line rules, as a sale's lines are. The large-sale rule reads the total the
customer pays: a sale's, or an exchange's net of what it takes back (a plain return's total is below zero, so never).

⛔ No answer moves money: no price, no line, no payment. A refused sale is not paid — the till goes back to the basket,
and the door before any money refuses a sale without an allowing answer for exactly this basket.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import math
import time

SKEW_S = 300          # a request stamped further than this from our clock is refused (a replay window, not a clock)
TEXT_MAX = 140        # every sentence the till shows: plain text, 1 to 140 characters (the extension points' rule)
LINES_SEEN = 500      # the check is sent at most this many lines: a most-lines rule above LINES_SEEN - 1 could never refuse
QUESTION = "Check this item before it goes on the sale. Add it?"
NO_RULES = {"max_qty": 0.0, "lowest_price": 0.0, "approval_from": 0.0, "approval_answer": "ask", "question": QUESTION,
            "shelf_warning": False, "max_lines": 0, "lowest_list": "", "walk_in_question": "",
            "walk_in_buttons": None}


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


def check_context(body: dict) -> dict:
    """The check's context, or ``ValueError`` — only the shape this app reads, checked before any decision."""
    if not isinstance(body, dict) or body.get("point") != "check/1":
        raise ValueError("not a check/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or ctx.get("stage") not in ("sale", "return"):
        raise ValueError("no context")
    if not isinstance(ctx.get("lines"), list) or not isinstance(ctx.get("totals"), dict):
        raise ValueError("no lines or totals")
    if not isinstance(ctx.get("currency_exponent"), int) or not isinstance(ctx["totals"].get("grand_minor"), int):
        raise ValueError("money is whole minor units")
    for line in ctx["lines"]:
        if not isinstance(line, dict) or not isinstance(line.get("qty_milli"), int) or not isinstance(line.get("rate_minor"), int):
            raise ValueError("a line's quantity and price are whole numbers")
    return ctx


def scan_context(body: dict) -> dict:
    """The capture's scan context, or ``ValueError``. This app answers the scan event only."""
    if not isinstance(body, dict) or body.get("point") != "capture/1":
        raise ValueError("not a capture/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or ctx.get("event") != "scan":
        raise ValueError("not a scan")
    if not isinstance(ctx.get("line"), dict) or not ctx["line"].get("item_code"):
        raise ValueError("no line")
    return ctx


def _number(value) -> float:
    try:
        n = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    return n if n > 0 else 0.0


def settings_of(doc: dict | None) -> dict:
    """The shop's rules from its settings record (``<prefix> Settings``, record ``Default``); no record = every rule off.
    A blank, zero, negative or unreadable number switches its rule off."""
    if not doc:
        return dict(NO_RULES)
    answer = (doc.get("approval_answer") or "ask").strip().lower()
    return {"max_qty": _number(doc.get("max_qty_per_line")), "lowest_price": _number(doc.get("lowest_unit_price")),
            "approval_from": _number(doc.get("approval_from")),
            "approval_answer": answer if answer in ("approve", "ask") else "ask",
            "question": plain(doc.get("confirm_question") or "") or QUESTION,
            "shelf_warning": str(doc.get("warn_shorter_shelf_life") or "0").strip() in ("1", "True", "true"),
            "max_lines": min(int(_number(doc.get("max_lines_per_sale"))), LINES_SEEN - 1),
            "lowest_list": str(doc.get("lowest_price_list") or "").strip(),
            "walk_in_question": plain(doc.get("walk_in_question") or ""),
            "walk_in_buttons": buttons_of(doc.get("walk_in_yes"), doc.get("walk_in_no"))}


BUTTON_MAX = 30       # a button's words on the till's question: plain text, 1 to 30 characters (check/1 ``buttons``)


def buttons_of(yes, no) -> dict | None:
    """*Yes button* and *No button* for the walk-in question (POS build 2.1.0.749 and later): ``{"yes", "no"}`` when the shop
    set both, else None, and the till shows its own *Yes* / *No*. One alone is not sent: the till takes both or neither."""
    yes, no = plain(yes or "", BUTTON_MAX), plain(no or "", BUTTON_MAX)
    return {"yes": yes, "no": no} if yes and no else None


def plain(text, n: int = TEXT_MAX) -> str:
    """Plain text the till accepts: printable, no ``<`` or ``>``, at most ``n`` characters."""
    text = "".join(ch for ch in str(text) if ch.isprintable()).replace("<", "").replace(">", "").strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def _minor(amount: float, exp: int) -> int:
    return round(amount * 10 ** exp)


def money(minor: int, exp: int, currency: str = "") -> str:
    return f"{minor / 10 ** exp:,.{exp}f} {currency or ''}".strip()


def _qty(milli: int) -> str:
    return f"{milli / 1000:g}"


def sold_lines(ctx: dict) -> list:
    """The lines this check sells: those with a positive quantity, on a sale or a return. An exchange rung without its
    sale carries the items it sells that way, and the contract says judge them as a sale's; a returned line is not judged."""
    return [line for line in ctx["lines"] if line["qty_milli"] > 0]


def lines_rung(ctx: dict) -> int:
    """The lines this sale sells as the cashier sees them. Not counted: a row that a pricing rule gave free, and the rest of a line that a
    promotion split in two (the units it took on one row, the others, at full price, on another row of the same item and unit)."""
    sold = [line for line in sold_lines(ctx) if not line.get("is_free_item")]
    split: dict = {}
    for line in sold:
        took = split.setdefault((line.get("item_code"), line.get("uom")), [0, 0])
        took[0 if line.get("promo_qty_milli") else 1] += 1
    return len(sold) - sum(min(pair) for pair in split.values())


def to_pay(ctx: dict) -> int:
    """What the customer pays: the sale's total, less, on an exchange the till names (``exchange_of``), what the goods coming back
    were sold at. Their amounts come without the tax where it is added on top of the prices; it is then taken at this sale's own rate.
    The lines say which it is: less the sale's own discount they come to the net, or, with the tax in them, to more (by over a unit a
    line, the most that rounding makes). A delivery charge is in the till's tax too, and nothing sets it apart."""
    t, back = ctx["totals"], -sum(line.get("amount_minor") or 0 for line in (ctx.get("exchange_of") or {}).get("lines") or [])
    if back <= 0:
        return t["grand_minor"]
    lines = sum(line.get("amount_minor") or 0 for line in ctx["lines"]) - (t.get("discount_minor") or 0)
    net, tax = t.get("net_minor") or 0, t.get("tax_minor") or 0
    if net > 0 and tax > 0 and lines - net <= len(ctx["lines"]):
        back = round(back * (net + tax) / net)
    return t["grand_minor"] - back


def lowest_prices(rows: list, currency: str, today: str) -> dict:
    """The lowest prices of each item in each unit, ``{(item, unit): [(price, packing unit), ...]}``, from the retailer's Item
    Price rows of its *Lowest prices* list: rows in the sale's currency that name no customer, supplier or batch, valid on
    ``today`` (ISO, the store's day). ``lowest_of`` takes the first that fits a line's quantity: the one valid from the latest
    date, as the engine picks a dated price, and of one date the price by the larger pack."""
    found: dict = {}
    for r in rows or []:
        if not isinstance(r, dict) or r.get("customer") or r.get("supplier") or r.get("batch_no"):
            continue
        if (r.get("currency") or currency) != currency:
            continue
        start, end = str(r.get("valid_from") or "")[:10], str(r.get("valid_upto") or "")[:10]
        if (start and start > today) or (end and end < today):
            continue
        price = _number(r.get("price_list_rate"))
        if not price or not r.get("item_code"):
            continue
        found.setdefault((str(r["item_code"]), str(r.get("uom") or "")), []).append((start, _number(r.get("packing_unit")), price))
    return {k: [(price, pack) for _start, pack, price in sorted(v, reverse=True)] for k, v in found.items()}


def lowest_of(line: dict, prices: list) -> float | None:
    """The first of ``prices`` that the line's quantity fits: one with a *Packing Unit* counts for whole packs only."""
    return next((price for price, pack in prices if not pack or line["qty_milli"] % max(1, round(pack * 1000)) == 0), None)


def _approval(rules: dict, why: str) -> dict:
    """``ask`` or ``approve``, as the retailer chose; ``why`` is shortened, never the question or the call for a manager."""
    ask = rules["approval_answer"] == "ask"
    tail = "Has a manager agreed to it?" if ask else "It needs a manager's approval."
    text = plain(why, TEXT_MAX - len(tail) - 1) + " " + tail
    return {"verdict": "ask", "question": text} if ask else {"verdict": "approve", "reason": text}


def _sale_share(ctx: dict) -> tuple[int, int]:
    """What a line keeps of its rate after a discount on the whole sale (``totals.discount_minor``, which no line's rate
    carries), as a fraction: the sale's net over its net plus that discount; 1/1 with no such discount. Exact for a
    discount on the net total; on the grand total with tax it is a little low (a line just above its lowest is asked)."""
    t = ctx["totals"]
    disc, net = t.get("discount_minor") or 0, t.get("net_minor") or 0
    return (net, net + disc) if disc > 0 and net + disc > 0 else (1, 1)


def refusal(ctx: dict, rules: dict) -> dict | None:
    """The first refusal, which needs nothing read but the settings: a sold line at the placeholder price or over the most of
    one item, then more lines than the most on one sale. ``None`` when nothing is refused."""
    exp, cur = ctx["currency_exponent"], ctx.get("currency") or ""
    floor = _minor(rules["lowest_price"], exp) if rules["lowest_price"] else 0
    most = round(rules["max_qty"] * 1000) if rules["max_qty"] else 0
    sold = sold_lines(ctx)
    for line in sold:
        item, n = plain(line.get("item_name") or line.get("item_code") or "", 40), line.get("line_no") or ""
        if floor and 0 < line["rate_minor"] <= floor:
            return {"verdict": "refuse", "reason": plain(
                f"Line {n}: {item} is priced {money(line['rate_minor'], exp, cur)}. Correct its price before the sale is paid.")}
        if most and line["qty_milli"] > most:
            return {"verdict": "refuse", "reason": plain(
                f"Line {n}: {_qty(line['qty_milli'])} of {item}. The most on one line is {_qty(most)}: "
                f"take {_qty(line['qty_milli'] - most)} off.")}
    if rules["max_lines"] and lines_rung(ctx) > rules["max_lines"]:
        return {"verdict": "refuse", "reason": plain(
            f"This sale has {lines_rung(ctx)} lines. The most on one sale is {rules['max_lines']}. Ring the rest as a second sale.")}
    return None


def on_check(ctx: dict, rules: dict, lowest: dict | None = None, unchecked: str = "") -> dict:
    """The answer for one check: the first refusal (``refusal``), then the approvals (a line below its lowest price, from
    ``lowest_prices``, or sold in a unit the item has no lowest price for; the large-sale rule on the total paid), else allow.
    ``unchecked``: what could not be read (*Its lowest prices*), and a large sale's approval says so."""
    refused = refusal(ctx, rules)
    if refused:
        return refused
    exp, cur = ctx["currency_exponent"], ctx.get("currency") or ""
    lowest, share = lowest or {}, _sale_share(ctx)
    priced = {item for item, _unit in lowest}
    why, below = [], []
    for line in sold_lines(ctx):
        code, unit = line.get("item_code") or "", line.get("uom") or ""
        if line["rate_minor"] <= 0:                    # a free line, priced 0, is never judged
            continue
        lowest_here = lowest_of(line, lowest.get((code, unit)) or [])
        if lowest_here is not None:
            low = math.ceil(round(lowest_here * 10 ** exp, 6))      # a lowest price is never rounded down
            paid = line["rate_minor"] * share[0] // share[1]
            if paid < low:
                below.append((line, paid, low))
        elif code in priced:                           # a lowest price in another unit or by the pack only: never a way round it
            below.append((line, None, None))
    if below:
        line, paid, low = below[0]
        more = len(below) - 1
        item = plain(line.get("item_name") or line.get("item_code") or "", 40)
        packs = [pack for _price, pack in lowest.get((line.get("item_code") or "", line.get("uom") or "")) or []]
        if low is None and packs:
            head = f"Line {line.get('line_no') or ''}: {item} has a lowest price only by the {min(packs):g}, not for {_qty(line['qty_milli'])}."
        elif low is None:
            head = f"Line {line.get('line_no') or ''}: {item} is sold in {plain(line.get('uom') or '', 20)}, which has no lowest price."
        else:
            after = " after the sale's discount" if share[0] < share[1] else ""
            head = (f"Line {line.get('line_no') or ''}: {item} is {money(paid, exp, cur)}{after}, below its lowest price of "
                    f"{money(low, exp, cur)}.")
        why.append(head + (f" {more} more line{'s are' if more > 1 else ' is'} below theirs." if more else ""))
    if rules["approval_from"]:          # the total the customer pays: on an exchange, net of what it takes back
        limit, swap = _minor(rules["approval_from"], exp), bool(ctx.get("exchange_of"))
        if to_pay(ctx) >= limit:
            amount = money(limit, exp, cur)
            this = f"On this exchange the customer pays {amount} or more." if swap else f"This sale is {amount} or more."
            if not why and not unchecked and rules["approval_answer"] == "ask":
                return {"verdict": "ask", "question": plain(f"{this} Has a manager agreed to it?")}
            if not why and not unchecked:
                return {"verdict": "approve", "reason": plain(
                    f"{'Exchanges where the customer pays' if swap else 'Sales of'} {amount} or more need a manager's approval.")}
            why.append(f"The {'customer pays' if swap else 'sale is'} {amount} or more.")
    if why and unchecked:
        why.append(f"{unchecked} could not be checked.")
    return _approval(rules, " ".join(why)) if why else {"verdict": "allow"}


# ---- Limit per customer (1.8.0) ----------------------------------------------------------------------------------------

LIMIT_FIELDS = ("name", "most", "days", "together", "from_date", "to_date")
DAYS_MAX = 3650       # *In how many days*: ten years is *ever*
CHANGE = "foc-"       # the till's own reference (``sale_ref``) for a change to an order. From release 27.1.0 the context names that
                      # order too (``changes_order``); before it nothing says which one it is, and the change is not judged


def day_before(day: str, n: int) -> str:
    """The ISO date ``n`` days before ``day``."""
    return (datetime.date.fromisoformat(day) - datetime.timedelta(days=n)).isoformat()


def limits_of(rows: list) -> list[dict]:
    """The retailer's *Limit per customer* records, from a list read with a row for each listed item: ``{"name", "most", "days",
    "together", "from", "to", "items": {item: key}}``, by name. ``key`` is what a unit of the item counts toward: the item
    itself, or ``""`` when *Count all the items together* is ticked. ``days`` 0 is a blank one (``start_of``). A record with no most,
    or none above 0, limits nothing."""
    out: dict = {}
    for r in rows:
        most, code = _number(r.get("most")), str(r.get("item_code") or "")
        if not most or not code:
            continue
        lim = out.setdefault(r["name"], {"name": str(r["name"]), "most": most, "days": int(min(_number(r.get("days")), DAYS_MAX)),
                                         "together": bool(r.get("together")), "from": str(r.get("from_date") or "")[:10],
                                         "to": str(r.get("to_date") or "")[:10], "items": {}})
        lim["items"][code] = "" if lim["together"] else code
    return [out[n] for n in sorted(out)]


def with_sizes(limits: list, sizes: list) -> list[dict]:
    """The limits with every size of a listed style (``sizes``: rows of ``name`` and ``variant_of``) beside it, counted as the
    style: a style on the list is one item, whatever its size and color, even when one of its sizes is listed too."""
    return [{**lim, "items": {**lim["items"], **{r["name"]: "" if lim["together"] else r["variant_of"]
                                                 for r in sizes if r.get("variant_of") in lim["items"]}}} for lim in limits]


def is_live(limit: dict, day: str) -> bool:
    """Whether a limit holds on ``day``: its *From* and *To* are the offer's own dates; blank is open."""
    return (not limit["from"] or limit["from"] <= day) and (not limit["to"] or day <= limit["to"])


def start_of(limit: dict, day: str) -> str:
    """The first day a limit counts from: so many days, today among them, and never before its *From*. With the days left blank, the
    whole offer from its *From*; with no *From* either, today alone."""
    return limit["from"] if limit["from"] and not limit["days"] else max(limit["from"], day_before(day, max(1, limit["days"]) - 1))


def touches(limit: dict, ctx: dict) -> bool:
    """Whether this sale sells an item of the limit."""
    return any(line.get("item_code") in limit["items"] for line in sold_lines(ctx))


def first_day(placed: dict, name: str) -> str:
    """The day an order was first placed, however often it was changed since: a change is a new document with a day of its own.
    ``placed``: the customer's till orders by name, each with the document it was made from. ``""`` when that is before the
    days that were read."""
    seen: set = set()
    while name in placed and name not in seen:
        seen.add(name)
        r = placed[name]
        if r.get("from_mode") != "Order":       # made from nothing, or from a quotation
            return str(r["posting_date"])[:10]
        name = r["custom_pos_recall_reference"]
    return ""


def held(docs: list, placed: dict, start: str, changes: str = ""):
    """What a customer has bought since ``start``: ``(the lines that count, stands)``. ``docs`` are the listed items' lines of the
    customer's submitted till documents, each with its document's head. ``changes`` names the order that the sale asked about
    replaces.

    - a sale counts on its own day, an order on the day it was first placed;
    - an order that a change replaced does not count, nor does what was canceled on it: the change keeps only what was left;
    - a hand-over does not count, since its order or sale does, but for goods handed over before their order was changed: the
      change no longer has those;
    - what comes back is taken off when the sale it was bought on counts. With no sale named, its lines stand as they are;
    - a quotation sells nothing.

    ``stands(name)`` says whether the goods of a document are in the count: an exchange gives back only what is."""
    heads = {r["name"]: r for r in docs}
    replaced = {r["custom_pos_recall_reference"] for r in placed.values() if r.get("from_mode") == "Order"} | {changes}

    def stands(name: str, handed_over: bool = False) -> bool:
        if name in placed:
            return (handed_over or name not in replaced) and first_day(placed, name) >= start
        h = heads.get(name)
        if not h or h.get("transaction_mode") in ("Quotation", "Order"):
            return False
        if h.get("transaction_mode") == "Delivery" and h.get("custom_deliver_against"):
            return stands(h["custom_deliver_against"], True)
        return str(h["posting_date"])[:10] >= start

    def counts(h: dict) -> bool:
        if h.get("return_against"):             # brought back, or (mode Order) an order's line canceled before it was handed over
            return stands(h["return_against"], h.get("transaction_mode") != "Order")
        if h.get("transaction_mode") == "Delivery" and h.get("custom_deliver_against"):
            return h["custom_deliver_against"] in replaced and stands(h["name"])
        return stands(h["name"])
    return [r for r in docs if counts(r)], stands


def in_stock_units(line: dict, units: dict) -> float:
    """A line's quantity in its item's stock unit. ``units``: ``{item: (stock unit, {unit: how many stock units it holds})}``. A
    unit the item does not have is ``ValueError``: nothing is judged."""
    stock, holds = units[line["item_code"]]
    factor = 1.0 if line.get("uom") == stock else holds.get(line.get("uom"), 0.0)
    if not factor:
        raise ValueError("a line's unit is not one of its item's")
    return line["qty_milli"] / 1000 * factor


def _by_key(rows: list, items: dict) -> dict:
    """The units of ``rows`` (``held``) by what they count toward (``limits_of``)."""
    out: dict = {}
    for r in rows:
        if r["line_item_code"] in items:
            out[items[r["line_item_code"]]] = out.get(items[r["line_item_code"]], 0.0) + float(r["line_stock_qty"] or 0)
    return out


def over_limit(ctx: dict, limits: list, day: str, units: dict, docs: list = (), orders: list = ()) -> dict | None:
    """The refusal of a sale that goes over a *Limit per customer*, or ``None``. ``docs`` and ``orders`` are what the customer
    bought before (``held``): none for a walk-in, who is held to the limit on each sale by itself, since every walk-in is the
    same record. What the customer holds, less what this sale brings back, is never below nothing; then what it sells is added. One
    who is over already (a limit set or lowered since, a sale rung offline) may swap like for like and change an order: only
    a sale that would leave them with more than they have is refused.
    An order first placed before the limit's days is not judged when it is changed: it does not count then either."""
    placed, changes, over = {r["name"]: r for r in orders}, ctx.get("changes_order") or "", []
    swap = ctx.get("exchange_of") or {}
    for lim in limits:
        if not is_live(lim, day) or not touches(lim, ctx):
            continue
        start, items = start_of(lim, day), lim["items"]
        if changes and first_day(placed, changes) < start:
            continue
        rows, stands = held(list(docs), placed, start, changes)
        had, whole = _by_key(rows, items), _by_key(held(list(docs), placed, start)[0] if changes else rows, items)
        back = [line for line in ctx["lines"] if line["qty_milli"] < 0] + (list(swap.get("lines") or []) if swap and stands(swap["invoice"]) else [])
        for line in back:
            if line.get("item_code") in items:
                had[items[line["item_code"]]] = had.get(items[line["item_code"]], 0.0) + in_stock_units(line, units)
        sold: dict = {}
        for line in sold_lines(ctx):
            if line.get("item_code") in items:
                sold.setdefault(items[line["item_code"]], []).append(line)
        for key, lines in sold.items():
            before, now = max(0.0, had.get(key, 0.0)), sum(in_stock_units(line, units) for line in lines)
            allowed = max(lim["most"], whole.get(key, 0.0))
            extra = round(before + now - allowed, 6)
            if extra > 0:
                over.append({"limit": lim, "key": key, "lines": lines, "had": round(before, 6), "take": extra, "room": round(allowed - before, 6)})
    over.sort(key=lambda v: ctx["lines"].index(v["lines"][0]))       # as the cashier rang them
    return {"verdict": "refuse", "reason": over_words(over, units)} if over else None


def _amount(x: float) -> str:
    return f"{x:.3f}".rstrip("0").rstrip(".")


def _name(line: dict) -> str:
    return str(line.get("item_name") or line.get("item_code") or "")


def _fitted(name: str, words) -> str:
    """``words(name)``, the name cut until the whole sentence fits: never a number, nor what to do."""
    return next((t for n in range(60, 7, -2) if len(t := plain(words(plain(name, n)), 400)) <= TEXT_MAX), plain(words(plain(name, 8))))


def _off(v: dict, units: dict) -> tuple[str, str]:
    """``(what to take off, the case it sits in)`` for one item over its limit: *1*, or, when single units cannot make up what is
    over, cases (*1 Case*, *1 Case and 2*; *a Case holds 12*). With cases of two sizes on the sale, the units alone."""
    cases = [line for line in v["lines"] if line.get("uom") != units[line["item_code"]][0]]
    single = sum(in_stock_units(line, units) for line in v["lines"]) - sum(in_stock_units(line, units) for line in cases)
    sizes = {(line["uom"], units[line["item_code"]][1][line["uom"]]) for line in cases}
    if single >= v["take"] or len(sizes) != 1:
        return _amount(v["take"]), ""
    (unit, holds), rung = sizes.pop(), sum(line["qty_milli"] for line in cases) / 1000
    n, rest = divmod(round(v["take"], 6), holds)
    if rest and (rest > single or n > rung):    # too few single units beside them: one case more
        n, rest = n + 1, 0
    if n > rung:
        return _amount(v["take"]), ""
    unit = plain(unit, 15)
    return f"{_amount(n)} {unit}" + (f" and {_amount(rest)}" if rest else ""), f"a {unit} holds {_amount(holds)}"


def _listed(head: str, parts: list, end: str = ".") -> str:
    """``head`` and as many of ``parts`` as the till's sentence holds; the rest as *and 2 more*."""
    for n in range(len(parts), 0, -1):
        rest = len(parts) - n
        text = head + ", ".join(parts[:n]) + (f" and {rest} more" if rest else "") + end
        if len(text) <= TEXT_MAX or n == 1:
            return plain(text)
    return plain(head)


def over_words(over: list, units: dict) -> str:
    """What the cashier reads when a sale is over a limit per customer: the item, the limit, what the customer has bought, and
    what to take off. With several items over, each and what to take off."""
    alone: dict = {}
    for v in over:
        if not v["limit"]["together"]:          # one item over two limits: the one that takes more off
            item = v["lines"][0]["item_code"]
            alone[item] = v if item not in alone or v["take"] > alone[item]["take"] else alone[item]
    if len(alone) > 1:
        return _listed("Over the limit per customer. Take off: ", [f"{plain(_name(v['lines'][0]), 30)} ({_off(v, units)[0]})" for v in alone.values()])
    v = next(iter(alone.values()), over[0])
    lim, had, (off, case) = v["limit"], v["had"], _off(v, units)
    rule = f"{_amount(lim['most'])} per customer"
    if had:
        style = " of this style" if not lim["together"] and v["lines"][0]["item_code"] != v["key"] else ""
        bought = f", and this customer has bought {_amount(had)}{style}"
        rule += (f" in {lim['days']} days{bought}" if lim["days"] > 1 else f" on this offer{bought}" if lim["from"] and not lim["days"]
                 else f" a day{bought} today")
    if lim["together"]:
        return _listed(f"{plain(lim['name'], 30)}: {rule}. Take {off} off: ", list(dict.fromkeys(plain(_name(x), 30) for x in v["lines"])))
    singly = f" and ring up to {_amount(v['room'])} singly" if case and v["room"] > 0 and [x["qty_milli"] for x in v["lines"]] == [1000] else ""
    return _fitted(_name(v["lines"][0]), lambda name: f"{name}: {rule}{', and ' + case if case else ''}. Take {off} off{singly}.")


def is_walk_in(customer, cash_customer, profile_customer) -> bool:
    """Whether the sale's customer is the store's walk-in, as the till decides it: the store's warehouse's *cash customer*,
    or the POS Profile's own default customer. A sale naming no customer is nobody's, so the walk-in's. A member, or any
    other named customer, is not."""
    if not customer:
        return True
    return customer in {c for c in (cash_customer, profile_customer) if c}


def walk_in_question(ctx: dict, rules: dict, walk_in: bool) -> dict:
    """*Question to ask at Pay for a walk-in sale*: the shop's own question, once, when the sale is a sale (never a return, nor an
    exchange the till names: it keeps the customer of its first sale) and its customer is the walk-in. A reminder: it comes after every refusal and every approval, so a sale is asked one
    question at a time and the manager's rule is never replaced. The cashier's *No* goes back to the basket, so the
    question carries the shop's own *Yes button* and *No button* when both are set (``buttons``: from POS build 2.1.0.749; an
    older till refuses the answer whole, so the shop sets them only once its tills run that build); else the till shows
    *Yes* / *No*, and the question spells its answers (*Walk-in sale. Yes: pay as walk-in. No: go back and add the
    member.*). Either way the first goes on and the second goes back."""
    if rules["walk_in_question"] and walk_in and ctx["stage"] == "sale" and not ctx.get("exchange_of"):
        out = {"verdict": "ask", "question": rules["walk_in_question"]}
        if rules.get("walk_in_buttons"):
            out["buttons"] = dict(rules["walk_in_buttons"])
        return out
    return {"verdict": "allow"}


def on_scan(ctx: dict, rules: dict) -> dict:
    """A flagged item (the product filtered by the item's own tick): a beep and the shop's question, whole: a long name is cut for it."""
    item = plain(ctx["line"].get("item_name") or ctx["line"].get("item_code") or "", max(15, min(40, TEXT_MAX - len(rules["question"]) - 2)))
    return {"verdict": "confirm", "question": plain(f"{item}: {rules['question']}")}


def on_scan_shelf(ctx: dict, dated: list) -> dict:
    """*Warn of a shorter-dated batch*: ``dated`` is the store's batches of the item with stock and an expiry date, as
    ``(expiry ISO date, batch)``. A scan that names its batch is warned when another batch expires sooner; a scan that
    names none (an ordinary item barcode) is warned when the store's batches expire on different days, naming the one
    to sell first. Otherwise allow: nothing is shown, and the item goes on either way."""
    if not dated:
        return {"verdict": "allow"}
    expiry, first = min(dated)
    item, scanned = plain(ctx["line"].get("item_name") or ctx["line"].get("item_code") or "", 40), ctx["line"].get("batch_no") or ""
    if scanned:
        mine = dict((b, e) for e, b in dated).get(scanned)
        if not mine or expiry >= mine:
            return {"verdict": "allow"}
        return {"verdict": "notice", "message": plain(f"{item}: batch {first} expires sooner ({expiry}). Sell it first.")}
    if len({e for e, _ in dated}) < 2:
        return {"verdict": "allow"}
    return {"verdict": "notice", "message": plain(f"{item}: sell batch {first} first. It expires {expiry}.")}
