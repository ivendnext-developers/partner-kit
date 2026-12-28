"""S97 — *Stamp cards*: the pure core (no network), shared by the service and its tests.

A named customer gets a stamp for each amount spent in one sale, or for each number of units of chosen goods, and at the steps the chain sets swaps
stamps for a reward. The reward is a coupon the chain made itself: iVendNext prices it, taxes it and books it. **No stamp is kept anywhere.** ``card``
works a customer's card out from their own till sales and returns, each time somebody looks: earned, less swapped, is what they hold. So a return takes its
stamps back by itself, a sale is never counted twice, and the figure can read below zero after a return, when the next reward waits.

``campaign_of`` reads one campaign's own rule; ``standing`` makes one sale of each order (never its hand-over, never the version a change replaced);
``card`` adds up; ``check_answer``, ``key_answer``, ``earn_answer`` and ``page_of`` say it at the check before payment, on the till's key, after payment and
on the customer's page. ⛔ No answer carries an amount, a price or a line.

``orders``, ``trails``, ``paid``, ``groups_under`` and ``seconds_of`` are S44's (``samples/s44_lucky_draw/draw.py``), copied: a defect there is a defect here.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import json
import time
import urllib.parse
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal, InvalidOperation

PREFIX = "PP STC"
CAMPAIGN, CARD, STEP, GOODS, TILL, GROUP, CARD_TILL = (f"{PREFIX} {x}" for x in ("Campaign", "Card", "Step", "Goods", "Till", "Customer Group", "Card Till"))
SPENT, UNITS = "Amount spent", "Units bought"
ALL_BUT, ONLY = "All goods except those listed", "Only the goods listed"
SKEW_S = 300              # a request stamped further than this from our clock is refused (a replay window, not a clock)
REASON_MAX, BODY_MAX, LINE_MAX = 140, 280, 48       # what the check, the key and the receipt take
NOT_A_SALE = ("Delivery", "Quotation", "AR-SO", "AR / Advance Payment")     # a till document's transaction_mode that sells nothing new: a hand-over (it
# copies its order's prices and its coupon rows), a quote, a payment on an order or an account
PREVIOUS = "custom_pos_recall_reference"            # on an order: the one it replaces (a change books a new one, and both stay)
SOURCES = 60              # the sales named on a card, the newest
HOLD_S = 120              # a reward let through at one till is held this long against another till
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
SIG_LEN = 22              # 22 base64url characters: 132 bits of the HMAC


def use_prefix(prefix: str):
    """The record types under another prefix: *IVENDNEXT STC Campaign* for the library's app."""
    global PREFIX, CAMPAIGN, CARD, STEP, GOODS, TILL, GROUP, CARD_TILL
    PREFIX = prefix
    CAMPAIGN, CARD, STEP, GOODS, TILL, GROUP, CARD_TILL = (f"{prefix} {x}" for x in ("Campaign", "Card", "Step", "Goods", "Till", "Customer Group", "Card Till"))


def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the request is the retailer's, else why not: base64 HMAC-SHA256 of ``<timestamp>.<raw body>`` with the point's secret."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit()) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    return "" if hmac.compare_digest(want, sig.encode()) else "the signature does not match"


# ---------- small things ----------

