"""The week's sums against the design's own examples, each worked out by hand on paper first: where a season ends at this rate, stock turn, the classes of a category; and what a store is asked for."""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import otb  # noqa: E402
import week  # noqa: E402

TREE = otb.Tree([{"name": "All", "lft": 1, "rgt": 10}, {"name": "Footwear", "lft": 2, "rgt": 7}, {"name": "Running", "lft": 3, "rgt": 4}, {"name": "Boots", "lft": 5, "rgt": 6}, {"name": "Bags", "lft": 8, "rgt": 9}])
MONDAY = datetime.date(2027, 4, 12)


def goods(**by):
    """{week: its figures} from net, units, cost, moved, moved_units, came, came_units, head lists by week; ``head``: the net of the days that stand in the week's first month a year on, all of it unless said."""
    out: dict = {}
    by = {**({"head": {**by["net"], **by.get("head", {})}} if "net" in by else {}), **{k: v for k, v in by.items() if k != "head"}}
    for f, values in by.items():
        for k, v in values.items():
            out.setdefault(k, [0.0] * 8)[("net", "units", "cost", "moved", "moved_units", "came", "came_units", "head").index(f)] = v
    return out


def trading(of, shelf=None, budgets=None, plans=None, came=None, due=None, began="2020-01-01", start=MONDAY, today=None):
    basis = otb.Basis("2027-04", {(g, d[:7]): v[0] for (g, d), v in (came or {}).items()}, {(g, d[:7]): v[0] for (g, d), v in (due or {}).items()}, {}, [], "now", came or {}, due or {})
    return week.Trading(otb.Open(TREE, basis, budgets or {}, today or start), week.Kept(start.isoformat(), of, shelf or {}, began, "now"), plans or {})


