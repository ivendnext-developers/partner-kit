#!/usr/bin/env python3
"""S36's canaries: each test that guards a rule, a secret or a read of the shop must go RED when that rule is broken.
For each mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs the one test named on
the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and the mutant
must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S23's
(``samples/s23_till_guard/tests/canaries.py``), copied: a defect there is a defect here.

    python3 samples/s36_duty_free/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R, C, S, M = "test_rules.", "test_counted.", "test_service.", "test_manifest.ManifestTest."

CANARIES = [
    ("no pass is refused", "service/app.py", "        if not pass_text:\n", "        if False:\n",
     S + "OneShop.test_no_pass_is_refused_without_reading_the_shop"),
    ("the pass's problem refuses", "service/app.py", "        if problem:\n", "        if False:\n",
     S + "OneShop.test_a_pass_from_elsewhere_or_another_day_is_refused"),
    ("a pass needs format M", "dutyfree.py", 'or t[0] != "M" or', "or", R + "Pass.test_what_is_not_a_boarding_pass_reads_nothing"),
    ("each leg steps past its variable part", "dutyfree.py", "        pos += LEG + n\n", "        pos += LEG\n",
     R + "Pass.test_every_leg_is_read_past_each_legs_variable_part"),
    ("the day is 1 to 366", "dutyfree.py", "and 1 <= int(day) <= 366", "", R + "Pass.test_what_is_not_a_boarding_pass_reads_nothing"),
    ("the airport is checked", "dutyfree.py", "here = [x for x in found if not airports or x[side] in airports]",
     "here = found", R + "Judge.test_a_flight_from_another_airport_is_refused_naming_both"),
    ("an arrivals shop reads where the flight arrives", "dutyfree.py", 'side, airports = ("to" if settings["arriving"] else "from")',
     'side, airports = ("from")', R + "Judge.test_an_arrivals_shop_takes_a_flight_arriving_here_dated_today_or_the_two_days_before"),
    ("an arrivals shop takes a pass dated two days before", "dutyfree.py", 'steps = (0, -1, -2) if settings["arriving"]',
     'steps = (0, -1) if settings["arriving"]', R + "Judge.test_an_arrivals_shop_takes_a_flight_arriving_here_dated_today_or_the_two_days_before"),
    ("an arrivals shop has its own words for another day", "dutyfree.py",
     'return OTHER_DAY_ARRIVING if settings["arriving"] else OTHER_DAY', "return OTHER_DAY",
     R + "Judge.test_an_arrivals_shop_takes_a_flight_arriving_here_dated_today_or_the_two_days_before"),
    ("a mistyped airport is kept, never read as any", "dutyfree.py", '"airports": sorted({c.upper() for c in codes}),',
     '"airports": sorted({c.upper() for c in codes if len(c) == 3}),',
     R + "Settings.test_a_mistyped_airport_is_kept_so_it_refuses_by_name_never_reads_as_any"),
    ("the day is checked", "dutyfree.py", '    if any(x["day"] in days for x in here):\n', '    if True:\n',
     R + "Judge.test_another_days_flight_is_refused"),
    ("a departures shop also takes tomorrow's flight", "dutyfree.py", 'else (0, 1)', "else (0,)",
     R + "Judge.test_a_flight_from_the_shops_airport_today_or_tomorrow_passes"),
    ("the day crosses the new year", "dutyfree.py", "(today + datetime.timedelta(days=n)).timetuple().tm_yday",
     "((today + datetime.timedelta(days=n)) - datetime.date(2026, 1, 1)).days + 1",
     R + "Judge.test_the_day_crosses_the_new_year"),
    ("the airport's own day", "dutyfree.py", "(t + datetime.timedelta(hours=hours)).date()", "t.date()",
     R + "Pass.test_today_is_the_airports_own_day"),
    ("a group's allowance covers the groups below it", "dutyfree.py", "lft <= g[0] and g[1] <= rgt", "lft == g[0]",
     R + "Allowance.test_a_groups_allowance_covers_the_groups_below_it"),
    ("past the allowance is refused", "dutyfree.py", "if total > allowance + 1e-9:", "if False:",
     R + "Allowance.test_at_the_allowance_passes_and_past_it_is_refused_in_its_own_unit"),
    ("at the allowance is allowed", "dutyfree.py", "if total > allowance + 1e-9:", "if total >= allowance:",
     R + "Allowance.test_at_the_allowance_passes_and_past_it_is_refused_in_its_own_unit"),
    ("only the touched groups are judged", "dutyfree.py", "for g in sorted(set(touched)):", "for g in sorted(totals):",
     R + "Allowance.test_only_the_groups_this_sale_touches_are_judged"),
    ("sentences are plain", "dutyfree.py", '.replace("<", "").replace(">", "")', "",
     R + "Context.test_every_sentence_is_plain_and_at_most_140"),
    ("the shape is checked first", "dutyfree.py", 'and isinstance(x.get("uom"), str) and _number(x.get("qty_milli")) for x in rows)',
     'for x in rows)', R + "Context.test_a_bad_shape_is_refused_before_any_decision"),
    ("a refund reads nothing", "service/app.py", "        if not dutyfree.sells(ctx):\n", "        if False:\n",
     S + "OneShop.test_a_refund_is_allowed_without_reading_anything"),
    ("each item counts its measure", "service/app.py", "or 1.0       # blank or 0", "and 1.0      # blank or 0",
     S + "OneShop.test_past_the_allowance_is_refused_counting_each_items_measure"),
    ("a line in another unit counts its stock units", "service/app.py", "                factor = holds.get(", "                factor = 1 or holds.get(",
     S + "OneShop.test_a_line_in_another_unit_counts_its_stock_units"),
    ("a unit that is not the item's is unreadable", "service/app.py", "                if not factor:\n", "                if False:\n",
     S + "OneShop.test_the_units_of_every_such_item_are_read_once_and_a_unit_that_is_not_the_items_is_a_503"),
    ("only the two unit columns are read", "service/app.py", '["name", "uoms.uom as unit", "uoms.conversion_factor as holds"]',
     '["*", "uoms.uom as unit", "uoms.conversion_factor as holds"]', S + "ShopApi.test_reads_the_named_items_units_and_nothing_else_of_an_item"),
    ("earlier sales count", "service/app.py", "return [rows + [(r[", "return [rows + [] and [(r[",
     S + "OneShop.test_the_passengers_earlier_sales_on_the_same_pass_count"),
    ("earlier sales are read only when the shop says so", "service/app.py", ' if settings["earlier"] else None', "",
     S + "OneShop.test_earlier_sales_are_not_read_when_the_shop_says_so"),
    ("an item the shop does not return is unreadable", "service/app.py", "            if set(codes) - set(items):\n", "            if False:\n",
     S + "OneShop.test_an_item_on_the_sale_the_shop_does_not_return_is_a_503"),
    ("the signature is checked", "service/app.py", "if not secrets or all(dutyfree.verify(ts, sig, raw, s) for s in secrets):",
     "if not secrets:", S + "OneShop.test_the_check_takes_only_its_own_secret"),
    ("an old timestamp is refused", "dutyfree.py", "abs((now or time.time()) - int(ts)) > SKEW_S", "False",
     S + "OneShop.test_an_old_timestamp_is_refused"),
    ("the settings are kept per shop", "service/app.py", 'return site or "", secrets, shop', 'return "-", secrets, shop',
     S + "ManyShops.test_the_settings_are_kept_per_shop"),
    ("a new key reads the settings again", "service/app.py", 'if hit and hit[1] == shop["key"] and now - hit[0] < KEPT_TTL:',
     "if hit and now - hit[0] < KEPT_TTL:", S + "ManyShops.test_a_new_key_reads_the_settings_again"),
    ("the settings are kept a minute", "service/app.py", 'if hit and hit[1] == shop["key"] and now - hit[0] < KEPT_TTL:',
     "if False:", S + "OneShop.test_the_settings_and_groups_are_read_with_the_apps_key_and_kept_a_minute"),
    ("a refused key is never a verdict of ours", "service/app.py",
     'return 403, {"error": NOT_CONNECTED}', 'return 200, {"verdict": "refuse", "reason": NOT_CONNECTED}',
     S + "OneShop.test_a_refused_key_is_down_never_a_verdict"),
    ("nor an allow", "service/app.py", 'return 403, {"error": NOT_CONNECTED}', 'return 200, {"verdict": "allow"}',
     S + "OneShop.test_the_sales_read_alone_refused_is_down_for_a_limited_sale_only"),
    ("no key yet is told apart from an outage", "service/app.py", 'raise KeyRefused("the shop has not', 'raise ShopUnreadable("the shop has not',
     S + "ManyShops.test_a_shop_without_its_integration_key_is_down_never_a_verdict"),
    ("a test call says when no sale could be judged", "service/app.py", "        if not test:\n", "        if test:\n            return testcall.answer(KEY)\n        if not test:\n",
     S + "OneShop.test_a_refused_key_is_down_never_a_verdict"),
    ("a test call reads the sales too", "service/app.py", '        self.api.earlier(shop["url"], shop["key"], f"{self.prefix} {dutyfree.PASS}", "-")\n', "",
     S + "OneShop.test_the_sales_read_alone_refused_is_down_for_a_limited_sale_only"),
    ("401 and 403 are a refused key", "service/app.py", "raise (KeyRefused if e.code in (401, 403) else ShopUnreadable)",
     "raise ShopUnreadable", S + "ShopApi.test_a_refusal_is_key_refused_and_an_error_is_unreadable"),
    ("a cut answer is unreadable", "service/app.py", "except (OSError, http.client.HTTPException, ValueError) as e:",
     "except (OSError, ValueError) as e:", S + "ShopApi.test_a_cut_answer_is_unreadable"),
    ("the pass is matched as written", "dutyfree.py", 'if c in "%_\\\\" else c', "if False else c", C + "SamePassenger.test_the_pass_is_matched_as_written"),
    ("another seat is the same passenger", "dutyfree.py", "{'_' * 5}", "{exact(text[47:52])}", C + "SamePassenger.test_a_pass_printed_again_is_the_same_passenger"),
    ("the flight and its day are the passenger's", "dutyfree.py", "{exact(text[23:47])}", "{'_' * 24}",
     C + "SamePassenger.test_another_passenger_flight_day_or_booking_is_not"),
    ("two passengers of one name are told apart", "dutyfree.py", "{exact(text[52:57])}", "",
     C + "SamePassenger.test_two_passengers_of_one_name_on_one_booking_are_told_apart_by_the_check_in_number"),
    ("an order partly handed over is not the one that changes", "dutyfree.py", "if n not in begun and n not in replaced]", "if n not in replaced]", C + "BeforeAChange.test_an_order_partly_handed_over_counts"),
    ("a hand-over of a replaced order counts", "dutyfree.py", " and source not in replaced)", ")", C + "Counted.test_a_hand_over_counts_when_its_order_was_replaced"),
    ("a hand-over is not a second sale", "dutyfree.py", 'return not (mode == "Delivery" and', "return not (False and", C + "Counted.test_a_hand_over_is_not_a_second_sale"),
    ("a hand-over with no order here counts", "dutyfree.py", "source in heads and source not in replaced)", "True)",
     C + "Counted.test_a_hand_over_counts_when_its_order_is_not_on_the_pass"),
    ("a changed order counts as it stands", "dutyfree.py", 'h["name"] in replaced or', "", C + "Counted.test_a_changed_order_counts_as_it_stands"),
    ("a line canceled before a change is not taken off twice", "dutyfree.py", ' or h.get("return_against") in replaced:', ":",
     C + "Counted.test_a_line_canceled_before_a_change_is_not_taken_off_twice"),
    ("a quotation sells nothing", "dutyfree.py", 'mode == "Quotation" or ', "", C + "Counted.test_a_quotation_sells_nothing_and_the_order_made_from_it_counts"),
    ("only an order replaces another", "dutyfree.py", 'if h.get("transaction_mode") == "Order" and not', "if not", C + "Counted.test_a_sale_is_never_replaced"),
    ("the order as it was is left out before a change", "dutyfree.py", "for n in asked if n in heads]", "for n in asked if False]", C + "BeforeAChange.test_the_order_as_it_was_is_left_out"),
    ("an order that is not on the pass opens no room", "dutyfree.py", "return left_out if left_out and len(left_out) == len(asked) else [*left_out, kept]", "return left_out or [kept]",
     C + "BeforeAChange.test_an_open_order_that_is_not_on_the_pass_opens_no_room"),
    ("each order that can change is tried", "service/app.py", 'reason = next(filter(None, (dutyfree.over_allowance(rows, groups, touched) for rows in sums)), "")',
     "reason = dutyfree.over_allowance(sums[-1], groups, touched) if sums else ''", S + "OneShop.test_with_two_orders_that_can_change_the_change_must_fit_beside_either"),
    ("only the till's own reference for a change is one", "service/app.py", ".startswith(dutyfree.CHANGE)", ".startswith('')",
     S + "OneShop.test_a_change_is_judged_without_the_order_as_it_was"),
    ("the order the till names is left out", "dutyfree.py", "replaced = {changes, *(", "replaced = {*(", C + "TheOrderNamed.test_the_named_order_alone_is_left_out"),
    ("nothing is guessed when the till names the order", "service/app.py", "if earlier_f and not changes and", "if earlier_f and",
     S + "OneShop.test_the_named_order_is_left_out_with_no_read_of_the_open_orders"),
    ("an exchange's lines come off the count", "service/app.py", "mine += limited(dutyfree.coming_back(ctx, earlier))", "pass",
     S + "OneShop.test_a_fair_swap_at_the_allowance_is_allowed_and_one_too_many_is_not"),
    ("only from a sale the count holds", "dutyfree.py", 'if swap and swap["invoice"] in {r["name"] for r in rows} else []', "if swap else []",
     S + "OneShop.test_a_bottle_from_an_earlier_trip_gives_this_trip_nothing"),
    ("a till's own settings record", "dutyfree.py", "named.get(pos_profile.strip().casefold()) or", "", S + "OneShop.test_a_till_with_a_record_of_its_own_is_judged_by_it"),
    ("the pass is never in the address", "service/app.py", 'self._get(url, key, "/api/resource/POS%20Invoice", body={\n            "fields": json.dumps([*HEAD',
     'self._get(url, key, "/api/resource/POS%20Invoice", {\n            "fields": json.dumps([*HEAD', S + "ShopApi.test_reads_the_lines_on_the_passengers_pass_and_the_pass_is_never_in_the_address"),
    ("no customer and no payment is asked for", "service/app.py", '"return_against")\n', '"return_against", "customer")\n',
     S + "ShopApi.test_asks_for_no_customer_no_payment_and_no_sale_detail"),
    ("a body lost on the way is unreadable", "service/app.py", "isinstance(r, dict) and field in r for r in rows", "True for r in rows",
     S + "ShopApi.test_an_answer_that_is_not_the_lines_asked_for_is_unreadable"),
    ("every item group is read, not one page", "service/app.py", 'f"{p}_unit"]), "limit_page_length": 0}), list)',
     'f"{p}_unit"]), "limit_page_length": 20}), list)', S + "ShopApi.test_reads_every_item_group_with_the_apps_two_fields"),
    ("a redirect is not followed", "service/app.py", "urllib.request.build_opener(_NoRedirect)", "urllib.request.build_opener()",
     S + "ShopApi.test_a_redirect_is_not_followed"),
    ("the function checks the signature too", "service/app.py", "    code, out = svc.handle(method, path, headers, raw)\n",
     "    code, out = (200, {'verdict': 'allow'}) if path != '/health' else svc.handle(method, path, headers, raw)\n",
     S + "AsAFunction.test_health_a_signed_check_either_body_form_and_a_refusal"),
    ("the integration role carries the prefix", "manifest.json", '"role": "PP DFA Integration", "read": 1', '"role": "PP Integration", "read": 1',
     M + "test_the_integration_role_only_reads_the_settings"),
    ("the check lets the sale go on when down", "manifest.json", '"down_answer": "allow_and_flag"', '"down_answer": "refuse"',
     M + "test_one_check_switched_off_that_lets_the_sale_go_on_when_down"),
    # the test call (X-iVendNext-Test: 1, tools/app_template/service/testcall.py): checked as a real call, never the handler
    ("a test call never reaches the handler", "service/app.py", "test = testcall.is_test(headers)", "test = False",
     "test_service.TestCall.test_a_signed_test_call_is_answered_ok_without_the_handler"),
    ("a test call is answered only where its route matches", "service/app.py",
     '        if path != ROUTE:\n            return 404, {"error": "not found"}\n',
     '        if testcall.is_test(headers):\n            return testcall.answer("x")\n        if path != ROUTE:\n            return 404, {"error": "not found"}\n',
     "test_service.TestCall.test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s36-canary-")
    try:
        kit = os.path.dirname(os.path.dirname(ROOT))
        dest = os.path.join(tmp, "r", "samples", os.path.basename(ROOT))
        shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns("__pycache__", ".env.local"))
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
