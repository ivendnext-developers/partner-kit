#!/usr/bin/env python3
"""S77's canaries: each test that guards a basket counted once, the main item never its own companion, a tally's top
companions, the three bars, the open suggestions per item, one suggested or on the item never again, the till's
refusals, the rows sent back with the item's save, its ``modified``, a save made meanwhile, where a count reads from,
the count's hour and catching up, what a basket is, what is old deleted, the ten minutes' margin, the time left, the
merchandisers' e-mail, a retry's suggestions, one day read with no time left, baskets not lines, a save with no answer, a refusal of only the new rows, a failed clock read, a disabled main item, a basket's week, the library copy's prefix, and the service's two steps taken by no person, its mark before its move, the mark's save carried and a refusal's reason in the mark, must go RED when that check is removed. For each mutation this
copies the sample (and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it
must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and a Python mutant must compile), runs
the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S73's (S71's): a defect here
is a defect there.

    python3 samples/s77_bought_together/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R = "service/app.py", "btg.py"
T = "test_service."
RU = "test_rules."
M = "test_manifest."

CANARIES = [
    ("a basket before the tally's own mark is left out", R, '            if b["made"] < stamp(since.get(key)):\n                continue\n', "",
     RU + "CountTest.test_a_basket_made_before_the_tallys_own_counted_up_to_is_left_out"),
    ("a changed or cancelled order is put right", S, "                baskets.update(self.put_right(door, upto, nxt, btg.stamp(first)))\n", "",
     T + "CountTest.test_an_order_changed_or_cancelled_after_it_was_counted_is_put_right"),
    ("the order replaced comes off", R, '"n": -1}', '"n": 0}', T + "CountTest.test_an_order_changed_or_cancelled_after_it_was_counted_is_put_right"),
    ("what a cancel left of an order stays", R, "        if cancel:", "        if False:", T + "CountTest.test_an_order_changed_or_cancelled_after_it_was_counted_is_put_right"),
    ("an earlier cancel is taken off first", R, "        for r in back:", "        for r in []:", T + "CountTest.test_an_order_changed_or_cancelled_after_it_was_counted_is_put_right"),
    ("a line cancelled before a change is not taken off again", S, '[r.get("sale") for r in changes + cancels])\n        return btg', '[r.get("sale") for r in cancels])\n        return btg',
     T + "CountTest.test_an_order_with_one_line_cancelled_and_the_rest_changed_after"),
    ("a companion bought in no basket leaves the tally", R, " if n > 0), key=", "), key=", T + "CountTest.test_an_order_changed_or_cancelled_after_it_was_counted_is_put_right"),
    ("no empty tally is made", S, '                        elif add["baskets"] > 0:', "                        else:",
     T + "CountTest.test_an_order_changed_and_cancelled_between_two_counts_leaves_nothing_and_a_quotation_is_no_order"),
    ("an order from before the counts takes nothing off", R, ' and stamp(r.get("creation")) >= stamp(first):', ":",
     T + "CountTest.test_an_order_from_before_the_counts_takes_nothing_off_them"),
    ("the main item is never its own companion", R, '            for c in b["items"] - {m}:', '            for c in b["items"]:',
     RU + "CountTest.test_each_basket_counts_once_into_each_main_item_it_holds_and_its_week"),
    ("a tally keeps its most bought", R, "    best = sorted(((c, n) for c, n in have.items() if n > 0), key=lambda kv: (-kv[1], kv[0]))[:top]",
     "    best = list(have.items())[:top]", RU + "CountTest.test_a_tally_keeps_its_most_bought_companions_ties_by_name"),
    ("a tally comes once into the figures", R, '        if r["name"] not in seen:', "        if True:",
     RU + "SuggestTest.test_a_tally_with_its_lines_comes_once_into_the_figures"),
    ("the bag in every basket is never suggested", R,
     '    return m["together"] >= FEWEST and m["share"] >= SHARE and m["times"] >= TIMES',
     '    return m["together"] >= FEWEST and m["share"] >= SHARE', RU + "SuggestTest.test_the_three_bars_and_the_bag_in_every_basket"),
    ("at most three open", R, "    room = MOST - sum(", "    room = 9 - sum(", RU + "SuggestTest.test_at_most_three_open_the_most_bought_first"),
    ("one suggested before is never again", R, "        if c == main or c in mine or c in on_item", "        if c == main or c in on_item",
     RU + "SuggestTest.test_never_one_on_the_item_one_suggested_before_or_one_the_till_will_not_offer"),
    ("one on the item is never suggested", R, " or c in on_item or not passes(m)", " or not passes(m)",
     RU + "SuggestTest.test_never_one_on_the_item_one_suggested_before_or_one_the_till_will_not_offer"),
    ("one the till will not offer is never suggested", R, " or not passes(m) or why_not(items.get(c)):", " or not passes(m):",
     RU + "SuggestTest.test_never_one_on_the_item_one_suggested_before_or_one_the_till_will_not_offer"),
    ("the rows there are sent back", R, "    return (list(rows or []) + new if new else None), offered, refused",
     "    return (new if new else None), offered, refused",
     RU + "AdditionsTest.test_the_rows_there_are_sent_back_as_they_were_and_the_new_one_after_them"),
    ("a companion is never added by itself", R, '"auto_add_to_transaction": 0}', '"auto_add_to_transaction": 1}',
     RU + "AdditionsTest.test_the_rows_there_are_sent_back_as_they_were_and_the_new_one_after_them"),
    ("the item is saved with the modified it was read at", S, 'save(main, rows, item.get("modified"))',
     "save(main, rows, None)", T + "AcceptTest.test_an_accepted_companion_is_added_after_the_rows_there_and_offered"),
    ("an item is never read whole", S, 'door.rows("Item", ["name", "modified"], [["name", "=", main]])', 'door.rows("Item", ["*"], [["name", "=", main]])',
     T + "AcceptTest.test_the_item_is_read_by_name_and_its_companion_rows_whole"),
    ("an item is never saved by a PUT", S, 'door.save("Item", main,', 'door.update("Item", main,',
     T + "AcceptTest.test_an_accepted_companion_is_added_after_the_rows_there_and_offered"),
    ("a refusal answered 200 is a refusal", S, "        if failed:\n            kinds", "        if False:\n            kinds",
     T + "DoorTest.test_a_refusal_answered_200_is_a_refusal_with_its_kind_and_the_last_words"),
    ("the items are saved one at a time", S, "            with alone:", "            if True:",
     T + "AcceptTest.test_the_items_are_saved_one_at_a_time"),
    ("an ordinary refusal puts nothing back", S, "            if len(left) < len(rows):", "            if True:", T + "AcceptTest.test_a_refused_item_says_why_in_the_sites_own_words"),
    ("a row typed meanwhile stays", S, "            rows = on_item(main)\n            left", "            rows = there + [{\"item_code\": c} for c in new] if (there := [r for r in on_item(main) if r.get(\"idx\") == 1]) else []\n            left",
     T + "AcceptTest.test_a_row_someone_typed_after_a_late_refusal_stays"),
    ("a lock is not taken for the retailer's refusal", S, "417 if words and not busy else 500", "417 if words else 500",
     T + "DoorTest.test_a_refusal_answered_200_is_a_refusal_with_its_kind_and_the_last_words"),
    ("an address stays under the site's limit", S, " or size > room:", ":", T + "DoorTest.test_no_address_is_longer_than_a_site_takes"),
    ("a companion written before a late refusal is taken off", S, "                            take_off(main, new)\n", "",
     T + "AcceptTest.test_a_refusal_that_came_after_the_write_leaves_the_item_as_it_was"),
    ("a save made meanwhile waits for the next pass", S, 'e.kind == "TimestampMismatchError"', 'e.kind == "Nothing"',
     T + "AcceptTest.test_a_save_made_meanwhile_leaves_it_accepted_for_the_next_pass"),
    ("a later count reads from the last Done run", S, "        start = last or btg.stamp(first)", "        start = btg.stamp(first)",
     T + "CountTest.test_a_later_count_reads_only_what_is_new_and_counts_each_basket_once"),
    ("a failed run moves no watermark", S, '        got = door.rows(btg.RUN, ["read_to"], [["status", "=", btg.DONE]],',
     '        got = door.rows(btg.RUN, ["read_to"], [],', T + "CountTest.test_a_count_stopped_half_way_never_counts_a_basket_twice"),
    ("the count runs once in its hour", S, "        return now.hour == btg.COUNT_HOUR and last <", "        return now.hour == btg.COUNT_HOUR or last <",
     T + "CountTest.test_the_count_runs_once_at_one_on_the_sites_clock_or_while_behind"),
    ("a count behind runs at any hour", S,
     "        if not last or last < btg.stamp(now - datetime.timedelta(days=btg.BEHIND_DAYS)):", "        if not last:",
     T + "CountTest.test_the_count_runs_once_at_one_on_the_sites_clock_or_while_behind"),
    ("a return and a quote are not baskets", S,
     '    return [["docstatus", "=", 1], ["is_return", "=", 0], ["transaction_mode", "in", btg.MODES]] + (extra or [])',
     '    return [["docstatus", "=", 1]] + (extra or [])', T + "CountTest.test_a_return_and_a_quote_are_not_baskets"),
    ("what is old is deleted", S, '[["week", "<", cut]]', '[["week", "<", "1900-01-01"]]',
     T + "CountTest.test_what_is_older_than_13_weeks_is_deleted"),
    ("the last ten minutes wait", S, "        end = btg.stamp(now - datetime.timedelta(minutes=btg.MARGIN_MINUTES))",
     "        end = btg.stamp(now)", T + "CountTest.test_the_first_count_reads_13_weeks_and_suggests_what_passes_the_bars"),
    ("a count stops reading in time", S, "            while upto < end and (upto == start or self.clock() < deadline - KEEP_S):",
     "            while upto < end:", T + "CountTest.test_a_first_count_with_little_time_reads_what_it_can_and_the_next_pass_goes_on"),
    ("the library copy needs its prefix", S, "        if self.app and not prefix:", "        if False:",
     T + "SettingsTest.test_the_library_copy_needs_its_prefix"),
    ("a retry suggests for every main item it read", S, "            out[\"suggested\"] = self.suggest(door, touched, cut)",
     "            out[\"suggested\"] = self.suggest(door, sorted({k[0] for k in adds}), cut)",
     T + "CountTest.test_a_retry_after_a_failed_first_count_still_suggests"),
    ("a count reads one day even with no time left", S, "(upto == start or self.clock() < deadline - KEEP_S)",
     "(self.clock() < deadline - KEEP_S)", T + "CountTest.test_with_no_time_left_a_count_still_reads_one_day"),
    ("the third bar counts baskets, not lines", S, '"count(distinct `tabPOS Invoice`.name) as n"', 'f"count({pos}.name) as n"',
     T + "CountTest.test_the_first_count_reads_13_weeks_and_suggests_what_passes_the_bars"),
    ("no answer from the item save waits", S, "if e.code is None or e.code >= 500 or e.kind", "if e.kind",
     T + "AcceptTest.test_no_answer_from_the_item_save_waits_for_the_next_pass"),
    ("a refusal marks only the companions being added", S, 'refused += [(s, why) for s in offered if s["companion"] in new]',
     "refused += [(s, why) for s in offered]", T + "AcceptTest.test_a_refusal_marks_only_the_companions_the_save_was_adding"),
    ("a failed clock read counts nothing", S,
     '        name = (door.doc("System Settings", "System Settings") or {}).get("time_zone") or SITE_DEFAULT_ZONE',
     '        name = "UTC"', T + "CountTest.test_a_failed_clock_read_counts_nothing_this_pass"),
    ("a disabled main item is never read", S, '[["item_group", "in", b], ["disabled", "=", 0]]', '[["item_group", "in", b]]',
     T + "CountTest.test_a_disabled_main_item_is_never_read"),
    ("a basket's week is its posting date's", R, '        week = week_of(b["day"])', '        week = week_of(b["made"])',
     T + "CountTest.test_a_sale_made_after_the_mark_counts_in_the_week_of_its_posting_date"),
    ("the merchandisers are e-mailed", "manifest.json", '"receiver_by_role": "PP BTG Merchandiser"',
     '"receiver_by_role": "PP BTG Integration"', M + "ManifestTest.test_the_merchandisers_hear_once_when_a_count_made_suggestions"),
    ("no person takes Added", "manifest.json", '"condition": "doc.checked_move == \\"Added\\" and ',
     '"condition": "doc.checked_move == \\"Added\\" or ', T + "AcceptTest.test_no_person_takes_added_or_refused"),
    ("no person takes Refused", "manifest.json", '"condition": "doc.checked_move == \\"Refused\\" and ',
     '"condition": "doc.checked_move == \\"Refused\\" or ', T + "AcceptTest.test_no_person_takes_added_or_refused"),
    ("the service marks before it moves", S, '{"checked_move": STEP[state], "why_not": why,', '{"why_not": why,',
     T + "AcceptTest.test_an_accepted_companion_is_added_after_the_rows_there_and_offered"),
    ("the step carries the mark's own save", S, '"modified": (marked or {}).get("modified") or s.get("modified")})',
     '"modified": s.get("modified")})', T + "AcceptTest.test_a_move_is_two_writes_the_mark_then_the_step"),
    ("a refusal's reason rides the mark", S, '{"checked_move": STEP[state], "why_not": why,', '{"checked_move": STEP[state], "why_not": "",',
     T + "AcceptTest.test_a_refusal_carries_its_reason_in_the_mark"),
]

def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s77-canary-")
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
