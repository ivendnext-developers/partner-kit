"""S79's core rules: the activity a night works out, what it writes, a segment's conditions as filters, consent, the
members kept, Count's words and the press's checks.

    python3 -m unittest discover -s samples/s79_customer_segments/tests -p 'test_*.py'
"""

import base64
import datetime
import hashlib
import hmac
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from standin import seg  # noqa: E402

TODAY = datetime.date(2026, 12, 16)


def sale(c, till, n, net, last):
    return {"customer": c, "pos_profile": till, "sale_count": n, "net_total": net, "last_day": last}


class ActivityTest(unittest.TestCase):
    def setUp(self):
        seg.use_prefix("PP SEG")

    def test_visits_and_spend_by_period_returns_off_the_spend_never_a_visit(self):
        got = seg.activity({365: [sale("C1", "Till A", 5, 500.0, "2026-12-10"), sale("C1", "Till B", 2, 80.0, "2026-06-01")],
                            90: [sale("C1", "Till A", 3, 300.0, "2026-12-10")]},
                           {365: [{"customer": "C1", "net_total": -50.0}], 90: [{"customer": "C1", "net_total": -20.0}]},
                           {"Till A": "Store A", "Till B": "Store B"})
        self.assertEqual(got["C1"], {"last_visit": "2026-12-10", "home_store": "Store A", "visits_90": 3,
                                     "visits_365": 7, "spend_90": 280.0, "spend_365": 530.0})

    def test_a_return_in_90_days_comes_off_a_customer_with_no_sale_in_90_days(self):
        got = seg.activity({365: [sale("C1", "Till A", 2, 100.0, "2026-06-01")], 90: []},
                           {90: [{"customer": "C1", "net_total": -30.0}], 365: [{"customer": "C1", "net_total": -30.0}]},
                           {"Till A": "Store A"})
        self.assertEqual((got["C1"]["visits_90"], got["C1"]["spend_90"], got["C1"]["spend_365"]), (0, -30.0, 70.0))

    def test_the_home_store_is_the_most_visited_and_a_tie_goes_to_the_latest_visit(self):
        tills = {"Till A": "Store A", "Till A2": "Store A", "Till B": "Store B"}
        got = seg.activity({365: [sale("C1", "Till A", 2, 1, "2026-01-01"), sale("C1", "Till A2", 1, 1, "2026-02-01"),
                                  sale("C1", "Till B", 3, 1, "2026-12-01"),
                                  sale("C2", "Till A", 2, 1, "2026-03-01"), sale("C2", "Till B", 2, 1, "2026-04-01")]},
                           {}, tills)
        self.assertEqual((got["C1"]["home_store"], got["C2"]["home_store"]), ("Store B", "Store B"))
        got = seg.activity({365: [sale("C1", "Till A", 2, 1, "2026-01-01"), sale("C1", "Till A2", 2, 1, "2026-02-01"),
                                  sale("C1", "Till B", 3, 1, "2026-12-01")]}, {}, tills)
        self.assertEqual(got["C1"]["home_store"], "Store A")          # two tills of one store add up

    def test_a_new_customer_is_inserted_a_changed_one_only_its_changes_an_unchanged_one_nothing(self):
        worked = {"C1": {"last_visit": "2026-12-10", "home_store": "Store A", "visits_90": 3, "visits_365": 7,
                         "spend_90": 280.0, "spend_365": 530.0},
                  "C2": {"last_visit": "2026-11-01", "home_store": "Store B", "visits_90": 1, "visits_365": 1,
                         "spend_90": 10.0, "spend_365": 10.0}}
        existing = [{"name": "A-2", "customer": "C2", "customer_group": "Individual", "home_store": "Store B",
                     "last_visit": "2026-11-01", "visits_90": "1", "visits_365": 1, "spend_90": 10, "spend_365": "10.0"}]
        customers = {c: {"customer_group": "Individual"} for c in ("C1", "C2")}
        ins, upd, dele, kept = seg.plan_activity(worked, existing, customers, TODAY)
        self.assertEqual([i["customer"] for i in ins], ["C1"])
        self.assertEqual((ins[0]["customer_group"], ins[0]["worked_out_on"]), ("Individual", "2026-12-16"))
        self.assertEqual((upd, dele, kept), ([], [], {"C1", "C2"}))
        customers["C2"] = {"customer_group": "Gold"}
        _, upd, _, _ = seg.plan_activity(worked, existing, customers, TODAY)
        self.assertEqual(upd, [("A-2", {"customer_group": "Gold", "worked_out_on": "2026-12-16"})])

    def test_no_sale_in_the_year_keeps_the_last_visit_and_store_with_counts_at_0(self):
        existing = [{"name": "A-1", "customer": "C1", "customer_group": "Individual", "home_store": "Store A",
                     "last_visit": "2025-11-01", "visits_90": 0, "visits_365": 2, "spend_90": 0, "spend_365": 40}]
        _, upd, _, kept = seg.plan_activity({}, existing, {"C1": {"customer_group": "Individual"}}, TODAY)
        self.assertEqual(upd, [("A-1", {"visits_365": 0, "spend_365": 0.0, "worked_out_on": "2026-12-16"})])
        self.assertEqual(kept, {"C1"})

    def test_an_erased_or_gone_customer_and_a_second_row_of_one_customer_are_deleted(self):
        existing = [{"name": "A-1", "customer": "C1"}, {"name": "A-2", "customer": "C2"}, {"name": "A-3", "customer": "C3"},
                    {"name": "A-4", "customer": "C3"}]
        worked = {"C1": {"last_visit": "2026-12-01"}}
        _, _, dele, kept = seg.plan_activity(worked, existing, {"C1": {"disabled": 1}, "C3": {}}, TODAY)
        self.assertEqual(sorted(dele), ["A-1", "A-2", "A-4"])
        self.assertEqual(kept, {"C3"})

    def test_each_night_a_member_of_an_erased_customer_or_a_second_member_goes_a_changed_customer_is_saved_again(self):
        members = [{"name": "M1", "segment": "S", "customer": "C1", "modified": "2026-12-01 00:00:00"},
                   {"name": "M2", "segment": "S", "customer": "C1", "modified": "2026-12-01 00:00:00"},
                   {"name": "M3", "segment": "T", "customer": "C1", "modified": "2026-12-15 00:00:00"},
                   {"name": "M4", "segment": "S", "customer": "C9", "modified": "2026-12-01 00:00:00"}]
        dele, saves = seg.plan_refresh(members, {"C1": {"modified": "2026-12-10 09:00:00"}}, {"C1"})
        self.assertEqual(dele, ["M2", "M4"])
        self.assertEqual(saves, [("M1", {"customer": "C1"})])

    def test_the_night_runs_from_2am_once_a_day_and_at_once_on_a_new_site(self):
        at = lambda d, h: datetime.datetime(2026, 12, d, h)  # noqa: E731
        self.assertTrue(seg.night_due({"worked_out_on": None}, at(16, 13)))
        self.assertFalse(seg.night_due({"worked_out_on": "2026-12-16"}, at(16, 13)))
        self.assertFalse(seg.night_due({"worked_out_on": "2026-12-15"}, at(16, 1)))
        self.assertTrue(seg.night_due({"worked_out_on": "2026-12-15"}, at(16, 2)))


