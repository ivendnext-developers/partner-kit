#!/usr/bin/env python3
"""S99's canaries: each rule that keeps a lead time right has a test that must go RED when the rule is taken out. For each mutation this copies the sample (and the kit
folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly
once, and a Python mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test).
The runner is S95's: a defect here is a defect there.

    python3 samples/s99_supplier_lead_times/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import concurrent.futures
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A, S, MF = "slt.py", "service/app.py", "manifest.json"
F, W, N, P = "test_figure.FigureTest.", "test_figure.AnswerTest.", "test_work.NightTest.", "test_work.PressTest."
D, H, M = "test_door.ManyTest.", "test_door.WireTest.", "test_manifest.ManifestTest."

CANARIES = [
    # the figure
    ("three orders", A, "ENOUGH, SURE = 3, 6", "ENOUGH, SURE = 2, 6", F + "test_too_short_takes_three_orders_and_more_than_a_fifth"),
    ("six orders", A, "ENOUGH, SURE = 3, 6", "ENOUGH, SURE = 3, 5", F + "test_too_long_takes_six_orders_and_the_slowest_delivery_stands"),
    ("more than a fifth over", A, "return days * 5 > record * 6", "return days * 5 >= record * 6", F + "test_too_short_takes_three_orders_and_more_than_a_fifth"),
    ("more than a fifth under", A, "return days * 6 < record * 5", "return days < record", F + "test_too_long_takes_six_orders_and_the_slowest_delivery_stands"),
    ("the middle, not the mean", A, "return median(record if later else days for days, later in took.values())", "return sum(record if later else days for days, later in took.values()) / len(took)", F + "test_one_late_order_or_one_booked_late_moves_nothing"),
    ("an order once", A, "parts[c.order].add(", "parts[c.order, c.days].add(", F + "test_goods_in_parts_are_one_order_and_its_middle_day_stands"),
    ("each day it came once", A, "parts = defaultdict(set) ", "parts = defaultdict(lambda: type('L', (list,), {'add': list.append})()) ", F + "test_goods_in_parts_are_one_order_and_its_middle_day_stands"),
    ("rounded up", A, "return Proposal(math.ceil(days), who, why)", "return Proposal(int(days), who, why)", F + "test_a_middle_between_two_days_is_rounded_up"),
    ("paperwork", A, "        if c.days > 0:\n            parts", "        if True:\n            parts", F + "test_paperwork_says_nothing"),
    ("asked for later", A, "record if later else days for", "days for", F + "test_an_order_asked_for_later_counts_as_the_record"),
    ("the supplier's other goods", A, "        if len(others) < ENOUGH:\n            return None\n", "", F + "test_too_short_takes_three_orders_and_more_than_a_fifth"),
    ("the smaller of the two", A, "days = min(days, middle(others, record))", "pass", F + "test_with_fewer_orders_all_the_suppliers_goods_must_say_it_too"),
    ("the slowest delivery", A, "max(c.days for c in came), sum(", "max(d for t in by.values() for d, _ in t.values()), sum(", F + "test_too_long_takes_six_orders_and_the_slowest_delivery_stands"),
    ("who brings it most", A, "(len(by[w]), middle(by[w], record), name(w))", "(middle(by[w], record), name(w))", F + "test_of_two_suppliers_the_one_who_brings_it_most_is_asked"),
    ("the slower of two", A, "(len(by[w]), middle(by[w], record), name(w))", "(len(by[w]), -middle(by[w], record), name(w))", F + "test_of_two_suppliers_the_one_who_brings_it_most_is_asked"),
    ("quicker takes six", A, "quick = len(took) >= SURE and ", "quick = ", F + "test_a_suppliers_line"),
    ("the longer of two", A, "key=lambda r: (count[r], r)", "key=lambda r: (count[r], -r)", F + "test_the_lead_time_most_items_hold"),
    # the buyer's answer
    ("a kept figure", A, "        if p and not stands(p.days, answered):", "        if p:", W + "test_a_kept_figure_comes_back_only_when_the_deliveries_move"),
    ("it does come back", A, "        if p and not stands(p.days, answered):", "        if False:", W + "test_a_kept_figure_comes_back_only_when_the_deliveries_move"),
    ("typed since", A, "    elif state in (DECIDE, NOT_SAVED) and typed != row[\"on_record\"]:\n        state = CHANGED\n", "", W + "test_a_figure_someone_typed_since_stands_as_an_answer"),
    ("the very figure", A, "    elif state in (DECIDE, NOT_SAVED, CHANGED) and typed == answered:\n        return None", "    elif False:\n        return None", W + "test_nothing_to_correct_leaves_no_record"),
    ("a style that put it back", A, "if style is not None and typed == style:", "if False:", W + "test_a_style_that_put_its_own_figure_back_is_said_and_asked_again"),
    ("90 days", A, "< days_before(today, DAYS) else {}", "< days_before(today, 9999) else {}", W + "test_a_saved_one_is_kept_90_days_and_asked_again_when_the_deliveries_move"),
    ("its save comes first", A, '    if row["state"] == TO_SAVE:\n        return {} ', '    if False:\n        return {} ', W + "test_what_waits_to_be_saved_is_left_alone"),
    ("a message that fits", A, "if len(body) + len(s) + 1 <= BODY:", "if True:", W + "test_the_words_of_a_press"),
    # the night
    ("an overdue order holds a shorter one back", S, "if p and i in overdue and p.days < record[i]:", "if False:", N + "test_no_shorter_lead_time_is_proposed_while_an_order_of_the_item_is_overdue"),
    ("the supplier says what is held back", S, "back[p.supplier] = back.get(p.supplier, 0) + 1", "pass", N + "test_no_shorter_lead_time_is_proposed_while_an_order_of_the_item_is_overdue"),
    ("an order in stages by each line's day", S, '["Purchase Order Item", "schedule_date", ">=", first.isoformat()]', '["schedule_date", ">=", first.isoformat()]', N + "test_an_order_in_stages_counts_by_each_lines_own_day"),
    ("a longer one goes on", S, "if p and i in overdue and p.days < record[i]:", "if p and i in overdue:", N + "test_no_shorter_lead_time_is_proposed_while_an_order_of_the_item_is_overdue"),
    ("a closed order is waited for no more", S, 'for o in owing if o["status"] != "Closed"}', "for o in owing}", N + "test_no_shorter_lead_time_is_proposed_while_an_order_of_the_item_is_overdue"),
    ("a lost right stops the night", S, "if gone := left_out(got, fields):", "if gone := []:", N + "test_a_right_the_app_has_lost_stops_the_night_and_deletes_nothing"),
    ("none typed: never below the usual", S, "if p and not typed[i] and p.days < usual:", "if False:", N + "test_an_item_with_none_typed_is_measured_against_the_usual_one"),
    ("a missing setting asked for quietly", S, "if e.code in (403, 404):\n                return", "if False:\n                return", N + "test_an_item_with_none_typed_is_measured_against_the_usual_one"),
    ("the site's own usual", S, 'return int(self.site.single(AGENTS).get("usual_lead_time") or 0) or slt.USUAL', "return slt.USUAL", N + "test_an_item_with_none_typed_is_measured_against_the_usual_one"),
    ("another company of the chain", S, '[["docstatus", "=", 1], ["is_internal_supplier", "=", 0]]', '[["docstatus", "=", 1]]', N + "test_what_is_left_out"),
    ("a return", S, '["docstatus", "=", 1], ["is_return", "=", 0],', '["docstatus", "=", 1],', N + "test_what_is_left_out"),
    ("no longer sold", S, 'x.get("is_stock_item") and not x.get("disabled")', 'x.get("is_stock_item")', N + "test_what_is_left_out"),
    ("a charge", S, 'x.get("is_stock_item") and not x.get("disabled")', 'not x.get("disabled")', N + "test_an_order_never_delivered_part_delivered_or_closed_owing_is_short"),
    ("not due yet", S, 'and (o["status"] == "Closed" or day(o["asked"]) < today)]', "]", N + "test_an_order_never_delivered_part_delivered_or_closed_owing_is_short"),
    ("goods sent back came", S, " + float(o.get(\"returned\") or 0)", "", N + "test_an_order_never_delivered_part_delivered_or_closed_owing_is_short"),
    ("sent straight to a customer", S, ' and not o.get("direct") and', " and", N + "test_an_order_never_delivered_part_delivered_or_closed_owing_is_short"),
    ("every page", S, "                if len(got) < PAGE:\n", "                if True:\n", N + "test_a_large_chain_is_read_in_pages"),
    ("after two", S, " and self.now.hour >= NIGHT:", ":", N + "test_it_works_once_a_night_after_two_and_after_something_was_saved"),
    ("again after a save", S, 'return bool(self.site.rows(slt.CHANGE, ["name"], [["state", "=", slt.SAVED], ["saved_on", ">", at]], limit=1))', "return False", N + "test_it_works_once_a_night_after_two_and_after_something_was_saved"),
    ("the oldest says it", S, '[], "worked_out_on asc", 1)', '[], "worked_out_on desc", 1)', N + "test_a_night_cut_short_is_done_again"),
    ("a supplier with nothing left", S, "            self.site.delete(slt.SUPPLIER, name)", "            pass", N + "test_the_next_night_drops_what_the_deliveries_no_longer_say"),
    ("saved meanwhile", S, 'put[row["name"]] = {**new, "modified": row["modified"]}', 'put[row["name"]] = new', P + "test_a_record_saved_during_the_night_is_not_written_over"),
    # a press
    ("among several, typed since", S, "if r[\"state\"] == slt.CHANGED and len(rows) > 1]", "if False]", P + "test_a_figure_typed_since_is_left_and_named"),
    ("given up at once", S, '{"state": slt.CHANGED, "on_record": typed, "note": slt.TYPED}', '{"state": slt.CHANGED, "note": slt.TYPED}', P + "test_a_figure_typed_since_can_be_given_up_at_once"),
    ("its name now", S, 'next((r["supplier"] for r in self.site.rows(slt.SUPPLIER, ["supplier"], [["name", "=", name]])), name)', "name", P + "test_a_supplier_whose_name_was_changed"),
    ("two made one", S, "            if rows[r[\"item\"]] is not r:", "            if False:", P + "test_two_items_made_one_leave_one_record"),
    ("refused before", S, '["state", "in", [slt.DECIDE, slt.NOT_SAVED]]', '["state", "in", [slt.DECIDE]]', P + "test_what_was_refused_before_is_finished_too"),
    ("twenty", S, ", reverse=True)[:slt.SHOWN]", ", reverse=True)", N + "test_the_latest_twenty_are_listed_and_those_still_owed_first"),
    ("owed first", S, 'key=lambda d: (d["short"], ', "key=lambda d: (", N + "test_the_latest_twenty_are_listed_and_those_still_owed_first"),
    ("late once", S, 'len({d["purchase_order"] for d in here.values() if d["late"]})', 'len([1 for d in here.values() if d["late"]])', N + "test_the_latest_twenty_are_listed_and_those_still_owed_first"),
    ("no paperwork in the list", S, "                if c.days > 0:\n                    d = listed", "                if True:\n                    d = listed", N + "test_the_latest_twenty_are_listed_and_those_still_owed_first"),
    ("the style's advice stays", A, '.removesuffix(STYLE_BACK)', "", W + "test_a_style_that_put_its_own_figure_back_is_said_and_asked_again"),
    ("typed since is left", S, 'elif r["item"] in have and typed == r["on_record"]:', 'elif r["item"] in have:', P + "test_a_figure_typed_since_is_left_and_named"),
    ("the same figure once", S, '            if typed == r["proposed"]:\n', "            if False:\n", P + "test_a_figure_typed_since_is_left_and_named"),
    ("the lead time alone", S, '{i: {"lead_time_days": r["proposed"]} for i, r in put.items()}', '{i: {"lead_time_days": r["proposed"], "reorder_levels": []} for i, r in put.items()}', P + "test_one_press_saves_a_suppliers_items_and_the_lead_time_alone"),
    ("kept is passed over", S, '            if r.get("keep"):\n', "            if False:\n", P + "test_a_kept_figure_is_passed_over_and_stays"),
    ("asked for first", S, "        self.site.save(slt.SUPPLIER, {name: {\"saving_for\": user}})\n", "", P + "test_a_press_that_breaks_off_is_finished_by_the_next_pass"),
    ("ticked ones written down", S, "        if waiting and mark:\n", "        if False:\n", P + "test_a_press_with_no_time_left_is_finished_by_the_next_pass"),
    ("a refusal is said", S, "            if i in lost:\n", "            if False:\n", P + "test_an_item_the_site_refuses_says_why_and_the_rest_are_saved"),
    ("the style is named", S, "if have[i].get(\"variant_of\") and self.copied():", "if False:", P + "test_a_size_says_that_its_style_puts_the_figure_back"),
    ("only where it is copied", S, "if have[i].get(\"variant_of\") and self.copied():", "if have[i].get(\"variant_of\"):", P + "test_a_size_says_that_its_style_puts_the_figure_back"),
    # the door
    ("the signature", S, "        if not ours:\n", "        if False:\n", D + "test_only_the_retailers_own_press_is_taken"),
    ("an old press", S, "abs(self.now() - int(ts)) > SKEW_S", "False", D + "test_only_the_retailers_own_press_is_taken"),
    ("one supplier a press", S, " or kinds == {slt.SUPPLIER} and len(records) > 1:", ":", D + "test_only_the_retailers_own_press_is_taken"),
    ("the test call reads", S, "testcall.answer(SUB, lambda: self.test(door), (NoKey, Refused))", "testcall.answer(SUB)", D + "test_the_test_call_reads_what_a_press_reads"),
    ("side by side", S, "max_workers=AT_ONCE", "max_workers=1", D + "test_a_site_that_is_down_holds_up_no_other"),
    ("the site's own clock", S, 'zoneinfo.ZoneInfo(door.single("System Settings").get("time_zone") or SITE_DEFAULT_ZONE)', 'zoneinfo.ZoneInfo("UTC")', D + "test_each_on_its_own_clock"),
    ("a long question", S, "if len(address) < ADDRESS else", "if True else", H + "test_a_short_question_goes_in_the_address_and_a_long_one_in_the_body"),
    ("a redirect is no answer", S, "if r.status not in (200, 202):", "if r.status >= 400:", H + "test_a_refusal_or_a_redirect_is_no_answer"),
    ("the words of a refusal", S, "                if len(some) == 1:\n", "                if True:\n", H + "test_a_refused_save_among_many_is_asked_once_more_for_its_words"),
    ("the time that is left", S, "if wait < 0.2:", "if False:", H + "test_no_call_begins_after_its_time"),
    # the package
    ("who may press", MF, '"record_type": "PP SLT Supplier Lead Time",\n   "label": "Use the proposed lead times",\n   "placement": "form",\n   "service": "use",\n   "roles": [\n    "Item Manager"', '"record_type": "PP SLT Supplier Lead Time",\n   "label": "Use the proposed lead times",\n   "placement": "form",\n   "service": "use",\n   "roles": [\n    "PP SLT Buyer"', M + "test_the_button_is_for_those_who_may_change_items"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s99-canary-")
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
    with concurrent.futures.ThreadPoolExecutor(3) as pool:       # three at a time, printed in order
        got = list(pool.map(lambda c: run(*c), CANARIES))
    for c, (verdict, last) in zip(CANARIES, got):
        bad += verdict != "RED"
        print(f"{verdict:6} {c[0]} — {c[4]} — {last}")
    print(f"{len(CANARIES) - bad} of {len(CANARIES)} canaries RED")
    sys.exit(1 if bad else 0)
