#!/usr/bin/env python3
"""S95's canaries: each rule that keeps a figure right has a test that must go RED when the rule is taken out. For each mutation this copies the sample
(and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the
anchor must match exactly once, and a Python mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test).
The runner is S84's: a defect here is a defect there.

    python3 samples/s95_season_markdown_plan/tests/canaries.py      # exit 0 only when every canary is RED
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
C, S, H, MF, O, L = "mdp.py", "service/app.py", "service/retailer.py", "manifest.json", "offers.py", "service/tills.py"
F, G, N, P, Q, W = (f"test_sums.{x}Test." for x in ("Fashion", "Garden", "Cent", "Prices", "Count", "Way"))
B, A, T = (f"test_service.{x}Test." for x in ("Press", "Add", "Pass"))
X = "test_sums.TaxTest.test_whose_tax_is_in_the_price"
D, M = "test_door.", "test_manifest.ManifestTest."
Y, Z, K, V, R = "test_tills.SeasonTest.", "test_tills.ChangeTest.", "test_tills.SendTest.", "test_tills.OrderTest.", "test_retailer_steps.RetailerStepsTest."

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
    ("goods sent from another store are off its shelf", H, 'r.get("sent_from") or r.get("warehouse")', 'r.get("warehouse")', Q + "test_goods_sent_from_another_store_are_off_its_shelf_and_not_this_ones"),
    ("goods paid for and not handed over", H, "return [lines(not_booked), lines(to_collect), parts", "return [lines(not_booked), parts", Q + "test_what_tills_have_sold_and_not_posted_is_off_the_shelf"),
    ("the parts of a set sold today", H, "parts(not_booked), parts(to_collect)]", "parts(to_collect)]", Q + "test_the_parts_of_a_set_sold_today_are_off_the_shelf"),
    ("the parts of a set to be collected", H, "parts(not_booked), parts(to_collect)]", "parts(not_booked)]", Q + "test_the_parts_of_a_set_paid_for_and_not_collected_are_off_the_shelf"),
    ("a sale not posted is counted once", H, 'to_collect = [["consolidated_invoice", "is", "set"], ', "to_collect = [", Q + "test_the_parts_of_a_set_paid_for_and_not_collected_are_off_the_shelf"),
    ("a part is matched to its own line", H, '\n                               if r.get("of_line") == r.get("line"))', ")", Q + "test_the_parts_of_a_set_paid_for_and_not_collected_are_off_the_shelf"),
    ("sales not posted are looked for in two weeks alone", H, "filters + ([lately] if NOT_BOOKED in filters else [])", "filters", Q + "test_a_sale_not_posted_is_looked_for_in_the_last_two_weeks_alone"),
    ("goods waiting to be collected count however old", H, "([lately] if NOT_BOOKED in filters else [])", "[lately]", Q + "test_a_sale_not_posted_is_looked_for_in_the_last_two_weeks_alone"),
    ("no more than 25 items a read", H, "batches(codes, TILL_BATCH)", "batches(codes)", Q + "test_no_read_of_the_tills_asks_for_more_than_25_items"),
    ("nor when a season's sales are counted", H, 'every([TILL_LINE, "item_code", "in", b]), codes, TILL_BATCH)', 'every([TILL_LINE, "item_code", "in", b]), codes)', Q + "test_no_read_of_the_tills_asks_for_more_than_25_items"),
    ("a press's reads end with it", S, "Site(door.until(end), self.now())", "Site(door, self.now())", B + "test_a_press_answers_though_a_read_does_not_come_back"),
    ("and those of *Add lines*", S, "        site.door = door.until(end)\n", "", A + "test_what_was_added_is_kept_when_a_read_does_not_come_back"),
    ("a read that outlasts the press is late, not refused", H, "                        raise Late from None\n", "                        pass\n", D + "DoorTest.test_a_press_waits_for_no_read_past_its_end"),
    ("a kept connection takes the press's time", H, "line.sock.settimeout(wait)", "pass", D + "DoorTest.test_a_press_waits_for_no_read_past_its_end"),
    ("no read is begun after the press's end", H, "if wait <= 0:", "if False:", D + "DoorTest.test_a_press_waits_for_no_read_past_its_end"),
    ("two weeks and no less", H, '"not set"], 14\n', '"not set"], 13\n', Q + "test_a_sale_not_posted_is_looked_for_in_the_last_two_weeks_alone"),
    ("a typed 0 is asked about, never read as the step's", C, "(x if 1 <= (x := float(s)) <= 99 else None) if s else 0.0", "float(s) if s else 0.0", W + "test_a_typed_0_is_not_the_steps_percentage"),
    ("a season planned ahead counts the last 13 weeks", S, "min(first or site.today, site.today)", "(first or site.today)", Q + "test_a_season_planned_a_quarter_ahead_counts_the_last_13_weeks"),
    ("no count of some of its stores", C, 'step["net"], step["below"] = None, 0.0', 'step["net"] = None', Q + "test_a_tax_unread_at_one_store_counts_no_line_below_cost"),
    ("an order takes nothing off the shelf", H, ', ["POS Invoice Item", "transaction_mode", "!=", "Order"]]', "]", Q + "test_what_tills_have_sold_and_not_posted_is_off_the_shelf"),
    ("a store below nought holds none", C, "if (h := self.hand.get((c, s), 0.0)) > 0]", "if (h := self.hand.get((c, s), 0.0))]", Q + "test_a_store_below_nought_holds_none"),
    ("only sales count as sold", H, '["voucher_type", "in", SALES], ', "", Q + "test_only_sales_count_as_sold_and_what_came_back_is_taken_off"),
    ("a canceled sale is no sale", H, '["voucher_type", "in", SALES], ["is_cancelled", "=", 0], ', '["voucher_type", "in", SALES], ', Q + "test_only_sales_count_as_sold_and_what_came_back_is_taken_off"),
    ("sold runs to yesterday", S, "site.today - datetime.timedelta(days=1), next(", "site.today, next(", F + "test_every_figure_of_the_worked_example"),
    ("a week starts on the site's own first day", C, "(today.weekday() - start) % 7", "today.weekday()", Q + "test_the_last_four_whole_weeks_go_by_the_sites_first_day"),
    ("a disabled size is not sold", H, '            if every or not mdp.num(r.get("disabled")):\n', "            if True:\n", Q + "test_a_disabled_size_is_left_out"),
    ("goods sold by length are not marked down", S, "if s in stores and abs(n - round(n)) > 0.0005:", "if False:", Q + "test_goods_sold_in_parts_of_a_unit_and_a_gift_card_are_listed_and_not_marked_down"),
    # against cost
    ("below cost is tested against both costs", C, "net < max(cost_, bought) - 1e-9", "net < cost_ - 1e-9", Q + "test_below_cost_is_tested_against_both_costs"),
    ("the tax in a price is taken out", C, "net = till / (1 + self.taxes.at(c, st, till, d) / 100)", "net = till", F + "test_the_same_figures_where_prices_hold_tax_but_for_what_stands_against_cost"),
    ("a tax nobody can be sure of is never guessed", C, 'raise Unread("a tax in the price is worked out on another tax")', "pass", F + "test_a_tax_nobody_can_be_sure_of_leaves_the_figure_out_and_says_why"),
    ("an item's own rate comes first", H, "ladder, g, group = [own.get(c, [])], ", "ladder, g, group = [[]], ", F + "test_an_items_own_rate_and_its_groups_are_taken_out"),
    ("a cost in another currency is never set against the price", C, 'all(x["cost_currency"] in ("", x["currency"]) for x in self.stores.values())', "True", Q + "test_the_cost_in_another_currency_is_never_set_against_the_price"),
    # what stands in the way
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
    ("a save in between is never written over", S, '"to_know": mdp.first_of([*warn, *know, *work.know]), "modified": doc["modified"]})', '"to_know": mdp.first_of([*warn, *know, *work.know]), "modified": door.doc(mdp.PLAN, doc["name"])["modified"]})', B + "test_a_save_in_between_is_never_written_over"),
    ("the new order of the lines is said to the site", S, "ln.update(figures, idx=i)", "ln.update(figures)", F + "test_every_figure_of_the_worked_example"),
    ("a plan is full at 300", S, "lines += [{\"item\": i} for i in new[:room]]", "lines += [{\"item\": i} for i in new]", A + "test_a_plan_is_full_at_300_and_says_how_many_it_left_out"),
    ("what is on the plan is not added twice", S, "new = [i for i in found if i not in have]", "new = list(found)", A + "test_what_is_on_the_plan_already_is_not_added_twice"),
    ("only what is in stock at these stores", H, 'if r["warehouse"] in stores}', "}", A + "test_a_groups_styles_and_items_in_stock_at_the_plans_stores"),
    ("a plan too large for a press is worked out by the pass", S, "            elif asked:\n", "            elif False:\n", B + "test_a_plan_too_large_for_a_press_is_left_to_the_pass"),
    ("once a night", S, 'and str(r.get("worked_out_at") or r.get("creation") or "") < tonight.strftime("%Y-%m-%d %H:%M:%S") ', "", T + "test_once_a_night_from_two_oclock_every_plan_that_is_not_over"),
    ("a plan begun today is left to her", S, 'or r.get("creation") or "") <', 'or "") <', T + "test_a_plan_begun_today_is_left_to_her_until_the_night"),
    ("a plan of too many lines is saved once", S, 'if over == doc.get("in_the_way") and', "if False and", T + "test_a_plan_of_too_many_lines_is_told_once_and_then_left_alone"),
    ("a percentage for a step the plan has not", C, 'if text(ln.get(f"own_{n}")):', "if False:", W + "test_a_percentage_for_a_step_the_plan_has_not"),
    ("a plan that is over is left alone", S, ' and (live or str(r.get("last_day") or "") >= now.date().isoformat())', "", T + "test_once_a_night_from_two_oclock_every_plan_that_is_not_over"),
    ("one plan that fails never stops the next", S, "                except (TenantError, Late) as e:\n                    out[\"failed\"]", "                except Late as e:\n                    out[\"failed\"]", T + "test_a_plan_that_fails_does_not_stop_the_next"),
    ("one odd plan never stops the next", S, "except Exception as e:      # noqa: BLE001 — one odd plan", "except KeyError as e:      # noqa: BLE001 — one odd plan", T + "test_one_odd_plan_does_not_stop_the_next"),
    ("a cost the app may not read is never nothing", H, "        if hidden: ", "        if False: ", D + "DoorTest.test_a_field_the_site_leaves_out_is_said_and_never_counted_as_nothing"),
    ("nothing is read for a plan that must be cut first", S, "if len(plan.lines) > mdp.LINES_MAX: ", "if False: ", W + "test_more_than_a_plan_holds"),
    ("an address a site takes", H, "NAMES_BYTES = 100, 2000", "NAMES_BYTES = 100, 9000", D + "AddressTest.test_every_read_of_a_large_plan_fits_the_address_a_site_takes"),
    ("a key follows no redirect", H, "if not 200 <= code < 300:", "if code >= 400:", D + "DoorTest.test_a_key_follows_no_redirect"),
    # from the yes to the tills
    ("what was checked is what is set up", L, 'if offers.typed(doc) != doc.get("checked_as"):', "if False:", Z + "test_what_was_changed_after_the_check_is_not_set_up"),
    ("checked again at the yes", L, "way = self.way(door, site, doc, plan, work, bare, was)", "way = []", Z + "test_two_plans_sent_before_either_was_approved"),
    ("each line's own percentage", O, "off = [0.0 if work.not_marked(ln[\"item\"]) else plan.off(ln, s) for s in plan.steps]", "off = [s.percent for s in plan.steps]", Y + "test_three_promotions_each_with_its_own_dates_and_each_lines_own_percentage"),
    ("a step ends the day before the next", O, 'mdp.day(nxt["first"]) - ONE if nxt', 'mdp.day(nxt["first"]) if nxt', Y + "test_three_promotions_each_with_its_own_dates_and_each_lines_own_percentage"),
    ("the tills read the copy, never the tables", L, "        copy = offers.read(doc)\n        work, facts, got = self.copied(site, copy, end)\n        codes = {c for its in facts[\"sizes\"].values() for c in its}\n        units", "        copy = {**offers.read(doc), \"steps\": [{**s, \"percent\": r[\"percent\"]} for s, r in zip(offers.read(doc)[\"steps\"], doc[\"steps\"])], \"lines\": {i: [r[\"percent\"] for r in doc[\"steps\"]] for i in offers.read(doc)[\"lines\"]}}\n        work, facts, got = self.copied(site, copy, end)\n        codes = {c for its in facts[\"sizes\"].values() for c in its}\n        units", Z + "test_a_running_plan_that_is_changed_leaves_the_tills_as_approved_until_the_yes"),
    ("a started step keeps its start", O, "began.get(s.n) or max(", "max(", Z + "test_a_running_plan_that_is_changed_leaves_the_tills_as_approved_until_the_yes"),
    ("a started step's day cannot change", O, 'elif mine.first and mine.first.isoformat() != s["date"]:', "elif False:", Z + "test_a_started_step_keeps_its_day"),
    ("a started step cannot be taken out", O, "        if not mine:\n", "        if False:\n", Z + "test_a_started_step_keeps_its_day"),
    ("of the steps missed the latest starts today", O, '        if a["first"] >= b["first"]:\n', "        if False:\n", Z + "test_a_plan_approved_after_its_steps_days"),
    ("both dates in every save", O, 'return {"active": 0, "start_date": w["start_date"], "end_date": w["end_date"]}', 'return {"active": 0, "end_date": w["end_date"]}', Z + "test_a_stopped_plan_leaves_no_active_offer_and_tells_its_stores"),
    ("one the copy does not name is unticked", O, 'else p in want or (had[p]["active"] and had[p]["end_date"] >= today.isoformat())', "else p in want", Z + "test_a_step_taken_out_before_its_day_is_unticked"),
    ("the deepest is said, and that some are less", O, "mdp.pct(least) + ' to ' if least != most else ''", "''", Y + "test_three_promotions_each_with_its_own_dates_and_each_lines_own_percentage"),
    ("a season under way gets the new words", O, 'for k in ("description", "start_date", "end_date", "active", "stores", "rows")', 'for k in ("start_date", "end_date", "active", "stores", "rows")', Y + "test_a_season_that_ran_before_the_update_gets_the_new_words_once_and_no_other_news"),
    ("one edited by hand is put right", O, 'for k in ("description", "start_date", "end_date", "active", "stores", "rows")', 'for k in ("description", "start_date", "end_date", "stores")', Z + "test_a_promotion_somebody_edited_is_put_right_and_one_the_copy_does_not_name_is_unticked"),
    ("its days and hours too", O, 'return not had.get("odd") and all(', "return all(", Z + "test_the_hours_the_days_or_what_must_be_bought_changed_by_hand"),
    ("the chain's own order stands", O, 'had[pid]["sequence_number"] if pid in had else ', "", Z + "test_the_chains_own_order_of_offers_is_left_alone"),
    ("whichever save fails, a day has an approved step", O, "return walk(a, plain) or plain", "return sorted(change)", V + "test_every_change_of_a_small_plan"),
    ("an item keeps its part", O, "of = {c: pid for pid, w in had.items() if pid.startswith(start) for c, _u in w[\"rows\"]}", "of = {}", V + "test_a_large_plan_is_cut_into_parts_and_an_item_keeps_its_own"),
    ("a refused save stops the ones after it", L, "                break\n", "                continue\n", Z + "test_a_save_the_site_refuses_is_said_and_tried_again"),
    ("every unit it is rung in", H, '                out[r["name"]].add(r["uom"])\n', "                pass\n", Z + "test_a_size_and_a_pack_made_after_the_yes_join_overnight"),
    ("an item on one plan at a time", O, "if not its or its[0][1] > plan.last or", "if True or", Z + "test_an_item_is_on_one_approved_plan_at_a_store_at_a_time"),
    ("which offer stands first", O, 'if o["place"] < places[s["n"]]]', "if False]", Z + "test_the_other_offers_on_these_goods_and_which_a_till_gives"),
    ("off the tills before anything else", L, 'for pid in sorted(p for p, w in had.items() if w["active"]):', "for pid in ():", Z + "test_a_stopped_plan_leaves_no_active_offer_and_tells_its_stores"),
    ("the last day has passed", S, 'if copy and mdp.day(copy["last"]) < site.today:', "if False:", Y + "test_the_seasons_end_as_recorded"),
    ("a till that wrote fewer units than it sold", H, "{line('stock_qty')}) as units\", f\"sum({line('net_amount')})", "{by('quantity')}) as units\", f\"sum({line('net_amount')})", Z + "test_a_till_writes_down_thirty_of_a_larger_line"),
    ("a return is no sale", H, 'base = [["docstatus", "=", 1], ["is_return", "=", 0], ', 'base = [["docstatus", "=", 1], ', Y + "test_the_seasons_end_as_recorded"),
    ("a delivery is not sold twice", H, 'NOT_A_SALE = ["Delivery", "Quotation"]', 'NOT_A_SALE = ["Quotation"]', Y + "test_the_seasons_end_as_recorded"),
    ("a changed order counts once", H, "for r in (*changed, *canceled)}, set(codes)", "for r in ()}, set(codes)", Z + "test_an_order_that_was_changed_or_canceled_counts_once"),
    ("a promotion's row beside its own line alone", H, 'if r["ref"] == r["idx"] and ', "if ", Z + "test_a_sale_of_two_lines"),
    ("the day's sales before the yes", L, "+ sold.get((c, s), 0.0) for c in facts", "for c in facts", Z + "test_a_plan_that_begins_in_the_middle_of_a_day_counts_that_days_earlier_sales"),
    ("nothing new, no notice", L, "            if not had or what:\n", "            if True:\n", Z + "test_a_step_that_is_over_is_no_news_to_a_store"),
    ("a step that is over is no news", O, "{n: a[\"steps\"].get(n) for n in live} != {n: b[\"steps\"][n] for n in live}", "{n for x in a[\"lines\"].values() for n in x[1]} != live", Z + "test_a_step_that_is_over_is_no_news_to_a_store"),
    ("only a checked plan is approved", S, "int(not way and (send or", "int((send or", K + "test_a_price_gone_while_it_waits_takes_the_approve_away"),
    ("a plan with something in the way is not sent", S, "        if way:\n            return f\"{said}{'Not sent. '", "        if False:\n            return f\"{said}{'Not sent. '", K + "test_a_plan_with_something_in_the_way_is_not_sent"),
    ("known by its mark, not its state", S, 'elif r.get("stage") == mdp.ASKS:', 'elif r.get("stage") == mdp.ASKS and door.doc(mdp.PLAN, r["name"])["workflow_state"] == mdp.APPROVED:', R + "test_a_step_before_the_yes_holds_the_tills_and_one_after_it_loses_nothing"),
    ("over all the same where their workflow does not let the app end it", L, "            if e.kind not in NO_STEP:\n                raise\n", "            raise\n", R + "test_a_step_before_the_yes_holds_the_tills_and_one_after_it_loses_nothing"),
    ("a stop taken while the pass was busy stands", L, '        if doc.get("stage") != mdp.ASKS:\n', "        if False:\n", Z + "test_a_stop_taken_while_the_pass_was_busy_stands"),
    ("a stop taken while the plan was being read stands", L, "approved it on {mdp.said(site.today, True)}.\"[:140], \"modified\": doc[\"modified\"]})", "approved it on {mdp.said(site.today, True)}.\"[:140]})", Z + "test_a_stop_taken_while_the_plan_was_being_read_stands"),
    ("a size and its style are one item", O, "if of := work.style_of(ln.get(\"item\")):", "if of := None:", Z + "test_a_size_on_one_plan_and_its_style_on_another"),
    ("a step that began on the yes keeps its planned day", O, 'mine.first.isoformat() != s["date"]:', 'mine.first.isoformat() != s["first"]:', Z + "test_taking_out_a_step_that_never_ran_names_the_step"),
    ("a joining line's own percentage is said", O, 'if b != s["percent"]:', "if False:", Z + "test_a_line_or_a_step_that_joins_with_a_percentage_of_its_own_is_said"),
    ("a line taken off is back at the ticket price, and its store is told", O, 'if gone := [x[0] for i, x in a["lines"].items() if i not in b["lines"]]:', "if gone := []:", Z + "test_a_line_taken_off_is_back_at_the_ticket_price"),
    ("a last step taken out is told", O, ' or set(a["steps"]) != set(b["steps"])', "", Z + "test_a_step_taken_out_before_its_day_is_unticked"),
    ("a stopped plan's stores are told before its results are read", L, "        first = offers.begun(copy, site.today)\n        if not ended:", "        first = offers.begun(copy, site.today)\n        self.copied(site, copy, end)\n        if not ended:", Z + "test_a_stop_that_was_cut_off_is_finished_by_the_next_pass"),
    ("the results of a chain with many orders fit an address", H, '[SOLD_BY, "promotion_name", "like", f"{plan}-S%"]', '[SOLD_BY, "promotion_name", "in", [f"{plan}-S{n}-{k}" for n in range(1, 5) for k in range(1, 30)]]', D + "AddressTest.test_the_end_of_a_large_plan_fits_the_address_a_site_takes"),
    ("one notice a store is current", L, 'door.update(mdp.NOTICE, r["name"], {"status": mdp.REPLACED})\n            what', "pass\n            what", Z + "test_a_notice_a_cut_off_pass_left_beside_its_follower"),
    ("a step left blank goes", S, ' if r.get("from_date") or mdp.num(r.get("percent"))), start=1)', "), start=1)", K + "test_a_step_left_blank_goes"),
    ("below cost is said, not only shown", S, 'if step["below_lines"]:  ', "if False:  ", F + "test_every_figure_of_the_worked_example"),
    ("a store taken off is told once", L, ' and had[-1]["headline"] != away', "", Z + "test_what_a_change_says_to_its_approver"),
    ("what a line sold before it was taken off", L, "self.copied(site, offers.whole(copy), end, every=True)", "self.copied(site, copy, end, every=True)", Z + "test_what_a_line_and_a_store_sold_before_they_were_taken_off_is_still_the_plans"),
    ("what a size sold before it was switched off", L, "end, every=True)", "end)", Z + "test_a_size_switched_off_in_the_season_keeps_what_it_sold"),
    ("a copy somebody made is theirs", H, ' if OURS.match(r["name"])]', "]", Z + "test_a_copy_somebody_made_of_a_promotion_is_theirs"),
    ("a held plan keeps its reason", S, 'if doc.get("stage") == mdp.HELD else ""', 'if False else ""', Z + "test_a_held_plan_keeps_its_reason_overnight"),
    ("a kept connection that was closed is opened again", H, "                        kept = None\n                        continue\n", "                        pass\n", D + "DoorTest.test_a_kept_connection_the_site_closed_is_opened_again"),
    ("a save is never sent on a kept connection", H, 'if method == "GET" else None', "if True else None", D + "DoorTest.test_a_kept_connection_the_site_closed_is_opened_again"),
    ("a till replaced long ago is left out", H, "timedelta(days=GONE_DAYS)", "timedelta(days=99999)", Z + "test_tills_that_were_replaced_are_left_out_and_two_of_one_name_said_once"),
    ("two tills of one name are said once", H, '(f" ({n})" if n > 1 else "")', '""', Z + "test_tills_that_were_replaced_are_left_out_and_two_of_one_name_said_once"),
    ("a till left out is looked at again", S, '("Not yet", "left out", "No till at")', '("Not yet", "No till at")', Z + "test_a_till_left_out_that_comes_back_is_counted_the_same_hour"),
    ("the tills not named are counted, not their names", H, "sum(n for _k, n in called[12:])", "len(called[12:])", Z + "test_a_till_left_out_that_comes_back_is_counted_the_same_hour"),
    ("no sum where one line's tax is not known", S, 'if step["below_lines"]:  ', "if True:  ", Q + "test_below_cost_where_one_lines_tax_is_not_known"),
    ("a store with no till in touch is looked at again", S, '("Not yet", "left out", "No till at")', '("Not yet", "left out")', Z + "test_tills_that_were_replaced_are_left_out_and_two_of_one_name_said_once"),
    ("no Send for approval on a plan that was stopped", MF, '"field": "stage",\n     "operator": "is not set"', '"field": "workflow_state",\n     "operator": "!=",\n     "value": "PP MDP Ended"', M + "test_send_for_approval_is_offered_until_the_yes_and_never_after_it"),
    ("a sum of seven figures fits its column", MF, '     "width": "114",\n', "", M + "test_a_steps_figures_fit_the_table"),
    ("and *under* beside it", MF, '     "width": "147",\n', "", M + "test_a_steps_figures_fit_the_table"),
    ("Duplicate brings no figure", MF, '     "label": "On hand",\n     "read_only": 1,\n     "no_copy": 1', '     "label": "On hand",\n     "read_only": 1', M + "test_duplicate_brings_what_was_typed_and_no_figure"),
    ("a site that is down holds up no other", S, "SITES_AT_ONCE = 16  ", "SITES_AT_ONCE = 1  ", T + "test_sites_that_do_not_answer_hold_up_no_other"),
    ("two plans in hand at a time, all retailers together", S, "PLANS_AT_ONCE = 2  ", "PLANS_AT_ONCE = 9  ", T + "test_two_plans_are_worked_at_once_whoever_they_are"),
    ("two long lists hold up no other", S, "self.room.acquire(timeout=ROOM_S)", "self.room.acquire()", T + "test_two_long_lists_hold_up_no_other"),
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
    with concurrent.futures.ThreadPoolExecutor(3) as pool:       # three at a time, printed in order
        got = list(pool.map(lambda c: run(*c), CANARIES))
    for c, (verdict, last) in zip(CANARIES, got):
        bad += verdict != "RED"
        print(f"{verdict:6} {c[0]} — {c[4]} — {last}")
    print(f"{len(CANARIES) - bad} of {len(CANARIES)} canaries RED")
    sys.exit(1 if bad else 0)
