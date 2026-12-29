#!/usr/bin/env python3
"""S65's canaries: each test that guards a retailer's secret or key, the cash counted in the safe (the date's till days
and closes of the store only, a pick-up by its reason, the cash method only, the clerk's own lines kept), a review made
once per close and routed by the store's limit, a safe closed only counted and explained, a banking handed over only
complete, an edit never written over, a till over its cash limit told once by the till's own figure, or the service's
words must go RED when that check is removed. For each mutation
this copies the sample (and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated
copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and the mutant must compile),
runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S61's
(``samples/s61_consignment_payouts/tests/canaries.py``), copied: a defect there is a defect here.

    python3 samples/s65_cash_office/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T, M, R, S, C = "test_service.", "test_many_shops.ManyShops.", "test_rules.Core.", "service/app.py", "cof.py"
W = "test_retailer_steps.Steps."
L = "test_limit.Limit."
B = "test_bagged."
F, Z, J = "test_owed.Figure.", "test_owed.Owed.", "manifest.json"

CANARIES = [
    ("the signature is checked", S, "        if not secrets or all(cof.verify(ts, sig, raw, s) for s in secrets):",
     "        if not secrets:", T + "CallTest.test_c1_each_button_takes_only_its_own_secret_and_a_bad_signature_is_refused"),
    ("each button its own secret", S, 'shops.secrets_for(record, f"{self.app}:sub:{sub}")',
     'shops.secrets_for(record, f"{self.app}:sub:safe") + shops.secrets_for(record, f"{self.app}:sub:close")',
     M + "test_each_button_has_its_own_secret"),
    ("a stale timestamp is refused", C, " or abs((now or time.time()) - int(ts)) > SKEW_S:", ":",
     T + "CallTest.test_c1_each_button_takes_only_its_own_secret_and_a_bad_signature_is_refused"),
    ("one record of the button's own type", C, " or recs[0].get(\"doctype\") != doctype", "",
     T + "CallTest.test_c2_a_record_of_another_type_is_refused_before_anything_is_read"),
    ("a refused user is named in words", S,
     "            if e.code in (401, 403) or (e.code == 417 and e.kind in RIGHTS_KINDS):", "            if False:",
     T + "CallTest.test_c3_the_apps_user_refused_by_the_site_is_said_in_words"),
    ("a 417 is a rights problem only by its kind", S, " or (e.code == 417 and e.kind in RIGHTS_KINDS)",
     " or e.code == 417", T + "CallTest.test_c4_another_417_is_not_called_a_rights_problem"),
    ("a press before the site's key arrives is answered in words", S,
     "        if door is None:\n            return 200, _warning(NOT_SET_UP)\n", "",
     M + "test_a_press_before_connect_again_is_answered_in_words_and_writes_nothing"),
    ("an edit is never written over", S, '"worked_out_by": user,   # worked_out_at: hidden from 1.0.1, the service cannot know the site\'s zone\n                               "modified": d.get("modified"),',
     '"worked_out_by": user,',
     T + "SafeTest.test_s7_an_edit_meanwhile_is_never_written_over"),
    ("only the store's tills", S, '[["warehouse", "=", store]]', "[]",
     T + "SafeTest.test_s1_work_out_adds_the_stores_day_up_and_keeps_the_clerks_own_line"),
    ("only submitted till days", S, ' ["docstatus", "=", 1]]', "]",
     T + "SafeTest.test_s1_work_out_adds_the_stores_day_up_and_keeps_the_clerks_own_line"),
    ("a pick-up only by its reason", C, ' and m.get("reason_code") in pickups', "",
     R + "test_a_ticked_reason_is_a_pick_up_on_a_cash_out_and_change_on_a_cash_in"),
    ("only a cash out or a cash in moves the safe", C, '}.get(m.get("transaction_type"))', '}.get(m.get("transaction_type"), PICKUP)',
     R + "test_a_ticked_reason_is_a_pick_up_on_a_cash_out_and_change_on_a_cash_in"),
    ("only the cash method is in the safe", C, '        if mode in cash:', '        if True:',
     T + "SafeTest.test_s1_work_out_adds_the_stores_day_up_and_keeps_the_clerks_own_line"),
    ("the clerk's own lines are kept", C, "    lines = worked + own_lines(doc)", "    lines = worked",
     T + "SafeTest.test_s1_work_out_adds_the_stores_day_up_and_keeps_the_clerks_own_line"),
    ("an earlier open safe day is closed first", S, "        if unclosed: ", "        if False: ",
     T + "SafeTest.test_s6b_an_earlier_safe_day_left_open_is_closed_first"),
    ("a 1.0 review for treasury is moved there by the app's step", S, '                 for r, d in made if r["route"] == "Treasury" and r.get("move", True)]',
     '                 for r, d in made if False]',
     T + "SafeTest.test_s2_one_review_per_close_with_a_difference_the_large_one_to_treasury_and_never_twice"),
    ("a review once per close", C, "        if not name or name in existing:", "        if not name:",
     T + "SafeTest.test_s2_one_review_per_close_with_a_difference_the_large_one_to_treasury_and_never_twice"),
    ("a review above the limit goes to treasury", C, '"Treasury" if limit > 0 and size > limit else "Store"',
     '"Store"', T + "SafeTest.test_s2_one_review_per_close_with_a_difference_the_large_one_to_treasury_and_never_twice"),
    ("no limit keeps every review with the store", C, " if limit > 0 and size > limit", " if size > limit",
     T + "SafeTest.test_s3_no_treasury_limit_keeps_every_review_with_the_store"),
    ("a review's size has no sign", C, "        size = sum((abs(d) for _, d in diffs), ZERO)",
     "        size = sum((d for _, d in diffs), ZERO)", R + "test_a_reviews_size_adds_each_methods_difference_without_its_sign"),
    ("a safe closes only counted", C, '    if not out["counted_in"]:\n        return "Count the safe', '    if False:\n        return "Count the safe',
     T + "SafeTest.test_s4_close_needs_a_count_and_a_reason_for_a_difference_then_closes_once"),
    ("a difference needs a reason to close", C,
     '    if out["difference"] and not str(doc.get("difference_reason") or "").strip():\n        return (f"The safe',
     '    if False:\n        return (f"The safe',
     T + "SafeTest.test_s4_close_needs_a_count_and_a_reason_for_a_difference_then_closes_once"),
    ("a closed day is not worked out again", S, "        if state != cof.S_OPEN:",
     "        if False:", T + "SafeTest.test_s4_close_needs_a_count_and_a_reason_for_a_difference_then_closes_once"),
    ("a banking only from a closed safe day", S, '        if not cof.day_finished(day):',
     "        if False:", T + "BankingTest.test_b1_from_an_open_safe_day_nothing_is_worked_out"),
    ("a banking leaves out the day's other bankings", C,
     "    expected = money(to_bank) - sum((money(b.get(\"prepared\")) for b in others), ZERO)",
     "    expected = money(to_bank)", T + "BankingTest.test_b2_the_notes_and_coins_then_the_count_and_the_expected"),
    ("a cancelled banking is not another banking", S, "timeout=t) if not cof.banking_cancelled(o)],", "timeout=t)],", T + "BankingTest.test_b2_the_notes_and_coins_then_the_count_and_the_expected"),
    ("the hand-over needs the crew and the receipt", C, "    return _and(missing) if missing else \"\"",
     "    return \"\"",
     T + "BankingTest.test_b3_hand_over_needs_the_crew_the_time_and_the_signed_receipt"),
    ("a banking difference needs a reason", C,
     '    if out["difference"] and not str(doc.get("difference_reason") or "").strip():\n        return (f"The banking',
     '    if False:\n        return (f"The banking',
     T + "BankingTest.test_b3_hand_over_needs_the_crew_the_time_and_the_signed_receipt"),
    ("only the window's till days", S, "when + to(0), timeout=t)}", "when, timeout=t)}",
     T + "SafeTest.test_s1_work_out_adds_the_stores_day_up_and_keeps_the_clerks_own_line"),
    ("the window starts at the last closed day", S, '        since = str(prev.get("date") or "")[:10] if prev else date',
     "        since = date", T + "SafeTest.test_s6c_a_close_or_hand_over_after_the_last_day_closed_is_counted_the_next_day"),
    ("a line the closed day counted is not counted again", C, "        if key_of(line) not in counted:", "        if True:",
     T + "SafeTest.test_s1_work_out_adds_the_stores_day_up_and_keeps_the_clerks_own_line"),
    ("a close the closed day counted is not counted again", C,
     ' and (CLOSE, c["name"], "") not in counted}', "}",
     T + "SafeTest.test_s1_work_out_adds_the_stores_day_up_and_keeps_the_clerks_own_line"),
    ("only the store's bankings", S, '"handed_over_on", "modified"] + mark, [["store", "=", store]],', '"handed_over_on", "modified"] + mark, [],',
     T + "SafeTest.test_s1_work_out_adds_the_stores_day_up_and_keeps_the_clerks_own_line"),
    ("only handed-over bankings", C, "        if counted or not banking_gone(b) or on > date:", "        if counted or on > date:",
     T + "SafeTest.test_s1_work_out_adds_the_stores_day_up_and_keeps_the_clerks_own_line"),
    ("only a cash float", C, '        if o and r.get("mode_of_payment") in cash and money(r.get("opening_amount")):',
     '        if o and money(r.get("opening_amount")):',
     T + "SafeTest.test_s1_work_out_adds_the_stores_day_up_and_keeps_the_clerks_own_line"),
    ("only the cash method's notes", S, '[["type", "=", "Cash"]], timeout=t),', "[], timeout=t),",
     T + "BankingTest.test_b2b_hand_over_before_any_count_is_refused_and_the_first_press_asks_for_the_counts"),
    ("no hand-over before a count", C, '    if not out["prepared"]:\n        return "Type the count', '    if False:\n        return "Type the count',
     T + "BankingTest.test_b2b_hand_over_before_any_count_is_refused_and_the_first_press_asks_for_the_counts"),
    ("a cash in with a ticked reason is change out", C, '{"Cash Out": PICKUP, "Cash In": FLOAT}', '{"Cash Out": PICKUP}',
     T + "SafeTest.test_s6d_a_cash_in_with_a_ticked_reason_is_change_out_of_the_safe"),
    ("a stuck treasury review is moved", S, "                  for d in stuck]", "                  for d in []]",
     T + "SafeTest.test_s6e_a_review_for_treasury_left_in_to_review_is_moved_there"),
    ("past the press's time nothing is written", S, '        if rest <= 0:\n            raise TenantError("the press ran out of time")',
     '        if False:\n            raise TenantError("the press ran out of time")',
     T + "SafeTest.test_s6f_past_the_presss_time_nothing_is_written"),
    # 0.2: the till expenses, and the workflow's own steps
    ("the till expenses are read on a 0.2 safe day", S, 'filters=[["docstatus", "=", 1]]) if new else [],', 'filters=[["docstatus", "=", 1]]) if False else [],',
     T + "SafeTest02.test_e1_the_till_expenses_of_its_till_days_against_the_store_limit"),
    ("an expense follows its till's close", S,
     '            spent = [r for r in more["spent"] if r.get("pos_opening_entry") in mine]',
     '            spent = door.rows("Store Expense", EXPENSE_FIELDS, [["pos_opening_entry", "in", opening_names], ["docstatus", "=", 1]])',
     T + "SafeTest02.test_e1_the_till_expenses_of_its_till_days_against_the_store_limit"),
    ("a route with no secret refuses every press", S, "[self.secrets[sub]] if self.secrets[sub] else []",
     "[self.secrets[sub]]", T + "SafeTest02.test_e1c_a_one_retailer_service_starts_with_the_three_secrets_of_1_1"),
    ("over the limit only with a limit", C, "if cap > 0 and total > cap else ZERO", "if total > cap else ZERO",
     T + "SafeTest02.test_e2_no_limit_no_over"),
    ("a 0.2 review is never moved by the service", S, "        stuck = [] if new else [r for r in rows[\"reviewed\"]",
     "        stuck = [r for r in rows[\"reviewed\"]", T + "SafeTest02.test_e3_a_review_for_treasury_is_made_in_to_review_and_never_moved"),
    ("a 0.2 review for treasury is made, not moved", S, " and r.get(\"move\", True)]", "]",
     T + "SafeTest02.test_e3_a_review_for_treasury_is_made_in_to_review_and_never_moved"),
    ("the words say what Close still needs", C, "        if out.get(\"expenses_over\") and not str(doc.get(\"expense_reason\") or \"\").strip():",
     "        if False:", T + "SafeTest02.test_e4_the_words_name_what_close_still_needs_then_the_step"),
    ("a 1.0 safe day reads no expense", S, "        new = cof.SINCE_0_2 in d ", "        new = True ",
     T + "SafeTest02.test_e5_a_1_0_safe_day_reads_no_expense_and_writes_none"),
    # 1.2: the walk of 19 Dec
    ("the banking asks only for what is not in", C, "    need = _crew_missing(doc)\n", "    need = [\"the crew member's name\"]\n",
     T + "SafeTest02.test_e7_1_2_the_banking_asks_only_for_what_is_not_in"),
    ("the summary states the over and no step", C,
     "over the store limit by {_amt(out['expenses_over'])}.\"",
     "over the store limit by {_amt(out['expenses_over'])}: say why in Reason for the expenses.\"",
     T + "SafeTest02.test_e8_1_2_the_summary_states_the_over_and_the_line_names_who_paid"),
    ("each expense line keeps who paid it", C, "\"paid_by_user\": r.get(\"owner\") or \"\", ", "",
     T + "SafeTest02.test_e8_1_2_the_summary_states_the_over_and_the_line_names_who_paid"),
    ("the first safe day asks for the opening", C, "    if (doc is not None and d and out.get(\"first\") and not money(doc.get(\"opening\"))",
     "    if (False", T + "SafeTest02.test_e9_1_2_the_first_safe_day_with_no_opening_asks_for_the_opening"),
    ("the banking writes how many rows it worked out", S, '                               "notes_worked": len(out["notes"]),',
     "", T + "SafeTest02.test_e7_1_2_the_banking_asks_only_for_what_is_not_in"),
    ("one retailer starts with the three secrets", S, '"PP_SAFE_SECRET", "PP_BANKING_SECRET", "PP_AUDIT_SECRET")',
     '"PP_SAFE_SECRET", "PP_CLOSE_SECRET", "PP_BANKING_SECRET", "PP_HANDOVER_SECRET", "PP_AUDIT_SECRET")',
     T + "SafeTest02.test_e10_1_2_one_retailer_starts_with_the_three_secrets_a_1_1_install_hands_back"),
    ("the first safe day is known", C, "            \"first\": opening is None}", "            \"first\": False}",
     T + "SafeTest02.test_e9_1_2_the_first_safe_day_with_no_opening_asks_for_the_opening"),
    # 1.3: a workflow the retailer changes
    ("a day in the retailer's own state holds up the next", S, '["workflow_state", "!=", cof.S_CLOSED]]',
     '["workflow_state", "=", cof.S_OPEN]]',
     W + "test_d1_a_day_waiting_in_the_retailers_state_holds_up_the_next_and_closes_as_before"),
    ("a day moved on after Closed holds up nothing", S, '+ ([[cof.MARK, "is", "not set"]] if marked else [])', "",
     W + "test_d4_a_state_after_closed_leaves_the_day_finished"),
    ("a day moved on after Closed is still finished", C, " or (d.get(MARK) == DAY_DONE and d.get(\"workflow_state\") != S_OPEN)", "",
     W + "test_d4_a_state_after_closed_leaves_the_day_finished"),
    ("the new field is read only where the site has it", S, "        marked = cof.SINCE_0_4 in d ", "        marked = True ",
     W + "test_d7_a_site_not_yet_updated_is_answered_the_same_with_no_read_of_the_new_field"),
    ("an updated site is known by a field it always sends", S, "        marked = cof.SINCE_0_4 in d ", "        marked = cof.MARK in d ",
     W + "test_d4_a_state_after_closed_leaves_the_day_finished"),
    ("an open day that kept the mark is still open", S, 'first["unclosed"] + first["opened"]', 'first["unclosed"]',
     W + "test_d9_a_day_reopened_with_the_mark_left_on_it_holds_up_the_next"),
    ("a waiting day says what to do", S, "            return _warning(NOT_OPEN if cof.day_finished(d) else",
     "            return _warning(NOT_OPEN if True else", W + "test_d3_a_count_corrected_while_the_day_waits_goes_back_and_is_worked_out_again"),
    ("each line keeps the amount it was worked out with", C, 'dict(x, worked=x["amount_in"] - x["amount_out"])', "dict(x)",
     W + "test_d8_a_line_added_after_the_work_out_waits_for_it"),
    ("a banking moved on after Handed over stays out of the safe", C,
     " or (b.get(MARK) == BANK_GONE and state not in (B_PREP, B_CANC))", "",
     W + "test_b1_a_state_after_handed_over_leaves_the_banking_out_of_the_safe"),
    ("a banking in the retailer's own state is still in the safe", C, "    return state == B_HANDED or", "    return state != B_PREP or",
     W + "test_b2_a_banking_waiting_in_the_retailers_state_is_still_in_the_safe"),
    ("a cancelled banking moved on is still cancelled", C,
     " or (b.get(MARK) == BANK_CANC and b.get(\"workflow_state\") != B_PREP)", "",
     W + "test_b3_a_cancelled_banking_moved_on_is_never_expected"),
    ("the audit keeps a finished day's figure", S, "            if not cof.day_finished(d): ", "            if True: ",
     W + "test_a1_the_audit_of_a_day_moved_on_since_it_closed_keeps_its_figure"),
    # 0.5: the cash limit alerts
    ("the change is taken off where the till does", C, '{"counted": cash if before_change else drawer,', '{"counted": cash,',
     L + "test_a1_the_figure_turns_at_the_level_to_the_cent_on_both_releases"),
    ("another cash method keeps its own change", C, 'and p.get("method") != method and p.get("account") == b.get("account")', "and False",
     L + "test_a4_a_second_cash_method_in_the_same_account_keeps_its_own_change"),
    ("foreign cash gives the store's own change", C, ' and p.get("account") == b.get("account")', "",
     L + "test_a1_the_figure_turns_at_the_level_to_the_cent_on_both_releases"),
    ("a released build counts before change", C, "or parts[3] > 0 ", "or parts[3] < 0 ",
     L + "test_a2_which_release_counts_before_change"),
    ("a fix release counts as its release", C, "parts[:2] > [3, 0]:", "parts[:3] > [3, 0, 0]:",
     L + "test_a2_which_release_counts_before_change"),
    ("at the level is over", C, 'return OVER if warning > 0 and cash >= warning else ""',
     'return OVER if warning > 0 and cash > warning else ""', L + "test_a1_the_figure_turns_at_the_level_to_the_cent_on_both_releases"),
    ("only a cash method that counts towards the limit", S, 'if m.get("custom_affects_tipple_point")}', "}",
     L + "test_a3_only_the_default_cash_method_that_counts_towards_the_limit"),
    ("only the profile's default method", S, '[["default", "=", 1]]', "[]",
     L + "test_a3_only_the_default_cash_method_that_counts_towards_the_limit"),
    ("a cancelled sale is not cash", S, 'sale = [["docstatus", "=", 1], ', "sale = [",
     L + "test_a1_the_figure_turns_at_the_level_to_the_cent_on_both_releases"),
    ("an open row is never made again", S, "[[\"state\", \"!=\", cof.ENDED]]", "[[\"state\", \"=\", \"no such\"]]",
     L + "test_b1_one_row_while_it_stays_over_and_nothing_written_again"),
    ("a later time over is a new row", S, "[[\"state\", \"!=\", cof.ENDED]]", "[]",
     L + "test_b2_twice_over_in_a_day_is_two_rows"),
    ("only a Cash Out since it went over", C, "[seen:] if m.get", " if m.get", L + "test_b3_emptied_then_over_again"),
    ("a pick-up already on the row is not what ended it", C, '    fresh = took and exact(took["taken_out"]) != exact(row.get("taken_out"))',
     "    fresh = bool(took)", L + "test_b7_on_the_release_a_pick_up_after_much_change_stays_on_the_open_row"),
    ("the second level is written on the same row", C, '        if state != row.get("state"):', "        if False:",
     L + "test_b5_the_second_level_is_the_same_row"),
    ("a close still being booked ends the row", S, "n not in days or n in shut, now)", "n not in days, now)",
     L + "test_c1_the_day_closed"),
    ("a draft close changes nothing", S, "                                       [[\"docstatus\", \"=\", 1]], by=\"pos_opening_entry\"),",
     "                                       [], by=\"pos_opening_entry\"),", L + "test_c2_a_draft_close_changes_nothing"),
    ("a till with no drawer is not followed", S, "and (d_mark(days[n]) or n in counted)]", "]", L + "test_d1_a_day_with_a_drawer_only"),
    ("the team's levels come first", C, 'day.get(FIELD + "team_profile") or day.get(FIELD + "cashier_profile")',
     'day.get(FIELD + "cashier_profile") or day.get(FIELD + "team_profile")', L + "test_d2_the_teams_levels_before_the_cashiers"),
    ("a day left open too long is not followed", S, "if n not in old and (n in kept", "if (n in kept",
     L + "test_d3_a_day_left_open_overnight_and_one_left_for_over_three_days"),
    ("a site not yet updated is left alone", S, "            if e.code in (403, 404, 417):        # a site", "            if False:        # a site",
     L + "test_e1_a_site_not_yet_updated_is_left_alone"),
    ("the address stays short", S, "DAYS_A_READ = 60 ", "DAYS_A_READ = 200 ", L + "test_e4_no_address_is_longer_than_the_site_takes"),
    ("one retailer's odd record never stops the next", S, "            except Exception as e:               # noqa: BLE001 — one retailer's",
     "            except KeyError as e:               # noqa: BLE001 — one retailer's",
     "test_limit.ManyRetailers.test_m5_one_retailers_odd_record_does_not_stop_the_next"),
    ("two copies never work one site at once", S, "claimed = function.Claimed(self.store, seconds) if self.app else None\n        for site in (claimed.sites() if claimed else [\"-\"]):",
     "claimed = function.Claimed(self.store, seconds) if self.app else None\n        for site in (self.store.sites() if claimed else [\"-\"]):",
     "test_limit.ManyRetailers.test_m2_two_copies_at_once_make_one_row"),
    ("each message once", "manifest.json", '"event": "New",\n   "channel": "Email"', '"event": "Save",\n   "channel": "Email"',
     "test_manifest.ManifestTest.test_0_5_each_message_goes_once_to_the_people_told"),
    ("the day keeps a name, never a link", "manifest.json", '"fieldname": "pp_cof_team_profile",\n   "fieldtype": "Data"',
     '"fieldname": "pp_cof_team_profile",\n   "fieldtype": "Link"',
     "test_manifest.ManifestTest.test_0_5_the_day_keeps_its_shift_profiles_by_name_never_as_a_link"),
    ("the last state writes the mark", "manifest.json", '"update_value": "Closed"', '"update_value": ""',
     W + "test_d0_the_unchanged_workflow"),
    # 0.6: a shortage kept as owed
    ("off unless the store ticks it", C, 'return str(store.get(FIELD + "keep_owed") or 0) not in ("0", "")', "return True",
     Z + "test_o2_a_store_that_never_ticks_it_reads_and_writes_as_before"),
    ("a site not yet updated is asked again without the new settings", S, "            if e.code not in (403, 417):\n                raise", "            raise",
     Z + "test_o2_a_store_that_never_ticks_it_reads_and_writes_as_before"),
    ("the store forgives its first part", C, "    owed = short - first\n", "    owed = short\n",
     F + "test_f1_the_shortage_less_what_the_store_forgives"),
    ("a day within what the store forgives owes nothing", C, "    if short <= first:", "    if False:",
     F + "test_f1_the_shortage_less_what_the_store_forgives"),
    ("a setting below 0 forgives nothing", C, "first = max(exact(forgive), ZERO)", "first = exact(forgive)",
     F + "test_f1_the_shortage_less_what_the_store_forgives"),
    ("the figure is not rounded to the cent", C, '    short = -sum((exact(r.get("difference")) for r in differ), ZERO)',
     '    short = -sum((money(r.get("difference")) for r in differ), ZERO)', F + "test_f2_a_third_decimal_is_kept_in_the_figure_and_in_the_words"),
    ("an over is never owed", C, "    if short <= 0:\n", "    if False:\n",
     F + "test_f4_every_method_is_added_as_the_closes_own_check_does"),
    ("a second currency is not added up", C, 'if any(not till_currency or r.get("custom_currency") != till_currency for r in differ):', "if False:",
     F + "test_f5_a_second_currency_or_a_row_with_none_is_not_worked_out"),
    ("a method left at nothing is not a shortage", C, '    if not all(_marked(r) or exact(r.get("closing_amount")) for r in differ):', "    if False:",
     F + "test_f6_a_method_left_at_nothing_is_not_a_shortage_and_an_amount_typed_is_a_count"),
    ("a typed amount is a count", C, "_marked(r) or exact(r.get(\"closing_amount\")) for r in differ", "_marked(r) for r in differ",
     F + "test_f6_a_method_left_at_nothing_is_not_a_shortage_and_an_amount_typed_is_a_count"),
    ("a method nobody counts is flagged", C, "    if blind:\n", "    if False:\n",
     F + "test_f7_a_method_nobody_counts_is_flagged_where_it_took_payments"),
    ("a name only on a day with no team", C, '    elif team == "" and opener:', "    elif opener:",
     Z + "test_o3_no_name_on_a_teams_day_nor_where_the_day_is_not_found"),
    ("a name only where something is owed", C, "    if not owed:\n        return out\n", "",
     Z + "test_o4_nor_where_nothing_is_owed"),
    ("a day closed again names its first review", C, "    if before:\n        b = before[-1]", "    if False:\n        b = before[-1]",
     Z + "test_o9_a_day_closed_again_names_the_first_review_and_nobody"),
    ("a first review put right is not named", C, ' and r.get("workflow_state") != R_ACC and r.get(MARK) != REV_ACC:', ":",
     Z + "test_o9_a_day_closed_again_names_the_first_review_and_nobody"),
    ("a count that adds up still says the first is owed", S, 'cof.message(seen["said"] + words, "info"', 'cof.message(words, "info"',
     Z + "test_o10_a_new_count_that_adds_up_still_says_the_first_is_owed"),
    ("a cancelled close is found by its till day, however late it is counted again", S, 'filters=[["docstatus", "=", 2]]),', 'filters=[["docstatus", "=", 2], ["posting_date", ">=", since]]),',
     Z + "test_o13_a_close_cancelled_and_counted_again_days_later_still_names_the_first"),
    ("the difference keeps its last decimal", S, '            r["difference"] = sum((cof.exact(', '            sum((cof.exact(',
     Z + "test_o14_the_difference_beside_the_amount_has_its_last_decimal"),
    ("only the store's own till currency", S, '            cur, own = day["currencies"].get(r["till"]) or "",', '            cur, own = day["currency"],',
     Z + "test_o12_each_till_in_its_own_currency"),
    ("the figure is set only once", J, '"label": "Amount owed",\n     "options": "currency",\n     "read_only": 1,\n     "set_only_once": 1,', '"label": "Amount owed",\n     "options": "currency",\n     "read_only": 1,',
     Z + "test_o5_made_once_and_a_changed_setting_changes_no_review"),
    ("Keep as owed only where something is owed", J, '"allowed": "Accounts Manager",\n     "allow_self_approval": 1,\n     "workflow_builder_id": "action-7",\n     "condition": "(doc.amount_owed or 0) > 0"', '"allowed": "Accounts Manager",\n     "allow_self_approval": 1,\n     "workflow_builder_id": "action-7",\n     "condition": "True"',
     Z + "test_o7_nothing_owed_offers_no_step_and_treasurys_is_treasurys"),
    ("a review with no name is refused, never flagged", J, '"rule_name": "PP COF review names who owes it",\n   "record_type": "PP COF Variance Review",\n   "kind": "required_when",\n   "mode": "refuse"',
     '"rule_name": "PP COF review names who owes it",\n   "record_type": "PP COF Variance Review",\n   "kind": "required_when",\n   "mode": "flag"',
     "test_owed.Manifest.test_m4_whoever_may_write_a_review_notes_a_payment_while_it_is_owed"),
    ("the list has the amount's currency", J, '    "explanation",\n    "currency",\n    "owed_by"\n', '    "explanation",\n    "owed_by"\n',
     "test_owed.Manifest.test_m5_the_list_is_the_three_roles_that_report_on_a_review"),
    ("a review nobody decided is named too", C, '                        (None, "is for a cancelled close: accept it, do not keep it as owed.")):', "                        ):",
     Z + "test_o15_a_new_count_that_adds_up_says_so_of_a_review_nobody_decided_too"),
    # 0.7: nothing out of the safe, or into it, twice
    ("what is bagged is off what to bank", C, '"bank_now": max(to_bank - waiting, ZERO)', '"bank_now": max(to_bank, ZERO)',
     B + "Bagged.test_w1_what_is_bagged_is_not_asked_for_again"),
    ("the next banking expects what is not bagged", S, 'day.get("bank_now" if cof.money(day.get(cof.SINCE_0_7)) else "to_bank")', 'day.get("to_bank")',
     B + "Bagged.test_w1_what_is_bagged_is_not_asked_for_again"),
    ("a cancelled banking waits for nobody", C, '        if banking_cancelled(b) or not money(', "        if not money(",
     B + "Bagged.test_w2_a_cancelled_banking_is_to_bank_again"),
    ("a site not yet updated is sent no field it lacks", S, ' if cof.SINCE_0_7 in d else {})})', " if True else {})})",
     B + "NotYetUpdated.test_u1_a_site_on_the_listed_version_keeps_its_to_bank_and_is_told"),
    ("a banking the last day held goes out whatever its date", C, ' or b.get("name") in seen', "", B + "Collected.test_c4_a_day_the_retailer_moved_on_after_the_crew_came"),
    ("one handed over since the last day closed too", C, ' or str(b.get("modified") or "") > saved', "",
     B + "Collected.test_c5_before_the_update_a_bag_that_waited_goes_out_on_the_next_day"),
    ("one gone before the last count is never taken out again", C, 'str(b.get("modified") or "") > saved', "True",
     B + "Collected.test_c6_before_the_update_one_a_day_closed_short_by_is_never_taken_out_again"),
    ("one another safe day counted never goes out again", C, "        if counted - later:\n            continue\n", "",
     B + "Collected.test_c2_the_date_put_right_after_a_safe_day_counted_it"),
    ("one a later safe day counted was still in this one", C, "        if counted - later:", "        if counted:",
     B + "Collected.test_c8_an_older_safe_day_reopened_after_later_ones_closed"),
    ("a line that waits is no line that counted", C, ' and r.get("source_row") != WAITS:', ":", B + "Collected.test_c1_the_date_left_as_it_was"),
    ("a safe day's own banking is after its count", C, ' or b.get("safe_day") == day or', " or", B + "Collected.test_c7_a_safe_day_reopened_after_its_own_bag_went_the_same_evening"),
    ("a later safe day's banking too", C, ' or b.get("safe_day") in later:', ":", B + "Collected.test_c8_an_older_safe_day_reopened_after_later_ones_closed"),
    ("one handed over after this day is still in it", C, "not banking_gone(b) or on > date:", "not banking_gone(b):",
     B + "Collected.test_c3_a_date_after_the_safe_day_is_still_in_the_safe"),
    ("a close counted again adds no cash", C, 'ZERO if c["name"] in again else r.get("closing_amount")', 'r.get("closing_amount")',
     B + "CountedAgain.test_r1_after_its_safe_day_closed_it_is_not_added_a_second_time"),
    ("nor its other methods", C, '        if c["name"] in again:\n            continue\n', "", B + "CountedAgain.test_r1_after_its_safe_day_closed_it_is_not_added_a_second_time"),
    ("nor its expenses", S, 'for c in day["closes"] if c.get("name") not in again}', 'for c in day["closes"]}',
     B + "CountedAgain.test_r1_after_its_safe_day_closed_it_is_not_added_a_second_time"),
    ("a close counted again is dated by its first", C, "for x in (c, *old)]) > date", "for x in (c,)]) > date", B + "CountedAgain.test_r2_before_its_safe_day_closed_it_is_that_days"),
    ("a later day's close is not this day's", C, "]) > date:\n            continue\n", "]) > date:\n            pass\n", B + "CountedAgain.test_r4_a_late_first_close_is_still_the_next_days"),
    ("no figure on an audit nobody can work out", S, 'worked["expected"] if not why else None', 'worked["expected"] if not why else expected',
     B + "Audited.test_a1_while_an_earlier_day_is_open_the_safe_is_not_compared"),
    ("cash in a second currency is not in the safe", S, "cash - set(other)", "cash", B + "SecondCurrency.test_d1_dollars_are_listed_apart_in_their_own_currency"),
    ("the till's own cash always is", C, " and (profile, mode) not in defaults:", ":", B + "SecondCurrency.test_d3_the_tills_own_cash_is_the_stores_money_whatever_the_close_names"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s65-canary-")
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
