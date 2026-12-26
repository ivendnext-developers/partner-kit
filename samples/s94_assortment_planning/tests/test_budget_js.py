"""What the page *Open to buy* shows and sends, run under node through ``budget_harness.js``: the season with a budget in each cell, one month figure by figure, a budget typed, a block
pasted, what is behind a figure, and the last good figures when a reading fails."""

import copy
import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NODE = shutil.which("node")
M = [["2027-01", "January 2027", -1], ["2027-02", "February 2027", 0], ["2027-03", "March 2027", 1]]
OPEN = {"state": "ok", "t": "t", "plans": True, "lang": "en", "theme": None, "elsewhere": "", "month": "2027-02", "companies": [["Ace", "USD"]], "months": [[m[0], m[1]] for m in M]}


def cell(budget, arrived=0, comes=0, late=0, planned=0, inner=None, stands=""):
    o = None if budget is None else budget - arrived - comes - late
    return [budget, arrived, comes, late, o, planned, None if o is None else o - planned, inner, stands]


READ = {"state": "ok", "months": M, "first": "2027-01", "older": None, "read_at": "2027-02-12 09:40", "totals": [[*cell(900), None, None], [*cell(1000, 210, 225, 70, 100), None, 395], 0], "rows": [
    ["All", 0, [0, cell(None, 260, 225, 70, inner=1000), 0], 1000],
    ["Shoes", 1, [cell(900, stands="900 left over"), cell(1000, 210, 225, 70, 100, 300, "495 open"), 0], 1900],
    ["Trail", 2, [0, cell(300, 400, stands="100 over"), 0], 300],
    ["Court", 2, [0, 0, 0], None],
    ["Clogs", 3, [0, 0, 0], None],
    ["Boots", 1, [0, cell(None, 50), 0], None],
    ["Wellies", 2, [0, 0, 0], None]]}
SET = copy.deepcopy(READ)
SET.update(set=1, said=[])
SET["rows"][5][2][1] = cell(5000, 50, stands="4,950 open")
BOX = "Budget of {}, February 2027"


class Page(unittest.TestCase):
    maxDiff = None

    def run_(self, *do, rest=30, kept=None, season=None, selected=(), **more):
        p = subprocess.run([NODE, os.path.join(HERE, "budget_harness.js")], input=json.dumps({"answers": {"open": OPEN, "otb_read": READ, "otb_set": SET, **more}, "do": do, "rest": rest, "kept": kept, "season": season, "selected": list(selected)}), capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr[-1500:])
        return json.loads(p.stdout)

    def sent(self, out, verb):
        return [{k: v for k, v in b.items() if k != "t"} for w, b in out["sent"] if w == verb]


