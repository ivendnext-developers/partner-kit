"""The budget made, on paper: ``intake.py`` alone, with no retailer. Every figure was worked out by hand first, as a planner's spreadsheet would, and stands in the comments."""

import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE)]
import intake  # noqa: E402
import otb  # noqa: E402

TODAY = datetime.date(2026, 12, 26)
GROUPS = [{"name": n, "lft": a, "rgt": b} for n, a, b in (("All", 1, 10), ("Dept", 2, 7), ("Shoes", 3, 4), ("Boots", 5, 6), ("Bags", 8, 9))]
DEC, JAN, FEB, MAR, APR = "2026-12", "2027-01", "2027-02", "2027-03", "2027-04"
T = intake.Typed
# last year at cost: bags 1,000, 800 and 1,200 from January to March; shoes 400 in December, then 1,580, 1,400 and 1,000; boots 600, nothing, 300
LAST = {("Bags", "2026-01"): 1000, ("Bags", "2026-02"): 800, ("Bags", "2026-03"): 1200, ("Shoes", "2025-12"): 400, ("Shoes", "2026-01"): 1580, ("Shoes", "2026-02"): 1400, ("Shoes", "2026-03"): 1000, ("Boots", "2026-01"): 600, ("Boots", "2026-03"): 300}
START = {"Shoes": 5920, "Boots": 2100, "Bags": 2000}


def plan(typed, budgets=None, arrived=None, due=None, last=None, first="2025-11-03", sold=None, today=TODAY):
    b = otb.Basis("2026-12", arrived or {}, due or {}, {}, [], "2026-12-26 09:40")
    return intake.Plan(otb.Open(otb.Tree(GROUPS), b, budgets or {}, today), intake.Sales(LAST if last is None else last, START, sold or {}, first, "2026-12-26 09:40"), typed)


def bags(w, *sales, **more):
    """Bags with planned sales from December on, and ``w`` weeks to end with from January."""
    return plan({("Bags", otb.plus(DEC, i)): T(v, w if i else None) for i, v in enumerate(sales)}, **more)


