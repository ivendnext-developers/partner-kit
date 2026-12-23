#!/usr/bin/env python3
"""S61's canaries: each test that guards a retailer's secret or key, a line paid once, the lines counted (submitted, the
company's, up to the date, never the till day's combined invoice), the share, the cent, the 500-line cap, the second
check before a payout is marked paid, an edit never written over, or the service's words must go RED when that check is
removed. For each mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs the one test
named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and the
mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is
S16's, by way of S44's.

    python3 samples/s61_consignment_payouts/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T, M, R, S, C = "test_service.ServiceTest.", "test_many_shops.ManyShops.", "test_rules.", "service/app.py", "consign.py"
U, V, W = "test_supplier.SupplierService.", "test_supplier.", "test_supplier.ThriftUnchanged."
F = "test_supplier.SupplierFolds."
B, D, E = "test_retailer_steps.AStepBeforePaid.", "test_retailer_steps.AStepAfterPaid.", "test_retailer_steps.TheRest."
G = "test_retailer_steps.WhatWasPaidBefore."
O, P, A = "test_orders.AnOrderIsPaidOnce.", "test_orders.WhatAnEarlierVersionPaid.", "test_orders.EveryAddress."

CANARIES = [
    ("the signature is checked", S, "        if not secrets or all(consign.verify(ts, sig, raw, s) for s in secrets):",
     "        if not secrets:", T + "test_s17_each_button_takes_only_its_own_secret_and_a_bad_signature_is_refused"),
    ("each button its own secret", S, 'name = consign.HOOK if sub == "hook" else f"{self.app}:sub:{sub}"',
     'name = consign.HOOK if sub == "hook" else f"{self.app}:sub:work"',
     M + "test_each_button_has_its_own_secret"),
    ("a 417 is a rights problem only by its kind", S, " or (e.code == 417 and e.kind in RIGHTS_KINDS)", " or e.code == 417",
     T + "test_s14b_another_417_is_not_called_a_rights_problem_and_a_long_timestamp_is_refused"),
    ("a long timestamp is refused", C, " and len(ts) <= 20)", ")",
     T + "test_s14b_another_417_is_not_called_a_rights_problem_and_a_long_timestamp_is_refused"),
    ("a press before the site's key arrives is answered in words", S,
     "        if door is None:\n            return 200, _warning(NOT_SET_UP)\n", "",
     M + "test_a_press_before_connect_again_is_answered_in_words_and_writes_nothing"),
    ("a refused user is named in words", S, "            if e.code in (401, 403) or (e.code == 417 and e.kind in RIGHTS_KINDS):", "            if False:",
     T + "test_s14_the_apps_user_refused_by_the_site_is_said_in_words"),
    ("the consignor's share only is read", S, 'CONSIGNOR_READ = ["name", "share", "since"]', 'CONSIGNOR_READ = ["name", "share", "since", "phone"]',
     T + "test_s2_the_reads_ask_only_for_the_consignors_items_and_submitted_or_cancelled_sales"),
    ("only a submitted line", C, 'if head.get("docstatus") != 1 or head.get("company")', 'if head.get("company")',
     R + "WorkOut.test_only_a_submitted_line_of_the_company_on_or_before_the_date"),
    ("only the payout's company", C, ' or head.get("company") != company or day > up_to', " or day > up_to",
     T + "test_s1_work_out_writes_the_owed_lines_and_totals"),
    ("only up to the date", C, " or day > up_to or (since and day < since)", " or (since and day < since)",
     T + "test_s1_work_out_writes_the_owed_lines_and_totals"),
    ("never before Consigned since", C, " or (since and day < since)", "", R + "WorkOut.test_a_sale_before_consigned_since_is_never_theirs"),
    ("the service passes Consigned since", S, 'consign.date_of(con.get("since")), terms=', 'None, terms=',
     T + "test_s1_work_out_writes_the_owed_lines_and_totals"),
    ("never the till day's combined invoice", C, ' \\\n                or (typ == "Sales Invoice" and head.get("is_consolidated")) or ', " or ",
     T + "test_s1_work_out_writes_the_owed_lines_and_totals"),
    ("a held line is never taken again", C, "        if key in holds or amount is None:", "        if amount is None:",
     T + "test_s3_a_line_another_payout_holds_is_left_and_a_cancelled_payouts_is_taken"),
    ("a cancelled payout holds nothing", C, " or st == CANCELLED:", ":", T + "test_s9_a_paid_payout_cancelled_frees_its_lines"),
    ("a payout is no hold on itself", C, " or p == this or", " or", T + "test_s4_pay_marks_it_paid_once_every_line_is_checked"),
    ("a paid hold wins over a draft's", C, "        if k not in out or st == PAID:", "        if k not in out:",
     R + "Holds.test_a_paid_payout_wins_over_a_draft_holding_the_same_line"),
    ("only a cancelled sale's balance is settled", C, '        if not head or (head.get("docstatus") != 2 and not ordered):', "        if not head:",
     R + "WorkOut.test_a_held_line_is_left_and_a_cancelled_sale_settles_its_paid_balance_once"),
    ("a balance of 0 is settled", C, "        if part == 0:\n            continue\n", "",
     R + "WorkOut.test_a_held_line_is_left_and_a_cancelled_sale_settles_its_paid_balance_once"),
    ("taken back negative", C, '"sale_amount": -sold,', '"sale_amount": sold,',
     T + "test_s10_a_sale_cancelled_after_its_payout_was_paid_is_taken_back_once"),
    ("a correction when the payout that paid was cancelled", C, '"kind": TAKEN_BACK if part > 0 else CORRECTION,', '"kind": TAKEN_BACK,',
     T + "test_s21_a_take_back_paid_then_its_payout_cancelled_is_corrected_once"),
    ("only the consignor's own paid payouts", S, 'consign.PAYOUT, ["*"], [["consignor", "=", consignor]], timeout=self.left(t0))]',
     'consign.PAYOUT, ["*"], [], timeout=self.left(t0))]',
     T + "test_s22_after_an_item_moves_its_paid_sale_is_taken_back_from_the_consignor_who_was_paid"),
    ("a payout settles only its own company's paid lines", S, '\n                    and r.get("company") == p.get("company")}', "}",
     T + "test_s22b_a_paid_payout_of_another_company_is_never_settled_here"),
    ("the kept lines never stick below zero", S, " and consign.totals(rows[:n])[1] < 0:", " and False:",
     T + "test_s25_the_kept_lines_never_stick_below_zero"),
    ("Pay counts the lines it paid", S, '"lines_paid": len(p.get("lines") or []),\n', "\n",
     T + "test_s4_pay_marks_it_paid_once_every_line_is_checked"),
    ("a paid payout whose lines changed stops every work-out", S, "        if changed:", "        if False:",
     T + "test_s26_a_paid_payout_whose_lines_changed_stops_every_work_out_and_pay"),
    ("the count is compared", C, 'and have.get(p["name"], 0) != p["lines_paid"])', "and False)",
     T + "test_s26_a_paid_payout_whose_lines_changed_stops_every_work_out_and_pay"),
    ("no lines left is said as none", S, "max(0, len(rows) - n)", "len(rows) - n",
     T + "test_s1_work_out_writes_the_owed_lines_and_totals"),
    ("one draft a consignor", S, "        if others:                      # one open payout a consignor", "        if False:                      # one open payout a consignor",
     T + "test_s10_a_sale_cancelled_after_its_payout_was_paid_is_taken_back_once"),
    ("Pay clears the consignor's owed figures", S, '"owed": 0, "owed_sales": 0, "owed_payout": ""', '"owed_note": 0',
     "test_service.OweTest.test_o7_paying_the_payout_clears_the_consignors_owed_figures"),
    ("a moved item's paid line is held for good", S, '"sale_row", keys, t0, parent=consign.PAYOUT) if keys else []',
     '"sale_line", ["-"], t0, parent=consign.PAYOUT) if keys else []',
     T + "test_s23_a_paid_line_moved_to_another_consignor_is_never_paid_again"),
    ("the item's own share", C, 'shares[code] = share_of((it or {}).get("share")) or own', "shares[code] = own",
     T + "test_s1_work_out_writes_the_owed_lines_and_totals"),
    ("a share outside 0 to 100 refused", C, "    if d is None or d < 0 or d > 100:", "    if d is None:",
     R + "Share.test_a_share_outside_0_to_100_or_not_a_number_is_refused"),
    ("to the cent, half away from zero", C, "return (amount * share / 100).quantize(CENT, rounding=ROUND_HALF_UP)", "return (amount * share / 100).quantize(CENT, rounding=ROUND_HALF_EVEN)",
     R + "Part.test_to_the_cent_half_away_from_zero_a_return_the_same_negative"),
    ("money is exact", C, "        d = Decimal(str(v))", "        d = Decimal(v)", R + "Part.test_money_is_exact_never_a_float_rounding"),
    ("at most 500 lines", S, "        n = consign.MOST_LINES\n", "        n = len(rows)\n",
     T + "test_s12_at_most_500_lines_oldest_first_and_the_rest_wait"),
    ("pay needs how and when", C, '    if not payout.get("paid_with") or not date_of(payout.get("paid_on")):', "    if False:",
     T + "test_s5_pay_refuses_without_how_and_when_it_was_paid"),
    ("pay needs the lock on", C, '    if not lock or not lock.get("enabled") or lock.get("mode") != "refuse":', "    if not lock:",
     T + "test_s6_pay_refuses_while_the_lock_is_off"),
    ("a line twice on one payout", C, "    if len(set(keys)) != len(keys) or not all(keys):", "    if not all(keys):",
     T + "test_s7_pay_refuses_a_line_edited_by_hand_or_a_total_that_is_not_the_sum"),
    ("pay refuses a line another payout holds", C, "        if r.get(\"kind\") in (SALE, RETURN) and _row(r) in holds:",
     "        if False:", T + "test_s24_pay_refuses_a_line_another_consignors_payout_took_meanwhile"),
    ("pay compares every line", C, "        if not all(_same(r.get(f), want.get(f), f) for f in COMPARED):", "        if False:",
     T + "test_s7_pay_refuses_a_line_edited_by_hand_or_a_total_that_is_not_the_sum"),
    ("pay needs the line still owed", C, "        if not want:", "        if False:",
     T + "test_s11_a_sale_cancelled_before_pay_stops_the_pay"),
    ("pay checks the totals", C, "    if total is None or total.quantize(CENT) != part or sales is None or sales.quantize(CENT) != sold:",
     "    if total is None or sales is None:",
     T + "test_s7_pay_refuses_a_line_edited_by_hand_or_a_total_that_is_not_the_sum"),
    ("pay refuses a negative total", C, '    if part < 0:\n        return ("What is taken back', '    if False:\n        return ("What is taken back',
     T + "test_s10_a_sale_cancelled_after_its_payout_was_paid_is_taken_back_once"),
    ("only a draft is paid", C, "    if not is_open(payout):", "    if False:",
     R + "PayCheck.test_a_paid_or_cancelled_payout_is_never_paid_again"),
    ("a paid payout is never worked out or paid again", S, "        if not consign.is_open(p):", "        if False:",
     D + "test_c1_it_stays_paid"),
    ("a work-out never writes over an edit", S, '"tax_total": float(tax), "modified": p.get("modified"),',
     '"tax_total": float(tax),', T + "test_s15_an_edit_meanwhile_is_never_written_over"),
    # 1.2.0: a supplier as consignor (test_supplier.py)
    ("cost terms pay the agreed cost", C, "            part, qty = cost_amount(units, unit_cost), float(units)",
     "            part, qty = payout_amount(amount, share), float(units)",
     U + "test_cost_terms_pay_the_units_at_the_price_valid_that_day"),
    ("the units in the stock unit", C, 'units = money(ln.get("stock_qty") if ln.get("stock_qty") not in (None, "") else ln.get("qty"))',
     'units = money(ln.get("qty"))', F + "test_a_case_of_24_is_paid_and_printed_as_24_units"),
    ("the line shows the units paid", C, "            part, qty = cost_amount(units, unit_cost), float(units)",
     "            part = cost_amount(units, unit_cost)", F + "test_a_case_of_24_is_paid_and_printed_as_24_units"),
    ("a cost to the cent, half away from zero", C, "    return (qty * unit_cost).quantize(CENT, rounding=ROUND_HALF_UP)",
     "    return (qty * unit_cost).quantize(CENT, rounding=ROUND_HALF_EVEN)", V + "CostOn.test_cost_amount_to_the_cent_half_away_from_zero"),
    ("a return priced on its sale's day", C, 'priced = date_of(ln.get("origin_date")) or date_of(head.get("origin_date")) or day', "priced = day",
     F + "test_a_return_is_priced_on_its_sales_day_not_its_own"),
    ("the window is on modified, which a submit rewrites", S, '        window = [["modified", ">=", floor.isoformat()]] if floor else []',
     '        window = [["creation", ">=", floor.isoformat()]] if floor else []', F + "test_a_draft_invoice_submitted_after_the_pay_is_owed_next_time"),
    ("an item named late is read in full", S, "                and str(r.get(\"modified\") or \"\")[:10] >= start.isoformat()}", "                and False}",
     F + "test_an_item_named_after_the_pay_brings_its_earlier_sales"),
    ("an old take-back still settles", S, "                   if r.get(\"parent\") in all_paid and (r.get(\"sale\")",
     "                   if r.get(\"parent\") in paid and (r.get(\"sale\")", F + "test_a_take_back_whose_paying_payout_is_old_never_flips"),
    ("every missing price named", C, "    if len(rows) > 1:", "    if False:", F + "test_the_refusals_name_what_to_add"),
    ("the latest valid from wins", C, "    top = max(s for s, _ in valid)", "    top = min(s for s, _ in valid)",
     V + "CostOn.test_the_latest_valid_from_on_the_day_wins"),
    ("a price each comes before one by the pack", C, "        valid.append(((-pack if pack > 1 else 0, start or datetime.date.min), rate))",
     "        valid.append(((0, start or datetime.date.min), rate))", V + "CostOn.test_the_price_each_comes_before_a_newer_one_by_the_ten"),
    ("the smallest pack's where there is no price each", C, "-pack if pack > 1 else 0", "pack if pack > 1 else 0",
     V + "CostOn.test_a_price_by_the_pack_counts_where_it_is_the_only_one_that_day"),
    ("a packing unit of one is a price each", C, "-pack if pack > 1 else 0", "-pack", V + "CostOn.test_a_packing_unit_of_one_is_a_price_each"),
    ("the packing unit is asked for", S, 'PRICE_READ = ["item_code", "uom", "packing_unit", ', 'PRICE_READ = ["item_code", "uom", ',
     V + "PackCosts.test_every_mix_of_prices_pays_the_price_each"),
    ("a lot's own price is never read", S, ', ["batch_no", "is", "not set"]]):', "]):", V + "PackCosts.test_a_lots_own_price_stays_on_the_site"),
    ("a price past its valid upto does not count", C, " or (end and end < day):", ":",
     V + "CostOn.test_a_price_past_its_valid_upto_or_not_yet_valid_does_not_count"),
    ("another unit never counts", C, '        if p.get("uom") and uom and p.get("uom") != uom:\n            continue\n', "",
     V + "CostOn.test_another_unit_never_counts_and_a_blank_unit_does"),
    ("another currency never counts", C, "        if currency and p.get(\"currency\") and p.get(\"currency\") != currency:", "        if False:",
     V + "CostOn.test_another_currency_is_said_and_two_prices_from_one_day_are_refused"),
    ("two prices from one day refused", C, '    return (rates.pop(), "") if len(rates) == 1 else (None, "two")', '    return (rates.pop(), "")',
     V + "CostOn.test_another_currency_is_said_and_two_prices_from_one_day_are_refused"),
    ("only the supplier's buying prices", S, 'filters=[["buying", "=", 1], ["supplier", "=", supplier], ["batch_no", "is", "not set"]]', "filters=[]",
     U + "test_cost_terms_pay_the_units_at_the_price_valid_that_day"),
    ("a missing price works nothing out", C, "            if units is None or unit_cost is None:", "            if units is None:",
     U + "test_a_sale_with_no_price_that_day_works_nothing_out_and_says_what_to_add"),
    ("cost terms need the supplier", C, "        if not supplier:\n            return [], (", "        if False:\n            return [], (",
     U + "test_cost_terms_need_the_supplier"),
    ("pay compares the agreed cost", C, '"share", "payout", "unit_cost")', '"share", "payout")',
     U + "test_pay_checks_the_agreed_cost_too"),
    ("the tax is never owed", C, '"tax_amount": tax.quantize(CENT) if tax is not None else None})',
     '"tax_amount": tax.quantize(CENT) if tax is not None else None, "payout": part + (tax or 0)})',
     U + "test_cost_terms_pay_the_units_at_the_price_valid_that_day"),
    ("the customers' release's tax by net", S, "                out[r[\"name\"]] = tax * part / net if net else tax / len(mine)",
     "                out[r[\"name\"]] = tax", U + "test_on_the_customers_release_one_items_tax_is_shared_by_its_lines_net"),
    ("the window reaches the line reads", S, '        window = [["modified", ">=", floor.isoformat()]] if floor else []', "        window = []",
     U + "test_the_window_filter_reaches_the_line_reads"),
    ("only a complete payout settles", S, "        complete = all(r[\"sale_line\"] in held for r in rows)", "        complete = True",
     U + "test_a_payout_that_left_a_line_off_settles_nothing"),
    ("the latest settled payout starts the window", C, '    last = max(done, key=', '    last = min(done, key=',
     V + "Window.test_the_latest_settled_paid_payout_starts_the_reads"),
    ("a later cancelled paid payout's lines come back", C, "        if r.get(\"parent\") in later and d and d < start:", "        if False:",
     V + "Window.test_a_paid_payout_cancelled_later_brings_its_lines_back_in"),
    ("a cancelled sale is looked at since the window only, and always before one", S,
     '([["modified", ">=", early.isoformat()]] if early else [])', '[["modified", ">=", "2026-10-20"]]',
     U + "test_a_cancelled_sale_is_taken_back_however_long_ago_until_a_complete_payout_carries_it"),
    ("a site on the listed version still answers", S, "            if e.code != 417 or e.kind in RIGHTS_KINDS:\n                raise\n", "            raise\n",
     W + "test_a_thrift_consignor_on_the_new_or_the_listed_version"),
    ("a blank cost and 0 are one", C, "        return (money(got) or Decimal(0)).quantize(CENT) == (want or Decimal(0)).quantize(CENT)",
     "        return money(got) == want", W + "test_a_line_worked_out_before_1_2_has_no_cost_and_still_pays"),
    ("every read starts at Consigned since", S, "        floor = max(d for d in (start, since) if d) if (start or since) else None",
     "        floor = start", U + "test_a_first_payouts_reads_start_at_consigned_since"),
    # the test call (X-iVendNext-Test: 1, tools/app_template/service/testcall.py): checked as a real call, never the handler
    ("a test call never reaches the handler", "service/app.py", "if testcall.is_test(headers):               # checked as a real call",
     "if False:               # checked as a real call",
     "test_service.TestCall.test_a_signed_test_call_is_answered_ok_without_the_handler"),
    # 1.3.0: the workflow's Pay step and its webhook
    ("the step's webhook is signed over the raw body", C, '    return "" if hmac.compare_digest(want, signature.strip().encode()) else "the signature does not match"',
     '    return ""', "test_service.PayStepTest.test_h7_only_the_sites_signature_over_the_raw_body_is_taken"),
    ("the webhook moves only a Paying payout", S, "            if p.get(\"workflow_state\") != consign.PAYING:",
     "            if p.get(\"workflow_state\") == consign.CANCELLED:",
     "test_service.PayStepTest.test_h2_a_second_delivery_and_a_later_press_pay_nothing_twice"),
    ("a refused Paying payout goes back to Draft", S, "            if p.get(\"workflow_state\") == consign.PAYING:   # the Pay step was taken",
     "            if False:   # the Pay step was taken",
     "test_service.PayStepTest.test_h4_a_sale_cancelled_after_the_work_out_sends_it_back_to_draft_saying_what_to_do"),
    ("the refused move carries the payout's modified", S,
     '{**mark, "modified": p.get("modified")}', '{**mark}',
     "test_service.PayStepTest.test_h9_a_refusal_never_pulls_back_a_payout_another_call_paid_meanwhile"),
    ("a move that lost to another is not an error", S, '                    return {"done": "moved meanwhile"}', "                    raise",
     "test_service.PayStepTest.test_h3_two_deliveries_at_once_move_it_once"),
    ("paid by whoever took the step", S, '                who = p.get("modified_by") or ""        # who took the step',
     '                who = ""        # who took the step', "test_service.PayStepTest.test_h1_the_step_checked_pays_to_the_cent_as_the_person_who_took_it"),
    ("a work-out clears the refusal", S, '**({"pay_refused": None} if "pay_refused" in p else {}),\n', "\n",
     "test_service.PayStepTest.test_h4_a_sale_cancelled_after_the_work_out_sends_it_back_to_draft_saying_what_to_do"),
    ("a Paying payout is the consignor's open payout", S,
     'if r.get("name") != p.get("name") and consign.is_open(r))',
     'if r.get("name") != p.get("name") and r["workflow_state"] == consign.DRAFT)',
     "test_service.PayStepTest.test_h10_a_second_payout_while_one_is_paying_is_refused_and_no_sale_is_lost"),
    ("Work out a payout makes no second payout while one is Paying", S, "        if waiting:                     # being paid now",
     "        if False:                     # being paid now", "test_service.PayStepTest.test_h10_a_second_payout_while_one_is_paying_is_refused_and_no_sale_is_lost"),
    ("only Pay acts on a Paying payout", S, 'if sub == "work" and state != consign.DRAFT:', 'if sub == "work" and state not in (consign.DRAFT, consign.PAYING):',
     "test_service.PayStepTest.test_h11_work_out_the_payout_on_a_paying_payout_writes_nothing"),
    ("Paid clears an earlier refusal", S, '**({"pay_refused": None} if p.get("pay_refused") else {}),', "",
     "test_service.PayStepTest.test_h12_paid_clears_an_earlier_refusal"),
    ("the webhook's test call never reaches the handler", S, '            return testcall.answer("hook")',
     '            pass', "test_service.TestCall.test_the_pay_steps_webhook_answers_its_test_call"),
    ("the app's own Draft to Paid is never the person's Pay", "manifest.json",
     '"state": "PP CSG Draft",\n     "action": "PP CSG Paid",', '"state": "PP CSG Draft",\n     "action": "PP CSG Pay",',
     "test_manifest.ManifestTest.test_no_two_steps_leave_one_state_by_one_action"),
    ("Pay this payout finishes a Paying payout", S, 'if sub == "work" and state != consign.DRAFT:', 'if state != consign.DRAFT:',
     "test_service.PayStepTest.test_h6_pay_this_payout_finishes_a_payout_left_paying"),
    ("a test call is answered only where its route matches", "service/app.py",
     '        if path in ROUTES:\n            return self.press(ROUTES[path], headers, raw)\n',
     '        if testcall.is_test(headers):\n            return testcall.answer("x")\n        if path in ROUTES:\n            return self.press(ROUTES[path], headers, raw)\n',
     "test_service.TestCall.test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404"),
]
CANARIES += [   # 1.4.0: no person takes a payout to Paid unchecked (the walk of 19 Dec)
    ("the mark is written before the step", S,
     '            marked = door.update(consign.PAYOUT, p["name"], {**mark, "modified": p.get("modified")})',
     "            marked = p", "test_service.NoUncheckedPaidTest.test_n4_pay_this_payout_on_a_draft_pays_through_the_check_as_the_presser"),
    ("the app's Draft to Paid has its condition", "manifest.json",
     '"workflow_builder_id": "action-1",\n     "condition": "doc.checked_move',
     '"workflow_builder_id": "action-1",\n     "x": "doc.checked_move',
     "test_service.NoUncheckedPaidTest.test_n1_no_person_is_offered_paid_or_not_paid_on_a_draft_or_a_paying_payout"),
    ("the app's Paying to Paid has its condition", "manifest.json",
     '"workflow_builder_id": "action-5",\n     "condition": "doc.checked_move',
     '"workflow_builder_id": "action-5",\n     "x": "doc.checked_move',
     "test_service.NoUncheckedPaidTest.test_n1_no_person_is_offered_paid_or_not_paid_on_a_draft_or_a_paying_payout"),
    ("the app's Not paid has its condition", "manifest.json",
     '"workflow_builder_id": "action-6",\n     "condition": "doc.checked_move',
     '"workflow_builder_id": "action-6",\n     "x": "doc.checked_move',
     "test_service.NoUncheckedPaidTest.test_n1_no_person_is_offered_paid_or_not_paid_on_a_draft_or_a_paying_payout"),
    ("the mark counts only after the app's own save", "manifest.json",
     '"action-5",\n     "condition": "doc.checked_move == \\"Paid\\" and (doc.modified_by',
     '"action-5",\n     "condition": "doc.checked_move == \\"Paid\\" or (doc.modified_by',
     "test_service.NoUncheckedPaidTest.test_n2_a_person_who_writes_paid_or_the_mark_and_then_paid_is_refused"),
    ("a failed step clears its mark", S,
     '                self.unmark(door, p, marked.get("modified"))',
     "                pass", "test_service.NoUncheckedPaidTest.test_n6_the_step_failing_after_the_mark_clears_the_mark"),
    ("a work-out clears a mark left behind", S, '**({"checked_move": None} if p.get("checked_move") else {})})', "})",
     "test_service.NoUncheckedPaidTest.test_n8_a_work_out_clears_a_mark_left_behind"),
    ("a lost mark is cleared", S, '                self.unmark(door, p, None)\n', "                pass\n",
     "test_service.NoUncheckedPaidTest.test_n9_a_mark_whose_answer_was_lost_is_cleared_at_once"),
    ("a refused press clears a mark left behind", S,
     '            if p.get("checked_move"):           # a mark left behind by a failed write: cleared, so no person is offered Paid\n                self.unmark(door, p, p.get("modified"))\n            st = consign.stands(p)\n',
     "            st = consign.stands(p)\n", "test_service.NoUncheckedPaidTest.test_n10_a_refused_press_clears_a_mark_left_behind"),
    ("a second delivery pays as the mark's payer", S, '                    who = p.get("paid_by") or ""\n', "                    pass\n",
     "test_service.NoUncheckedPaidTest.test_n11_a_second_delivery_after_the_mark_pays_as_the_person_who_took_pay"),
    ("an order is not a sale", C, 'NOT_SOLD = (ORDER, DELIVERY, "Quotation")', 'NOT_SOLD = (DELIVERY, "Quotation")',
     O + "test_o1_an_order_not_handed_over_owes_nothing"),
    ("a hand-over is not a second sale", C, 'NOT_SOLD = (ORDER, DELIVERY, "Quotation")', 'NOT_SOLD = (ORDER, "Quotation")',
     O + "test_o2_handed_over_it_is_paid_once_on_the_hand_overs_own_invoice"),
    ("a quotation is not a sale", C, 'NOT_SOLD = (ORDER, DELIVERY, "Quotation")', "NOT_SOLD = (ORDER, DELIVERY)",
     O + "test_o7_a_quotation_sells_nothing_and_a_till_sale_with_no_mode_does"),
    ("the till sale's mode is read", S, '"return_against",\n                             "transaction_mode"],', '"return_against"],',
     O + "test_o1_an_order_not_handed_over_owes_nothing"),
    ("a return of an order is priced at its hand-over", S, 'r["origin_date"] = consign.handed_over(', 'r["x"] = consign.handed_over(',
     O + "test_o8_a_return_of_an_order_is_priced_on_the_day_it_was_handed_over"),
    ("the visit before the return prices it", C, '(not end or date_of(d["day"]) <= end)', "True",
     O + "test_o9_handed_over_in_visits_the_latest_before_the_return_prices_it"),
    ("what was paid on an order is taken back", C, 'head.get("docstatus") != 2 and not ordered)', 'head.get("docstatus") != 2)',
     P + "test_p1_paid_three_times_the_next_payout_takes_two_back_once"),
    ("the paid orders are looked for", S, "orders = self.orders_paid(door, recent_lines, t0)", "orders = set()",
     P + "test_p3_a_supplier_paid_per_unit_the_same"),
    ("a take-back never lapses with time", S, "since_last = min(today, last)", "since_last = today",
     P + "test_p6_a_take_back_is_still_owed_months_later"),
    ("a cancelled order's two halves are settled together", S, "since_last = min(today, last)", "since_last = today",
     P + "test_p7_a_cancelled_order_paid_and_taken_off_on_two_old_payouts_owes_nothing"),
    ("a take-back's own line still names the order", S, 'if r.get("sale_type") == "POS Invoice" and r.get("sale") and r.get("item_code")]',
     'if r.get("sale_type") == "POS Invoice" and r.get("kind") == consign.SALE and r.get("sale") and r.get("item_code")]',
     P + "test_p8_the_old_payout_cancelled_after_the_take_back_gives_it_back"),
    ("an ordinary sale already paid is never taken back", S, '["transaction_mode", "in", list(consign.NOT_SOLD)]]', '["docstatus", "!=", 0]]',
     P + "test_p5b_only_orders_and_hand_overs_are_read"),
    ("the summary says why", C, "    if net:\n", "    if False:\n",
     P + "test_p1_paid_three_times_the_next_payout_takes_two_back_once"),
    ("below zero, the answer says so first", C, "    if part < 0:                     # first", "    if False:                     # first",
     P + "test_p2_paid_while_it_waited_it_is_taken_back_and_paid_when_handed_over"),
    ("below zero, the consignor's answer says so", S, '        elif float(p.get("payout_total") or 0) < 0:', "        elif False:",
     P + "test_p2b_the_answer_at_the_consignor_says_nothing_to_pay_yet"),
    ("a long list is cut by its bytes", S, "CHUNK_BYTES = 2400 ", "CHUNK_BYTES = 6000 ", A + "test_a1_every_address_stays_under_the_sites_limit"),
    # 1.6.0: a workflow the retailer changed
    ("a payout in a state the app does not know is open", C, "    return stands(payout) not in (PAID, CANCELLED)",
     "    return stands(payout) in (DRAFT, PAYING)", B + "test_b1_a_payout_that_waits_is_the_consignors_open_one"),
    ("the consignor's button sees it", S, """if r["workflow_state"] != consign.DRAFT and consign.is_open(r))""",
     """if r["workflow_state"] == consign.PAYING)""", B + "test_b1_a_payout_that_waits_is_the_consignors_open_one"),
    ("a paid payout moved on stays paid", C, """ and payout.get("lines_paid") and not payout.get("checked_move"):""", " and False:", D + "test_c1_it_stays_paid"),
    ("what it must give back is taken back", S, "        return [dict(r, workflow_state=consign.stands(r), moved_on",
     "        return [dict(r, moved_on", D + "test_c2_a_sale_cancelled_after_it_is_taken_back_on_the_next"),
    ("a check under way is not a payment", C, """ and not payout.get("checked_move"):""", ":", B + "test_b10_a_mark_left_by_a_lost_answer_does_not_make_a_waiting_payout_paid"),
    ("the retailer's step is said to come first", S, "            if sub == \"pay\" and e.kind == NO_STEP:", "            if False:",
     B + "test_b3_pay_on_a_draft_never_goes_round_the_step"),
    ("a payout a person checked is not worked out anew", S, """        if sub == "work" and state != consign.DRAFT:""", "        if False:",
     B + "test_b5_sent_back_worked_out_again_and_paid"),
    ("a refusal at the retailer's step says how to change it", S,
     "why if st == consign.DRAFT else why + IF_IT_CHANGES.format(consign.step_name(st))", "why",
     B + "test_b7_a_sale_cancelled_meanwhile_is_not_paid"),
    ("a copied payout's payer is cleared", S, """ or p.get("paid_by") or p.get("lines_paid") else {}),""", " else {}),",
     E + "test_d2_a_draft_copied_from_a_paid_payout_is_worked_out_as_unpaid"),
    ("a cancel is dated by the day settled, never by a later save", C, """             and str(p.get("modified") or "")[:10] >= start.isoformat()}""",
     """             and str(p.get("modified") or "") > str(last.get("modified") or "")}""",
     G + "test_e1_a_payout_canceled_before_a_later_one_is_filed_frees_its_lines"),
    ("a dropped payout frees its lines too", S, """r["workflow_state"] == consign.CANCELLED
                  and str(""", """r["workflow_state"] == consign.CANCELLED and r.get("lines_paid")
                  and str(""", G + "test_e2_one_that_waited_while_a_second_was_paid_is_paid_or_worked_out_or_dropped"),
    ("a payout's own lines are always read again", S, "        if start:                       # 1.6.0: and never", "        if False:                       # 1.6.0: and never",
     G + "test_e3_a_paid_payout_taken_back_to_draft_keeps_its_lines"),
    ("what an earlier version did not take back on a filed payout is", S, "early = min(floor, since_last) if floor and moved else floor",
     "early = floor", G + "test_e4_a_sale_canceled_on_a_filed_payout_that_an_earlier_version_missed_is_taken_back"),
    ("only a payout moved on is looked at further back", S, 'if r["name"] in read_back and r["moved_on"]}', 'if r["name"] in read_back}',
     G + "test_e4_a_sale_canceled_on_a_filed_payout_that_an_earlier_version_missed_is_taken_back"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s61-canary-")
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
