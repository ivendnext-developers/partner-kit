#!/usr/bin/env python3
"""S55's canaries: each test that guards a shop's secret, its key, the double-booking guard, one check per party, the
guest's details staying in the shop, the floor, the door's refusals or the deposit's words must go RED when that check
is removed. For each mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs the one
test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once,
and the mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The
runner is S45's.

    python3 samples/s55_front_of_house/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T, M, R, F = "test_service.ServiceTest.", "test_many_shops.", "test_rules.Rules.", "test_manifest.ManifestTest."
S, C = "service/app.py", "foh.py"

CANARIES = [
    # the press and the shop
    ("the signature is checked", S, "        if not secrets or all(foh.verify(ts, sig, raw, s) for s in secrets):",
     "        if not secrets:", T + "test_p1_an_unsigned_or_wrongly_signed_press_is_refused"),
    ("each button its own secret", S, 'secrets = [s.decode() for s in shops.secrets_for(record, f"{self.app}:sub:{sub}")]',
     'secrets = [v for k, v in (record or {}).get("secrets", {}).items() if ":sub:" in k]',
     M + "ManyShops.test_another_buttons_secret_another_shops_an_unknown_site_and_no_site_are_refused"),
    ("a press before the shop's key arrives is answered in words", S,
     "        if door is None:\n            return 200, _warning(NOT_SET_UP)\n", "",
     M + "ManyShops.test_a_press_before_connect_again_is_answered_in_words_and_writes_nothing"),
    ("a refused user is named in words", S, "            if e.code in (401, 403):    # the shop refused the app's user: say so",
     "            if False:", T + "test_p3_the_apps_user_refused_is_said_in_words"),
    ("a press names its own record type", C, "    if not isinstance(rec, dict) or rec.get(\"doctype\") not in doctypes",
     "    if not isinstance(rec, dict)", T + "test_p2_a_press_on_the_wrong_record_is_refused_before_anything_is_read"),
    ("one record a press", C, "    if len(recs) != 1:", "    if not recs:",
     T + "test_p2_a_press_on_the_wrong_record_is_refused_before_anything_is_read"),
    ("a redirect is never followed", S, "host\n        return None\n", "host\n        return super().redirect_request(*a, **k)\n",
     M + "ShopApi.test_a_redirect_is_not_followed_and_the_key_goes_nowhere_else"),
    ("a record name is one path segment", S, '"/".join(urllib.parse.quote(p, safe="") for p in path.split("/", 1))',
     'urllib.parse.quote(path, safe="/")', M + "ShopApi.test_a_record_name_is_one_path_segment"),
    # the double-booking guard
    ("Book reads the other bookings", S, "            clash = self._clash(door, r, row, start, exclude=name)\n            if clash:",
     "            clash = \"\"\n            if clash:", T + "test_b2_an_overlapping_booking_is_refused_and_named"),
    ("Book refuses another store's table", S, '        return on if on and on != store else ""', '        return ""',
     T + "test_b10_another_stores_table_is_never_held"),
    ("overlap is strict on both ends", C, "        if s < end and start < e:", "        if s <= end and start <= e:",
     R + "test_r2_overlap_is_strict_and_only_held_bookings_count"),
    ("only held bookings count", C, ' or o.get("status") not in HOLDING:', ":",
     R + "test_r2_overlap_is_strict_and_only_held_bookings_count"),
    ("a booking is not its own clash", C, '        if o.get("name") == exclude or', "        if",
     T + "test_b9_a_booked_reservation_pressed_again_stays_booked"),
    ("the other booking's own length", C, "        s, e = span(s, minutes_of(o, rows_by_store.get(o.get(\"store\")) or {}))",
     "        s, e = span(s, LENGTH)", R + "test_r2_overlap_is_strict_and_only_held_bookings_count"),
    ("the day before is read", C, " for k in (-1, 0, 1)]", " for k in (0, 1)]",
     T + "test_b5_a_booking_running_past_midnight_holds_the_next_day"),
    ("a clashing booking is released", S, '{"status": "Requested",\n                                                             "app_note": ("Not booked: " + clash)[:500]}',
     '{"app_note": ("Not booked: " + clash)[:500]}', T + "test_b2b_a_booked_reservation_moved_onto_another_is_released"),
    ("one press at a time", S, "            if age is not None and -LOCK_S < age < LOCK_S:\n                raise Busy()",
     "            if False:\n                raise Busy()", T + "test_b7_one_press_at_a_time_per_store"),
    ("a save at another store is read again", S, "                if e.kind == STALE:\n                    continue\n                raise\n            return mine",
     "                raise\n            return mine", T + "test_b7c_a_save_at_another_store_is_read_again_not_busy"),
    ("the stamp clears after another store's save", S, "            except TenantError:\n                continue                # the stamp then lapses after LOCK_S",
     "            except TenantError:\n                return", T + "test_b7d_the_stamp_clears_when_another_store_saves_meanwhile"),
    ("the stamp is cleared", S, "        finally:\n            self._unlock(door, row[\"name\"], mine)\n        end =",
     "        finally:\n            pass\n        end =", T + "test_b1_a_free_table_is_held"),
    ("a time is read as numbers", C, '        h, m, *s = (str(time_text or "").split(".")[0].split(":") + ["0"])[:3]',
     '        h, m, *s = str(time_text or "")[:8].split(":")', R + "test_r1_the_shops_times_are_read_as_numbers"),
    # one check per party
    ("the key is written only after the checks", S,
     '            try:                        # the key and the exact call, written only once the checks passed\n                door.update(doctype, name, {"seat_key": key, "seat_request": json.dumps(req, sort_keys=True),\n                                            "modified": r.get("modified")})',
     '            try:\n                pass', T + "test_s2_the_key_is_written_after_the_checks_and_before_the_door_under_the_stamp"),
    ("the stamp spans the door's call", S,
     "            return self._open(door, doctype, r, row, req, retry=False)\n        finally:\n            self._unlock(door, row[\"name\"], mine)",
     "            pass\n        finally:\n            self._unlock(door, row[\"name\"], mine)\n        return self._open(door, doctype, r, row, req, retry=False)",
     T + "test_s2_the_key_is_written_after_the_checks_and_before_the_door_under_the_stamp"),
    ("a retry sends the same call", S, "            if isinstance(req, dict):\n                return self._open(door, doctype, r, row, req, retry=True)",
     "            if False:\n                return self._open(door, doctype, r, row, req, retry=True)",
     T + "test_s3_a_lost_answer_then_a_second_press_opens_one_check"),
    ("a lost answer keeps the key", S, "            if not e.refused:\n                raise ", "            if False:\n                raise ",
     T + "test_s3_a_lost_answer_then_a_second_press_opens_one_check"),
    ("a refused retry keeps its key", S, "            if not retry or not (e.kind in BEFORE_KEY or e.code == 403):",
     "            if True:",
     T + "test_s10_a_refused_retry_keeps_its_key"),
    ("only a refusal before the key keeps it", S, "e.kind in BEFORE_KEY or e.code == 403", "True",
     T + "test_s10b_a_retry_refused_by_the_checks_own_body_starts_afresh"),
    ("a seated party is not seated again", S, '        if r.get("check_name"):', "        if False:",
     T + "test_s4_a_seated_party_is_never_seated_twice"),
    ("a second press waits on the stamp", S, "            if age is not None and -LOCK_S < age < LOCK_S:\n                raise Busy()",
     "            if False:\n                raise Busy()", T + "test_s5_a_second_press_while_one_seats_is_told_to_wait_and_writes_no_key"),
    ("a record changed meanwhile is never keyed", S, "                if e.kind == STALE:     # the record changed since it was read",
     "                if False:     # the record changed since it was read",
     T + "test_s5_a_second_press_while_one_seats_is_told_to_wait_and_writes_no_key"),
    ("the floor is read before seating", S, "                if foh.place_busy(floor, r[\"place\"]):",
     "                if False:", T + "test_s6_a_table_with_an_open_check_is_refused_unless_the_store_allows_it"),
    ("the store may allow a second check", S, '            if not foh.num(row.get("second_check")):',
     "            if True:", T + "test_s6_a_table_with_an_open_check_is_refused_unless_the_store_allows_it"),
    ("a walk-in checks the table's bookings", S, "            if clash:\n                raise Refusal(f\"Not seated:",
     "            if False:\n                raise Refusal(f\"Not seated:", T + "test_s7_a_walk_in_is_never_seated_on_a_table_booked_within_its_stay"),
    ("a refused first send clears the key", S, "                self._clear(door, doctype, name)\n                raise Refusal(self._door_words(e, r, row)) from None",
     "                raise Refusal(self._door_words(e, r, row)) from None", T + "test_s8_a_door_refusal_is_said_and_the_key_cleared"),
    ("the record takes the check's table", S, '        place = req.get("place") or r["place"]', '        place = r["place"]',
     T + "test_s12_a_retry_after_an_edit_seats_where_the_check_opened"),
    ("a seated party holds by its check, not its booking", C, 'HOLDING = ("Booked",) ', 'HOLDING = ("Booked", "Seated") ',
     T + "test_s13_a_party_seated_and_gone_does_not_hold_its_booked_time"),
    ("change releases the hold", S, '        w = door.update(foh.dt("Reservation"), name, {"status": "Requested",\n                                                      "app_note": "Changed:',
     '        w = door.update(foh.dt("Reservation"), name, {"status": "Booked",\n                                                      "app_note": "Changed:',
     T + "test_c1_change_booking_releases_the_hold_and_book_holds_the_new_slot"),
    # the till's floor: the table's next booking on its place (HOSP-K2d)
    ("each press tells the floor", S, "                door.update(PLACE, place, hold)",
     "                pass", T + "test_f1_book_writes_the_tables_hold"),
    ("only a booked booking holds the floor", C, '        if o.get("status") not in HOLDING:\n            continue\n        s = moment(o.get("booking_date"), o.get("booking_time"))\n        if s is None:\n            continue\n        e = s + datetime',
     '        s = moment(o.get("booking_date"), o.get("booking_time"))\n        if s is None:\n            continue\n        e = s + datetime',
     R + "test_r9_the_tables_next_booking_is_its_hold"),
    ("a booking already over holds nothing", C, "        if now is not None and e <= now:", "        if False:",
     R + "test_r9_the_tables_next_booking_is_its_hold"),
    ("the earliest booking is the hold", C, '        if best is None or (s, o.get("name") or "") < best[:2]:', "        if True:",
     R + "test_r9_the_tables_next_booking_is_its_hold"),
    ("seat tells the floor of the next booking", S, '        floor = self._floor(door, r["store"], row, w)\n        where', '        floor = ""\n        where',
     T + "test_f2_seat_moves_the_hold_to_the_tables_next_booking_or_clears_it"),
    # the whole store's floor, on the store's own clock (HOSP-K2g)
    ("every table of the store is told", C, "    for p in places:\n        want = next_hold(", "    for p in places[:1]:\n        want = next_hold(",
     T + "test_f9_a_booking_that_ended_with_no_press_moves_on_at_the_next_press_anywhere_in_the_store"),
    ("a stale hold with no booking is cleared", C, "        if want != have:", "        if want[\"held_from\"] and want != have:",
     T + "test_f11_a_booking_moved_in_the_list_frees_its_old_table_at_the_next_press"),
    ("only a table that differs is written", C, "        if want != have:", "        if True:",
     T + "test_f12_only_the_tables_that_differ_are_written"),
    ("a booking's time is the store's", C, "    def site(self, local: datetime.datetime) -> datetime.datetime:\n        if self.zone is None:",
     "    def site(self, local: datetime.datetime) -> datetime.datetime:\n        if True:",
     T + "test_z1_a_bookings_time_is_the_stores_and_the_floor_gets_the_sites"),
    ("the floor's now is the store's", S, "            now = clock.store(site_now)", "            now = site_now",
     T + "test_z1_a_bookings_time_is_the_stores_and_the_floor_gets_the_sites"),
    ("only this store's tables", S, '            places = door.rows(PLACE, ["name", "held_from", "held_to"], [["store", "=", store]])',
     '            places = door.rows(PLACE, ["name", "held_from", "held_to"], [])',
     T + "test_f13_another_stores_tables_are_never_touched"),
    ("seat reads now on the store's clock", S, '            now = self._clock(door, r["store"], site_now).store(site_now) if site_now else',
     "            now = site_now if site_now else", T + "test_z2_seat_reads_now_on_the_stores_clock"),
    ("the site's offset is its clock less ours", C, "    gap = (site_now - utc_now.replace(tzinfo=None)).total_seconds()",
     "    gap = 0", R + "test_r10_a_stores_clock_against_its_sites"),
    ("a store the app may not read keeps the site's time", S, "            if not e.refused:\n                raise\n            zone = None",
     "            raise", T + "test_z3_a_site_that_keeps_the_store_from_the_app_or_an_unknown_zone_keeps_the_sites_time"),
    ("a floor the app may not write never fails the press", S, "        except TenantError as e:\n            return FLOOR_REFUSED if e.refused else FLOOR_LOST",
     "        except ValueError as e:\n            return FLOOR_REFUSED if e.refused else FLOOR_LOST",
     T + "test_f5_a_floor_the_app_may_not_write_leaves_the_booking_and_says_so"),
    ("change refuses a booking being seated", S, '        if r.get("status") != "Booked" or r.get("seat_key"):', '        if r.get("status") != "Booked":',
     T + "test_c2_only_a_booked_reservation_not_being_seated_is_changed"),
    ("an unfinished seat is never closed over", S, '        if r.get("seat_key"):\n            raise Refusal(f"A Seat for', '        if False:\n            raise Refusal(f"A Seat for',
     T + "test_n3_an_unfinished_seat_is_never_closed_over"),
    ("an unassigned user is told how to fix it", S, "        if e.kind in UNASSIGNED:", "        if False:",
     T + "test_s8_a_door_refusal_is_said_and_the_key_cleared"),
    ("the check carries the booking's reference", C, '"source": SOURCE, "source_ref": name[:TEXT_MAX], ', '"source": SOURCE, ',
     R + "test_r5_the_check_carries_the_booking_never_the_guest"),
    ("the floor tile reads a table in use", C, '            return p.get("status") not in (None, "", "free") or bool(p.get("checks"))',
     "            return False", R + "test_r6_the_floor_shows_a_table_in_use"),
    # the guest stays in the shop
    ("the check never carries the guest's customer", C, '"label": label_of(name, party, deposit),',
     '"label": label_of(name, party, deposit), "suggested_customer": "CUST-ANA",',
     R + "test_r5_the_check_carries_the_booking_never_the_guest"),
    ("the guest's fields are the host's alone", "manifest.json",
     '"Notes",\n   "insert_after": "customer",\n   "description": "For the host: a high chair, an occasion. Not shown on the till.",\n   "read_roles": [\n    "PP FOH Host",',
     '"Notes",\n   "insert_after": "customer",\n   "description": "For the host: a high chair, an occasion. Not shown on the till.",\n   "read_roles": [\n    "PP FOH Integration",',
     F + "test_m1_the_guests_details_are_the_hosts_alone"),
    ("no Version history of a guest", "manifest.json", '   "name": "PP FOH Reservation",\n', '   "name": "PP FOH Reservation",\n   "track_changes": 1,\n',
     F + "test_m9_no_version_history_and_a_booked_slot_is_read_only_in_the_form"),
    ("a stranded seat key stays clearable", "manifest.json", '   "dt": "PP FOH Reservation",\n   "fieldname": "seat_key",\n   "fieldtype": "Data",\n   "label": "Seat key",\n',
     '   "dt": "PP FOH Reservation",\n   "fieldname": "seat_key",\n   "fieldtype": "Data",\n   "label": "Seat key",\n   "read_only": 1,\n',
     F + "test_m10_a_stranded_seat_key_is_cleared_on_the_form_by_system_manager_alone"),
    # a check that a phone opened
    ("a phone's check is kept", S, "                    if kept:\n                        return kept\n", "", T + "test_s14_a_check_a_phone_opened_is_kept_as_the_partys_own"),
    ("the host is asked first", S, 'kept = r.get("app_note") == asks', "kept = True", T + "test_s14_a_check_a_phone_opened_is_kept_as_the_partys_own"),
    ("a yes is for that check alone", S, 'kept = r.get("app_note") == asks', 'kept = bool(r.get("app_note"))', T + "test_s14b_the_yes_is_for_that_check_alone"),
    ("a table never gets two checks from one second", S, 'alone=not foh.num(row.get("second_check")))', "alone=False)", T + "test_s14c_a_phones_first_order_in_the_same_second_leaves_one_check"),
    ("a check paid since is left", S, 'if (c.get("status"), c.get("place")) == ("open", r["place"]) else None', "", T + "test_s14d_a_check_paid_or_moved_since_the_floor_was_read_is_left"),
    ("only a phone's", C, '(check or {}).get("source") != PHONE or ', "", T + "test_s15_any_other_open_check_still_refuses"),
    ("only one of the last half hour", C, "return opened if now - opened <= datetime.timedelta(minutes=SAT_DOWN) else None", "return opened", T + "test_s15_any_other_open_check_still_refuses"),
    ("only when it is the table's one check", C, "if len(checks) == 1 and", "if", T + "test_s15_any_other_open_check_still_refuses"),
    ("never one being paid", C, ' and checks[0].get("status") != "paying":', ":", T + "test_s15_any_other_open_check_still_refuses"),
    ("never another booking's", S, 'for t in ("Reservation", "Waitlist Entry"))', 'for t in ("Waitlist Entry",))', T + "test_s16_a_phones_check_is_one_partys"),
    ("nor another walk-in's", S, 'for t in ("Reservation", "Waitlist Entry"))', 'for t in ("Reservation",))', T + "test_s16_a_phones_check_is_one_partys"),
    ("its time is the store's", S, "self._clock(door, r[\"store\"], site_now).store(opened)", "opened", T + "test_s17_a_walk_in_keeps_it_too_and_the_time_said_is_the_stores"),
    # the deposit
    ("what was paid is never called the deposit", C, 'paid {sum_} on {deposit_sale}: the deposit, and any bill it settled."', 'left a deposit of {sum_} on {deposit_sale}."', R + "test_r7_the_deposit_words"),
    ("the host is told to pass the deposit on", S, '(foh.TELL if r.get("deposit_sale") else "")', '""', T + "test_s1_seat_opens_the_check_with_the_party_and_nothing_of_the_guest"),
    ("the check's label names no amount", C, '(" · deposit on file" if deposit else "")', '(f" · deposit {deposit:.2f}" if deposit else "")', R + "test_r5_the_check_carries_the_booking_never_the_guest"),
    ("the store's deposit rule is written", C, '    if (rule or "").startswith("Return"):', "    if False:",
     T + "test_n1_a_no_show_writes_the_stores_deposit_rule"),
    ("a closed booking stays closed", S, '        if r.get("status") not in foh.OPEN_STATES:\n            raise Refusal(f"{name} is {r.get(\'status\')}: only a requested or booked reservation can be marked',
     '        if False:\n            raise Refusal(f"{name} is {r.get(\'status\')}: only a requested or booked reservation can be marked',
     T + "test_n2_cancel_frees_the_table_and_a_closed_booking_stays_closed"),
    ("the function checks the signature too", S, "    code, out = svc.handle(method, path, headers, raw, note)\n",
     "    code, out = (200, {'ok': 1}) if path != '/health' else svc.handle(method, path, headers, raw, note)\n",
     M + "AsAFunction.test_health_a_signed_press_either_body_form_and_a_refusal"),
    # the test call (X-iVendNext-Test: 1, tools/app_template/service/testcall.py): checked as a real call, never the handler
    ("the floor's refusal is said in words", "service/app.py",
     "                    raise Refusal(self._door_words(e, r, row)) from None\n", "                    raise\n",
     "test_service.ServiceTest.test_s8b_the_floor_refusing_the_apps_user_is_said_and_nothing_is_written"),
    ("a 502 logs what the shop answered", "service/app.py",
     "            note.update({k: v for k, v in", "            dict().update({k: v for k, v in",
     "test_service.ServiceTest.test_p5_a_502_logs_what_the_shop_answered_and_nothing_of_the_press"),
    ("a test call never reaches the handler", "service/app.py", "if testcall.is_test(headers):", "if False:",
     "test_service.TestCall.test_a_signed_test_call_is_answered_ok_without_the_handler"),
    ("a test call is answered only where its route matches", "service/app.py",
     '        if path in SUBS:\n            return self.press(path, headers, raw, {} if note is None else note)\n',
     '        if testcall.is_test(headers):\n            return testcall.answer("x")\n        if path in SUBS:\n            return self.press(path, headers, raw, {} if note is None else note)\n',
     "test_service.TestCall.test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s55-canary-")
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
