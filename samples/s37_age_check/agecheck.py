"""S37 — *Age-restricted sale check*: the pure core (no framework, no network), shared by the service and its tests.

Two extension points, one app:

- **a capture on scan** (``capture/1``): the product calls it only for an item its filter names (the item's own
  *Customers must be at least this old* holds a value, or its group is one the shop named on the service). ``on_scan``
  answers ``notice`` with the date of birth the customer must be born on or before, and a sale detail,
  ``<prefix> ID Checked``, holding *"18 or over"*. The till shows the sentence and the value on one sheet: **Add with
  these details** puts the item on the sale and records the check; **Don't add it** leaves both off.
- **a check before payment** (``check/1``): when the cashier presses Pay, ``on_check`` refuses the sale when a line it
  sells needs an age the sale's recorded check does not cover: no check recorded (an item picked while the till was offline, or a
  *Don't add it* earlier), or a lower age than the line needs. The cashier can type the age in *Sale details*. A check
  typed as an age alone (*19*) is most likely the age the ID shows: under the line's age, the refusal says to take the
  line off, or, if their ID shows the line's age or over (a cashier may have typed an earlier line's age), to enter it.

An item's age is its own *Customers must be at least this old* when above 0, else the nearest item group above it (itself
included) that has one (``age_of``). A return is judged only for what it sells (an exchange's new lines).

**Selling hours** (since 0.3): the settings' table *Selling hours* names, for an item group (and the groups below it), the
hours it may be sold, for every store or one store, every day or one day (``hours_of``, ``open_now``). Outside them the scan
refuses the item (``on_scan_closed``) and Pay refuses the line (``on_check_closed``), before any age. The hours and the date
of birth are counted on the store's own clock (``local_now``): its time zone, else the settings' hours from UTC.

⛔ No answer moves money: no price, no line, no payment. No date of birth or ID number is asked or kept: the record is
the age band the cashier confirmed.

``verify`` and ``plain`` are S23's (``samples/s23_till_guard/guard.py``), copied: a defect there is a defect here.
``groups_of`` reads the group tree as S36's does (``samples/s36_duty_free/dutyfree.py``).
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import re
import threading
import time
import zoneinfo

SKEW_S = 300          # a request stamped further than this from our clock is refused (a replay window, not a clock)
TEXT_MAX = 140        # every sentence the till shows: plain text, 1 to 140 characters (the extension points' rule)
CHECKED = "ID Checked"                      # the sale detail is "<prefix> ID Checked"
ASKED_TTL = 4 * 3600  # how long a sale's asked ages are remembered (a sale stays open on a till for hours at most)
ASKED_MAX = 20000     # sales remembered per running copy; the oldest go first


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


def plain(text, n: int = TEXT_MAX) -> str:
    """Plain text the till accepts: printable, no ``<`` or ``>``, at most ``n`` characters."""
    text = "".join(ch for ch in str(text) if ch.isprintable()).replace("<", "").replace(">", "").strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _age(v) -> int:
    """A whole age from 1 to 120, else 0 (no limit)."""
    return int(v) if _number(v) and v == int(v) and 0 < v <= 120 else 0


def check_context(body: dict) -> dict:
    """The check's context, or ``ValueError`` — only the shape this app reads, checked before any decision."""
    if not isinstance(body, dict) or body.get("point") != "check/1":
        raise ValueError("not a check/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or ctx.get("stage") not in ("sale", "return"):
        raise ValueError("no context")
    lines, attrs = ctx.get("lines"), ctx.get("sale_attributes")
    if not isinstance(lines, list) or not all(
            isinstance(x, dict) and isinstance(x.get("item_code"), str) and isinstance(x.get("item_group"), str)
            and _number(x.get("qty_milli")) for x in lines):
        raise ValueError("lines are rows of item_code, item_group and qty_milli")
    if not isinstance(attrs, list) or not all(
            isinstance(a, dict) and isinstance(a.get("name"), str) and isinstance(a.get("value"), str) for a in attrs):
        raise ValueError("sale_attributes are rows of name and value")
    return ctx


def scan_context(body: dict) -> dict:
    """The capture's scan context, or ``ValueError``. This app answers the scan event only."""
    if not isinstance(body, dict) or body.get("point") != "capture/1":
        raise ValueError("not a capture/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or ctx.get("event") != "scan":
        raise ValueError("not a scan")
    line = ctx.get("line")
    if not isinstance(line, dict) or not isinstance(line.get("item_code"), str) or not line["item_code"]:
        raise ValueError("no line")
    if not isinstance(line.get("item_group", ""), str) or not isinstance(ctx.get("sale_ref") or "", str):
        raise ValueError("the line's group and the sale's reference are text")
    return ctx


def sells(ctx: dict) -> bool:
    """Whether the sale hands anything over: a line with a positive quantity (a refund's lines are all negative)."""
    return any(x["qty_milli"] > 0 for x in ctx["lines"])


def settings_of(record) -> dict:
    """The shop's settings, from its record *Default* (``None``: not made yet, so UTC and *see their ID*). Hours from
    UTC past ±14 read 0; *ask for ID if they look under* is a whole age, 0 when blank or not one; ``selling`` is the
    *Selling hours* table read by ``hours_of`` (a record from before 0.3 has none: no hours)."""
    r = record if isinstance(record, dict) else {}
    hours = r.get("hours_from_utc")
    return {"hours": float(hours) if _number(hours) and -14 <= hours <= 14 else 0.0,
            "look_under": _age(r.get("look_under")), "selling": hours_of(r.get("selling_hours"))}


DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _minutes(v):
    """A Time field (``10:00:00``, ``9:30:00.000000``) as minutes after midnight, else ``None`` (blank or not a time)."""
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})(?::\d{2}(?:\.\d+)?)?\s*", v) if isinstance(v, str) else None
    if not m or int(m.group(1)) > 24 or int(m.group(2)) > 59:
        return None
    return min(int(m.group(1)) * 60 + int(m.group(2)), 1440)


