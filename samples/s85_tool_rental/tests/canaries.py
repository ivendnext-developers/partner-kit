#!/usr/bin/env python3
"""S85's canaries: each test must go RED when the rule it guards is broken. For each mutation this copies the sample (and the kit's
checker it imports) to a temporary folder, runs the one test named on that unmutated copy (it must pass, else BROKEN), makes ONE change
to the manifest, and runs the test again: RED (caught) or GREEN (a dead test). S58's runner (`samples/s58_repairs_by_serial/tests/canaries.py`)
with the change made on the parsed manifest; a defect there is a defect here.

    python3 samples/s85_tool_rental/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M, S, A = "test_manifest.ManifestTest.", "test_retailer_steps.Steps.", "test_retailer_steps.Agreement."


def f(m, name, dt=1):
    return next(x for x in m["doctypes"][dt]["fields"] if x["fieldname"] == name)


def rule(m, kind):
    return next(r for r in m["save_rules"] if r["kind"] == kind)


def perm(m, dt, role):
    return next(p for p in m["doctypes"][dt]["permissions"] if p["role"] == role)


def html(m, old, new):
    p = m["print_formats"][0]
    assert p["html"].count(old) == 1, old
    p["html"] = p["html"].replace(old, new)


def step(m, i):
    return m["workflows"][0]["transitions"][i]


def st(m, i):
    return m["workflows"][0]["states"][i]


CANARIES = [
    ("the install refuses nothing", lambda m: f(m, "finished_as").update(reqd=1), M + "test_the_manifest_passes_the_kits_checker_with_no_warning"),
    ("no outside address", lambda m: m["allowed_urls"].append("https://partner.example/rnt"), M + "test_no_outside_address_no_money_and_no_stock"),
    ("the deposit is words", lambda m: f(m, "deposit_note").update(fieldtype="Currency"), M + "test_no_outside_address_no_money_and_no_stock"),
    ("a tool is no serial number in stock", lambda m: f(m, "tool").update(options="Serial No"), M + "test_no_outside_address_no_money_and_no_stock"),
    ("the tick that takes a tool off the picker is named disabled", lambda m: f(m, "disabled", 0).update(fieldname="retired"), M + "test_a_tool_is_named_by_its_tag_and_leaves_the_picker_when_ticked"),
    ("a list of tools can be imported", lambda m: m["doctypes"][0].update(allow_import=0), M + "test_a_tool_is_named_by_its_tag_and_leaves_the_picker_when_ticked"),
    ("a cashier does not keep the tools", lambda m: perm(m, 0, "Retail Cashier").update(write=1), M + "test_who_may_do_what"),
    ("no export of names and phones", lambda m: perm(m, 1, "Retail Manager").update(export=1), M + "test_who_may_do_what"),
    ("a rental keeps the store it went out from", lambda m: f(m, "store").pop("fetch_if_empty"), M + "test_what_a_rental_copies"),
    ("the till's phone field", lambda m: f(m, "customer_phone").update(fetch_from="customer.mobile_no"), M + "test_what_a_rental_copies"),
    ("Due back starts empty", lambda m: f(m, "due_back").update(default="Now"), M + "test_what_a_rental_copies"),
    ("the rental's number is a count of its own", lambda m: m["doctypes"][1].update(autoname="format:RNT-{#####}"), M + "test_what_a_rental_copies"),
    ("one deposit is not printed on two agreements", lambda m: f(m, "deposit_note").pop("no_copy"), M + "test_a_duplicate_takes_the_customer_and_nothing_else"),
    ("a duplicate does not send the first tool out twice", lambda m: f(m, "tool").pop("no_copy"), M + "test_a_duplicate_takes_the_customer_and_nothing_else"),
    ("a duplicate is not back", lambda m: f(m, "returned_at").pop("no_copy"), M + "test_a_duplicate_takes_the_customer_and_nothing_else"),
    ("Days late counts from the day it was due", lambda m: rule(m, "derived").update(source="out_at"), M + "test_days_late_is_worked_out_on_a_field_the_manifest_adds"),
    ("no 0 days late while the tool is out", lambda m: m["custom_fields"][0].pop("depends_on"), M + "test_days_late_is_worked_out_on_a_field_the_manifest_adds"),
    ("a tool given a charge item later does not freeze its closed rentals", lambda m: rule(m, "locked_in_state")["locked_fields"].append("charge_item"), M + "test_the_lock_leaves_open_what_a_later_save_would_change"),
    ("the form closes with the lock", lambda m: f(m, "due_back").pop("read_only_depends_on"), M + "test_the_lock_leaves_open_what_a_later_save_would_change"),
    ("a manager alone closes as not returned", lambda m: step(m, 1).update(allowed="Retail Cashier"), M + "test_the_moves"),
    ("a duplicate of an old rental brings no past day", lambda m: f(m, "due_back").pop("no_copy"), M + "test_a_duplicate_takes_the_customer_and_nothing_else"),
    ("the counter can finish a rental a manager closed", lambda m: st(m, 2).update(allow_edit="Retail Manager"), M + "test_the_moves"),
    ("a list typed line by line prints so", lambda m: m["print_formats"][0].update(html=m["print_formats"][0]["html"].replace(" white-space: pre-line;", "")), A + "test_the_terms_stand_above_the_signature"),
    ("a new rental starts Out", lambda m: m["workflows"][0]["states"].reverse(), M + "test_the_moves"),
    ("the state shows on the form", lambda m: m["workflows"][0].update(override_status=1), M + "test_the_moves"),
    ("the late ones first", lambda m: m["reports"][0].update(order_by="due_back desc"), M + "test_tools_out"),
    ("the day it is due before the screen's edge", lambda m: m["reports"][0]["columns"].reverse(), M + "test_tools_out"),
    ("the bell goes to who made the rental", lambda m: m["notifications"][0].update(recipients=[{"receiver_by_role": "Retail Cashier"}]), M + "test_the_late_notice_goes_to_who_made_the_rental_and_names_no_customer"),
    ("the bell names no customer", lambda m: m["notifications"][0].update(subject="Late: {{ doc.customer_name }}"), M + "test_the_late_notice_goes_to_who_made_the_rental_and_names_no_customer"),
    ("a customer lists their rentals", lambda m: m["links"].pop(1), M + "test_the_rentals_show_where_people_look_for_them"),
    ("Print opens the agreement", lambda m: m["property_setters"].pop(), M + "test_the_rentals_show_where_people_look_for_them"),
    ("the app's menu is headed by its title", lambda m: m["translations"][0]["words"].pop("PP RNT"), M + "test_every_screen_has_a_plain_name"),
    ("no code in the description", lambda m: m.update(description=m["description"] + " See PP RNT Rental."), M + "test_every_screen_has_a_plain_name"),
    ("the return is typed before the close", lambda m: rule(m, "required_when")["conditions"][0].update(value="Cancelled"), S + "test_out_and_back"),
    ("nobody rings a customer whose tool is back", lambda m: m["notifications"][0].update(condition="not doc.finished_as"), S + "test_out_and_back"),
    ("a return typed and not closed is seen", lambda m: m["reports"][0]["filters"].append(["returned_at", "is", "not set"]), S + "test_out_and_back"),
    ("the lock holds the deposit", lambda m: rule(m, "locked_in_state")["locked_fields"].remove("deposit_note"), M + "test_the_lock_leaves_open_what_a_later_save_would_change"),
    ("the lock leaves the notes open", lambda m: rule(m, "locked_in_state")["locked_fields"].append("notes"), S + "test_out_and_back"),
    ("late is above 0, early below", lambda m: rule(m, "derived").update(source="returned_at", source_b="due_back"), S + "test_days_late_counts_dates"),
    ("a cancelled rental can be reopened", lambda m: m["workflows"][0]["transitions"].pop(5), S + "test_a_manager_closes_cancels_and_reopens"),
    ("Reopen clears the mark", lambda m: st(m, 0).pop("update_field"), S + "test_a_manager_closes_cancels_and_reopens"),
    ("the wrong one goes back on Tools out", lambda m: st(m, 0).update(update_value="Out"), S + "test_the_wrong_one_taken_back"),
    ("whoever takes it back, it is closed", lambda m: st(m, 1).pop("update_value"), S + "test_another_role_takes_back"),
    ("a rental at a check is still out", lambda m: m["reports"][0].update(filters=[["workflow_state", "is", "not set"]]), S + "test_a_check_before_returned"),
    ("a rental moved on after Returned stays finished", lambda m: m["reports"][0].update(filters=[["settled_by", "is", "not set"]]), S + "test_a_step_after_returned"),
    ("each ending has its own mark", lambda m: st(m, 2).update(update_value="Returned"), S + "test_every_state_writes_or_clears_the_mark"),
    ("a duplicate is not finished", lambda m: f(m, "finished_as").pop("no_copy"), S + "test_every_state_writes_or_clears_the_mark"),
    ("the terms are printed", lambda m: html(m, "{{ footer }}", ""), A + "test_the_terms_stand_above_the_signature"),
    ("the notes are never printed", lambda m: html(m, " · {{ doc.name }}</h2>", " · {{ doc.name }}</h2>{{ doc.notes }}"), A + "test_the_terms_stand_above_the_signature"),
    ("no empty deposit line", lambda m: html(m, "{% if doc.deposit_note %}", "{% if doc.tool %}"), A + "test_a_line_only_when_there_is_something_to_say"),
    ("a cancelled rental says so", lambda m: html(m, 'doc.finished_as == "Cancelled"', 'doc.finished_as == "Gone"'), A + "test_a_cancelled_rental_says_so"),
]


def go(test, folder):
    return subprocess.run([sys.executable, "-m", "unittest", test], cwd=os.path.join(folder, "tests"), capture_output=True, text=True, timeout=120)


def run(name, change, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s85-canary-")
    try:
        dest = os.path.join(tmp, "r", "samples", os.path.basename(ROOT))
        shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns("__pycache__", "screenshots"))
        shutil.copytree(os.path.join(ROOT, "..", "..", "tools", "manifest"), os.path.join(tmp, "r", "tools", "manifest"), ignore=shutil.ignore_patterns("__pycache__"))
        base = go(test, dest)
        if base.returncode or "skipped" in base.stderr:      # it must run and pass on the unmutated copy, or a RED below proves nothing
            return "BROKEN", "before the mutation: " + ((base.stderr.strip().splitlines() or [""])[-1])
        path = os.path.join(dest, "manifest.json")
        m = json.load(open(path))
        was = json.dumps(m)
        change(m)
        if json.dumps(m) == was:
            return "BROKEN", "nothing changed"
        json.dump(m, open(path, "w"))
        p = go(test, dest)
        return ("RED" if p.returncode else "GREEN"), (p.stderr.strip().splitlines() or [""])[-1]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    bad = 0
    for c in CANARIES:
        verdict, last = run(*c)
        bad += verdict != "RED"
        print(f"{verdict:6} {c[0]} — {c[2]} — {last}")
    print(f"{len(CANARIES) - bad} of {len(CANARIES)} canaries RED")
    sys.exit(1 if bad else 0)
