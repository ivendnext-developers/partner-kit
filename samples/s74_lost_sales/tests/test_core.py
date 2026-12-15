"""S74's pure core: the week and the period, the stores and their tills, the count by week and item, the lines with their
stock, the words, and the press's own checks.

    python3 -m unittest discover -s samples/s74_lost_sales/tests -p 'test_*.py'
"""

import base64
import datetime
import hashlib
import hmac
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import lsr  # noqa: E402

D = datetime.date
SUN, MON = lsr.DAYS["Sunday"], lsr.DAYS["Monday"]
TODAY = D(2026, 12, 16)                       # a Wednesday
START, END = D(2026, 11, 15), D(2026, 12, 12)  # the last four whole weeks, Sunday to Saturday


class Week(unittest.TestCase):
    def test_the_first_day_is_the_sites_and_sunday_when_unset(self):
        self.assertEqual(lsr.first_weekday("Monday"), 0)
        self.assertEqual(lsr.first_weekday("saturday"), 5)
        self.assertEqual(lsr.first_weekday(""), SUN)
        self.assertEqual(lsr.first_weekday(None), SUN)
        self.assertEqual(lsr.first_weekday("Someday"), SUN)

    def test_a_day_falls_in_the_week_that_starts_on_the_first_day(self):
        self.assertEqual(lsr.week_of(TODAY, SUN), D(2026, 12, 13))
        self.assertEqual(lsr.week_of(TODAY, MON), D(2026, 12, 14))
        self.assertEqual(lsr.week_of(D(2026, 12, 13), SUN), D(2026, 12, 13))     # the first day is its own week's
        self.assertEqual(lsr.week_of(D(2026, 12, 13), MON), D(2026, 12, 7))      # a Sunday ends a Monday week


class Period(unittest.TestCase):
    def test_blank_dates_are_the_last_four_whole_weeks(self):
        self.assertEqual(lsr.period({"name": "R"}, TODAY, SUN), (START, END))
        self.assertEqual(lsr.period({"name": "R"}, TODAY, MON), (D(2026, 11, 16), D(2026, 12, 13)))

    def test_a_blank_from_is_four_weeks_up_to_tos_week_and_a_blank_to_is_last_weeks_end(self):
        self.assertEqual(lsr.period({"to_date": "2026-12-05"}, TODAY, SUN), (D(2026, 11, 8), D(2026, 12, 5)))
        self.assertEqual(lsr.period({"from_date": "2026-11-29"}, TODAY, SUN), (D(2026, 11, 29), END))

    def test_given_dates_are_whole_weeks_so_no_run_writes_part_of_a_week(self):
        self.assertEqual(lsr.period({"from_date": "2026-12-01", "to_date": "2026-12-03"}, TODAY, SUN),
                         (D(2026, 11, 29), D(2026, 12, 5)))
        self.assertEqual(lsr.period({"from_date": "2026-12-01", "to_date": "2026-12-03"}, TODAY, MON),
                         (D(2026, 11, 30), D(2026, 12, 6)))
        self.assertEqual(lsr.period({"to_date": "2026-12-16"}, TODAY, SUN), (D(2026, 11, 22), D(2026, 12, 19)))   # this week, whole

    def test_from_after_to_or_a_date_it_cannot_read_says_what_to_fix(self):
        self.assertIn("From is after To", lsr.period({"name": "R", "from_date": "2026-12-05", "to_date": "2026-12-01"},
                                                     TODAY, SUN))
        self.assertIn("cannot be read", lsr.period({"name": "R", "from_date": "soon"}, TODAY, SUN))


class Stores(unittest.TestCase):
    WAREHOUSES = [{"name": "A", "is_group": 0}, {"name": "B", "custom_is_retail_store": 1},
                  {"name": "Depot"}, {"name": "Closed", "disabled": 1, "custom_is_retail_store": 1},
                  {"name": "Group", "is_group": 1, "custom_is_retail_store": 1}, {"name": "Old"}]
    PROFILES = [{"name": "A-1", "warehouse": "A"}, {"name": "A-2", "warehouse": "A", "disabled": 1},
                {"name": "O-1", "warehouse": "Old", "disabled": 1}, {"name": "X-1", "warehouse": "Closed"}]

    def test_a_store_is_marked_or_sold_from_by_an_enabled_till_and_never_disabled_or_a_group(self):
        self.assertEqual(lsr.stores_of(self.WAREHOUSES, self.PROFILES), ["A", "B"])

    def test_a_stores_tills_are_every_profile_that_sells_from_it_a_disabled_one_too(self):
        self.assertEqual(lsr.tills_of("A", self.PROFILES), ["A-1", "A-2"])
        self.assertEqual(lsr.tills_of("B", self.PROFILES), [])