def hours_of(rows) -> dict:
    """The *Selling hours* table: ``{item group: [row, …]}``, each row ``{"store", "day", "from", "until"}`` (store ``""``:
    every store; day 0 to 6 from Monday, ``None``: every day; times in minutes, ``None`` when blank). A row with no item
    group, or a day that is not one, is skipped (Desk refuses both)."""
    out = {}
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or not isinstance(r.get("item_group"), str) or not r["item_group"]:
            continue
        day = r.get("day") or ""
        if day and day not in DAYS:
            continue
        out.setdefault(r["item_group"], []).append({
            "store": r["store"] if isinstance(r.get("store"), str) else "",
            "day": DAYS.index(day) if day else None,
            "from": _minutes(r.get("sell_from")), "until": _minutes(r.get("sell_until"))})
    return out


def hours_groups(item_group: str, groups: dict, selling: dict) -> list:
    """The groups whose selling hours may apply to an item of ``item_group``, the nearest first: its own group, then each
    group above it, that has rows."""
    g = groups.get(item_group)
    if not g:
        return [item_group] if item_group in selling else []
    above = [(groups[n][0], n) for n in selling if n in groups and groups[n][0] <= g[0] and g[1] <= groups[n][1]]
    return [n for _lft, n in sorted(above, reverse=True)]          # the largest lft is the nearest


def _rows_on(chain: list, selling: dict, store: str, day: int) -> tuple[str, list]:
    """``(group, rows)`` that apply at ``store`` on ``day``, the most specific first: the store's own rows for that day,
    else the store's own every-day rows, else the every-store rows for that day, else the every-store every-day rows;
    within each, the nearest group first. So a store with only its own Sunday row keeps the every-store hours on the other
    six days, and a group below with only a Sunday row keeps its parent's hours, and a store's no-licence row, otherwise."""
    for tier in ((store, day), (store, None), ("", day), ("", None)):
        for g in chain:
            found = [r for r in selling[g] if r["store"] == tier[0] and r["day"] == tier[1]]
            if found:
                return g, found
    return "", []


