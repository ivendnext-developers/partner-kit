"""S43 — claims: built from a booked sale, filed as a file, followed to payment (standard library only).

    build_claim(sale, payer, member)        a claim from a sale the payer door booked (payer.md §4b: what it stores)
    apply_return(claim, split)              a return's give-back on its claim's lines
    claims_file(claims, payer)              a payer's claims file (CSV), one row per claim line, each claim named by its
                                            sale's own number and each line by its position on the sale; in the payer's
                                            own columns where it has picked them
    move(claim, to, **why)                  a status change, refused in words when the flow does not allow it
    match_remittance(lines, claims)         a payer's remittance against its claims: expected against received
    by_month(lines), sponsor_report(...)    a plan's claims by month: patients, units, free units, amount

Pure functions over plain dicts: the service (service/app.py) reads and writes the shop's records with them, the tests
call them with fixtures.

A claim's lines are the sale's own: what the payer door booked as the payer's share of each line. Nothing is
re-calculated here (the door stored the split it booked); a return reduces each line by what it gave back.

What a payer needs on a claim is its data (the payer's ``needs_*`` ticks, from the data set), never code: Saudi's NPHIES
bills a drug by its GTIN, Abu Dhabi's Shafafiya wants dose and frequency per line, Ghana's NHIA claim form the member
number and card serial (`Pharmacy_Regulatory_Matrix.md` §SA, §AE, §GH). A claim missing what its payer needs is
*Incomplete* and is never put in a file: the claims clerk fills it on the Desk first. A line's dose is the sale line's
own line detail *Dose* (the counter-rules app's, typed on the till's line), and its frequency the line's own line
detail *Frequency* where the store has made one: a payer that needs them structured is a partner's format.
"""
from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal

from copay import D, ZERO, give_back
from words import say

META = ("owner", "creation", "modified", "modified_by", "docstatus", "idx", "parent", "parentfield", "parenttype",
        "doctype")


def rows(lines: list[dict]) -> list[dict]:
    """A child table's rows as written back: every field kept (a row sent without one is cleared), the shop's own
    bookkeeping fields left out."""
    return [{k: v for k, v in l.items() if k not in META} for l in lines]


def filed_as(claim: dict) -> str:
    """What a Ready claim becomes when it goes in a file: Submitted the first time, Resubmitted after a rejection."""
    return RESUBMITTED if int(claim.get("resubmissions") or 0) else SUBMITTED

READY, INCOMPLETE, SUBMITTED, ACCEPTED, REJECTED, RESUBMITTED, PAID, SHORT, BILLED, RETURNED = (
    "Ready", "Incomplete", "Submitted", "Accepted", "Rejected", "Resubmitted", "Paid", "Short paid",
    "Billed to patient", "Returned")
STATUSES = (READY, INCOMPLETE, SUBMITTED, ACCEPTED, REJECTED, RESUBMITTED, PAID, SHORT, BILLED, RETURNED)
# where a claim may go from each status (FR-K4-05). A rejected claim is corrected and made Ready again (the next file
# sends it as Resubmitted), or billed back to the patient; a short-paid one has its difference billed back or is
# settled as it stands (Paid, with the shortfall kept).
FLOW = {
    INCOMPLETE: (READY, RETURNED),
    READY: (SUBMITTED, RESUBMITTED, INCOMPLETE, RETURNED),
    SUBMITTED: (ACCEPTED, REJECTED, PAID, SHORT),
    ACCEPTED: (PAID, SHORT, REJECTED),
    REJECTED: (READY, BILLED, PAID),    # Paid: a payer that pays all of it after it had rejected it
    RESUBMITTED: (ACCEPTED, REJECTED, PAID, SHORT),
    SHORT: (BILLED, PAID),
    PAID: (),
    BILLED: (),
    RETURNED: (),
}
LINE_FIELDS = ("line_id", "line_no", "item_code", "gtin", "qty", "uom", "units", "free_units", "amount", "payer_share",
               "patient_share", "dose", "frequency")
# what of a claim, beside its lines, a claims file and the marking of it need
FILE_HEAD = ("name", "claim_ref", "status", "payer", "sale_doctype", "sale", "sale_date", "store", "member_number", "card_serial",
             "policy_number", "prescription", "prescriber", "prescriber_licence", "payer_share", "received", "returns",
             "resubmissions", "batch", "creation", "modified", "approval")
FILE_COLUMNS = ("claim_ref", "sale_date", "store", "member_number", "card_serial", "policy_number", "prescription",
                "prescriber", "prescriber_licence", "line", "item_code", "gtin", "qty", "uom", "dose", "frequency",
                "amount", "payer_share", "patient_share")
