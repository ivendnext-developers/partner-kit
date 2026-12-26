"""The view *By week* end to end against the stand-in retailer: a week beside the same week last year and beside its plan, which stores it was, which categories a store was, one category week by week; and the
*Trading weeks* the pass keeps. The day is Friday 12 February 2027; the site's week starts on Sunday, so last week is 31 January to 6 February. Every figure is worked out by hand."""

import datetime
import json
import time
import unittest

from standin import NOW, TODAY
from test_making import Making

import app  # noqa: E402, I001
import grid  # noqa: E402
import rng  # noqa: E402
import week  # noqa: E402
from retailer import Late, TenantError  # noqa: E402

LAST, YEAR_AGO, FEB, JAN = "2027-02-03", "2026-02-04", "2027-02", "2027-01"      # a Wednesday, and the Wednesday 52 weeks before


class Trading(Making):
    """Last week: shoes sold 900 for 9 at Oak Street and 500 for 5 at Mill Road, boots 300 for 2 at Oak Street. A year ago: shoes 1,000 at Oak Street and 400 at Mill Road, boots 200 at Oak Street."""

    def setUp(self):
        super().setUp()
        d = self.d
        d.t["Stock Ledger Entry"].clear()
        d.t["Bin"].clear()
        d.t["Purchase Receipt"].clear()
        d.till("Oak 1", "Oak Street")
        d.till("Mill 1", "Mill Road")
        d.rang("SHOE", 11, 1, "2025-02-03")                  # the chain sold two years ago already
        d.rang("SHOE", 1000, 10, YEAR_AGO, cost=400)
        d.rang("SHOE", 400, 4, YEAR_AGO, till="Mill 1", cost=160, store="Mill Road")
        d.rang("BOOT", 200, 2, YEAR_AGO, cost=100)
        d.rang("SHOE", 1000, 10, LAST, cost=400)
        d.rang("SHOE", -100, -1, "2027-02-05", cost=-40)     # brought back
        d.rang("SHOE", 500, 5, LAST, till="Mill 1", cost=200, store="Mill Road")
        d.rang("BOOT", 300, 2, LAST, cost=100)
        d.rang("SHOE", 9999, 99, LAST, mode="Order")         # an order: its sale is on its invoice
        d.rang("SHOE", 8888, 88, LAST, mode="Quotation")
        d.rang("SHOE", 7777, 77, LAST, company="Bay")
        d.came("SHOE", 700, "2027-02-02", units=7)
        d.left("SHOE", -700, "2027-02-02", kind="Purchase Receipt", units=-7)
        d.worth("SHOE", 2000, units=40)
        d.worth("SHOE", 500, "Mill Road", units=10)
        d.worth("BOOT", 300, units=6)

    def wk(self, page="otb", **body):
        a = self.ask("otb_week", page, company="Ace", **body)
        self.assertEqual(a["state"], "ok", a)
        return a

    def where(self, page="otb", **body):
        a = self.ask("otb_where", page, company="Ace", **body)
        self.assertEqual(a["state"], "ok", a)
        return a

    def plan_it(self, sales=5600, category="Shoes", months=(JAN, FEB)):
        """Planned sales of these months, the same each: 5,600 in a month of 28 days is 200 a day. A year ago every week of them sold as last week's did, so each week's part of a month is its days'."""
        for k in (-6, -5, -4, -3, -2, 0, 1, 2, 3):
            self.d.rang("SHOE", 1400, 14, (datetime.date(2027, 2, 10) + datetime.timedelta(days=7 * k - 364)).isoformat(), till="Shut 1")
        for m in months:
            self.d.insert(rng.BUDGET, {"item_group": category, "month": f"{m}-01", "company": "Ace", "budget": 0, "no_budget": 1, "planned_sales": sales * (31 / 28 if m == JAN else 1), "plan_typed": "sales"})

    @staticmethod
    def row(a, name, rows="rows"):
        return next(r for r in a[rows] if r[0] == name)[2 if rows == "rows" else 1]


