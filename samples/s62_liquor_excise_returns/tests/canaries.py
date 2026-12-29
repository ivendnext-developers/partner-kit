#!/usr/bin/env python3
"""S62's canaries: each test that guards a retailer's secret or key, the ledger rows read (the store's own, not cancelled,
inside the period), each movement's line, the balance from the last ledger row, the count difference, the litres and
strength, the unit, the rounding, a return never written over, the press's time, or the service's words must go RED when
that check is removed. For each mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs
the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly
once, and the mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The
runner is S16's, by way of S44's and S61's.

    python3 samples/s62_liquor_excise_returns/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import json
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F, Q, P = "test_service.FileTest.", "test_service.ClosingTest.", "test_service.PeriodTest."
T, M, R, S, C = "test_service.ServiceTest.", "test_many_shops.ManyShops.", "test_rules.", "service/app.py", "exr.py"
J, MT = "manifest.json", "test_manifest.ManifestTest."
W = "test_retailer_steps.Steps."
S1 = T + "test_s1_work_out_writes_twelve_lines_per_class_from_the_stores_ledger"

CANARIES = [
    ("a class that did not come is a right lost, never no class", S, "if gone := asked.left_out(got, fields):", "if gone := []:", T + "test_s8a_a_list_without_a_field_that_was_asked_for_is_a_right_lost"),
    ("no figures while the lock is off", S,
     '        if not lock or not lock[0].get("enabled") or lock[0].get("mode") != "refuse":', "        if False:",
     T + "test_s5b_no_figures_while_the_lock_is_off"),
    ("a transfer is Transferred", C, "            return TRANSFERRED_IN if inward else TRANSFERRED_OUT",
     "            return OTHER_IN if inward else OTHER_OUT", R + "Kinds.test_each_voucher_type_and_purpose_has_its_line"),
    ("a Material Receipt is Received", C, '        if purpose == "Material Receipt" and inward:', "        if False:",
     R + "Kinds.test_each_voucher_type_and_purpose_has_its_line"),
    ("a sale coming back is Returned by customers", C, "        return RETURNED_IN if inward else SOLD",
     "        return RECEIVED if inward else SOLD", R + "Kinds.test_each_voucher_type_and_purpose_has_its_line"),
    ("a year at most", C, "    if (b - a).days >= MOST_DAYS:", "    if False:", R + "Period.test_bounds_and_refusals"),
    ("a balance never from a cancelled row", S, '        base = [["warehouse", "=", store], ["is_cancelled", "=", 0]]\n        ends',
     '        base = [["warehouse", "=", store]]\n        ends', T + "test_s5c_a_cancelled_row_before_the_period_stays_out_and_a_row_at_its_first_second_is_in_it"),
    ("a balance strictly before its moment", S, '                              base + [["posting_datetime", "<", before]]',
     '                              base + [["posting_datetime", "<=", before]]', S1),
    ("one return a press", C, '    if len(ctx["records"]) != 1:', "    if False:", R + "Press.test_return_of_takes_one_return"),
    ("only a return is pressed", C, ' or rec.get("doctype") != RETURN', "", R + "Press.test_return_of_takes_one_return"),
    ("a return without its store is refused", S, '        if not r.get("store") or not r.get("company"):', "        if False:",
     T + "test_s5_only_a_draft_with_a_store_a_period_and_a_unit_is_worked_out"),
    ("a return without a unit is refused", S, '        if r.get("unit") not in exr.UNITS:\n            return _warning(BAD_UNIT)',
     '        if False:\n            return _warning(BAD_UNIT)', T + "test_s5_only_a_draft_with_a_store_a_period_and_a_unit_is_worked_out"),
    ("a stale write is said in words", S, "            if e.kind == STALE:", "            if False:",
     T + "test_s6_a_return_saved_meanwhile_is_never_written_over"),
    ("the period is set once", J, '"label": "From",\n     "reqd": 1,\n     "in_list_view": 1,\n     "set_only_once": 1', '"label": "From",\n     "reqd": 1,\n     "in_list_view": 1',
     MT + "test_a_filed_return_is_locked_on_every_figure_and_its_source_but_not_the_filing"),
    ("the lock covers a dropped return", J, '    "PP EXR Filed",\n    "PP EXR Dropped"\n   ],', '    "PP EXR Filed"\n   ],',
     MT + "test_a_filed_return_is_locked_on_every_figure_and_its_source_but_not_the_filing"),
    ("the lock covers the lines", J, '    "lines",\n    "summary",', '    "summary",',
     MT + "test_a_filed_return_is_locked_on_every_figure_and_its_source_but_not_the_filing"),
    ("no person has a step to Filed", J, '"next_state": "PP EXR Filed",\n     "allowed": "PP EXR Integration",', '"next_state": "PP EXR Filed",\n     "allowed": "Stock Manager",',
     MT + "test_only_the_service_takes_the_step_to_filed_and_a_stock_user_drops_a_draft"),
    ("the step needs the service's mark", J, 'doc.checked_move == \\"File\\" and ', "",
     MT + "test_only_the_service_takes_the_step_to_filed_and_a_stock_user_drops_a_draft"),
    ("only the Stock Manager may press Check and file", J, '"service": "file",\n   "roles": [\n', '"service": "file",\n   "roles": [\n    "Stock User",\n',
     MT + "test_the_buttons_are_on_a_return_until_it_has_finished_and_send_only_its_name"),
    # a period still running is never filed (1.4.0)
    ("a return filed before its period is over", S, "if sub == FILE and dated and not self.over(door, r, t0):", "if False:",
     P + "test_p1_filed_on_the_day_after_by_the_sites_own_clock_never_before"),
    ("the site's own clock, not one far to the west", C, "    return None if day < (utc + datetime.timedelta(hours=14)).date() else False",
     "    return False", P + "test_p1_filed_on_the_day_after_by_the_sites_own_clock_never_before"),
    ("the site's own clock, not one far to the east", C, "    if day < (utc - datetime.timedelta(hours=12)).date():",
     "    if day < (utc + datetime.timedelta(hours=14)).date():", P + "test_p1_filed_on_the_day_after_by_the_sites_own_clock_never_before"),
    ("the last day itself is still in the period", S, '"Timespan", "next 7 days"', '">", "2026-10-31"',
     P + "test_p1_filed_on_the_day_after_by_the_sites_own_clock_never_before"),
    ("a running period is still worked out", S, "if sub == FILE and dated and not", "if dated and not", P + "test_p3_the_period_is_worked_out_while_it_runs"),
    ("dates that make no sense are named first", S, "if sub == FILE and dated and not", "if sub == FILE and not",
     P + "test_p5_a_period_that_makes_no_sense_is_named_first"),
    # Check and file (1.2.0): what is filed is what the stock ledger says at that moment
    ("other figures are never filed", S, '        if not r.get("worked_out_at") or diffs:', '        if not r.get("worked_out_at"):',
     F + "test_f3_a_late_receipt_a_count_and_a_late_till_day_each_keep_the_draft_with_both_figures"),
    ("a return never worked out is never filed", S, '        if not r.get("worked_out_at") or diffs:', "        if diffs and r.get('worked_out_at'):",
     F + "test_f2_a_return_never_worked_out_is_worked_out_and_stays_a_draft"),
    ("the pure alcohol is compared", C, '    figures = ("units", "volume", "pure_alcohol")', '    figures = ("units", "volume")',
     F + "test_f4_a_corrected_strength_and_a_unit_with_no_volume_are_changes_too"),
    ("the units are compared", C, '    figures = ("units", "volume", "pure_alcohol")', '    figures = ("volume", "pure_alcohol")',
     F + "test_f4_a_corrected_strength_and_a_unit_with_no_volume_are_changes_too"),
    ("what moved is said before the closing stock", C, "    keys.sort(key=lambda k: k[1] in (OPENING, CLOSING))", "    keys.sort(key=lambda k: k[1] not in (OPENING, CLOSING))",
     F + "test_f3_a_late_receipt_a_count_and_a_late_till_day_each_keep_the_draft_with_both_figures"),
    ("a closing not posted holds the filing", S, "        if waits:\n            return _warning(\"Not filed: \"", "        if False:\n            return _warning(\"Not filed: \"",
     Q + "test_c1_failed_holds_the_filing_and_marks_the_figures_not_final_until_it_posts"),
    ("the summary says the figures are not final", S, "exr.closing_note(waits) + words", "words",
     Q + "test_c1_failed_holds_the_filing_and_marks_the_figures_not_final_until_it_posts"),
    ("only this store's closings", S, ' if stores.get(c.get("pos_profile")) == r["store"]])', "])",
     Q + "test_c3_another_stores_another_companys_and_another_periods_closings_are_nobodys_business"),
    ("only this company's closings", S, '[["company", "=", r["company"]], ["docstatus"', '[["docstatus"',
     Q + "test_c3_another_stores_another_companys_and_another_periods_closings_are_nobodys_business"),
    ("no closing after the period", S, ', ["posting_date", "<=", str(r["to_date"])[:10]]]', "]",
     Q + "test_c3_another_stores_another_companys_and_another_periods_closings_are_nobodys_business"),
    ("no closing before the period", S, '["posting_date", ">=", str(r["from_date"])[:10]], ', "",
     Q + "test_c3_another_stores_another_companys_and_another_periods_closings_are_nobodys_business"),
    ("no cancelled closing", S, '["docstatus", "<", 2], ', "",
     Q + "test_c3_another_stores_another_companys_and_another_periods_closings_are_nobodys_business"),
    ("the period's last day is in it", S, '["posting_date", "<=", str(r["to_date"])', '["posting_date", "<", str(r["to_date"])',
     Q + "test_c4_the_first_and_the_last_day_of_the_period_are_in_it"),
    ("a draft closing waits too", C, 'WAITS = ("Failed", "Queued", "Draft")', 'WAITS = ("Failed", "Queued")',
     Q + "test_c2_queued_and_draft_say_their_own_next_step_and_the_one_that_needs_a_person_is_named"),
    ("the closing that needs a person is named first", C, "key=lambda c: (WAITS.index", "key=lambda c: (-WAITS.index",
     Q + "test_c2_queued_and_draft_say_their_own_next_step_and_the_one_that_needs_a_person_is_named"),
    ("a site not updated works out as before", S, "            if sub == WORK and refused(e):", "            if False:",
     Q + "test_c5_a_site_not_updated_works_out_as_before_and_an_updated_one_without_the_right_does_not_file"),
    ("a site without the right does not file unseen", S, "            if sub == WORK and refused(e):", "            if refused(e):",
     Q + "test_c5_a_site_not_updated_works_out_as_before_and_an_updated_one_without_the_right_does_not_file"),
    ("a class that went is a change", C, "    keys = [k for k in {**old, **new} if", "    keys = [k for k in new if",
     F + "test_f3b_a_class_that_goes_or_comes_after_the_work_out_is_a_change"),
    ("a class that came is a change", C, "    keys = [k for k in {**old, **new} if", "    keys = [k for k in old if",
     F + "test_f3b_a_class_that_goes_or_comes_after_the_work_out_is_a_change"),
    ("a second line only when it fits whole", C, " and len(words(2)) <= room", "",
     F + "test_f3c_the_answer_is_never_cut_and_says_a_second_line_when_it_fits"),
    ("an item with no strength is said", S, "exr.left_out(missing)", '""',
     F + "test_f3d_an_item_with_no_strength_is_said_at_every_press_that_may_file"),
    ("the step carries the mark's modified", S, """ "checked_move": None, exr.MARK: exr.FILED_AS,
                                           "modified": marked.get("modified")}""", """ "checked_move": None, exr.MARK: exr.FILED_AS}""",
     F + "test_f8d_a_person_who_saves_between_the_mark_and_the_step"),
    ("another press's mark is never cleared", S, "            if e.kind != STALE:", "            if True:",
     F + "test_f8c_the_other_presss_mark_is_never_cleared"),
    ("another press's mark is another press", S, ' or (r.get("checked_move") and ours):', ":",
     F + "test_f8c_the_other_presss_mark_is_never_cleared"),
    ("both saves end in time", S, "            return max(min(ANSWER_S - (self.clock() - t0), SAVE_S), 1.0)", "            return SAVE_S",
     F + "test_f8e_both_saves_end_before_the_site_stops_waiting"),
    ("the step follows the mark", S, '{**body, "checked_move": exr.FILE_MOVE}', "body",
     F + "test_f1_nothing_changed_is_filed_at_one_press_and_the_mark_does_not_stay"),
    ("the mark does not stay on a filed return", S, '{"workflow_state": exr.FILED, "checked_move": None,', '{"workflow_state": exr.FILED,',
     F + "test_f1_nothing_changed_is_filed_at_one_press_and_the_mark_does_not_stay"),
    ("a mark left behind is cleared", S, '                    door.update(exr.RETURN, name, {"checked_move": None}, timeout=1.0)', "                    pass",
     F + "test_f11_a_mark_left_behind_is_cleared_when_it_can_be_and_by_work_out_always"),
    ("Work out writes no mark", S, '                "worked_out_at": self.now().strftime("%Y-%m-%d %H:%M UTC"), "checked_move": None,', '                "worked_out_at": self.now().strftime("%Y-%m-%d %H:%M UTC"),',
     F + "test_f11_a_mark_left_behind_is_cleared_when_it_can_be_and_by_work_out_always"),
    ("a double click is not told it failed", S, "        if sub == FILE:\n            r = door.doc", "        if False:\n            r = door.doc",
     F + "test_f8_a_double_click_files_once_and_neither_answer_says_it_failed"),
    ("a person's own save is not called another press", S, '            if exr.finished(r) or (r.get("checked_move") and ours):', "            if True:",
     F + "test_f9_a_person_who_saved_meanwhile_is_never_written_over"),
    ("the retailer's own workflow is said in words", S, "            if e.kind in NO_STEP:", "            if False:",
     F + "test_f12_a_workflow_the_retailer_changed_leaves_the_right_figures_and_says_whose_step_is_next"),
    ("the button's own secret", S, '                            FILE: oneshop.value(conf, "PP_FILE_SECRET")}', '                            FILE: oneshop.value(conf, "PP_WORK_SECRET")}',
     F + "test_f15_work_outs_own_secret_does_not_file"),
    ("a class's name is set once", J, 'move the items to it.",\n     "set_only_once": 1', 'move the items to it."',
     MT + "test_a_duty_class_a_return_and_its_lines"),
    ("the signature is checked", S, "        if not secrets or all(exr.verify(ts, sig, raw, s) for s in secrets):",
     "        if not secrets:", T + "test_s10_a_bad_signature_another_secret_and_an_old_stamp_are_refused"),
    ("an old stamp is refused", C, " or abs((now or time.time()) - int(ts)) > SKEW_S:", ":",
     T + "test_s10_a_bad_signature_another_secret_and_an_old_stamp_are_refused"),
    ("a long timestamp is refused", C, " and len(ts) <= 20)", ")",
     T + "test_s8b_another_417_is_not_called_a_rights_problem_and_a_long_timestamp_is_refused"),
    ("a 417 is a rights problem only by its kind", S, " or (e.code == 417 and e.kind in RIGHTS_KINDS)", " or e.code == 417",
     T + "test_s8b_another_417_is_not_called_a_rights_problem_and_a_long_timestamp_is_refused"),
    ("a refused user is named in words", S, "            if refused(e):\n                return 200",
     "            if False:\n                return 200", T + "test_s8_the_apps_user_refused_by_the_site_is_said_in_words"),
    ("a press before the site's key arrives is answered in words", S,
     "        if door is None:\n            return 200, _warning(NOT_SET_UP)\n", "",
     M + "test_a_press_before_connect_again_is_answered_in_words_and_writes_nothing"),
    ("a finished return is not worked out", S, "        if exr.finished(r):\n            return _warning(NOT_DRAFT_FILE", "        if False:\n            return _warning(NOT_DRAFT_FILE",
     T + "test_s5_only_a_draft_with_a_store_a_period_and_a_unit_is_worked_out"),
    ("the period is checked", C, "    if b < a:\n", "    if False:\n",
     T + "test_s5_only_a_draft_with_a_store_a_period_and_a_unit_is_worked_out"),
    ("a write carries the modified it read", S, '\n                "modified": r.get("modified")}', "}",
     T + "test_s6_a_return_saved_meanwhile_is_never_written_over"),
    ("nothing is written past the press's time", S, "        self.left(t0)                   # out of time after the reads",
     "        pass                   # out of time after the reads", T + "test_s7b_reads_done_but_the_time_gone_writes_nothing"),
    ("only the store's own rows", S, '        span = [["warehouse", "=", store], ', "        span = [",
     S1),
    ("never a cancelled row", S, '["is_cancelled", "=", 0], ["posting_datetime", ">=", start]', '["posting_datetime", ">=", start]',
     S1),
    ("not before the period", S, ' ["posting_datetime", ">=", start],\n', "\n", S1),
    ("not after the period", S, '                ["posting_datetime", "<", end]]', "                ]", S1),
    ("the opening's balance is the store's own", S, '        base = [["warehouse", "=", store], ["is_cancelled", "=", 0]]',
     '        base = [["is_cancelled", "=", 0]]', S1),
    ("the last row at the item's last time wins", C, "        if qty is not None and (item not in best or key > best[item][0]):",
     "        if qty is not None and (item not in best or key < best[item][0]):", R + "Balances.test_the_last_row_at_the_items_last_time_by_creation"),
    ("only the item's own last time", C, " or moment(r.get(\"posting_datetime\")) != last[item]:", ":",
     R + "Balances.test_the_last_row_at_the_items_last_time_by_creation"),
    ("a sale is Sold", C, "        return RETURNED_IN if inward else SOLD", "        return RETURNED_IN if inward else OTHER_OUT",
     R + "Kinds.test_each_voucher_type_and_purpose_has_its_line"),
    ("a supplier return is its own line", C, "        return RECEIVED if inward else RETURNED_OUT",
     "        return RECEIVED if inward else SOLD", R + "Kinds.test_each_voucher_type_and_purpose_has_its_line"),
    ("a Material Issue is written off", C, '        if purpose == "Material Issue" and not inward:', "        if False:",
     R + "Kinds.test_each_voucher_type_and_purpose_has_its_line"),
    ("counts and entries are not read by voucher type", C, ' and r.get("voucher_type") not in SKIPPED:', ":",
     R + "WorkOut.test_counts_and_entries_are_never_read_from_the_voucher_type_totals"),
    ("an entry nets per entry", C, "            nets[key] = nets.get(key, Decimal(0)) + qty", "            nets[(key, qty)] = qty",
     R + "WorkOut.test_stock_entries_net_per_entry_and_by_purpose"),
    ("the count difference is what is left, of the rounded lines", C,
     '        for col in ("units", "volume", "pure_alcohol"):   # the count', '        for col in ():   # the count',
     R + "WorkOut.test_each_printed_column_adds_up_after_rounding"),
    ("a read's values stay within their bytes", S, "        if chunk and size + n > CHUNK_BYTES:", "        if False:",
     T + "test_s4b_reads_stay_short_for_a_store_of_many_items"),
    ("a store with no ledger is refused, never an empty return", S,
     "        if items and not held:", "        if False:",
     T + "test_s4_a_store_with_no_ledger_is_refused_and_one_with_no_liquor_says_so"),
    ("an item without a class is left out", C, "        if item in items and qty:", "        if qty:",
     R + "WorkOut.test_items_without_a_class_or_any_figure_are_left_out"),
    ("pure alcohol is volume times strength", C, '            t[2] += vol * (it["abv"] or Decimal(0)) / 100',
     "            t[2] += vol", R + "WorkOut.test_a_count_is_what_is_left_and_the_figures_close"),
    ("millilitres become litres", C, "    litres = ml / 1000 if", "    litres = ml if",
     R + "Items.test_millilitres_to_litres_and_the_bounds"),
    ("a strength above 100 is refused", C, " and 0 < abv <= 100 else None", " else None",
     R + "Items.test_millilitres_to_litres_and_the_bounds"),
    ("US gallons", C, '    scale = Decimal(1) if unit == "Litres" else 1 / GALLON', "    scale = Decimal(1)",
     T + "test_s3_us_gallons"),
    ("rounded once per line, half up", C, "    return v.quantize(PLACES, rounding=ROUND_HALF_UP)", "    return v.quantize(PLACES)",
     R + "WorkOut.test_us_gallons_and_rounding_once_per_line_half_up"),
    ("an item missing litres or strength is named", C, '        if it["litres"] is None or it["abv"] is None:', "        if False:",
     R + "WorkOut.test_missing_litres_or_strength_counts_units_and_names_the_item"),
    ("the whole summary", C, '            f"closing stock {_sum(lines, CLOSING, \'volume\'):,.3f} {u}.")',
     '            f"closing stock {_sum(lines, OPENING, \'volume\'):,.3f} {u}.")', R + "Words.test_the_summary_in_full"),
    ("a count change is said", C, "    if counts:", "    if False:", S1),
    ("a count is any item's, not the class's net units", C, "    counts = any(", "    counts = 0 and any(",
     R + "WorkOut.test_a_count_whose_units_net_to_nothing_is_still_said"),
    ("both ends' rows in one pass", S, "        times = {str(a[\"at\"]) for side in ends for a in side}",
     "        times = {str(a[\"at\"]) for a in ends[1]}", S1),
    ("the read of the items asks for its three fields only", S,
     '            "Item", ["name", "item_name", exr.FIELD + "class", exr.FIELD + "ml", exr.FIELD + "abv"],',
     '            "Item", ["name", "item_name", "item_group", exr.FIELD + "class", exr.FIELD + "ml", exr.FIELD + "abv"],',
     T + "test_s2_the_reads_are_few_and_never_a_row_a_sale"),
    ("the class code rides the line", C, '"return_code": (codes or {}).get(cls) or "",', '"return_code": "",',
     R + "WorkOut.test_the_class_code_rides_each_line"),
    # the test call (X-iVendNext-Test: 1, tools/app_template/service/testcall.py): checked as a real call, never the handler
    ("a test call never reaches the handler", "service/app.py", "if testcall.is_test(headers):", "if False:",
     "test_service.TestCall.test_a_signed_test_call_is_answered_ok_without_the_handler"),
    ("a test call is answered only where its route matches", "service/app.py",
     '        if path in ROUTES:\n            return self.press(ROUTES[path], headers, raw)\n',
     '        if testcall.is_test(headers):\n            return testcall.answer("x")\n        if path in ROUTES:\n            return self.press(ROUTES[path], headers, raw)\n',
     "test_service.TestCall.test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404"),
    # a step the retailer added (1.3)
    ("a return at the retailer's step is not worked out", S, '        if sub == WORK and (r.get("workflow_state") or exr.DRAFT) != exr.DRAFT:', "        if False:",
     W + "test_b3_a_late_receipt_while_it_waits_holds_the_filing_until_it_is_checked_again"),
    ("figures that changed at the retailer's step are not filed", S, "            if diffs:\n                return _warning(WAITS_CHANGED", "            if False:\n                return _warning(WAITS_CHANGED",
     W + "test_b3_a_late_receipt_while_it_waits_holds_the_filing_until_it_is_checked_again"),
    ("no figure is written at the retailer's step", S, "        if state != exr.DRAFT:          #", "        if False:          #",
     W + "test_b2_at_the_retailers_step_the_press_writes_no_figure_and_leaves_who_worked_it_out"),
    ("one never worked out is not filed from the retailer's step", S, '            if not r.get("worked_out_at"):\n                return _warning(WAITS_EMPTY', '            if False:\n                return _warning(WAITS_EMPTY',
     W + "test_b7_never_worked_out_it_is_not_filed_whatever_the_retailer_let_through"),
    ("a filed return's summary is this press's", S, 'kept = r.get("summary") == words and ', "kept = ",
     W + "test_b9_a_closing_that_posts_with_nothing_of_the_app_leaves_no_not_final_on_the_filed_return"),
    ("an authority's code filled in while it waits is on the filed return", S, " and exr.codes_of(r.get(\"lines\") or []) == exr.codes_of(lines)", "",
     W + "test_b2b_an_authoritys_code_filled_in_while_it_waits_is_on_the_filed_return"),
    ("a row that does not start at the retailer's step is said", S, "OWN_STEPS if state == exr.DRAFT else NO_WAY.format(exr.state_words(state))", "OWN_STEPS",
     W + "test_b10_the_apps_row_left_out_of_the_retailers_step_is_said"),
    ("the service writes what the return finished as", S, '"checked_move": None, exr.MARK: exr.FILED_AS,', '"checked_move": None,',
     W + "test_c1_moved_on_after_filed_it_stays_filed"),
    ("a return moved on after Filed is finished", C, " or bool(r.get(MARK))", "", W + "test_c1_moved_on_after_filed_it_stays_filed"),
    ("the buttons stay in a step of the retailer's", J, """   "service": "file",
   "roles": [
    "Stock Manager"
   ],
   "on_draft": 1,
   "on_submitted": 0,
   "send_fields": "name",
   "conditions": [
    {
     "field": "workflow_state",
     "operator": "!=",""", """   "service": "file",
   "roles": [
    "Stock Manager"
   ],
   "on_draft": 1,
   "on_submitted": 0,
   "send_fields": "name",
   "conditions": [
    {
     "field": "workflow_state",
     "operator": "=",""", MT + "test_the_buttons_are_on_a_return_until_it_has_finished_and_send_only_its_name"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s62-canary-")
    try:
        kit = os.path.dirname(os.path.dirname(ROOT))
        dest = os.path.join(tmp, "r", "samples", os.path.basename(ROOT))
        shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns("__pycache__", ".env.local"))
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
        else:
            json.loads(open(f).read())     # the mutant is still a manifest the test can read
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