# a payer's own columns (its *Columns of the claims file*): each *Shows* in the manifest's words, and what it is on a claim or its line
FIXED = "The same text on every row"
SHOWS = {"Sale number": "claim_ref", "Sale date": "sale_date", "Store": "store", "Customer": "customer", "Plan": "plan",
         "Member number": "member_number", "Card serial number": "card_serial", "Policy number": "policy_number",
         "Prescription": "prescription", "Prescriber": "prescriber", "Prescriber licence": "prescriber_licence",
         "Approval number": "approval", "Line": "line", "Item": "item_code", "GTIN": "gtin", "Qty": "qty", "Unit": "uom", "Dose": "dose",
         "Frequency": "frequency", "Amount": "amount", "Payer share": "payer_share", "Customer share": "patient_share", FIXED: ""}
DATES = {"YYYY-MM-DD": "%Y-%m-%d", "DD/MM/YYYY": "%d/%m/%Y", "MM/DD/YYYY": "%m/%d/%Y", "DD-MM-YYYY": "%d-%m-%Y", "DD.MM.YYYY": "%d.%m.%Y",
         "YYYYMMDD": "%Y%m%d"}


def build_claim(sale: dict, payer: dict, member: dict) -> dict:
    """A claim from a booked payer sale.

    sale (the door's record of the sale, payer.md §4b): {doctype, name, posting_date, store, customer, claim_ref,
      payer, plan, member, prescription, prescriber, prescriber_licence, is_return,
      lines: [{line_id, line_no, item_code, gtin, qty, uom, units, free_units, amount, payer_share, patient_share, dose?,
               frequency?}]} (units: what the plan paid part of, in the item's stock unit; free_units: of them, a program's)
      (line_id: the sale line's own row, which a return names; line_no: its position on the sale, which the file names)
    payer: the payer record (its needs_* ticks); member: the member record, {} when it is gone since the sale (a link to a record that
      is not there is refused, and the payer would never be billed).
    """
    lines = []
    for l in sale.get("lines") or []:
        if D(l.get("payer_share")) <= 0:
            continue                      # an uncovered line (one off the plan's list too) is the patient's: never on a claim
        lines.append({k: l.get(k) for k in LINE_FIELDS})
    claim = {
        "name": sale["claim_ref"], "claim_ref": sale["claim_ref"], "payer": sale["payer"], "plan": sale.get("plan"),
        "member": member.get("name"), "customer": sale.get("customer"), "sale_doctype": sale["doctype"],
        "sale": sale["name"], "sale_date": sale.get("posting_date"), "store": sale.get("store"),
        "member_number": member.get("member_number"), "card_serial": member.get("card_serial"),
        "policy_number": member.get("policy_number"), "prescription": sale.get("prescription"),
        "prescriber": sale.get("prescriber"), "prescriber_licence": sale.get("prescriber_licence"), "approval": sale.get("approval"),
        "lines": lines, "total": str(sum((D(l["amount"]) for l in lines), ZERO)),
        "payer_share": str(sum((D(l["payer_share"]) for l in lines), ZERO)),
        "patient_share": str(sum((D(l.get("patient_share")) for l in lines), ZERO)), "received": "0", "billed_back": "0",
    }
    missing = what_is_missing(claim, payer)
    claim["status"] = INCOMPLETE if missing else READY
    gone = [] if member else [say("no plan member when the claim was made (its number ended in {label})", label=sale.get("member_label") or "?")]
    claim["incomplete_reason"] = "; ".join(missing + gone)      # said on a Ready claim too: its payer may ask whose it is
    return claim


def line_no(line: dict):
    """A claim line as the clerk and the payer read it: its position on the sale (a claim made before 0.5.4 has none,
    and keeps the sale line's own row)."""
    return line.get("line_no") or line.get("line_id")


def file_ref(claim: dict) -> str:
    """The claim as the payer's file names it: its sale's own number (the receipt's), else its reference."""
    return claim.get("sale") or claim["claim_ref"]


