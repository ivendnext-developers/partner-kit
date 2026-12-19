"""S71's rules: which state each till device is in, its store, its day, and what a pass writes.

    python3 -m unittest discover -s samples/s71_till_monitor/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tem  # noqa: E402

NOW = datetime.datetime(2026, 12, 14, 11, 0, 0)
TILLS = {"S1-T1": "Store 1", "S1-T2": "Store 1", "S2-T1": "Store 2"}
HOLDS = {"a": "S1-T1", "b": "S1-T2", "c": "S2-T1"}       # the device each till names (hardware_id)
PROFILES = {"Store 1 POS": "Store 1", "Store 2 POS": "Store 2"}


def ago(minutes):
    return (NOW - datetime.timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S.%f")


def dev(name, till="", minutes=1, held=0, profile="Store 1 POS", **more):
    return {"name": name, "device_label": name.title(), "claimed_terminal": till, "outlet_profile": profile,
            "last_contact": ago(minutes) if minutes is not None else None, "last_held_count": held,
            "last_held_at": ago(minutes or 0) if held else None, "last_held_by": "ana@chain.example.com" if held else None,
            **more}


def assess(devices, days=None, alerts=None, holds=None):
    names = {v: k for k, v in (holds or HOLDS).items()}
    tills = {t: {"store": s, "hardware_id": names.get(t, "")} for t, s in TILLS.items()}
    return tem.assess(devices, tills, PROFILES, days or {}, alerts or {}, NOW)


def opened(till, day_offset=0, name="POS-OPE-1", **more):
    start = (NOW + datetime.timedelta(days=day_offset)).replace(hour=8)
    return {"name": name, "custom_active_pos_terminal": till, "period_start_date": start.strftime("%Y-%m-%d %H:%M:%S"),
            "user": "ana@chain.example.com", **more}


class StateTest(unittest.TestCase):
    def test_a_till_in_touch_with_nothing_unsent_is_ok(self):
        r = assess([dev("a", "S1-T1", minutes=2)])["a"]
        self.assertEqual((r["attention"], r["severity"], r["at_risk"], r["quiet_since"]), (tem.OK, 6, 0, None))

    def test_unsent_sales_and_no_contact_for_an_hour_is_at_risk_whatever_the_store(self):
        r = assess([dev("c", "S2-T1", minutes=61, held=4)])["c"]
        self.assertEqual((r["attention"], r["severity"], r["at_risk"], r["held_sales"]), (tem.AT_RISK, 1, 1, 4))
        self.assertEqual((r["held_by"], r["quiet_since"]), ("ana@chain.example.com", ago(61)[:19]))

    def test_an_hour_is_the_line(self):
        self.assertEqual(assess([dev("a", "S1-T1", minutes=59, held=1)])["a"]["attention"], tem.UNSENT)

    def test_a_till_locked_at_lunch_with_its_day_open_is_no_contact_and_never_at_risk(self):
        days = tem.days_by_till([opened("S1-T1", 0)], [])
        rows = assess([dev("a", "S1-T1", minutes=90), dev("b", "S1-T2", minutes=1)], days)
        self.assertEqual((rows["a"]["attention"], rows["a"]["at_risk"]), (tem.NO_CONTACT, 0))

    def test_staggered_closing_raises_nothing(self):
        rows = assess([dev("a", "S1-T1", minutes=65), dev("b", "S1-T2", minutes=35)])
        self.assertEqual([rows[k]["attention"] for k in "ab"], [tem.NO_CONTACT, tem.OK])
        self.assertFalse(any(r["at_risk"] for r in rows.values()))

    def test_a_device_quiet_past_the_tills_stale_line_with_nothing_unsent_is_off(self):
        self.assertEqual(assess([dev("a", "S1-T1", minutes=3 * 1440 + 1)])["a"]["attention"], tem.OFF)
        self.assertEqual(assess([dev("a", "S1-T1", minutes=3 * 1440 - 1)])["a"]["attention"], tem.NO_CONTACT)
        self.assertEqual(assess([dev("a", "S1-T1", minutes=10 * 1440, held=1)])["a"]["attention"], tem.AT_RISK)

    def test_in_touch_with_yesterdays_day_open_is_day_not_closed_and_quiet_too(self):
        days = tem.days_by_till([opened("S1-T1", -1)], [])
        for minutes in (1, 300):
            r = assess([dev("a", "S1-T1", minutes=minutes)], days)["a"]
            self.assertEqual((r["attention"], r["severity"], r["at_risk"]), (tem.DAY_OPEN, 2, 0))
        self.assertEqual(r["why_not_closed"], "Still open")

    def test_todays_day_open_in_touch_is_ok(self):
        days = tem.days_by_till([opened("S1-T1", 0)], [])
        self.assertEqual(assess([dev("a", "S1-T1", minutes=1)], days)["a"]["attention"], tem.OK)

    def test_in_touch_with_unsent_sales_says_so(self):
        r = assess([dev("a", "S1-T1", minutes=1, held=2)])["a"]
        self.assertEqual((r["attention"], r["at_risk"]), (tem.UNSENT, 0))

    def test_a_device_that_never_reached_the_site_is_off(self):
        r = assess([dev("a", "S1-T1", minutes=None)])["a"]
        self.assertEqual((r["attention"], r["quiet_since"]), (tem.OFF, None))


class StoreAndDayTest(unittest.TestCase):
    def test_the_till_it_uses_names_its_store_before_the_profile_it_was_filed_under(self):
        r = assess([dev("c", "S2-T1", profile="Store 1 POS")])["c"]
        self.assertEqual(r["store"], "Store 2")

    def test_a_till_moved_to_another_device_is_no_longer_the_old_devices(self):
        days = tem.days_by_till([opened("S1-T1", -1)], [])
        rows = assess([dev("a", "S1-T1", minutes=120, profile="Store 2 POS"), dev("z", "S1-T1", minutes=1)], days,
                      holds={"z": "S1-T1"})
        self.assertEqual((rows["a"]["till"], rows["a"]["day"], rows["a"]["store"], rows["a"]["attention"]),
                         (None, None, "Store 2", tem.NO_CONTACT))
        self.assertEqual((rows["z"]["till"], rows["z"]["attention"]), ("S1-T1", tem.DAY_OPEN))

    def test_a_device_holding_no_till_takes_its_profiles_store(self):
        r = assess([dev("a", "", profile="Store 2 POS")])["a"]
        self.assertEqual((r["store"], r["till"]), ("Store 2", None))

    def test_the_store_person_is_copied_onto_the_row(self):
        r = assess([dev("a", "S1-T1")], alerts={"Store 1": "mgr@chain.example.com"})["a"]
        self.assertEqual(r["alerts_to"], "mgr@chain.example.com")

    def test_a_queued_or_failed_closing_says_why_and_the_newest_day_wins(self):
        days = tem.days_by_till([opened("S1-T1", -2, "OPE-OLD"), opened("S1-T1", -1, "OPE-NEW")],
                                [{"name": "CLO-9", "status": "Failed", "pos_opening_entry": "OPE-NEW"}])
        self.assertEqual((days["S1-T1"]["day"], days["S1-T1"]["why"]), ("OPE-NEW", "Closing failed: CLO-9"))

    def test_a_day_belongs_to_the_till_it_started_on_when_no_till_is_active(self):
        o = opened("", -1)
        o["custom_shift_start_on_terminal"] = "S1-T2"
        self.assertIn("S1-T2", tem.days_by_till([o], []))


class HandheldTest(unittest.TestCase):
    """0.2: iVendNext Handheld's own device record, on Handheld's own line (14 days), its unsent work counted only once
    it reported a count."""

    def hh(self, name="hh1", days=1, held=None, store="Store 1", **more):
        return {"name": name, "device_label": name.upper(), "warehouse": store,
                "last_contact": ago(days * 1440) if days is not None else None,
                "held_count": held or 0, "held_count_at": ago(days * 1440) if held is not None else None, **more}

    def one(self, d):
        (row,) = tem.assess_handhelds([d], {"Store 1": "mgr1@chain.example.com"}, NOW).values()
        return row

    def test_a_handheld_quiet_for_days_is_fine_and_past_fourteen_is_no_contact(self):
        self.assertEqual(self.one(self.hh(days=13))["attention"], tem.OK)       # it reports at start and reconnect only
        r = self.one(self.hh(days=15))
        self.assertEqual((r["attention"], r["kind"], r["device"], r["till"]), (tem.NO_CONTACT, tem.HANDHELD, "HH-hh1", None))
        self.assertEqual(self.one(self.hh(days=None))["attention"], tem.NO_CONTACT)    # never in touch

    def test_unsent_work_counts_only_once_reported(self):
        r = self.one(self.hh(days=1, held=3))
        self.assertEqual((r["attention"], r["held_sales"], r["at_risk"]), (tem.UNSENT, 3, 0))
        self.assertEqual(self.one(self.hh(days=1, held=None, held_count=5))["attention"], tem.OK)   # never reported: not 5
        r = self.one(self.hh(days=20, held=2))
        self.assertEqual((r["attention"], r["at_risk"], r["alerts_to"]), (tem.AT_RISK, 1, "mgr1@chain.example.com"))

    def test_a_handheld_is_never_off_and_has_no_day(self):
        r = self.one(self.hh(days=400))
        self.assertEqual((r["attention"], r["day"], r["held_by"]), (tem.NO_CONTACT, None, None))

    def test_a_till_row_says_till_and_a_0_1_row_without_kind_is_never_changed_by_it(self):
        (row,) = assess([dev("a", "S1-T1")]).values()
        self.assertEqual(row["kind"], tem.TILL)
        kept = {k: v for k, v in row.items() if k != "kind"}            # a site still on 0.1 keeps no kind
        self.assertEqual(tem.changes(kept, row), {})


class PlanTest(unittest.TestCase):
    def test_an_unchanged_row_is_not_written(self):
        rows = assess([dev("a", "S1-T1", minutes=5)])
        kept = [dict(rows["a"], name="a", severity="6", held_sales=0, at_risk=0)]   # as the record API returns it
        self.assertEqual(tem.plan(kept, rows), ([], [], []))

    def test_a_change_writes_only_its_fields_and_a_gone_device_loses_its_row(self):
        old = assess([dev("a", "S1-T1", minutes=5), dev("b", "S1-T2", minutes=5)])
        kept = [dict(r, name=k) for k, r in old.items()]
        new = assess([dev("a", "S1-T1", minutes=5, held=3)])
        make, write, gone = tem.plan(kept, new)
        self.assertEqual(make, [])
        self.assertEqual(write[0][0], "a")
        self.assertEqual(set(write[0][1]), {"attention", "severity", "held_sales", "held_reported_at", "held_by"})
        self.assertEqual(gone, ["b"])

    def test_a_new_device_gets_a_row(self):
        make, write, gone = tem.plan([], assess([dev("a", "S1-T1")]))
        self.assertEqual(([m["device"] for m in make], write, gone), (["a"], [], []))

    def test_a_time_kept_to_the_second_compares_equal_to_the_tills_microseconds(self):
        self.assertTrue(tem._same("2026-12-14 10:59:00", "2026-12-14 10:59:00.483000"))
        self.assertFalse(tem._same("2026-12-14 10:59:00", "2026-12-14 10:59:01"))
        self.assertTrue(tem._same(None, ""))
        self.assertTrue(tem._same(0, None))

    def test_the_names_follow_the_prefix(self):
        tem.use_prefix("IVENDNEXT TEM")
        try:
            self.assertEqual((tem.STATUS, tem.IT, tem.field("alerts_to")),
                             ("IVENDNEXT TEM Till status", "IVENDNEXT TEM IT", "ivendnext_tem_alerts_to"))
        finally:
            tem.use_prefix("PP TEM")


class GoneStoreTest(unittest.TestCase):
    def test_a_store_the_site_no_longer_has_is_dropped_with_its_person(self):
        rows = {"a": {"device": "a", "store": "Store 1", "alerts_to": "m@x"},
                "b": {"device": "b", "store": "Closed", "alerts_to": "n@x"},
                "c": {"device": "c", "store": None, "alerts_to": None}}
        self.assertEqual(tem.drop_gone_stores(rows, {"Store 1"}), ["b"])
        self.assertEqual([(r["store"], r["alerts_to"]) for r in rows.values()],
                         [("Store 1", "m@x"), (None, None), (None, None)])


if __name__ == "__main__":
    unittest.main()
