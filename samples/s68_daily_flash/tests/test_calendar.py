"""S68 0.9: the week and the month are the retailer's trading calendar's, where the site keeps one.

    python3 -m unittest discover -s samples/s68_daily_flash/tests -p 'test_*.py'
"""

import datetime
import unittest

import test_weeks as W  # sets the paths
import app
import fls
import periods
from test_core import A, B, CO

D = datetime.date
ELEVEN = f"Period 11 2026-2027-{CO}"                # 29 November 2026 to 2 January 2027, on 4-5-4 from 1 February 2026
DECEMBER = f"December 2026-{CO}"


class Calendar(unittest.TestCase):
    flash, target, record, lines = (getattr(W.Weeks, n) for n in ("flash", "target", "record", "lines"))
    starts, work, day = (getattr(W.Weeks, n) for n in ("starts", "work", "day"))

    def setUp(self):
        W.Weeks.setUp(self)
        self.starts("Sunday")

    def names(self, kind):
        return sorted(n for n, r in self.s.t.get(fls.PERIOD, {}).items() if r.get("kind") == kind)

    def sold(self):
        """Two days of the period that are in November and one in December; A behind on all three, B ahead."""
        self.day(D(2026, 11, 29), (A, 80.0, 100.0), (B, 50.0, 40.0))
        self.day(D(2026, 11, 30), (A, 70.0, 100.0), (B, 50.0, 40.0))
        self.day(D(2026, 12, 9), (A, 60.0, 100.0), (B, 50.0, 40.0))

    def test_c1_the_month_is_the_trading_calendars_period(self):
        self.s.pattern = "4-5-4"
        self.sold()
        self.work()
        self.assertEqual(self.names("Month"), [ELEVEN])
        d = self.record(ELEVEN)
        self.assertEqual((d["from_date"], d["to_date"], d["sales"], d["target"], d["against"], d["stores_behind"]), ("2026-11-29", "2027-01-02", 360.0, 420.0, -60.0, 1))
        self.assertIn("Period 11 2026-2027, day 11 of 35: sales 360.00 KES", d["summary"])
        self.assertEqual(self.work(), {"made": 0, "written": 0})

    def test_c2_with_nothing_set_and_on_a_release_without_it_all_is_as_before(self):
        seen = []
        for pattern in (None, ""):
            self.setUp()
            self.s.pattern = pattern
            self.sold()
            self.work()
            seen.append({n: {k: v for k, v in r.items() if k != "modified"} for n, r in self.s.t[fls.PERIOD].items()})
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(self.names("Month"), [DECEMBER])           # never the site's own word for it: a pass in another language would make it twice
        self.assertEqual(self.record(DECEMBER)["sales"], 110.0)

    def test_c3_a_calendar_set_in_the_middle_of_a_month_leaves_one_month_running(self):
        self.s.pattern = ""
        self.sold()
        self.work()
        self.s.pattern = "4-5-4"
        self.work()
        self.assertEqual((self.names("Month"), self.names("Season")), ([ELEVEN], [DECEMBER]))
        self.assertEqual(self.record(DECEMBER)["sales"], 110.0)
        self.work(D(2027, 1, 5))                                    # both are over: each is a month that was
        self.assertEqual(self.names("Month"), [DECEMBER, ELEVEN])

    def test_c8_a_calendar_corrected_while_its_period_runs_makes_the_period_again_with_its_new_days(self):
        self.s.pattern = "4-5-4"
        self.sold()
        self.work()
        self.s.pattern = "4-4-5"                                    # period 11 is a week shorter now: 29 November to 26 December
        self.assertEqual(self.work()["made"], 1)
        again = f"Period 11 2026-2027, 29 Nov 2026 to 26 Dec 2026-{CO}"
        self.assertEqual((self.names("Month"), self.names("Season")), ([again], [ELEVEN]))
        self.assertEqual((self.record(again)["to_date"], self.record(again)["sales"]), ("2026-12-26", 360.0))
        self.assertEqual(self.work(), {"made": 0, "written": 0})

    def test_c9_back_to_calendar_months_while_a_period_runs_leaves_one_month_running(self):
        self.s.pattern = "4-5-4"
        self.sold()
        self.work()
        self.s.pattern = ""
        self.work()
        self.assertEqual((self.names("Month"), self.names("Season")), ([DECEMBER], [ELEVEN]))
        self.work(D(2027, 1, 5))
        self.assertEqual(self.names("Month"), [DECEMBER, ELEVEN])

    def test_c10_the_door_asks_the_sites_own_address_and_takes_no_half_answer(self):
        door, asked = app.Tenant("https://chain.example", "k", "s"), []
        answer = {"message": {"pattern": "", "week": {"start": "2026-12-06"}, "period": {"start": "2026-12-01"}}}
        door._open = lambda method, url, *a: asked.append((method, url)) or answer
        self.assertEqual(door.trading_day(D(2026, 12, 9)), answer["message"])
        self.assertEqual(asked, [("GET", "https://chain.example/api/method/ivendnext_mpos.api.v1.trading_day?day=2026-12-09")])
        for half in ({}, {"message": None}, {"message": {"week": {}}}):
            answer = half
            with self.assertRaises(app.TenantError):
                door.trading_day(D(2026, 12, 9))

    def test_c4_a_refusal_is_no_calendar_and_an_outage_is_not(self):
        self.s.pattern = "4-5-4"
        self.sold()
        for code, stops in ((403, False), (404, False), (417, False), (500, True), (None, True)):
            def refuse(day, timeout=None, code=code):
                raise app.TenantError("refused", code)
            self.s.trading_day = refuse
            if stops:
                with self.assertRaises(app.TenantError):
                    self.work()
            else:
                self.work()
                self.assertEqual(self.names("Month"), [DECEMBER], code)

    def test_c5_the_calendar_is_asked_once_a_pass(self):
        self.s.pattern, asked, real = "4-5-4", [], self.s.trading_day
        self.s.trading_day = lambda day, timeout=None: asked.append(day) or real(day)
        self.sold()
        self.work()
        self.assertEqual(asked, [D(2026, 12, 9)])

    def test_c6_its_same_day_last_year_is_the_one_the_flash_reads(self):
        for pattern in ("", "4-5-4"):
            self.s.pattern = pattern
            self.assertEqual(self.s.trading_day(D(2026, 12, 9))["same_day_last_year"], fls.last_year(D(2026, 12, 9)).isoformat())

    def test_c7_kinds(self):
        now, y = ("Period 11 2026-2027", D(2026, 11, 29), D(2027, 1, 2)), D(2026, 12, 9)
        kind = lambda a, b, ours=False, now=now: periods.kind_of(a, b, "Sunday", ours, now, y)       # noqa: E731
        self.assertEqual(kind(*now[1:]), "Month")                                           # a person's own record of the period too
        self.assertEqual(kind(D(2026, 12, 1), D(2026, 12, 31)), "Season")
        self.assertEqual(kind(D(2026, 12, 1), D(2026, 12, 31), now=None), "Month")
        self.assertEqual(kind(D(2026, 11, 1), D(2026, 11, 28), ours=True), "Month")         # the period before, over
        self.assertEqual(kind(D(2026, 11, 1), D(2026, 11, 28)), "Season")                   # four weeks that a person named
        self.assertEqual(kind(D(2026, 12, 6), D(2026, 12, 12)), "Week")


if __name__ == "__main__":
    unittest.main()