class WeeksTest(unittest.TestCase):
    def test_a_week_starts_on_the_sites_own_first_day(self):
        saturday = datetime.date(2026, 12, 26)
        self.assertEqual([week.first_of(saturday, d).isoformat() for d in ("Sunday", "Monday", "Saturday", "", "nothing")], ["2026-12-20", "2026-12-21", "2026-12-26", "2026-12-20", "2026-12-20"])
        self.assertEqual(week.first_of(datetime.date(2026, 12, 20), "Sunday").isoformat(), "2026-12-20")

    def test_the_stock_at_a_weeks_end_is_the_shelves_less_what_moved_since(self):
        t = trading({"Running": goods(moved={0: 30, -1: -200, -2: 50}, moved_units={0: 3, -1: -20})}, {"Running": [1000, 100]})
        self.assertEqual([t.stock("Running", k) for k in (0, -1, -2, -3)], [1000, 970, 1170, 1120])
        self.assertEqual([t.stock("Footwear", k, True) for k in (0, -1, -2)], [100, 97, 117])      # in units, and the category above has it too
        self.assertEqual(t.stock("Bags", -1), 0)

    def test_with_no_last_year_a_week_of_a_plan_is_its_days_share_of_each_month(self):
        # the week of 26 April 2027 has five days of April and two of May: 3,000 / 30 x 5 + 6,200 / 31 x 2 = 500 + 400
        t = trading({}, plans={("Running", "2027-04"): 3000, ("Running", "2027-05"): 6200})
        self.assertAlmostEqual(t.planned("Running", 2), 900)
        self.assertEqual((t.first(2).isoformat(), t.planned("Running", 10), t.planned("Boots", 2)), ("2027-04-26", None, None))      # June has no plan

    def test_a_months_plan_falls_in_its_weeks_as_last_years_sales_did(self):
        # April 2027 stands in the weeks -2 to 2, of which the first begins in March and the last ends in May. A year ago they sold 700, 100, 200, 600 and 140; of the first 300 on the days that are March's, of the
        # last 100 on those that are April's: 400 + 100 + 200 + 600 + 100 = 1,400. Of a plan of 2,800 the week 1 has 6/14
        t = trading({"Running": goods(net={-54: 700, -53: 100, -52: 200, -51: 600, -50: 140}, head={-54: 300, -50: 100})}, plans={("Running", "2027-04"): 2800})
        self.assertEqual([round(t.planned("Running", k), 6) for k in (-1, 0, 1)], [200, 400, 1200])
        self.assertIsNone(t.planned("Running", 2))           # two days of it are May's
        t.plans["Running", "2027-05"], t.plans["Running", "2027-03"] = 0, 0
        self.assertAlmostEqual(sum(t.planned("Running", k) for k in range(-2, 3)), 2800)      # nothing of it is lost
        # a chain that began in that month, or a category that sold nothing: each day the same
        late = trading({"Running": goods(net={-51: 600})}, plans={("Running", "2027-04"): 3000}, began="2026-04-08")
        self.assertEqual((late.planned("Running", 0), trading({}, plans={("Running", "2027-04"): 3000}).planned("Running", 0)), (700, 700))

    def test_last_year_answers_from_the_first_whole_week_the_chain_sold_in(self):
        t = trading({"Running": goods(net={-56: 7, -55: 8})}, began="2026-03-25")      # a Wednesday; its week began on the 23rd, 55 weeks back
        self.assertEqual([t.last_year("Running", k) for k in (-4, -3, -2)], [None, None, 0])

    def test_what_is_late_or_due_already_comes_in_the_running_week_as_make_the_budget_waits_for_it(self):
        due = {("Running", "2027-04-02"): [10, 1], ("Running", "2027-04-14"): [20, 2], ("Running", "2027-04-20"): [40, 4], ("Running", "2027-02-05"): [80, 8], ("Running", "2027-01-30"): [500, 50]}
        self.assertEqual([trading({}, due=due).to_come("Running", k)[0] for k in (0, 1)], [110, 40])      # two months back without a budget; the order of January is one nobody closed
        self.assertEqual(trading({}, due=due, budgets={("Bags", "2027-01"): 1}).to_come("Running", 0), (610, 61))

    def test_what_arrived_in_the_running_week_is_this_minutes(self):
        t = trading({"Running": goods(came={0: 5, -1: 70}, came_units={-1: 7})}, came={("Running", "2027-04-13"): [90, 9], ("Running", "2027-04-09"): [70, 7]})
        self.assertEqual([t.arrived("Footwear", k) for k in (0, -1)], [(90, 9), (70, 7)])


