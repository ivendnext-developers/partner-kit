#!/usr/bin/env python3
"""S75's canaries: each test that guards a group's nearest days, the quantity past the age, oldest first, the cap, the
skipped items, the store's decisions kept, the actions and their drafts, a review made once, a proposed review left
alone, a submitted draft, a closed to-do, a sent-back review, the site's own date, the library copy's prefix, a store's room given once, a blank
quantity, the stock on the day, the first night after an update and a step of the retailer's own, must go
RED when that check is removed. For each mutation this copies the sample (and the kit folders it uses) to a temporary
folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must
match exactly once, and a Python mutant must compile), runs the test again, and reports RED (the test caught it) or
GREEN (a dead test). The runner is S73's: a defect here is a defect there.

    python3 samples/s75_aged_stock/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R = "service/app.py", "ags.py"
T = "test_service."
RU = "test_rules."
M = "test_manifest."
T2 = "test_suggestions."
T3 = "test_retailer_steps."

CANARIES = [
    ("the nearest group with a figure", R,
     '            out[g["name"]] = int(num(max(above, key=lambda h: num(h.get("lft")))[field("days")]))',
     '            out[g["name"]] = int(num(min(above, key=lambda h: num(h.get("lft")))[field("days")]))',
     RU + "DaysTest.test_the_nearest_group_with_a_figure_counts"),
    ("an item counts in its own group's run", R,
     " or days.get(group) != d or aged <= 0:",
     " or aged <= 0:",
     RU + "CandidatesTest.test_only_the_quantity_past_the_groups_days_oldest_first"),
    ("only the quantity past the age", R,
     '            aged = round(num(r.get("range2")), ROUND)',
     '            aged = round(num(r.get("qty")), ROUND)',
     RU + "CandidatesTest.test_only_the_quantity_past_the_groups_days_oldest_first"),
    ("an item with an open action is skipped", R,
     "            if not item or item in skip or",
     "            if not item or",
     RU + "CandidatesTest.test_an_item_with_an_open_action_or_kept_is_skipped_and_nothing_past_the_age_is_not_listed"),
    ("at most two hundred, oldest first", R,
     '    return sorted(out.values(), key=lambda x: (-x["oldest_days"], x["item"]))[:MAX_LINES]',
     "    return list(out.values())",
     RU + "CandidatesTest.test_a_review_lists_at_most_two_hundred"),
    ("the store's decisions are kept", R,
     '            line.update({k: old.get(k) for k in DECIDED}, name=old.get("name"))',
     "            pass",
     RU + "RefreshTest.test_the_stores_decisions_are_kept_and_the_figures_brought_up_to_date"),
    ("a quantity above the stock comes down", R,
     '            elif num(line.get("qty")) > c["stock"] or not (new or num(line.get("qty"))):',
     '            elif not (new or num(line.get("qty"))):',
     RU + "RefreshTest.test_a_quantity_above_the_stock_now_comes_down_to_whats_aged"),
    ("only lines that need doing make actions", R,
     '        if ln.get("treatment") not in ACTIONABLE:',
     '        if not ln.get("treatment"):',
     RU + "ActionsTest.test_each_line_that_needs_doing_is_an_action_for_the_stores_reviewer"),
    ("one transfer per destination", R,
     '            transfers.setdefault(a["to_store"], []).append(i)',
     "            transfers.setdefault(str(i), []).append(i)",
     RU + "ActionsTest.test_one_transfer_per_destination_and_one_write_off_left_as_drafts"),
    ("a review's to-do is made once", S,
     '        if user and not door.rows(TODO, ["name"], [["reference_type", "=", doctype], ["reference_name", "=", name]], limit=1):',
     "        if user:",
     T + "PassTest.test_an_approved_review_gets_its_actions_todos_and_drafts_once"),
    ("a proposed review is left alone", S,
     '                if any(r["workflow_state"] != ags.R_DRAFT for r in own):',
     "                if False:",
     T + "ReviewTest.test_a_proposed_review_is_left_as_the_store_proposed_it"),
    ("a failing store does not stop the others", S,
     '                    return doc, ags.refresh(doc.get("lines") or [], fresh, today, new, first), first\n                except TenantError as e:',
     '                    return doc, ags.refresh(doc.get("lines") or [], fresh, today, new, first), first\n                except KeyError as e:',
     T + "ReviewTest.test_a_store_whose_report_fails_does_not_stop_the_others"),
    ("the site's own date", S,
     "        return datetime.datetime.fromtimestamp(self.now(), zone)",
     "        return datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc)",
     T + "ReviewTest.test_the_report_runs_on_the_sites_own_date"),
    ("a step done lately is left off", S,
     '        for done in [["workflow_state", "=", ags.A_DONE]] + (',
     "        for done in [] + (",
     T + "SkipTest.test_an_item_whose_step_was_done_lately_is_left_off"),
    ("drafts are made once", S,
     '            if any((have.get(wanted[i]["line"]) or {}).get("draft") for i in idx):',
     "            if False:",
     T + "PassTest.test_a_retry_after_the_draft_was_submitted_makes_no_second_one"),
    ("a submitted draft finishes its action", S,
     '                   for a in acts if (a["draft"], a.get("store"), a.get("item")) in sent)',
     "                   for a in acts if False)",
     T + "PassTest.test_a_submitted_draft_finishes_its_action_and_its_todo_closes"),
    ("a closed to-do finishes its action", S,
     " for name in sorted(finished))",
     " for name in [])",
     T + "PassTest.test_a_todo_its_owner_closed_finishes_an_action_with_no_draft_only"),
    ("a drafted action waits for its draft, not its to-do", S,
     'self.unfinished(new) + [["draft", "is", "not set"]])}',
     "self.unfinished(new))}",
     T + "PassTest.test_a_todo_its_owner_closed_finishes_an_action_with_no_draft_only"),
    ("an undecided line is due from today", R,
     '        if not line.get("treatment"):           # not decided yet',
     "        if False:           # not decided yet",
     T + "ReviewTest.test_an_undecided_line_is_due_a_fortnight_from_today_never_already_past"),
    ("the store reviewed longest ago first", R,
     '    return sorted(stores, key=lambda s: (str(last.get(s) or ""), s))',
     "    return sorted(stores)",
     T + "ReviewTest.test_the_store_reviewed_longest_ago_is_reviewed_first"),
    ("a new reviewer takes the open actions", S,
     '            if now and now != a.get("action_owner") and ',
     "            if False and ",
     T + "PassTest.test_a_new_reviewer_on_the_store_takes_its_open_actions_and_todos"),
    ("a kept item comes back after its date", S,
     '[ags.LINE, "act_by", ">=", today.isoformat()]])]',
     '[ags.LINE, "act_by", ">=", "0000"]])]',
     T + "KeepTest.test_a_kept_item_stays_off_until_its_date_then_comes_back"),
    ("a sent-back review gets a new to-do", S,
     "                if user:\n                    door.insert(TODO",
     "                if False:\n                    door.insert(TODO",
     T + "SentBackTest.test_a_review_sent_back_gives_its_reviewer_a_new_todo_once"),
    ("the schedule reviews at the site's hour", S,
     "        if not now and clock.hour != ags.REVIEW_HOUR:",
     "        if False:",
     T + "ReviewTest.test_the_schedule_reviews_at_two_on_the_sites_clock_and_a_run_by_hand_at_once"),
    ("one refused review never stops the pass", S,
     "            except TenantError as e:                     # one review the site refuses",
     "            except KeyError as e:                     # one review the site refuses",
     T + "PassTest.test_a_review_the_site_refuses_never_stops_the_pass"),
    ("the library copy needs its prefix", S,
     "        if self.app and not prefix:",
     "        if False:",
     T + "SettingsTest.test_the_library_copy_needs_its_prefix"),
    ("a transfer opens for a store-fenced user", "manifest.json",
     '"ignore_user_permissions": 1,\n     "in_list_view": 1',
     '"ignore_user_permissions": 0,\n     "in_list_view": 1',
     M + "ManifestTest.test_a_transfer_to_another_store_opens_for_a_store_fenced_user"),
    ("one store's room is given once", R,
     "                left[key] -= can\n",
     "",
     RU + "ShareTest.test_one_stores_room_is_given_once_the_oldest_stock_first_then_the_next_best_then_none"),
    ("the oldest stock first", R,
     'key=lambda w: (-num(w[2].get("oldest_days")), w[0], w[2]["item"])',
     'key=lambda w: (w[0], w[2]["item"])',
     RU + "ShareTest.test_one_stores_room_is_given_once_the_oldest_stock_first_then_the_next_best_then_none"),
    ("never its own store, nor another company's", R,
     "            if to == store or company_of[to] != company or ",
     "            if ",
     RU + "ShareTest.test_never_its_own_store_nor_one_of_another_company_nor_a_warehouse_that_is_no_store"),
    ("only a store that rings sales", R,
     "            if units > 0 and store in company_of:",
     "            company_of.setdefault(store, 'Co')\n            if units > 0:",
     RU + "ShareTest.test_never_its_own_store_nor_one_of_another_company_nor_a_warehouse_that_is_no_store"),
    ("the store's maximum", R,
     "min(-units, most[key]) if most.get(key) else -units",
     "-units",
     RU + "ShareTest.test_the_stores_maximum_and_what_is_promised_come_off_its_room"),
    ("what is promised comes off the room", R,
     " - taken.get(key, 0)",
     "",
     RU + "ShareTest.test_the_stores_maximum_and_what_is_promised_come_off_its_room"),
    ("a blank quantity is what the store could take", R,
     'num(line.get("could_send")) if to and to == suggested else 0',
     "0",
     RU + "BlankTest.test_a_blank_quantity_is_what_the_suggested_store_could_take_else_all_of_the_old_stock"),
    ("a draft for no more than is there", R,
     "            if now < qty:",
     "            if False:",
     RU + "BlankTest.test_a_draft_is_for_no_more_than_is_there_and_with_none_left_there_is_no_action"),
    ("none left, no action", R,
     "            if now <= 0:",
     "            if False:",
     T2 + "SoldMeanwhileTest.test_with_none_left_there_is_no_action_and_the_line_says_so"),
    ("the first night clears what the app wrote, once", R,
     "            if new and first and (by_app or",
     "            if new and (by_app or",
     RU + "FirstNightTest.test_a_line_not_decided_and_a_transfer_of_all_the_old_stock_lose_their_quantity_once"),
    ("a marked transfer keeps its figure", R,
     "                line.update({k: old.get(k) if keeps else None for k in SUGGESTED})",
     "                pass",
     T2 + "TwoNightsTest.test_a_line_marked_transfer_keeps_its_store_and_figure_and_no_other_store_is_offered_that_room"),
    ("a marked transfer holds its room", S,
     "            if to:                                   # marked",
     "            if False:                                   # marked",
     T2 + "TwoNightsTest.test_a_line_marked_transfer_keeps_its_store_and_figure_and_no_other_store_is_offered_that_room"),
    ("an open transfer holds its room", S,
     '            if a.get("treatment") == ags.TRANSFER and a.get("to_store"):',
     "            if False:",
     T2 + "TwoNightsTest.test_room_is_held_by_a_proposed_review_an_approved_one_and_an_open_transfer"),
    ("sales alone are counted", S,
     ' ["voucher_type", "in", ags.SALES],',
     "",
     T2 + "ShareTest.test_three_stores_are_offered_one_stores_room_once"),
    ("the blanks are written in before head office reads", S,
     '                    self.fill(door, r["name"])\n',
     "",
     T2 + "ShareTest.test_a_blank_quantity_sends_what_the_store_could_take_and_head_office_reads_it_first"),
    ("a read refused leaves the review its lines", S,
     "            except TenantError as e:                 # the review is worth",
     "            except KeyError as e:                 # the review is worth",
     T2 + "ShareTest.test_a_read_the_site_refuses_leaves_the_review_without_a_suggestion"),
    ("no answer is no refusal", S,
     "                if e.code is None or e.code >= 500:",
     "                if False:",
     T2 + "SoldMeanwhileTest.test_a_pass_that_got_no_answer_makes_no_second_draft"),
    ("a draft made without an answer is found", S,
     ", limit=1) if have else [])",
     ", limit=1) if False else [])",
     T2 + "SoldMeanwhileTest.test_a_pass_that_got_no_answer_makes_no_second_draft"),
    ("the submitted entry holds the action's item", S,
     '(a["draft"], a.get("store"), a.get("item")) in sent)',
     'a["draft"] in {x[0] for x in sent})',
     T2 + "SoldMeanwhileTest.test_a_strangers_entry_with_a_deleted_drafts_number_finishes_nothing"),
    ("a site not updated is told by its refusal", S,
     "            if e.code != 417:\n                raise\n        return False",
     "            raise\n        return False",
     T + "ReviewTest.test_a_store_with_aged_stock_gets_one_review_and_its_reviewer_a_todo"),
    ("a review at the retailer's own step is open", R,
     'in (R_DRAFT, R_PROPOSED, R_SENT_BACK) or not (approved(r) or num(r.get("actions_made")))',
     "in (R_DRAFT, R_PROPOSED, R_SENT_BACK)",
     T3 + "ReviewStepsTest.test_a_review_waiting_at_the_added_step_over_two_nights_is_left_there_and_none_is_made_beside_it"),
    ("one moved on after Approved is approved", R,
     "    return state == R_APPROVED or (",
     "    return state == R_APPROVED or False and (",
     T3 + "ReviewStepsTest.test_a_review_moved_on_at_once_after_approved_still_gets_its_actions_and_then_stays_finished"),
    ("one brought back is open again", S,
     '                self.moved(door, ags.REVIEW, r["name"], {"actions_made": 0})',
     "                pass",
     T3 + "ReviewStepsTest.test_a_review_brought_back_after_it_was_filed_is_open_again_and_makes_nothing_twice"),
    ("a refused step never stops the pass", S,
     "            if e.code not in REFUSED:\n                raise\n            return 0",
     "            raise",
     T3 + "ActionStepsTest.test_the_app_never_goes_round_the_added_step_and_the_pass_goes_on"),
    ("a step at the retailer's own state is open", S,
     '[["workflow_state", "not in", [ags.A_DONE, ags.A_CANCELLED]], ["finished_as", "is", "not set"]] if new',
     '[["workflow_state", "=", ags.A_OPEN]] if new',
     T3 + "ActionStepsTest.test_a_step_waiting_at_the_added_state_keeps_its_item_off_the_review_and_its_todo_open"),
    ("a done step moved on stays done", S,
     ', ["finished_as", "is", "not set"]] if new',
     "] if new",
     T3 + "ActionStepsTest.test_a_done_step_moved_on_stays_done"),
    ("the reviews share the run's time", S,
     "            left = (end - time.monotonic()) / (len(due) - i) ",
     "            left = (end - time.monotonic()) ",
     T2 + "ManyTest.test_the_review_shares_its_time_between_those_whose_hour_it_is"),
    ("names go in short batches", S,
     " or size > room:",
     ":",
     T2 + "AddressTest.test_every_address_stays_under_the_sites_limit"),
    ("a step with a draft is done by submitting it", "manifest.json",
     '"condition": "not doc.draft"',
     '"condition": "True"',
     M + "ManifestTest.test_a_step_with_a_draft_is_done_by_submitting_it_and_the_apps_own_done_is_offered_to_no_one"),
    ("the app's own Done is offered to no one", "manifest.json",
     "\"condition\": \"doc.checked_move == 'Done'\"",
     '"condition": "True"',
     M + "ManifestTest.test_a_step_with_a_draft_is_done_by_submitting_it_and_the_apps_own_done_is_offered_to_no_one"),
    ("a cancelled step lets go of its draft", S,
     '        out["dropped"] = self.dropped(door)',
     '        out["dropped"] = 0',
     T2 + "SoldMeanwhileTest.test_a_cancelled_step_lets_go_of_its_draft_and_says_what_to_do_with_it"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s75-canary-")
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
