"""S98 — *Auto-receive transfers*: the rules, with no call in them (standard library only). ``service/app.py`` reads the site and
asks these functions what to do.

THE RULE: what the store receives is exactly what was sent, by item, stock quantity, batch and serial number, and it is
received once. A shipment this module cannot say that of is left to the store's own people, with why."""

from __future__ import annotations

import datetime
import re

PREFIX = "PP ATR"
RECORD = PERSON = LINE = ROLE = ""
HOURS = START = TELL = ""
NAME = "Auto-receive transfers"

# the workflow's states and the marks of its endings, without the prefix
RECEIVING, TO_CHECK, NOT_RECEIVED, UNDONE = "Receiving", "To check", "Not received", "Undone"

STAMP = "%Y-%m-%d %H:%M:%S"
SAME = 0.000001                     # two stock quantities the site keeps to at most nine places
TIMES_TOLD = 3                      # items named in one sentence

# why a shipment was left to people, or its receipt taken back. Each says what to do next
PICKED = ("The batches or serial numbers of {items} were picked in Desk's Serial and Batch window, or there is more than one batch on a line, so "
          "the shipment's lines do not show them. Receive it in Desk: open the shipment, choose End Transit, and pick on each line the ones that were sent.")
COUNTED = "{store} counted {items} after this was sent. If the count included these goods, do not receive them again: ask your stock controller."
INEXACT = "The receipt your site offered was not what was sent ({items}). Receive it in Desk: open the shipment and choose End Transit."
SILENT = "Your site did not confirm the receipt in time, and none was booked. Receive it on the handheld, or in Desk."
REFUSED = "Your site refused the receipt: {words}"
NO_WORDS = "it gave no reason. Receive it on the handheld, or in Desk."
BY_HAND = "It was received by hand at the same moment ({receipt}). That receipt stands, and the automatic one was canceled: nothing more to do."
DIFFERENT = "Your site booked something other than what was sent ({items}), so the app canceled its receipt. Receive it in Desk: open the shipment and choose End Transit."
FIRST_BY_HAND = "It was received by hand at the same moment ({receipt}): nothing more to do."
CANCELED = "The receipt {receipt} was canceled. The shipment is in transit again: receive what came, on the handheld or in Desk."
CANCELED_AND_RECEIVED = "The receipt {receipt} was canceled, and the shipment was received by hand ({other}): nothing more to do."
STUCK_TWICE = ("The shipment was also received by hand ({other}), and your site would not cancel the automatic receipt {receipt}: {words} It is in your stock twice until "
               "that receipt is canceled. The app tries again every 15 minutes; your stock controller can cancel it in Desk.")
STUCK_DIFFERENT = ("The receipt {receipt} is not what was sent ({items}), and your site would not cancel it: {words} The app tries again every 15 minutes; "
                   "your stock controller can cancel it in Desk.")


def use_prefix(prefix: str) -> None:
    """The names of the app's record types and of the fields it adds to a store, for the sample or for a copy of it."""
    global PREFIX, RECORD, PERSON, LINE, ROLE, HOURS, START, TELL
    PREFIX = prefix
    RECORD, PERSON, LINE, ROLE = f"{prefix} Transfer", f"{prefix} Person", f"{prefix} Line", f"{prefix} Integration"
    own = prefix.lower().replace(" ", "_")
    HOURS, START, TELL = f"{own}_hours", f"{own}_start", f"{own}_tell"


use_prefix(PREFIX)


def state(name: str) -> str:
    return f"{PREFIX} {name}"


def num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def when(v) -> datetime.datetime | None:
    """A moment as the site writes it, on the site's own clock."""
    try:
        return datetime.datetime.strptime(str(v)[:19], STAMP)
    except ValueError:
        return None


def named(items) -> str:
    """*A, B, C and 2 more*, for a sentence."""
    seen = list(dict.fromkeys(items))
    more = len(seen) - TIMES_TOLD
    return ", ".join(seen[:TIMES_TOLD]) + (f" and {more} more" if more > 0 else "")


# ── the stores that are switched on ──

def stores_of(rows: list) -> dict:
    """{store: {company, hours, start, people}} from the site's rows, one for each person named. A store with one of its three
    settings blank is not worked: a receipt nobody hears of is the wrong figure this app must not make."""
    out: dict = {}
    for r in rows:
        hours, start = int(num(r.get("hours"))), str(r.get("start") or "")[:10]
        if hours > 0 and start and r.get("person"):
            s = out.setdefault(r["name"], {"company": r.get("company") or "", "hours": hours, "start": start, "people": []})
            if r["person"] not in s["people"]:
                s["people"].append(r["person"])
    return out


# ── which shipments ──

def store_for(lines: list, asked_by: dict) -> str | None:
    """The one store every line was requested for, or None: no one store can be told of a shipment for two, or for none."""
    to = {asked_by.get(ln.get("material_request_item")) for ln in lines}
    return next(iter(to)) if len(to) == 1 else None


def due(shipment: dict, store: dict, now: datetime.datetime) -> bool:
    """Sent on or after the store's start date, by both of the dates it carries, and its hours have passed since. *Sent* is the
    entry's last change (its submit): a posting date can be typed, and anything that changes the entry later only makes the wait
    longer."""
    sent = when(shipment.get("modified"))
    return bool(sent and min(sent.date().isoformat(), str(shipment.get("posting_date") or "")[:10]) >= store["start"]
                and sent + datetime.timedelta(hours=store["hours"]) <= now)


# ── batches and serial numbers ──

def serials(text) -> list:
    return [s.strip() for s in re.split(r"[\n,]", str(text or "")) if s.strip()]


