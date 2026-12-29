#!/usr/bin/env python3
"""S100's canaries: each rule that keeps a plan with its unit has a test that must go RED when the rule is taken out. For each mutation this copies the sample (and the kit
folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly
once, and a Python mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test).
The runner is S95's: a defect here is a defect there.

    python3 samples/s100_extended_warranties/tests/canaries.py      # exit 0 only when every canary is RED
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
A, S, MF = "exw.py", "service/app.py", "manifest.json"
P, R, X, C = "test_plans.SaleTest.", "test_plans.ReturnTest.", "test_plans.ExchangeTest.", "test_plans.ChosenTest."
W, N, M, D = "test_service.PassTest.", "test_many_retailers.ManyRetailersTest.", "test_manifest.ManifestTest.", "test_door.DoorTest."

CANARIES = [
    ("a refused write stops the pass", S, " or e.code in (401, 403):", ":", W + "test_a_right_to_write_that_was_away_passes_no_plan_over"),
    ("the first look's place comes first", S, "        mark = self.begin()                     # first", "        mark = None  # first", W + "test_a_first_look_refused_keeps_its_place"),
    ("a plan's months that did not come are a right lost, never no plan", S, "if gone := asked.left_out(got, fields):", "if gone := []:", W + "test_a_right_that_was_away_passes_no_plan_over"),
    # which unit
    ("the unit's own line", A, 'if r["name"] == line.get(LINK)), None)', 'if r["serial_no"]), None)', P + "test_two_laptops_and_one_plan"),
    ("a number that is not there", A, 'return None if book.item(line["item_code"]).get("has_serial_no") else', "return", P + "test_a_unit_never_guessed"),
    ("two numbers on one line", A, "if len(had) == count(line) == 1 else None", "", P + "test_a_unit_never_guessed"),
    ("as many units as plans", A, "if unit is not None and len(unit) != count(line):", "if False:", P + "test_a_unit_never_guessed"),
    ("an order", A, ' or sale.get("transaction_mode") in NOT_YET', "", P + "test_an_order_gives_its_plan_at_the_hand_over"),
    ("before the install", S, '["creation", ">=", first], ', "", P + "test_nothing_from_before_the_install_even_when_it_is_saved_again"),
    # until when
    ("words in the days stop nobody else", A, "    except (ValueError, OverflowError):\n        return None", "    except ZeroDivisionError:\n        return None", P + "test_words_in_the_makers_days_hold_up_that_plan_alone"),
    ("words are never counted as none", A, "    except (ValueError, OverflowError):\n        return None", "    except (ValueError, OverflowError):\n        return 0", P + "test_words_in_the_makers_days_hold_up_that_plan_alone"),
    ("a date typed for the days", A, "return days if days <= LONGEST else None", "return days", P + "test_the_makers_days_as_a_person_types_them"),
    ("a number's own date", A, 'return day(held) if held else "" if days is None else None', 'return "" if days is None else day(held) if held else None', P + "test_a_number_with_a_date_of_its_own_needs_no_days"),
    ("the days are looked at again", S, '        out |= {r["sale"] for r in late if r["waits_for"].removeprefix(exw.DAYS) not in still or self.updated and r["status"] == exw.UNKNOWN}\n', "", P + "test_words_in_the_makers_days_hold_up_that_plan_alone"),
    ("the unit it was sold with dates it", A, "first = first or picked", "first = picked or first", P + "test_a_plan_is_dated_from_the_unit_it_was_sold_with_however_long_it_waits"),
    ("the unit a person named dates it, not the one it was exchanged for", A, "            return left\n        if before == pick", "            return at\n        if before == pick", P + "test_a_plan_is_dated_from_the_unit_it_was_sold_with_however_long_it_waits"),
    ("a unit back while it waits is no unit unknown", A, "WHICH_NEW)\n            return left", "WHICH_NEW)\n            return None", P + "test_a_plan_is_dated_from_the_unit_it_was_sold_with_however_long_it_waits"),
    ("the status that site had not", S, " or self.updated and r[\"status\"] == exw.UNKNOWN}", "}", P + "test_a_site_on_the_version_before"),
    ("a plan that waits is not settled for nothing", S, ' if r["waits_for"].removeprefix(exw.DAYS) not in still or self.updated and r["status"] == exw.UNKNOWN}', "}", W + "test_plans_that_wait_for_the_days_cost_little"),
    ("a site on the version before", S, 'want["status"] == exw.UNDATED and not self.updated:', "False:", P + "test_a_site_on_the_version_before"),
    ("the sale's number on the records made before", S, "        self.fill()\n", "        self.updated = True\n", P + "test_a_site_on_the_version_before"),
    ("the sale's number on a new record", S, "            body[NUMBER] = want[\"sale\"]\n", "            pass\n", P + "test_a_site_on_the_version_before"),
    ("an answer corrected while the days wait", S, "[*exw.WAITING, exw.UNDATED]]]) +", "list(exw.WAITING)]]) +", P + "test_a_person_names_the_unit_and_its_days_are_words"),
    ("the counter's box asks for no right", MF, '"fieldname": "sale_no",\n     "fieldtype": "Data"', '"fieldname": "sale_no",\n     "fieldtype": "Small Text"', M + "test_the_counter_looks_by_a_sales_number_with_no_right_on_till_sales"),
    ("never before the day it was sold", A, "start = max(start, end + datetime.timedelta(days=1)) if end else start", "start = end + datetime.timedelta(days=1) if end else start", P + "test_the_makers_warranty"),
    ("the day after", A, "end + datetime.timedelta(days=1)) if end", "end) if end", P + "test_each_plan_covers_the_unit_it_was_sold_with"),
    ("the item's own days", A, "    if days and sold:", "    if False:", P + "test_each_plan_covers_the_unit_it_was_sold_with"),
    ("the months it was sold with", A, 'int(rec.get("months") or term.get("months") or 0)', 'int(term.get("months") or rec.get("months") or 0)', P + "test_a_plans_months_changed_later_leave_what_was_sold"),
    ("a plan item with no months any more", A, ' | {r["plan"] for r in had.values()}', "", P + "test_a_plans_months_changed_later_leave_what_was_sold"),
    ("the short month", A, "min(start.day, calendar.monthrange(year, month)[1])", "min(start.day, 28)", P + "test_the_last_day_of_a_short_month"),
    ("the last day", S, '["covered_until", "<", self.today]', '["covered_until", "<=", self.today]', P + "test_the_last_day_goes_by"),
    # returns and cancels
    ("a unit back", A, "        if note is None:\n            return at, moved, None", "        if True:\n            return at, moved, None", R + "test_the_unit_alone_then_its_plan"),
    ("a plan back", A, "    elif plan_back:", "    elif False:", R + "test_the_plan_alone"),
    ("which television", A, "gone >= at[\"of\"] - at[\"place\"]", "gone > 0", P + "test_a_unit_with_no_serial_numbers_is_covered_by_its_sale"),
    ("the last plans of a line", A, "live[max(0, len(live) - n):]", "live[:n]", P + "test_a_unit_with_no_serial_numbers_is_covered_by_its_sale"),
    ("a canceled sale", A, "new.update(status=CANCELED", "new.update(status=COVERED", R + "test_a_canceled_sale"),
    ("canceled returns are looked for", S, '[["is_return", "=", 1], ["docstatus", ">", 0]]', '[["is_return", "=", 1], ["docstatus", "=", 1]]', R + "test_a_canceled_return_leaves_the_plan_as_it_was"),
    # exchanges
    ("the word before the key", A, '.removeprefix(TODAY)', "", X + "test_the_plan_goes_to_the_new_unit_with_the_same_last_day"),
    ("dates once given", A, "known = held if held and not corrected else dates(", "known = dates(", P + "test_the_makers_days_changed_later_leave_what_was_sold"),
    ("another product", A, 'if (book.item(r["item_code"]).get("variant_of") or r["item_code"]) == family]', "if numbers(r.get('serial_no'))]", X + "test_another_product_two_units_or_a_plan_of_its_own_wait_for_a_person"),
    ("one new unit", A, "if len(alike) == 1 else None", "if alike else None", X + "test_another_product_two_units_or_a_plan_of_its_own_wait_for_a_person"),
    ("a plan of its own", A, ' or any(r.get(LINK) == alike[0]["name"] and r["item_code"] in plans for r in new["items"])', "", X + "test_another_product_two_units_or_a_plan_of_its_own_wait_for_a_person"),
    ("the new sale comes later", S, 'keys = {r["waits_for"]: r["sale"] for r in open_ if r["waits_for"] and not r["waits_for"].startswith(exw.DAYS)}', "keys = {}", X + "test_the_new_sale_comes_later"),
    ("the sale the unit left on", S, 'for field in ("sale", "unit_sale"):', 'for field in ("sale",):', X + "test_exchanged_again_and_then_canceled"),
    ("a canceled new sale", S, ', [["is_return", "=", 0], ["docstatus", "=", 2]]]', "]", X + "test_exchanged_again_and_then_canceled"),
    # a person's answer
    ("a unit still in stock", S, ' if held.get("customer") else None)', ")", C + "test_a_number_you_have_not_sold_is_said_once"),
    ("another customer's is said", A, "CHOSEN if theirs else OTHERS", "CHOSEN", C + "test_a_unit_sold_to_nobody_by_name_is_taken_and_said"),
    ("a unit just sold", S, "return on(self._read(", "return on([] and self._read(", C + "test_a_unit_sold_today_whose_stock_is_not_booked_yet"),
    ("a refused number is looked at again", A, 'new.update(pick_seen="", note=NOT_SOLD', "new.update(note=NOT_SOLD", C + "test_a_number_typed_before_its_sale_arrives"),
    ("the maker's warranty once it is known", A, "        by_hand = new[\"status\"] == UNKNOWN\n", "", C + "test_a_wrong_answer_is_corrected"),
    ("no dates before the unit", A, 'if new["status"] == UNKNOWN and new["counts_from"] == MAKERS_END:', "if False:", P + "test_a_plan_that_waits_for_the_makers_date_has_none_and_does_not_expire"),
    ("plans long since sold expire", S, "        self.expire()\n", "", P + "test_the_last_day_goes_by"),
    ("one product on the sale", S, "if len(lines) != 1:", "if not lines:", P + "test_a_product_with_no_serial_number_is_named_by_its_sale"),
    ("since it connected", S, "self.today(), since_connected(record))", "self.today(), 0)", N + "test_the_first_pass_goes_back_to_the_connect"),
    ("a site's empty day", S, '["covered_until", "is", "set"], ', "", P + "test_a_plan_that_waits_for_the_makers_date_has_none_and_does_not_expire"),
    ("a replacement keeps the dates", A, ' and rec.get("status") == COVERED and new["chosen"]', ' and new["chosen"]', C + "test_a_replacement_keeps_the_plans_dates"),
    ("the chosen unit's open exchange", A, "waits_for=still_open(book, unit_back), note=CAME_BACK.format(**spoken(unit_back)) + WHICH_NEW)\n            return left", "note=CAME_BACK.format(**spoken(unit_back)) + WHICH_NEW)\n            return left", C + "test_the_chosen_unit_exchanged_slowly"),
    ("an exchange sent to a till", S, "return next(iter(self._read([exw.REF,", "return None and next(iter(self._read([exw.REF,", X + "test_an_exchange_a_phone_sent_to_a_till"),
    ("a refund with no receipt", A, ' or float(line["qty"]) < 0:', ":", P + "test_a_plan_refunded_with_no_receipt_is_no_new_plan"),
    ("the chosen unit comes back", A, 'at, moved, unit_back = follow(book, at, plans) if at.get("line") else (at, None, None)', "moved = unit_back = None", C + "test_the_chosen_unit_comes_back"),
    ("a wrong answer corrected", S, ' + self.site.rows(exw.RECORD, asks, [["status", "=", exw.COVERED], ["chosen", "is", "set"]])', "", C + "test_a_wrong_answer_is_corrected"),
    # the pass
    ("written where it differs", S, "if not had or plain(want[k]) != plain(had.get(k))}", "}", W + "test_a_second_look_writes_nothing"),
    ("another pass made it", S, 'if name or e.kind not in ("UniqueValidationError", "DuplicateEntryError"):', "if True:", W + "test_two_passes_at_one_moment"),
    ("one refusal holds up no other", S, "            if not e.said_no or e.code in (401, 403):", "            if True:", W + "test_one_record_the_site_refuses_holds_up_no_other"),
    ("no further than what was read", S, "if until is None or str(r[\"modified\"]) <= until", "", W + "test_one_long_list_beside_a_short_one"),
    ("a page of one moment", S, 'if len(rows) == PAGE and str(rows[-1]["modified"]) <= look:', "if False:", W + "test_more_than_a_page_and_a_page_of_one_moment"),
    ("time to finish", S, "while more and self.site.left() > NEEDS_S:", "while more:", W + "test_a_pass_with_no_time_left_goes_on_at_the_next"),
    ("read again at each pass", S, "OVERLAP = datetime.timedelta(minutes=10)", "OVERLAP = datetime.timedelta(0)", W + "test_a_sale_booked_out_of_order_is_read"),
    ("back to the install", S, "datetime.timedelta(seconds=self.connected_s)", "datetime.timedelta(0)", W + "test_the_first_look_goes_back_to_the_install"),
    ("read together", S, "TOGETHER = 40", "TOGETHER = 1", W + "test_many_sales_are_read_together"),
    ("side by side", S, "AT_ONCE = 16", "AT_ONCE = 1", N + "test_a_site_that_is_down_holds_up_no_other"),
    ("its last day everywhere", S, "datetime.timedelta(hours=12)", "datetime.timedelta(0)", N + "test_a_plan_is_covered_on_its_last_day_everywhere"),
    # the manifest
    ("the store fence", MF, '"options": "Warehouse",', '"options": "Warehouse", "ignore_user_permissions": 1,', M + "test_the_store_fence_stands"),
    ("one record a plan", MF, '"unique": 1', '"unique": 0', M + "test_one_record_a_plan"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s98-canary-")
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
