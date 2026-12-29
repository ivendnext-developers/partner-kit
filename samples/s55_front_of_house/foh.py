"""S55 — *Reservations*: the pure core (no framework, no network), shared by the service and its tests.

Five Desk buttons send one signed POST per press each (the Desk action extension point, ``desk_action/1``):

    Book      on a reservation        → /press/book     the table is held: no other booking overlaps it
    Seat      on a reservation or a   → /press/seat     the table's check opens through the till's open-check
              waiting party                             door (``check_open``), with the party's size
    No-show   on a reservation        → /press/noshow   the booking is a no-show, the store's deposit rule written on it
    Cancel    on a reservation        → /press/cancel   the booking is cancelled and its table freed
    Change    on a booked reservation → /press/change   its hold released, so its time or table can change

``verify`` checks the signature the shop puts on every call; ``records_of`` takes a press's record; ``span`` and
``clashes`` are the double-booking guard; ``seat_request`` builds the one call that opens a check; ``place_busy`` reads
the floor; ``next_hold`` is what the floor shows on a booked table, ``floor_holds`` the store's tables that need telling,
``Clock`` a store's wall clock against its site's. ⛔ No answer writes anything: the service writes through its own API key and its own rights, BEFORE it
answers. ⛔ The guest's name, phone, customer and notes are never read here: the app's user cannot read them.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import time

PREFIX = "PP FOH"
SKEW_S = 300                # a request stamped further than this from our clock is refused (a replay window, not a clock)
TEXT_MAX = 140              # the door keeps 140 characters of a label and a reference
BODY_WORDS = 280            # a Desk answer's body
SOURCE = "front_of_house"   # the door's own name for a front-of-house app (20 characters at most)
PHONE = "guest_ordering"    # the source of a check that a guest's first order opened from a phone (S56's ``gor.SOURCE``)
TELL = " The till does not show the deposit: tell the cashier."     # a till names a check by its table, not by its label
SAT_DOWN = 30               # minutes: an older check from a phone may be the last party's, so Seat leaves it alone
LENGTH = 90                 # a booking's length in minutes when neither the booking nor its store's row says
HOLDING = ("Booked",)               # the bookings that hold their table (a seated party holds it by its open check)
OPEN_STATES = ("Requested", "Booked")   # a booking that may still be booked, seated, marked a no-show or cancelled


def use_prefix(prefix: str):
    """The record types under another prefix: *IVENDNEXT FOH Reservation* for the library's app."""
    global PREFIX
    PREFIX = prefix


def dt(name: str) -> str:
    """The app's own record type: ``dt("Reservation")`` is *PP FOH Reservation*."""
    return f"{PREFIX} {name}"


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


