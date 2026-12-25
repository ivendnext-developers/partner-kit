#!/usr/bin/env python3
"""S88's canaries: each check that guards a quantity, a second draft, a name or a refusal must go RED when that check is removed. For each
mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it must
pass, else BROKEN), applies ONE change (the anchor must match exactly once, and a Python mutant must compile), runs the test again, and reports
RED (the test caught it) or GREEN (a dead test). The runner is S83's: a defect here is a defect there.

    python3 samples/s88_returned_goods/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, J = "service/app.py", "rgc.py", "manifest.json"
C, N, L, D, W, F, V, P = ("test_service." + c for c in ("Count.", "Names.", "Late.", "Sending.", "RetailersSteps.", "Refusals.", "Release27.", "Pass."))
M = "test_manifest.ManifestTest."

CANARIES = [
    ("what waits on a draft is taken off", R, "return {k: max(num(held.get(k, 0) - waiting.get(k, 0)), 0.0)", "return {k: max(num(held.get(k, 0)), 0.0)", C + "test_holds_three_one_drafted_shows_two"),
    ("a decided row with no draft yet is taken off too", S, ' + [(rgc.key(r), rgc.num(r.get("qty"))) for r in at["sent"] if not r.get("result")]:', ":", D + "test_a_draft_not_made_yet_still_waits_to_leave"),
    ("only draft entries wait", S, '["docstatus", "=", 0], [line, "s_warehouse"', '["docstatus", "<", 3], [line, "s_warehouse"', C + "test_submitted_two_then_canceled_three_then_amended_two"),
    ("only entries that name a sheet", S, '[[rgc.LINK, "is", "set"], ["docstatus", "=", 0],', '[["docstatus", "=", 0],', C + "test_a_draft_duplicated_names_no_sheet_and_changes_nothing"),
    ("a deleted draft's piece comes back with its return", S, "                rows.append(r)\n", "                pass\n", C + "test_the_draft_deleted_shows_three_and_the_piece_keeps_its_return"),
    ("a canceled entry's piece comes back", S, "back = [r for r in self.canceled(", "back = [] and [r for r in self.canceled(", C + "test_submitted_two_then_canceled_three_then_amended_two"),
    ("untouched rows go first", R, "key=lambda r: (touched(r), oldest_first(r))", "key=lambda r: oldest_first(r)", C + "test_one_with_a_finding_stays_when_one_is_moved_by_hand"),
    ("the newest are listed", R, "rest.sort(key=oldest_first, reverse=True)", "rest.sort(key=oldest_first)", C + "test_two_hundred_untouched_rows_the_newest_and_every_touched_one"),
    ("a store a till sells from is no returns store", S, "p.get(STORE_FIELD) and p[STORE_FIELD] not in sells", "p.get(STORE_FIELD)", C + "test_a_store_a_till_sells_from_is_never_listed"),
    ("the night is two on the site's clock", S, "NIGHT = 2 ", "NIGHT = 1 ", C + "test_the_night_is_after_two_on_the_sites_clock"),
    ("an item return's reason counts from 0", S, 'int(rgc.num(x.get("idx"))) - 1 if item_return', 'int(rgc.num(x.get("idx"))) if item_return', N + "test_two_items_without_a_receipt_each_with_its_own_reason"),
    ("newest return first", S, 'x["sale"], x["name"]), reverse=True)', 'x["sale"], x["name"]))', N + "test_two_returns_of_one_item_newest_first_until_the_count"),
    ("a set's part is where its set's line went", S, '[["warehouse", "=", store]], parent="POS Invoice")}', 'parent="POS Invoice")}', N + "test_a_set_that_went_back_on_the_shelf_names_nothing_here"),
    ("not named before its stock has posted", S, ' if s.get("consolidated_invoice") or s.get("custom_consolidated_credit_note")}', "}", N + "test_never_named"),
    ("not named when it was never handed over", S, 'x.get("pos_invoice_item") not in never', "True", N + "test_never_named"),
    ("what was sent on is taken off its return", S, 'r.get("result") != rgc.NOT_MOVED and r["name"] not in back] +', "False] +", N + "test_a_return_sent_on_is_not_named_twice"),
    ("empties are one row", R, 'EMPTIES if (items.get(k[0]) or {}).get("container") else', '"" if (items.get(k[0]) or {}).get("container") else', N + "test_forty_empties_are_one_row_from_27_1_0"),
    ("a rounded weight makes no second row", R, "if out and want < CRUMB * len(out):", "if False:", N + "test_a_weighed_item_and_what_the_site_rounded_as_it_posted"),
    ("no time is no refusal: the pieces are listed", S, "            if e.said_no:\n                raise\n            return None", "            raise", L + "test_a_press_lists_and_the_pass_names"),
    ("the pass names what a press had no time for", S, '(s["name"] in looking or ', "(", L + "test_a_press_lists_and_the_pass_names"),
    ("a sheet sent on is not sent again", S, '            return ALREADY, "info"\n        store, name', "            pass\n        store, name", D + "test_a_second_press_drafts_nothing"),
    ("where it was going is forgotten", R, 'TYPED = {"finding", "note"}', 'TYPED = {"finding", "note", "goes_to"}', D + "test_a_piece_that_comes_back_forgets_where_it_was_going"),
    ("what was typed goes to the next sheet", S, 'else [rgc.carried(r) for r in last.get("pieces")', 'else [{} for r in [] and last.get("pieces")', D + "test_what_was_typed_on_a_row_nobody_decided_is_on_the_next_sheet"),
    ("no new sheet while a draft is on its way", S, " - busy)]", ")]", D + "test_a_like_piece_and_its_note_stay_while_a_draft_is_late"),
    ("nor from the press", S, "            if waits:                       # no new", "            if False:                       # no new", D + "test_a_like_piece_and_its_note_stay_while_a_draft_is_late"),
    ("a late return is not another way's", R, '(text(r.get("till_line")), r.get("return_no")) == (f["till_line"], f["return_no"])', 'text(r.get("till_line")) == f["till_line"]', L + "test_a_late_return_does_not_join_goods_that_came_another_way"),
    ("a promise is no return", R, '            r["return_no"] = None ', '            pass ', L + "test_sent_on_before_its_return_was_found"),
    ("expired and recalled lots are asked for", S, '"for_stock_levels": 1', '"for_stock_levels": 0', "test_service.Wire.test_the_lot_read_asks_for_expired_and_recalled_lots_too"),
    ("a piece comes back once", S, "            if not any(rgc.key(x) == rgc.key(r)", "            if True or not any(rgc.key(x) == rgc.key(r)", C + "test_a_piece_back_once_however_often_the_note_on_the_old_sheet_fails"),
    ("a person's own entry is not the app's", S, ', ["owner", "like", "%@integration.%"]]', "]", D + "test_an_entry_a_person_added_to_the_sheet_is_not_the_apps"),
    ("a write is never sent twice", S, 'if kept and method == "GET" and', "if kept and", "test_service.Connection.test_a_write_is_never_sent_twice"),
    ("the connection is kept", S, "self._idle.append(conn)", "conn.close()", "test_service.Connection.test_reads_one_after_another_take_one_connection"),
    ("each write carries what was read", S, '{"checked_move": rgc.MOVE, "modified": sheet.get("modified")}', '{"checked_move": rgc.MOVE}', D + "test_a_save_while_the_press_works_wins"),
    ("a draft is looked for before it is made", S, "made = have.get(to) or door.insert(", "made = door.insert(", D + "test_an_answer_lost_while_a_draft_is_made"),
    ("the pass waits ten minutes", S, "LEFT_S = 600 ", "LEFT_S = 0 ", D + "test_the_pass_leaves_a_press_that_is_still_at_work"),
    ("no answer is no refusal", S, "NO_ANSWER = (None, 429,", "NO_ANSWER = (429,", D + "test_an_answer_lost_while_a_draft_is_made"),
    ("the mark is cleared when the step is refused", S, 'door.update(rgc.SHEET, name, {"checked_move": None}, timeout=1.0)', "pass", W + "test_through_the_step_and_to_the_end"),
    ("a waiting sheet is left alone", S, 'if s["store"] not in tills["sells"] and s.get("workflow_state") in (None, "", rgc.OPEN) and', 'if s["store"] not in tills["sells"] and', W + "test_through_the_step_and_to_the_end"),
    ("no refresh at a step of the retailer's", S, '            return AT_A_STEP.format(rgc.state_words(sheet)), "warning"\n', "            pass\n", W + "test_through_the_step_and_to_the_end"),
    ("a finding is asked for", R, 'if o != SHELF and not text(r.get("finding")):', "if False:", F + "test_no_finding"),
    ("another company's store is refused", R, ' or w.get("company") != store["company"]', "", F + "test_a_store_that_cannot_take_it"),
    ("not to itself", R, 'if to == store["name"] or not w', "if not w", F + "test_a_store_that_cannot_take_it"),
    ("an expired lot is stopped", R, ' and not num(w.get("is_rejected_warehouse")) and not expired_may_move:', " and False:", F + "test_an_expired_lot"),
    ("unless the store takes rejected goods", R, ' and not num(w.get("is_rejected_warehouse"))', "", F + "test_an_expired_lot"),
    ("or the site lets it go", R, " and not expired_may_move:", ":", F + "test_an_expired_lot"),
    ("a recalled lot is stopped", R, '.get("is") == "recalled":', '.get("is") == "never":', F + "test_a_recalled_lot_not_even_written_off"),
    ("more than there is is stopped", R, "        if n > has:\n", "        if False:\n", F + "test_more_than_there_is"),
    ("the sheet says which returns come", R, "    if cashier_picks:\n", "    if False:\n", V + "test_the_sheet_says_which_returns_come"),
    ("a deleted draft's number on another entry is not the app's", S, " if e.get(rgc.LINK) == of[e[\"name\"]]]", "]", C + "test_a_deleted_drafts_number_on_somebody_elses_entry_is_not_the_apps"),
    ("one store refused does not stop the others", S, '                out["failed"] += 1                              # one', "                raise                              # one", P + "test_one_store_the_site_refuses_does_not_stop_the_others"),
    ("the app may not submit", J, '    "read",\n    "create"\n', '    "read",\n    "create",\n    "submit"\n', M + "test_the_apps_user_makes_a_stock_entry_and_never_changes_or_submits_one"),
    ("the findings hide no piece", J, '"set"\n    ],\n    [\n     "pieces.item",\n     "is",\n     "set"', '"set"\n    ],\n    [\n     "pieces.outcome",\n     "is",\n     "set"', M + "test_no_report_hides_a_piece_or_the_exported_file_has_it_in_place_of_one_on_the_screen"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s88-canary-")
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