class SegmentTest(unittest.TestCase):
    def setUp(self):
        seg.use_prefix("PP SEG")

    def test_each_ticked_condition_is_a_filter_and_an_unticked_one_none(self):
        s = {"by_last_visit": 1, "last_visit_min_days": 60, "last_visit_max_days": 180,
             "by_visits": 1, "visits_period": "365 days", "visits_min": 6, "visits_max": 0,
             "by_spend": 1, "spend_period": "90 days", "spend_min": "100", "spend_max": "500.5",
             "home_stores": [{"store": "Store B"}, {"store": "Store A"}], "customer_groups": [{"customer_group": "Gold"}]}
        self.assertEqual(seg.filters_of(s, TODAY), [
            ["last_visit", "is", "set"], ["last_visit", "<=", "2026-10-17"], ["last_visit", ">=", "2026-06-19"],
            ["visits_365", ">=", 6], ["spend_90", ">=", 100.0], ["spend_90", "<=", 500.5],
            ["home_store", "in", ["Store A", "Store B"]], ["customer_group", "in", ["Gold"]]])
        self.assertEqual(seg.filters_of(dict(s, by_last_visit=0, by_visits="0", by_spend=None, home_stores=[],
                                             customer_groups=[]), TODAY), [["last_visit", "is", "set"]])

    def test_a_period_is_90_or_365_days_and_anything_else_the_year(self):
        self.assertEqual([seg.period_of(v) for v in ("90 days", "365 days", "", None, "30 days", "x")],
                         [90, 365, 365, 365, 365, 365])

    def test_the_newest_consent_decides_a_blank_channel_takes_any_and_no_consent_needed_is_everyone(self):
        purpose = {"name": "Offers", "needs_no_consent": 0}
        rows = [{"customer": "C1", "channel": "SMS", "status": "Withdrawn"}, {"customer": "C1", "channel": "SMS", "status": "Given"},
                {"customer": "C2", "channel": "Email", "status": "Given"}, {"customer": "C3", "channel": "SMS", "status": "Withdrawn"},
                {"customer": "C3", "channel": "Email", "status": "Given"}]
        self.assertEqual(seg.consented(purpose, rows), {"C2", "C3"})
        self.assertIsNone(seg.consented({"name": "Service", "needs_no_consent": 1}, rows))

    def test_the_copied_rule_answers_as_s69s_own(self):
        s69 = os.path.join(HERE, "..", "..", "s69_consent")
        if not os.path.isdir(s69):
            self.skipTest("S69 is not beside this copy")
        sys.path.insert(0, s69)
        try:
            import ask  # noqa: PLC0415
        finally:
            sys.path.remove(s69)
        cases = [(None, []), ({"needs_no_consent": 1}, []), ({"needs_no_consent": 0}, []),
                 ({"needs_no_consent": 0}, [{"status": "Given"}]), ({"needs_no_consent": 0}, [{"status": "Withdrawn"}])]
        for p, c in cases:
            self.assertEqual(seg.answer(p, c), ask.answer(p, c))

    def test_members_are_kept_equal_to_who_fits_and_a_second_member_goes(self):
        have = [{"name": "M1", "customer": "C1"}, {"name": "M2", "customer": "C2"}, {"name": "M3", "customer": "C1"}]
        self.assertEqual(seg.plan_members({"C1", "C3"}, have), (["C3"], ["M2", "M3"]))

    def test_the_segment_is_written_only_when_what_it_shows_changed(self):
        doc = {"size_now": 4, "still_to_come": 0, "note": ""}
        self.assertEqual(seg.segment_change(doc, 4, 0, "", "t"), {})
        self.assertEqual(seg.segment_change(doc, 5, 0, "", "t"), {"size_now": 5, "refreshed_at": "t"})
        self.assertEqual(seg.segment_change({}, 0, 0, "", "t"), {})
        self.assertEqual(seg.segment_change(doc, 4, 0, "", "t", moved=True), {"refreshed_at": "t"})   # one in, one out