class WeekTest(Trading):
    def test_last_week_beside_the_same_week_last_year(self):
        a = self.wk()
        #      sales units  last year  same  cost planned  stock  units arrived
        self.assertEqual(self.row(a, "Shoes"), [1400, 14, 1400, 14, 0, 560, None, 2500, 50, 700, 7])
        self.assertEqual(self.row(a, "Boots"), [300, 2, 200, 2, 50, 100, None, 300, 6, 0, 0])
        self.assertEqual((self.row(a, "All Item Groups")[:5], a["total"][:5], a["total"][11:]), ([1700, 16, 1600, 16, 6.2], [1700, 16, 1600, 16, 6.2], []))
        self.assertEqual((a["span"], a["weeks"][52 - 1], a["weeks"][0][0], a["weeks"][-1][0], a["category"], a["since"]), ([-1, -1], [-1, "2027-01-31", "2027-02-06"], -52, 26, "Shoes", ""))

    def test_an_invoice_beside_the_tills_counts_and_one_a_till_made_does_not(self):
        d = self.d
        d.billed("BOOT", 150, 1, LAST, store="Mill Road")
        d.billed("BOOT", 5000, 9, LAST, closes=1)            # the till's sales again
        d.billed("BOOT", 6000, 9, LAST, opening="Yes")       # a balance brought from the old system
        n = d.billed("BOOT", 80, 1, "2027-01-05", store="Pier 9")
        d.billed("BOOT", -80, -1, LAST, store=None, against=n)      # given back: at the store of the invoice it gives back
        d.billed("BOOT", 60, 1, LAST, store=None, place="Pier 9")      # none on the invoice: its line's
        self.assertEqual(self.row(self.wk(), "Boots")[:2], [510 - 80, 3])      # 300 + 150 + 60 - 80
        self.assertEqual({s: c[:2] for s, c in self.where(category="Boots")["stores"]}, {"Oak Street": [300, 2], "Mill Road": [150, 1], "Pier 9": [-20, 0]})

    def test_a_week_that_starts_on_monday_where_the_site_says_so(self):
        self.d.rang("BOOT", 40, 1, "2027-01-31")             # a Sunday
        self.assertEqual(self.row(self.wk(), "Boots")[0], 340)
        self.d.t["System Settings"]["System Settings"]["first_day_of_the_week"] = "Monday"
        a = self.wk()                                        # the day's reading was by the other weeks: it is made again
        self.assertEqual((self.row(a, "Boots")[0], a["weeks"][51]), (300, [-1, "2027-02-01", "2027-02-07"]))

    def test_the_plan_stands_beside_what_was_sold_at_cost(self):
        self.plan_it()                                       # 7 days at 200
        a = self.wk()
        self.assertEqual((self.row(a, "Shoes")[5:7], self.row(a, "Boots")[6], a["plans"]), ([560, 1400], None, 1))
        self.assertEqual(a["total"][5:7] + a["total"][11:], [660, None, 1400, 560])      # boots has no plan: its cost is not set against the shoes' plan

    def test_four_weeks_are_the_last_four_and_one_older_week_is_that_one(self):
        self.d.rang("BOOT", 70, 1, "2027-01-12", cost=30)
        self.assertEqual((self.row(self.wk(span="4"), "Boots")[:2], self.wk(span="4")["span"]), ([370, 3], [-4, -1]))
        a = self.wk(span="-4")
        self.assertEqual((a["span"], self.row(a, "Boots")[0], self.row(a, "Shoes")[7:9]), ([-4, -4], 70, [2500 + 560 - 700, 57]))      # at that week's end: what sold since is still there, what came since is not
        self.assertEqual([self.wk(span=x)["span"] for x in ("0", "9", "-99", "x", None)], [[-1, -1]] * 5)

    def test_a_chain_that_began_lately_is_told_from_when_last_year_answers(self):
        self.d.t["POS Invoice"].clear()
        self.assertEqual(self.wk(fresh=1)["since"], "No sales are kept in iVendNext yet.")
        self.d.rang("SHOE", 10, 1, "2026-08-05")
        a = self.wk(fresh=1)
        self.assertEqual(a["since"], "Sales are kept in iVendNext since 5 August 2026, so last year answers from the week of 8 August 2027.")      # 52 weeks after Sunday 9 August 2026
        self.assertEqual(self.row(a, "Shoes")[2:4], [None, None])

    def test_a_reader_reads_it_and_one_kept_to_a_store_is_told(self):
        self.open(page="otb_look")
        self.assertEqual(self.row(self.wk("otb_look"), "Boots")[0], 300)
        a = self.open(page="week")                           # the menu's own row for it: it reads the weeks, and has no other call
        self.assertEqual((a["week"], a["plans"], self.row(self.wk("week"), "Boots")[0], self.ask("otb_read", "week", company="Ace")["state"]), (1, False, 300, "unknown"))
        self.d.put("User Permission", "UP1", user=self.who, allow="Warehouse", for_value="Oak Street", applicable_for="", hide_descendants=0)
        a = self.ask("otb_week", "otb", company="Ace")
        self.assertEqual((a["state"], "whole chain" in a["why"]), ("refused", True))


