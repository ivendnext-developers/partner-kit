"""S44 — *Lucky draw*: the pure core (no framework, no network), shared by the service and its tests.

The shop's two Desk buttons on a campaign (the Desk action extension point, ``desk_action/1``) each send one signed POST
per press:

    {"point": "desk_action/1", "context": {"v": 1, "action", "label", "user", "lang",
                                           "records": [{"doctype": "PP LDW Campaign", "name", "fields": {"name"}}],
                                           "inputs": {}, "idempotency_key"}}

``verify`` checks the signature the shop puts on every call; ``campaign_of`` takes the press's one campaign;
``rules_of`` reads the campaign's own rule (dates, spend per entry, winners, reserves); ``orders_once`` makes one sale of
each order (never its hand-over, never the version a change replaced); ``entries_of`` counts each qualifying till sale's
entries, net of its returns; ``draw`` picks the winners and reserves, one prize per customer,
each entry with the same chance; ``fingerprint`` names the entry list so a later count can prove it was the same; the
``*_answer`` functions build the reply in the extension point's closed vocabulary. ⛔ The answer never writes anything:
the service writes the campaign itself, with its own API key and its own rights, BEFORE it answers.
"""

from __future__ import annotations

import base64
import bisect
import datetime
import hashlib
import hmac
import time
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, InvalidOperation

PREFIX = "PP LDW"
CAMPAIGN = "PP LDW Campaign"
SKEW_S = 300             # a request stamped further than this from our clock is refused (a replay window, not a clock)
DRAWN = "Drawn"
DRAW_RECORD = ("drawn_on", "draw_fingerprint", "drawn_numbers")
NOT_A_SALE = ("Delivery", "Quotation")      # a till document's transaction_mode: a delivery hands over goods an order or a
# sale already counted (it carries their prices again); a quotation sells nothing
PREVIOUS = "custom_pos_recall_reference"    # on an order: the order it replaces (a change books a new one, and both stay)


def already_drawn(c: dict) -> bool:
    """Drawn by its status, or by any part of a draw's record or results left on it (a status set back to Open by hand
    does not open a second draw)."""
    return c.get("status") == DRAWN or any(c.get(k) for k in DRAW_RECORD) or bool(c.get("results"))


def use_prefix(prefix: str):
    """The record type under another prefix: *IVENDNEXT LDW Campaign* for the library's app."""
    global PREFIX, CAMPAIGN
    PREFIX, CAMPAIGN = prefix, f"{prefix} Campaign"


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


def campaign_of(body: dict) -> tuple[str, str]:
    """(the campaign's name, the pressing user), or ``ValueError`` — checked before anything is read or written."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    if len(ctx["records"]) != 1:
        raise ValueError("one campaign a press")
    rec = ctx["records"][0]
    if not isinstance(rec, dict) or rec.get("doctype") != CAMPAIGN or not isinstance(rec.get("name"), str) \
            or not rec["name"]:
        raise ValueError("not a campaign")
    user = ctx.get("user")
    return rec["name"], user if isinstance(user, str) else ""


def date_of(v) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def _money(v) -> Decimal | None:
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        return None
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def _whole(v, default: int = 0) -> int | None:
    """A whole number the shop typed (blank: the default), or None when it is not one."""
    if v is None or v == "":
        return default
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def today_at(hours, now: float | None = None) -> datetime.date:
    """The shop's own day: UTC moved by the campaign's hours from UTC (blank: UTC)."""
    t = datetime.datetime.fromtimestamp(now if now is not None else time.time(), datetime.timezone.utc)
    return (t + datetime.timedelta(hours=hours if isinstance(hours, (int, float)) and not isinstance(hours, bool)
                                   else 0)).date()


class Rules:
    def __init__(self, company, start, end, spend, most, winners, reserves, tills, groups):
        self.company, self.start, self.end, self.spend, self.most = company, start, end, spend, most
        self.winners, self.reserves, self.tills, self.groups = winners, reserves, tills, groups


def rules_of(c: dict) -> Rules | str:
    """The campaign's rule, or the sentence that says what to fix (shown to the manager)."""
    start, end = date_of(c.get("from_date")), date_of(c.get("to_date"))
    if not c.get("company") or not start or not end:
        return "Fill the campaign's company and its first and last days, then press again."
    if end < start:
        return "The campaign's last day is before its first. Fix the dates, then press again."
    spend = _money(c.get("spend_per_entry"))
    if spend is None or spend <= 0:
        return "Fill the spend for one entry (such as 200), then press again."
    most, winners, reserves = _whole(c.get("most_entries_per_sale")), _whole(c.get("winners"), 1), \
        _whole(c.get("reserves"))
    if most is None or most < 0:
        return "Most entries per sale is a whole number, or 0 for no limit."
    if winners is None or winners < 1:
        return "Winners is a whole number, at least 1."
    if reserves is None or reserves < 0:
        return "Reserves is a whole number, 0 or more."
    hours = c.get("hours_from_utc")
    if hours not in (None, "") and (isinstance(hours, bool) or not isinstance(hours, (int, float))
                                    or not -12 <= hours <= 14):
        return "Hours from UTC is between -12 and 14 (4 for Dubai, -6 for Mexico City), or blank for UTC."
    tills = sorted({r.get("pos_profile") for r in c.get("tills") or [] if isinstance(r, dict) and r.get("pos_profile")})
    groups = sorted({r.get("customer_group") for r in c.get("customer_groups") or []
                     if isinstance(r, dict) and r.get("customer_group")})
    return Rules(c["company"], start, end, spend, most, winners, reserves, tills, groups)


