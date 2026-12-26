"""What the view *By week* shows and sends, run under node through ``budget_harness.js``: the categories of a week, a category's stores, a store's categories, one category week by week with where it
ends, and what is asked for at each press."""

import copy
import os
import re
import unittest

from test_budget_js import HERE, NODE, OPEN, Page

W = [[k, f"2027-0{1 if k < 0 else 2}-{d:02}", e] for k, d, e in ((-4, 10, "2027-01-16"), (-3, 17, "2027-01-23"), (-2, 24, "2027-01-30"), (-1, 31, "2027-02-06"), (0, 7, "2027-02-13"), (1, 14, "2027-02-20"), (2, 21, "2027-02-27"))]
#        sales units last year  same  cost planned stock units arrived
SHOES = [1400, 14, 1500, 15, -6.7, 560, 700, 2500, 50, 700, 7]
OAK, MILL = ["Oak Street", [900, 9, 1000, 10, -10, 1250, 900, 2000, 40, 1]], ["Mill Road", [500, 5, 0, 0, None, None, None, 500, 10, 0]]
WEEK = {"state": "ok", "weeks": W, "season": [-1, 2], "span": [-1, -1], "category": "Shoes", "since": "", "plans": 1, "read_at": "2027-02-12 09:40", "sales_at": "2027-02-12 00:05", "said": ["At the rate of the last 4 weeks, Shoes sells 5,600."],
        "rows": [["All", 0, [1700, 16, 1700, 17, 0, 660, None, 2800, 56, 700, 7]], ["Shoes", 1, SHOES], ["Trail", 2, [100, 1, 90, 1, 11.1, 40, 40, 60, 1, 0, 0]], ["Court", 2, [50, 1, None, None, None, 20, None, 5, 1, 0, 0]], ["Boots", 1, [300, 2, 200, 2, 50, 100, None, 300, 6, 0, 0]], ["Hats", 1, 0]],
        "total": [1700, 16, 1700, 17, 0, 660, None, 2800, 56, 700, 7, 700, 560], "stores": [OAK, MILL, ["", [70, 1, 0, 0, None, None, None, 0, 0, 0]]],
        "sheet": [[-1, 1400, 14, 1500, 15, 560, 700, 2500, 50, 700, 7, None, None], [0, 120, 1, None, None, 50, 700, 2450, 49, 0, 0, 150, 6], [1, None, None, 1300, 13, None, 700, None, None, None, None, 90, 10]]}
STORES = {"state": "ok", "stores": [OAK, MILL], "pace": 1.25}
CATEGORIES = {"state": "ok", "rows": [["All", 0, [1200, 11, 1200, 12, 0, None, None, 2300, 46, 1]], ["Shoes", 1, [900, 9, 1000, 10, -10, 1250, 900, 2000, 40, 1]], ["Trail", 2, [100, 1, 90, 1, 11.1, None, None, 9, 1, 1]], ["Boots", 1, [300, 2, 200, 2, 50, None, None, 300, 6, 1]]]}