def _window(r) -> tuple[int, int] | None:
    """A row's (from, until) in minutes; ``None`` for a row with neither time (not sold that day)."""
    if r["from"] is None and r["until"] is None:
        return None
    return (r["from"] or 0, 1440 if r["until"] is None else r["until"])


def open_now(yesterday: list, today: list, local: datetime.datetime) -> bool:
    """Whether an item may be sold at ``local`` (the store's own clock), given the rows that apply yesterday and today. A
    window whose *until* is earlier than its *from* runs past midnight: its hours after midnight count on the next day,
    whatever that day's rows."""
    t = local.hour * 60 + local.minute
    for r in yesterday:
        w = _window(r)
        if w and w[1] < w[0] and t < w[1]:
            return True                                   # last night's window, still open
    if not today:
        return True                                       # no rule for this store on this day
    for r in today:
        w = _window(r)
        if w and ((w[0] <= t < w[1]) if w[0] < w[1] else t >= w[0]):
            return True
    return False


def _hhmm(m: int) -> str:
    return f"{m // 60 % 24:02d}:{m % 60:02d}"


def hours_today(today: list) -> str:
    """Today's hours in words, such as *10:00 to 22:00* or *10:00 to 14:00, 17:00 to 22:00*; ``""``: not sold today."""
    ws = sorted({w for r in today if (w := _window(r))})
    return ", ".join(f"{_hhmm(a)} to {_hhmm(b)}" for a, b in ws)


def local_now(settings: dict, zone: str = "", now: float | None = None) -> datetime.datetime:
    """The store's own clock: its time zone (the till's, on the store) when it is one, else UTC plus the settings' hours."""
    t = datetime.datetime.fromtimestamp(now if now is not None else time.time(), datetime.timezone.utc)
    if zone:
        try:
            return t.astimezone(zoneinfo.ZoneInfo(zone))
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            pass
    return t + datetime.timedelta(hours=settings["hours"])


def closed(item_group: str, groups: dict, settings: dict, store: str, local: datetime.datetime):
    """``(group, today's hours)`` when an item of ``item_group`` may not be sold now at ``store``, else ``None``."""
    chain = hours_groups(item_group, groups, settings["selling"])
    if not chain:
        return None
    g, today = _rows_on(chain, settings["selling"], store, local.weekday())
    _g, yesterday = _rows_on(chain, settings["selling"], store, (local.weekday() - 1) % 7)
    if open_now(yesterday, today, local):
        return None
    return g, hours_today(today)


def groups_of(records, prefix: str) -> dict:
    """The shop's item groups: ``{name: (lft, rgt, age)}``. Anything that is not a list of records with whole ``lft`` and
    ``rgt`` is ``ValueError`` (the service then answers 503: nothing was judged)."""
    field = prefix.lower().replace(" ", "_") + "_min_age"
    if not isinstance(records, list) or not all(
            isinstance(r, dict) and isinstance(r.get("name"), str) and isinstance(r.get("lft"), int)
            and isinstance(r.get("rgt"), int) for r in records):
        raise ValueError("the shop's item groups are not a list of records")
    return {r["name"]: (r["lft"], r["rgt"], _age(r.get(field))) for r in records}


def items_of(records, prefix: str) -> dict:
    """The items' own ages and templates: ``{item_code: (age, template or "")}`` (age 0: the group's age applies). A variant
    does not inherit a field its template gained later (the shop copies only the fields its Item Variant Settings list),
    so ``age_of`` falls back to the template's own age."""
    field = prefix.lower().replace(" ", "_") + "_min_age"
    if not isinstance(records, list) or not all(isinstance(r, dict) and isinstance(r.get("name"), str) for r in records):
        raise ValueError("the shop's items are not a list of records")
    return {r["name"]: (_age(r.get(field)), r.get("variant_of") if isinstance(r.get("variant_of"), str) else "")
            for r in records}


