#!/usr/bin/env python3
"""S94's canaries: each rule that keeps a store's ordering right has a test that must go RED when the rule is taken out. For each mutation this copies the
sample (and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change
(the anchor must match exactly once, and a Python mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test).
The runner is S84's: a defect here is a defect there.

    python3 samples/s94_assortment_planning/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, H, PG, GR, R, MF = "service/app.py", "service/retailer.py", "service/page.py", "grid.py", "rng.py", "manifest.json"
E, C, G = "test_service.ExamplesTest.", "test_service.ChangeTest.", "test_service.WarehouseTest."
W, K, O, B = "test_service.WritingTest.", "test_service.ClusterTest.", "test_service.OrderTest.", "test_service.PressTest."
M, D, N, T = "test_manifest.ManifestTest.", "test_door.DoorTest.", "test_door.ManyTest.", "test_retailer_steps.RetailerStepsTest."
PJ, J = "service/page.js", "test_page_js.PageTest."
BY, OR = "buy.py", "service/orders.py"
BC, BD, BB, BR = (f"test_buy.{x}Test." for x in ("Curve", "Deal", "Became", "Request"))
BV, BU = "service/buyview.py", "service/buy.js"
VS, VH, VP, VO, VC, VF, VR = (f"test_buyview.{x}Test." for x in ("Shown", "Shares", "Pack", "Own", "Colors", "Follow", "Reading"))
OD, OL, OM, OX, OC, OK = (f"test_orders.{x}Test." for x in ("Draft", "Level", "Move", "Cancel", "Curve", "Color"))
SH, SO, SM, SB, SV = (f"test_share_rule.{x}Test." for x in ("Share", "Options", "Made", "Flagship", "View"))
SU, SR = "test_share.ShareTest.", "share.py"
DS, DV, DJ = "send.py", "service/deliveries.py", "service/deliver.js"
XS, XT, XJ = "test_send.SendTest.", "test_send.TransferTest.", "test_deliver_js.DeliverTest."
XP, XW, XO, XF, XR = (f"test_deliveries.{x}Test." for x in ("Pick", "Work", "Sent", "Follow", "Steps"))
PO, PR, PC, PP, PS, PF = (f"test_page.{x}Test." for x in ("Open", "Grid", "Change", "Paste", "Start", "Fence"))

CANARIES = [
    # what a level starts from
    ("the figure of an item nobody orders any more is read", R, 'level, qty, most = line.get("level_from_sales"), line.get("qty_from_sales"), None', "return None", C + "test_an_item_that_replaces_its_similar_item"),
    ("nothing sold gives no figure", R, 'if not line or num(line.get("sold")) <= 0:', "if not line:", C + "test_a_similar_item_that_sold_nothing_gives_no_level_though_it_keeps_a_safety_stock"),
    ("the lowest of the cluster, not the highest", R, "return min(others, key=", "return max(others, key=", C + "test_a_store_that_never_sold_the_similar_item_takes_the_lowest_of_its_cluster"),
    ("a color with no match starts from the one that sold most", R, "        for a, v in self.best.items():\n", "        for a, v in ():\n", C + "test_a_new_color_starts_from_the_color_that_sold_most_and_the_change_says_so"),
    ("the color that sold most, not least", R, "min(c, key=lambda v: (-c[v], v))", "min(c, key=lambda v: (c[v], v))", C + "test_a_new_color_starts_from_the_color_that_sold_most_and_the_change_says_so"),
    ("a level is written in time for the goods to arrive", R, "days=lead + AHEAD)", "days=lead)", E + "test_a_supermarkets_new_line"),
    ("an item the store orders already keeps its level", R, "if ordered(self.report.get(store, {}).get(item)) and not ends:", "if False:", C + "test_an_item_the_store_orders_already_keeps_its_level"),
    ("an old maximum goes with a new level", R, 'num(pair["most"]) if num(pair["has_most"]) else 0', 'num(pair["most"]) if num(pair["has_most"]) else None', C + "test_an_item_that_left_and_returns_starts_from_its_own_sales_without_its_old_maximum"),
    ("an item kept after all is looked at again on its day", R, "            return self._pair(line, store, item, JOIN, max(starts_on(start, self._lead(row, kind)), self.today), already=1,", "            return self._pair(line, store, item, JOIN, max(starts_on(start, self._lead(row, kind)), self.today), already=1, result=ALREADY,", C + "test_an_item_kept_after_all_and_approved_after_its_stop_is_ordered_again"),
    ("of two that start one item the later stands", S, 'order_by="approved_on desc, name desc"', 'order_by="approved_on asc, name asc"', C + "test_of_two_changes_that_start_one_item_the_later_ones_figure_stands"),
    ("a level with nothing to start from is said", R, "            look += self._none(line, [p for p in none if not p[\"first_qty\"]]) + self._none(line, [p for p in none if p[\"first_qty\"]], True)\n", "", E + "test_a_new_item_starts_from_its_similar_items_sales"),
    ("a warehouse nobody told to buy is said", R, "            look += self._from_warehouse(line, [p for p in start if not p[\"first_qty\"]])\n", "", G + "test_stores_filled_from_a_warehouse_nobody_told_to_buy"),
    ("the last stores a warehouse fills", R, "            look += self._last_store(line, leaves)\n", "", G + "test_the_last_stores_a_warehouse_fills"),
    ("a week counts each item from its first day", R, "week += week_at(item, s, items, report, first, last, color)", "week += units / 182 * 7", E + "test_a_week_in_the_stores_that_sold_it"),
    # what leaves
    ("a row at zero is stopped too", R, "here = r and (has_level(r) or not no_longer_ordered(r))", "here = r and has_level(r)", E + "test_d_a_pack_that_leaves"),
    ("what the store still holds is stopped too", R, 'or not r and (num(h.get("in_stock")) or num(h.get("on_order")))', "", C + "test_what_a_store_still_holds_with_no_level_is_stopped_too"),
    ("an end given before the launch has started", R, ' and not self.was.orders(store, line["item"], self.today, self.items.color_of(item)):', ":", C + "test_an_end_given_after_the_launch_was_approved_and_before_it_started"),
    ("a size made later is stopped with its style", R, "                if whole and stops:                          # a size made later is stopped with its style", "                if False:", C + "test_a_dropped_style_stops_its_sizes_and_the_ones_made_later"),
    ("a style that returns is stopped no more", R, 'if whole and self._row(item, store).get("stop"):', "if False:", C + "test_a_dropped_style_stops_its_sizes_and_the_ones_made_later"),
    ("a style's row is written after its sizes'", S, 'for f in ("style", "item", "day"))', 'for f in ("item", "day"))', W + "test_a_style_of_many_sizes_is_stopped_after_all_of_them"),
    ("the open requests and orders are named", R, '(f" Open: {named(numbers)}." if numbers else "")', '""', E + "test_what_leaves_names_the_open_requests_and_orders_that_hold_it"),
    # the range decides
    ("a store's own line wins", R, "return [own] if own else [x for c in", "return [x for c in", C + "test_the_stores_own_line_wins"),
    ("a pair is started only while the range has it in", S, """why = "A later change took it out of this store's range." if not first else""", 'why = "" if not first else', C + "test_a_later_change_is_never_undone_by_an_earlier_one"),
    ("a launch that slips starts on its new day", S, 'late = first and not p.get("request") and first > (rng.day(p.get("range_from")) or first)', "late = False", C + "test_a_launch_that_slips_starts_on_its_new_day_alone"),
    ("a return still to come does not keep it on order", S, "if first and rng.starts_on(first, lead.get(p[\"item\"], site.usual)) <= today else", "if first else", C + "test_a_return_planned_before_the_exit_does_not_keep_it_on_order_all_summer"),
    ("an item an earlier change will stop is started again", R, "if ordered(self.report.get(store, {}).get(item)) and not ends:", "if ordered(self.report.get(store, {}).get(item)):", C + "test_a_return_planned_before_the_exit_does_not_keep_it_on_order_all_summer"),
    ("it sells until its last day", R, "bool(last < today if last else stop and stop <= today)", "bool(stop and stop <= today)", C + "test_a_season_that_starts_and_ends"),
    ("a canceled change gives the range back", S, 'put.append({"name": x["name"], **was,', 'gone.append(x["name"]) or put.append({"name": x["name"], **{},', C + "test_a_change_canceled_the_day_before_its_first_day"),
    ("a starting range works out no pair", S, "        plan = None if start else rng.Plan(", "        plan = rng.Plan(", C + "test_the_starting_range_starts_nothing_stops_nothing_and_tells_no_store"),
    ("one size cannot be ranged", R, 'if row.get("variant_of")\n', "if False\n", C + "test_what_is_wrong_is_said_before_anything_is_worked_out"),
    # sent once, worked out once
    ("a line changed meanwhile starts it again", S, "            raise Changed\n        self.drop_notices", "            pass\n        self.drop_notices", C + "test_a_line_changed_while_the_change_is_worked_out_starts_it_again"),
    ("a line changed meanwhile is no timeout", S, "            except Changed:                                  # it is still asked for: the next pass reads the new line\n                continue\n", "", C + "test_a_line_changed_while_the_pass_works_it_out_is_no_timeout"),
    ("a line added meanwhile is worked out too", S, "            raise Changed                                    # one was added", "            pass                                             # one was added", C + "test_a_line_added_while_the_notices_are_written_is_worked_out_too"),
    ("a pass leaves a press's notices alone", S, ', ["progress", "is", "not set"]]), waiting)', "]), waiting)", C + "test_a_pass_that_meets_a_press_leaves_its_notices_alone"),
    ("a day the app filled in is worked out anew", S, "                if str(x.get(k) or \"\") == v:\n", "                if False:\n", C + "test_a_suggested_stop_follows_the_suppliers_time_and_a_last_day_moved_later"),
    ("a day the planner gave stands", S, "                if str(x.get(k) or \"\") == v:\n", "                if True:\n", C + "test_a_suggested_stop_follows_the_suppliers_time_and_a_last_day_moved_later"),
    ("the suggested stop is the supplier's time before the last day", S, "rng.dated(x, site.today, lead(x[\"item\"]), site.lasts)", "rng.dated(x, site.today, site.usual, site.lasts)", C + "test_a_suggested_stop_follows_the_suppliers_time_and_a_last_day_moved_later"),
    ("the lead time is the item's own", R, '(kind != TRANSFER and int(num(row.get("lead_time_days")))) or self.usual', "self.usual", C + "test_the_lead_time_is_the_items_own_or_the_sites_usual_one"),
    ("the site's usual lead time counts", H, 'int(rng.num(agents.get("usual_lead_time"))) or rng.LEAD_TIME', "rng.LEAD_TIME", C + "test_the_lead_time_is_the_items_own_or_the_sites_usual_one"),
    ("a line for one store is that store's own", S, '            if x.get("store") and not rng.num(x.get("moved")):\n', "            if False:\n", C + "test_a_line_with_a_cluster_and_a_store_is_the_stores_own"),
    ("a store with nothing to read gets no e-mail", S, ' if told or x["part"] != 1 else ""})', "})", C + "test_a_store_that_never_had_a_dropped_style_gets_no_e_mail"),
    ("the store reads what is on order", H, 'rng.num(b.get("ordered_qty")) + rng.num(b.get("indented_qty"))', "0.0", C + "test_the_store_reads_each_day_and_what_is_there"),
    ("many sentences fit the field", R, "lines[:most]) + (f", "lines) + (f", C + "test_many_things_to_look_at_fit_the_field"),
    ("an item in its first weeks counts in a week's sales", R, '    return num(line.get("sold")) / (', '    return 0 * num(line.get("sold")) / (', E + "test_c_a_store_stocked_three_weeks_ago_whose_items_have_levels"),
    ("a season's leftovers are warned of", R, "(left := {p[\"store\"] for p in start if p.get(\"returns\")", "(left := {p[\"store\"] for p in () if p.get(\"returns\")", C + "test_a_season_that_returns_with_some_left_is_warned_of_the_reports_offer"),
    ("the notices of a change taken back go", S, "        for job in (self.taken_back, self.canceled,", "        for job in (self.canceled,", C + "test_a_change_taken_back_and_one_rejected_edited_and_sent_again"),
    # only what is read back counts
    ("the writer's word is not enough", S, "if k not in two and rng.done(p, rows.get(k), today):", "if k not in two and not said.get(k):", W + "test_the_writers_word_alone_is_not_believed"),
    ("two levels at one store are never stopped", S, 'two |= {(item, r["store"])} if (item, r["store"]) in rows else set()', "two |= set()", W + "test_two_levels_at_one_store_are_never_said_to_be_stopped"),
    ("what could not be done is tried once a day", S, '["tried_on", "<", today.isoformat()], ', "", W + "test_two_levels_at_one_store_are_never_said_to_be_stopped"),
    ("a level set meanwhile is kept", S, 'and (rng.num(now.get("level")) or rng.num(now.get("qty"))):', "and False:", W + "test_a_level_somebody_set_meanwhile_is_kept"),
    ("what was there last is written down", S, 'was_level=rng.num(now.get("level"))', "was_level=p['was_level']", W + "test_a_level_changed_before_the_stop_is_stopped_and_written_down"),
    ("a late approval has its fourteen days", S, "[] if approved and approved >= floor else", "[] if False else", W + "test_a_change_approved_late_is_tried_again_from_its_approval"),
    ("a size with no row is stopped with its style", S, "                rows.setdefault((p[\"item\"], p[\"store\"]), style)\n", "                pass\n", W + "test_a_size_that_failed_once_is_stopped_with_its_style"),
    ("the writer's word to a person is kept", S, 'notes |= {answer["note"]} if rng.text(answer.get("note")) else set()', "pass", C + "test_what_the_writer_says_to_a_person_stands_on_the_change"),
    ("a cancel gives back what stood before, one after the other", S, '"was": json.dumps(was["was"]) if was.get("was") else ""}', '"was": ""}', C + "test_two_changes_canceled_one_after_the_other"),
    ("two hundred items a call", S, "ITEMS = 200 ", "ITEMS = 500 ", W + "test_a_season_of_many_items_goes_two_hundred_at_a_time"),
    ("a thousand lines a notice", R, "PART = 1000 ", "PART = 5000 ", W + "test_a_store_with_more_than_a_thousand_lines_gets_two_notices_and_one_e_mail"),
    ("from its first day a change cannot be canceled", S, '                door.update(rng.CHANGE, c["name"], {"begun": 1})\n', "", C + "test_it_cannot_be_canceled_once_a_level_has_started"),
    # the clusters and the order
    ("nothing is drafted twice for a moved store", S, '            door.update(rng.CLUSTER, c, {"known_stores": json.dumps(sorted(site.clusters[c]))})\n', "            pass\n", K + "test_a_new_cluster_drafts_nothing"),
    ("a store that joins starts a new item like its cluster did", S, '"similar_item": x.get("similar_item") or None', '"similar_item": None', K + "test_a_store_that_joins_starts_a_new_item_like_the_cluster_did"),
    ("a store that joins takes the days still to come", S, 'if (d := rng.day(x.get(f))) and d > site.today}', "if (d := None)}", K + "test_a_store_that_joins_takes_the_days_still_to_come"),
    ("a store that joined while the change waited", S, "                self.joined_since(door, site, lines,", "                (lambda *a: 0)(door, site, lines,", K + "test_a_store_that_joins_while_a_change_waits_gets_one_of_its_own"),
    ("a finished change's old notices go", S, "self.work_asked, self.old_notices, self.old_readings,", "self.work_asked, self.old_readings,", W + "test_the_notices_of_a_change_finished_over_a_year_ago_go"),
    ("a line that cannot be done is given up", S, '[["day", ">=", floor.isoformat()]]', "[]", W + "test_what_cannot_be_done_is_given_up_after_fourteen_days"),
    ("a store's transfers are drafted too", S, 'for kind in ("Purchase", rng.TRANSFER):', 'for kind in ("Purchase",):', O + "test_a_transfer_is_drafted_too_and_what_is_left_out_says_why"),
    ("how the store is supplied with the similar item", R, "for i in (item, source) if (k :=", "for i in (item,) if (k :=", G + "test_a_store_filled_from_the_warehouse_stays_so_though_its_figure_comes_from_another"),
    ("a store that joined writes no range line", S, 'for x in [y for x in lines if x["does"] != rng.FOLLOW and not (x.get("cluster") and x.get("store")) for y', 'for x in [y for x in lines if x["does"] != rng.FOLLOW for y', K + "test_a_store_moved_to_another_cluster"),
    ("a site that submits its own requests is told so", R, "{SUBMITS if submits else DRAFTS if drafts else BY_HAND}", "{DRAFTS if drafts else SUBMITS if submits else BY_HAND}", O + "test_the_change_says_how_each_kind_of_site_orders"),
    ("a notice nobody approved drafts nothing", S, '        if doc.get("status") != rng.ON:\n', "        if False:\n", O + "test_a_notice_nobody_approved_drafts_nothing"),
    # the retailer's own steps
    ("a site that takes no send step is said on the change", S, '"needs_look": rng.first_of([NOT_SENT, *look])', '"progress": ""', T + "test_and_a_change_the_pass_works_out_says_it_too"),
    ("a line deleted after the send is said", S, '(gone := then.get("lines", 0) - len(lines)) > 0:', "(gone := 0) > 0:", K + "test_a_line_deleted_after_the_change_was_sent_is_said_on_it"),
    ("an approved change is known by its mark, not its state", S, '"clusters_then"], [["decided", "=", rng.YES], ', '"clusters_then"], [["workflow_state", "=", rng.APPROVED], ', T + "test_a_step_before_approved_holds_everything_and_one_after_it_loses_nothing"),
    ("the button works in Draft alone", S, "        if state != rng.DRAFT:\n", "        if state == rng.REJECTED:\n", T + "test_a_step_before_approved_holds_everything_and_one_after_it_loses_nothing"),
    # the door
    ("a press has its own secret", S, "or all(rng.verify(ts, sig, raw, s.decode()) for s in secrets)", "", B + "test_a_press_is_checked_against_its_own_secret"),
    ("two saves that met are sent again", H, 'if e.kind != "QueryDeadlockError" or not left:', "if True:", D + "test_two_saves_that_met_are_sent_again"),
    ("only those are sent again", H, 'if e.kind != "QueryDeadlockError" or not left:', "if not left:", D + "test_any_other_refusal_is_sent_once_and_its_words_stay_out_of_the_log"),
    ("a key follows no redirect", H, "urllib.request.build_opener(_NoRedirect)", "urllib.request.build_opener()", D + "test_a_key_follows_no_redirect"),
    ("names are cut by the length of the address", H, "or len(out[-1]) == BATCH or size > room:", "or len(out[-1]) == BATCH:", D + "test_long_names_are_read_in_addresses_a_site_takes"),
    ("one retailer's odd record stops no other", S, "            except Exception as e:      # noqa: BLE001 — one retailer's odd record never stops the next one's levels", "            except ZeroDivisionError as e:", N + "test_one_retailers_trouble_never_stops_the_next_ones_levels"),
    # a first order: the split
    ("dealt across the cluster, not store by store alike", BY, "        got = [0] * len(shares)\n        for _", "        got, count, has = [0] * len(shares), 0, [0] * len(shares)\n        for _", BD + "test_example_a_the_same_for_each_store"),
    ("a tie goes to the smaller size", BY, "w[i], -i))", "w[i], i))", BD + "test_a_tie_goes_to_the_smaller_size"),
    ("typed shares pass no hundred", BY, "typed[i] = min(got, left)", "typed[i] = got", BC + "test_typed_shares_pass_no_hundred_and_the_one_cut_says_so"),
    ("the others share what is left", BY, "left * free[i] / total", "Fraction(100) * free[i] / total", BC + "test_a_typed_share_is_kept_and_the_others_share_what_is_left"),
    ("a size that came and one that never did are told apart", BY, 'if came else "Never received', 'if True else "Never received', BC + "test_two_different_facts_of_a_size_that_sold_none_and_one_that_ran_out"),
    ("too few sold is said", BY, "0 < self.sold < FEW_SOLD * len(self.rows)", "0 < self.sold < 0", BC + "test_fewer_than_ten_for_each_size_is_too_few"),
    ("the store that sells most is dealt first", BY, "key=lambda s: (-num(self.weeks.get(s)), s)", "key=lambda s: s", OD + "test_the_store_that_sells_most_is_dealt_first"),
    ("sizes stand in the retailer's own order", H, 'items.rank[(r["name"].casefold(), rng.fold(r.get("value")))] = int(rng.num(r.get("idx")))', "pass", OC + "test_letters_stand_in_the_retailers_own_order_and_a_waist_with_its_length"),
    ("a share a person typed stands at the next send", OR, 'for r in doc.get("sizes") or []} if same else {}', 'for r in []}', OC + "test_it_is_made_once_and_a_share_typed_on_it_stands_at_the_next_send"),
    ("the shares typed stand when it is read again", OR, 'stores, {rng.fold(r["size"]): r.get("yours") for r in doc.get("sizes") or []})', "stores, {})", OC + "test_read_again_the_shares_a_person_typed_stand"),
    ("a size's stores are read from the ledger", H, '["actual_qty", ">", 0], ["is_cancelled", "=", 0], ["posting_date", "<=",', '["actual_qty", "<", 0], ["is_cancelled", "=", 0], ["posting_date", "<=",', OC + "test_it_is_made_once_and_a_share_typed_on_it_stands_at_the_next_send"),
    # what is drafted
    ("raised to the least order", BY, "    qty = max(qty, least)\n", "", "test_buy.BoughtTest.test_example_c_cases_and_a_least_order"),
    ("the header names no store", BY, '{"material_request_type": kind,', '{"set_warehouse": store, "material_request_type": kind,', BR + "test_the_header_names_no_store_and_the_title_the_day"),
    ("a day that has passed is today", BY, "max(rng.day(v) or today, today)", "rng.day(v) or today", BR + "test_a_day_that_has_passed_is_today"),
    ("five hundred lines a request", BY, "        if len(lots[-1]) == LINES:\n            lots.append([])\n", "", BR + "test_five_hundred_lines_a_request_and_one_for_each_warehouse_it_is_moved_from"),
    ("a draft made by a pass that was cut off is found", OR, 'if (was := made.get((p["first_kind"], p["item"]))):', "if (was := None):", OD + "test_a_pass_cut_off_after_a_draft_makes_no_second_one"),
    ("one refused is tried again the next day", OR, '**({"to_draft": 1} if undrafted else {})', "**{}", OD + "test_a_request_the_site_refuses_says_why_and_is_tried_again_the_next_day"),
    ("a style of several colors is ordered color by color", BY, 'if sized and not x.get("color") and len(items.colors(item)) > 1', "if False", OD + "test_what_is_wrong_with_a_first_order_is_said_before_the_send"),
    ("no split, no send", BY, "if c and (c.wrong or not sum(c.share))", "if c and c.wrong", OD + "test_a_similar_item_that_sold_nothing_gives_no_split_and_the_line_says_what_to_do"),
    ("a missing supplier is said", BY, "        return out + self._bare(", "        return out or self._bare(", OD + "test_an_item_with_no_usual_supplier_is_named_before_the_approval"),
    # a first order and a level never order the same goods
    ("a level waits for its goods", S, '["status", "=", rng.ON], [t, "waits", "=", 0], ', '["status", "=", rng.ON], ', OL + "test_nothing_starts_the_level_but_the_goods"),
    ("their arrival starts it", OR, 'now.update(waits=0, day=today.isoformat())', "pass", OL + "test_nothing_starts_the_level_but_the_goods"),
    ("a store that orders it already gets none", BY, '                if p["already"]:\n', "                if False:\n", OL + "test_a_store_that_orders_it_already_gets_no_first_order"),
    ("a store's own line has its own quantity", BY, 'if plan.now.decides(line, p["store"], p["color"]):', "if True:", OL + "test_a_store_with_a_line_of_its_own_takes_its_own_quantity_alone"),
    ("a store of two clusters gets it once", BY, "                self.open[(z, store)] = (HERE, bool(p[\"waits\"]))", "                pass", OL + "test_a_store_of_two_clusters_gets_it_once"),
    ("no second first order while one is coming", BY, "                if (z, store) in self.open:\n", "                if False:\n", OL + "test_a_second_change_drafts_no_second_first_order"),
    ("nor of two approved side by side", OR, 'elif joins and (p["item"], store) in taken:', "elif False:", OL + "test_of_two_sent_side_by_side_the_second_approved_drafts_none"),
    ("a lost first order is said", BY, "(num(p.get(\"waits\")) or p.get(\"result\") in", "(p.get(\"result\") in", OL + "test_a_deleted_draft_starts_nothing_until_a_person_says_so"),
    ("the press leaves what is coming", OR, "waits, mine = found, [p for p in found if buy.may_start(p, site.today)]", "waits = mine = found", OL + "test_a_press_leaves_the_levels_whose_goods_are_coming"),
    ("a week with nothing arrived may be handed over", BY, "need and need <= today - datetime.timedelta(days=7))\n\n\ndef", "False)\n\n\ndef", OL + "test_sent_a_week_ago_with_nothing_arrived_may_be_handed_over"),
    ("no level where none was asked for", R, "            if not wants_level(line):\n                for p", "            if False:\n                for p", OL + "test_no_level_where_none_was_asked_for"),
    ("a first quantity at its level is said", BY, 'p["first_qty"] <= p["level"]', 'p["first_qty"] < p["level"]', OL + "test_a_first_quantity_at_its_level_is_said_before_the_approval"),
    ("a change is not carried out while an order is coming", S, "not trouble and not waits and not coming)", "not trouble and not waits)", OL + "test_a_one_off_buy_is_carried_out_once_it_has_arrived"),
    ("an amended request is followed", OR, "        rows += read(set(amended.values()))\n", "        amended = {}\n", OL + "test_a_request_canceled_and_amended_is_followed_under_its_new_number"),
    ("nothing to start for an item taken out since", OR, "            self.no_longer_ranged(door, site, names)\n", "", OL + "test_an_item_taken_out_while_its_level_waits_for_goods_that_will_not_come"),
    ("a closed order is not still coming", BY, 'o["status"] not in ("Closed", "Cancelled", "Completed")', "True", BB + "test_an_order_closed_leaves_the_request_as_it_was_so_the_order_is_read"),
    ("goods on the road have not arrived", BY, 'if got.get("transfer_status") == "In Transit" else ordered', "if False else ordered", OM + "test_goods_moved_in_one_step_and_through_another_warehouse"),
    ("a level leaves the start to a first order under way", S, 'if not p.get("request") and (p["item"], p["store"]) in coming else ""', 'if False else ""', OL + "test_a_first_day_moved_later_leaves_the_level_to_the_first_order_of_the_change_before"),
    ("goods that came start it whatever a later change says", S, 'late = first and not p.get("request") and first', "late = first and first", OL + "test_a_first_order_of_a_later_change_leaves_the_level_to_the_first_one"),
    ("a one-off buy keeps no level back", BY, "if starts and not p[\"result\"]:", "if not p[\"result\"]:", OL + "test_a_one_off_buy_on_its_way_leaves_a_later_change_its_own_level"),
    ("levels left to a canceled change start on their day", OR, "        self.start_without(door, change, {", "        str({", OL + "test_a_corrected_change_whose_first_one_is_canceled_starts_its_levels"),
    ("what left the range is not drafted", OR, 'if joins and not book.first_day(store, p["ranged_item"], today, p.get("color") or ""):', "if False:", OL + "test_an_item_out_of_the_range_is_not_drafted_and_a_draft_of_one_is_named"),
    ("a draft of what left the range is named", BY, "elif still and joins and not came and not ranged(p):", "elif False:", OL + "test_an_item_out_of_the_range_is_not_drafted_and_a_draft_of_one_is_named"),
    ("a one-off buy that is lost is named", BY, "in (rng.NEVER, rng.FIRST_ONLY, rng.NO_LEVEL)", "in ()", OL + "test_a_one_off_buy_that_will_not_come_is_named"),
    ("approved late: a week from today", OR, "max(d, today).isoformat() for k in", "d.isoformat() for k in", OD + "test_a_change_approved_weeks_late_says_so_and_waits_a_week_from_today"),
    ("a refused send leaves its curve on the line", OR, '            door.update_many(rng.LINE, [{"name": x["name"], "size_curve": x["curve"]} for x in asked if x.get("curve")])', "            pass", OD + "test_shares_typed_after_a_refused_send_stand_the_next_day_with_no_dates_typed"),
    ("a quantity with no first order is said", S, "body, look = [], buy.not_asked(lines, items)", "body, look = [], []", OD + "test_a_quantity_with_no_first_order_asked_for_is_said"),
    ("goods moved before the approval are not these", H, '["is_cancelled", "=", 0], ["posting_date", ">=", since.isoformat()]]', '["is_cancelled", "=", 0]]', OM + "test_goods_moved_in_one_step_and_through_another_warehouse"),
    ("what came after the dates is not known then", H, ', ["posting_date", "<=", last.isoformat()]]', "]", OC + "test_it_is_made_once_and_a_share_typed_on_it_stands_at_the_next_send"),
    ("a curve read from another item starts anew", OR, "== (source, rng.fold(color), where[", "!= (0, rng.fold(color), where[", OC + "test_a_similar_item_changed_with_shares_typed_starts_anew"),
    ("a style in colors alone has no sizes to split", OR, 'if any(items.size_of(z) for z in items.opened(x["item"], x.get("color") or ""))]', 'if items.is_style(x["item"])]', OD + "test_a_style_made_in_colors_alone_takes_a_first_order"),
    ("a category typed on a curve wins", OR, "        whole = doc.get(\"item_group\")", "        whole = not doc.get(\"item\") and doc.get(\"item_group\")", OC + "test_a_lines_own_curve_read_from_the_whole_category_stands_at_the_next_send"),
    ("and is not read over at the next send", OR, "stands = doc.get(\"item_group\") or", "stands =", OC + "test_a_lines_own_curve_read_from_the_whole_category_stands_at_the_next_send"),
    ("goods on the road hold the level back", OR, " and not buy.on_road(now):", ":", OM + "test_a_level_waits_while_some_of_its_goods_are_on_the_road"),
    ("a request part of which came is not silent", BY, "        some |= {p[\"request\"]} if num(p.get(\"arrived\")) else set()\n", "", OL + "test_a_request_of_which_one_size_came_is_not_called_silent"),
    ("the press looks at the requests as they are now", OR, "        if found and not any(buy.may_start(p, site.today) for p in found):", "        if False:", OL + "test_the_press_finds_a_draft_deleted_the_same_day"),
    ("a warehouse that sends nothing is said", BY, "        if direct and line.get(\"filled_from\"):", "        if False:", OD + "test_a_warehouse_named_for_stores_that_buy_direct_is_said"),
    ("Draft the order names what waits", S, "        if first := sum(bool(rng.num(ln.get(\"waits\"))) for ln in lines):", "        if first := 0:", OL + "test_draft_the_order_says_what_waits_for_a_first_order"),
    # the warehouse's buy
    ("what it sends on is a request of its own", OR, 'if r["name"] not in others}', "}", OM + "test_a_store_that_fills_others_gets_two_requests"),
    ("it buys nothing for stores another change fills", OR, "elif (less := undrafted.get(p[\"item\"], 0.0)):", "elif (less := 0.0):", OM + "test_of_two_side_by_side_the_warehouse_buys_once"),
    ("a buy that was deleted is named", BY, "in (rng.NEVER, rng.FIRST_ONLY, rng.NO_LEVEL)", "in (rng.NEVER, rng.NO_LEVEL)", OM + "test_a_warehouses_buy_that_was_deleted_and_a_transfer_sent_short_are_named"),
    ("what it has is taken off", BY, "free = min(units, max(0.0, there + coming - taken))", "free = 0.0", OM + "test_a_warehouse_with_enough_buys_nothing"),
    ("what it promised is not free", BY, "there + coming - taken", "there + coming", OM + "test_what_the_warehouse_has_and_has_coming_is_taken_off_and_what_it_promised_is_not"),
    ("a purchase nobody submitted yet is on its way", BY, 'num(h.get("on_order")) + num(self.asked.get((z, wh)))', 'num(h.get("on_order"))', OM + "test_what_the_warehouse_has_and_has_coming_is_taken_off_and_what_it_promised_is_not"),
    ("no 1.0 warning where the buy is drafted", R, "self._from_warehouse(line, [p for p in start if not p[\"first_qty\"]])", "self._from_warehouse(line, start)", OM + "test_example_c_each_store_a_transfer_and_the_warehouse_one_purchase_in_whole_cases"),
    # canceled
    ("a canceled change's drafts go", OR, "        for k in sorted(gone):\n            door.delete(MR, k)\n", "", OX + "test_a_change_canceled_the_day_before_takes_its_drafts_with_it_and_names_what_was_submitted"),
    ("a draft a buyer added to is left", OR, "if state == 0 and items <= ours}", "if state == 0}", OX + "test_a_change_canceled_the_day_before_takes_its_drafts_with_it_and_names_what_was_submitted"),
    ("goods in a store: no cancel", OR, '**({"begun": 1} if arrived else {})', "**{}", OX + "test_once_goods_have_arrived_it_cannot_be_canceled"),
    # one color
    ("a color's line wins over its style's", R, "(self.line(item, cluster, store, color) if color else None) or self.line(item, cluster, store)", "self.line(item, cluster, store) or self.line(item, cluster, store, color)", OK + "test_one_color_taken_out_leaves_the_others_and_the_sizes_made_later"),
    ("a style's line leaves such a color alone", R, "if not (add and self._apart(line, c))}", "}", OK + "test_in_one_place_a_colors_line_wins_over_its_styles"),
    ("a style taken out takes its colors' lines", R, 'if line["does"] == OUT and not k else []', "if False else []", OK + "test_a_style_taken_out_whole_takes_its_colors_with_it_and_a_cancel_gives_them_back"),
    ("one color taken out stops no style", R, "                if whole and stops:  ", "                if stops:  ", OK + "test_one_color_taken_out_leaves_the_others_and_the_sizes_made_later"),
    ("the similar color named is the one read", R, "items.opened(similar, color)}", "items.opened(similar)}", OC + "test_the_similar_color_alone_is_read_where_the_planner_names_it"),
    ("a style is read before its colors", S, 'key=lambda x: bool(x.get("color")))', "key=lambda x: 0)", OK + "test_a_style_taken_out_with_one_color_kept_reads_the_same_in_either_order"),
    ("colors that stay out are named", R, "        if gone and whole_line(line):\n", "        if False:\n", OK + "test_colors_that_went_out_with_their_style_are_named_when_it_comes_back"),
    ("one store shows the colors it has", GR, 'and (not store or self.book.orders(store, item, self.today, x["color"]))', "", OK + "test_one_store_shows_a_color_only_where_that_store_has_it"),
    ("the page writes over no color's line", PG, 'at = lambda x: (x["item"], rng.fold(x.get("color")),', 'at = lambda x: (x["item"], "",', "test_page.ColorTest.test_a_press_on_the_style_leaves_the_colors_line_in_the_change_as_it_is"),
    # the page: whose it is
    ("a context is the site's own", PG, "    if not hmac.compare_digest(hmac.new(secret.encode(), raw, hashlib.sha256).digest(), got):\n", "    if False:\n", PO + "test_the_sites_context_opens_it_and_a_forged_or_an_old_one_does_not"),
    ("a session is the service's own", PG, "if not any(hmac.compare_digest(_sign(s.decode(), token.split(\".\")[0]), token.split(\".\")[1]) for s in secrets)", "if not secrets", PO + "test_a_session_runs_out_and_cannot_be_made_up"),
    ("a session runs out", PG, " or self.now() > claims[\"x\"]:", ":", PO + "test_a_session_runs_out_and_cannot_be_made_up"),
    ("who reads cannot change", PG, "if verb in WRITES and page != \"plan\":", "if False:", PO + "test_who_reads_cannot_change"),
    ("a person kept to some stores sees those alone", PG, "and (self.only is None or s in self.only))", ")", PF + "test_a_person_kept_to_two_stores"),
    ("and plans no cluster that is not all theirs", PG, "if ss and (self.only is None or ss <= self.only))", "if ss)", PF + "test_a_person_kept_to_two_stores"),
    ("a group of stores is a limit too", PG, "if s in names or under(w, trees)}", "if s in names}", PF + "test_a_region_of_stores_is_a_limit_too"),
    ("a permission on another record type is none here", PG, "if not r.get(\"applicable_for\") or", "if True or", PF + "test_a_permission_on_another_record_type_is_none_here"),
    # the page: what it shows and what it writes
    ("a week is in the stores that sold it", GR, "a[2] = _short(a[2] / a[1], 1) if a[1] else 0", "a[2] = _short(a[2] / len(stores), 1)", PR + "test_a_clusters_figures_are_the_reports"),
    ("a store's own line is not outside the range", GR, " and s not in own.get(item, ())", "", PR + "test_a_stores_own_line_is_named_and_not_counted_as_outside"),
    ("a size made after the plan is named", PG, "if then and all(then) and (new := [", "if False and (new := [", PR + "test_a_size_made_after_the_plan_is_shown_until_it_has_a_level"),
    ("a cell changed meanwhile is not written over", PG, "put = [x for x, n in zip(put, now) if grid.same(x.get(\"seen\"), n)]", "pass", PC + "test_two_merchandisers_on_one_cluster_at_once"),
    ("a change waits at any step of the retailer's", GR, "int(c[\"workflow_state\"] != rng.DRAFT)", "int(c[\"workflow_state\"] == rng.WAITING)", PC + "test_what_waits_for_its_approver_is_on_the_page_at_any_step_of_the_retailers"),
    ("a second press changes the first one's line", PG, "            if was:\n                old.append", "            if False:\n                old.append", PC + "test_a_press_is_a_line_and_a_second_press_changes_it"),
    ("a region that hides its stores opens none", PG, "if not rng.num(r.get(\"hide_descendants\"))}", "}", PF + "test_a_region_that_hides_its_stores_opens_none_of_them"),
    ("a parent company stands for those under it", PG, "if under(c, trees)}", "if False}", PF + "test_a_parent_company_stands_for_the_companies_under_it"),
    ("a change about other stores is not theirs", PG, "        if self.only is not None and not self.theirs(", "        if False and not self.theirs(", PF + "test_a_change_about_other_stores_is_not_theirs_to_read_change_or_send"),
    ("nor offered to them", PG, "and (items is not None or self.theirs(by.get(n, [])))}", "}", PF + "test_a_change_about_other_stores_is_not_theirs_to_read_change_or_send"),
    ("only a line of the change is taken off", PG, "            if r[\"range_change\"] == change:\n", "            if True:\n", PC + "test_only_a_line_of_the_change_is_taken_off"),
    ("the days a change is compared with are its own", PG, "if not (first and last) and not body.get(\"picked\"):", "if False:", PC + "test_the_days_a_change_is_compared_with_stay_its_own"),
    ("a large change is left to the pass", S, " and size <= SMALL) and", ") and", PC + "test_a_large_change_is_worked_out_by_the_pass"),
    ("a corrected sheet corrects the change", GR, "                if line:\n                    drop.append(line)\n", "", PP + "test_a_corrected_sheet_corrects_the_change"),
    ("one line for an item on two rows", PG, "put = list({at(x): x for x in put}.values())", "pass", PP + "test_an_item_on_two_rows_is_one_line_and_the_later_row_stands"),
    ("a lost answer makes no second draft", PG, "body = {**body, \"change\": lost[0][\"name\"]} if lost else body", "pass", PS + "test_an_answer_that_was_lost_makes_no_second_draft"),
    ("a line changed in Desk has its own sales read", S, '.get("noted") == rng.key_of(x["item"], x.get("cluster"), x.get("store")) for x in lines)', '.get("noted") for x in lines)', PS + "test_a_line_changed_in_desk_has_its_own_sales_read"),
    ("a size made after a store's own line is named there", PG, "(got := fresh.get((i, store), {})).get(\"fresh\", []), cells", "[(got := {})][:0], cells", "test_page.StoreTest.test_a_size_made_after_the_stores_own_line_is_named_there"),
    ("a new color starts like its own style's best", R, "if same and (same != item or any(figure(", "if same or (same != item or any(figure(", PR + "test_a_color_made_after_the_plan_starts_like_its_own_styles_best"),
    ("page: an item needs a similar one where it never sold", PJ, "&& quietAt(row, k) && !likeOf(row)) out.nolevel", "&& quiet(row) && !likeOf(row)) out.nolevel", J + "test_an_item_that_sells_elsewhere_still_needs_a_similar_one_where_it_never_sold"),
    ("page: nothing is said of sales not read", PJ, "if (S.grid.unread && !c[1]) return [", "if (false) return [", J + "test_nothing_is_said_of_sales_that_were_not_read"),
    ("page: one save after the other", PJ, "if (S.saves.length === 1) saveNext(); }", "saveOne(lines, drop, done); }", J + "test_two_quick_presses_are_one_change"),
    ("page: a season keeps its end", PJ, "if (o.can.last && !b[3]) {", "if (false) {", J + "test_a_first_day_changed_keeps_its_seasons_end"),
    ("page: nothing can order it, nothing suggests it", PJ, "if (r[9] && figs(", "if (figs(", J + "test_the_first_plan_leaves_out_what_nothing_can_order"),
    ("a store is read once a day", PG, "if (have.get(s) or {}).get(\"read_at\", \"\") < since]", "]", PR + "test_a_store_is_read_once_a_day_and_again_when_asked"),
    ("the first plan reads no sales again", S, "report = {} if noted else site.sold(", "report = site.sold(", PS + "test_the_first_plan_is_made_from_what_sold_and_reads_no_sales_again"),
    ("a date that can be read two ways is not guessed", GR, "        if one <= 12 and two <= 12 and one != two:\n", "        if False:\n", PP + "test_what_cannot_be_read_is_named_and_never_guessed"),
    ("a large answer is zipped", S, "    if len(body) < 4096 or", "    if True or", PR + "test_an_answer_of_thousands_of_items_is_zipped"),
    ("page: a cell is sent as it was shown", PJ, "does: b[1], seen: o.seen }", "does: b[1], seen: null }", J + "test_a_press_sends_what_the_page_showed"),
    ("page: what waits for its approver cannot be changed", PJ, "free = S.plans && !w,", "free = S.plans,", J + "test_the_box_names_what_can_be_done_and_chooses_nothing"),
    ("page: half the stores", PJ, "[SELLERS] * 2 >= c[1]", "[SELLERS] > 0", J + "test_the_first_plan_takes_what_half_the_stores_sold"),
    ("page: many rows leave out what is so already", PJ, "if (sent(c) || add && !row[9]) return;", "if (false) return;", J + "test_many_rows_leave_out_what_is_so_already_or_waits"),
    # the manifest
    ("nobody but the app is offered its step", MF, '"condition": "by_the_app"', '"condition": "doc.change_title"', M + "test_the_approval_is_the_retailers_to_change_and_two_steps_are_kept"),
    ("a sent change's lines are locked", MF, '"value": "PP RNG Draft"', '"value": "PP RNG Approved"', M + "test_a_sent_changes_lines_are_locked_and_a_line_names_where"),
    ("a notice goes to its store's address", MF, '"condition": "doc.status == \\"Approved\\" and doc.part == 1 and doc.store_email"', '"condition": "doc.status == \\"Approved\\" and doc.store_email"', M + "test_a_store_is_told_at_its_own_address_never_through_a_role"),
    ("the menu's heading has the app's name", MF, '    "PP RNG": "Assortment planning",\n', "", M + "test_no_code_name_is_read_by_a_person"),
    # the view Buy
    ("the view asks for nothing to be written", OR, "elif page is None and any(", "elif any(", VS + "test_nothing_is_written_by_looking"),
    ("the view makes no size curve", OR, "                if page is not None:\n                    x[\"curve\"]", "                if False:\n                    x[\"curve\"]", VS + "test_nothing_is_written_by_looking"),
    ("a store's place in the dealing is its week of the category", BV, 'site.weeks[r["store"]], site.mostly[r["store"]] = grid.about_store(got, under)', 'site.weeks[r["store"]], site.mostly[r["store"]] = 0, grid.about_store(got, under)[1]', VS + "test_what_the_view_shows_is_what_the_send_writes"),
    ("an item's lines are worked out together", BV, '[x for x in every if x["item"] in wanted], self.whole', '[x for x in every if x["item"] in wanted][:1], self.whole', VS + "test_two_lines_of_one_item_share_a_warehouses_stock"),
    ("a line changed since is not written over", BV, 'clash = sorted(k for k, x in have.items() if rng.text(put[k].get("seen")) != x["modified"])', "clash = []", VS + "test_a_line_somebody_changed_meanwhile_is_given_back_and_not_written"),
    ("a line no send would take says why", BV, 'wrong = dict(w.split(": ", 1) for w in rng.problems(lines, items, site.clusters, site.stores, site.today))', "wrong = {}", VS + "test_a_line_that_cannot_be_worked_out_says_why_and_the_others_stand"),
    ("a reader's page writes nothing", PG, 'WRITES = ("lines", "paste", "start", "send", "first", "share", "colors", "own")', 'WRITES = ("lines", "paste", "start", "send")', VS + "test_a_reader_may_look_and_not_write"),
    ("a store not read by size counts as not read", BV, "            if not got:                                      # read before its figures were kept by size\n                continue\n", "            got = got or {\"groups\": {}, \"sizes\": {}}\n", VR + "test_a_store_not_read_by_size_yet_is_said"),
    ("the figures by size are the report's", GR, '"sold", "a_day", "in_stock", "ran_out"', '"sold", "in_stock", "a_day", "ran_out_"', VR + "test_the_figures_by_size_say_what_the_report_said"),
    # a line's shares, typed on the page
    ("a copy of a picked curve stands at the send", OR, 'stands = doc.get("item_group") or doc.get("copied_from")', 'stands = doc.get("item_group")', VH + "test_a_copy_keeps_the_sales_of_the_curve_it_came_from"),
    ("a share typed on a picked curve leaves that one alone", BV, 'picked = x.get("size_curve") and x["size_curve"] != (own or {}).get("name")', "picked = False", VH + "test_another_curve_is_picked_and_a_share_changed_on_it_makes_a_copy"),
    ("back to its own sales forgets what was typed", BV, '"item_group": None, "copied_from": "", "sizes": []})\n            door.update(rng.LINE', '"item_group": None, "copied_from": ""})\n            door.update(rng.LINE', VH + "test_back_to_its_own_sales"),
    ("a size the item is not made in is told apart", BV, 'if (k := rng.fold(r["size"])) in by else 0, int(k in words)]', 'if (k := rng.fold(r["size"])) in by else 0, 1]', VH + "test_what_is_known_of_each_size_is_beside_it"),
    ("a share for a size the curve lacks is kept", BV, 'rows.append(mine := {"size": size, "sold": 0})', 'mine = {"size": size, "sold": 0}', VH + "test_a_share_for_a_size_the_similar_item_never_had"),
    ("a whole category keeps the shares typed", BV, 'stores, {rng.fold(r["size"]): r.get("yours") for r in (own or {}).get("sizes") or []}), len(stores))\n        where', "stores, {}), len(stores))\n        where", VR + "test_a_cluster_of_many_stores_and_its_whole_category"),
    ("no split is shown that the send would not make", BV, "if not lines or top and top not in seen.under(seen.group(body)):", "if not lines:", VR + "test_a_change_of_more_than_the_group_on_the_screen_shows_no_split"),
    # packs, and one store's sizes
    ("every store gets the same pack", BY, "dealt = [[q * k for k in pack]] * len(order)", "dealt = deal([curve.of(w) for w in words], [q * sum(pack)] * len(order))", VP + "test_a_pack_from_the_shares"),
    ("a pack is counted in units", BY, "            q, more = q * sum(pack), more * sum(pack)\n", "", VP + "test_a_pack_from_the_shares"),
    ("the pack a person typed wins", BY, "    if sizes:\n        return [sizes.get", "    if False:\n        return [sizes.get", VP + "test_the_suppliers_own_pack"),
    ("a pack for the warehouse is a pack", BY, "[[more * k for k in pack]]", "[[more] * len(pack)]", VP + "test_a_pack_for_the_warehouse_is_a_pack_too"),
    ("a size the item is not made in is said", BY, "strange = [w for w in sizes if w not in made]", "strange = []", VP + "test_what_is_wrong_with_a_pack_is_said"),
    ("a store gets whole packs", BY, "if packs and (q != int(q) or more != int(more))", "if False", VP + "test_what_is_wrong_with_a_pack_is_said"),
    ("a size no longer sold is no part of a pack", BY, 'kept = [z for z in items.opened(item, x.get("color") or "") if items.kept(z, today)]', 'kept = items.opened(item, x.get("color") or "")', VP + "test_a_size_no_longer_sold_is_no_part_of_a_pack"),
    ("a warehouse's buy that breaks a pack is said", BY, "        if pack and a[\"buy\"] and len(", "        if False and len(", VP + "test_what_a_warehouse_has_can_break_its_packs_and_that_is_said"),
    ("a size written twice is said", BY, "        if rng.fold(m[1]) in out:", "        if False:", VP + "test_what_is_wrong_with_a_pack_is_said"),
    ("sizes typed for a store are its quantity", BY, "dealt = [fixed] * len(order) + (", "dealt = deal([Fraction(k) for k in fixed[::-1]], [q] * len(order)) + (", VO + "test_a_stores_sizes_typed_become_its_own_line"),
    ("one store's line is made once", BV, "        if mine:\n            door.update(rng.LINE, mine", "        if False:\n            door.update(rng.LINE, mine", VO + "test_typed_again_it_is_the_same_line_and_nothing_for_a_store_is_no_first_order"),
    ("only a store of one's own", BV, "if not x or store not in seen.selling:", "if not x:", VO + "test_a_person_kept_to_other_stores_may_not"),
    ("the line for the style goes when its colors have theirs", BV, '        door.delete(rng.LINE, x["name"])\n', "", VC + "test_a_style_becomes_a_line_for_each_color_ticked"),
    ("a color's line is no line of the style", PG, 'at = lambda x: (x["item"], rng.fold(x.get("color")),', 'at = lambda x: (x["item"], "",', VC + "test_the_grid_does_not_make_a_color_of_it_a_line_of_the_style"),
    ("a color's new sizes are not another color's", PG, "bare = [z for z in new if its(z) and", "bare = [z for z in new if", VC + "test_a_new_size_of_a_color_with_a_line_of_its_own_is_named_and_started"),
    # a store follows its cluster again
    ("the store's own line goes", S, "                door.delete(rng.RANGE, name)\n", "                pass\n", VF + "test_a_store_that_kept_an_item_out_takes_it_again"),
    ("what its cluster has joins", R, "            if rule:\n                sub =", "            if False:\n                sub =", VF + "test_a_store_that_kept_an_item_out_takes_it_again"),
    ("what its cluster does not have stops", R, '                sub = {**line, "does": OUT, "stop_on": self.today}', '                sub = {**line, "does": OUT, "stop_on": None}', VF + "test_a_store_that_alone_had_it_stops"),
    ("its cluster's season ends for the store too", R, '"stop_on": day(rule.get("stop_on")), "last_day": day(rule.get("to_date"))}\n', '"stop_on": None, "last_day": None}\n', VF + "test_a_season_its_cluster_has_ends_for_the_store_too"),
    ("it starts like the item its cluster starts it like", S, 'if x.get("similar_item") and not x.get("store")}', "if False}", VF + "test_it_starts_like_the_item_its_cluster_starts_it_like"),
    ("what its cluster has changed meanwhile is drafted once more", S, "then[x[\"name\"]] != now[x[\"name\"]]", "False", VF + "test_what_its_cluster_has_changed_while_it_waited"),
    ("its own change is no change meanwhile", S, """            once_more = self.followed_since(door, site, lines, then.get("follows") or {})      # before this change's own lines are in the range\n            self.write_range(door, site, r["name"], lines)\n""", """            self.write_range(door, site, r["name"], lines)\n            once_more = self.followed_since(door, site, lines, then.get("follows") or {})\n""", VF + "test_nothing_is_said_where_the_change_itself_changes_the_cluster"),
    ("canceled, the store's own line comes back", S, "door.insert_many([{\"doctype\": rng.RANGE, **x} for k, x in own.items() if k not in there])", "None", VF + "test_canceled_before_it_began_the_line_comes_back"),
    ("only a store follows", PG, 'x.get("does") == rng.FOLLOW and x.get("store") else', 'x.get("does") == rng.FOLLOW else', VF + "test_from_the_page"),
    # the page
    ("what she typed is not written over by an older answer", BU, "if (r && l.modified < r.modified) continue;", "", J + "test_figures_asked_before_a_save_never_come_over_it"),
    ("units become whole packs", BU, "count = Math.ceil(units / size - 1e-9);", "count = Math.floor(units / size);", J + "test_units_become_whole_packs_and_it_says_so"),
    ("a pack is counted again at each of its boxes", BU, "count = Math.ceil(units / size - 1e-9); set", "count = Math.ceil(units / size - 1e-9); B.packing = units ? 0 : 0; set", J + "test_a_pack_typed_box_by_box_is_counted_again_at_each"),
    ("packs unticked are units again", BU, "Math.round(f.a_store || r.a_store_gets)", "Math.round(r.a_store_gets)", J + "test_packs_unticked_give_the_units_back"),
    ("nothing is saved before the pack is known", BU, "if (i.checked) { B.packing = r.a_store_gets; dialog(); }", "if (i.checked) { B.packing = r.a_store_gets; save(r, { in_packs: 1 }); }", J + "test_units_become_whole_packs_and_it_says_so"),
    ("why a save was refused stays on the screen", BU, "P.load(false, function () { note(words, null, true); });", "note(words, null, true); P.load();", J + "test_a_save_that_is_refused_says_why_and_it_stays"),
    ("a new style with no sales has its sizes to type", BV, "if full and (f or curve):", "if full and f:", VH + "test_a_new_style_nothing_is_known_of_has_its_shares_typed"),
    ("a sent change takes nothing more", BV, 'if doc.get("workflow_state") != rng.DRAFT or num(doc.get("asked")):', "if False:", VH + "test_a_change_that_was_sent_takes_nothing_more"),
    ("curves of other people's stores are not offered", BV, '(r["cluster"] in seen.clusters if r.get("cluster") else', '(True if r.get("cluster") else', VH + "test_the_curves_of_other_peoples_stores_are_not_offered"),
    ("what is ordered there already is not counted again", BU, "return [a[0] + f.sent,", "return [a[0] + f.units,", J + "test_what_is_ordered_there_already_is_not_counted_again"),
    ("send waits for what was typed", PJ, "buyView.settled(sendNow);", "sendNow();", J + "test_send_waits_for_what_was_typed_just_now"),
    ("a store's own line can be given a first order", BU, "return x.first || x.store;", "return x.first;", J + "test_an_item_added_for_one_store_only_gets_its_first_order_there"),
    ("a store's broken pack is said", BY, "] * bool(broken), \"none\"", "] * 0, \"none\"", VP + "test_a_store_whose_pack_is_broken_is_said"),
    # a total shared
    ("a store raised to the least", SR, "math.ceil(exact(least) / unit) if top is None", "0 if top is None", SU + "test_a_store_that_sold_none_gets_the_least_alone"),
    ("a store held to the most", SR, "([most] if exact(most) > 0 else [])", "[]", SU + "test_every_store_at_its_most_leaves_the_rest"),
    ("the stores in between get one multiple, found again when others are held", SR, "got = ends(at + (pool - sum(ends(at).values())) / pace) if pace else ends(at)", "got = ends(Fraction(pool) / sum(weight.values()))", SU + "test_a_first_order_with_a_least_and_a_most"),
    ("the largest parts first", SR, "key=lambda s: (units[s] - gets[s], -weight[s], s))", "key=lambda s: s)", SU + "test_by_weight_alone"),
    ("a tie goes to the larger store", SR, "key=lambda s: (units[s] - gets[s], -weight[s], s))", "key=lambda s: (units[s] - gets[s], s))", SU + "test_a_tie_goes_to_the_larger_store_then_to_its_name"),
    ("what a store has already counts", SR, "math.ceil(exact(has.get(s)) / unit)", "0", SU + "test_a_part_held_back_goes_out_by_what_each_store_has"),
    ("a part case a store has is a case", SR, "max(0, math.ceil(exact(has.get(s)) / unit))", "max(0, math.floor(exact(has.get(s)) / unit))", SU + "test_a_pallet_in_cases"),
    ("a store's own maximum", SR, "([tops[s]] if s in tops else [])", "[]", SU + "test_a_stores_own_maximum_is_its_ceiling_and_one_over_it_keeps_what_it_has"),
    ("a least that cannot be met sends nothing", SR, "if (short := sum(low.values()) - pool) > 0:", "if (short := sum(low.values()) - pool) > 10**9:", SU + "test_a_least_that_cannot_be_met_sends_nothing_and_says_how_short_it_is"),
    ("no sales anywhere: all the same", SR, "    if even:\n", "    if False:\n", SU + "test_no_store_sold_any_all_count_the_same"),
    ("a line that cannot be shared out holds the send", S, "        if first_ and first_.wrong:  ", "        if False:  ", SB + "test_a_least_that_cannot_be_met_holds_the_send"),
    ("the part held back is bought for the warehouse", BY, 'more += shared["held"] + shared["left"]', 'more += shared["left"]', SB + "test_the_share_the_sizes_and_the_warehouses_buy"),
    ("what no store may take is bought too", BY, 'more += shared["held"] + shared["left"]', 'more += shared["held"]', SB + "test_what_no_store_may_take_is_bought_and_stays_and_the_total_that_avoids_it_is_named"),
    ("a typed figure stands over the rule's", BY, "if not (mine := clean(k, line.get(k))) or k in was and mine == was[k]}", "}", SB + "test_a_figure_typed_over_stands_and_a_rule_changed_later_changes_no_line"),
    ("a rule changed later changes no line", BY, """    if was.get("rule") == rule["name"]:\n        return {}\n""", "", SB + "test_a_figure_typed_over_stands_and_a_rule_changed_later_changes_no_line"),
    ("another rule brings its figures", BY, "or k in was and mine == was[k]}", "}", SB + "test_another_rule_picked_on_the_form_brings_its_figures"),
    ("a rule's figures are saved on the line", S, '**x.get("by_rule", {}), **figs', "**figs", SB + "test_the_share_the_sizes_and_the_warehouses_buy"),
    ("by the similar item's own sales", BY, 'if text(line.get("share_by")) == BY_SIMILAR else self.weeks\n', "if False else self.weeks\n", SH + "test_by_the_similar_items_sales_a_store_that_sold_none_gets_the_least"),
    ("held back with no warehouse is said", BY, 'if held and not kept and not no_home:', "if False:", SH + "test_with_no_warehouse_nothing_can_be_held"),
    ("shared in whole cases where a store buys", BY, "unit = factor if factor > 1 else 1", "unit = 1", SH + "test_what_is_bought_in_cases_is_shared_in_cases"),
    ("in single units where a warehouse sends it", BY, "and any(not self._supply(plan, line, p)[2] for ps in by.values() for p in ps.values()) else 0", "else 0", SH + "test_what_a_warehouse_sends_is_shared_in_single_units"),
    ("less than a case is bought and kept", BY, '"left": got.left + send % unit', '"left": got.left', SH + "test_less_than_a_case_stays_at_the_warehouse_and_is_bought"),
    ("a most smaller than a case is said", BY, 'if full > 0 and most and most < shared["unit"]:', "if False:", SH + "test_a_most_smaller_than_a_case_says_to_raise_it"),
    ("a rule named on the form is filled in before what is typed over it", BV, 'elif was.get("share_rule") and not was.get("rule_filled") and set(x) & set(buy.OF_A_RULE):', "elif False:", SV + "test_a_rule_named_on_the_form_is_filled_in_with_what_is_typed_over_it"),
    ("neither figure stands behind an empty box", BU, 'a_store_gets: 0, share_total: 0 }; }', 'share_total: 0 }; }', J + "test_a_stores_quantity_becomes_the_clusters_total_and_back"),
    ("held back though every store orders it already", BY, " or ({w for p in joins if (w := self._supply(plan, line, p)[1])} if more else set())", "", SB + "test_what_is_held_back_is_bought_though_every_store_orders_the_item_already"),
    ("by the similar color alone", OR, "rng.week_at(like, s, items, report, first, last, color)", "rng.week_at(like, s, items, report, first, last)", SH + "test_by_the_similar_color_alone_where_one_is_named"),
    ("what it is shared by is kept as typed", BV, 'v = v if v in (buy.BY_CATEGORY, buy.BY_SIMILAR) else ""', 'v = ""', SV + "test_what_it_is_shared_by_is_typed_on_the_page"),
    ("the rule's own part held back", BU, "held = rule ? rule[4] : r.held_back;", "held = r.held_back;", J + "test_a_quantity_that_takes_a_rule_with_a_part_held_back_sends_what_it_sent"),
    ("a first plan is counted too", S, "        options = site.options(lines)", "        options = {} if start else site.options(lines)", SO + "test_a_first_plan_is_counted_too"),
    ("a way with no number is saved", BU, "    if (!now(r)) { save(r, { first_order: v }); return; }", "    if (!now(r)) { return; }", J + "test_a_way_with_no_number_yet_is_saved_and_the_part_held_back_survives_the_round_trip"),
    ("what is held back survives the round trip", BU, "(held < 100 ? 1 - held / 100 : 1)", "1", J + "test_a_way_with_no_number_yet_is_saved_and_the_part_held_back_survives_the_round_trip"),
    ("the rule picked last replaces nothing", BU, "if (B.rule && !r.share_rule && !r.share_by && !r.least_a_store && !r.most_a_store && !r.held_back)", "if (B.rule)", J + "test_the_rule_picked_last_never_replaces_what_a_line_has"),
    ("a pack is not shared", BY, 'if shared and (packs or text(x.get("by_size")))', "if False", SH + "test_what_cannot_be_shared_is_said_before_any_sale_is_read"),
    ("a total beside no first order is said", BY, '("share_total", "in all", SHARED)) if num(', '("size_curve", "in all", SHARED)) if num(', SH + "test_a_total_that_stands_beside_no_first_order_is_said"),
    ("another rule on the page replaces the last one's figures", BV, "x.update(buy.of_rule({}, self.rule(door, rule)", "x.update({} and buy.of_rule({}, self.rule(door, rule)", SV + "test_another_rule_replaces_the_last_ones_figures_and_none_leaves_them"),
    ("a line that cannot be shared says so on the page", BV, 'wrong.update(w.split(": ", 1) for w in first_.wrong.values()) if first_ else None', "None", SV + "test_a_least_too_high_is_said_on_the_line_and_the_others_stay"),
    ("the options of the change count", H, "            for x in mine.get(c, ()):\n                book.take(x)\n", "", SO + "test_what_the_change_adds_and_takes_out_is_counted_on_the_day_the_last_has_joined"),
    ("counted on the day the last has joined", H, "on = max([self.today, *joins])", "on = self.today", SO + "test_what_the_change_adds_and_takes_out_is_counted_on_the_day_the_last_has_joined"),
    ("each color is an option", R, 'len({(x["item"], fold(x.get("color")))', 'len({(x["item"], "")', SO + "test_a_style_in_one_color_is_one_and_so_is_an_item_with_no_colors"),
    ("a size that is disabled is no value to pick", H, '["variant_of", "is", "set"], ["disabled", "=", 0]], group_by', '["variant_of", "is", "set"]], group_by', SM + "test_the_values_of_an_item_groups_styles_in_the_retailers_own_order"),
    ("the retailer's own order of sizes", H, "        self.ranks(items)\n        place = ", "        place = ", SM + "test_the_values_of_an_item_groups_styles_in_the_retailers_own_order"),
    ("only what is made in the value picked", PJ, "|| !fits(row[0])", "", J + "test_only_the_items_made_in_the_value_picked_are_shown"),
    ("a color's line is of that color", PJ, "return color && v[1] ? v[2].toLowerCase() === color.toLowerCase() :", "return", J + "test_in_the_buy_a_line_for_one_color_is_of_that_color"),
    ("a stores quantity becomes a total", BU, "Math.round(r.a_store_gets * stores / ", "Math.round(r.a_store_gets / ", J + "test_a_stores_quantity_becomes_the_clusters_total_and_back"),
    ("the way alone writes nothing", BU, "    if (!r.first) { B.rows.forEach(paint); return; }\n", "", J + "test_a_total_is_typed_in_the_row_and_the_next_empty_lines_open_on_it"),
    ("one press after the other", BU, "B.saving = (B.saving || Promise.resolve()).then(press);", "press();", J + "test_shares_typed_one_after_the_other_wait_for_each_other"),
    ("clusters are read eight at a time", PJ, "if (a.done >= a.of && left && left.length > 8)", "if (false)", J + "test_more_than_eight_clusters_are_read_eight_at_a_time"),
    ("an emptied box is no first order", BU, "save(r, q ? { first_order: SAME, a_store_gets: q } : none_());", "save(r, { first_order: SAME, a_store_gets: q });", J + "test_emptied_it_has_no_first_order"),
    ("a style in several colors takes no quantity", BU, "if (colors) { put(td,", "if (false) { put(td,", J + "test_a_style_in_several_colors_is_planned_by_color"),
    ("a store with no line of its own has nothing to give up", PJ, "if (row[15] && S.one.member.length) bs.push", "if (S.one.member.length) bs.push", J + "test_a_store_follows_its_cluster_again"),
    # goods sent out to stores
    ("what stores asked for is taken off", DS, " - asked - drafted, 3))", " - drafted, 3))", XS + "test_what_a_warehouse_can_send"),
    ("what is kept for orders is taken off once", DS, 'max(num(here.get("reserved_qty")), num(here.get("reserved_stock")))', 'num(here.get("reserved_qty")) - num(here.get("reserved_stock"))', XS + "test_what_a_warehouse_can_send"),
    ("never more than a receipt brought", DS, 'return min(num(x["available"]), num(x["received"])) if', 'return num(x["available"]) if', XS + "test_a_percentage_is_whole_units_and_never_more_than_a_receipt_brought"),
    ("a percentage is whole units", DS, "float(math.floor(round(can_send(x) * min(", "float((round(can_send(x) * min(", XS + "test_a_percentage_is_whole_units_and_never_more_than_a_receipt_brought"),
    ("what stores have counts in the split", DS, '{s["store"]: num(s["has"]) + num(s["coming"]) for s in rest}', "{}", XS + "test_the_part_held_back_by_size"),
    ("a stores own maximum in the split", DS, '{s["store"]: num(s["most"]) for s in rest if num(s["most"])}', "{}", XS + "test_a_stores_own_maximum_is_its_ceiling"),
    ("whole cases", DS, "unit_of(x))\n    for s in on:", "1)\n    for s in on:", XS + "test_a_pallet_in_whole_cases"),
    ("an unticked store gets none", DS, "s.update(gets=0.0, typed=0)", "pass", XS + "test_an_unticked_store_gets_none"),
    ("a typed figure is not shared over", DS, '        if not num(s["typed"]):\n            s["gets"]', '        if True:\n            s["gets"]', XS + "test_a_typed_figure_stays_and_the_others_share_what_it_leaves"),
    ("a store that sold none gets no more because others are typed", DS, 'sold_none = any(num(s["a_week"]) for s in typed) and not any(weights.values())', "sold_none = False", XS + "test_the_stores_that_sell_it_are_typed_and_the_one_that_does_not_gets_no_more_for_it"),
    ("more than is there is wrong", DS, 'if (over := x["goes_out"] - num(x["available"])) > 1e-6:', "if (over := 0) > 1e-6:", XS + "test_a_typed_figure_stays_and_the_others_share_what_it_leaves"),
    ("no store is typed past its maximum", DS, "if most is not None and q > most:", "if False:", XS + "test_no_store_is_typed_past_the_maximum_it_keeps"),
    ("fewer there are shared again", DS, "if need <= there + 1e-6:", "if True:", XS + "test_fewer_are_there_when_it_is_sent"),
    ("a typed figure that does not fit goes", DS, "    if sum(num(s[\"gets\"]) for s in x[\"stores\"] if num(s[\"typed\"])) > there:", "    if False:", XS + "test_what_a_person_typed_stays_while_it_fits"),
    ("a least that cannot be met holds nothing up at the send", DS, '        x["least"] = 0\n        split(x)', "        pass", XS + "test_so_few_are_left_that_the_least_cannot_be_met"),
    ("sent with a least not met none goes", DS, '    if num(x.get("short")):                                  # sent', "    if False:                                  # sent", XS + "test_sent_under_actions_with_a_least_that_could_not_be_met_none_goes"),
    ("500 lines a transfer", DS, "if len(parts[-1]) == LINES:", "if False:", XT + "test_a_transfer_a_store_in_parts_of_500"),
    ("a transfer says its store twice", DS, "rng.FOR_STORE: store,", "", XT + "test_what_one_draft_says"),
    ("on its way is not in yet", DS, 'if num(e["transit"]) and num(e["came"]) < 100:', "if False:", XT + "test_what_became_of_it"),
    ("a draft three days old", DS, "(today - drafted).days >= DRAFT_DAYS", "False", XT + "test_a_draft_three_days_old_needs_a_look"),
    ("a submitted request is not counted twice at the store", H, 'if not rng.num(r["docstatus"]):                  # a submitted', "if True:                  # a submitted", XW + "test_what_stores_have_asked_for_is_taken_off_and_counted_as_coming"),
    ("open requests are read at the warehouse", H, 'more(taken, r["item"], left)', "pass", XW + "test_what_stores_have_asked_for_is_taken_off_and_counted_as_coming"),
    ("the apps own drafts are off what can be sent", H, 'more(drafted, r["item"], rng.num(r["qty"]) if r["source"] == warehouse else 0.0)', "pass", XW + "test_two_allocations_never_promise_the_same_goods"),
    ("and coming at their stores", H, 'more(coming, (r["item"], r.get("goes_to") or r["store"]), rng.num(r["qty"]))', "pass", XW + "test_two_allocations_never_promise_the_same_goods"),
    ("goods on the road are coming", H, 'rng.num(r["qty"]) - rng.num(r["came"]))', "0.0)", XW + "test_goods_on_their_way_through_another_warehouse_are_coming"),
    ("what a request asked for is on its way to its store", H, 'asked_by.get(r.get("asked")) or "")', '"")', XW + "test_one_a_request_asked_for_is_on_its_way_to_the_requests_store"),
    ("returns are no receipt", H, '["is_return", "=", 0], ["posting_date"', '["posting_date"', XP + "test_the_receipts_of_the_last_thirty_days_the_newest_first"),
    ("what a receipt has left", DV, 'out[r["item"]] = max(0.0, out[r["item"]] - rng.num(r["units"]))', "pass", XP + "test_the_part_held_back_is_what_a_receipt_has_left_the_second_time"),
    ("a store limited person is refused at every call", DV, "        if seen.only is not None:\n            refuse(CHAIN)", "        pass", XP + "test_a_store_limited_person_is_told_whose_job_it_is"),
    ("its calls are its own pages", PG, 'if (verb in OUT) != (page == "deliver"):', "if False:", XP + "test_its_calls_are_its_own_pages"),
    ("500 items at once", DV, "if len(codes) > ITEMS_MAX:", "if False:", XP + "test_too_many_at_once_is_said"),
    ("no goods on the road or rejected are offered", DV, 'if x.get("warehouse_type") != "Transit" and not rng.num(x.get("is_rejected_warehouse"))', "", XP + "test_the_warehouses_offered_are_those_goods_are_kept_at"),
    ("a store where it is stopped is not listed", DV, "if not first or stop and stop <= today:", "if not first:", XW + "test_which_stores_are_listed_and_ticked"),
    ("a store that joins later is not ticked", DV, "not late and home in", "home in", XW + "test_which_stores_are_listed_and_ticked"),
    ("a store another warehouse fills is not ticked", DV, 'not late and home in ("", warehouse)', "not late", XW + "test_a_store_another_warehouse_fills_is_there_to_be_ticked"),
    ("another companys store is not listed", DV, 'and w.get("company") == company and', "and", XW + "test_which_stores_are_listed_and_ticked"),
    ("four weeks for the items own sales", DV, "send.ITEM_DAYS if weights", "send.CATEGORY_DAYS if weights", XW + "test_shared_by_the_items_own_sales"),
    ("what was unticked stays so", DV, 'int(rng.num(old["ticked"])) if old else int(tick)', "int(tick)", XW + "test_worked_out_again_what_a_person_typed_and_unticked_stands"),
    ("what was typed stays so", DV, 'int(rng.num(old["typed"])) if old else 0', "0", XW + "test_worked_out_again_what_a_person_typed_and_unticked_stands"),
    ("no store is read twice", DV, 'left = sorted(stores - set(weights["week"]))', "left = sorted(stores)", XW + "test_the_work_goes_on_where_a_call_left_it"),
    ("what is wrong is said before the step", DV, 'if wrong := [f"{send.called(x)}: {x[\'wrong\']}" for x in items if x.get("wrong")]:', "if wrong := []:", XO + "test_what_cannot_be_sent_is_said_before_anything_moves"),
    ("the stock is read again", DV, 'if not rng.num(doc.get("checked")):', "if False:", XO + "test_fewer_there_than_when_it_was_worked_out"),
    ("one at a time drafts", DV, "if held and now - held < CLAIM_S:", "if False:", XO + "test_the_press_and_the_pass_never_draft_one_twice"),
    ("a draft made already is found", DV, 'made.get((store, lot[0][0]["item"])) or ', "", XO + "test_a_draft_whose_answer_was_lost_is_found_and_not_made_again"),
    ("one refused is tried again", DV, "            if any(send.REFUSED in", "            if False and any(send.REFUSED in", XO + "test_one_the_site_refuses_is_said_and_tried_again_the_next_day"),
    ("amended it goes on", DV, 'while r.get("transfer") in after:', "while False:", XF + "test_canceled_and_amended_it_goes_on_under_its_new_number"),
    ("a deleted draft is not made again", DV, "if (store, n) in done:", "if False:", XO + "test_a_deleted_draft_is_not_made_again_when_another_is_tried_again"),
    ("a cancel leaves what somebody added to", DV, 'gone = {n for n in drafts if entries[n]["items"] <= ours}', "gone = set(drafts)", XF + "test_a_cancel_deletes_the_drafts_and_names_those_submitted"),
    ("an old ones items go", DV, '["creation", "<", before]', '["creation", "<", "2000-01-01"]', XF + "test_an_old_ones_items_go"),
    ("nothing is drafted at a step of the retailers own", DV, 'if doc.get("decided") != send.SENT:', "if False:", XR + "test_a_step_before_it_is_sent_holds_everything_and_one_after_it_loses_nothing"),
    ("what is given and not drafted is promised", H, "if not open_:", "if True:", "test_deliveries.PromisedTest.test_what_a_cut_off_press_has_not_drafted_is_promised_all_the_same"),
    ("one refused is promised", H, "                a[2] = True", "                pass", "test_deliveries.PromisedTest.test_a_refused_transfers_goods_are_not_given_away"),
    ("a store with its draft is not counted twice", H, ' and r["store"] not in open_[r["allocation"]][1]]', "]", "test_deliveries.PromisedTest.test_what_a_cut_off_press_has_not_drafted_is_promised_all_the_same"),
    ("a first order leaves alone what is being sent out", H, "for item, source, q in [*out, *((i, w, q) for i, _s, w, q in self.undrafted(codes, \"\"))]:", "for item, source, q in ():", "test_deliveries.PromisedTest.test_a_first_order_does_not_count_goods_that_are_being_sent_out"),
    ("nor what was refused", H, "*((i, w, q) for i, _s, w, q in self.undrafted(codes, \"\"))", "", "test_deliveries.PromisedTest.test_a_first_order_does_not_count_goods_that_are_being_sent_out"),
    ("a receipt is sent once", DV, 'else min(can.get(x["item"], 0.0), left.get(x["item"], 0.0))', 'else can.get(x["item"], 0.0)', "test_deliveries.PromisedTest.test_two_splits_of_one_receipt_send_it_once"),
    ("what a store has on order is coming", H, 'for f in ("ordered_qty", "indented_qty")', 'for f in ("ordered_qty",)', XW + "test_what_stores_have_asked_for_is_taken_off_and_counted_as_coming"),
    ("deleted drafts give the receipt back", DV, "[a for a, drafted in gone.items() if not drafted]", "gone", "test_deliveries.PromisedTest.test_a_receipt_whose_drafts_were_deleted_can_be_sent_again"),
    ("a receipts other warehouse", H, '[["name", "=", receipt], ["docstatus", "=", 1], [t, "warehouse", "=", warehouse]]', '[["name", "=", receipt], ["docstatus", "=", 1]]', "test_deliveries.PromisedTest.test_only_what_came_to_this_warehouse"),
    ("nothing left is not offered", DV, "return {i: q for i, q in out.items() if q > 0}", "return out", "test_deliveries.PromisedTest.test_a_receipt_sent_out_whole_has_nothing_to_offer"),
    ("the stores are read again too", DS, 's["has"], s["coming"] = has.get(s["store"], (0.0, 0.0))', "pass", XS + "test_a_store_that_asked_for_some_since_gets_what_it_has_room_for"),
    ("a maximum by now", DS, 'if (most := room(s)) is not None and num(s["gets"]) > most:', "if False:", XS + "test_a_store_that_asked_for_some_since_gets_what_it_has_room_for"),
    ("a nought typed stays", DS, 's["typed"] = int(bool(num(s["typed"])) and not num(s["gets"]))', 's["typed"] = 0', XS + "test_a_nought_typed_stays_when_the_other_typed_figures_do_not_fit"),
    ("the least says all that is missing", DS, "if got.short else 0)", "if False else 0)", XS + "test_the_least_says_what_to_add_when_more_is_typed_than_is_set"),
    ("words are saved part by part", DV, 'out, todo = [w for w in rng.text(doc.get("shared_again")).split("\\n") if w],', "out, todo = [],", "test_deliveries.PromisedTest.test_what_was_shared_again_is_said_though_the_call_was_cut_off_between_two_parts"),
    ("the site refuses the second claim", DV, '{"drafting": str(now), "modified": doc["modified"]}', '{"drafting": str(now)}', "test_deliveries.PromisedTest.test_two_that_read_the_same_record_do_not_both_draft"),
    ("a canceled entry is no draft", DV, '[[rng.SENT_FROM, "=", name], ["docstatus", "<", 2]]', '[[rng.SENT_FROM, "=", name]]', "test_deliveries.PromisedTest.test_a_canceled_entry_is_not_taken_for_a_draft"),
    ("a cancel waits for the drafting", DV, 'if int(self.now()) - rng.num(d.get("drafting")) >= CLAIM_S]', "]", "test_deliveries.PromisedTest.test_canceled_while_it_is_drafted_it_waits_for_the_drafting_to_end"),
    ("typed figures become whole cases", DV, 'if put.get("in_cases"):  ', "if False:  ", XW + "test_switched_to_cases_what_was_typed_is_whole_cases"),
    ("a tick keeps what was typed", DV, 'if bool(rng.num(one["ticked"])) != bool(body["ticked"]):', "if True:", XW + "test_a_tick_on_all_sizes_keeps_what_was_typed_on_those_ticked_already"),
    ("each page says its own name", PG, 'LATE.get((claims or {}).get("p"), LATE_PLAN)', "LATE_PLAN", XW + "test_a_page_left_open_over_night_says_its_own_name"),
    ("a figure not saved is not sent", DJ, "if (S.held) {", "if (false) {", XJ + "test_a_figure_that_was_not_saved_is_never_sent"),
    ("a figure not saved does not stay on the page", DJ, "if (S.doc) draw(); note(a.why", "note(a.why", XJ + "test_a_save_and_the_reload_after_it_that_fail_leave_no_figure_that_is_not_saved"),
    ("a step in between is not called sent", DJ, 'a.waits ? "It waits for the next step" : ', "", XJ + "test_a_step_of_the_retailers_own_is_not_called_sent"),
    ("nothing typed while it is split", DJ, "if (S.doc) draw(); [", "[", XJ + "test_nothing_is_typed_while_it_is_split_again"),
    ("the page asks until it is worked out", DJ, "if (a.done) { S.busy = false; load(name); return; }", "{ S.busy = false; load(name); return; }", XJ + "test_one_press_makes_it_and_works_it_out_to_the_end"),
    ("goods nobody can get are not ticked", DJ, "if (g[5] > 0 && g[6]) S.sel[i] = 1;", "S.sel[i] = 1;", XJ + "test_a_receipts_goods_come_ticked_but_those_nobody_can_get"),
    ("an emptied box goes back to the split", DJ, "gets: v == null ? null : v * u", "gets: (v || 0) * u", XJ + "test_a_figure_typed_over_and_the_box_emptied"),
    ("typed in cases", DJ, "s[k] = (q || 0) * u;", "s[k] = q || 0;", XJ + "test_whole_cases_are_shown_and_typed_in_cases"),
    ("one figure after the other", DJ, "S.saving = S.saving.then(go).then(function () { S.waits -= 1; });", "S.saving = go().then(function () { S.waits -= 1; });", XJ + "test_figures_typed_fast_are_sent_one_after_the_other"),
    ("a half typed figure survives", DJ, "if (half != null) to.value = half; else", "", XJ + "test_what_is_half_typed_survives_the_answer"),
    ("sent it is read only", DJ, "function can() { return !!S.doc && !!S.doc.draft && !S.busy; }", "function can() { return !!S.doc; }", XJ + "test_sent_it_is_read_only_and_says_what_became_of_each"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s94-canary-")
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