@unittest.skipUnless(NODE, "node is not here")
class WeekTest(Page):
    def see(self, *do, **more):
        return self.run_(["click", "see-week"], *do, **{"otb_week": WEEK, "otb_where": STORES, **more})

    def test_the_categories_of_last_week(self):
        out = self.see()
        self.assertEqual(self.sent(out, "otb_week"), [{"company": "Ace", "span": "-1", "category": ""}])
        w = out["week"]
        self.assertEqual((w["title"], w["span"], w["back"], out["read"], out["making"], out["shown"]), ("The week from 31 Jan 2027 to 6 Feb 2027", "-1", False, "Sales and stock read 12 Feb 2027, 00:05; orders 12 Feb 2027, 09:40.", None, False))
        self.assertEqual(w["heads"], ["Category", "Sales units", "Last year units", "Same stores on last year", "Against the plan at cost", "Stock at the end at cost, units", "Arrived at cost, units"])
        # the first level, and one under it that has a plan; not Court, nor what has nothing
        self.assertEqual(w["rows"], [["+ Shoes", "1,400 14", "1,500 15", "-6.7%", "140 behind 560 of 700", "2,500 50", "700 7"], ["Trail", "100 1", "90 1", "+11.1%", "On it 40 of 40", "60 1", "0 0"], ["Boots", "300 2", "200 2", "+50%", "–", "300 6", "0 0"]])
        self.assertEqual(w["total"], ["All categories", "1,700 16", "1,700 17", "0%", "140 behind 560 of 700 in what is planned", "2,800 56", "700 7"])      # 660 is what all of it cost
        self.assertIn("Press a category to see its stores. Sales are at selling price, before tax, in USD; the plan and the stock are at cost.", w["how"])

    def test_last_week_has_a_row_of_its_own_in_the_menu(self):
        """The walk of 26 December 2026: she read sixteen rows of the menu, and found last week at her third guess, inside *Open to buy*."""
        out = self.run_(open={**OPEN, "plans": False, "week": 1}, otb_week=WEEK)
        self.assertEqual((out["week"]["title"], [v for v, _b in out["sent"]], out["shown"], out["views"], out["name"]), ("The week from 31 Jan 2027 to 6 Feb 2027", ["open", "otb_week"], False, False, "Last week"))

    def test_a_press_on_a_category_lists_its_stores(self):
        out = self.see(["press", "Show the stores of Shoes"])
        self.assertEqual(self.sent(out, "otb_where"), [{"company": "Ace", "span": "-1", "category": "Shoes", "from_week": -1, "to_week": 2}])
        w = out["week"]
        self.assertEqual((w["title"], w["back"], w["heads"]), ("Shoes, store by store", True, ["Store", "Sales units", "Last year units", "Change", "Against the plan at selling price", "Stock now at cost, units"]))
        self.assertEqual(w["rows"], [["Oak Street", "900 9", "1,000 10", "-10%", "350 behind 900 of 1,250 asked", "2,000 40"], ["Mill Road No sales here in these weeks last year: not compared", "500 5", "0 0", "–", "–", "500 10"]])
        self.assertIn("The store furthest behind stands first. Of the stores that sold last year too, this plan asks for +25% on last year, so that is asked of each.", w["how"])
        back = self.see(["press", "Show the stores of Shoes"], ["click", "week-back"])["week"]
        self.assertEqual((back["back"], back["rows"][0][0]), (False, "+ Shoes"))

    def test_the_store_table_lands_in_a_sheet_a_figure_a_cell(self):
        """The walk of 26 December 2026: 15 rows copied for a meeting came out as 120 lines, two figures a cell. Rows she selects herself, and the button, give one figure a cell."""
        out = self.see(["click", "by-stores"], ["copy"], selected=["Oak Street", "Mill Road"])
        rows = [r.split("\t") for r in out["copied"]["text/plain"].split("\n")]
        self.assertEqual(rows, [["All stores, week from 31 Jan 2027 to 6 Feb 2027", "Sales", "Units", "Last year", "Units last year", "Change, %", "Asked by the plan", "Sold of that", "Behind (-) or ahead", "Stock now, at cost", "Units in stock"],
                                ["Oak Street", "900", "9", "1000", "10", "-10", "1250", "900", "-350", "2000", "40"], ["Mill Road", "500", "5", "0", "0", "", "", "", "", "500", "10"]])
        self.assertIsNone(self.see(["click", "by-stores"], ["copy"], selected=["Oak Street"])["copied"].get("text/plain"))      # a word or a figure of one row is copied as it stands
        out = self.see(["click", "by-stores"], ["click", "week-copy"])
        self.assertEqual(out["clip"].split("\n")[-1].split("\t")[:4], ["All stores", "1470", "15", "1000"])
        self.assertEqual((len(out["clip"].split("\n")), out["clip"].split("\n")[1]), (5, "Oak Street\t900\t9\t1000\t10\t-10\t1250\t900\t-350\t2000\t40"))
        self.assertEqual(self.see(["click", "week-copy"])["clip"].split("\n")[:2], ["All categories, week from 31 Jan 2027 to 6 Feb 2027\tSales\tUnits\tLast year\tUnits last year\tSame stores, %\tPlanned, at cost\tCost of sales\tBehind (-) or ahead\tStock at the end, at cost\tUnits in stock\tArrived, at cost\tUnits arrived",
                                                                                "Shoes\t1400\t14\t1500\t15\t-6.7\t700\t560\t-140\t2500\t50\t700\t7"])

    def test_a_copied_table_says_what_it_is_of(self):
        top = lambda *do, where: self.see(*do, ["click", "week-copy"], otb_where=where)["clip"].split("\t")[0]      # noqa: E731
        self.assertEqual(top(["press", "Show the stores of Shoes"], where=STORES), "Stores of Shoes, week from 31 Jan 2027 to 6 Feb 2027")
        self.assertEqual(top(["click", "by-stores"], ["press", "Show the categories of Oak Street"], where=CATEGORIES), "Categories at Oak Street, week from 31 Jan 2027 to 6 Feb 2027")

    def test_the_stores_have_a_total_at_the_prices_they_are_measured_at(self):
        # sales 900 + 500 + 70, last year 1,000; the plan can ask Oak Street alone: 900 of 1,250; the same stores as under Categories
        self.assertEqual(self.see(["click", "by-stores"])["week"]["total"], ["All stores", "1,470 15", "1,000 10", "0% same stores", "350 behind 900 of 1,250 asked", "2,500 50"])
        self.assertEqual(self.see(["press", "Show the stores of Shoes"])["week"]["total"][:4], ["All stores", "1,400 14", "1,000 10", "-6.7% same stores"])
        self.assertEqual(self.see(["click", "by-stores"], ["find", "mill"])["week"]["total"], [])

    def test_the_department_furthest_behind_stands_first(self):
        week = copy.deepcopy(WEEK)
        week["rows"][4][2][6] = 900                      # Boots cost 100 of 900 planned: 800 behind; Shoes 140
        out = self.see(otb_week=week)["week"]
        self.assertEqual([r[0] for r in out["rows"]], ["Boots", "+ Shoes", "Trail"])
        self.assertIn("The department furthest behind the plan stands first.", out["how"])
        # a chain that keeps its departments under one group of its own: they are sorted there too, and a copy shows which stands under which
        deep = copy.deepcopy(week)
        deep["rows"] = [deep["rows"][0], ["Products", 1, [1700, 16, 1700, 17, 0, 660, 1600, 2800, 56, 700, 7]], *([r[0], r[1] + 1, r[2]] for r in deep["rows"][1:])]
        got = self.see(["press", "Open Products"], ["click", "week-copy"], otb_week=deep)
        self.assertEqual([r[0].lstrip("+−– ") for r in got["week"]["rows"]][:3], ["Products", "Boots", "Shoes"])
        self.assertEqual([r.split("\t")[0] for r in got["clip"].split("\n")][1:4], ["Products", "  Boots", "  Shoes"])

    def test_a_press_goes_on_to_the_styles_and_sizes_behind_a_stores_category(self):
        """The walk of 26 December 2026: Roanoke was behind in women's boots, and the page ended there: which boot, which size?"""
        styles = {"state": "ok", "late": "6 units of Shoes are late.", "said": "Oak Street sold 350 less than last year in Shoes.", "styles": [["TRAIL", "Trail 2", [150, 2, 400, 5, 3], "Slate 10", [["Slate 9", [80, 1, 0, 0, 3]], ["Slate 10", [70, 1, 400, 5, 0]]], "Not in its range now"], ["SHOE", "Shoe", [900, 9, 1000, 10, 40], "", [], ""]]}
        to = (["click", "by-stores"], ["press", "Show the categories of Oak Street"], ["press", "Show the styles of Shoes at Oak Street"])
        out = self.see(*to, otb_where=[CATEGORIES, styles])
        self.assertEqual({k: v for k, v in self.sent(out, "otb_where")[1].items() if k in ("store", "category")}, {"store": "Oak Street", "category": "Shoes"})
        w = out["week"]
        self.assertEqual((w["title"], w["heads"], w["back"]), ("Shoes at Oak Street, style by style", ["Style", "Sales units", "Last year units", "Against last year", "In stock now units", "None left of"], True))
        self.assertEqual(w["rows"], [["+ Trail 2 Not in its range now", "150 2", "400 5", "250 less", "3", "Slate 10"], ["Shoe", "900 9", "1,000 10", "100 less", "40", ""]])
        self.assertEqual((w["total"], w["how"].startswith("The week from 31 Jan 2027 to 6 Feb 2027. Oak Street sold 350 less than last year in Shoes. 6 units of Shoes are late.")), (["All styles", "1,050 11", "1,400 15", "350 less", "43", ""], True))
        out = self.see(*to, ["press", "Show the sizes of Trail 2"], ["click", "week-copy"], otb_where=[CATEGORIES, styles])
        self.assertEqual(out["week"]["rows"][1:3], [["Slate 9", "80 1", "0 0", "80 more", "3", ""], ["Slate 10", "70 1", "400 5", "330 less", "0", "None left"]])
        self.assertEqual(out["clip"].split("\n")[:3], ["Style: Shoes at Oak Street, week from 31 Jan 2027 to 6 Feb 2027\tSales\tUnits\tLast year\tUnits last year\tAgainst last year\tUnits in stock now\tNone left of", "Trail 2\t150\t2\t400\t5\t-250\t3\tSlate 10", "  Slate 9\t80\t1\t0\t0\t80\t3\t"])
        self.assertEqual(self.see(*to, ["click", "week-back"], otb_where=[CATEGORIES, styles, CATEGORIES])["week"]["title"], "Oak Street, category by category")
        self.assertEqual(self.see(*to, ["press", "See Shoes in every store"], otb_where=[CATEGORIES, styles, STORES])["week"]["title"], "Shoes, store by store")

    def test_from_a_categorys_stores_on_to_one_of_them_and_back_one_at_a_time(self):
        to = (["press", "Show the stores of Shoes"], ["press", "Show the styles of Shoes at Oak Street"])
        answers = [STORES, {"state": "ok", "said": "", "styles": []}, STORES]
        out = self.see(*to, otb_where=copy.deepcopy(answers))
        self.assertEqual((out["week"]["title"], [r[0] for r in out["week"]["rows"]]), ("Shoes at Oak Street, style by style", ["None of it was sold or held here in these weeks, this year or last."]))
        self.assertEqual(self.see(*to, ["click", "week-back"], otb_where=copy.deepcopy(answers))["week"]["title"], "Shoes, store by store")
        out = self.see(*to, ["click", "week-back"], ["click", "week-back"], otb_where=copy.deepcopy(answers))["week"]
        self.assertEqual((out["title"], out["back"]), ("The week from 31 Jan 2027 to 6 Feb 2027", False))
        self.assertFalse(self.see(*to, ["click", "by-stores"], otb_where=copy.deepcopy(answers))["week"]["back"])

    def test_the_season_she_picked_is_opened_on_the_next_time(self):
        out = self.see(["choose", "season-to", "1"])
        self.assertEqual(out["stored"], [["rng:season", '["2027-01-31","2027-02-20"]']])
        first = self.sent(self.run_(["click", "see-week"], otb_week=WEEK, season='["2027-01-31","2027-02-20"]'), "otb_week")[0]
        self.assertEqual((first["from_day"], first["to_day"], first.get("from_week")), ("2027-01-31", "2027-02-20", None))

    def test_a_plus_stands_only_where_something_opens(self):
        """The second walk of 26 December 2026: she pressed it twice, and it turned into a minus over what stood open already."""
        mark = lambda rows: [r[0][:1] for r in self.see(otb_week={**WEEK, "rows": rows})["week"]["rows"] if "Shoes" in r[0]]      # noqa: E731
        self.assertEqual((mark(WEEK["rows"]), mark([r for r in WEEK["rows"] if r[0] != "Court"])), (["+"], ["S"]))      # Court has no plan and is hidden; Trail has one

    def test_a_press_on_another_category_shows_its_weeks_too(self):
        out = self.see(["press", "Show the stores of Boots"])
        self.assertEqual(self.sent(out, "otb_week")[1:], [{"company": "Ace", "span": "-1", "category": "Boots", "from_week": -1, "to_week": 2, "again": 1}])

    def test_a_press_on_a_store_lists_its_categories(self):
        out = self.see(["click", "by-stores"], ["press", "Show the categories of Oak Street"], otb_where=CATEGORIES)
        self.assertEqual([self.sent(out, "otb_where")[0][k] for k in ("store", "category")], ["Oak Street", ""])      # and not the category whose weeks stand below
        self.assertEqual((out["week"]["title"], out["week"]["rows"]), ("Oak Street, category by category", [["+ Shoes", "900 9", "1,000 10", "-10%", "350 behind 900 of 1,250 asked", "2,000 40"], ["Boots", "300 2", "200 2", "+50%", "–", "300 6"]]))
        behind = copy.deepcopy(CATEGORIES)
        behind["rows"][3][2][5:7] = [900, 300]               # Boots 600 behind, Shoes 350: Boots first, as on every other table of the page
        self.assertEqual([r[0].lstrip("+ ") for r in self.see(["click", "by-stores"], ["press", "Show the categories of Oak Street"], otb_where=behind)["week"]["rows"]], ["Boots", "Shoes"])
        rows = self.see(["click", "by-stores"])["week"]["rows"]
        self.assertEqual([r[0] for r in rows], ["Oak Street", "Mill Road No sales here in these weeks last year: not compared", "No store named on the invoice No sales here in these weeks last year: not compared"])
        self.assertEqual([r[0] for r in self.see(["click", "by-stores"], ["find", "mill"])["week"]["rows"]], ["Mill Road No sales here in these weeks last year: not compared"])

    def test_no_two_parts_of_the_page_have_one_id(self):
        """The second would never be found, and the harness would not say so."""
        for name in ("budget.html", "page.html", "deliver.html"):
            with open(os.path.join(HERE, "..", "service", name), encoding="utf-8") as f:
                ids = re.findall(r' id="([^"]+)"', f.read())
            self.assertEqual([i for i in set(ids) if ids.count(i) > 1], [], name)

    def test_what_she_searched_for_does_not_hide_the_next_list(self):
        out = self.see(["click", "by-stores"], ["find", "oak"], ["press", "Show the categories of Oak Street"], otb_where=CATEGORIES)
        self.assertEqual([r[0] for r in out["week"]["rows"]], ["+ Shoes", "Boots"])
        self.assertEqual(self.see(["find", "zzz"])["week"]["rows"], [["No category here is called that."]])
        self.assertEqual(self.see(["click", "by-stores"], ["find", "zzz"])["week"]["rows"], [["No store is called that."]])

    def test_the_words_say_how_the_stores_stand_and_when_no_plan_is_shown(self):
        first = copy.deepcopy(WEEK)
        first.update(plans=0, stores=[["Mill Road", [500, 5, 0, 0, None, None, None, 500, 10, 0]]])
        self.assertIn("The store that sold most stands first.", self.see(["click", "by-stores"], otb_week=first)["week"]["how"])
        old = {**copy.deepcopy(WEEK), "span": [-20, -20]}
        old["weeks"] = [*([k, f"2026-10-{25 + k:02}", f"2026-10-{26 + k:02}"] for k in range(-20, -4)), *W]
        bare = {"state": "ok", "pace": None, "stores": [["Oak Street", [900, 9, 1000, 10, -10, None, None, 2000, 40, 1]]]}
        how = self.see(["press", "Show the stores of Shoes"], otb_week=old, otb_where=bare)["week"]["how"]
        self.assertTrue(how.endswith("Sales are at selling price, before tax, in USD. What the plan asks of a store can be shown for the last five weeks."), how)

    def test_stores_that_could_not_be_read_are_said_and_the_categories_come_back(self):
        out = self.see(["press", "Show the stores of Shoes"], otb_where={"state": "slow", "why": "iVendNext did not answer in time."})
        self.assertEqual((out["note"], out["bad"], out["week"]["back"], out["week"]["rows"][0][0]), ("iVendNext did not answer in time.", True, False, "+ Shoes"))

    def test_a_press_on_a_category_asks_for_its_stores_once(self):
        for name in ("Shoes", "Boots"):                      # the one whose weeks stand below, and another
            self.assertEqual(len(self.sent(self.see(["press", f"Show the stores of {name}"], otb_week=[WEEK, {**WEEK, "category": "Boots"}]), "otb_where")), 1, name)

    def test_four_weeks_say_over_how_many_a_store_was_compared(self):
        four = {**copy.deepcopy(WEEK), "span": [-4, -1]}
        four["stores"][1][1][9] = 3
        out = self.see(["choose", "week-span", "4"], ["click", "by-stores"], otb_week=[WEEK, four])
        self.assertEqual(self.sent(out, "otb_week")[1]["span"], "4")
        self.assertEqual((out["week"]["title"], out["week"]["rows"][1][0]), ("The four weeks from 10 Jan 2027 to 6 Feb 2027", "Mill Road Compared over 3 of the 4 weeks: it sold nothing in the others, this year or last"))

    def test_one_category_week_by_week_and_where_it_ends(self):
        out = self.see()
        s = out["weeks"]
        self.assertEqual((s["title"], s["said"], s["season"]), ("Shoes, week by week", ["At the rate of the last 4 weeks, Shoes sells 5,600."], ["-1", "2"]))
        self.assertEqual(s["heads"], ["Week", "Sales units", "Last year units", "Cost of sales", "Planned at cost", "Stock at its end at cost, units", "Arrived at cost, units", "Still to come at cost, units"])
        self.assertEqual(s["rows"], [["31 Jan 2027", "1,400 14", "1,500 15", "560", "700", "2,500 50", "700 7", ""], ["7 Feb 2027 this week so far", "120 1", "–", "50", "700", "2,450 49", "0 0", "150 6"], ["14 Feb 2027", "", "1,300 13", "", "700", "", "", "90 10"]])

    def test_the_season_and_a_week_are_picked_and_orders_are_not_read_again_for_it(self):
        out = self.see(["choose", "season-from", "-4"], ["press", "Show the stores and categories of the week of 31 Jan 2027"])
        self.assertEqual([(b.get("from_week"), b.get("to_week"), b["span"], b.get("again")) for b in self.sent(out, "otb_week")], [(None, None, "-1", None), (-4, 2, "-1", 1), (-1, 2, "-1", 1)])

    def test_read_again_reads_sales_too_and_with_no_plan_there_is_no_column_for_one(self):
        bare = copy.deepcopy(WEEK)
        bare.update(plans=0, since="Sales are kept in iVendNext since 5 August 2026, so last year answers from the week of 8 August 2027.")
        for r in bare["sheet"]:
            r[6] = None
        out = self.see(["again"], otb_week=bare)
        self.assertEqual(self.sent(out, "otb_week")[1].get("fresh"), 1)
        self.assertNotIn("Against the plan at cost", out["week"]["heads"])
        self.assertNotIn("Planned at cost", out["weeks"]["heads"])
        self.assertEqual((out["week"]["since"], len(out["week"]["rows"][0])), (bare["since"], 6))

    def test_weeks_with_half_a_plan_say_so(self):
        some = {**copy.deepcopy(WEEK), "plans": 0, "some_plan": 1}
        self.assertTrue(self.see(otb_week=some)["week"]["how"].endswith("Not all of these days have a plan, so nothing is set against one."))
        self.assertNotIn("Not all", self.see()["week"]["how"])

    def test_what_fails_leaves_the_last_figures_and_going_back_opens_the_other_view(self):
        out = self.see(["again"], otb_week=[WEEK, {"state": "slow", "why": "iVendNext did not answer in time."}])
        self.assertEqual((out["note"], len(out["week"]["rows"]), out["bad"]), ("iVendNext did not answer in time. The figures are those of the last reading.", 3, True))
        out = self.see(["click", "see-open"])
        self.assertEqual((out["week"], out["weeks"], out["shown"], len(self.sent(out, "otb_read"))), (None, None, True, 2))
        two = {**OPEN, "companies": [["Ace", "USD"], ["Bay", "EUR"]]}
        out = self.see(["press", "Show the stores of Shoes"], ["choose", "company", "Bay"], open=two)
        self.assertEqual((self.sent(out, "otb_week")[-1]["company"], self.sent(out, "otb_week")[-1]["category"], out["week"]["back"]), ("Bay", "", False))


if __name__ == "__main__":
    unittest.main()
