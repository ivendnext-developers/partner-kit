#!/usr/bin/env python3
"""S79's canaries: each test that guards a visit and a spend by period, a return off the spend, the home store, the walk-in
left out, a changed order counted once, the quote and the draft left out, a write only of what changed, the erased customer, a merge's second row, the
night's hour and its mark, a condition as a filter, the upper limit, the consent's answer, a paused list kept but for a consent withdrawn, a list of names cut to an address, a draft
emptied, the members kept equal, the pass's time, a refused write, paging, the press's signature and its one segment,
the fetched contact details and the manager's workflow, must go RED when that check is removed. For each mutation this copies the sample (and the kit
folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN),
applies ONE change (the anchor must match exactly once, and a Python mutant must compile), runs the test again, and
reports RED (the test caught it) or GREEN (a dead test). The runner is S73's: a defect here is a defect there.

    python3 samples/s79_customer_segments/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, MF = "service/app.py", "seg.py", "manifest.json"
T = "test_service.ServiceTest."
RU = "test_rules."
M = "test_manifest.ManifestTest."
L, LR, B = "test_loyalty.LoyaltyTest.", "test_loyalty.RulesTest.", "test_loyalty.BoughtTest."

CANARIES = [
    ("visits add up by period", R, '            a[f"visits_{days}"] += whole(r.get("sale_count"))', '            a[f"visits_{days}"] = whole(r.get("sale_count"))',
     RU + "ActivityTest.test_visits_and_spend_by_period_returns_off_the_spend_never_a_visit"),
    ("a return comes off the spend", R, '                out[c][f"spend_{days}"] += num(r.get("net_total"))', '                pass',
     RU + "ActivityTest.test_visits_and_spend_by_period_returns_off_the_spend_never_a_visit"),
    ("returns after every period's sales", R, '    for days in WINDOWS:                            # after every period\'s sales',
     '    for days in []:                            # after every period\'s sales',
     RU + "ActivityTest.test_a_return_in_90_days_comes_off_a_customer_with_no_sale_in_90_days"),
    ("the home store is the most visited", R, '        a["home_store"] = max(stores, key=lambda s: (stores[s][0], stores[s][1], s)) if stores else None',
     '        a["home_store"] = max(stores, key=lambda s: (stores[s][1], s)) if stores else None',
     RU + "ActivityTest.test_the_home_store_is_the_most_visited_and_a_tie_goes_to_the_latest_visit"),
    ("the walk-in is left out", S, '        outside = [["customer", "not in", walk_ins]] if len(parts(walk_ins)) == 1 else []', '        outside = []',
     T + "test_the_night_reads_its_windows_and_a_second_pass_the_same_day_writes_no_activity"),
    ("a store's own walk-in customer is left out", S, ' if t.get("customer")} | self.store_walk_ins(door))', ' if t.get("customer")})',
     T + "test_a_stores_own_walk_in_customer_is_left_out_and_one_already_on_a_list_leaves_it_paused_too"),
    ("a walk-in already on a list leaves it", S, '            customers.pop(w, None)', '            pass',
     T + "test_a_stores_own_walk_in_customer_is_left_out_and_one_already_on_a_list_leaves_it_paused_too"),
    ("a site with no right on Warehouse goes on as before", S, '            if e.code != 403:\n                raise\n            return set()', '            raise',
     T + "test_a_stores_own_walk_in_customer_is_left_out_and_one_already_on_a_list_leaves_it_paused_too"),
    ("a kept list says how many it holds", S, '[["workflow_state", "not in", [seg.ACTIVE, seg.DRAFT]]], "name asc")', '[["workflow_state", "not in", [seg.ACTIVE, seg.DRAFT]], ["consent_purpose", "is", "set"]], "name asc")',
     T + "test_a_stores_own_walk_in_customer_is_left_out_and_one_already_on_a_list_leaves_it_paused_too"),
    ("an activity that could not go is asked for again", S, '        left += out["failed"] ', '        left += 0 ',
     T + "test_an_activity_that_could_not_be_deleted_is_asked_for_again_at_the_next_pass"),
    ("a slow Warehouse read is not no walk-in", S, '            if e.code != 403:\n                raise\n            return set()', '            return set()',
     T + "test_a_warehouse_read_that_fails_stops_the_night_and_never_reads_as_no_walk_in"),
    ("a cancelled order is no visit", S, '        off = [o for o in orders if o["name"] in changed] + void', '        off = [o for o in orders if o["name"] in changed]',
     T + "test_an_order_cancelled_whole_is_no_visit_and_gives_back_the_last_visit_before_it"),
    ("an order cancelled in part is a visit", R, '    return [o for o in orders if o.get("name") in back and abs(num(o.get("base_net_total")) + back[o["name"]]) < 0.015]',
     '    return [o for o in orders if o.get("name") in back]',
     T + "test_an_order_cancelled_whole_is_no_visit_and_gives_back_the_last_visit_before_it"),
    ("the last visit before a cancelled order", S, '        asked = seg.in_doubt(worked, void)', '        asked = set()',
     T + "test_an_order_cancelled_whole_is_no_visit_and_gives_back_the_last_visit_before_it"),
    ("a customer of a cancelled order alone has no row", R, 'no_visit = (older or {}).get(c, "") is None or (', 'no_visit = (',
     T + "test_an_order_cancelled_whole_is_no_visit_and_gives_back_the_last_visit_before_it"),
    ("a changed order, then cancelled, is not its last visit", S, "seg.seen_again(worked, asked, seen, gone_orders,", "seg.seen_again(worked, asked, seen, {o['name'] for o in void},",
     T + "test_an_order_changed_and_then_cancelled_is_no_visit_either"),
    ("a cancel goes with its order", S, '                              {d: rows + seg.cancels_off(back, gone_orders, since_of[d])', '                              {d: rows + []',
     T + "test_an_order_from_before_the_period_and_cancelled_in_it_takes_nothing_off_the_period"),
    ("a line's cancel goes with the order a change replaced", S, "seg.cancels_off(back, gone_orders,", "seg.cancels_off(back, {o['name'] for o in void},",
     T + "test_an_order_with_a_line_cancelled_and_then_changed_counts_at_its_last_value"),
    ("a quote is not a visit", S, '            flt += [["is_return", "=", 0], ["transaction_mode", "in", seg.SALE_MODES]]', '            flt += [["is_return", "=", 0]]',
     T + "test_the_night_works_out_each_named_customer_and_never_the_walk_in"),
    ("a draft sale is not read", S, '            flt = [["docstatus", "=", 1], ["customer", "is", "set"], ["posting_date", ">", since_of[days]]] + outside',
     '            flt = [["customer", "is", "set"], ["posting_date", ">", since_of[days]]] + outside',
     T + "test_the_night_works_out_each_named_customer_and_never_the_walk_in"),
    ("only what changed is written", R, '        if change:\n            updates.append', '        if True:\n            updates.append',
     RU + "ActivityTest.test_a_new_customer_is_inserted_a_changed_one_only_its_changes_an_unchanged_one_nothing"),
    ("no sale in the year zeroes the counts", R, '    zero = {**{f"visits_{d}": 0 for d in WINDOWS}, **{f"spend_{d}": 0.0 for d in WINDOWS}}',
     '    zero = {}', RU + "ActivityTest.test_no_sale_in_the_year_keeps_the_last_visit_and_store_with_counts_at_0"),
    ("an erased customer's row goes", R, '        if cust is None or tick(cust.get("disabled")) or ', '        if cust is None or ',
     T + "test_an_erased_customer_leaves_the_activity_and_every_list_paused_too"),
    ("a merge's second row goes", R, '        if not c or c in rows:\n            deletes.append(r["name"])', '        if not c:\n            deletes.append(r["name"])',
     RU + "ActivityTest.test_an_erased_or_gone_customer_and_a_second_row_of_one_customer_are_deleted"),
    ("an erased customer leaves a paused list", R, '        if c not in kept or k in seen:', '        if k in seen:',
     T + "test_an_erased_customer_leaves_the_activity_and_every_list_paused_too"),
    ("a changed customer's member is saved again", R, 'change = {"customer": c} if str(', 'change = {} if str(',
     T + "test_a_customer_changed_since_their_member_was_saved_is_saved_again_that_night"),
    ("the night waits for 2am", R, '    return done is None or (done < clock.date() and clock.hour >= WORK_HOUR)', '    return done is None or done < clock.date()',
     RU + "ActivityTest.test_the_night_runs_from_2am_once_a_day_and_at_once_on_a_new_site"),
    ("the night is done once a day", S, '        if seg.night_due(settings, clock):', '        if True:',
     T + "test_the_night_reads_its_windows_and_a_second_pass_the_same_day_writes_no_activity"),
    ("an unfinished night is not marked done", S, '        if not left:\n            mark["worked_out_on"]', '        if True:\n            mark["worked_out_on"]',
     T + "test_a_pass_out_of_time_says_what_is_left_and_the_next_carries_on"),
    ("the last visit's window", R, '            out.append(["last_visit", ">=", (today - datetime.timedelta(days=hi)).isoformat()])', '            pass',
     RU + "SegmentTest.test_each_ticked_condition_is_a_filter_and_an_unticked_one_none"),
    ("0 sets no upper limit", R, '            if cast(seg.get(f"{what}_max")) > 0:', '            if True:',
     RU + "SegmentTest.test_each_ticked_condition_is_a_filter_and_an_unticked_one_none"),
    ("a store condition", R, '(("home_stores", "store", "home_store"), ', '(',
     T + "test_an_active_segment_gets_its_members_within_the_pass_and_a_change_of_its_figures_moves_them"),
    ("an unticked condition is none", R, '    if tick(seg.get("by_last_visit")):', '    if True:',
     RU + "SegmentTest.test_each_ticked_condition_is_a_filter_and_an_unticked_one_none"),
    ("the newest consent decides", R, '    if consents[0].get("status") == "Given":', '    if any(c.get("status") == "Given" for c in consents):',
     T + "test_a_consent_condition_keeps_only_who_gave_it_and_an_unreadable_consent_leaves_the_members"),
    ("consent narrows the members", S, '        want = want if yes is None else want & yes', '        want = want',
     T + "test_a_consent_condition_keeps_only_who_gave_it_and_an_unreadable_consent_leaves_the_members"),
    ("an unreadable consent leaves the members", S, '        if note:\n            self.mark(', '        if False:\n            self.mark(',
     T + "test_a_consent_condition_keeps_only_who_gave_it_and_an_unreadable_consent_leaves_the_members"),
    ("a paused list is kept", S, '                             [["workflow_state", "in", [seg.ACTIVE, seg.DRAFT]]], "name asc")', '                             [], "name asc")',
     T + "test_a_paused_segment_keeps_its_list_and_one_back_in_draft_is_emptied"),
    ("a draft is emptied", S, '            left = self.writes(door, seg.MEMBER, [m["name"] for m in have], [], [], until, out, "members")',
     '            left = 0', T + "test_a_paused_segment_keeps_its_list_and_one_back_in_draft_is_emptied"),
    ("members leave who no longer fit", R, '        if c not in want or c in seen:\n            drop.append', '        if c in seen:\n            drop.append',
     T + "test_an_active_segment_gets_its_members_within_the_pass_and_a_change_of_its_figures_moves_them"),
    ("the pass stops in time", S, '        while i < len(calls) and self.clock() < until:', '        while i < len(calls):',
     T + "test_a_pass_out_of_time_says_what_is_left_and_the_next_carries_on"),
    ("a refused write never stops the pass", S, '            except TenantError as e:\n                print(json.dumps({"write_failed": args[0]',
     '            except KeyError as e:\n                print(json.dumps({"write_failed": args[0]', T + "test_a_refused_write_is_counted_and_the_pass_goes_on"),
    ("long reads are paged", S, '        if len(page) < PAGE:\n            return out', '        return out', T + "test_long_reads_are_paged"),
    ("the segment is written only on a change", R, '    return dict(change, refreshed_at=stamp) if change or moved else {}', '    return dict(change, refreshed_at=stamp)',
     RU + "SegmentTest.test_the_segment_is_written_only_when_what_it_shows_changed"),
    ("a press must be signed", S, '        if not secrets or all(seg.verify(ts, sig, raw, s.decode()) for s in secrets):', '        if not secrets:',
     T + "test_count_refuses_a_press_not_signed_by_the_retailer_and_answers_the_test_call"),
    ("a stale press is refused", R, '    if not (ts.isascii() and ts.isdigit()) or abs((now or time.time()) - int(ts)) > SKEW_S:', '    if not (ts.isascii() and ts.isdigit()):',
     RU + "PressTest.test_a_press_is_the_retailers_only_with_its_secret_and_a_fresh_time"),
    ("one segment a press", R, '    if len(ctx["records"]) != 1:', '    if not ctx["records"]:', RU + "PressTest.test_one_customer_segment_a_press"),
    ("count reads the conditions", S, '                            for f in in_parts(seg.filters_of(doc, clock.date()))])',
     '                            for f in [[]]])', T + "test_count_answers_how_many_fit_now"),
    ("the members' phone is fetched", MF, '"fetch_from": "customer.custom_phone_no",', '"fetch_from": "customer.mobile_no",',
     M + "test_the_members_contact_details_are_fetched_by_the_site_never_written_by_the_service"),
    ("the workflow is the manager's", MF, '"allowed": "PP SEG Manager",\n     "allow_self_approval": 1,\n     "workflow_builder_id": "action-1"',
     '"allowed": "PP SEG Integration",\n     "allow_self_approval": 1,\n     "workflow_builder_id": "action-1"',
     M + "test_the_workflow_is_the_managers_and_the_default_segment_starts_in_draft"),
    ("the library copy's names", R, '    ACTIVITY, SEGMENT, MEMBER, SETTINGS, BOUGHT = (f"{PREFIX} Activity", f"{PREFIX} Segment", f"{PREFIX} Member",',
     '    ACTIVITY, SEGMENT, MEMBER, SETTINGS, BOUGHT = ("PP SEG Activity", f"{PREFIX} Segment", f"{PREFIX} Member",',
     T + "test_the_library_copy_reads_its_own_names"),
    ("a changed order is one visit", S, '        off = [o for o in orders if o["name"] in changed] + void', '        off = void',
     T + "test_an_order_changed_twice_is_one_visit_at_its_last_value_and_one_made_from_a_quotation_counts"),
    ("a replaced order older than the period is not taken off it", R, ' for r in orders if str(r.get("posting_date") or "")[:10] > since]',
     ' for r in orders]', T + "test_an_order_changed_twice_is_one_visit_at_its_last_value_and_one_made_from_a_quotation_counts"),
    ("a quotation is not taken off", S, 'seg.ORDER_FIELDS, [["name", "in", p]] + flt)', 'seg.ORDER_FIELDS, [["name", "in", p]])', T + "test_an_order_changed_twice_is_one_visit_at_its_last_value_and_one_made_from_a_quotation_counts"),
    ("a withdrawn consent leaves a paused list", S, '        gone, failed = sorted({*gone, *lost}), out.get("failed", 0)', '        gone, failed = sorted(gone), out.get("failed", 0)',
     T + "test_a_paused_list_drops_a_customer_who_withdrew_consent_at_the_nights_pass_and_keeps_every_other"),
    ("an unread consent moves no paused list", S, '            lost |= set() if note else seg.plan_withdrawn(members, doc["name"], yes)\n            out.append((doc, note))',
     '            lost |= seg.plan_withdrawn(members, doc["name"], yes or set())\n            out.append((doc, note))',
     T + "test_a_paused_list_whose_consent_cannot_be_read_is_left_and_says_so_until_it_can"),
    ("a paused list needing no consent keeps everyone", R, '    return set() if yes is None else {m["name"] for m in members',
     '    return {m["name"] for m in members', T + "test_a_paused_list_of_a_purpose_that_needs_no_consent_keeps_everyone"),
    ("a step the retailer added is kept as a paused list", S, '[["workflow_state", "not in", [seg.ACTIVE, seg.DRAFT]]], "name asc"):', '[["workflow_state", "=", seg.PAUSED]], "name asc"):',
     T + "test_a_step_the_retailer_added_makes_no_member_before_active_and_keeps_the_list_after_it"),
    ("a member withdrawn and changed is written once", S, '[(m, c) for m, c in saves if m not in lost]', 'saves',
     T + "test_a_member_withdrawn_and_changed_the_same_day_is_deleted_and_not_saved"),
    ("a delivery's order is not taken off", S, '["is_return", "=", 0], ["transaction_mode", "=", "Order"],\n                   [seg.PREVIOUS', '["is_return", "=", 0],\n                   [seg.PREVIOUS',
     T + "test_an_order_changed_twice_is_one_visit_at_its_last_value_and_one_made_from_a_quotation_counts"),
    ("a slow consent is asked again", S, '        left += unread\n', '', T + "test_a_slow_answer_from_consent_is_asked_again_at_the_next_pass_not_the_next_night"),
    ("a member not deleted is said", S, '                note = NOT_TAKEN_OFF', '                pass', T + "test_a_member_the_site_will_not_delete_is_said_on_the_segment"),
    ("names are cut to an address", S, '        if not out or size > room:', '        if not out:',
     T + "test_no_request_line_is_over_what_a_site_takes"),
    ("a chain's many walk-ins are dropped here", S, '            customers.pop(w, None)', '            pass', T + "test_no_request_line_is_over_what_a_site_takes"),
    ("the members' list shows the contact's mobile", MF, '     "fetch_from": "customer.mobile_no",\n     "in_list_view": 1,', '     "fetch_from": "customer.mobile_no",',
     M + "test_the_members_contact_details_are_fetched_by_the_site_never_written_by_the_service"),
    ("a consent condition needs its channel", S, '        if not channel:\n            return None, NO_CHANNEL', '        if False:\n            return None, NO_CHANNEL',
     T + "test_a_consent_purpose_needs_its_channel_and_one_needing_no_consent_takes_everyone"),
    ("a purpose needing no consent takes everyone", R, '    if purpose is not None and str(purpose.get("needs_no_consent")) == "1":\n        return None',
     '    if False:\n        return None', T + "test_a_consent_purpose_needs_its_channel_and_one_needing_no_consent_takes_everyone"),
    ("a draft's size goes to 0", S, '            self.mark(door, doc, left, left, "", out, moved=True)',
     '            self.mark(door, doc, int(doc.get("size_now") or 0), left, "", out, moved=True)',
     T + "test_a_paused_segment_keeps_its_list_and_one_back_in_draft_is_emptied"),
    ("the site's own clock", S, '            zone = zoneinfo.ZoneInfo(name)', '            zone = datetime.timezone.utc',
     T + "test_the_night_and_the_stamp_follow_the_sites_own_clock"),
    ("the stamp in the site's time", S, '        today, self.zone = clock.date(), clock.tzinfo', '        today = clock.date()',
     T + "test_the_night_and_the_stamp_follow_the_sites_own_clock"),
    ("a stamp when members move", S, '        self.mark(door, doc, len(want), left, "", out, moved=bool(adds or drops))',
     '        self.mark(door, doc, len(want), left, "", out)', T + "test_one_member_out_and_one_in_stamps_the_segment_though_its_size_is_the_same"),
    ("reversed bounds are said", R, '    return [w for t, lo, hi, w in pairs if tick(seg.get(t)) and 0 < num(seg.get(hi)) < num(seg.get(lo))]',
     '    return []', RU + "PressTest.test_counts_words"),
    ("count says it is not set up", S, '        if door is None:\n            return 200, seg.message(NOT_SET_UP, "warning")', '        if False:\n            pass',
     T + "test_count_says_when_the_app_is_not_connected_or_the_site_is_slow"),
    # 0.4.0: the loyalty conditions and What they buy
    ("points spent take nothing twice", R, '        gone += points\n', '        gone += max(points, 0)\n', LR + "test_the_next_day_a_member_has_fewer_points_than_now"),
    ("nothing held, nothing to lose", R, '    if sum(num(p) for _, p in lots) < 0.005:\n        return None\n', '', LR + "test_the_next_day_a_member_has_fewer_points_than_now"),
    ("grace only where it is allowed", R, ' if tick(\n        program.get("points_expiry_override_allowed")) else 0', '', LR + "test_days_of_grace_count_only_where_the_program_allows_them"),
    ("the last day of the days typed is in, the next is out", R, 'days=max(0, whole(seg.get("points_expire_days"))))', 'days=1 + max(0, whole(seg.get("points_expire_days"))))', L + "test_the_three_conditions_by_hand"),
    ("points already gone are not about to go", R, 'out += [["points_expire_on", ">=", today.isoformat()], [', 'out += [[', LR + "test_the_loyalty_conditions_as_filters"),
    ("the levels are a condition", R, ',\n                             ("loyalty_levels", "loyalty_level", "loyalty_level")):', '):', L + "test_the_three_conditions_by_hand"),
    ("loyalty member is a condition", R, '        out.append(["loyalty_member", "=", 1])', '        pass', LR + "test_the_loyalty_conditions_as_filters"),
    ("who never bought is on no list without a loyalty condition", R, ' else [["last_visit", "is", "set"]]', ' else []', L + "test_the_three_conditions_by_hand"),
    ("a member who never bought has an activity", R, 'sorted(set(worked) | set(rows) | set(loyal or {}))', 'sorted(set(worked) | set(rows))', L + "test_the_three_conditions_by_hand"),
    ("the members with points spent are read day by day", S, ' and seg.num(r.get("smallest")) < 0]', ' and False]', L + "test_the_three_conditions_by_hand"),
    ("points of the customer's own program alone", S, '            mine = [["loyalty_program", "=", program["name"]], ["loyalty_points", "!=", 0]]', '            mine = [["loyalty_points", "!=", 0]]', L + "test_points_of_a_program_left_behind_are_not_counted"),
    ("a renamed level is the one the activity's link moved to", S, '                level = was.get(n) if was.get(n) in known else None', '                level = None', L + "test_a_renamed_level_keeps_its_members_before_and_after_the_night"),
    ("a level renamed before the app came", S, '                    out[n]["loyalty_level"] = seg.level_by_points(', '                    seg.level_by_points(', L + "test_a_level_renamed_before_the_app_came_is_the_one_the_points_reach"),
    ("a site not updated is asked nothing new", S, '        ours = seg.updated(settings)', '        ours = True', L + "test_a_site_not_updated_is_asked_for_nothing_new"),
    ("a site just updated is worked out the same day", R, '    if updated(settings) and not tick(settings["loyalty_read"]) and not settings.get("loyalty_note"):\n        return True\n', '', L + "test_a_site_just_updated_is_worked_out_again_the_same_day_and_a_list_waits_until_then"),
    ("a list with a loyalty condition waits while they are not read", S, '        if wait and seg.asks_loyalty(doc):', '        if False:', L + "test_loyalty_records_that_cannot_be_read_leave_those_lists_as_they_were_and_the_others_go_on"),
    ("a slow site is not no loyalty", S, '                if e.code not in (403, 404, 417): ', '                if False: ', L + "test_a_slow_site_is_asked_again_at_the_next_pass"),
    ("customers named in the body", S, '} if named else {"query": query}', '} if False else {"query": query}', L + "test_no_customer_is_named_in_an_address"),
    ("each list in the body is JSON text", S, 'json.dumps(v) if isinstance(v, list) else v for k', 'v for k', L + "test_no_customer_is_named_in_an_address"),
    ("an order counts once", S, '(([["is_return", "=", 0], ["transaction_mode", "in", seg.SALE_MODES]], sorted(gone))', '(([["is_return", "=", 0]], sorted(gone))', B + "test_by_hand_over_every_store"),
    ("a return comes off", S, ', ([["is_return", "=", 1]], cancels)):', ',):', B + "test_by_hand_over_every_store"),
    ("a changed order counts at its last value", S, '        gone = {o["name"] for o in orders if o["name"] in changed} | {', '        gone = {', B + "test_by_hand_over_every_store"),
    ("a cancelled order goes with its cancel", S, ' | {o["name"] for o in seg.cancelled(orders, back)}\n        cancels', '\n        cancels', B + "test_by_hand_over_every_store"),
    ("a store's own tills alone", S, '        at = [] if tills is None else [["pos_profile", "in", tills]]', '        at = []', B + "test_a_store_and_a_group_of_stores_count_their_own_tills_alone"),
    ("a group of stores is every store under it", R, ' or lo <= tree[t["warehouse"]][0] and tree[t["warehouse"]][1] <= hi))', '))', B + "test_a_store_and_a_group_of_stores_count_their_own_tills_alone"),
    ("the month is last year's", R, '(choice == MONTHS[1]) - 12\n', '(choice == MONTHS[1])\n', LR + "test_the_month_a_year_ago_over_the_turn_of_the_year"),
    ("one answer a segment and store", S, '        old = had[0] if had else {}', '        old = {}', B + "test_pressed_twice_it_is_one_answer_and_the_same"),
    ("the press stops in time", S, '            if self.clock() >= until:\n                raise TooLong\n            return door.rows("POS Invoice"', '            return door.rows("POS Invoice"', B + "test_a_list_too_long_for_a_press_is_finished_by_the_pass"),
    ("the pass finishes it", S, '                elif r.get("status") == "Working":', '                elif False:', B + "test_a_list_too_long_for_a_press_is_finished_by_the_pass"),
    ("an answer goes with its segment", S, '                if r["segment"] not in there:', '                if False:', B + "test_the_answers_of_a_segment_deleted_go_with_it"),
    ("a finished answer is not taken away by another press", S, 'if not done and (old.get("status"),', 'if False and (old.get("status"),', B + "test_a_list_too_long_for_a_press_is_finished_by_the_pass"),
    ("the list itself is read within the time", S, '            if self.clock() >= until:\n                raise TooLong\n            return door.rows(what,', '            return door.rows(what,', B + "test_a_list_that_cannot_even_be_read_in_time_is_left_to_the_pass"),
    ("who withdraws leaves while the loyalty records are unread", S, 'if m["customer"] not in (yes or ())]', 'if False]', L + "test_loyalty_records_that_cannot_be_read_leave_those_lists_as_they_were_and_the_others_go_on"),
    ("a list at a step before Active answers for who fits", S, 'fitting = not names and state not in (seg.ACTIVE, seg.PAUSED)', 'fitting = state == seg.DRAFT', B + "test_a_draft_answers_for_who_fits_now_and_a_paused_list_for_its_members"),
    ("the day is on the member", S, '**fits[c]} for c in adds]', '} for c in adds]', L + "test_each_member_carries_the_day_for_the_letter_and_the_night_puts_it_right_on_a_paused_list_too"),
    ("the night puts the day right", R, '            change["points_expire_on"] = day', '            pass', L + "test_each_member_carries_the_day_for_the_letter_and_the_night_puts_it_right_on_a_paused_list_too"),
    ("a person kept to a store reads its answers alone", MF, '"label": "Store, or group of stores",\n     "options": "Warehouse"', '"label": "Store, or group of stores",\n     "options": "Customer Group"', M + "test_what_they_buy_is_a_press_of_its_own_that_asks_for_a_store_the_person_may_see"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s79-canary-")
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
