#!/usr/bin/env python3
"""S83's canaries: each check that guards what a person is paid, what is sent and what is written must go RED when that check is
removed. For each mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs the one test named on
the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and a Python mutant must
compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S82's: a defect here is
a defect there.

    python3 samples/s83_tip_sharing/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, J = "service/app.py", "tip.py", "manifest.json"
X = "test_shares.WorkedExamples."
A, D, P, N, W = ("test_service." + c for c in ("Amounts.", "Days.", "People.", "Sending.", "RetailersSteps."))
M = "test_manifest.ManifestTest."

CANARIES = [
    ("the cents left over go to somebody", R, "    out[min(out, key=lambda k: (-out[k], k))] += amount - sum(out.values())\n", "", X + "test_2_by_hours_1000_two_cents_left_over_go_to_the_largest_part"),
    ("to the largest part", R, "key=lambda k: (-out[k], k)", "key=lambda k: (out[k], k)", X + "test_2_by_hours_1000_two_cents_left_over_go_to_the_largest_part"),
    ("on a tie to the first by name", R, "key=lambda k: (-out[k], k)", "key=lambda k: -out[k]", A + "test_equal_hours_with_a_cent_left_over_go_to_the_first_by_name"),
    ("only the pool shares", R, " if num(h) > 0 and pool.get(p) == YES}", " if num(h) > 0}", X + "test_1_by_hours_1200"),
    ("a percent is of all the tips", R, "part = int(tips * x / 100 // step) * step", "part = int((tips - outside) * x / 100 // step) * step", X + "test_3_tip_out_with_a_manager_covering_the_till"),
    ("a manager's tips go to roles with no percent", R, " if role.get(p) not in percent}, step)", "}, step)", X + "test_3_tip_out_with_a_manager_covering_the_till"),
    ("the rest goes by what was taken and passed on", R, "p: took.get(p, 0) + passed.get(p, 0)", "p: took.get(p, 0)", X + "test_3_tip_out_with_a_manager_covering_the_till"),
    ("money nobody can take is nobody's", R, "        weights[NOBODY] = lost\n", "", P + "test_nobody_outside_the_pool_gets_what_nobody_can_take"),
    ("a line with a name is paid out", R, "for p in {*given, *by_hand}}", "for p in given}", A + "test_a_line_pays_a_cook_whose_shifts_are_missing"),
    ("a line with no name adds to the tips", R, "tips = sum(took.values()) + extra", "tips = sum(took.values())", A + "test_lines_added_by_hand"),
    ("more than a hundred percent shares nothing", R, "elif sum(percent.values()) <= 100:", "else:", N + "test_7_more_than_a_hundred_percent"),
    ("yen are whole", R, "return site, min(site, DECIMALS.get(currency, 2))", "return site, site", A + "test_yen_are_whole_and_dinars_have_three_places"),
    ("the site's own decimals", R, "site = int(said) if said.isdigit() else", "site = 2 if said.isdigit() else", A + "test_yen_are_whole_and_dinars_have_three_places"),
    ("cash tips are left out unless asked for", R, 't["other"] + (t["cash"] if share_cash else 0)', 't["other"] + t["cash"]', A + "test_a_split_between_card_and_cash_and_the_cash_switch"),
    ("exactly the tips, no round-up", S, '["custom_reference_2", "=", "Tip"], ', "", A + "test_a_round_up_and_a_till_expense_are_no_tips"),
    ("a cancelled journal drops out", S, '[["docstatus", "=", 1], ["custom_reference_2"', '[["custom_reference_2"', A + "test_a_cancelled_sales_tip_is_shared_until_its_journal_is_cancelled"),
    ("a journal on another date finds its sale", S, " + tip.tips_of(named, loose, days, stores, cash)[0]", "", A + "test_a_tip_journal_made_again_on_another_date_still_finds_its_sale"),
    ("a tip is its till day's", R, 'days[s["opening"]], text(s.get("on_date"))[:10]', 'text(s.get("on_date"))[:10], text(s.get("on_date"))[:10]', D + "test_a_tip_after_midnight_is_the_evenings"),
    ("the server before who rang it", R, 'text(s.get("server")) or text(s.get("rang"))', 'text(s.get("rang"))', P + "test_the_server_of_the_check_else_who_rang_it"),
    ("the first whole week after the rule", R, "days=(first_day(rule) - made.weekday()) % 7)", "days=0)", D + "test_a_rule_made_midweek_pays_no_earlier_day"),
    ("a week ends before the next sheet starts, a sheet's days are never taken twice", R, "            d = max(over) + one\n            continue\n", "            pass\n", D + "test_a_changed_first_day_counts_no_day_twice_and_loses_none"),
    ("no tip, no sheet", S, '                if within(tips.get(store, []), start, end, "day"):', "                if True:", D + "test_weeks_missed_are_made_and_a_week_with_no_tip_is_not"),
    ("an unchanged sheet is not written", S, "if not tip.changed(sheet, body) and not", "if False and not", D + "test_the_pass_twice_writes_once"),
    ("one record refused does not stop the rest", S, '                out["failed"] += 1\n                print(json.dumps({"pass_failed"', '                raise\n                print(json.dumps({"pass_failed"', D + "test_one_record_the_site_refuses_does_not_stop_the_ones_after_it"),
    ("the tips are final only for the closings they were read after", S, 'final=final if final == tip.seen(openings) else ""', "final=final", D + "test_a_closing_cancelled_while_in_draft"),
    ("not final while a day is open", S, 'closed = today > end and all(o.get("status") == "Closed" for o in mine)', "closed = today > end", D + "test_an_old_sheet_whose_day_is_still_open_goes_on_being_read"),
    ("an old complete sheet is no longer read", S, '        old = [s for s in old if not s.get("tips_complete")]\n', "", D + "test_a_complete_sheet_is_read_for_five_weeks_and_its_button_works_after"),
    ("only the last 14 days", R, "LISTED_DAYS = 14 ", "LISTED_DAYS = 40 ", P + "test_the_rule_lists_who_worked_or_took_a_tip_in_the_last_14_days"),
    ("the rule is not written over", S, '{**new, "modified": rule.get("modified")}', "{**new}", P + "test_a_manager_saving_the_rule_in_the_same_second_is_not_written_over"),
    ("a shift with no store is asked about", R, "                    wrong.append((s, NO_STORE))", "                    pass", P + "test_a_shift_with_no_store_on_one_list_two_and_none"),
    ("someone not in the pool stops nothing", R, "        if pool.get(who) != NO:  ", "        if True:  ", P + "test_the_shift_of_someone_not_in_the_pool_stops_nothing"),
    ("a running week is not sent", R, "    if not ended:\n", "    if False:\n", N + "test_1_the_week_has_not_ended"),
    ("a running shift stops it", R, "                wrong.append((s, STILL_IN))", "                pass", N + "test_4_a_shift_still_running_or_to_be_reviewed"),
    ("a shift to review stops it", R, "                wrong.append((s, REVIEW))", "                pass", N + "test_4_a_shift_still_running_or_to_be_reviewed"),
    ("no answer stops it", R, "    if answer:\n", "    if False:\n", N + "test_5_no_answer_and_no_role"),
    ("no role stops it", R, "    if placed:\n", "    if False:\n", N + "test_5_no_answer_and_no_role"),
    ("nobody with hours stops it", R, "    if ended and how == HOURS and not any(", "    if False and not any(", N + "test_6_nobody_in_the_pool_has_hours"),
    ("more given out than there is stops it", R, '    if got["not_shared"] < 0:', "    if False:", A + "test_lines_added_by_hand"),
    ("a person below nothing stops it", R, "    if below:\n", "    if False:\n", A + "test_lines_added_by_hand"),
    ("a moved amount is shown before it is sent", S, "            if stops or moved:", "            if stops:", N + "test_an_input_changed_after_the_last_work_out_holds_the_first_press_only"),
    ("what stops it is never sent", S, "            if stops or moved:", "            if moved:", N + "test_1_the_week_has_not_ended"),
    ("a press never writes over another save", S, '"checked_move": tip.SEND_MOVE, "modified": sheet.get("modified")}', '"checked_move": tip.SEND_MOVE}', N + "test_someone_saving_a_line_meanwhile_is_not_written_over"),
    ("a sent sheet is not worked out", S, '        if sheet.get("workflow_state") not in (None, "", tip.DRAFT):', "        if False:", W + "test_b_a_step_before_approved"),
    ("a sheet sent since the list was read is left alone", S, '                if sheet.get("workflow_state") != tip.DRAFT:        # sent since the list was read', "                if False:", D + "test_a_sheet_sent_while_the_pass_runs_is_left_alone"),
    ("the mark is cleared when the step is refused", S, "                    door.update(tip.SHEET, name, {\"checked_move\": None}, timeout=1.0)", "                    pass", W + "test_d_a_step_before_the_apps_own_is_not_gone_round"),
    ("the press is the retailer's", S, "        if not secrets or all(", "        if False and all(", N + "test_who_is_refused"),
    ("the library copy needs its prefix", S, "        if self.app and not prefix:", "        if False:", "test_service.ManyRetailers.test_the_library_app_needs_its_prefix"),
    ("a figure is locked once sent", J, '    "not_shared",\n    "shares",', '    "shares",', M + "test_every_figure_is_locked_once_the_sheet_is_sent"),
    ("a corrected name does not change a locked row", J, '"fetch_from": "person.full_name",\n     "fetch_if_empty": 1,', '"fetch_from": "person.full_name",', M + "test_a_person_types_only_the_lines_added_by_hand"),
    ("a duplicated rule does not copy its first day", J, '"label": "First sheet starts on",\n     "read_only": 1,\n     "no_copy": 1,', '"label": "First sheet starts on",\n     "read_only": 1,', M + "test_a_rule_duplicated_for_another_store_takes_neither_its_first_day_nor_its_people"),
    ("on duty now is nothing to put right", R, ' and not (ended or text(s.get("clock_in"))[:10] < f"{today}"):', " and False:", P + "test_on_duty_now_is_nothing_to_put_right"),
    ("no other store's hours are read", S, 'for c in chunks(sorted(rules))] + [["store", "is", "not set"]]:', 'for c in chunks(sorted(rules))] + [["store", "is", "not set"], ["store", "is", "set"]]:', P + "test_another_stores_long_week_lists_nobody_who_left_and_reads_no_other_stores_hours"),
    ("a store lists its own last 14 days", S, 'for a, b in weeks for r', 'for a, b in [(since, today)] for r', P + "test_another_stores_long_week_lists_nobody_who_left_and_reads_no_other_stores_hours"),
    ("a day open for months does not pull every date in", S, "            old = [s for s in old if not any(", "            old = [s for s in old if True or not any(", D + "test_an_old_sheet_whose_day_is_still_open_goes_on_being_read"),
    ("a press with no time left writes nothing", S, "        if t.rest() < SAVE_FROM:", "        if False:", N + "test_a_press_with_no_time_left_writes_nothing"),
    ("a long list of names is cut", S, "CHUNK_BYTES = 2000 ", "CHUNK_BYTES = 20000 ", "test_service.Addresses.test_a_long_list_of_names_is_cut_so_the_address_stays_short"),
    ("a store's own currency", S, 'currency.get(company.get(store, ""), "")', '"USD"', A + "test_each_stores_company_has_its_own_currency"),
    ("approved is marked", J, '"update_value": "Approved",', '"update_value": "",', M + "test_the_workflow_offers_the_apps_step_to_nobody_and_marks_the_end"),
    ("no report hides a line by a filter on it", J, '"shares.person",\n     "is",\n     "set"', '"shares.total",\n     "!=",\n     0', M + "test_the_button_shows_until_the_sheet_is_approved_and_the_report_goes_by_the_mark"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s83-canary-")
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
        src = open(f, encoding="utf-8").read()
        if src.count(anchor) != 1:
            return "BROKEN", f"anchor found {src.count(anchor)} times"
        open(f, "w", encoding="utf-8").write(src.replace(anchor, mutant))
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
