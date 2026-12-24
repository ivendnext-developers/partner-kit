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
W = "test_retailer_steps.Steps."
CP, K = "coupons.py", "test_coupons.CouponTest."

CANARIES = [
    ("the press's signature is checked", S, "        if not secrets or all(spf.verify(ts, sig, raw, s.decode()) for s in secrets):",
     "        if not secrets:", T + "test_s1_a_press_signed_with_another_secret_or_too_old_is_refused_before_any_read"),
    ("a stale press is refused", D, " or abs((now or time.time()) - int(ts)) > SKEW_S:", ":",
     T + "test_s1_a_press_signed_with_another_secret_or_too_old_is_refused_before_any_read"),
    ("one funding a press", D, '    if len(ctx["records"]) != 1:', '    if not ctx["records"]:',
     T + "test_s2_a_press_on_anything_but_one_funding_is_refused_before_any_read"),
    ("only fundings are pressed", D, ' or rec.get("doctype") != (kind or FUNDING) or not isinstance', " or not isinstance",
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
    ("a claim sent stays as sent", S, "            if spf.finished(have):\n                return have, f",
     "            if False:\n                return have, f", T + "test_s5_a_claim_sent_stays_as_sent"),
    ("no claim before the promotion ends", S, "        elif ended and agreed:", "        elif agreed:",
     T + "test_s7_a_running_promotion_has_its_results_and_no_claim_yet"),
    ("no claim on proposed terms", S, "        elif ended and agreed:", "        elif ended:",
     T + "test_s8_proposed_terms_make_no_claim_and_say_so"),
    ("returns are left out of the promotion's rows", S, 'SOLD + [["is_return", "=", 0], [ROW, "promotion_name"', 'SOLD + [[ROW, "promotion_name"', T + "test_s10_the_promotions_rows_are_the_tills_in_its_dates_returns_left_out"),
    ("a till's day close is not counted twice", S, 'INVOICED = [["docstatus", "=", 1], ["is_consolidated", "=", 0]]',
     'INVOICED = [["docstatus", "=", 1]]', T + "test_s10_the_promotions_rows_are_the_tills_in_its_dates_returns_left_out"),
    ("the results are at the promotion's stores", S, ' + ([[line, "warehouse", "in", near]] if near else [])', "",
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
    ("stores in two currencies make no figures", S, "        if len(kept) != 1:", "        if False:", T + "test_s10c_stores_in_two_currencies_make_no_figures"),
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
    ("the lift's number stays hidden", MJ, '"description": "The lift as a number, for a partner\'s report or a sort (Promotions by lift): 0 when nothing sold in the days before. Lift in units says it in words.",\n     "hidden": 1',
     '"description": "The lift as a number, for a partner\'s report or a sort (Promotions by lift): 0 when nothing sold in the days before. Lift in units says it in words."',
     MF + "test_the_lift_reads_in_words"),
    ("our own promotion is marked", MJ, '"label": "Our own promotion"', '"label": "Proposed"',
     MF + "test_our_own_promotion_is_marked_so_not_proposed"),
    ("the money comes first", MJ, '"promotion",\n    "units",\n    "promo_units",\n    "sales",', '"promotion",\n    "sales",\n    "units",\n    "promo_units",',
     MF + "test_the_results_list_shows_the_money_first"),
    ("a site not yet updated keeps its answers", D, "        if k in NEWER and k not in doc:\n            continue\n", "",
     C + "Results.test_a_site_not_yet_updated_keeps_its_answers"),
    ("the words field is never blank on a site that has it", MJ, 'since this field came.",\n     "default": "Press Work out"', 'since this field came."',
     MF + "test_the_lift_reads_in_words"),
    ("the press writes the words", D, '"lift", "lift_words", "forecast_units",', '"lift", "forecast_units",',
     C + "Results.test_the_lift_in_words"),
    ("the lift's number is not a results column", MJ, '"margin",\n    "lift_words",\n    "supplier",',
     '"margin",\n    "lift_words",\n    "lift",\n    "supplier",', MF + "test_the_results_list_shows_the_money_first"),
    ("a site not yet updated says No change", D, "        if k in NEWER and k not in doc:\n            continue\n", "",
     T + "test_s4b_a_site_not_yet_updated_still_says_no_change"),
    # 0.4: which sales count, the units on the promotion, our own promotion's status, the list by lift
    ("a delivery is not a second sale", S, 'SOLD = [["docstatus", "=", 1], ["transaction_mode", "not in", list(spf.NOT_A_SALE)]]',
     'SOLD = [["docstatus", "=", 1]]', T + "test_s10_the_promotions_rows_are_the_tills_in_its_dates_returns_left_out"),
    ("the invoice of a till's delivery is not a third", S, 'if not r.get("sales_order") or r["sales_order"] not in tills]', "if True]",
     T + "test_s17_the_invoice_of_a_tills_delivery_is_not_a_second_sale"),
    ("a replaced order is taken out", S, '        gone_or_replaced = gone | set(moved["out"])', '        gone_or_replaced = gone',
     T + "test_s18_a_changed_order_counts_once_as_it_was_last_changed"),
    ("what is taken out is taken off", D, "            sign = -1\n", "            sign = 1\n",
     T + "test_s18_a_changed_order_counts_once_as_it_was_last_changed"),
    ("an order changed after the end counts where it was placed", S, '{k: set(moved[k]) - gone for k in ("during", "before")}', '{"during": set(), "before": set()}',
     T + "test_s18b_an_order_changed_after_the_promotion_ended_counts_where_it_was_placed"),
    ("a cancelled order drops out", D, "    return gone | {_text", "    return set() and {_text",
     T + "test_s19_a_cancelled_order_drops_out_with_its_return"),
    ("a cancelled order is not taken back twice", S, 'if x.get("parent") not in gone_or_replaced and (', "if (",
     T + "test_s19_a_cancelled_order_drops_out_with_its_return"),
    ("a return of a sale not counted takes nothing", S, "during[0] <= (spf._date(x.get(\"day\")) or datetime.date.min) <= during[1])]", "True)]",
     T + "test_s9_units_returned_are_taken_off_the_claim"),
    ("a line below the promotion's price claims nothing", D, '                or not priced_by_the_promotion(r, _num(r.get("discount"))):',
     "                or False:", T + "test_s20_a_line_sold_below_the_promotions_price_claims_nothing"),
    ("a row counts with its own line alone", D, '        if not isinstance(r, dict) or int(_num(r.get("line"))) != int(_num(r.get("idx"))) \\',
     "        if not isinstance(r, dict) \\", C + "Counted.test_a_row_counts_with_its_own_line_once_a_sale"),
    ("a price typed below the list is the line's list", D, "        listed = typed\n", "        pass\n",
     C + "Counted.test_a_line_at_the_promotions_own_price"),
    ("a return of a line never claimed takes nothing", D, '            if not priced_by_the_promotion(line, _num(r.get("discount"))):', "            if False:", C + "Returned.test_a_line_the_promotion_did_not_price_takes_nothing_back"),
    ("an order cancelled in part stays", D, "if units > 0.0005}", "if False}",
     C + "Counted.test_an_order_cancelled_whole_goes_with_its_return_and_one_cancelled_in_part_stays"),
    ("the units on the promotion are the claim's", D, '            "promo_units": claim["units"],', '            "promo_units": _r(units),',
     C + "Results.test_the_results_and_the_lift"),
    ("our own promotion's status says so", S, "            status = spf.OWN_STATUS", "            pass",
     T + "test_s8c_our_own_promotions_status_says_so_on_a_site_that_has_it"),
    ("a site on an earlier version gets no status it lacks", S, ' and "promo_units" in doc:', ":",
     T + "test_s8b_our_own_promotion_has_its_results_and_never_a_claim"),
    ("a quotation is no order", S, '[["transaction_mode", "=", "Order"], ["name", "in", c]]', '[["name", "in", c]]',
     T + "test_s18c_an_order_made_from_a_quotation_after_the_end_is_not_the_promotions"),
    ("only an order replaces an order", S, '["is_return", "=", 0], ["transaction_mode", "=", "Order"],\n                          [PREVIOUS',
     '["is_return", "=", 0],\n                          [PREVIOUS', T + "test_s18d_only_orders_replace_orders_and_only_since_the_days_before"),
    ("a return of a sale is no cancelled order", S, '["is_return", "=", 1], ["transaction_mode", "=", "Order"],', '["is_return", "=", 1],',
     T + "test_s18d_only_orders_replace_orders_and_only_since_the_days_before"),
    ("an order counts in the days before too", S, '{k: set(moved[k]) - gone for k in ("during", "before")}',
     '{"during": set(moved["during"]) - gone, "before": set()}', T + "test_s18b_an_order_changed_after_the_promotion_ended_counts_where_it_was_placed"),
    ("every address stays under the site's limit", S, "SHAPE_BYTES = 700 ", "SHAPE_BYTES = 2000", T + "test_s21_every_address_stays_under_the_sites_limit"),
    ("a long list of stores is not sent", S, "STORES_BYTES = 400 ", "STORES_BYTES = 40000", T + "test_s21_every_address_stays_under_the_sites_limit"),
    ("a store that is not the promotion's is cut", S, 'if r.get("store") in stores]', "if True]", T + "test_s22_a_long_list_of_stores_is_cut_from_the_answer"),
    ("a claim is worked out again before it is sent", S, "moved, fresh = abs(was - now) >= 0.005,", "moved, fresh = False,",
     T + "test_s24_a_claim_that_moved_stays_in_draft_with_the_new_figures_and_the_next_press_sends_it"),
    ("a claim at its cap is sent at one press", S, "moved, fresh = abs(was - now) >= 0.005,", 'moved, fresh = spf.changed(have, body, spf.CLAIM_FIGURES, ("lines",)),',
     T + "test_s25_a_claim_at_its_cap_is_sent_with_its_lines_brought_up_to_date"),
    ("the lines sent are the ones checked", S, "first, last = ({**body, spf.MARK: None}, {}) if", "first, last = ({spf.MARK: None}, {}) if", T + "test_s25_a_claim_at_its_cap_is_sent_with_its_lines_brought_up_to_date"),
    ("a claim already sent is not sent again", S, "        if spf.finished(have):\n            again",
     "        if False:\n            again", T + "test_s26_pressed_twice_the_second_says_nothing_changed"),
    ("a cut-off send clears its mark", S, "            if e.kind != STALE:     # a save meanwhile", "            if False:     # a save meanwhile",
     T + "test_s27_a_press_cut_off_half_way_leaves_no_mark_and_the_next_one_sends"),
    ("Work out clears a mark left behind", S, '            if not have.get("checked_move") and not have', "            if not have",
     T + "test_s27c_a_mark_left_behind_is_cleared_by_the_next_press_of_either_button"),
    ("a moved claim clears a mark left behind", S, 'if moved:\n                door.update(spf.CLAIM, have["name"], {**body, "checked_move": None, spf.MARK: None, "modified": have.get("modified")}', 'if moved:\n                door.update(spf.CLAIM, have["name"], {**body, "modified": have.get("modified")}',
     T + "test_s27c_a_mark_left_behind_is_cleared_by_the_next_press_of_either_button"),
    ("a press never writes over someone's save", S, 'spf.MARK: spf.SENT_AS,\n                                                  "modified": marked.get("modified")}',
     'spf.MARK: spf.SENT_AS}', T + "test_s28_someone_saving_the_claim_meanwhile_stops_the_send"),
    ("Work out never writes over a save meanwhile", S, 'spf.MARK: None, "modified": have.get("modified")},\n                        timeout=t.left(SAVE_S))',
     'spf.MARK: None},\n                        timeout=t.left(SAVE_S))', W + "test_b12_work_out_never_writes_over_the_check_made_meanwhile"),
    ("a save meanwhile is said", S, "            if e.kind == STALE:\n                return 200", "            if False:\n                return 200",
     W + "test_b12_work_out_never_writes_over_the_check_made_meanwhile"),
    ("the period is a term", D, '"period_from", "period_to", "basis", "rate", "cap")     # 0.6', '"basis", "rate", "cap")     # 0.6',
     W + "test_b5b_a_new_rate_cap_or_period_at_the_same_amount"),
    ("a press in Draft clears the mark of a claim reopened", S, "({**body, spf.MARK: None}, {}) if", "(body, {}) if",
     W + "test_c3b_reopened_and_pressed_in_draft_it_is_not_taken_for_sent"),
    ("a double click is told so", S, "                return (TWICE, \"info\") if twice else (CHANGED, \"warning\")", "                return CHANGED, \"warning\"",
     T + "test_s28a_a_double_click_never_says_the_claim_was_not_sent"),
    ("the mark never writes over a save meanwhile", S, '{**first, "checked_move": spf.SEND_MOVE, "modified": have.get("modified")}',
     '{**first, "checked_move": spf.SEND_MOVE}', T + "test_s28b_a_save_while_the_press_reads_stops_it_moved_or_not"),
    ("new figures never write over a save meanwhile", S, 'if moved:\n                door.update(spf.CLAIM, have["name"], {**body, "checked_move": None, spf.MARK: None, "modified": have.get("modified")}',
     'if moved:\n                door.update(spf.CLAIM, have["name"], {**body, "checked_move": None, spf.MARK: None}', T + "test_s28b_a_save_while_the_press_reads_stops_it_moved_or_not"),
    ("the funding follows its claim", S, "spf.RESULTS, (\"clashes\",)) or status != funding.get(\"status\")) and t.rest()", "spf.RESULTS, (\"clashes\",)) and False) and t.rest()",
     T + "test_s24_a_claim_that_moved_stays_in_draft_with_the_new_figures_and_the_next_press_sends_it"),
    ("terms no longer agreed send nothing", S, "        elif send:\n", "        elif False:\n",
     T + "test_s29_no_claim_to_send_says_why_and_writes_nothing"),
    ("a retailer's own workflow is told so", S, "            if e.kind in NO_STEP and draft:", "            if False:",
     T + "test_s30_a_retailers_own_workflow_keeps_its_step"),
    ("the claim's button has its own secret", S, 'SEND: oneshop.value(conf, "IVN_SEND_SECRET")', 'SEND: one["IVN_WORK_SECRET"]',
     T + "test_s31_each_button_has_its_own_secret_and_record"),
    ("an unset secret signs nothing", S, "[self.secrets[sub].encode()] if self.secrets[sub] else []", "[self.secrets[sub].encode()]",
     T + "test_s31_each_button_has_its_own_secret_and_record"),
    ("Check and send is on a claim", S, 'SEND: (spf.CLAIM, "Supplier claim"', 'SEND: (spf.FUNDING, "Supplier claim"',
     T + "test_s31_each_button_has_its_own_secret_and_record"),
    ("a send out of time writes nothing", S, "        if t.rest() < SAVE_FROM:\n            return LATE, \"warning\"\n        try:\n            if moved:",
     "        try:\n            if moved:", T + "test_s32_out_of_time_sends_nothing"),
    ("a sent claim is said even when the funding will not save", S, "            except TenantError:\n                pass\n        if moved:",
     "            except ZeroDivisionError:\n                pass\n        if moved:", T + "test_s34_a_funding_that_will_not_save_never_hides_that_the_claim_was_sent"),
    ("no person takes the step to Sent", MJ, ' and (doc.modified_by or \\"\\").lower().endswith((\\"@integration.example\\", \\"@integration.invalid\\"))', "",
     MF + "test_no_person_is_offered_the_unchecked_step_to_sent"),
    ("the list by lift sorts by the number", MJ, '"order_by": "lift desc"', '"order_by": "lift_words desc"',
     MF + "test_promotions_by_lift_sorts_by_the_number_and_shows_the_words"),
    # 0.6: a step the retailer added
    ("another amount than was checked is not sent", S, "        if not draft and moved:", "        if False:",
     W + "test_b2_goods_back_while_it_waits_hold_the_send_until_it_is_checked_again"),
    ("other terms than were checked are not sent", S, "        if not draft and spf.changed(have, body, spf.CLAIM_TERMS, ()):", "        if False:",
     W + "test_b5_another_supplier_or_another_way_to_pay_is_not_what_was_checked"),
    ("the supplier is a term", D, 'CLAIM_TERMS = ("supplier", ', "CLAIM_TERMS = (", W + "test_b5_another_supplier_or_another_way_to_pay_is_not_what_was_checked"),
    ("Work out leaves a claim at the retailer's step", S, "            if not spf.in_draft(have):    #", "            if False:    #",
     W + "test_b2_goods_back_while_it_waits_hold_the_send_until_it_is_checked_again"),
    ("its lines go with the step from the retailer's own", S, "{}) if spf.in_draft(have) else ({}, body)", "{}) if spf.in_draft(have) else ({}, {})",
     W + "test_b4_at_its_cap_it_is_sent_with_its_lines_brought_up_to_date"),
    ("a refused step from the retailer's own writes no figure", S, "{}) if spf.in_draft(have) else ({}, body)", "{}) if True else ({}, body)",
     W + "test_c5_sent_and_moved_on_before_the_update_it_has_no_mark_and_nothing_on_it_changes"),
    ("Work out says that the terms changed", S, "                if stands and not spf.changed(have, body, spf.CLAIM_TERMS, ()):", "                if stands:",
     W + "test_b5_another_supplier_or_another_way_to_pay_is_not_what_was_checked"),
    ("the rate is a term", D, '"basis", "rate", "cap")     # 0.6', '"basis", "cap")     # 0.6', W + "test_b5b_a_new_rate_cap_or_period_at_the_same_amount"),
    ("the cap is a term", D, '"basis", "rate", "cap")     # 0.6', '"basis", "rate")     # 0.6', W + "test_b5b_a_new_rate_cap_or_period_at_the_same_amount"),
    ("a second check is said", S, "            if e.kind in NO_STEP:               #", "            if False:               #",
     W + "test_b9_the_apps_row_left_out_of_the_retailers_step_and_a_second_check"),
    ("the service writes what the claim finished as", S, '"checked_move": None, spf.MARK: spf.SENT_AS,', '"checked_move": None,',
     W + "test_b1_the_button_sends_from_the_retailers_step_and_not_before_it"),
    ("a claim moved on after Sent is finished", D, " or (bool(claim.get(MARK)) and not in_draft(claim))", "",
     W + "test_c1_moved_on_after_sent_it_stays_sent"),
    ("a claim reopened is not finished", D, "bool(claim.get(MARK)) and not in_draft(claim)", "bool(claim.get(MARK))",
     W + "test_c4_reopened_on_the_workflow_as_it_ships_one_press_sends_it"),
    ("Work out clears the mark of a claim reopened", S, ' and not have.get(spf.MARK) and not spf', " and not spf",
     W + "test_c3_reopened_on_a_workflow_that_leaves_the_mark"),
    ("the way out is said", S, '            again = "" if have["workflow_state"] in (spf.SENT, spf.AGREED) else', '            again = "" if True else',
     W + "test_c3_reopened_on_a_workflow_that_leaves_the_mark"),
    ("a double click at the retailer's step", S, "                twice = spf.finished(have) or", "                twice =",
     W + "test_b6_sent_twice_and_a_double_click"),
    ("the button stays in a step of the retailer's", MJ, '"operator": "!=",\n     "value": "PP SPF Sent"', '"operator": "=",\n     "value": "PP SPF Draft"',
     MF + "test_the_buyer_alone_checks_and_sends_a_claim_until_it_is_sent"),
    ("the role has a plain name", MJ, '    "PP SPF Promotions": "Promotions",\n', "", MF + "test_what_a_person_reads_names_no_code"),
    # 0.7: a coupon's results
    ("a sale's coupon rows are added up in one line for the sale", S, '                         group_by=", ".join(x for _k, x in by), most=most and most + 1)',
     '                         group_by=", ".join([x for _k, x in by] + [_c(USED, "name")]), most=most and most + 1)', K + "test_a_coupon_on_three_lines_is_one_use_and_the_sale_counts_once"),
    ("only this coupon's rows", S, '[USED, "coupon_name", "=", coupon]] + days', '] + days', K + "test_only_this_coupon_in_these_days"),
    ("a hand-over and a quotation are not uses", S, 'SOLD + [["is_return", "=", 0], [USED,', '[["docstatus", "=", 1], ["is_return", "=", 0], [USED,', K + "test_an_order_changed_twice_and_handed_over_counts_once_as_it_is_now"),
    ("a replaced order does not count", CP, "        if name in replaced:\n            continue\n", "", K + "test_an_order_changed_twice_and_handed_over_counts_once_as_it_is_now"),
    ("a changed order's coupon rows are worked out again", S, ' | {n for n, s in counted.items() if s["inside"] and len(s["chain"]) > 1}', "", K + "test_an_order_changed_twice_and_handed_over_counts_once_as_it_is_now"),
    ("a row is found on the order it was written on", CP, '        while _text(origin.get("source")) in mine', '        while False and _text(origin.get("source")) in mine', K + "test_a_line_dropped_from_the_order_takes_its_cut_with_it"),
    ("goods brought back take their part of the cut", CP, ' - back.get(_text(x.get("name")), 0.0), 0.0)', ", 0.0)", K + "test_part_of_a_line_brought_back_weeks_later"),
    ("goods brought back come off the sales", S, '                kept[r["against"]]["sales"] += spf._num(r.get("sales"))', "                pass", K + "test_part_of_a_line_brought_back_weeks_later"),
    ("a canceled order does not count", S, "for n, s in counted.items() if n not in gone}", "for n, s in counted.items()}", K + "test_an_order_canceled_whole_does_not_count_and_one_canceled_in_part_does"),
    ("an order counts on the day it was first placed", CP, "        first = by_name[chain[-1]]", "        first = {**by_name[chain[-1]], \"day\": s[\"day\"]}", K + "test_an_order_counts_in_the_week_it_was_first_placed_whenever_it_was_changed"),
    ("an order placed before the days is not theirs", CP, 'first["previous"] not in older and ', "", K + "test_an_order_counts_in_the_week_it_was_first_placed_whenever_it_was_changed"),
    ("a quotation is no order", S, 'coupons.unknown_orders(every), [["transaction_mode", "=", "Order"]], t)', "coupons.unknown_orders(every), [], t)", K + "test_an_order_made_from_a_quotation_is_a_first_order"),
    ("the share is of the coupons given out in the days", CP, '"used": len(given & used)', '"used": len(used)', K + "test_what_became_of_the_coupons_the_tills_gave_out"),
    ("a use after the days counts in the share", S, "every = list({(r.get(\"name\"), r.get(\"serial\"), r.get(\"store\")): r for r in sales + changed + later}.values())",
     "every = list({(r.get(\"name\"), r.get(\"serial\"), r.get(\"store\")): r for r in sales + changed}.values())", K + "test_what_became_of_the_coupons_the_tills_gave_out"),
    ("a mark that names a return is not a use", CP, '"back": sum(m in returns for m in rest)', '"back": 0', K + "test_what_became_of_the_coupons_the_tills_gave_out"),
    ("a coupon spent on a canceled order is told apart", S, ", set(marked) | (set(counted) - set(kept))))", ", set(marked)))", K + "test_what_became_of_the_coupons_the_tills_gave_out"),
    ("a coupon with no serial numbers has no share", S, "follow, why = bool(serials) and numbered and not many", "follow, why = bool(serials) and not many", K + "test_a_coupon_with_no_serial_numbers_that_a_promotion_gives_out"),
    ("a coupon never given out says so", S, "        if given or any(spf._num(r.get(\"n\")) for r in ledger):", "        if True:", K + "test_a_coupon_the_tills_never_gave_out_says_not_counted"),
    ("too many sales are not added up in part", S, "        if len(sales) > coupons.MOST_SALES:", "        if False:", K + "test_too_many_sales_says_choose_fewer_days_and_writes_nothing"),
    ("too many uses since leave the share out", S, "            if max(len(later), len(marks)) > coupons.MOST_LATER:", "            if False:", K + "test_too_many_uses_since_leaves_the_share_out"),
    ("too many given out leave the share out", S, "follow, why = bool(serials) and numbered and not many", "follow, why = bool(serials) and numbered", K + "test_too_many_given_out_keeps_the_sales_and_leaves_the_share_out"),
    ("a long list of stores is read in parts", S, "at = [w for c in chunks(stores) if c for", "at = [w for c in [stores] if c for", K + "test_a_long_list_of_sales_and_stores_stays_under_a_customers_sites_address_limit"),
    ("an unchanged coupon result writes nothing", S, '        if not spf.changed(doc, new, coupons.FIGURES, ("stores",)):', "        if False:", K + "test_pressed_again_writes_nothing_until_something_moves"),
    ("two currencies are not added up", CP, "    one = len(set(money.values())) <= 1", "    one = True", K + "test_two_currencies_are_by_store_and_not_added_up"),
    ("only this coupon's cut comes off with goods brought back", S, '[["name", "in", c], [USED, "coupon_name", "=", coupon]]', '[["name", "in", c]]', K + "test_two_coupons_on_one_sale_each_have_the_whole_sale"),
    ("a canceled sale gave no coupon out", S, 'given_out = [["docstatus", "=", 1], [GIVEN,', 'given_out = [[GIVEN,', K + "test_what_became_of_the_coupons_the_tills_gave_out"),
    ("a coupon result changed meanwhile is not written over", S, '"%Y-%m-%d %H:%M:%S"), "modified": doc.get("modified")}', '"%Y-%m-%d %H:%M:%S"), "modified": door.doc(coupons.RESULT, name)["modified"]}', K + "test_a_press_out_of_time_and_a_change_meanwhile_write_nothing"),
    ("a coupon result is pressed alone on its own route", S, "COUPON: (coupons.RESULT, ", "COUPON: (spf.FUNDING, ", K + "test_the_press_is_signed_with_its_own_secret_and_is_on_a_coupon_result"),
    ("the coupon and the days are fixed once worked out", MJ, '"label": "To",\n     "reqd": 1,\n     "in_list_view": 1,\n     "description": "Save, then press Work out. For other days, or another coupon, add another result.",\n     "read_only_depends_on": "eval:doc.worked_out_at"',
     '"label": "To",\n     "reqd": 1,\n     "in_list_view": 1,\n     "description": "Save, then press Work out. For other days, or another coupon, add another result."', MF + "test_a_coupon_result_is_the_teams_to_ask_and_the_services_to_fill"),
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
