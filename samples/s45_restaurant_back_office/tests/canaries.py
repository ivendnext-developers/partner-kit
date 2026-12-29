#!/usr/bin/env python3
"""S45's canaries: each test that guards a shop's secret, its key, a sale issued once, stock never issued twice, a short
part named, the press stamp, the recipe's arithmetic, the food cost's sorting of the ledger, the allergen check or the
service's words must go RED when that check is removed. For each mutation this copies the sample (and the kit folders
it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE
change (the anchor must match exactly once, and the mutant must compile), runs the test again, and reports RED (the test
caught it) or GREEN (a dead test). The runner is S38's.

    python3 samples/s45_restaurant_back_office/tests/canaries.py      # exit 0 only when every canary is RED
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
T, M, R, O = "test_service.ServiceTest.", "test_many_shops.", "test_rules.", "test_orders.Orders."
D, TB, MC = "test_delivered.Delivered.", "test_delivered.Tables.", "test_delivered.MenuCheck."
N, S, B, W = "test_counted.Counted.", "service/app.py", "backoffice.py", "service/without_till.py"

CANARIES = [
    ("a recipe that did not come is a right lost, never no recipe", S, "if gone := asked.left_out(got, fields):", "if gone := []:", T + "test_i0_a_list_without_a_field_that_was_asked_for_is_a_right_lost"),
    # the press and the shop
    ("the signature is checked", S, "        if not secrets or all(bo.verify(ts, sig, raw, s) for s in secrets):",
     "        if not secrets:", T + "test_p1_an_unsigned_or_wrongly_signed_press_is_refused"),
    ("each button its own secret", S, 'secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{sub}")]',
     'secrets = [v for k, v in (record or {}).get("secrets", {}).items() if ":sub:" in k]',
     M + "ManyShops.test_another_buttons_secret_another_shops_an_unknown_site_and_no_site_are_refused"),
    ("a press before the shop's key arrives is answered in words", S, "        if door is None:\n            return 200, _warning(NOT_SET_UP)\n",
     "", M + "ManyShops.test_a_press_before_connect_again_is_answered_in_words_and_writes_nothing"),
    ("a refused user is named in words", S, "            if e.code in (401, 403):    # the shop refused the app's user: say so",
     "            if False:", T + "test_i18_the_apps_user_refused_is_said_in_words"),
    ("a press names its own record type", S, '                names = bo.records_of(body, bo.dt("Settings"), most=1)',
     '                names = [r["name"] for r in body["context"]["records"]]',
     T + "test_p2_a_press_on_the_wrong_record_is_refused_before_anything_is_read"),
    # holds and checks
    ("a hold leaves its ingredient out of its dish", B, "                saved = q - less.get(part, 0.0)",
     "                saved = 0.0", R + "Groups.test_h1_a_hold_leaves_its_ingredient_out_of_its_own_dish_only"),
    ("a hold reaches a choice rung under the same dish", B,
     '        for t in [dish] + [x for x in lines if x.get("under") == row and id(x) in got]:', "        for t in [dish]:",
     R + "Groups.test_h4_a_hold_on_a_meal_reaches_the_burger_chosen_inside_it"),
    ("a hold reaches the other row of a split line", B, '                          and y.get("sale") == t.get("sale") and y["item_code"] == t["item_code"]]',
     "                          and False]", R + "Groups.test_h5_a_hold_on_a_line_a_promotion_split_reaches_both_rows_in_its_own_sale_only"),
    ("a hold may name a sub-recipe", B, " or part in skip:", ":", R + "Groups.test_h6_a_hold_may_name_a_sub_recipe"),
    ("two holds of one ingredient leave it out once", B, '(max(n, h["qty"]), skip', '(n + h["qty"], skip',
     R + "Groups.test_h7_two_holds_of_one_ingredient_leave_it_out_once"),
    ("the press reads the settings' holds", S, '                        need, notes = bo.need_of(g, items, boms, holds)',
     "                        need, notes = bo.need_of(g, items, boms)", T + "test_i19_a_hold_a_swap_and_a_plain_dish_move_the_right_stock"),
    ("a retry keeps the holds", S, '            need, _ = bo.need_of({"lines": lines}, items, boms, holds)',
     '            need, _ = bo.need_of({"lines": lines}, items, boms)', T + "test_i19b_a_short_issue_tried_again_keeps_the_hold"),
    ("a line keeps the dish row it is rung under", B, '"row": ln.get("name") or "", "under": row_of.get((ln.get("parent"), under)) or under', '"row": "", "under": ""',
     T + "test_i19_a_hold_a_swap_and_a_plain_dish_move_the_right_stock"),
    ("a check's covers count once", B, "            first = bool(chk) and sale[\"custom_mpos_check\"] not in counted",
     "            first = bool(chk)", R + "Groups.test_g10_a_checks_server_covers_turn_and_tip"),
    ("who rang a check is its server", B, '        server = chk.get("server") or sale.get("owner") or ""',
     '        server = sale.get("owner") or ""', R + "Groups.test_g10_a_checks_server_covers_turn_and_tip"),
    # an order delivered without the till
    ("a till's own hand-over is taken off its note", W, "            n[\"left\"], need = n[\"left\"] - took, need - took\n", "            need -= took\n",
     D + "test_d3_part_at_the_till_and_part_by_the_back_office_each_once"),
    ("a note is claimed by its own name", S, '        return {"sales": sales, "lines": lines, "left"',
     '        for x in sales:\n            x["name"] += "?"\n        for x in lines:\n            x["parent"] += "?"\n        return {"sales": sales, "lines": lines, "left"',
     D + "test_d1_an_order_the_back_office_delivers_is_taken_once_on_the_notes_day"),
    ("notes before the moment are left alone", S, "bo.booked_from(note, start) and bo.booked_from(note, since_when)", "bo.booked_from(note, start)",
     D + "test_d15_the_first_press_after_the_update_counts_from_that_moment"),
    ("the first press after the update writes the moment", S, '            door.update(bo.dt("Settings"), s["name"], {"deliveries_from": since_when})\n', "",
     D + "test_d15_the_first_press_after_the_update_counts_from_that_moment"),
    ("a hand-over before the moment hides no later note", S, "            elif not mine:  ", "            elif is_new(n, key):  ",
     D + "test_d4_a_hand_over_before_deliveries_counted_hides_no_later_note"),
    ("an order the till handed over whole is not looked into", S, " if k in kind and abs(qty) > 1e-6} | again", " if k in kind} | again",
     D + "test_d2_the_tills_own_hand_over_is_never_taken_a_second_time"),
    ("a right taken away is not a site not updated", S, ' or s.get("deliveries_from"):', ":", D + "test_d14b_a_right_taken_away_leaves_no_dish_unissued"),
    ("a site not updated books as before", S, 'if e.code not in (401, 403) or s.get("deliveries_from"):', "if True:",
     D + "test_d14_a_site_not_updated_books_as_before"),
    ("a canceled note delivered again is taken once", S, "            self._delivered_again(door, lines, went)\n", "",
     D + "test_d6_a_note_canceled_and_delivered_again_is_taken_once"),
    ("what stood in for a canceled note is used up", B, "- max(0.0, n[\"qty\"] - took[n[\"line\"]])", "- 0.0",
     D + "test_d6_a_note_canceled_and_delivered_again_is_taken_once"),
    ("an issue waiting for stock still holds its note", S, '[["status", "!=", "Left out"]]', '[["status", "=", "Issued"]]',
     D + "test_d7_a_canceled_note_whose_issue_waits_for_stock_is_not_taken_again_but_one_left_out_is"),
    ("an order taken at its placing is not taken at its delivery", S, "            if n[\"left\"] > 0:\n                name = f", "            if False:\n                name = f",
     D + "test_d16_an_order_an_old_version_took_at_its_placing_is_not_taken_again"),
    ("a choice on a delivered order finds its dish", B, '"pos_invoice_item": x.get("name"),', '"pos_invoice_item": None,',
     D + "test_d10_a_hold_on_the_order_leaves_its_ingredient_out"),
    ("a note older than the look-back is never new", S, 'return str(note["posting_date"])[:10] >= since and f"', 'return f"',
     D + "test_d19_a_note_issued_before_the_look_back_is_not_taken_again"),
    ("a hand-over that names no Sales Order finds it on its order", S, "by = orders.get(h.get(\"custom_deliver_against\")) or h", "by = h",
     D + "test_d2_the_tills_own_hand_over_is_never_taken_a_second_time"),
    ("a return hides no delivery", S, '0.0) + abs(bo.num(n.get("stock_qty")))', '0.0) + bo.num(n.get("stock_qty"))',
     D + "test_d20_a_full_return_before_the_first_press_hides_no_delivery"),
    ("a canceled note handed over at the till is taken once", S, "                again.add(key)", "                pass",
     D + "test_d21_a_note_canceled_after_its_issue_and_handed_over_at_the_till"),
    ("a hand-over that stood in for a canceled note is used up", S, '[dict(h, qty=bo.num(h.get("stock_qty"))) for h in went["till"]]', '[dict(h, qty=0.0) for h in went["till"]]',
     D + "test_d21_a_note_canceled_after_its_issue_and_handed_over_at_the_till"),
    ("the store is the note's", B, '"warehouse": n.get("warehouse"), "transaction_mode": "Delivery"', '"warehouse": None, "transaction_mode": "Delivery"',
     D + "test_d22_the_store_on_the_note_not_the_tills"),
    ("a paid sale delivered from its invoice counts", S, '                kind[key] = "against_sales_order" if n.get("order_") else "against_sales_invoice"', '                kind[key] = "against_sales_order"',
     D + "test_d11_a_paid_sale_delivered_from_its_invoice"),
    ("the till's own note of a dish taken now is not counted again", W, '            if (g.get("mode") or "Sale") == "Sale":', "            if False:",
     D + "test_d11_a_paid_sale_delivered_from_its_invoice"),
    ("an order taken in Desk is left out", W, "[k for k in named.get(by) or () if k in sales]", "named.get(by) or ()",
     D + "test_d13_an_order_taken_in_desk_is_not_the_tills"),
    ("an invoice made in Desk is left out", W, "notes += [n for n in paid if n[\"sales_order\"] in sales]", "notes += paid",
     D + "test_d11b_a_sale_paid_long_before_its_delivery_and_another_customers_beside_it"),
    ("a paid sale is found by its customer, which has an index", W, '[["customer", "in", sorted({buyer[k] for k in some})]] if buyer else []', "[]",
     D + "test_d11b_a_sale_paid_long_before_its_delivery_and_another_customers_beside_it"),
    ("the customers' names fit the address too", W, "in ([n, beside[n]] if beside else [n])", "in [n]",
     D + "test_d11c_many_paid_sales_of_customers_with_long_names_fit_the_address"),
    # minutes at the table
    ("a check still open is not timed", B, ' and str(chk.get("status") or "").lower() == "closed"', "", TB + "test_t1_from_opening_the_check_to_its_last_payment"),
    ("a check left open overnight is not timed", B, "return m if 1 <= m <= 600 else 0", "return m if 1 <= m else 0", TB + "test_t1_from_opening_the_check_to_its_last_payment"),
    ("a cake kept in stock is checked", S, '["is_sales_item", "=", 1], ["default_bom"', '["is_sales_item", "=", 0], ["default_bom"', MC + "test_a1_the_whole_menu_into_the_record_pressed"),
    ("one average for the day", S, '                door.update(bo.dt("Issue"), name, {"table_average": said})', "                pass", TB + "test_t2_a_day_of_two_presses_has_one_average_on_both_rows"),
    ("an error in the minutes stops no issue", S, '                door.update(bo.dt("Issue"), name, {"table_average": said})\n        except TenantError:\n            pass',
     '                door.update(bo.dt("Issue"), name, {"table_average": said})\n        except TenantError:\n            raise', TB + "test_t3_an_error_in_the_minutes_stops_no_issue"),
    # the allergen check made from its own list
    ("the menu's check is written to the record pressed", S, '            door.update(bo.dt("Allergen Check"), into, found)', "            pass", MC + "test_a1_the_whole_menu_into_the_record_pressed"),
    ("a check of one group", S, "+ ([[\"item_group\", \"descendants of (inclusive)\", group]] if group else [])", "", MC + "test_a2_one_item_group_and_those_under_it"),
    # a sale issued once, stock never twice
    ("the issue claims its sales before the stock entry", S, '                    doc = door.create(bo.dt("Issue"), body)      # FIRST: it claims the sales\n',
     "", T + "test_i2_the_issue_is_written_before_the_stock_entry"),
    ("sales an issue names are never taken again", S, ' and x["name"] not in claimed and', " and",
     T + "test_i3_a_press_again_books_nothing_twice"),
    ("an entry already made is found by its link", S, "        if found:                       # an earlier press made it",
     "        if False:                       # an earlier press made it",
     T + "test_i10_a_press_that_stopped_after_its_stock_entry_books_nothing_twice"),
    ("the entry carries its issue's link", B, ' "from_warehouse": issue["issue_from"], f"{FIELD}_issue": issue["name"],',
     ' "from_warehouse": issue["issue_from"],', T + "test_i10_a_press_that_stopped_after_its_stock_entry_books_nothing_twice"),
    ("an unknown outcome leaves the issue Pending", S,
     "                if e.code is None or e.code in (401, 403) or (e.code >= 500 and e.kind != SHORT):",
     "                if e.code in (401, 403):", T + "test_i10_a_press_that_stopped_after_its_stock_entry_books_nothing_twice"),
    ("the start moment", S, " and bo.booked_from(x, start)] + went[", "] + went[", T + "test_i5b_a_start_in_the_middle_of_a_day_takes_only_the_sales_after_it"),
    ("no start, no issue", S, "        if not start:\n            return _warning(NO_START)\n", "",
     T + "test_i6_no_start_date_no_issue"),
    ("only booked sales", S, '[["company", "=", company], ["docstatus", "=", 1], ["posting_date", ">=", since],',
     '[["company", "=", company], ["posting_date", ">=", since],', T + "test_i17_a_cancelled_or_draft_sale_is_never_issued"),
    ("a sale amended in Desk is taken when the sale it amends was", S,
     "        claimed |= {x for x in amends if bo.taken_before(x, amends, claimed)}\n", "",
     T + "test_i17b_a_sale_cancelled_and_amended_in_desk_is_not_issued_again"),
    ("every amendment back to the first sale", B, "        name = amends.get(name)\n        if name in claimed:",
     "        if amends.get(name) in claimed:", R + "Groups.test_g9_a_sale_amended_in_desk_is_taken_when_any_sale_it_amends_was"),
    ("store-days that share a sale are written together", B,
     '        joined = [x for x in sets if any(owner.get(s) is x for s in groups[key]["sales"])]', "        joined = []",
     T + "test_i14b_a_sale_whose_lines_left_two_stores_is_issued_at_both_though_the_time_runs_out"),
    ("a dish sold with no recipe is named", B, "                dishes.append(note)", "                pass",
     R + "Groups.test_g7_a_dish_with_no_recipe_issues_nothing_and_is_named"),
    ("a line counts in its stock unit", B, 'qty = num(ln.get("stock_qty")) or num(ln.get("qty"))', 'qty = num(ln.get("qty"))',
     R + "Groups.test_g8_a_line_sold_in_another_unit_counts_in_the_stock_unit"),
    ("a recipe row counts in its part's stock unit", B, 'per = row.get("item_code"), num(row.get("stock_qty")) / num(bom["quantity"])',
     'per = row.get("item_code"), num(row.get("qty") or row.get("stock_qty")) / num(bom["quantity"])',
     R + "Recipes.test_r4b_a_recipe_row_counts_in_its_parts_stock_unit"),
    ("the signature's time window", B, " or abs((now or time.time()) - int(ts)) > SKEW_S:", ":",
     T + "test_p1b_a_press_stamped_outside_the_window_is_refused"),
    # short and refused
    ("every short part is named", B, "        if have + 1e-9 < num(p[\"qty\"]):\n            out.append((p[\"item_code\"], num(p[\"qty\"]), have))",
     "        if have + 1e-9 < num(p[\"qty\"]):\n            out.append((p[\"item_code\"], num(p[\"qty\"]), have))\n            break",
     T + "test_i7_short_names_every_part_and_takes_nothing"),
    ("short at the sales' time is tried at the press", S, "                if e.kind in (SHORT, *TOO_EARLY) and not now:\n                    continue\n",
     "", T + "test_i8_short_at_the_sales_time_is_booked_at_the_press_once_stock_is_in"),
    ("a short issue later is booked at the press", S, '        for now in ([True] if late else [False, True]):',
     "        for now in [False]:", T + "test_i9_a_short_issue_is_issued_by_a_later_press_once_the_delivery_is_in"),
    ("an entry at the press carries no date", B, '    when = {} if now else {"posting_date"', '    when = {"posting_date"',
     T + "test_i8_short_at_the_sales_time_is_booked_at_the_press_once_stock_is_in"),
    ("the shop's own words kept", S, '"Not issued: the shop refused the stock entry" + (f": {e.said}" if e.said',
     '"Not issued: the shop refused the stock entry" + (f": {e.kind}" if e.said',
     T + "test_i15_the_shops_refusal_is_kept_on_the_issue_in_its_own_words"),
    # the press stamp
    ("a running press holds the company", S, "        if age is not None and -LOCK_S < age < LOCK_S:\n            raise Busy()\n", "",
     T + "test_i11_another_press_running_touches_nothing"),
    ("the stamp names the record as read", S, '{"run_started": mine, "modified": s.get("modified")}', '{"run_started": mine}',
     T + "test_i12_two_presses_stamping_at_once_one_loses"),
    ("the stamp is cleared", S, "            self._unlock(door, settings_name, mine)", "            pass",
     T + "test_i13_a_dead_presss_stamp_is_taken_over_and_every_stamp_is_cleared"),
    ("a press stops in time", S, "            for keys in bo.sharing_sales(groups):\n                if self.clock() - t0 > BUDGET_S:\n"
     "                    left = True\n                    break\n", "            for keys in bo.sharing_sales(groups):\n",
     T + "test_i14_the_budget_leaves_the_rest_for_the_next_press"),
    # the recipe's arithmetic
    ("per unit the recipe makes", B, 'num(row.get("stock_qty")) / num(bom["quantity"])', 'num(row.get("stock_qty"))',
     R + "Recipes.test_r1_a_dish_takes_its_recipes_parts_per_unit_made"),
    ("a part not stocked is opened", B, "        if (items.get(part) or {}).get(\"is_stock_item\"):\n            got, why = {part: need}, []",
     "        if True:\n            got, why = {part: need}, []", R + "Recipes.test_r2_a_dish_inside_a_dish_is_opened_too"),
    ("a stock item sold is never opened", B, "    if meta.get(\"is_stock_item\"):\n        return {item: qty}, []\n", "",
     R + "Recipes.test_r4_a_stock_item_sold_is_never_opened"),
    ("a loop is refused", B, "    if bom_name in seen or depth >= DEPTH:\n        raise RecipeError(f\"{item}'s recipe {bom_name} goes round in a loop or deeper than {DEPTH} recipes\")\n    bom = boms.get(bom_name)",
     "    bom = boms.get(bom_name)", R + "Recipes.test_r5_a_recipe_that_goes_round_is_refused"),
    ("a return takes nothing back", B, '    lines = [ln for ln in group["lines"] if ln["qty"] > 0]', '    lines = list(group["lines"])',
     R + "Groups.test_g6_a_return_takes_nothing_back_and_a_stock_item_is_not_issued"),
    ("one issue per store and day", B, '        key = (store, str(sale.get("posting_date"))[:10])', '        key = (store, "")',
     R + "Groups.test_g1_one_issue_per_store_and_day"),
    ("a part of the day past midnight", B, "        if (a <= t < b) if a < b else (t >= a or t < b):", "        if a <= t < b:",
     R + "Groups.test_g8_day_parts"),
    ("the kitchen store", B, '"issue_from": kitchen or store,', '"issue_from": store,',
     R + "Groups.test_g5_a_kitchen_store_issues_for_every_store"),
    ("no account of the app's", B, '        rows.append(row)\n    when', '        row["expense_account"] = "x"\n        rows.append(row)\n    when',
     R + "Records.test_d2_the_stock_entry_is_the_shops_own_material_issue_submitted_in_one_call"),
    # food cost
    ("receipts and transfers are not use", B, '        elif vt == "Stock Entry" and vn in other_issues:', '        elif vt == "Stock Entry":',
     R + "FoodCost.test_f1_theoretical_against_actual"),
    ("the count's own figures", B, 'num(c.get("current_qty")) - num(c.get("qty"))', 'num(c.get("qty")) - num(c.get("current_qty"))',
     R + "FoodCost.test_f1_theoretical_against_actual"),
    ("a sale's return counts back", B, '        q, v = -num(e.get("actual_qty")), -num(e.get("stock_value_difference"))',
     '        q, v = abs(num(e.get("actual_qty"))), abs(num(e.get("stock_value_difference")))',
     R + "FoodCost.test_f1_theoretical_against_actual"),
    ("an edit meanwhile is never written over", S, 'door.update(bo.dt("Food Cost"), name, dict(got, worked_out_at=when, modified=fc.get("modified")))',
     'door.update(bo.dt("Food Cost"), name, dict(got, worked_out_at=when))',
     T + "test_f3_an_edit_while_it_was_worked_out_is_never_written_over"),
    ("a period of at most 92 days", S, "        if (b - a).days >= MOST_DAYS:", "        if False:",
     T + "test_f2_a_period_too_long_or_back_to_front_is_refused_in_words"),
    # allergens
    ("allergens at every depth", B, '            out |= recipe_items(part, items, boms, depth + 1, seen + (bom_name,), row.get("bom_no"))', "            pass",
     R + "Allergens.test_a3_a_dish_inside_a_dish_carries_its_allergens"),
    ("an allergen compared without case", B, '    have = {w.lower() for w in words_of(allergens.get(dish))}',
     '    have = set(words_of(allergens.get(dish)))', R + "Allergens.test_a1_a_dish_missing_an_allergen_of_its_recipe_at_any_depth"),
    ("a word not on the list is named", S, "                if bad:\n", "                if False:\n",
     T + "test_a1_every_finding_is_written_to_a_check_record_the_answer_opens"),
    ("a long body is cut", B, '    return text if len(text) <= most else text[: most - 1] + "…"', "    return text",
     R + "Calls.test_c3_a_long_body_is_cut"),
    # the library's copy and the shop's door
    ("the prefix names the record types and fields", B, '    PREFIX, FIELD = prefix, prefix.lower().replace(" ", "_")', "    PREFIX = prefix",
     M + "Prefix.test_the_record_types_and_fields_follow_the_prefix_and_the_manifest_names_them"),
    ("a redirect is not followed", S, "urllib.request.build_opener(_NoRedirect)", "urllib.request.build_opener()",
     M + "ShopApi.test_a_redirect_is_not_followed_and_the_key_goes_nowhere_else"),
    ("a record name is one path segment", S, 'urllib.parse.quote(p, safe="")', "urllib.parse.quote(p)",
     M + "ShopApi.test_a_record_name_is_one_path_segment"),
    ("a cut answer is an unknown outcome", S, "(OSError, ValueError, http.client.HTTPException) as e:     # OSError",
     "(OSError, ValueError) as e:     # OSError", M + "ShopApi.test_an_answer_cut_short_is_an_unknown_outcome_never_a_crash"),
    ("a table is read through its record type", S, '            q["parent"] = parent', "            pass",
     M + "ShopApi.test_a_record_and_a_tables_rows_are_read_with_the_token"),
    ("the function checks the signature too", S, "    code, out = svc.handle(method, path, headers, raw)\n",
     "    code, out = (200, {'ok': 1}) if path != '/health' else svc.handle(method, path, headers, raw)\n",
     M + "AsAFunction.test_health_a_signed_press_either_body_form_and_a_refusal"),
    ("an issue is tried once a press", S, '        stuck = sorted((r for r in stuck if r["name"] not in touched),',
     '        stuck = sorted((r for r in stuck),', T + "test_i7_short_names_every_part_and_takes_nothing"),
    ("a time is read as numbers", B, '    return f"{str(sale.get(\'posting_date\'))[:10]} {clock_of(sale.get(\'posting_time\')) or \'00:00:00\'}" >= start',
     '    return f"{str(sale.get(\'posting_date\'))[:10]} {str(sale.get(\'posting_time\')).split(\'.\')[0].zfill(8)}" >= start',
     R + "Groups.test_g7b_a_time_the_shop_prints_without_its_leading_zero"),
    ("an ingredient's template's allergens", S, "        words = {k: own.get(k) if bo.words_of(own.get(k)) else own.get(v.get(\"variant_of\")) for k, v in items.items()}",
     "        words = own", T + "test_a4b_an_ingredient_that_is_a_variant_carries_its_templates_allergens"),
    ("a clean check writes no record", S, "        if not rows:                    # nothing to show: no record is made for it\n",
     "        if False:\n", T + "test_a4_a_dish_naming_them_all_writes_nothing_and_says_so"),
    # the folds of the Tier-S review
    ("a lost answer keeps the stamp", S, "            unknown = e.code is None or e.code >= 500", "            unknown = False",
     T + "test_i10_a_press_that_stopped_after_its_stock_entry_books_nothing_twice"),
    ("a lost answer on the issue keeps the stamp", S, "            if not unknown:\n                self._unlock(door, settings_name, mine)",
     "            self._unlock(door, settings_name, mine)", T + "test_i10b_a_lost_answer_on_the_issue_itself_keeps_the_stamp_too"),
    ("a recipe that goes round is refused, not booked", S, '                    if problem:     # claimed as Refused: a retry works it out again from the recipes and settings then\n                        body.update(status="Refused", problem=problem)',
     "                    pass", T + "test_i16b_a_store_day_whose_recipe_goes_round_is_refused_and_issued_once_it_is_fixed"),
    ("no store, no call to the shop", S, '        if not issue_from:\n            door.update(bo.dt("Issue"), name, {"status": "Refused", "problem": NO_STORE})\n            return "refused"\n',
     "", T + "test_i16b2_sales_with_no_store_are_refused_without_a_call_until_a_kitchen_store_is_chosen"),
    ("Short before Refused", S, '                       key=lambda r: (r.get("status") != "Short", str(r.get("posting_date")), r["name"]))',
     '                       key=lambda r: (str(r.get("posting_date")), r["name"]))', T + "test_i16c2_short_is_tried_before_refused_and_the_rest_are_counted"),
    ("an entry named by an issue is the app's at any date", S, '        named = {r.get("stock_entry") for r in door.rows_in(bo.dt("Issue"), ["stock_entry"], "stock_entry",',
     '        named = {r.get("stock_entry") for r in door.rows_in(bo.dt("Issue"), ["stock_entry"], "posting_date",',
     T + "test_f1c_an_issue_booked_long_after_its_sales_is_still_the_apps"),
    ("a retry works the parts out again", S, '        door.update(bo.dt("Issue"), name, dict(sold, parts=parts, issue_from=issue_from))\n        return self._book(door, company, dict(issue, lines=lines, parts=parts, issue_from=issue_from),',
     '        return self._book(door, company, issue,', T + "test_i16c_a_refused_issue_is_tried_again_with_the_recipe_as_it_is_now"),
    ("an issue left out is never tried again", S, '                                                                    ["status", "in", ["Short", "Refused"]]])',
     '                                                                    ["status", "in", ["Short", "Refused", "Left out"]]])',
     T + "test_i16d_an_issue_left_out_is_never_tried_again"),
    ("new sales before old retries", S, "        # 2. the sales no issue names yet\n",
     "        for old in door.rows(bo.dt(\"Issue\"), [\"name\"], [[\"company\", \"=\", company], [\"status\", \"in\", [\"Short\", \"Refused\"]]]):\n"
     "            if self.clock() - t0 > BUDGET_S:\n                return self._answer(out, left=True)\n"
     "            out[self._retry(door, company, s, old[\"name\"], items, boms)] += 1\n        # 2. the sales no issue names yet\n",
     T + "test_i16e_new_sales_come_before_old_retries"),
    ("a stocked sauce's recipe is read for allergens", S, "        self._recipes(door, names, items, boms, deep=True)",
     "        self._recipes(door, names, items, boms)", T + "test_a2_a_stocked_sauces_own_recipe_is_read_for_its_allergens"),
    ("a variant's blank allergens are named", B, "    if tpl and not words_of(allergens.get(item)) and words_of(allergens.get(tpl)):",
     "    if False:", T + "test_a3_a_variant_with_none_of_its_templates_allergens_is_named"),
    ("the check opens its record", S, '            out["open_record"] = {"doctype": bo.dt("Allergen Check"), "name": doc.get("name")}', "            pass",
     T + "test_a1_every_finding_is_written_to_a_check_record_the_answer_opens"),
    ("no list is said", S, '        if not known:\n            rows.append(', '        if False:\n            rows.append(',
     T + "test_a5_no_allergen_list_is_said_on_the_check"),
    ("a Desk copy is the shop's own", S, '        ours = {r["name"] for r in issues if r["name"] in named\n',
     '        ours = {r["name"] for r in issues if r.get(f"{bo.FIELD}_issue") or r["name"] in named\n',
     T + "test_f1b_a_desk_copy_is_the_shops_own_and_an_entry_from_before_a_reinstall_is_the_apps"),
    ("an entry from before a reinstall is the app's", S, '                or (not r.get(f"{bo.FIELD}_issue") and bo.ours_by_remarks(r.get("remarks")))}',
     '                or False}', T + "test_f1b_a_desk_copy_is_the_shops_own_and_an_entry_from_before_a_reinstall_is_the_apps"),
    # the test call (X-iVendNext-Test: 1, tools/app_template/service/testcall.py): checked as a real call, never the handler
    ("a test call never reaches the handler", "service/app.py", "if testcall.is_test(headers):", "if False:",
     "test_service.TestCall.test_a_signed_test_call_is_answered_ok_without_the_handler"),
    ("a test call is answered only where its route matches", "service/app.py",
     '        if path in SUBS:\n            return self.press(path, headers, raw)\n',
     '        if testcall.is_test(headers):\n            return testcall.answer("x")\n        if path in SUBS:\n            return self.press(path, headers, raw)\n',
     "test_service.TestCall.test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404"),
    # an order's food is issued once, when it is handed over
    ("a line to be handed over later is still here", B, 'STILL_HERE = ("Order", "FulFillment", "Quotation")', 'STILL_HERE = ("Order", "Quotation")',
     O + "test_o6_one_sale_with_a_dish_taken_now_and_one_handed_over_later"),
    ("a line waiting is left out of the issue", B, '        if not handed_over(ln) or ln.get("left_out"):', '        if ln.get("left_out"):',
     O + "test_o7_a_paid_sale_waiting_is_taken_up_once_and_keeps_its_tip"),
    ("an order is never listed", S, 'list(NOT_A_SALE)]])', '[]]])', O + "test_o5_a_cancelled_order_counts_nothing"),
    ("a return of goods never handed over is left out", S, "            self._unreturned(door, lines)\n", "",
     O + "test_o9_a_paid_sale_given_back_before_its_hand_over_counts_nothing"),
    ("a hand-over is found by the sale it hands over, which has an index", S, 'door.rows_in(TILL_LINE, ["parent"], "name", back, parent=TILL)', 'door.rows_in(TILL_LINE, ["parent"], "pos_invoice_item", back, parent=TILL)',
     O + "test_o8_a_return_after_the_hand_over_gives_back_the_sale_not_the_food"),
    ("a return after the hand-over counts", S, 'left = {r["row"] for r in door.rows_in(', 'left = {None for r in door.rows_in(',
     O + "test_o8_a_return_after_the_hand_over_gives_back_the_sale_not_the_food"),
    ("a hold follows its dish onto the hand-over", B, 'row_of.get((ln.get("parent"), under)) or under', "under",
     O + "test_o10_a_hold_on_an_order_leaves_its_ingredient_out_at_the_hand_over"),
    ("what was issued at the order is not issued again", S, "            early = self._taken_at_the_order(door, sales, lines, went[\"left\"])\n",
     "            early = set()\n", O + "test_p1_an_order_issued_when_it_was_placed_is_not_issued_again"),
    ("the orders a change replaced are read back to the first", S, '            todo = {r[PREVIOUS] for r in found} - set(order_of)\n',
     "            todo = set()\n", O + "test_p2_an_order_changed_after_its_issue_takes_only_what_is_more"),
    ("a visit uses up what was taken", B, "            left[key] -= took\n", "", O + "test_p3_two_visits_of_an_order_issued_at_its_placing"),
    ("the oldest visit first", B, 'clock_of(v.get("posting_time")), v["name"])):', 'str(v.get("posting_time")), v["name"])):',
     O + "test_p3_two_visits_of_an_order_issued_at_its_placing"),
    ("a dish taken now never stands for one handed over later", S, '(not r.get("row") or r["row"] in here) and ', "",
     O + "test_o6_one_sale_with_a_dish_taken_now_and_one_handed_over_later"),
    ("an old issue still short lets its orders go", S, '        lines = [ln for ln in lines if bo.handed_over(rung.get(ln.get("row")) or {})]\n', "",
     O + "test_p6_an_old_issue_still_short_lets_its_orders_go_and_the_hand_over_takes_them"),
    ("an issue still short took nothing", S, 'return [r for r in named if r["parent"] in done]', "return named",
     O + "test_p6_an_old_issue_still_short_lets_its_orders_go_and_the_hand_over_takes_them"),
    ("an issue left out took nothing", S, '["status", "in", ["Issued", "Nothing to issue"]]', '["status", "in", ["Issued", "Nothing to issue", "Left out"]]',
     O + "test_p10_an_order_on_an_issue_left_out_is_issued_at_its_hand_over"),
    ("a retry takes off what was taken at the order too", S, "        if visits and self._taken_at_the_order(door, visits, went):", "        if False:",
     O + "test_p9_a_hand_over_on_an_old_issue_still_short_counts_what_was_taken_at_the_order"),
    ("an issue left pending lets its orders go", S, '            out[self._retry(door, company, s, old["name"], items, boms)] += 1\n            touched.add(old["name"])',
     '            out[self._book(door, company, door.doc(bo.dt("Issue"), old["name"]), lambda some: {})] += 1\n            touched.add(old["name"])',
     O + "test_p7_an_old_issue_left_pending_lets_its_orders_go_too"),
    ("a paid sale an old issue counted is given back", S, '            left |= {r["row"] for r in self._counted(door, "row", set(back) - left)}\n', "",
     O + "test_p8_a_paid_sale_an_old_issue_counted_and_given_back_before_its_hand_over_gives_back_its_sale"),
    ("a site with older records still books", S, "            if e.code in (None, 401, 403) or e.code >= 500:\n", "            if True:\n",
     O + "test_p11_a_site_whose_records_are_older_than_1_2_0_still_books"),
    ("a long list of ingredients is read in parts", S, 'door.rows_in("Item", ["name", "stock_uom"], "name", codes)',
     'door.rows("Item", ["name", "stock_uom"], [["name", "in", codes]])',
     "test_orders.Addresses.test_u2_a_kitchen_of_three_hundred_ingredients_is_short_and_works_out_its_food_cost"),
    ("a long read is cut to the site's request line", S, "            if part and size + more > MOST_BYTES:", "            if False:",
     "test_orders.Addresses.test_u1_every_part_of_a_long_read_fits_and_none_is_lost"),
    # an issue written before 1.2.3 is given its day's figures from its checks
    ("an old issue is filled from its checks", S,
     '                    door.update(issue, name, {"covers": c, "turns": t, "tips": round(tip, 2)})',
     "                    pass", T + "test_i20c_issues_written_before_1_2_3_get_their_days_figures_from_their_checks"),
    ("a part counted since is taken again", B, "        qty = min(num(p[\"qty\"]), after[at].get(p[\"item_code\"], 0.0)) if at else num(p[\"qty\"])",
     '        qty = num(p["qty"])', N + "test_c1_short_counted_after_the_sales_and_pressed_again"),
    ("nothing sold after a count is taken", B, "ln.get('sold_at') or close}\") > at])", "ln.get('sold_at') or close}\") > 'z'])",
     N + "test_c5_counted_between_two_sales_takes_what_sold_after"),
    ("the first count holds, not the last", B, "        at = max((m for m in counts", "        at = min((m for m in counts", N + "test_c6_the_last_count_is_the_one_that_holds"),
    ("a count after the sales shortens an entry dated before it", B, "if now or m <= last), default", "if True), default", N + "test_c4_an_entry_dated_before_the_count_is_whole"),
    ("a hold is forgotten after a count", S, "issue, lambda some: bo.need_of({\"lines\": some}, items, boms, holds)[0])", "issue, lambda some: bo.need_of({\"lines\": some}, items, boms)[0])",
     N + "test_c13_a_hold_rung_after_the_count_still_leaves_its_ingredient_out"),
    ("the short message names a part already counted", S, "short = bo.short_of(parts, {", 'short = bo.short_of(issue["parts"], {', N + "test_c8_one_of_two_counted_and_the_other_still_short"),
    ("an entry with no rows", S, "            if not parts:\n", "            if False:\n", N + "test_c2_every_ingredient_counted_books_no_entry_and_says_so"),
    ("the issue does not say what a count left out", S, '{"note": "; ".join(x for x in (known, issue.get("note")) if x)[:500]} if known else {}', "{}",
     N + "test_c1_short_counted_after_the_sales_and_pressed_again"),
    ("a cost put right counts as a count", S, 'of = counts if bo.num(r.get("qty")) != bo.num(r.get("current_qty")) else kept', "of = counts", N + "test_c9_no_count_of_it"),
    ("another store's count holds here", S, '["Stock Reconciliation Item", "warehouse", "=", issue["issue_from"]]', '["Stock Reconciliation Item", "warehouse", "!=", ""]', N + "test_c9_no_count_of_it"),
    ("a draft counts", S, '["docstatus", "=", 1], ["purpose"', '["docstatus", "<", 2], ["purpose"', N + "test_c9_no_count_of_it"),
    ("a canceled count counts", S, '["docstatus", "=", 1], ["purpose"', '["docstatus", ">", 0], ["purpose"', N + "test_c9_no_count_of_it"),
    ("an adjustment of the value counts", S, '["purpose", "!=", "Adjustment Entry"], ', "", N + "test_c9_no_count_of_it"),
    ("an entry too early stays refused", S, "                if e.kind in (SHORT, *TOO_EARLY) and not now:", "                if e.kind == SHORT and not now:", N + "test_c11_an_entry_too_early_for_the_site_is_booked_at_the_press"),
    ("a cost put right swallows the issue", S, 'late = issue.get("status") == "Short" or any(', 'late = issue.get("status") == "Short" or False and any(', N + "test_c14_a_cost_put_right_after_the_sales_does_not_swallow_the_issue"),
    ("a retry forgets a hold after a count", S, 'lambda some: bo.need_of({"lines": some}, items, boms, holds)[0])\n\n', 'lambda some: bo.need_of({"lines": some}, items, boms)[0])\n\n',
     N + "test_c13_a_hold_rung_after_the_count_still_leaves_its_ingredient_out"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s45-canary-")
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
    bad, only = 0, sys.argv[1:]             # words of the canaries to run alone; none: every one
    CANARIES = [c for c in CANARIES if not only or any(w in c[0] for w in only)]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:      # each works in a folder of its own
        for c, (verdict, last) in zip(CANARIES, pool.map(lambda c: run(*c), CANARIES)):
            bad += verdict != "RED"
            print(f"{verdict:6} {c[0]} — {c[4]} — {last}")
    print(f"{len(CANARIES) - bad} of {len(CANARIES)} canaries RED")
    sys.exit(1 if bad else 0)
