#!/usr/bin/env python3
"""S81's canaries: each manifest test must go RED when the rule it guards is broken. For each mutation this copies the
sample (and the kit's checker it imports) to a temporary folder, runs the one test named on that unmutated copy (it must
pass, else BROKEN), applies ONE change to the manifest (the anchor must match exactly once, or in the return follow-up and the delivery
claim alike, when the test's own record is the one changed; the mutant must still be JSON), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S57's
(`samples/s57_donation_intake/tests/canaries.py`, itself S33's; a defect there is a defect here).

    python3 samples/s81_supplier_returns/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M = "manifest.json"
T = "test_manifest.ManifestTest."
C = "test_claims.ClaimTest."
CR = "test_claims.ClaimRetailerSteps."
R = "test_retailer_steps.RetailerSteps."

CANARIES = [
    ("the retailer's install refuses nothing (a hidden field required with no default)", M,
     '"label": "Collected on"', '"label": "Collected on",\n     "hidden": 1,\n     "reqd": 1',
     T + "test_the_manifest_passes_the_kits_checker_with_no_warning"),
    ("the app calls no outside address", M, '"allowed_urls": [],', '"allowed_urls": ["https://partner.example/srt"],',
     T + "test_nothing_outside_nothing_on_a_retailers_record_and_the_credit_is_a_note"),
    ("the flow follows returns only", M, '"filters": [\n    [\n     "is_return",\n     "=",\n     1\n    ]\n   ],', '',
     T + "test_the_flow_makes_the_follow_up_from_a_submitted_return_alone"),
    ("the flow starts on the submit, never on a draft", M, '"trigger_type": "Doc Submitted",', '"trigger_type": "Doc Created",',
     T + "test_the_flow_makes_the_follow_up_from_a_submitted_return_alone"),
    ("the flow sets the return alone (a NULL store would fail its run)", M, '"return_receipt": "{{ doc.name }}"',
     '"return_receipt": "{{ doc.name }}",\n      "store": "{{ doc.set_warehouse }}"',
     T + "test_the_flow_makes_the_follow_up_from_a_submitted_return_alone"),
    ("the store is the goods receipt's (a Desk return blanks its own)", M,
     '"fetch_from": "against_receipt.set_warehouse",', '"fetch_from": "return_receipt.set_warehouse",',
     T + "test_the_rest_is_fetched_and_read_only_and_the_store_is_the_receipts"),
    ("one return has one follow-up", M, '"unique": 1,', '',
     T + "test_one_return_has_one_follow_up_and_its_link_stays_on_the_form"),
    ("the follow-up keeps its own number, so its Return stays a link on the form", M,
     '"autoname": "SRT-.#####",', '"autoname": "field:return_receipt",',
     T + "test_one_return_has_one_follow_up_and_its_link_stays_on_the_form"),
    ("Collected needs who collected", M,
     '"allowed": "Desk User",\n     "allow_self_approval": 1,\n     "condition": "doc.collected_by",\n     "condition_words": "Collected by is filled in",\n     "workflow_builder_id": "action-1"',
     '"allowed": "Desk User",\n     "allow_self_approval": 1,\n     "condition": "doc.name",\n     "condition_words": "Collected by is filled in",\n     "workflow_builder_id": "action-1"',
     T + "test_every_step_names_the_field_it_needs"),
    ("Credited needs the credit note or the debit note", M,
     '"condition": "doc.credit_note_no or doc.debit_note",\n     "condition_words": "the credit note\'s number, or the debit note, is filled in",\n     "workflow_builder_id": "action-5"',
     '"condition": "doc.name",\n     "condition_words": "the credit note\'s number, or the debit note, is filled in",\n     "workflow_builder_id": "action-5"',
     T + "test_every_step_names_the_field_it_needs"),
    ("a credited follow-up is the buyer's to edit", M,
     '"state": "PP SRT Credited",\n     "allow_edit": "PP SRT Buyer",', '"state": "PP SRT Credited",\n     "allow_edit": "Desk User",',
     T + "test_store_staff_take_collected_only_the_buyer_the_rest_nothing_leaves_credited_or_closed"),
    ("store staff never create or delete a follow-up", M,
     '"role": "PP SRT Store",\n     "read": 1,\n     "write": 1,\n     "create": 0,\n     "delete": 0,',
     '"role": "PP SRT Store",\n     "read": 1,\n     "write": 1,\n     "create": 0,\n     "delete": 1,',
     T + "test_store_staff_take_collected_only_the_buyer_the_rest_nothing_leaves_credited_or_closed"),
    ("out of a dispute is the buyer's call", M,
     '"state": "PP SRT Disputed",\n     "action": "PP SRT Collected",\n     "next_state": "PP SRT Collected",\n     "allowed": "PP SRT Buyer",',
     '"state": "PP SRT Disputed",\n     "action": "PP SRT Collected",\n     "next_state": "PP SRT Collected",\n     "allowed": "Desk User",',
     T + "test_store_staff_take_collected_only_the_buyer_the_rest_nothing_leaves_credited_or_closed"),
    ("the bell waits 14 days", M, '"days_in_advance": 14,', '"days_in_advance": 1,',
     T + "test_the_bell_the_report_and_the_card_read_the_open_follow_ups"),
    ("the bell goes to the buyer", M, '"receiver_by_role": "PP SRT Buyer"', '"receiver_by_role": "PP SRT Store"',
     T + "test_the_bell_the_report_and_the_card_read_the_open_follow_ups"),
    ("the report lists the oldest first", M, '"order_by": "returned_on asc"', '"order_by": "returned_on desc"',
     T + "test_the_bell_the_report_and_the_card_read_the_open_follow_ups"),
    ("Close without credit lands in Closed", M,
     '"action": "PP SRT Close without credit",\n     "next_state": "PP SRT Closed",\n     "allowed": "PP SRT Buyer",\n     "allow_self_approval": 1,\n     "condition": "doc.closing_note",\n     "condition_words": "why it closes without credit is filled in",\n     "workflow_builder_id": "action-8"',
     '"action": "PP SRT Close without credit",\n     "next_state": "PP SRT Credited",\n     "allowed": "PP SRT Buyer",\n     "allow_self_approval": 1,\n     "condition": "doc.closing_note",\n     "condition_words": "why it closes without credit is filled in",\n     "workflow_builder_id": "action-8"',
     T + "test_the_moves_are_exactly_the_readmes"),
    ("the report leaves out the closed ones", M,
     '"PP SRT Closed"\n    ],\n    [\n     "finished_as",\n     "is",\n     "not set"\n    ]\n   ],\n   "order_by"',
     '"PP SRT Raised"\n    ],\n    [\n     "finished_as",\n     "is",\n     "not set"\n    ]\n   ],\n   "order_by"',
     T + "test_the_bell_the_report_and_the_card_read_the_open_follow_ups"),
    ("the store's person only reads the return", M,
     '"doctype": "Purchase Receipt",\n   "role": "PP SRT Store",\n   "rights": [\n    "read",\n    "report"\n   ]',
     '"doctype": "Purchase Receipt",\n   "role": "PP SRT Store",\n   "rights": [\n    "read",\n    "report",\n    "write"\n   ]',
     T + "test_rights_on_the_retailers_records_read_and_select_only"),
    ("the follow-up opens its help", M, "supplier_returns.html#the-follow-up", "supplier_returns.html",
     T + "test_the_follow_up_is_listed_under_its_return_and_its_supplier_and_opens_its_help"),
    ("the picker names no code word", M, '\\"status\\", \\"not in\\", [\\"Draft\\", \\"Cancelled\\"]', '\\"docstatus\\", \\"=\\", 1',
     T + "test_one_return_has_one_follow_up_and_its_link_stays_on_the_form"),
    ("the changed count has a name of its own", M, '"name": "PP SRT Returns still waiting for credit"', '"name": "PP SRT Returns waiting for credit"',
     T + "test_the_bell_the_report_and_the_card_read_the_open_follow_ups"),
    ("the app's heading is its name", M, '"PP SRT": "Supplier returns",', '',
     T + "test_every_name_a_person_reads_is_a_plain_one"),
    ("a credited return filed by the retailer stays off the report", M,
     '"PP SRT Closed"\n    ],\n    [\n     "finished_as",\n     "is",\n     "not set"\n    ]\n   ],\n   "order_by"',
     '"PP SRT Closed"\n    ]\n   ],\n   "order_by"', R + "test_a_credited_return_moved_on_stays_finished"),
    ("a credited return filed by the retailer stays out of the count", M,
     '"PP SRT Closed"\n    ],\n    [\n     "finished_as",\n     "is",\n     "not set"\n    ]\n   ],\n   "color"',
     '"PP SRT Closed"\n    ]\n   ],\n   "color"', R + "test_a_credited_return_moved_on_stays_finished"),
    ("a credited return filed by the retailer rings no bell", M, ' and not doc.finished_as', '', R + "test_a_credited_return_moved_on_stays_finished"),
    ("Credited writes the mark", M, '"update_field": "finished_as",\n     "update_value": "Credited"', '"update_field": "finished_as"',
     R + "test_a_credited_return_moved_on_stays_finished"),
    ("Closed writes the mark", M, '"update_field": "finished_as",\n     "update_value": "Closed"', '"update_field": "finished_as"',
     R + "test_a_closed_return_moved_on_stays_finished"),
    ("a step back clears the mark", M, '"workflow_builder_id": "2",\n     "update_field": "finished_as"', '"workflow_builder_id": "2"',
     R + "test_a_step_back_waits_for_credit_again"),
    ("the mark is hidden", M, '"read_only": 1,\n     "hidden": 1,\n     "no_copy": 1', '"read_only": 1,\n     "no_copy": 1', R + "test_the_mark"),
    # the delivery claim
    ("a claim names the goods", M, '"label": "Which goods, and what came",\n     "reqd": 1', '"label": "Which goods, and what came"',
     C + "test_a_claim_asks_for_the_receipt_what_is_wrong_and_which_goods_alone"),
    ("one receipt takes several claims", M, '"label": "Goods receipt",', '"label": "Goods receipt",\n     "unique": 1,',
     C + "test_a_claim_asks_for_the_receipt_what_is_wrong_and_which_goods_alone"),
    ("the claim's store is its receipt's", M, '"fetch_from": "receipt.set_warehouse"', '"fetch_from": "receipt.rejected_warehouse"',
     C + "test_the_rest_is_fetched_from_the_receipt"),
    ("the amount claimed books nothing", M, " A note for the buyer: it books nothing.", "", C + "test_the_amounts_are_notes_typed_by_a_person"),
    ("a duplicate brings no amount", M, '"label": "Amount claimed",\n     "options": "currency",\n     "no_copy": 1,', '"label": "Amount claimed",\n     "options": "currency",',
     C + "test_a_duplicate_brings_no_amount_answer_credit_or_mark"),
    ("a closed claim may be opened again", M, '"action": "PP SRT Open again",\n     "next_state": "PP SRT Raised"', '"action": "PP SRT Open again",\n     "next_state": "PP SRT Disputed"',
     C + "test_the_steps_who_takes_them_and_what_each_needs"),
    ("a claim's Credited needs the credit note", M, '"condition": "doc.credit_note_no",\n     "condition_words": "the credit note\'s number is filled in",\n     "workflow_builder_id": "action-2"',
     '"condition": "doc.name",\n     "condition_words": "the credit note\'s number is filled in",\n     "workflow_builder_id": "action-2"', C + "test_the_steps_who_takes_them_and_what_each_needs"),
    ("the claim's bell counts from the claim", M, '"date_changed": "raised_on"', '"date_changed": "received_on"',
     C + "test_the_report_the_count_and_the_bell_read_the_open_claims_from_the_day_they_were_made"),
    ("a claim's bell waits 14 days", M, '"days_in_advance": 14,', '"days_in_advance": 1,',
     C + "test_the_report_the_count_and_the_bell_read_the_open_claims_from_the_day_they_were_made"),
    ("Rejected at receipt leaves out returns", M, '[\n     "is_return",\n     "=",\n     0\n    ],\n    ', '', C + "test_rejected_at_receipt_leaves_out_returns_and_names_its_roles"),
    ("Rejected at receipt names the buyer's role", M, '"System Manager",\n    "PP SRT Buyer",', '"System Manager",', C + "test_rejected_at_receipt_leaves_out_returns_and_names_its_roles"),
    ("the claims' list is on the page", M, '"shortcut_name": "Claims waiting for credit"', '"shortcut_name": "Delivery claims"',
     C + "test_the_page_shows_both_lists_and_the_claim_is_under_its_receipt_and_supplier"),
    ("a credited claim filed by the retailer rings no bell", M, ' and not doc.finished_as', '', CR + "test_a_check_before_credited_and_a_step_after_it"),
    ("a claim's Credited writes the mark", M, '"update_field": "finished_as",\n     "update_value": "Credited"', '"update_field": "finished_as"',
     CR + "test_a_check_before_credited_and_a_step_after_it"),
    ("opening a claim again clears the mark", M, '"state": "PP SRT Raised",\n     "allow_edit": "Desk User",\n     "workflow_builder_id": "1",\n     "update_field": "finished_as"',
     '"state": "PP SRT Raised",\n     "allow_edit": "Desk User",\n     "workflow_builder_id": "1"', CR + "test_the_steps_as_the_app_ships_them"),
]
ANCHORS_IN_BOTH = {
    '"state": "PP SRT Credited",\n     "allow_edit": "PP SRT Buyer",', '"days_in_advance": 14,', '"receiver_by_role": "PP SRT Buyer"', ' and not doc.finished_as',
    '"PP SRT Closed"\n    ],\n    [\n     "finished_as",\n     "is",\n     "not set"\n    ]\n   ],\n   "order_by"',
    '"PP SRT Closed"\n    ],\n    [\n     "finished_as",\n     "is",\n     "not set"\n    ]\n   ],\n   "color"',
    '"update_field": "finished_as",\n     "update_value": "Credited"', '"update_field": "finished_as",\n     "update_value": "Closed"',
    '"workflow_builder_id": "2",\n     "update_field": "finished_as"', '"read_only": 1,\n     "hidden": 1,\n     "no_copy": 1',
    '"state": "PP SRT Raised",\n     "allow_edit": "Desk User",\n     "workflow_builder_id": "1",\n     "update_field": "finished_as"',
}


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s81-canary-")
    try:
        kit = os.path.dirname(os.path.dirname(ROOT))
        dest = os.path.join(tmp, "r", "samples", os.path.basename(ROOT))
        shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(os.path.join(kit, "tools", "manifest"), os.path.join(tmp, "r", "tools", "manifest"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        base = subprocess.run([sys.executable, "-m", "unittest", test], cwd=os.path.join(dest, "tests"),
                              capture_output=True, text=True, timeout=120)
        if base.returncode:              # the test must pass on the unmutated copy, or a RED below proves nothing
            return "BROKEN", "fails before the mutation: " + ((base.stderr.strip().splitlines() or [""])[-1])
        f = os.path.join(dest, path)
        src = open(f).read()
        both = anchor in ANCHORS_IN_BOTH           # the same words in the follow-up (first) and in the claim (last)
        if src.count(anchor) != 1 + both:
            return "BROKEN", f"anchor found {src.count(anchor)} times"
        at = src.rfind(anchor) if test.startswith("test_claims") else src.find(anchor)
        open(f, "w").write(src[:at] + mutant + src[at + len(anchor):])
        json.loads(open(f).read())       # the mutant is still a manifest the test can read
        p = subprocess.run([sys.executable, "-m", "unittest", test], cwd=os.path.join(dest, "tests"),
                           capture_output=True, text=True, timeout=120)
        last = (p.stderr.strip().splitlines() or [""])[-1]
        return ("RED" if p.returncode else "GREEN"), last
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    bad = 0
    for c in CANARIES:
        verdict, last = run(*c)
        bad += verdict != "RED"
        print(f"{verdict:6} {c[0]} — {c[4]} — {last}")
    print(f"{len(CANARIES) - bad} of {len(CANARIES)} canaries RED")
    sys.exit(1 if bad else 0)