class WhereTest(Trading):
    def test_the_stores_of_a_category_the_one_furthest_behind_first(self):
        a = self.where(category="Shoes")
        # Oak Street 900 on 1,000; Mill Road 500 on 400
        self.assertEqual(a["stores"], [["Oak Street", [900, 9, 1000, 10, -10, None, None, 2000, 40, 1]], ["Mill Road", [500, 5, 400, 4, 25, None, None, 500, 10, 1]]])

    def test_the_categories_of_a_store_beside_what_the_plan_asks(self):
        # the plan has 1,400 for the week at cost, last year's week cost 560: 2.5 for each 1, so Oak Street is asked for 2,500 and Mill Road for 1,000
        self.plan_it()
        a = self.where(store="Oak Street")
        self.assertEqual({r[0]: r[2][:7] for r in a["rows"]}, {"All Item Groups": [1200, 11, 1200, 12, 0, 2500, 900], "Shoes": [900, 9, 1000, 10, -10, 2500, 900], "Boots": [300, 2, 200, 2, 50, None, None]})
        self.assertEqual({r[0]: r[2][7:9] for r in a["rows"]}, {"All Item Groups": [2300, 46], "Shoes": [2000, 40], "Boots": [300, 6]})      # what this store holds, not the chain
        self.assertEqual([[s, c[5:7]] for s, c in self.wk()["stores"]], [["Oak Street", [2500, 900]], ["Mill Road", [1000, 500]]])
        self.assertEqual([[s, c[5:7]] for s, c in self.where(category="Shoes")["stores"]], [["Oak Street", [2500, 900]], ["Mill Road", [1000, 500]]])
        self.assertEqual((self.where(category="Shoes")["pace"], self.where(category="Boots")["pace"]), (2.5, None))

    def test_the_furthest_behind_stands_first_though_another_sells_more(self):
        self.d.rang("SHOE", 300, 3, "2027-02-02")            # Oak Street sells the most and is ahead of its last year; Mill Road falls behind its own
        self.d.rang("SHOE", 200, 2, YEAR_AGO, till="Mill 1")
        self.assertEqual([(s, c[0], c[4]) for s, c in self.where(category="Shoes")["stores"]], [("Mill Road", 500, -16.7), ("Oak Street", 1200, 20)])
        self.plan_it(2240)                                   # 560 for the week, what last year's cost: as much as last year
        self.wk(fresh=1)
        self.assertEqual([s for s, _c in self.where(category="Shoes")["stores"]], ["Mill Road", "Oak Street"])

    def test_a_department_planned_through_its_categories_is_measured_by_them(self):
        self.d.put("Item Group", "Trail", lft=2.2, rgt=2.8)
        self.d.item("SPIKE", group="Trail")
        self.d.rang("SPIKE", 100, 1, YEAR_AGO, cost=40)
        self.d.rang("SPIKE", 80, 1, LAST, cost=32)
        self.d.insert(rng.BUDGET, {"item_group": "Trail", "month": "2027-01-01", "company": "Ace", "budget": 0, "no_budget": 1, "planned_sales": 0, "plan_typed": "sales"})
        self.d.insert(rng.BUDGET, {"item_group": "Trail", "month": "2027-02-01", "company": "Ace", "budget": 0, "no_budget": 1, "planned_sales": 44, "plan_typed": "sales"})
        # last year all of trail's February stood in this one week, so all 44 are asked of it: 1.1 for each 1 of the 40 it cost
        a = self.wk()
        self.assertEqual((self.row(a, "Trail")[5:7], self.row(a, "Shoes")[5:7], self.row(a, "Shoes")[11:]), ([32, 44], [592, None], [44, 32]))
        self.assertEqual({r[0]: r[2][5:7] for r in self.where(store="Oak Street")["rows"]}, {"All Item Groups": [110, 80], "Shoes": [110, 80], "Trail": [110, 80], "Boots": [None, None]})
        self.assertEqual([c[5:7] for s, c in self.where(category="Shoes")["stores"] if s == "Oak Street"], [[110, 80]])

    def test_a_store_that_opened_since_is_shown_and_not_compared(self):
        self.d.till("Pier 1", "Pier 9")
        self.d.rang("SHOE", 700, 7, LAST, till="Pier 1")
        a = self.wk()
        self.assertEqual(self.row(a, "Shoes")[:5], [2100, 21, 1400, 14, 0])      # in the sales, and not in the same stores
        self.assertEqual(next(c for s, c in self.where(category="Shoes")["stores"] if s == "Pier 9"), [700, 7, 0, 0, None, None, None, 0, 0, 0])

    def test_four_weeks_compare_the_weeks_a_store_sold_in_both_years(self):
        self.d.rang("SHOE", 50, 1, "2027-01-13", till="Mill 1")      # nothing in that week a year ago
        c = next(c for s, c in self.where(category="Shoes", span="4")["stores"] if s == "Mill Road")
        self.assertEqual((c[0], c[4], c[9]), (550, 25, 1))

    def test_a_press_that_names_nothing_is_told_and_what_was_read_answers_the_next(self):
        for body in ({}, {"store": "Nowhere"}, {"category": "Nothing"}, {"store": 7}):
            self.assertEqual(self.ask("otb_where", "otb", company="Ace", **body)["why"], "Press a category or a store.")
        self.d.calls.clear()
        self.where(category="Boots")
        self.assertEqual([x[1] for x in self.d.calls if x[1] in ("POS Invoice", "Sales Invoice", "Purchase Order")], [])

    def test_nothing_of_it_is_kept_on_a_record(self):
        self.wk()
        was = json.dumps(self.d.t, sort_keys=True, default=str)
        self.where(category="Shoes")
        self.where(store="Mill Road")
        self.assertEqual(json.dumps(self.d.t, sort_keys=True, default=str), was)