class RateTest(unittest.TestCase):
    """The design's example B: running shoes, the season 1 February to 1 August 2027, read on Monday 12 April: ten weeks done, sixteen left."""

    def setUp(self):
        net = {**dict.fromkeys(range(-10, -4), 236000 / 6), **dict.fromkeys(range(-4, 0), 44000)}
        self.of = {"Running": goods(net=net, cost={**dict.fromkeys(range(-10, -4), 9), **dict.fromkeys(range(-4, 0), 21120)})}
        self.due = {("Running", "2027-05-10"): [100000, 0], ("Running", "2027-07-31"): [42000, 0], ("Running", "2027-08-02"): [9999, 0]}      # the last is due after the season
        self.budgets = {("Running", m): v for m, v in (("2027-04", 20000), ("2027-05", 130000), ("2027-06", 10000), ("2027-07", 70000), ("2027-08", 99999))}      # open: 20,000 + 30,000 + 10,000 + 28,000 = 88,000

    def test_the_season_at_the_rate_of_the_last_four_weeks(self):
        r = trading(self.of, {"Running": [310000, 0]}, self.budgets, due=self.due).at_rate("Running", -10, 15)
        self.assertEqual([round(r[k]) for k in ("sells", "ends", "more")], [1116000, 114080, 202080])
        self.assertEqual([round(r[k], 1) for k in ("worth", "more_worth")], [5.4, 9.6])
        self.assertEqual(week.rate_said(r, "Running shoes"), ["At the rate of the last 4 weeks, Running shoes sells 1,116,000 this season at selling price, and ends it with 114,080 of stock at cost, 5.4 weeks' worth.",
                                                            "If everything still open to buy is bought as well: 202,080, 9.6 weeks' worth."])

    def test_a_month_over_its_budget_adds_nothing_and_one_with_none_is_named(self):
        self.budgets.update({("Running", "2027-05"): 60000})      # 40,000 over
        del self.budgets["Running", "2027-06"]
        r = trading(self.of, {"Running": [310000, 0]}, self.budgets, due=self.due).at_rate("Running", -10, 15)
        self.assertEqual(round(r["more"]), 114080 + 20000 + 28000)
        self.assertTrue(week.rate_said(r, "Running shoes")[1].endswith("June 2027 has no budget, so nothing is counted for it."))

    def test_a_season_that_runs_out_says_the_week(self):
        # 100,000 at 21,120 a week: 15,520 after four weeks; in the week of 10 May (the fifth) 100,000 comes in; 115,520 - 21,120 = 94,400 is 4.47 weeks more: short in the week of 14 June
        r = trading(self.of, {"Running": [100000, 0]}, due=self.due).at_rate("Running", -10, 15)
        self.assertEqual((r["out"].isoformat(), round(r["ends"])), ("2027-06-14", 100000 + 142000 - 16 * 21120))
        self.assertEqual(week.rate_said(r, "Shoes"), ["At the rate of the last 4 weeks, Shoes sells 1,116,000 this season at selling price, and runs out in the week of 14 June 2027: it is 95,920 short at cost by the end."])

    def test_a_gap_before_a_late_delivery_is_said_though_the_season_ends_with_stock(self):
        # 50,000 at 21,120 a week lasts two weeks and a third; 400,000 comes in the week of 24 May, the seventh
        r = trading(self.of, {"Running": [50000, 0]}, due={("Running", "2027-05-25"): [400000, 0]}).at_rate("Running", -10, 15)
        self.assertEqual((r["out"].isoformat(), round(r["ends"])), ("2027-04-26", 450000 - 337920))
        self.assertEqual(week.rate_said(r, "Shoes")[1], "Before that it runs out in the week of 26 April 2027: what is ordered comes too late for that week.")

    def test_a_season_of_two_weeks_so_far_takes_its_rate_from_those_two_and_one_that_is_over_or_not_begun_has_none(self):
        t = trading(self.of, {"Running": [310000, 0]})
        self.assertEqual((t.at_rate("Running", -2, 1)["weeks"], t.at_rate("Running", -2, 1)["sells"]), (2, 4 * 44000))
        self.assertEqual((t.at_rate("Running", -10, -1), t.at_rate("Running", 0, 5), week.rate_said(None, "x")), (None, None, []))

    def test_after_a_busy_month_each_week_to_come_sells_what_it_sold_last_year_moved_as_the_last_four_weeks_moved(self):
        """Boots after Christmas, a planner's walk of 26 December 2026: the four weeks before sold 30,000 a week for 40,000 last year, 25% below; last year the six to come sold 12,000 each, at half its price. So 9,000 a
        week, 4,500 at cost: 60,000 on the shelf ends with 60,000 - 27,000 = 33,000. The weeks after sold 4,000 last year at cost 2,000: 1,500 a week, 22 weeks. At Christmas's own rate it would run out in the fourth."""
        of = {"Running": goods(net={**dict.fromkeys(range(-4, 0), 30000), **dict.fromkeys(range(-56, -52), 40000), **dict.fromkeys(range(-52, -46), 12000), **dict.fromkeys(range(-46, -4), 4000)},
                               cost={**dict.fromkeys(range(-4, 0), 15000), **dict.fromkeys(range(-56, -52), 20000), **dict.fromkeys(range(-52, -46), 6000), **dict.fromkeys(range(-46, -4), 2000)})}
        r = trading(of, {"Running": [60000, 0]}).at_rate("Running", -4, 5)
        self.assertEqual((r["by"], r["moved"], round(r["sells"]), round(r["ends"]), round(r["worth"], 1), r["out"]), ("last year", -25.0, 4 * 30000 + 6 * 9000, 33000, 22.0, None))
        self.assertEqual(week.rate_said(r, "Boots"), ["At the pace of the last 4 weeks, 25% below the same weeks last year, Boots sells 174,000 this season at selling price, and ends it with 33,000 of stock at cost, 22.0 weeks' worth."])
        # 131,000 at cost left: 42 weeks at 1,500 are 63,000; the four before next Christmas sell 25% less than this one's 30,000, 11,250 each at cost: 45,000; 23,000 at 4,500 a week are 5.1 more. It is looked for a year long after the season, not to a year from now
        more = trading(of, {"Running": [158000, 0]}).at_rate("Running", -4, 5)
        self.assertEqual((round(more["ends"]), round(more["worth"], 1)), (131000, 51.1))
        huge = trading(of, {"Running": [400000, 0]}).at_rate("Running", -4, 5)
        self.assertEqual((huge["worth"], week.rate_said(huge, "Boots")[0].endswith("373,000 of stock at cost, more than a year's worth.")), (None, True))

    def test_where_last_year_sold_next_to_nothing_in_those_weeks_the_rate_itself_is_carried(self):
        """A season's first weeks: 10 a week for 1 last year, and last year's weeks to come sold 100: a thousand a week nobody sells. The rate stands: 10. At a quarter of what is to come (25 for 100) last year counts."""
        for was, by, sells in ((1, "rate", 40 + 60), (25, "last year", 40 + 6 * 40)):
            of = {"Running": goods(net={**dict.fromkeys(range(-4, 0), 10), **dict.fromkeys(range(-56, -52), was), **dict.fromkeys(range(-52, -46), 100)}, cost={**dict.fromkeys(range(-4, 0), 5), **dict.fromkeys(range(-56, -52), was / 2), **dict.fromkeys(range(-52, -46), 50)})}
            r = trading(of, {"Running": [500, 0]}).at_rate("Running", -4, 5)
            self.assertEqual((r["by"], round(r["sells"], 6)), (by, sells))

    def test_what_arrived_since_the_last_whole_week_is_in_the_stock(self):
        r = trading(self.of, {"Running": [330000, 0]}, came={("Running", "2027-04-12"): [20000, 0]}, due=self.due).at_rate("Running", -10, 15)
        self.assertEqual(round(r["ends"]), 330000 + 20000 + 142000 - 337920)      # the shelf that was read had it not yet