def paid(sale: dict) -> Decimal | None:
    """The sale's total, in the company's currency: the rounded total when the shop rounds, else the total. An order with
    a deposit, and a sale on account, stand at their whole total."""
    rounded = _money(sale.get("base_rounded_total"))
    return rounded if rounded else _money(sale.get("base_grand_total"))


def groups_under(tree: list[dict], chosen: list[str]) -> set[str]:
    """The chosen customer groups and every group below one of them (the tree's lft and rgt)."""
    spans = [(g.get("lft"), g.get("rgt")) for g in tree if isinstance(g, dict) and g.get("name") in chosen]
    spans = [(l, r) for l, r in spans if isinstance(l, int) and isinstance(r, int)]
    out = set(chosen)
    for g in tree:
        if isinstance(g, dict) and isinstance(g.get("lft"), int) and isinstance(g.get("rgt"), int) and any(l <= g["lft"] and g["rgt"] <= r
                                                                         for l, r in spans):
            out.add(g["name"])
    return out


def first_versions(sales: list[dict], changes: list[dict]) -> list[str]:
    """The documents a changed order's trail ends at that the campaign's own sales do not hold: an order first placed
    outside the campaign's days or tills, or the quote an order was made from (which names its quote in the same field).
    The service asks which are orders (``orders_once``'s ``outside``)."""
    held = {s.get("name") for s in sales}
    return sorted({trail[-1] for trail in _trails(changes) if trail[-1] not in held and trail[-2] in held})


def _trails(changes: list[dict]) -> list[list[str]]:
    """Each changed order as it stands today, back to the document it began as: ``[the last version, …, the first]``."""
    before = {c["name"]: c[PREVIOUS] for c in changes if isinstance(c, dict) and c.get("name") and c.get(PREVIOUS)}
    out = []
    for name in sorted(set(before) - set(before.values())):
        trail = [name]
        while trail[-1] in before and before[trail[-1]] not in trail:
            trail.append(before[trail[-1]])
        out.append(trail)
    return out