class SheetTest(unittest.TestCase):
    def test_a_season_as_a_planners_spreadsheet_works_it(self):
        # ten per cent up: 1,100, 880 and 1,320. Four weeks after January are the 28 days of February, 880: 1,100 + 880 - 2,000 = -20, so nothing is bought and 900 is left.
        # after February, 28 of March's 31 days: 1,192.26; 880 + 1,192.26 - 900 = 1,172.26. March starts with 900 + 1,172 - 880 = 1,192; April a year ago sold none: 1,320 - 1,192 = 128
        p = bags(4, 0, 1100, 880, 1320)
        got = [p.at("Bags", m) for m in (JAN, FEB, MAR)]
        self.assertEqual([(x.last, x.start, round(x.ends, 2), x.intake) for x in got], [(1000, 2000, 880, 0), (800, 900, 1192.26, 1172), (1200, 1192, 0, 128)])

    def test_six_weeks_reach_into_the_second_month_after(self):
        # after January: February, 880, and 14 of March's 31 days, 596.13: 1,476.13; 1,100 + 1,476.13 - 2,000 = 576.13
        x = bags(6, 0, 1100, 880, 1320).at("Bags", JAN)
        self.assertEqual((round(x.ends, 2), x.intake), (1476.13, 576))

    def test_a_month_after_the_plan_counts_as_last_years_and_else_at_the_plans_own_rate(self):
        # March's four weeks: April sold 900 a year ago; March is planned at 1,320 for 1,200, a tenth up, so April counts as 990: 28 of its 30 days are 924
        self.assertEqual(round(bags(4, 0, 1100, 880, 1320, last={**LAST, ("Bags", "2026-04"): 900}).at("Bags", MAR).ends, 2), 924)
        self.assertEqual(bags(4, 0, 1100, 880, 1320, last={**LAST, ("Bags", "2026-04"): 900}).at("Bags", MAR).ahead, "April 2027 is not planned yet: it counts as last year's, 10% up, as March 2027 is planned.")
        # a chain that began in October has none: March's own 1,320 in 31 days, for 28 days: 1,192.26
        self.assertEqual(round(bags(4, 0, 1100, 880, 1320, last={}, first="2026-10-01").at("Bags", MAR).ends, 2), 1192.26)

    def test_which_growth_a_month_nobody_planned_counts(self):
        """The walk of 26 December 2026: a season planned 8% up looked into August and September at last year's bare sales, and only a closed text said so."""
        last = {**LAST, ("Bags", "2026-04"): 900, ("Bags", "2026-05"): 620}
        ahead = lambda w, *v: bags(w, *v, last=last).at("Bags", otb.plus(DEC, len(v) - 1)).ahead      # noqa: E731
        self.assertEqual(ahead(8, 0, 1100, 880, 1080), "April 2027 and May 2027 are not planned yet: they count as last year's, 10% down, as March 2027 is planned.")
        self.assertEqual(ahead(8, 0, 1100, 880, 1200), "April 2027 and May 2027 are not planned yet: they count as last year's.")
        # planned at more than half as much again: a category that has just begun says nothing of what follows; one that is planned to sell nothing goes on so
        self.assertEqual((ahead(4, 0, 1100, 880, 2500), ahead(4, 0, 1100, 880, 0)), ("April 2027 is not planned yet: it counts as last year's.", "April 2027 is not planned yet: it counts as last year's, 100% down, as March 2027 is planned."))
        self.assertEqual([round(bags(4, 0, 1100, 880, v, last=last).at("Bags", MAR).ends, 2) for v in (2500, 0)], [840, 0])      # 900 x 28 / 30
        # out of season: a December that sold 40, planned at nothing, says nothing of the spring
        p = plan({("Bags", DEC): T(0, None), ("Bags", JAN): T(None, 4)}, last={**last, ("Bags", "2025-12"): 40})
        self.assertEqual(p.growth("Bags", FEB), ("", 1.0))
        self.assertEqual((ahead(0, 0, 1100, 880, 1320), bags(4, 0, 1100, 880, 1320).at("Bags", JAN).ahead), ("", ""))      # no weeks; the weeks stay within what is planned

    def test_a_season_that_ends_with_nothing(self):
        # 0 weeks: 1,100 - 2,000: nothing, 900 left; 880 of it sells; March needs 1,320 - 20 = 1,300
        p = bags(0, 0, 1100, 880, 1320)
        self.assertEqual([p.at("Bags", m).intake for m in (JAN, FEB, MAR)], [0, 0, 1300])

    def test_the_running_month_hands_on_what_it_really_ends_with(self):
        # shoes: 5,920 on the first, 2,400 arrived, 420 planned and 280 of it sold: January starts with 7,900
        p = plan({("Shoes", DEC): T(420, None), ("Shoes", JAN): T(1659, 4)}, arrived={("Shoes", DEC): 2400}, sold={"Shoes": 280})
        self.assertEqual((p.at("Shoes", DEC)[1:3], p.at("Shoes", DEC).bought, p.at("Shoes", JAN).start), ((420, 5920), 2400, 7900))
        # a budget of 3,000 this month is what comes in, for 600 of it is still open: 8,500; more sold than planned counts as sold: 5,920 + 2,400 - 500 = 7,820
        self.assertEqual(plan({("Shoes", DEC): T(420, None)}, {("Shoes", DEC): 3000}, {("Shoes", DEC): 2400}).at("Shoes", JAN).start, 8500)
        self.assertEqual(plan({("Shoes", DEC): T(420, None)}, None, {("Shoes", DEC): 2400}, sold={"Shoes": 500}).at("Shoes", JAN).start, 7820)

    def test_a_department_with_no_budget_of_its_own_counts_what_is_open_in_those_under_it(self):
        # shoes are over their 3,000 with 5,000 bought; boots have 1,000 open: 5,920 + 2,100 + 5,000 + 1,000 - 420
        t = {(g, DEC): T(v, None) for g, v in (("Dept", 420), ("Shoes", 400), ("Boots", 20))}
        p = plan(t, {("Shoes", DEC): 3000, ("Boots", DEC): 1000}, {("Shoes", DEC): 5000})
        self.assertEqual([p.at(g, JAN).start for g in ("Dept", "Shoes", "Boots")], [13600, 10520, 3080])      # the two add up to it

    def test_what_is_ordered_already_counts_where_it_is_more_than_the_plan(self):
        # 1,500 is on order for January, where the plan needs none: it ends with 2,000 + 1,500 - 1,100 = 2,400, and February needs 880 + 1,192.26 - 2,400: nothing
        p = bags(4, 0, 1100, 880, 1320, due={("Bags", JAN): 1500})
        self.assertEqual((p.at("Bags", JAN).bought, p.at("Bags", FEB).start, p.at("Bags", FEB).intake), (1500, 2400, 0))

    def test_a_budget_that_was_set_does_not_move_the_plan(self):
        """*Use as the budget* for one month changes no other month's offer."""
        a, b = bags(4, 0, 1100, 880, 1320), bags(4, 0, 1100, 880, 1320, budgets={("Bags", FEB): 1172, ("Bags", JAN): 0})
        self.assertEqual([a.at("Bags", m).intake for m in (JAN, FEB, MAR)], [b.at("Bags", m).intake for m in (JAN, FEB, MAR)])

    def test_a_parent_and_a_child_are_counted_once(self):
        t = {(g, m): T(v, 4 if m != DEC else None) for g, by in (("Dept", (420, 2289)), ("Shoes", (420, 1659)), ("Bags", (0, 1100))) for m, v in zip((DEC, JAN), by)}
        p = plan(t)
        # last year of the department: 1,580 + 600; its stock 5,920 + 2,100
        self.assertEqual((p.at("Dept", JAN).last, p.at("Dept", DEC).start, p.at("All", JAN).last), (2180, 8020, 3180))
        self.assertEqual((p.total(JAN)[0], p.inside("Dept", JAN), p.inside("All", JAN), p.inside("Shoes", JAN)), (3389, (1659, 0), (3389, 0), None))      # the department and bags; not shoes again
        self.assertIsNone(p.total(FEB))

    def test_a_sum_with_a_category_that_has_no_intake_yet_has_none(self):
        """1,100 planned to sell and *0 to come in* would read as nothing to buy."""
        p = plan({("Bags", DEC): T(0, None), ("Bags", JAN): T(1100, 4), ("Shoes", DEC): T(420, None), ("Shoes", JAN): T(1659, None)})
        self.assertEqual((p.total(JAN), p.inside("All", JAN)), ((2759, None), (2759, None)))

    def test_an_order_that_is_a_month_overdue_is_waited_for_with_no_budget_too_and_one_of_years_ago_is_not(self):
        # 1,000 of bags was due in November, 500 in October, and 9,000 a year ago: 2,000 + 1,500 - 100
        due, t = {("Bags", "2026-11"): 1000, ("Bags", "2026-10"): 500, ("Bags", "2025-12"): 9000}, {("Bags", DEC): T(100, None)}
        past = {m: {f"PO-{m}": v} for (_g, m), v in due.items()}
        p = intake.Plan(otb.Open(otb.Tree(GROUPS), otb.Basis("2026-12", {}, due, past, [], ""), {}, TODAY), intake.Sales(LAST, START, {}, "2025-11-03", ""), t)
        self.assertEqual((p.at("Bags", DEC).bought, p.at("All", DEC).bought, p.at("Bags", JAN).start, p.older), (1500, 1500, 3400, (1, 9000)))
        # with a budget for October all three months are late as on Open to buy, and counted once
        p = intake.Plan(otb.Open(otb.Tree(GROUPS), otb.Basis("2026-12", {}, due, past, [], ""), {("Bags", "2026-10"): 5}, TODAY), intake.Sales(LAST, START, {}, "2025-11-03", ""), t)
        self.assertEqual(p.at("Bags", DEC).bought, 1500)


