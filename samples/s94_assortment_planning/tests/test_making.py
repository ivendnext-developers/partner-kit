"""The budget made, end to end against the stand-in retailer: last year at cost from the stock ledger, planned sales filled, typed and pasted, the planned intake taken as the budget, the first
budget kept, and what the record and the pass keep. The day is 12 February 2027, and every figure is worked out by hand."""

import datetime
import json
import unittest

from standin import NOW, TODAY
from test_budgets import FEB, JAN, MAR, Money
from test_page import context
from test_service import CONF

import budgets  # noqa: E402, I001
import intake  # noqa: E402
import rng  # noqa: E402
from retailer import TenantError  # noqa: E402

APR, MAY = "2027-04", "2027-05"
SPAN = {"company": "Ace", "from": FEB, "months": 3}
LAST, SALES, START, WEEKS, ENDS, INTAKE, BOUGHT, SOLD, BUDGET, FIRST, INNER, INNER_IN, WHY = range(13)


class Making(Money):
    """Shoes sold 1,000 a month last year from February to May, boots 600 in March alone. Shoes are worth 2,300 now: 500 came in and 200 was sold since the first, so 2,000 then."""

    def setUp(self):
        super().setUp()
        self.d.left("SHOE", 50, "2026-01-20")                # the chain sold before the first month that is asked for: every month has its last year
        for m in ("02", "03", "04", "05"):
            self.d.left("SHOE", 1100, f"2026-{m}-08")
            self.d.left("SHOE", -100, f"2026-{m}-20")        # brought back
        self.d.left("BOOT", 600, "2026-03-09", kind="Delivery Note")
        for kind in ("Stock Entry", "Stock Reconciliation"):
            self.d.left("SHOE", 77, "2026-03-10", kind=kind)      # written off, counted: no sale
        self.d.left("SHOE", 9999, "2026-03-02", company="Bay")
        self.d.worth("SHOE", 2300)
        self.d.left("SHOE", 200, "2027-02-05")
        self.d.left("SHOE", -500, "2027-02-03", kind="Purchase Receipt")
        self.d.came("SHOE", 500, "2027-02-03")

    def plan(self, page="otb", **body):
        a = self.ask("otb_plan", page, **{**SPAN, **body})
        self.assertEqual(a["state"], "ok", a)
        return a

    def give(self, **body):
        a = self.ask("otb_plan_set", "otb", **{**SPAN, **body})
        self.assertEqual(a["state"], "ok", a)
        return a

    def fill(self, by="0", w="4", *categories, **more):
        return self.give(fill={"categories": list(categories or ("Shoes",)), "percent": by, "weeks": w}, **more)

    def of(self, a, category="Shoes", month=MAR):
        return self.cell(a, category, month)

    def move(self, days):
        """That many days on from the first, the page opened again."""
        self.day = days
        NOW[0] = TODAY + datetime.timedelta(days=days)
        a = self.ask("open", ctx=context(self.who, CONF["IVN_OTB_SECRET"], at=self.svc.now()))
        self.t["otb"] = a.get("t")

    def take(self, *cells):
        return self.give(budgets=[[*c, ""] if len(c) == 3 else list(c) for c in cells])