def records_of(body: dict, doctypes: tuple) -> tuple[str, str]:
    """The one record a press names, ``(doctype, name)``, or ``ValueError``: checked before anything is read."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list):
        raise ValueError("no records")
    recs = ctx["records"]
    if len(recs) != 1:
        raise ValueError("one record a press")
    rec = recs[0]
    if not isinstance(rec, dict) or rec.get("doctype") not in doctypes or not isinstance(rec.get("name"), str) \
            or not rec["name"]:
        raise ValueError("not a " + " or ".join(doctypes))
    return rec["doctype"], rec["name"]


def fit(text: str, most: int = BODY_WORDS) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def message(title: str, body: str, level: str = "success", refresh: bool = True) -> dict:
    out = {"message": {"title": title[:60], "body": fit(body or "Nothing to do."), "level": level}}
    if refresh:
        out["refresh"] = True
    return out


def num(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def moment(date_text, time_text) -> datetime.datetime | None:
    """The shop's own date and time (its site's clock, as it stores them) as one moment, or None."""
    try:
        d = datetime.date.fromisoformat(str(date_text)[:10])
        h, m, *s = (str(time_text or "").split(".")[0].split(":") + ["0"])[:3]
        return datetime.datetime(d.year, d.month, d.day, int(h), int(m), int(float(s[0] or 0)))
    except (TypeError, ValueError):
        return None


def stamp(text) -> datetime.datetime | None:
    """A record's ``modified`` (the site's clock) as a moment, or None."""
    try:
        return datetime.datetime.fromisoformat(str(text).split(".")[0])
    except (TypeError, ValueError):
        return None


def minutes_of(record: dict, row: dict) -> int:
    """A booking's length: its own, else its store's usual, else 90 minutes; at most 24 hours."""
    m = num(record.get("minutes")) or num((row or {}).get("minutes")) or LENGTH
    return max(15, min(m, 24 * 60))


def span(start: datetime.datetime, minutes: int) -> tuple[datetime.datetime, datetime.datetime]:
    return start, start + datetime.timedelta(minutes=minutes)


def clashes(mine: tuple, others: list[dict], rows_by_store: dict, exclude: str = "") -> list[dict]:
    """The bookings that hold the same table at an overlapping time, earliest first.

    ``mine`` is ``(start, end)``; each other booking holds its table from its start for its length (its own, or its
    store's usual). Only *Booked* bookings hold a table: a *Requested* one holds nothing yet, and a *Seated* party holds it
    by its open check on the floor, for as long as it really stays."""
    start, end = mine
    out = []
    for o in others:
        if o.get("name") == exclude or o.get("status") not in HOLDING:
            continue
        s = moment(o.get("booking_date"), o.get("booking_time"))
        if s is None:
            continue
        s, e = span(s, minutes_of(o, rows_by_store.get(o.get("store")) or {}))
        if s < end and start < e:
            out.append(dict(o, _start=s, _end=e))
    return sorted(out, key=lambda o: (o["_start"], o.get("name") or ""))


class Clock:
    """A store's wall clock against its site's. A booking's date and time are the store's (what the host typed); the
    till's floor and a record's ``modified`` are the site's. ``zone`` is the store's own zone (its Warehouse's *Time
    Zone*, the one the till's receipts print in), ``offset`` the site's offset from UTC now. No zone: the store keeps the
    site's time, as the till does."""

    def __init__(self, zone: datetime.tzinfo | None = None, offset: datetime.timedelta | None = None):
        self.zone, self.offset = zone, offset or datetime.timedelta(0)

    def site(self, local: datetime.datetime) -> datetime.datetime:
        if self.zone is None:
            return local
        utc = local.replace(tzinfo=self.zone).astimezone(datetime.timezone.utc)
        return (utc + self.offset).replace(tzinfo=None)

    def store(self, site: datetime.datetime) -> datetime.datetime:
        if self.zone is None:
            return site
        utc = (site - self.offset).replace(tzinfo=datetime.timezone.utc)
        return utc.astimezone(self.zone).replace(tzinfo=None)


SITE = Clock()


def zone_of(name) -> datetime.tzinfo | None:
    """The store's zone by its name, or None (empty, or a name this clock does not know: the site's time)."""
    if not isinstance(name, str) or not name.strip():
        return None
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name.strip())
    except (KeyError, ValueError, OSError, ImportError):     # an unknown zone is a KeyError
        return None


def site_offset(site_now: datetime.datetime, utc_now: datetime.datetime) -> datetime.timedelta:
    """The site's offset from UTC: its clock now (a write's ``modified``) less ours, to the quarter hour."""
    q = 15 * 60
    gap = (site_now - utc_now.replace(tzinfo=None)).total_seconds()
    return datetime.timedelta(seconds=round(gap / q) * q)


def next_hold(bookings: list[dict], rows_by_store: dict, now: datetime.datetime | None, clock: Clock = SITE) -> dict:
    """What the till's floor shows on a table: its next *Booked* booking not yet over at ``now`` (the store's clock), as
    the place's ``held_from`` and ``held_to`` (``YYYY-MM-DD HH:MM:SS``, the site's time), or both empty when it has none.
    The till reads the table booked from the start of ``held_from``'s day until ``held_to``, when the hold lapses by
    itself. Only times: every app at the store reads the place, so never a guest or a party."""
    best = None
    for o in bookings:
        if o.get("status") not in HOLDING:
            continue
        s = moment(o.get("booking_date"), o.get("booking_time"))
        if s is None:
            continue
        e = s + datetime.timedelta(minutes=minutes_of(o, rows_by_store.get(o.get("store")) or {}))
        if now is not None and e <= now:
            continue
        if best is None or (s, o.get("name") or "") < best[:2]:
            best = (s, o.get("name") or "", e)
    if best is None:
        return {"held_from": "", "held_to": ""}
    return {"held_from": f"{clock.site(best[0]):%Y-%m-%d %H:%M:%S}", "held_to": f"{clock.site(best[2]):%Y-%m-%d %H:%M:%S}"}


def floor_holds(places: list[dict], bookings: list[dict], rows_by_store: dict, now: datetime.datetime | None,
                clock: Clock = SITE) -> dict:
    """The store's whole floor: ``{place: {held_from, held_to}}`` for each table whose hold on the till is not its next
    booking (a booking that ended with no press, one moved to another table, the day the app is updated)."""
    by_place: dict = {}
    for o in bookings:
        by_place.setdefault(o.get("place"), []).append(o)
    out = {}
    for p in places:
        want = next_hold(by_place.get(p.get("name"), []), rows_by_store, now, clock)
        have = {k: (f"{stamp(p.get(k)):%Y-%m-%d %H:%M:%S}" if stamp(p.get(k)) else "") for k in want}
        if want != have:
            out[p["name"]] = want
    return out


def clash_words(o: dict, place_label: str) -> str:
    when = f"{o['_start']:%H:%M} to {o['_end']:%H:%M}"
    day = "" if o["_start"].date() == o["_end"].date() else f" on {o['_start']:%d %b}"
    return f"{place_label} is booked from {when}{day} ({o['name']}, {num(o.get('party'))} guests)."


def days_around(start: datetime.datetime) -> list[str]:
    """The booking dates a clash can come from: the day before (a booking running past midnight), the day, the next."""
    d = start.date()
    return [(d + datetime.timedelta(days=k)).isoformat() for k in (-1, 0, 1)]


def label_of(name: str, party: int, deposit: bool) -> str:
    """The check's label: the booking's number and its size, and that a deposit was taken. Never a name, and never an amount: what
    the guest paid on the deposit's sale may have settled an older bill too, and the till shows what is left as *Money on file*. A till
    lists labels only where a table has two checks, so Seat's answer says it too (``TELL``)."""
    return (f"{name} · {party}" + (" · deposit on file" if deposit else ""))[:TEXT_MAX]


def seat_request(store: str, register: str, key: str, place: str, name: str, party: int, deposit: bool = False, alone: bool = False) -> dict:
    """The one call that opens the party's check, sent exactly so again on a retry (the door returns its first answer
    for the same key and arguments; other arguments are refused). No server (the first till to write serves it), no
    customer (the guest's details stay in the shop). ``alone``: the door refuses it when a phone's order has opened the table's check
    meanwhile, so the table never has two."""
    return {"store": store, "pos_profile": register, "key": key, "place": place, "covers": party,
            "label": label_of(name, party, deposit), "source": SOURCE, "source_ref": name[:TEXT_MAX], **({"only_if_free": True} if alone else {})}


def place_busy(floor: dict, place: str) -> bool:
    """True when the floor shows an open check at the place (any status but *free*)."""
    for p in (floor or {}).get("places") or []:
        if isinstance(p, dict) and p.get("place") == place:
            return p.get("status") not in (None, "", "free") or bool(p.get("checks"))
    return False


def only_check(floor: dict, place: str) -> str:
    """The place's one open check that nobody is paying, else ``""``."""
    for p in (floor or {}).get("places") or []:
        if isinstance(p, dict) and p.get("place") == place:
            checks = [c for c in p.get("checks") or [] if isinstance(c, dict)]
            if len(checks) == 1 and checks[0].get("status") != "paying":
                return checks[0].get("check") or ""
    return ""


def from_a_phone(check: dict, now: datetime.datetime | None) -> datetime.datetime | None:
    """When a guest's phone opened this check, if it did within ``SAT_DOWN`` minutes of ``now`` (both the site's clock)."""
    opened = stamp((check or {}).get("opened_at"))
    if (check or {}).get("source") != PHONE or opened is None or now is None:
        return None
    return opened if now - opened <= datetime.timedelta(minutes=SAT_DOWN) else None


def ask_words(where: str, opened: datetime.datetime, covers: int) -> str:
    """The first press: only the host can see whose check it is. The second press finds these words on the record and keeps it."""
    return (f"{where} has a check that a phone opened at {opened:%H:%M}, for {covers}. If it is this party's, press Seat again to keep it. "
            "If not, seat the party at another table.")


def kept_words(opened: datetime.datetime, party: int, covers: int, deposit: bool) -> str:
    """What the host does with a check that a phone had opened. ``opened``: the store's clock."""
    text = f"Its check was opened from a phone at {opened:%H:%M}."
    if covers != party:
        text += f" At a till, press Change the guests on it: it says {covers}, not {party}."
    if deposit:
        text += TELL
    return text


def deposit_note(rule: str, deposit_sale: str, amount, cancelled: bool = False) -> str:
    """What the store's rule says to do with a no-show's (or a cancellation's) deposit. The app moves no money. ``amount``: all the
    guest paid on that sale, never called the deposit: one payment may settle an older bill too, and only the rest is the deposit."""
    if not deposit_sale:
        return ""
    try:
        sum_ = f"{float(amount or 0):.2f}"
    except (TypeError, ValueError):
        sum_ = str(amount)
    paid = f"The guest paid {sum_} on {deposit_sale}: the deposit, and any bill it settled."
    if cancelled:
        return paid + " Return or keep the deposit as your booking terms say."
    if (rule or "").startswith("Return"):
        return paid + " Your store returns the deposit from the guest's money on file."
    return paid + " Your store keeps the deposit: your accountant books it to income."
