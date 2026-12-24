#!/usr/bin/env python3
"""S87's canaries: each check that guards what is listed, what takes a line away and what never does must go RED when that
check is removed. For each mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs the one
test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and a
Python mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is
S75's: a defect here is a defect there.

    python3 samples/s87_missing_prices/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, J = "service/app.py", "msp.py", "manifest.json"
N, G, E, F, X = ("test_service." + c for c in ("NightTest.", "LineGoesTest.", "StopsEarlyTest.", "FullListTest.", "ManyRetailersTest."))
RU, M = "test_rules.RulesTest.", "test_manifest.ManifestTest."

CANARIES = [
    ("a customer's row is no price for everyone", R, 'NO_PARTY = [["customer", "is", "not set"], ', "NO_PARTY = [", N + "test_each_way_a_price_can_be_missing_and_each_that_is_none"),
    ("a lot's row is no price for every lot", R, 'GENERAL = NO_PARTY + [["batch_no", "is", "not set"]]', "GENERAL = NO_PARTY + []", N + "test_each_way_a_price_can_be_missing_and_each_that_is_none"),
    ("a row for a pack does not ring one", R, 'num(row.get("packing_unit")) in (0, 1) and', "True and", RU + "test_a_row_one_unit_can_ring"),
    ("a row for another unit does not ring one", R, '"", item.get("stock_uom") or "", item.get("sales_uom") or "")', '"", "Case", item.get("stock_uom") or "", item.get("sales_uom") or "")', RU + "test_a_row_one_unit_can_ring"),
    ("a pack beside the unit's price is asked about", R, "and not any(num(r.get(\"packing_unit\")) > 1 for r in mine))", ")", N + "test_each_way_a_price_can_be_missing_and_each_that_is_none"),
    ("a price of 0 is free", R, 'return not num(answer) and item["name"] not in free', "return not num(answer)", N + "test_a_free_item_beside_a_row_by_the_pack_is_free"),
    ("an item the till left out is not judged", R, "    if answer is None:\n        return None", "    if answer is None:\n        return True", N + "test_an_item_the_till_leaves_out_is_not_judged"),
    ("the rows decide where the till spoke of another list", R, "    if not here:", "    if False:", N + "test_a_walk_in_customer_on_another_list_hides_no_gap"),
    ("which list the till spoke of", S, 'here = got.get("price_list") == price_list', "here = True", N + "test_a_walk_in_customer_on_another_list_hides_no_gap"),
    ("a price that ended", S, 'ends = [["valid_upto", ">=", today], ["valid_upto", "is", "not set"]]', 'ends = [["valid_upto", "is", "not set"], ["valid_upto", "is", "set"]]', N + "test_an_ended_price_is_asked_about"),
    ("a blank last day is no limit", S, 'ends = [["valid_upto", ">=", today], ["valid_upto", "is", "not set"]]', 'ends = [["valid_upto", ">=", today]]', G + "test_an_item_priced_with_no_last_day_is_not_asked_about"),
    ("an item with no end of life is for sale", S, 'ends = [["end_of_life", ">=", today], ["end_of_life", "is", "not set"]]', 'ends = [["end_of_life", ">=", today]]', N + "test_what_is_not_for_sale_or_priced_at_the_till_is_left_alone"),
    ("a gift card", R, '["custom_is_gift_card", "=", 0], ', "", N + "test_what_is_not_for_sale_or_priced_at_the_till_is_left_alone"),
    ("an item priced at the till", R, '["custom_change_price", "=", 0], ', "", N + "test_what_is_not_for_sale_or_priced_at_the_till_is_left_alone"),
    ("a choice of another item", R, ', ["custom_mpos_option_only", "=", 0]', "", N + "test_what_is_not_for_sale_or_priced_at_the_till_is_left_alone"),
    ("an item not sold", R, '["is_sales_item", "=", 1], ', "", N + "test_what_is_not_for_sale_or_priced_at_the_till_is_left_alone"),
    ("a dish is always asked about", R, 'if num(i.get("is_stock_item")) else True)', "if True else True)", N + "test_a_dish_is_listed_on_every_list_whose_tills_sell_its_group"),
    ("a dish only where its group is sold", R, "            and in_range(i, stores) and not sure(i, rows)]", "            and not sure(i, rows)]", N + "test_a_dish_is_listed_on_every_list_whose_tills_sell_its_group"),
    ("the groups under a till's group", R, "named[p[\"name\"]] | {g for g, (lft, rgt) in place.items() if any(a <= lft and rgt <= b for a, b in tops)}", 'named[p["name"]]', RU + "test_a_till_sells_its_groups_and_those_under_them_and_one_that_names_none_sells_all"),
    ("goods on order", S, '["projected_qty", "!=", 0], ', "", N + "test_stock_held_ordered_owed_or_moved_lately_asks_and_the_long_gone_does_not"),
    ("goods that came and went", S, ', ["modified", ">=", since]]', "]", N + "test_stock_held_ordered_owed_or_moved_lately_asks_and_the_long_gone_does_not"),
    ("goods sold before they are booked in", S, '[["actual_qty", "!=", 0], ', '[["actual_qty", ">", 0], ', N + "test_stock_owed_with_nothing_on_order_is_asked_about"),
    ("the long gone are not dragged in", S, "at, any_of,", "at, None,", N + "test_stock_held_ordered_owed_or_moved_lately_asks_and_the_long_gone_does_not"),
    ("a store counts only if its till sells the item", S, 'return code in items and (sells is None or items[code].get("item_group") in sells)', "return code in items", N + "test_a_store_counts_only_if_its_till_sells_the_item"),
    ("a disabled till", S, '[["disabled", "=", 0]]),', "[]),", N + "test_a_disabled_till_checks_nothing"),
    ("the default list only with the fallback", S, 'if msp.num(selling.get("fallback_to_default_price_list")) else ""', 'if True else ""', N + "test_the_default_list_is_not_read_without_the_fallback"),
    ("the default list with the fallback", S, "sorted({price_list, fallback} - {\"\"})", "[price_list]", N + "test_the_default_list_counts_only_where_the_till_falls_back_to_it"),
    ("pages after the first", S, "            if len(page) < PAGE:", "            if True:", N + "test_long_reads_come_a_page_at_a_time"),
    ("the listed are always asked", R, "    first = [c for c in sorted(listed) if c in items and in_range(items[c], stores)]", "    first = []", G + "test_a_line_priced_since_goes_the_next_night"),
    ("stock that went takes no line away", S, "        gone = {c for c in lines if c not in items or not msp.in_range(items[c], stores)}\n        self.write", "        gone = {c for c in lines if c not in held}\n        self.write",
     G + "test_stock_that_sold_out_keeps_its_line"),
    ("a line put right goes", S, "if c in gone or said.get(c) is False]", "if c in gone]", G + "test_within_the_hour_each_thing_that_puts_it_right"),
    ("an item no longer for sale goes", S, "if c in gone or said.get(c) is False]", "if said.get(c) is False]", G + "test_within_the_hour_each_thing_that_puts_it_right"),
    ("why follows the price", S, 'any(was.get(k) != v if k == "why"', 'any(False if k == "why"', G + "test_why_follows_within_the_hour"),
    ("nothing saved that did not change", S, "                if any(was.get(k)", "                if True or any(was.get(k)", G + "test_nothing_is_saved_that_did_not_change"),
    ("the hour adds nothing", S, "[:room] if figures else []", "[:room]", G + "test_the_hours_look_adds_nothing_of_a_list_that_answers_more"),
    ("a list no till uses, by night", S, "        for gone in set(lines) - set(lists):", "        for gone in ():", G + "test_a_list_no_till_uses_any_more_loses_its_lines"),
    ("a list no till uses, by day", S, '                self.drop(door, [r["name"] for r in mine.values()])\n                continue', "                continue", G + "test_a_list_no_till_uses_any_more_loses_its_lines"),
    ("a failed list says so", S, '"note": msp.NOT_CHECKED, "more": False}', '"note": "", "more": False}', E + "test_a_read_the_site_refuses_closes_nothing_and_the_record_says_so"),
    ("the time that ran out", S, '            if self.clock() > deadline:\n                raise TenantError("the time ran out")\n            got', "            got", E + "test_a_list_half_asked_writes_nothing"),
    ("a list not reached goes first", R, "key=lambda x: (x not in late, x)", "key=lambda x: x", RU + "test_a_list_not_reached_goes_first"),
    ("so many lines on a list", S, "        room = max(0, msp.LINES_MAX - len(stay))", "        room = 999", F + "test_a_list_holds_so_many_and_says_that_more_follow"),
    ("lines not judged take room too", S, "said.get(c, True)]", "said.get(c)]", F + "test_a_full_list_of_items_the_till_left_out_takes_no_new_one"),
    ("exactly full is not more", S, "            if held > msp.LINES_MAX:", "            if held >= msp.LINES_MAX:", F + "test_exactly_full_is_not_more"),
    ("one refused line stops no list", S, "if e.code not in (404, 409, 417):", "if True:", E + "test_an_item_deleted_meanwhile_stops_nothing"),
    ("the night once a day", R, " and str(last or \"\")[:10] != now.date().isoformat()", "", RU + "test_the_night_starts_once_between_two_and_six"),
    ("an equal share of the run", S, "/ (len(sites) - i)", "/ 1", X + "test_each_retailer_gets_an_equal_share_of_the_run_and_one_that_fails_stops_no_other"),
    ("one retailer's failure stops no other", S, "            except TenantError as e:\n                out[site]", "            except ZeroDivisionError as e:\n                out[site]", X + "test_each_retailer_gets_an_equal_share_of_the_run_and_one_that_fails_stops_no_other"),
    ("a line a person deleted first", S, "            if e.code != 404:", "            if True:", "test_service.DoorTest.test_a_line_a_person_deleted_first_is_gone_all_the_same"),
    ("the time kept for the record comes off the run once", S, "deadline = self.clock() + (end - self.clock()) / (len(sites) - i)", "deadline = self.clock() + (end - self.clock()) / (len(sites) - i) - KEEP_S", X + "test_twelve_retailers_are_all_checked_and_all_looked_at"),
    ("today's check is remembered", S, "msp.night_due(now, last[0].get(\"checked_on\") if last else \"\")", "msp.night_due(now, \"\")", N + "test_an_item_with_no_price_is_listed_once_with_its_stores_and_stock"),
    ("the last check's rows give the order", S, "msp.in_turn(lists, before)", "sorted(lists)", E + "test_a_list_whose_turn_did_not_come_keeps_its_lines_and_goes_first_the_next_night"),
    ("one list's failure in the hour", S, "            except TenantError as e:                       # the other", "            except ZeroDivisionError as e:                       # the other", E + "test_one_list_that_fails_in_the_hour_stops_no_other"),
    ("new lines are counted from the site", S, "len(set(after.get(n, {})) - set(lines.get(n, {})))", "0", E + "test_lines_added_before_a_failure_are_counted_as_new"),
    ("the night drops what is off sale", S, "if c not in items or not msp.in_range(items[c], stores)}\n        self.write", "if False}\n        self.write", N + "test_the_night_takes_away_what_is_no_longer_for_sale"),
    ("an empty record somebody made", S, '            if r.get("price_list") and r.get("item_code"):', "            if True:", G + "test_an_empty_record_somebody_made_stops_nothing"),
    ("a mail only for new ones", J, '"doc.new_lines > 0"', '"doc.missing > 0"', M + "test_one_mail_only_when_something_new_is_missing"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s82-canary-")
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
