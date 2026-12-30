#!/usr/bin/env python3
"""S51's canaries: each test that guards a rule, a secret or a read of the retailer must go RED when that rule is broken.
For each mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs the one test named on
the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and a Python
mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S23's
(``samples/s23_till_guard/tests/canaries.py``, by S32, S46 and S50), copied: a defect there is a defect here.

    python3 samples/s51_refund_rules/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R, S, M, W, D = "test_rules.", "test_service.", "test_manifest.ManifestTest.", "test_manifest.WorkflowTest.", "refunds.py"

CANARIES = [
    ("other methods are taken off", D, "    off = [t for t in dict.fromkeys(offered) if t not in keep]",
     "    off = []", R + "SameMethods.test_a_card_sale_is_refunded_by_card_or_store_credit_only"),
    ("the methods that paid stay", D, '        keep = list(ro["paid_by"]) + settings["always"] + credit',
     '        keep = settings["always"] + credit', R + "SameMethods.test_every_method_that_paid_the_sale_stays"),
    ("the always-allowed methods stay", D, '        keep = list(ro["paid_by"]) + settings["always"] + credit',
     '        keep = list(ro["paid_by"]) + credit', R + "SameMethods.test_the_always_allowed_methods_stay"),
    ("store credit is never taken off", D, '        keep = list(ro["paid_by"]) + settings["always"] + credit',
     '        keep = list(ro["paid_by"]) + settings["always"]',
     R + "SameMethods.test_the_store_credit_method_is_never_taken_off_so_an_exchange_goes_on"),
    ("nothing left refuses", D, "    if len(off) == len(dict.fromkeys(offered)):", "    if False:",
     R + "SameMethods.test_none_of_the_sales_methods_offered_refuses_the_refund"),
    ("the methods rule can be off", D, '    elif settings["same_methods"]:\n        keep = list(ro', "    elif True:\n        keep = list(ro",
     R + "SameMethods.test_the_rule_switched_off_lets_every_method_through"),
    ("no more than twenty are taken off", D, "    if len(off) > EXCLUDE_MAX:", "    if False:",
     R + "SameMethods.test_more_methods_to_take_off_than_the_check_may_is_a_refusal"),
    ("a return without its sale keeps only the named", D, '            keep = list(dict.fromkeys(settings["without_sale"] + credit))',
     '            keep = list(offered)', R + "WithoutItsSale.test_a_return_without_its_sale_goes_back_by_the_methods_named"),
    ("none named with the rule off leaves it as today", D, '        else:\n            return {"verdict": "allow"}\n        if not keep:',
     '        else:\n            keep = [""]\n        if not keep:', R + "WithoutItsSale.test_none_named_with_the_methods_rule_off_leaves_it_as_today"),
    ("none named with the rule on is no way round it", D, '        elif settings["same_methods"]:          # no methods named',
     '        elif False:          # no methods named', R + "WithoutItsSale.test_none_named_with_the_methods_rule_on_keeps_the_always_allowed_and_store_credit"),
    ("store credit is said once", D, '            keep = list(dict.fromkeys(settings["without_sale"] + credit))',
     '            keep = settings["without_sale"] + credit', R + "WithoutItsSale.test_store_credit_named_twice_is_said_once"),
    ("nothing set refuses in plain words", D, "        if not keep:                            # nothing set for it",
     "        if False:                            # nothing set for it",
     R + "WithoutItsSale.test_nothing_set_for_a_return_without_its_sale_refuses_in_plain_words"),
    ("a 200 without a record is unreadable", "service/app.py", "        if not isinstance(data, dict):", "        if False:",
     S + "ShopApi.test_a_refusal_an_error_a_cut_answer_or_a_200_without_a_record_is_unreadable"),
    ("the library copy needs its prefix", "service/app.py", 'if self.app and not (conf.get("RFR_PREFIX") or "").strip():',
     "if False:", S + "OneShop.test_the_library_copy_never_starts_without_its_prefix"),
    ("a duplicated offer still refuses", D, "    if len(off) == len(dict.fromkeys(offered)):", "    if len(off) == len(offered):",
     R + "SameMethods.test_a_method_offered_twice_and_nothing_else_still_refuses"),
    ("a sale is never judged", D, '    return ctx["stage"] == "return" and ctx["totals"]["grand_minor"] < 0',
     '    return ctx["totals"]["grand_minor"] < 0', R + "NotJudged.test_a_sale_is_never_judged"),
    ("money going nowhere is not judged", D, '    return ctx["stage"] == "return" and ctx["totals"]["grand_minor"] < 0',
     '    return ctx["stage"] == "return"', R + "NotJudged.test_a_return_whose_money_goes_nowhere_is_not_judged"),
    ("a tick reads as on only when it is", D, '"same_methods": doc.get("same_methods") in (1, "1", True),',
     '"same_methods": bool(doc.get("same_methods")),', R + "Settings.test_a_tick_reads_as_on_only_when_it_is"),
    ("each method is kept once", D, "        if isinstance(mop, str) and mop and mop not in out:",
     "        if isinstance(mop, str) and mop:", R + "Settings.test_the_record_and_its_two_tables"),
    ("a context of the wrong shape is refused", D,
     "    if not _texts(ctx.get(\"offered_tenders\")):", "    if False:",
     R + "Context.test_a_bad_shape_is_refused_before_any_decision"),
    ("sentences are plain", D, '.replace("<", "").replace(">", "")', "", R + "Words.test_every_sentence_is_plain_and_at_most_140"),
    ("the marks are kept", D, "if ch.isprintable() or ch in MARKS", "if ch.isprintable()",
     R + "Words.test_the_marks_arabic_and_persian_text_carry_are_kept"),
    ("the signature is checked", "service/app.py", "if not secrets or all(refunds.verify(ts, sig, raw, s) for s in secrets):",
     "if not secrets:", S + "OneShop.test_the_check_takes_only_its_own_secret"),
    ("an old timestamp is refused", D, "abs((now or time.time()) - int(ts)) > SKEW_S", "False",
     S + "OneShop.test_an_old_timestamp_is_refused"),
    ("a long timestamp is refused, never parsed", D, "ts.isdigit() and len(ts) <= 12)", "ts.isdigit())",
     R + "Verify.test_the_signature_and_the_time_are_checked"),
    ("the settings are kept per retailer", "service/app.py", 'return site or "", secrets, shop', 'return "-", secrets, shop',
     S + "ManyShops.test_the_settings_are_kept_per_retailer"),
    ("a new key reads the settings again", "service/app.py", 'if hit and hit[1] == shop["key"] and now - hit[0] < RULES_TTL:',
     "if hit and now - hit[0] < RULES_TTL:", S + "ManyShops.test_a_new_key_reads_the_settings_again"),
    ("the settings are kept a minute", "service/app.py", 'if hit and hit[1] == shop["key"] and now - hit[0] < RULES_TTL:',
     "if False:", S + "OneShop.test_the_settings_are_read_with_the_apps_key_and_kept_a_minute"),
    ("a sale reads nothing", "service/app.py", "        if not refunds.pays_back(ctx):\n", "        if False:\n",
     S + "OneShop.test_a_sale_and_a_refund_of_nothing_read_nothing"),
    ("a retailer without its key is a 503", "service/app.py", "        if not shop:\n            raise KeyRefused",
     "        if False:\n            raise KeyRefused", S + "ManyShops.test_a_retailer_without_its_integration_key_is_a_503"),
    ("no settings record is every rule off", "service/app.py", "        except Missing:\n",
     "        except KeyError:\n", S + "ShopApi.test_no_settings_record_is_none"),
    ("a refused key is named apart", "service/app.py", "raise (KeyRefused if code in (401, 403) else Missing",
     "raise (ShopUnreadable if code in (401, 403) else Missing", S + "ShopApi.test_a_refused_key_is_named_apart_from_an_outage"),
    ("the function checks the signature too", "service/app.py", "    code, out = svc.handle(method, path, headers, raw)\n",
     "    code, out = (200, {'verdict': 'refuse', 'reason': 'x'}) if path != '/health' else svc.handle(method, path, headers, raw)\n",
     S + "AsAFunction.test_health_a_signed_check_either_body_form_and_a_refusal"),
    ("the service's right on sales is its role's", "manifest.json", '"doctype": "POS Invoice",\n   "role": "PP RFR Integration"', '"doctype": "POS Invoice",\n   "role": "PP Integration"',
     M + "test_the_service_reads_sales_and_requests_and_writes_nothing"),
    ("the checks let the refund go on when down", "manifest.json", '/rfr/approve",\n   "timeout_seconds": 3,\n   "down_answer": "allow_and_flag"',
     '/rfr/approve",\n   "timeout_seconds": 3,\n   "down_answer": "refuse"', M + "test_two_checks_that_let_the_refund_go_on_when_down"),
    ("the first check's entry stays", "manifest.json", '"label": "Refund rules",', '"label": "Refund rule",', M + "test_the_first_checks_entry_stays_as_every_site_has_it"),
    ("the approved state writes the mark", "manifest.json", '"update_value": "Approved"', '"update_value": "Yes"', W + "test_only_an_approved_request_counts"),
    ("a copy leaves the mark out", "manifest.json", '     "no_copy": 1', '     "no_copy": 0', W + "test_a_copy_or_a_step_back_never_carries_the_yes"),
    ("a step back clears the mark", "manifest.json", '"workflow_builder_id": "1",\n     "update_field": "finished_as"', '"workflow_builder_id": "1"', W + "test_a_copy_or_a_step_back_never_carries_the_yes"),
    ("nobody approves their own", "manifest.json", '"allowed": "PP RFR Head Office",\n     "allow_self_approval": 0', '"allowed": "PP RFR Head Office",\n     "allow_self_approval": 1',
     W + "test_the_amount_decides_who_may_approve"),
    # discounted lines
    ("a line discount refuses", D, '(ln.get("discount_minor") or 0) < 0 or ln', 'ln', R + "DiscountedLines.test_each_kind_of_discount_refuses_and_names_the_item"),
    ("a promotion refuses", D, ' or ln.get("promo_qty_milli") or', ' or', R + "DiscountedLines.test_each_kind_of_discount_refuses_and_names_the_item"),
    ("a free row refuses", D, ' or ln.get("is_free_item") or below', ' or below', R + "DiscountedLines.test_each_kind_of_discount_refuses_and_names_the_item"),
    ("a price below the list refuses", D, ' or below_list(ln))', ')', R + "DiscountedLines.test_a_line_sold_below_its_list_price_is_refused_from_27_1_0"),
    ("a price at the list is refunded", D, '(ln.get("rate_minor") or 0) < (ln.get("list_minor") or 0)', '(ln.get("rate_minor") or 0) <= (ln.get("list_minor") or 0)',
     R + "DiscountedLines.test_at_its_list_price_or_above_and_where_the_site_sends_none_it_is_refunded"),
    ("a price above the list is refunded", D, '(ln.get("rate_minor") or 0) < (ln.get("list_minor") or 0)', '(ln.get("rate_minor") or 0) != (ln.get("list_minor") or 0)',
     R + "DiscountedLines.test_at_its_list_price_or_above_and_where_the_site_sends_none_it_is_refunded"),
    ("the words say why", D, '"in a promotion" if line.get("promo_qty_milli") or line.get("is_free_item") else', '"in a promotion" if True else',
     R + "DiscountedLines.test_the_cashier_reads_why_and_a_discount_or_a_promotion_comes_before_the_list_price"),
    ("the tick can be off", D, '    if not settings["no_discounted"] or ', '    if ', R + "DiscountedLines.test_the_tick_off_refunds_them"),
    ("only a line coming back", D, '(ln.get("qty_milli") or 0) < 0', 'True', R + "DiscountedLines.test_a_line_being_sold_is_not_one_coming_back"),
    ("without its sale is not judged", D, 'in ("none", "layaway")', 'in ("layaway",)', R + "DiscountedLines.test_without_its_sale_nobody_knows_how_it_was_sold"),
    ("a canceled order is paid back", D, '    if not sale or sale["handed_over"]:', '    if True:',
     R + "DiscountedLines.test_an_order_or_a_plan_canceled_before_the_goods_were_handed_over_is_paid_back"),
    ("five hundred lines are refused", D, "LINES_MAX = 500 ", "LINES_MAX = 501 ", R + "DiscountedLines.test_a_return_with_more_lines_than_the_check_sends_is_refused"),
    # the two limits
    ("at the Desk limit", D, "        if total >= desk and", "        if total > desk and", R + "DeskLimit.test_a_cent_below_at_and_a_cent_above"),
    ("the approval covers up to its amount", D, 'sale["approved"] < total:', 'not sale["approved"]:', R + "DeskLimit.test_an_approved_request_covers_the_sale_up_to_its_amount"),
    ("earlier refunds count in Desk", D, 'total = sale["refunded"] - ctx', 'total = -ctx', R + "DeskLimit.test_the_refunds_the_sale_has_had_count"),
    ("another currency is not judged", D, 'if not settings[name] or settings["currency"] not in ("", ctx["currency"]):', "if not settings[name]:",
     R + "DeskLimit.test_another_currency_is_not_judged"),
    ("no currency judges every refund", D, 'not in ("", ctx["currency"])', 'not in (ctx["currency"],)', R + "DeskLimit.test_no_currency_named_judges_every_refund"),
    ("the currency's own digits", D, "Decimal(10) ** exponent", "Decimal(100)", R + "DeskLimit.test_a_currency_with_no_or_three_digits"),
    ("at the till limit", D, "till is None or total < till", "till is None or total <= till", R + "TillLimit.test_a_cent_below_at_and_a_cent_above"),
    ("earlier refunds count at the till", D, 'total = own + (sale["refunded"] if sale else 0)', "total = own", R + "TillLimit.test_the_refunds_the_sale_has_had_count"),
    ("an approved request stands in for the sign-in", D, ' or (sale and sale["approved"] >= total)', "", R + "TillLimit.test_an_approved_request_stands_in_for_the_sign_in"),
    ("without its sale the Desk limit calls a manager", D, "for x in (till, desk) if", "for x in (till,) if", R + "TillLimit.test_without_its_sale_the_lower_limit_calls_a_manager"),
    ("a limit is above zero", D, "amount.is_finite() and amount > 0", "amount.is_finite()", R + "Settings.test_a_limit_is_an_amount_above_zero"),
    # what the service reads
    ("only this sale's refunds", "service/app.py", '[["return_against", "in", names], ', '[["return_against", "in", names + ["ACC-PSINV-2"]], ',
     S + "Limits.test_a_refund_in_parts_meets_the_same_limits"),
    ("the refund in hand once", "service/app.py", '            if row.get("custom_mpos_idempotency_key") != ctx.get("sale_ref"):', "            if True:",
     S + "Limits.test_the_refund_in_hand_is_not_counted_twice"),
    ("only an approved request", "service/app.py", '["finished_as", "=", refunds.APPROVED]', '["finished_as", "=", "Rejected"]',
     S + "Limits.test_only_an_approved_request_for_this_sale_covers_it"),
    ("goods paid now and handed over later", "service/app.py", 'names += [row["custom_deliver_against"]] if row', 'names += [row["custom_deliver_against"]] if ro["channel"] == "order" and row',
     S + "Limits.test_goods_paid_now_and_handed_over_later_are_summed_against_their_sale"),
    ("approvals are never added up", "service/app.py", 'sale["approved"] = max(', 'sale["approved"] = (lambda rows, default: sum(rows))(', S + "Limits.test_only_an_approved_request_for_this_sale_covers_it"),
    ("an order's delivered goods", "service/app.py", 'names += [row["custom_deliver_against"]] if row', 'names += [] if row',
     S + "Limits.test_an_orders_delivered_goods_are_summed_against_the_order"),
    ("a canceled order gave back what was paid", D, '"paid_amount" if row.get("transaction_mode") in ("Order", "AR-SO") else "grand_total"', '"grand_total"',
     S + "Limits.test_a_canceled_part_of_the_order_counts_for_the_money_that_went_back"),
    ("a kept fee did not go back", D, '"paid_amount" if row', '"custom_ar_payment_total" if row', S + "Limits.test_money_the_store_kept_on_a_cancel_does_not_count"),
    ("an order's pay-back went back", "service/app.py", 'if ro["channel"] != "pos":', "if False:", S + "Limits.test_an_orders_pay_back_counts"),
    ("a pay-back's money is its paid amount", D, 'in ("Order", "AR-SO")', 'in ("Order",)', S + "Limits.test_an_orders_pay_back_counts"),
    ("a payment taken on the order is no pay-back", "service/app.py", '["paid_amount", "<", 0], ', "", S + "Limits.test_an_orders_pay_back_counts"),
    ("a plan's credit went back", "service/app.py", 'if ro["channel"] != "pos":', 'if ro["channel"] == "order":', S + "Limits.test_an_orders_pay_back_counts"),
    ("the line is asked for in its own table", "service/app.py", '["AR Payment", "pos_invoice", "in", names]', '["pos_invoice", "in", names]', S + "Limits.test_an_orders_pay_back_counts"),
    ("a changed order's documents are one order", "service/app.py", "        if order:\n", "        if False:\n", S + "Limits.test_a_changed_order_is_one_order"),
    ("a sale is not asked for pay-backs", "service/app.py", 'if ro["channel"] != "pos":', "if True:", S + "Limits.test_only_an_order_is_asked_for_pay_backs"),
    ("a cancel is known by its mode", "service/app.py", 'sale["handed_over"] = row.get("transaction_mode") != "Order"', 'sale["handed_over"] = True',
     S + "Limits.test_a_discounted_line_of_an_order_is_paid_back_only_before_its_goods_are_handed_over"),
    ("a site that cannot be read is down", "service/app.py", '            if out["verdict"] == "allow":', "            if False:", S + "Limits.test_the_sales_refunds_unread"),
    ("a field left out is a right not given", "service/app.py", "            if any(f not in row for row in rows for f in fields):", "            if False:",
     S + "Limits.test_a_field_left_out_is_a_right_not_given"),
    ("the reads stop in time", "service/app.py", "            if left <= 0:", "            if False:", S + "Limits.test_the_reads_stop_in_time"),
    ("no limit reads nothing", "service/app.py", '        if till is None or ctx["return_of"]["channel"] == "none":', '        if ctx["return_of"]["channel"] == "none":',
     S + "Limits.test_no_limit_reads_nothing_of_the_sale"),
    ("each check has its own secret", "service/app.py", 'KEYS = {ROUTE: KEY, ROUTE2: KEY2}', 'KEYS = {ROUTE: KEY, ROUTE2: KEY}', S + "Limits.test_each_check_takes_only_its_own_secret"),
    ("a test reads what a limit needs", "service/app.py", '        if kept and (kept["till_from"] or kept["desk_from"] or kept["no_discounted"]):', "        if False:",
     "test_service.TestCallWithALimit.test_each_right_taken_away_is_said"),
    ("store credit is required with the methods rule", "manifest.json", '"mandatory_depends_on": "same_methods",', "",
     M + "test_the_settings_record_is_named_default_with_the_fields_the_service_reads"),
    # the test call (X-iVendNext-Test: 1, tools/app_template/service/testcall.py): checked as a real call, never the handler
    ("a test call never reaches the handler", "service/app.py", "if testcall.is_test(headers):", "if False:",
     "test_service.TestCall.test_a_signed_test_call_makes_the_points_reads_and_never_runs_its_handler"),
    ("a test reads nothing kept", "service/app.py", "        now.kept = {}\n", "        pass\n",
     "test_service.TestCall.test_a_key_the_site_refuses_is_said"),
    ("a refused key is named", "service/app.py", "if code in (401, 403)", "if False",
     "test_service.TestCall.test_a_key_the_site_refuses_is_said"),
    ("a test call is answered only where its route matches", "service/app.py",
     '        if key is None:\n            return 404, {"error": "not found"}\n',
     '        if testcall.is_test(headers):\n            return testcall.answer("x")\n        if key is None:\n            return 404, {"error": "not found"}\n',
     "test_service.TestCall.test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404"),
]

def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s51-canary-")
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
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(lambda c: run(*c), CANARIES))
    for c, (verdict, last) in zip(CANARIES, results):
        bad += verdict != "RED"
        print(f"{verdict:6} {c[0]} — {c[4]} — {last}")
    print(f"{len(CANARIES) - bad} of {len(CANARIES)} canaries RED")
    sys.exit(1 if bad else 0)
