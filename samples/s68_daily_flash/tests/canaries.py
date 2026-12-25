#!/usr/bin/env python3
"""S68's canaries: each test that guards a retailer's secret, one flash a press, the day and its company, the channel, the
tills not closed, the targets, last year and like-for-like, an approved flash, the version after a reopen, a press out
of time, the pass, or the service's words must go RED when that check is removed. For each mutation this copies the
sample (and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass,
else BROKEN), applies ONE change (the anchor must match exactly once, and a Python mutant must compile), runs the test
again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S54's: a defect there is a defect here.

    python3 samples/s68_daily_flash/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T, M, S, D = "test_service.ServiceTest.", "test_service.ManyRetailers.", "service/app.py", "fls.py"
C = "test_core."
O, R = "test_orders.Orders.", "test_retailer_steps.RetailerSteps."
MF = "test_manifest.ManifestTest."
V, PE, VP, PP_, WK = "test_visitors.Visitors.", "test_periods.Periods.", "visits.py", "periods.py", "test_weeks.Weeks."
NT, TW = "test_notes.Notes.", "test_two_weeks.TwoWeeks."

CANARIES = [
    ("the till days are read with their terminal", S, '"pos_closing_entry",\n                  "custom_shift_start_on_terminal"]', '"pos_closing_entry"]',
     T + "test_s17_tills_not_closed_are_named_by_the_terminal_the_till_day_read_names"),
    ("by till is by terminal", D, '(tills[till], _text(r.get("terminal")) or till)', "(tills[till], till)",
     C + "ByTerminal.test_by_till_is_by_terminal_else_profile_and_the_sums_hold"),
    ("the sums are read by terminal", S, 'group_by="pos_profile, custom_pos_terminal")', 'group_by="pos_profile")',
     T + "test_s2_the_reads_name_the_day_the_company_last_year_and_the_report"),
    ("a till day not closed is named by its terminal", D, '"till": _text(t.get("terminal")) or t["till"]})', '"till": t["till"]})',
     C + "ByTerminal.test_a_till_day_not_closed_is_named_by_its_terminal"),
    ("only the open-till table's columns are written", D, '{k: v for k, v in t.items() if k != "terminal"}', "t",
     C + "ByTerminal.test_a_till_day_not_closed_is_named_by_its_terminal"),
    ("the press's signature is checked", S, "        if not secrets or all(fls.verify(ts, sig, raw, s.decode()) for s in secrets):",
     "        if not secrets:", T + "test_s6_a_press_signed_with_another_secret_or_too_old_is_refused_before_any_read"),
    ("a stale press is refused", D, " or abs((now or time.time()) - int(ts)) > SKEW_S:", ":",
     T + "test_s6_a_press_signed_with_another_secret_or_too_old_is_refused_before_any_read"),
    ("one flash a press", D, '    if len(ctx["records"]) != 1:', '    if not ctx["records"]:',
     T + "test_s7_a_press_on_anything_but_one_flash_is_refused_before_any_read"),
    ("only flashes are pressed", D, ' or rec.get("doctype") != REPORT or not isinstance', " or not isinstance",
     T + "test_s7_a_press_on_anything_but_one_flash_is_refused_before_any_read"),
    ("an approved flash is not worked out", S, '        if state not in (None, "", fls.DRAFT, fls.REOPENED):', "        if False:",
     T + "test_s4_an_approved_flash_is_refused_in_words_and_reads_nothing_else"),
    ("a flash at a retailer's own step is left alone", S, '        if state not in (None, "", fls.DRAFT, fls.REOPENED):',
     "        if state == fls.APPROVED:", R + "test_b_a_flash_waiting_at_the_retailers_step_is_left_alone_and_goes_back_to_be_worked_out"),
    ("sent back from after Approved it is the next version", D, "(WAS_APPROVED, WAS_REOPENED)      #", "(WAS_REOPENED,)      #",
     R + "test_c_a_flash_moved_on_after_approved_stays_approved_and_sent_back_it_is_the_next_version"),
    ("a reopened flash's mark is read", D, "(WAS_APPROVED, WAS_REOPENED)      #", "(WAS_APPROVED,)      #", R + "test_a_the_unchanged_workflow"),
    ("the mark is taken off, so the version goes up once", D, '**({MARK: ""} if marked else {})}', "}", R + "test_a_the_unchanged_workflow"),
    ("a site with no mark is never sent one", D, '**({MARK: ""} if marked else {})}', 'MARK: ""}',
     R + "test_e_a_site_before_0_3_has_no_mark_reopens_as_before_and_its_added_step_is_left_alone"),
    ("an order is no sale", D, '("Order", "Delivery", "Quotation")', '("Delivery", "Quotation")', O + "test_an_order_counts_once_on_the_day_it_is_handed_over"),
    ("a hand-over is no second sale", D, '("Order", "Delivery", "Quotation")', '("Order", "Quotation")',
     O + "test_a_sale_paid_in_full_and_collected_later_counts_the_day_it_is_rung"),
    ("a quotation is no sale", D, '("Order", "Delivery", "Quotation")', '("Order", "Delivery")',
     O + "test_each_store_has_its_own_order_and_a_quotation_is_no_sale"),
    ("the till's sums leave the orders out", S, '["posting_date", "=", on], NOT_SOLD,', '["posting_date", "=", on],', O + "test_last_year_counts_the_same_way"),
    ("the sales one by one leave the orders out", S, '["posting_date", "=", d], NOT_SOLD,', '["posting_date", "=", d],',
     O + "test_customers_named_and_till_use_count_the_same_sales"),
    ("an opening invoice is no sale", S, ', ["is_opening", "!=", "Yes"]]', "]", O + "test_an_opening_invoice_is_no_sale_this_year_or_last"),
    ("a flash with no company says so", D, "    if not company:", "    if False:",
     T + "test_s12_a_flash_with_no_company_says_what_to_fix"),
    ("the till's day-close invoices are not counted twice", S, 'INVOICED = [["is_consolidated", "=", 0], ', "INVOICED = [", T + "test_s2_the_reads_name_the_day_the_company_last_year_and_the_report"),
    ("the tender report by till", S, '{"report_by": "POS", ', '{"report_by": "Store", ',
     T + "test_s2_the_reads_name_the_day_the_company_last_year_and_the_report"),
    ("a closing still queued or failed is not closed", S, '["status", "in", ["Queued", "Failed"]]', '["status", "in", ["Failed"]]',
     T + "test_s2_the_reads_name_the_day_the_company_last_year_and_the_report"),
    ("a queued closing is named before its open till day", D, '        if closing.get(o["name"]) in NOT_CLOSED:',
     "        if False:", C + "NotClosed.test_open_queued_failed_and_an_earlier_day_still_open"),
    ("a failed closing of any day is read", S, '[["company", "=", company], ["status", "in", ["Queued", "Failed"]]]',
     '[["company", "=", company], ["period_start_date", ">=", d], ["status", "in", ["Queued", "Failed"]]]',
     T + "test_s2_the_reads_name_the_day_the_company_last_year_and_the_report"),
    ("a day opened after the flash's is not its", D, "        if started > day.isoformat():         # opened after the day: not the day's\n            continue\n",
     "", C + "NotClosed.test_a_day_opened_after_the_flash_day_is_not_its"),
    ("another company's till is left out", D, "        if till not in tills:              # another company's till\n            continue\n",
     "        if till not in tills:\n            tills[till] = \"X\"\n", C + "Figures.test_store_lines_add_their_tills_and_invoices_and_the_stores_add_to_the_flash"),
    ("another company's tender is left out", D, "        if till not in tills:          # another company's till\n            continue\n        t = ",
     "        if till not in tills:\n            tills[till] = \"X\"\n        t = ",
     C + "Figures.test_takings_by_store_and_tender_are_the_reports_own"),
    ("a credit note counts in its invoice's store", D, ' or _text(r.get("against_store")) or NO_STORE', " or NO_STORE",
     O + "test_a_credit_note_made_in_desk_counts_in_its_invoices_store"),
    ("an invoice with no store is under No store", D, ' or _text(r.get("against_store")) or NO_STORE', ' or _text(r.get("against_store"))',
     C + "Figures.test_store_lines_add_their_tills_and_invoices_and_the_stores_add_to_the_flash"),
    ("a refund is not a sale to name a customer on", D, '        if r.get("is_return") not in (1, "1", True):', "        if True:",
     C + "CustomersNamed.test_by_store_and_cashier_refunds_and_cash_customers_not_named"),
    ("a sale on the cash customer is not named", D, "            if customer and customer not in cash.get(till, ()):",
     "            if customer:", C + "CustomersNamed.test_by_store_and_cashier_refunds_and_cash_customers_not_named"),
    ("another company's sale is left out", D, "        if till not in tills:              # another company's sale\n            continue\n",
     "", C + "CustomersNamed.test_by_store_and_cashier_refunds_and_cash_customers_not_named"),
    ("the store's cash customer counts", D, 'if isinstance(r, dict) and r.get("name") and _text(r.get("custom_cash_customer")):',
     "if False:", C + "CustomersNamed.test_the_cash_customers_are_the_stores_and_every_default_of_its_tills"),
    ("a quarter is fifteen minutes", D, "at % 60 // 15", "at % 60 // 16",
     C + "TillUse.test_sales_and_refunds_by_store_hour_and_quarter_with_the_tills_used"),
    ("the tills used are counted, not the sales", D, '"tills": len(v["tills"])', '"tills": sum(v["q"])',
     C + "TillUse.test_sales_and_refunds_by_store_hour_and_quarter_with_the_tills_used"),
    ("a time it cannot read is left out", D, "    if not (0 <= h < 24 and 0 <= m < 60):\n        return None\n", "",
     C + "TillUse.test_a_time_it_cannot_read_is_left_out"),
    ("the stores are read whole, never naming the cash field", S, 'door.rows("Warehouse", ["*"],',
     'door.rows("Warehouse", ["name", "custom_cash_customer"],', T + "test_s14_stores_without_a_cash_customer_field_still_work_out"),
    ("the sales one by one are the day's sales that sold something", S,
     '                                                           ["posting_date", "=", d], NOT_SOLD,\n                                                           ["base_net_total", "!=", 0]],',
     '                                                           ["posting_date", "=", d], NOT_SOLD],',
     T + "test_s2_the_reads_name_the_day_the_company_last_year_and_the_report"),
    ("the service entry stays the listed one", "manifest.json", '"timeout_seconds": 10', '"timeout_seconds": 9',
     MF + "test_the_service_entry_is_the_listed_ones"),
    ("a field 0.2 added that the record lacks is no change", D, "        if k not in doc and k in LATER:\n            continue\n",
     "", C + "Changed.test_a_record_without_the_new_fields_is_no_change"),
    ("a store line's new column the record lacks is no change", D, " if c in o or c not in LATER)", ")",
     C + "Changed.test_a_record_without_the_new_fields_is_no_change"),
    ('the 0.2 tables are compared', D, '"open_tills", "cashier_lines", "hour_lines")', '"open_tills")',
     C + "Changed.test_the_same_figures_are_no_change_and_a_blank_number_reads_as_0"),
    ('the share named is compared', D, '"summary", "currency", "capture")', '"summary", "currency")',
     C + "Changed.test_the_same_figures_are_no_change_and_a_blank_number_reads_as_0"),
    ('a till is the terminal the sale names', D, 'h["tills"].add(_text(r.get("terminal")) or till)', 'h["tills"].add(till)',
     C + "TillUse.test_a_till_is_the_terminal_a_sale_names_else_its_profile"),
    ("a store's hours follow its own zone", D, '(offsets or {}).get(store, 0))', '0)',
     C + "TillUse.test_a_stores_hours_follow_its_own_time_zone"),
    ('every till of the store names its walk-in', D, '            by_store.setdefault(_text(r.get("warehouse")), set()).add(_text(r["customer"]))', '            pass',
     C + "CustomersNamed.test_the_cash_customers_are_the_stores_and_every_default_of_its_tills"),
    ("the stores' zones are read", S, 'fls.store_offsets(got["stores"], self.zone(door, site, t), day))', '{})',
     T + "test_s15_a_stores_hours_follow_its_own_time_zone"),
    ("only the company's stores' targets", D, "        if store in stores or store in by_store:", "        if True:",
     C + "Figures.test_against_target_reads_only_the_stores_with_one"),
    ("the percentage of target reads only stores with one", D, '            total["on_target"] += sales', '            pass',
     C + "Figures.test_against_target_reads_only_the_stores_with_one"),
    ("like-for-like means sold on both days", D, '        lfl = 1 if sales and s["ly_sold"] and name != NO_STORE else 0', "        lfl = 1",
     C + "Figures.test_last_year_and_like_for_like"),
    ("invoices with no store are not like-for-like", D, ' and name != NO_STORE else 0', " else 0",
     C + "Figures.test_last_year_and_like_for_like"),
    ("invoices with no store are not a store", D, ' and s["store"] != NO_STORE),', "),",
     C + "Figures.test_store_lines_add_their_tills_and_invoices_and_the_stores_add_to_the_flash"),
    ("last year's invoices count", D, '            s = store_row(_invoice_store(r))\n            s["last_year"]',
     '            continue\n            s["last_year"]', C + "Figures.test_last_year_and_like_for_like"),
    ("last year is the same weekday", D, "LAST_YEAR_DAYS = 364", "LAST_YEAR_DAYS = 365", C + "Figures.test_last_year_and_like_for_like"),
    ("an imported last year counts only where none is held", D, '        if not s["ly_sold"] and s.get("ly_imported"):',
     '        if s.get("ly_imported"):', C + "Figures.test_last_years_sales_imported_with_the_target_count_only_where_none_are_held"),
    ("an imported last year counts", D, '            s["last_year"], s["ly_sold"] = s["ly_imported"], True', "            pass",
     C + "Figures.test_last_years_sales_imported_with_the_target_count_only_where_none_are_held"),
    ("a sale that sold nothing is not counted", S, '                                                                  ["base_net_total", "!=", 0]],',
     "                                                                  ],", T + "test_s2_the_reads_name_the_day_the_company_last_year_and_the_report"),
    ("a flash the pass cannot work out is counted failed", S, '                if level == "warning":', "                if False:",
     T + "test_s10d_a_flash_the_pass_cannot_work_out_is_counted_failed_and_said"),
    ("an unchanged flash is not written", S, "        if not version and not fls.changed(doc, new):", "        if False:",
     T + "test_s3_a_second_press_with_nothing_changed_writes_nothing"),
    ("a table's change is a change", D, "            if any(not _same(o.get(c), v) for c, v in n.items() if c in o or c not in LATER):",
     "            if False:",
     C + "Changed.test_the_same_figures_are_no_change_and_a_blank_number_reads_as_0"),
    ("a reopened flash is the next version", D, '    if not marked and doc.get("reopened") not in (1, "1", True):',
     "    if not marked:", T + "test_s9_a_reopened_flash_is_the_next_version_once"),
    ("the version rises once", D, '"reopened": 0, **', '"reopened": 1, **', T + "test_s9_a_reopened_flash_is_the_next_version_once"),
    ("a read past the press's time writes nothing", S, '            raise TenantError("the press ran out of time")', "            return most",
     T + "test_s8c_the_clock_refuses_a_read_once_the_budget_is_spent"),
    ("no time for the save writes nothing", S, "        if t.rest() < SAVE_FROM:", "        if False:",
     T + "test_s8b_too_little_time_left_for_the_save_writes_nothing"),
    ("a refused user is said in words", S, "            if e.code in (401, 403):", "            if False:",
     T + "test_s5_the_apps_user_refused_is_said_in_words"),
    ("a refused report is said in words", S, '            return 200, fls.message(REPORT_REFUSED.format(e.report), "warning")',
     "            raise", T + "test_s5b_a_report_refusing_the_apps_user_is_named_in_words"),
    ("a flash not found is said", S, "            if e.code == 404:", "            if False:", T + "test_s11_a_flash_not_found_is_said_in_words"),
    ("the reads go side by side", S, "max_workers=min(READERS, len(calls))", "max_workers=1", T + "test_s13_the_reads_go_side_by_side"),
    ("the pass makes yesterday's flash once", S, '        for company in sorted(sold - {r.get("company") for r in have if str(r.get("flash_date"))[:10] == d}):',
     "        for company in sorted(sold):", T + "test_s10_the_pass_makes_yesterdays_flash_once_and_works_out_the_drafts"),
    ("the pass leaves an approved flash", S, '        todo = [r for r in have if r.get("workflow_state") == fls.DRAFT]', "        todo = list(have)",
     T + "test_s10_the_pass_makes_yesterdays_flash_once_and_works_out_the_drafts"),
    ("the pass makes none for a day with no sales", S, '                if r.get("company") and fls._num(r.get("count")):', '                if r.get("company"):',
     T + "test_s10b_the_pass_makes_none_for_a_day_with_no_sales"),
    ("the pass makes none for a day of opening invoices alone", S, '("Sales Invoice", INVOICED)):', '("Sales Invoice", INVOICED[:1])):',
     T + "test_s10b_the_pass_makes_none_for_a_day_with_no_sales"),
    ("the pass uses the site's own day", S, 'zone_of(got.get("time_zone") or SITE_DEFAULT_ZONE)', 'zone_of("Africa/Nairobi")', T + "test_s10c_the_pass_uses_the_sites_own_day"),
    ("a press before the key is answered in words", S, '        if door is None:\n            return 200, fls.message(NOT_SET_UP, "warning")',
     "        if door is None:\n            return 502, {}", M + "test_a_press_before_the_key_arrives_is_answered_in_words_and_reads_nothing"),
    ("the library's prefix is required", S, "        if self.app and not prefix:", "        if False:", M + "test_the_library_prefix_is_required"),
    ("a record name is one path segment", S, 'urllib.parse.quote(p, safe="")', "urllib.parse.quote(p)",
     "test_service.ShopApi.test_a_record_name_is_one_path_segment_and_a_redirect_is_not_followed_and_a_report_is_a_form_post"),
    ("a redirect is never followed", S, "            with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout or self.timeout) as r:",
     "            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:",
     "test_service.ShopApi.test_a_record_name_is_one_path_segment_and_a_redirect_is_not_followed_and_a_report_is_a_form_post"),
    ("a test call never reaches the handler", S, "if testcall.is_test(headers):", "if False:",
     "test_service.TestCall.test_a_signed_test_call_is_answered_ok_without_the_handler"),
    ("the answer fits the extension point's words", D, 'body if len(body) <= 280 else body[:279] + "…"', "body",
     C + "Press.test_every_answer_fits_the_extension_points_words"),
    ("the approved flash is locked", "manifest.json", '"states": [\n    "PP FLS Approved"\n   ],', '"states": [\n    "PP FLS Reopened"\n   ],',
     MF + "test_an_approved_flash_is_locked_whole"),
    ("the mail goes to the reader role", "manifest.json", '"receiver_by_role": "PP FLS Reader"', '"receiver_by_role": "Accounts User"',
     MF + "test_the_approved_flash_is_mailed_with_its_print_to_the_reader_role"),
    ("the feed registration is frozen", "manifest.json", '"description": "the daily flash service reads the day\'s sales, tills and targets and writes the flash as this user"',
     '"description": "the daily flash service reads the sales and writes the flash"', MF + "test_the_feed_registration_is_frozen"),
    ("a site not updated still gets its flash", S, "NOT_UPDATED if e.code in (403, 404) else", "NOT_UPDATED if False else",
     T + "test_s10b_the_pass_makes_none_for_a_day_with_no_sales"),
    ("a hand-over is no buyer", VP, 'NOT_BOUGHT = ("Delivery", "Quotation")', 'NOT_BOUGHT = ("Quotation",)', V + "test_v2_an_order_counts_when_the_visitor_places_it_once"),
    ("a quotation is no buyer", VP, 'NOT_BOUGHT = ("Delivery", "Quotation")', 'NOT_BOUGHT = ("Delivery",)', V + "test_v2_an_order_counts_when_the_visitor_places_it_once"),
    ("a changed order is the same buyer", VP, 'if not (r.get("mode") == ORDER and _text(r.get("before")) in orders)]', "]", V + "test_v2_an_order_counts_when_the_visitor_places_it_once"),
    ("an order made from a quotation is a buyer", S, 'before, t, more=[["transaction_mode", "=", visits.ORDER]])', "before, t)", V + "test_v2_an_order_counts_when_the_visitor_places_it_once"),
    ("a return with no receipt is no buyer", S, '["base_net_total", ">", 0]', '["base_net_total", "!=", 0]', V + "test_v1_who_bought_by_hour_a_return_left_out"),
    ("a payment on account is no buyer", S, '["base_net_total", ">", 0]', '["base_net_total", ">", -1]', V + "test_v1_who_bought_by_hour_a_return_left_out"),
    ("only submitted sales", S, '[["docstatus", "=", 1], ["posting_date", "=", d.isoformat()],', '[["posting_date", "=", d.isoformat()],', V + "test_v1_who_bought_by_hour_a_return_left_out"),
    ("seven days are the sums", VP, "range(WEEK)", "range(1)", V + "test_v4_seven_days_are_the_sums_never_an_average_and_a_late_day_moves_the_ones_after_it"),
    ("a late day moves the ones after it", S, 'if (r["store"], at) in moved and', "if False and", V + "test_v4_seven_days_are_the_sums_never_an_average_and_a_late_day_moves_the_ones_after_it"),
    ("an hour twice is said", VP, "if names.count(h) > 1}", "if names.count(h) > 9}", V + "test_v5_an_hour_twice_is_not_added_up_and_says_what_to_do"),
    ("an hour with no count is said", VP, "    if outside and day < today:", "    if False:", V + "test_v7_an_hour_with_no_count_is_left_out_sales_and_all_and_said_once_the_day_is_over"),
    ("a store no till sells from has no share", VP, '"" if has_till else NO_TILL', '""', V + "test_v8_a_store_no_till_sells_from_and_a_day_to_come_have_no_share"),
    ("a day to come has no share", VP, "NOT_YET if day > today else", "", V + "test_v8_a_store_no_till_sells_from_and_a_day_to_come_have_no_share"),
    ("an old day is read once", S, 'fresh = [["modified_by", "!=", me], ', "fresh = [", V + "test_v10_an_old_week_loaded_is_read_once_and_the_last_four_days_again"),
    ("hours sent again the same are filled again", S, 'if visits.changed(r, f) or r.get("modified_by") != me:', "if visits.changed({**r, 'hours': f['hours']}, f):", V + "test_v11_the_counter_sends_the_days_hours_again_the_same_and_the_figures_come_back"),
    ("a count that arrives meanwhile is never written over", S, '"counted_at": self.site_now(door, site, t).strftime("%Y-%m-%d %H:%M:%S"), "modified": r["modified"]}', '"counted_at": ""}', V + "test_v12_a_count_that_arrives_while_the_pass_works_is_never_written_over"),
    ("one refused record stops no other", S, "            if not e.code or e.code in (401, 403) or e.code >= 500:", "            if True:", V + "test_v16_one_record_the_site_refuses_does_not_stop_the_others_nor_the_flash"),
    ("a site's odd record costs nobody else", S, "            except Exception as e:      #", "            except ZeroDivisionError as e:      #", V + "test_v16_one_record_the_site_refuses_does_not_stop_the_others_nor_the_flash"),
    ("a store's own clock", S, "{d: fls.store_offsets(held, zone, d) for d in days})", "{})", V + "test_v13_a_store_on_another_clock_has_its_own_hours_and_its_own_day"),
    ("a store's own day", VP, "return {start.date(), (start + datetime.timedelta(minutes=1439)).date()}", "return {day}", V + "test_v13_a_store_on_another_clock_has_its_own_hours_and_its_own_day"),
    ("a long file waits its turn", S, "while self.clock() < end:", "while True:", V + "test_v14_what_the_time_does_not_allow_waits_for_the_next_pass"),
    ("a request line a site accepts", S, "CHUNK_BYTES = 2000", "CHUNK_BYTES = 200000", V + "test_v15_a_long_list_of_stores_is_read_in_lines_a_site_accepts"),
    ("the share of target reads the days with one", S, '("target", ">", 0))', '("store", "is", "set"))', PE + "test_p1_the_month_is_made_once_and_every_figure_is_the_hand_count"),
    ("one refused season stops no other", S, "me, t, seen)\n            except TenantError as e:\n                if not e.code or e.code == 401 or e.code >= 500:", "me, t, seen)\n            except TenantError as e:\n                if True:", PE + "test_p11_one_season_the_site_refuses_does_not_stop_the_others"),
    ("no target, no month", S, "if self.targets_of(door, self.warehouses(door, company, t), first, last, t):", "if True:", PE + "test_p3_no_target_no_month_and_an_order_of_the_day_counts_nothing_today"),
    ("up to yesterday", S, '["flash_date", "between", [first.isoformat(), min(last, yesterday).isoformat()]]', '["flash_date", "between", [first.isoformat(), last.isoformat()]]', PE + "test_p4_todays_flash_made_by_hand_is_not_in_it_yet"),
    ("an old period with a flash changed since is worked out again", S, " and not any(c == r", " and any(c != r", PE + "test_p5_a_flash_worked_out_again_moves_its_month_an_old_one_too"),
    ("a retailer's own month stands", S, "if e.code != 409:       # someone's own period has the month", "if True:       # someone's own period has the month", PE + "test_p6_a_retailers_own_december_stands"),
    ("dates the wrong way round are said", PP_, "    if last < first:", "    if False:", PE + "test_p7_dates_the_wrong_way_round_and_a_season_to_come_say_so"),
    ("another company's target is left out", S, 'if r.get("store") in stores]', "]", PE + "test_p1_the_month_is_made_once_and_every_figure_is_the_hand_count"),
    ("another company's flash is left out", S, 'so_far = [["company", "=", company], ', "so_far = [", PE + "test_p8_another_companys_flash_is_not_in_it"),
    ("the furthest behind is first", PP_, 'x[1]["on"] - x[1]["target"] if x[1]["target"] else 0, x[0])', "x[0])", PE + "test_p12_one_store_ahead_and_one_behind_the_furthest_behind_first_and_where_each_ends"),
    ("a store with no target is last", PP_, '(not x[1]["target"], ', "(0, ", PE + "test_p12_one_store_ahead_and_one_behind_the_furthest_behind_first_and_where_each_ends"),
    ("behind is the days with a target", PP_, '"against": _r(v["on"] - v["target"])', '"against": _r(v["sales"] - v["target"])', PE + "test_p1_the_month_is_made_once_and_every_figure_is_the_hand_count"),
    ("at this rate is the whole target's share", PP_, 'round(v["whole"] * v["on"] / v["target"])', 'round(v["sales"])', PE + "test_p12_one_store_ahead_and_one_behind_the_furthest_behind_first_and_where_each_ends"),
    ("a finished month ended at all its sales", PP_, 'rate = v["sales"] if over', 'rate = v["on"] if over', PE + "test_p18_a_finished_month_ended_at_what_it_sold_the_days_with_no_target_too"),
    ("a late update fills the periods that are over", S, "if b < since and not before and", "if b < since and", PE + "test_p19_a_site_updated_weeks_later_gets_the_new_figures_on_the_periods_that_are_over"),
    ("a target on a group is no store's", S, 'stores = {w["name"] for w in places if not w.get("is_group")}', 'stores = {w["name"] for w in places}', PE + "test_p20_a_target_on_a_group_of_stores_is_no_stores_and_one_to_come_is_said"),
    ("a target to come is said", PP_, 'NOT_YET if v["whole"] else NO_TARGET', "NO_TARGET", PE + "test_p20_a_target_on_a_group_of_stores_is_no_stores_and_one_to_come_is_said"),
    ("a site not updated keeps its open flashes unwritten", D, '"hour_lines", "compared"}', '"hour_lines"}', C + "Changed.test_a_record_of_an_earlier_version_is_not_written_again_for_fields_it_lacks"),
    ("the print leaves a store with no target blank", "manifest.json", "{% if r.target %}{{ gap.format(r.against) }}{% endif %}</td><td class=\\\"n\\\">{{ r.vs_target", "{{ gap.format(r.against) }}</td><td class=\\\"n\\\">{{ r.vs_target", PE + "test_p22_the_print_adds_up_the_areas_and_leaves_what_has_no_target_blank"),
    ("a finished month leaves nothing to sell", PP_, '0.0 if over or not v["whole"] else', '0.0 if not v["whole"] else', PE + "test_p10_a_finished_month_says_how_far_it_ended_and_leaves_nothing_to_sell"),
    ("the same stores are the like-for-like days", S, '("like_for_like", "=", 1)', '("store", "is", "set")', PE + "test_p13_last_year_and_the_same_stores_on_the_days_they_sold_in_both"),
    ("no last year is said, never 0%", PP_, 'f["vs_last_year"] or NO_LAST_YEAR', 'f["vs_last_year"] or "0.0%"', PE + "test_p13_last_year_and_the_same_stores_on_the_days_they_sold_in_both"),
    ("the top group is no area", PP_, 'if g.get("parent_warehouse") else ""', 'if g else ""', PE + "test_p14_a_store_reads_its_area_unless_it_sits_right_under_the_top_group"),
    ("a site not updated is not written every hour", PP_, 'skip = set() if "last_year" in doc else SINCE_0_5', "skip = set()", PE + "test_p15_a_site_not_updated_is_not_written_every_hour_and_updated_it_gets_the_new_figures_once"),
    ("an updated site gets the new figures", PP_, 'skip = set() if "last_year" in doc else SINCE_0_5', "skip = SINCE_0_5", PE + "test_p15_a_site_not_updated_is_not_written_every_hour_and_updated_it_gets_the_new_figures_once"),
    ("a store line says what it cannot compare", D, '(("no target", s["target"]), ("no last year", s["last_year"]))', '(("no target", s["target"]),)', C + "Figures.test_0_5_a_store_line_says_what_it_has_nothing_to_compare_with"),
    ("the import role adds and changes, no more", "manifest.json", '"role": "PP FLS Target Import",\n     "read": 1,\n     "write": 1,\n     "create": 1,\n     "delete": 0,', '"role": "PP FLS Target Import",\n     "read": 1,\n     "write": 1,\n     "create": 1,\n     "delete": 1,', MF + "test_0_5_finance_imports_the_targets_with_a_role_of_its_own"),
    ("the counter's role has the door counts alone", "manifest.json", '"role": "PP FLS Visitor Counter",\n     "read": 1,\n     "write": 1,\n     "create": 1,\n     "delete": 0,', '"role": "PP FLS Visitor Counter",\n     "read": 1,\n     "write": 1,\n     "create": 1,\n     "delete": 1,', MF + "test_0_4_the_counters_role_and_the_readers_have_the_door_counts_alone"),
    ("a week starts on the site's own day", S, 'got.get("first_day_of_the_week") or ""', '"Monday" or ""', WK + "test_w2_a_site_that_never_chose_starts_its_week_on_sunday"),
    ("a site that never chose starts on Sunday", PP_, 'DAYS.index(starts if starts in DAYS else "Sunday")', 'DAYS.index(starts if starts in DAYS else "Monday")', WK + "test_w2_a_site_that_never_chose_starts_its_week_on_sunday"),
    ("a changed first day is in the next pass", S, "self._zones.pop(site, None)", "pass", WK + "test_w11_the_first_day_changed_within_the_hour_is_in_the_next_pass"),
    ("the weeks before this month are read too", S, "min(first, weeks[-1][1]).isoformat()", "first.isoformat()", WK + "test_w4_eight_weeks_the_first_time_and_an_old_one_is_left_alone_after"),
    ("the month's own flashes make the month", S, 'for r in flashes if str(r["flash_date"])[:10] >= within[0]}', "for r in flashes}", WK + "test_w12_a_week_of_last_month_makes_no_month_of_this_one"),
    ("eight weeks", PP_, "WEEKS = 8 ", "WEEKS = 9 ", WK + "test_w4_eight_weeks_the_first_time_and_an_old_one_is_left_alone_after"),
    ("a site not updated gets no week", S, 'if any("stores_behind" in r for r in have):', "if True:", WK + "test_w5_a_site_not_updated_gets_no_week_and_is_not_written_every_hour"),
    ("a site not updated is not written for a kind it lacks", PP_, 'skip if "stores_behind" in doc else skip | SINCE_0_6', "skip", WK + "test_w5_a_site_not_updated_gets_no_week_and_is_not_written_every_hour"),
    ("the update says what an old period is", S, 'or ("stores_behind" in r and not r.get("kind"))', "or False", WK + "test_w6_the_update_says_what_kind_each_period_is_an_old_season_too_once"),
    ("no day is in two of the app's weeks", S, "or ours and (y - x).days == 6 and x <= last and y >= first", "", WK + "test_w7_another_first_day_makes_no_week_over_the_ones_there_until_they_are_deleted"),
    ("a person's own seven days hinder no week", S, 'r.get("owner") == me)', "True)", WK + "test_w8_a_persons_own_week_stands_and_one_on_other_days_is_no_hindrance"),
    ("the same seven days are there already", S, "(x, y) == (first, last) or ours", "ours", WK + "test_w8_a_persons_own_week_stands_and_one_on_other_days_is_no_hindrance"),
    ("no target, no week", S, '[r for r in flashes if fls._num(r.get("target"))]', "flashes", WK + "test_w9_each_company_its_own_week_in_its_own_currency_and_none_with_no_target"),
    ("a finished week is let go after seven days", S, "WEEK_KEPT = 7 ", "WEEK_KEPT = 35 ", WK + "test_w4_eight_weeks_the_first_time_and_an_old_one_is_left_alone_after"),
    ("a sale of seven days stays a season", PP_, 'and (ours or starts_on(first, starts))', "", WK + "test_w8_a_persons_own_week_stands_and_one_on_other_days_is_no_hindrance"),
    ("the app's own week stays one", PP_, "and (ours or starts_on", "and (starts_on", WK + "test_w7_another_first_day_makes_no_week_over_the_ones_there_until_they_are_deleted"),
    ("seven days are a week", PP_, "(last - first).days == 6", "(last - first).days == 7", WK + "test_w10_kinds"),
    ("the stores behind are counted", PP_, 'sum(1 for x in lines if x["against"] <= -0.005)', "len(lines)", WK + "test_w1_a_week_across_two_months_holds_both_and_the_month_its_own_days"),
    ("the weeks stay out of the months' report", "manifest.json", '     "!=",\n     "Week"', '     "=",\n     "Week"', MF + "test_0_6_the_weeks_have_a_report_of_their_own_and_leave_the_months_as_they_were"),
    ("then is what the writer saw, whatever moves after", S, '{"against_now": against, "vs_target_now": share, "now_words"', '{"against": against, "against_now": against, "vs_target_now": share, "now_words"', NT + "test_n1_the_monday_after_a_note_has_the_figure_it_was_written_against_and_todays"),
    ("then says the last day it counts", PP_, "timedelta(days=days - 1)).isoformat() if first", "timedelta(days=days)).isoformat() if first", NT + "test_n1_the_monday_after_a_note_has_the_figure_it_was_written_against_and_todays"),
    ("a note on a period not worked out yet waits", S, 'for r in have if r.get("summary")}', "for r in have}", NT + "test_n13_on_a_season_made_within_the_hour_it_waits_for_the_seasons_first_figures"),
    ("a note its writer is changing is not written over", S, '{**periods.then_of(doc, n["store"]), "modified": n["modified"]}', 'periods.then_of(doc, n["store"])', NT + "test_n11_changed_by_its_writer_meanwhile_it_is_left_for_the_next_pass"),
    ("a week from another first day is let go of", S, 'name if name in held - old else ""', 'name if name in held else ""', NT + "test_n7_weeks_deleted_for_another_first_day_leave_their_notes_and_made_again_get_them_back"),
    ("no store is no store to choose", S, ' & {w["name"] for w in places if not w.get("is_group")}', "", NT + "test_n9_the_stores_to_choose_from_are_those_with_a_line_each_once"),
    ("a site with no notes goes on", S, "if e.code in (403, 404):\n                return None", "if e.code == 404:\n                return None", NT + "test_n10_a_site_not_updated_has_no_notes_and_its_periods_go_on"),
    ("a note that has not moved is not written", S, ' and (abs(fls._num(n.get("against_now")) - against) >= 0.005 or n.get("vs_target_now") != share)', "", NT + "test_n4_the_hourly_pass_leaves_every_note_and_figure_and_writes_nothing_twice"),
    ("only its writer changes a note", "manifest.json", '"role": "PP FLS Reader",\n     "if_owner": 1,', '"role": "PP FLS Reader",\n     "if_owner": 0,', MF + "test_0_7_a_reader_writes_a_note_and_only_its_writer_changes_it"),
    ("a note prints under its own store", "manifest.json", " if n.store == r.store %}", " %}", NT + "test_n12_the_print_has_each_note_under_its_own_store"),
    ("the print reads on past 200 notes", "manifest.json", "said.more = part|length == 200", "said.more = 0", NT + "test_n12_the_print_has_each_note_under_its_own_store"),
    ("a note with nothing to compare says so", "manifest.json", '\\"%\\" in n.vs_target', '1', NT + "test_n12_the_print_has_each_note_under_its_own_store"),
    ("a note prints as it was typed, never as markup", "manifest.json", '(n.note or \\"\\")|e', '(n.note or \\"\\")', NT + "test_n12_the_print_has_each_note_under_its_own_store"),
    ("a note that is done says so on the print", "manifest.json", "{% if n.done %}", "{% if 0 %}", NT + "test_n12_the_print_has_each_note_under_its_own_store"),
    ("a week still running is not one of the last two", PP_, "if w[2] <= upto][1::-1]", "if w[1] <= upto][1::-1]", TW + "test_t10_last_two"),
    ("the older week stands first", PP_, "if w[2] <= upto][1::-1]", "if w[2] <= upto][:2]", TW + "test_t10_last_two"),
    ("the weeks are worked out before the periods that read them", S, "(not week(r), ", "(week(r), ", TW + "test_t1_a_store_that_falls_and_one_that_rises_on_the_month_and_the_season"),
    ("a week with no target for the store reads none", PP_, """got = [x if "%" in (x or "") else "none" for""", "got = [x for", TW + "test_t6_shut_for_a_week_with_its_targets_with_them_at_0_and_a_store_with_none"),
    ("a company reads its own weeks", S, '{(r["company"], str(r["from_date"])[:10]', '{("Other", str(r["from_date"])[:10]', TW + "test_t7_a_second_company_reads_its_own_weeks"),
    ("a period over reads the weeks that ended in it", S, "company, first, min(last, yesterday), seen, t))", "company, first, yesterday, seen, t))", TW + "test_t3_a_period_that_is_over_reads_the_weeks_that_ended_in_it"),
    ("a season not begun reads no weeks", S, "if upto >= first else []:", "if upto else []:", TW + "test_t4_a_week_the_app_holds_no_record_of_and_a_season_not_begun"),
    ("the update works out an old period once more", S, '"two_weeks" in r and not r["two_weeks"])', '"two_weeks" in r and 0)', TW + "test_t8_the_update_fills_every_period_once_and_a_site_not_updated_is_left_as_it_was"),
    ("a site not updated is not written every hour", S, "        if seen[\"weeks\"] is not None:\n", "        if 1:\n            seen[\"weeks\"] = seen[\"weeks\"] or {}\n", TW + "test_t8_the_update_fills_every_period_once_and_a_site_not_updated_is_left_as_it_was"),
    ("a note filed before the update gets its words", S, '["then_words", "is", "not set"]', '["then_words", "is", "set"]', TW + "test_t8_the_update_fills_every_period_once_and_a_site_not_updated_is_left_as_it_was"),
    ("a note filed before the update gets each its own words", S, 'periods.in_words(fls._num(n.get("against_now")), n.get("vs_target_now"))', 'periods.in_words(fls._num(n.get("against")), n.get("vs_target"))', TW + "test_t8_the_update_fills_every_period_once_and_a_site_not_updated_is_left_as_it_was"),
    ("the line at the top says a week with no figure", PP_, "if '%' in (shares.get('') or '') else 'none'}", "if 1 else 'none'}", TW + "test_t4_a_week_the_app_holds_no_record_of_and_a_season_not_begun"),
    ("a note's now moves in words too", S, '"vs_target_now": share, "now_words": periods.in_words(against, share), ', '"vs_target_now": share, ', TW + "test_d1_a_note_is_blank_until_it_is_filled_in_and_done_stays"),
    ("a day corrected late moves the week after its own", S, "a) - datetime.timedelta(days=7)", "a) - datetime.timedelta(days=0)", TW + "test_t11_a_day_corrected_weeks_later_moves_the_week_after_it_too"),
    ("a site not updated is never asked for a field it lacks", S, '"filed", "against", "vs_target", "against_now"', '"filed", "then_words", "vs_target", "against_now"', TW + "test_t8_the_update_fills_every_period_once_and_a_site_not_updated_is_left_as_it_was"),
    ("behind and ahead where it ends", PP_, "'ahead of' if gap > 0 else 'behind'", "'ahead of' if gap < 0 else 'behind'", TW + "test_g1_the_gap_where_it_ends_ahead_behind_and_on_it"),
    ("a new note shows no money", "manifest.json", '"fieldname": "against",\n     "fieldtype": "Currency",\n     "label": "Then",\n     "options": "currency",\n     "in_list_view": 0,', '"fieldname": "against",\n     "fieldtype": "Currency",\n     "label": "Then",\n     "options": "currency",\n     "in_list_view": 1,', MF + "test_0_8_a_note_not_filled_in_shows_no_figure_on_the_form_nor_in_the_list"),
    ("a note not filled in shows no figure on its form", "manifest.json", '"depends_on": "eval:doc.filed==1"', '"depends_on": ""', MF + "test_0_8_a_note_not_filled_in_shows_no_figure_on_the_form_nor_in_the_list"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s68-canary-")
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
    try:
        import jinja2  # noqa: F401
    except ImportError:
        sys.exit("the canaries need jinja2 (the print's test skips without it): pip install jinja2")
    bad = 0
    for c in CANARIES:
        verdict, last = run(*c)
        bad += verdict != "RED"
        print(f"{verdict:6} {c[0]} — {c[4]} — {last}")
    print(f"{len(CANARIES) - bad} of {len(CANARIES)} canaries RED")
    sys.exit(1 if bad else 0)