def orders_once(sales: list[dict], changes: list[dict], outside: set[str]) -> list[dict]:
    """The campaign's sales with every order in them once, ready for ``entries_of``.

    ``sales``: every submitted till document of the campaign's days and tills; ``changes``: the orders since its first
    day that replace another, on any till, on any day; ``outside``: those of ``first_versions`` that are orders.

    A hand-over is left out: the order, or the sale paid in full, is the sale. Of a changed order the last version counts,
    on the day, at the time and on the till the order was first placed: an order placed before the campaign is not in it,
    however it is changed, and one placed in it stays in it when it is changed after the last day. A return or a cancel
    needs nothing here: the till books it against the version that stands, and one booked before a change is already out
    of the lines the change keeps."""
    kept = {s["name"]: s for s in sales if isinstance(s, dict) and s.get("name")
            and s.get("transaction_mode") not in NOT_A_SALE}
    versions = {c["name"]: c for c in changes if isinstance(c, dict) and c.get("name")}
    for trail in _trails(changes):
        # what the order began as: the order first placed, or the one made from a quote (trail[-1] is then the quote)
        placed = None if trail[-1] in outside else kept.get(trail[-1]) or kept.get(trail[-2])
        for n in trail:
            kept.pop(n, None)
        if placed:
            kept[trail[0]] = {**versions[trail[0]], **{k: placed.get(k) for k in ("posting_date", "posting_time", "pos_profile")}}
    return list(kept.values())


def entries_of(sales: list[dict], returns: list[dict], walk_ins: set[str], rules: Rules,
               groups: set[str] | None) -> list[tuple[str, str, int]]:
    """Each qualifying sale's ``(sale, customer, entries)``, in sale order (date, time, name). A sale qualifies when it is
    inside the campaign's days, on one of its tills (all when none is listed), by a named customer (never a store's
    walk-in customer), in one of its groups or below one (all when none is listed). Its entries are its net total in the
    company's currency (less every return against it) divided by the spend for one entry, rounded down, at most the
    campaign's most per sale. Each sale is counted alone: what is left over is never carried to the next one. A sale with
    no whole entry is left out."""
    back: dict[str, Decimal] = {}
    for r in returns:
        amount = paid(r) if isinstance(r, dict) else None
        if amount is not None and r.get("return_against"):
            back[r["return_against"]] = back.get(r["return_against"], Decimal(0)) + amount
    out = []
    for s in sales:
        if not isinstance(s, dict) or not s.get("name"):
            continue
        customer, day = s.get("customer"), date_of(s.get("posting_date"))
        if not customer or customer in walk_ins or not day or not rules.start <= day <= rules.end:
            continue
        if rules.tills and s.get("pos_profile") not in rules.tills:
            continue
        if groups is not None and s.get("customer_group") not in groups:
            continue
        total = paid(s)
        if total is None:
            continue
        n = int(((total + back.get(s["name"], Decimal(0))) / rules.spend).to_integral_value(rounding=ROUND_FLOOR))
        if rules.most:
            n = min(n, rules.most)
        if n > 0:
            out.append((day, seconds_of(s.get("posting_time")), s["name"], customer, n))
    out.sort()
    return [(name, customer, n) for _, _, name, customer, n in out]


def seconds_of(t) -> float:
    """A sale's time as seconds after midnight. The shop sends it as text with no leading zero on the hour and with or
    without fractions of a second (``9:05:00``, ``14:30:12.512``), so text order is not time order."""
    try:
        h, m, s = str(t or "0:0:0").split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    except ValueError:
        return 0.0


# which count a fingerprint names: this one; the one before 1.3.0 (a store's own walk-in customer was counted, and is still on
# a site that has not updated the app); the one before 1.2.0 (every till document alone)
NAMED, ONCE, ALONE = "an order once, named customers\n", "an order once\n", ""


def fingerprint(entries: list[tuple[str, str, int]], count: str = NAMED) -> str:
    """SHA-256 of the entry list, one ``sale<TAB>customer<TAB>entries`` line each, in order: the same sales, counted
    again, give the same fingerprint. It opens with the count it is of, so a list counted as an earlier version did can never
    pass for this one: ``ALONE`` does not see an order changed after the last day, ``ONCE`` counts sales to nobody."""
    return hashlib.sha256((count + "\n".join(f"{s}\t{c}\t{n}" for s, c, n in entries)).encode()).hexdigest()


def taking_part(entries: list[tuple[str, str, int]], off: set[str]) -> list[tuple[str, str, int]]:
    """The entries that can win: none of a customer who is disabled now (``off``), as an erased one is."""
    return [e for e in entries if e[1] not in off]


