"""S68 0.8: each store's share in the last two whole weeks, the gap where a period ends, and a note's words. Every share is worked out by hand here.

    python3 -m unittest discover -s samples/s68_daily_flash/tests -p 'test_*.py'
"""

import datetime
import unittest

import test_notes as N
import test_periods as P  # sets the paths
import test_weeks as W
import fls
import periods
from test_core import A, B, CO

D = datetime.date
DAY = datetime.timedelta(days=1)
W1, W2 = D(2026, 11, 23), D(2026, 11, 30)       # the pass's day is Thursday 10 December 2026: the last two whole weeks begin on these Mondays


class TwoWeeks(unittest.TestCase):
    flash, target, record, lines, season = (getattr(P.Periods, n) for n in ("flash", "target", "record", "lines", "season"))
    starts, work, weeks, day = (getattr(W.Weeks, n) for n in ("starts", "work", "weeks", "day"))
    note, read = N.Notes.note, N.Notes.read

    def setUp(self):
        W.Weeks.setUp(self)
        self.updated()

    def updated(self):
        self.s.numbers = {fls.PERIOD: {"stores_behind": 0, "at_rate": 0.0, "target": 0.0, "last_year": 0.0, "two_weeks": None}, fls.NOTE: {"then_words": None, "now_words": None}}
        for r in self.s.t.get(fls.PERIOD, {}).values():
            r.setdefault("two_weeks", None)
        for r in self.s.t.get(fls.NOTE, {}).values():
            r.setdefault("then_words", None)
            r.setdefault("now_words", None)

    def two(self, name=P.MONTH):
        return {"": self.record(name)["two_weeks"], **dict(self.lines("two_weeks", name=name))}

    def falling_and_rising(self):
        self.day(W1, (A, 900.0, 1000.0), (B, 400.0, 500.0))
        self.day(W2, (A, 700.0, 1000.0), (B, 550.0, 500.0))
        self.day(D(2026, 12, 8), (A, 100.0, 1000.0), (B, 500.0, 500.0))      # this week, still running: in neither

    def test_t1_a_store_that_falls_and_one_that_rises_on_the_month_and_the_season(self):
        self.falling_and_rising()
        season = self.season("Winter", "2026-11-01", "2027-01-31")
        self.work()
        want = {"": "86.7%, then 83.3%", A: "90.0%, then 70.0%", B: "80.0%, then 110.0%"}
        self.assertEqual((self.two(), self.two(season)), (want, want))
        self.assertIn(" Of target in the last two whole weeks: 86.7% in the week of 23 Nov 2026, 83.3% in the week of 30 Nov 2026.", self.record()["summary"])
        self.assertEqual(self.work(), {"made": 0, "written": 0})

    def test_t2_they_are_the_weeks_own_figures(self):
        self.falling_and_rising()
        self.work()
        for i, n in enumerate((f"Week of 23 Nov 2026-{CO}", f"Week of 30 Nov 2026-{CO}")):
            self.assertEqual(dict(self.lines("vs_target", name=n)), {k: v.split(", then ")[i] for k, v in self.two().items() if k})

    def test_t3_a_period_that_is_over_reads_the_weeks_that_ended_in_it(self):
        self.falling_and_rising()
        self.day(D(2026, 11, 16), (A, 950.0, 1000.0))
        old = self.season("November", "2026-11-01", "2026-11-30")            # Monday the 30th is in a week that ends in December
        self.work()
        self.assertEqual(self.two(old), {"": "95.0%, then 86.7%", A: "95.0%, then 90.0%", B: "none, then 80.0%"})
        self.assertEqual(self.two(f"Week of 23 Nov 2026-{CO}")[A], "95.0%, then 90.0%")      # a week too: the one before it, and itself

    def test_t4_a_week_the_app_holds_no_record_of_and_a_season_not_begun(self):
        self.day(W2, (A, 700.0, 1000.0))
        self.day(D(2026, 12, 8), (A, 100.0, 1000.0))
        self.target(D(2027, 1, 4), A, 1000.0)
        spring = self.season("Spring", "2027-01-01", "2027-03-31")
        self.work()
        self.assertEqual((self.two()[A], self.two(spring)), ("none, then 70.0%", {"": "None", A: "None"}))
        self.assertNotIn("whole weeks", self.record(spring)["summary"])
        self.assertIn(" Of target in the last two whole weeks: none in the week of 23 Nov 2026, 70.0% in the week of 30 Nov 2026.", self.record()["summary"])

    def test_t5_fewer_than_two_whole_weeks_gone(self):
        self.day(D(2026, 12, 8), (A, 100.0, 1000.0))                          # the app's first days: no whole week yet
        self.work()
        self.assertEqual(self.two(), {"": "None", A: "None"})
        self.assertEqual(self.work(), {"made": 0, "written": 0})             # and it is not worked out for that again
        self.work(D(2026, 12, 15))
        self.assertEqual(self.two(), {"": "none, then 10.0%", A: "none, then 10.0%"})

    def test_t6_shut_for_a_week_with_its_targets_with_them_at_0_and_a_store_with_none(self):
        self.day(W1, (A, 900.0, 1000.0), (B, 0, 500.0), (P.C, 40.0, 0))
        self.day(W2, (A, 700.0, 1000.0), (B, 550.0, 500.0), (P.C, 50.0, 0))
        self.day(D(2026, 12, 8), (A, 1.0, 1000.0), (B, 1.0, 500.0), (P.C, 1.0, 0))
        self.work()
        self.assertEqual({k: v for k, v in self.two().items() if k in (B, P.C)}, {B: "0.0%, then 110.0%", P.C: "None"})
        self.setUp()
        self.day(W1, (A, 900.0, 1000.0), (B, 0, 0))
        self.day(W2, (A, 700.0, 1000.0), (B, 550.0, 500.0))
        self.day(D(2026, 12, 8), (B, 1.0, 500.0))
        self.work()
        self.assertEqual(self.two()[B], "none, then 110.0%")

    def test_t7_a_second_company_reads_its_own_weeks(self):
        self.s.t["Company"]["Other"] = {"name": "Other", "default_currency": "CAD"}
        self.falling_and_rising()
        for day, sold in ((W1, 50.0), (W2, 60.0), (D(2026, 12, 8), 10.0)):
            self.day(day, ("Elsewhere", sold, 100.0), company="Other")
        self.work()
        self.assertEqual(self.two("December 2026-Other"), {"": "50.0%, then 60.0%", "Elsewhere": "50.0%, then 60.0%"})
        self.assertEqual(self.two()[A], "90.0%, then 70.0%")

    def test_t8_the_update_fills_every_period_once_and_a_site_not_updated_is_left_as_it_was(self):
        self.s.numbers = {fls.PERIOD: {"stores_behind": 0, "at_rate": 0.0, "target": 0.0, "last_year": 0.0}}
        self.s.unknown = {"two_weeks", "then_words", "now_words"}
        self.falling_and_rising()
        for i in range(2, 6):
            self.day(W1 - 7 * i * DAY, (A, 500.0, 1000.0))
        old = self.season("September", "2026-09-01", "2026-09-30")
        self.work()
        for f in self.s.t[fls.REPORT].values():
            f["modified"] = "2026-10-01 07:00:00"
        n = self.note()
        self.work()
        self.assertNotIn("whole weeks", self.record()["summary"])
        self.assertEqual((self.work(), self.read(n, "against", "then_words")), ({"made": 0, "written": 0}, (-900.0, None)))
        self.s.unknown = set()
        self.updated()
        old_note = self.note(old)                                              # its week was let go of, so nothing works it out again: 900 behind then, 400 since
        self.s.t[fls.NOTE][old_note].update(filed=1, period="", period_name="Week of 31 Aug 2026", against=-900.0, vs_target="10.0%", against_now=-400.0, vs_target_now="60.0%")
        self.assertEqual(self.work()["written"], len(self.s.t[fls.PERIOD]))
        self.assertEqual((self.two()[A], self.two(old)), ("90.0%, then 70.0%", {"": "None"}))
        self.assertEqual(self.read(n, "against", "then_words", "now_words"), (-900.0, "900 behind", "900 behind, 10.0%"))
        self.assertEqual(self.read(old_note, "then_words", "now_words"), ("900 behind", "400 behind, 60.0%"))
        self.assertEqual(self.work(), {"made": 0, "written": 0})

    def test_t9_weeks_from_another_first_day_are_not_the_last_two_until_they_are_made_again(self):
        self.falling_and_rising()
        self.work()
        self.starts("Sunday")
        self.work()
        self.assertEqual(self.two()[A], "None")
        for w in [n for n in self.s.t[fls.PERIOD] if n.startswith("Week")]:
            del self.s.t[fls.PERIOD][w]
        self.work()
        self.assertEqual(self.two()[A], "90.0%, then 70.0%")

    def test_t11_a_day_corrected_weeks_later_moves_the_week_after_it_too(self):
        self.falling_and_rising()
        self.work()
        for f in self.s.t[fls.REPORT].values():
            f["modified"] = "2026-12-10 07:00:00"
        later = D(2026, 12, 30)
        self.work(later)
        corrected = self.s.t[fls.REPORT][f"FLS-{W1}-{CO}"]                     # finance corrects Monday 23 November five weeks on
        corrected["store_lines"][0]["sales"], corrected["modified"] = 400.0, "2026-12-30 09:00:00"
        self.work(later)
        self.assertEqual(self.two(f"Week of 30 Nov 2026-{CO}")[A], "40.0%, then 70.0%")

    def test_t10_last_two(self):
        name = lambda *a: [w[0] for w in periods.last_two(*a)]        # noqa: E731
        self.assertEqual(name(D(2026, 12, 20), "Monday"), ["Week of 7 Dec 2026", "Week of 14 Dec 2026"])       # a Sunday: its own week is over
        self.assertEqual(name(D(2026, 12, 19), "Monday"), ["Week of 30 Nov 2026", "Week of 7 Dec 2026"])
        self.assertEqual(name(D(2027, 1, 5), "Sunday"), ["Week of 20 Dec 2026", "Week of 27 Dec 2026"])

    def test_g1_the_gap_where_it_ends_ahead_behind_and_on_it(self):
        for sold, want in ((900.0, "At this rate it ends at 1,800 KES, 200 KES behind its target of 2,000.00 KES."), (1100.0, "At this rate it ends at 2,200 KES, 200 KES ahead of its target of 2,000.00 KES."),
                           (1000.0, "At this rate it ends at 2,000 KES, just on its target of 2,000.00 KES.")):
            self.setUp()
            self.day(D(2026, 12, 8), (A, sold, 1000.0))
            self.target(D(2026, 12, 20), A, 1000.0)
            self.work()
            self.assertIn(want, self.record()["summary"])

    def test_g2_a_period_that_is_over_says_it_once(self):
        for sold, want in ((900.0, "90.0% of the target on the days that had one, 100.00 KES behind."), (1100.0, "110.0% of the target on the days that had one, 100.00 KES ahead.")):
            self.setUp()
            self.day(D(2026, 11, 10), (A, sold, 1000.0))
            n = self.season("November", "2026-11-01", "2026-11-30")
            self.work()
            self.assertIn(want, self.record(n)["summary"])
            self.assertNotIn("At this rate", self.record(n)["summary"])

    def test_d1_a_note_is_blank_until_it_is_filled_in_and_done_stays(self):
        self.falling_and_rising()
        self.work()
        n = self.note()
        self.assertEqual(self.read(n, "then_words", "now_words"), (None, None))
        self.work()
        self.assertEqual(self.read(n, "then_words", "now_words"), ("900 behind", "900 behind, 10.0%"))
        self.s.put(fls.NOTE, n, {"done": 1}, N.MAYA)
        self.day(D(2026, 12, 14), (A, 1500.0, 1000.0))
        self.work(N.NEXT)
        self.assertEqual(self.read(n, "done", "then_words", "now_words", "note"), (1, "900 behind", "400 behind, 80.0%", "Visit on Tuesday"))

    def test_d2_words(self):
        self.assertEqual([periods.in_words(*x) for x in ((25243.0, "110.0%"), (-0.3, "100.0%"), (0.0, "100.0%"), (0.0, "No target"), (0.0, None))],
                         ["25,243 ahead, 110.0%", "Less than 1 behind, 100.0%", "Just on it, 100.0%", "No target", periods.NO_FIGURE])
        self.assertEqual([periods.in_words(*x, False) for x in ((-25243.0, "78.3%"), (0.0, "100.0%"), (0.0, "No target"))], ["25,243 behind", "Just on it", "No target"])


if __name__ == "__main__":
    unittest.main()