class Count(unittest.TestCase):
    SALES = [{"posting_date": "2026-11-15", "item_code": "TV", "taps": 2},     # the period's first day
             {"posting_date": "2026-11-21", "item_code": "TV", "taps": 1},     # the same week's last day
             {"posting_date": "2026-11-22", "item_code": "TV", "taps": 3},     # the next week
             {"posting_date": "2026-11-22", "item_code": None, "taps": 7},     # sales with no tap (the table is joined)
             {"posting_date": "2026-11-14", "item_code": "TV", "taps": 9},     # before the period
             {"posting_date": "2026-12-13", "item_code": "TV", "taps": 9},     # after it
             {"posting_date": "2026-11-23", "item_code": "Radio", "taps": "0"}]
    DAYS_ = [{"posting_date": "2026-11-16", "item_code": "TV", "taps": 1},
             {"posting_date": "2026-11-23", "item_code": "Radio", "taps": 2}]

    def test_taps_by_week_and_item_the_days_counted_apart_and_nothing_outside_the_period(self):
        got = lsr.count(self.SALES, self.DAYS_, SUN, START, END)
        self.assertEqual(got, {(D(2026, 11, 15), "TV"): [4, 1], (D(2026, 11, 22), "TV"): [3, 0],
                               (D(2026, 11, 22), "Radio"): [2, 2]})

    def test_the_week_follows_the_first_day(self):
        got = lsr.count(self.SALES[:3], [], MON, START, END)
        self.assertEqual(got, {(D(2026, 11, 9), "TV"): [2, 0], (D(2026, 11, 16), "TV"): [4, 0]})


class Lines(unittest.TestCase):
    COUNTS = {(D(2026, 11, 22), "TV"): [3, 0], (D(2026, 11, 15), "Radio"): [1, 1], (D(2026, 11, 15), "TV"): [4, 1],
              (D(2026, 11, 15), "Lamp"): [4, 0]}
    ITEMS = [{"name": "TV", "item_name": "Television 55in", "item_group": "Screens"}, {"name": "Radio", "item_name": "Radio"}]
    BINS = [{"item_code": "TV", "actual_qty": 0, "ordered_qty": 5, "indented_qty": 2},
            {"item_code": "Radio", "actual_qty": 3.0, "ordered_qty": None, "indented_qty": 0},
            {"item_code": "Lamp", "actual_qty": -1}]

    def test_by_week_then_most_asked_then_the_item_with_the_stores_stock(self):
        got = lsr.lines("LSR-1", "A", self.COUNTS, self.ITEMS, self.BINS)
        self.assertEqual([(x["week"], x["item"], x["times_asked"]) for x in got],
                         [("2026-11-15", "Lamp", 4), ("2026-11-15", "TV", 4), ("2026-11-15", "Radio", 1),
                          ("2026-11-22", "TV", 3)])
        tv = got[1]
        self.assertEqual(tv, {"run": "LSR-1", "store": "A", "week": "2026-11-15", "item": "TV", "item_name": "Television 55in",
                              "item_group": "Screens", "times_asked": 4, "no_sale_open": 1, "on_hand": 0.0,
                              "on_order": 5.0, "requested": 2.0, "none_here": 1})

    def test_none_here_when_on_hand_is_zero_or_less_or_the_store_has_no_stock_record(self):
        got = {x["item"]: x for x in lsr.lines("LSR-1", "A", self.COUNTS, self.ITEMS, self.BINS)}
        self.assertEqual((got["Radio"]["none_here"], got["Radio"]["on_hand"], got["Radio"]["on_order"]), (0, 3.0, 0.0))
        self.assertEqual(got["Lamp"]["none_here"], 1)                 # below zero
        none = lsr.lines("LSR-1", "A", {(D(2026, 11, 15), "Gone"): [1, 0]}, [], [])
        self.assertEqual((none[0]["none_here"], none[0]["item_name"], none[0]["item_group"]), (1, "Gone", None))


class Words(unittest.TestCase):
    def test_left_and_done(self):
        self.assertEqual(lsr.left_words(1, 3), "1 of 3 stores worked out; 2 left. The rest are worked out within 15 "
                                               "minutes, or press again.")
        self.assertEqual(lsr.done_words(2, {"line_count": 4, "tap_count": 1200, "day_count": "3"}, START, END),
                         "Done: 2 stores, 4 lines, asked 1,200 times (3 with no sale open), 2026-11-15 to 2026-12-12. "
                         "Open Lost sales by store and week.")
        self.assertIn("No Not today was tapped", lsr.done_words(1, {}, START, END))

    def test_chunks_keep_each_request_line_small(self):
        codes = [f"ITEM-{i:05d}" for i in range(500)]
        parts = lsr.chunks(codes)
        self.assertEqual([c for p in parts for c in p], codes)
        self.assertTrue(len(parts) > 1 and all(len(str(p)) <= lsr.CHUNK_BYTES + 20 for p in parts))
        self.assertEqual(lsr.chunks([]), [])


class Press(unittest.TestCase):
    def test_every_answer_fits_the_extension_points_words(self):
        m = lsr.message("x" * 400, "warning")
        self.assertEqual(len(m["message"]["body"]), 280)
        self.assertTrue(m["refresh"])

    def test_the_signature_and_its_time(self):
        raw, ts = b'{"a":1}', "1000"
        sig = base64.b64encode(hmac.new(b"s", ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        self.assertEqual(lsr.verify(ts, sig, raw, "s", now=1000), "")
        self.assertNotEqual(lsr.verify(ts, sig, raw, "t", now=1000), "")
        self.assertNotEqual(lsr.verify(ts, sig, raw, "s", now=1000 + lsr.SKEW_S + 1), "")


if __name__ == "__main__":
    unittest.main()