class ReadTest(Making):
    def test_last_year_at_cost_is_what_sales_took_out_of_stock(self):
        a = self.plan()
        self.assertEqual([self.of(a, "Shoes", m)[LAST] for m in (FEB, MAR, APR)], [1000, 1000, 1000])
        self.assertEqual([self.of(a, "Boots", MAR)[LAST], self.of(a, "All Item Groups", MAR)[LAST]], [600, 1600])
        self.assertEqual(self.of(a, "Boots", APR)[LAST], 0)      # it sold nothing that month: a figure, and not a blank
        self.assertEqual((self.of(a, "Shoes", FEB)[START], self.of(a, "Shoes", FEB)[SOLD], self.of(a, "Shoes", FEB)[BOUGHT], a["since"], a["read_at"]), (2000, 200, 500, "", "2027-02-12 06:00"))
        self.assertEqual([m[0] for m in self.plan(**{"from": JAN})["months"]], [FEB, MAR])      # a month that is over is not planned
        self.assertEqual(self.ask("otb_plan", "otb", **{**SPAN, "from": "2026-06"})["why"], "The budget is made for the running month and later ones. Pick a later month under From.")

    def test_the_days_first_reading_answers_the_rest_of_the_day(self):
        self.plan()
        self.d.calls.clear()
        self.d.left("SHOE", 40, "2027-02-12")
        self.assertEqual((self.of(self.plan(), month=FEB)[SOLD], [c for c in self.d.calls if c[1] == "Stock Ledger Entry"]), (200, []))
        self.assertEqual(self.of(self.plan(fresh=1), month=FEB)[SOLD], 240)      # Read again reads them again
        self.assertEqual(len(self.d.all(rng.READING)), 1)
        self.move(1)
        self.d.left("SHOE", 5, "2027-02-13")
        self.assertEqual(self.of(self.plan(), month=FEB)[SOLD], 245)

    def test_a_reader_reads_it_and_types_nothing(self):
        self.fill()
        self.open("leo@ace.example", "otb_look")
        self.assertEqual(self.of(self.plan("otb_look"))[SALES], 1000)
        a = self.ask("otb_plan_set", "otb_look", **SPAN, cells=[["Shoes", MAR, "sales", "9", 1000]])
        self.assertEqual((a["state"], a["why"]), ("refused", "Budgets are typed by a range planner or an approver. You can read them."))

    def test_two_companies_are_never_added(self):
        self.d.put("Company", "Bay", default_currency="EUR", lft=3, rgt=4)
        self.d.store("Quay", company="Bay")
        self.d.worth("SHOE", 70, "Quay")
        self.open(page="otb")
        self.assertEqual(self.of(self.plan())[LAST], 1000)
        b = self.plan(company="Bay")
        self.assertEqual((self.of(b)[LAST], self.of(b, month=FEB)[START]), (9999, 70))


PAST = "Weeks that run past April 2027 count last year's sales, moved as you planned it: press a category to see by how much."


