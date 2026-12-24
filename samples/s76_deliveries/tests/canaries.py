#!/usr/bin/env python3
"""S76's canaries: each test that guards a stop's order, what each outcome needs, a refusal within what was delivered, who took the rest of a partial refusal, the note's store,
the lines that come back, the proof's state, the driver's own trips of today, a stop on another driver's run, a
signature or photo for a delivery (a second visit too), a picture that is not one, a picture sent twice, a stop the store is dealing with, a session's end, the site's own date, a forged session,
a login that is no driver's, the page's files and the library copy's prefix, and each rule of the delivery slots (which windows, how many places, the last
one, a hold, what an order's change, a return and a forgotten delivery do, what is listed), must go RED when that check is removed. For
each mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs the one test named on the
unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and a Python mutant
must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S73's
(``samples/s73_orders_waiting/tests/canaries.py``): a defect here is a defect there.

    python3 samples/s76_deliveries/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, L = "service/app.py", "dlv.py", "slots.py"
T, TS, SS = "test_service.", "test_slots.", "test_slot_service."
RU = "test_rules."
M = "test_manifest."

CANARIES = [
    ("stops in each trip's order", R, '    for r in sorted(rows, key=lambda x: (str(x.get("departure_time") or ""), x.get("name") or "", int(num(x.get("idx"))))):',
     "    for r in rows:", RU + "StopsTest.test_stops_come_in_each_trips_order_with_their_items_and_proof"),
    ("goods taken name who took them", R, '    if outcome in TAKEN and not str(body.get("received_by") or "").strip():', "    if False:",
     RU + "CheckTest.test_what_each_outcome_needs"),
    ("a refusal says why", R, '    if outcome in (PART, NOT) and body.get("reason") not in REASONS:', "    if False:",
     RU + "CheckTest.test_what_each_outcome_needs"),
    ("a refusal within what was delivered", R, '        if any(x.get("row") not in have or num(x["qty"]) > have[x["row"]] for x in refused):',
     "        if False:", RU + "CheckTest.test_a_partial_refusal_names_its_lines_within_what_was_sent"),
    ("not delivered brings every line back", R, "    elif outcome == NOT:", "    elif False:",
     RU + "ProofTest.test_not_delivered_brings_every_line_back_and_delivered_none"),
    ("the state follows the outcome", R, "    return S_DELIVERED if outcome == DELIVERED else S_BACK", "    return S_DELIVERED",
     RU + "ProofTest.test_the_state_follows_the_outcome"),
    ("only the driver's own trips", S, '            [["driver", "in", drivers], ["docstatus", "=", 1],', '            [["driver", "in", ["D1", "D2"]], ["docstatus", "=", 1],',
     T + "StopsTest.test_a_driver_sees_only_their_own_trips_of_today_in_order"),
    ("only today's trips", S, '             ["departure_time", ">=", f"{today.isoformat()} 00:00:00"],', '             ["departure_time", ">=", "0000"],',
     T + "StopsTest.test_a_driver_sees_only_their_own_trips_of_today_in_order"),
    ("a stop on another driver's run is refused", S, "        if mine is None:\n            raise _Answer(200, _refused(NOT_YOURS))",
     "        if mine is None:\n            mine = {\"stop\": body.get(\"stop\"), \"trip\": \"\", \"delivery_note\": \"\", \"customer\": \"\", \"items\": []}",
     T + "RecordTest.test_another_drivers_stop_and_a_booked_back_stop_are_refused"),
    ("goods taken need a signature or a photo", S, '        if body.get("outcome") in dlv.TAKEN and not why and not (', "        if False and not (",
     T + "RecordTest.test_delivered_needs_a_signature_or_a_photo"),
    ("a picture that is not one is refused", S, "        if not raw.startswith(magic):", "        if False:",
     T + "RecordTest.test_a_picture_that_is_not_one_is_refused"),
    ("a picture sent twice is attached once", S, '        if kept and kept.endswith(tail):', "        if False:",
     T + "RecordTest.test_delivered_keeps_one_proof_with_its_signature_and_photo_as_private_files"),
    ("the proof takes its step", S, "            files.update(workflow_state=state, checked_move=None,",
     "            files.update(checked_move=None,", T + "RecordTest.test_a_refusal_goes_to_book_back_and_a_later_delivery_moves_it_back"),
    ("a stop the store is dealing with takes no change", S, "            if closed:\n                raise _Answer(200, _refused(closed))", "            if False:\n                raise _Answer(200, _refused(closed))",
     T + "RecordTest.test_a_correction_at_a_step_of_the_retailers_own_is_refused_before_anything_is_written"),
    ("the retailer's own step is not the app's to move", R, "    if not state or state in OWN:", "    if not state or state != S_BOOKED:",
     T + "RecordTest.test_a_correction_at_a_step_of_the_retailers_own_is_refused_before_anything_is_written"),
    ("the mark a step needs rides the first save", S, "dict(fields, checked_move=dlv.step_of(state))", "dict(fields)",
     T + "RecordTest.test_the_finished_mark_follows_the_apps_own_steps"),
    ("the finished mark is written with the app's own step", S, 'finished_as="Delivered" if state == dlv.S_DELIVERED else None', "finished_as=None",
     T + "RecordTest.test_the_finished_mark_follows_the_apps_own_steps"),
    ("the finished mark is cleared on the way back", S, 'finished_as="Delivered" if state == dlv.S_DELIVERED else None', 'finished_as="Delivered"',
     T + "RecordTest.test_the_finished_mark_follows_the_apps_own_steps"),
    ("the hours are today's only", R, ' if str(b.get("day") or "")[:10] == today and b.get("window_words")', ' if b.get("window_words")',
     T + "BookedTest.test_a_slot_moved_to_another_day_shows_no_hours_but_its_phone_helps"),
    ("a site with no slots still shows its stops", S, "            if e.code not in NO_FIELD:\n                raise\n        return out", "            raise\n        return out",
     T + "BookedTest.test_a_site_with_no_slots_shows_what_it_showed_before"),
    # ── the slots ──
    ("a store's own windows hide the shared ones", L, "    return sorted(own or [w", "    return sorted(own + [w", TS + "PlacesTest.test_a_store_with_a_window_of_its_own_uses_only_its_own"),
    ("an empty window hides nothing", L, "    used = [w for w in windows if takes(w)]", "    used = list(windows)", TS + "PlacesTest.test_a_store_with_a_window_of_its_own_uses_only_its_own"),
    ("the store's own changed day wins", L, "    for c in own + [c for c in rows if whole(c.get(\"every_store\"))]:", "    for c in [c for c in rows if whole(c.get(\"every_store\"))] + own:",
     TS + "PlacesTest.test_a_changed_day_closes_or_opens_and_the_stores_own_row_wins"),
    ("a window no longer used stays shut", L, "    if not takes(window):\n        return 0", "    if False:\n        return 0", TS + "PlacesTest.test_a_changed_day_closes_or_opens_and_the_stores_own_row_wins"),
    ("booking stops the days before", L, "    last = datetime.datetime.combine(day - datetime.timedelta(days=whole(window.get(\"days_before\"))),", "    last = datetime.datetime.combine(day - datetime.timedelta(days=0),",
     TS + "PlacesTest.test_booking_stops_at_the_hour_the_days_before"),
    ("a hold that ran out holds nothing", L, '    return not (slot.get("status") == HELD and until and until < now)', "    return True", TS + "PlacesTest.test_what_holds_a_place"),
    ("numbers compare as numbers", L, "    return int(m[1]) if m else 0", "    return str(name)", TS + "PlacesTest.test_the_last_place_goes_to_the_lower_number"),
    ("a full window is shown full", L, '"left": max(0, n - taken.get((w["name"], d), 0))', '"left": n', TS + "PlacesTest.test_the_days_leave_out_what_cannot_be_booked_and_say_what_is_full"),
    ("a second press does not count its own hold", L, "        if takes_place(s, site_now) and not (sale_ref and s.get(\"status\") == HELD and s.get(\"sale_ref\") == sale_ref):", "        if takes_place(s, site_now):",
     TS + "PlacesTest.test_a_second_press_does_not_count_its_own_hold"),
    ("the last place goes to one till", S, "            if before >= most:", "            if False:", SS + "BookTest.test_the_last_place_two_tills_at_once"),
    ("a second press moves the hold", S, "        self.freed(door, earlier)\n", "", SS + "BookTest.test_a_second_press_on_the_same_sale_moves_its_hold"),
    ("an answer the till did not take frees the slot", S, "            if sent != 200:\n                self.freed(door, [mine])", "            if False:\n                self.freed(door, [mine])",
     SS + "BookTest.test_when_the_till_does_not_take_the_answer_the_slot_is_freed_and_the_first_one_kept"),
    ("an answer the till already has closes the page", S, "        if sent == 409 and earlier:", "        if False:", SS + "BookTest.test_an_answer_the_till_already_has_closes_the_page"),
    ("a closed or past window is refused first", S, "        if not most or not slots.can_book(window, day, till):", "        if not window:",
     SS + "BookTest.test_a_window_past_its_time_closed_or_another_stores_is_refused_before_anything_is_written"),
    ("the till's own clock", S, '            till = here.astimezone(zoneinfo.ZoneInfo(str(body.get("tz") or "")))', "            till = here", SS + "PageTest.test_until_when_goes_by_the_tills_own_clock"),
    ("the page opens on the planned day", S, "        first = max(asked or (min(planned) if planned else till.date()), till.date())", "        first = max(asked or till.date(), till.date())",
     SS + "PageTest.test_the_page_opens_on_the_day_the_cashier_planned"),
    ("an unset secret signs nothing", S, "return ([secret.encode()] if secret else [], self.tenant)", "return ([secret.encode()], self.tenant)", SS + "PageTest.test_a_service_with_no_secret_for_the_page_refuses_every_context"),
    ("a line returned is not to deliver", L, 'and not ln["collect"] and not ln["returned"]]', 'and not ln["collect"]]', TS + "SettleTest.test_returned_or_collected_frees_the_place_and_it_is_not_booked_again"),
    ("a line to collect is not to deliver", L, 'and not ln["collect"] and not ln["returned"]]', 'and not ln["returned"]]', TS + "SaleTest.test_collecting_at_the_store_or_the_kerb_is_not_a_delivery"),
    ("an order's line is back only when all of it is", L, 'back.get(k, 0) >= ln["qty"] - 1e-6', "back.get(k, 0) > 0", TS + "SaleTest.test_an_orders_line_is_back_only_when_all_of_it_is"),
    ("a layaway is collected", L, '    if sale["layaway"]:                    # collected', "    if False:                    # collected", SS + "PassTest.test_a_layaway_is_left_out"),
    ("a forgotten delivery stays booked", L, '            s["status"], s["no_plan"] = BOOKED, True', '            s["status"] = FREED', TS + "SettleTest.test_a_forgotten_delivery_stays_booked_and_is_listed"),
    ("a slot freed by a return stays freed", L, '        elif was["status"] != FREED or first_seen:', "        elif True:", TS + "SettleTest.test_a_slot_freed_by_the_planner_or_a_return_stays_freed_with_no_delivery_planned"),
    ("the planner's tick is kept", L, '        if whole(s.get("not_needed")):\n            s["status"] = FREED\n        elif left:', "        if left:",
     TS + "SettleTest.test_a_freed_slot_comes_back_only_for_goods_still_to_deliver_and_never_past_the_planners_tick"),
    ("a hold nobody paid for is freed", L, '(s["status"] == HELD and until and until < now)', "False", TS + "SettleTest.test_a_hold_nobody_paid_for_is_freed_and_one_still_running_is_not"),
    ("a replaced order gives no slot of its own", L, '        if sale["name"] in replaced:', "        if False:", TS + "SettleTest.test_an_order_keeps_one_place_however_often_it_changes"),
    ("a changed order's older slot is freed", L, "            if n != hit:\n                after[n][\"status\"] = FREED", "            if False:\n                after[n][\"status\"] = FREED",
     TS + "SettleTest.test_an_order_keeps_one_place_however_often_it_changes"),
    ("another customer's number moves nothing", L, '        if hit and slots[hit].get("till_sale") not in ("", None, sale["name"], *older):', "        if False:", TS + "SettleTest.test_a_number_on_another_customers_sale_moves_nothing"),
    ("a courier's plan needs no slot", L, ' and not plans[ln["plan"]].get("no_slot")', "", TS + "SettleTest.test_which_deliveries_are_not_listed"),
    ("another store's goods need no slot here", L, ' and (shared or ln["from"] in ("", sale["store"]))', "", TS + "SettleTest.test_which_deliveries_are_not_listed"),
    ("a slot half made is not a planner's", L, ' and not s.get("sale_ref") and not s.get("sale_day"):', ' and not s.get("sale_ref"):', TS + "SettleTest.test_a_new_slot_whose_sale_was_never_written_is_freed_and_stays_so"),
    ("a slot is freed only when its sale was looked for", L, '            if s["till_sale"] in asked:', "            if True:", TS + "SettleTest.test_a_slot_whose_sale_is_gone_is_freed_only_when_it_was_looked_for"),
    ("a delivery given a later day once its slot's day is past is listed", L, "and on_sale >= today else", "and on_sale < today else", TS + "LookTest.test_a_delivery_given_a_later_day_once_the_slots_day_is_past_is_listed"),
    ("a day the planner set is no reason to look", L, ' and day == day_of(slot.get("first_day")) else ""', ' else ""', TS + "SettleTest.test_a_slot_the_planner_filled_by_hand_follows_the_changed_order_with_its_day"),
    ("a past day leaves the list", L, "    if day < today: ", "    if False: ", TS + "LookTest.test_each_reason_and_none_once_the_day_is_past"),
    ("a window over its number is listed", L, "        if n > most > 0:", "        if False:", TS + "LookTest.test_a_window_with_more_than_it_takes_is_shown_on_the_last_ones"),
    ("a closed day lists its slots", L, '        if places(w, d, r.get("store"), changed) == 0:', "        if False:", TS + "LookTest.test_a_day_closed_after_it_was_booked_lists_every_slot_of_it"),
    ("a sale with a slot and no plan is read", S, '                 lambda: door.rows("POS Invoice", ["name"], [*fresh, ["POS Invoice Sale Attribute", "sale_attribute", "=", slots.DETAIL]], limit=0)]', "                 lambda: []]",
     SS + "PassTest.test_one_day_of_a_store"),
    ("the slots due soon are read again with their sales", S, "            read(*near), read([", "            read([", SS + "PassTest.test_a_delivery_that_became_a_collection_is_found_though_the_sale_keeps_its_date_of_change"),
    ("the night reads every delivery to come", S, "        night = not tied or now.hour == NIGHT_AT or any(", "        night = not tied or any(", SS + "PassTest.test_the_night_reads_every_delivery_still_to_come"),
    ("the first pass reads them too", S, "        night = not tied or now.hour == NIGHT_AT or any(", "        night = now.hour == NIGHT_AT or any(", SS + "PassTest.test_one_day_of_a_store"),
    ("the order that replaced one is found", S, "            ask = ({r[\"name\"] for r in later} | ", "            ask = (", SS + "PassTest.test_a_replaced_order_is_followed_even_when_only_the_old_one_is_met"),
    ("windows typed store by store are met at once", S, ' or any(str(w.get("modified") or "") >= typed for w in windows)', "", SS + "PassTest.test_windows_typed_store_by_store_are_each_met_at_once"),
    ("a cancel of last week's order is met today", S, ' if r.get("return_against")],', " if False],", SS + "PassTest.test_an_order_of_last_week_cancelled_today_frees_its_place_today"),
    ("of two alike the right one is back", L, 'if (ln["returned"] or s["mode"] == "Order" or not ln["plan"]) and', "if", TS + "SaleTest.test_of_two_alike_the_one_carried_out_and_brought_back_is_not_the_one_to_deliver"),
    ("a depot's window counts every store", S, '["window", "in", p], *_between(first, last), ["status"', '["window", "in", p], ["store", "=", "Second"], *_between(first, last), ["status"', SS + "BookTest.test_two_stores_fill_one_depots_window", ),
    ("the list to look at is read again", S, ' read(["why", "is", "set"]),', "", SS + "PassTest.test_a_reason_goes_once_the_day_is_past"),
    ("a freed slot shows the driver no hours", S, '["status", "=", slots.BOOKED], ["not_needed", "=", 0]], limit=0)\n        except', '], limit=0)\n        except', T + "BookedTest.test_a_freed_slot_or_one_not_needed_any_more_shows_no_hours"),
    ("a new slot is made without its sale", S, '            sale = body.pop("till_sale")', '            sale = body["till_sale"]', SS + "PassTest.test_no_customer_is_asked_for_or_heard"),
    ("another sale empties the customer's fields", S, "                diff.update({k: None for k in slots.FETCHED})", "                pass", SS + "PassTest.test_a_slot_that_takes_another_sale_has_the_customers_fields_fetched_again"),
    ("no window costs one read", S, "        if not windows:\n            return {\"state\": \"no_windows\"}", "        if False:\n            return {\"state\": \"no_windows\"}",
     SS + "PassTest.test_a_retailer_with_no_window_costs_one_read_and_a_site_not_updated_yet_is_left_alone"),
    ("a site not updated yet is left alone", S, '            if e.code not in NO_FIELD:\n                raise\n            return {"state": "no_slots"', '            raise\n            return {"state": "no_slots"',
     SS + "PassTest.test_a_retailer_with_no_window_costs_one_read_and_a_site_not_updated_yet_is_left_alone"),
    ("a forged session is refused", S, "        if not any(session_holds(token, s.decode()) for s in secrets):", "        if False:",
     T + "OpeningTest.test_a_forged_session_is_refused"),
    ("a login that is no driver's is refused", S, '        if not drivers:\n            raise _Answer(200, {"state": "no_driver"',
     '        if False:\n            raise _Answer(200, {"state": "no_driver"', T + "OpeningTest.test_a_forged_run_out_userless_or_non_driver_context_is_refused"),
    ("only the page's own files are served", S, "                    if rest in STATIC[page]:", "                    if rest in STATIC[page] or rest == \"app.py\":",
     T + "PageTest.test_the_page_and_its_files_are_served_and_nothing_else"),
    ("a session runs out after a shift", S, "        if self.now() > claims[\"x\"]:", "        if False:",
     T + "OpeningTest.test_a_session_lasts_a_shift_then_runs_out"),
    ("tomorrow's trips are not today's", S, '             ["departure_time", "<", f"{(today + datetime.timedelta(days=1)).isoformat()} 00:00:00"]], limit=500)',
     '             ["departure_time", "<", "9999"]], limit=500)', T + "StopsTest.test_a_driver_sees_only_their_own_trips_of_today_in_order"),
    ("the site's own date", S, "        return datetime.datetime.fromtimestamp(self.now(), zone)",
     "        return datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc)", T + "StopsTest.test_today_is_the_sites_own_date"),
    ("a second visit needs its own picture", S, '                sign or photo or (mine.get("proof") or {}).get("outcome") in dlv.TAKEN):   # goods taken before: its pictures are kept',
     '                sign or photo or (mine.get("proof") or {}).get("outcome")):',
     T + "RecordTest.test_a_second_visit_after_nobody_home_needs_its_own_signature_or_photo"),
    ("a partial refusal names who took the rest", R, '    if outcome in TAKEN and not str(body.get("received_by") or "").strip():',
     '    if outcome == DELIVERED and not str(body.get("received_by") or "").strip():', RU + "CheckTest.test_a_partial_refusal_names_its_lines_within_what_was_sent"),
    ("a stop carries its note's store", R, '                    "store": (head.get(note) or {}).get("set_warehouse") or (items[0]["warehouse"] if items else ""),',
     '                    "store": "",', RU + "StopsTest.test_a_stop_carries_its_notes_store_for_the_planners_permission"),
    ("a partial refusal needs a picture too", S, '        if body.get("outcome") in dlv.TAKEN and not why and not (',
     '        if body.get("outcome") == dlv.DELIVERED and not why and not (', T + "RecordTest.test_a_refusal_goes_to_book_back_and_a_later_delivery_moves_it_back"),
    ("the library copy needs its prefix", S, "        if self.app and not prefix:", "        if False:", T + "PageTest.test_the_library_copy_needs_its_prefix"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s76-canary-")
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
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(src.replace(anchor, mutant))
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
