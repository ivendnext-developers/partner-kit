#!/usr/bin/env python3
"""S67's canaries: each test that guards the press's signature and reason, the till's records read as events (refunds,
the no-receipt mark, void lines, manual discounts, typed prices, a manager's answer, a redemption), an event written
once, the window, a rule's count and amount, a score added once, a new case counting only what came after the last
close, an order counted when it is placed, a voided sale counted once, a stock loss read, put right and left out, an open case gathering its subject's events, a late clip landing on its sale's case, an edit in Desk never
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
S, R, M = "service/app.py", "lpc.py", "manifest.json"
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
    ("a return with no receipt is marked", R, '    if not against and mode != PAY_BACK:\n        out.append', "    if False:\n        out.append",
     RU + "TillEventsTest.test_a_return_is_a_refund_and_one_with_no_receipt_is_both"),
    ("goods taken back with no sale are read", S, "            back += [(s, lines) for s, lines in self.sales_with_lines(door, \"transaction_mode\", lpc.ITEM_RETURN, start, [\"amount\"])\n                     if not s.get(\"is_return\")]\n", "",
     T + "MoneyBackTest.test_refunds_with_no_sale_at_one_till_open_a_case"),
    ("money paid back on an order is read", S, "            if kind == lpc.REFUND:\n                back += ", "            if False:\n                back += ",
     T + "MoneyBackTest.test_money_given_back_each_way_counts_once"),
    ("money taken in on an order is no refund", S, ', ["paid_amount", "<", 0]])]', "])]", T + "MoneyBackTest.test_money_given_back_each_way_counts_once"),
    ("a canceled order counts what was paid back", R, "    if canceled or mode == PAY_BACK:", "    if mode == PAY_BACK:", RU + "TillEventsTest.test_a_canceled_order_counts_what_was_paid_back"),
    ("an order canceled with nothing paid is no refund", R, "        if not amount:\n            return []\n", "", RU + "TillEventsTest.test_a_canceled_order_counts_what_was_paid_back"),
    ("beside goods bought, the goods taken back count", R, "    elif lines:\n        goods", "    elif False:\n        goods", RU + "TillEventsTest.test_goods_taken_back_with_no_sale_are_a_refund_without_receipt"),
    ("a plan's fee is not paid back", R, 'abs(money(sale.get("paid_amount")))', 'abs(money(sale.get("custom_ar_payment_total")))', RU + "TillEventsTest.test_a_canceled_order_counts_what_was_paid_back"),
    ("goods taken back alone count with their tax", R, "max(goods, back) if mode == ITEM_RETURN else goods", "goods", RU + "TillEventsTest.test_goods_taken_back_with_no_sale_are_a_refund_without_receipt"),
    ("a case closed as old as the rule stays closed", S, "max(hours, lpc.EVIDENCE_H_MAX) + 24)", "max(hours, lpc.EVIDENCE_H_MAX))", T + "NightTest.test_a_case_closed_as_old_as_the_rule_never_opens_again_on_the_same_loss"),
    ("money paid back on an order is never without receipt", R, "    if not against and mode != PAY_BACK:", "    if not against:", RU + "TillEventsTest.test_money_paid_back_on_an_order_is_a_refund_and_never_without_receipt"),
    ("a rule on stock losses counts whole days", R, "    if rule.get(\"kind\") in STOCK_KINDS:\n        return f", "    if False:\n        return f", T + "NightTest.test_a_rule_of_a_shift_counts_the_write_off_of_the_day_before"),
    ("an outside system reads no event", M, '"role": "PP LPC Outside System",\n     "read": 0', '"role": "PP LPC Outside System",\n     "read": 1', "test_manifest.ManifestTest.test_an_outside_system_creates_events_and_reads_none"),
    ("an owner picked later is written to", M, '"event": "Value Change"', '"event": "New"', "test_manifest.ManifestTest.test_the_owner_of_a_case_is_written_to_when_it_opens_and_when_they_are_picked_later"),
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
    ("a rule's From counts only that system", S, '                 ["at", ">=", lpc.rule_start(rule, now)]]\n            if rule.get("source"):',
     '                 ["at", ">=", lpc.rule_start(rule, now)]]\n            if False:', T + "OutsideTest.test_an_eas_rule_never_scores_an_open_store_case_on_cctv_events"),
    ("a rule for one store counts that store only", S, '            if rule.get("store"):\n                f.append(["store", "=", rule["store"]])\n            if rule["kind"] in',
     '            if rule["kind"] in', T + "PassTest.test_a_rule_for_one_store_never_scores_an_open_case_from_another_store"),
    ("a store case gathers nothing more", S, '            if per == "Store" or not hours:', "            if not hours:",
     T + "PassTest.test_a_store_case_gathers_no_other_events_and_a_till_case_only_its_kinds"),
    ("a rule's owner reaches its open case", R, '        if not self.owner and rule.get("cases_go_to"):      # an owner set on the rule later reaches its open case',
     "        if False:", RU + "RuleTest.test_an_owner_set_on_the_rule_later_reaches_its_open_case"),
    ("the second press answers", S, "            if e.kind not in TWICE:\n                raise\n            made = door.rows",
     "            raise\n            made = door.rows",
     T + "PressTest.test_the_same_press_twice_makes_one_event_and_a_second_sale_joins_the_open_case"),
    ("a manual line discount counts", R, "    total += _more(fresh, lines, had, _off_line)\n", "", RU + "TillEventsTest.test_a_manual_discount_counts_the_cashiers_sale_discount_and_the_lines_marked_by_hand"),
    ("only the lines marked by hand count", S, 'marked = ("custom_discount_source", "Manual Discount",', 'marked = ("custom_discount_source", "Promotion Discount",',
     T + "PassTest.test_voids_discounts_typed_prices_approvals_and_redemptions_are_read"),
    ("a typed price counts what it took off", R, ' if cut > 0 else ZERO', "",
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

CANARIES += [
    # an order counts once
    ("an order's hand-over is no second discount", S, "for s, lines in sales if not lpc.handed_over(s)]", "for s, lines in sales]",
     T + "OrderTest.test_an_order_changed_handed_over_and_canceled_counts_what_was_given_once"),
    ("a changed order counts what is new", R, '    return [ln for ln in lines if (ln.get("item_code"), figure(ln)) not in had]', "    return lines",
     RU + "TillEventsTest.test_an_order_counts_when_it_is_placed_and_its_change_only_for_what_is_new"),
    ("a changed discount counts the difference", R, "        total += max(now - was, ZERO)", "        total += now",
     RU + "TillEventsTest.test_an_order_counts_when_it_is_placed_and_its_change_only_for_what_is_new"),
    ("a whole-sale discount kept counts once", R, " and _stamp(sale) != _stamp(was)", "",
     RU + "TillEventsTest.test_a_whole_sale_discount_kept_on_a_changed_order_counts_once"),
    ("a return of a typed price is no typed price", S, '                     if not (s.get("is_return") and s.get("return_against"))]', "                     ]",
     T + "OrderTest.test_an_order_changed_handed_over_and_canceled_counts_what_was_given_once"),
    # sales voided whole, reprints, comps, points
    ("a void kept and approved is one event", R, 'f"Retail Override Request/{r[\'name\']}" if r else f"POS Invoice/{d[\'name\']}/sale-voided"',
     'f"POS Invoice/{d[\'name\']}/sale-voided"', T + "VoidedTest.test_an_approval_counted_before_the_rule_was_on_stays_one_event"),
    ("an approval naming a sale is not a second void", R, '        if r.get("consumed_invoice"):\n            continue', "        if False:\n            continue",
     T + "VoidedTest.test_an_approval_whose_sale_was_not_read_yet_waits"),
    ("a kept void with more reasons is one", R, '        if r["name"] not in out or r.get("reason_type") == "Void Sale":', "        if True:\n            r = dict(r, reason_type='')",
     T + "VoidedTest.test_each_sale_voided_whole_is_one_event_whatever_it_left_behind"),
    ("a sale on hold is no void", S, 'KEPT_VOID = [["docstatus", "=", 0], ["custom_void_transaction", "=", 1]]', 'KEPT_VOID = [["docstatus", "=", 0]]',
     T + "VoidedTest.test_items_taken_off_before_the_whole_sale_was_voided_are_voids_and_a_sale_on_hold_has_none"),
    ("an approval with a kind of its own is counted there", S, "if not lpc.is_own_kind(r, kinds) and (e", "if (e",
     T + "VoidedTest.test_reprints_and_comps_leave_the_managers_approvals_only_while_a_rule_asks_for_them"),
    ("a quantity is never money", R, '    if row.get("capability") in A_QUANTITY:', "    if False:", RU + "TillEventsTest.test_a_quantity_is_never_money"),
    ("a jam is no reprint", R, "JAM_MIN = 30 ", "JAM_MIN = 0 ",
     RU + "TillEventsTest.test_a_receipt_printed_again_counts_once_a_day_for_each_person_and_never_for_a_jam"),
    ("points a return gives back are not earned", R, 'or not sale or sale.get("is_return") \\', "or not sale \\",
     RU + "TillEventsTest.test_only_points_a_sale_earned_are_earned"),
    ("points earned are no evidence on a cashier", S, 'got = [e for e in got if e.get("kind") != lpc.EARNED]', "pass",
     T + "VoidedTest.test_an_open_cashiers_case_gathers_no_points_her_customers_earned"),
    ("a referral's bonus is nobody's own", R, ' \\\n            or row["customer"] != sale.get("customer"):', ":",
     RU + "TillEventsTest.test_only_points_a_sale_earned_are_earned"),
    ("a walk-in customer earns no points", S, 'if r.get("customer") not in walk_ins and ', "if ",
     T + "VoidedTest.test_points_earned_are_read_for_named_customers_alone"),
    # the night
    ("ingredients are no loss", R, 'not INGREDIENTS.match(entry.get("remarks") or "") and ', "", T + "NightTest.test_the_months_counts_and_write_offs_become_events_by_store_and_reason"),
    ("a repair's parts are no loss", R, 'and not entry.get("repair") ', "", T + "NightTest.test_the_months_counts_and_write_offs_become_events_by_store_and_reason"),
    ("a ticked type is no loss", R, 'entry.get("stock_entry_type") not in not_losses', "True", T + "NightTest.test_the_months_counts_and_write_offs_become_events_by_store_and_reason"),
    ("a price put right is no count", S, '[COUNT_LINE, "quantity_difference", "not in", ["0", "0.0", "-0.0"]],', "",
     T + "NightTest.test_the_months_counts_and_write_offs_become_events_by_store_and_reason"),
    ("the typed price is the line's own", R, ' or money(line.get("price_list_rate"))', "",
     RU + "TillEventsTest.test_the_typed_price_is_the_lines_own_price_on_a_till_of_today"),
    ("the pass asks for the line's own price", S, '"custom_mpos_typed_rate", "price_list_rate", "qty"]', '"custom_mpos_typed_rate", "qty"]',
     T + "PassTest.test_voids_discounts_typed_prices_approvals_and_redemptions_are_read"),
    ("one refused loss never stops the night", S, "                    failed.append(str(e))", "                    raise",
     T + "NightTest.test_one_refused_loss_never_stops_the_night"),
    ("an opening stock is no count", S, '["purpose", "=", STOCK_COUNT], ', "", T + "NightTest.test_the_months_counts_and_write_offs_become_events_by_store_and_reason"),
    ("a returns store's loss is its store's", R, "    return next(iter(own)) if len(own) == 1 else store", "    return store",
     RU + "StockTest.test_a_loss_in_a_returns_store_belongs_to_the_one_store_that_names_it"),
    ("the night waits for two o'clock", S, "        if now.hour < lpc.NIGHT_FROM:", "        if False:", T + "NightTest.test_the_stock_is_read_once_a_day_from_two_in_the_morning"),
    ("the stock is read once a day", S, "        return due\n", "        return True\n", T + "NightTest.test_the_stock_is_read_once_a_day_from_two_in_the_morning"),
    ("a value that moved is put right", R, "        if change:\n            moved.append", "        if False:\n            moved.append",
     T + "NightTest.test_the_next_night_puts_right_what_moved_and_a_canceled_one_counts_no_more"),
    ("a canceled write-off counts for no rule", S, '            if rule["kind"] in lpc.STOCK_KINDS:\n', "            if False:\n",
     T + "NightTest.test_the_next_night_puts_right_what_moved_and_a_canceled_one_counts_no_more"),
    ("a canceled write-off is on no case", S, "            if kind in lpc.STOCK_KINDS: ", "            if False: ",
     T + "NightTest.test_the_next_night_puts_right_what_moved_and_a_canceled_one_counts_no_more"),
    ("a site not updated reads no stock", S, "                return {}\n            out = self.night", "                pass\n            out = self.night",
     T + "NightTest.test_a_site_not_updated_reads_no_stock_and_goes_on"),
    ("a refused stock read stops nothing else", S, '            return {"stock": {"error": str(e)}}', "            raise",
     T + "NightTest.test_a_refused_read_of_the_stock_never_stops_the_tills_events_and_is_tried_again"),
    ("a pass out of time stops writing", S, '            if time.monotonic() > deadline:\n                failed["the time', '            if False:\n                failed["the time',
     T + "PassTest.test_a_pass_out_of_time_leaves_the_rest_to_the_next_and_still_scores"),
    ("a loss read after the close counts", R, '"creation" if e.get("kind") in STOCK_KINDS else "at"', '"at"',
     T + "NightTest.test_a_loss_booked_before_a_stores_case_was_closed_and_read_after_counts_for_a_new_one"),
    ("a night cut short goes on", S, "            if wrote < len(jobs):\n                return dict(out, done=False)\n", "",
     T + "NightTest.test_a_night_that_runs_out_of_time_goes_on_at_the_next_pass"),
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