class FillTest(Making):
    def test_one_percentage_and_the_weeks_give_a_season(self):
        # ten per cent up: 1,100 a month. February ends with 2,000 + 500 - 1,100 = 1,400. Four weeks after March: 28 of April's 30 days, 1,026.67: 1,100 + 1,026.67 - 1,400 = 726.67.
        # March ends with 1,400 + 727 - 1,100 = 1,027. After April: May, not planned, as last year a tenth up, as April is: 1,100 x 28 / 31 = 993.55: 1,100 + 993.55 - 1,027 = 1,066.55
        a = self.fill("10")
        self.assertEqual([self.of(a, month=m)[SALES] for m in (FEB, MAR, APR)], [1100, 1100, 1100])
        self.assertEqual([self.of(a, month=m)[START:INTAKE + 1] for m in (MAR, APR)], [[1400, 4, 1026.67, 727], [1027, 4, 993.55, 1067]])
        self.assertEqual((a["set"], a["said"], a["totals"][1:], self.of(a, month=FEB)[INTAKE]), (3, [PAST], [[1100, 727], [1100, 1067]], None))
        self.assertEqual([self.of(a, month=m)[-1] for m in (MAR, APR)], ["", "May 2027 is not planned yet: it counts as last year's, 10% up, as April 2027 is planned."])
        r = self.budget("Shoes", MAR)
        self.assertEqual({k: r[k] for k in ("planned_sales", "weeks_to_end", "last_year", "stock_at_start", "planned_intake", "budget", "no_budget", "stands")},
                         {"planned_sales": 1100, "weeks_to_end": 4, "last_year": 1000, "stock_at_start": 1400, "planned_intake": 727, "budget": 0, "no_budget": 1, "stands": "No budget yet: 727 is planned to come in"})

    def test_filling_again_says_what_it_wrote_over(self):
        self.fill("10")
        self.give(cells=[["Shoes", MAR, "sales", "1,300", 1100]])
        self.assertEqual(self.fill("10")["said"], ["1 figure that was there before was written over.", PAST])

        self.give(cells=[["Shoes", MAR, "weeks", "10", 4]])
        self.assertEqual(self.fill("", "4")["said"], ["1 figure that was there before was written over.", PAST])      # the weeks she gave one month too

    def test_a_season_ahead_fills_the_months_before_it_that_have_none(self):
        """March is on the screen first, and starts with what February ends with."""
        self.give(cells=[["Shoes", FEB, "weeks", "", ""]])
        a = self.fill("10", "4", **{"from": MAR, "months": 2})
        self.assertEqual(([self.of(a, month=m)[INTAKE] for m in (MAR, APR)], a["said"]), ([727, 1067], ["February 2027 had no planned sales and was filled too: each month starts with what the one before it ends with.", PAST]))
        self.give(cells=[["Shoes", FEB, "sales", "1,000", 1100]])
        self.assertEqual(self.of(self.fill("10", "4", **{"from": MAR, "months": 2}), month=MAR)[START], 1500)      # one that has its figure keeps it

    def test_a_season_ahead_with_no_last_year_before_it_says_where_to_begin(self):
        for n in [n for n, r in self.d.t["Stock Ledger Entry"].items() if r["posting_date"] < "2026-03-01"]:
            del self.d.t["Stock Ledger Entry"][n]
        self.d.left("SHOE", 1, "2026-03-02")
        a = self.fill("0", "4", **{"from": MAR, "months": 2})
        self.assertEqual((self.of(a)[INTAKE], a["said"]), (None, ["February 2027 has no planned sales yet, and nothing can be worked out before it does: pick February 2027 under From.", PAST]))

    def test_a_month_that_sold_nothing_last_year_is_said(self):
        self.assertEqual(self.fill("-100", "0", "Shoes")["said"], [])      # 100% less is the nought she asked for: they did sell
        self.assertEqual(self.fill("0", "4", "Boots")["said"], ["Boots sold nothing in some of these months last year, so 0 is planned there. Type over it where that is wrong.", PAST])

    def test_a_plan_is_no_budget(self):
        self.fill()
        a = self.otb()
        self.assertEqual((self.cell(a, "Shoes")[0], a["totals"], a["first"]), (None, [0, 0, 0], ""))
        self.run_pass()
        self.assertEqual((self.budget("Shoes", MAR)["stands"][:14], self.cell(self.otb(), "Shoes")[0]), ("No budget yet:", None))

    def test_a_category_that_sold_nothing_and_a_month_with_no_last_year_are_said_and_left(self):
        a = self.fill("0", "4", "Shoes", "Boots")
        self.assertEqual([self.of(a, "Boots", m)[SALES] for m in (FEB, MAR, APR)], [0, 600, 0])      # it sold in March alone: nothing is a plan too
        self.d.item("HAT", group=self.d.put("Item Group", "Hats", lft=6, rgt=7))
        self.open(page="otb")
        a = self.fill("0", "", "Hats", "Shoes", **{"from": "2028-01", "months": 2})
        self.assertEqual(a["said"][-2:], ["February 2028 has no whole month a year earlier to start from: type the planned sales.", "Hats sold nothing in the last year: type the planned sales of any you will sell."])
        self.assertFalse(self.of(a, "Hats", "2028-01"))      # not even a nought

    def test_weeks_that_run_past_are_said_of_a_category_with_sales_or_a_plan_alone(self):
        """Two empty item groups stand on every new site. They get the weeks with the rest, and no planned sales: the months she filled were called last year's for their sake."""
        for i, g in enumerate(("Products", "Services")):
            self.d.item(f"NONE{i}", group=self.d.put("Item Group", g, lft=6 + 2 * i, rgt=7 + 2 * i))
        self.open(page="otb")
        names, early = ("Products", "Services", "Shoes"), PAST.replace("April", "March")
        self.assertEqual(self.fill("", "4", "Products", "Services")["said"], [])      # nothing sold and nothing planned: nothing they could count
        self.assertEqual(self.fill("", "4", *names)["said"], [early])      # sales last year and no plan: they count as last year's, and that is said
        self.assertEqual(self.fill("10", "4", *names)["said"], ["Products, Services sold nothing in the last year: type the planned sales of any you will sell.", PAST])      # April is the last month filled, not March
        self.give(cells=[["Products", MAR, "sales", "500", ""]])
        self.assertEqual(self.fill("", "4", *names)["said"], [early])      # a plan and no sales last year: the same

    def test_nor_of_a_department_whose_categories_are_planned(self):
        self.give(cells=[["Shoes", m, "sales", "1,100", ""] for m in (FEB, MAR, APR)])
        self.assertEqual(self.fill("", "4", "All Item Groups", "Shoes")["said"], [PAST])      # the department has no plan of its own, and is worked out from Shoes

    def test_what_is_no_percentage_is_refused_whole(self):
        for by, w, why in (("ten", "", "ten could not be read. Write the change as a percentage, as 5 or -3."), ("5", "99", "99 could not be read. Write the weeks as a number from 0 to 52."), ("", "", "Type a percentage first: 0 plans the same as last year. Or the weeks of stock to end with.")):
            a = self.ask("otb_plan_set", "otb", **SPAN, fill={"categories": ["Shoes"], "percent": by, "weeks": w})
            self.assertEqual((a["state"], a["why"], self.d.all(rng.BUDGET)), ("refused", why, []))

    def test_a_parent_and_a_child_are_not_added_twice(self):
        a = self.fill("0", "4", "Shoes", "Boots", "All Item Groups")
        self.assertEqual((self.of(a, "All Item Groups")[SALES], self.of(a, "All Item Groups")[INNER], a["totals"][1][0]), (1600, 1600, 1600))


