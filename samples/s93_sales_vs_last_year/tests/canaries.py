#!/usr/bin/env python3
"""S93's canaries: each check that guards what counts as a sale, which months are compared, whose stores are read and what a press may
write must go RED when that check is removed. For each mutation this copies the sample (and the kit folders it uses) to a temporary
folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly
once, and a Python mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner
is S75's: a defect here is a defect there.

    python3 samples/s93_sales_vs_last_year/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, J = "service/app.py", "svl.py", "manifest.json"
C, B, L, T = ("test_service." + c for c in ("CountsTest.", "BothYearsTest.", "LimitsTest.", "TimeTest."))
MO, HE, PL, SP, PR = ("test_core." + c for c in ("MonthsTest.", "HeldTest.", "PlaceTest.", "SpansTest.", "PressTest."))
M = "test_manifest.ManifestTest."

CANARIES = [
    ("an order when it is placed", R, 'NOT_SOLD = ("Order", "Delivery", "Quotation")', 'NOT_SOLD = ("Delivery", "Quotation")', C + "test_an_order_counts_when_it_is_billed_never_when_it_is_placed"),
    ("an order's hand-over", R, 'NOT_SOLD = ("Order", "Delivery", "Quotation")', 'NOT_SOLD = ("Order", "Quotation")', C + "test_an_order_counts_when_it_is_billed_never_when_it_is_placed"),
    ("a day close's invoice", S, ', ["is_consolidated", "=", 0]', "", C + "test_an_order_counts_when_it_is_billed_never_when_it_is_placed"),
    ("an opening balance", S, ', ["is_opening", "!=", "Yes"]]', "]", C + "test_an_opening_balance_is_no_sale"),
    ("another store's old rows", S, "if at.whole and at.only_company else", "if at.only_company else", C + "test_a_till_of_the_store_asked_for_alone"),
    ("the company's own currency", S, 'if c.get("name") == at.company)', "if True)", C + "test_another_companys_sales_and_stores_are_not_its_own"),
    ("a day that sold only a gift", R, "        for d in every:\n            n = days.get(d, 0)\n", "        for d in every:\n            n = days.get(d, 0)\n            if not n:\n                continue\n", C + "test_a_day_that_sold_only_a_gift_counts_in_two_months_as_in_one"),
    ("both systems at one store", R, "{m for m, _ in totals.old.keys() & totals.own.keys()}", "totals.months(totals.old) & totals.months(totals.own)", B + "test_two_stores_that_changed_a_month_apart_are_no_wrong_file"),
    ("a year before that starts late", R, "    if part:", "    if False:", B + "test_a_year_before_that_starts_late_in_its_month_says_so"),
    ("each retailer the time one may take", S, "min(t.rest(), RETAILER_S + PASS_READ_S)", "t.rest() / len(sites)", T + "test_with_many_retailers_a_long_one_still_ends"),
    ("a draft sale", S, 'return [["docstatus", "=", 1], ["company", "=", at.company], ["transaction_mode"', 'return [["company", "=", at.company], ["transaction_mode"', C + "test_an_order_counts_when_it_is_billed_never_when_it_is_placed"),
    ("a cancelled invoice", S, 'return [["docstatus", "=", 1], ["company", "=", at.company], ["is_consolidated"', 'return [["company", "=", at.company], ["is_consolidated"', C + "test_an_order_counts_when_it_is_billed_never_when_it_is_placed"),
    ("another company's till", S, '["company", "=", at.company], ["transaction_mode"', '["transaction_mode"', C + "test_another_companys_sales_and_stores_are_not_its_own"),
    ("another company's old rows", S, "if at.whole and at.only_company else", "if at.whole else", C + "test_another_companys_sales_and_stores_are_not_its_own"),
    ("nothing sold shows no line", R, "        if not any(round(x, 4) for x in s):", "        if False:", C + "test_a_swap_at_the_same_price_and_a_gift_count_their_pieces_and_a_payment_on_account_nothing"),
    ("a gift's pieces", R, "        if not any(round(x, 4) for x in s):", "        if not s[1] and not s[3]:", C + "test_a_swap_at_the_same_price_and_a_gift_count_their_pieces_and_a_payment_on_account_nothing"),
    ("a credit note takes its invoice's store", R, 's = text(r.get("store")) or text(r.get("against_store"))', 's = text(r.get("store"))', C + "test_a_credit_note_with_no_store_takes_its_invoices_and_one_with_none_is_the_whole_companys"),
    ("no store is the whole company's alone", R, "(NO_STORE if self.whole and not s else None)", "(NO_STORE if not s else None)", PL + "test_an_invoice_that_names_no_store_is_the_whole_companys_alone"),
    ("the tills of the stores asked for", R, 'and (whole or text(p.get("warehouse")) in stores)}', "}", C + "test_a_till_of_the_store_asked_for_alone"),
    ("a group brings the stores under it", R, 'under(own, ask.store, "parent_warehouse")', "{ask.store}", C + "test_a_till_of_the_store_asked_for_alone"),
    ("the company's top group is the whole company", R, ' and not text(top.get("parent_warehouse"))', "", PL + "test_a_store_a_group_and_the_whole_company"),
    ("the old rows are added", S, "        if ask.lines:\n            bucket", "        if False:\n            bucket", B + "test_the_month_of_the_change_is_both_systems_together_and_is_named"),
    ("an old code in small letters", R, "return str(code or \"\").strip().casefold()", "return str(code or \"\").strip()", B + "test_an_old_code_with_no_item_counts_and_is_named_and_one_in_small_letters_is_the_item"),
    ("an old code that is no item is named", R, "    if unknown:", "    if False:", B + "test_an_old_code_with_no_item_counts_and_is_named_and_one_in_small_letters_is_the_item"),
    ("the item group", R, 'if groups is not None and (item or {}).get("item_group") not in groups:', "if False:", B + "test_under_an_item_group_the_old_codes_with_no_item_are_left_out_and_said"),
    ("the groups under it", S, 'svl.under(groups, ask.item_group, "parent_item_group")', "{ask.item_group}", B + "test_under_an_item_group_the_old_codes_with_no_item_are_left_out_and_said"),
    ("the month of the change is named", R, "    if both:", "    if False:", B + "test_the_month_of_the_change_is_both_systems_together_and_is_named"),
    ("month by month", R, "for s in totals.stores(m) ^ totals.stores(year_before(m)):", "for s in {x for k in months for x in totals.stores(k)} ^ {x for k in was for x in totals.stores(k)}:", B + "test_a_store_whose_old_rows_begin_late_is_named_with_its_months"),
    ("each store's own part month", R, "(m, s) not in totals.old and", "m not in old and", B + "test_a_year_before_that_starts_late_in_its_month_says_so"),
    ("this year's part month too", R, "if m in {*months, *was} and (m, s)", "if m in was and (m, s)", B + "test_the_first_month_after_the_change_says_it_is_a_part"),
    ("a store in one year only", R, "    if one:", "    if False:", B + "test_a_store_that_sold_in_one_year_only_is_named"),
    ("the largest fall first", R, 'lines.sort(key=lambda r: (r["change"], r["line_name"]', 'lines.sort(key=lambda r: (-r["change"], r["line_name"]', B + "test_the_largest_fall_comes_first_and_the_notes"),
    ("no percent on nothing", R, '"has_change_pct": int(before > 0)', '"has_change_pct": 1', B + "test_the_largest_fall_comes_first_and_the_notes"),
    ("by month, each sale in its own", S, "if month in months:", "if True:", B + "test_months_that_cannot_be_compared_are_on_neither_side"),
    ("a month with nothing a year before", R, "if year_before(m) not in held]", "if False]", HE + "test_months_with_no_year_before_or_not_over_are_left_out_and_named"),
    ("a month with no sales now", R, "if m not in held and m not in no_before]", "if False]", HE + "test_a_month_with_no_sales_now_is_left_out_too"),
    ("a month that is not over", R, "    late = [m for m in ask.months if m > over]\n    rest = [m for m in ask.months if m <= over]", "    late = []\n    rest = ask.months", HE + "test_months_with_no_year_before_or_not_over_are_left_out_and_named"),
    ("over from the 2nd", R, "month_on(today - datetime.timedelta(days=1), -1)", "month_on(today, -1)", MO + "test_a_month_is_over_from_the_2nd_of_the_next_one"),
    ("twelve months at most", R, "    if n > MONTHS_MAX:", "    if n > 99:", MO + "test_what_cannot_be_asked_is_said_in_words"),
    ("no read of more sales than it may take", R, "if joined and last[2] + n <= most:", "if joined:", SP + "test_no_read_takes_more_sales_than_it_may_and_no_day_is_lost_or_read_twice"),
    ("a left-out month inside a run", R, "month_on(last[1], 1) >= m", "True", SP + "test_a_left_out_month_is_never_inside_a_run_and_a_huge_day_stands_alone"),
    ("a thousand lines", R, "    if len(lines) > LINES_MAX:", "    if False:", L + "test_a_thousand_lines_at_most_and_the_others_in_one"),
    ("the address's length", S, "        if size + w > CHUNK_BYTES:", "        if not out or size + w > 9000:", L + "test_every_address_stays_under_the_sites_limit"),
    ("the pages after the first", S, "            if len(rows) < ITEM_PAGE:", "            if True:", L + "test_a_long_item_list_is_read_a_page_at_a_time"),
    ("a press's reads end in time", S, "Clock(READ_BUDGET_S, READ_S, self.clock)", "Clock(None, READ_S, self.clock)", T + "test_a_press_too_large_reads_working_and_the_pass_finishes_it"),
    ("the older figures go", S, '"working_until": None, "lines": [], ', '"working_until": None, ', T + "test_a_press_too_large_reads_working_and_the_pass_finishes_it"),
    ("the pass takes what is Working alone", S, '[["status", "=", svl.WORKING]]', "[]", T + "test_a_press_too_large_reads_working_and_the_pass_finishes_it"),
    ("a press leaves the pass's work alone", S, "        if self.held(doc):\n            return BUSY", "        if False:\n            return BUSY", T + "test_a_press_while_the_pass_works_says_so"),
    ("the hold ends", S, ' and svl.num(doc.get("working_until")) > self.now()', ' and bool(doc.get("working_until"))', T + "test_a_pass_cut_off_lets_go_after_its_time"),
    ("too much is said", S, "out, done = TOO_MUCH if _late(e) else", "out, done = SLOW if _late(e) else", T + "test_longer_than_one_may_take_says_what_to_choose"),
    ("a short share is no verdict", S, "(_late(e) and not full and t.rest() <= 0)", "False", T + "test_a_short_share_of_the_pass_is_no_verdict"),
    ("a site being updated", S, "if e.code in RETRY or", "if", T + "test_a_site_being_updated_is_tried_again_and_a_refusal_is_said"),
    ("nothing written over a change", S, ', **body, "modified": doc.get("modified")}', ", **body}", T + "test_changed_while_it_was_worked_out_nothing_is_written_over"),
    ("the signature", S, "if not secrets or all(svl.verify(", "if not secrets or False and all(svl.verify(", T + "test_the_press_over_the_door"),
    ("a stale press", R, "abs((now or time.time()) - int(ts)) > SKEW_S", "False", PR + "test_the_signature_and_the_record"),
    ("another record", R, "rec.get(\"doctype\") != COMPARISON or ", "", PR + "test_the_signature_and_the_record"),
    ("the shape of a month", J, "(0[1-9]|1[0-2])$", "[0-9]{2}$", M + "test_a_loaded_row_has_one_key_an_old_code_is_text_and_a_month_has_one_shape"),
    ("the key of a loaded row", J, "format:{store}-{item_code}-{month}", "hash", M + "test_a_loaded_row_has_one_key_an_old_code_is_text_and_a_month_has_one_shape"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s93-canary-")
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