class SheetTest(Trading):
    def test_one_category_week_by_week(self):
        self.d.buy("SHOE", 10, 250, "2027-02-10", got=4)     # 150 to come this week: 6 units
        self.d.buy("SHOE", 10, 90, "2027-02-16")
        self.d.came("SHOE", 60, "2027-02-08", units=3)
        self.d.rang("SHOE", 120, 1, "2027-02-08", cost=50)
        self.plan_it()
        a = self.wk(category="Shoes", from_week=-1, to_week=2)
        #                         sales u  last year    cost  plan   stock     arrived   to come
        self.assertEqual(a["sheet"][0], [-1, 1400, 14, 1400, 14, 560, 1400, 2550, 51, 700, 7, None, None])      # the shelves, and what sold since
        self.assertEqual(a["sheet"][1], [0, 120, 1, 1400, 14, 50, 1400, 2500, 50, 60, 3, 150, 6])
        self.assertEqual(a["sheet"][2], [1, None, None, 1400, 14, None, 1400, None, None, None, None, 90, 10])
        self.assertEqual((a["sheet"][3][0], a["sheet"][3][6], a["season"]), (2, 1400, [-1, 2]))
        # one week at 1,400 for 560 at cost: three weeks more; 2,550 + 60 arrived + 240 to come - 1,680
        self.assertEqual(a["said"], ["At the pace of last week, level with the same week last year, Shoes sells 5,600 this season at selling price, and ends it with 1,170 of stock at cost, 49.1 weeks' worth."])      # last year sold none in the 46 weeks after these; then these come round again, at 560 a week

    def test_a_week_in_two_months_is_asked_for_what_each_months_days_sold(self):
        """The week of 31 January 2027 has one day of January. A year ago that day's Sunday, 1 February 2026, sold 600 beside the 1,400 of the days that are February's now."""
        self.d.rang("SHOE", 600, 6, "2026-02-01", till="Shut 1")
        self.plan_it()
        # January: four weeks of 1,400 (that of 27 December had its sales on a day of December) and this day's 600: 6,200 x 600 / 6,200. February: 5,600 x 1,400 / 5,600
        self.assertEqual(self.wk(category="Shoes", from_week=-1, to_week=0)["sheet"][0][6], 600 + 1400)

    def test_the_season_is_hers_to_pick_and_stays_inside_the_year(self):
        self.assertEqual([self.wk(**{"from_week": a, "to_week": b})["season"] for a, b in ((-5, -9), (-99, 99), (3, 5), (None, None))], [[-5, -5], [-52, 26], [3, 5], [-13, 12]])
        # by its days, a week on: 31 January to 20 February are now the weeks -3 to -1, since 21 February is a Sunday; and one that ended five weeks ago is no longer opened on
        self.move(9)
        self.assertEqual([self.wk(from_day=a, to_day=b)["season"] for a, b in (("2027-01-31", "2027-02-20"), ("2026-12-01", "2027-01-16"), ("x", None))], [[-3, -1], [-13, 12], [-13, 12]])

    def test_orders_are_read_anew_when_it_opens_and_not_at_the_next_press(self):
        self.wk()
        self.d.buy("SHOE", 10, 90, "2027-02-16")
        self.assertEqual(self.wk(again=1)["sheet"][14][11], 0)
        self.assertEqual(self.wk()["sheet"][14][11], 90)