class TypedTest(Making):
    def test_planned_sales_typed_and_pasted_and_the_weeks(self):
        a = self.give(cells=[["Boots", FEB, "sales", "0", ""], ["Boots", MAR, "sales", "1,000", ""], ["Boots", MAR, "weeks", "2", ""]])
        # nothing in stock: 1,000 + 14 days of April, 0 a year ago: 1,000
        self.assertEqual((self.of(a, "Boots", FEB)[SALES], self.of(a, "Boots", MAR)[INTAKE], a["set"]), (0, 1000, 2))
        a = self.give(paste={"rows": [["", "Jan 2027", "Mar 2027"], ["boots", "5", "2 000"], ["Shoes", "", "700"]], "categories": ["Boots"], "months": [MAR]})
        self.assertEqual((self.of(a, "Boots", MAR)[SALES], self.of(a, "Shoes", MAR)[SALES], a["said"]), (2000, 700, ["January 2027 is over: nothing is planned there."]))
        a = self.give(cells=[["Boots", MAR, "sales", "tbc", 2000], ["Boots", MAR, "weeks", "x", 2]])
        self.assertEqual(self.of(a, "Boots", MAR)[SALES:START], [2000])
        self.assertEqual([s[:27] for s in a["said"]], ["1 figure could not be read ", "Write the weeks as a number"])

    def test_two_people_never_write_over_each_other(self):
        self.fill()
        a = self.give(cells=[["Shoes", MAR, "sales", "5", 900]])
        self.assertEqual((self.of(a)[SALES], a["said"][0][:46]), (1000, "Somebody else changed 1 planned figure since th"[:46]))

    def test_emptied_the_plan_goes_and_a_row_with_nothing_left_too(self):
        self.fill("0", "")
        self.give(cells=[["Shoes", m, "sales", "", 1000] for m in (FEB, MAR, APR)])
        self.assertEqual(self.d.all(rng.BUDGET), [])

    def test_what_is_still_missing_is_said_in_its_place(self):
        a = self.give(cells=[["Shoes", MAR, "sales", "500", ""]])
        self.assertEqual((self.of(a)[INTAKE], self.of(a)[WHY]), (None, "Give February 2027 its planned sales first: each month starts with what the one before it ends with."))

    def test_a_month_typed_again_moves_the_months_after_it_on_their_records_too(self):
        self.fill("10")
        self.give(cells=[["Shoes", MAR, "sales", "1,300", 1100]])
        # March ends with 1,026.67 again, but for its rounding: 1,300 + 1,026.67 - 1,400 = 926.67; April starts with 1,400 + 927 - 1,300 = 1,027
        self.assertEqual([self.budget("Shoes", m)["planned_intake"] for m in (MAR, APR)], [927, 1067])
        self.give(cells=[["Shoes", FEB, "sales", "1,300", 1100]])      # February ends with 1,200
        self.assertEqual([self.budget("Shoes", m)["planned_intake"] for m in (MAR, APR)], [1127, 1067])


