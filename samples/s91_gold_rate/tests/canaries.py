#!/usr/bin/env python3
"""S91's canaries: each rule that keeps a gold line at today's price has a test that must go RED when the rule is taken out. For
each mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs the one test named on the
unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and a Python mutant must
compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S90's: a defect here
is a defect there.

    python3 samples/s91_gold_rate/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, G, MF = "service/app.py", "gold.py", "manifest.json"
D, I, O, P, C, R, N = (f"test_service.{c}Test.test_" for c in ("Day", "Item", "OtherPrices", "Pay", "Call", "Door", "Day"))
F, L, K, W, X, M, Q = "test_rules.Price.test_", "test_rules.Plan.test_", "test_rules.Check.test_", "test_rules.Words.test_", "test_retailer_steps.StepsTest.test_", "test_manifest.ManifestTest.test_", "test_rules.Settings.test_"

CANARIES = [
    # the test call (X-iVendNext-Test: 1)
    ("a test call runs nothing", S, "if testcall.is_test(headers):", "if False:", "test_service.TestCall.test_a_signed_test_call_makes_the_points_reads_and_never_runs_its_handler"),
    ("a refused key is named", S, "KeyRefused if r.status in (401, 403) else TenantError", "TenantError", "test_service.TestCall.test_a_key_the_site_refuses_is_said"),
    ("a test reads an item with its purity", S, 'lambda: door.rows("Item", ["name", gold.F_PURITY], [], limit=1)]', 'lambda: door.rows("Item", ["name"], [], limit=1)]', "test_service.TestCall.test_read_on_item_taken_away_brings_no_error_and_is_said"),
    # the key, or a right, lost: no gold is judged
    ("a pass the site refused is kept in mind", S, "                if isinstance(e, KeyRefused):\n                    try:", "                if False:\n                    try:", C + "with_the_key_or_a_right_lost_no_gold_is_judged_and_the_retailers_setting_decides"),
    ("a sale with no gold is let through", S, 'if lines or "count" not in book:', "if True:", C + "with_the_key_or_a_right_lost_no_gold_is_judged_and_the_retailers_setting_decides"),
    ("a pass that goes through judges again", S, '        self.book.pop("lost", None)\n', "", C + "with_the_key_or_a_right_lost_no_gold_is_judged_and_the_retailers_setting_decides"),
    ("a lost right to write is one too", S, "        if self.lost:\n", "        if False:\n", C + "with_the_right_to_write_prices_lost_no_gold_is_judged"),
    ("before the first whole pass nothing is known", S, 'if lines or "count" not in book:', "if lines:", C + "before_the_first_whole_pass_nobody_knows_which_items_are_gold"),
    ("no key handed over", S, "or self.no_key(record):", "or False:", C + "a_site_that_has_handed_over_no_key"),
    ("a piece never priced counts while the right is lost", G, "or lost and not e.get(\"why\"))", ")", C + "a_new_piece_the_app_may_not_price_never_sells_unseen"),
    ("a refused insert is a lost right", S, """                refused[j["item"].code] = f"{n}: {e.why or 'no answer'}"\n                self.lost = self.lost or isinstance(e, KeyRefused)\n""", """                refused[j["item"].code] = f"{n}: {e.why or 'no answer'}"\n""", C + "a_new_piece_the_app_may_not_price_never_sells_unseen"),
    ("gold back without its sale stays refused", S, "if back := gold.came_back(lines):", "if back := None:", C + "gold_back_without_its_sale_is_refused_whatever_the_key"),
    ("only the rate waits for the day's pass", S, 'answer.get("reason", "").startswith(gold.NO_RATE.partition("{")[0])', 'answer["verdict"] == "refuse"', C + "a_refusal_that_needs_no_rate_does_not_wait_for_the_days_first_pass"),
    ("one slow pass is no lost key", S, "                if isinstance(e, KeyRefused):\n                    try:", "                if True:\n                    try:", C + "a_site_that_is_slow_for_one_pass_is_still_judged"),
    ("no rate today is said only of a day that was read", S, 'if book.get("read", today) != today and answer', "if False and answer", C + "the_days_clock_is_the_sites_never_the_hosts"),
    ("a field left out is a right lost", S, "if gone := asked.left_out(got, fields):", "if gone := []:", R + "a_read_without_the_field_it_asked_for_is_a_right_lost"),
    ("a refusal for want of a right is told apart", S, 'if "PermissionError" in last.partition(":")[0]:', "if False:", R + "a_save_refused_for_want_of_a_right_is_told_apart"),
    # the price
    ("rounded to the step", G, "* terms.step\n", "* terms.unit\n", F + "rounded_once_to_the_step_in_the_direction"),
    ("in the direction set", G, "rounding=ROUNDING[terms.rounding]", "rounding=ROUND_HALF_UP", F + "rounded_once_to_the_step_in_the_direction"),
    ("the making charge is added", G, "raw = rate * item.weight + item.making", "raw = rate * item.weight", F + "to_the_smallest_unit_in_three_currencies"),
    ("a unit is the rounded piece times its factor", G, "(one * factor)", "((rate * item.weight + item.making) * factor)", F + "a_second_unit_is_the_rounded_piece_times_its_factor"),
    ("a price of nothing is no price", G, "return got if one > 0 and all(p > 0 for p in got.values()) else {}", "return got", F + "a_price_of_nothing_is_no_price"),
    ("an item sold by weight is not priced", G, "        if self.weighed:\n            return \"sold by weight\"\n", "", F + "why_an_item_is_not_priced"),
    ("ounces are never read as grams", G, "if self.weight_unit.strip().lower() not in GRAM:", "if not self.weight_unit:", F + "why_an_item_is_not_priced"),
    ("one currency", G, 'self.lists = [n for n in usable if lists[n]["currency"] == self.currency]', "self.lists = usable", Q + "the_first_lists_currency_is_the_apps"),
    ("a step too fine stops the app", G, "elif self.step < 0 or self.step % self.unit:", "elif self.step < 0:", Q + "no_list_and_a_step_too_fine_stop_the_app_in_words"),
    # the rows
    ("the new price is read back before the old one ends", S, "                if right:\n", "                if True:\n", I + "an_old_price_stays_while_the_site_refuses_the_new_one"),
    ("an old row is ended", S, 'for m, name, body, _ in j["end"] if m == n]', 'for m, name, body, _ in j["end"] if False]', D + "the_first_morning"),
    ("a row that starts today is taken over", G, "row = (starts or spare or [None])[0]", "row = (spare or [None])[0]", L + "a_row_that_starts_today_is_taken_over_whatever_its_packing_unit"),
    ("its packing unit is set to 0", G, '"valid_upto": on, "packing_unit": 0}', '"valid_upto": on}', L + "a_row_that_starts_today_is_taken_over_whatever_its_packing_unit"),
    ("yesterday's row is used again", G, "row = (starts or spare or [None])[0]", "row = (starts or [None])[0]", D + "the_next_day_with_no_rate_and_then_one"),
    ("two ended rows never start on one day", G, "            taken.add(at.isoformat())\n", "", L + "two_rows_ended_never_start_on_one_day_nor_on_a_day_taken"),
    ("today's price stays when only tomorrow has a rate", G, "if days and today not in days and start <= today:", "if False:", D + "the_first_rate_is_for_tomorrow"),
    ("nothing ends for an item with no price of ours", G, "elif days or (gone and _single(r))", "elif True or (gone and _single(r))", L + "nothing_is_ended_for_an_item_with_no_price_of_ours"),
    ("a purity left out of today's corrected rate loses its price", S, "(why or (self.today in self.days and not wanted))", "why", D + "a_purity_taken_out_of_todays_rate_loses_todays_price"),
    ("an item we can no longer price loses our days", S, "gone = bool(", "gone = bool(False and ", I + "an_item_that_can_no_longer_be_priced"),
    ("only rows for everyone are read for writing", S, "self.every(PRICE, ROW_FIELDS, [*a, *FOR_ALL])", "self.every(PRICE, ROW_FIELDS, a)", O + "every_read_names_its_fields_and_a_named_row_arrives_as_three"),
    ("a page never cuts an item's units", S, 'whole = [r for r in page if r["name"] != last] or page', "whole = page", R + "a_page_never_cuts_an_items_units"),
    ("everything is read again every ten minutes", S, '> FULL_S', '> 1e12', I + "a_price_someone_else_wrote_is_put_back_and_shown"),
    ("a changed row is put back at the next pass", S, '| {r["item_code"] for r in rows} |', "|", I + "a_price_someone_else_wrote_is_put_back_and_shown"),
    ("a refused price is tried again at the next pass", S, ' | {c for c, e in self.entries().items() if e.get("refused")}', "", I + "a_price_the_site_refuses"),
    ("settings that stop the app end no price", S, "codes = set() if self.terms.stop else None if whole", "codes = None if whole", I + "the_settings_stop_the_app_and_no_gold_is_refused_for_it"),
    # the yes
    ("only a checked figure is confirmed", MF, "round((n.rate or 0) - (n.checked_rate or 0), 6) != 0 or ", "", M + "confirm_is_the_services_own_test"),
    ("for the purity it was checked for", MF, " or n.purity != n.checked_purity]", "]", M + "confirm_is_the_services_own_test"),
    ("and as many rows as were checked", MF, "[1 for n in (doc.rates or [])] == [1] * int(doc.checked_rows) and ", "", M + "confirm_is_the_services_own_test"),
    ("a confirmed rate is priced only as it was checked", S, "if gold.as_checked(r) and not self.terms.stop:", "if not self.terms.stop:", D + "a_figure_changed_under_a_confirmed_rate_prices_nothing"),
    ("one twentieth", G, "FAR = Decimal(1) / 20 ", "FAR = Decimal(1) / 10 ", K + "a_far_figure_is_stopped_at_one_twentieth"),
    ("the tick passes only what the person was told", G, ' and told in (record.get("says") or "")', "", K + "the_tick_passes_no_figure_the_person_was_not_told_of"),
    ("a first rate is told by its figure", G, 'to compare {num(rate)} with."', 'to compare it with."', K + "the_first_rate_asks_for_the_tick_and_shows_a_price"),
    ("a first rate waits for the tick", G, "            elif passed or (tick and told", "            elif not before or passed or (tick and told", D + "a_slip_of_the_first_day_and_its_correction"),
    ("its price is shown", G, 'f" {code} would cost {price:,}." if code', 'f" {code} would cost {price:,}." if False', D + "a_slip_of_the_first_day_and_its_correction"),
    ("a purity added later is held against the others", G, 'if before else by_fineness(purity, last)', "if True else by_fineness(purity, last)", K + "a_purity_added_later_is_held_against_the_others_last_rate"),
    ("rows of one record pass none of each other", G, "                here, beside = by_fineness", "                other, fine = here, beside = by_fineness", K + "the_first_day_the_rows_are_held_against_each_other"),
    ("a rate put right is held against the day before", S, "            if d < on:\n", "            if d <= on:\n", D + "a_slip_put_right_the_same_day_needs_no_tick"),
    ("tomorrow's against today's", S, "            if d < on:\n", "            if False:\n", D + "a_slip_put_right_the_same_day_needs_no_tick"),
    ("a checked rate counts for its own purity", G, 'dec(r.get("checked_rate")) == rate and r.get("checked_purity") == purity\n', 'dec(r.get("checked_rate")) == rate\n', K + "a_rate_checked_for_one_purity_is_checked_again_for_another"),
    ("a Draft that kept the mark is not in force", G, 'bool(record.get("confirmed_as")) and state != DRAFT', 'bool(record.get("confirmed_as"))', X + "a_record_put_back_to_draft_by_an_import_is_not_in_force"),
    ("the tick is taken off", G, '"change_is_right": 0,', '"change_is_right": int(tick),', K + "the_tick_passes_these_figures_once"),
    ("no tick passes a blank", G, "        if rate <= 0:\n", "        if rate <= 0 and not tick:\n", K + "no_tick_passes_a_blank_or_a_double"),
    ("a purity twice is stopped", G, "        elif seen.count(purity) > 1:\n", "        elif False:\n", K + "no_tick_passes_a_blank_or_a_double"),
    ("a person's save is never overwritten", S, '            if not now or _typed(now[0]) != _typed(rec):\n', "            if not now:\n", D + "a_save_that_crosses_the_services_own_is_kept"),
    ("each write carries the modified it read", S, '"modified": rec["modified"], **body}', '"modified": self.records(rec["name"])[0]["modified"], **body}', D + "a_save_that_crosses_the_services_own_is_kept"),
    ("figures are checked in Draft only", S, "            if state != gold.DRAFT:\n                continue\n", "", X + "a_figure_changed_while_it_waits_there"),
    ("a state after Confirmed leaves the rate in force", G, 'return state == CONFIRMED or (bool(record.get("confirmed_as")) and state != DRAFT)', "return state == CONFIRMED", X + "a_state_after_confirmed_leaves_the_rate_in_force"),
    ("a state before it does not", G, 'return state == CONFIRMED or (bool(record.get("confirmed_as")) and state != DRAFT)', "return state != DRAFT", X + "a_check_before_confirmed"),
    ("Correct leaves today's prices", S, "back = {d for d in self.days if d > self.today and d not in there}", "back = {d for d in self.days if d not in there}", D + "correct_keeps_todays_prices_until_the_next_yes"),
    ("and takes a later day's back", S, "back = {d for d in self.days if d > self.today and d not in there}", "back = set()", D + "a_later_day_is_written_at_once_and_taken_back_whole"),
    ("though the pass was cut", S, 'if codes is None and not self.did.get("not_ended"):', "if codes is None:", D + "a_taken_back_day_is_ended_though_the_pass_was_cut"),
    ("a correction stops the write", S, "            if self.short() or self.moved():\n", "            if self.short():\n", D + "a_correction_stops_the_write_that_runs"),
    ("the last rate is read from the site when the store is lost", S, "hist[r[\"purity\"]] = str(gold.dec(r[\"rate\"]))", "pass", D + "a_store_that_was_lost"),
    # at Pay
    ("a gold line is at today's price", G, '        if abs(price - held[ln["uom"]]) <= slack:\n', "        if True:\n", P + "discounts_and_free_rows_are_the_retailers"),
    ("a discount is the retailer's", G, "return (int(line[\"rate_minor\"]) + off / qty)", "return (int(line[\"rate_minor\"]) + 0 * off / qty)", P + "discounts_and_free_rows_are_the_retailers"),
    ("a free row is the retailer's", G, 'or [] if not ln.get("is_free_item"))', "or [])", P + "discounts_and_free_rows_are_the_retailers"),
    ("a return against its sale is not judged", G, '(context.get("return_of") or {}).get("channel") != "none":', "False:", P + "a_gold_line_coming_back"),
    ("gold back without its sale is refused", G, 'if int(ln.get("qty_milli") or 0) < 0), None)', "if False), None)", P + "a_gold_line_coming_back"),
    ("no rate today", G, "                return refuse(NO_RATE, ln, purity=entry[\"purity\"])", "                continue", D + "the_next_day_with_no_rate_and_then_one"),
    ("an item not written yet says so", S, "        self.memory.put_book(self.book)                         # from here", "        pass  # from here", P + "while_the_write_runs"),
    ("nothing is judged before the app priced it", G, 'if e and (e.get("first", "9999") <= today or', "if e and (True or", D + "the_first_rate_is_for_tomorrow"),
    ("another currency", G, 'if context.get("currency") != book.get("currency"):', "if False:", O + "a_list_the_settings_do_not_name_is_shown_and_never_changed"),
    ("every sentence fits the till", G, "        name = name[:max(1, len(name) - over - 1)] + \"…\"\n    return words.format(item=name, **more)[:TEXT]", "        pass\n    return words.format(item=name, **more)", W + "every_sentence_fits_the_till_whatever_the_name"),
    ("and holds nothing the till refuses", G, 'if c not in "<>" and ', "if ", W + "every_sentence_fits_the_till_whatever_the_name"),
    ("the day is the site's", S, 'self.local(book.get("zone")).date()', "datetime.date.fromtimestamp(self.now() - 86400)", C + "the_days_clock_is_the_sites_never_the_hosts"),
    ("a call is signed", S, "        if not self.signed(headers, raw, secrets):\n", "        if False:\n", C + "signature_age_test_call_and_shape"),
    ("and not old", S, "abs(self.now() - int(stamp)) > SKEW_S", "False", C + "signature_age_test_call_and_shape"),
    ("a store that is down is no answer", S, 'log(check="no answer", error=type(e).__name__)\n            return 503, {"error": "ask again"}', 'return 200, gold.ALLOW', C + "a_store_that_does_not_answer_gives_the_till_no_answer"),
    ("one retailer's trouble stops no other", S, "            except Exception as e:      # noqa: BLE001 — one retailer's trouble never stops another's pass\n                out[site] = {\"error\": type(e).__name__}\n", "", C + "ones_trouble_stops_no_other_and_a_retailer_that_leaves_is_forgotten"),
    ("a save the site refused is read", S, 'return {(f.get("doc") or {}).get("docname") or "": _why(f.get("exc")) for f in failed}', "return {}", R + "a_refused_save_answers_200_and_is_read"),
    ("a store west of the host", S, '                    p.book["zone"] = zone or SITE_DEFAULT_ZONE\n', "", C + "a_store_west_of_the_host"),
    ("a line at an old price while the write runs waits", G, "        if now.get(\"writing\"):\n            return refuse(WRITING, ln)\n        return refuse(OTHER", "        return refuse(OTHER", P + "while_the_write_runs"),
    ("a price for one customer says so", G, 'NAMED if entry.get("named") else STALE', "STALE", O + "a_customers_row_and_a_batchs_are_counted_and_never_read_whole"),
    ("a pass ends in time", S, "            if self.short() or self.moved():\n                moved = not self.short()\n", "            if self.moved():\n                moved = True\n", D + "a_long_write_goes_on_at_the_next_pass"),
    ("a rate confirmed while the settings are wrong is not taken", S, "if gold.as_checked(r) and not self.terms.stop:", "if gold.as_checked(r):", D + "a_rate_confirmed_while_the_settings_are_wrong"),
    ("changed settings price again at once", S, 'or mark != self.book.get("mark")', "", I + "a_new_rounding_prices_everything_again_at_once"),
    ("the app's own writes are not a change", S, ', ["modified_by", "!=", self.book["me"]]', "", I + "the_apps_own_writes_bring_no_second_reading"),
    # what the app worked out is the app's alone
    ("the checked figure is at level 1", MF, '"label": "Rate checked",\n     "precision": "3",\n     "hidden": 1,\n     "read_only": 1,\n     "permlevel": 1,', '"label": "Rate checked",\n     "precision": "3",\n     "hidden": 1,\n     "read_only": 1,', M + "what_the_app_worked_out_is_the_apps_alone"),
    ("the service's check is asked first", MF, '"sequence": 5', '"sequence": 15', M + "the_two_checks"),
    ("the rule asks when it cannot be asked", MF, '"down_answer": "ask"', '"down_answer": "refuse"', M + "the_two_checks"),
    ("a site that is down holds up no other", S, "AT_ONCE = 8  ", "AT_ONCE = 1  ", C + "sites_that_do_not_answer_hold_up_no_other"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s91-canary-")
    try:
        kit = os.path.dirname(os.path.dirname(ROOT))
        dest = os.path.join(tmp, "r", "samples", os.path.basename(ROOT))
        shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns("__pycache__", ".env.local", "screenshots", "target"))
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
