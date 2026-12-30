#!/usr/bin/env python3
"""S57's canaries: each manifest test must go RED when the rule it guards is broken. For each mutation this copies the
sample (and the kit's checker it imports) to a temporary folder, runs the one test named on that unmutated copy (it must
pass, else BROKEN), applies ONE change to the manifest (the anchor must match exactly once, and the mutant must still
be JSON), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S33's
(`samples/s33_click_and_collect/tests/canaries.py` @ 20e2c5d, as S53 copies it; a defect there is a defect here).

    python3 samples/s57_donation_intake/tests/canaries.py      # exit 0 only when every canary is RED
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
D = "test_door.DoorTest."
S = "test_retailer_steps.RetailerSteps."

CANARIES = [
    # 0.4.0: a given receipt keeps the customer's name
    ("a given receipt keeps the customer's name: copied once", M, '"fetch_if_empty": 1,', '"fetch_if_empty": 0,', T + "test_the_lock_holds_every_field_the_receipt_prints_once_it_is_given"),
    ("the lock holds the customer's name the receipt prints", M, '    "customer_name",\n    "donor_name",\n    "donor_address"', '    "donor_name",\n    "donor_address"', T + "test_the_lock_holds_every_field_the_receipt_prints_once_it_is_given"),
    ("a duplicate takes the customer's name of its own day", M, '"fetch_if_empty": 1,\n     "no_copy": 1,', '"fetch_if_empty": 1,', T + "test_a_customers_details_are_read_only_copies_and_a_walk_up_donor_is_typed"),
    # 0.3.0: the retailer changes the steps (test_retailer_steps)
    ("a donor at the retailer's own step is on No receipt yet", M, '"not in",\n     [\n      "PP DON Receipt given",\n      "PP DON Cancelled"\n     ]', '"=",\n     "PP DON Received"', S + "test_a_donation_at_the_retailers_check_still_waits_for_its_receipt"),
    ("a given receipt moved on is off No receipt yet", M, '    [\n     "finished_as",\n     "is",\n     "not set"\n    ],\n', '', S + "test_a_given_receipt_moved_on_stays_a_receipt"),
    ("a given receipt moved on prints the receipt", M, '(state.endswith(\\" Receipt given\\") or doc.finished_as)', '(state.endswith(\\" Receipt given\\"))', S + "test_a_given_receipt_moved_on_stays_a_receipt"),
    ("a given receipt moved on is closed to edits in its form", M, '"fieldtype": "Table",\n     "label": "What they dropped off",\n     "options": "PP DON Goods",\n     "description": "One row for each kind of goods. Give receipt shows once a row names its kind or what it is.",\n     "read_only_depends_on": "eval:doc.finished_as"', '"fieldtype": "Table",\n     "label": "What they dropped off",\n     "options": "PP DON Goods",\n     "description": "One row for each kind of goods. Give receipt shows once a row names its kind or what it is."', S + "test_a_given_receipt_moved_on_stays_a_receipt"),
    ("Receipt given writes the mark", M, ',\n     "update_field": "finished_as",\n     "update_value": "Receipt given"', '', S + "test_a_given_receipt_moved_on_stays_a_receipt"),
    ("Cancelled writes its own mark", M, '"update_value": "Cancelled"', '"update_value": "Receipt given"', S + "test_the_mark"),
    ("a step back to Received clears the mark", M, '"workflow_builder_id": "1",\n     "update_field": "finished_as"', '"workflow_builder_id": "1"', S + "test_a_step_back_to_received_waits_again"),
    ("a duplicate starts with no mark", M, '"hidden": 1,\n     "no_copy": 1', '"hidden": 1', S + "test_the_mark"),
    ("the app's menu has its name as its heading", M, '"PP DON": "Donation intake"', '"PP DON": "Donations"', T + "test_the_english_words_cover_every_name_the_store_sees"),
    ("today's count is never changed (an update refuses it)", M, '"PP DON Cancelled"\n    ]\n   ],\n   "color"', '"PP DON Cancelled"\n    ],\n    [\n     "finished_as",\n     "!=",\n     "Cancelled"\n    ]\n   ],\n   "color"', S + "test_todays_count_is_as_every_earlier_version_had_it"),
    # 0.2.1: the walk of 19 Dec on a 26.12.0 site
    ("No receipt yet names a customer donor", M, '"donor_name",\n    "customer_name"\n   ],', '"donor_name"\n   ],', D + "test_a_customer_donor_is_named_in_both_reports"),
    ("Donations names a customer donor", M, '"donor_name",\n    "customer_name",\n    "receipt"', '"donor_name",\n    "receipt"', D + "test_a_customer_donor_is_named_in_both_reports"),
    ("the customer help names no place on the form", M, "type the name in Donor.", "it is typed below.", D + "test_the_customer_help_reads_in_either_order"),
    ("a customer donor is found by name", M, "donor_name,customer_name,donor_phone", "donor_name,donor_phone", D + "test_a_customer_donor_is_found_by_name"),
    # 0.2.0: what the donation door's walk asked for
    ("a way in from Desk lists No receipt yet", M, '"link_to": "PP DON No receipt yet",', '"link_to": "PP DON Donations",', D + "test_a_way_in_from_desk"),
    ("No receipt yet lists the oldest first", M, '"order_by": "received_on asc"', '"order_by": "received_on desc"', D + "test_no_receipt_yet_lists_the_donors_waiting_oldest_first"),
    ("a receipt is wanted unless the donor says not", M, '"default": "Wanted",', '"default": "Not wanted",', D + "test_receipt_wanted_is_a_choice_never_a_tick"),
    ("the door's word is Door", M, '"label": "Door",', '"label": "Received at",', D + "test_the_door_s_own_words"),
    ("today's count is today's", M, '"Timespan",\n     "today"', '"Timespan",\n     "this year"', D + "test_a_count_of_today_s_donations"),
    ("one box is a box", M, '\\"Boxes\\": \\"Box\\"', '\\"Boxes\\": \\"Boxe\\"', D + "test_one_box_is_a_box"),
    ("no receipt is given for no goods", M, '"condition": "[g for g in doc.goods if g.category or g.description]",', '"condition": "doc.goods",', T + "test_no_receipt_is_given_for_no_goods"),
    ("Print opens the donor receipt, not the plain layout", M,
     '"property": "default_print_format",\n   "property_type": "Data",\n   "value": "PP DON Donor receipt"',
     '"property": "default_print_format",\n   "property_type": "Data",\n   "value": "Standard"',
     T + "test_print_opens_the_donor_receipt_by_default"),
    ("the retailer's install refuses nothing (a hidden field required with no default)", M,
     '"label": "Notes",', '"label": "Notes",\n     "hidden": 1,\n     "reqd": 1,',
     T + "test_the_manifest_passes_the_kits_checker_with_no_warning"),
    ("the app calls no outside address", M, '"allowed_urls": [],', '"allowed_urls": ["https://partner.example/don"],',
     T + "test_no_outside_address_no_money_and_one_optional_field_on_stock_entry"),
    ("no money is held on the donation (the receipt states no value)", M,
     '"fieldname": "notes",\n     "fieldtype": "Small Text",', '"fieldname": "notes",\n     "fieldtype": "Currency",',
     T + "test_no_outside_address_no_money_and_one_optional_field_on_stock_entry"),
    ("Stock Entry's Donation is never required", M,
     '"insert_after": "stock_entry_type",', '"insert_after": "stock_entry_type",\n   "reqd": 1,',
     T + "test_no_outside_address_no_money_and_one_optional_field_on_stock_entry"),
    ("a submitted Material Receipt can still name its donation", M,
     '   "allow_on_submit": 1,\n   "description": "The donation whose', '   "description": "The donation whose',
     T + "test_no_outside_address_no_money_and_one_optional_field_on_stock_entry"),
    ("nothing on a donation is a tick box (Duplicate would copy it)", M,
     '"fieldname": "finished_as",\n     "fieldtype": "Data"', '"fieldname": "finished_as",\n     "fieldtype": "Check"',
     T + "test_no_tick_box_the_receipt_reads_the_step"),
    ("the receipt never decides by a tick box the API can set", M,
     '{% elif not (state.endswith(\\" Receipt given\\") or doc.finished_as) %}', '{% elif not doc.receipt_given %}',
     T + "test_no_tick_box_the_receipt_reads_the_step"),
    ("a cancelled donation is told by its state", M,
     '{% if state.endswith(\\" Cancelled\\") or', '{% if doc.notes == \\"cancelled\\" or',
     T + "test_no_tick_box_the_receipt_reads_the_step"),
    ("a given receipt is cancelled by a manager only", M,
     '"next_state": "PP DON Cancelled",\n     "allowed": "Sales Manager",', '"next_state": "PP DON Cancelled",\n     "allowed": "Sales User",',
     T + "test_a_given_receipt_is_cancelled_by_a_manager_only_and_nothing_leaves_cancelled"),
    ("nothing leaves Cancelled", M,
     '"state": "PP DON Received",\n     "action": "PP DON Give receipt",', '"state": "PP DON Cancelled",\n     "action": "PP DON Give receipt",',
     T + "test_a_given_receipt_is_cancelled_by_a_manager_only_and_nothing_leaves_cancelled"),
    ("the lock holds from Receipt given", M,
     '"states": [\n    "PP DON Receipt given",\n    "PP DON Cancelled"\n   ],', '"states": [\n    "PP DON Cancelled"\n   ],',
     T + "test_the_lock_holds_every_field_the_receipt_prints_once_it_is_given"),
    ("the lock holds the goods the receipt prints", M, '    "received_on",\n    "goods"\n', '    "received_on"\n',
     T + "test_the_lock_holds_every_field_the_receipt_prints_once_it_is_given"),
    ("the lock holds the donor's address the receipt prints", M, '    "donor_address",\n    "store",', '    "store",',
     T + "test_the_lock_holds_every_field_the_receipt_prints_once_it_is_given"),
    ("a broken lock refuses, never only flags", M, '"kind": "locked_in_state",\n   "mode": "refuse",', '"kind": "locked_in_state",\n   "mode": "flag",',
     T + "test_the_lock_holds_every_field_the_receipt_prints_once_it_is_given"),
    ("a donor's name is typed, never fetched", M,
     '"label": "Donor",\n     "bold": 1,', '"label": "Donor",\n     "fetch_from": "customer.customer_name",\n     "bold": 1,',
     T + "test_a_customers_details_are_read_only_copies_and_a_walk_up_donor_is_typed"),
    ("the customer's name is a read-only copy", M,
     '"no_copy": 1,\n     "read_only": 1,', '"no_copy": 1,',
     T + "test_a_customers_details_are_read_only_copies_and_a_walk_up_donor_is_typed"),
    ("Donations leaves out cancelled donations", M,
     '"filters": [\n    [\n     "workflow_state",\n     "!=",\n     "PP DON Cancelled"\n    ],\n    [\n     "finished_as",\n     "!=",\n     "Cancelled"\n    ]\n   ],\n   "order_by": "received_on desc"', '"filters": [],\n   "order_by": "received_on desc"',
     T + "test_donations_lists_those_not_cancelled_newest_first"),
    ("a blank row of goods is never printed", M,
     "{% for g in doc.goods if g.category or g.description %}", "{% for g in doc.goods %}",
     T + "test_the_receipt_reads_only_fields_that_exist_and_states_no_value"),
    ("the receipt reads only fields that exist", M, '{{ g.category or \\"\\" }}', '{{ g.kind or \\"\\" }}',
     T + "test_the_receipt_reads_only_fields_that_exist_and_states_no_value"),
    ("the receipt states no value", M, " They are described here; no value is stated.", "",
     T + "test_the_receipt_reads_only_fields_that_exist_and_states_no_value"),
    ("the receipt prints under the retailer's letter head", M,
     '{% if letter_head and not no_letterhead %}{% set firm = \\"\\" %}{% if \\">None<\\" in letter_head %}{% set firms = ivn_rows(\\"Company\\", fields=[\\"name\\"], limit=2) %}{% set firm = firms[0].name if firms|length == 1 else (ivn_value(\\"Warehouse\\", name=doc.store, field=\\"company\\") if doc.store else \\"\\") %}{% endif %}<div class=\\"letter-head\\">{{ letter_head|replace(\\">None<\\", \\">\\" ~ (firm or \\"\\")|e ~ \\"<\\")|replace(\\">\\" ~ doc.doctype ~ \\"<\\", \\"><\\") }}</div>{% endif %}\\n', '',
     T + "test_the_receipt_reads_only_fields_that_exist_and_states_no_value"),
    ("the receipt claims nothing about what was given back", M,
     "the goods listed above. They are", "the goods listed above. No goods or services were given in return. They are",
     T + "test_the_receipt_reads_only_fields_that_exist_and_states_no_value"),
    ("a customer lists its donations", M, '"doctype": "Customer",\n   "link_doctype"', '"doctype": "Supplier",\n   "link_doctype"',
     T + "test_a_customer_lists_its_donations"),
    ("store staff cannot delete a donation", M,
     '"role": "Sales User",\n     "read": 1,\n     "write": 1,\n     "create": 1,\n     "delete": 0,',
     '"role": "Sales User",\n     "read": 1,\n     "write": 1,\n     "create": 1,\n     "delete": 1,',
     T + "test_store_staff_take_donations_no_one_but_a_system_manager_deletes_and_stock_reads"),
    ("a manager cancels a given receipt, never deletes it", M,
     '"role": "Sales Manager",\n     "read": 1,\n     "write": 1,\n     "create": 1,\n     "delete": 0,',
     '"role": "Sales Manager",\n     "read": 1,\n     "write": 1,\n     "create": 1,\n     "delete": 1,',
     T + "test_store_staff_take_donations_no_one_but_a_system_manager_deletes_and_stock_reads"),
    ("Stock User only reads", M,
     '"role": "Stock User",\n     "read": 1,\n     "write": 0,', '"role": "Stock User",\n     "read": 1,\n     "write": 1,',
     T + "test_store_staff_take_donations_no_one_but_a_system_manager_deletes_and_stock_reads"),
    ("the donation opens its help", M, "donation_intake.html#donations", "donation_intake.html",
     T + "test_the_donation_opens_its_help"),
]

def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s57-canary-")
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
        if src.count(anchor) != 1:
            return "BROKEN", f"anchor found {src.count(anchor)} times"
        open(f, "w").write(src.replace(anchor, mutant))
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
