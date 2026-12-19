#!/usr/bin/env python3
"""S70's canaries: each test that guards a retailer's secret, one funding a press, the terms, the promotion's dates,
items and stores, the claim (the funded items only, returns taken off, the cap), a claim once sent, the results and
the clashes, a press out of time, or the service's words must go RED when that check is removed. For each mutation this
copies the sample (and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it
must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and a Python mutant must compile), runs
the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S68's
(``samples/s68_daily_flash/tests/canaries.py``): a defect there is a defect here.

    python3 samples/s70_supplier_funding/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T, M, S, D = "test_service.ServiceTest.", "test_service.ManyRetailers.", "service/app.py", "spf.py"
C = "test_core."
MF = "test_manifest.ManifestTest."
MJ = "manifest.json"

CANARIES = [
    ("the press's signature is checked", S, "        if not secrets or all(spf.verify(ts, sig, raw, s.decode()) for s in secrets):",
     "        if not secrets:", T + "test_s1_a_press_signed_with_another_secret_or_too_old_is_refused_before_any_read"),
    ("a stale press is refused", D, " or abs((now or time.time()) - int(ts)) > SKEW_S:", ":",
     T + "test_s1_a_press_signed_with_another_secret_or_too_old_is_refused_before_any_read"),
    ("one funding a press", D, '    if len(ctx["records"]) != 1:', '    if not ctx["records"]:',
     T + "test_s2_a_press_on_anything_but_one_funding_is_refused_before_any_read"),
    ("only fundings are pressed", D, ' or rec.get("doctype") != FUNDING or not isinstance', " or not isinstance",
     T + "test_s2_a_press_on_anything_but_one_funding_is_refused_before_any_read"),
    ("the supplier is required", D, "    if not supplier:", "    if False:", C + "Terms.test_what_is_missing_is_said"),
    ("a rate of 0 is refused", D, "    if rate <= 0:", "    if rate < 0:", C + "Terms.test_what_is_missing_is_said"),
    ("a promotion with no dates says so", D, '    if master.get("has_valid_date") not in (1, "1", True) or not start or not end:',
     "    if not start or not end:", T + "test_s13_a_promotion_with_no_dates_says_so_and_writes_nothing"),
    ("the last day is still on", D, '"ended": end < today,', '"ended": end <= today,', C + "Promotion.test_dates_and_whether_it_ended"),
    ("an Item Group row stands for its items", D, "    items |= {i for i, g in group_items.items() if g in groups}\n", "",
     C + "Promotion.test_items_by_code_and_by_group_and_a_coupon_is_not_an_item"),
    ("the funding's own items narrow it", D, "    return sorted(items & set(funded)) if funded else sorted(items)",
     "    return sorted(items)", T + "test_s11_the_funded_items_narrow_the_claim"),
    ("another supplier's item is not claimed", D, "        if item not in wanted:\n            continue\n", "",
     C + "Claim.test_another_suppliers_item_and_a_sale_level_row_are_not_claimed"),
    ("units returned are taken off", D, '            line["units"] -= units\n', "",
     C + "Claim.test_units_returned_are_taken_off"),
    ("a return of part of a line takes back that part", D, "        part = min(abs(_num(ret.get(\"qty\"))) / sold, 1.0)",
     "        part = 1.0", C + "Returned.test_part_of_a_line_takes_back_that_part"),
    ("a return is matched to its own sale", D, '        if not line or _text(line.get("parent")) != _text(ret.get("return_against")):',
     "        if not line:", C + "Returned.test_another_promotions_line_and_a_line_of_another_sale_take_nothing"),
    ("only the promotion's rows are taken back", D, '        if isinstance(r, dict) and _text(r.get("promotion")) == promotion:',
     "        if isinstance(r, dict):", C + "Returned.test_another_promotions_line_and_a_line_of_another_sale_take_nothing"),
    ("the cap holds", D, '    capped = bool(terms["cap"]) and before > terms["cap"]', "    capped = False",
     T + "test_s16_the_cap_holds"),
    ("a share is a percentage", D, "SHARE: line[\"discount\"] * rate / 100,", "SHARE: line[\"discount\"] * rate,",
     C + "Claim.test_a_share_of_the_discount"),
    ("a claim sent stays as sent", S, '            if have.get("workflow_state") not in (None, "", spf.DRAFT):',
     "            if False:", T + "test_s5_a_claim_sent_stays_as_sent"),
    ("no claim before the promotion ends", S, "        elif ended and agreed:", "        elif agreed:",
     T + "test_s7_a_running_promotion_has_its_results_and_no_claim_yet"),
    ("no claim on proposed terms", S, "        elif ended and agreed:", "        elif ended:",
     T + "test_s8_proposed_terms_make_no_claim_and_say_so"),
    ("returns are left out of the promotion's rows", S, '                                     [["docstatus", "=", 1], ["is_return", "=", 0],',
     '                                     [["docstatus", "=", 1],', T + "test_s10_the_promotions_rows_are_the_tills_in_its_dates_returns_left_out"),
    ("a till's day close is not counted twice", S, '        ("Sales Invoice", "Sales Invoice Item", [["is_consolidated", "=", 0]]))',
     '        ("Sales Invoice", "Sales Invoice Item", []))', T + "test_s10_the_promotions_rows_are_the_tills_in_its_dates_returns_left_out"),
    ("the results are at the promotion's stores", S, '            if stores:\n                f.append([line, "warehouse", "in", stores])\n', "",
     T + "test_s10_the_promotions_rows_are_the_tills_in_its_dates_returns_left_out"),
    ("an unchanged press writes nothing", S, '        if not spf.changed(doc, new, spf.RESULTS, ("clashes",)) and status == doc.get("status"):',
     "        if False:", T + "test_s4_pressed_again_with_nothing_changed_writes_nothing"),
    ("a press out of time writes nothing", S, "        if t.rest() < SAVE_FROM:\n            if claim_doc:",
     "        if False:\n            if claim_doc:", T + "test_s15_out_of_time_writes_nothing"),
    ("the funding ends with its claim", S, "        status = spf.ENDED if claim_doc and doc.get(\"status\") == spf.AGREED_TERMS else doc.get(\"status\")",
     "        status = doc.get(\"status\")", T + "test_s3_an_ended_promotion_on_agreed_terms_makes_its_claim_in_draft_and_the_funding_ends"),
    ("a clash needs a shared day", D, '        if end < promotion["start"] or start > promotion["end"]:', "        if False:",
     C + "Clashes.test_no_clash_on_other_days_other_stores_other_items_or_itself"),
    ("a clash needs a shared store", D, "        if stores and theirs and not at:", "        if False:",
     C + "Clashes.test_no_clash_on_other_days_other_stores_other_items_or_itself"),
    ("a promotion does not clash with itself", D, '        if o["name"] == promotion["name"]:', "        if False:",
     C + "Clashes.test_no_clash_on_other_days_other_stores_other_items_or_itself"),
    ("the lift is against as many days before", D, "    days = (end - start).days + 1", "    days = 7",
     C + "Results.test_as_many_days_before"),
    ("the refusal is said in words", S, "            if e.code in (401, 403):", "            if e.code in (401,):",
     T + "test_s14_the_retailer_refusing_the_app_says_so"),
    ("the library needs its prefix", S, "        if self.app and not prefix:", "        if False:",
     M + "test_the_library_prefix_is_required"),
    ("a claim sent is locked", MJ, '"PP SPF Sent",\n    "PP SPF Agreed"\n   ],\n   "locked_fields"', '"PP SPF Agreed"\n   ],\n   "locked_fields"',
     MF + "test_a_claim_sent_is_locked_but_its_credit_note"),
    ("only the press makes a claim", MJ, '"role": "PP SPF Promotions",\n     "read": 1,\n     "write": 1,\n     "create": 0,',
     '"role": "PP SPF Promotions",\n     "read": 1,\n     "write": 1,\n     "create": 1,', MF + "test_the_rights"),
    ("the returns are the till's", S, '                [["docstatus", "=", 1], ["is_return", "=", 1], ["posting_date", ">=", promo["start"].isoformat()],',
     '                [["docstatus", "=", 1], ["posting_date", ">=", promo["start"].isoformat()],', T + "test_s10b_the_returns_are_the_tills"),
    ("stores in two currencies make no figures", S, "            if len(currencies) != 1:", "            if False:",
     T + "test_s10c_stores_in_two_currencies_make_no_figures"),
    ("one claim a funding", S, "        if mine:                          # one claim a funding: the press makes it once",
     "        if False:", T + "test_s4_pressed_again_with_nothing_changed_writes_nothing"),
    ("a claim made with no time left says press again", S, "            if claim_doc:               # the claim is saved;",
     "            if False:               # the claim is saved;", T + "test_s15b_a_claim_made_with_no_time_left_for_the_funding_says_press_again"),
    ("the outcome is said first", S, '        return claim_word + "Worked out. " + new["summary"], "success"',
     '        return "Worked out. " + new["summary"] + claim_word, "success"', T + "test_s15c_the_outcome_survives_the_280_character_cut"),
    # 0.2: our own promotion, no supplier
    ("our own promotion never makes a claim", S, '        if terms["basis"] == spf.OWN:', "        if False:",
     T + "test_s8b_our_own_promotion_has_its_results_and_never_a_claim"),
    ("our own promotion needs no supplier", D, "    if basis == OWN:\n", "    if False:\n",
     C + "Terms.test_our_own_promotion_needs_no_supplier_rate_or_cap"),
    ("our own promotion's words name no funding", D, '    if claim["basis"] == OWN:', "    if False:",
     C + "Words.test_our_own_promotions_summary_names_no_funding"),
    ("the supplier is asked when a supplier pays", MJ,
     '"mandatory_depends_on": "eval:doc.basis!=\'Nothing (our own promotion)\'"\n    },\n    {\n     "fieldname": "status"',
     '"mandatory_depends_on": ""\n    },\n    {\n     "fieldname": "status"', MF + "test_our_own_promotion_needs_no_supplier"),
    ("an update takes the supplier's requirement off", MJ, '"options": "Supplier",\n     "reqd": 0,\n', '"options": "Supplier",\n',
     MF + "test_our_own_promotion_needs_no_supplier"),
    # 0.3 (the walk of 19 Dec): the lift in words, the own-promotion mark, the money first in the results list
    ("nothing sold before says so", D, "        return NOTHING_BEFORE\n", '        return "+0%"\n',
     C + "Results.test_the_lift_in_words"),
    ("a drop under 0.05% reads +0%", D, "round(lift, 1) + 0.0:", "lift:", C + "Results.test_the_lift_in_words"),
    ("the press writes the lift in words", D, '            "lift_words": lift_words(_pct(units, units_before)),\n', "",
     T + "test_s3_an_ended_promotion_on_agreed_terms_makes_its_claim_in_draft_and_the_funding_ends"),
    ("the lift's number stays hidden", MJ, '"description": "The lift as a number, for a partner\'s report or a sort: 0 when nothing sold in the days before. Lift in units says it in words.",\n     "hidden": 1',
     '"description": "The lift as a number, for a partner\'s report or a sort: 0 when nothing sold in the days before. Lift in units says it in words."',
     MF + "test_the_lift_reads_in_words"),
    ("our own promotion is marked", MJ, '"label": "Our own promotion"', '"label": "Proposed"',
     MF + "test_our_own_promotion_is_marked_so_not_proposed"),
    ("the money comes first", MJ, '"promotion",\n    "units",\n    "sales",', '"promotion",\n    "sales",\n    "units",',
     MF + "test_the_results_list_shows_the_money_first"),
    ("a site not yet updated keeps its answers", D, "        if k in NEWER and k not in doc:\n            continue\n", "",
     C + "Results.test_a_site_not_yet_updated_keeps_its_answers"),
    ("the words field is never blank on a site that has it", MJ, ',\n     "default": "Press Work out"', '',
     MF + "test_the_lift_reads_in_words"),
    ("the press writes the words", D, '"lift", "lift_words", "forecast_units",', '"lift", "forecast_units",',
     C + "Results.test_the_lift_in_words"),
    ("the lift's number is not a results column", MJ, '"margin",\n    "lift_words",\n    "supplier",',
     '"margin",\n    "lift_words",\n    "lift",\n    "supplier",', MF + "test_the_results_list_shows_the_money_first"),
    ("a site not yet updated says No change", D, "        if k in NEWER and k not in doc:\n            continue\n", "",
     T + "test_s4b_a_site_not_yet_updated_still_says_no_change"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s70-canary-")
    try:
        kit = os.path.dirname(os.path.dirname(ROOT))
        dest = os.path.join(tmp, "r", "samples", os.path.basename(ROOT))
        shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns("__pycache__", ".env.local", "screenshots"))
        for sub in ("tools/manifest", "tools/app_template", "tools/contracts", "contracts"):
            shutil.copytree(os.path.join(kit, sub), os.path.join(tmp, "r", sub), ignore=shutil.ignore_patterns("__pycache__"))
        base = subprocess.run([sys.executable, "-m", "unittest", test], cwd=os.path.join(dest, "tests"),
                              capture_output=True, text=True, timeout=120)
        if base.returncode:              # the test must pass on the unmutated copy, or a RED below proves nothing
            return "BROKEN", "fails before the mutation: " + ((base.stderr.strip().splitlines() or [""])[-1])
        f = os.path.join(dest, path)
        src = open(f).read()
        if src.count(anchor) != 1:
            return "BROKEN", f"anchor found {src.count(anchor)} times"
        open(f, "w").write(src.replace(anchor, mutant))
        if f.endswith(".py"):
            py_compile.compile(f, doraise=True)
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
