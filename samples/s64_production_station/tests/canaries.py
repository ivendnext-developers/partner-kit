#!/usr/bin/env python3
"""S64's canaries: each test that guards the press's signature, the station's link, the worker, the price point, the
engine's read-back, today's colour, a cart posted once (the receipt and the transfer found before they are made, the
minute a cart is held, one open cart a station), a taken-back tag kept out, the receipt at no value, the stores of
sell-through and its window, the grouped read's fallback, the page's print and the barcode must go RED when that check
is removed. For each mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs the one
test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once,
and a Python mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test).
The runner is S54's (S49's before it): a defect here is a defect there.

    python3 samples/s64_production_station/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, M, J, B = "service/app.py", "pst.py", "manifest.json", "service/page.js", "service/code128.js"
T = "test_service."
RU = "test_rules."
P = "test_page."
MF = "test_manifest.ManifestTest."
FR = "test_fresh."

CANARIES = [
    # the presses and the link
    ("the press's signature is checked", S,
     "        if not secrets or all(pst.verify(ts, sig, raw, s.decode(), self.now()) for s in secrets):", "        if not secrets:",
     T + "MakeLink.test_a_press_signed_with_another_secret_or_too_old_is_refused"),
    ("a test call never reaches the handler", S, "        if testcall.is_test(headers):", "        if False:",
     T + "MakeLink.test_a_signed_test_call_is_answered_without_the_handler"),
    ("a link made again stops the old one", S, '            if s is not None and (pst.num(s.get("number")) != found[1] or',
     "            if s is not None and (False or", T + "MakeLink.test_a_link_made_again_stops_the_old_one"),
    ("a link's signature is the retailer's", R,
     "        return (record, number) if any(hmac.compare_digest(sign(s, site, record, number), sig) for s in secrets) else None",
     "        return (record, number)", RU + "Links.test_a_link_reads_back_only_with_the_retailers_secret"),
    # a tag
    ("only the settings' active workers tag", S, "        if worker not in pst.workers(settings):", "        if False:",
     T + "Tagging.test_each_refusal_writes_nothing_and_says_what_to_do"),
    ("an inactive worker is not offered", R, ' for r in _rows(settings, "workers") if num(r.get("active")))',
     ' for r in _rows(settings, "workers"))', RU + "Settings.test_only_active_workers_each_once"),
    ("the price is the settings' own", S, '        price = pst.price_of(pst.price_points(settings), category, body.get("price"))',
     '        price = pst.money(body.get("price"))', T + "Tagging.test_each_refusal_writes_nothing_and_says_what_to_do"),
    ("a price point to the cent", R, "    return next((q for q in points[category] if abs(q - p) < 0.005), None)",
     "    return p", RU + "Settings.test_the_price_a_tap_names_must_be_the_categorys_own"),
    ("the engine must read the price back", S, "        if not pst.read_back(resolved, item, price):", "        if False:",
     T + "Tagging.test_a_site_whose_labels_carry_a_price_their_scan_does_not_read_back_prints_nothing"),
    ("the read-back compares the price", R, "    return bool(same) and abs(got - price) < 0.005", "    return bool(same)",
     RU + "Tags.test_the_old_engines_price_and_any_other_item_is_refused"),
    ("the read-back compares the item", R, '    same = (code and code == item["name"]) or (bar and bar in item["barcodes"])',
     "    same = True", RU + "Tags.test_the_old_engines_price_and_any_other_item_is_refused"),
    ("a passed price asks the engine once", S, '        if kept:\n            return kept, ""', '        if False:\n            return kept, ""',
     T + "Tagging.test_a_second_tag_at_a_price_already_read_back_asks_the_engine_nothing"),
    ("an item with no mask is refused", S, '        if not item["mask"]:', "        if False:",
     T + "Tagging.test_an_item_with_no_barcode_mask"),
    ("today is the site's own date", S, '            kept = (zone_of(ss.get("time_zone") or SITE_DEFAULT_ZONE), pst.text(ss.get("date_format"), 20))',
     '            kept = (zone_of("UTC"), pst.text(ss.get("date_format"), 20))', T + "Tagging.test_the_day_and_hour_are_the_sites_own"),
    ("a blank time zone is the site's own default", S, 'SITE_DEFAULT_ZONE = "Asia/Kolkata"', 'SITE_DEFAULT_ZONE = "UTC"',
     T + "Tagging.test_a_site_with_no_time_zone_set_keeps_its_own_default_zones_day"),
    ("the colours turn each week", R, "    return cs[weeks % len(cs)], first + datetime.timedelta(days=7 * weeks)",
     "    return cs[0], first + datetime.timedelta(days=7 * weeks)",
     RU + "Colours.test_the_colours_turn_each_week_in_the_leads_order_and_start_again"),
    ("the lead's colour for one day", R, "    if one and on == day:", "    if False:",
     RU + "Colours.test_the_leads_colour_for_one_day_wins_on_that_day_only"),
    ("undo takes back an unsent, live tag only", S,
     '        return [["station", "=", station], ["cart", "is", "not set"], ["void", "=", 0]]',
     '        return [["station", "=", station], ["cart", "is", "not set"]]',
     T + "Tagging.test_undo_takes_back_the_last_tag_of_this_cart_only"),
    # Cart full: the stock
    ("a receipt already naming the cart is taken", S, '        se = self._posted(door, name, "Material Receipt")', "        se = None",
     T + "Carts.test_a_retry_after_a_lost_answer_takes_the_receipt_made_and_posts_it_once"),
    ("a transfer already naming the cart is taken", S, '        se = self._posted(door, name, "Material Transfer")', "        se = None",
     T + "Carts.test_a_lost_answer_after_the_transfer_posts_nothing_twice"),
    ("only a submitted entry is taken", S, '["purpose", "=", purpose],\n                                                  ["docstatus", "=", 1]]',
     '["purpose", "=", "Material Receipt"]]', T + "Carts.test_cart_full_receives_at_no_value_into_the_room_then_moves_the_same_lines_to_the_store"),
    ("a cart written this minute is held", S, "            if self._fresh(door, site, c):", "            if False:",
     T + "Carts.test_a_tap_while_another_posts_this_stations_cart_is_told_busy"),
    ("one open cart a station", S, "                if e.kind in TWICE:     # another tap", "                if False:     # another tap",
     T + "Carts.test_two_calls_at_once_make_one_cart"),
    ("an unfinished cart is continued", S, "        mine = [c for c in carts if not pst.finished(c)]", "        mine = []",
     T + "Carts.test_a_failure_between_the_two_entries_leaves_the_cart_received_and_a_repeat_finishes_it"),
    ("a cart kept where it was received moves nowhere", S, "            if to == src:               # kept where it was received: done, nothing moves",
     "            if False:", T + "Folds.test_a_refused_place_then_keep_in_the_room_keeps_it_there"),
    ("a kept cart is done by its own record, never today's room", R, '    return state == "Sent" or (state == "Received" and not cart.get("open_for"))',
     '    return state == "Sent"', T + "Folds.test_a_kept_cart_never_moves_when_the_settings_room_changes"),
    ("the move starts where the receipt put the lines", S, '            src = next((r.get("t_warehouse") for r in items if r.get("t_warehouse")), "")',
     '            src = "Outlet - GW"', T + "Folds.test_a_place_refused_for_good_is_swapped_and_the_receipt_is_not_posted_again"),
    ("a lost tap's answer is the tag it made", S, "            if e.kind not in TWICE or not req:", "            if True:",
     T + "Folds.test_a_tap_whose_answer_was_lost_counts_once_when_tapped_again"),
    ("a tag already taken back answers as taken back", S, '        if not pst.num(r.get("void")):', "        if True:",
     T + "Folds.test_an_undo_whose_answer_was_lost_takes_back_one_tag"),
    ("undo writes with the tag's own last-written time", S, '                door.update(pst.dt("Tag"), r["name"], {"void": 1, "modified": r.get("modified")})',
     '                door.update(pst.dt("Tag"), r["name"], {"void": 1})', T + "Folds.test_an_undo_of_a_tag_written_since_it_was_read_takes_nothing_back"),
    ("undo never reaches another station's tag", S, '[["name", "=", named], ["station", "=", s["name"]]]', '[["name", "=", named]]',
     T + "Folds.test_a_second_station_is_left_alone"),
    ("a place refused for good says pick another", S, "                if e.refused and e.code not in (401, 403):", "                if False:",
     T + "Folds.test_a_place_refused_for_good_is_swapped_and_the_receipt_is_not_posted_again"),
    ("another place picked is written on the cart", S, '                change["destination"] = to', "                pass",
     T + "Folds.test_a_place_refused_for_good_is_swapped_and_the_receipt_is_not_posted_again"),
    ("the hold is written with the cart's own last-written time", S, '            change = {"modified": c["modified"]}', "            change = {}",
     T + "Folds.test_a_cart_written_by_another_call_between_the_read_and_the_hold_posts_nothing"),
    ("the read-back is asked again for a changed item", S, '        key = (site, item["name"], item["mask"], tuple(item["barcodes"]), price)',
     '        key = (site, item["name"], price)', T + "Folds.test_the_engine_is_asked_again_when_the_items_mask_changes"),
    ("an unknown zone is the site's default", S, "    for n in (name, SITE_DEFAULT_ZONE):", "    for n in (name,):",
     T + "Folds.test_an_unknown_zone_name_is_the_sites_own_default_not_utc"),
    ("health says whether zone data are here", S, '                return _json(200, {"ok": 1, "zones": zones_ok()})', '                return _json(200, {"ok": 1})',
     T + "Folds.test_health_says_whether_this_runtime_has_zone_data"),
    ("nothing tagged is blank, not 0", R, '"sell_through": round(100.0 * s / t, 1) if t > 0 else None})', '"sell_through": round(100.0 * s / t, 1) if t > 0 else 0.0})',
     RU + "Report.test_colour_rows_and_sell_through"),
    ("a cart just sent is told again, not posted", S,
     "                if carts and self._fresh(door, site, carts[0]) and pst.finished(carts[0]):", "                if False:",
     T + "Carts.test_a_double_tap_posts_nothing_twice"),
    ("an empty cart is refused", S, '                return _refused("empty")\n            try:', "                pass\n            try:",
     T + "Carts.test_an_empty_cart_and_a_place_not_listed_are_refused"),
    ("only a listed place", S, "            if to not in named:", "            if False:",
     T + "Carts.test_an_empty_cart_and_a_place_not_listed_are_refused"),
    ("a taken-back tag is never received", R, '        if not isinstance(t, dict) or num(t.get("void")) or not isinstance(t.get("item"), str)',
     '        if not isinstance(t, dict) or not isinstance(t.get("item"), str)',
     RU + "Carts.test_lines_by_item_and_a_taken_back_tag_is_never_received"),
    ("the receipt is at no value", R, '"t_warehouse": room, "basic_rate": 0, "allow_zero_valuation_rate": 1}',
     '"t_warehouse": room, "basic_rate": 1, "allow_zero_valuation_rate": 1}',
     T + "Carts.test_cart_full_receives_at_no_value_into_the_room_then_moves_the_same_lines_to_the_store"),
    ("the move takes the receipt's own lines", S, '            lines = [(r["item_code"], r["qty"]) for r in items]',
     '            lines = [(r["item_code"], 1) for r in items]',
     T + "Carts.test_cart_full_receives_at_no_value_into_the_room_then_moves_the_same_lines_to_the_store"),
    # Work out
    ("a taken-back tag is not counted", S, '[["station", "in", stations], ["void", "=", 0], ["tagged_on", ">=", frm.isoformat()],',
     '[["station", "in", stations], ["tagged_on", ">=", frm.isoformat()],',
     T + "WorkOut.test_the_rows_by_worker_add_up_to_the_tags_and_the_cart"),
    ("hours are the distinct clock hours", R, '        hours = len(a["hours"])', "        hours = 1",
     RU + "Report.test_worker_rows_pieces_hours_and_per_hour"),
    ("sold counts the stores only", S, '["custom_is_retail_store", "=", 1]], limit=500)]', "], limit=500)]",
     T + "WorkOut.test_sell_through_reads_the_colours_items_in_the_stores_in_the_weeks_window"),
    ("sold ends today when the turn is later", R, "    return week_start, min(end, today)", "    return week_start, end",
     T + "WorkOut.test_sell_through_reads_the_colours_items_in_the_stores_in_the_weeks_window"),
    ("a refused grouped read pages through", S, "            if not e.refused or e.code in (401, 403):\n                raise\n        rows: list = []",
     "            raise\n        rows: list = []", T + "WorkOut.test_a_shop_that_refuses_a_grouped_read_is_read_a_page_at_a_time_with_the_same_rows"),
    ("a refused report is said in words", S, '        except ReportRefused:\n            return 200, pst.message(REPORT_REFUSED, "warning")',
     "        except ReportRefused:\n            raise", T + "WorkOut.test_a_refused_report_is_said_in_words"),
    ("a report's dates are checked first", S, "        if frm is None or to is None or frm > to:", "        if frm is None or to is None:",
     T + "WorkOut.test_a_misfilled_report_says_what_to_fix_and_reads_no_tag"),
    # the manifest
    ("the app's role may submit its stock entries", M, '    "create",\n    "submit",\n    "delete"\n   ]', '    "create",\n    "delete"\n   ]',
     MF + "test_the_rights_the_service_needs_and_no_more"),
    ("one tag a tap, in the record", M, '"hidden": 1,\n     "unique": 1,\n     "length": 40,', '"hidden": 1,\n     "length": 40,',
     MF + "test_a_tag_holds_every_field_the_service_writes_and_none_a_person_types"),
    ("Tag colour is Small Text on Item", M, '"fieldtype": "Small Text",\n   "label": "Tag colour"', '"fieldtype": "Data",\n   "label": "Tag colour"',
     MF + "test_the_fields_on_the_retailers_records"),
    ("one open cart a station, in the record", M, '     "unique": 1,\n     "length": 140,', '     "length": 140,',
     MF + "test_a_cart_has_one_open_cart_a_station_and_pounds_a_lead_types"),
    ("the feed registration is frozen", M, '"description": "the production station service reads the settings and items',
     '"description": "the service reads the settings and items', MF + "test_the_feed_registration_is_frozen"),
    # the page and its barcode
    ("the lead's one-day colour reads as today's", J, 'w(a.one_day ? "today" : "thisWeek", { colour: a.colour })',
     'w("thisWeek", { colour: a.colour })', P + "Station.test_the_leads_colour_for_one_day_reads_as_todays"),
    ("a lost tap is sent again as the same tap", J, "var key = worker + \"|\" + cat + \"|\" + price, req = pending && pending.key === key ? pending.req : reqId();",
     "var key = worker + \"|\" + cat + \"|\" + price, req = reqId();",
     P + "Station.test_a_tap_whose_answer_was_lost_is_sent_again_as_the_same_tap"),
    ("undo names the last tag printed", J, '$("undo").addEventListener("click", function () { takeBack(lastTag, null); });',
     '$("undo").addEventListener("click", function () { takeBack("", null); });',
     P + "Station.test_undo_names_the_last_tag_printed"),
    # 0.3.0, from the thrift walk
    ("the worker's count today is hers alone", S, '[["worker", "=", worker], ["tagged_on", "=", today.isoformat()], ["void", "=", 0]]',
     '[["tagged_on", "=", today.isoformat()], ["void", "=", 0]]', T + "Station030.test_the_board_read_for_a_worker_counts_her_tags_today_at_every_station"),
    ("a taken-back tag is not counted today", S, '[["worker", "=", worker], ["tagged_on", "=", today.isoformat()], ["void", "=", 0]]',
     '[["worker", "=", worker], ["tagged_on", "=", today.isoformat()]]', T + "Station030.test_the_board_read_for_a_worker_counts_her_tags_today_at_every_station"),
    ("only the settings' workers are counted", S, "        if worker and worker in pst.workers(settings):", "        if worker:",
     T + "Station030.test_the_board_read_for_a_worker_counts_her_tags_today_at_every_station"),
    ("the cart's list is this station's unsent tags", S,
     '        rows = door.rows(pst.dt("Tag"), ["name", "price", "category", "worker"], self.unsent(s["name"]),',
     '        rows = door.rows(pst.dt("Tag"), ["name", "price", "category", "worker"], [["station", "=", s["name"]]],',
     T + "Station030.test_a_cart_after_a_middle_tag_is_taken_back_books_exactly_the_tags_left"),
    ("the board carries the worker", J, 'return call("/pst/board", worker ? { worker: worker } : {})', 'return call("/pst/board", {})',
     P + "Station.test_the_workers_own_count_today_shows_beside_her_name_and_follows_her_taps"),
    ("a take-back lowers only her own count", J, "if (mine !== null && a.tag.worker === worker) mine = Math.max(0, mine - 1);",
     "if (mine !== null) mine = Math.max(0, mine - 1);", P + "Station.test_the_carts_tags_are_listed_each_with_its_own_take_back"),
    ("a listed tag's Take back names it", J, "b.addEventListener(\"click\", function () { takeBack(t.name, li); });",
     "b.addEventListener(\"click\", function () { takeBack(lastTag, li); });", P + "Station.test_the_carts_tags_are_listed_each_with_its_own_take_back"),
    ("an empty cart asks nothing", J, 'if (count || (last && last.open_cart)) askWhere(); else note("nothingYet");',
     'if (true) askWhere(); else note("nothingYet");',
     P + "Station.test_send_cart_on_an_empty_cart_says_so_and_asks_nothing"),
    ("a kept cart prints no slip", J, "        if (!a.kept) printSlip(a);", "        printSlip(a);",
     P + "Station.test_a_sent_cart_prints_its_slip_and_a_kept_one_does_not"),
    ("the note keeps its room", J, 'n.classList.add("is-empty"); n.textContent = "";', 'n.hidden = true; n.textContent = "";',
     P + "Station.test_a_printed_line_takes_no_room_from_the_tiles"),
    ("a listed take-back of the last tag clears it", J, '        if (!name || a.tag.name === lastTag) lastTag = "";', '        if (!name) lastTag = "";',
     P + "Station.test_the_last_tag_taken_back_from_the_list_is_not_undone_again"),
    ("a cart received but not sent is continued", J, 'if (count || (last && last.open_cart)) askWhere(); else note("nothingYet");',
     'if (count) askWhere(); else note("nothingYet");',
     P + "Station.test_a_cart_received_but_not_sent_is_continued_though_its_count_is_0"),
    ("the board says a cart is open", S, '        open_cart = bool(door.rows(pst.dt("Cart"), ["name"], [["open_for", "=", s["name"]]], limit=1))',
     '        open_cart = False', T + "Station030.test_a_cart_received_but_not_sent_shows_on_the_board_as_open"),
    ("an empty list opens nothing", J, '      if (!(a.tags || []).length) { count = 0; draw(); note("nothingYet"); return; }', '',
     P + "Station.test_an_empty_list_opens_nothing"),
    ("a slip carries no bars", J, "    if (!slip) $(\"tag-bars\").appendChild(", "    if (true) $(\"tag-bars\").appendChild(",
     P + "Station.test_a_sent_cart_prints_its_slip_and_a_kept_one_does_not"),
    ("prices read the same on every device", J, 'new Intl.NumberFormat("en", {', "new Intl.NumberFormat(lang, {",
     P + "Station.test_prices_read_the_same_on_every_device"),
    ("a failed board read clears when one succeeds", J, '        if (noteKey === "cannotReach") note("");', "",
     P + "Station.test_a_board_read_that_fails_says_so_and_clears_when_one_succeeds"),
    ("the tag prints the service's price", J, 'function printTag(t) { printLabel(money(t.price),', 'function printTag(t) { printLabel(money(0),',
     P + "Station.test_one_tap_on_a_price_prints_one_tag_as_the_service_answered_it"),
    ("the tag's page size from the settings", J, 'sh.insertRule("@page { size: " + want + "; margin: 0; }", sh.cssRules.length); sized = want;',
     "sized = want;", P + "Station.test_one_tap_on_a_price_prints_one_tag_as_the_service_answered_it"),
    ("the page's title comes back after a print", J, "    try { window.print(); } finally { document.title = title; }",
     "    window.print();", P + "Station.test_one_tap_on_a_price_prints_one_tag_as_the_service_answered_it"),
    ("the category stays chosen", J, "        printTag(a.tag); count += 1;", '        printTag(a.tag); count += 1; category = "";',
     P + "Station.test_the_category_stays_chosen_so_the_next_piece_is_one_tap"),
    ("the retailer's words keep their direction", J, '    b.setAttribute("dir", "auto");', "",
     P + "Station.test_the_retailers_words_keep_their_own_direction"),
    ("a replaced link does not retry", J, '        if (a.state !== "unknown") timer = setTimeout(read, RETRY_MS);',
     "        timer = setTimeout(read, RETRY_MS);", P + "Station.test_a_replaced_link_says_so_and_does_not_retry"),
    ("the barcode's checksum", B, "    out.push(sum % 103);", "    out.push(sum % 101);",
     P + "Barcode.test_code_set_b_and_its_checksum"),
    ("a tag's digits in code set C", B, "    if (/^[0-9]+$/.test(s) && s.length >= 4) {", "    if (false) {",
     P + "Barcode.test_a_tags_digits_in_code_set_c_with_a_last_odd_digit_in_b"),
    # a fresh counter (0.2.0): stock and its cost
    ("a fresh tap posts once", S, "        if not req:\n            return None\n        since", "        if True:\n            return None\n        since",
     FR + "Made.test_the_same_tap_sent_again_posts_once"),
    ("a fresh tap's entry is looked up by its own tap", R, '                 FIELD_REQ: req, "remarks": remarks', '                 FIELD_REQ: "", "remarks": remarks',
     FR + "Made.test_the_same_tap_sent_again_posts_once"),
    ("only the counter's staff post", S, "        return w if w and w in pst.crew(settings, counter) else \"\"", "        return w",
     FR + "Made.test_what_the_page_cannot_choose"),
    ("a batch draws its recipe's share", R, '    per = made / float(bom["quantity"])', "    per = 1.0",
     FR + "Made.test_half_a_batch_draws_half_the_recipe"),
    ("a batch sets no rate: the engine values it", R, '    items.append(_line(text(bom.get("item")), made, uom, t_warehouse=wh, is_finished_item=1, bom_no=bom["name"]))',
     '    items.append(_line(text(bom.get("item")), made, uom, t_warehouse=wh, is_finished_item=1, bom_no=bom["name"], basic_rate=1))',
     FR + "Made.test_a_batch_is_the_engines_manufacture_at_its_ingredients_cost"),
    ("waste is only a reason the retailer named", S, "        if reason not in reasons:", "        if not reason:",
     FR + "Wasted.test_a_reason_the_retailer_did_not_name_and_another_counters_item_are_refused"),
    ("the plain Material Issue is no reason", S, ' and r["name"] != "Material Issue"]', "]",
     FR + "Board.test_a_bakery_station_shows_what_it_makes_wastes_and_its_own_staff"),
    ("the cuts' shares add up to the cost", R, "    if left:\n        big", "    if False:\n        big",
     FR + "Split.test_the_shares_always_add_up_to_the_cost_to_the_cent"),
    ("a cut's share is weight x price", R, "    basis = {i: w * p for i, w, p in cuts if w > 0 and p and p > 0}",
     "    basis = {i: w for i, w, p in cuts if w > 0 and p and p > 0}",
     FR + "CutV15.test_the_cuts_add_up_to_the_carcass_cost_exactly_split_by_weight_times_price"),
    ("the v15 rates use the cost the engine read", S,
     '        cost = sum(float(r.get("basic_amount") or 0) for r in se.get("items") or [] if r.get("s_warehouse"))',
     "        cost = guess", FR + "CutV15.test_the_rates_follow_the_cost_the_engine_read_not_the_counters_guess"),
    ("the price is the default selling list's", S, '                           [["price_list", "=", listed], ["item_code", "in", items]], limit=500,',
     '                           [["item_code", "in", items]], limit=500,',
     FR + "CutV15.test_the_cuts_add_up_to_the_carcass_cost_exactly_split_by_weight_times_price"),
    ("the cuts never outweigh the carcass", S, "        if sum(weights.values()) > used + 0.0005:", "        if False:",
     FR + "CutV15.test_the_weights_are_checked_before_anything_is_posted"),
    ("v16 links each cut to its recipe row", R, '                               bom_secondary_item=o["row"], **more))', "**more))",
     FR + "CutV16.test_the_cuts_add_up_to_the_carcass_cost_exactly_split_by_weight_times_price"),
    ("the plan is the same weekdays", R, "    return [day - datetime.timedelta(days=7 * k) for k in range(1, WEEKS + 1)]",
     "    return [day - datetime.timedelta(days=k) for k in range(1, WEEKS + 1)]",
     FR + "Day.test_the_plan_is_the_average_of_four_same_weekdays_and_the_day_counts_what_was_made_and_wasted"),
    ("the requisition takes off what the counter holds", S, "        need = pst.need_of(short, items, boms, on_hand, whole)",
     "        need = want",
     FR + "Day.test_the_requisition_asks_the_main_store_for_the_parts_of_what_is_left_less_what_the_counter_holds"),
    ("one requisition a day", S, '[["title", "=", title], ["docstatus", "in", [0, 1]]]', '[["title", "=", "-"], ["docstatus", "in", [0, 1]]]',
     FR + "Day.test_the_requisition_asks_the_main_store_for_the_parts_of_what_is_left_less_what_the_counter_holds"),
    ("a fresh Post whose answer was lost is sent again as the same entry", J,
     "var key = path + \"|\" + JSON.stringify(extra), req = pending && pending.key === key ? pending.req : reqId();",
     "var key = path + \"|\" + JSON.stringify(extra), req = reqId();",
     P + "FreshCounter.test_waste_needs_its_reason_and_a_lost_answer_posts_as_the_same_tap"),
    ("no cut priced: split by weight, never unvalued", R, " or {i: w for i, w, _ in cuts if w > 0}", "",
     FR + "CutV15.test_no_price_on_any_cut_splits_by_weight_never_unvalued"),
    ("v15 sends each cut's amount (it computes none for a row set by hand)", R, '"basic_rate": a / w, "basic_amount": a, "amount": a,',
     '"basic_rate": a / w,', FR + "CutV15.test_the_entry_shows_what_each_cut_is_worth"),
    ("a refused v15 draft is deleted", S, '                door.delete("Stock Entry", se["name"])', "                pass",
     FR + "CutV15.test_a_submit_the_shop_refuses_deletes_its_draft"),
    ("a recipe with a loss draws for the batch", R, '    batch, loss = batch_of(made, bom.get("process_loss_percentage"))',
     "    batch, loss = made, 0.0", FR + "Made.test_a_recipe_with_a_process_loss_draws_for_the_batch"),
    ("the same tap while posting is told busy", S, "                if not self._once(req):", "                if False:",
     FR + "Made.test_the_same_tap_while_it_is_still_posting_is_told_busy"),
    ("the production day has its own service", S, '            kind = {"link": "Station", "work": "Report", "day": "Production Day"}[sub]',
     '            kind = {"link": "Station", "work": "Production Day", "day": "Production Day"}[sub]',
     FR + "Day.test_the_production_day_is_answered_by_its_own_service_never_the_reports"),
    ("a typed number stays with its own item", J, '      if (typed[i.id + "|" + choice] !== undefined) i.value = typed[i.id + "|" + choice];',
     '      if (typed[i.id + "|" + shown] !== undefined) i.value = typed[i.id + "|" + shown];',
     P + "FreshCounter.test_a_number_typed_for_one_item_never_follows_to_another"),
    ("a false refresh is never sent (Desk refuses the answer)", R, "    if refresh:                         # Desk takes", "    if True:                         # Desk takes",
     FR + "Day.test_no_answer_carries_a_false_refresh"),
    ("a part counted whole is asked for whole", R, "            out[part] = float(math.ceil(left - 1e-9)) if part in whole else left",
     "            out[part] = left", FR + "Day.test_a_part_counted_whole_is_asked_for_whole"),
    ("the day's requisition is found by its title", S, '        if got:\n            if pst.text(doc.get("requisition")) != got[0]["name"]:',
     '        if False:\n            if pst.text(doc.get("requisition")) != got[0]["name"]:',
     FR + "Day.test_a_requisition_raised_but_not_written_back_is_found_by_its_title"),
    ("every Repack output is set by hand, a no-value cut at 0", R,
     '    return {"set_basic_rate_manually": 1, "basic_rate": 0, "basic_amount": 0,',
     '    return {"set_basic_rate_manually": 0, "basic_rate": 0, "basic_amount": 0,',
     FR + "CutV15.test_the_cuts_add_up_to_the_carcass_cost_exactly_split_by_weight_times_price"),
    ("a batch takes the site's own Manufacture type", S, "            body = dict(body, stock_entry_type=kind)", "            pass",
     FR + "Made.test_a_batch_is_the_engines_manufacture_at_its_ingredients_cost"),
    ("Make link names the station by its title", S, '            title = pst.text(s.get("title"), 80) or name',
     "            title = name", T + "MakeLink.test_the_answer_names_the_station_by_its_title"),
    ("a summary's dates are the site's", R, '    f = fmt if fmt and all(k in fmt for k in ("yyyy", "mm", "dd")) else "yyyy-mm-dd"',
     '    f = "yyyy-mm-dd"', RU + "Report.test_a_date_is_written_in_the_sites_format"),
    ("the report's Work out passes the site's format", S, "summary_of(rows, crows, frm, to, self._site(door, site)[1])",
     "summary_of(rows, crows, frm, to)", T + "WorkOut.test_the_summary_writes_its_dates_as_the_site_does"),
    ("the day's words use the site's format", S, "    def site_day(self, door, site: str, d: datetime.date) -> str:\n        \"\"\"A date written as the site writes dates (its Date Format), for the words a person reads.\"\"\"\n        return pst.day_text(d, self._site(door, site)[1])",
     "    def site_day(self, door, site: str, d: datetime.date) -> str:\n        return d.isoformat()",
     FR + "Day.test_the_days_words_write_dates_as_the_site_does"),
    ("only printable ASCII", B, '      if (c < 32 || c > 126) throw new Error("Code 128 B carries printable ASCII only");', "",
     P + "Barcode.test_a_character_code_128_b_does_not_carry_is_refused"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s64-canary-")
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