class PressTest(unittest.TestCase):
    def setUp(self):
        seg.use_prefix("PP SEG")

    def test_a_press_is_the_retailers_only_with_its_secret_and_a_fresh_time(self):
        raw, now = b'{"a":1}', 1_800_000_000
        sig = base64.b64encode(hmac.new(b"s", f"{now}.".encode() + raw, hashlib.sha256).digest()).decode()
        self.assertEqual(seg.verify(str(now), sig, raw, "s", now), "")
        self.assertNotEqual(seg.verify(str(now), sig, raw, "t", now), "")
        old = base64.b64encode(hmac.new(b"s", f"{now - 301}.".encode() + raw, hashlib.sha256).digest()).decode()
        self.assertEqual(seg.verify(str(now - 301), old, raw, "s", now - 301), "")
        self.assertNotEqual(seg.verify(str(now - 301), old, raw, "s", now), "")
        self.assertNotEqual(seg.verify(None, sig, raw, "s", now), "")

    def test_one_customer_segment_a_press(self):
        body = lambda recs: {"point": "desk_action/1", "context": {"v": 1, "records": recs}}  # noqa: E731
        self.assertEqual(seg.segment_of_press(body([{"doctype": seg.SEGMENT, "name": "Lapsing"}])), "Lapsing")
        for bad in (body([]), body([{"doctype": "Customer", "name": "C1"}]), {"point": "x"},
                    body([{"doctype": seg.SEGMENT, "name": "A"}, {"doctype": seg.SEGMENT, "name": "B"}])):
            with self.assertRaises(ValueError):
                seg.segment_of_press(bad)

    def test_counts_words(self):
        self.assertEqual(seg.count_words("Lapsing", 1234, {}, "2026-12-16"),
                         "1,234 customers fit Lapsing now. Figures as of 2026-12-16.")
        self.assertEqual(seg.count_words("L", 1, {}, "2026-12-16 02:00:00"), "1 customer fits L now. Figures as of 2026-12-16.")
        w = seg.count_words("L", 0, {"by_visits": 1, "visits_min": 6, "visits_max": 2, "by_spend": 1, "spend_min": 5,
                                     "spend_max": 0}, "2026-12-16")
        self.assertIn("Check visits: its 'at most' is below its 'at least'.", w)
        self.assertNotIn("net spend", w)
        w = seg.count_words("L", 0, {"consent_purpose": "Offers"}, None)
        self.assertIn("Before consent", w)
        self.assertIn("press again in an hour", w)


if __name__ == "__main__":
    unittest.main()