class TurnTest(unittest.TestCase):
    def test_the_designs_two_examples(self):
        # C: 186,000 over three months, four month ends averaging 60,500: 3.07, x 4 = 12.3 a year. Running shoes: 1,040,000 over six months at 650,000: 1.6, x 2 = 3.2
        self.assertEqual(round(week.turned(186000, [58000, 61000, 63500, 59500], 3, 12)["turn"], 1), 12.3)
        self.assertEqual(round(week.turned(1040000, [650000] * 7, 6, 12)["turn"], 1), 3.2)
        self.assertIsNone(week.turned(10, [0, 0], 1, 12))

    def test_a_year_of_weeks(self):
        # 100 a week sold and bought again: the stock stands at 2,600, so 5,200 / 2,600 = 2
        of = {"Running": goods(cost=dict.fromkeys(range(-57, 0), 100))}
        r = trading(of, {"Running": [2600, 0]}).turn("Running")
        self.assertEqual((r["turn"], r["over"], r["cost"], r["average"]), (2, 52, 5200, 2600))

    def test_a_chain_of_five_weeks_is_brought_to_a_year_and_says_over_how_many(self):
        # it began on a Tuesday six weeks ago, so five whole weeks: 500 x 52 / 5 = 5,200, by 2,600
        of = {"Running": goods(cost=dict.fromkeys(range(-6, 0), 100))}
        r = trading(of, {"Running": [2600, 0]}, began="2027-03-02").turn("Running")
        self.assertEqual((r["turn"], r["over"]), (2, 5))
        self.assertIsNone(trading(of, {"Running": [2600, 0]}, began="2027-04-06").turn("Running"))      # no whole week yet
        self.assertIsNone(trading(of, began="").turn("Running"))