def date_of(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def day_text(d: datetime.date) -> str:
    """A date as every reader of every date format reads it: 31 Dec 2026."""
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def num(v) -> Decimal:
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        return Decimal(0)
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        return Decimal(0)
    return d if d.is_finite() else Decimal(0)


def plain(text, n: int = REASON_MAX) -> str:
    """Plain text the till accepts: printable, no ``<`` or ``>``, at most ``n`` characters."""
    text = " ".join("".join(ch if ch.isprintable() else " " for ch in str(text or "")).replace("<", "").replace(">", "").split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def fit(words: str, n: int, **names) -> str:
    """``words`` with its names in it, the names shortened, the longest first, until the whole sentence fits: what to do next is never cut."""
    names = {k: plain(v, 80) for k, v in names.items()}
    while len(out := words.format(**names)) > n:
        k = max(names, key=lambda x: len(names[x]))
        if len(names[k]) <= 4:
            return plain(out, n)
        names[k] = names[k].rstrip("…")[:-1].rstrip() + "…"
    return out


def stamps(n: int) -> str:
    return f"{n:,} {'stamp' if abs(n) == 1 else 'stamps'}"


def seconds_of(t) -> float:
    """A sale's time as seconds after midnight: the site sends it with no leading zero on the hour, so text order is not time order."""
    try:
        h, m, s = str(t or "0:0:0").split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    except ValueError:
        return 0.0


def groups_under(tree: list[dict], chosen) -> set[str]:
    """The chosen groups and every group below one of them (the tree's lft and rgt)."""
    chosen = set(chosen)
    spans = [(g.get("lft"), g.get("rgt")) for g in tree if isinstance(g, dict) and g.get("name") in chosen]
    spans = [(a, b) for a, b in spans if isinstance(a, int) and isinstance(b, int)]
    return chosen | {g["name"] for g in tree if isinstance(g, dict) and isinstance(g.get("lft"), int) and isinstance(g.get("rgt"), int)
                     and any(a <= g["lft"] and g["rgt"] <= b for a, b in spans)}


# ---------- the campaign ----------

class Step:
    def __init__(self, need: int, coupon: str, first: str, reward: str):
        self.need, self.coupon, self.first, self.reward, self.code, self.on_offer = need, coupon, first, reward, coupon, True


class Campaign:
    """One campaign's own rule, as its record says it. ``wrong`` is what to put right, in words, when it cannot be worked out."""

    def __init__(self, c: dict):
        rows = lambda k: [r for r in c.get(k) or [] if isinstance(r, dict)]     # noqa: E731
        self.name, self.title = c.get("name") or "", c.get("title") or c.get("name") or ""
        self.company, self.giving = c.get("company") or "", bool(c.get("giving"))
        self.start, self.until = date_of(c.get("collect_from")), date_of(c.get("collect_until"))
        self.swap = date_of(c.get("swap_until")) or self.until
        self.units, self.per, self.most = c.get("count_by") == UNITS, num(c.get("for_one")), int(num(c.get("most_a_sale")))
        self.only = c.get("goods_are") == ONLY
        self.items = {r["item"] for r in rows("goods") if r.get("item")}
        self.item_groups = {r["item_group"] for r in rows("goods") if r.get("item_group") and not r.get("item")}    # a row with an item is that item alone
        self.tills = {r["pos_profile"] for r in rows("tills") if r.get("pos_profile")}
        self.groups = {r["customer_group"] for r in rows("customer_groups") if r.get("customer_group")}
        self.steps = sorted((Step(int(num(r.get("stamps"))), r["coupon"], r.get("coupon_first") or "", r.get("reward") or "")
                             for r in rows("steps") if r.get("coupon") and num(r.get("stamps")) >= 1), key=lambda s: s.need)
        self.by_till = f"{PREFIX.lower().replace(' ', '_')}_rewards" in c               # a site on the version before has no such number, and no table for ``Card.tills``
        self.wrong = ("its days" if not self.start or not self.until or self.until < self.start or self.swap < self.until
                      else "what one stamp takes" if self.per <= 0 else "its steps" if not self.steps else "")

    @property
    def lists(self) -> bool:
        """Whether some goods count and others do not, so that a sale is added up line by line."""
        return self.only or bool(self.items or self.item_groups)

    def codes(self, coupons: list[dict]):
        """Each step's code, as the cashier types it, whether its coupon is still active, and its coupon's first name only where that coupon was renamed: a coupon
        that still stands under the first name was another one, taken off the step before the campaign began."""
        code = {r.get("name"): r.get("coupon_code") for r in coupons if isinstance(r, dict)}
        off = {r.get("name") for r in coupons if isinstance(r, dict) and not r.get("active")}
        for s in self.steps:
            s.code, s.on_offer = code.get(s.coupon) or s.coupon, s.coupon not in off
            if s.first == s.coupon or s.first in code:
                s.first = ""

    def serves(self, till: str | None) -> bool:
        return not self.tills or till in self.tills

    def runs_at(self, till: str | None, company: str | None) -> bool:
        """With tills listed the campaign is theirs, whatever company stands on it; with none it is every till's of its company."""
        return till in self.tills if self.tills else self.company == company


def campaign_of(c: dict) -> Campaign:
    return Campaign(c if isinstance(c, dict) else {})


# ---------- the sales behind a card ----------

def trails(orders: list[dict]) -> list[list[str]]:
    """Each changed order as it stands today, back to the document it began as: ``[the last version, …, the first]``."""
    before = {o["name"]: o[PREVIOUS] for o in orders if o.get(PREVIOUS)}
    out = []
    for name in sorted(set(before) - set(before.values())):
        trail = [name]
        while trail[-1] in before and before[trail[-1]] not in trail:
            trail.append(before[trail[-1]])
        out.append(trail)
    return out


def _orders(docs: list[dict]) -> list[dict]:
    return [d for d in docs if not d.get("is_return") and d.get("transaction_mode") == "Order"]


def began_outside(docs: list[dict]) -> list[str]:
    """What a changed order began as and ``docs`` do not hold: an order first placed before the campaign, or the quote an order was made from (which names
    its quote in the same field). The service asks which are orders (``standing``'s ``outside``)."""
    held = {d["name"] for d in docs}
    return sorted({t[-1] for t in trails(_orders(docs)) if t[-1] not in held})


def standing(docs: list[dict], outside: set[str]) -> list[dict]:
    """The customer's sales with every order in them once: the last version of a changed order counts, on the day, at the time and on the till it was first
    placed. One first placed before the campaign is not in it, however it is changed. A hand-over is left out: its order, or the sale paid in full, is the sale."""
    kept = {d["name"]: d for d in docs if not d.get("is_return") and d.get("transaction_mode") not in NOT_A_SALE}
    for trail in trails(_orders(docs)):
        placed = None if trail[-1] in outside else kept.get(trail[-1]) or kept.get(trail[-2])
        last = kept.get(trail[0])
        for n in trail:
            kept.pop(n, None)
        if placed and last:
            kept[trail[0]] = {**last, **{k: placed.get(k) for k in ("posting_date", "posting_time", "pos_profile")}}
    return sorted(kept.values(), key=lambda d: (str(d.get("posting_date") or ""), seconds_of(d.get("posting_time")), d["name"]))


def paid(doc: dict) -> Decimal:
    """What was paid, in the company's currency: the rounded total where the store rounds, else the total."""
    return num(doc.get("base_rounded_total")) or num(doc.get("base_grand_total"))


def after_bill_discount(doc: dict) -> Decimal:
    """What is left of each line's amount after a discount on the whole bill: the total it came off, over that total with the discount put back. 1 with none."""
    off = num(doc.get("base_discount_amount"))
    if not off:
        return Decimal(1)
    left = num(doc.get("base_net_total" if doc.get("apply_discount_on") == "Net Total" else "base_grand_total"))
    return left / (left + off) if left + off else Decimal(0)


def _cents(amount: Decimal, doc: dict, lines: list[dict]) -> Decimal:
    """A share of a bill's discount is worked out to the currency's own cents (two places, or as many as the bill and its lines have), as the receipt shows it."""
    places = max([2, -num(doc.get("base_grand_total")).as_tuple().exponent] + [-num(x.get("base_amount")).as_tuple().exponent for x in lines])
    return amount.quantize(Decimal(1).scaleb(-min(places, 6)), rounding=ROUND_HALF_UP)


class Lines:
    """The lines read for a card, by the document they are on: ``name``, ``idx``, ``item_code``, ``item_group``, ``qty``, ``base_amount`` and, on a return,
    ``of_line`` (the sale's own line that came back)."""

    def __init__(self, rows: list[dict] = ()):
        self.of: dict[str, list[dict]] = {}
        for r in rows:
            if r.get("line"):
                self.of.setdefault(r["name"], []).append(r)


def figure(c: Campaign, doc: dict, lines: Lines, groups: set[str]) -> Decimal:
    """What one document counts for: an amount or a number of units; below zero on a return. A line at no amount is a free unit, and never counts."""
    if not c.lists and not c.units:
        return paid(doc)
    mine = [x for x in lines.of.get(doc["name"], []) if num(x.get("base_amount"))
            and ((x.get("item_code") in c.items or x.get("item_group") in groups) == c.only)]
    if c.units:
        return sum((num(x.get("qty")) for x in mine), Decimal(0))
    return _cents(sum((num(x["base_amount"]) for x in mine), Decimal(0)) * after_bill_discount(doc), doc, mine)


def came_back(sale: dict, returns: list[dict], lines: Lines) -> bool:
    """Every unit sold is back: the sale earned nothing, whatever a return fee kept. Its own lines say what was sold: ``total_qty`` is less by what the
    customer handed in on the same sale, such as empty bottles."""
    back = sum((abs(num(r.get("total_qty"))) for r in returns), Decimal(0))
    sold = sum((max(num(x.get("qty")), Decimal(0)) for x in lines.of.get(sale["name"], [])), Decimal(0)) or num(sale.get("total_qty"))
    return bool(returns) and back >= sold - Decimal("0.0005")


def reward_back(rows: set[int], sale: dict, returns: list[dict], lines: Lines) -> bool:
    """Every unit of the reward's own lines is back on returns against the sale (all of a canceled order's are), so its stamps are the customer's again."""
    if came_back(sale, returns, lines):
        return True
    of = {x["line"]: num(x.get("qty")) for x in lines.of.get(sale["name"], []) if x.get("idx") in rows}
    back: dict[str, Decimal] = {}
    for r in returns:
        for x in lines.of.get(r["name"], []):
            back[x.get("of_line")] = back.get(x.get("of_line"), Decimal(0)) + abs(num(x.get("qty")))
    return bool(of) and all(back.get(k, Decimal(0)) >= q - Decimal("0.0005") for k, q in of.items())


class Card:
    """One customer's card in one campaign, worked out."""

    def __init__(self):
        self.earned = self.swapped = 0
        self.of_sale: dict[str, tuple[int, int]] = {}       # the stamps each sale gives, and those its rewards took
        self.sources: list[tuple] = []              # (day, sale, stamps given, the figure, [(stamps taken, code)])
        self.tills: dict[str, list] = {}            # what each till gave, how many rewards were used there, and what they took off

    @property
    def held(self) -> int:
        return self.earned - self.swapped

    def rows(self) -> list[dict]:
        return [{"till": t, "stamps_given": n, "rewards_used": used, "taken_off": float(off), "limit_from": LIMIT_FROM} for t, (n, used, off) in sorted(self.tills.items()) if n or used]

    def words(self) -> str:
        """*Worked out from*: one line for each sale that gave or took stamps, the newest first."""
        out = []
        for day, sale, n, count, took in reversed(self.sources):
            parts = ([f"+{n} ({count:,f})"] if n else []) + [f"-{m} {code}" for m, code in took]
            out.append(f"{day_text(day)}  {sale}  {', '.join(parts)}")
        if len(out) > SOURCES:
            out = [*out[:SOURCES], f"and {len(out) - SOURCES} earlier sales"]
        return "\n".join(out)


def rewards_on(rows: list[dict]) -> dict[str, dict[str, set[int]]]:
    """The coupon rows of the customer's documents: ``{document: {coupon: its line numbers}}``. The till writes a row for each line a coupon took money off, so
    a reward on three lines is one reward."""
    out: dict[str, dict[str, set[int]]] = {}
    for r in rows:
        if r.get("coupon"):
            out.setdefault(r["name"], {}).setdefault(r["coupon"], set()).add(int(num(r.get("on_line"))))
    return out


def taken_off(rows: list[dict]) -> dict[tuple, Decimal]:
    """What each coupon took off each document: ``{(document, coupon): amount}``."""
    out: dict[tuple, Decimal] = {}
    for r in rows:
        if r.get("coupon"):
            out[r["name"], r["coupon"]] = out.get((r["name"], r["coupon"]), Decimal(0)) + num(r.get("off"))
    return out


def returned_to_look_at(docs: list[dict]) -> list[str]:
    """The documents whose lines say what came back: each sale with a return against it, and those returns."""
    back = [d for d in docs if d.get("is_return") and d.get("return_against")]
    return sorted({d["return_against"] for d in back} | {d["name"] for d in back})


def card(c: Campaign, docs: list[dict], coupons: list[dict], lines: Lines, outside: set[str] = frozenset(), groups: set[str] = frozenset(),
         takes_part: bool = True) -> Card:
    """The customer's card. ``docs``: their submitted till documents from the campaign's first day on, returns included; ``coupons``: those documents'
    coupon rows; ``lines``: their lines where the campaign needs them; ``groups``: the goods list's item groups and all below them; ``takes_part``: whether the
    customer's own group is in the campaign today."""
    out, rewards, off = Card(), rewards_on(coupons), taken_off(coupons)
    back: dict[str, list[dict]] = {}
    for d in docs:
        if d.get("is_return") and d.get("return_against"):
            back.setdefault(d["return_against"], []).append(d)
    for s in standing(docs, outside):
        day, returns = date_of(s.get("posting_date")), back.get(s["name"], [])
        if not day or day < c.start:
            continue
        n, count = 0, Decimal(0)
        if takes_part and day <= c.until and c.serves(s.get("pos_profile")) and not came_back(s, returns, lines):
            count = figure(c, s, lines, groups) + sum((figure(c, r, lines, groups) for r in returns), Decimal(0))
            n = int((count / c.per).to_integral_value(rounding=ROUND_FLOOR)) if count > 0 else 0
            n = min(n, c.most) if c.most > 0 else n
        took, less = [], Decimal(0)
        # the check lets a reward through until then (``open_on``), and at the campaign's own tills alone: a campaign for each store may share one coupon
        if day <= c.swap + datetime.timedelta(days=1) and c.serves(s.get("pos_profile")):
            on = rewards.get(s["name"], {})
            for step in c.steps:
                rows = on.get(step.coupon) or (on.get(step.first) if step.first else None)
                if rows is not None and not reward_back(rows, s, returns, lines):
                    took.append((step.need, step.code))
                    less += off.get((s["name"], step.coupon)) or off.get((s["name"], step.first)) or Decimal(0)
        out.earned += n
        out.swapped += sum(m for m, _code in took)
        out.of_sale[s["name"]] = (n, sum(m for m, _code in took))
        here = out.tills.setdefault(s.get("pos_profile") or "", [0, 0, Decimal(0)])
        here[0], here[1], here[2] = here[0] + n, here[1] + len(took), here[2] + less
        if n or took:
            out.sources.append((day, s["name"], n, count.normalize() if count == count.to_integral_value() else count, took))
    return out


def coming_back(exchange: dict | None, docs: list[dict], exponent: int) -> tuple[list[dict], list[dict]]:
    """An exchange's goods as a return that is not booked yet: (its document, its lines). The check is asked about the new goods first, while the old sale still
    stands whole, so without it a faulty reward swapped for the same one reads as a second reward."""
    if not isinstance(exchange, dict) or not isinstance(exchange.get("lines"), list) or not exchange.get("invoice"):
        return [], []
    of = {d["name"]: d for d in docs}.get(exchange["invoice"], {})
    sale = of.get("custom_deliver_against") or exchange["invoice"]           # goods handed over later come back against their order or sale
    rows = [x for x in exchange["lines"] if isinstance(x, dict)]
    amount = lambda x: Decimal(int(num(x.get("amount_minor")))).scaleb(-exponent)     # noqa: E731
    qty = lambda x: num(x.get("qty_milli")) / 1000     # noqa: E731
    doc = {"name": "(coming back)", "is_return": 1, "return_against": sale, "base_grand_total": str(sum(map(amount, rows), Decimal(0))),
           "total_qty": str(sum(map(qty, rows), Decimal(0)))}
    return [doc], [{"name": doc["name"], "line": f"{i}", "item_code": x.get("item_code"), "item_group": x.get("item_group"), "qty": str(qty(x)),
                    "base_amount": str(amount(x))} for i, x in enumerate(rows)]


def match_lines(coming: list[dict], sale_lines: list[dict]):
    """Which of the sale's lines each line coming back is: the call names the item alone, so by item, as many units as each line has."""
    left = {x["line"]: num(x.get("qty")) for x in sale_lines}
    for x in coming:
        same = [y for y in sale_lines if y.get("item_code") == x.get("item_code") and left[y["line"]] > 0]
        if same:
            x["of_line"] = same[0]["line"]
            left[same[0]["line"]] -= abs(num(x.get("qty")))


# ---------- the check before payment ----------

ADD_CUSTOMER = "{code} is a stamp-card reward. Add the customer, or remove the coupon."
SHORT = "{code} needs {need}. Stamps of this sale count once it is paid. Remove the coupon."
SHORT_MANY = "these rewards need {need}. Stamps of this sale count once it is paid. Remove a coupon."
NOT_GIVING = "{code} is a reward of {title}, which is not giving rewards now. Remove the coupon."
NOT_HERE = "{code} is a reward of {title}, which this till or customer is not part of. Remove the coupon."
TWO_RUNNING = "{code} is a reward in two running stamp campaigns. Remove the coupon and tell the office."
IN_USE = "{code} is being used for this customer at another till. Try again in two minutes, or remove the coupon."


def refuse(words: str, **names) -> dict:
    return {"verdict": "refuse", "reason": fit(words, REASON_MAX, **names)}


def too_few(held: int, codes: list[str], need: int) -> dict:
    """The card is short: what the customer holds is never shortened, a long code is."""
    said = f"{holder(held)}; "
    words = (SHORT if len(codes) == 1 else SHORT_MANY).replace("{need}", f"{need:,}")
    return {"verdict": "refuse", "reason": said + fit(words, REASON_MAX - len(said), code=codes[0])}


def check_context(body) -> dict:
    """The check's context, or ``ValueError``: only the shape this app reads."""
    ctx = body.get("context") if isinstance(body, dict) and body.get("point") == "check/1" else None
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or ctx.get("stage") not in ("sale", "return"):
        raise ValueError("not a check/1 call")
    if not isinstance(ctx.get("coupon_codes"), list) or not all(isinstance(c, str) for c in ctx["coupon_codes"]):
        raise ValueError("coupon_codes is a list of text")
    return ctx


def open_on(row: dict, today: datetime.date) -> bool:
    """Whether a campaign gives rewards on ``today`` by UTC, with a day's grace at each end: the last day holds in every time zone, and the coupon's own
    *End Date* ends it to the minute."""
    start, last = date_of(row.get("collect_from")), date_of(row.get("swap_until")) or date_of(row.get("collect_until"))
    day = datetime.timedelta(days=1)
    return bool(row.get("giving") and start and last and start - day <= today <= last + day)


def giving_rows(coupon: str, rows: list[dict], today: datetime.date) -> list[dict]:
    """The campaigns that give this coupon today. A draft, a paused or a finished one that names it too does not stand in the way."""
    return [r for r in rows if r.get("coupon") == coupon and open_on(r, today)]


def whose(coupon: str, rows: list[dict], known: dict[str, Campaign], till: str | None, company: str, today: datetime.date) -> tuple[str, dict]:
    """Which campaign a coupon is a reward of at this till: ``("", its row)``, or the refusal's words with a campaign to name. ``known``: the campaigns, read."""
    giving = {r["name"]: r for r in giving_rows(coupon, rows, today) if known[r["name"]].giving and not known[r["name"]].wrong}
    if not giving:
        return NOT_GIVING, next(r for r in rows if r.get("coupon") == coupon)
    here = [r for n, r in giving.items() if known[n].runs_at(till, company)]
    return (TWO_RUNNING, here[0]) if len(here) > 1 else ("", here[0]) if here else (NOT_HERE, next(iter(giving.values())))


def holds_of(text) -> list[dict]:
    """The rewards let through at a till and not booked yet, from the card's own note."""
    try:
        rows = json.loads(text) if text else []
    except ValueError:
        return []
    return [r for r in rows if isinstance(r, dict) and isinstance(r.get("at"), int) and isinstance(r.get("stamps"), int)] if isinstance(rows, list) else []


def sale_id(ref) -> str:
    """A sale's own id. A basket sent from a phone to a till is rung there as ``sent:`` and the phone's id: it is the same sale."""
    return str(ref or "").lower().removeprefix("sent:")


def held_elsewhere(rows: list[dict], sale: str, place: str, booked: set[str], now: float) -> int:
    """The stamps another till's sale is taking right now: let through less than two minutes ago, not booked yet, and not at this same counter (a sale begun
    again at the counter it was left at is the same customer standing there)."""
    return sum(r["stamps"] for r in rows if 0 <= now - r["at"] < HOLD_S and sale_id(r.get("sale")) not in {sale_id(sale), *booked} and r.get("place") != place)


def with_hold(rows: list[dict], sale: str, place: str, taken: int, now: float, codes=()) -> list[dict]:
    keep = [r for r in rows if 0 <= now - r["at"] < HOLD_S and sale_id(r.get("sale")) != sale_id(sale) and r.get("place") != place]
    return [*keep[-9:], {"sale": sale, "place": place, "stamps": taken, "at": int(now), "codes": [plain(c, 20) for c in codes]}]


def on_this_sale(text, sale: str) -> tuple[int, str]:
    """The stamps the rewards on this sale take, and their codes, from the card's note. The till sends its key no coupon, so this is what the check let through; the
    key says *with* the code, which stays true when the cashier has taken it off since."""
    mine = [r for r in holds_of(text) if sale and sale_id(r.get("sale")) == sale_id(sale)]
    codes = mine[-1].get("codes") if mine else None
    return (mine[-1]["stamps"], " and ".join(map(str, codes)) if isinstance(codes, list) and codes else "the reward") if mine else (0, "")


# ---------- the till's key ----------

KEY_TITLE = "Stamp card"
NO_CUSTOMER = "Add the customer to the sale first, then press this key again."
NOTHING_RUNNING = "No stamp campaign is running at this till today."
NOT_PART = "This customer is not part of a stamp campaign at this till."


def message(body: str, level: str = "info", title: str = KEY_TITLE) -> dict:
    return {"message": {"title": title, "body": plain(body, BODY_MAX), "level": level}}


def holder(held: int) -> str:
    return f"This customer has {stamps(-held)} to make up" if held < 0 else f"This customer holds {stamps(held)}"


def one_for(c: Campaign) -> str:
    """What earns a stamp, as the cashier adds it up on the sale in front of them: the till sends its key no price."""
    of = " of the goods that count" if c.lists else ""
    each = ("unit" if c.per == 1 else f"{c.per.normalize():,f} units") if c.units else f"{c.per:,.2f}"
    return f"1 stamp for each {each}{of}" + (f", at most {c.most:,}" if c.most > 0 else "")


def key_text(c: Campaign, held: int, today: datetime.date, most: int, taken: int = 0, codes: str = "", alone: bool = True) -> str:
    """One campaign for the cashier: the stamps held, what is left with a reward already on this sale, the rewards that is enough for (any one of them) with their codes,
    the next one in the customer's words, what this sale adds, and the last day. When it does not all fit, a last day more than two weeks away goes first; if that is not enough it stays, and what each reward is goes, then the lowest rewards. Not
    ``alone``: beside another campaign there is room for the stamps and the rewards, and no more."""
    left = held - taken
    reached = [s for s in c.steps if s.on_offer and s.need <= left]
    ahead = next((s for s in c.steps if s.on_offer and s.need > left), None) if today <= c.until else None
    head = f"{holder(held)}." + (f" If {codes} {'stay' if ' and ' in codes else 'stays'} on this sale, {left:,} left." if taken else "")
    adds = f" Once paid, this sale adds {one_for(c)}." if today <= c.until else " Collecting has ended."
    adds, last = (adds, f" Rewards until {day_text(c.swap)}.") if alone else ("", "")
    without = [f"{s.need} ({plain(s.code, 20)})" for s in c.steps if s.on_offer and s.need <= held] if taken and not reached else []      # the cashier may have taken it off since
    head += f" Without {'them' if ' and ' in codes else 'it'}, enough for {' or '.join(without)}." if without else ""
    full, words, day = True, 60, last
    while True:
        each = [f"{s.need} ({plain(s.code, 20)}{': ' + plain(s.reward, 60) if full and s.reward else ''})" for s in reached]
        got = f" Enough for {' or '.join([', '.join(each[:-1]), each[-1]] if each[1:] else each)}." if reached else ""
        to_go = f" {stamps(ahead.need - left).replace(' ', ' more ')} for: {plain(ahead.reward or ahead.code, words)}." if ahead else ""
        said = head + got + to_go + adds + last
        if len(said) <= most or not reached and words <= 20:
            return said
        if full and reached and last and today <= c.until and (c.swap - today).days > 14:   # what a reward is comes before a last day that is weeks away
            last = ""
        elif full and reached:
            full, last = False, day
        elif words > 20:
            words -= 10
        else:
            reached = reached[1:]


def key_answer(cards: list[tuple[Campaign, Card, tuple[int, str]]], today: datetime.date, any_running: bool = True) -> dict:
    """``cards``: each campaign giving at this till that the customer takes part in, with their card and what the rewards on this sale take."""
    if not cards:
        return message(NOT_PART if any_running else NOTHING_RUNNING)
    parts, room = [], BODY_MAX
    for i, (c, k, on) in enumerate(cards[:2]):
        name = f"{plain(c.title, 30)}: " if len(cards) > 1 else ""
        parts.append(name + key_text(c, k.held, today, (room if i or len(cards) == 1 else BODY_MAX // 2 - 1) - len(name), *on, alone=len(cards) == 1))
        room -= len(parts[-1]) + 1
    return message(" ".join(parts), "success" if any(s.on_offer and s.need <= k.held - on[0] for c, k, on in cards for s in c.steps) else "info")


# ---------- after payment and on the receipt ----------

NO_NAME = "No stamps: no customer on this sale."


def earn_answer(cards: list[tuple], invoice: str) -> dict:
    earned, other = [], []
    for c, k, _on in cards:
        n, took = k.of_sale.get(invoice, (0, 0))
        now = f"{stamps(-k.held)} to make up." if k.held < 0 else f"You hold {k.held:,}."
        words = f"{f'+{n}, ' if n else ''}-{stamps(took)}. {now}" if took else f"+{stamps(n)}. {now}" if n else f"You hold {stamps(k.held)}." if k.held > 0 else now if k.held < 0 else ""
        if not words:
            continue
        if len(cards) > 1:
            words = fit("{title}: ", LINE_MAX - len(words), title=c.title) + words
        (earned if n else other).append(words)
    lines = [*earned, *other][:3]
    return {"verdict": "earned" if earned else "none", **({"lines": lines} if lines else {})}


# ---------- the button on a campaign, in Desk ----------

LOOK_TITLE = "Check campaign"
ANOTHERS = "{code} also {belongs} to {title}, which is {state}. Make {new} for this campaign: where both run, the tills refuse {it}."
SWITCHED_OFF = "{code} is switched off, so no till takes it. Tick Active on the coupon."
NOT_AT = "{code} {isnt} for {store}: put every store that takes part on the coupon, under Applicability."
ENDS_EARLY = "{code} {ends} before {day}, the last day for rewards: change End Date on the coupon."
WRONG = {"its days": "Put its days in order first.", "what one stamp takes": "Say what one stamp takes first.", "its steps": "Add a step under Rewards first."}
LIMIT_FROM = "Retail Setting"                           # where the stores' limit on a sale's discounts stands; the site copies it onto each card
SHIPPED_LIMIT = Decimal(15)                             # the stores' limit on a sale's discounts as iVendNext ships it


def both_words(words: list[str]) -> str:
    return " and ".join([", ".join(words[:-1]), words[-1]] if words[1:] else words)


def amount(v: Decimal) -> str:
    return f"{v:,.2f}"


def told(given, used, off) -> str:
    given, used = num(str(given)), num(str(used))
    return f"{stamps(int(given))} given, {int(used):,} {'reward' if used == 1 else 'rewards'} used" + ("" if off is None else f", {amount(num(str(off)))} off")


def not_at(c: Campaign, terms: list[dict], tills: list[dict], sources: list[dict]) -> list[str]:
    """A coupon names the stores that take it, and its own last day. Each is said here, or the cashier hears it with the customer in front of them."""
    code, stores = {r["name"]: plain(r.get("coupon_code") or r["name"], 20) for r in terms}, {}
    for x in sources:
        stores.setdefault(x["name"], set()).add(x.get("at"))
    at = {t["warehouse"]: plain(t.get("store") or t["warehouse"], 30) for t in tills if t.get("warehouse") and not t.get("disabled")}
    gone: dict[tuple, list[str]] = {}
    for n in code:
        if away := tuple(sorted(at[w] for w in at if w not in stores.get(n, ()))):
            gone.setdefault(away, []).append(code[n])
    said = [fit(NOT_AT, 160, code=both_words(who), isnt="are not" if who[1:] else "is not", store=away[0] + (f" and {len(away) - 1:,} more" if away[1:] else "")) for away, who in gone.items()]
    early = [code[r["name"]] for r in terms if r.get("has_valid_date") and c.swap and (ends := date_of(r.get("end_date"))) and ends < c.swap]
    return said + ([fit(ENDS_EARLY, 160, code=both_words(early), ends="end" if early[1:] else "ends", day=day_text(c.swap))] if early else [])


def past_the_limit(terms: list[dict], tills: list[dict], limit: tuple | None) -> str:
    """Which rewards make a till ask for a manager, and when. The site adds a sale's discounts together and compares them, in percent of the sale, with the till's own
    limit, else the stores'. A percentage passes it when little else is on the sale; an amount passes it on a sale below amount ÷ limit. ``limit``: the stores', with the
    day it was read; None when nobody has a card yet, so the site has not told it."""
    stores = num(limit[0]) if limit else SHIPPED_LIMIT
    limits = {t["name"]: num(t.get("own_limit")) or stores for t in tills} or {"": stores}
    low = min(limits.values())
    where = sorted(t for t, v in limits.items() if v == low)
    theirs = any(num(t.get("own_limit")) for t in tills if t["name"] in where)
    parts, small = [], []
    for r in terms:
        code, off = plain(r.get("coupon_code") or r["name"], 20), num(r.get("discount_percent"))
        if low <= 0 and off:                            # a limit of 0: every discount asks
            parts.append(code)
        elif r.get("discount_type") == "Percent" and off > low:
            parts.append(f"{code} ({off.normalize():,f}% off)")
        elif r.get("discount_type") == "Amount" and off and low < 100:
            small.append(f"{code} on a sale under {amount((off * 100 / low).quantize(Decimal('0.01')))}")
    if not parts and not small:
        return ""
    at = "" if len(set(limits.values())) == 1 else f" at {plain(where[0], 30)}" + (f" and {len(where) - 1:,} more" if where[1:] else "")
    known = "" if theirs else f" as of {day_text(limit[1])}" if limit else " iVendNext ships with (your stores may have another)"
    few = lambda all_, n: all_ if len(all_) <= n + 1 else [*all_[:n], f"{len(all_) - n} others"]      # noqa: E731
    for n in range(8, 0, -1):                           # as many rewards by name as leave room for what comes after
        said = ([both_words(few(parts, n)) + ("" if low <= 0 else ", unless enough else is on the sale")] if parts else []) + few(small, n)
        out = f"Past the {low.normalize():,f}% discount limit{at}{known}, the till asks for a manager: {'; '.join(said)}."
        if len(out) <= 210:
            break
    return out


def look_answer(name: str, c: Campaign, others: dict[str, Campaign], terms: list[dict], tills: list[dict], sums: list[dict], earned: Decimal, limit, today: datetime.date, sources: list[dict]) -> dict:
    """What *Check campaign* says, the first thing to put right first. ``others``: the campaigns that name a coupon of this one too; ``sums``: what each till gave and took,
    from the cards; ``earned``: the stamps on all of them, and a card last worked out before it had a line for each till is in no sum."""
    code = {r["name"]: r.get("coupon_code") or r["name"] for r in terms}
    said, level, over = [], "success", bool(c.swap and today > c.swap + datetime.timedelta(days=1))
    for o in sorted(others.values(), key=lambda x: not x.giving):
        both = [code.get(s.coupon, s.coupon) for s in c.steps if s.coupon in {x.coupon for x in o.steps}]
        if (o.swap or today) < today or c.giving and not o.giving or c.tills and o.tills and not c.tills & o.tills or not both:
            continue                                    # one that is over takes no reward; a draft beside a running one is the one to put right; two with no till in common may share
        many = len(both) > 1
        said.append(fit(ANOTHERS, 200, code=both_words(both), title=o.title, state="running" if o.giving else "not running",
                        belongs="belong" if many else "belongs", new="other coupons" if many else "another coupon", it="them" if many else "it"))
    if not c.giving:                                    # while it runs, a coupon switched off is a reward taken back on purpose
        said += [fit(SWITCHED_OFF, 120, code=code[r["name"]]) for r in terms if not r.get("active")]
    said += [] if over else not_at(c, [r for r in terms if r.get("active")], tills, sources)
    if c.wrong:
        said.append(WRONG[c.wrong])
    if said:
        level = "warning"
    given = sum((num(x["given"]) for x in sums), Decimal(0))
    if earned or given or any(x["used"] for x in sums):
        used, off = (sum((num(x[k]) for x in sums), Decimal(0)) for k in ("used", "off"))
        said.append(f"So far {told(given, used, off if len({t.get('currency') for t in tills}) < 2 else None)}.")       # amounts in two currencies have no sum
    elif c.giving and not said:
        said.append("It is running. No stamps are given yet.")
    past = "" if over else past_the_limit([r for r in terms if r.get("active")], tills, limit)
    if past:
        said.append(past)
        level = "info" if level == "success" else level
    if over:
        said.append("It is over.")
    elif level != "warning" and not c.giving:
        said.append("Choose Start or Resume under Actions." if past else "No reward goes past the discount limit. Choose Start or Resume under Actions.")
    if earned > given:
        said.append(f"Not in it yet: {stamps(int(earned - given))} on cards from before the app's update.")
    out, again = "", " Then check again."                # whole sentences, as many as fit; what is left out is said after the next press
    for i, x in enumerate(said):
        if out and len(out) + 1 + len(x) + (len(again) if said[i + 1:] else 0) > BODY_MAX:
            out += again if level == "warning" else ""
            break
        out = f"{out} {x}".strip()
    else:
        for x in sorted(sums, key=lambda x: (-num(x["off"]), -num(x["given"]))) if sums[1:] else ():     # then the tills, the one that gave most away first
            if len(out) + len(line := f" {plain(x['till'], 30)}: {told(x['given'], x['used'], x['off'])}.") > BODY_MAX:
                break
            out += line
    return {"message": {"title": LOOK_TITLE, "body": plain(out, BODY_MAX), "level": level}}


# ---------- the customer's page ----------

def card_number(site: str, campaign: str, customer: str, nth: int = 0) -> str:
    """A card's own number: the same for the same campaign and customer, so two looks at once make one card. ``nth`` when a customer was renamed and another
    took the old name."""
    raw = hashlib.sha256(f"stc1|{site}|{campaign}|{customer}|{nth}".encode()).digest()
    return base64.b32encode(raw).decode()[:10]


def sign(secret: bytes, site: str, number: str) -> str:
    return base64.urlsafe_b64encode(hmac.new(secret, f"stc1|{site}|{number}".encode(), hashlib.sha256).digest()).decode()[:SIG_LEN]


def link_of(page: str, site: str, number: str, secret: bytes) -> str:
    """The customer's link, with no end date: the page, the retailer's site and the card with its signature, after ``#`` (never sent in an address, never in
    a log)."""
    return f"{page.rstrip('/')}/#s={urllib.parse.quote(site, safe='')}&t={urllib.parse.quote(f'{number}.{sign(secret, site, number)}', safe='')}"


def number_of(site: str, token, secrets: list[bytes]) -> str | None:
    """The card a link names, when its signature is the retailer's (the current secret or the one before): else None, and nothing is read."""
    if not isinstance(token, str) or len(token) > 100 or "." not in token:
        return None
    number, _, sig = token.rpartition(".")
    return number if number and any(hmac.compare_digest(sign(s, site, number), sig) for s in secrets) else None


def link_holds(link, page: str, site: str, number: str, secrets: list[bytes]) -> bool:
    return any(link == link_of(page, site, number, s) for s in secrets)


STORES_MOST = 12                                        # the stores named on the page; the rest are counted


def page_of(c: Campaign, held: int, today: datetime.date, tills: list[dict] = ()) -> dict:
    """What the customer reads: no name, no phone, no purchase and no coupon code. ``tills``: the tills that take part, with their store, company and currency."""
    if not c.swap or today > c.swap + datetime.timedelta(days=1):                 # as long as the till lets a reward through (``open_on``)
        return {"state": "closed", "title": plain(c.title, 80)}
    collecting = today <= c.until
    open_ = [t for t in tills if not t.get("disabled")] or tills                 # a closed till stays on the campaign, and its store is no place to send a customer
    stores = sorted({plain(t.get("store") or t["name"], 60) for t in open_}) if c.tills else []
    company, currency = next((t["company"] for t in tills if t.get("company")), c.company), {t.get("currency") for t in tills}
    return {"state": "open" if c.giving else "paused", "title": plain(c.title, 80), "held": max(held, 0), "owed": max(-held, 0),
            "company": plain(company, 80), "stores": stores[:STORES_MOST], "more_stores": len(stores[STORES_MOST:]), "all_stores": not c.tills,
            "currency": currency.pop() if len(currency) == 1 and None not in currency else "",
            "collect_until": c.until.isoformat(), "swap_until": c.swap.isoformat(),
            **({"one_for": float(c.per), "units": c.units, "some_goods": c.lists} if collecting else {}),
            "steps": [{"stamps": s.need, "reward": plain(s.reward, 60), "more": max(s.need - held, 0),
                       **({"to_go": float((s.need - held) * c.per)} if collecting and s.need > held else {})} for s in c.steps if s.on_offer]}
