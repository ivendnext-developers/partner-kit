#!/usr/bin/env python3
"""S50's canaries: each test that guards a rule, a secret or a read of the retailer must go RED when that rule is broken.
For each mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs the one test named on
the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and a Python
mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S23's
(``samples/s23_till_guard/tests/canaries.py``, by S32 and S46), copied: a defect there is a defect here.

    python3 samples/s50_required_sale_details/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R, S, M, D = "test_rules.Rules.", "test_service.", "test_manifest.ManifestTest.", "details.py"
J, P, A, B, V = "test_buyers.Judge.", "test_buyers.People.", "test_service.AccountBuyers.", "buyers.py", "service/app.py"

CANARIES = [
    ("a needed detail left empty refuses", D, "    if not gaps:\n        return {\"verdict\": \"allow\"}",
     "    if True:\n        return {\"verdict\": \"allow\"}", R + "test_a_needed_detail_left_empty_refuses_the_sale_naming_it"),
    ("a blank value counts as empty", D, 'if any(not ch.isspace() and ch not in MARKS + ZERO_WIDTH for ch in a.get("value") or "")',
     'if any(not ch.isspace() for ch in a.get("value") or "")',
     R + "test_a_blank_value_counts_as_empty"),
    ("only the rule's details are needed", D, "    return [d for d in rule[\"details\"] if d not in filled]",
     "    return [d for d in rule[\"details\"] if not filled]", R + "test_a_detail_the_rule_does_not_name_changes_nothing"),
    ("a rule holds only at its POS Profiles", D, '    if rule["profiles"] and ctx.get("pos_profile") not in rule["profiles"]:',
     "    if False:", R + "test_a_rule_holds_only_at_its_pos_profiles"),
    ("a group takes the rule above it", D, '        if g in rules:\n            return g, rules[g]\n    return None',
     "        pass\n    return None", R + "test_a_group_with_no_rule_takes_the_nearest_rule_above_it"),
    ("the nearest rule up the tree wins", D, "key=lambda g: tree[g][0], reverse=True)", "key=lambda g: tree[g][0])",
     R + "test_the_nearest_rule_wins_and_replaces_the_one_above_it"),
    ("a group above holds the group's span", D, "above = [g for g, (l, r) in tree.items() if l < lft and rgt < r]",
     "above = [g for g, (l, r) in tree.items() if l < lft]", R + "test_a_group_with_no_rule_takes_the_nearest_rule_above_it"),
    ("a customer with no group takes the outermost rule", D,
     "above = [g for g, (l, r) in tree.items() if not any(l2 < l and r < r2 for l2, r2 in tree.values())]", "above = []",
     R + "test_a_customer_with_no_group_takes_the_outermost_rule"),
    ("a refund is never judged", D, '    if ctx["stage"] != "sale":\n        return {"verdict": "allow"}',
     '    if False:\n        return {"verdict": "allow"}', R + "test_a_refund_or_an_exchanges_returned_lines_are_never_judged"),
    ("every detail row of a rule counts", D, '            rule["details"].append(detail)', "            pass",
     "test_rules.RulesOf.test_one_rule_per_group_with_every_detail_and_profile"),
    ("a detail is named once", D, 'if isinstance(detail, str) and detail and detail not in rule["details"]:',
     "if isinstance(detail, str) and detail:", "test_rules.RulesOf.test_a_detail_repeated_by_the_join_is_kept_once"),
    ("every profile row counts", D, '            rule["profiles"].add(profile)', "            pass",
     "test_rules.RulesOf.test_one_rule_per_group_with_every_detail_and_profile"),
    ("sentences are plain", D, '.replace("<", "").replace(">", "")', "", R + "test_every_sentence_is_plain_and_at_most_140"),
    ("the refusal's budget keeps 140", D, 'names = plain(", ".join(gaps), 47)', 'names = plain(", ".join(gaps), 55)',
     R + "test_every_sentence_is_plain_and_at_most_140"),
    ("empty words fall back", D, "    if own.strip(MARKS):\n", "    if True:\n",
     R + "test_words_that_come_out_empty_fall_back_to_the_apps_own"),
    ("the marks are kept", D, "if ch.isprintable() or ch in MARKS", "if ch.isprintable()",
     R + "test_the_marks_arabic_and_persian_text_carry_are_kept"),
    ("sale details must be a list of names and text", D,
     '    elif not isinstance(attrs, list) or not all(isinstance(a, dict) and isinstance(a.get("name"), str)',
     "    elif False and all(isinstance(a, dict) and isinstance(a.get(\"name\"), str)",
     "test_rules.Context.test_a_bad_shape_is_refused_before_any_decision"),
    ("the signature is checked", "service/app.py", "if not secrets or all(details.verify(ts, sig, raw, s) for s in secrets):",
     "if not secrets:", S + "OneShop.test_the_check_takes_only_its_own_secret"),
    ("an old timestamp is refused", D, "abs((now or time.time()) - int(ts)) > SKEW_S", "False",
     S + "OneShop.test_an_old_timestamp_is_refused"),
    ("a long timestamp is refused, never parsed", D, "ts.isdigit() and len(ts) <= 12)", "ts.isdigit())",
     "test_rules.Verify.test_the_signature_and_the_time_are_checked"),
    ("the rules are kept per retailer", "service/app.py", 'return site or "", secrets, shop', 'return "-", secrets, shop',
     S + "ManyShops.test_the_rules_are_kept_per_retailer"),
    ("a new key reads the rules again", "service/app.py", 'if hit and hit[1] == key and now - hit[0] < RULES_TTL:',
     "if hit and now - hit[0] < RULES_TTL:", S + "ManyShops.test_a_new_key_reads_the_rules_again"),
    ("the rules are kept a minute", "service/app.py", 'if hit and hit[1] == key and now - hit[0] < RULES_TTL:',
     "if False:", S + "OneShop.test_the_rules_and_the_tree_are_read_with_the_apps_key_and_kept_a_minute"),
    ("the tree is read with the rules", "service/app.py", "details.tree_of(groups.result())", "details.tree_of([])",
     S + "OneShop.test_a_group_takes_the_rule_above_it_from_the_retailers_tree"),
    ("a refund reads nothing", "service/app.py", 'if ctx["stage"] != "sale":\n            return 200', 'if False:\n            return 200',
     S + "OneShop.test_a_refund_reads_nothing"),
    ("the tree down is a 503", "service/app.py", "pool.submit(self.api.tree, url, key)", "pool.submit(lambda: [])", S + "OneShop.test_the_tree_down_is_a_503_never_an_answer_from_half_the_rules"),
    ("a retailer without its key is a 503", "service/app.py", "        if not shop:\n            raise KeyRefused",
     "        if False:\n            raise KeyRefused", S + "ManyShops.test_a_retailer_without_its_integration_key_is_a_503"),
    ("a refusal by the retailer is unreadable", "service/app.py",
     'raise (KeyRefused if e.code in (401, 403) else FieldMissing if missing else ShopUnreadable)(\n                f"the retailer answered {e.code}") from None',
     "return {}", S + "ShopApi.test_a_refusal_an_error_or_a_404_is_unreadable"),
    ("a refused key is named apart", "service/app.py", "raise (KeyRefused if e.code in (401, 403) else FieldMissing if missing else ShopUnreadable)",
     "raise (FieldMissing if missing else ShopUnreadable)", S + "ShopApi.test_a_refused_key_is_named_apart_from_an_outage"),
    ("a cut answer is unreadable", "service/app.py", "except (OSError, http.client.HTTPException, ValueError) as e:",
     "except (OSError, ValueError) as e:", S + "ShopApi.test_a_cut_answer_is_unreadable"),
    ("only switched-on rules are read", "service/app.py", 'details.RULE_FIELDS, [["enabled", "=", 1]])',
     "details.RULE_FIELDS, [])", S + "ShopApi.test_reads_every_switched_on_rule_with_its_details_and_the_token"),
    ("every switched-on rule is read, not one page", "service/app.py", 'filters: list, limit: int = 0):', 'filters: list, limit: int = 20):',
     S + "ShopApi.test_reads_every_switched_on_rule_with_its_details_and_the_token"),
    ("a redirect is not followed", "service/app.py", "urllib.request.build_opener(_NoRedirect)", "urllib.request.build_opener()",
     S + "ShopApi.test_a_redirect_is_not_followed"),
    ("the function checks the signature too", "service/app.py", "    code, out = svc.handle(method, path, headers, raw)\n",
     "    code, out = (200, {'verdict': 'refuse', 'reason': 'x'}) if path != '/health' else svc.handle(method, path, headers, raw)\n",
     S + "AsAFunction.test_health_a_signed_check_either_body_form_and_a_refusal"),
    ("a renamed group keeps its rule", "manifest.json", '"value": "format:RULE-{#####}"', '"value": "field:customer_group"', M + "test_a_group_or_customer_renamed_in_desk_keeps_its_record"),
    ("a renamed customer keeps its list", "manifest.json", '"value": "format:BUYERS-{#####}"', '"value": "field:customer"', M + "test_a_group_or_customer_renamed_in_desk_keeps_its_record"),
    ("the list is headed by its customer", "manifest.json", '"title_field": "customer"', '"title_field": "buyers"', M + "test_a_group_or_customer_renamed_in_desk_keeps_its_record"),
    ("the integration role carries the prefix", "manifest.json", '"doctype": "Customer Group",\n   "role": "PP RSD Integration"', '"doctype": "Customer Group",\n   "role": "PP Integration"',
     M + "test_the_rights_the_app_and_the_clerk_are_given"),
    ("the check lets the sale go on when down", "manifest.json", '"down_answer": "allow_and_flag"', '"down_answer": "refuse"',
     M + "test_one_check_on_from_the_install_that_lets_the_sale_go_on_when_down"),
    ("the details table is never required", "manifest.json", '"options": "PP RSD Rule Detail",', '"options": "PP RSD Rule Detail",\n   "reqd": 1,',
     M + "test_one_rule_per_group_with_the_fields_the_service_reads"),
    # Account buyers
    ("a stranger loses On Account", B, "    if not found:\n", "    if False:\n", J + "test_nothing_near_is_taken"),
    ("whole texts are compared", B, 'if want in (tidy(p["buyer"]), tidy(p["number"]))]', 'if want in tidy(p["buyer"]) or want == tidy(p["number"])]', J + "test_nothing_near_is_taken"),
    ("capitals are ignored", B, "text.split()).casefold())", "text.split()))", J + "test_a_name_on_the_list_buys"),
    ("invisible marks are ignored", B, 'if unicodedata.category(ch) != "Cf")', "if ch)", J + "test_a_name_on_the_list_buys"),
    ("loose accents equal joined ones", B, 'return unicodedata.normalize("NFC", " ".join(text.split()).casefold())', 'return " ".join(text.split()).casefold()', J + "test_a_name_on_the_list_buys"),
    ("a number asks", B, '    if want != tidy(who["buyer"]):', "    if False:", J + "test_a_number_asks_the_cashier_to_compare_the_name"),
    ("nothing typed is told apart", B, "    if not want:\n", "    if False:\n", J + "test_nothing_typed_says_what_to_fill"),
    ("only the chosen detail is the buyer", B, 'if a["name"] == detail)', "if a)", J + "test_nothing_typed_says_what_to_fill"),
    ("past the last day stops", B, 'today() > who["until"]', "False", J + "test_the_last_day_is_the_last_day"),
    ("the last day itself is in", B, 'today() > who["until"]', 'today() >= who["until"]', J + "test_the_last_day_is_the_last_day"),
    ("the largest sale stops", B, 'total > who["largest"] * 10 ** exp', "False", J + "test_the_largest_sale_counts_the_whole_total"),
    ("exactly the largest sale is in", B, 'total > who["largest"] * 10 ** exp', 'total >= who["largest"] * 10 ** exp', J + "test_the_largest_sale_counts_the_whole_total"),
    ("two rows alike stop", B, "    if len(found) > 1:", "    if False:", J + "test_two_rows_alike_stop_and_a_number_tells_them_apart"),
    ("only offered methods are named", B, "    return [t for t in dict.fromkeys(ctx[\"offered_tenders\"]) if t in methods]", "    return list(methods)",
     J + "test_every_on_account_method_this_till_offers_is_left_out_and_no_other"),
    ("nothing else offered refuses", B, 'if set(methods) == set(ctx["offered_tenders"]) or', "if", J + "test_with_nothing_else_offered_it_refuses_in_the_same_words"),
    ("never a list cut short", B, " or len(methods) > EXCLUDE_MAX:", ":", J + "test_with_nothing_else_offered_it_refuses_in_the_same_words"),
    ("another customer's row is never used", B, '[r for r in rows if r.get("customer") == customer]', "list(rows)", P + "test_another_customers_row_is_never_used"),
    ("no record is not an empty one", B, "    if not mine:\n        return None\n", "", P + "test_no_record_an_empty_one_and_a_row_with_no_name"),
    ("an amount that is none is no limit lifted", B, "    if not d.is_finite():\n        raise ValueError", "    if False:\n        raise ValueError", P + "test_what_cannot_be_read_is_never_no_limit"),
    ("the rule answers first", V, 'if out != {"verdict": "allow"} or setting and not setting[0]:', 'if setting and not setting[0]:', A + "test_the_rule_answers_first"),
    ("an older site is answered as before", V, 'setting = ("", "") if not has else', "setting =", A + "test_a_site_not_updated_is_answered_as_before_and_nothing_new_is_read"),
    ("a site known to be older is not asked for its setting", V, "older = bool(hit) and hit[1] == key and not hit[3]", "older = False",
     A + "test_a_site_not_updated_is_answered_as_before_and_nothing_new_is_read"),
    ("an older site is told by its missing field", V, "        except FieldMissing:\n            return False", "        except FieldMissing:\n            return True",
     S + "ShopApi.test_a_site_without_the_field_is_not_updated"),
    ("a field left out is an older site too", V, "return not rows or details.MARK in rows[0]", "return True", S + "ShopApi.test_a_site_without_the_field_is_not_updated"),
    ("an empty setting stands when it cannot be read", V, 'return *kept, hit[2][2] if hit and hit[1] == key and not hit[2][2][0] else None', "return *kept, None",
     A + "test_a_retailer_whose_setting_was_empty_is_answered_as_before_when_it_cannot_be_read"),
    ("a setting that cannot be read is no answer", V, "            if setting is None:\n                raise ShopUnreadable", "            if setting is None:\n                return 200, out\n                raise ShopUnreadable",
     A + "test_a_needed_read_that_fails_is_no_answer_never_no_list"),
    ("a retailer without lists waits for one step", V, 'if out != {"verdict": "allow"} or setting and not setting[0]:', 'if out != {"verdict": "allow"}:',
     A + "test_with_the_setting_empty_nothing_changes_whatever_else_fails"),
    ("the lists are read again with a new key", V, "hit[2] if hit and hit[1] == key and now", "hit[2] if hit and now", S + "ManyShops.test_a_new_key_reads_the_rules_again"),
    ("another 417 is no older site", V, '.get("exc_type") == "DataError"', '.get("exc_type") != ""', S + "ShopApi.test_another_417_is_no_answer_never_an_older_site"),
    ("a customer with no list costs no read", V, "if kept and customer not in kept[1]:", "if False:", A + "test_a_customer_with_no_list_costs_no_read_once_kept"),
    ("the lists are kept a minute, no longer", V, "kept = hit[2] if hit and hit[1] == key and now - hit[0] < RULES_TTL else None", "kept = hit[2] if hit else None",
     A + "test_a_first_list_counts_within_a_minute"),
    ("one retailer's lists never answer for another", V, "            hit = self.lists.get(name)\n        kept = hit[2] if hit and hit[1] == key and", "            hit = next(iter(self.lists.values()), None)\n        kept = hit[2] if hit and",
     S + "ManyShops.test_one_retailers_lists_never_answer_for_another"),
    ("a deleted list is no list", V, "            if rows is None: ", "            if False: ", A + "test_a_list_with_no_rows_lets_nobody_buy_and_a_deleted_one_everybody"),
    ("a till with no On Account is not judged", V, "            if not offered: ", "            if False: ", A + "test_a_till_without_on_account_is_not_judged"),
    ("the store's clock comes first", V, '(store.result() if store else "") or zone', "zone", A + "test_the_last_day_counts_on_the_stores_clock_else_the_sites"),
    ("a site without a store's zone counts on its own", V, 'doc.get("time_zone") or SITE_DEFAULT_ZONE', "SITE_DEFAULT_ZONE", S + "ShopApi.test_the_reads_of_account_buyers"),
    ("the customers with a list are read by the field", V, 'prefix + " Account Buyers", "customer", [])', 'prefix + " Account Buyers", "name", [])', S + "ShopApi.test_the_reads_of_account_buyers"),
    ("only On Account methods are read", V, '[["type", "=", "On Account"]]', "[]", S + "ShopApi.test_the_reads_of_account_buyers"),
    ("one customer's list is read", V, '[["customer", "=", customer]]', "[]", S + "ShopApi.test_the_reads_of_account_buyers"),
    ("the mark is on the rule", "manifest.json", '"fieldname": "with_buyers"', '"fieldname": "with_lists"', M + "test_the_mark_an_older_site_lacks_is_on_the_rule_and_nobody_sees_it"),
    ("the clerk keeps the lists", "manifest.json", '     "role": "PP RSD Account Buyers",\n     "read": 1,\n     "write": 1,', '     "role": "PP RSD Account Buyers",\n     "read": 1,\n     "write": 0,',
     M + "test_the_rights_the_app_and_the_clerk_are_given"),
    ("a list may have no rows", "manifest.json", '"options": "PP RSD Account Buyer",', '"options": "PP RSD Account Buyer",\n     "reqd": 1,', M + "test_one_list_for_each_customer_with_the_fields_the_service_reads"),
    # the test call (X-iVendNext-Test: 1, tools/app_template/service/testcall.py): checked as a real call, never the handler
    ("a test call never reaches the handler", "service/app.py", "if testcall.is_test(headers):", "if False:",
     "test_service.TestCall.test_a_signed_test_call_makes_the_points_reads_and_never_runs_its_handler"),
    ("a test reads nothing kept", "service/app.py", "        now.kept = {}\n", "        pass\n",
     "test_service.TestCall.test_a_key_the_site_refuses_is_said"),
    ("a refused key is named", "service/app.py", "if e.code in (401, 403)", "if False",
     "test_service.TestCall.test_a_key_the_site_refuses_is_said"),
    ("the buyers' lists are read too", 'service/app.py', '        if setting[0]:\n            with', '        if False:\n            with',
     "test_service.TestCallWithBuyers.test_each_right_taken_away_is_said"),
    ("a test call is answered only where its route matches", "service/app.py",
     '        if path != ROUTE:\n            return 404, {"error": "not found"}\n',
     '        if testcall.is_test(headers):\n            return testcall.answer("x")\n        if path != ROUTE:\n            return 404, {"error": "not found"}\n',
     "test_service.TestCall.test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404"),
]

def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s50-canary-")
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
    for c in CANARIES:
        verdict, last = run(*c)
        bad += verdict != "RED"
        print(f"{verdict:6} {c[0]} — {c[4]} — {last}")
    print(f"{len(CANARIES) - bad} of {len(CANARIES)} canaries RED")
    sys.exit(1 if bad else 0)