def what_is_missing(claim: dict, payer: dict) -> list[str]:
    """What the claim's payer needs that the claim does not carry, in words."""
    miss = []
    if int(payer.get("needs_member_number") or 0) and not claim.get("member_number"):
        miss.append(say("the member number"))
    if int(payer.get("needs_card_serial") or 0) and not claim.get("card_serial"):
        miss.append(say("the card serial number"))
    if int(payer.get("needs_prescription") or 0) and not claim.get("prescription"):
        miss.append(say("the prescription"))
    for l in claim.get("lines") or []:
        if int(payer.get("needs_gtin") or 0) and not l.get("gtin"):
            miss.append(say("the GTIN of line {line} ({item})", line=line_no(l), item=l["item_code"]))
        if int(payer.get("needs_dose_frequency") or 0) and not (l.get("dose") and l.get("frequency")):
            miss.append(say("the dose and frequency of line {line} ({item})", line=line_no(l), item=l["item_code"]))
    if not claim.get("lines"):
        miss.append(say("a line the payer pays part of"))
    return miss


def apply_return(claim: dict, split: dict) -> dict:
    """A return's give-back (copay.return_split's answer) on the claim: each line's payer share is reduced by what the
    return gave back. A claim whose every line came back is *Returned*; one already filed keeps its status and the
    reduction is what the next file, or the remittance, is matched against."""
    back = {l["line_id"]: l for l in split.get("lines") or []}
    for l in claim["lines"]:
        b = back.get(l["line_id"])
        if not b:
            continue
        l["returned_qty"] = str(D(l.get("returned_qty")) + D(b["qty"]))
        l["payer_back"] = str(D(l.get("payer_back")) + D(b["payer_back"]))
    claim["payer_share"] = str(sum((D(l["payer_share"]) - D(l.get("payer_back")) for l in claim["lines"]), ZERO))
    if D(claim["payer_share"]) <= 0 and (claim["status"] in (READY, INCOMPLETE) or
                                         claim["status"] == REJECTED and not D(claim.get("received"))):
        claim["status"] = RETURNED          # by what the payer is still owed, never by units (a return counts in its own)
    return claim


def move(claim: dict, to: str, **why) -> dict:
    """Move a claim to another status (FR-K4-05), or raise ValueError in words."""
    if to not in STATUSES:
        raise ValueError(f"'{to}' is not a claim status.")
    if to not in FLOW[claim["status"]]:
        raise ValueError(say("A claim that is {status} cannot become {to}.", status=say(claim["status"]), to=say(to)))
    if to == REJECTED and not why.get("reason"):
        raise ValueError(say("A rejected claim keeps the payer's reason."))
    if to == READY and claim.get("lines") and D(claim.get("payer_share")) <= 0:
        raise ValueError(say("Nothing is left to claim: all of it came back."))
    if to == READY and what_is_missing(claim, why.get("payer") or {}):
        raise ValueError(say("The claim still lacks: {missing}.", missing="; ".join(what_is_missing(claim, why["payer"]))))
    if to == BILLED:
        due = D(claim["payer_share"]) - D(claim.get("received"))
        if due <= 0:
            raise ValueError(say("Nothing is left to bill back to the patient.") + (
                say(" Press Settle as it stands to close the claim.") if claim["status"] == SHORT else ""))
        claim["billed_back"] = str(due)
    if to == REJECTED:
        claim["rejection_reason"] = why["reason"]
    if to == READY and claim["status"] == REJECTED:
        claim["resubmissions"] = int(claim.get("resubmissions") or 0) + 1
    claim["status"] = to
    return claim


def claims_file(claims: list[dict], payer: dict) -> str:
    """The payer's claims file: CSV, one row per claim line, every claim Ready (a corrected one goes again), none Incomplete.
    ``payer``: {code, columns?: [{shows, heading?, text?}], date_format?}. With no columns of its own it is the standard file
    (``FILE_COLUMNS``); a payer whose claims are no table (NPHIES' FHIR, eClaimLink's XML) is a partner's: it reads the same claims."""
    own = [c for c in payer.get("columns") or [] if c.get("shows") in SHOWS]
    cols = [(c.get("heading") or ("" if c["shows"] == FIXED else c["shows"]), SHOWS[c["shows"]], c.get("text")) for c in own] or [(k, k, None) for k in FILE_COLUMNS]
    day = DATES.get(payer.get("date_format") or "", "")
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow([heading for heading, _, _ in cols])
    for c in claims:
        if c["status"] != READY or c["payer"] != payer.get("code", c["payer"]):
            continue
        for l in c["lines"]:
            share = D(l["payer_share"]) - D(l.get("payer_back"))
            if share <= 0:
                continue
            row = dict(c, claim_ref=file_ref(c), line=line_no(l),
                       **{k: l.get(k) for k in ("item_code", "gtin", "qty", "uom", "dose", "frequency", "amount",
                                                "patient_share")})
            row["payer_share"] = str(share)
            if day and row.get("sale_date"):
                row["sale_date"] = date.fromisoformat(str(row["sale_date"])).strftime(day)
            w.writerow([row.get(k) if k else text for _, k, text in cols])
    return out.getvalue()