class MissingTest(unittest.TestCase):
    def test_what_is_still_to_be_given_is_said_and_nothing_is_guessed(self):
        self.assertEqual(plan({("Bags", JAN): T(1100, 4)}).at("Bags", JAN)[2:6], (None, 4, 880, None))      # December is not planned; four weeks after January: February a year ago, 800, up by the tenth January is planned up
        self.assertEqual(plan({("Bags", JAN): T(1100, 4)}).at("Bags", JAN).why, "Give December 2026 its planned sales first: each month starts with what the one before it ends with.")
        self.assertEqual(plan({("Bags", DEC): T(0, None), ("Bags", FEB): T(880, 4)}).at("Bags", FEB).why, "Give January 2027 its planned sales first: each month starts with what the one before it ends with.")
        self.assertEqual(plan({("Bags", DEC): T(0, None), ("Bags", JAN): T(1100, None)}).at("Bags", JAN).why, "Say how many weeks of stock to end with.")
        self.assertEqual(plan({("Bags", DEC): T(0, None), ("Bags", JAN): T(None, 4)}).at("Bags", JAN).why, "Give it its planned sales.")

    def test_a_month_with_no_weeks_hands_on_what_its_budget_brings_in(self):
        # 2,000 + 500 - 1,100
        self.assertEqual(plan({("Bags", DEC): T(0, None), ("Bags", JAN): T(1100, None)}, {("Bags", JAN): 500}).at("Bags", FEB).start, 1400)