def age_of(item_code: str, item_group: str, items: dict, groups: dict) -> int:
    """The age a customer must be to buy this item: its own when above 0, else its template's own (a variant), else the
    nearest group with one (the group itself, then each group above it), else 0."""
    own, template = items.get(item_code) or (0, "")
    own = own or (items.get(template) or (0, ""))[0]
    if own:
        return own
    g = groups.get(item_group)
    if not g:
        return 0
    above = [(lft, age) for lft, rgt, age in groups.values() if age and lft <= g[0] and g[1] <= rgt]
    return max(above)[1] if above else 0          # the largest lft is the nearest: the tree nests by lft/rgt


def today_at(hours: float, now: float | None = None) -> datetime.date:
    """The shop's own date: UTC plus the shop's hours from UTC."""
    t = datetime.datetime.fromtimestamp(now if now is not None else time.time(), datetime.timezone.utc)
    return (t + datetime.timedelta(hours=hours)).date()


def born_by(today: datetime.date, age: int) -> datetime.date:
    """The latest date of birth of a customer who is ``age`` today. 29 February, in a year without one, is the 28th."""
    try:
        return today.replace(year=today.year - age)
    except ValueError:
        return today.replace(year=today.year - age, day=28)


def on_scan_closed(group: str, today: str) -> dict:
    """A restricted item scanned outside its selling hours: refused, with the hours it is sold today."""
    if today:
        return {"verdict": "refuse", "reason": plain(f"{group}: not sold now. Sold {today} today.")}
    return {"verdict": "refuse", "reason": plain(f"{group}: not sold at this store today.")}


def on_check_closed(ctx: dict, shut: list) -> dict | None:
    """``shut`` is each line's ``closed`` answer (``None``: open), in the order of ``ctx["lines"]``. The sold lines outside
    their hours are refused together: the first named with its group's hours today, and how many more there are, so the
    cashier takes them all off in one go; ``None`` when every sold line is open."""
    out = [i for i, (line, c) in enumerate(zip(ctx["lines"], shut)) if c and line["qty_milli"] > 0]
    if not out:
        return None
    i, more = out[0], len(out) - 1
    line, (group, today) = ctx["lines"][i], shut[i]
    n = line.get("line_no") or i + 1
    lines = f"Line {{n}}: {{item}} and {more} more {'line' if more == 1 else 'lines'} are" if more else "Line {n}: {item} is"
    off = "Take them off." if more else "Take it off."
    text = (lines + " not sold now ({group}: {today} today). " + off if today
            else lines + " not sold at this store today. " + off)
    group = plain(group, 40)
    room = TEXT_MAX - len(text.format(n=n, item="", group=group, today=today))   # the name is cut, never what to do
    item = plain(line.get("item_name") or line.get("item_code"), max(room, 1))
    return {"verdict": "refuse", "reason": plain(text.format(n=n, item=item, group=group, today=today))}


def checked_value(age: int) -> str:
    return f"{age} or over"


def _checked(ctx: dict, prefix: str):
    want = f"{prefix} {CHECKED}"
    value = next((a["value"] for a in ctx["sale_attributes"] if a["name"] == want), "")
    return re.fullmatch(r"\s*(\d{1,3})\s*(\+|or over)?\s*", value, re.IGNORECASE)


def checked_age(ctx: dict, prefix: str) -> int:
    """The age the sale's *ID Checked* detail records: a whole age alone, as the scan writes it (*"18 or over"*) or the
    cashier types it (*18*, *18+*), else 0. Anything else, such as a date of birth typed in, is no check."""
    m = _checked(ctx, prefix)
    return _age(int(m.group(1))) if m else 0


