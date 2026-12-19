"""S71 — *Till estate monitor*: the pure core (no network), shared by the service and its tests.

Every till device the retailer's tills enrolled (the till's own record, *Retail Device Trust*) gets one row on the app's
*Till status* list, worked out here from what the till already writes: when the device last reached the site
(``last_contact``, written on the till's session poll, once a minute while a cashier is signed in, the till is not
locked and it has a connection: a till locks after 15 minutes with no touch, and a locked, signed-out or offline till
writes nothing), how many sales it
last reported as not yet sent (``last_held_count``, with who and when), the till it is using (``claimed_terminal``, when
that till still names the device) and that till's day (a POS Opening Entry still *Open*).

*No contact* is therefore never *down*: it means nobody has been signed in, active and connected on the device for an
hour. The one case that needs someone now is a device with sales it has not sent and no contact: those sales reach
iVendNext only when the cashier who took them signs in on it and presses *Send now* on the till's bar (reconnecting
never sends them by itself). That case alone ticks ``at_risk`` (the site's e-mail). A till with no connection reports
the sales it takes only once it reconnects.

The states, worst first (``assess``):
  1. Unsent sales, no contact: no contact for over an hour, and its last report has sales not yet sent.
  2. Day not closed: its till's day opened before today (the site's own date) is not closed.
  3. Unsent sales: in touch, and its last report has sales not yet sent.
  4. No contact: no contact for over an hour (locked, signed out, switched off or with no connection), up to three days.
  5. Off: no contact for over three days (the till's own stale line) and nothing unsent: a device nobody uses any more.
  6. OK.

The names follow the app's prefix (``use_prefix``): the kit's sample is ``PP TEM``; the App library's app is
``IVENDNEXT TEM``, and its field on the retailer's Warehouse starts with the app's id (``ivendnext_tem_alerts_to``).
"""

from __future__ import annotations

import datetime

QUIET_S = 3600                     # no contact for longer than this: nobody signed in and active on the device
STALE_S = 3 * 86400                # no contact for longer than the till's own stale line (device_trust STALE_AFTER_DAYS)
# 0.2: iVendNext Handheld's own device record. A Handheld reports contact when it starts and when it reconnects, not while
# it is used, so it is quiet only past Handheld's own line (its STALE_CONTACT_DAYS, 14), and never Off.
HANDHELD, TILL = "Handheld", "Till"
HH_DOCTYPE = "Handheld Device Trust"
HH_FIELDS = ["name", "device_label", "warehouse", "last_contact", "held_count", "held_count_at"]
HH_STALE_S = 14 * 86400
HH_PREFIX = "HH-"                    # a Handheld's row: its device id may also be a till's on the same phone
ATTENTION = ("Unsent sales, no contact", "Day not closed", "Unsent sales", "No contact", "Off", "OK")
AT_RISK, DAY_OPEN, UNSENT, NO_CONTACT, OFF, OK = ATTENTION
LABEL_MAX = 140
DEVICE_FIELDS = ["name", "device_label", "outlet_profile", "claimed_terminal", "last_contact", "last_held_count",
                 "last_held_at", "last_held_by"]
OPENING_FIELDS = ["name", "pos_profile", "user", "period_start_date", "custom_active_pos_terminal",
                  "custom_shift_start_on_terminal", "custom_current_cashier"]
CLOSING_FIELDS = ["name", "status", "pos_opening_entry"]
# what a row keeps: the service writes these, and only when one of them changed (nothing on it moves while a till
# stays as it is)
ROW_FIELDS = ["device", "device_label", "till", "store", "attention", "severity", "at_risk", "quiet_since",
              "held_sales", "held_reported_at", "held_by", "day", "day_opened", "day_cashier", "why_not_closed",
              "alerts_to", "kind"]
SINCE_0_2 = "kind"                  # a row carrying this field is 0.2's: the site lists Handheld devices too

PREFIX = "PP TEM"
STATUS = IT = STORE_ROLE = INTEGRATION = APP_ID = ""


def use_prefix(prefix: str) -> None:
    """Name every record type, role and field from the app's prefix (``PP TEM``, or ``IVENDNEXT TEM``)."""
    global PREFIX, STATUS, IT, STORE_ROLE, INTEGRATION, APP_ID
    PREFIX = prefix.strip() or "PP TEM"
    STATUS = f"{PREFIX} Till status"
    IT, STORE_ROLE, INTEGRATION = f"{PREFIX} IT", f"{PREFIX} Store", f"{PREFIX} Integration"
    APP_ID = PREFIX.lower().replace(" ", "_")


