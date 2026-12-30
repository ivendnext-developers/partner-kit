#!/usr/bin/env python3
"""S32's canaries: each test that guards a rule, a secret or a read of the shop must go RED when that rule is broken.
For each mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs the one test named on
the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and the mutant
must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S23's
(``samples/s23_till_guard/tests/canaries.py``), copied: a defect there is a defect here.

    python3 samples/s32_coupon_rules/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R, S, M = "test_rules.Rules.", "test_service.", "test_manifest.ManifestTest."

CANARIES = [
    ("the group rule refuses outside its group", "coupons.py", 'if group and (ctx.get("customer_group") or "") != group:',
     "if False:", R + "test_a_group_coupon_is_refused_outside_its_group"),
    ("a group matches exactly", "coupons.py", '(ctx.get("customer_group") or "") != group:',
     'not (ctx.get("customer_group") or "").startswith(group):', R + "test_a_group_matches_exactly_so_a_group_under_it_is_refused"),
    ("a returning customer is refused a first-purchase coupon", "coupons.py", '        if tell("first"):\n', "        if False:\n",
     R + "test_a_first_purchase_coupon_is_refused_for_a_customer_who_has_bought"),
    ("one earlier sale is enough", "service/app.py", "SALES)) > 0\n", "SALES)) > 1\n",
     S + "OneShop.test_a_back_office_sale_counts_as_bought_before"),
    ("a canceled order is no purchase", "coupons.py", 'canceled[of] = canceled.get(of, 0) +', "canceled[of] = 0 *",
     "test_rules.BoughtBefore.test_a_canceled_order_is_none"),
    ("two cancels of an order add up", "coupons.py", "canceled.get(of, 0) +", "0 +",
     "test_rules.BoughtBefore.test_an_order_with_a_line_left_stands"),
    ("an order with a line left stands", "coupons.py", ' or canceled[o["name"]] < float(o.get("total_qty") or 0) - 0.0005)]', ")]",
     "test_rules.BoughtBefore.test_an_order_with_a_line_left_stands"),
    ("tenths add up to a whole cancel", "coupons.py", " - 0.0005)]", ")]",
     "test_rules.BoughtBefore.test_an_order_with_a_line_left_stands"),
    ("the versions before the canceled one are no purchase", "coupons.py", 'if o["name"] not in replaced\n', "if True\n",
     "test_rules.BoughtBefore.test_an_order_changed_and_then_canceled_is_none"),
    ("an order that stands is a purchase", "service/app.py", "\n                    or coupons.bought_before(oldest(ORDERS), []))", ")",
     S + "OneShop.test_a_canceled_first_order_is_no_purchase_and_the_orders_are_read_only_with_no_other_sale"),
    ("the cancels are read with the orders", "service/app.py", 'ORDERS = ("POS Invoice", [["docstatus", "=", 1], ', 'ORDERS = ("POS Invoice", [["docstatus", "=", 1], ["is_return", "=", 0], ',
     S + "OneShop.test_a_canceled_first_order_is_no_purchase_and_the_orders_are_read_only_with_no_other_sale"),
    ("a quotation and a payment are no purchase", "service/app.py", '[ORDER, *NOT_A_PURCHASE]', "[ORDER]",
     S + "OneShop.test_a_new_customer_is_counted_at_the_till_and_in_the_back_office"),
    ("a changed first order keeps its coupon", "service/app.py", "            if order:\n                orders,", "            if False:\n                orders,",
     S + "OneShop.test_a_changed_first_order_keeps_its_coupon_and_the_oldest_sales_are_read_in_place_of_the_count"),
    ("the order named must be the first", "coupons.py", "    return any(placed(o) < placed(of[order]) for o in before)\n", "    return False\n",
     "test_rules.ChangedOrder.test_a_second_order_is_refused"),
    ("each version of the order is followed", "coupons.py", "        for _ in of:\n", "        for _ in ():\n",
     "test_rules.ChangedOrder.test_a_sale_after_the_first_order_was_not_before_it"),
    ("an order this customer does not have leaves nothing out", "coupons.py", "    if order not in of:\n        return bool(before)\n", "    if order not in of:\n        return False\n",
     "test_rules.ChangedOrder.test_an_order_that_is_not_this_customers_leaves_nothing_out"),
    ("the oldest come first", "service/app.py", '"order_by": "creation asc",', '"order_by": "creation desc",',
     S + "ShopApi.test_the_oldest_sales_are_asked_for_oldest_first"),
    ("the order's name is text", "coupons.py", 'if not _text_or_none(ctx.get("changes_order")):', "if False:",
     "test_rules.Context.test_a_bad_shape_is_refused_before_any_decision"),
    ("no customer is refused a first-purchase coupon", "coupons.py", '        if not named:\n            return refuse(c, 40, "is for a first purchase only.", ADD_CUSTOMER)\n', "",
     R + "test_a_first_purchase_coupon_with_no_customer_is_refused_without_a_count"),
    ("a switched-off rule refuses nothing", "coupons.py", 'if not r.get("enabled") or not isinstance(coupon, str)',
     "if not isinstance(coupon, str)", R + "test_a_coupon_with_no_rule_or_a_switched_off_rule_is_never_refused"),
    ("sentences are plain", "coupons.py", '.replace("<", "").replace(">", "")', "",
     R + "test_every_sentence_is_plain_and_at_most_140"),
    ("coupon_codes must be a list of text", "coupons.py",
     "if not isinstance(codes, list) or not all(isinstance(c, str) for c in codes):", "if False:",
     "test_rules.Context.test_a_bad_shape_is_refused_before_any_decision"),
    ("the cap refuses a sale below what its coupons need", "coupons.py", "    if not refund and need <= total:\n", "    if True:\n",
     "test_rules.Cap.test_one_coupon_needs_its_sale"),
    ("exactly the sale needed is allowed", "coupons.py", "    if not refund and need <= total:\n", "    if not refund and need < total:\n",
     "test_rules.Cap.test_exactly_the_sale_needed_is_allowed"),
    ("each capped coupon takes its own share", "coupons.py", "    need = sum(", "    need = max(",
     "test_rules.Cap.test_two_coupons_need_twice_the_sale"),
    ("a capped coupon on a refund is refused", "coupons.py", '    refund = ctx["stage"] != "sale"\n', "    refund = False\n",
     "test_rules.Cap.test_a_capped_coupon_on_a_refund_is_refused_whatever_the_total"),
    ("only capped coupons are named", "coupons.py", 'capped = [c for c in mine if rules[c].get("spend")]', "capped = list(mine)",
     "test_rules.Cap.test_a_refusal_names_only_the_capped_coupons"),
    ("a negative total keeps its sign", "coupons.py", '("-" if minor < 0 else "")', '("" if minor < 0 else "")',
     "test_rules.Cap.test_a_negative_total_keeps_its_sign"),
    ("the exponent is checked before any decision", "coupons.py", "if not _whole(exp) or not 0 <= exp <= 4 or", "if",
     "test_rules.Context.test_a_bad_shape_is_refused_before_any_decision"),
    ("the cap comes before the count", "coupons.py", "    capped = over_cap(ctx, rules, mine)\n    if capped:\n        return capped\n",
     "", "test_rules.Cap.test_the_cap_reads_nothing_and_comes_before_the_count"),
    ("the amount is in the sale's minor units", "coupons.py", "(rules[c][\"spend\"] * 10 ** exp)", "(rules[c][\"spend\"] * 100)",
     "test_rules.Cap.test_the_amount_rounds_up_in_the_sales_currency"),
    ("a minimum rounds up", "coupons.py", ".to_integral_value(ROUND_CEILING)", ".to_integral_value()",
     "test_rules.Cap.test_the_amount_rounds_up_in_the_sales_currency"),
    ("a non-positive or odd amount caps nothing", "coupons.py", 'return d if d.is_finite() and d > 0 else Decimal(0)', "return d",
     "test_rules.RulesOf.test_a_sale_needed_is_a_positive_amount_or_nothing"),
    ("long names keep the instruction", "coupons.py", "    if len(lead + tail) > TEXT_MAX:", "    if False:",
     "test_rules.Cap.test_long_names_keep_the_amounts_and_the_instruction"),
    ("totals are checked before any decision", "coupons.py",
     'or not isinstance(totals, dict) or not _whole(totals.get("grand_minor")):', ":",
     "test_rules.Context.test_a_bad_shape_is_refused_before_any_decision"),
    ("a coupon never counts against its own minimum", "coupons.py", '    return ctx["totals"]["grand_minor"] + with_tax(ctx, cut)\n',
     '    return ctx["totals"]["grand_minor"]\n', "test_rules.BeforeDiscounts.test_the_walks_basket_of_33_63_is_allowed"),
    ("a promotion's line still counts off", "coupons.py", '              if not ln.get("is_free_item") and not ln.get("promo_qty_milli"))', "              )",
     "test_rules.BeforeDiscounts.test_a_promotions_line_still_counts_off"),
    ("the sale's own discount still counts off", "coupons.py", '    return ctx["totals"]["grand_minor"] + with_tax(ctx, cut)\n',
     '    return ctx["totals"]["grand_minor"] + with_tax(ctx, cut) + ctx["totals"]["discount_minor"]\n',
     "test_rules.BeforeDiscounts.test_the_sales_own_discount_still_counts_off"),
    ("a price above the list takes nothing off", "coupons.py", 'sum(max(0, ln["discount_minor"]) for ln in', 'sum(ln["discount_minor"] for ln in',
     "test_rules.BeforeDiscounts.test_a_line_priced_above_its_list_takes_nothing_off"),
    ("the discounts are checked before any decision", "coupons.py",
     '    if (not _whole(totals.get("discount_minor")) or not isinstance(lines, list)\n', "    if (False\n",
     "test_rules.Context.test_a_bad_shape_is_refused_before_any_decision"),
    ("the rules are read whole, so a retailer on 1.0.1 still reads", "service/app.py", '{"fields": json.dumps(["*"]),',
     '{"fields": json.dumps(list(coupons.RULE_FIELDS)),', S + "ShopApi.test_reads_every_switched_on_rule_with_the_token"),
    ("the sale needed is never required", "manifest.json", '"label": "Sale needed for each use", "in_list_view": 1,',
     '"label": "Sale needed for each use", "in_list_view": 1, "reqd": 1,', M + "test_the_sale_needed_is_an_optional_amount"),
    ("the signature is checked", "service/app.py", "if not secrets or all(coupons.verify(ts, sig, raw, s) for s in secrets):",
     "if not secrets:", S + "OneShop.test_the_check_takes_only_its_own_secret"),
    ("an old timestamp is refused", "coupons.py", "abs((now or time.time()) - int(ts)) > SKEW_S", "False",
     S + "OneShop.test_an_old_timestamp_is_refused"),
    ("the rules are kept per shop", "service/app.py", 'return site or "", secrets, shop', 'return "-", secrets, shop',
     S + "ManyShops.test_the_rules_are_kept_per_shop"),
    ("a new key reads the rules again", "service/app.py", 'if hit and hit[1] == shop["key"] and now - hit[0] < RULES_TTL:',
     "if hit and now - hit[0] < RULES_TTL:", S + "ManyShops.test_a_new_key_reads_the_rules_again"),
    ("the rules are kept a minute", "service/app.py", 'if hit and hit[1] == shop["key"] and now - hit[0] < RULES_TTL:',
     "if False:", S + "OneShop.test_the_rules_are_read_with_the_apps_key_and_kept_a_minute"),
    ("a sale with no coupon reads nothing", "service/app.py", 'if not ctx["coupon_codes"]:', "if False:",
     S + "OneShop.test_a_sale_with_no_coupon_reads_nothing"),
    ("a back-office sale counts", "service/app.py",
     '         ("Sales Invoice", [["docstatus", "=", 1], ["is_return", "=", 0], ["is_consolidated", "=", 0]]))', "         )",
     S + "OneShop.test_a_back_office_sale_counts_as_bought_before"),
    ("a return is not a purchase", "service/app.py", 'SALES = (("POS Invoice", [["docstatus", "=", 1], ["is_return", "=", 0], ',
     'SALES = (("POS Invoice", [["docstatus", "=", 1], ', S + "OneShop.test_a_new_customer_is_counted_at_the_till_and_in_the_back_office"),
    ("a consolidated invoice is not counted twice", "service/app.py", ', ["is_consolidated", "=", 0]]))', "]))",
     S + "OneShop.test_a_new_customer_is_counted_at_the_till_and_in_the_back_office"),
    ("a refused key is never a verdict of ours", "service/app.py",
     'return 403, {"error": NOT_CONNECTED}', 'return 200, {"verdict": "refuse", "reason": NOT_CONNECTED}',
     S + "OneShop.test_a_refused_key_is_down_never_a_verdict"),
    ("nor an allow", "service/app.py",
     'return 403, {"error": NOT_CONNECTED}', 'return 200, {"verdict": "allow"}',
     S + "OneShop.test_the_sales_alone_refused_is_down_for_a_first_purchase_coupon_only"),
    ("no key yet is told apart from an outage", "service/app.py", 'raise KeyRefused("the shop has not', 'raise ShopUnreadable("the shop has not',
     S + "ManyShops.test_a_shop_without_its_integration_key_is_down_never_a_verdict"),
    ("a test call says when no sale could be judged", "service/app.py", "        if not test:\n", "        if test:\n            return testcall.answer(KEY)\n        if not test:\n",
     S + "OneShop.test_a_refused_key_is_down_never_a_verdict"),
    ("a test call reads the sales too", "service/app.py", "            told()\n", "            pass\n",
     S + "OneShop.test_the_sales_alone_refused_is_down_for_a_first_purchase_coupon_only"),
    ("a test call never asks for a blank customer", "service/app.py", 'self.look(shop, {"customer": "-"})', 'self.look(shop, {"customer": ""})',
     S + "OneShop.test_a_test_call_passes_only_where_a_sale_could_be_judged"),
    ("both ledgers are added", "service/app.py", "return (sum(at_once(lambda s: self.api.count(", "return (min(at_once(lambda s: self.api.count(",
     S + "OneShop.test_both_ledgers_are_counted_at_once_and_added"),
    ("401 and 403 are a refused key", "service/app.py", "raise (KeyRefused if e.code in (401, 403) else ShopUnreadable)",
     "raise ShopUnreadable", S + "ShopApi.test_a_refusal_is_key_refused_and_an_error_or_404_is_unreadable"),
    ("a cut answer is unreadable", "service/app.py", "except (OSError, http.client.HTTPException, ValueError) as e:",
     "except (OSError, ValueError) as e:", S + "ShopApi.test_a_cut_answer_is_unreadable"),
    ("a count is a whole number", "service/app.py", "if not isinstance(n, int) or isinstance(n, bool) or n < 0:",
     "if n is None:", S + "ShopApi.test_a_count_that_is_not_a_whole_number_is_unreadable"),
    ("the count uses the shop's iVendNext name", "service/app.py", '"/api/method/ivendnext_mpos.api.v1.get_count"',
     '"/api/method/other.get_count"', S + "ShopApi.test_counts_through_the_shops_ivendnext_name"),
    ("every switched-on rule is read, not one page", "service/app.py", '"limit_page_length": 0})', '"limit_page_length": 20})',
     S + "ShopApi.test_reads_every_switched_on_rule_with_the_token"),
    ("a redirect is not followed", "service/app.py", "urllib.request.build_opener(_NoRedirect)", "urllib.request.build_opener()",
     S + "ShopApi.test_a_redirect_is_not_followed"),
    ("the function checks the signature too", "service/app.py", "    code, out = svc.handle(method, path, headers, raw)\n",
     "    code, out = (200, {'verdict': 'allow'}) if path != '/health' else svc.handle(method, path, headers, raw)\n",
     S + "AsAFunction.test_health_a_signed_check_either_body_form_and_a_refusal"),
    ("a renamed coupon keeps its rule", "manifest.json", '"property": "autoname"', '"property": "naming_rule"', M + "test_a_coupon_renamed_in_desk_keeps_its_rule"),
    ("the rule is headed by its coupon", "manifest.json", '"title_field": "coupon"', '"title_field": "segment"', M + "test_a_coupon_renamed_in_desk_keeps_its_rule"),
    ("the integration role carries the prefix", "manifest.json", '{"role": "PP CPN Integration", "read": 1', '{"role": "PP Integration", "read": 1',
     M + "test_the_integration_role_only_reads_the_rules"),
    ("the check lets the sale go on when down", "manifest.json", '"down_answer": "allow_and_flag"', '"down_answer": "refuse"',
     M + "test_one_check_switched_off_that_lets_the_sale_go_on_when_down"),
    # 1.4.0: a segment's customers, once each, the button
    ("a customer off the list is refused", "coupons.py", "        if anybody is not None:\n", "        if False:\n", "test_rules.Held.test_a_customer_not_on_the_list_is_refused_and_the_segment_is_never_named"),
    ("the refusal never names the segment", "coupons.py", '"is only for the customers it was sent to."', '"is only for " + rules[c]["list"] + "."', "test_rules.Held.test_a_customer_not_on_the_list_is_refused_and_the_segment_is_never_named"),
    ("a list with nobody is the office's to mend", "coupons.py", "SENT_TO) if anybody else", "SENT_TO) if True else", "test_rules.Held.test_a_list_with_nobody_or_no_such_list_is_the_offices"),
    ("a second use is refused", "coupons.py", '        if tell("once", c):\n', "        if False:\n", "test_rules.Held.test_a_first_use_is_let_through_and_a_second_refused"),
    ("a used code is refused though its list was not read", "coupons.py", "            failed.append(e)            # None: nothing against the coupon is known\n", "            raise\n", "test_rules.Held.test_a_refusal_stands_whatever_another_ask_failed_with"),
    ("what was not read is never an allow", "coupons.py", "    if failed:\n        raise failed[0]\n", "", "test_rules.Held.test_a_refusal_stands_whatever_another_ask_failed_with"),
    ("each list's coupon is judged", "coupons.py", 'for c in [c for c in new if rules[c]["list"]]:', 'for c in [c for c in new if rules[c]["list"]][:1]:', "test_rules.Held.test_the_second_of_two_coupons_is_judged_too"),
    ("each once-each coupon is judged", "coupons.py", 'for c in [c for c in new if rules[c]["once"]]:', 'for c in [c for c in new if rules[c]["once"]][:1]:', "test_rules.Held.test_the_second_of_two_coupons_is_judged_too"),
    ("a change to an order is not judged again", "coupons.py", '[] if ctx.get("changes_order") else mine', "mine", "test_rules.Held.test_a_change_to_an_order_is_not_judged_again_on_its_list_or_its_use"),
    ("a canceled order gives the code back", "coupons.py", '{o["name"] for o in standing(orders + later)}', '{o["name"] for o in orders}', "test_rules.StillUsed.test_an_order_is_a_use_while_it_stands"),
    ("a sale is a use at once", "service/app.py", 'any(d.get("transaction_mode") != ORDER for d in docs)', "False", S + "OneShop.test_a_first_use_is_one_read_and_a_second_is_refused"),
    ("a hand-over is not a second use", "service/app.py", '[*NOT_A_PURCHASE, "Delivery"]', "[*NOT_A_PURCHASE]", S + "OneShop.test_a_first_use_is_one_read_and_a_second_is_refused"),
    ("what came after an order is read", "service/app.py", 'sum(at_once(lambda f: read([*ORDERS[1], [f, "in", names]]), ("return_against", "custom_pos_recall_reference")), [])', "[]", S + "OneShop.test_an_order_with_the_code_is_judged_with_what_came_after_it"),
    ("the button is the shop's own", "service/app.py", 'f"{self.app}:sub:{point}")]', 'f"{self.app}:sub:{KEY}")]', S + "ManyShops.test_the_button_answers_each_shop_from_its_own_lists_with_its_own_key"),
    ("the button without a key says what to do", "service/app.py", "        if not shop:\n            return coupons.message(coupons.NOT_READ)\n", "", S + "ManyShops.test_the_button_answers_each_shop_from_its_own_lists_with_its_own_key"),
    ("the button keeps to rules with a segment", "manifest.json", ', "conditions": [{"field": "segment", "operator": "is set"}]', "", M + "test_the_button_sends_the_rules_name_and_its_segment_alone"),
    ("no customer cannot use a code once", "coupons.py", '        if not named:\n            return refuse(c, 40, "is once for each customer.", ADD_CUSTOMER)\n', "        if not named:\n            continue\n", "test_rules.Held.test_no_customer_is_not_on_the_list_and_nothing_is_read"),
    ("all is asked at once", "coupons.py", "look(list(asks))", "[look([a])[0] for a in asks]", "test_rules.Held.test_all_is_asked_at_once_and_each_thing_once"),
    ("the members are counted for this customer", "service/app.py", '[["segment", "=", segment], *([] if customer is None else [["customer", "=", customer]])]', '[["segment", "=", segment]]', S + "OneShop.test_a_lists_code_asks_for_a_number_and_never_for_a_member"),
    ("a test call reads the members once a rule names a segment", "service/app.py", '*([("list", "-")] if any(r["list"] for r in rules.values()) else [])', "", S + "OneShop.test_the_members_refused_is_down_and_the_rest_of_the_app_works"),
    ("and only then", "service/app.py", '*([("list", "-")] if any(r["list"] for r in rules.values()) else [])', '("list", "-")', S + "OneShop.test_the_members_refused_is_down_and_the_rest_of_the_app_works"),
    ("a sale with the coupon on three lines comes once", "service/app.py", '{"group_by": "name"} if any(len(f) == 4 for f in filters) else {}', "{}", S + "ShopApi.test_a_sale_with_the_coupon_on_three_lines_is_asked_for_once"),
    ("the button takes its own secret alone", "service/app.py", "self.caller(headers, point)", "self.caller(headers)", S + "TheButton.test_it_takes_only_its_own_secret_and_a_press_it_can_read"),
    ("with no secret the button does not answer", "service/app.py", "[s for s in [self.secret[point]] if s]", "[self.secret[point]]", S + "TheButton.test_with_no_secret_of_its_own_nothing_is_answered"),
    ("the button says which right is missing", "service/app.py", "        except KeyRefused:\n            return coupons.message(coupons.NOT_READ)\n", "        except KeyRefused:\n            raise\n", S + "TheButton.test_it_says_the_first_thing_to_put_right"),
    ("the check's entry stays as listed", "manifest.json", '"timeout_seconds": 3,', '"timeout_seconds": 4,', M + "test_the_checks_entry_never_changes"),
    ("no new right", "manifest.json", '{"doctype": "Sales Invoice", "role": "PP CPN Integration", "rights": ["read"]}', '{"doctype": "Sales Invoice", "role": "PP CPN Integration", "rights": ["read"]},\n  {"doctype": "Warehouse", "role": "PP CPN Integration", "rights": ["read"]}', M + "test_no_new_right_is_asked_for"),
    # the test call (X-iVendNext-Test: 1, tools/app_template/service/testcall.py): checked as a real call, never the handler
    ("a test call never reaches the handler", "service/app.py", "test = testcall.is_test(headers)", "test = False",
     "test_service.TestCall.test_a_signed_test_call_is_answered_ok_without_the_handler"),
    ("a test call is answered only where its route matches", "service/app.py",
     '        if path not in ROUTES:\n            return 404, {"error": "not found"}\n',
     '        if testcall.is_test(headers):\n            return testcall.answer("x")\n        if path not in ROUTES:\n            return 404, {"error": "not found"}\n',
     "test_service.TestCall.test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404"),
    ("the tax a coupon saved comes back with its cut", "coupons.py", "    return -(-amount * (2 * (net + tax) + 1) // (2 * net))", "    return amount",
     "test_rules.BeforeDiscounts.test_tax_on_top_comes_back_with_the_coupons_cut"),
    ("a sale at its amount is not refused for a cent", "coupons.py", "    return -(-amount * (2 * (net + tax) + 1) // (2 * net))", "    return amount * (net + tax) // net",
     "test_rules.BeforeDiscounts.test_a_sale_of_exactly_its_amount_is_never_refused_for_the_rounding"),
    ("tax inside the price is not added again", "coupons.py", ' or lines - net > len(ctx["lines"]):', ":",
     "test_rules.BeforeDiscounts.test_tax_inside_the_price_is_in_the_cut_already"),
    ("a charge does not turn the tax around", "coupons.py", 'lines - net > len(ctx["lines"]):', "abs(lines - net - tax) <= abs(lines - net):",
     "test_rules.BeforeDiscounts.test_a_delivery_charge_or_a_deposit_does_not_turn_the_tax_around"),
    ("a discount on the whole sale is not taken for tax", "coupons.py", ' for ln in ctx["lines"]) - t["discount_minor"]', ' for ln in ctx["lines"])',
     "test_rules.BeforeDiscounts.test_a_discount_on_the_whole_sale_with_tax_on_top"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s32-canary-")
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