# What a claim has counted from each remittance is a line of its ``returns`` field, written in the same save as
# ``received``: "REM-2026-00012: 60.00", or "REM-2026-00012: rejected". A sale's return is a bare name there. One field
# holds both because a store still on an earlier version has it too, and this service answers that store as well.
REFUSED = "rejected"


def money(v) -> str:
    """An amount as a claim's note writes it: two places, or the value's own when it has more."""
    v = D(v)
    return f"{v:.2f}" if v == round(v, 2) else f"{v.normalize():f}"


def counted(claim: dict) -> dict:
    """{remittance: what this claim has counted from it}."""
    return {name: what for name, sep, what in (l.rpartition(": ") for l in (claim.get("returns") or "").split("\n")) if sep}


def _note(claim: dict, marks: dict) -> None:
    """The claim's returns kept as they are, and one line for each remittance counted."""
    bare = [l for l in (claim.get("returns") or "").split("\n") if l and ": " not in l]
    claim["returns"] = "\n".join(bare + [f"{name}: {what}" for name, what in marks.items()])


def paid_by(marks: dict) -> Decimal:
    return sum((D(w) for w in marks.values() if w != REFUSED), ZERO)


def _stand(claim: dict) -> None:
    """The status the claim's money gives it once something counted before was taken off or put right. One not yet sent,
    billed or returned keeps its own."""
    if claim["status"] in (READY, INCOMPLETE, BILLED, RETURNED):
        return
    marks = counted(claim)
    if any(w != REFUSED for w in marks.values()):
        claim["status"] = PAID if D(claim.get("received")) >= D(claim["payer_share"]) else SHORT
    elif claim["status"] in (PAID, SHORT, REJECTED):
        # each rejection but the last was answered by sending the claim again
        if len(marks) > int(claim.get("resubmissions") or 0):
            claim["status"] = REJECTED
        else:
            claim["status"], claim["rejection_reason"] = filed_as(claim), ""


def take_back(claim: dict, remittance: str) -> str | None:
    """Take off a claim what it counted from this remittance, or None when it counted nothing from it."""
    marks = counted(claim)
    was = marks.pop(remittance, None)
    if was is None:
        return None
    claim["received"] = str(D(claim.get("received")) - paid_by({remittance: was}))
    _note(claim, marks)
    if was == REFUSED not in marks.values() and claim["status"] == READY and int(claim.get("resubmissions") or 0):
        claim["status"], claim["resubmissions"] = SUBMITTED, 0      # made ready to answer a rejection it never had
    _stand(claim)
    return was


def recount(claim: dict, seen: dict) -> None:
    """A claim an earlier version matched, which kept no note of the remittances it had counted: note each remittance in
    ``seen`` ({remittance: its lines for this claim}) once, and give the claim the *Received* and the status they make
    (a payment counted twice, or a rejection counted again after the claim was sent again)."""
    marks = {}
    for name, lines in seen.items():
        what = said(lines)
        if what != REFUSED or claim["status"] == REJECTED or int(claim.get("resubmissions") or 0):
            marks[name] = what
    _note(claim, marks)
    if D(claim.get("received")) != paid_by(marks) or claim["status"] == REJECTED:      # else as it stands, settled or not
        claim["received"] = str(paid_by(marks))
        _stand(claim)


def said(lines: list[dict]) -> str:
    """What one remittance says of one claim, all its lines for it summed: an amount, or *rejected*."""
    paid = sum((D(l.get("paid")) for l in lines), ZERO)
    return REFUSED if paid == 0 and all(l.get("rejected") for l in lines) else money(paid)


def count(claim: dict, remittance: str, lines: list[dict]) -> str | None:
    """One remittance on its claim, once, however often **Match** is pressed. None when the claim already holds what the
    lines say; a corrected line takes the place of what this remittance counted before."""
    what = said(lines)
    if counted(claim).get(remittance) == what:
        return None
    corrected = take_back(claim, remittance) is not None
    result = settle(claim, 0 if what == REFUSED else what, what == REFUSED,
                    next((l.get("reason") for l in lines if l.get("reason")), None))
    _note(claim, counted(claim) | {remittance: what})
    if corrected and what != REFUSED and claim["status"] == REJECTED:       # another remittance's rejection, now paid over
        _stand(claim)
        return standing(claim)
    return result