class ClassTest(unittest.TestCase):
    def test_the_designs_ten_styles(self):
        got = week.classes({s: (v, 1) for s, v in (("Trail Runner", 177408), ("Road Glide", 154880), ("Court Classic", 115440), ("Sprint Lite", 88320), ("Tempo", 63440), ("City Jogger", 36720), ("Kids Dash", 23520), ("Track Spike", 20250), ("Marathon Pro", 17280), ("Retro 77", 3960), ("New", 0), ("Back", -50))})
        self.assertEqual("".join(got[s][0] for s in ("Trail Runner", "Road Glide", "Court Classic", "Sprint Lite", "Tempo", "City Jogger", "Kids Dash", "Track Spike", "Marathon Pro", "Retro 77")), "AAAAABBBCC")
        self.assertEqual((got["New"], got["Back"]), ("No sales", "No sales"))

    def test_on_the_line_and_in_a_tie(self):
        self.assertEqual(week.classes({"a": (80, 1), "b": (15, 1), "c": (5, 1)}), {"a": "A", "b": "B", "c": "C"})      # 80% before it is no longer under 80%
        self.assertEqual(week.classes({"one": (50, 1), "two": (50, 9)}), {"two": "A", "one": "A"})
        self.assertEqual(week.classes({"a": (80, 1), "x": (10, 2), "y": (10, 7)}), {"a": "A", "y": "B", "x": "B"})
        self.assertEqual(week.classes({}), {})

    def test_sold_through_margin_and_the_price_of_one(self):
        self.assertEqual([week.sold_through(*x) for x in ((32, 13), (10, -4), (0, 9), (0, 0), (-3, 5))], [71.1, 100.0, 0.0, None, 0.0])
        self.assertEqual((week.margin(3973, 1580), week.margin(0, 5), week.margin(300, 0)), (60.2, None, None))      # sold, and its till day not closed yet: no cost is known
        self.assertEqual(week.unit_price({"net": 990, "units": 10, "cost": 360, "cost_units": 9}), (99, 40))
        self.assertEqual(week.unit_price({"net": 990, "units": 0, "cost": 0, "cost_units": 0}), (0, 0))