class TakenTest(Making):
    def test_the_planned_intake_taken_as_the_budget(self):
        self.fill("10")
        a = self.take(["Shoes", MAR, "727"], ["Shoes", APR, "976"])
        self.assertEqual(([self.of(a, month=m)[BUDGET] for m in (MAR, APR)], [self.of(a, month=m)[INTAKE] for m in (MAR, APR)], a["set"]), ([727, 976], [727, 1067], 2))
        r = self.budget("Shoes", MAR)
        self.assertEqual((r["budget"], r["no_budget"], r["stands"], r["planned_sales"], len(self.d.all(rng.BUDGET))), (727, 0, "727 open", 1100, 3))      # on the row of the plan, not a second one
        self.assertEqual(self.has("Shoes", MAR)[0], 727)

    def test_a_budget_somebody_else_changed_meanwhile_is_not_taken_over(self):
        self.fill("10")
        self.put(("Shoes", MAR, "800"))
        a = self.take(["Shoes", MAR, "727"])                 # the screen showed none
        self.assertEqual((self.budget("Shoes", MAR)["budget"], a["said"][0][:33]), (800, "Somebody else changed 1 budget si"))

    def test_every_category_of_a_large_chain_is_taken_at_once(self):
        was, budgets.SET_MOST = budgets.SET_MOST, 1
        self.addCleanup(setattr, budgets, "SET_MOST", was)
        self.fill("10")
        self.assertEqual(self.take(["Shoes", MAR, "727"], ["Shoes", APR, "976"])["set"], 2)

    def test_an_order_overdue_since_last_month_is_counted_with_no_budget(self):
        self.fill("10")
        self.d.buy("SHOE", 1, 727, "2027-01-25")
        self.d.buy("SHOE", 1, 40, "2026-05-05")
        a = self.plan()
        self.assertEqual((self.of(a, month=FEB)[BOUGHT], self.of(a)[INTAKE], a["older"]), (1227, 0, [1, 40]))

    def test_a_budget_given_and_taken_away_the_same_day_was_never_the_first(self):
        self.fill("10")
        self.put(("Shoes", MAR, "7000"))
        self.put(("Shoes", MAR, "", 7000))
        self.move(5)
        self.put(("Shoes", MAR, "900"))
        self.assertEqual(self.budget("Shoes", MAR)["first_budget"], 900)

    def test_a_budget_of_nothing_is_a_budget(self):
        self.fill("-50")                                     # 500 a month: March starts with 2,000 and needs none
        a = self.take(["Shoes", MAR, "0"])
        self.assertEqual((self.of(a)[INTAKE], self.of(a)[BUDGET], self.has("Shoes", MAR)[0]), (0, 0, 0))

    def test_a_budget_typed_on_open_to_buy_stands_on_the_plans_row_and_one_taken_away_leaves_the_plan(self):
        self.fill("10")
        self.put(("Shoes", MAR, "800"))
        self.assertEqual((len(self.d.all(rng.BUDGET)), self.budget("Shoes", MAR)["planned_sales"], self.of(self.plan())[BUDGET]), (3, 1100, 800))
        self.put(("Shoes", MAR, "", 800))
        self.assertEqual((self.budget("Shoes", MAR)["no_budget"], self.of(self.plan())[SALES], self.has("Shoes", MAR)), (1, 1100, 0))

    def test_the_first_budget_is_kept_beside_the_working_one(self):
        self.put(("Shoes", MAR, "7000"))
        self.put(("Shoes", MAR, "700", 7000))                # a slip, put right the same day
        self.assertIsNone(self.cell(self.otb(), "Shoes", MAR)[9])
        self.move(20)                              # 4 March
        a = self.put(("Shoes", MAR, "900", 700), ("Boots", MAR, "50"))
        self.assertEqual((self.cell(a, "Shoes", MAR)[9], self.cell(a, "Boots", MAR)[9], a["totals"][2][9]), (700, None, 750))      # 700 and 50, where 950 stands
        self.assertEqual((self.budget("Shoes", MAR)["first_budget"], self.of(self.plan(**{"from": MAR}))[FIRST]), (700, 700))

    def test_a_change_that_waits_says_the_budget_that_was_taken(self):
        self.fill("10")
        self.d.calls.clear()
        self.take(["Shoes", MAR, "727"])
        self.assertTrue([c for c in self.d.calls if c[1] == rng.CHANGE])      # say_again looked at what waits


