#!/usr/bin/env python3
"""S71's canaries: each test that guards the hour's line, unsent sales with no contact, an open day, the till a device
uses (only while the till names it), the day the site's own date says, the read of open days, writing only what
changed, a gone device's row, the site's own clock, a refused write and the library copy's prefix, must go RED when that
check is removed. (The read of stuck closings only keeps the read small: ``tem.days_by_till`` filters them again.) For each mutation this
copies the sample (and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it
must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and a Python mutant must compile), runs
the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S64's: a defect here is a
defect there.

    python3 samples/s71_till_monitor/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R = "service/app.py", "tem.py"
T = "test_service."
RU = "test_rules."

CANARIES = [
    ("an hour is the line", R, "        quiet = age is None or age > QUIET_S", "        quiet = age is None or age > 60",
     RU + "StateTest.test_an_hour_is_the_line"),
    ("unsent sales with no contact are at risk", R, "        if quiet and held:", "        if False:",
     RU + "StateTest.test_unsent_sales_and_no_contact_for_an_hour_is_at_risk_whatever_the_store"),
    ("only unsent sales with no contact tick at risk", R, '            "at_risk": 1 if attention == AT_RISK else 0,',
     '            "at_risk": 1 if quiet else 0,', RU + "StateTest.test_a_till_locked_at_lunch_with_its_day_open_is_no_contact_and_never_at_risk"),
    ("only a day before today is not closed", R, '        elif day and day["opened"].date() < today:', "        elif day:",
     RU + "StateTest.test_todays_day_open_in_touch_is_ok"),
    ("in touch with unsent sales says so", R, "        elif held:", "        elif False:",
     RU + "StateTest.test_in_touch_with_unsent_sales_says_so"),
    ("past the stale line is off", R, "        elif quiet and (age is None or age > STALE_S):", "        elif quiet and age is None:",
     RU + "StateTest.test_a_device_quiet_past_the_tills_stale_line_with_nothing_unsent_is_off"),
    ("the claim counts only while the till names the device", R,
     '    return till if till and (tills.get(till) or {}).get("hardware_id") == device.get("name") else ""',
     "    return till", RU + "StoreAndDayTest.test_a_till_moved_to_another_device_is_no_longer_the_old_devices"),
    ("the till it uses names its store", R,
     '    return ((tills.get(till) or {}).get("store") or "") or (profiles.get(device.get("outlet_profile") or "") or "")',
     '    return profiles.get(device.get("outlet_profile") or "") or ""',
     RU + "StoreAndDayTest.test_the_till_it_uses_names_its_store_before_the_profile_it_was_filed_under"),
    ("the newest day wins", R, '        if kept and kept["opened"] >= opened:', "        if kept:",
     RU + "StoreAndDayTest.test_a_queued_or_failed_closing_says_why_and_the_newest_day_wins"),
    ("a stuck closing says why", R, '            why[c["pos_opening_entry"]] = ', '            why["-"] = ',
     RU + "StoreAndDayTest.test_a_queued_or_failed_closing_says_why_and_the_newest_day_wins"),
    ("a live till's contact is not kept", R, '            "quiet_since": stamp(seen) if quiet else None,',
     '            "quiet_since": stamp(seen),', T + "PassTest.test_unsent_sales_with_no_contact_turn_the_row_at_risk_once"),
    ("an unchanged row is not written", R, "            if diff:\n", "            if True:\n",
     T + "PassTest.test_the_first_pass_makes_one_row_per_enrolled_device_and_the_next_writes_nothing"),
    ("a time to the second compares equal", R, "        return stamp(ta) == stamp(tb)", "        return ta == tb",
     RU + "PlanTest.test_a_time_kept_to_the_second_compares_equal_to_the_tills_microseconds"),
    ("a gone device loses its row", R, '    gone = [r.get("name") or dev for dev, r in kept.items() if dev not in new_rows]',
     "    gone = []", T + "PassTest.test_a_device_revoked_since_loses_its_row"),
    ("only enrolled devices are read", S, '[["status", "=", "Enrolled"]]', "[]",
     T + "PassTest.test_the_first_pass_makes_one_row_per_enrolled_device_and_the_next_writes_nothing"),
    ("only open submitted days are read", S, '[["docstatus", "=", 1], ["status", "=", "Open"]]', "[]",
     T + "PassTest.test_unsent_sales_and_an_open_day_reach_the_row_and_closed_days_do_not"),
    ("the site's own clock decides", S,
     '        now = datetime.datetime.fromtimestamp(self.now(), zone_of(got["zone"])).replace(tzinfo=None)',
     "        now = datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc).replace(tzinfo=None)",
     T + "PassTest.test_the_site_clock_decides_not_the_hostings"),
    ("one refused write does not stop the others", S, "                except TenantError as e:\n                    print(",
     "                except KeyError as e:\n                    print(", T + "PassTest.test_one_refused_write_does_not_stop_the_others"),
    ("the library copy needs its prefix", S, "        if self.app and not prefix:", "        if False:",
     T + "RoutesTest.test_the_library_copy_needs_its_prefix"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s71-canary-")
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
