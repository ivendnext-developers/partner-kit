#!/usr/bin/env python3
"""S35's canaries: each test that guards a shop's secret, its key, the order's other fields, a concurrent edit or the
service's words must go RED when that check is removed. For each mutation this copies the sample (and the kit folders it
uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change
(the anchor must match exactly once, and the mutant must compile), runs the test again, and reports RED (the test caught
it) or GREEN (a dead test). The runner is S16's.

    python3 samples/s35_call_centre_orders/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T, M, S, R = "test_service.ServiceTest.", "test_many_shops.", "service/app.py", "route.py"
B, K = "test_by_stock.ByStockTest.", "test_by_stock.TreeTest."

H, X, W = "test_tills_hold.TillsHold.", "test_tax.TaxTest.", "test_what_arrives.WhatArrives."

Q, C = "test_fee.Fee.", "test_fee.TheReads."

CANARIES = [
    # 1.5.0: the district's delivery fee, once
    ("the rule comes off again", S, 'not put or not now or self.take_off(door, name, saved, put)', "True", Q + "test_f1_a_press_sends_the_order_and_puts_its_districts_fee_on_once"),
    ("a rule left on is said", S, "                    return True\n        return False\n\n    def press", "                    return True\n        return True\n\n    def press",
     Q + "test_f15_the_second_save_is_tried_again_and_a_rule_left_on_is_said"),
    ("the second save is tried again", S, "for _ in range(2):  ", "for _ in range(1):  ", Q + "test_f15_the_second_save_is_tried_again_and_a_rule_left_on_is_said"),
    ("an answer that never came is looked for", S, "(not put or not self.landed(door, name, order))", "True", Q + "test_f14_a_first_save_with_no_answer_still_ends_with_the_rule_off"),
    ("a save not read again still loses its rule", S, "                self.landed(door, name, order, put)\n", "                pass\n", Q + "test_f16_a_save_that_cannot_be_read_again_still_ends_with_the_rule_off"),
    ("an order at its store has its fee worked out again", S, "        if not route.with_fee(body, order, fee):", "        if not body:", Q + "test_f2_pressed_again_the_fee_is_worked_out_again_and_never_added_twice"),
    ("a refused rule does not stop the order", S, "if e.code == 417 and put: ", "if False: ", Q + "test_f12_a_save_the_site_refuses_with_the_rule_is_made_without_it"),
    ("an edit meanwhile is not called unchanged", S, " and not (fee and route.routed(order, store)):", ":", Q + "test_f17_an_edit_before_the_first_save_is_never_written_over_and_never_called_unchanged"),
    ("a rule chosen meanwhile is theirs", S, "if put and now and now != put: ", "if False: ", Q + "test_f18_a_rule_someone_chose_meanwhile_is_theirs"),
    ("the store for its stock carries the fee", S, "return self.write(door, name, order, pick, named_by, why, rule)", "return self.write(door, name, order, pick, named_by, why)", Q + "test_f20_the_store_for_its_stock_carries_the_districts_fee"),
    ("the header names the order's rule", S, '"shipping_rule", "grand_total"', '"grand_total"', Q + "test_f8_another_rule_an_agent_chose_keeps_its_fee_once_and_comes_off"),
    ("a site with no rule is left as before", S, "        if not rule and not door.any_fee():\n            return None\n", "", Q + "test_f11_a_retailer_with_no_rule_and_a_site_not_updated_come_out_as_before"),
    ("a site not updated answers 403 and the press goes on", S, "        except TenantError:\n            return False\n\n    def rows", "        except ZeroDivisionError:\n            return False\n\n    def rows",
     C + "test_a_site_not_yet_updated_has_no_fee_whatever_it_answers"),
    ("a rule the role may not read is unreadable", S, "            if e.code != 403:\n                raise\n            return {n: {} for n in names}", "            raise", C + "test_a_right_the_role_lacks_makes_a_rule_unreadable_and_a_dead_site_does_not"),
    ("the rule is read above the store", R, "and not (store and how and fee):", "and not (store and how):", Q + "test_f3_the_nearest_rule_up_the_tree_is_taken_above_the_store_too"),
    ("the nearest rule wins", R, "        fee = fee or row.get(FEE) or None", "        fee = row.get(FEE) or fee", Q + "test_f3_the_nearest_rule_up_the_tree_is_taken_above_the_store_too"),
    ("a disabled rule is not used", R, '    if rule.get("disabled"):', "    if False:", Q + "test_f9_a_rule_the_site_would_charge_wrongly_is_never_put_on"),
    ("a buying rule is not used", R, '    if rule.get("shipping_rule_type") != "Selling":', "    if False:", Q + "test_f9_a_rule_the_site_would_charge_wrongly_is_never_put_on"),
    ("another company's rule is not used", R, 'return "" if rule.get("company") == order.get("company") else', 'return "" if True else', Q + "test_f9_a_rule_the_site_would_charge_wrongly_is_never_put_on"),
    ("the agent's no-fee rule stays", R, '        if rules[own].get("calculate_based_on") == "Fixed" and', "        if False and", Q + "test_f7_the_no_fee_rule_an_agent_chose_stays_and_no_press_adds_a_fee"),
    ("the app's own no-fee rule does not", S, "not put or not now or self.take_off(door, name, saved, put)", "not put or not now or not fee['row'].get('shipping_amount') or self.take_off(door, name, saved, put)", Q + "test_f7b_a_no_fee_rule_the_app_put_on_never_stays"),
    ("a rule the agent chose is kept once", R, "        if own != named:\n", "        if False:\n", Q + "test_f8_another_rule_an_agent_chose_keeps_its_fee_once_and_comes_off"),
    ("the fee's row takes the rule's name", R, '{**t, "description": row.get("label")} if', "t if", Q + "test_f4_the_district_changed_the_same_row_takes_the_other_rules_amount_and_name"),
    ("with two rows none is renamed", R, "    if len(was) == 1 and", "    if was and", Q + "test_f6_two_rows_on_the_fees_account_are_named_and_none_renamed"),
    ("a row of another cost center is not renamed", R, ' and row.get("cost_center") in (None, "", was[0].get("cost_center"))', "", Q + "test_f6_two_rows_on_the_fees_account_are_named_and_none_renamed"),
    ("two charges are said", R, "            if len(now) > 1:\n                do", "            if False:\n                do", Q + "test_f6_two_rows_on_the_fees_account_are_named_and_none_renamed"),
    ("a fee typed elsewhere is said", R, "if other else \"\"\n", "if False else \"\"\n", Q + "test_f5b_a_fee_typed_on_another_account_is_named"),
    ("an earlier fee left behind is said", R, "the right delivery fee\" if left else", "the right delivery fee\" if False else", Q + "test_f10_a_district_with_no_rule_is_said_when_others_have_one"),
    ("a tax on the fee is not a tax on the goods", R, ' and t.get("charge_type") != "On Previous Row Amount"]', "]", Q + "test_f20b_a_tax_on_the_fee_hides_no_warning_about_the_goods"),
    ("the new total is said at a second press too", R, "total_moved(was, order or {}) if was else None", "None", Q + "test_f2_pressed_again_the_fee_is_worked_out_again_and_never_added_twice"),
    ("a rule left by another press comes off", S, '                if put and now.get("shipping_rule") == put and fee["why"] == "set":', "                if False:", Q + "test_f17_an_edit_before_the_first_save_is_never_written_over_and_never_called_unchanged"),
    ("a look that fails is never read as off", S, "                except TenantError:\n                    return False\n                if now", "                except TenantError:\n                    return True\n                if now", Q + "test_f15_the_second_save_is_tried_again_and_a_rule_left_on_is_said"),
    ("two charges are never added up", R, "            if len(now) > 1:        # which", "            if False:        # which", Q + "test_f6_two_rows_on_the_fees_account_are_named_and_none_renamed"),
    ("a repair says the fee too", S, "return route.put_right(order, store, saved, words)", "return route.put_right(order, store, saved)", Q + "test_f20a_a_lost_tax_and_the_fee_come_back_in_one_press"),
    ("the last wait is looked after", S, "WAIT_S = (1, 1, 2, 3, 4, 0)", "WAIT_S = (1, 1, 2, 3, 4)", Q + "test_f14_a_first_save_with_no_answer_still_ends_with_the_rule_off"),
    ("a second fee is a warning", R, "            if not was: ", "            if False: ", Q + "test_f5b_a_fee_typed_on_another_account_is_named"),
    ("the fee is not blamed on the store", R, 'if fee.get("moved") or not blame else blame', "if not blame else blame", Q + "test_f1_a_press_sends_the_order_and_puts_its_districts_fee_on_once"),
    # 1.4.0: what arrives of an order, and that it goes back whole
    ("the header is asked for by its fields", S, 'self.rows("Sales Order", HEADER, [["name", "=", name]])', 'self.rows("Sales Order", ["*"], [["name", "=", name]])',
     W + "test_nothing_of_the_customer_arrives"),
    ("a save is answered without the order", S, '        out = self._send("POST", "/api/method/ivendnext_mpos.api.v1.bulk_update",\n                         {"docs": json.dumps([{**body, "doctype": "Sales Order", "docname": name}])}, "save")',
     '        self._send("PUT", "/api/resource/Sales Order/".replace(" ", "%20") + name, body, "save")\n        out = {"message": {"failed_docs": []}}', W + "test_nothing_of_the_customer_arrives"),
    ("the lines are read again by name", S, 'child, named if saved else ["*"]', 'child, ["*"]', W + "test_the_save_is_answered_without_the_order_and_a_lines_cost_comes_once"),
    ("the lines go back whole", S, 'child, named if saved else ["*"]', "child, named", W + "test_every_row_goes_back_whole_and_in_its_order"),
    ("every row is read, not the first page", S, 'parent: str = "", most: str = "0"', 'parent: str = "", most: str = "20"', W + "test_every_row_goes_back_whole_and_in_its_order"),
    ("the rows are read in their own order", S, 'order_by="idx asc", ', "", W + "test_every_row_goes_back_whole_and_in_its_order"),
    ("the header is read before the lines", S, "[self.header(name), *together(tables)]", "(lambda t: [self.header(name), *t])(together(tables))",
     W + "test_an_edit_between_the_header_and_the_lines_is_never_written_over"),
    ("the lines' tax is read again", S, '                                         "item_tax_template", "item_tax_rate"]),', '                                         "item_tax_template"]),',
     W + "test_an_order_short_of_its_tax_after_the_save_is_never_called_sent"),
    ("an empty field is left out", S, "{k: v for k, v in r.items() if v is not None} for r in data", "r for r in data", W + "test_an_empty_field_is_left_out_as_a_record_read_leaves_it"),
    ("a refusal answered 200 is a refusal", S, "        if failed:\n", "        if False:\n", M + "ShopApi.test_a_refused_save_is_answered_200_and_raised_as_what_it_is"),
    ("a right the save lacks is told as one", S, '{"PermissionError": 403, "DoesNotExistError": 404}', "{}", M + "ShopApi.test_a_refused_save_is_answered_200_and_raised_as_what_it_is"),
    ("an order held by another save is not at fault", S, ' and kind not in BUSY', "", M + "ShopApi.test_a_refused_save_is_answered_200_and_raised_as_what_it_is"),
    ("a repair the site refuses is not called written", S, 'if saved and (saved["modified"] == order["modified"] or not route', "if saved and (not route",
     X + "test_t14b_a_repair_the_site_refuses_is_said_as_not_saved"),
    ("every field of the header is needed", S, '"tax_category", "taxes_and_charges", ', '"tax_category", ', X + "test_t13_the_chains_own_tax_table_is_left_as_it_is"),
    ("an order the list does not hold is gone", S, "        if not got:\n            raise TenantError(\"GET Sales Order", "        if False:\n            raise TenantError(\"GET Sales Order", M + "ShopApi.test_an_order_the_list_does_not_hold_is_gone"),
    ("a save not read again is said", S, "        except TenantError:\n            if put:\n", "        except ZeroDivisionError:\n            if put:\n",
     T + "test_s8d_a_save_that_cannot_be_read_again_says_what_to_check"),
    ("a refusal after the write is not called unsaved", S, 'if saved and (saved["modified"] == order["modified"] or not route.routed(saved, store)):', "if True:",
     T + "test_s8c_a_refusal_after_the_write_is_answered_from_the_order_as_it_stands"),
    # 1.3.0: what the tills hold (the engine's own rule), and the new store's sales tax
    ("a booked return is never counted again", S, '["custom_consolidated_credit_note", "is", "not set"], ', "",
     H + "test_a_return_gives_its_units_back_until_it_is_booked_and_never_after"),
    ("a hand-over has left the shelf", S, ', ["transaction_mode", "!=", "Delivery"]]', "]",
     H + "test_a_till_order_is_held_by_its_sales_order_and_not_again_here"),
    ("a till order is not held twice", S, ', ["POS Invoice Item", "transaction_mode", "!=", "Order"]]', "]",
     H + "test_a_till_order_is_held_by_its_sales_order_and_not_again_here"),
    ("goods to collect are held", S, "    return [lines(not_booked), lines(to_collect), parts", "    return [lines(not_booked), parts",
     H + "test_goods_paid_for_and_not_collected_are_held"),
    ("goods collected are not held", S, '                  ["POS Invoice Item", "custom_is_fulfillment_delivered", "=", 0],\n', "",
     H + "test_goods_paid_for_and_not_collected_are_held"),
    ("goods brought back uncollected are not held", S, ',\n                  ["POS Invoice Item", "custom_is_fulfillment_returned", "=", 0]]', "]",
     H + "test_goods_paid_for_and_not_collected_are_held"),
    ("a set to collect holds its parts", S, "parts(not_booked), parts(to_collect)]", "parts(not_booked)]",
     H + "test_a_set_holds_its_parts_as_its_own_line_was_sold"),
    ("a part is matched to its own line", S, 'if r.get("of_line") == r.get("line")]', "]",
     H + "test_a_set_holds_its_parts_as_its_own_line_was_sold"),
    ("the new store's tax row is written", R, "    if rows:\n        out[\"taxes\"] = rows\n", "",
     X + "test_t1_the_new_stores_tax_is_charged_and_the_old_ones_is_not"),
    ("the lines take the new store's rates", R, '**(tax or {}).get(ln.get("name"), {})}', "}",
     X + "test_t1_the_new_stores_tax_is_charged_and_the_old_ones_is_not"),
    ("how the price holds the tax is kept", R, '            **({k: mine[0].get(k) for k in ("included_in_print_rate", "cost_center")} if mine else {})})',
     "            })", X + "test_t4_the_new_row_is_as_the_form_adds_it_and_keeps_how_the_price_holds_the_tax"),
    ("tax rows a person took off stay off", R, "    if unpaid(order) and not lost(order):", "    if False:",
     X + "test_t8_tax_rows_taken_off_by_a_person_are_never_put_back"),
    ("an order with no tax row is not healed", R, 'return bool(unpaid(order)) and any(by_the_form(t) for t in order.get("taxes") or [])',
     "return bool(unpaid(order))", X + "test_t8_tax_rows_taken_off_by_a_person_are_never_put_back"),
    ("an order with no tax is said", R, "        return NO_TAX", "        return \"\"",
     X + "test_t8_tax_rows_taken_off_by_a_person_are_never_put_back"),
    ("a tax set on the store alone is said", S, "        return route.not_set(store, line[\"item_code\"]) if charged else \"\"", "        return \"\"",
     X + "test_t21_a_tax_set_on_the_store_alone_is_said_and_a_store_that_charges_none_is_not"),
    ("a store that charges no tax says nothing", S, "own and any(route.rates(door.tax_at(order, line, store, own)).values())", "own",
     X + "test_t21_a_tax_set_on_the_store_alone_is_said_and_a_store_that_charges_none_is_not"),
    ("the form's row is known by its rate, not its mark", R, 'return row.get("charge_type") == "On Net Total" and not _n(row.get("rate"))',
     'return bool(row.get("set_by_item_tax_template"))', X + "test_t14_an_order_that_lost_its_tax_before_1_3_0_gets_it_at_the_next_press"),
    ("a new row holds the tax as the row beside it", R, """ or [
        t for t in rows if t.get("charge_type") == "On Net Total"]""", "",
     X + "test_t12b_a_rate_typed_where_there_was_no_tax_is_named_beside_the_new_stores"),
    ("a typed rate beside the store's tax is said", R, "if extra and not order.get", "if False and not order.get",
     X + "test_t12b_a_rate_typed_where_there_was_no_tax_is_named_beside_the_new_stores"),
    ("a delivery charge does not hide a missing tax", R, "    if unpaid(order) and not any(", "    if unpaid(order) and not order.get(\"taxes\") and not any(",
     X + "test_t8b_a_missing_tax_is_said_with_a_delivery_charge_on_the_order"),
    ("a store with no tax for an item is refused", S, "                if ln[\"item_tax_template\"] != own:", "                if False:",
     X + "test_t9_a_store_with_no_tax_for_an_item_is_refused_in_words"),
    ("the new store's own template may stay", S, "                if ln[\"item_tax_template\"] != own:", "                if True:",
     X + "test_t10_a_template_picked_by_hand_stays_only_when_it_is_the_new_stores_own"),
    ("an untaxed line is never refused", S, "            elif route.taxed(order, ln):", "            elif True:",
     X + "test_t11_no_tax_is_no_tax_at_the_new_store_too"),
    ("a rate typed for the old store goes", R, '{**t, "rate": 0} if t in old else t', "t",
     X + "test_t12_a_rate_typed_on_the_old_stores_row_does_not_follow_the_order"),
    ("the chain's own tax table stays", R, ' and not order.get("taxes_and_charges")]', "]",
     X + "test_t13_the_chains_own_tax_table_is_left_as_it_is"),
    ("an order that lost its tax gets it", S, "        lost = route.lost(order)\n", "        if True:",
     X + "test_t14_an_order_that_lost_its_tax_before_1_3_0_gets_it_at_the_next_press"),
    ("tax still missing is never called sent", R, '"Check the sales tax" if note else "Check the delivery fee" if do else "Sent to store"', '"Sent to store"',
     X + "test_t16_an_account_the_save_still_leaves_out_is_never_called_sent"),
    ("an item the shop refuses is said in words", S, "            if e.code == 417:                   # an item disabled", "            if False:                   # an item disabled",
     X + "test_t20_an_item_disabled_since_is_said_as_the_save_would"),
    ("the top of the tree asks for a district", S, "return _warning(no_district(territory) if top else no_store(territory))",
     "return _warning(no_store(territory))", X + "test_t18_the_top_of_the_tree_asks_for_a_district"),
    ("an account not applicable has no rate", R, "for a, v in got.items() if isinstance(v, (int, float))}", "for a, v in got.items() if v != \"N/A\" or True}",
     X + "test_t19_an_account_marked_not_applicable_needs_no_row"),
    ("rates with no template are the old line's", S, 'if got.get("item_tax_template") else {}', "",
     M + "ShopApi.test_the_tax_at_a_store_is_asked_of_iVendNext_and_nothing_else_is_sent"),
    # 1.2.0: Ship from, the nearest store with the stock
    ("the region's own store before a neighbour", R, "        keyed.append(((step, below, name), row[FIELD]))",
     "        keyed.append(((step, name), row[FIELD]))",
     K + "test_a_regions_own_store_comes_before_a_neighbouring_districts_whatever_their_names"),
    ("a call-back after no store had it still warns", R, "        if why == SHORT:            # a call-back",
     "        if False:            # a call-back", B + "test_k5b_a_call_back_after_no_store_had_it_still_warns"),
    ("an own store that cannot ship is said", S, "route.STOCKED if home in ok or not home else route.OWN_OUT",
     "route.STOCKED", B + "test_k23_its_own_store_cannot_ship_and_a_neighbour_has_it_is_said"),
    ("another store's stock is never counted", S, "        return {k: v for k, v in out.items() if k[1] in mine}",
     "        return out", M + "ShopApi.test_stock_is_in_stock_less_reserved_less_what_the_tills_hold"),
    ("what the tills hold is not free", S, "            out[k] = out.get(k, 0.0) - route._n(r.get(\"qty\"))",
     "            pass", M + "ShopApi.test_stock_is_in_stock_less_reserved_less_what_the_tills_hold"),
    ("a supplier's or a service part needs no stock", R,
     '        if p.get("item_code") and not p.get("delivered_by_supplier") and p["item_code"] not in non_stock:',
     '        if p.get("item_code"):', B + "test_k20_a_bundles_supplier_part_or_service_part_needs_no_stock"),
    ("the old store's stock figures are left out", R, 'OLD_STORE = ("actual_qty", "projected_qty")', "OLD_STORE = ()",
     B + "test_k21_the_old_stores_stock_figures_are_left_for_the_save_to_fill"),
    ("a long list is read in parts", S, "        if part and len(urllib.parse.quote_plus(json.dumps(part + [n]))) > URL_PART:",
     "        if False:", M + "ShopApi.test_a_chains_long_list_of_stores_keeps_every_address_short_and_five_reads"),
    ("Ship from is read above the store", R, "and not (store and how and fee):", "and not store:",
     B + "test_k2_short_at_its_store_it_goes_to_the_nearest_store_with_every_line"),
    ("the closest territory's Ship from wins", R, "        how = how or (row.get(FROM) if row.get(FROM) in (OWN, NEAREST) else \"\")",
     "        how = (row.get(FROM) if row.get(FROM) in (OWN, NEAREST) else \"\") or how",
     B + "test_k6b_the_closest_territorys_ship_from_wins_even_below_the_store"),
    ("a retailer without Ship from reads no stock", S, "        if how == route.NEAREST:\n            parts",
     "        if True:\n            parts", B + "test_k7_a_retailer_not_yet_updated_routes_as_before_and_reads_no_stock"),
    ("reserved stock is not free", S, '_n(r.get("actual_qty")) - route._n(r.get("reserved_qty"))', '_n(r.get("actual_qty"))',
     M + "ShopApi.test_stock_is_in_stock_less_reserved_less_what_the_tills_hold"),
    ("a supplier's line needs no stock", R, '        if ln.get("delivered_by_supplier") or not ln.get("is_stock_item", 1)',
     '        if not ln.get("is_stock_item", 1)', B + "test_k2_short_at_its_store_it_goes_to_the_nearest_store_with_every_line"),
    ("the stock unit counts", R, "        q = _n(q) if q is not None else", "        q = _n(ln.get(\"qty\")) if q is not None else",
     B + "test_k9_the_stock_unit_counts_and_the_same_item_on_two_lines_adds_up"),
    ("a bundle's parts need stock", R, '            need[p["item_code"]] = need.get(p["item_code"], 0.0) + _n(p.get("qty"))',
     "            pass", B + "test_k10_a_bundle_needs_its_parts_and_a_service_needs_nothing"),
    ("a store that cannot ship is never chosen", S, "ok = [s for s in near if s in whs and route.can_ship(whs[s], order)]",
     "ok = [s for s in near if s in whs]", B + "test_k11_a_store_that_cannot_ship_is_never_chosen_for_its_stock"),
    ("its own store first", R, "    if home and holds(home, need, stock):", "    if False:",
     B + "test_k19_its_own_store_with_the_stock_comes_before_a_store_below_it"),
    ("near is the shop's tree", R, "        step = next((i for i, t in enumerate(mine) if t in up), len(mine))",
     "        step = 0", K + "test_near_is_the_shops_own_tree"),
    ("no store with every line is said", R, "    elif why == SHORT:", "    elif False:",
     B + "test_k5_no_store_holds_every_line_keeps_its_own_store_and_says_so"),
    ("a double click on a stock move answers Already", S,
     "                    return route.already(store, named_by, why, now)",
     "                    return _warning(CHANGED)", B + "test_k13b_a_double_click_on_a_stock_move_answers_already"),
    ("the signature is checked", S, "        if not secrets or all(route.verify(ts, sig, raw, s) for s in secrets):",
     "        if not secrets:", M + "ManyShops.test_another_shops_secret_an_unknown_site_and_no_site_are_refused"),
    ("each shop's own secret", S, "record = self.store.get(site) if site else None",
     "record = self.store.get(self.store.sites()[0]) if site else None",
     M + "ManyShops.test_another_shops_secret_an_unknown_site_and_no_site_are_refused"),
    ("each shop's own user key", S, 'if k.startswith("user:"))', 'if ":" in k)',
     M + "ManyShops.test_each_shop_is_written_with_its_own_key_under_the_librarys_field"),
    ("a press before the shop's key arrives is answered in words", S, "        if door is None:\n            return 200, _warning(NOT_SET_UP)\n",
     "", M + "ManyShops.test_a_press_before_connect_again_is_answered_in_words_and_writes_nothing"),
    ("a refused key is named in words", S, "            if e.code == 401:", "            if False:",
     T + "test_s9_the_apps_user_refused_by_the_shop_is_said_in_words"),
    ("a missing right says to update the app", S, "            if e.code == 403:", "            if False:",
     T + "test_s9_the_apps_user_refused_by_the_shop_is_said_in_words"),
    ("the write names the order as it was read", S, '{**body, "modified": order["modified"]}', "{**body}", T + "test_s1_an_order_goes_to_its_districts_own_store_on_the_header_and_every_line"),
    ("a stale write is answered in words, never written over", S, "            if e.kind == STALE:", "            if False:",
     T + "test_s7_an_edit_saved_between_the_read_and_the_write_is_never_written_over"),
    ("a double click answers Already", S, "                if route.routed(now, store) and not route.lost(now) and", "                if False and",
     T + "test_s7b_a_double_click_answers_already_never_changed"),
    ("a total the store changes is told", R, "    if not moved:\n        return \"\"\n", "    if True:\n        return \"\"\n", T + "test_s3b_a_total_the_store_changes_is_told_to_the_agent"),
    ("a record name is one path segment", S, 'urllib.parse.quote(p, safe="")', "urllib.parse.quote(p)",
     M + "ShopApi.test_a_record_name_is_one_path_segment"),
    ("only a draft is written", S, "        if order.get(\"docstatus\") != 0:", "        if False:",
     T + "test_s6_a_submitted_order_is_never_written"),
    ("a territory gone from the tree", S, "                if e.code == 404:\n                    return {}", "                if False:\n                    return {}",
     T + "test_a_territory_gone_from_the_tree_names_no_store"),
    ("every line takes the store", R, '    lines = [{**_moved(ln, store), ',
     '    lines = [{**(_moved(ln, store) if not ln.get("delivered_by_supplier") else ln), ',
     T + "test_s1_an_order_goes_to_its_districts_own_store_on_the_header_and_every_line"),
    ("a bundle's parts take the store", R, '        out["packed_items"] = [_moved(p, store) for p in order["packed_items"]]',
     '        out["packed_items"] = [dict(p) for p in order["packed_items"]]', T + "test_s1c_a_bundles_parts_ship_from_the_store_too"),
    ("the walk goes up the tree", R, '        name = row.get("parent_territory")', "        name = None",
     T + "test_s2_a_district_without_a_store_takes_the_store_above_it"),
    ("a routed order is not written again", S, "        if route.routed(order, store):", "        if False:",
     T + "test_s3_a_second_press_changes_nothing_and_says_where_the_order_is"),
    ("a store that cannot ship is never written", S, "        if not route.can_ship(wh, order):", "        if False:",
     T + "test_s8b_a_group_a_disabled_or_another_companys_store_is_never_written"),
    ("a group is not a store", R, '    return (not warehouse.get("is_group") and not warehouse.get("disabled")',
     '    return (not warehouse.get("disabled")', T + "test_s8b_a_group_a_disabled_or_another_companys_store_is_never_written"),
    ("another company's store is not this order's", R, '            and warehouse.get("company") == order.get("company"))',
     "            and True)", T + "test_s8b_a_group_a_disabled_or_another_companys_store_is_never_written"),
    ("an order the shop will not save is named in words", S, "                if e.code == 417:               # the order's own fault", "                if False:               # the order's own fault",
     T + "test_s8_an_order_the_shop_will_not_save_is_said_in_the_services_own_words"),
    ("one order a press", R, "    if len(ctx[\"records\"]) != 1:", "    if not ctx[\"records\"]:",
     T + "test_a_press_must_name_exactly_one_sales_order"),
    ("a long name is cut to the answer's limit", R, "    return text if len(text) <= most else text[: most - 1] + \"…\"",
     "    return text", T + "test_a_long_store_name_is_cut_to_the_answers_limit"),
    ("the prefix names the field", R, '    FIELD, FROM, FEE = base + "_store", base + "_from", base + "_fee"', "    FIELD, FROM, FEE = FIELD, FROM, FEE",
     M + "Prefix.test_the_field_follows_the_prefix_and_the_manifest_names_it"),
    ("a redirect is not followed", S, "urllib.request.build_opener(_NoRedirect)", "urllib.request.build_opener()",
     M + "ShopApi.test_a_redirect_is_not_followed_and_the_key_goes_nowhere_else"),
    ("a cut answer is an unknown outcome", S, "(OSError, ValueError, http.client.HTTPException) as e:     # OSError",
     "(OSError, ValueError) as e:     # OSError", M + "ShopApi.test_an_answer_cut_short_is_an_unknown_outcome_never_a_crash"),
    ("the shop's error type is read", S, 're.M) or [""])[-1]', 're.M) and [""] or [""])[-1]',
     M + "ShopApi.test_a_stale_write_is_named_by_the_shops_error_type_and_its_message_is_dropped"),
    ("the function checks the signature too", S, "    code, out = svc.handle(method, path, headers, raw)\n",
     "    code, out = (200, {'ok': 1}) if path != '/health' else svc.handle(method, path, headers, raw)\n",
     M + "AsAFunction.test_health_a_signed_press_either_body_form_and_a_refusal"),
    # the test call (X-iVendNext-Test: 1, tools/app_template/service/testcall.py): checked as a real call, never the handler
    ("a test call never reaches the handler", "service/app.py", "if testcall.is_test(headers):", "if False:",
     "test_service.TestCall.test_a_signed_test_call_is_answered_ok_without_the_handler"),
    ("a test call is answered only where its route matches", "service/app.py",
     '        if path == "/press/route":\n',
     '        if testcall.is_test(headers):\n            return testcall.answer("x")\n        if path == "/press/route":\n',
     "test_service.TestCall.test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404"),
]

def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s35-canary-")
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
    from concurrent.futures import ThreadPoolExecutor
    for c, (verdict, last) in zip(CANARIES, ThreadPoolExecutor(3).map(lambda c: run(*c), CANARIES)):
        bad += verdict != "RED"
        print(f"{verdict:6} {c[0]} — {c[4]} — {last}")
    print(f"{len(CANARIES) - bad} of {len(CANARIES)} canaries RED")
    sys.exit(1 if bad else 0)