class FirstYearTest(unittest.TestCase):
    def test_last_year_answers_from_the_first_whole_month(self):
        p = plan({}, first="2026-01-05")                     # sold from the first week of January: a whole month
        self.assertEqual((p.has_last(DEC), p.has_last(JAN), p.last_year("Boots", FEB)), (False, True, 0))
        self.assertIn("since 5 January 2026, so last year answers from January 2027.", p.told_first())
        p = plan({}, first="2026-01-15")                     # half a January would plan half a January
        self.assertEqual((p.last_year("Bags", JAN), p.last_year("Bags", FEB)), (None, 800))
        self.assertIn("since 15 January 2026, so last year answers from February 2027.", p.told_first())

    def test_a_chain_with_a_whole_year_is_told_nothing_and_one_with_none_what_to_do(self):
        self.assertEqual([plan({}, first=d).told_first() for d in ("2025-11-28", "2025-12-04")], ["", ""])
        self.assertIn("last year answers from January 2027", plan({}, first="2025-12-20").told_first())
        self.assertIn("so there is no last year to start from. Type the planned sales", plan({}, last={}, first="").told_first())
        self.assertIsNone(plan({}, last={}, first="").last_year("Bags", JAN))

    def test_a_month_whose_last_year_is_not_over_has_none(self):
        p = plan({})
        self.assertEqual([p.has_last(m) for m in ("2027-11", "2027-12", "2028-01")], [True, False, False])


class TypedTest(unittest.TestCase):
    def test_a_percentage_and_the_weeks_as_a_person_writes_them(self):
        self.assertEqual([intake.percent(w) for w in ("5", "+5 %", "-3", "\u22123%", "2,5", "0", "", "five", "-101", "5000", None)], [5, 5, -3, -3, 2.5, 0, None, None, None, None, None])
        self.assertEqual([intake.weeks(w) for w in ("8", "6.5", "6,5", "0", "", "-1", "60", "x")], [8, 6.5, 6.5, 0, None, None, None, None])
        self.assertEqual([intake.changed(v, 5) for v in (1580, 1000.5, 10, -40)], [1659, 1051, 11, 0])      # 1,050.53 and 10.50: a half goes up

    def test_a_nought_a_person_typed_is_not_an_empty_box(self):
        self.assertEqual(intake.typed({"planned_sales": 0, "weeks_to_end": 0, "plan_typed": "sales"}), T(0, None))
        self.assertEqual(intake.typed({"planned_sales": 50, "weeks_to_end": 0, "plan_typed": ""}), T(50, None))      # typed in Desk, or imported
        for t in (T(0, 0), T(5, None), T(None, 2), T(None, None)):
            self.assertEqual(intake.typed(intake.plan_body(t)), t)

    def test_a_row_with_a_plan_alone_holds_no_budget(self):
        for row, no in (({"budget": 0, "no_budget": 1}, True), ({"budget": 5, "no_budget": 1}, False), ({"budget": 0}, False), ({"budget": 0, "planned_sales": 9}, True), ({"budget": 0, "planned_sales": 9, "read_at": "x"}, False)):
            self.assertEqual(intake.unset(row), no, row)

    def test_the_first_budget_is_the_one_that_stood_when_its_day_ended(self):
        f = intake.first_budget
        self.assertEqual(f({}, 1200000, "2027-01-04"), {"first_budget": 1200000, "first_on": "2027-01-04"})
        self.assertEqual(f({"first_budget": 1200000, "first_on": "2027-01-04"}, 120000, "2027-01-04"), {"first_budget": 120000, "first_on": "2027-01-04"})      # a slip put right
        self.assertEqual(f({"first_budget": 7000, "first_on": "2027-01-04"}, None, "2027-01-04"), {"first_budget": 0, "first_on": None})      # typed on the wrong category, and taken away
        self.assertEqual(f({"first_budget": 7000, "first_on": "2027-01-04"}, None, "2027-01-05"), {})
        self.assertEqual((f({"first_budget": 120000, "first_on": datetime.date(2027, 1, 4)}, 130000, "2027-02-01"), f({}, None, "2027-01-04")), ({}, {}))

    def test_two_rows_of_one_month_are_one_and_lose_nothing(self):
        a = {"name": "A", "budget": 100, "read_at": "2027-01-04 02:00", "budget_read": 100, "first_budget": 90, "first_on": "2027-01-02", **intake.plan_body(T(700, 4))}
        got = intake.joined([a, {"name": "B", "budget": 130}])      # the file imported again
        self.assertEqual((got["name"], got["budget"], got["no_budget"], got["first_budget"], intake.typed(got)), ("B", 130, 0, 90, T(700, 4)))
        got = intake.joined([a, {"name": "B", "budget": 0, "planned_sales": 800}])      # planned sales imported beside a budget that stands
        self.assertEqual((got["name"], got["budget"], got["no_budget"], intake.typed(got)), ("B", 100, 0, T(800, 4)))
        self.assertEqual(intake.joined([{"name": "A", "budget": 0, "no_budget": 1, **intake.plan_body(T(0, None))}])["no_budget"], 1)


if __name__ == "__main__":
    unittest.main()