class KeptTest(Trading):
    def weeks(self, category="Shoes"):
        return {r["week"]: r for r in self.d.all(rng.WEEK, item_group=category)}

    def test_the_pass_writes_the_weeks_of_the_first_levels_once_a_day(self):
        self.plan_it(months=(FEB,))
        self.d.buy("SHOE", 10, 90, "2027-02-16")
        self.run_pass()
        w = self.weeks()["2027-01-31"]
        self.assertEqual({k: w[k] for k in ("sales", "last_year", "units", "units_last_year", "cost", "margin", "stock_at_end", "stock_units", "arrived", "arrived_units", "last_day", "last_whole_week", "company", "planned_sales")},
                         {"sales": 1400, "last_year": 1400, "units": 14, "units_last_year": 14, "cost": 560, "margin": 60, "stock_at_end": 2500, "stock_units": 50, "arrived": 700, "arrived_units": 7, "last_day": "2027-02-06", "last_whole_week": 1, "company": "Ace", "planned_sales": 0})      # a day of it is January's, which has no plan
        self.assertEqual((self.weeks()["2027-02-14"]["still_to_come"], self.weeks()["2027-02-14"]["planned_sales"], self.weeks()["2027-02-14"]["last_whole_week"]), (90, 1400, 0))
        self.assertEqual({r["item_group"] for r in self.d.all(rng.WEEK)}, {"Shoes", "Boots"})      # not the root
        self.assertEqual(max(self.weeks()), "2027-02-21")    # the plan ends with February: a week ahead with last year alone is not kept
        self.assertEqual(sum(r["last_whole_week"] for r in self.d.all(rng.WEEK)), 2)
        self.d.calls.clear()
        self.run_pass()
        self.assertEqual([x for x in self.d.calls if x[1] in ("Stock Ledger Entry", rng.WEEK)], [])

    def test_a_category_says_which_department_it_is_in(self):
        """Both planners of 26 December 2026 picked the departments out of *Stock turn by category* by hand."""
        self.d.put("Item Group", "Trail", lft=2.2, rgt=2.8)
        self.d.item("PEAK", group="Trail")
        self.d.rang("PEAK", 100, 1, LAST, cost=40)
        self.put(("Trail", FEB, "100"))
        self.run_pass()
        self.assertEqual({r["item_group"]: r["part_of"] for r in self.d.all(rng.WEEK)}, {"Shoes": "", "Boots": "", "Trail": "Shoes"})

    def test_the_turn_stands_on_the_last_whole_week_and_can_be_worked_out_again(self):
        self.run_pass()
        w = self.weeks()["2027-01-31"]
        # 52 weeks to 6 February: 560 at cost; the stock was 2,500 at the end, 2,360 for the 51 weeks between (the 560 sold and 700 come of last week, turned back) and at the start
        self.assertEqual((w["year_cost"], w["turn_weeks"]), (560, 52))
        self.assertAlmostEqual(w["average_stock"], round((2500 + 52 * 2360) / 53, 2))
        self.assertEqual(w["stock_turn"], round(560 / ((2500 + 52 * 2360) / 53), 2))      # as the record shows it
        self.assertEqual([r["stock_turn"] for d, r in self.weeks().items() if d != "2027-01-31" and r["stock_turn"]], [])

    def test_the_next_week_moves_the_mark_and_writes_what_changed_alone(self):
        self.run_pass()
        n = len(self.d.all(rng.WEEK))
        old = self.weeks()["2027-01-31"]
        self.d.rang("SHOE", 100, 1, "2027-02-09", cost=40)
        self.d.worth("SHOE", 1960, units=39)
        self.d.calls.clear()
        self.run_pass(3)                                     # Monday 15 February
        w = self.weeks()
        self.assertEqual((w["2027-01-31"]["last_whole_week"], w["2027-01-31"]["stock_turn"], w["2027-02-07"]["last_whole_week"], w["2027-02-07"]["sales"]), (0, 0, 1, 100))
        self.assertEqual(old["name"], w["2027-01-31"]["name"])
        self.assertLessEqual(len([x for x in self.d.calls if x[0] == "update" and x[1] == rng.WEEK]), 6)
        self.assertGreaterEqual(len(self.d.all(rng.WEEK)), n)

    def test_weeks_from_before_the_week_started_on_another_day_go(self):
        self.run_pass()
        self.d.t["System Settings"]["System Settings"]["first_day_of_the_week"] = "Monday"
        self.run_pass(1)
        self.assertEqual({datetime.date.fromisoformat(d).weekday() for d in self.weeks()}, {0})

    def test_a_pass_cut_off_goes_on_with_the_next(self):
        site = app.Site(self.d, self.svc.now())
        real, self.svc.write_weeks = self.svc.write_weeks, lambda *a: (_ for _ in ()).throw(Late())
        with self.assertRaises(Late):
            self.svc.keep_weeks(self.d, site, time.monotonic() + 900)
        self.svc.write_weeks = real
        self.assertGreater(self.svc.keep_weeks(self.d, site, time.monotonic() + 900), 0)
        with self.assertRaises(Late):
            self.d.t[rng.READING].clear()
            self.svc.keep_weeks(self.d, site, time.monotonic() + 60)      # not begun with a minute left

    def test_tills_that_do_not_answer_hold_up_neither_the_budget_nor_another_company(self):
        self.d.put("Company", "Bay", default_currency="USD", lft=3, rgt=4)
        self.d.store("Quay", company="Bay")
        self.d.rang("SHOE", 90, 1, LAST, company="Bay", cost=30)
        away = lambda what, *about: TenantError("GET POS Invoice -> TimeoutError") if about[0] == "POS Invoice" and ["company", "=", "Ace"] in about[1] else None      # noqa: E731
        self.d.fail = away
        self.assertEqual(self.of(self.plan(), "Shoes", FEB)[0], 560)      # last year at cost, from the ledger alone
        a = self.ask("otb_week", "otb", company="Ace")
        self.assertEqual((a["state"], a["why"]), ("slow", "iVendNext did not answer in time. Try again in a minute."))
        self.d.t[rng.READING].clear()
        self.svc.pass_site(self.d)
        self.assertEqual({r["company"] for r in self.d.all(rng.WEEK)}, {"Bay"})
        self.d.calls.clear()
        self.svc.pass_site(self.d)
        self.assertEqual([x for x in self.d.calls if x[1] == "Stock Ledger Entry"], [])      # not every five minutes
        self.d.fail, self.day = None, 1 / 24
        self.run_pass()
        self.assertEqual({r["company"] for r in self.d.all(rng.WEEK)}, {"Ace", "Bay"})

    def test_a_week_the_site_refuses_is_written_again_tomorrow_and_said(self):
        self.run_pass()
        self.day = 3
        NOW[0] = TODAY + datetime.timedelta(days=3)
        self.d.fail = lambda what, *about: TenantError("PUT -> HTTP 417", 417) if what == "update" and about[0] == rng.WEEK else None
        self.assertIn("trading weeks could not be saved", self.svc.pass_site(self.d)["keep_weeks"])
        self.d.fail = None
        self.run_pass()
        self.assertEqual(self.weeks()["2027-02-07"]["last_whole_week"], 1)

    def test_a_deeper_category_is_kept_where_it_has_a_budget(self):
        self.d.put("Item Group", "Trail", lft=2.2, rgt=2.8)
        self.d.put("Item Group", "Track", lft=2.4, rgt=2.6)
        self.d.item("SPIKE", group="Track")
        self.d.rang("SPIKE", 60, 1, LAST)
        self.run_pass()
        self.assertEqual({r["item_group"] for r in self.d.all(rng.WEEK)}, {"Shoes", "Boots", "Trail"})
        self.d.insert(rng.BUDGET, {"item_group": "Track", "month": "2027-02-01", "company": "Ace", "budget": 5})
        self.run_pass(1)
        self.assertEqual(self.weeks("Track")["2027-01-31"]["sales"], 60)

    def test_the_reading_is_one_and_holds_no_paper_and_no_customer(self):
        self.wk()
        self.plan()
        (r,) = [r for r in self.d.all(rng.READING)]
        self.assertEqual(sorted(grid.unpack(r["size_figures"])), ["began", "goods", "read_at", "shelf", "start"])
        self.assertEqual(self.of(self.plan(), "Shoes", FEB)[0], 560)      # the budget made reads the same one: last February at cost
        self.d.calls.clear()
        self.wk(again=1)
        self.assertEqual([x for x in self.d.calls if x[1] == "Stock Ledger Entry"], [])


if __name__ == "__main__":
    unittest.main()
