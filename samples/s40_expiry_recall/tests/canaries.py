#!/usr/bin/env python3
"""S40's canaries: each test that guards a lot, a disposal, a receipt, a customer or a shop's secret must go RED when
that check is removed. For each mutation this copies the sample (and the kit folders it uses) to a temporary folder,
runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match
exactly once, and the mutant must compile), runs the test again, and reports RED (caught) or GREEN (a dead test). The
runner is S16's.

    python3 samples/s40_expiry_recall/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RC, CK, M, S, C = "test_recall.Recall.", "test_checks.", "test_many_shops.ManyShops.", "service/app.py", "recall.py"
W = "test_recall.Worklist."
Q = "test_recall.Quarantine."
D = "test_recall.Disposal."
H = "test_handed_over."

CANARIES = [
    # the lot fence
    ("a lot with no expiry is never saved", C, '    if not date_of(lot.get("expiry_date")) and (item is None or item.get("has_expiry_date")):\n        return "no_expiry"\n', "",
     RC + "test_r2_a_lot_with_no_expiry_is_never_saved"),
    ("a lot already disabled is not written again", C, '    if lot.get("disabled"):\n        return "already"\n', "",
     RC + "test_r3_already_blocked_and_unknown_lots_are_named_and_not_written"),
    ("a lot's write carries the row as read", S, '{"disabled": 1, "modified": b.get("modified")}', '{"disabled": 1}',
     RC + "test_r1_a_lot_with_an_expiry_is_blocked_with_the_row_as_read"),
    ("a lot changed meanwhile is reported, never re-written", S, "                    if e.kind == STALE:\n                        outcome = \"changed\"",
     "                    if False:\n                        outcome = \"changed\"", RC + "test_r10_a_lot_changed_meanwhile_is_reported_and_not_written_over"),
    # what is still in the store: a hand-over once, a pick list never (test_handed_over.py)
    ("an order's hand-over counts once", C, '        if kind == "POS Invoice" and doc.get("transaction_mode") == HANDED:\n            continue\n', "",
     H + "HandedOver.test_h1_an_order_handed_over_leaves_nothing_on_the_shelf"),
    ("a sale on an open day waits for its close", C, "_sums(entries, lots, OPEN, lambda q: q < 0)", "{}",
     H + "HandedOver.test_h6_a_sale_on_a_day_still_open_waits_and_a_hand_over_beside_it_does_not"),
    ("what the shop refuses to move is never asked for", C, ", {k: -q for k, q in held(entries, lots).items()}):", ", {}):",
     H + "HandedOver.test_h10_paid_and_not_collected_yet"),
    ("nobody has the packs of a sale to be collected", C, ' \\\n                or r.get("state") == HELD:', ":",
     H + "HandedOver.test_h10_paid_and_not_collected_yet"),
    ("an invoice that moves no stock moves none", S, '[["update_stock", "=", 0]]', '[["update_stock", "=", 9]]',
     H + "HandedOver.test_h12_paid_and_refunded_before_it_was_collected"),
    ("the packs to carry by hand are said", C, '    if kept:\n        words.append("Reserved', '    if False:\n        words.append("Reserved',
     H + "HandedOver.test_h14_one_item_taken_now_and_another_collected_later"),
    ("a store with a pack given back today is not done", S, "                if q <= 1e-9 and store not in waits:", "                if q <= 1e-9:",
     H + "HandedOver.test_h13_given_back_on_a_day_still_open_is_asked_for_after_the_close"),
    ("a corrected depth decides the trace", S, 'depth = clock.get("depth") or notice.get("depth") or "Consumer"', 'depth = notice.get("depth") or "Consumer"',
     H + "Clock.test_k2b_a_corrected_class_that_traces_nobody_keeps_the_earlier_list"),
    ("a pick list's packs are still in the store", S, ', ["voucher_type", "!=", "Pick List"]]', "]",
     H + "HandedOver.test_h3_an_order_waiting_and_its_pick_list"),
    ("Move to quarantine gives the trace no new time", S, '            "modified": notice.get("modified")})\n        self.progress(door, notice_name, {k: q for k, q in stock.items() if k[0] not in q_stores},',
     '            "traced_on": "2027-01-01 00:00:00", "modified": notice.get("modified")})\n        self.progress(door, notice_name, {k: q for k, q in stock.items() if k[0] not in q_stores},',
     H + "TracedOn.test_t1_move_to_quarantine_leaves_the_traces_time"),
    ("a press that traces nobody gives no time", S, '        if depth == "Consumer":         # a press', "        if True:         # a press",
     H + "TracedOn.test_t2_a_press_that_traces_no_customer_gives_no_time"),
    ("a corrected class changes the app's own dates", C, 'wrote = (notice["worked_out"].split("|") + ["", "", ""])[:3]', 'wrote = ["", "", ""]',
     H + "Clock.test_k1_a_corrected_class_and_received_time_change_what_the_app_wrote"),
    ("a typed date is remembered as a person's", C, '            mine.append("")\n', "            mine.append(old)\n",
     H + "Clock.test_k2_a_date_a_person_typed_stays"),
    ("an earlier notice's dates are the app's only when both are one class's", C, " == have[:2]), ", " or True), ",
     H + "Clock.test_k6_a_notice_an_earlier_version_pressed"),
    ("what the app wrote is kept from the first press", C, 'return dict(out, worked_out="|".join(mine))', 'return dict(out, **({"worked_out": "|".join(mine)} if "worked_out" in notice else {}))',
     H + "Clock.test_k1_a_corrected_class_and_received_time_change_what_the_app_wrote"),
    ("a long list is cut to the site's request line", S, "        if cur and n + w > size:", "        if False:",
     H + "EveryAddress.test_a1_a_wide_recall"),
    # the trace
    ("a POS sale's own bundle books no stock", C, "OPEN) if kind == \"POS Invoice\" else", "None) if kind == \"POS Invoice\" else",
     RC + "test_r4_stock_found_per_store_from_the_ledger_never_a_pos_sales_own_bundle"),
    ("the ledger read keeps cancelled moves out", S, '[["docstatus", "=", 1], ["is_cancelled", "=", 0], ["voucher_type"', '[["voucher_type"',
     RC + "test_r4_stock_found_per_store_from_the_ledger_never_a_pos_sales_own_bundle"),
    ("a till sale whose day is open is a customer", C, 'SALES = ("POS Invoice", "Sales Invoice", "Delivery Note")',
     'SALES = ("Sales Invoice", "Delivery Note")', RC + "test_r6_customers_supplied_at_consumer_depth_a_till_sale_before_and_after_its_day_closes"),
    ("customers only at consumer depth", S, '        if depth == "Consumer":\n            docs = {}', "        if True:\n            docs = {}",
     RC + "test_r7_retail_depth_traces_no_customer"),
    ("the clock never overwrites the notice's own", C, "        if old and old != app:", "        if False:",
     RC + "test_r8_the_clock_fills_what_the_notice_left_blank_and_never_overwrites"),
    ("a store's own status is kept", S, '{"qty_found": q, "modified": r.get("modified")}', '{"qty_found": q, "status": "To do", "modified": r.get("modified")}',
     RC + "test_r9_a_store_progress_per_store_and_a_stores_own_work_kept"),
    ("the pharmacist's action is kept", C, '    return kept or "To check"\n', '    return "To check"\n',
     W + "test_w3_the_pharmacists_action_is_kept_across_a_refresh"),
    ("a lot with its own price reads Marked down", C, '    if priced and kept in (None, "", "To check", "Marked down"):\n        return "Marked down"\n', "",
     W + "test_w6_a_marked_down_lot_shows_its_price_and_end_and_reads_marked_down"),
    ("Marked down by hand with no price goes back", C, '    if not priced and kept == "Marked down":\n        return "To check"\n', "",
     W + "test_w7_marked_down_by_hand_with_no_price_goes_back_to_to_check"),
    ("only today's price is the lot's", C, "        if (frm and frm > today) or (upto and upto < today):\n            continue\n        uom, stock_uom", "        uom, stock_uom",
     W + "test_w6_a_marked_down_lot_shows_its_price_and_end_and_reads_marked_down"),
    ("of several lists, the lowest price", C, '                                                      x[1]["price_list_rate"]))[1]', '                                                      -x[1]["price_list_rate"]))[1]',
     W + "test_w6_a_marked_down_lot_shows_its_price_and_end_and_reads_marked_down"),
    ("a buying price is never the lot's selling price", S, '[["selling", "=", 1], *recall.GENERAL]', "recall.GENERAL",
     W + "test_w6_a_marked_down_lot_shows_its_price_and_end_and_reads_marked_down"),
    ("one customer's price is never read", C, '["customer", "is", "not set"], ', "",
     W + "test_w8_a_price_made_for_one_customer_never_leaves_the_site_and_is_not_the_lots"),
    ("one supplier's price is never read", C, '["customer", "is", "not set"], ["supplier", "is", "not set"]', '["customer", "is", "not set"]',
     W + "test_w8b_a_price_made_with_one_supplier_the_same"),
    ("no field the worklist does not use", S, '"Item Price", ["batch_no", ', '"Item Price", ["name", "batch_no", ',
     W + "test_w8d_only_what_the_worklist_uses_is_asked_for"),
    ("only medicine lots are listed with no expiry", C, ' or not (items.get(b.get("item")) or {}).get("has_expiry_date")', "",
     W + "test_w4_medicine_lots_with_no_expiry_listed_and_others_not"),
    ("the stock unit's price before a lower one", C, '        other = (uom not in ("", stock_uom), pack > 1)', "        other = (False, False)",
     W + "test_w9_a_lot_sold_by_the_box_and_by_the_tablet_shows_the_tablets_price"),
    ("another unit's price names its unit", C, '(f" per {row[\'per\']}" if row.get("per") else "")', '""',
     W + "test_w9_a_lot_sold_by_the_box_and_by_the_tablet_shows_the_tablets_price"),
    ("the newest of two prices in force", C, "-frm.toordinal() if frm else 0, ", "", W + "test_w9b_of_two_prices_in_force_the_newest_as_the_till_charges"),
    ("a row that names the unit before one that names none", C, "0, not uom, rate)", "0, rate)",
     W + "test_w9b_of_two_prices_in_force_the_newest_as_the_till_charges"),
    # the item's schedule field, and nothing else of the item
    ("a listed item's plain field is read", S, "return {r[\"name\"]: {field: r.get(field)} for r in rows}", "return {r[\"name\"]: {field: None} for r in rows}",
     CK + "OnlyTheSchedule.test_s1_a_listed_item_an_unlisted_one_and_both_together"),
    ("only the schedule's own columns", S, '[f"{field}.schedule", f"{field}.effective_from"], [', '["valuation_rate", f"{field}.schedule", f"{field}.effective_from"], [',
     CK + "OnlyTheSchedule.test_s2_nothing_else_of_the_item_leaves_the_site"),
    ("a dotted field name reads nothing", S, "if not codes or not field.isidentifier():", "if not codes:",
     CK + "OnlyTheSchedule.test_s3_a_field_that_no_longer_exists_is_refused_in_words_never_left_waiting"),
    ("a field that is gone is no error", S, "                if columns == [field]:\n                    return {}\n                continue", "                raise",
     CK + "OnlyTheSchedule.test_s3_a_field_that_no_longer_exists_is_refused_in_words_never_left_waiting"),
    ("a table with no first day is read", S, ', [f"{field}.schedule"]):', "):", CK + "OnlyTheSchedule.test_s4b_a_table_with_no_first_day_lists_its_schedules"),
    ("every schedule row of an item counts", S, "docs.setdefault(r[\"name\"], {field: []})[field].append({k: r.get(k) for k in (\"schedule\", \"effective_from\")})", "docs.setdefault(r[\"name\"], {field: [{k: r.get(k) for k in (\"schedule\", \"effective_from\")}]})",
     CK + "OnlyTheSchedule.test_s6_a_schedule_not_yet_in_force_and_two_on_one_item"),
    ("a site that does not answer is no missing field", S, "                if e.code not in (404, 417):\n                    raise\n                if columns", "                if columns",
     CK + "OnlyTheSchedule.test_s8_a_site_that_does_not_answer_the_second_read_is_no_missing_field"),
    ("a hidden schedule is never no schedule", S, "            if not all(\"schedule\" in r for r in rows):\n                return {}\n", "",
     CK + "OnlyTheSchedule.test_s4c_a_field_the_apps_role_may_not_read_is_refused_in_words_never_let_through"),
    ("a hidden plain field is no error", S, "not in (404, 417):", "!= 417:",
     CK + "OnlyTheSchedule.test_s4c_a_field_the_apps_role_may_not_read_is_refused_in_words_never_let_through"),
    ("an item that may not be read is said", S, "            if not codes <= {r[\"name\"] for r in rows}:", "            if False:",
     CK + "OnlyTheSchedule.test_s5_an_item_the_app_may_not_read_is_refused_in_words"),
    # a step the customer added to the workflow
    ("an added state holds the stock", C, 'rec.get("workflow_state") == f"{PREFIX} Visit recorded" and all(', "all(",
     CK + "ARetailersOwnStep.test_o1_a_record_waiting_in_the_added_state_lets_nothing_leave_and_says_where_it_is"),
    # receiving
    ("a short-dated lot is refused", C, "            if left >= least:\n                continue\n", "            continue\n",
     CK + "Receipt.test_c2_a_short_dated_lot_is_refused"),
    ("an LOU covers only its own days", C, "                if left < lou:", "                if False:",
     CK + "Receipt.test_c4_a_letter_of_undertaking_for_more_days_than_the_lot_has_is_refused"),
    ("a tick with no days is no letter", C, "            if lou > 0:", "            if line.get(f(\"lou\")) or lou > 0:",
     CK + "Receipt.test_c5_a_tick_with_no_days_is_no_letter"),
    ("an expired lot is refused before any exemption", C, "            if left <= 0:\n                out.append(f\"Row {i}: lot {lot} expired on {exp}.\")\n                continue\n", "",
     CK + "Receipt.test_c6_an_expired_lot_is_refused_even_exempt_or_with_a_letter"),
    ("a blank pack date asks for nothing", C, "            if pack is not None and pack != exp:", "            if pack != exp:",
     CK + "Receipt.test_c9_the_lots_own_expiry_is_judged_when_no_pack_date_is_typed"),
    ("every reason that fits is shown", C, "        shown.append(p)", "        break",
     CK + "Receipt.test_c14c_every_reason_that_fits_is_shown_never_a_bare_plus_one_more"),
    ("days left count from today", C, "    since = max(today, posting) if posting else today", "    since = posting or today",
     CK + "Receipt.test_c9d_a_backdated_receipt_counts_from_today"),
    ("a line rejected whole is not judged", C, '        if isinstance(line.get("qty"), (int, float)) and line["qty"] <= 0 and line.get("rejected_qty"):\n            continue',
     "        if False:\n            continue", CK + "Receipt.test_c9e_a_line_rejected_whole_is_not_judged"),
    ("the ERP user matched whatever its case", C, "user.strip().lower() in {u.lower() for u in", "user.strip() in {u for u in",
     CK + "Receipt.test_c9g_the_erp_user_is_matched_whatever_its_case"),
    ("the pack's date must be the lot's", C, "            if pack is not None and pack != exp:", "            if False:",
     CK + "Receipt.test_c10_a_pack_expiry_that_differs_from_the_lot_is_refused"),
    ("a line with no lot is refused", C, "        if not lots:\n            out.append(f\"Row {i}: name the lot", "        if False:\n            out.append(f\"Row {i}: name the lot",
     CK + "Receipt.test_c11_a_line_with_no_lot_or_a_lot_with_no_expiry_is_refused"),
    ("the bundle's lots are judged", C, "    for lot, q in (bundle_lots.get(line.get(\"serial_and_batch_bundle\")) or {}).items():", "    for lot, q in {}.items():",
     CK + "Receipt.test_c12_the_bundles_lots_are_judged"),
    ("the ERP's receipt is flagged, never refused", C, "    if erp:\n        return {\"verdict\": \"fill\"", "    if False:\n        return {\"verdict\": \"fill\"",
     CK + "Receipt.test_c16_the_erps_own_receipt_is_flagged_never_refused"),
    ("the supplier's number when the settings ask", C, '    if settings.get("supplier_note_required") and not', "    if False and not",
     CK + "Receipt.test_c14_the_suppliers_number_is_required_when_the_settings_say_so"),
    ("the supplier's number comes after the shelf life", C, "    return out + note\n", "    return note + out\n",
     CK + "Receipt.test_c14b_a_short_dated_lot_comes_before_the_missing_suppliers_number"),
    # disposal
    ("a recalled lot moved to a store is left to the till's refusal", C,
     '        if line.get("t_warehouse") and any((batches.get(lot) or {}).get("disabled") for lot in lots):',
     '        if False:', CK + "Disposal.test_d7b_a_recalled_lot_moved_to_a_selling_store_is_left_to_the_tills_own_refusal"),
    ("an issue of a recalled lot is still a disposal", C, '        if line.get("t_warehouse") and any((batches.get(lot)',
     '        if any((batches.get(lot)', CK + "Disposal.test_d7b_a_recalled_lot_moved_to_a_selling_store_is_left_to_the_tills_own_refusal"),
    ("a disposal needs a record", C, "        if not rec_name:", "        if False:",
     CK + "Disposal.test_d1_a_controlled_disposal_with_no_record_is_refused"),
    ("the visit's signed form is needed", C, '("officer_name", "authority", "visit_date", "signed_form")', '("officer_name", "authority", "visit_date")',
     CK + "Disposal.test_d2_a_record_whose_visit_is_not_recorded_is_refused"),
    ("the record must cover the quantity", C, "            if covered.get((code, lot), 0.0) + 1e-9 < q:", "            if (code, lot) not in covered:",
     CK + "Disposal.test_d4_a_record_that_does_not_cover_the_quantity_or_the_lot_is_refused"),
    ("no schedule field is never 'not controlled'", C, "    if not isinstance(item_doc, dict) or field not in item_doc:\n        raise NoScheduleField(field)\n", "",
     CK + "Disposal.test_d5_an_item_without_the_schedule_field_is_refused_loudly"),
    ("any issue of a witnessed item is a disposal", C, '        if not written_off and not (leaves and line.get("t_warehouse") not in q_stores):',
     '        if not (leaves and line.get("t_warehouse") not in q_stores):', CK + "Disposal.test_d8b_any_issue_of_a_witnessed_item_is_a_disposal_damaged_good_stock_too"),
    ("stock leaving quarantine by any purpose", C, '        if not written_off and not (leaves and line.get("t_warehouse") not in q_stores):',
     "        if not written_off:", CK + "Disposal.test_d8c_stock_leaving_quarantine_for_anywhere_else_is_a_disposal_whatever_the_purpose"),
    ("one visit covers its lines once", C, "    for k, q in (used or {}).items():\n        covered[k] = covered.get(k, 0.0) - q\n", "",
     CK + "Disposal.test_d8d_one_visit_covers_its_lines_once"),
    ("the record is for the line's store", C, '        if record.get("store") and record["store"] != line.get("s_warehouse"):', "        if False:",
     CK + "Disposal.test_d8e_the_record_is_for_the_lines_store_and_its_visit_not_after_the_disposal"),
    ("the record must be locked", C, "        if not locked:", "        if False:",
     CK + "Disposal.test_d8f_records_not_locked_refuse_every_disposal"),
    ("quantities in the stock unit", C, '    for k in ("transfer_qty", "stock_qty"):', '    for k in ():',
     CK + "Disposal.test_d8g_quantities_are_compared_in_the_stock_unit"),
    ("a count never disposes", C, "        out.append(f\"Row {i}: a count may not dispose of {code}: issue it naming its Disposal Record.\")", "        pass",
     CK + "Count.test_k1_a_count_never_disposes_of_witnessed_quarantined_or_blocked_stock"),
    ("a lot of an item without expiry tracking is blocked", C, ' and (item is None or item.get("has_expiry_date"))', "",
     RC + "test_r2b_a_lot_of_an_item_that_does_not_track_expiry_is_blocked"),
    ("no progress record for a quarantine store", S, "{k: q for k, q in stock.items() if k[0] not in recall.quarantines(settings)}", "stock",
     RC + "test_r6c_no_store_progress_for_a_quarantine_store"),
    ("a recalled no-expiry lot is marked", S, '            m["recalled"] = 1 if m["batch"] in recalled else 0', '            m["recalled"] = 0',
     W + "test_w4b_a_no_expiry_lot_on_a_recall_notice_is_marked"),
    ("a schedule not yet in force does not count", C, "        if frm is None or on is None or frm <= on:", "        if True:",
     CK + "Disposal.test_d11_a_schedule_not_yet_in_force_does_not_count"),
    # the review's second round
    ("the visit is not after the posting date", C, "        if visit is not None and visit > posting:", "        if False:",
     CK + "Disposal.test_d8h_a_visit_after_a_backdated_disposal_is_refused"),
    ("a consumption writes off", C, '        written_off = not line.get("t_warehouse") and not made', "        written_off = False",
     CK + "Disposal.test_d8i_a_consumption_writes_off_and_only_a_repack_into_a_witnessed_item_transforms"),
    ("a repack into an unscheduled item launders nothing", C, "            made = all(witnessed(", "            made = any(witnessed(",
     CK + "Disposal.test_d8i_a_consumption_writes_off_and_only_a_repack_into_a_witnessed_item_transforms"),
    ("no quarantine store is loud", C, "        if not q_stores:\n            out.append", "        if False:\n            out.append",
     CK + "Disposal.test_d8j_no_quarantine_store_named_refuses_a_disposal_loudly_and_nothing_else"),
    ("a flagging lock rule locks nothing", C, ' or (rule.get("mode") or "refuse") != "refuse":', ":",
     CK + "Disposal.test_d8k_a_lock_rule_left_on_but_made_to_flag_or_emptied_or_bypassed_locks_nothing"),
    ("the lock covers the visit's state", C, '    return f"{PREFIX} Visit recorded" in states and all(', "    return all(",
     CK + "Disposal.test_d8k_a_lock_rule_left_on_but_made_to_flag_or_emptied_or_bypassed_locks_nothing"),
    ("the lock covers the lines and the visit", C, " and all(k in fields_ for k in LOCKED_FIELDS) \\", " and True \\",
     CK + "Disposal.test_d8k_a_lock_rule_left_on_but_made_to_flag_or_emptied_or_bypassed_locks_nothing"),
    ("the lock covers the prior notice's date", C, '"visit_date", "signed_form", "prior_notice_on")', '"visit_date", "signed_form")',
     CK + "Disposal.test_d8k_a_lock_rule_left_on_but_made_to_flag_or_emptied_or_bypassed_locks_nothing"),
    ("the lock lets no role past", C, "        and not lines(rule.get(\"bypass_roles\"))", "        and True",
     CK + "Disposal.test_d8k_a_lock_rule_left_on_but_made_to_flag_or_emptied_or_bypassed_locks_nothing"),
    ("earlier draws in units", S, 'transfer_qty=(r.get("transfer_qty") or 0) * 1000)', 'transfer_qty=(r.get("transfer_qty") or 0))',
     CK + "Disposal.test_d8l_earlier_draws_are_read_in_units_and_this_entry_never_counts_against_itself"),
    ("this entry never counts against itself", S, '                                 ["name", "!=", fields.get("name") or ""]])', "                                 ])",
     CK + "Disposal.test_d8l_earlier_draws_are_read_in_units_and_this_entry_never_counts_against_itself"),
    ("the ERP's stock entry is flagged", S, "        if not erp:\n            return recall.disposal_answer(problems)", "        if True:\n            return recall.disposal_answer(problems)",
     CK + "Disposal.test_d8m_the_erps_stock_entries_are_flagged_never_refused"),
    ("the lot fits the receipt grid", "manifest.json", '"field_name": "net_amount",\n   "property": "in_list_view",\n   "value": 0,', '"field_name": "net_amount",\n   "property": "in_list_view",\n   "value": 1,',
     "test_manifest.ManifestTest.test_the_receipt_grid_shows_lot_pack_expiry_and_the_letters_days_beside_the_quantity"),
    ("an open-day till return is not moved", C, "_sums(entries, lots, OPEN, lambda q: q < 0)", "_sums(entries, lots, OPEN)",
     Q + "test_q3b_a_till_return_on_an_open_day_is_not_moved"),
    ("a lot not blocked again is said even when the transfer failed", S, "            if unblocked:                       # the one thing", "            if False:                       # the one thing",
     Q + "test_q4e_a_lot_not_blocked_again_is_said_even_when_the_transfer_failed"),
    ("the problems come first", C, "    if moved:\n        entries", "    if False:\n        entries",
     Q + "test_q1_each_stores_stock_moves_to_quarantine_and_the_lot_stays_blocked"),
    ("of several, the store's own parent", C, '    if len(same) > 1 and me.get("parent_warehouse"):', "    if False:",
     Q + "test_q6b_of_a_companys_quarantine_stores_the_one_under_the_stores_own_parent_is_used"),
    # Move to quarantine (PH-AF2B A1 job 3)
    ("the lot is blocked again whatever happened", S, "        unblocked = []\n        for lot in lifted:", "        unblocked = []\n        for lot in []:",
     Q + "test_q3_a_refused_transfer_is_named_and_the_lot_is_blocked_again"),
    ("a lot not blocked again is said", S, "            except TenantError:\n                unblocked.append(lot)", "            except TenantError:\n                pass",
     Q + "test_q4_a_lot_the_app_cannot_block_again_is_said_first"),
    # the disposal: prepared from the notice, issued from its record (PH-AF2C A4)
    ("a disposal's issue blocks its lots again", S, "        finally:\n            unblocked = self.reblock(door, lifted)\n        if err is not None and not unblocked and",
     "        finally:\n            unblocked = []\n        if err is not None and not unblocked and",
     D + "test_i1_make_stock_entry_takes_the_destroyed_packs_off_and_the_lot_stays_blocked"),
    ("a disposal's issue unblocks its lots for its own post", S, "            self.lift(door, got, lots, lifted)\n", "",
     D + "test_i1_make_stock_entry_takes_the_destroyed_packs_off_and_the_lot_stays_blocked"),
    ("the issue names its disposal record", S, "key: name, \"items\": rows,", "\"items\": rows,",
     D + "test_i1_make_stock_entry_takes_the_destroyed_packs_off_and_the_lot_stays_blocked"),
    ("a disposal is issued once", S, "        if done:\n            return recall.message(\"Make stock entry\"", "        if False:\n            return recall.message(\"Make stock entry\"",
     D + "test_i2_a_second_press_issues_nothing_more"),
    ("a refused issue is said, not raised", S, " and (err.code in (401, 403) or err.kind == STALE):", ":",
     D + "test_i3_a_refused_issue_is_said_and_the_lot_is_blocked_again"),
    ("a timed-out issue is said, never claimed", S, "timed_out=err is not None and err.code is None)", "timed_out=False)",
     D + "test_i7_a_post_not_answered_in_time_is_said_and_a_second_press_checks"),
    ("the issue takes the record's count", S, 'rows = [dict({"item_code": x["item"], "qty": x["qty"],', 'rows = [dict({"item_code": x["item"], "qty": 1,',
     D + "test_i8_the_lots_count_comes_off_its_own_store_and_lot_only"),
    ("the issue names the record's lot", S, '**({"batch_no": x["batch"], "use_serial_batch_fields": 1} if x["batch"] else {})', "**{}",
     D + "test_i8_the_lots_count_comes_off_its_own_store_and_lot_only"),
    ("never more than the store holds", S, "            problems = recall.over_held(", "            problems = [] and recall.over_held(",
     D + "test_i9_never_more_than_the_store_holds_even_where_the_shop_allows_negative_stock"),
    ("a line counted 0 is left out", C, "        if q == 0:\n            continue\n", "",
     D + "test_i5_a_line_counted_0_is_left_out_and_a_record_with_no_count_is_never_issued"),
    ("the app's user refused is said after the lot is blocked again", S, "            raise err                           # not allowed", "            pass                           # not allowed",
     D + "test_i10_the_shop_refusing_the_apps_user_is_said_and_the_lot_is_blocked_again"),
    ("a hand-made record naming none of the lots is not this notice's", S, "                    and x.get(\"batch\") in lots]", "]",
     D + "test_p5_a_hand_made_record_with_no_lot_is_not_this_notices_and_is_never_issued"),
    ("a lot-tracked line with no lot is never issued", C, '        if not row.get("batch") and row["item"] in by_lot:', "        if False:",
     D + "test_p5_a_hand_made_record_with_no_lot_is_not_this_notices_and_is_never_issued"),
    ("a waiting record's count against the store's", C, ' if abs(a - b) > 1e-9 else ""', ' if False else ""',
     D + "test_p6_a_waiting_records_count_set_to_what_was_destroyed_is_said_beside_the_stores"),
    ("the move's words fit their 140", C, "    while k > 1 and len(text(k)) > most:", "    while False:",
     Q + "test_q6c_the_answer_names_each_store_its_count_and_where_it_went_in_140_characters"),
    ("the shop's own selling list first", S, "prices, today, home, currency, {b:", "prices, today, None, currency, {b:",
     W + "test_w6b_the_shops_own_selling_list_first_then_the_lowest_in_its_currency"),
    ("only the shop's own currency", C, '        if currency and r.get("currency") != currency:\n            continue\n', "",
     W + "test_w6b_the_shops_own_selling_list_first_then_the_lowest_in_its_currency"),
    ("a prepared disposal is Recalled", S, '"reason": "Recalled"', '"reason": "Expired"',
     D + "test_p1_one_record_per_quarantine_store_filled_from_the_notice_and_opened"),
    ("a waiting record gets no second", S, "            if store in waiting:", "            if False:",
     D + "test_p2_a_second_press_makes_no_second_record_while_its_stock_entry_is_not_made"),
    ("one record per quarantine store", C, "            out.setdefault(store, []).append(", "            out.setdefault(\"\", []).append(",
     D + "test_p3_each_quarantine_store_gets_its_own_record_for_its_own_stores_disposal_check"),
    ("only quarantine stock is disposed of", S, ".items() if k[0] in q_stores}\n        if not held:", ".items()}\n        if not held:",
     D + "test_p4_before_the_move_nothing_is_prepared_and_the_next_step_is_named"),
    ("a line with no count is never issued", C, "        problems.append(\"no line has a count above 0\")", "        pass",
     D + "test_i5_a_line_counted_0_is_left_out_and_a_record_with_no_count_is_never_issued"),
    ("a store with two quarantine stores is named, never guessed", C, "    return same[0] if len(same) == 1 else None", "    return same[0] if same else None",
     Q + "test_q6_a_company_with_two_quarantine_stores_names_one_on_the_stores_progress"),
    ("a quarantine store is never a store to empty", C, " if q > 1e-9 and k[0] not in q_stores}", " if q > 1e-9}",
     Q + "test_q2_a_second_press_moves_nothing_more_and_after_the_close_settles_the_store"),
    ("another depth never wipes customers", S, '        if depth == "Consumer":         # a press at another depth', '        if True:         # a press at another depth',
     RC + "test_r15_a_press_at_another_depth_never_wipes_customers_already_traced"),
    ("only the listed schedules", C, "    return bool(have) and (not wanted or any(s in wanted for s in have))", "    return bool(have)",
     CK + "Disposal.test_d10_only_the_listed_schedules_need_the_visit"),
    ("an unreadable item is refused", C, '            out.append(f"Row {i}: the app could not read item {code}.")', "            pass",
     CK + "Receipt.test_c20_an_item_the_app_cannot_read_is_refused"),
    ("a record that is not there is refused", S, "                if e.code != 404:\n                    raise\n            # what earlier", "                raise\n            # what earlier",
     CK + "Disposal.test_d16_a_record_that_is_not_there_is_refused"),
    # the shop's secrets and keys
    ("each door has its own secret", S, '            return [s for s in [self.secrets.get(sub)] if s], self.tenant',
     '            return [s for s in self.secrets.values() if s], self.tenant', RC + "test_r13_a_press_must_be_signed_with_the_buttons_own_secret"),
    ("the signature is checked", S, "        if not secrets or all(recall.verify(ts, sig, raw, s, self.now) for s in secrets):",
     "        if not secrets:", M + "test_another_shops_or_another_doors_secret_and_an_unknown_site_are_refused"),
    ("the library's fields follow its prefix", C, '    PREFIX, P = prefix, prefix.lower().replace(" ", "_")', '    PREFIX = prefix',
     M + "test_the_receipt_reads_the_librarys_item_fields"),
    # the test call (X-iVendNext-Test: 1, tools/app_template/service/testcall.py): checked as a real call, never the handler
    ("a test call never reaches the handler", "service/app.py", "if testcall.is_test(headers):", "if False:",
     "test_recall.TestCall.test_a_signed_test_call_is_answered_ok_without_the_handler"),
    ("a test call is answered only where its route matches", "service/app.py",
     '        if path in ROUTES:\n            return self.call(ROUTES[path], headers, raw)\n',
     '        if testcall.is_test(headers):\n            return testcall.answer("x")\n        if path in ROUTES:\n            return self.call(ROUTES[path], headers, raw)\n',
     "test_recall.TestCall.test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s40-canary-")
    try:
        kit = os.path.dirname(os.path.dirname(ROOT))
        dest = os.path.join(tmp, "r", "samples", os.path.basename(ROOT))
        shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns("__pycache__", ".env.local"))
        for sub in ("tools/manifest", "tools/app_template", "tools/contracts", "contracts"):
            shutil.copytree(os.path.join(kit, sub), os.path.join(tmp, "r", sub), ignore=shutil.ignore_patterns("__pycache__"))
        base = subprocess.run([sys.executable, "-m", "unittest", test], cwd=os.path.join(dest, "tests"),
                              capture_output=True, text=True, timeout=120)
        if base.returncode:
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
