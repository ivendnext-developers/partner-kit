#!/usr/bin/env python3
"""S75's canaries: each test that guards a group's nearest days, the quantity past the age, oldest first, the cap, the
skipped items, the store's decisions kept, the actions and their drafts, a review made once, a proposed review left
alone, a submitted draft, a closed to-do, a sent-back review, the site's own date and the library copy's prefix, must go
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

CANARIES = [
    ("the nearest group with a figure", R, '            out[g["name"]] = int(num(max(above, key=lambda h: num(h.get("lft")))[field("days")]))',
     '            out[g["name"]] = int(num(min(above, key=lambda h: num(h.get("lft")))[field("days")]))', RU + "DaysTest.test_the_nearest_group_with_a_figure_counts"),
    ("an item counts in its own group's run", R, " or days.get(group) != d or aged <= 0:", " or aged <= 0:",
     RU + "CandidatesTest.test_only_the_quantity_past_the_groups_days_oldest_first"),
    ("only the quantity past the age", R, '            aged = round(num(r.get("range2")), ROUND)', '            aged = round(num(r.get("qty")), ROUND)',
     RU + "CandidatesTest.test_only_the_quantity_past_the_groups_days_oldest_first"),
    ("an item with an open action is skipped", R, "            if not item or item in skip or", "            if not item or",
     RU + "CandidatesTest.test_an_item_with_an_open_action_or_kept_is_skipped_and_nothing_past_the_age_is_not_listed"),
    ("at most two hundred, oldest first", R, '    return sorted(out.values(), key=lambda x: (-x["oldest_days"], x["item"]))[:MAX_LINES]',
     "    return list(out.values())", RU + "CandidatesTest.test_a_review_lists_at_most_two_hundred"),
    ("the store's decisions are kept", R, '            line.update({k: old.get(k) for k in DECIDED}, name=old.get("name"))', "            pass",
     RU + "RefreshTest.test_the_stores_decisions_are_kept_and_the_figures_brought_up_to_date"),
    ("a quantity above the stock comes down", R, '            if not num(line.get("qty")) or num(line["qty"]) > c["stock"]:',
     '            if not num(line.get("qty")):', RU + "RefreshTest.test_a_quantity_above_the_stock_now_comes_down_to_whats_aged"),
    ("only lines that need doing make actions", R, '        if ln.get("treatment") not in ACTIONABLE or num(ln.get("qty")) <= 0:',
     '        if not ln.get("treatment"):', RU + "ActionsTest.test_each_line_that_needs_doing_is_an_action_for_the_stores_reviewer"),
    ("one transfer per destination", R, '            transfers.setdefault(a["to_store"], []).append(i)', '            transfers.setdefault(str(i), []).append(i)',
     RU + "ActionsTest.test_one_transfer_per_destination_and_one_write_off_left_as_drafts"),
    ("a review's to-do is made once", S, '        if user and not door.rows(TODO, ["name"], [["reference_type", "=", doctype], ["reference_name", "=", name]], limit=1):',
     "        if user:", T + "PassTest.test_an_approved_review_gets_its_actions_todos_and_drafts_once"),
    ("a proposed review is left alone", S, '                if any(r["workflow_state"] != ags.R_DRAFT for r in mine):', "                if False:",
     T + "ReviewTest.test_a_proposed_review_is_left_as_the_store_proposed_it"),
    ("a failing store does not stop the others", S, '                except TenantError as e:\n                    print(json.dumps({"store_failed"',
     '                except KeyError as e:\n                    print(json.dumps({"store_failed"', T + "ReviewTest.test_a_store_whose_report_fails_does_not_stop_the_others"),
    ("the site's own date", S, '        return datetime.datetime.fromtimestamp(self.now(), zone)',
     "        return datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc)", T + "ReviewTest.test_the_report_runs_on_the_sites_own_date"),
    ("a step done lately is left off", S, '                  + door.rows(ags.ACTION, ["store", "item"], [["workflow_state", "=", ags.A_DONE], ["act_by", ">=", lately]]))',
     "                  )", T + "SkipTest.test_an_item_whose_step_was_done_lately_is_left_off"),
    ("drafts are made once", S, "            if any((have.get(wanted[i][\"line\"]) or {}).get(\"draft\") for i in idx):", "            if False:",
     T + "PassTest.test_an_approved_review_gets_its_actions_todos_and_drafts_once"),
    ("a submitted draft finishes its action", S, '            if a["draft"] in submitted:', "            if False:",
     T + "PassTest.test_a_submitted_draft_finishes_its_action_and_its_todo_closes"),
    ("a closed to-do finishes its action", S, "        for name in sorted(finished):\n            door.update(ags.ACTION",
     "        for name in []:\n            door.update(ags.ACTION", T + "PassTest.test_a_todo_its_owner_closed_finishes_an_action_with_no_draft_only"),
    ("a drafted action waits for its draft, not its to-do", S, '''                                                                     ["draft", "is", "not set"]])]''',
     "                                                                     ])]", T + "PassTest.test_a_todo_its_owner_closed_finishes_an_action_with_no_draft_only"),
    ("an undecided line is due from today", R, '        if not line.get("treatment"):           # not decided yet', "        if False:           # not decided yet",
     T + "ReviewTest.test_an_undecided_line_is_due_a_fortnight_from_today_never_already_past"),
    ("the store reviewed longest ago first", R, '    return sorted(stores, key=lambda s: (str(last.get(s) or ""), s))', "    return sorted(stores)",
     T + "ReviewTest.test_the_store_reviewed_longest_ago_is_reviewed_first"),
    ("a new reviewer takes the open actions", S, "            if now and now != a.get(\"action_owner\"):", "            if False:",
     T + "PassTest.test_a_new_reviewer_on_the_store_takes_its_open_actions_and_todos"),
    ("a kept item comes back after its date", S, "                          [ags.LINE, \"act_by\", \">=\", today.isoformat()]])",
     "                          [ags.LINE, \"act_by\", \">=\", \"0000\"]])", T + "KeepTest.test_a_kept_item_stays_off_until_its_date_then_comes_back"),
    ("a sent-back review gets a new to-do", S, "                if user:\n                    door.insert(TODO", "                if False:\n                    door.insert(TODO",
     T + "SentBackTest.test_a_review_sent_back_gives_its_reviewer_a_new_todo_once"),
    ("the schedule reviews at the site's hour", S, "        if not now and clock.hour != ags.REVIEW_HOUR:", "        if False:",
     T + "ReviewTest.test_the_schedule_reviews_at_two_on_the_sites_clock_and_a_run_by_hand_at_once"),
    ("one refused review never stops the pass", S, "            except TenantError as e:                     # one review the site refuses",
     "            except KeyError as e:                     # one review the site refuses", T + "PassTest.test_a_review_the_site_refuses_never_stops_the_pass"),
    ("the library copy needs its prefix", S, "        if self.app and not prefix:", "        if False:", T + "SettingsTest.test_the_library_copy_needs_its_prefix"),
    ("a transfer opens for a store-fenced user", "manifest.json", '"ignore_user_permissions": 1,\n     "in_list_view": 1',
     '"ignore_user_permissions": 0,\n     "in_list_view": 1',
     M + "ManifestTest.test_a_transfer_to_another_store_opens_for_a_store_fenced_user"),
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
