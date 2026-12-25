"""S68 0.6: *Sales against target* by the week. Each week's figures are the flashes' own, added up by hand here.

    python3 -m unittest discover -s samples/s68_daily_flash/tests -p 'test_*.py'
"""

import datetime
import unittest

import test_periods as P  # sets the paths
import test_service as T
import app
import fls
import periods
from test_core import A, B, CO
from test_visitors import TODAY, shop

D = datetime.date
WEEK = f"Week of 7 Dec 2026-{CO}"              # the pass's day is Thursday 10 December 2026


class Weeks(unittest.TestCase):
    flash, target, record, lines, season = (getattr(P.Periods, n) for n in ("flash", "target", "record", "lines", "season"))

    def setUp(self):
        self.s = shop()
        self.s.numbers = {fls.PERIOD: {"stores_behind": 0, "at_rate": 0.0, "target": 0.0, "last_year": 0.0}}
        self.s.t["Warehouse"]["Elsewhere"] = {"name": "Elsewhere", "company": "Other", "is_group": 0}
        self.starts("Monday")
        self.svc = app.Service(T.CONF, tenant=self.s, now=lambda: T.NOW, clock=T.Clock())

    def starts(self, day):
        self.s.t["System Settings"]["System Settings"]["first_day_of_the_week"] = day

    def work(self, today=TODAY):
        self.svc._zones.clear()                 # as each pass does
        return self.svc.pass_periods(self.s, T.SITE, today, app.Clock(None, 5.0, T.Clock()))

    def weeks(self):
        return sorted((r["from_date"], r["to_date"], r["period_name"]) for r in self.s.t.get(fls.PERIOD, {}).values() if r["period_name"].startswith("Week"))

    def day(self, day, *lines, company=CO):
        """A day's flash with its head's target, and the targets themselves."""
        self.flash(day, *lines, company=company)
        self.s.t[fls.REPORT][f"FLS-{day}-{company}"]["target"] = sum(x[2] for x in lines)
        for s, _, t, *_ly in lines:
            if t:
                self.target(day, s, t)

    def two_months(self):
        """Monday 30 November to Sunday 6 December: A short on the first day, over on the second; B with a target on the second alone."""
        self.day(D(2026, 11, 30), (A, 900.0, 1000.0, 950.0), (B, 300.0, 0, 310.0))
        self.day(D(2026, 12, 1), (A, 700.0, 500.0, 600.0), (B, 80.0, 100.0))

    def test_w1_a_week_across_two_months_holds_both_and_the_month_its_own_days(self):
        self.two_months()
        self.day(D(2026, 12, 9), (A, 50.0, 40.0))
        self.assertEqual(self.work(), {"made": 3, "written": 3})
        self.assertEqual(self.weeks(), [("2026-11-30", "2026-12-06", "Week of 30 Nov 2026"), ("2026-12-07", "2026-12-13", "Week of 7 Dec 2026")])
        n = f"Week of 30 Nov 2026-{CO}"
        self.assertEqual(self.lines("sales", "target", "against", "vs_target", "last_year", name=n), [(B, 380.0, 100.0, -20.0, "80.0%", 310.0), (A, 1600.0, 1500.0, 100.0, "106.7%", 1550.0)])
        d = self.record(n)
        self.assertEqual((d["sales"], d["against"], d["at_rate"], d["to_sell"], d["stores_behind"], d["kind"]), (1980.0, 80.0, 1980.0, 0, 1, "Week"))
        self.assertIn("Week of 30 Nov 2026, finished: sales 1,980.00 KES", d["summary"])
        m = self.record(P.MONTH)
        self.assertEqual((m["sales"], m["kind"]), (830.0, "Month"))
        self.assertEqual(self.work(), {"made": 0, "written": 0})

    def test_w2_a_site_that_never_chose_starts_its_week_on_sunday(self):
        self.assertEqual(periods.weeks_of(D(2026, 12, 9), "")[0], ("Week of 6 Dec 2026", D(2026, 12, 6), D(2026, 12, 12)))
        self.assertEqual(periods.weeks_of(D(2026, 12, 6), "Sunday")[0][1], D(2026, 12, 6))
        self.assertEqual(periods.weeks_of(D(2026, 12, 6), "Monday")[0][1], D(2026, 11, 30))
        self.starts(None)
        self.day(D(2026, 12, 6), (A, 5.0, 10.0))
        self.work()
        self.assertEqual([w[0] for w in self.weeks()], ["2026-12-06"])

    def test_w3_a_week_across_the_years_end_and_last_years_same_week(self):
        for i, (sold, last) in enumerate([(100.0, 90.0), (120.0, 100.0), (0, 80.0), (60.0, 50.0), (0, 0), (90.0, 100.0), (110.0, 100.0)]):      # shut on the third day, both years on the fifth
            self.day(D(2026, 12, 28) + datetime.timedelta(days=i), (A, sold, 100.0 if i != 4 else 0, last))
        self.work(D(2027, 1, 4))
        n = f"Week of 28 Dec 2026-{CO}"
        self.assertEqual(self.lines("sales", "target", "against", "last_year", name=n), [(A, 480.0, 600.0, -120.0, 520.0)])
        d = self.record(n)
        self.assertEqual((d["to_date"], d["same_sales"], d["same_last_year"], d["vs_same"]), ("2027-01-03", 480.0, 440.0, "+9.1%"))

    def test_w4_eight_weeks_the_first_time_and_an_old_one_is_left_alone_after(self):
        for i in range(12):
            self.day(D(2026, 12, 7) - datetime.timedelta(days=7 * i), (A, 90.0, 100.0))
        self.assertEqual(self.work()["made"], 9)                    # eight weeks and the month
        self.assertEqual((self.weeks()[0][0], len(self.weeks())), ("2026-10-19", 8))
        self.assertEqual({(r["sales"], r["against"], r["kind"]) for r in self.s.t[fls.PERIOD].values() if r["period_name"].startswith("Week")}, {(90.0, -10.0, "Week")})
        for f in self.s.t[fls.REPORT].values():
            f["modified"] = "2026-12-01 07:00:00"
        self.s.reads.clear()
        self.assertEqual(self.work(), {"made": 0, "written": 0})
        read = [f[2] for _, fs in self.s.reads for f in fs if f[:2] == ["flash_date", "between"]]
        self.assertIn(["2026-11-30", "2026-12-06"], read)                                # last week, for a target that came late
        self.assertFalse([x for x in read if x[1] < "2026-12-01"])

    def test_w5_a_site_not_updated_gets_no_week_and_is_not_written_every_hour(self):
        self.s.numbers = {}
        self.s.unknown = periods.SINCE_0_6
        self.day(D(2026, 12, 9), (A, 50.0, 40.0))
        self.assertEqual((self.work(), self.weeks()), ({"made": 1, "written": 1}, []))
        self.assertEqual(self.work(), {"made": 0, "written": 0})

    def test_w6_the_update_says_what_kind_each_period_is_an_old_season_too_once(self):
        self.day(D(2026, 9, 1), (A, 10.0, 20.0))
        old = self.season("Autumn 2026", "2026-09-01", "2026-10-15", who="app@integration.example")
        self.s.t[fls.REPORT][f"FLS-2026-09-01-{CO}"]["modified"] = "2026-10-01 07:00:00"
        self.assertEqual((self.work()["written"], self.record(old)["kind"], self.work()["written"]), (1, "Season", 0))

    def test_w7_another_first_day_makes_no_week_over_the_ones_there_until_they_are_deleted(self):
        self.two_months()
        self.work(D(2026, 12, 3))
        self.day(D(2026, 12, 6), (A, 5.0, 10.0))
        self.starts("Sunday")
        self.assertEqual(self.work(D(2026, 12, 7))["made"], 0)              # Sunday 6 December is in the week that is there
        self.day(D(2026, 12, 13), (A, 5.0, 10.0))
        self.assertEqual(self.work(D(2026, 12, 14))["made"], 1)
        self.assertEqual([w[0] for w in self.weeks()], ["2026-11-30", "2026-12-13"])
        for n in [r["name"] for r in list(self.s.t[fls.PERIOD].values()) if r["kind"] == "Week"]:
            del self.s.t[fls.PERIOD][n]
        self.assertEqual(self.work(D(2026, 12, 14))["made"], 3)
        self.assertEqual([w[0] for w in self.weeks()], ["2026-11-29", "2026-12-06", "2026-12-13"])

    def test_w8_a_persons_own_week_stands_and_one_on_other_days_is_no_hindrance(self):
        self.day(D(2026, 12, 9), (A, 50.0, 40.0))
        own = self.season("Flood week", "2026-12-07", "2026-12-13")
        self.work()
        self.assertEqual((self.weeks(), self.record(own)["sales"], self.record(own)["kind"]), ([], 50.0, "Week"))
        self.s.t[fls.PERIOD].clear()
        sale = self.season("Sale", "2026-12-09", "2026-12-15")
        self.work()
        self.assertEqual(([w[0] for w in self.weeks()], self.record(sale)["kind"]), (["2026-12-07"], "Season"))

    def test_w9_each_company_its_own_week_in_its_own_currency_and_none_with_no_target(self):
        self.s.t["Company"]["Other"]["default_currency"] = "UGX"
        self.day(D(2026, 12, 9), (A, 50.0, 40.0))
        self.day(D(2026, 12, 9), ("Elsewhere", 7000.0, 9000.0), company="Other")
        self.day(D(2026, 12, 2), ("Elsewhere", 7000.0, 0), company="Other")
        self.work()
        self.assertEqual(self.weeks(), [("2026-12-07", "2026-12-13", "Week of 7 Dec 2026")] * 2)
        d = self.record("Week of 7 Dec 2026-Other")
        self.assertEqual((d["currency"], d["against"], self.record(WEEK)["currency"], self.record(WEEK)["against"]), ("UGX", -2000.0, "KES", 10.0))

    def test_w10_kinds(self):
        for a, b, k in (((2026, 12, 1), (2026, 12, 31), "Month"), ((2027, 2, 1), (2027, 2, 28), "Month"), ((2026, 11, 29), (2027, 1, 2), "Season"), ((2026, 12, 1), (2027, 1, 31), "Season"), ((2026, 12, 7), (2026, 12, 13), "Week"), ((2026, 12, 2), (2026, 12, 8), "Season")):
            self.assertEqual(periods.kind_of(D(*a), D(*b), "Monday", False), k)
        self.assertEqual(periods.kind_of(D(2026, 12, 6), D(2026, 12, 12), "Monday", True), "Week")       # the app's own, from before the setting changed

    def test_w11_the_first_day_changed_within_the_hour_is_in_the_next_pass(self):
        self.svc.settings(self.s, T.SITE, app.Clock(None, 5.0, T.Clock()))
        self.starts("Saturday")
        self.svc.pass_site(self.s, T.SITE)
        self.assertEqual(self.svc.settings(self.s, T.SITE, app.Clock(None, 5.0, T.Clock()))[1], "Saturday")

    def test_w12_a_week_of_last_month_makes_no_month_of_this_one(self):
        self.day(D(2026, 11, 30), (A, 90.0, 100.0))
        self.target(D(2026, 12, 9), A, 100.0)               # December has a target and no flash yet
        self.season("Winter")                               # a record of the site's, so that it reads as updated
        self.assertEqual(self.work()["made"], 1)
        self.assertEqual([w[0] for w in self.weeks()], ["2026-11-30"])


if __name__ == "__main__":
    unittest.main()
