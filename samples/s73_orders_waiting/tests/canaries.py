#!/usr/bin/env python3
"""S73's canaries: each test that guards what is left to hand over, the stock items only, a line followed once, why a
line closes, the till's sales not yet booked, the oldest order first, a line first seen with stock never announced, a
told line kept, only what changed written, what the tills and other orders hold, a refused line, a step the retailer
added and the library copy's prefix, must go RED
when that check is removed. For each mutation this copies the sample (and the kit folders it uses) to a temporary
folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must
match exactly once, and a Python mutant must compile), runs the test again, and reports RED (the test caught it) or
GREEN (a dead test). The runner is S71's: a defect here is a defect there.

    python3 samples/s73_orders_waiting/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R = "service/app.py", "wfs.py"
T = "test_service."
RU = "test_rules."
M = "test_manifest."

CANARIES = [
    ("what is left is in the stock unit", R,
     '    return round(num(row.get("stock_qty")) - num(row.get("delivered_qty")) * (num(row.get("conversion_factor")) or 1.0), ROUND)',
     '    return round(num(row.get("stock_qty")) - num(row.get("delivered_qty")), ROUND)', RU + "DeliverTest.test_what_is_left_is_in_the_stock_unit"),
    ("only stock items are followed", R, ' or r.get("item_code") not in stock_items:', ":",
     RU + "NewLinesTest.test_each_undelivered_stock_line_of_a_till_order_makes_one_waiting_line"),
    ("a line is followed once", R, "            kept.add(row)\n", "",
     RU + "NewLinesTest.test_two_invoices_naming_one_order_make_its_lines_once"),
    ("a closed order makes no line", R, ' or order["status"] in ("Closed", "Completed"):', ":",
     RU + "NewLinesTest.test_a_line_already_followed_or_an_order_closed_makes_none"),
    ("a dropped row closes the line", R, "    if row is None:", "    if False:", RU + "ClosingTest.test_why_a_line_closes"),
    ("a closed order closes the line", R, '    if order["status"] == "Closed":', "    if False:", RU + "ClosingTest.test_why_a_line_closes"),
    ("the till's sales not yet booked count", R, '        out[k] = out.get(k, 0.0) - num(s.get("qty"))', "        pass",
     RU + "StockTest.test_stock_on_hand_less_the_tills_sales_not_yet_booked"),
    ("the oldest order first", R, '    for ln in sorted(lines, key=lambda x: (str(x.get("ordered_on") or ""), str(x.get("name") or ""))):',
     "    for ln in lines:", RU + "StockTest.test_the_oldest_order_takes_the_units_first"),
    ("first seen with stock is never announced", R, "        return HAD if first_seen else IN_STOCK", "        return IN_STOCK",
     RU + "StateTest.test_waiting_comes_in_only_after_it_waited"),
    ("gone again goes back", R, "    if state in (IN_STOCK, HAD) and not is_covered:", "    if False:",
     RU + "StateTest.test_gone_again_goes_back_to_waiting_but_told_stays"),
    ("an unchanged line is not written", R, "        if change:\n            out.append", "        if True:\n            out.append",
     RU + "PlanTest.test_only_what_changed_is_written"),
    ("the store's person follows the store", R, '        if (before.get("tell") or "") != tell:', "        if False:",
     RU + "PlanTest.test_only_what_changed_is_written"),
    ("the first pass reads ninety days", S, "                days=wfs.FIRST_DAYS)", "                days=1)",
     T + "PassTest.test_the_first_pass_reads_ninety_days_and_later_ones_from_the_newest_order"),
    ("the next pass reads from the newest order", S, '        day = str((newest[0] or {}).get("ordered_on") or "")[:10] if newest else ""',
     '        day = ""', T + "PassTest.test_the_first_pass_reads_ninety_days_and_later_ones_from_the_newest_order"),
    ("other orders' holds are not offered", R, '        others = max(0.0, num(b.get("reserved_qty")) - ours.get(k, 0.0))', "        others = 0.0",
     RU + "StockTest.test_units_another_order_holds_are_not_offered_but_our_own_are"),
    ("goods sent from another store are held there", S, 'r.get("sent_from") or r.get("warehouse")', 'r.get("warehouse")',
     T + "PassTest.test_a_unit_another_store_sold_from_here_is_not_the_orders"),
    ("a list of stores fits the address twice", S, "<= URL_PART // 2 else None", "<= URL_PART else None",
     T + "AddressTest.test_a_chain_of_150_stores_and_long_item_codes"),
    ('a sale for later delivery is held', S, 'return [lines(not_booked), lines(to_collect), parts',
     'return [lines(not_booked), parts', T + "PassTest.test_a_sale_for_later_delivery_and_a_web_orders_hold_keep_it_waiting"),
    ('the parts of a set to be collected are held', S, 'parts(not_booked), parts(to_collect)]',
     'parts(not_booked)]', T + "PassTest.test_the_parts_of_a_set_paid_for_and_to_be_collected_are_another_customers"),
    ("sales not booked are looked for in two weeks alone", S, "filters + ([lately] if NOT_BOOKED in filters else [])", "filters",
     T + "PassTest.test_a_sale_not_booked_is_looked_for_in_the_last_two_weeks_alone"),
    ("goods waiting to be collected count however old", S, "([lately] if NOT_BOOKED in filters else [])", "[lately]",
     T + "PassTest.test_a_sale_for_later_delivery_and_a_web_orders_hold_keep_it_waiting"),
    ("the two weeks are S35's and S74's", S, '"not set"], 14\n', '"not set"], 13\n', T + "PassTest.test_the_tills_reads_are_s35s_word_for_word"),
    ("the till's reads are S35's", S, '["transaction_mode", "!=", "Delivery"]]\n',
     '["transaction_mode", "!=", "Delivery"] ]\n', T + "PassTest.test_the_tills_reads_are_s35s_word_for_word"),
    ('a line just collected holds nothing', S, 'self.stock(door, wfs.standing(lines, so))',
     'self.stock(door, lines)', T + "PassTest.test_an_order_just_collected_frees_no_unit_another_order_holds"),
    ('a line in part collected holds what is left', R, '    return [dict(ln, qty=to_deliver(so[ln["sales_order"]]["lines"][ln["order_line"]]))\n',
     '    return [dict(ln)\n', T + "PassTest.test_part_of_a_line_collected_frees_no_unit_another_order_holds"),
    ("an order on hold takes no part", R, ' and so[ln["sales_order"]]["status"] != "On Hold"]', "]",
     T + "PassTest.test_an_order_on_hold_takes_no_unit_and_hides_no_other_orders_hold"),
    ('a list of names is cut by its length', S, '        if part and len(urllib.parse.quote_plus(json.dumps(part + [n]))) > URL_PART:',
     '        if False:', T + "AddressTest.test_a_chain_of_150_stores_and_long_item_codes"),
    ("a chain's stores are not named in the address", S, '        few = stores if len(_chunks(stores)) == 1 else None',
     '        few = stores', T + "AddressTest.test_a_chain_of_150_stores_and_long_item_codes"),
    ('a line in a state the retailer added is open', S, ', ["closed_why", "is", "not set"]]}',
     ']}', "test_retailer_steps.RetailerStepsTest.test_a_line_waiting_at_the_added_step_is_left_there_and_made_once"),
    ('a closed line moved on is finished', S, ', ["closed_why", "is", "not set"]]}',
     ', ["name", "is", "set"]]}', "test_retailer_steps.RetailerStepsTest.test_a_closed_line_moved_on_stays_finished"),
    ('a line sent back forgets its old reason', R, '            change["closed_why"] = None',
     '            pass', "test_retailer_steps.RetailerStepsTest.test_a_closed_line_sent_back_to_the_first_state_is_followed_again"),
    ('the list leaves out a line moved on after Closed', "manifest.json", '     "closed_why",\n     "is",',
     '     "name",\n     "is",', M + "ManifestTest.test_0_2_0_open_orders_leaves_out_the_closed_lines"),
    ("a closed line is never made again", S, '            lambda b: door.rows(wfs.LINE, ["order_line"], [["sales_order", "in", b]]),         # order line never twice',
     "            lambda b: [],",
     T + "PassTest.test_a_closed_line_is_never_made_again"),
    ("the oldest order is followed first", R, '    for inv in sorted(invoices, key=lambda i: (str(i.get("posting_date") or ""), str(i.get("name") or ""))):',
     "    for inv in invoices:", RU + "NewLinesTest.test_the_oldest_order_is_followed_first"),
    ("a refused line does not stop the pass", S, "                except TenantError as e:\n                    print(json.dumps({\"line_failed\": \"made\"",
     "                except KeyError as e:\n                    print(json.dumps({\"line_failed\": \"made\"", T + "PassTest.test_a_refused_line_is_counted_and_the_pass_goes_on"),
    ("the library copy needs its prefix", S, "        if self.app and not prefix:", "        if False:",
     T + "SettingsTest.test_the_library_copy_needs_its_prefix"),
    ("a store-fenced user opens a line taken elsewhere", "manifest.json", '"ignore_user_permissions": 1', '"ignore_user_permissions": 0',
     M + "ManifestTest.test_a_store_fenced_user_opens_a_line_taken_at_another_store"),
    # 0.2.0: the service's steps are its own
    ("a step is the mark, then the step", R, '    return [dict(first, **{MARK: STEPS[state]}), dict(step, **{MARK: None})]',
     '    return [change]', T + "ServiceStepsTest.test_a_step_is_two_writes_the_mark_then_the_step"),
    ("close's reason goes with the step", R, '    first = {k: v for k, v in change.items() if k not in lead}',
     '    first = {k: v for k, v in change.items() if k != "workflow_state"}',
     T + "ServiceStepsTest.test_close_writes_its_reason_with_the_step_never_before"),
    ("a mark left behind is cleared", R, "            change[MARK] = None\n", "            pass\n",
     T + "ServiceStepsTest.test_a_mark_left_whose_step_is_no_longer_due_is_cleared"),
    ("other fields ride the step out of In stock", R, '    lead = ("workflow_state", "closed_why") if state == IN_STOCK else tuple(change)',
     '    lead = ("workflow_state", "closed_why")', T + "ServiceStepsTest.test_a_new_person_to_tell_goes_first_into_in_stock_and_with_the_step_out_of_it"),
    ("a site on 0.1.0 is read without the mark", S, "                if e.code != 417:", "                if True:",
     T + "ServiceStepsTest.test_a_site_still_on_the_listed_version_is_moved_in_one_write"),
    ("the first new line is made alone", S, "        for made in self.first_alone([make(b) for b in bodies]):",
     "        for made in self.together([make(b) for b in bodies], WRITERS) if bodies else []:",
     T + "ServiceStepsTest.test_the_first_new_line_is_made_alone"),
    ("Came in needs the service's mark", "manifest.json", '"condition": "doc.checked_move == \\"Came in\\" and',
     '"condition": "True or doc.checked_move == \\"Came in\\" and', T + "ServiceStepsTest.test_no_person_takes_a_service_step"),
]

def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s73-canary-")
    try:
        kit = os.path.dirname(os.path.dirname(ROOT))
        dest = os.path.join(tmp, "r", "samples", os.path.basename(ROOT))
        shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns("__pycache__", ".env.local", "screenshots"))
        for sub in ("tools/manifest", "tools/app_template", "tools/contracts", "contracts"):
            shutil.copytree(os.path.join(kit, sub), os.path.join(tmp, "r", sub), ignore=shutil.ignore_patterns("__pycache__"))
        near = os.path.join("samples", "s35_call_centre_orders", "service")       # the tills' reads are compared with S35's
        shutil.copytree(os.path.join(kit, near), os.path.join(tmp, "r", near), ignore=shutil.ignore_patterns("__pycache__"))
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