use_prefix(PREFIX)


def field(name: str) -> str:
    """A field the app adds to a retailer's record type (Warehouse): ``<app id>_<name>``."""
    return f"{APP_ID}_{name}"


def when(text) -> datetime.datetime | None:
    """A site's date and time as the record API gives it (the site's own clock, no zone): None when blank or unreadable."""
    if isinstance(text, datetime.datetime):
        return text
    if not isinstance(text, str) or not text.strip():
        return None
    t = text.strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(t, fmt)
        except ValueError:
            continue
    return None


def stamp(dt: datetime.datetime | None) -> str | None:
    """A date and time as a row keeps it (to the second): the record API's own text, so a row read back compares equal."""
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else None


def _int(x) -> int:
    try:
        return max(0, int(x or 0))
    except (TypeError, ValueError):
        return 0


def till_of(device: dict, tills: dict) -> str:
    """The till the device is using: its claim, only while that till still names the device (``hardware_id``). When a
    till moves to another device the old device keeps the pointer; the till's own ``device_terminal.claimed_terminal``
    trusts it only the same way."""
    till = device.get("claimed_terminal") or ""
    return till if till and (tills.get(till) or {}).get("hardware_id") == device.get("name") else ""


def store_of(device: dict, till: str, tills: dict, profiles: dict) -> str:
    """The store of the till the device is using; else the store of the POS Profile it was filed under. A cashier whose
    last day was at another store files the device there at sign-in: the till it uses says where it is (the till's own
    device list reads it the same way)."""
    return ((tills.get(till) or {}).get("store") or "") or (profiles.get(device.get("outlet_profile") or "") or "")


def days_by_till(openings: list, closings: list) -> dict:
    """{till: its newest day still open, with why it is not closed}. A day belongs to the till it is active on, else the
    till it started on. A closing still *Queued* or *Failed* says why (its day stays *Open* until it is merged)."""
    why = {}
    for c in closings:
        if c.get("pos_opening_entry") and c.get("status") in ("Queued", "Failed"):
            why[c["pos_opening_entry"]] = f"Closing {c['status'].lower()}: {c.get('name') or ''}".strip()
    out: dict = {}
    for o in openings:
        till = o.get("custom_active_pos_terminal") or o.get("custom_shift_start_on_terminal") or ""
        opened = when(o.get("period_start_date"))
        if not till or not opened:
            continue
        kept = out.get(till)
        if kept and kept["opened"] >= opened:
            continue
        out[till] = {"day": o.get("name") or "", "opened": opened,
                     "cashier": o.get("custom_current_cashier") or o.get("user") or "",
                     "why": why.get(o.get("name"), "Still open")}
    return out


def assess(devices: list, tills: dict, profiles: dict, days: dict, alerts_to: dict, now: datetime.datetime) -> dict:
    """{device record name: its row}, every enrolled device worked out at ``now`` (the site's own clock). ``tills`` is
    {till: {"store", "hardware_id"}}."""
    today = now.date()
    out = {}
    for d in devices:
        name = d.get("name")
        if not name:
            continue
        seen = when(d.get("last_contact"))
        age = (now - seen).total_seconds() if seen else None
        quiet = age is None or age > QUIET_S
        held = _int(d.get("last_held_count"))
        till = till_of(d, tills)
        store = store_of(d, till, tills, profiles)
        day = days.get(till) if till else None
        if quiet and held:
            attention = AT_RISK
        elif day and day["opened"].date() < today:
            attention = DAY_OPEN
        elif held:
            attention = UNSENT
        elif quiet and (age is None or age > STALE_S):
            attention = OFF
        elif quiet:
            attention = NO_CONTACT
        else:
            attention = OK
        out[name] = {
            "device": name,
            "device_label": (d.get("device_label") or name)[:LABEL_MAX],
            "till": till or None,
            "store": store or None,
            "attention": attention,
            "severity": ATTENTION.index(attention) + 1,
            "at_risk": 1 if attention == AT_RISK else 0,
            "quiet_since": stamp(seen) if quiet else None,     # blank while in touch: a live till's contact
            # moves every minute, and a row that kept it would be written on every pass
            "held_sales": held,
            "held_reported_at": stamp(when(d.get("last_held_at"))) if held else None,
            "held_by": (d.get("last_held_by") or None) if held else None,
            "day": day["day"] if day else None,
            "day_opened": stamp(day["opened"]) if day else None,
            "day_cashier": (day["cashier"] or None) if day else None,
            "why_not_closed": day["why"] if day else None,
            "alerts_to": alerts_to.get(store) or None,
            "kind": TILL,
        }
    return out