class WhereTest(unittest.TestCase):
    """Two stores and a new one, two categories; the plan asks footwear for 5% more than last year and bags for 10% less."""

    def setUp(self):
        of = {"Running": goods(cost={-53: 1000, -1: 700}), "Bags": goods(cost={-53: 500, -1: 480})}
        days = {"2027-04": 30}
        plans = {("Footwear", "2027-04"): 1050 / 7 * days["2027-04"], ("Bags", "2027-04"): 450 / 7 * days["2027-04"]}
        self.t = trading(of, plans=plans, start=MONDAY)      # the week looked at is 5 to 11 April
        cells = {("Running", "Utica", 0, -1): [600, 6], ("Running", "Utica", 1, -1): [1000, 10], ("Bags", "Utica", 0, -1): [420, 4], ("Bags", "Utica", 1, -1): [400, 4],
                 ("Running", "Troy", 0, -1): [1100, 11], ("Running", "Troy", 1, -1): [1000, 10], ("Boots", "Olean", 0, -1): [300, 3], ("Boots", "Shut", 1, -1): [50, 1], ("Bags", "", 0, -1): [70, 1]}
        self.w = week.Where(self.t, [-1], cells, {("Running", "Utica"): [90, 9], ("Bags", "Utica"): [10, 1]})

    def test_what_the_plan_asks_is_last_year_moved_as_the_plan_moves_it(self):
        # the chain: 1,050 on 1,000 and 450 on 500. Of footwear's 2,000 this year 1,700 is of the two stores that sold in both, and of last year's 2,050 they had 2,000; of bags 420 of 490, and all of the 400
        self.assertAlmostEqual(self.t.pace("Footwear", [-1]), 1.05)
        self.assertAlmostEqual(self.w.pace("Footwear"), 1.05 * (1700 / 2000) / (2000 / 2050))
        self.assertAlmostEqual(self.w.pace("Bags"), 0.9 * 420 / 490)
        self.assertEqual((self.w.pace("Running"), self.w.pace("All")), (None, None))      # no plan of their own

    def test_a_store_is_asked_for_its_own_last_year_by_each_category(self):
        # Utica: footwear 1,000 x 0.9148 = 914.81 and it sold 600; bags 400 x 0.7714 = 308.57 and it sold 420: footwear drags it, 203 behind in all
        self.assertEqual([round(v, 2) for v in self.w.asked()["Utica"]], [1223.38, 1020])
        self.assertEqual([round(v, 2) for v in self.w.asked()["Troy"]], [914.81, 1100])
        self.assertEqual(sorted(self.w.asked()), ["Troy", "Utica"])      # one that opened since, or shut, is asked for nothing

    def test_a_new_stores_growth_is_not_asked_of_the_old_ones(self):
        """The chain planned 20% more and is on its plan, all of it by a store that opened: the two old ones sold what they sold last year, and are asked for that."""
        t = trading({"Bags": goods(net={-1: 1680}, cost={-53: 560, -1: 672})}, plans={("Bags", "2027-04"): 672 / 7 * 30})
        w = week.Where(t, [-1], {("Bags", "Oak", 0, -1): [900, 9], ("Bags", "Oak", 1, -1): [1000, 10], ("Bags", "Mill", 0, -1): [500, 5], ("Bags", "Mill", 1, -1): [400, 4], ("Bags", "New", 0, -1): [280, 2]}, {})
        self.assertEqual({s: tuple(round(v, 6) for v in x) for s, x in w.asked().items()}, {"Oak": (1000, 900), "Mill": (400, 500)})

    def test_same_stores_leave_out_one_that_opened_and_one_that_shut(self):
        d = self.w.departments()
        self.assertEqual(d["Footwear"][:6], [2000, 20, 2050, 21, 1700, 2000])
        self.assertEqual((week.change(*d["Footwear"][4:6]), week.change(5, 0)), (-15.0, None))
        self.assertEqual(d["Boots"][4:], [0, 0, set()])
        self.assertEqual(d["Bags"][:2], [490, 5])            # an invoice that names no store is in the chain's figure, and in no comparison
        self.assertEqual(d["Bags"][4:6], [420, 400])

    def test_the_departments_of_a_store_add_to_it(self):
        u = self.w.departments("Utica")
        self.assertEqual((u["All"][:4], u["Footwear"][:4], u["Bags"][:4]), ([1020, 10, 1400, 14], [600, 6, 1000, 10], [420, 4, 400, 4]))
        self.assertEqual(self.w.by_store()["Utica"][:4], u["All"][:4])
        self.assertEqual({s: f[0] for s, f in self.w.by_store("Footwear").items()}, {"Utica": 600, "Troy": 1100, "Olean": 300, "Shut": 0})
        self.assertEqual(self.w.stock_by(lambda g, s: (s,)), {"Utica": [100, 10]})

    def test_a_week_older_than_the_ledger_has_no_pace(self):
        t = trading({"Running": goods(cost={-57: 500})}, plans={("Footwear", "2027-03"): 3100})      # of the two weeks a year ago, one was read
        self.assertEqual((t.pace("Footwear", [-5]), t.pace("Footwear", [-6, -5])), (1.4, None))


if __name__ == "__main__":
    unittest.main()
