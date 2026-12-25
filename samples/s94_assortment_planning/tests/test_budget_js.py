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


READ = {"state": "ok", "months": M, "first": "2027-01", "older": None, "read_at": "2027-02-12 09:40", "totals": [cell(900), cell(1000, 210, 225, 70, 100), 0], "rows": [
    ["All", 0, [0, cell(None, 260, 225, 70, inner=1000), 0]],
    ["Shoes", 1, [cell(900, stands="900 left over"), cell(1000, 210, 225, 70, 100, 300, "495 open"), 0]],
    ["Trail", 2, [0, cell(300, 400, stands="100 over"), 0]],
    ["Court", 2, [0, 0, 0]],
    ["Clogs", 3, [0, 0, 0]],
    ["Boots", 1, [0, cell(None, 50), 0]],
    ["Wellies", 2, [0, 0, 0]]]}
SET = copy.deepcopy(READ)
SET.update(set=1, said=[])
SET["rows"][5][2][1] = cell(5000, 50, stands="4,950 open")
BOX = "Budget of {}, February 2027"


@unittest.skipUnless(NODE, "node is not here")
class BudgetTest(unittest.TestCase):
    maxDiff = None

    def run_(self, *do, rest=30, kept=None, **more):
        p = subprocess.run([NODE, os.path.join(HERE, "budget_harness.js")], input=json.dumps({"answers": {"open": OPEN, "otb_read": READ, "otb_set": SET, **more}, "do": do, "rest": rest, "kept": kept}), capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr[-1500:])
        return json.loads(p.stdout)

    def sent(self, out, verb):
        return [{k: v for k, v in b.items() if k != "t"} for w, b in out["sent"] if w == verb]

    def test_the_season_opens_on_last_month_with_a_budget_in_each_cell_and_what_is_open_under_it(self):
        out = self.run_()
        self.assertEqual(self.sent(out, "otb_read"), [{"company": "Ace", "from": "2027-01", "months": 6}])
        self.assertEqual(out["heads"], ["Category", "January 2027 is over", "February 2027 this month", "March 2027"])
        # the first level, and what has a budget under it; not Court, nor Wellies
        self.assertEqual([[r[0].replace("+", "").replace("−", "").strip(), *r[1:]] for r in out["season"]],
                         [["Shoes", ["900", "900 left over"], ["1,000", "495 open"], [""]], ["Trail", [""], ["300", "100 over"], [""]], ["Boots", [""], ["", "50 bought"], [""]]])
        self.assertEqual(out["total"], ["All budgets", "900 900 left over", "1,000 495 open", ""])
        self.assertEqual((out["company"], out["read"], out["older"]), (None, "Orders and receipts read 12 Feb 2027, 09:40.", ""))
        self.assertIn("In USD, at cost.", out["how"])

    def test_one_month_figure_by_figure(self):
        title, heads, rows, total = self.run_()["month"]
        self.assertEqual((title, heads), ("February 2027", ["Category", "Budget", "Arrived", "Still to come", "Late", "Open", "Planned", "Open after what is planned"]))
        self.assertEqual(rows[0][1:], ["1,000", "210", "225", "70", "495", "100", "395"])
        self.assertIn("Counts the categories under it too; their own budgets add to 300.", rows[0][0])
        self.assertEqual((rows[1][5], rows[2][1], total), ("-100", "–", ["All budgets", "1,000", "210", "225", "70", "495", "100", "395"]))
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
        self.assertEqual((out["season"][0][1:3], out["how"]), (["900 900 left over", "1,000 495 open"], "Budgets are typed by a planner or an approver. In USD, at cost."))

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


if __name__ == "__main__":
    unittest.main()
