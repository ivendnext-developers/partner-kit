#!/usr/bin/env python3
"""S26's canaries: each money, idempotency and ownership test must go RED when the rule it guards is broken. For each
mutation this copies the sample (and the feed client it imports) to a temporary folder, runs the one test named on that
unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and the mutant must
compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S25's
(`samples/s25_gift_on_spend/tests/canaries.py` @ e68ede3; a defect there is a defect here).

    python3 samples/s26_derived_prices/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P, S = "prices.py", "sync.py"

CANARIES = [
    # the arithmetic
    ("a price is a Decimal through its text", P, "return Decimal(str(v if v not in (None, \"\") else 0))",
     "return Decimal(float(v if v not in (None, \"\") else 0))", "test_s26.Formula.test_rounding_table"),
    ("half up, not banker's rounding", P, '"Nearest": ROUND_HALF_UP', '"Nearest": __import__("decimal").ROUND_HALF_EVEN',
     "test_s26.Formula.test_rounding_table"),
    ("the offset is added", P, "raw = D(source_rate) * rule.factor + rule.offset", "raw = D(source_rate) * rule.factor",
     "test_s26.Formula.test_rounding_table"),
    ("the floor holds", P, "rate = max(rate, rule.floor)", "rate = rate", "test_s26.Formula.test_the_floor_raises_and_says_so"),
    ("a -0.00 is raised to the floor and said", P, "raised = rate < rule.floor or (rate == 0 and rate.is_signed())",
     "raised = rate < rule.floor", "test_s26.Formula.test_the_floor_raises_and_says_so"),
    ("the rule's decimal places", P, "return rate.quantize(Decimal(1).scaleb(-rule.places), rounding=ROUND_HALF_UP), raised",
     "return rate.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP), raised", "test_s26.Formula.test_a_zero_decimal_currency"),
    # the rule checks
    ("a loop is refused", P, "for n in [n for n in ok if _closes_a_loop(ok, ok[n])]:", "for n in []:",
     "test_s26.Loop.test_a_loop_writes_nothing_and_is_reported"),
    ("one list has one rule", P, "        if len(names) > 1:", "        if False:",
     "test_s26.RuleChecks.test_two_rules_on_one_target_are_both_refused"),
    ("two currencies are refused", P, "elif currency[r.source] != currency[r.target]:", "elif False:",
     "test_s26.RuleChecks.test_each_bad_rule_is_refused_with_its_reason"),
    ("a step or floor finer than the places is refused", P,
     "elif max(_decimals(Decimal(r.step)), _decimals(r.floor)) > r.places:", "elif False:",
     "test_s26.RuleChecks.test_a_step_or_floor_finer_than_the_places_is_refused"),
    ("the nearest group's rule wins", P, "    for g in groups:\n        if g in by_group:", "    for g in groups[::-1]:\n        if g in by_group:",
     "test_s26.RuleChecks.test_the_nearest_groups_rule_wins"),
    ("one rule per list and item group", P, "by_target.setdefault((r.target, r.group), [])", "by_target.setdefault((r.target, r.name), [])",
     "test_s26.RuleChecks.test_one_rule_for_each_item_group_of_a_target_runs_and_two_for_one_group_are_refused"),
    ("a stamp names its whole rule", P, '[len(STAMP) + 1:].rsplit(" ", 1)[0]', '[len(STAMP) + 1:].split(" ", 1)[0]',
     "test_s26.Says.test_a_stamp_names_its_whole_rule"),
    # a price made for one customer, one supplier or one lot never leaves the site
    ("a changed price is asked for by the general filter", S, "names, GENERAL, FIELDS)}", "names, [], FIELDS)}",
     "test_copies.NothingPrivateLeaves.test_no_private_price_is_received_and_no_figure_moves"),
    ("the rows made from a price are asked for by it", S, 'self._list("Item Price", GENERAL, FIELDS, or_filters', 'self._list("Item Price", [], FIELDS, or_filters',
     "test_copies.NothingPrivateLeaves.test_no_private_price_is_received_and_no_figure_moves"),
    ("an item's prices are asked for by it", S, '[["price_list", "=", price_list], *GENERAL], FIELDS)', '[["price_list", "=", price_list]], FIELDS)',
     "test_copies.NothingPrivateLeaves.test_no_private_price_is_received_and_no_figure_moves"),
    ("a list's pages are asked for by it", S, '[["price_list", "=", price_list], *GENERAL] +', '[["price_list", "=", price_list]] +',
     "test_copies.NothingPrivateLeaves.test_no_private_price_is_received_and_no_figure_moves"),
    ("a supplier's price is private too", S, '["supplier", "is", "not set"], ', "",
     "test_copies.NothingPrivateLeaves.test_no_private_price_is_received_and_no_figure_moves"),
    ("no field that names anyone is asked for", S, '"packing_unit", "modified_by"]', '"packing_unit", "modified_by", "customer"]',
     "test_copies.NothingPrivateLeaves.test_no_field_is_asked_for_that_names_anyone"),
    # a rule typed wrong and put right, two copies awake
    ("numbers that changed get a new mark", S, "[digest, uuid.uuid4().hex[:8]]", '[digest, "x"]', "test_copies.TwoCopies.test_put_right_after_a_whole_pass_of_another_copy"),
    ("a list left half way is worked out whole", S, "[digest, uuid.uuid4().hex[:8]]", '[digest, "x"]', "test_copies.TwoCopies.test_one_copy_that_stopped_at_its_share"),
    ("the mark is kept for every copy", S, "        if marks != was:\n            self.marks.put(marks)\n", "",
     "test_copies.TwoCopies.test_an_ordinary_change_and_a_quiet_minute"),
    ("the mark is where every copy reads it", S, "db, marks or Marks(db)", "db, Marks(db)", "test_copies.TwoCopies.test_put_right_after_a_whole_pass_of_another_copy"),
    ("a page cursor is the mark's own", S, 'return {name: text + "|" + marks[name][1] for name, text in now.items()}',
     'return {name: text + ("|" + marks[name][1] if "|15|" not in text else "") for name, text in now.items()}',
     "test_copies.TwoCopies.test_typed_wrong_a_second_time_goes_on_from_the_start"),
    ("a rule that is off loses its mark", S, "        was, marks = self.marks.get(), {}", "        was = self.marks.get()\n        marks = dict(was)",
     "test_copies.TwoCopies.test_a_rule_off_and_on_again_while_the_other_copy_slept"),
    ("a rule put right stops the pass at the next page", S, "self.late() or after and self._edited()", "self.late()",
     "test_copies.TwoCopies.test_put_right_inside_the_pass_stops_it_at_the_next_page"),
    ("a pass's rules end with it", S, "            feed.events = events ", "            pass ", "test_copies.CostFile.test_one_feed_read_pass_after_pass_as_run_watch_does"),
    ("the rule says that its list is being worked out again", S, 'first, tail = "Running: working the list out again.", ""', "continue",
     "test_copies.TwoCopies.test_the_rule_says_that_a_changed_list_is_being_worked_out_again"),
    ("a price for everyone is one with nobody on it", S, 'GENERAL = [["customer", "is", "not set"]', 'GENERAL = [["customer", "is", "set"]',
     "test_copies.NothingPrivateLeaves.test_a_cost_given_a_supplier_is_no_source_any_more"),
    ("a deleted price that this copy cannot place has the lists read again", S, "        if set(deleted) - known - set(found):", "        if False:",
     "test_copies.TwoCopies.test_a_hand_price_that_only_the_other_copy_knew_is_deleted"),
    ("a trade price places the deleted hand price it was made from", S, "                if rule.source in self.targets:", "                if False:",
     "test_copies.TwoCopies.test_a_deleted_hand_price_that_a_trade_price_was_made_from"),
    ("a list being read is read to its end first", S, "                and all(self._at(n, prints[n]) is None for n in self.rules):", "                and (self.db.execute(\"delete from pages\") or True):",
     "test_copies.TwoCopies.test_a_long_list_is_read_to_its_end_while_other_prices_are_deleted"),
    ("only one that it cannot place does", S, "        if set(deleted) - known - set(found):", "        if names:",
     "test_copies.TwoCopies.test_a_hand_price_that_only_the_other_copy_knew_is_deleted"),
    ("a page of events is worked at once", S, "return (self.page(got[0], store), *got[1:]) if limit > 1 else got", "return got",
     "test_copies.CostFile.test_two_thousand_changed_costs_are_read_a_page_at_a_time"),
    ("prices that failed are not taken as worked", S, "ones after it\n                continue\n", "ones after it\n                pass\n",
     "test_copies.CostFile.test_prices_the_site_does_not_take_are_worked_event_by_event"),
    ("one save's events read its row once", S, 'self._worked.update(self._ids.get(ev["doc_name"], ()))', "pass",
     "test_copies.CostFile.test_prices_the_site_does_not_take_are_worked_event_by_event"),
    ("a page stops when the pass's time is up", S, "            if n and self.late():", "            if False:",
     "test_copies.CostFile.test_a_pass_whose_time_is_up_leaves_the_rest_of_a_page_waiting"),
    ("counting what is left works nothing", S, " if limit > 1 else got", "", "test_copies.CostFile.test_counting_what_is_left_works_nothing"),
    ("the hosted form keeps the marks in the shops table", "service/app.py", ", marks=Marks(self.store, site)", "", "test_service.Hosted.test_two_copies_read_the_same_marks_and_a_disconnect_forgets_them"),
    ("a retailer that leaves takes its marks along", "service/app.py", "                Marks(svc.store, answer[\"disconnected\"]).forget()", "                pass",
     "test_service.Hosted.test_two_copies_read_the_same_marks_and_a_disconnect_forgets_them"),
    # one event, one row; a person's price
    ("a replay finds its own row", S, 'rule_of[s["item_code"]], ours.get(s["name"]), theirs.get', 'rule_of[s["item_code"]], None, theirs.get',
     "test_s26.Folds.test_a_source_rows_unit_edited_moves_its_made_row"),
    ("an unchanged price is not written again", S, "        if not off:\n", "        if False:\n", "test_s26.Feed.test_one_event_twice_writes_one_row"),
    ("a person's price at the target is held", S, "self._start(s, hand, at)", "self._start(s, [], at)",
     "test_s26.PersonsPrice.test_a_persons_price_at_the_target_is_held_and_reported"),
    ("a price typed over ours is a person's price", S, 'if not self._ours(r) and not r.get("packing_unit"):\n', 'if not P.stamp_source(r.get("note")) and not r.get("packing_unit"):\n',
     "test_moves.ByHand.test_a_price_typed_over_ours_is_kept_when_a_new_cost_row_comes"),
    ("a hand price for a pack holds no single price", S, 'if not self._ours(r) and not r.get("packing_unit"):\n', "if not self._ours(r):\n",
     "test_moves.ByHand.test_a_hand_price_for_a_pack_holds_no_single_price"),
    ("next week's hand price holds next week alone", S, 'if since <= start <= (upto or FAR)]', "if start <= (upto or FAR)]",
     "test_moves.ByHand.test_next_weeks_price_by_hand_holds_next_week_alone"),
    ("a hand price outranks ours that starts after it", S, "if ends and not self._over(rows[name]):", "if False:",
     "test_moves.ByHand.test_a_hand_price_with_no_end_holds_next_months_cost_too"),
    ("the price after a dated offer is written ahead", S, "            start = _plus(max(ends), 1)", '            return ""',
     "test_moves.ByHand.test_the_price_after_a_dated_one_is_written_ahead_so_the_site_changes_over_at_its_own_midnight"),
    ("the newest cost has the first word on a day", S, "for s in reversed(srcs):", "for s in srcs:",
     "test_moves.ByHand.test_the_price_after_a_dated_one_is_written_ahead_so_the_site_changes_over_at_its_own_midnight"),
    ("a deleted price of next week's is remembered", S, "                if r is not now and not self._over(r):", "                if False:", "test_moves.AnyOrder.test_the_list_always_ends_at_the_items_own_rule"),
    ("an undated person's price has no end", S, "            if not all(ends):", "            if ends:",
     "test_moves.OneDay.test_both_lists_loaded_on_one_day"),
    ("another rule's row is named as such", S, 'return ("made by another rule, or by a rule since deleted" if P.stamp_source(row.get("note"))',
     'return ("made by another rule, or by a rule since deleted" if False', "test_s26.Folds.test_a_row_left_by_another_rule_is_held_with_that_reason"),
    ("a made row follows its source's unit", S, 'want = {"item_code": s["item_code"], "uom": s["uom"], ', "want = {",
     "test_s26.Folds.test_a_source_rows_unit_edited_moves_its_made_row"),
    ("a made row a person changed is not the service's to end", S, 'and row.get("modified_by") == self.me', "",
     "test_s26.Folds.test_a_made_row_a_person_changed_is_not_ended_when_its_source_goes"),
    ("a rule back from off is worked out again", S, "        was, marks = self.marks.get(), {}", "        was = self.marks.get()\n        marks = dict(was)",
     "test_s26.Folds.test_a_rule_switched_off_and_on_again_is_worked_out_again"),
    ("a refused rule says why", S, "        why, n = {r[\"rule\"]: r[\"why\"] for r in self.refused}, 0", "        why, n = {}, 0",
     "test_s26.Says.test_each_rule_says_why_it_does_not_run_or_what_it_kept"),
    ("a slip in one group's rule hands nothing to a wider rule", S, "return P.pick([r for r in self.stopped if r.target == target] + self._writers(target),", "return P.pick(self._writers(target),",
     "test_moves.Moves.test_a_slip_in_a_groups_rule_never_hands_the_group_to_a_wider_one"),
    ("a pack's cost prices no single", S, 'srcs = [s for s in srcs if not s.get("packing_unit") or (s["item_code"], s["uom"]) not in single]', "pass",
     "test_moves.OneDay.test_a_cost_for_a_pack_gives_no_price_beside_one_for_a_single"),
    ("a refused price is tried again", S, 'else "none", self.today)', 'else "none")', "test_moves.OneDay.test_a_refused_price_is_tried_again_the_next_day_and_a_corrected_item_gets_it"),
    ("a cost with no start day moves no start", S, 'if own and not s.get("valid_from") else self._start', "if False else self._start",
     "test_moves.OneDay.test_a_cost_with_no_start_day_keeps_the_day_its_price_began"),
    # item groups and moves (0.4.0)
    ("the item's own rule prices it", S, "return self._pick(target, self.group_of.get(item))", "return self._writers(target)[0]",
     "test_s26.ItemGroups.test_each_item_takes_its_nearest_groups_rule"),
    ("an item saved since is worked out again", S, "        self.moved(rep)\n", "", "test_moves.Moves.test_a_move_takes_the_new_groups_price_with_no_price_event"),
    ("an item is judged by its save, not by the group last seen", S, 'if done.get(r["name"]) != r["modified"]]',
     'if self.db.execute("select 1 from facts where 1=0").fetchone()]', "test_moves.Moves.test_a_copy_that_slept_through_a_move_there_and_back_puts_it_right"),
    ("an item saved in a long import is read again", S, "OVERLAP = _dt.timedelta(minutes=10)", "OVERLAP = _dt.timedelta(0)",
     "test_moves.Moves.test_an_item_saved_in_a_long_import_is_not_missed"),
    ("a saved item is not worked out twice", S, 'self.db.executemany("insert or replace into saved values (?,?)", [(r["name"], r["modified"]) for r in part])',
     "pass", "test_moves.Moves.test_an_item_saved_with_no_move_writes_nothing_and_is_read_once"),
    ("a group moved in the tree is worked out again", S, 'r.fingerprint() + "|" + self._covers(r)', "r.fingerprint()",
     "test_moves.Moves.test_a_group_brought_under_a_rule_gets_its_first_prices"),
    ("the pass stops when its time is up, and goes on", S, "            if self.late():\n                rep[\"more\"] = True\n                return\n            part",
     "            part", "test_moves.Many.test_five_thousand_items_moved"),
    # a price no rule makes
    ("the item's only price stays", S, "not self._covered(r, same, used)", "False",
     "test_moves.Moves.test_to_a_group_with_no_rule_the_only_price_stays_and_its_rule_names_it"),
    ("a price the list does not need ends", S, "not self._covered(r, same, used)", "True",
     "test_moves.Moves.test_to_a_group_with_no_rule_a_price_the_list_does_not_need_ends"),
    ("the new rule's price is cover enough", S, '(since if o["name"] in used else until)', "until",
     "test_moves.Moves.test_a_cost_list_for_each_department_and_a_new_price_with_an_end_date"),
    ("another row nothing makes is no cover", S, 'and (o["name"] in used or not self._ours(o)) for o in same)', "for o in same)",
     "test_moves.Moves.test_a_temporary_cost_stays_with_the_price_it_made_when_no_rule_is_left"),
    ("another price must hold every day ours would", S, '(since if o["name"] in used else until)', "since",
     "test_moves.Moves.test_a_persons_price_that_ends_or_starts_later_is_not_enough_to_end_ours"),
    ("a price for a pack is not another price", S, 'return any(not o.get("packing_unit") and _day', "return any(_day",
     "test_moves.Moves.test_a_persons_price_that_ends_or_starts_later_is_not_enough_to_end_ours"),
    ("a rule switched off has its prices read once", S, "        if only is None:\n            self._made_before(rep)", "",
     "test_moves.OffAndOn.test_off_ends_what_the_list_does_not_need_and_keeps_and_names_the_rest"),
    ("our own row deleted by hand is remembered", S, "        for name in used & set(rows):", "        for name in ():", "test_moves.ByHand.test_our_price_deleted_by_hand_is_written_again"),
    ("next week's price is named when it starts", S, '_plus(since, -1) if since > self.today else None', "None", "test_moves.ByHand.test_next_weeks_price_is_named_from_the_day_it_starts"),
    ("the notes and the refused prices are looked at again", S, "        self.expired(rep)\n", "",
     "test_moves.OneDay.test_a_refused_price_is_tried_again_the_next_day_and_a_corrected_item_gets_it"),
    ("the facts are written last, when every price is", S, "        facts = self._facts = []\n",
     '        facts = self._facts = []\n        for i in items:\n            self.db.execute("delete from facts where list=? and item=?", (target, i))\n', "test_moves.CutShort.test_a_call_that_fails_anywhere"),
    ("the feed keeps to the retailer's share", S, "            if self.late():\n                return [], None, 0\n", "",
     "test_moves.Share.test_a_cost_file_of_thousands_stops_at_the_share_and_goes_on"),
    ("a deleted hand price hands the item back", S, "                work.setdefault(lst, set()).add(item)\n                known.add(row)", "                known.add(row)",
     "test_moves.OffAndOn.test_a_person_who_deletes_their_price_hands_the_item_back"),
    ("a list a rule no longer writes is not named as kept", S, "                self.db.executemany(\"delete from facts where kind='held' and rule=?\", [(n,) for n in names])",
     "                pass", "test_moves.OffAndOn.test_another_target_list_leaves_the_old_lists_prices_named"),
    # two prices that start on one day
    ("one refused price never stops the pass", S, 'return str(e)[:3] in ("409", "417")', "return False",
     "test_moves.OneDay.test_one_refused_price_is_named_and_the_pass_goes_on"),
    ("a site that cannot take the call is no refusal", S, 'return str(e)[:3] in ("409", "417")', "return True",
     "test_moves.OneDay.test_a_site_that_cannot_take_the_call_stops_the_pass"),
    ("ours starts the day after a person's that ended", S, "            start = _plus(max(ends), 1)", "            start = _plus(start, -1)",
     "test_moves.OneDay.test_both_lists_loaded_on_one_day"),
    ("our own row of that day is written over", S, 'free = [r for r in free if _day(r.get("valid_from")) == start] or', "free = [] or",
     "test_moves.AnyOrder.test_the_list_always_ends_at_the_items_own_rule"),
    ("two rows that swap days are tried again", S, "            if len(left) == len(jobs):", "            if left:",
     "test_moves.OneDay.test_costs_that_each_take_the_next_ones_day"),
    ("an ended row takes a free day", S, "            while start in taken:", "            while False:",
     "test_moves.OneDay.test_next_months_cost_deleted_while_another_price_starts_yesterday"),
    ("an old cost takes no row", S, "            if own or self._over(s):", "            if own:", "test_moves.OneDay.test_an_old_cost_never_takes_the_row_that_sells"),
    # chains and deletes
    ("the service carries its own write down the chain", S, "            self.settle(lst, items, rep, depth=depth + 1)", "            pass",
     "test_s26.Chain.test_a_chain_cascades_from_one_event"),
    ("a deleted source ends its made rows", S, "        if source is None: ", "        if False: ",
     "test_s26.Deleted.test_a_deleted_source_ends_only_the_rows_made_from_it"),
    # backfill
    ("a crash resumes at the saved page", S, 'after = got[0] if got else ""', 'after = ""',
     "test_s26.Backfill.test_a_crash_resumes_at_the_saved_page_and_writes_nothing_twice"),
    ("a changed rule is worked out again", S, 'return "" if not got or got[0] != fp else', 'return "" if not got else',
     "test_s26.Backfill.test_a_done_rule_is_not_run_again_until_its_numbers_change"),
    # what the rules say, and the addresses
    ("two copies do not write over each other", S, "                if last and last[0] == words and note.startswith(first):", "                if False:",
     "test_moves.Notes.test_two_copies_do_not_write_over_each_others_names"),
    ("an address is measured as it is sent", S, "w = len(urllib.parse.quote_plus(json.dumps(v))) + 4", "w = len(v) + 4", "test_moves.Addresses.test_no_address_is_too_long"),
    # reconcile
    ("reconcile writes nothing", S, "        elif self.dry is not None:\n            what", "        elif False:\n            what",
     "test_moves.Again.test_the_reconcile_finds_nothing_to_write_after_a_pass_and_names_what_a_pass_would"),
    ("reconcile names a lost end date", S, '("valid_upto", "end date differs"), ', "", "test_s26.Reconcile.test_each_planted_fault_is_named"),
    ("the manifest names a rule by its name", "manifest.json", '"autoname": "field:rule_name"', '"autoname": "hash"',
     "test_manifest.Manifest.test_a_rule_is_named_by_its_short_name"),
    ("a site that is down holds up no other", "service/app.py", "AT_ONCE = 16 ", "AT_ONCE = 1 ", "test_service.Hosted.test_sites_that_do_not_answer_hold_up_no_other"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s26-canary-")
    try:
        kit = os.path.dirname(os.path.dirname(ROOT))
        dest = os.path.join(tmp, "r", "samples", os.path.basename(ROOT))
        shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns("state", "__pycache__"))
        for tool in ("feed_client", "manifest", "app_template"):
            shutil.copytree(os.path.join(kit, "tools", tool), os.path.join(tmp, "r", "tools", tool),
                            ignore=shutil.ignore_patterns("__pycache__"))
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
    from concurrent.futures import ThreadPoolExecutor
    bad = 0
    for c, (verdict, last) in zip(CANARIES, ThreadPoolExecutor(6).map(lambda c: run(*c), CANARIES)):      # each in a folder of its own
        bad += verdict != "RED"
        print(f"{verdict:6} {c[0]} — {c[4]} — {last}")
    print(f"{len(CANARIES) - bad} of {len(CANARIES)} canaries RED")
    sys.exit(1 if bad else 0)