def standing(claim: dict) -> str:
    """A claim's status in a remittance line's words, for a line whose claim counted it before."""
    due = D(claim["payer_share"]) - D(claim.get("received"))
    return say("{status} (still {due} due)", status=say(SHORT), due=money(due)) if claim["status"] == SHORT else say(claim["status"])


def settle(claim: dict, paid, rejected: bool = False, reason: str | None = None) -> str:
    """What a remittance not counted before (all its lines for this claim, summed) does to the claim. The money is always
    recorded on ``received``; the status moves only where the flow allows, and the result says so when it cannot."""
    claim["received"] = str(D(claim.get("received")) + D(paid))
    due = D(claim["payer_share"]) - D(claim["received"])
    to = REJECTED if rejected and D(paid) == 0 else (PAID if due <= 0 else SHORT)
    if to == claim["status"] == SHORT:
        return say("{status} (still {due} due)", status=say(SHORT), due=money(due))
    try:
        move(claim, to, reason=reason or say("rejected by the payer"))
    except ValueError:
        return say("{to} recorded on a claim that is {status}: check it", to=say(to), status=say(claim["status"]))
    if to == REJECTED and D(claim["payer_share"]) <= 0 and not D(claim["received"]):      # all of it came back meanwhile
        claim["status"] = to = RETURNED
    return say(to) + (say(" (paid more than was due)") if due < 0 else "")


REPORT_COLUMNS = ("month", "patients", "units", "free_units", "amount")
PATIENT_COLUMNS = ("month", "customer", "member_number", "units", "free_units", "amount")


def by_month(lines: list[dict]) -> dict:
    """{(month, customer): {units, free_units, amount, member_number}} of a plan's claim lines ({sale_date, customer,
    member_number, qty, units, free_units, payer_share, payer_back}), less what came back; a sale that came back whole is left out."""
    out = {}
    for l in lines:
        paid, back = D(l.get("payer_share")), D(l.get("payer_back"))
        if paid <= back:
            continue
        units, free = D(l.get("units")) or D(l.get("qty")), D(l.get("free_units"))      # a claim made before 0.8.0 has no units
        came = give_back(units, 1, round(back / paid, 3))                               # the money's own cents never tip a half
        row = out.setdefault((str(l["sale_date"])[:7], l.get("customer") or ""), {"units": ZERO, "free_units": ZERO, "amount": ZERO})
        row["units"] += units - came
        row["free_units"] += free - give_back(free, units, came)
        row["amount"] += paid - back
        row["member_number"] = l.get("member_number") or row.get("member_number")
    return out


def sponsor_report(found: dict, months: list[str], patients: bool = False) -> str:
    """The sponsor's report (CSV): a row a month, the months with no sale too, with how many patients and no patient's name;
    or, with ``patients``, a row a month and patient."""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(PATIENT_COLUMNS if patients else REPORT_COLUMNS)
    for month in months:
        rows_ = sorted((c, r) for (m, c), r in found.items() if m == month)
        if patients:
            for c, r in rows_:
                w.writerow([month, c, r.get("member_number"), *(f"{r[k].normalize():f}" for k in ("units", "free_units")), money(r["amount"])])
        else:
            total = {k: sum((r[k] for _, r in rows_), ZERO) for k in ("units", "free_units", "amount")}
            w.writerow([month, len(rows_), *(f"{total[k].normalize():f}" for k in ("units", "free_units")), money(total["amount"])])
    return out.getvalue()


def match_remittance(lines: list[dict], claims: dict[str, dict]) -> list[dict]:
    """A remittance's lines {claim_ref, paid, rejected?, reason?} against the claims (by reference): each line's
    claim, what was expected (the claim's payer share less returns and what earlier remittances paid), what was
    paid, and what that makes the claim (FR-K4-06). An unknown reference is kept as *Unmatched*, never dropped."""
    out = []
    for r in lines:
        c = claims.get(r.get("claim_ref"))
        paid = D(r.get("paid"))
        if not c:
            out.append({"claim_ref": r.get("claim_ref"), "expected": "0", "paid": str(paid), "result": "Unmatched"})
            continue
        expected = D(c["payer_share"]) - D(c.get("received"))
        if r.get("rejected"):
            result = REJECTED
        elif paid == expected:
            result = PAID
        elif paid < expected:
            result = SHORT
        else:
            result = "Over paid"
        out.append({"claim_ref": c["claim_ref"], "expected": str(expected), "paid": str(paid), "result": result,
                    "difference": str(expected - paid), "reason": r.get("reason")})
    return out
