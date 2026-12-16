#!/usr/bin/env python3
"""S76's canaries: each test that guards a stop's order, what each outcome needs, a refusal within what was delivered, who took the rest of a partial refusal, the note's store,
the lines that come back, the proof's state, the driver's own trips of today, a stop on another driver's run, a
signature or photo for a delivery (a second visit too), a picture that is not one, a picture sent twice, a booked-back stop, a session's end, the site's own date, a forged session,
a login that is no driver's, the page's files and the library copy's prefix, must go RED when that check is removed. For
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
S, R = "service/app.py", "dlv.py"
T = "test_service."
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
    ("the proof takes its step", S, '            door.update(dlv.PROOF, name, dict(files, **({"workflow_state": state} if state != now_state else {})))',
     "            door.update(dlv.PROOF, name, dict(files))", T + "RecordTest.test_a_refusal_goes_to_book_back_and_a_later_delivery_moves_it_back"),
    ("a booked-back stop takes no change", S, '        if kept and kept[0].get("workflow_state") == dlv.S_BOOKED:', "        if False:",
     T + "RecordTest.test_another_drivers_stop_and_a_booked_back_stop_are_refused"),
    ("a forged session is refused", S, "        if not any(session_holds(token, s.decode()) for s in secrets):", "        if False:",
     T + "OpeningTest.test_a_forged_session_is_refused"),
    ("a login that is no driver's is refused", S, '        if not drivers:\n            raise _Answer(200, {"state": "no_driver"',
     '        if False:\n            raise _Answer(200, {"state": "no_driver"', T + "OpeningTest.test_a_forged_run_out_userless_or_non_driver_context_is_refused"),
    ("only the page's own files are served", S, "                    if rest in STATIC:", "                    if rest in STATIC or rest == \"app.py\":",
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
