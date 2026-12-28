#!/usr/bin/env python3
"""S84's canaries: each rule that keeps a store list right has a test that must go RED when the rule is taken out. For each
mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated
copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and a Python mutant must compile),
runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S79's: a defect here is a
defect there.

    python3 samples/s84_store_groups/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, MF = "service/app.py", "store_groups.py", "manifest.json"
T, N = "test_service.ServiceTest.", "test_service.ManyTest."
P, W = "test_rules.PlanTest.", "test_rules.NoteTest."
M, D = "test_manifest.ManifestTest.", "test_door.DoorTest."

CANARIES = [
    # the store rows
    ("a mark counts only while it equals its store", R, 'elif r["source"] and r[MARK] == r["source"]:', 'elif r["source"] and r[MARK]:',
     P + "test_a_marked_row_retyped_to_another_store_is_a_persons"),
    ("a typed store of the group is marked", R, "                if r[MARK] != r[\"source\"]:\n", "                if False:\n",
     T + "test_a_promotion_that_names_a_group_gets_every_store_of_it"),
    ("a store that left goes", R, "                changed = True\n                continue", "                pass",
     T + "test_a_store_that_joins_a_group_joins_its_promotions_and_coupons_and_one_that_leaves_goes"),
    ("no second row for a store that has one", R, "sorted(stores - there)", "sorted(stores)",
     P + "test_nothing_changes_when_every_row_is_right"),
    ("a row of another kind is not touched", R, '        if r["source_type"] == STORE:', "        if True:",
     P + "test_a_row_of_another_kind_is_never_touched"),
    ("a record ended two days ago is left alone", R, "ENDED_DAYS = 2 ", "ENDED_DAYS = 1 ",
     P + "test_a_record_is_left_alone_two_days_after_its_end"),
    ("an end date counts only where it is ticked", R, 'return bool(rec.get("has_valid_date")) and ', "return ",
     P + "test_a_record_is_left_alone_two_days_after_its_end"),
    # read whole, or change nothing
    ("rule 11: a missing column fails the read", R, "        if lost:\n", "        if False:\n",
     T + "test_a_missing_mark_column_changes_nothing"),
    ("rule 12: no store row fails the read", R, '    if not rows:\n        raise Unread(f"{what}: no row")\n', "",
     T + "test_one_of_two_groups_that_cannot_be_read_changes_nothing"),
    ("all rows are asked for", S, '"limit_page_length": 0, ', "",
     T + "test_more_than_twenty_stores_and_promotions_and_a_typed_store_at_row_25"),
    ("the tables are read by name alone", S, 'self.door.rows(dt, fields, [["name", "in", b]], "name asc")', 'self.door.rows(dt, fields, [[sg.CHOICE, "store_group", "is", "set"], ["name", "in", b]], "name asc")',
     T + "test_two_groups_and_a_store_in_both"),
    ("the tables are read a batch at a time", S, "for b in batches(names)", "for b in [names]", T + "test_the_tables_of_many_records_are_read_a_batch_at_a_time"),
    ("the rows read are the record's own, all of them", S, '        if sorted(r["name"] for r in rows) != sorted(r["name"] for r in rec[sg.TABLE]):',
     "        if False:", T + "test_a_read_cut_short_changes_nothing"),
    # the plan is made from reads taken just before the save
    ("rule 14: the groups are read again before the save", S, "        if not rec[sg.GROUPS] or sg.ended(rec, self.today):", "        if sg.ended(rec, self.today) or not rec.update({sg.GROUPS: rec[sg.GROUPS] or [{'store_group': g} for g in self.groups[(dt, name)]]}) is None:",
     T + "test_groups_taken_off_after_the_compare_read_bring_nothing_back"),
    ("rule 14: the groups' stores are read after the record", S, "set().union(*(self.group(g) for g in sorted(sg.names(rec))))", "set().union(*(self.known(g) for g in sorted(sg.names(rec))))",
     T + "test_a_pass_that_holds_an_older_list_of_a_group_writes_the_newer"),
    ("rule 14: the save carries the stamp of the first read", S, '{"modified": rec["modified"], sg.TABLE: want}',
     '{"modified": self.door.rows(dt, ["modified"], [["name", "=", name]], "name asc")[0]["modified"], sg.TABLE: want}',
     T + "test_groups_taken_off_between_the_record_and_its_rows_bring_nothing_back"),
    ("a record that ended since is left alone", S, "if not rec[sg.GROUPS] or sg.ended(rec, self.today):", "if not rec[sg.GROUPS]:",
     T + "test_a_promotion_that_ends_between_the_reads_is_left_alone"),
    ("ended records stay out of the compare", S, """            or_filters=[[dt, "has_valid_date", "=", 0], [dt, "end_date", ">", sg.last_day(self.today)]])]""", "            )]",
     T + "test_ended_records_are_left_out_at_the_site"),
    # the save
    ("rule 15: a row goes back with every column", S, "sg.TABLE: want})\n            self.saved", 'sg.TABLE: [{k: v for k, v in r.items() if k != "note"} for r in want]})\n            self.saved',
     T + "test_every_other_column_and_field_is_as_it_was"),
    ("rule 17: an answer of 200 is read for a refusal", S, "        if failed:\n", "        if False:\n",
     T + "test_a_refused_save_shows_on_the_group_after_the_compare_and_goes_once_it_is_right"),
    ("rule 17: another save in the way is no refusal", S, "            busy = kind in BUSY", "            busy = False",
     T + "test_a_save_in_the_way_writes_no_line_and_the_event_waits"),
    ("the words are the last message's", S, '"[]")[-1])', '"[]")[0])',
     T + "test_a_refused_save_shows_on_the_group_after_the_compare_and_goes_once_it_is_right"),
    ("a save only when something changes", R, "for i, r in enumerate(out, 1)] if changed else None", "for i, r in enumerate(out, 1)]",
     T + "test_a_second_pass_with_nothing_changed_saves_nothing_and_opens_no_rows"),
    # the events
    ("an event left for later is not marked done", S, 'if (e.get("doc_type"), e.get("doc_name")) not in waits', "if True",
     T + "test_a_pass_that_runs_out_of_time_stops_between_two_records_and_the_next_carries_on"),
    ("a group's event waits for its records", S, """
                and not (e.get("doc_type") == sg.GROUP and e.get("doc_name") in held)]""", "]",
     T + "test_the_event_of_a_group_waits_for_every_promotion_that_names_it"),
    ("events are marked done 500 at a time", S, '{"ids": done[i:i + EVENTS]}', '{"ids": done}',
     T + "test_a_long_list_of_events_and_of_names_stays_under_the_sites_line"),
    ("a read's names are cut to an address", S, "NAMES_BYTES = 50, 2000 ", "NAMES_BYTES = 50, 20000 ",
     T + "test_a_long_list_of_events_and_of_names_stays_under_the_sites_line"),
    ("a pass stops for its time", S, "            if not self.more():\n                return\n", "",
     T + "test_a_pass_that_runs_out_of_time_stops_between_two_records_and_the_next_carries_on"),
    # what the group says
    ("a note is saved only when it changes", S, ' or (g["could_not_update"] or "").strip() == says', "",
     T + "test_a_refused_save_shows_on_the_group_after_the_compare_and_goes_once_it_is_right"),
    ("a line stays while its record is held", S, 'if g["name"] in open_ or ', "if ", T + "test_a_line_stays_while_its_record_is_held_by_another_save"),
    ("every group is told, one no record names any more too", S, '            says = sg.note(lines.get(g["name"], []))', '            if g["name"] not in {x for of in self.groups.values() for x in of}:\n                continue\n            says = sg.note(lines.get(g["name"], []))',
     T + "test_the_line_goes_when_the_record_drops_the_group_or_ends"),
    ("a lock wait is no refusal", S, '"QueryTimeoutError", ', "", T + "test_a_save_in_the_way_writes_no_line_and_the_event_waits"),
    ("a note carries the group's stamp", S, '{"could_not_update": says, "modified": g["modified"]}', '{"could_not_update": says}',
     T + "test_a_group_someone_saves_after_the_list_keeps_their_save"),
    ("a long note is cut", R, "said[:LINES]", "said[:]", W + "test_a_long_note_says_how_many_more"),
    # the door
    ("a key follows no redirect", S, "urllib.request.build_opener(_NoRedirect)", "urllib.request.build_opener()", D + "test_a_redirect_is_an_error_and_the_key_goes_nowhere_else"),
    ("an error's text holds none of the site's words", S, 'raise TenantError(f"{method} {what} -> HTTP {e.code}", e.code,', 'raise TenantError(f"{method} {what} -> HTTP {e.code} {e.msg} {kind and body}", e.code,',
     D + "test_an_error_gives_its_kind_and_never_the_sites_words"),
    # many retailers
    ("one retailer's trouble stops no other", S, "            except (TenantError, sg.Unread) as e:\n                out[site] = {\"error\": str(e)}\n            except Exception as e:      # noqa: BLE001 — one retailer's trouble never stops another's pass\n                out[site] = {\"error\": type(e).__name__}\n", "            except ZeroDivisionError:\n                pass\n",
     N + "test_each_retailer_is_brought_in_step_and_one_ones_trouble_stops_no_other"),
    ("each job has its own claim", S, "kind=job)", 'kind="pass")', N + "test_one_job_for_one_retailer_runs_once_at_a_time_and_the_other_job_beside_it"),
    # the manifest
    ("the choice's link shows in the list, or Desk drops it", MF, """     "options": "PP GRP Store Group",
     "reqd": 1,
     "in_list_view": 1""", """     "options": "PP GRP Store Group",
     "reqd": 1,
     "in_list_view": 0""", M + "test_the_choice_and_the_store_show_in_their_lists"),
    ("a fenced manager cannot open a group beyond her stores", MF, """     "options": "Warehouse",
     "reqd": 1,""", """     "options": "Warehouse",
     "ignore_user_permissions": 1,
     "reqd": 1,""", M + "test_the_groups_store_keeps_a_managers_fence_and_the_mark_does_not"),
    ("the feed follows all three", MF, """    "Coupon",
    "PP GRP Store Group"
   ]""", """    "PP GRP Store Group"
   ]""", M + "test_one_feed_follows_all_three_record_types"),
    ("the menu's heading has the app's name", MF, """    "PP GRP": "Store groups",\n""", "", M + "test_no_code_name_is_read_by_a_person"),
    ("a site that is down holds up no other", S, "AT_ONCE = 16  ", "AT_ONCE = 1  ", N + "test_sites_that_do_not_answer_hold_up_no_other"),
    ("no record is begun in a pass's last seconds", S, "p = Pass(door, today, lambda: self.clock() < until)", "p = Pass(door, today, lambda: True)", N + "test_no_record_is_begun_in_a_passs_last_seconds"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s84-canary-")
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