def draw(entries: list[tuple[str, str, int]], places: int, randbelow, off: set[str] = frozenset()) -> list[dict]:
    """``places`` customers, each drawn once, in drawn order. Entries are numbered 1, 2, 3 … through the list; each draw
    picks one of the entries still in the pool, every one with the same chance (``randbelow(n)``: a whole number from 0
    to n-1, the service's cryptographic source), and its customer's every entry then leaves the pool. The entries of a customer in ``off`` are never in the
    pool, and keep their numbers: a number names the same sale whoever is disabled later. Each place names
    the drawn entry by its number in the whole list, its sale, and the customer's entries."""
    first, total = [], {}
    k = 1
    for sale, customer, n in entries:
        first.append(k)
        k += n
        total[customer] = total.get(customer, 0) + n
    pool = [i for i, e in enumerate(entries) if e[1] not in off]
    out = []
    while pool and len(out) < places:
        ends, at = [], 0
        for i in pool:
            at += entries[i][2]
            ends.append(at)
        r = randbelow(at)                                    # 0 … at-1: one entry of the pool
        j = bisect.bisect_right(ends, r)
        i = pool[j]
        sale, customer, _ = entries[i]
        number = first[i] + r - (ends[j - 1] if j else 0)
        out.append({"customer": customer, "entries": total[customer], "entry_no": number, "sale": sale})
        pool = [p for p in pool if entries[p][1] != customer]
    return out


def results_of(places: list[dict], winners: int) -> list[dict]:
    """The results table's rows: ranks from 1, the first ``winners`` places winners, the rest reserves."""
    return [dict(p, rank=i + 1, kind="Winner" if i < winners else "Reserve") for i, p in enumerate(places)]


def _fit(text: str, most: int = 280) -> str:
    return text if len(text) <= most else text[: most - 1] + "…"


