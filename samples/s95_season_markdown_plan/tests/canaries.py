#!/usr/bin/env python3
"""S95's canaries: each rule that keeps a figure right has a test that must go RED when the rule is taken out. For each mutation this copies the sample
(and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the
anchor must match exactly once, and a Python mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test).
The runner is S84's: a defect here is a defect there.

    python3 samples/s95_season_markdown_plan/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C, S, H, MF = "mdp.py", "service/app.py", "service/retailer.py", "manifest.json"
F, G, N, P, Q, W = (f"test_sums.{x}Test." for x in ("Fashion", "Garden", "Cent", "Prices", "Count", "Way"))
B, A, T = (f"test_service.{x}Test." for x in ("Press", "Add", "Pass"))
X = "test_sums.TaxTest.test_whose_tax_is_in_the_price"
D, M = "test_door.", "test_manifest.ManifestTest."

CANARIES = [
    # the till's price
    ("the price is rounded, never the discount", C, "return rounded(price * (1 - percent / 100.0), self.places, self.method) if percent else price", "return price - rounded(price * percent / 100.0, self.places, self.method) if percent else price", N + "test_the_price_is_rounded_never_the_discount"),
    ("half a cent goes by the site's own method", C, "if method == BANKERS: ", "if False: ", N + "test_exactly_half_a_cent_goes_by_the_sites_method"),
    ("a currency with no cents", C, "n = low + 1 if places or low % 2 else low", "n = low + 1", N + "test_a_currency_with_no_cents"),
    ("always off the ticket, a line's own percentage first", C, "return own(line, step.n) or step.percent", "return step.percent", F + "test_every_figure_of_the_worked_example"),
    ("a line held back from the first step", C, "        if step.n < self.starts(line):\n            return 0.0\n", "", F + "test_every_figure_of_the_worked_example"),
    # the price in force
    ("a step is priced on its own first day", C, "max(s.first or today, today) for s", "today for s", G + "test_a_price_saved_to_start_inside_a_step"),
    ("a step under way is priced as it is today", C, "max(s.first or today, today) for s", "s.first or today for s", G + "test_a_step_under_way_is_priced_as_it_is_today"),
    ("a price that has ended is not in force", C, "<= (day(r.get(\"valid_upto\")) or d)]", "]", G + "test_a_dated_price_that_ends_inside_a_step"),
    ("a price that ends inside a step is listed", C, " | {d + datetime.timedelta(days=1) for r in rows if (d := day(r.get(\"valid_upto\")))}", "", G + "test_a_dated_price_that_ends_inside_a_step"),
    ("a price by the dozen is not the price of one", C, "r = next((r for r in mine if num(r.get(\"packing_unit\")) <= 1), None)", "r = mine[0]", P + "test_the_price_of_one_comes_before_a_packs"),
    ("a pack's price is a pack's", C, "return num(others[u][\"price_list_rate\"]), num(factors[u])", "return num(others[u][\"price_list_rate\"]), 1.0", P + "test_an_item_priced_by_the_pack_alone"),
    ("each store sells at its own list", H, "return own if own in mine or not mine else mine[0]", "return own", P + "test_a_list_the_till_uses_wins_over_the_warehouses_own"),
    ("a customer's price never leaves the site", H, 'GENERAL = [["customer", "is", "not set"], ', "GENERAL = [", P + "test_a_customers_a_suppliers_and_a_lots_price_never_leave_the_site"),
    ("the default list only where the site falls back to it", H, 'if mdp.num(selling.get("fallback_to_default_price_list")) else ""', "", P + "test_the_sites_default_list_where_it_falls_back_to_it"),
    # what is counted
    ("what tills sold and have not posted is off the shelf", H, "hand[k] = hand.get(k, 0.0) - n", "pass", Q + "test_what_tills_have_sold_and_not_posted_is_off_the_shelf"),
    ("goods paid for and not handed over", H, "for w in (open_, kept)] + [", "for w in (open_,)] + [", Q + "test_what_tills_have_sold_and_not_posted_is_off_the_shelf"),
    ("the parts of a set sold today", H, "            lambda: by_names(lambda b: self.door.rows(TILL, parts, ", "            lambda: () and by_names(lambda b: self.door.rows(TILL, parts, ", Q + "test_the_parts_of_a_set_sold_today_are_off_the_shelf"),
    ("a typed 0 is asked about, never read as the step's", C, "(x if 1 <= (x := float(s)) <= 99 else None) if s else 0.0", "float(s) if s else 0.0", W + "test_a_typed_0_is_not_the_steps_percentage"),
    ("a season planned ahead counts the last 13 weeks", S, "min(first or site.today, site.today)", "(first or site.today)", Q + "test_a_season_planned_a_quarter_ahead_counts_the_last_13_weeks"),
    ("no count of some of its stores", C, 'step["net"], step["below"] = None, 0.0', 'step["net"] = None', Q + "test_a_tax_unread_at_one_store_counts_no_line_below_cost"),
    ("an order takes nothing off the shelf", H, ', [TILL_LINE, "transaction_mode", "!=", "Order"]]', "]", Q + "test_what_tills_have_sold_and_not_posted_is_off_the_shelf"),
    ("a store below nought holds none", C, "if (h := self.hand.get((c, s), 0.0)) > 0]", "if (h := self.hand.get((c, s), 0.0))]", Q + "test_a_store_below_nought_holds_none"),
    ("only sales count as sold", H, '["voucher_type", "in", SALES], ', "", Q + "test_only_sales_count_as_sold_and_what_came_back_is_taken_off"),
    ("a canceled sale is no sale", H, '["is_cancelled", "=", 0], ', "", Q + "test_only_sales_count_as_sold_and_what_came_back_is_taken_off"),
    ("sold runs to yesterday", S, "site.today - datetime.timedelta(days=1), next(", "site.today, next(", F + "test_every_figure_of_the_worked_example"),
    ("a week starts on the site's own first day", C, "(today.weekday() - start) % 7", "today.weekday()", Q + "test_the_last_four_whole_weeks_go_by_the_sites_first_day"),
    ("a disabled size is not sold", H, '            if not mdp.num(r.get("disabled")):\n', "            if True:\n", Q + "test_a_disabled_size_is_left_out"),
    ("goods sold by length are not marked down", S, "if s in stores and abs(n - round(n)) > 0.0005:", "if False:", Q + "test_goods_sold_in_parts_of_a_unit_and_a_gift_card_are_listed_and_not_marked_down"),
    # against cost
    ("below cost is tested against both costs", C, "net < max(cost_, bought) - 1e-9", "net < cost_ - 1e-9", Q + "test_below_cost_is_tested_against_both_costs"),
    ("the tax in a price is taken out", C, "net = till / (1 + self.taxes.at(c, st, till, d) / 100)", "net = till", F + "test_the_same_figures_where_prices_hold_tax_but_for_what_stands_against_cost"),
    ("a tax nobody can be sure of is never guessed", C, 'raise Unread("a tax in the price is worked out on another tax")', "pass", F + "test_a_tax_nobody_can_be_sure_of_leaves_the_figure_out_and_says_why"),
    ("an item's own rate comes first", H, "ladder, g, group = [own.get(c, [])], ", "ladder, g, group = [[]], ", F + "test_an_items_own_rate_and_its_groups_are_taken_out"),
    ("a cost in another currency is never set against the price", C, 'all(x["cost_currency"] in ("", x["currency"]) for x in self.stores.values())', "True", Q + "test_the_cost_in_another_currency_is_never_set_against_the_price"),
    # what to put right
    ("a later step is never less", C, "if was and p and p < was[1] and (mine or was[2]):", "if False:", W + "test_a_later_step_is_never_less"),
    ("said once, of the steps, not for every line", C, " and (mine or was[2]):", ":", W + "test_a_later_step_is_never_less"),
    ("steps in order", C, "elif a and a.first and b.first <= a.first:", "elif False:", W + "test_the_steps_dates"),
    ("an item with no price at a store", C, "for item, at in work.no_price().items():", "for item, at in ():", W + "test_an_item_with_no_price_at_a_store"),
    ("a size on a plan with its style", C, "if (of := work.style_of(item)) and", "if (of := None) and", W + "test_an_item_stands_on_one_line"),
    ("a last day that has passed", C, "elif plan.last < work.today:", "elif False:", W + "test_a_last_day_that_has_passed"),
    ("a percentage before the line starts", C, "elif mine and s.n < Plan.starts(ln):", "elif False:", W + "test_a_percentage_before_the_line_starts"),
    ("the warehouse's own default tax", C, 'for rows in ladder) if t), None) or place.get("fallback")', "for rows in ladder) if t), None)", X),
    ("a till with no tax template of its own", H, 'None if p["company"] in held else []', "[]", X),
    ("tills of one store taxed differently", C, 'if len(found) != 1:', "if not found:", X),
    ("a service mode's tax category", H, ' | self.modes.get(p["name"], set())', "", X),
    ("a tax that goes by its price", C, 'raise Unread("an item\'s tax goes by its price")', "pass", X),
    ("a store's own tax row", C, 'and r.get("custom_warehouse") in (None, "", store) and', "and", X),
    ("stores in two currencies", C, "if len(work.currencies) > 1:", "if False:", W + "test_two_currencies"),
    # the presses and the pass
    ("a press is checked", S, "if not any(verify(ts, sig, raw, s.decode()) for s in secrets):", "if not secrets:", B + "test_a_press_that_is_not_the_retailers_reads_nothing"),
    ("a save in between is never written over", S, '"to_know": mdp.first_of([*know, *work.know]), "modified": doc["modified"]})', '"to_know": mdp.first_of([*know, *work.know]), "modified": door.doc(mdp.PLAN, doc["name"])["modified"]})', B + "test_a_save_in_between_is_never_written_over"),
    ("the new order of the lines is said to the site", S, "ln.update(figures, idx=i)", "ln.update(figures)", F + "test_every_figure_of_the_worked_example"),
    ("a plan is full at 300", S, "lines += [{\"item\": i} for i in new[:room]]", "lines += [{\"item\": i} for i in new]", A + "test_a_plan_is_full_at_300_and_says_how_many_it_left_out"),
    ("what is on the plan is not added twice", S, "new = [i for i in found if i not in have]", "new = list(found)", A + "test_what_is_on_the_plan_already_is_not_added_twice"),
    ("only what is in stock at these stores", H, 'if r["warehouse"] in stores}', "}", A + "test_a_groups_styles_and_items_in_stock_at_the_plans_stores"),
    ("a plan too large for a press is worked out by the pass", S, 'due = [("asked", r["name"]) for r in', 'due = [("asked", r["name"]) for r in () and', B + "test_a_plan_too_large_for_a_press_is_left_to_the_pass"),
    ("once a night", S, 'if str(r.get("worked_out_at") or r.get("creation") or "") < tonight.strftime("%Y-%m-%d %H:%M:%S")]', "]", T + "test_once_a_night_from_two_oclock_every_plan_that_is_not_over"),
    ("a plan begun today is left to her", S, 'or r.get("creation") or "") <', 'or "") <', T + "test_a_plan_begun_today_is_left_to_her_until_the_night"),
    ("a plan of too many lines is saved once", S, 'if over == doc.get("in_the_way") and', "if False and", T + "test_a_plan_of_too_many_lines_is_told_once_and_then_left_alone"),
    ("a percentage for a step the plan has not", C, 'if text(ln.get(f"own_{n}")):', "if False:", W + "test_a_percentage_for_a_step_the_plan_has_not"),
    ("a plan that is over is left alone", S, '[["last_day", ">=", site.today.isoformat()], ', "[", T + "test_once_a_night_from_two_oclock_every_plan_that_is_not_over"),
    ("one plan that fails never stops the next", S, "            except (TenantError, Late) as e:\n                out[\"failed\"]", "            except Late as e:\n                out[\"failed\"]", T + "test_a_plan_that_fails_does_not_stop_the_next"),
    ("one odd plan never stops the next", S, "except Exception as e:      # noqa: BLE001 — one odd plan", "except KeyError as e:      # noqa: BLE001 — one odd plan", T + "test_one_odd_plan_does_not_stop_the_next"),
    ("a cost the app may not read is never nothing", H, "        if hidden: ", "        if False: ", D + "DoorTest.test_a_field_the_site_leaves_out_is_said_and_never_counted_as_nothing"),
    ("nothing is read for a plan that must be cut first", S, "if len(plan.lines) > mdp.LINES_MAX: ", "if False: ", W + "test_more_than_a_plan_holds"),
    ("an address a site takes", H, "NAMES_BYTES = 100, 2000", "NAMES_BYTES = 100, 9000", D + "AddressTest.test_every_read_of_a_large_plan_fits_the_address_a_site_takes"),
    ("a key follows no redirect", H, "build_opener(_NoRedirect)", "build_opener()", D + "DoorTest.test_a_key_follows_no_redirect"),
    ("Duplicate brings no figure", MF, '     "label": "On hand",\n     "read_only": 1,\n     "no_copy": 1', '     "label": "On hand",\n     "read_only": 1', M + "test_duplicate_brings_what_was_typed_and_no_figure"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s95-canary-")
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