def checked_as_read(ctx: dict, prefix: str) -> bool:
    """Whether the check is an age typed alone (*19*: the age the cashier read on the ID), not a band the cashier
    confirmed (*18 or over*, as the scan writes it, or *18+*)."""
    m = _checked(ctx, prefix)
    return bool(m and not m.group(2))


def on_scan(ctx: dict, age: int, settings: dict, today: datetime.date, prefix: str) -> dict:
    """A restricted item: the date to compare and the record of the check, on one sheet. An age of 0 (a group the shop
    named on the service with no age set): allow, nothing shown. The sentence does not name the item: the scan's context
    carries only its code, and the till names the item by its name right under the sentence."""
    if not age:
        return {"verdict": "allow"}
    d = born_by(today, age)
    look = settings["look_under"]
    ask = f"Ask for ID if they look under {look}." if look > age else "See their ID."
    return {"verdict": "notice",
            "message": plain(f"Customers {age} or over. Born on or before {d.day} {d:%b %Y}. {ask}"),
            "sale_attributes": [{"sale_attribute": f"{prefix} {CHECKED}", "attribute_value": checked_value(age)}]}


def on_check(ctx: dict, ages: list, checked: int, as_read: bool = False) -> dict:
    """``ages`` is each line's age, in the order of ``ctx["lines"]``. The highest age a sold line needs above the recorded
    check is refused, naming its first line by the item's name; otherwise allow. ``as_read``: the check is an age typed
    alone (``checked_as_read``), most likely the age the ID shows, so the line comes off unless the ID shows its age."""
    short = [(age, i) for i, (line, age) in enumerate(zip(ctx["lines"], ages)) if line["qty_milli"] > 0 and age > checked]
    if not short:
        return {"verdict": "allow"}
    age = max(a for a, _ in short)
    i = next(i for a, i in short if a == age)
    line = ctx["lines"][i]
    n = line.get("line_no") or i + 1
    if checked and as_read:
        text = ("Line {n}: {item} is for {age} or over. "
                "The ID check says {checked}: under {age}, take it off; if their ID shows {age} or over, enter {age}.")
    elif checked:
        text = ("Line {n}: {item} is for customers {age} or over; the sale's ID check says {checked}. "
                "See their ID, then enter {age} in Sale details.")
    else:
        text = ("Line {n}: {item} is for customers {age} or over. "
                "See their ID, then enter {age} in Sale details, or take it off.")
    room = TEXT_MAX - len(text.format(n=n, item="", age=age, checked=checked))   # the name is cut, never what to do
    item = plain(line.get("item_name") or line["item_code"], max(room, 1))
    return {"verdict": "refuse", "reason": plain(text.format(n=n, item=item, age=age, checked=checked))}


class Asked:
    """Which ages this running copy has asked about on each sale (by the shop and the sale's reference), so a basket of
    wine is asked about once, not per bottle. Remembered ``ASKED_TTL`` seconds; the oldest go past ``ASKED_MAX``. The
    till does not say whether the cashier added the item: a sale asked about and then refused at the scan is caught by
    the check at Pay."""

    def __init__(self, clock=time.monotonic):
        self.clock, self.seen, self.lock = clock, {}, threading.Lock()

    def covered(self, shop: str, sale_ref: str, age: int) -> bool:
        if not sale_ref:
            return False                         # a first scan from a till older than build 2.1.0.698 has no reference yet
        with self.lock:
            hit = self.seen.get((shop, sale_ref))
        return bool(hit and self.clock() - hit[0] < ASKED_TTL and hit[1] >= age)

    def remember(self, shop: str, sale_ref: str, age: int) -> None:
        if not sale_ref:
            return
        with self.lock:
            now, old = self.clock(), self.seen.pop((shop, sale_ref), None)
            kept = old[1] if old and now - old[0] < ASKED_TTL else 0
            self.seen[(shop, sale_ref)] = (now, max(age, kept))
            while len(self.seen) > ASKED_MAX:
                self.seen.pop(next(iter(self.seen)))
