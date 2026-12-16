"""S76 — *Store deliveries*: the pure core (no network), shared by the service and its tests.

The day's run is planned on iVendNext's own *Delivery Trip* (its stops, one a delivery note, in the order the van goes;
its driver and its vehicle). A driver, signed in to Desk as themselves (the *Driver* record's ``user``), opens the
*Today's deliveries* page on a phone: their own submitted trips of the site's today, each stop with the customer, the
address, the contact and the items. At each stop they record one outcome:

  Delivered          who received it, and a signature or a photo (or both).
  Refused in part    the same proof for what was taken, and the lines refused and how many, and why.
  Not delivered      why (nobody home, wrong address and so on).

Each stop gets one *Proof*, the app's own record, kept there with its signature and photo as private files and read
only by the delivery roles; it carries the delivery note's store, so a planner limited to a store sees only its proofs. Its workflow: the service moves a new proof to *Delivered*, or to *To book back* when
goods came back; the store books the return from the delivery note in Desk and takes *Booked back*. The app never
changes a delivery note or a trip, and moves no stock.

Delivery slots booked at the sale come later as a version of this app (its own record type beside these).
"""

from __future__ import annotations

import html
import re

DELIVERED, PART, NOT = "Delivered", "Refused in part", "Not delivered"
OUTCOMES = (DELIVERED, PART, NOT)
REASONS = ("Nobody home", "Wrong address", "Damaged", "Wrong item", "Not wanted", "Other")
TAKEN = (DELIVERED, PART)                # the customer took goods: who took them, and a signature or a photo
NAME_MAX, NOTE_MAX = 140, 280
TRIP_FIELDS = ["name", "departure_time", "vehicle", "driver"]
STOP = "Delivery Stop"

PREFIX = "PP DLV"
PROOF = LINE = DRIVER_ROLE = PLANNER = INTEGRATION = APP_ID = ""
S_RECORDED = S_DELIVERED = S_BACK = S_BOOKED = ""


def use_prefix(prefix: str) -> None:
    """Every name from the app's prefix: PP DLV (the kit's sample) or IVENDNEXT DLV (the App library's app)."""
    global PREFIX, PROOF, LINE, DRIVER_ROLE, PLANNER, INTEGRATION, APP_ID, S_RECORDED, S_DELIVERED, S_BACK, S_BOOKED
    PREFIX = prefix.strip().upper()
    PROOF, LINE = f"{PREFIX} Proof", f"{PREFIX} Refused Line"
    DRIVER_ROLE, PLANNER, INTEGRATION = f"{PREFIX} Driver", f"{PREFIX} Planner", f"{PREFIX} Integration"
    APP_ID = PREFIX.lower().replace(" ", "_")
    S_RECORDED, S_DELIVERED, S_BACK, S_BOOKED = (f"{PREFIX} {s}" for s in ("Recorded", "Delivered", "To book back",
                                                                           "Booked back"))


use_prefix(PREFIX)


def num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def state_of(outcome: str) -> str:
    """The proof's workflow state for an outcome: delivered, or goods to book back."""
    return S_DELIVERED if outcome == DELIVERED else S_BACK


def stops_of(rows: list, notes: list, proofs: list) -> list:
    """The page's stops, in each trip's order: ``rows`` the trips read with their stops' fields, ``notes`` the delivery
    notes read with their lines, ``proofs`` the proofs already kept."""
    lines: dict = {}
    head: dict = {}
    for n in notes:
        head.setdefault(n["name"], n)
        if n.get("row"):
            lines.setdefault(n["name"], []).append({"row": n["row"], "item": n.get("item_code") or "",
                                                     "item_name": n.get("item_name") or n.get("item_code") or "",
                                                     "qty": num(n.get("qty")), "uom": n.get("uom") or "",
                                                     "warehouse": n.get("warehouse") or ""})
    kept = {p["stop"]: p for p in proofs if p.get("stop")}
    out = []
    for r in sorted(rows, key=lambda x: (str(x.get("departure_time") or ""), x.get("name") or "", int(num(x.get("idx"))))):
        if not r.get("stop"):
            continue
        note = r.get("delivery_note") or ""
        p = kept.get(r["stop"])
        items = lines.get(note, [])
        out.append({"stop": r["stop"], "trip": r["name"], "order": int(num(r.get("idx"))), "delivery_note": note,
                    "customer": r.get("customer") or "", "customer_name": (head.get(note) or {}).get("customer_name") or "",
                    "address": plain_lines(r.get("customer_address")), "contact": r.get("customer_contact") or "",
                    "phone": (head.get(note) or {}).get("contact_mobile") or "", "items": items,
                    "store": (head.get(note) or {}).get("set_warehouse") or (items[0]["warehouse"] if items else ""),
                    "proof": {"outcome": p.get("outcome"), "received_by": p.get("received_by") or "",
                              "booked_back": p.get("workflow_state") == S_BOOKED} if p else None})
    return out


def plain_lines(text) -> str:
    """An address as the trip holds it (its lines joined with ``<br>``), one line each, for a page that shows text."""
    lines = re.split(r"<br\s*/?>|\n", str(text or ""))
    return "\n".join(x for x in (html.unescape(re.sub(r"<[^>]*>", "", line)).strip() for line in lines) if x)


def check(stop: dict, body: dict) -> str:
    """Why a proof cannot be kept as sent, in words a driver acts on; "" when it can."""
    outcome = body.get("outcome")
    if outcome not in OUTCOMES:
        return "Pick Delivered, Refused in part or Not delivered."
    if outcome in TAKEN and not str(body.get("received_by") or "").strip():
        return "Type the name of the person who took the goods."
    if outcome in (PART, NOT) and body.get("reason") not in REASONS:
        return "Pick why."
    if outcome == PART:
        have = {ln["row"]: ln["qty"] for ln in stop.get("items") or []}
        refused = [x for x in body.get("lines") or [] if isinstance(x, dict) and num(x.get("qty")) > 0]
        if not refused:
            return "Set how many of each refused line came back."
        if any(x.get("row") not in have or num(x["qty"]) > have[x["row"]] for x in refused):
            return "A refused quantity is more than was on the delivery note."
    return ""


def proof_of(stop: dict, body: dict, driver: str, user: str, at: str) -> dict:
    """The proof's own fields for a stop and what the driver sent (checked first by ``check``)."""
    outcome = body["outcome"]
    items = {ln["row"]: ln for ln in stop.get("items") or []}
    refused = []
    if outcome == PART:
        refused = [{"item": items[x["row"]]["item"], "qty": num(x["qty"]), "note_row": x["row"]}
                   for x in body.get("lines") or [] if isinstance(x, dict) and num(x.get("qty")) > 0]
    elif outcome == NOT:
        refused = [{"item": ln["item"], "qty": ln["qty"], "note_row": ln["row"]} for ln in stop.get("items") or []]
    return {"stop": stop["stop"], "delivery_trip": stop["trip"], "delivery_note": stop["delivery_note"],
            "customer": stop["customer"], "store": stop.get("store") or "", "driver": driver, "outcome": outcome,
            "received_by": str(body.get("received_by") or "").strip()[:NAME_MAX] if outcome in TAKEN else "",
            "reason": body.get("reason") if outcome != DELIVERED else "",
            "note": str(body.get("note") or "").strip()[:NOTE_MAX], "recorded_by": user, "recorded_at": at,
            "refused": refused}
