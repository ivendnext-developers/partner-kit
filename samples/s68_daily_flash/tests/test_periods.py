"""S68 0.4: *Sales against target*. A month's and a season's figures are the flashes' own, added up by hand here.

    python3 -m unittest discover -s samples/s68_daily_flash/tests -p 'test_*.py'
"""

import datetime
import unittest

import test_service as T  # sets the paths
import app
import fls
import periods
from test_core import A, B, C, CO
from test_visitors import TODAY, shop

D = datetime.date
MONTH = f"December 2026-{CO}"


class Periods(unittest.TestCase):
    def setUp(self):
        self.s = shop()
        self.s.t["Warehouse"][C] = {"name": C, "company": CO, "is_group": 0}
        self.s.t["Warehouse"]["Elsewhere"] = {"name": "Elsewhere", "company": "Other", "is_group": 0}
        self.svc = app.Service(T.CONF, tenant=self.s, now=lambda: T.NOW, clock=T.Clock())

    def flash(self, day, *lines, company=CO):
        self.s.add(fls.REPORT, flash_date=str(day), company=company, name=f"FLS-{day}-{company}",
                   store_lines=[{"store": s, "sales": n, "target": t} for s, n, t in lines])

    def target(self, day, store, amount):
        self.s.add(fls.TARGET, store=store, target_date=str(day), amount=amount)

    def work(self):
        return self.svc.pass_periods(self.s, T.SITE, TODAY, app.Clock(None, 5.0, T.Clock()))

    def season(self, name="Winter", first="2026-12-01", last="2027-02-28", **more):
        return self.s.add(fls.PERIOD, period_name=name, company=CO, from_date=first, to_date=last, **more)["name"]

    def ordinary(self):
        """Two days: A 900 of 1,000 and 600 of 500, B 300 and no target, C a target on the second day alone."""
        self.flash(D(2026, 12, 8), (A, 900.0, 1000.0), (B, 300.0, 0), (C, 50.0, 0))
        self.flash(D(2026, 12, 9), (A, 600.0, 500.0), (C, 80.0, 100.0))
        for day in range(8, 31):
            self.target(D(2026, 12, day), A, 1000.0 if day == 8 else 500.0)
        self.target(D(2026, 12, 9), C, 100.0)
        self.target(D(2027, 1, 5), A, 400.0)
        self.target(D(2026, 12, 9), "Elsewhere", 9999.0)

    def test_p1_the_month_is_made_once_and_every_figure_is_the_hand_count(self):
        self.ordinary()
        self.assertEqual(self.work(), {"made": 1, "written": 1})
        d = self.s.t[fls.PERIOD][MONTH]
        self.assertEqual([[x[c] for c in periods.COLUMNS] for x in d["lines"]], [
            [A, 1500.0, 1500.0, "100.0%", 12000.0, 10500.0], [B, 300.0, 0.0, "", 0.0, 0.0], [C, 130.0, 100.0, "80.0%", 100.0, 0.0]])
        self.assertEqual((d["sales"], d["target"], d["vs_target"], d["target_whole"], d["to_sell"], d["days_held"], d["days_over"]),
                         (1930.0, 1600.0, "98.8%", 12100.0, 10500.0, 2, 9))           # 1,580 of 1,600: the sales of days with a target
        self.assertEqual(d["summary"], "December 2026, day 9 of 31: sales 1,930.00 KES, 98.8% of the target on the days that had one; 10,500.00 KES still to sell. "
                                       "7 days have no daily flash.")
        self.assertEqual(self.work(), {"made": 0, "written": 0})

    def test_p2_a_season_someone_makes_adds_its_own_days(self):
        self.ordinary()
        n = self.season()
        self.work()
        d = self.s.t[fls.PERIOD][n]
        self.assertEqual((d["sales"], d["target_whole"], d["lines"][0]["target_whole"], d["days_over"]), (1930.0, 12500.0, 12400.0, 9))

    def test_p3_no_target_no_month_and_an_order_of_the_day_counts_nothing_today(self):
        self.flash(D(2026, 12, 9), (A, 600.0, 0))
        self.assertEqual(self.work(), {"made": 0, "written": 0})

    def test_p4_todays_flash_made_by_hand_is_not_in_it_yet(self):
        self.ordinary()
        self.flash(TODAY, (A, 7.0, 500.0))
        self.work()
        self.assertEqual(self.s.t[fls.PERIOD][MONTH]["sales"], 1930.0)

    def test_p5_a_flash_worked_out_again_moves_its_month_an_old_one_too(self):
        self.ordinary()
        self.flash(D(2026, 9, 1), (A, 10.0, 20.0))
        self.flash(D(2026, 8, 1), (A, 10.0, 20.0))
        old, older = self.season("September", "2026-09-01", "2026-09-30"), self.season("August", "2026-08-01", "2026-08-31")
        self.work()
        for f in self.s.t[fls.REPORT].values():
            f["modified"] = "2026-12-01 07:00:00"
        self.s.reads.clear()
        self.assertEqual(self.work()["written"], 0)
        self.assertFalse([1 for dt, fs in self.s.reads if ["flash_date", "between", ["2026-09-01", "2026-09-30"]] in fs])      # not read again
        for f in (f"FLS-2026-09-01-{CO}", f"FLS-2026-12-09-{CO}"):
            d = self.s.t[fls.REPORT][f]
            self.s.put(fls.REPORT, f, {"store_lines": [{**x, "sales": 20.0} for x in d["store_lines"]]})
        self.assertEqual(self.work()["written"], 2)
        self.assertEqual([self.s.t[fls.PERIOD][n]["vs_target"] for n in (old, older)], ["100.0%", "50.0%"])

    def test_p6_a_retailers_own_december_stands(self):
        self.ordinary()
        self.season("December 2026", "2026-11-29", "2027-01-02")
        self.assertEqual(self.work(), {"made": 0, "written": 1})

    def test_p7_dates_the_wrong_way_round_and_a_season_to_come_say_so(self):
        self.ordinary()
        back, later = self.season("Back", "2026-12-31", "2026-12-01"), self.season("Spring", "2027-01-01", "2027-03-31")
        self.work()
        self.assertEqual(self.s.t[fls.PERIOD][back]["summary"], periods.BACKWARDS)
        d = self.s.t[fls.PERIOD][later]
        self.assertEqual((d["summary"], d["target_whole"], d["days_over"]), (periods.EMPTY, 400.0, 0))

    def test_p8_another_companys_flash_is_not_in_it(self):
        self.ordinary()
        self.flash(D(2026, 12, 9), ("Elsewhere", 5000.0, 9999.0), company="Other")
        self.assertEqual(self.work()["made"], 2)
        self.assertEqual((self.s.t[fls.PERIOD][MONTH]["sales"], self.s.t[fls.PERIOD]["December 2026-Other"]["sales"]), (1930.0, 5000.0))

    def test_p11_one_season_the_site_refuses_does_not_stop_the_others(self):
        self.ordinary()
        bad, good = self.season("Bad"), self.season("Good")
        real = self.s.doc
        self.s.doc = lambda doctype, name, timeout=None: real(doctype, name if name != bad else "gone", timeout)
        self.work()
        self.assertNotIn("sales", self.s.t[fls.PERIOD][bad])
        self.assertEqual(self.s.t[fls.PERIOD][good]["sales"], 1930.0)

    def test_p10_a_finished_month_says_what_it_was_short_of(self):
        self.flash(D(2026, 11, 30), (A, 900.0, 1000.0))
        for day in (29, 30):
            self.target(D(2026, 11, day), A, 1000.0)
        n = self.season("November", "2026-11-29", "2026-11-30")
        self.work()
        self.assertEqual(self.s.t[fls.PERIOD][n]["summary"], "November: sales 900.00 KES, 90.0% of the target on the days that had one; 1,100.00 KES short of the "
                                                             "whole target. 1 day has no daily flash.")

    def test_p9_the_month_a_pass_on_the_first_works_out_is_the_one_before(self):
        self.assertEqual(periods.month_of(D(2027, 1, 31))[1:], (D(2027, 1, 1), D(2027, 1, 31)))
        self.assertEqual(periods.month_of(D(2028, 2, 5)), ("February 2028", D(2028, 2, 1), D(2028, 2, 29)))


if __name__ == "__main__":
    unittest.main()