def assess_handhelds(devices: list, alerts_to: dict, now: datetime.datetime) -> dict:
    """{row name: its row}, every enrolled Handheld (iVendNext Handheld's own device record) worked out at ``now``.
    Its unsent work (drafts and packs) counts only once the device reported a count (``held_count_at``): an empty
    report is never 0."""
    out = {}
    for d in devices:
        name = d.get("name")
        if not name:
            continue
        seen = when(d.get("last_contact"))
        age = (now - seen).total_seconds() if seen else None
        quiet = age is None or age > HH_STALE_S
        reported = when(d.get("held_count_at"))
        held = _int(d.get("held_count")) if reported else 0
        if held and quiet:
            attention = AT_RISK
        elif held > 0:
            attention = UNSENT
        elif quiet:
            attention = NO_CONTACT
        else:
            attention = OK
        store = d.get("warehouse") or ""
        out[HH_PREFIX + name] = {
            "device": HH_PREFIX + name,
            "device_label": (d.get("device_label") or name)[:LABEL_MAX],
            "till": None, "store": store or None, "attention": attention,
            "severity": ATTENTION.index(attention) + 1, "at_risk": 1 if attention == AT_RISK else 0,
            "quiet_since": None if not quiet else stamp(seen),
            "held_sales": held, "held_reported_at": stamp(reported) if held else None, "held_by": None,
            "day": None, "day_opened": None, "day_cashier": None, "why_not_closed": None,
            "alerts_to": alerts_to.get(store) or None, "kind": HANDHELD,
        }
    return out


def drop_gone_stores(rows: dict, stores: set) -> list:
    """0.3: a row names a store only while the site still has it. A device last used at a store the site no longer has
    (a device record that came from another site, or a store since deleted) keeps its row, with Store and Alerts to
    blank: the site refuses a row whose Store names no store (HTTP 417), on every pass. Under user permissions a row with
    no store is seen by every store manager. Returns the devices whose store was dropped."""
    dropped = []
    for r in rows.values():
        if r.get("store") and r["store"] not in stores:
            dropped.append(r["device"])
            r["store"] = r["alerts_to"] = None
    return dropped


def _same(a, b) -> bool:
    """Two values of one field, as the record API returns them: a blank is a blank, a number is a number, a time to the
    second."""
    if a in (None, "") and b in (None, ""):
        return True
    if isinstance(a, (int, float)) or isinstance(b, (int, float)):     # a number field: a blank reads as 0
        try:
            return float(a or 0) == float(b or 0)
        except (TypeError, ValueError):
            return False
    ta, tb = when(a), when(b)
    if ta and tb:
        return stamp(ta) == stamp(tb)
    return (a or "") == (b or "")


def changes(kept: dict, new: dict) -> dict:
    """The fields of ``new`` that differ from the row as kept: empty when nothing changed, so nothing is written. A field
    the kept row does not have (a site still on 0.1 has no ``kind``) is never a change."""
    return {k: new.get(k) for k in ROW_FIELDS
            if k != "device" and (k in kept or k != SINCE_0_2) and not _same(kept.get(k), new.get(k))}


def plan(kept_rows: list, new_rows: dict) -> tuple[list, list, list]:
    """(rows to make, (name, changed fields) to write, names to delete): a device no longer enrolled loses its row."""
    kept = {r.get("device") or r.get("name"): r for r in kept_rows if (r.get("device") or r.get("name"))}
    make = [row for dev, row in new_rows.items() if dev not in kept]
    write = []
    for dev, row in new_rows.items():
        if dev in kept:
            diff = changes(kept[dev], row)
            if diff:
                write.append((kept[dev].get("name") or dev, diff))
    gone = [r.get("name") or dev for dev, r in kept.items() if dev not in new_rows]
    return make, write, gone


def summary(rows: dict) -> dict:
    """{attention: how many devices}, for the pass's log line."""
    out = {a: 0 for a in ATTENTION}
    for r in rows.values():
        out[r["attention"]] += 1
    return {k: v for k, v in out.items() if v}
