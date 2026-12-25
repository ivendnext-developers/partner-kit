"""S68 0.7: a planner's note against one store for one period: what it was written against, what the store reads now, and that nothing
the app does loses it.

    python3 -m unittest discover -s samples/s68_daily_flash/tests -p 'test_*.py'
"""

import datetime
import unittest

import test_periods as P  # sets the paths
import test_weeks as W
import fls
import periods
from test_core import A, B, CO

D = datetime.date
MAYA, DANA = "maya@x", "dana@x"
NEXT = D(2026, 12, 17)                         # the Thursday after


class Notes(unittest.TestCase):
    flash, target, record, lines, season = (getattr(P.Periods, n) for n in ("flash", "target", "record", "lines", "season"))
    setUp, starts, work, weeks, day, two_months = (getattr(W.Weeks, n) for n in ("setUp", "starts", "work", "weeks", "day", "two_months"))

    def note(self, period=P.MONTH, store=A, who=MAYA, text="Visit on Tuesday"):
        """As the site saves one: what it fetches from the period and the store."""
        d = self.record(period)
        self.n = getattr(self, "n", 0) + 1
        return self.s.add(fls.NOTE, who=who, name=f"NOTE-{self.n}", period=period, store=store, note=text, filed=0, period_name=d["period_name"], company=d["company"])["name"]

    def read(self, name, *keys):
        d = self.s.t[fls.NOTE][name]
        return tuple(d.get(k) for k in keys or ("against", "vs_target", "against_now", "vs_target_now", "counted_to"))

    def behind(self):
        self.day(D(2026, 12, 8), (A, 700.0, 1000.0), (B, 550.0, 500.0))
        self.work()

    def test_n1_the_monday_after_a_note_has_the_figure_it_was_written_against_and_todays(self):
        self.behind()
        n = self.note()
        self.assertEqual(self.work()["notes"], 1)
        self.assertEqual(self.read(n), (-300.0, "70.0%", -300.0, "70.0%", "2026-12-09"))
        self.day(D(2026, 12, 14), (A, 1150.0, 1000.0), (B, 500.0, 500.0))
        self.work(NEXT)
        self.assertEqual(self.read(n), (-300.0, "70.0%", -150.0, "92.5%", "2026-12-09"))
        self.assertEqual(self.read(n, "note", "owner"), ("Visit on Tuesday", MAYA))
        self.assertEqual(self.work(NEXT), {"made": 0, "written": 0})

    def test_n2_it_keeps_the_figure_its_writer_saw_though_the_pass_that_files_it_moves_the_period(self):
        self.behind()
        n = self.note()
        self.day(D(2026, 12, 14), (A, 1150.0, 1000.0))
        self.work(NEXT)
        self.assertEqual(self.read(n), (-300.0, "70.0%", -150.0, "92.5%", "2026-12-09"))

    def test_n3_two_planners_on_one_store_and_a_second_store(self):
        self.behind()
        a, b, c = self.note(), self.note(who=DANA, text="Move the heaters"), self.note(store=B, text="Well done")
        self.work()
        self.assertEqual([self.read(x, "note", "owner", "against") for x in (a, b, c)], [("Visit on Tuesday", MAYA, -300.0), ("Move the heaters", DANA, -300.0), ("Well done", MAYA, 50.0)])

    def test_n4_the_hourly_pass_leaves_every_note_and_figure_and_writes_nothing_twice(self):
        self.behind()
        names = [self.note(), self.note(store=B)]
        self.work()
        before, saves = {n: dict(self.s.t[fls.NOTE][n]) for n in names}, len(self.s.saves)
        for _ in range(3):
            self.assertEqual(self.work(), {"made": 0, "written": 0})
        self.assertEqual((before, saves), (self.s.t[fls.NOTE], len(self.s.saves)))

    def test_n5_on_a_week_and_on_a_season_each_its_own_period(self):
        self.two_months()
        self.day(D(2026, 12, 8), (A, 40.0, 100.0))
        season = self.season("Winter", "2026-11-30", "2027-02-28")
        self.work()
        week, month, winter = self.note(W.WEEK), self.note(), self.note(season)
        self.work()
        self.assertEqual([self.read(x, "against", "vs_target") for x in (week, month, winter)], [(-60.0, "40.0%"), (140.0, "123.3%"), (40.0, "102.5%")])

    def test_n6_a_note_on_a_month_long_over_is_filed_and_the_month_is_not_worked_out_again(self):
        self.day(D(2026, 9, 1), (A, 10.0, 20.0))
        old = self.season("September", "2026-09-01", "2026-09-30")
        self.work()
        for f in self.s.t[fls.REPORT].values():
            f["modified"] = "2026-10-01 07:00:00"
        n = self.note(old)
        self.assertEqual(self.work()["written"], 0)
        self.assertEqual(self.read(n), (-10.0, "50.0%", -10.0, "50.0%", "2026-09-30"))

    def test_n7_weeks_deleted_for_another_first_day_leave_their_notes_and_made_again_get_them_back(self):
        self.behind()
        n, m = self.note(W.WEEK), self.note()
        self.work()
        self.starts("Sunday")
        self.work()
        self.assertEqual((self.read(n, "period", "period_name", "against", "note"), self.read(m, "period")), (("", "Week of 7 Dec 2026", -300.0, "Visit on Tuesday"), (P.MONTH,)))
        del self.s.t[fls.PERIOD][W.WEEK]
        self.work()
        self.assertEqual(self.read(n, "period"), ("",))                       # the week of Sunday the 6th is another week
        del self.s.t[fls.PERIOD][f"Week of 6 Dec 2026-{CO}"]
        self.starts("Monday")
        self.work()                                                            # makes the week again
        self.assertEqual(self.read(n, "period"), ("",))                       # and its currency is not worked out before the pass ends
        self.work()
        self.assertEqual(self.read(n, "period", "against"), (W.WEEK, -300.0))

    def test_n8_a_store_the_period_holds_no_line_of(self):
        self.behind()
        n = self.note(store="Elsewhere")
        self.work()
        self.assertEqual(self.read(n), (0.0, periods.NO_FIGURE, 0.0, periods.NO_FIGURE, None))
        self.assertNotIn("notes", self.work())

    def test_n13_on_a_season_made_within_the_hour_it_waits_for_the_seasons_first_figures(self):
        self.behind()
        season = self.season("Winter", "2026-12-01", "2027-02-28")
        n = self.note(season)
        self.work()
        self.assertEqual(self.read(n, "filed"), (0,))
        self.work()
        self.assertEqual(self.read(n, "filed", "against", "vs_target"), (1, -300.0, "70.0%"))

    def test_n9_the_stores_to_choose_from_are_those_with_a_line_each_once(self):
        self.day(D(2026, 12, 8), (A, 700.0, 1000.0), (B, 5.0, 0), (fls.NO_STORE, 30.0, 0))
        self.s.t["Warehouse"]["All - CL"] = {"name": "All - CL", "company": CO, "is_group": 1}
        self.work()
        self.work()
        self.assertEqual([r["warehouse"] for r in self.s.t[fls.STORE].values()], [A, B])

    def test_n10_a_site_not_updated_has_no_notes_and_its_periods_go_on(self):
        self.s.absent = {fls.NOTE, fls.STORE}
        self.behind()
        self.assertEqual(self.record()["sales"], 1250.0)
        self.assertEqual((self.work(), fls.STORE in self.s.t), ({"made": 0, "written": 0}, False))

    def test_n11_changed_by_its_writer_meanwhile_it_is_left_for_the_next_pass(self):
        self.behind()
        n, real = self.note(), self.s.rows

        def rows(doctype, *a, **k):
            got = real(doctype, *a, **k)
            if doctype == fls.NOTE and got and not self.s.t[fls.NOTE][n].get("edited"):
                self.s.put(fls.NOTE, n, {"note": "Visit on Wednesday", "edited": 1}, MAYA)
            return got
        self.s.rows = rows
        self.work()
        self.assertEqual(self.read(n, "note", "filed"), ("Visit on Wednesday", 0))
        self.work()
        self.assertEqual(self.read(n, "note", "filed", "against"), ("Visit on Wednesday", 1, -300.0))

    @unittest.skipUnless(P.jinja2, "jinja2 is not installed: the print's test did not run")
    def test_n12_the_print_has_each_note_under_its_own_store(self):
        p = P.Periods("test_p1_the_month_is_made_once_and_every_figure_is_the_hand_count")
        p.setUp()
        said = [{"store": B, "note": "Visit <b>Tuesday</b>", "against": -300.0, "vs_target": "70.0%", "writer_name": "Maya Okafor", "written_on": "2026-12-08", "done": 1},
                {"store": A, "note": "Just written", "against": 0.0, "vs_target": None, "writer_name": "Dana", "written_on": "2026-12-09", "done": 0}]
        rows, out = p.test_p22_the_print_adds_up_the_areas_and_leaves_what_has_no_target_blank(notes=said)
        self.assertEqual([r[0] for r in rows[1:6]], [B, "2026-12-08, Maya Okafor (-300 then), done: Visit &lt;b&gt;Tuesday&lt;/b&gt;", A, "2026-12-09, Dana: Just written", P.C])

        none = {"store": P.C, "note": "No plan yet", "against": 0.0, "vs_target": "No target", "writer_name": "Dana", "written_on": "2026-12-09", "done": 0}      # filed, with nothing to compare
        many = [*({**none, "note": f"Note {i}"} for i in range(450)), said[0]]
        p.setUp()
        rows, out = p.test_p22_the_print_adds_up_the_areas_and_leaves_what_has_no_target_blank(notes=many)
        self.assertEqual((out.count("Dana (No target then): Note "), out.count("+0 then"), out.count("Visit &lt;b")), (450, 0, 1))      # a print reads 200 a call


if __name__ == "__main__":
    unittest.main()