def bundles_of(rows: list) -> dict:
    """{bundle: (its serial numbers, {batch: units})}, whichever way its units moved."""
    out: dict = {}
    for r in rows:
        numbers, batches = out.setdefault(r["name"], (set(), {}))
        if r.get("serial_no"):
            numbers.add(r["serial_no"])
        if r.get("batch_no"):
            batches[r["batch_no"]] = batches.get(r["batch_no"], 0.0) + abs(num(r.get("qty")))
    return out


def same_units(a: tuple | None, b: tuple | None) -> bool:
    """Do two bundles hold the same serial numbers and as many of each batch?"""
    if a is None or b is None:
        return a is b
    return a[0] == b[0] and set(a[1]) == set(b[1]) and all(abs(q - b[1][k]) <= SAME for k, q in a[1].items())


def carries(sent: dict, line: dict, bundles: dict) -> bool:
    """Would this line of the offered receipt bring in the very units that were sent? Where it would not say which, the site picks
    from everything in the transit warehouse, another shipment's batch among it."""
    of, own = sent.get("serial_and_batch_bundle"), line.get("serial_and_batch_bundle")
    batch, numbers = line.get("batch_no") or "", serials(line.get("serial_no"))
    if not of:                                              # the item keeps neither
        return not (own or batch or numbers or sent.get("batch_no") or sent.get("serial_no"))
    held = bundles.get(of)
    if not held or not (held[0] or held[1]):
        return False
    if own:
        return same_units(held, bundles.get(own))
    if held[0]:                                             # every serial number and no other; a batch beside them is the batch they are of
        return len(numbers) == len(set(numbers)) and set(numbers) == held[0] and (not batch or set(held[1]) == {batch})
    return not numbers and set(held[1]) == {batch}


# ── the receipt the site offers, and the one it booked ──

def differs(sent: list, got: list, store: str) -> list:
    """The items whose line is not the sent one: every sent line, once, in full, out of the warehouse it was sent into and into the
    store. ``got``: the lines of the offered receipt, or of the booked one."""
    by: dict = {}
    for g in got:
        by.setdefault(g.get("ste_detail"), []).append(g)
    wrong = []
    for s in sent:
        g = by.pop(s["line"], [])
        if len(g) != 1 or not (g[0].get("item_code") == s["item_code"] and g[0].get("s_warehouse") == s["t_warehouse"] and g[0].get("t_warehouse") == store
                               and abs(num(g[0].get("transfer_qty")) - num(s["transfer_qty"])) <= SAME and num(s["transfer_qty"]) > 0):
            wrong.append(s["item_code"])
    return wrong + [g.get("item_code") or "?" for rows in by.values() for g in rows]


def unclear(sent: list, got: list, bundles: dict) -> list:
    """The items whose line does not bring in the batches or serial numbers that were sent. The lines match (``differs`` found none)."""
    by = {g["ste_detail"]: g for g in got}
    return [s["item_code"] for s in sent if not carries(s, by[s["line"]], bundles)]


def booked_wrong(sent: list, receipt: dict, got: list, bundles: dict, store: str) -> list:
    """What a booked receipt has that the shipment has not, or the other way about."""
    wrong = differs(sent, got, store)
    if wrong:
        return wrong
    by = {g["ste_detail"]: g for g in got}
    wrong = [s["item_code"] for s in sent if not same_units(bundles.get(s.get("serial_and_batch_bundle")), bundles.get(by[s["line"]].get("serial_and_batch_bundle")))]
    return wrong or (["freight"] if num(receipt.get("total_additional_costs")) else [])


NOT_SENT_BACK = {"name", "owner", "creation", "modified", "modified_by", "idx", "docstatus", "parent", "parentfield", "parenttype", "posting_date", "posting_time",
                 "amended_from", "additional_costs", "total_additional_costs"}


def to_post(draft: dict, store: str, hours: int) -> dict:
    """The site's own draft as it is to be booked: no line is changed. It is dated by the site when it is booked; its header names the
    store, as Handheld's own receipt does; and the freight of the sent entry, which is in the goods' value already, is left out."""
    body = {k: v for k, v in draft.items() if k not in NOT_SENT_BACK and not k.startswith("__") and k != "items"}
    body["items"] = [{k: v for k, v in ln.items() if k not in NOT_SENT_BACK and not k.startswith("__")} for ln in draft["items"]]
    return {**body, "docstatus": 1, "set_posting_time": 0, "to_warehouse": store, "additional_costs": [],
            "remarks": f"Received automatically after {hours} hour{'' if hours == 1 else 's'}: nobody at {store} had received it. {NAME}."}


def goods(sent: list, bundles: dict) -> list:
    """The sent lines for the record, as a person checks them against a delivery note: in the unit they were sent in, with the batches
    and serial numbers of their bundles."""
    out = []
    for s in sent:
        numbers, batches = bundles.get(s.get("serial_and_batch_bundle")) or (set(), {})
        out.append({"item": s["item_code"], "item_name": s.get("item_name") or "", "qty": num(s.get("qty")), "uom": s.get("uom") or "",
                    "batch": ", ".join(sorted(batches)), "serial_numbers": "\n".join(sorted(numbers))})
    return out


def mine_to_cancel(receipts: list, me: str) -> tuple[list, dict | None]:
    """(the app's own receipts of one shipment that must go, the receipt that stands). A person's receipt always stands; of two of the
    app's, the earlier."""
    live = sorted((r for r in receipts if r.get("docstatus") == 1), key=lambda r: (str(r.get("creation")), r["name"]))
    mine, others = [r for r in live if r.get("owner") == me], [r for r in live if r.get("owner") != me]
    if others:
        return mine, others[0]
    return mine[1:], mine[0] if mine else None
