#!/usr/bin/env python3
"""S67's canaries: each test that guards the press's signature and reason, the till's records read as events (refunds,
the no-receipt mark, void lines, manual discounts, typed prices, a manager's answer, a redemption), an event written
once, the window, a rule's count and amount, a score added once, a new case counting only what came after the last
close, an open case gathering its subject's events, a late clip landing on its sale's case, an edit in Desk never
written over, and the closed stamp, must go RED when that check is removed. For each mutation this copies the sample
(and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else
BROKEN), applies ONE change (the anchor must match exactly once, and a Python mutant must compile), runs the test
again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S66's: a defect here is a defect
there.

    python3 samples/s67_loss_prevention/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R = "service/app.py", "lpc.py"
T = "test_service."
RU = "test_rules."

CANARIES = [
    # the press
    ("the press's signature is checked", R, "    if not hmac.compare_digest(want, sig.encode()):\n        return \"the signature does not match\"",
     "    if False:\n        return \"the signature does not match\"", RU + "PressTest.test_a_press_is_checked_over_its_raw_bytes_and_its_time"),
    ("the press's time is checked", R, "abs((now or time.time()) - int(ts)) > SKEW_S", "False",
     RU + "PressTest.test_a_press_is_checked_over_its_raw_bytes_and_its_time"),
    ("a press names a sale", R, 'recs[0].get("doctype") != "POS Invoice"', "False",
     RU + "PressTest.test_a_press_names_one_sale_and_carries_the_inputs"),
    ("a press needs a reason", S, "        if len(why) < 3:", "        if False:", T + "PressTest.test_a_press_needs_a_reason_and_a_signature"),
    ("a second sale joins the open case", S, '["status", "!=", lpc.CLOSED]], order_by="creation desc", limit=1)',
     '["status", "=", "never"]], order_by="creation desc", limit=1)',
     T + "PressTest.test_the_same_press_twice_makes_one_event_and_a_second_sale_joins_the_open_case"),
    ("a sale is asked for by its fields", S, 'found = door.rows("POS Invoice", SALE, [["name", "=", name]])', 'found = [door.doc("POS Invoice", name)]',
     T + "PressTest.test_open_a_case_asks_for_the_named_fields_alone"),
    ("a sale that is gone is said", S, "        if not found:\n            return lpc.message(GONE", "        if False:\n            return lpc.message(GONE",
     T + "PressTest.test_a_missing_sale_and_a_refused_read_answer_in_words"),
    # the till's records
    ("a return with no receipt is marked", R, '    if not sale.get("return_against"):\n        out.append', "    if False:\n        out.append",
     RU + "TillEventsTest.test_a_return_is_a_refund_and_one_with_no_receipt_is_both"),
    ("a void line is read from the remark", R, "        if not m:\n            continue", "        if True:\n            continue",
     RU + "TillEventsTest.test_each_void_line_in_the_remark_is_one_event_with_its_list_amount"),
    ("a basket promotion is no manual discount", R, '    total = abs(money(sale.get("discount_amount"))) if stamped else ZERO',
     '    total = abs(money(sale.get("discount_amount")))\n    stamped = stamped or total > 0',
     RU + "TillEventsTest.test_a_basket_promotion_is_no_manual_discount"),
    ("a return's clawback is no redemption", R, ' or (sale and sale.get("is_return")):', ":",
     RU + "TillEventsTest.test_only_points_taken_out_on_a_sale_are_a_redemption"),
    ("a void line in another language is read", R, 'VOID_LINE = re.compile(r"^[^:×,،\\n]{1,30}?', 'VOID_LINE = re.compile(r"^Void',
     RU + "TillEventsTest.test_a_void_line_is_read_in_the_cashiers_language_and_with_an_open_price"),
    ("an item coming back, taken off, is no void", R, 'VOID_LINE = re.compile(r"^[^:×,،\\n]{1,30}?', 'VOID_LINE = re.compile(r"^[^:×\\n]{1,30}?',
     RU + "TillEventsTest.test_an_item_coming_back_that_is_taken_off_the_basket_is_no_void"),
    ("only a till day's offline approval is read", S, '[["reference_doctype", "=", "POS Opening Entry"], ["modified", ">=", start]])',
     '[["modified", ">=", start]])', T + "PassTest.test_voids_discounts_typed_prices_approvals_and_redemptions_are_read"),
    ("a store's own cash customer is no customer", S, ' | self.store_walk_ins(door)\n', "\n",
     T + "PassTest.test_a_sale_on_a_stores_own_cash_customer_names_no_customer"),
    ("a site not updated is read as before", S, "            if e.code != 403:\n                raise\n            return set()", "            raise",
     T + "PassTest.test_a_site_not_updated_is_read_as_before_and_a_slow_one_stops_the_pass"),
    ("a slow site is not a site with no walk-ins", S, "            if e.code != 403:\n                raise\n            return set()", "            return set()",
     T + "PassTest.test_a_site_not_updated_is_read_as_before_and_a_slow_one_stops_the_pass"),
    ("Open a case asks the stores too", S, '            nobody |= self.store_walk_ins(door, sale["customer"])', "            pass",
     T + "PressTest.test_open_a_case_on_a_stores_own_cash_customers_sale_names_no_customer"),
    ("a walk-in customer is no customer", R, '    return dict(sale, customer="") if sale.get("customer") in walk_ins else sale',
     "    return sale", T + "PassTest.test_a_walk_in_sale_names_no_customer"),
    ("each kind reads from its own newest event", S, '[["source", "=", lpc.TILL], ["kind", "=", kind],',
     '[["source", "=", lpc.TILL],', T + "PassTest.test_a_rule_switched_on_mid_day_reads_its_kind_from_a_day_back"),
    ("one refused event never stops the pass", S, '                failed[e["event_key"]] = str(err)', "                raise",
     T + "PassTest.test_one_refused_event_never_stops_the_rest"),
    ("a rule's From counts only that system", S, '            if rule.get("source"):\n                f.append(["source", "=", rule["source"]])\n            if rule.get("store"):\n                f.append(["store", "=", rule["store"]])\n            groups',
     "            groups", T + "OutsideTest.test_an_eas_rule_never_scores_an_open_store_case_on_cctv_events"),
    ("a rule for one store counts that store only", S, '            if rule.get("store"):\n                f.append(["store", "=", rule["store"]])\n            groups',
     "            groups", T + "PassTest.test_a_rule_for_one_store_never_scores_an_open_case_from_another_store"),
    ("a store case gathers nothing more", S, '            if per == "Store" or not hours:', "            if not hours:",
     T + "PassTest.test_a_store_case_gathers_no_other_events_and_a_till_case_only_its_kinds"),
    ("a rule's owner reaches its open case", R, '        if not self.owner and rule.get("cases_go_to"):      # an owner set on the rule later reaches its open case',
     "        if False:", RU + "RuleTest.test_an_owner_set_on_the_rule_later_reaches_its_open_case"),
    ("the second press answers", S, "            if e.kind not in TWICE:\n                raise\n            made = door.rows",
     "            raise\n            made = door.rows",
     T + "PressTest.test_the_same_press_twice_makes_one_event_and_a_second_sale_joins_the_open_case"),
    ("a manual line discount counts", R, "        total += abs(money(ln.get(\"discount_amount\"))) * abs(money(ln.get(\"qty\")) or Decimal(1))",
     "        pass", RU + "TillEventsTest.test_a_manual_discount_counts_the_cashiers_sale_discount_and_the_lines_marked_by_hand"),
    ("only the lines marked by hand count", S, 'self.sales_with_lines(door, "custom_discount_source", "Manual Discount", start,',
     'self.sales_with_lines(door, "custom_discount_source", "Promotion Discount", start,',
     T + "PassTest.test_voids_discounts_typed_prices_approvals_and_redemptions_are_read"),
    ("a typed price counts what it took off", R, "        if cut > 0:", "        if True:",
     RU + "TillEventsTest.test_a_typed_price_counts_what_it_took_off_the_list"),
    ("only a manager's answer is an approval", R, '    if row.get("status") not in RESOLVED:\n        return None', "    if False:\n        return None",
     RU + "TillEventsTest.test_only_a_managers_answer_is_an_approval_event"),
    ("only points taken out are a redemption", R, "    if points >= 0 or not", "    if False or not",
     RU + "TillEventsTest.test_only_points_taken_out_on_a_sale_are_a_redemption"),
    # the pass
    ("an event is written once", S, "        for e in sorted((e for k, e in found.items() if k not in have),",
     "        for e in sorted((e for k, e in found.items()),", T + "PassTest.test_a_second_pass_writes_nothing_twice"),
    ("only watched kinds are read", S, "        for kind in [k for k in lpc.READ_KINDS if k in kinds]:", "        for kind in lpc.READ_KINDS:",
     T + "PassTest.test_only_kinds_an_enabled_rule_watches_are_read"),
    ("the pass reads from its newest event on", R, "    return fmt(max(start, floor))", "    return fmt(floor)",
     RU + "RuleTest.test_the_pass_reads_from_an_hour_behind_its_newest_event_never_more_than_26_hours_back"),
    ("a rule's count is met", R, '    return count >= int(rule.get("at_least") or 1) and', "    return True and",
     RU + "RuleTest.test_a_rule_is_met_at_its_count_and_amount"),
    ("a rule's amount is met", R, 'and money(total) >= money(rule.get("amount_at_least"))', "and True",
     RU + "RuleTest.test_a_rule_is_met_at_its_count_and_amount"),
    ("the window bounds the count", R, "    return fmt(now - datetime.timedelta(hours=int(hours or 0)))",
     '    return "2000-01-01 00:00:00"', T + "PassTest.test_events_outside_the_window_do_not_count"),
    ("a rule scores a case once", R, '        if rule["name"] in self.rules:\n            return False', "        if False:\n            return False",
     RU + "RuleTest.test_a_case_scores_each_rule_once_and_holds_each_event_once"),
    ("a case holds an event once", R, '            if e["name"] in self.have:\n                continue', "            if False:\n                continue",
     RU + "RuleTest.test_a_case_scores_each_rule_once_and_holds_each_event_once"),
    ("a new case counts only what came after the close", S, "                events = lpc.after_close(events, closed.get((rule[\"per\"], value)))   # never a closed case's events",
     "                pass", T + "CloseTest.test_a_closed_case_is_stamped_and_a_new_one_counts_only_what_came_after"),
    ("an open case gathers its subject's events", S, "            case.add(lpc.after_close(got, closed.get((per, value))))",
     "            pass", T + "PassTest.test_three_refunds_and_a_no_sale_open_in_one_shift_open_one_case_with_all_four"),
    ("a late clip lands on its sale's case", S, '                if any(r.get("sale") == e["sale"] for r in case.rows):', "                if False:",
     T + "OutsideTest.test_a_late_clip_for_a_sale_lands_even_outside_the_window"),
    ("an outside event gets its sale's cashier", S, '            if v:\n                door.update(lpc.EVENT, r["name"], v)', "            if False:\n                door.update(lpc.EVENT, r[\"name\"], v)",
     T + "OutsideTest.test_an_outside_event_naming_a_sale_gets_its_cashier_and_lands_on_the_open_case_with_its_clip"),
    ("an edit in Desk is never written over", R, '            out["modified"] = self.doc.get("modified")', "            pass",
     T + "CloseTest.test_an_edit_in_desk_meanwhile_is_never_written_over"),
    ("a closed case is stamped with its close", S, '{"closed_at": str(r["modified"])[:19], "modified": r["modified"]}',
     '{"closed_at": lpc.fmt(now), "modified": r["modified"]}', T + "CloseTest.test_a_closed_case_is_stamped_and_a_new_one_counts_only_what_came_after"),
]

def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s67-canary-")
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