class PassTest(Making):
    def test_a_file_imported_again_loses_neither_the_plan_nor_the_first_budget(self):
        self.fill("10")
        self.take(["Shoes", MAR, "727"])
        self.move(1)
        self.d.insert(rng.BUDGET, {"item_group": "Shoes", "month": "2027-03-31", "company": "Ace", "budget": 900})
        a = self.plan()                                      # before the pass, the page reads the two as one
        self.assertEqual((self.of(a)[SALES], self.of(a)[BUDGET], self.of(a)[FIRST]), (1100, 900, 727))
        self.run_pass()
        (r,) = [b for b in self.d.all(rng.BUDGET) if b["month"][:7] == MAR]
        self.assertEqual((r["budget"], r["planned_sales"], r["weeks_to_end"], r["first_budget"], r["stands"], r["planned_intake"]), (900, 1100, 4, 727, "900 open", 727))

    def test_a_budget_of_nothing_stays_one_when_planned_sales_are_imported_over_it(self):
        self.fill("-50")
        self.take(["Shoes", MAR, "0"])
        self.d.insert(rng.BUDGET, {"item_group": "Shoes", "month": "2027-03-01", "company": "Ace", "budget": 0, "planned_sales": 640})
        for _ in range(2):
            self.run_pass()
            r = self.budget("Shoes", MAR)
            self.assertEqual((r["no_budget"], r["budget"], r["planned_sales"], len(self.d.all(rng.BUDGET, item_group="Shoes"))), (0, 0, 640, 3))

    def test_planned_sales_imported_with_no_budget_are_a_plan(self):
        self.d.insert(rng.BUDGET, {"item_group": "Boots", "month": "2027-03-01", "company": "Ace", "budget": 0, "planned_sales": 640})
        self.assertFalse(self.has("Boots", MAR))
        self.run_pass()
        r = self.budget("Boots", MAR)
        self.assertEqual((r["no_budget"], r["stands"], self.has("Boots", MAR), self.of(self.plan(), "Boots")[SALES]), (1, "No budget yet", 0, 640))
        r["budget"] = 300                                    # and a budget given in Desk is one
        self.run_pass()
        self.assertEqual((self.budget("Boots", MAR)["no_budget"], self.has("Boots", MAR)[0], self.budget("Boots", MAR)["first_budget"]), (0, 300, 300))

    def test_once_a_day_the_plans_figures_are_worked_out_again(self):
        self.fill("10")
        self.move(1)
        self.d.left("SHOE", 1300, "2027-02-13")
        self.d.worth("SHOE", 1000)                           # 1,500 sold by now, and 1,100 planned: March starts with 1,000
        self.run_pass()
        self.assertEqual((self.budget("Shoes", MAR)["stock_at_start"], self.budget("Shoes", MAR)["planned_intake"]), (1000, 1127))
        self.d.calls.clear()
        self.run_pass()
        self.assertEqual([c for c in self.d.calls if c[1] == "Stock Ledger Entry" and c[0] == "rows"], [])

    def test_sales_that_cannot_be_read_hold_no_budget_up(self):
        self.fill("10")
        self.put(("Boots", MAR, "50"))
        self.move(1)
        self.d.buy("BOOT", 1, 20, "2027-03-05")
        self.d.fail = lambda what, *about: TenantError("GET Stock Ledger Entry -> TimeoutError") if about[0] == "Stock Ledger Entry" else None
        out = self.svc.pass_site(self.d)
        self.d.fail = None
        self.assertEqual([k for k, v in out.items() if "Error" in str(v)], [])      # nor the pieces after it
        self.assertEqual((self.budget("Boots", MAR)["stands"], self.budget("Shoes", MAR)["stands"]), ("30 open", "No budget yet: 727 is planned to come in"))

    def test_a_reading_is_small_and_holds_no_name_of_a_customer_or_a_paper(self):
        self.plan()
        (r,) = self.d.all(rng.READING)
        self.assertEqual((sorted(json.loads(r["figures"])), r["compared"]), (["first", "last", "sold", "start"], "Sales at cost, Ace"))


if __name__ == "__main__":
    unittest.main()
