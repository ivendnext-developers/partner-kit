#!/usr/bin/env python3
"""S74's canaries: each test that guards a retailer's secret, one run a press, a Done run, which sales count (submitted,
Sale or Order mode, not returns, the store's tills, the period), the POS days' taps, the week, the period and the
stores of a blank run, a store worked out again with its lines deleted first, the place kept between presses, the
press's time, the pass and what it holds, the site without the POS days' table, the stock, the service's words or the
manifest's fences must go RED when that check is removed. For each mutation this copies the sample (and the kit folders
it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE
change (the anchor must match exactly once, and a Python mutant must compile), runs the test again, and reports RED
(the test caught it) or GREEN (a dead test). The runner is S68's: a defect there is a defect here.

    python3 samples/s74_lost_sales/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T, M, S, D = "test_service.ServiceTest.", "test_service.ManyRetailers.", "service/app.py", "lsr.py"
O = "test_service.OneStoreAPress."
C = "test_core."
MF, MJ = "test_manifest.ManifestTest.", "manifest.json"
S1 = T + "test_s1_a_blank_run_works_out_every_store_over_the_last_four_whole_weeks"
S2 = T + "test_s2_one_grouped_read_per_record_type_and_store_for_sales_in_sale_or_order_mode_not_returns"

CANARIES = [
    ("only a missing table is taken for one, never any refusal", S, '                if err.code != 417 and err.kind != "AttributeError":', "                if False:",
     T + "test_s8b_the_same_on_a_site_that_answers_417_and_another_500_is_not_taken_for_it"),
    ("the run's totals are counted by a field the record API accepts", S, '"count(name) as line_count"', '"count(*) as line_count"',
     T + "test_s1_a_blank_run_works_out_every_store_over_the_last_four_whole_weeks"),
    ("the taps are counted by a field the record API accepts", S, '"count(`tabLost Sale`.name) as taps"', '"count(*) as taps"',
     T + "test_s1_a_blank_run_works_out_every_store_over_the_last_four_whole_weeks"),
    # the press's own checks
    ("the press's signature is checked", S, "        if not secrets or all(lsr.verify(ts, sig, raw, s.decode()) for s in secrets):",
     "        if not secrets:", T + "test_s10_a_press_signed_with_another_secret_or_too_old_is_refused_before_any_read"),
    ("a stale press is refused", D, " or abs((now or time.time()) - int(ts)) > SKEW_S:", ":",
     T + "test_s10_a_press_signed_with_another_secret_or_too_old_is_refused_before_any_read"),
    ("one run a press", D, '    if len(ctx["records"]) != 1:', '    if not ctx["records"]:',
     T + "test_s11_a_press_on_anything_but_one_run_is_refused_before_any_read"),
    ("only runs are pressed", D, ' or rec.get("doctype") != RUN or not isinstance', " or not isinstance",
     T + "test_s11_a_press_on_anything_but_one_run_is_refused_before_any_read"),
    ("a done run is not worked out again", S, "        if status == lsr.DONE:", "        if False:",
     T + "test_s4_a_done_run_is_refused_in_words_and_reads_nothing_else"),
    # which taps count
    ("a return is not counted", S, '            filters += [["is_return", "=", 0], ["transaction_mode", "in", lsr.SALE_MODES]]',
     '            filters += [["transaction_mode", "in", lsr.SALE_MODES]]', S1),
    ("a quote is not a sale", D, 'SALE_MODES = ["Sale", "Order"]', 'SALE_MODES = ["Sale", "Order", "Quotation"]', S1),
    ("an order is a sale", D, 'SALE_MODES = ["Sale", "Order"]', 'SALE_MODES = ["Sale"]', S1),
    ("a mode only on sales", S, '        if doctype == "POS Invoice":    # a sale', '        if True:    # a sale', S1),
    ("only submitted sales and days", S, 'filters = [["docstatus", "=", 1], ["pos_profile", "in", tills], ',
     'filters = [["pos_profile", "in", tills], ', S1),
    ("only the store's tills", S, '["pos_profile", "in", tills], ["posting_date"', '["posting_date"', S1),
    ("a disabled till's sales are the store's", D, 'p.get("warehouse") == store})',
     'p.get("warehouse") == store and not int(p.get("disabled") or 0)})', S1),
    ("the period is read by the site", S, ', ["posting_date", "between", [start, end]], TAPPED]', ", TAPPED]", S2),
    ("only sales with a tap are read", S, '["posting_date", "between", [start, end]], TAPPED]',
     '["posting_date", "between", [start, end]]]', S2),
    ("one grouped read by day and item", S, 'TAP_GROUP = "posting_date, item_code"', 'TAP_GROUP = "posting_date"', S2),
    ("a tap outside the period is not counted", D, "if not item or day is None or not start <= day <= end or taps <= 0:",
     "if not item or day is None or taps <= 0:", C + "Count.test_taps_by_week_and_item_the_days_counted_apart_and_nothing_outside_the_period"),
    ("a row with no item is not a tap", D, "if not item or day is None or", "if day is None or",
     C + "Count.test_taps_by_week_and_item_the_days_counted_apart_and_nothing_outside_the_period"),
    ("a tap with no sale open is counted apart", D, "            if kind:\n                c[1] += taps", "            if True:\n                c[1] += taps",
     C + "Count.test_taps_by_week_and_item_the_days_counted_apart_and_nothing_outside_the_period"),
    # the week, the period and the stores
    ("the week starts on its first day", D, "(day.weekday() - first) % 7", "(day.weekday()) % 7",
     C + "Week.test_a_day_falls_in_the_week_that_starts_on_the_first_day"),
    ("the site's first day is read", S, 'first = lsr.first_weekday((settings or {}).get("first_day_of_the_week"))',
     'first = lsr.first_weekday("Sunday")', T + "test_s3_the_week_starts_on_the_sites_first_day"),
    ("Sunday when the site names none", D, 'DEFAULT_FIRST_DAY = "Sunday"', 'DEFAULT_FIRST_DAY = "Monday"',
     C + "Week.test_the_first_day_is_the_sites_and_sunday_when_unset"),
    ("four whole weeks", D, "WEEKS = 4 ", "WEEKS = 5 ", C + "Period.test_blank_dates_are_the_last_four_whole_weeks"),
    ("a blank To is last week's last day", D, "to = given_to or week_of(today, first) - datetime.timedelta(days=1)",
     "to = given_to or today", C + "Period.test_blank_dates_are_the_last_four_whole_weeks"),
    ("given dates are whole weeks", D, "    return week_of(start, first), week_of(to, first) + datetime.timedelta(days=6)",
     "    return start, to", C + "Period.test_given_dates_are_whole_weeks_so_no_run_writes_part_of_a_week"),
    ("each retailer its share of the pass", S, "                share = Clock(max(t.rest() / (len(sites) - i), 1.0), PASS_READ_S, self.clock)",
     "                share = t", "test_service.EachSiteItsShare.test_a_large_run_at_one_retailer_leaves_the_next_retailer_its_share_of_the_pass"),
    ("a run being worked out keeps its dates", MJ, '"no_copy": 1,\n     "read_only_depends_on": "eval:doc.status!=\'Draft\'"\n    },\n    {\n     "fieldname": "to_date"',
     '"no_copy": 1\n    },\n    {\n     "fieldname": "to_date"', MF + "test_a_run_being_worked_out_keeps_its_dates_and_stores"),
    ("From after To says so", D, "    if start > to:", "    if False:",
     T + "test_s13_dates_it_cannot_use_say_what_to_fix_and_write_nothing"),
    ("a store marked a retail store", D, 'if int(w.get("custom_is_retail_store") or 0) or w["name"] in selling:',
     'if w["name"] in selling:', C + "Stores.test_a_store_is_marked_or_sold_from_by_an_enabled_till_and_never_disabled_or_a_group"),
    ("a disabled store is no store", D, 'or int(w.get("disabled") or 0) or int(w.get("is_group") or 0):',
     'or int(w.get("is_group") or 0):', C + "Stores.test_a_store_is_marked_or_sold_from_by_an_enabled_till_and_never_disabled_or_a_group"),
    ("a group is no store", D, ' or int(w.get("is_group") or 0):', ":",
     C + "Stores.test_a_store_is_marked_or_sold_from_by_an_enabled_till_and_never_disabled_or_a_group"),
    ("only an enabled till makes a store", D, 'if isinstance(p, dict) and not int(p.get("disabled") or 0)}',
     "if isinstance(p, dict)}", C + "Stores.test_a_store_is_marked_or_sold_from_by_an_enabled_till_and_never_disabled_or_a_group"),
    ("the stores are read whole, never naming the mark", S, 'lambda: door.rows("Warehouse", ["*"],',
     'lambda: door.rows("Warehouse", ["name", "disabled", "custom_is_retail_store"],', S1),
    ("the first press names the stores on the run", S, '                start_up["stores"] = [{"store": s} for s in stores]',
     "                pass", S1),
    ("no store says what to do", S, '            if not stores:\n                return NO_STORES.format(name), "warning"', "",
     T + "test_s14_no_store_says_what_to_do"),
    # one store worked out once
    ("a store's earlier lines are deleted first", S,
     '        together([lambda n=r["name"]: door.delete(lsr.LINE, n, timeout=t.left()) for r in old if r.get("name")], WRITERS)',
     "        pass", T + "test_s5_a_store_worked_out_again_loses_its_earlier_lines_first_so_nothing_counts_twice"),
    ("only the store's lines of the run's weeks are deleted", S, '[["store", "=", store], ["week", "between", weeks]]',
     '[["store", "=", store]]', T + "test_s5_a_store_worked_out_again_loses_its_earlier_lines_first_so_nothing_counts_twice"),
    ("each store, week and item once: the latest run's count", S, '[["store", "=", store], ["week", "between", weeks]]',
     '[["run", "=", run], ["store", "=", store], ["week", "between", weeks]]',
     T + "test_s5b_runs_over_the_same_weeks_leave_each_store_week_and_item_once_the_latest_count"),
    ("the place is kept after each store", S, '{"stores_worked": done, "what_happened"', '{"what_happened"',
     T + "test_s7_a_press_that_runs_out_of_time_says_how_many_are_left_and_the_pass_finishes"),
    ("a run carries on where it stopped", S, 'done = int(lsr._num(doc.get("stores_worked"))) if status == lsr.WORKING else 0',
     "done = 0", T + "test_s12b_a_press_while_the_pass_holds_the_run_writes_nothing"),
    ("the first press marks the run Working", S, "status=lsr.WORKING, stores_worked=0,", "status=lsr.DRAFT, stores_worked=0,",
     T + "test_s7_a_press_that_runs_out_of_time_says_how_many_are_left_and_the_pass_finishes"),
    ("a finished run reads Done", S, '{"status": lsr.DONE, "stores_worked"', '{"status": lsr.WORKING, "stores_worked"', S1),
    # the press's time and the pass
    ("a store is not started without its time", S, "self.press_stores:\n                break\n            if t.rest() < STORE_FROM:\n                break\n",
     "self.press_stores:\n                break\n", T + "test_s7c_a_store_is_not_started_without_the_time_to_work_it_out"),
    ("a store cut short by the time is worked out again", S, "                if not _late(e):\n                    raise\n", "                raise\n",
     T + "test_s7_a_press_that_runs_out_of_time_says_how_many_are_left_and_the_pass_finishes"),
    ("no store worked out says so", S, "            if press and not worked:", "            if False:",
     T + "test_s7b_a_press_whose_time_goes_before_any_store_says_so"),
    ("a press out of time before it starts says so", S, '                return 200, lsr.message(SLOW, "warning")\n', "                pass\n",
     T + "test_s7d_a_press_whose_time_goes_before_it_can_start_says_so"),
    ("a read past the press's time is refused", S, '            raise TenantError("the press ran out of time")', "            return most",
     T + "test_s7d_a_press_whose_time_goes_before_it_can_start_says_so"),
    ("one store a press on the bench", S, "            if press and self.press_stores and worked >= self.press_stores:",
     "            if False:", O + "test_s16_one_store_a_press_the_rest_by_the_pass_and_no_store_counted_twice"),
    ("the bench's limit never cuts the pass", S, "            if press and self.press_stores and worked", "            if self.press_stores and worked",
     O + "test_s16_one_store_a_press_the_rest_by_the_pass_and_no_store_counted_twice"),
    ("the pass carries on only Working runs", S, '[["status", "=", lsr.WORKING]], timeout=t.left()):', "[], timeout=t.left()):",
     T + "test_s12_the_pass_carries_on_only_working_runs_and_holds_them_while_it_works"),
    ("the pass holds the run while it works", S, "        door.update(lsr.RUN, name, start_up, timeout=t.left(SAVE_S))", "        start_up.pop(\"working_until\")\n        door.update(lsr.RUN, name, start_up, timeout=t.left(SAVE_S))",
     T + "test_s12_the_pass_carries_on_only_working_runs_and_holds_them_while_it_works"),
    ("a done run is let go", S, '"worked_out_at": stamp, "working_until": None}', '"worked_out_at": stamp}',
     T + "test_s12_the_pass_carries_on_only_working_runs_and_holds_them_while_it_works"),
    ("a press while the pass holds the run writes nothing", S, '        if str(doc.get("working_until") or "")[:19] > stamp:',
     "        if False:", T + "test_s12b_a_press_while_the_pass_holds_the_run_writes_nothing"),
    ("the pass leaves a run the press holds", S, '        if str(doc.get("working_until") or "")[:19] > stamp:',
     '        if press and str(doc.get("working_until") or "")[:19] > stamp:',
     T + "test_s12c_the_press_holds_the_run_and_a_pass_meanwhile_writes_nothing"),
    ("the press holds the run", S, "        hold = PRESS_HOLD_S if press else min(t.rest(), 900)",
     "        hold = 0 if press else min(t.rest(), 900)", T + "test_s12c_the_press_holds_the_run_and_a_pass_meanwhile_writes_nothing"),
    ("a re-press holds a Working run too", S, '        start_up["working_until"] = (now',
     '        if not press or start_up:\n            start_up["working_until"] = (now',
     T + "test_s12d_a_repress_of_a_working_run_holds_it_too"),
    ("the pass says on the run why it stopped", S, '                door.update(lsr.RUN, r["name"], {"what_happened": why, "working_until": None}, timeout=t.left(SAVE_S))',
     "                pass", T + "test_s12e_a_pass_refused_a_read_says_why_on_the_run"),
    ("a refused pass says the press's words", S, "                why = REFUSED + (CONNECT_AGAIN if self.app else \"\") if e.code in (401, 403) else PASS_FAILED.format(e)",
     "                why = PASS_FAILED.format(e)", T + "test_s12e_a_pass_refused_a_read_says_why_on_the_run"),
    # a site without the POS days' table, the stock, the reads
    ("a site without the POS days' table counts the sales", S, "                if err.code != 417 and err.kind != \"AttributeError\":", "                if err.code != 417:",
     T + "test_s8_a_site_whose_pos_days_have_no_lost_sales_table_counts_the_sales_and_says_so"),
    ("and says so", S, '        note = NO_DAY_TAPS if no_day else ""', '        note = ""',
     T + "test_s8_a_site_whose_pos_days_have_no_lost_sales_table_counts_the_sales_and_says_so"),
    ("the stock is the store's", S, '[["warehouse", "=", store], ["item_code", "in", c]]', '[["item_code", "in", c]]',
     T + "test_s2b_item_and_stock_are_read_only_for_the_items_asked_in_the_store"),
    ("none here at zero", D, '"none_here": 1 if on_hand <= 0 else 0', '"none_here": 1 if on_hand < 0 else 0',
     C + "Lines.test_none_here_when_on_hand_is_zero_or_less_or_the_store_has_no_stock_record"),
    ("most asked first", D, "key=lambda kv: (kv[0][0], -kv[1][0], kv[0][1])", "key=lambda kv: (kv[0][0], kv[0][1])",
     C + "Lines.test_by_week_then_most_asked_then_the_item_with_the_stores_stock"),
    ("the reads go side by side", S, "max_workers=min(most, len(calls))", "max_workers=1", T + "test_s15_the_reads_go_side_by_side"),
    # the service's words and its door
    ("a refused user is said in words", S, "            if e.code in (401, 403):", "            if False:",
     T + "test_s9_the_apps_user_refused_or_a_run_not_found_is_said_in_words"),
    ("a run not found is said", S, "            if e.code == 404:", "            if False:",
     T + "test_s9_the_apps_user_refused_or_a_run_not_found_is_said_in_words"),
    ("a press before the key is answered in words", S, '        if door is None:\n            return 200, lsr.message(NOT_SET_UP, "warning")',
     "        if door is None:\n            return 502, {}", M + "test_a_press_before_the_key_arrives_is_answered_in_words_and_reads_nothing"),
    ("the library's prefix is required", S, "        if self.app and not prefix:", "        if False:", M + "test_the_library_prefix_is_required"),
    ("a record name is one path segment", S, 'urllib.parse.quote(p, safe="")', "urllib.parse.quote(p)",
     "test_service.ShopApi.test_a_record_name_is_one_path_segment_a_redirect_is_not_followed_and_a_line_is_deleted_by_name"),
    ("a redirect is never followed", S, "            with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout or self.timeout) as r:",
     "            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:",
     "test_service.ShopApi.test_a_record_name_is_one_path_segment_a_redirect_is_not_followed_and_a_line_is_deleted_by_name"),
    ("a test call never reaches the handler", S, "if testcall.is_test(headers):", "if False:",
     "test_service.TestCall.test_a_signed_test_call_is_answered_ok_without_the_handler"),
    ("the answer fits the extension point's words", D, 'body if len(body) <= 280 else body[:279] + "…"', "body",
     C + "Press.test_every_answer_fits_the_extension_points_words"),
    # the manifest's fences
    ("a run naming several stores opens for any buyer", MJ, '"ignore_user_permissions": 1,', "",
     MF + "test_a_store_fenced_user_sees_only_their_stores_lines_but_opens_any_run"),
    ("a line is fenced to its store", MJ, '"options": "Warehouse",\n     "in_list_view": 1,\n     "in_standard_filter": 1,\n     "read_only": 1',
     '"options": "Warehouse",\n     "in_list_view": 1,\n     "in_standard_filter": 1,\n     "ignore_user_permissions": 1,\n     "read_only": 1',
     MF + "test_a_store_fenced_user_sees_only_their_stores_lines_but_opens_any_run"),
    ("what the tills hold is taken off", "lsr.py", ' - (off.get(item, 0) if b else 0), 6)', ", 6)", "test_service.StockTest.test_what_the_tills_sold_and_the_stock_record_still_holds_is_not_on_hand"),
    ("a set's own line is taken off nothing", "lsr.py", "(off.get(item, 0) if b else 0)", "off.get(item, 0)", "test_service.StockTest.test_a_set_reads_none_never_less_than_none"),
    ("the longest address fits the site", "lsr.py", "CHUNK_BYTES = 1500", "CHUNK_BYTES = 2000", "test_service.StockTest.test_every_address_stays_under_the_sites_limit"),
    ("sales not booked are looked for in two weeks alone", "service/app.py", "filters + ([lately] if NOT_BOOKED in filters else [])", "filters", "test_service.StockTest.test_a_sale_not_booked_is_looked_for_in_the_last_two_weeks_alone"),
    ("goods waiting to be collected count however old", "service/app.py", "([lately] if NOT_BOOKED in filters else [])", "[lately]", "test_service.StockTest.test_a_sale_not_booked_is_looked_for_in_the_last_two_weeks_alone"),
    ("units held for orders are taken off", "lsr.py", ' - _num(b.get("reserved_stock"))', "", "test_service.StockTest.test_units_held_for_orders_are_not_on_hand"),
    ("goods sent from another store are held there", "service/app.py", 'r.get("sent_from") or r.get("warehouse")', 'r.get("warehouse")', "test_service.StockTest.test_goods_sent_from_another_store_are_on_hand_here_and_not_there"),
    ("the site is asked for either store", "service/app.py", '            query["or_filters"] = or_filters\n', "            pass\n", "test_service.StockTest.test_the_site_is_asked_for_the_stores_goods_whoever_sold_them"),
    ("a posted sale is taken off once", "service/app.py", '    not_booked = [["consolidated_invoice", "is", "not set"], [', "    not_booked = [[", "test_service.StockTest.test_what_the_stock_record_already_shows_is_taken_off_once"),
    ("a booked return adds nothing", "service/app.py", '["custom_consolidated_credit_note", "is", "not set"], ', "", "test_service.StockTest.test_what_the_stock_record_already_shows_is_taken_off_once"),
    ("the role only reads the stock", MJ, '"doctype": "Bin",\n   "role": "PP LSR Integration",\n   "rights": [\n    "read"\n   ]',
     '"doctype": "Bin",\n   "role": "PP LSR Integration",\n   "rights": [\n    "read",\n    "write"\n   ]',
     MF + "test_the_install_gives_the_role_read_on_the_seven_it_reads_and_nothing_more"),
    ("From's help says what a named To does", MJ, "that end with To's week; with To blank too", "before this one; with To blank too",
     MF + "test_from_says_what_a_named_to_does"),
    ("the service entry stays the listed one", MJ, '"timeout_seconds": 10', '"timeout_seconds": 9',
     MF + "test_the_service_entry_is_the_listed_one"),
    ("the feed registration is frozen", MJ, '"description": "the lost sales service reads the till\'s Not today taps and the stores\' stock and writes the run\'s lines as this user"',
     '"description": "the lost sales service reads the taps"', MF + "test_the_feed_registration_is_frozen"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s74-canary-")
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