def _n(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


def _stats(entries) -> tuple[int, int, int]:
    return len(entries), len({c for _, c, _ in entries}), sum(n for _, _, n in entries)


def message(body: str, level: str = "success", refresh: bool = False, title: str = "Lucky draw") -> dict:
    out = {"message": {"title": title, "body": _fit(body), "level": level}}
    if refresh:
        out["refresh"] = True
    return out


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def day_text(d: datetime.date) -> str:
    """A date as every reader of every date format reads it: 31 Dec 2026 (the campaign's form shows the site's own)."""
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def draw_from(end: datetime.date) -> str:
    return f" Draw winners from {day_text(end + datetime.timedelta(days=1))}."


def left_out(entries, off: set[str]) -> str:
    """What the disabled customers' sales would have given, in words, or nothing."""
    _, customers, n = _stats([e for e in entries if e[1] in off])
    if not n:
        return ""
    who = "1 disabled customer's" if customers == 1 else f"{customers:,} disabled customers'"
    return f" {who} {_n(n, 'entry is', 'entries are')} left out."


def count_answer(entries, draw_day_of: datetime.date | None = None, off: set[str] = frozenset()) -> dict:
    """The count; ``draw_day_of`` is the campaign's last day while it still runs, so the answer says when to draw;
    ``off``: the disabled customers, whose sales give no entry."""
    sales, customers, n = _stats(taking_part(entries, off))
    left = left_out(entries, off)
    after = draw_from(draw_day_of) if draw_day_of else ""
    if not n and left:
        return message("No entries yet." + left + after, "info", refresh=True)
    if not n:
        return message("No entries yet: no sale in the campaign's days, tills and customer groups reaches the spend for "
                       "one entry. A sale with no customer named on it is never an entry." + after, "info", refresh=True)
    return message(f"{_n(sales, 'sale', 'sales')} by {_n(customers, 'customer', 'customers')}: "
                   f"{_n(n, 'entry', 'entries')} so far." + left + after, refresh=True)


def draw_answer(results: list[dict], winners: int, reserves: int, entries, off: set[str] = frozenset()) -> dict:
    n = _stats(taking_part(entries, off))[2]
    got_w = sum(1 for r in results if r["kind"] == "Winner")
    got_r = len(results) - got_w
    body = f"Drew {_n(got_w, 'winner', 'winners')}"
    body += f" and {_n(got_r, 'reserve', 'reserves')}" if got_r else ""
    body += f" from {_n(n, 'entry', 'entries')}." + left_out(entries, off)
    if got_w + got_r < winners + reserves:
        body += f" Only {_n(len(results), 'customer has', 'customers have')} entries, so every one was drawn."
    return message(body + " The results are on the campaign.", refresh=True)


def drawn_answer(c: dict, same: bool) -> dict:
    """*Count entries* on a drawn campaign: whether its sales still give the entries it was drawn from. Nothing is
    written, so its counts, its results and the draw's record stay as the draw left them."""
    n = c.get("draw_entries")
    body = f"Drawn on {str(c.get('drawn_on') or '')[:20]} from {_n(n if isinstance(n, int) else 0, 'entry', 'entries')}. "
    if same:
        return message(body + "Counted again now: the same sales, the same entries. Nothing was changed.", "info")
    return message(body + "The sales are not the same now: one was brought back, changed, canceled or sent late, or a "
                   "customer changed group. The draw stands. Check each winner's sale before you hand over the prize.", "info")


def already_answer(drawn_on, drawn_by) -> dict:
    when = str(drawn_on or "")[:20] or "an earlier press"
    who = f" by {drawn_by}" if drawn_by else ""
    return message(f"Already drawn on {when}{who}. A draw is never repeated.", "warning", refresh=True)


# ---------- what a sale earned, said at the till (the extension point ``earn/1``, contracts/pages/earn.md) ----------
EARN_WALK_IN = "No entries: no customer on this sale."
EARN_LINE_MAX = 48


def _earn_fit(*options: str) -> str:
    return next((o for o in options if len(o) <= EARN_LINE_MAX), options[-1][:EARN_LINE_MAX])


def earn_answer(sale: dict | None, campaigns: list[tuple[dict, "Rules", set | None]], walk_in: bool,
                exponent: int = 2) -> dict:
    """The ``earn`` answer for one booked sale: for each running campaign whose till and group take it, the entries
    ``entries_of`` gives it (the count the campaign's *Count entries* press will reach for this sale before any return),
    one line a campaign, at most three. ``campaigns`` is ``(campaign, its rule, its groups or None)``. The lines print on
    the customer's receipt; a campaign the sale is outside of says nothing. It writes nothing."""
    def takes(rules: "Rules") -> bool:      # the campaign's days and tills hold the sale, whoever the customer
        day = date_of((sale or {}).get("posting_date"))
        return bool(day and rules.start <= day <= rules.end and (not rules.tills or sale.get("pos_profile") in rules.tills))
    if (sale or {}).get("transaction_mode") in NOT_A_SALE:      # goods handed over: their sale already said its entries
        return {"verdict": "none"}
    if walk_in or not sale or not sale.get("customer"):
        return ({"verdict": "none", "lines": [EARN_WALK_IN]} if sale and any(takes(r) for _, r, _ in campaigns)
                else {"verdict": "none"})
    earned, short = [], []
    for c, rules, groups in campaigns:
        got = entries_of([sale], [], set(), rules, groups)
        title = str(c.get("title") or c.get("name") or "").replace("<", "").replace(">", "").strip()
        if got:
            n = got[0][2]
            word = "entry" if n == 1 else "entries"
            earned.append(_earn_fit(f"{n} {word} in {title}.", f"{n} draw {word}."))
            continue
        in_scope = takes(rules) and (groups is None or sale.get("customer_group") in groups)
        total = paid(sale)
        if in_scope and total is not None and total < rules.spend:
            cur = str(c.get("currency") or "").strip()
            places = exponent if isinstance(exponent, int) and 0 <= exponent <= 4 else 2
            gap = (rules.spend - total).quantize(Decimal(1).scaleb(-places), rounding=ROUND_CEILING)   # never short
            short.append(_earn_fit(f"Spend {cur} {gap:,.{places}f} more for an entry.".replace("  ", " "),
                              "Spend a little more for a draw entry."))
    if earned:
        return {"verdict": "earned", "lines": earned[:3]}
    if short:
        return {"verdict": "none", "lines": short[:3]}
    return {"verdict": "none"}
