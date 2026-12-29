#!/usr/bin/env python3
"""S69's canaries: each test must go RED when the rule it guards is broken. For each mutation this copies the sample
(and the kit's checker it imports) to a temporary folder, runs the one test named on that unmutated copy (it must pass,
else BROKEN), applies ONE change to the manifest or to ask.py (the anchor must match exactly once, and a mutated
manifest must still be JSON), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The
runner is S57's (`samples/s57_donation_intake/tests/canaries.py`, kit main 9fd0af2f, 2026-12-10; a defect there is a
defect here).

    python3 samples/s69_consent/tests/canaries.py      # exit 0 only when every canary is RED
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
A = "ask.py"
T = "test_manifest.ManifestTest."
K = "test_ask.AskTest."
R = "test_data_requests.DataRequestTest."

CANARIES = [
    # 0.4.0: no code name on a screen
    ("the side menu's heading is plain", M, '"PP CNS": "Consent",', "", T + "test_every_name_a_person_reads_is_plain_and_the_description_names_no_code"),
    ("the description names no code", M, "The role Consent reader reads", "The role PP CNS Reader reads", T + "test_every_name_a_person_reads_is_plain_and_the_description_names_no_code"),
    # 0.3.0: each refusal says what to do next
    ("a checked request's refusal says what to do next", M,
     '"message": "Write how the identity was checked, then save. If you pressed Check identity, choose it again under Actions."\n',
     '"message": "How the identity was checked is required."\n', R + "test_each_step_says_what_it_needs"),
    ("a refused request's refusal names its field", M, 'Write why it was refused, then save.', 'Write a reason, then save.',
     R + "test_each_step_says_what_it_needs"),
    ("a given consent's refusal says what to do next", M, '"message": "Fill in Given on, the date the customer gave this consent."\n',
     '"message": "Given on is required."\n', T + "test_each_status_has_its_date"),
    ("a refusal stays true after a plain save", M, 'If you pressed Answer, choose it again under Actions.',
     'then choose Answer under Actions again.', R + "test_each_step_says_what_it_needs"),
    # 0.2.0: the data requests register
    ("a request keeps the customer's ID alone (a copied name)", M, '"label": "Why it was refused"\n',
     '"label": "Why it was refused",\n     "fetch_from": "customer.customer_name"\n', R + "test_the_request_keeps_the_customers_id_alone"),
    ("a request's title is the ID, never the name", M, '"title_field": "customer",', '"title_field": "request",',
     R + "test_the_request_keeps_the_customers_id_alone"),
    ("the senders' reader never reads a request", M, '"label": "Why it was refused"\n    }\n   ],\n   "permissions": [\n',
     '"label": "Why it was refused"\n    }\n   ],\n   "permissions": [\n    {"role": "PP CNS Reader", "read": 1},\n',
     R + "test_the_senders_reader_never_reads_a_request"),
    ("only a Sales Manager checks the identity", M, '"action": "PP CNS Check identity",\n     "next_state": "PP CNS Identity checked",\n     "allowed": "Sales Manager",',
     '"action": "PP CNS Check identity",\n     "next_state": "PP CNS Identity checked",\n     "allowed": "Sales User",',
     R + "test_the_workflow_moves_by_a_sales_manager_and_closes_at_the_end"),
    ("no answer before the identity is checked", M, '"state": "PP CNS Identity checked",\n     "action": "PP CNS Answer",',
     '"state": "PP CNS Received",\n     "action": "PP CNS Answer",', R + "test_the_workflow_moves_by_a_sales_manager_and_closes_at_the_end"),
    ("an answered request is closed", M, '"update_value": "1",\n     "workflow_builder_id": "3"', '"update_value": "0",\n     "workflow_builder_id": "3"',
     R + "test_the_workflow_moves_by_a_sales_manager_and_closes_at_the_end"),
    ("an answer says what was done", M, '"field": "answer",', '"field": "identity_note",', R + "test_each_step_says_what_it_needs"),
    ("open requests by the date to answer by", M, '"order_by": "due_on asc"', '"order_by": "received_on asc"',
     R + "test_open_requests_by_the_date_to_answer_by_and_under_the_customer"),
    ("the kit's checker refuses nothing (a server script)", M,
     '"allowed_urls": [],', '"allowed_urls": [],\n "server_scripts": [{"name": "PP CNS x"}],',
     T + "test_the_manifest_passes_the_kits_checker_with_no_warning"),
    ("the app calls no outside address", M, '"allowed_urls": [],', '"allowed_urls": ["https://partner.example/cns"],',
     T + "test_no_outside_address_no_money_no_field_on_the_retailers_records"),
    ("no money is held", M, '"fieldname": "given_on",\n     "fieldtype": "Date",', '"fieldname": "given_on",\n     "fieldtype": "Currency",',
     T + "test_no_outside_address_no_money_no_field_on_the_retailers_records"),
    ("one consent per customer, purpose and channel", M, '    "purpose",\n    "channel"\n   ],', '    "purpose"\n   ],',
     T + "test_one_consent_per_customer_purpose_and_channel"),
    ("the uniqueness rule is on from the install", M, '"kind": "unique_across",', '"kind": "unique_across",\n   "enabled": 0,',
     T + "test_one_consent_per_customer_purpose_and_channel"),
    ("the uniqueness rule's lookup has its index", M, '     "search_index": 1,\n', '',
     T + "test_one_consent_per_customer_purpose_and_channel"),
    ("a withdrawn consent has its date", M, '"value": "Withdrawn"', '"value": "Given"',
     T + "test_each_status_has_its_date"),
    ("an empty status is no yes", M, '     "default": "",\n', '     "default": "Given",\n', T + "test_the_status_starts_empty_so_an_imported_row_with_none_is_refused_never_a_yes"),
    ("an update takes the old default out", M, '     "default": "",\n', "", T + "test_the_status_starts_empty_so_an_imported_row_with_none_is_refused_never_a_yes"),
    ("the status has an empty first choice", M, '"options": "\\nGiven', '"options": "Given', T + "test_the_status_starts_empty_so_an_imported_row_with_none_is_refused_never_a_yes"),
    ("the status is a choice of two", M, '"options": "\\nGiven\\nWithdrawn",', '"options": "\\nGiven\\nWithdrawn\\nMaybe",',
     T + "test_the_status_is_a_choice_never_a_tick_box_and_no_record_is_not_given"),
    ("the source is required", M, '"label": "Source",\n     "reqd": 1,', '"label": "Source",',
     T + "test_the_status_is_a_choice_never_a_tick_box_and_no_record_is_not_given"),
    ("the consent's history is kept", M, '"sort_order": "DESC",\n   "track_changes": 1,', '"sort_order": "DESC",',
     T + "test_the_history_is_kept_and_the_name_holds_no_personal_data"),
    ("the record's name holds no customer", M, '"autoname": "format:CNS-{#######}",', '"autoname": "format:{customer}-{purpose}-{channel}",',
     T + "test_the_history_is_kept_and_the_name_holds_no_personal_data"),
    ("the evidence stays private", M, '"allow_import": 1,', '"allow_import": 1,\n   "make_attachments_public": 1,',
     T + "test_the_history_is_kept_and_the_name_holds_no_personal_data"),
    ("only Service messages needs no consent", M,
     '"purpose_name": "Offers and news",\n    "needs_no_consent": 0,', '"purpose_name": "Offers and news",\n    "needs_no_consent": 1,',
     T + "test_the_starting_purposes_only_service_messages_needs_no_consent"),
    ("the reader never writes a consent", M,
     '"role": "PP CNS Reader",\n     "read": 1,\n     "write": 0,\n     "create": 0,\n     "delete": 0,\n     "report": 1,\n     "export": 1,',
     '"role": "PP CNS Reader",\n     "read": 1,\n     "write": 1,\n     "create": 0,\n     "delete": 0,\n     "report": 1,\n     "export": 1,',
     T + "test_the_reader_reads_and_never_writes"),
    ("store staff never delete a consent", M,
     '"role": "Sales User",\n     "read": 1,\n     "write": 1,\n     "create": 1,\n     "delete": 0,\n     "report": 1,\n     "export": 0,\n     "import": 0,\n     "share": 0,\n     "print": 1,',
     '"role": "Sales User",\n     "read": 1,\n     "write": 1,\n     "create": 1,\n     "delete": 1,\n     "report": 1,\n     "export": 0,\n     "import": 0,\n     "share": 0,\n     "print": 1,',
     T + "test_store_staff_record_and_never_delete_a_manager_erases_a_system_manager_imports"),
    ("consents show under the customer", M, '"doctype": "Customer",\n   "link_doctype": "PP CNS Consent"', '"doctype": "Supplier",\n   "link_doctype": "PP CNS Consent"',
     T + "test_consents_under_the_customer_and_the_given_report"),
    ("the report lists the given ones only", M, '     "=",\n     "Given"\n', '     "!=",\n     "Given"\n',
     T + "test_consents_under_the_customer_and_the_given_report"),
    ("the consent opens its help", M, "consent.html#consent", "consent.html",
     T + "test_each_record_type_opens_its_help"),
    ("no record answers no", A, '        return False, "no record"', '        return True, "no record"',
     K + "test_given_withdrawn_and_no_record"),
    ("withdrawn answers no", A, '    return False, "withdrawn"', '    return True, "withdrawn"',
     K + "test_given_withdrawn_and_no_record"),
    ("a purpose needing no consent answers yes", A, '        return True, "needs no consent"\n    if not consents',
     '        return False, "needs no consent"\n    if not consents', K + "test_a_purpose_needing_no_consent_answers_yes_without_reading_consents"),
    ("an unknown purpose answers no", A, '        return False, "no such purpose"', '        return True, "no such purpose"',
     K + "test_no_such_purpose_answers_no"),
    ("the newest record decides", A, '["name", "status"], order_by="modified desc")', '["name", "status"], order_by="modified asc")',
     K + "test_the_newest_record_decides"),
    ("the consent read names the channel", A,
     '["purpose", "=", purpose], ["channel", "=", channel]],\n                 ["name", "status"]',
     '["purpose", "=", purpose]],\n                 ["name", "status"]', K + "test_the_reads_it_makes"),
    ("a failed read is no answer", A, '        raise ReadFailed(f"{record_type}: {e}") from e', '        return []',
     K + "test_a_failed_read_is_no_answer"),
    ("the audience reads every page", A, '        start += PAGE', '        return False, sorted(set(out))',
     K + "test_the_audience_a_page_at_a_time"),
    ("the audience lets each customer's newest decide", A, 'order_by="customer asc, modified desc"', 'order_by="customer asc, modified asc"',
     K + "test_the_audience_lets_each_customers_newest_consent_decide"),
    ("the audience is the given ones", A, 'if status == "Given")', 'if status)',
     K + "test_the_audience_a_page_at_a_time"),
    ("an unknown purpose stops a campaign", A, '        raise LookupError(f"no such purpose: {purpose}")', '        return False, []',
     K + "test_the_audience_of_a_purpose_the_site_does_not_list_raises"),
    ("the command line exits 1 on no", A, '    sys.exit(0 if ok else 1)', '    sys.exit(0)',
     K + "test_the_command_line_exits_0_only_on_yes"),
    ("a given consent has its date", M, '"value": "Given"', '"value": "Withdrawn"',
     T + "test_each_status_has_its_date"),
    ("Data Import may load consents", M, '"allow_import": 1,', '"allow_import": 0,',
     T + "test_the_history_is_kept_and_the_name_holds_no_personal_data"),
    ("a new purpose needs consent unless ticked", M, '"default": "0",', '"default": "1",',
     T + "test_the_starting_purposes_only_service_messages_needs_no_consent"),
    ("the reader never writes a purpose", M,
     '"role": "PP CNS Reader",\n     "read": 1,\n     "write": 0,\n     "create": 0,\n     "delete": 0,\n     "report": 1,\n     "export": 0,',
     '"role": "PP CNS Reader",\n     "read": 1,\n     "write": 1,\n     "create": 0,\n     "delete": 0,\n     "report": 1,\n     "export": 0,',
     T + "test_the_reader_reads_and_never_writes"),
    ("only a System Manager holds import", M,
     '"role": "Sales User",\n     "read": 1,\n     "write": 1,\n     "create": 1,\n     "delete": 0,\n     "report": 1,\n     "export": 0,\n     "import": 0,\n     "share": 0,\n     "print": 1,',
     '"role": "Sales User",\n     "read": 1,\n     "write": 1,\n     "create": 1,\n     "delete": 0,\n     "report": 1,\n     "export": 0,\n     "import": 1,\n     "share": 0,\n     "print": 1,',
     T + "test_store_staff_record_and_never_delete_a_manager_erases_a_system_manager_imports"),
    ("a purpose's name never drifts from what senders ask by", M, ',\n     "set_only_once": 1', '',
     T + "test_the_starting_purposes_only_service_messages_needs_no_consent"),
]

def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s69-canary-")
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
        if path.endswith(".json"):
            json.loads(open(f).read())   # the mutant is still a manifest the test can read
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
