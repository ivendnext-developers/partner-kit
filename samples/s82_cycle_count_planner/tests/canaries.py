#!/usr/bin/env python3
"""S82's canaries: each check that guards what a store is asked, what goes to its Handheld, what is deleted and what the
results say must go RED when that check is removed. For each mutation this copies the sample (and the kit folders it uses)
to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the
anchor must match exactly once, and a Python mutant must compile), runs the test again, and reports RED (the test caught
it) or GREEN (a dead test). The runner is S75's: a defect here is a defect there.

    python3 samples/s82_cycle_count_planner/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, J = "service/app.py", "ccp.py", "manifest.json"
N, T, C, X, W = ("test_service." + c for c in ("NightTest.", "SendTest.", "ClearTest.", "ResultsTest.", "RetailersStepTest."))
RU, M = "test_rules.RulesTest.", "test_manifest.ManifestTest."

CANARIES = [
    ("the rate is written out as nothing", R, '"valuation_rate": 0}', '"valuation_rate": None}',
     RU + "test_a_request_line_differs_from_the_balance_and_has_a_rate_of_nothing_written_out"),
    ("the quantity differs from a balance of one", R, '"qty": 2 if num(i.get("qty")) == 1 else 1', '"qty": 1',
     RU + "test_a_request_line_differs_from_the_balance_and_has_a_rate_of_nothing_written_out"),
    ("a tracked item is never sent", R, '    if num(item.get("has_serial_no")) or num(item.get("has_batch_no")):', "    if False:",
     T + "test_what_cannot_be_counted_is_not_sent_and_says_why"),
    ("a customer's item is never sent", R, '    if num(item.get("is_customer_provided_item")):', "    if False:",
     N + "test_what_a_list_leaves_out"),
    ("negative stock takes at most half", R, "low[:(many + 1) // 2]", "low[:many]",
     RU + "test_negative_stock_first_at_most_half_the_longest_since_asked_first"),
    ("negative stock, the longest since asked first", R, "key=lambda r: (last.get(r[\"item\"]) or datetime.date.min, num", "key=lambda r: (num",
     RU + "test_negative_stock_first_at_most_half_the_longest_since_asked_first"),
    ("an item asked lately rests", R, "< REST_DAYS)]", "< 0)]", RU + "test_the_most_value_left_the_longest"),
    ("value by weeks", R, "        return num(r.get(\"value\")) * (", "        return num(r.get(\"value\")) + 0 * (", RU + "test_the_most_value_left_the_longest"),
    ("the week starts on the site's day", R, "(today.weekday() - first) % 7", "today.weekday() % 7", RU + "test_the_week_starts_on_the_sites_first_day"),
    ("two on the site's clock", S, "        if not now and clock.hour not in (ccp.LISTS_HOUR, ccp.LISTS_HOUR + 1):", "        if False:", N + "test_it_works_at_two_on_the_sites_clock"),
    ("only stores that name a counter", S, '            if w.get("counter"):', "            if True:", N + "test_a_store_that_names_no_counter_gets_none"),
    ("a disabled store gets none", S, ' if not s["disabled"]}', "}", N + "test_a_disabled_store_gets_none"),
    ("one weekly list a week", S, "                if not mine and store in sent:", "                if False:", N + "test_forty_stores_in_one_run"),
    ("a list at a step the retailer added is left alone", S, 'if r["workflow_state"] == ccp.PROPOSED and (', "if (",
     W + "test_a_state_before_released_keeps_the_list_waiting_and_makes_no_second_one"),
    ("an unreleased list keeps the week it was made for", S, " or week) < week]", " or week) <= week]", N + "test_an_unreleased_list_is_made_afresh_the_next_week_only"),
    ("an item not sent was not asked", S, '            if not str(r.get("result") or "").startswith(ccp.NOT_SENT):\n                last', "            if True:\n                last",
     N + "test_an_item_not_sent_was_not_asked"),
    ("the store's own counts count", S, '            last[r["item"]] = ccp.latest(last.get(r["item"]), ccp.day(r["counted_on"]))', "            pass",
     N + "test_an_item_the_store_counted_itself_rests_too"),
    ("the stock is read page after page", S, "                if len(page) < PAGE or (enough and len(out) >= enough):", "                if True:",
     N + "test_the_stock_is_read_a_page_at_a_time_until_there_is_enough"),
    ("the reads stop once there is enough", S, " or (enough and len(out) >= enough):", ":",
     N + "test_the_stock_is_read_a_page_at_a_time_until_there_is_enough"),
    ("sent by the mark, never by a state", S, '[["released", "is", "set"], ["sent_on", "is", "not set"]]', '[["workflow_state", "=", ccp.RELEASED], ["sent_on", "is", "not set"]]',
     W + "test_a_list_moved_on_before_the_pass_is_sent_all_the_same"),
    ("nothing is sent before the release", S, '[["released", "is", "set"], ["sent_on", "is", "not set"]]', '[["sent_on", "is", "not set"]]',
     T + "test_a_list_of_chosen_items_an_item_twice_is_sent_once"),
    ("an item twice is sent once", S, 'codes = list(dict.fromkeys(ln["item"] for ln in lines))', 'codes = [ln["item"] for ln in lines]',
     T + "test_a_list_of_chosen_items_an_item_twice_is_sent_once"),
    ("a lost answer never makes two", S, "        if made:\n", "        if False:\n", T + "test_a_lost_answer_never_makes_two_requests"),
    ("one to-do a person", S, "            if user not in have:\n", "            if True:\n", T + "test_a_lost_answer_never_asks_a_person_twice"),
    ("a slow site is no Problem", S, '                    if not (e.code and 400 <= e.code < 500 and e.code not in (401, 408, 429)) or e.kind in BUSY:', "                    if False:",
     T + "test_a_slow_site_is_no_problem"),
    ("the site's own words", S, "                    problem = e.words or f", "                    problem = f", T + "test_the_sites_refusal_is_shown_in_its_own_words_and_mends_itself"),
    ("a Problem is said once", S, '                    if problem != (r.get("problem") or ""):', "                    if True:", T + "test_none_left_says_so_and_is_sent_once_mended"),
    ("seven days", S, "                if clock >= due or replaced:", "                if replaced:", C + "test_a_request_goes_after_seven_days"),
    ("the next weekly list takes its place", S, "                if clock >= due or replaced:", "                if clock >= due:",
     C + "test_the_next_weekly_list_takes_its_place_a_list_made_by_hand_stays"),
    ("a list made by hand stays its week", S, '            replaced = ccp.num(of.get("weekly")) and ', "            replaced = ",
     C + "test_the_next_weekly_list_takes_its_place_a_list_made_by_hand_stays"),
    ("a to-do its counter closed stays closed", S, '["status", "!=", "Cancelled"]]), requests)', '["status", "=", "Open"]]), requests)',
     C + "test_a_to_do_its_counter_closed_stays_closed"),
    ("a name taken off the store", S, '                    if t["status"] == "Open" and t["allocated_to"] not in now:', "                    if False:",
     C + "test_the_to_dos_follow_counts_go_to"),
    ("counts by their own date", S, '["posting_date", "between", dates],\n', "\n", X + "test_counts_go_by_their_own_date"),
    ("this store's counts", S, '[ROW, "warehouse", "=", r["store"]], ', "", X + "test_two_counts_of_an_item_add_up_and_another_stores_count_is_not_ours"),
    ("No difference posted only once cleared", S, 'r["name"] not in still)', "True)", X + "test_a_difference_shows_its_units_and_the_rest_once_the_request_is_cleared"),
    ("an item not sent keeps its reason", R, '        if not str(ln.get("result") or "").startswith(NOT_SENT):', "        if True:",
     X + "test_an_item_not_sent_keeps_its_reason"),
    ("a night with nothing new writes nothing", S, "                        return 0\n                    door.update", "                        pass\n                    door.update",
     X + "test_a_night_with_nothing_new_writes_nothing"),
    ("the hour after mends a failed store", S, "not in (ccp.LISTS_HOUR, ccp.LISTS_HOUR + 1):", "!= ccp.LISTS_HOUR:",
     N + "test_the_hour_after_mends_what_failed_and_makes_nothing_twice"),
    ("only submitted counts are results", S, '[["docstatus", "=", 1], ["purpose", "=", REQUEST], ["posting_date", "between", dates],', '[["purpose", "=", REQUEST], ["posting_date", "between", dates],',
     X + "test_a_draft_is_never_read_as_a_count"),
    ("only submitted counts are a last counted day", S, '[["docstatus", "=", 1], ["purpose", "=", REQUEST], ["posting_date", ">=", since],', '[["purpose", "=", REQUEST], ["posting_date", ">=", since],',
     X + "test_a_draft_is_never_read_as_a_count"),
    ("a count put right is no difference", R, '            if abs(moved.get(ln["item"], 0.0)) > 1e-9:', '            if ln["item"] in moved:',
     X + "test_a_count_the_next_one_puts_right_is_no_difference"),
    ("an equal share a retailer", S, "max(0.0, end - now) / (len(sites) - i)", "max(0.0, end - now)", "test_service.ManyRetailersTest.test_each_retailer_gets_an_equal_share_of_what_is_left"),
    ("a store waits for the next run", S, '                    return "later"             # the next hour', '                    pass             # the next hour',
     "test_service.ManyRetailersTest.test_nothing_new_is_started_once_the_share_is_used"),
    ("a request waits for the next pass", S, "                break                                # the next pass", "                pass                                # the next pass",
     "test_service.ManyRetailersTest.test_nothing_new_is_started_once_the_share_is_used"),
    ("the library copy needs its prefix", S, "        if self.app and not prefix:", "        if False:", "test_service.SettingsTest.test_the_library_copy_needs_its_prefix"),
    ("a read's address stays short", S, "NAMES_BYTES = 2000 ", "NAMES_BYTES = 9000 ", "test_service.SettingsTest.test_a_reads_address_stays_short"),
    ("a copied list is not already sent", J, '"label": "Sent on",\n     "read_only": 1,\n     "no_copy": 1,', '"label": "Sent on",\n     "read_only": 1,',
     M + "test_a_copied_list_carries_only_its_store_and_its_items"),
    ("the workflow writes the mark", J, '"update_field": "released",\n     "update_value": "Released",', '"update_field": "released",',
     M + "test_the_workflow_writes_the_mark_and_a_person_takes_the_one_step"),
    ("the app's user never submits", J, '"create",\n    "write",\n    "delete"\n', '"create",\n    "write",\n    "delete",\n    "submit"\n',
     M + "test_the_apps_user_never_submits_and_reads_no_customer_sale_or_supplier"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s82-canary-")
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
