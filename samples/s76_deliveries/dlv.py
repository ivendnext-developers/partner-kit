"""S76 — *Customer deliveries*: the driver's stops and the proofs, the pure core (no network), shared by the service and its
tests. The delivery slots booked at the till are in ``slots.py``.

The day's run is planned on iVendNext's own *Delivery Trip* (its stops, one a delivery note, in the order the van goes;
its driver and its vehicle). A driver, signed in to Desk as themselves (the *Driver* record's ``user``), opens the
*Today's deliveries* page on a phone: their own submitted trips of the site's today, each stop with the customer, the
address, the contact and the items. At each stop they record one outcome:

  Delivered          who received it, and a signature or a photo (or both).
  Refused in part    the same proof for what was taken, and the lines refused and how many, and why.
  Not delivered      why (nobody home, wrong address and so on).

Each stop gets one *Proof*, the app's own record, kept there with its signature and photo as private files and read
only by the delivery roles; it carries the delivery note's store, so a planner limited to a store sees only its proofs. Its workflow: the service moves a new proof to *Delivered*, or to *To book back* when
goods came back; the store books the return from the delivery note in Desk and takes *Booked back*. The retailer may add
steps of its own after either (``OWN``: the states the app moves a proof from; at any other the store is dealing with the
stop, and a correction is refused before anything is written). The app never changes a delivery note or a trip, and moves
no stock.
"""

from __future__ import annotations

import html
import re

import slots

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
OWN: tuple = ()                          # the states the app itself moves a proof from


def use_prefix(prefix: str) -> None:
    """Every name from the app's prefix: PP DLV (the kit's sample) or IVENDNEXT DLV (the App library's app)."""
    global PREFIX, PROOF, LINE, DRIVER_ROLE, PLANNER, INTEGRATION, APP_ID, S_RECORDED, S_DELIVERED, S_BACK, S_BOOKED, OWN
    PREFIX = prefix.strip().upper()
    PROOF, LINE = f"{PREFIX} Proof", f"{PREFIX} Refused Line"
    DRIVER_ROLE, PLANNER, INTEGRATION = f"{PREFIX} Driver", f"{PREFIX} Planner", f"{PREFIX} Integration"
    APP_ID = PREFIX.lower().replace(" ", "_")
    S_RECORDED, S_DELIVERED, S_BACK, S_BOOKED = (f"{PREFIX} {s}" for s in ("Recorded", "Delivered", "To book back",
                                                                           "Booked back"))
    OWN = (S_RECORDED, S_DELIVERED, S_BACK)
    slots.use_prefix(PREFIX)


use_prefix(PREFIX)


def num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def state_of(outcome: str) -> str:
    """The proof's workflow state for an outcome: delivered, or goods to book back."""
    return S_DELIVERED if outcome == DELIVERED else S_BACK


def step_of(state: str) -> str:
    """The app's own step into a state, as the workflow's condition reads it on the proof (``checked_move``)."""
    return "Delivered" if state == S_DELIVERED else "Came back"


def dealing(state: str) -> str:
    """Why a correction is not taken; "" when the proof is still the app's to move."""
    if not state or state in OWN:
        return ""
    if state == S_BOOKED:
        return "The store has booked this stop's goods back: it takes no more changes."
    name = state[len(PREFIX) + 1:] if state.startswith(PREFIX + " ") else state
    return f"The store is already dealing with this stop ({name}). Tell your planner what changed."


def stops_of(rows: list, notes: list, proofs: list, booked: list = (), today: str = "") -> list:
    """The page's stops, in each trip's order: ``rows`` the trips read with their stops' fields, ``notes`` the delivery
    notes read with their lines, ``proofs`` the proofs already kept (a row for each line that came back), ``booked`` the
    delivery slots of the notes' sales and orders."""
    lines: dict = {}
    head: dict = {}
    refs: dict = {}
    for n in notes:
        head.setdefault(n["name"], n)
        refs.setdefault(n["name"], set()).update(x for x in (n.get("till_sale"), n.get("sales_order")) if x)
        if n.get("row"):
            lines.setdefault(n["name"], []).append({"row": n["row"], "item": n.get("item_code") or "",
                                                     "item_name": n.get("item_name") or n.get("item_code") or "",
                                                     "qty": num(n.get("qty")), "uom": n.get("uom") or "",
                                                     "warehouse": n.get("warehouse") or ""})
    kept, back = {}, {}
    for p in proofs:
        if p.get("stop"):
            kept.setdefault(p["stop"], p)
            if p.get("back_item"):
                back.setdefault(p["stop"], []).append({"item_name": p["back_item"], "qty": num(p.get("back_qty"))})
    out = []
    for r in sorted(rows, key=lambda x: (str(x.get("departure_time") or ""), x.get("name") or "", int(num(x.get("idx"))))):
        if not r.get("stop"):
            continue
        note = r.get("delivery_note") or ""
        p = kept.get(r["stop"])
        items = lines.get(note, [])
        mine = [b for b in booked if refs.get(note, set()) & {b.get("till_sale"), b.get("sales_order")}]
        hours = next((b.get("window_words") for b in mine if str(b.get("day") or "")[:10] == today and b.get("window_words")), "")
        phone = (head.get(note) or {}).get("contact_mobile") or next((b["phone"] for b in mine if b.get("phone")), "")
        out.append({"stop": r["stop"], "trip": r["name"], "order": int(num(r.get("idx"))), "delivery_note": note,
                    "customer": r.get("customer") or "", "customer_name": (head.get(note) or {}).get("customer_name") or "",
                    "address": plain_lines(r.get("customer_address")), "contact": r.get("customer_contact") or "",
                    "phone": phone, "hours": hours or "", "items": items,
                    "store": (head.get(note) or {}).get("set_warehouse") or (items[0]["warehouse"] if items else ""),
                    "proof": {"outcome": p.get("outcome"), "received_by": p.get("received_by") or "", "reason": p.get("reason") or "",
                              "note": p.get("note") or "", "back": back.get(r["stop"], []),
                              "closed": dealing(p.get("workflow_state") or "")} if p else None})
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
