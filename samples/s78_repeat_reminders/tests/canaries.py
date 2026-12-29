#!/usr/bin/env python3
"""S78's canaries: each test that guards a repeat item's days, a variant's template, the walk-in left out, the newest
sale, units in the stock unit, the due date, a record made once, an older sale ignored, the reminder cleared on a new
sale, a return counted once, a corrected *Lasts*, a step the retailer added, names cut to an address, the date's moves, the lapse, the working hours, one reminder a day, the consent's answer,
an address for each channel, a disabled customer, no item on the reminder, the staff's one step, the reads' windows and
the library copy's names, must go RED when that check is removed. For each mutation this copies the sample (and the kit
folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN),
applies ONE change (the anchor must match exactly once, and a Python mutant must compile), runs the test again, and
reports RED (the test caught it) or GREEN (a dead test). The runner is S73's: a defect here is a defect there.

    python3 samples/s78_repeat_reminders/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, MF = "service/app.py", "rpt.py", "manifest.json"
T = "test_service.ServiceTest."
RU = "test_rules."
M = "test_manifest.ManifestTest."

CANARIES = [
    ("a marked item counts", R, '    out = {r["name"]: num(r.get(f)) for r in items if r.get("name") and num(r.get(f)) > 0}',
     '    out = {r["name"]: num(r.get(f)) for r in items if r.get("name")}',
     RU + "DaysTest.test_marked_items_and_the_variants_of_a_marked_template"),
    ("a variant takes its template's days", R, "            out[v[\"name\"]] = own if own > 0 else out[parent]",
     "            out[v[\"name\"]] = own", T + "test_a_variant_takes_its_templates_days"),
    ("the walk-in is left out", R, "        if not cust or cust in walk_ins or item not in days", "        if not cust or item not in days",
     RU + "SalesTest.test_the_newest_sale_wins_and_its_lines_of_one_item_add_up"),
    ("the walk-in is left out of the read", S, '        outside = [["customer", "not in", sorted(walk_ins)]] if len(parts(walk_ins)) == 1 else []',
     "        outside = []", T + "test_the_reads_windows_a_week_before_the_newest_followed_else_180_days_and_never_the_walk_in"),
    ("a store's own walk-in customer is left out", S, ' if t.get("customer")} | (stores or set())', ' if t.get("customer")}',
     T + "test_a_stores_own_walk_in_customer_gets_no_record_and_one_already_open_closes"),
    ("a walk-in's open record closes", S, '        if stores is not None and walk_ins:', '        if False:',
     T + "test_a_stores_own_walk_in_customer_gets_no_record_and_one_already_open_closes"),
    ("a site with no right on Warehouse goes on as before", S, '            if e.code != 403:\n                raise\n            return None', '            raise',
     T + "test_a_stores_own_walk_in_customer_gets_no_record_and_one_already_open_closes"),
    ("a slow Warehouse read is not no walk-in", S, '            if e.code != 403:\n                raise\n            return None', '            return None',
     T + "test_a_warehouse_read_that_fails_stops_the_pass_and_never_reads_as_no_walk_in"),
    ("a walk-in is never reminded", S, ' and r.get("customer") not in walk_ins]', ']',
     T + "test_a_walk_in_whose_record_the_site_would_not_close_gets_no_reminder"),
    ("a walk-in's record on a reminder stays", R, '            and not r.get("reminder")]', '            ]',
     T + "test_a_walk_in_customers_record_already_on_a_reminder_stays_as_it_is"),
    ("a changed order's lost item closes", S, '            if stores is not None and replaced:', '            if False:',
     T + "test_an_order_changed_to_another_item_closes_the_first_items_record"),
    ("a site not updated closes nothing for the new reasons", S, '            if stores is not None and replaced:', '            if replaced:',
     T + "test_an_order_changed_long_ago_is_found_by_the_nights_pass_once_the_site_is_updated"),
    ("a replaced order makes no record", S, '[r for r in sold if r.get("name") not in replaced]', 'sold',
     T + "test_an_order_changed_before_the_pass_makes_no_record_for_the_item_it_lost"),
    ("the night looks back 180 days for changed orders", S, 'self.first(today) if clock.hour == NIGHT\n                                     else min(', 'min(',
     T + "test_an_order_changed_long_ago_is_found_by_the_nights_pass_once_the_site_is_updated"),
    ("an item marked today is read with the changes of its days", S, 'min([since] + [str(r.get("posting_date"))[:10] for r in sold])', 'since',
     T + "test_an_item_marked_today_makes_no_record_of_an_order_changed_weeks_ago_on_a_site_not_updated_too"),
    ("a newer sale not written yet is no lost item", R, '            and (last.get((r.get("customer"), r.get("item"))) or {}).get("at", "") <= str(r.get("bought_at") or "")]', '            ]',
     T + "test_a_record_whose_newer_order_was_refused_waits_for_the_next_pass_and_is_never_closed"),
    ("an added step is asked at night", S, '                 else ["workflow_state", "!=", rpt.CLOSED], ["closed_why"', '                 else ["workflow_state", "in", [rpt.WAITING, rpt.DUE_STATE, rpt.DONE]], ["closed_why"',
     T + "test_a_record_at_a_step_the_retailer_added_closes_at_night_where_the_step_has_the_apps_close"),
    ("a sale's lines of one item add up", R, '        s["units"] = round(s["units"] + num(r.get("stock_qty")), 6)',
     '        s["units"] = num(r.get("stock_qty"))', RU + "SalesTest.test_the_newest_sale_wins_and_its_lines_of_one_item_add_up"),
    ("the newest sale wins", R, '        if best is None or (s["at"], s["sale"]) > (best["at"], best["sale"]):',
     "        if True:", RU + "SalesTest.test_the_newest_sale_wins_and_its_lines_of_one_item_add_up"),
    ("units times days", R, "    return (start + datetime.timedelta(days=max(0, math.floor(round(units * days, 6) + 0.5)))).isoformat()",
     "    return (start + datetime.timedelta(days=days)).isoformat()", RU + "DaysTest.test_due_on_is_the_date_plus_units_times_days"),
    ("a sale made once", R, '        if s["sale"] == rec.get("last_sale") or s["at"] <= str(rec.get("bought_at") or ""):',
     '        if False:', RU + "SalesTest.test_the_same_or_an_older_sale_moves_nothing_and_a_lapsed_one_makes_nothing"),
    ("a lapsed sale makes no record", R, "            if day_of(due) + datetime.timedelta(days=LAPSE_AFTER) < today:",
     "            if False:", T + "test_a_sale_already_thirty_days_past_its_date_makes_no_record"),
    ("a new sale clears the reminder", R, '        change = dict(body, reminder="", closed_why="")', "        change = dict(body)",
     T + "test_a_newer_sale_moves_it_back_to_waiting_from_done_with_its_reminder_cleared"),
    ("a new sale moves it back to waiting", R, '        if rec.get("workflow_state") != WAITING:\n            change["workflow_state"] = WAITING',
     "        if False:\n            pass", T + "test_a_newer_sale_moves_it_back_to_waiting_from_done_with_its_reminder_cleared"),
    ("the newest record of two", R, '        if k not in out or str(r.get("bought_at") or "") > str(out[k].get("bought_at") or ""):',
     "        if k not in out:", RU + "SalesTest.test_two_records_of_one_customer_and_item_the_newest_kept"),
    ("a return counted once", R, '        back[k] = round(back.get(k, 0.0) - num(r.get("stock_qty")), 6)',
     '        back[k] = round(back.get(k, 0.0) - 2 * num(r.get("stock_qty")), 6)', T + "test_a_return_takes_its_units_off_and_all_of_them_closes_it"),
    ("every unit back closes it", R, "        if left <= 0:", "        if False:", RU + "ReturnTest.test_part_returned_moves_the_date_in_all_returned_closes"),
    ("returns are read afresh", S, "            if touched:", "            if False:", T + "test_a_return_takes_its_units_off_and_all_of_them_closes_it"),
    ("due within three days", R, "        if r.get(\"workflow_state\") == WAITING and due and due <= soon and bought and bought < today:",
     "        if r.get(\"workflow_state\") == WAITING and due and bought and bought < today:",
     RU + "DatesTest.test_due_within_three_days_never_the_day_bought_and_lapsed_after_thirty"),
    ("never due the day it was bought", R, " and due <= soon and bought and bought < today:", " and due <= soon:",
     RU + "DatesTest.test_due_within_three_days_never_the_day_bought_and_lapsed_after_thirty"),
    ("thirty days to lapse", R, "        if (ours or not r.get(\"closed_why\")) and due and due + datetime.timedelta(days=LAPSE_AFTER) < today:",
     "        if (ours or not r.get(\"closed_why\")) and due and due < today:",
     RU + "DatesTest.test_due_within_three_days_never_the_day_bought_and_lapsed_after_thirty"),
    # 0.3.0: a corrected Lasts, a step the retailer added, the address's length
    ("a corrected Lasts reaches a record already made", S, "            self.redate(door, days, today, out, marks)\n", "",
     T + "test_a_mistyped_lasts_put_right_dates_a_waiting_record_again_and_reminds_on_the_right_day"),
    ("the units left are dated", R, 'round(num(r.get("units")) - num(r.get("returned")), 6)\n        if not d', 'num(r.get("units"))\n        if not d',
     T + "test_a_mistyped_lasts_put_right_dates_a_waiting_record_again_and_reminds_on_the_right_day"),
    ("one no longer due soon waits again", R, '        if r["workflow_state"] == DUE_STATE and day_of(change["due_on"]) > soon:', "        if False:",
     T + "test_a_record_due_too_soon_and_not_reminded_goes_back_to_waiting_and_is_reminded_when_it_is_due"),
    ("a record reminded never changes", R, ' or left <= 0 or r.get("reminder") \\', ' or left <= 0 \\',
     RU + "DatesTest.test_a_corrected_lasts_dates_again_what_nobody_was_reminded_of"),
    ("a record at an added step lapses", S, "rpt.plan_dates(waiting, overdue + added, today)", "rpt.plan_dates(waiting, overdue, today)",
     T + "test_a_record_at_a_step_the_retailer_added_lapses_and_a_new_sale_moves_it_on_as_any_other"),
    ("one moved on after Closed stays finished", R, '        if (ours or not r.get("closed_why")) and due', '        if due',
     RU + "DatesTest.test_a_record_at_an_added_step_lapses_unless_it_says_why_it_closed"),
    ("a refused lapse is not asked every hour", S, '([] if clock.hour == NIGHT else [["due_on", ">=", week]])', '[]',
     T + "test_a_step_the_site_refuses_leaves_the_record_where_it_is"),
    ("the night's pass asks for every one", S, '([] if clock.hour == NIGHT else [["due_on", ">=", week]])', '[["due_on", ">=", week]]',
     T + "test_a_step_the_site_refuses_leaves_the_record_where_it_is"),
    ("an emptied Lasts reminds nobody", S, 'if r.get("item") in days and r.get("customer") not in walk_ins]', 'if r.get("customer") not in walk_ins]', T + "test_an_item_whose_lasts_is_emptied_reminds_nobody"),
    ("the due ones are dated first", R, '    for r in sorted(records, key=lambda r: r.get("workflow_state") != DUE_STATE):', '    for r in records:',
     RU + "DatesTest.test_a_corrected_lasts_dates_again_what_nobody_was_reminded_of"),
    ("many records are dated over several passes", S, "rpt.plan_lasts(rows, days, today)[:REDATED]", "rpt.plan_lasts(rows, days, today)",
     T + "test_a_change_that_touches_many_records_is_written_over_several_passes"),
    ("a reopened one lapses again", R, '        ours = r.get("workflow_state") in (DUE_STATE, DONE)', "        ours = False",
     T + "test_a_record_the_retailer_moves_on_after_closed_stays_finished_and_a_reopened_one_lapses_again"),
    ("names are cut to an address", S, "        if not out or size > room:", "        if not out:", T + "test_no_request_line_is_over_what_a_site_takes"),
    ("the working hours", S, "        if rpt.in_hours(clock.hour):", "        if True:", T + "test_reminders_wait_for_the_sites_working_hours"),
    ("the site's own clock", S, '            zone = zoneinfo.ZoneInfo(name)', "            zone = datetime.timezone.utc",
     T + "test_reminders_wait_for_the_sites_working_hours"),
    ("one reminder a day", R, "        if cust in reminded_today:", "        if False:",
     RU + "ReminderTest.test_no_reminder_twice_a_day_past_its_date_or_on_a_reminder_already"),
    ("a record already on a reminder", R, ' and not r.get("reminder") and d and d >= today', " and d and d >= today",
     RU + "ReminderTest.test_no_reminder_twice_a_day_past_its_date_or_on_a_reminder_already"),
    ("no reminder past its date", R, ' and d and d >= today and r.get("customer"):', ' and d and r.get("customer"):',
     RU + "ReminderTest.test_no_reminder_twice_a_day_past_its_date_or_on_a_reminder_already"),
    ("the reminder link is written", S, '                return [(n, {"reminder": made["name"]}) for n in names], 0',
     "                return [], 0", T + "test_due_soon_turns_due_and_one_reminder_goes_on_the_channel_agreed_with_no_item"),
    ("only an agreed channel", R, "        agreed = [ch for ch in CHANNELS if everyone or allowed.get((cust, ch))]",
     "        agreed = list(CHANNELS)", T + "test_no_reminder_without_consent_or_an_address_but_the_store_still_has_its_list"),
    ("the newest consent decides", R, "    return {k: answer(purpose, rows)[0] for k, rows in newest.items()}",
     "    return {k: answer(purpose, rows[-1:])[0] for k, rows in newest.items()}", RU + "ReminderTest.test_the_consent_answer_is_s69s_newest_first"),
    ("a purpose needing no consent", R, '    if purpose is not None and str(purpose.get("needs_no_consent")) == "1":', "    if False:",
     T + "test_a_purpose_needing_no_consent_reaches_every_channel_with_an_address"),
    ("no purpose, no reminder", S, "        if not purpose:\n            out[\"consent\"]", "        if False:\n            out[\"consent\"]",
     T + "test_without_consent_installed_or_its_purpose_no_reminder_is_made"),
    ("an address for each channel", R, '        reach = [ch for ch in agreed if (email if ch == "Email" else mobile)]',
     "        reach = agreed", T + "test_no_reminder_without_consent_or_an_address_but_the_store_still_has_its_list"),
    ("the till's phone first", R, '        mobile = phone_of(c.get("custom_phone_no")) or phone_of(c.get("mobile_no"))',
     '        mobile = phone_of(c.get("mobile_no"))', T + "test_due_soon_turns_due_and_one_reminder_goes_on_the_channel_agreed_with_no_item"),
    ("a disabled customer", R, '        if not c or str(c.get("disabled")) == "1":', "        if not c:",
     T + "test_no_reminder_without_consent_or_an_address_but_the_store_still_has_its_list"),
    ("a disabled customer gets no record", S, "            if gone: ", "            if False: ",
     T + "test_a_disabled_customer_gets_no_record_and_an_erased_one_does_not_come_back"),
    ("a disabled customer's record is not started again", S, "                updates = [(n, c) for n, c in updates if held[n] not in gone]\n", "",
     T + "test_a_disabled_customers_record_is_not_started_again_by_a_late_sale"),
    ("a customer disabled since is not put on the list", S, '        waiting = [r for r in waiting if r.get("customer") not in gone]\n', "",
     T + "test_a_customer_disabled_after_the_sale_never_reaches_the_call_list"),
    ("the list says who said no", S, "        self.say_no(door, out, marks)\n", "", T + "test_the_due_list_says_what_each_customer_said_no_to"),
    ("the newest consent decides on the list", R, '        newest.setdefault((c.get("customer"), c.get("channel")), c.get("status"))',
     '        newest[(c.get("customer"), c.get("channel"))] = c.get("status")', T + "test_the_due_list_says_what_each_customer_said_no_to"),
    ("the list reads this purpose alone", S, '        about = [["purpose", "=", rpt.PURPOSE], ["channel"', '        about = [["channel"', T + "test_the_due_list_says_what_each_customer_said_no_to"),
    ("a step the retailer added says it too", S, '[["workflow_state", "not in", [rpt.WAITING, rpt.DONE, rpt.CLOSED]]])', '[["workflow_state", "=", rpt.DUE_STATE]])',
     T + "test_a_record_at_a_step_the_retailer_added_says_it_too"),
    ("a list that cannot be checked is left as it stands", S, '            out["said_no"] = f"unreadable ({e.code or e.kind or \'no answer\'})"\n            return\n', "            consents = []\n",
     T + "test_consent_not_readable_leaves_what_the_list_says_and_a_site_not_updated_goes_on"),
    ("a site not updated has no such field", S, "            return                          # a site not updated to 0.5.0 has no such field", "            raise",
     T + "test_consent_not_readable_leaves_what_the_list_says_and_a_site_not_updated_goes_on"),
    ("a refused write is counted", S, '        out["failed"] += len(writes) - len(done)', "        pass", T + "test_a_refused_write_is_counted_and_the_rest_go_on"),
    ("the first read goes 180 days back", R, "FIRST_DAYS = 180 ", "FIRST_DAYS = 30 ",
     T + "test_the_reads_windows_a_week_before_the_newest_followed_else_180_days_and_never_the_walk_in"),
    ("the library copy's names", R, '    DUE, REMINDER = f"{PREFIX} Item Due", f"{PREFIX} Reminder"', '    DUE, REMINDER = "PP RPT Item Due", f"{PREFIX} Reminder"',
     T + "test_the_library_copy_reads_its_own_names"),
    ("the reminder holds no item", MF, '{\n     "fieldname": "channels",', '{\n     "fieldname": "item",\n     "fieldtype": "Data",\n     "label": "Item"\n    },\n    {\n     "fieldname": "channels",',
     M + "test_the_reminder_holds_no_item_so_no_message_can_name_one"),
    ("the staff hold one step", MF, '"action": "PP RPT Close",\n     "next_state": "PP RPT Closed",\n     "allowed": "PP RPT Integration",\n     "allow_self_approval": 1,\n     "condition": "doc.checked_move == \\"Close\\" and (doc.modified_by or \\"\\").lower().endswith((\\"@integration.example\\", \\"@integration.invalid\\"))",\n     "workflow_builder_id": "action-6"',
     '"action": "PP RPT Close",\n     "next_state": "PP RPT Closed",\n     "allowed": "PP RPT Staff",\n     "allow_self_approval": 1,\n     "condition": "doc.checked_move == \\"Close\\" and (doc.modified_by or \\"\\").lower().endswith((\\"@integration.example\\", \\"@integration.invalid\\"))",\n     "workflow_builder_id": "action-6"',
     M + "test_the_workflow_gives_the_staff_only_done_and_the_service_every_other_move"),
    ("a held or cancelled sale is not read", S, '            return lambda b: door.rows("POS Invoice", fields, [["docstatus", "=", 1], ["customer", "is", "set"],',
     '            return lambda b: door.rows("POS Invoice", fields, [["customer", "is", "set"],',
     T + "test_a_till_sale_of_a_repeat_item_makes_one_record_never_for_the_walk_in"),
    ("today's reminders are read", S, '        plan, counts = rpt.plan_reminders(due, {r.get("customer") for r in today_rows},',
     "        plan, counts = rpt.plan_reminders(due, set(),", T + "test_one_reminder_a_customer_a_day_even_when_a_second_item_turns_due_later"),
    ("an email-only consent puts no mobile", R, '                "mobile": mobile if ("SMS" in reach or "WhatsApp" in reach) else "",',
     '                "mobile": mobile,', RU + "ReminderTest.test_an_email_only_consent_puts_no_mobile_on_the_reminder"),
    # 0.2.0: only the service moves a record (the walk of 19 Dec on a 26.12.0 site)
    ("a step is two writes, the mark first", R, "        return [{MARK: STEPS[state]}, dict(change, **{MARK: None})]",
     "        return [dict(change)]", T + "test_the_service_takes_a_step_in_two_writes_the_mark_then_the_step"),
    ("any other write clears a mark left", R, "    return [dict(change, **{MARK: None})] if marked else [change]",
     "    return [change]", T + "test_a_mark_left_whose_step_is_no_longer_due_is_cleared_by_the_next_write"),
    ("a site on 0.1.0 is moved in one write", S, '                marks["*"] = False', "                pass",
     T + "test_a_site_still_on_the_listed_version_is_moved_in_one_write"),
    ("a person's own mark meets no step", MF, '"condition": "doc.checked_move == \\"Due soon\\" and (doc.modified_by or \\"\\").lower().endswith((\\"@integration.example\\", \\"@integration.invalid\\"))",',
     '"condition": "doc.checked_move == \\"Due soon\\"",', T + "test_no_person_takes_a_service_step"),
    ("a half day counts as a day", R, "max(0, math.floor(round(units * days, 6) + 0.5))", "max(0, round(units * days))",
     RU + "DaysTest.test_due_on_is_the_date_plus_units_times_days"),
    ("the item's name on the list", MF, '"fetch_from": "item.item_name",\n     "in_list_view": 1,', '"fetch_from": "item.item_name",\n     "in_list_view": 0,',
     M + "test_the_mark_is_hidden_last_and_the_list_shows_the_items_name"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s78-canary-")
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