@unittest.skipUnless(NODE, "node is not here")
class BudgetTest(Page):
    def over(self):
        """Shoes 495 open with 100 of it planned, boots 300 over: 195 open in the total, and 395 can still be bought."""
        a = copy.deepcopy(READ)
        a["rows"][5] = ["Boots", 1, [0, cell(200, 500, stands="300 over"), 0], 200]
        a["totals"][1] = [*cell(1200, 710, 225, 70, 100), None, 395]
        return a

    def test_the_budget_is_one_table_to_hand_over(self):
        """The walk of 26 December 2026: she copied sixty budgets into her mail by hand, and added the six months herself."""
        out = self.run_(["click", "season-copy"], otb_read=self.over())
        self.assertEqual([r.split("\t") for r in out["clip"].split("\n")], [
            ["Budget, at cost, USD", "January 2027", "February 2027", "March 2027", "All 3 months"], ["Shoes", "900", "1000", "", "1900"], ["  Trail", "", "300", "", "300"], ["Boots", "", "200", "", "200"], ["All budgets", "900", "1200", "", "2100"], [""],
            ["Open to buy, after what is planned (minus: over)", "January 2027", "February 2027", "March 2027", "From this month on"], ["Shoes", "900", "395", "", "395"], ["  Trail", "", "-100", "", "-100"], ["Boots", "", "-300", "", "-300"], ["All budgets", "900", "95", "", "95"], ["Can still be bought", "", "395", "", "395"]])

    def test_what_is_typed_over_a_nought_takes_its_place(self):
        """The walk of 26 December 2026: 1500 typed in a cell with a 0 became 15,000, and the page took it."""
        out = self.run_(["focused", BOX.format("Shoes")])
        self.assertEqual(out["focused"], [True, 1])          # the whole figure is marked, and the click that brought her there does not unmark it

    def test_a_press_on_an_order_shows_which_goods_it_owes(self):
        late, owes = {"state": "ok", "lines": [["PO-7", "Harrow", "2027-01-15", 0, 1, 250]], "more": 0, "all": 250}, {"state": "ok", "lines": [["Welly", "Navy 9", "2027-01-15", 4, 200]], "more": 0, "units": 4, "all": 200}
        out = self.run_(["press", "Late of Shoes: 70"], ["press", "What is still to come on PO-7"], otb_lines=[late, owes])
        self.assertEqual({k: v for k, v in self.sent(out, "otb_lines")[1].items() if k in ("order", "category")}, {"order": "PO-7", "category": "Shoes"})
        self.assertEqual(out["lines"], ["PO-7: Shoes", "4 units still to come on this order, 200 at cost.  Back to the list", ["Item", "Size", "Due", "Units", "At cost"], [["Welly", "Navy 9", "15 Jan 2027", "4", "200"]]])

    def test_what_she_typed_a_moment_ago_is_in_the_copy(self):
        a = copy.deepcopy(SET)
        a["rows"][5][3] = 5000
        out = self.run_(["typed_then", BOX.format("Boots"), ["5,000", "Copy the season"]], otb_set=a)
        self.assertEqual((out.get("clip"), out["toast"]), (None, "Still being worked out. Press Copy again in a moment."))      # never a table of the figures before
        self.assertIn("Boots\t\t5000\t\t5000", self.run_(["typed_then", BOX.format("Boots"), ["5,000", "Copy the season"]], ["click", "season-copy"], otb_set=a)["clip"])

    def test_a_department_whose_categories_hold_the_budgets_stands_with_their_sum(self):
        a = copy.deepcopy(READ)
        a["rows"][1] = ["Shoes", 1, [0, cell(None, inner=300), 0], 300]
        out = self.run_(["click", "season-copy"], otb_read=a)
        self.assertEqual((out["season"][0][-1], out["clip"].split("\n")[1]), ("300 under it", "Shoes\t\t300\t\t300"))

    def test_what_can_still_be_bought_stands_beside_the_total(self):
        out = self.run_(["click", "month-copy"], otb_read=self.over())
        self.assertEqual((out["total"][2], out["month"][3][5]), ("1,200 195 open 395 can still be bought", "195 395 can still be bought"))
        self.assertEqual(out["clip"].split("\n")[0].split("\t"), ["February 2027", "Budget", "Arrived", "Still to come", "Late", "Open", "Planned", "Open after what is planned"])
        self.assertEqual(out["clip"].split("\n")[-1].split("\t")[:6], ["All budgets", "1200", "710", "225", "70", "195"])
        one = copy.deepcopy(READ)
        one["totals"][1] = [*cell(1000, 210, 225, 70), None, 495]
        self.assertNotIn("can still be bought", self.run_(otb_read=one)["total"][2])      # nothing is over or planned: the total says it

    def test_the_season_opens_on_last_month_with_a_budget_in_each_cell_and_what_is_open_under_it(self):
        out = self.run_()
        self.assertEqual(self.sent(out, "otb_read"), [{"company": "Ace", "from": "2027-01", "months": 6}])
        self.assertEqual(out["heads"], ["Category", "January 2027 is over", "February 2027 this month", "March 2027", "All 3 months"])
        # the first level, and what has a budget under it; not Court, nor Wellies
        self.assertEqual([[r[0].replace("+", "").replace("−", "").strip(), *r[1:]] for r in out["season"]],
                         [["Shoes", ["900", "900 left over"], ["1,000", "495 open 395 after what is planned"], [""], "1,900"], ["Trail", [""], ["300", "100 over"], [""], "300"], ["Boots", [""], ["", "50 bought"], [""], ""]])
        self.assertEqual(out["total"], ["All budgets", "900 900 left over", "1,000 495 open 395 can still be bought", "", "1,900"])
        self.assertEqual((out["company"], out["read"], out["older"]), (None, "Orders and receipts read 12 Feb 2027, 09:40.", ""))
        self.assertIn("In USD, at cost.", out["how"])

    def test_one_month_figure_by_figure(self):
        title, heads, rows, total = self.run_()["month"]
        self.assertEqual((title, heads), ("February 2027", ["Category", "Budget", "Arrived", "Still to come", "Late", "Open", "Planned", "Open after what is planned"]))
        self.assertEqual(rows[0][1:], ["1,000", "210", "225", "70", "495", "100", "395"])
        self.assertIn("Counts the categories under it too; their own budgets add to 300.", rows[0][0])
        self.assertEqual((rows[1][5], rows[2][1], total), ("-100", "–", ["All budgets", "1,000", "210", "225", "70", "495 395 can still be bought", "100", "395"]))
        self.assertIn("No budget: not in the total.", rows[2][0])
        title, heads, rows, _t = self.run_(["press", "Show January 2027 figure by figure"])["month"]      # over: it cannot be spent, and nothing comes in it any more
        self.assertEqual((title, heads, len(rows)), ("January 2027", ["Category", "Budget", "Arrived", "Left over"], 1))
        self.assertEqual(self.run_(["press", "Show March 2027 figure by figure"])["month"][2:], [[["Nothing is budgeted, bought or planned for this month."]], None])

    def test_a_category_opens_and_one_is_found_by_its_name(self):
        names = lambda out: [r[0].split(" ", 1)[-1] for r in out["season"]]      # noqa: E731
        self.assertEqual(names(self.run_(["press", "Open Shoes"])), ["Shoes", "Trail", "Court", "Boots"])
        self.assertEqual(names(self.run_(["press", "Open Shoes"], ["press", "Open Court"])), ["Shoes", "Trail", "Court", "Clogs", "Boots"])
        self.assertEqual(names(self.run_(["find", "clog"])), ["Shoes", "Court", "Clogs"])

    def test_a_typed_budget_is_sent_as_it_was_typed_with_what_the_page_showed(self):
        out = self.run_(["type", BOX.format("Boots"), "5,000"])
        self.assertEqual(self.sent(out, "otb_set"), [{"company": "Ace", "from": "2027-01", "months": 6, "cells": [["Boots", "2027-02", "5,000", ""]]}])      # once, though it is left as well
        self.assertEqual((out["season"][2][2], out["at"], out["note"]), (["5,000", "4,950 open"], [BOX.format("Boots"), "5,000"], ""))
        self.assertEqual(self.sent(self.run_(["type", BOX.format("Shoes"), ""]), "otb_set")[0]["cells"], [["Shoes", "2027-02", "", 1000]])
        self.assertEqual(self.sent(self.run_(["type", BOX.format("Shoes"), "1,000"]), "otb_set"), [])

    def test_budgets_typed_fast_go_one_after_the_other_and_what_is_half_typed_stays(self):
        out = self.run_(["quick", [[BOX.format("Shoes"), "7"], [BOX.format("Trail"), "8"], [BOX.format("Boots"), "9"]]], rest=200, otb_set={**SET, "wait": 30})
        self.assertEqual((len(self.sent(out, "otb_set")), out["together"]), (3, 1))
        out = self.run_(["half", [BOX.format("Shoes"), "7"], [BOX.format("Boots"), "12"]], rest=100, otb_set={**SET, "wait": 30})
        self.assertEqual(out["at"], [BOX.format("Boots"), "12"])

    def test_the_second_of_two_figures_in_one_cell_is_set_against_the_first(self):
        first = copy.deepcopy(SET)
        out = self.run_(["quick", [[BOX.format("Boots"), "5000"], [BOX.format("Boots"), "6000"]]], rest=200, otb_set={**first, "wait": 30})
        self.assertEqual([b["cells"][0][2:] for b in self.sent(out, "otb_set")], [["5000", ""], ["6000", 5000]])

    def test_what_could_not_be_read_is_said_and_the_page_shows_what_is_saved(self):
        out = self.run_(["type", BOX.format("Boots"), "tbc"], otb_set={**READ, "set": 0, "said": ["1 figure could not be read."]})
        self.assertEqual((out["note"], out["bad"], out["season"][2][2][0]), ("1 figure could not be read.", True, ""))
        out = self.run_(["type", BOX.format("Boots"), "5"], otb_set={"state": "slow", "why": "Try again."})
        self.assertEqual((out["note"], out["season"][2][2][0]), ("Try again. The page shows what is saved.", ""))

    def test_a_pasted_block_goes_down_the_categories_on_the_screen(self):
        out = self.run_(["paste", BOX.format("Trail"), "1,000\t2,000\r\n3,000\t\r\n"])
        self.assertEqual(self.sent(out, "otb_set")[0]["paste"], {"rows": [["1,000", "2,000"], ["3,000", ""]], "categories": ["Trail", "Boots"], "months": ["2027-02", "2027-03"]})
        self.assertEqual((out["note"], out["prevented"]), ("1 budget is set.", 1))
        out = self.run_(["paste", BOX.format("Trail"), "1,000\n"])      # one figure is typed into its box
        self.assertEqual((self.sent(out, "otb_set"), out.get("prevented")), ([], None))

    def test_the_arrows_and_enter_go_to_the_box_below(self):
        self.assertEqual(self.run_(["key", BOX.format("Shoes"), "Enter"])["at"][0], BOX.format("Trail"))
        self.assertEqual(self.run_(["key", BOX.format("Trail"), "ArrowUp"])["at"][0], BOX.format("Shoes"))

    def test_a_reader_reads_and_has_no_box(self):
        out = self.run_(open={**OPEN, "plans": False})
        self.assertEqual((out["season"][0][1:3], out["how"]), (["900 900 left over", "1,000 495 open 395 after what is planned"], "Budgets are typed by a planner or an approver. In USD, at cost."))

    def test_what_is_behind_a_figure(self):
        got = {"state": "ok", "all": 95, "more": 0, "lines": [["PO-1", "Shoes Co", "2027-01-20", 0, 1, 70], ["PO-2", "Boot Co", "2027-02-25", 1, 0, 25]]}
        out = self.run_(["press", "Still to come of Shoes: 225"], otb_lines=got)
        self.assertEqual(self.sent(out, "otb_lines"), [{"company": "Ace", "category": "Shoes", "month": "2027-02", "what": "to_come"}])
        self.assertEqual(out["lines"][0], "Still to come: Shoes, February 2027")
        self.assertEqual(out["lines"][3], [["PO-1", "Shoes Co", "20 Jan 2027", "70", "Late"], ["PO-2", "Boot Co", "25 Feb 2027", "25", "On hold"]])
        got = {"state": "ok", "all": 900, "more": 3, "lines": [["", "Launch", "2027-03-14", 2, 18, 600, "Waiting for approval", 1]]}
        out = self.run_(["press", "Planned of Shoes: 100"], otb_lines=got)["lines"]
        self.assertEqual(out[3], [["–", "Launch", "14 Mar 2027", "18", "600 *", "Waiting for approval. * One item has no buying price, and is not counted"]])
        self.assertIn("The first 1 of 4.", out[1])

    def test_older_orders_are_said_and_listed(self):
        out = self.run_(["press", "See them"], otb_read={**READ, "older": [14, 82300]}, otb_lines={"state": "ok", "all": 0, "more": 0, "lines": []})
        self.assertIn("14 older orders, 82,300 still to come on them, are not counted, since they were due before your first budget. Close those whose goods will not come.", out["older"])
        self.assertEqual((self.sent(out, "otb_lines")[0]["what"], out["lines"][0]), ("older", "Older orders, not counted"))

    def test_a_reading_that_fails_leaves_the_last_good_figures_with_their_own_time(self):
        out = self.run_(["again"], otb_read=[READ, {"state": "slow", "why": "iVendNext did not answer in time."}])
        self.assertEqual((out["note"], out["bad"], out["read"], len(out["season"])), ("iVendNext did not answer in time. The figures are those of the last reading.", True, "Orders and receipts read 12 Feb 2027, 09:40.", 3))

    def test_the_company_is_asked_for_where_there_are_two_and_kept(self):
        two = {**OPEN, "companies": [["Ace", "USD"], ["Bay", "EUR"]]}
        out = self.run_(["choose", "company", "Bay"], open=two)
        self.assertEqual(([b["company"] for b in self.sent(out, "otb_read")], out["company"]), (["Ace", "Bay"], "Bay"))
        self.assertIn("In EUR", out["how"])
        self.assertEqual(self.sent(self.run_(open=two, kept="Bay"), "otb_read")[0]["company"], "Bay")

    def test_a_reading_that_ends_while_a_budget_is_half_typed_saves_nothing_and_leaves_it(self):
        out = self.run_(["during", BOX.format("Shoes"), "12"], rest=80, otb_read=[READ, {**READ, "wait": 30}])
        self.assertEqual((self.sent(out, "otb_set"), out["at"]), ([], [BOX.format("Shoes"), "12"]))

    def test_what_was_typed_for_one_company_is_saved_for_it_though_another_is_picked(self):
        two = {**OPEN, "companies": [["Ace", "USD"], ["Bay", "EUR"]]}
        out = self.run_(["switch", [[BOX.format("Shoes"), "7"], [BOX.format("Boots"), "8"]], "Bay"], rest=300, open=two, otb_set={**SET, "wait": 30})
        self.assertEqual([(b["company"], b["cells"][0][2]) for b in self.sent(out, "otb_set")], [("Ace", "7"), ("Ace", "8")])
        self.assertEqual((self.sent(out, "otb_read")[-1]["company"], out["season"][2][2][0], out["bad"]), ("Bay", "", False))
        out = self.run_(["switch", [[BOX.format("Shoes"), "7"]], "Bay"], rest=200, open=two, otb_set={**SET, "wait": 30}, otb_read=[READ, {"state": "slow", "why": "Later."}])
        self.assertEqual((out["shown"], out["note"]), (False, "Later."))      # Bay could not be read: Ace's answer is not drawn under its name

    def test_a_page_open_overnight_says_that_the_last_one_was_not_saved(self):
        out = self.run_(["type", BOX.format("Boots"), "5"], otb_set={"state": "late", "why": "Nothing more is saved here. Open it again."})
        self.assertEqual((out["note"], out["bad"]), ("Nothing more is saved here. Open it again.", True))

    def test_a_pasted_block_says_what_was_set_and_what_was_not(self):
        out = self.run_(["paste", BOX.format("Shoes"), "Boots\t5\nTotal\t5\n"], otb_set={**SET, "set": 12, "said": ["There is no category called Total."]})
        self.assertEqual((out["note"], out["bad"]), ("12 budgets are set. There is no category called Total.", True))

    def test_a_person_kept_to_some_stores_sees_the_sentence_alone(self):
        out = self.run_(open={**OPEN, "elsewhere": "Open to buy is for the whole chain."})
        self.assertEqual((out["note"], out["shown"], self.sent(out, "otb_read")), ("Open to buy is for the whole chain.", False, []))


