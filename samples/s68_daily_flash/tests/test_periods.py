"""S68 0.4 and 0.5: *Sales against target*. A month's and a season's figures are the flashes' own, added up by hand here.

    python3 -m unittest discover -s samples/s68_daily_flash/tests -p 'test_*.py'
"""

import datetime
import json
import os
import re
import unittest

try:
    import jinja2
except ImportError:
    jinja2 = None           # the kit's CI has it (samples/s29_print_pack): skipped without it, and said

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
        """A day's store lines: (store, sales, target) or (store, sales, target, last year), like-for-like where it sold on both days."""
        self.s.add(fls.REPORT, flash_date=str(day), company=company, name=f"FLS-{day}-{company}",
                   store_lines=[{"store": s, "sales": n, "target": t, "last_year": sum(ly), "like_for_like": int(bool(n and sum(ly)))} for s, n, t, *ly in lines])

    def record(self, name=MONTH):
        return self.s.t[fls.PERIOD][name]

    def lines(self, *columns, name=MONTH):
        return [tuple(x[c] for c in ("store", *columns)) for x in self.record(name)["lines"]]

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
        self.assertEqual([[x[c] for c in periods.COLUMNS[:6]] for x in d["lines"]], [          # 20 behind, on it, no target
            [C, 130.0, 100.0, "80.0%", 100.0, 0.0], [A, 1500.0, 1500.0, "100.0%", 12000.0, 10500.0], [B, 300.0, 0.0, "No target", 0.0, 0.0]])
        self.assertEqual((d["sales"], d["target"], d["vs_target"], d["target_whole"], d["to_sell"], d["days_held"], d["days_over"]),
                         (1930.0, 1600.0, "98.8%", 12100.0, 10500.0, 2, 9))           # 1,580 of 1,600: the sales of days with a target
        self.assertEqual(d["summary"], "December 2026, day 9 of 31: sales 1,930.00 KES, 98.8% of the target on the days that had one, 20.00 KES behind. "
                                       "Stores behind: 1 of 2. At this rate it ends at 11,949 KES, 151 KES behind its target of 12,100.00 KES. 7 days have no daily flash.")
        self.assertEqual(self.work(), {"made": 0, "written": 0})

    def test_p2_a_season_someone_makes_adds_its_own_days(self):
        self.ordinary()
        n = self.season()
        self.work()
        d = self.s.t[fls.PERIOD][n]
        self.assertEqual((d["sales"], d["target_whole"], d["lines"][1]["target_whole"], d["days_over"]), (1930.0, 12500.0, 12400.0, 9))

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

    def test_p10_a_finished_month_says_how_far_it_ended_and_leaves_nothing_to_sell(self):
        self.flash(D(2026, 11, 29), (A, 1300.0, 1000.0), (B, 400.0, 500.0))
        self.flash(D(2026, 11, 30), (A, 900.0, 1000.0), (B, 450.0, 500.0))
        for day in (29, 30):
            self.target(D(2026, 11, day), A, 1000.0)
            self.target(D(2026, 11, day), B, 500.0)
        n = self.season("November", "2026-11-29", "2026-11-30")
        self.work()
        d = self.record(n)                                                 # 3,050 of 3,000, though B is 150 behind
        self.assertEqual((d["to_sell"], d["against"], d["at_rate"]), (0, 50.0, 3050.0))
        self.assertEqual(self.lines("against", "at_rate", "to_sell", name=n), [(B, -150.0, 850.0, 0), (A, 200.0, 2200.0, 0)])
        self.assertEqual(d["summary"], "November, finished: sales 3,050.00 KES, 101.7% of the target on the days that had one, 50.00 KES ahead. Stores behind: 1 of 2.")

    def test_p18_a_finished_month_ended_at_what_it_sold_the_days_with_no_target_too(self):
        self.flash(D(2026, 11, 29), (A, 700.0, 0), (B, 60.0, 0))
        self.flash(D(2026, 11, 30), (A, 900.0, 1000.0), (B, 40.0, 0))
        self.target(D(2026, 11, 30), A, 1000.0)
        n = self.season("November", "2026-11-29", "2026-11-30")
        self.work()
        self.assertEqual((self.record(n)["sales"], self.record(n)["at_rate"], self.record(n)["against"]), (1700.0, 1700.0, -100.0))
        self.assertEqual(self.lines("at_rate", "vs_target", name=n), [(A, 1600.0, "90.0%"), (B, 100.0, "No target")])

    def test_p19_a_site_updated_weeks_later_gets_the_new_figures_on_the_periods_that_are_over(self):
        self.flash(D(2026, 9, 1), (A, 10.0, 20.0))
        self.target(D(2026, 9, 1), A, 20.0)
        n = self.season("September", "2026-09-01", "2026-09-30")
        self.s.unknown = set(periods.SINCE_0_5)
        self.work()
        for f in self.s.t[fls.REPORT].values():
            f["modified"] = "2026-10-01 07:00:00"
        self.assertEqual(self.work()["written"], 0)
        self.s.unknown = set()
        self.record(n).update({k: 0.0 for k in ("against", "at_rate", "last_year", "same_sales", "same_last_year")})
        self.assertEqual((self.work()["written"], self.record(n)["against"], self.record(n)["at_rate"], self.work()["written"]), (1, -10.0, 10.0, 0))

    def test_p20_a_target_on_a_group_of_stores_is_no_stores_and_one_to_come_is_said(self):
        self.s.t["Warehouse"]["Coast - CL"] = {"name": "Coast - CL", "warehouse_name": "Coast", "parent_warehouse": "All - CL", "company": CO, "is_group": 1}
        self.flash(D(2026, 12, 9), (A, 500.0, 500.0), (B, 90.0, 0))
        for store, day, amount in ((A, 9, 500.0), ("Coast - CL", 9, 9000.0), (B, 20, 700.0)):
            self.target(D(2026, 12, day), store, amount)
        self.work()
        self.assertEqual((self.lines("vs_target", "target_whole"), self.record()["target_whole"]), ([(A, "100.0%", 500.0), (B, "No target yet", 700.0)], 1200.0))

    def test_p21_a_shut_days_target_at_0_leaves_the_store_on_the_days_it_was_open(self):
        self.flash(D(2026, 12, 8), (B, 380.0, 400.0, 350.0))
        self.flash(D(2026, 12, 9), (B, 0, 0, 410.0))
        self.target(D(2026, 12, 8), B, 400.0)
        self.target(D(2026, 12, 9), B, 0)
        self.work()
        self.assertEqual(self.lines("against", "vs_target", "last_year"), [(B, -20.0, "95.0%", 760.0)])

    def half_gone(self):
        """December, nine days of 31 with a flash on two: A ahead, B behind and shut on the 9th (it sold then last year), C new this year."""
        self.flash(D(2026, 12, 8), (A, 1100.0, 1000.0, 950.0), (B, 380.0, 400.0, 350.0), (C, 200.0, 0, 0))
        self.flash(D(2026, 12, 9), (A, 900.0, 800.0, 850.0), (B, 0, 400.0, 410.0), (C, 210.0, 0, 0))
        for day in (8, 9, 20):
            self.target(D(2026, 12, day), A, 800.0 if day == 9 else 1000.0)
            self.target(D(2026, 12, day), B, 400.0)
        self.work()

    def test_p12_one_store_ahead_and_one_behind_the_furthest_behind_first_and_where_each_ends(self):
        self.half_gone()
        self.assertEqual(self.lines("against", "vs_target", "at_rate"), [      # 1,200 x 380/800; 2,800 x 2,000/1,800
            (B, -420.0, "47.5%", 570.0), (A, 200.0, "111.1%", 3111.0), (C, 0, "No target", 0)])
        d = self.record()
        self.assertEqual((d["against"], d["at_rate"], d["to_sell"]), (-220.0, 3662.0, 1620.0))       # 4,000 x 2,380/2,600, never the stores' own added up
        self.assertIn("91.5% of the target on the days that had one, 220.00 KES behind. Stores behind: 1 of 2. At this rate it ends at 3,662 KES, 338 KES behind its target of 4,000.00 KES.", d["summary"])

    def test_p13_last_year_and_the_same_stores_on_the_days_they_sold_in_both(self):
        self.half_gone()
        d = self.record()
        self.assertEqual((d["last_year"], d["vs_last_year"]), (2560.0, "+9.0%"))                     # 2,790 on 2,560, C and B's shut day included
        self.assertEqual((d["same_sales"], d["same_last_year"], d["vs_same"]), (2380.0, 2150.0, "+10.7%"))      # B's shut day on neither side
        self.assertEqual(self.lines("last_year", "vs_last_year"), [(B, 760.0, "-50.0%"), (A, 1800.0, "+11.1%"), (C, 0, "No last year")])
        self.assertIn(" On last year +9.0%, same stores +10.7%. 7 days", d["summary"])

    def test_p14_a_store_reads_its_area_unless_it_sits_right_under_the_top_group(self):
        for name, parent in (("All - CL", None), ("Coast - CL", "All - CL")):
            self.s.t["Warehouse"][name] = {"name": name, "warehouse_name": name[:-5], "parent_warehouse": parent, "company": CO, "is_group": 1}
        for store, parent in ((A, "Coast - CL"), (B, "All - CL")):
            self.s.t["Warehouse"][store]["parent_warehouse"] = parent
        self.half_gone()
        self.assertEqual(self.lines("area"), [(B, ""), (A, "Coast"), (C, "")])

    def test_p15_a_site_not_updated_is_not_written_every_hour_and_updated_it_gets_the_new_figures_once(self):
        self.s.unknown = set(periods.SINCE_0_5)
        self.half_gone()
        self.assertEqual((self.record()["target"], [x["store"] for x in self.record()["lines"]]), (2600.0, [B, A, C]))
        self.assertNotIn("against", self.record())
        self.assertEqual(self.work()["written"], 0)
        self.s.unknown = set()                      # the update: a number field reads 0 on every record, a text one is left out
        numbers = {k: 0.0 for k in ("against", "at_rate", "last_year")}
        self.record().update(numbers, same_sales=0.0, same_last_year=0.0)
        for x in self.record()["lines"]:
            x.update(numbers)
        self.assertEqual((self.work()["written"], self.record()["against"], self.work()["written"]), (1, -220.0, 0))

    def test_p16_two_companies_each_in_its_own_currency(self):
        self.s.t["Company"]["Other"]["default_currency"] = "UGX"
        self.s.t["Warehouse"]["Elsewhere"] = {"name": "Elsewhere", "company": "Other", "is_group": 0}
        self.flash(D(2026, 12, 9), ("Elsewhere", 7000.0, 9000.0), company="Other")
        self.target(D(2026, 12, 9), "Elsewhere", 9000.0)
        self.half_gone()
        d = self.record("December 2026-Other")
        self.assertEqual((d["currency"], d["against"], self.record()["currency"], self.record()["against"]), ("UGX", -2000.0, "KES", -220.0))
        self.assertIn("2,000.00 UGX behind", d["summary"])

    def test_p17_just_on_its_target_is_neither_ahead_nor_behind(self):
        self.flash(D(2026, 12, 9), (A, 500.0, 500.0))
        self.target(D(2026, 12, 9), A, 500.0)
        self.work()
        self.assertIn("100.0% of the target on the days that had one, just on it. Stores behind: 0 of 1.", self.record()["summary"])

    @unittest.skipUnless(jinja2, "jinja2 is not installed: the print's test did not run")
    def test_p22_the_print_adds_up_the_areas_and_leaves_what_has_no_target_blank(self, notes=()):
        self.s.t["Warehouse"].update({n: {"name": n, "warehouse_name": n[:-5], "parent_warehouse": p, "company": CO, "is_group": 1} for n, p in (("All - CL", None), ("Coast - CL", "All - CL"))})
        for store in (A, B):
            self.s.t["Warehouse"][store]["parent_warehouse"] = "Coast - CL"
        self.half_gone()
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manifest.json")) as f:
            (html,) = [p["html"] for p in json.load(f)["print_formats"] if p["doc_type"] == fls.PERIOD]

        class Doc(dict):
            __getattr__ = dict.get

            def get_formatted(self, field):
                return self[field]

        def asked(record_type, *, fields, filters, order_by, limit=50, start=0):
            self.assertEqual((record_type, filters, order_by), (fls.NOTE, [["period", "=", MONTH]], "creation desc"))
            return [{k: n[k] for k in fields} for n in notes[start:start + min(limit, 200)]]
        d = self.record()
        d["two_weeks"], d["lines"][0]["two_weeks"] = "95.1%, then 94.9%", "82.7%, then 74.8%"
        out = jinja2.Environment().from_string(html).render(doc=Doc(d), _=lambda s: s, letter_head="", no_letterhead=1, ivn_rows=asked)
        rows = [[re.sub("<[^>]+>", "", c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r)] for r in re.findall(r"<tr[^>]*>(.*?)</tr>", out, re.S)]
        if notes:                                       # S68 0.7, test_notes.py: each note stands under its own store's line
            return rows, out
        self.assertEqual(rows[1:5], [[B, "Coast", "-420", "47.5%", "82.7%, then 74.8%", "380", "570", "1,200", "-50.0%"], [A, "Coast", "+200", "111.1%", "", "2,000", "3,111", "2,800", "+11.1%"],
                                     [C, "", "", "No target", "", "410", "", "", "No last year"], ["All stores", "", "-220", "91.5%", "95.1%, then 94.9%", "2,790", "3,662", "4,000", "+9.0%"]])
        self.assertEqual(rows[5:], [["Area", "Behind or ahead", "Of target", "Sales", "Target so far"], ["Coast", "-220", "91.5%", "2,380", "2,600"], ["No area", "", "", "410", ""]])

    def test_p9_the_month_a_pass_on_the_first_works_out_is_the_one_before(self):
        self.assertEqual(periods.month_of(D(2027, 1, 31))[1:], (D(2027, 1, 1), D(2027, 1, 31)))
        self.assertEqual(periods.month_of(D(2028, 2, 5)), ("February 2028", D(2028, 2, 1), D(2028, 2, 29)))


if __name__ == "__main__":
    unittest.main()