MM = [["2027-02", "February 2027", 0], ["2027-03", "March 2027", 1]]
NEED = "Give February 2027 its planned sales first: each month starts with what the one before it ends with."


def plan(last=None, sales=None, start=None, weeks=None, ends=None, intake=None, bought=0, sold=0, budget=None, first=None, inner=None, why=""):
    return [last, sales, start, weeks, ends, intake, bought, sold, budget, first, inner, None, why]


PLAN = {"state": "ok", "months": MM, "since": "", "read_at": "2027-02-12 09:40", "sales_at": "2027-02-12 02:00", "totals": [[1100, None], [1100, 727]], "rows": [
    ["All", 0, [plan(1600, inner=1100), plan(1600, inner=1100)]],
    ["Shoes", 1, [plan(1000, 1100, 2000, bought=500, sold=200, budget=600), plan(1000, 1100, 1400, 4, 1026.67, 727, 30, 0, 700, 650)]],
    ["Trail", 2, [0, 0]],
    ["Boots", 1, [plan(0), plan(600, why=NEED)]]]}
PUT = {**PLAN, "set": 2, "said": []}
SALES = "Planned sales of {}, March 2027"


@unittest.skipUnless(NODE, "node is not here")
class MakeTest(Page):
    def make(self, *do, **more):
        return self.run_(["click", "see-make"], *do, **{"otb_plan": PLAN, "otb_plan_set": PUT, **more})

    def test_the_view_opens_on_the_running_month_with_last_year_and_what_is_to_come_in_under_each_cell(self):
        out = self.make()
        self.assertEqual(self.sent(out, "otb_plan"), [{"company": "Ace", "from": "2027-02", "months": 6}])
        m = out["making"]
        self.assertEqual((m["heads"], m["total"]), (["Planned sales, at cost", "February 2027 this month", "March 2027"], ["All planned sales", "1,100", "1,100 727 to come in"]))
        self.assertEqual([r[1:] for r in m["rows"]], [[["1,100", "last year 1,000"], ["1,100", "last year 1,000", "727 to come in"]], [["", "last year 0"], ["", "last year 600"]]])
        self.assertEqual((out["shown"], m["scope"], out["read"]), (False, ["The 2 categories shown", "Shoes", "Shoes: each category under it", "Boots"], "Sales and stock read 12 Feb 2027, 02:00; orders 12 Feb 2027, 09:40."))
        self.assertIn("In USD, at cost.", m["how"])

    def test_one_category_as_a_planners_sheet_has_it(self):
        title, heads, rows = self.make()["sheet"]
        self.assertEqual((title, heads), ("Shoes, month by month", ["", "February 2027 this month", "March 2027"]))
        self.assertEqual({r[0]: r[1:] for r in rows}, {
            "Last year, the same month": ["1,000", "1,000"], "Planned sales": [["1,100", "200 sold so far"], ["1,100"]], "Weeks of stock to end with": ["–", ["4"]], "Stock to end with": ["–", "1,027"],
            "Less the stock at the start": ["2,000", "1,400"], "Planned intake": ["–", "727"], "Arrived or on order already": ["500", "30"], "Budget": ["600", "700 Use 727 27 less than the planned intake. The next month does not count that."], "First budget": ["600", "650"]})
        rows = {r[0]: r[1:] for r in self.make(["press", "Show Boots month by month"])["sheet"][2]}
        self.assertEqual((rows["Planned intake"], "First budget" in rows), (["–", "–"], False))      # nothing was typed for it yet: nothing is asked for
        typed = copy.deepcopy(PLAN)
        typed["rows"][3][2][1][1] = 600
        rows = {r[0]: r[1:] for r in self.make(["press", "Show Boots month by month"], otb_plan=typed)["sheet"][2]}
        self.assertEqual(rows["Planned intake"][1], "– " + NEED)

    def test_filling_sends_the_percentage_and_the_weeks_for_what_is_on_the_screen_or_the_one_picked(self):
        out = self.make(["fill", " +5 ", "8"])
        self.assertEqual(self.sent(out, "otb_plan_set"), [{"company": "Ace", "from": "2027-02", "months": 6, "fill": {"categories": ["Shoes", "Boots"], "percent": "+5", "weeks": "8"}}])
        self.assertEqual((out["note"], out["bad"]), ("Filled: 2 cells.", False))
        # a department's categories one by one, in one press: planned as one line it had hidden what sandals needed behind leftover boots (the walk of 26 December 2026)
        out = self.make(["choose", "scope", "each under: Shoes"], ["fill", "8", "8"])
        self.assertEqual([b["fill"]["categories"] for b in self.sent(out, "otb_plan_set")], [["Trail"]])
        out = self.make(["choose", "scope", "Boots"], ["fill", "5", ""])
        self.assertEqual((self.sent(out, "otb_plan_set")[0]["fill"]["categories"], out["sheet"][0]), (["Boots"], "Boots, month by month"))
        out = self.make(["fill", "ten", ""], otb_plan_set={"state": "refused", "why": "ten could not be read."})
        self.assertEqual((out["note"], out["bad"]), ("ten could not be read.", True))

    def test_the_planned_intake_is_used_as_it_stands_on_the_screen(self):
        want = [{"company": "Ace", "from": "2027-02", "months": 6, "budgets": [["Shoes", "2027-03", "727", 700]]}]
        self.assertEqual([self.sent(self.make(*do), "otb_plan_set") for do in ([["click", "take"], ["click", "take-yes"]], [["press", "Use 727 as the budget of Shoes, March 2027"]])], [want, want])
        out = self.make(["click", "take"])
        self.assertEqual((self.sent(out, "otb_plan_set"), out["asked"]), ([], "This sets 1 budget, for March 2027. 1 takes the place of a budget that is there."))
        out = self.make(["click", "take"], ["click", "take-yes"], otb_plan_set={**PUT, "set": 1})
        self.assertEqual(out["note"], "1 budget is set for Shoes. 1 took the place of a budget that was there.")
        same = copy.deepcopy(PLAN)
        same["rows"][1][2][1][8] = 727
        self.assertEqual([(o["note"], self.sent(o, "otb_plan_set")) for o in [self.make(["click", "take"], otb_plan=same)]], [("Every planned intake here is the budget already.", [])])
        self.assertIn("There is no planned intake here yet", self.make(["choose", "scope", "Boots"], ["click", "take"])["note"])

    def test_one_months_press_sets_that_month_alone(self):
        more = copy.deepcopy(PLAN)
        more["months"].append(["2027-04", "April 2027", 1])
        for row in more["rows"]:
            row[2].append(plan(1000, 1100, 1027, 4, 903.23, 976) if row[0] == "Shoes" else 0)
        more["totals"].append([1100, None])
        out = self.make(["press", "Use 976 as the budget of Shoes, April 2027"], otb_plan=more, otb_plan_set={**more, "set": 1, "said": []})
        self.assertEqual(self.sent(out, "otb_plan_set")[0]["budgets"], [["Shoes", "2027-04", "976", ""]])
        self.assertEqual(out["making"]["total"][3], "1,100")      # no intake yet somewhere: no sum that reads as nothing
        out = self.make(["click", "take"], ["click", "take-yes"], otb_plan=more)
        self.assertEqual([c[1] for c in self.sent(out, "otb_plan_set")[0]["budgets"]], ["2027-03", "2027-04"])

    def test_a_figure_typed_just_before_the_press_is_worked_in_first(self):
        moved = copy.deepcopy(PUT)
        moved["rows"][1][2][1][5] = 927
        out = self.make(["typed_then", SALES.format("Shoes"), ["1300", "Use 727 as the budget of Shoes, March 2027"]], rest=200, otb_plan_set={**moved, "wait": 30})
        self.assertEqual([b.get("budgets") for b in self.sent(out, "otb_plan_set")], [None, [["Shoes", "2027-03", "927", 700]]])

    def test_a_search_fills_what_it_found_and_not_the_category_it_stands_in(self):
        under = copy.deepcopy(PLAN)
        under["rows"][2][2] = [plan(5), plan(5)]
        out = self.make(["find", "trail"], ["fill", "5", "8"], otb_plan=under, otb_plan_set={**under, "set": 2, "said": []})
        self.assertEqual((self.sent(out, "otb_plan_set")[0]["fill"]["categories"], out["making"]["scope"][0], out["boxes"]), (["Trail"], "The category shown", ["", "8"]))      # the weeks stand for the next department; a percentage does not
        out = self.make(["choose", "scope", "Boots"], ["find", "trail"], ["fill", "5", ""], otb_plan=under)      # the one she picked stays picked
        self.assertEqual(self.sent(out, "otb_plan_set")[0]["fill"]["categories"], ["Boots"])

    def test_a_department_says_what_is_planned_under_it_where_that_is_another_figure(self):
        under = copy.deepcopy(PLAN)
        under["rows"][1][2][1][10] = 1440
        self.assertIn("under it 1,440", self.make(otb_plan=under)["making"]["rows"][0][2])
        under["rows"][1][2][1][10] = 1102                    # each of them rounded: nothing to say
        self.assertNotIn("under it", self.make(otb_plan=under)["making"]["rows"][0][2])
        self.assertIn("1 order more than two months overdue, with 40 still to come, is not counted.", self.make(otb_plan={**PLAN, "older": [1, 40]})["making"]["older"])

    def test_a_block_pasted_into_the_sheet_goes_along_its_months(self):
        out = self.make(["paste", "Planned sales, February 2027", "1000\t1200\n"])
        self.assertEqual(self.sent(out, "otb_plan_set")[0]["paste"], {"rows": [["1000", "1200"]], "categories": ["Shoes"], "months": ["2027-02", "2027-03"]})

    def test_planned_sales_and_weeks_typed_and_pasted(self):
        out = self.make(["type", SALES.format("Boots"), "650"])
        self.assertEqual((self.sent(out, "otb_plan_set")[0]["cells"], self.sent(out, "otb_set")), ([["Boots", "2027-03", "sales", "650", ""]], []))
        self.assertEqual(self.sent(self.make(["type", "Weeks of stock to end with, March 2027", "6"]), "otb_plan_set")[0]["cells"], [["Shoes", "2027-03", "weeks", "6", 4]])
        out = self.make(["paste", SALES.format("Shoes"), "1\n2\n"])
        self.assertEqual((self.sent(out, "otb_plan_set")[0]["paste"], out["note"]), ({"rows": [["1"], ["2"]], "categories": ["Shoes", "Boots"], "months": ["2027-03"]}, "2 months are set."))
        self.assertEqual(self.make(["key", SALES.format("Shoes"), "Enter"])["at"][0], SALES.format("Boots"))
        out = self.make(["quick", [[SALES.format("Boots"), "5"], [SALES.format("Boots"), "6"]]], rest=200, otb_plan_set={**copy.deepcopy(PUT), "wait": 30})
        self.assertEqual([b["cells"][0][4] for b in self.sent(out, "otb_plan_set")], ["", ""])      # against what the last answer said, which here still says none

    def test_a_chain_in_its_first_year_is_told(self):
        self.assertEqual(self.make(otb_plan={**PLAN, "since": "Sales are kept in iVendNext since 15 January 2027."})["making"]["since"], "Sales are kept in iVendNext since 15 January 2027.")

    def test_a_reader_sees_the_plan_and_has_no_box_and_no_button(self):
        out = self.make(open={**OPEN, "plans": False})
        self.assertEqual((out["making"]["bar"], out["making"]["rows"][0][2], {r[0]: r[2] for r in out["sheet"][2]}["Budget"]), (False, "1,100 last year 1,000 727 to come in", "700 27 less than the planned intake. The next month does not count that."))
        self.assertIn("Planned sales are typed by a planner or an approver.", out["making"]["how"])

    def test_read_again_reads_the_sales_too_and_going_back_reads_open_to_buy(self):
        out = self.make(["again"], ["click", "see-open"])
        self.assertEqual(([b.get("fresh") for b in self.sent(out, "otb_plan")], len(self.sent(out, "otb_read")), out["making"], out["shown"]), ([None, 1], 2, None, True))

    def test_the_first_budget_stands_under_the_category_where_it_was_another(self):
        first = copy.deepcopy(READ)
        first["rows"][1][2][1].append(1200)
        self.assertIn("First budget 1,200: 200 less since.", self.run_(otb_read=first)["month"][2][0][0])


if __name__ == "__main__":
    unittest.main()
