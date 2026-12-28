"""What the page *Range plan* works out by itself, run under node through ``page_harness.js``: what needs a look, the words of a
cell, a press saved, a cell somebody changed meanwhile, the first plan, many rows at once and a spreadsheet's rows."""

import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NODE = shutil.which("node")
#        sold, stores that sold it, a week, in stock, on order, stores that order it, ran out, ordered outside the range
SELLS = [1584, 22, 2.9, 840, 12, 22, 3, 0]
NONE = 0


def row(code, *cells, new=0, like="", brand="Velo", lead=0, can=1):
    return [code, code.title(), brand, "", new, 0, like, lead, [list(c) for c in cells], can]


GRID = {"clusters": [["Main street", 22, 1], ["Small", 10, 1]], "rows": [
    row("runner", [1, SELLS], [1, [21, 3, 0.3, 62, 0, 10, 0, 0]]),
    row("runner 2", [None, NONE], [None, NONE], new=1),
    row("road", [1, SELLS], [None, [38, 2, 0.7, 5, 0, 1, 0, 1]]),
    row("tempo", [[1, "", "2027-02-24", "2027-03-31"], [286, 18, 0.6, 118, 12, 22, 0, 0]], [None, NONE]),
    row("aero", [[1, "2027-03-01", "", ""], NONE], [None, NONE], new=1, like="runner"),
    row("kids", [None, NONE, {"w": [["sam@ace.example", 1, "2027-03-15", "", "", 1, "Kids"]]}], [1, SELLS[:6] + [0, 0], {"fresh": ["Black 13"]}])]}


ANSWER = {"state": "ok", "from": "2026-08-03", "to": "2027-01-31", "read_at": "2027-02-12 08:10:00", "left": 0, "unread": 0, "days": 0, "stores": 32, "change": "", "lines": [], "drafts": [], "moved": [], **GRID}


def line(item, does="Add", cluster="Main street", name="L1", **more):
    return {"name": name, "item": item, "item_name": item.title(), "cluster": cluster, "store": "", "does": does, "from_date": "2027-03-01" if does == "Add" else "", "stop_on": "" if does == "Add" else "2027-02-20", "last_day": "", "similar_item": "", "moved": 0, **more}


def sent(out, verb):
    """What the page sent of one kind, the first time."""
    return next(b for v, b in out["sent"] if v == verb)


@unittest.skipUnless(NODE, "node is not here")
class PageTest(unittest.TestCase):
    maxDiff = None

    def run_(self, case, **opts):
        p = subprocess.run([NODE, os.path.join(HERE, "page_harness.js")], input=json.dumps({"case": case, **opts}), capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr[-1500:])
        return json.loads(p.stdout)

    def test_a_cell_says_what_it_sold_through_its_class_its_value_and_its_stock_at_cost(self):
        worth = [116, 4, 2.3, 71, 0, 4, 2, 0, 3887, 62.0, 12976, 51.1, "B", "A"]
        out = self.run_("cells", grid={"clusters": [["Main street", 4, 1], ["Small", 3, 1]], "money": "USD", "worth": 1, "rows": [row("coast", [1, worth], [1, [0, 0, 0, 7, 0, 0, 0, 0, 351, 0, 0, 51.1, "No sales", "A"]])]})
        two = self.run_("cells", grid={"clusters": [["Main street", 4, 1]], "money": "", "worth": 0, "rows": [row("coast", [1, worth[:10]])]})
        self.assertEqual(two["cells"][0][0][3:], ["71 in stock", "62% sold through", "2 stores ran out"])      # clusters with their books in two moneys: no amount is shown
        self.assertEqual([c[1:] for c in out["cells"][0]], [["116 sold in 4 of 4 stores", "2.3 a week a store", "71 in stock, 3,887 at cost", "62% sold through · class B", "2 stores ran out"], ["Sold none", "7 in stock, 351 at cost"]])

    def test_the_grid_sorts_by_sell_through_and_by_value_and_keeps_one_class(self):
        cell = lambda sold, stock, value, cls: [1, [sold, 1, 1, stock, 0, 1, 0, 0, 10, 0, value, 40, cls, cls]]      # noqa: E731
        grid = {"clusters": [["Main street", 4, 1]], "money": "USD", "worth": 1, "rows": [row("all", cell(9, 1, 90, "B")), row("half", cell(5, 5, 900, "A")), row("none", [1, [0, 0, 0, 0, 0, 0, 0, 0, 0, None, 0, None, "No sales", "No sales"]]), row("few", cell(1, 9, 10, "C"))]}
        look = lambda **s: self.run_("worth", grid=grid, state=s)      # noqa: E731
        self.assertEqual(look(sort="through")["rows"], ["few", "half", "all", "none"])      # what was neither sold nor held stands last
        out = look(sort="value")
        self.assertEqual((out["rows"][:3], out["cell"][3]), (["half", "all", "few"], "sales 90 · class B"))
        self.assertEqual((look(cls="A")["rows"], look(cls="A")["hidden"]), (["half"], False))
        # another period, whose value is not read yet: no filter is left that would empty the grid
        bare = {**grid, "worth": 0, "rows": [row("all", [1, SELLS + [10, 90]])]}
        out = self.run_("worth", grid=bare, state={"cls": "A", "sort": "value"})
        self.assertEqual((out["rows"], out["hidden"], out["sort"], out["off"]), (["all"], True, "name", True))

    def test_a_cells_dialog_says_what_it_is_worth(self):
        worth = [116, 4, 2.3, 71, 0, 4, 0, 0, 3887, 62.0, 12976, 51.1, "B", "A"]
        said = lambda f: self.run_("cell", grid={"clusters": [["Main street", 4, 1]], "money": "USD", "worth": 1, "rows": [row("coast", [1, f])]}, answers={"item": {"state": "ok", "stores": []}})["figs"]      # noqa: E731
        self.assertTrue(said(worth).endswith("Of what these stores had to sell, 62% has sold. Their stock is worth $3,887.00 at cost. Sales value $12,976.00, margin 51.1%, at the chain's average price in these days. Class B here, class A in the whole chain."), said(worth))
        self.assertTrue(said([0, 0, 0, 7, 0, 0, 0, 0, 351, 0, 0, 51.1, "No sales", "A"]).endswith("Their stock is worth $351.00 at cost. No sales here, class A in the whole chain."))

    def test_read_again_reads_the_sales_value_again(self):
        out = self.run_("again", state={"clusters": ["Main street"]}, answers={"grid": {**ANSWER, "money": "USD", "worth": 1}, "read": {"state": "ok", "since": "x", "of": 1, "done": 1}, "worth": {"state": "ok"}})
        self.assertEqual([(v, b.get("again")) for v, b in out["sent"] if v in ("read", "worth")], [("read", True), ("worth", 1)])

    def test_the_sales_value_is_asked_for_once_when_the_stores_are_read(self):
        out = self.run_("load", state={"clusters": ["Main street"]}, answers={"grid": {**ANSWER, "money": "USD", "worth": 0}, "worth": {"state": "ok"}})
        self.assertEqual([v for v, _b in out["sent"] if v in ("worth", "grid")], ["grid", "worth", "grid"])      # and not again after it, whatever came of it

    def test_what_needs_a_look(self):
        out = self.run_("tally", grid=GRID, lines=[line("runner 2")])
        got = {k: (v["items"], v["stores"]) for k, v in out["tally"].items()}
        self.assertEqual(got, {"nolevel": (2, 44),                   # runner 2 and kids join 22 stores that never sold them, with nothing to start from; aero has a similar item
                               "outside": (1, 1),                    # road is ordered at one of the Small stores
                               "nosale": (1, 7),                     # runner: 3 of Small's 10 sold it
                               "ranout": (2, 6), "leaving": (1, 22), "newsize": (1, 10)})
        self.assertEqual((out["tally"]["leaving"]["stock"], out["tally"]["leaving"]["coming"]), (118, 12))
        self.assertEqual({k: out["rows"][k] for k in ("new", "ending", "changed", "nosale", "newsize")}, {"new": ["runner 2", "aero"], "ending": ["tempo"], "changed": ["runner 2", "kids"], "nosale": ["runner"], "newsize": ["kids"]})

    def test_an_item_that_sells_elsewhere_still_needs_a_similar_one_where_it_never_sold(self):
        out = self.run_("cell", grid={**GRID, "rows": [row("road", [1, SELLS], [None, NONE])]}, at=1)
        self.assertEqual((out["fields"], out["buttons"]), (["from", "like", "last"], ["Close", "Add to Small"]))
        out = self.run_("tally", grid={**GRID, "rows": [row("road", [1, SELLS], [None, NONE])]}, lines=[line("road", cluster="Small")])
        self.assertEqual((out["tally"]["nolevel"]["items"], out["tally"]["nolevel"]["stores"]), (1, 10))

    def test_nothing_is_said_of_sales_that_were_not_read(self):
        out = self.run_("heads", grid={**GRID, "unread": 3})
        self.assertTrue(all(s.endswith("once the sales are read") for s in out["strip"][:6]), out["strip"])
        self.assertEqual(self.run_("cells", grid={**GRID, "unread": 3})["cells"][1][0], ["Not in range", "Its sales are not read yet"])

    def test_the_heads_count_what_is_in_and_what_is_coming(self):
        # Main street: runner, road and tempo are in; aero joins on 1 March and kids waits; tempo leaves. Small: runner and kids are in; road is being added
        for more in ({}, {"color": "Sand"}):                  # a style planned color by color joins as well
            self.assertEqual([h.split("stores. ")[1] for h in self.run_("heads", grid=GRID, lines=[line("road", cluster="Small", **more)])["heads"][1:]], ["3 items in range, 2 joining, 1 leaving", "2 items in range, 1 joining"])

    def test_a_similar_item_answers_the_missing_level(self):
        self.assertEqual(self.run_("tally", grid=GRID, lines=[line("runner 2", similar_item="runner")])["tally"]["nolevel"]["items"], 1)      # kids alone

    def test_a_similar_item_chosen_after_the_colors_reaches_them(self):
        # planned color by color first: the style has no line of its own, and each color starts from what is chosen now; one that has its own keeps it
        mine = [{**line("runner 2", name=f"L{i}", color=c), "similar_item": own} for i, (c, own) in enumerate((("Blue", ""), ("Black", ""), ("Sand", "kids")))]
        at = next(i for i, r in enumerate(GRID["rows"]) if r[0] == "runner 2")
        out = self.run_("like", grid=GRID, lines=mine, row=at, like="runner", answers={"lines": {"state": "ok", "change": "C1", "title": "t", "put": [], "dropped": [], "clash": []}})
        self.assertEqual(sorted((x["color"], x["similar_item"], x["cluster"]) for x in sent(out, "lines")["put"]), [("Black", "runner", "Main street"), ("Blue", "runner", "Main street")])

    def test_a_similar_item_in_somebody_elses_change_counts_too(self):
        rows = [row("runner 2", [None, NONE, {"w": [["sam@ace.example", 1, "2027-03-01", "", "", 1, "Spring", like]]}], [None, NONE], new=1) for like in ("runner", "")]
        self.assertEqual([self.run_("tally", grid={**GRID, "rows": [r]})["tally"]["nolevel"]["items"] for r in rows], [0, 1])

    def test_the_words_of_a_cell(self):
        c = self.run_("cells", grid=GRID, lines=[line("road", "Take out")])["cells"]
        self.assertEqual(c[0], [["In range", "1,584 sold in 22 of 22 stores", "2.9 a week a store", "840 in stock", "3 stores ran out"], ["In range", "21 sold in 3 of 10 stores", "0.3 a week in those 3", "62 in stock"]])
        self.assertEqual(c[2], [["Taking out: ordering stops 20 Feb 2027, not sent yet", "1,584 sold in 22 of 22 stores", "2.9 a week a store", "840 in stock", "3 stores ran out"], ["Not in range", "38 sold in 2 of 10 stores", "0.7 a week in those 2", "5 in stock", "Ordered in 1 store"]])
        self.assertEqual(c[3][0][0], "Ordering stops 24 Feb 2027, in range until 31 Mar 2027")
        self.assertEqual(c[4][0], ["New from 1 Mar 2027", "No sales of its own", "Like Runner:", "1,584 sold, 2.9 a week a store"])
        self.assertEqual((c[5][0][0], c[5][1][-1]), ("Joins 15 Mar 2027, waiting for approval", "New size with no level: Black 13"))

    def test_a_style_in_range_by_its_colors_is_not_said_to_be_outside_it(self):
        g = {**GRID, "rows": [row("road", [None, [38, 2, 0.7, 5, 0, 1, 0, 1], {"colors": ["Slate", "Sand"]}], [None, NONE])]}
        self.assertEqual(self.run_("tally", grid=g, lines=[])["tally"]["outside"]["items"], 0)

    def test_the_box_names_what_can_be_done_and_chooses_nothing(self):
        out = self.run_("cell", grid=GRID)
        self.assertEqual((out["now"], out["fields"], out["buttons"]), ("In range.", ["stop", "last"], ["Close", "Take out of Main street"]))
        out = self.run_("cell", grid=GRID, row=1)
        self.assertEqual((out["now"], out["fields"], out["buttons"]), ("Not in range.", ["from", "like", "last"], ["Close", "Add to Main street"]))
        out = self.run_("cell", grid=GRID, row=2, at=1)      # one store orders it, though it is not in the range
        self.assertEqual((out["now"], out["buttons"]), ("Not in range. 1 store orders it all the same.", ["Close", "Stop ordering it in this store", "Add to Small"]))
        out = self.run_("cell", grid=GRID, row=5)            # it waits for its approver
        self.assertEqual((out["buttons"], "waits for its approver" in out["stores"]), (["Close"], True))
        self.assertEqual(self.run_("cell", grid=GRID, state={"plans": False})["buttons"], ["Close"])

    def test_what_nothing_can_order_is_not_offered(self):
        out = self.run_("cell", grid={**GRID, "rows": [row("dead", [None, SELLS[:5] + [0, 0, 0]], [None, NONE], can=0)]})
        self.assertEqual((out["buttons"], "nothing can order it" in out["now"]), (["Close"], True))

    def test_a_first_day_changed_keeps_its_seasons_end(self):
        season, ok = row("xmas", [[1, "2027-03-04", "2027-04-13", "2027-05-03"], NONE], [None, NONE]), {"lines": {"state": "ok", "change": "C1", "title": "t", "put": [], "dropped": [], "clash": []}}
        (x,) = sent(self.run_("cell", grid={**GRID, "rows": [season]}, press="Change its first day", answers=ok), "lines")["put"]
        self.assertEqual((x["does"], x["from_date"], x["stop_on"], x["last_day"]), ("Add", "2027-03-04", "2027-04-13", "2027-05-03"))
        (x,) = sent(self.run_("cell", grid={**GRID, "rows": [season]}, last="2027-06-30", press="Change its first day", answers=ok), "lines")["put"]
        self.assertEqual((x["stop_on"], x["last_day"]), ("", "2027-06-30"))      # another last day: the service works its stop out

    def test_new_sizes_start_like_their_own_style(self):
        out = self.run_("cell", grid=GRID, row=5, at=1, press="Start its new sizes", answers={"lines": {"state": "ok", "change": "C1", "title": "t", "put": [], "dropped": [], "clash": []}})
        self.assertIn("like", out["fields"])
        self.assertEqual(sent(out, "lines")["put"][0]["similar_item"], "kids")
        planned = {**GRID, "rows": [row("kids", [1, NONE, {"fresh": ["Black 13"]}], [None, NONE], like="runner"), GRID["rows"][0]]}      # it sells nothing yet: like the item it was planned with
        out = self.run_("cell", grid=planned, press="Start its new sizes", answers={"lines": {"state": "ok", "change": "C1", "title": "t", "put": [], "dropped": [], "clash": []}})
        self.assertEqual(sent(out, "lines")["put"][0]["similar_item"], "runner")

    def test_two_quick_presses_are_one_change(self):
        made = [{"state": "ok", "change": "C1", "title": "t", "put": [line("runner 2", cluster=c, name=n)], "dropped": [], "clash": []} for c, n in (("Main street", "L1"), ("Small", "L2"))]
        out = self.run_("two", grid=GRID, answers={"lines": made})
        self.assertEqual(([b["change"] for v, b in out["sent"] if v == "lines"], sorted(out["mine"])), (["", "C1"], ["L1", "L2"]))

    def test_the_stop_follows_a_last_day(self):
        # an order takes 7 days and lasts 28: 35 days before 30 April is 26 March
        self.assertEqual(self.run_("cell", grid=GRID, last="2027-04-30")["stop"], "2027-03-26")
        self.assertEqual(self.run_("cell", grid=GRID, last="2027-02-20")["stop"], "2027-02-12")

    def test_a_press_sends_what_the_page_showed(self):
        made = line("runner", "Take out", stop_on="2027-02-12")
        out = self.run_("cell", grid=GRID, press="Take out of Main street", answers={"lines": {"state": "ok", "change": "C1", "title": "Shoes", "put": [made], "dropped": [], "clash": []}})
        (verb, body), = [s for s in out["sent"] if s[0] == "lines"]
        self.assertEqual(body["put"], [{"item": "runner", "cluster": "Main street", "store": "", "does": "Take out", "seen": [1, []], "stop_on": "2027-02-12", "last_day": ""}])
        self.assertEqual((out["mine"], out["change"], "Runner leaves Main street" in out["panel"]), (["L1"], "C1", True))

    def test_a_cell_changed_meanwhile_is_said_and_shown_as_it_is_now(self):
        now = [None, [["sam@ace.example", 1, "2027-03-01", "", "", 0, "Sam's"]]]
        out = self.run_("cell", grid=GRID, row=1, press="Add to Main street", answers={"lines": {"state": "ok", "change": "", "title": "", "put": [], "dropped": [], "clash": [{"item": "runner 2", "cluster": "Main street", "store": "", "now": now}]}})
        self.assertEqual(out["said"][0], "Changed since you opened this page")
        self.assertIn("Runner 2 at Main street: sam@ace.example is adding it, not sent yet (Sam's)", out["said"][1])
        self.assertEqual((out["mine"], out["toasts"]), ([], []))

    def test_an_answer_that_is_lost_is_said(self):
        out = self.run_("cell", grid=GRID, press="Take out of Main street", answers={"lines": "lost", "grid": ANSWER})
        self.assertIn("The app did not answer", out["note"])
        self.assertIn("The page shows what is saved", out["note"])      # it was asked for again, in case the line was written after all
        self.assertEqual((out["mine"], out["toasts"], "grid" in [v for v, _b in out["sent"]]), ([], [], True))

    def test_the_first_plan_takes_what_half_the_stores_sold(self):
        grid = {"clusters": [["Main street", 22, 0], ["Small", 10, 0]], "rows": [row("half", [None, [11, 11, 1, 0, 0, 0, 0, 11]], [None, NONE]), row("less", [None, [10, 10, 1, 0, 0, 0, 0, 10]], [None, [5, 5, 1, 0, 0, 0, 0, 5]])]}
        out = self.run_("first", grid=grid, answers={"start": {"state": "ok", "change": "C9", "made": 2}, "send": {"state": "ok", "sent": 1, "waits": 1, "level": "success", "said": "Worked out and sent for approval."}})
        self.assertIn("2 items were sold or ordered in these stores between 3 Aug 2026 and 31 Jan 2027", out["first"][1])
        self.assertEqual(sorted(out["suggested"]), [["half", "Main street"], ["less", "Small"]])
        self.assertEqual([s[0] for s in out["sent"]][:2], ["start", "send"])
        self.assertEqual((out["sent"][1][1]["change"], out["said"][0]), ("C9", "Sent for approval"))

    def test_a_season_to_come_is_ordinary_lines_with_its_first_and_last_day_and_nothing_is_sent(self):
        """A planner's walk of 26 December 2026: last summer's sandals for 1 March to 31 August. *Make this the range* had written them from today, with no last day, and sent them."""
        grid = {"clusters": [["Main street", 22, 0], ["Small", 10, 0]], "rows": [row("half", [None, [11, 11, 1, 0, 0, 0, 0, 11]], [None, NONE]), row("less", [None, [10, 10, 1, 0, 0, 0, 0, 10]], [None, [5, 5, 1, 0, 0, 0, 0, 5]])]}
        made = {"state": "ok", "change": "C9", "title": "Shoes", "put": [line("half", last_day="2027-08-31", from_date="2027-03-01")], "dropped": [], "clash": []}
        out = self.run_("first", grid=grid, season=["2027-03-01", "2027-08-31"], answers={"lines": made})
        self.assertEqual(out["bar"], ["Not now", "Add them to this change"])
        self.assertIn("it is sent when you press Send for approval", out["words"])
        self.assertEqual([s[0] for s in out["sent"]], ["lines"])
        self.assertEqual(sorted((x["item"], x["cluster"], x["does"], x["from_date"], x["last_day"], x["stop_on"]) for x in out["sent"][0][1]["put"]), [("half", "Main street", "Add", "2027-03-01", "2027-08-31", ""), ("less", "Small", "Add", "2027-03-01", "2027-08-31", "")])
        self.assertIn("Look at the two days", self.run_("first", grid=grid, season=["2027-03-01", "2027-02-01"])["said"][0])
        alone = self.run_("first", grid=grid, season=["", "2027-02-28"], answers={"lines": made})      # boots that sell now and end with February: the last day alone, from today, and nothing is sent
        self.assertEqual(([s[0] for s in alone["sent"]], {(x["from_date"], x["last_day"]) for x in alone["sent"][0][1]["put"]}), (["lines"], {("2027-02-12", "2027-02-28")}))
        words = self.run_("first", grid=grid, season=["", ""], answers={"start": "lost"})
        self.assertEqual(words["bar"], ["Not now", "Make this the range and send it for approval"])      # the button says what it does
        self.assertIn("from today, and sends it for approval", words["words"])

    def test_the_first_plan_leaves_out_what_nothing_can_order(self):
        grid = {"clusters": [["Main street", 2, 0]], "rows": [row("live", [None, [9, 2, 1, 0, 0, 0, 0, 0]]), row("dead", [None, [9, 2, 1, 0, 0, 0, 0, 0]], can=0)]}
        self.assertEqual(self.run_("first", grid=grid)["suggested"], [["live", "Main street"]])

    def test_a_first_plan_that_stopped_goes_on_and_says_so(self):
        grid = {"clusters": [["Main street", 2, 0]], "rows": [row("one", [None, [9, 2, 1, 0, 0, 0, 0, 0]])]}
        self.assertIn("Press the button again", self.run_("first", grid=grid, answers={"start": "lost"})["note"])
        out = self.run_("first", grid=grid, answers={"start": {"state": "ok", "change": "C9", "made": 1}, "send": "lost", "grid": {**ANSWER, "change": "C9", **grid}})
        self.assertIn("Its lines are kept, under This change", out["note"])

    def test_a_corrected_suggestion_stands_when_a_cluster_is_added(self):
        grid = {"clusters": [["Main street", 2, 0]], "rows": [row(i, [None, [9, 2, 1, 0, 0, 0, 0, 0]]) for i in ("one", "two")]}
        out = self.run_("stay", grid=grid)
        self.assertEqual((out["before"], sorted(out["suggested"])), (1, [["one", "Kiosks"], ["two", "Kiosks"], ["two", "Main street"]]))

    def test_many_rows_leave_out_what_is_so_already_or_waits(self):
        out = self.run_("many", grid=GRID, does="Add", sel=["runner", "road", "kids", "tempo"], at=[0, 1])
        # Main street: runner and road are in, kids waits, tempo is leaving and is kept; Small: runner and kids are in, road and tempo join
        self.assertEqual([(x["item"], x["cluster"]) for x in out["lines"]], [("road", "Small"), ("tempo", "Main street"), ("tempo", "Small")])
        self.assertIn("4 items, 2 clusters: 32 stores. 5 are so already or wait for approval, and are left as they are.", out["count"])
        # a season's last day, once for all of them; taking out asks for none
        out = self.run_("many", grid=GRID, does="Add", sel=["road", "tempo"], at=[1], last="2027-08-31")
        self.assertEqual((out["last"], [x["last_day"] for x in out["lines"]]), (True, ["2027-08-31"] * 2))
        self.assertFalse(self.run_("many", grid=GRID, does="Take out", sel=["road"], at=[1])["last"])
        out = self.run_("many", grid=GRID, does="Add", sel=["runner", "road"], at=[0, 1], last="2027-08-31")      # runner is in the range of both, road of one: they get their last day, as from the box of a cell
        self.assertEqual(sorted((x["item"], x["cluster"], x["does"], x["last_day"], x["stop_on"]) for x in out["lines"]), [("road", "Main street", "Take out", "2027-08-31", ""), ("road", "Small", "Add", "2027-08-31", ""), ("runner", "Main street", "Take out", "2027-08-31", ""), ("runner", "Small", "Take out", "2027-08-31", "")])
        self.assertIn("3 are in the range already and get this last day alone.", out["count"])
        # a line of hers that said the opposite of what she asks for now, where the range says it already, goes, and the box says so before the press
        out = self.run_("many", grid=GRID, does="Take out", sel=["runner 2"], at=[0], lines=[line("runner 2", name="L7")])
        self.assertEqual((out["lines"], out["off"]), ([], ["L7"]))
        self.assertIn("1 is only being added by this change, not in the range yet: its line comes off, whatever day you give.", out["count"])
        out = self.run_("many", grid=GRID, does="Take out", sel=["road", "tempo"], at=[1])
        self.assertEqual([(x["item"], x["cluster"]) for x in out["lines"]], [("road", "Small")])      # one store orders road there

    def test_a_spreadsheets_rows(self):
        p = self.run_("parse", text="Item\tMain street\tSmall\tSimilar item\tDate\tLast day\r\nrunner 2\tYes\tNo\trunner\t2027-03-01\t2027-08-31\r\n\r\nroad\tNo\t\t\t\t\r\n")["parsed"]
        self.assertEqual(p, {"heads": ["Main street", "Small"], "rows": [["runner 2", ["Yes", "No"], "runner", "2027-03-01", "2027-08-31"], ["road", ["No", ""], "", "", ""]]})
        p = self.run_("parse", text='Item;"Main street"\nroad;Yes')["parsed"]
        self.assertEqual(p, {"heads": ["Main street"], "rows": [["road", ["Yes"], "", "", ""]]})
        out = self.run_("paste", grid=GRID, text="Item\tMain street\tDockside\nroad\tNo\tYes", answers={"paste": {"state": "ok", "change": "C1", "title": "t", "put": [line("road", "Take out")], "same": 0, "taken_off": 0, "wrong": ["There is no cluster or store called Dockside: its column was left out"]}})
        self.assertEqual(out["said"][0], "1 line added to this change")
        self.assertIn("1 thing needs a look, and was left out:There is no cluster or store called Dockside", out["said"][1])

    def test_an_item_for_one_store_only(self):
        new = ["runner 2", "Runner 2", "", 1, 3, None, [], [], 0, 0, 0, 1]
        out = self.run_("storecell", one={"rows": [new], "member": ["Main street"]}, answers={"lines": {"state": "ok", "change": "C1", "title": "t", "put": [], "dropped": [], "clash": []}})
        self.assertEqual((out["fields"], out["buttons"]), (["from", "like", "last"], ["Close", "Add for this store only"]))
        (x,) = sent(out, "lines")["put"]
        self.assertEqual((x["store"], x["cluster"], x["does"], x["seen"]), ("Oak Street", "", "Add", [None, []]))

    def test_a_planner_of_one_store_can_send_from_there(self):
        rows = [["runner", "Runner", "", 1, 8, 1, [], ["Main street"], [118, 0.648, 39, 6, 8, 0, 1, 3, 3, 8], 0, 1, 1]]
        out = self.run_("store", one={"rows": rows, "member": ["Main street"], "drafts": [["C1", "Oak Street's", "dana@ace.example", 0, 0, ""]]}, state={"change": "C1"}, lines=[line("runner", "Take out", cluster="", store="Oak Street")])
        self.assertEqual(out["bar"], [False, "Your change Oak Street's has 1 line, not sent yet."])

    def test_a_store_gets_the_season_the_change_is_for(self):
        """The second walk of 26 December 2026: 18 lines ran from 1 March to 31 August, and each store's box opened on today."""
        r = ["aero", "Aero", "", 0, 0, 0, [], [], [0, 0, 0, 0, 0, 0, 0, 0, 0, 0], 0, 1, 1]
        days = lambda *lines: self.run_("storecell", one={"rows": [r], "member": ["Main street"]}, lines=list(lines), press="Cancel")["days"]      # noqa: E731
        spring = {"from_date": "2027-03-01", "last_day": "2027-08-31"}
        self.assertEqual(days(line("road", **spring), line("runner", name="L2", **spring), line("tempo", "Take out", name="L3")), ["2027-03-01", "2027-08-31"])
        self.assertEqual(days(line("road", **spring), line("runner", name="L2")), ["2027-02-12", ""])      # two seasons in one change: hers to say
        self.assertEqual(days(), ["2027-02-12", ""])

    def test_a_store_whose_sales_are_being_read_is_not_said_to_have_sold_none(self):
        r = ["runner", "Runner", "", 1, 8, 1, [], ["Main street"], [0, 0, 0, 0, 0, 0, 0, 0, 0, 0], 0, 1, 1]
        out = self.run_("store", one={"rows": [r], "member": ["Main street"], "unread": 1})
        self.assertEqual((out["know"][0][1], "0Sold in these days" in out["cards"]), ("Its sales are being read.", False))

    def test_new_sizes_of_an_item_the_stores_own_line_brings(self):
        def of(by, all_):
            r = ["runner", "Runner", "", 1, 3, 1, [], [by], [26, 0.143, 7, 0, 1, 0, 1, 1, 4, 4], 0, 1, 1, ["Black 13"]]
            return self.run_("storecell", one={"rows": [r], "member": ["Main street"]}, state={"all": all_}, press="Start its new sizes", answers={"lines": {"state": "ok", "change": "C1", "title": "t", "put": [], "dropped": [], "clash": []}})
        out = of("", [["Main street", 3, ""]])
        (x,) = sent(out, "lines")["put"]
        self.assertEqual((x["store"], x["does"], x["similar_item"], out["know"][1]), ("Oak Street", "Add", "runner", "New size with no level: Black 13."))
        self.assertIn("Start its new sizes", of("Main street", [])["buttons"])      # she plans no cluster: she starts it for her store
        out = of("Main street", [["Main street", 3, ""]])
        self.assertEqual((out["buttons"], out["know"][1]), (["Close", "Take out for this store only"], "New size with no level: Black 13. Start it under By cluster."))

    def test_the_cluster_it_was_opened_from_is_shown_whatever_its_name(self):
        out = self.run_("pick", all=[[f"C{i}", 2, ""] for i in range(9)] + [["Wide", 2, ""]], first="Wide")
        self.assertEqual(out["shown"], [f"C{i}" for i in range(7)] + ["Wide"])

    def test_send_says_what_became_of_it(self):
        base = {"state": "ok", "level": "warning", "look": ["Runner 2, Black 13: no starting level in 3 stores."]}
        out = self.run_("send", grid=GRID, state={"change": "C1"}, answers={"grid": ANSWER, "send": {**base, "sent": 1, "waits": 1, "said": "Worked out and sent for approval."}})
        self.assertEqual((sent(out, "send")["title"], out["said"][0]), ("Spring", ""))      # she has read it before: no second window
        self.assertIn("Sent for approval. It is under Range change, on Planning", out["note"])
        out = self.run_("send", grid=GRID, state={"change": "C1"}, answers={"send": {**base, "sent": 0, "waits": 0, "said": "Put 1 line right first."}})
        self.assertEqual((out["said"][0], out["change"]), ("Not sent yet", "C1"))

    CHECK = {"state": "ok", "ready": 1, "look": ["In the plan, not bought: Alma for 14 stores."], "totals": "Main street (22 stores): 1 item joins.", "first": "600 units for 9 stores.\nSubmit the first by 13 Feb 2027.", "starts_on": "2027-02-20", "stops_on": None, "budget": ["Shoes, March 2027: this change buys 900 USD."], "reason": "For spring.", "later": ""}

    def test_what_needs_a_look_is_read_before_it_is_sent_and_a_word_goes_with_it(self):
        out = self.run_("send", grid=GRID, state={"change": "C1"}, word="  It passes March, on purpose. ", answers={"check": self.CHECK, "grid": ANSWER, "send": {"state": "ok", "sent": 1, "waits": 1, "said": "x", "look": []}})
        self.assertEqual(out["before"], ["Against the budgetShoes, March 2027: this change buys 900 USD.Needs a lookIn the plan, not bought: Alma for 14 stores.First orders600 units for 9 stores.Submit the first by 13 Feb 2027.In shortMain street (22 stores): 1 item joins.The first reorder levels start on 20 Feb 2027.", "For spring."])
        self.assertEqual(([v for v, _b in out["sent"] if v in ("check", "send")], sent(out, "send")["reason"]), (["check", "send"], "It passes March, on purpose."))

    def test_she_goes_back_and_nothing_is_sent(self):
        out = self.run_("send", grid=GRID, state={"change": "C1"}, back=1, answers={"check": self.CHECK})
        self.assertEqual(([v for v, _b in out["sent"] if v == "send"], out["change"]), ([], "C1"))

    def test_the_word_she_wrote_stands_when_she_goes_back_and_sends_again(self):
        out = self.run_("send", grid=GRID, state={"change": "C1"}, back=2, word="On purpose.", answers={"check": self.CHECK, "grid": {**ANSWER, "change": "C1"}, "send": {"state": "ok", "sent": 1, "waits": 1, "said": "x", "look": []}})
        self.assertEqual((out["again"], sent(out, "send")["reason"]), ("On purpose.", "On purpose."))

    def test_a_lost_answer_to_the_send_shows_what_is_so(self):
        gone = self.run_("send", grid=GRID, state={"change": "C1"}, answers={"check": self.CHECK, "grid": ANSWER, "send": "lost"})      # it went: the page has no draft any more
        self.assertIn("The answer was lost, but the change has gone", gone["note"])
        self.assertEqual(gone["change"], "")
        stays = self.run_("send", grid=GRID, state={"change": "C1"}, answers={"check": self.CHECK, "grid": {**ANSWER, "change": "C1"}, "send": "lost"})
        self.assertIn("The app did not answer.", stays["note"])
        other = self.run_("send", grid=GRID, state={"change": "C1"}, answers={"grid": ANSWER, "check": {"state": "refused", "why": "This change was sent meanwhile. It is under Range change, on Planning."}})
        self.assertEqual((other["change"], "sent meanwhile" in other["note"]), ("", True))

    def test_a_line_to_put_right_is_said_and_nothing_is_sent(self):
        out = self.run_("send", grid=GRID, state={"change": "C1"}, answers={"grid": {**ANSWER, "change": "C1"}, "check": {**self.CHECK, "ready": 0, "look": ["L1: Runner has no sizes yet."]}})
        self.assertEqual((out["said"], [v for v, _b in out["sent"] if v == "send"]), (["Not sent yet", "Put 1 line right first:L1: Runner has no sizes yet."], []))

    def test_what_could_not_be_worked_out_before_is_read_after(self):
        out = self.run_("send", grid=GRID, state={"change": "C1"}, answers={"grid": ANSWER, "check": {**self.CHECK, "look": [], "later": "It is too much."}, "send": {"state": "ok", "sent": 1, "waits": 1, "said": "Sent.", "look": ["One thing."]}})
        self.assertEqual((out["said"][0], "One thing." in out["said"][1], "It is too much." in out["before"][0]), ("Sent for approval", True, True))

    def test_a_look_that_does_not_answer_never_holds_a_change_up(self):
        out = self.run_("send", grid=GRID, state={"change": "C1"}, answers={"grid": ANSWER, "check": "lost", "send": {"state": "ok", "sent": 1, "waits": 1, "said": "Sent.", "look": ["One thing."]}})
        self.assertIn("It could not be worked out just now.", out["before"][0])
        self.assertEqual((sent(out, "send").get("reason"), out["said"][0], "One thing." in out["said"][1]), (None, "Sent for approval", True))      # a word she wrote before, which could not be read, is not emptied

    # ---- a style planned color by color ----
    def colors(self, **more):
        return [{**line("runner 2", name=f"L{k}", similar_item="runner", last_day="2027-08-31"), "color": c, "first": 1, **more} for k, c in enumerate(("Sand", "Slate"))]

    def test_a_style_planned_by_color_is_never_added_whole_beside_its_colors_without_a_word(self):
        out = self.run_("many", grid=GRID, does="Add", sel=["road", "runner 2"], at=[1, 0], lines=self.colors())
        self.assertEqual([(x["item"], x["cluster"]) for x in out["lines"]], [("road", "Small"), ("runner 2", "Small")])      # Main street has its colors
        self.assertIn("1 is planned color by color there, and its colors stay as they are. To change it, press its cell.", out["count"])
        self.assertIn("1 is so already or waits for approval", out["count"])      # the road alone: the runner is counted once
        colors = {**GRID, "rows": [row("coast", [None, NONE, {"colors": ["Black"]}], [None, NONE])]}      # in the range by color, by an earlier change
        out = self.run_("many", grid=colors, does="Add", sel=["coast"], at=[0, 1])
        self.assertEqual(([x["cluster"] for x in out["lines"]], "press its cell" in out["count"]), (["Small"], False))      # its cell has nothing to change there

    def test_a_style_whose_colors_another_change_brings_says_so(self):
        """Sent a moment ago, her two colors stood as *Not in range*, and the shoe could be added again."""
        grid = {**GRID, "rows": [row("coast", [None, NONE, {"coming": ["Cobalt", "Sand"]}], [None, NONE])]}
        self.assertEqual([c[0] for c in self.run_("cells", grid=grid)["cells"][0]], ["Cobalt, Sand join by another change", "Not in range"])
        self.assertEqual([x["cluster"] for x in self.run_("many", grid=grid, does="Add", sel=["coast"], at=[0, 1])["lines"]], ["Small"])
        out = self.run_("cell", grid=grid, row=0, at=0)
        self.assertIn("Another change, not in the range yet, adds it by color: Cobalt, Sand.", out["now"])
        self.assertEqual(out["buttons"], ["Close", "Add the whole style too"])

    def test_its_cell_changes_the_days_of_its_colors_and_says_what_the_whole_style_would_do(self):
        ok = {"lines": {"state": "ok", "change": "C1", "title": "t", "put": [], "dropped": [], "clash": []}}
        out = self.run_("cell", grid=GRID, row=1, at=0, lines=self.colors(stop_on="2027-07-27"), last="2027-09-30", press="Change its colors' days", answers=ok)
        self.assertEqual(out["buttons"], ["Close", "Add the whole style too", "Change its colors' days"])
        self.assertIn("Adding the whole style too would plan it twice: it brings every color that has no line.", out["now"])
        self.assertEqual([(x["color"], x["does"], x["from_date"], x["last_day"], x["stop_on"], x["similar_item"]) for x in sent(out, "lines")["put"]], [(c, "Add", "2027-03-01", "2027-09-30", "", "runner") for c in ("Sand", "Slate")])
        out = self.run_("cell", grid=GRID, row=1, at=0, lines=self.colors(stop_on="2027-07-27"), press="Change its colors' days", answers=ok)
        self.assertEqual({x["stop_on"] for x in sent(out, "lines")["put"]}, {"2027-07-27"})      # a stop stands with the last day it was given with
        self.assertIn("Add to Main street", self.run_("cell", grid=GRID, row=1, at=0)["buttons"])
        apart = self.colors()
        apart[1]["from_date"] = "2027-04-01"                 # a color that joins later keeps its day when only the last day is changed
        out = self.run_("cell", grid=GRID, row=1, at=0, lines=apart, last="2027-09-30", press="Change its colors' days", answers=ok)
        self.assertEqual([(x["from_date"], x["last_day"]) for x in sent(out, "lines")["put"]], [("2027-03-01", "2027-09-30"), ("2027-04-01", "2027-09-30")])

    def test_a_season_suggested_leaves_what_is_planned_by_color(self):
        grid = {"clusters": [["Main street", 2, 0]], "rows": [row(i, [None, [9, 2, 1, 0, 0, 0, 0, 0]]) for i in ("one", "two")]}
        out = self.run_("first", grid=grid, lines=[{**line("one"), "color": "Sand"}], season=["2027-03-01", "2027-08-31"], answers={"lines": {"state": "ok", "change": "C1", "title": "t", "put": [], "dropped": [], "clash": []}})
        self.assertEqual(([x["item"] for x in sent(out, "lines")["put"]], out["suggested"]), (["two"], [["two", "Main street"]]))      # nor is it suggested: *Make this the range* would write it whole

    def test_one_store_is_told_that_the_whole_style_brings_every_color(self):
        r = ["TR2", "TR2", "", 1, 4, None, [], [], 0, 0, 1, 1, [], ["Slate"], {}, 0]
        self.assertIn("It is in range by color here: Slate. Adding it for this store brings every color.", self.run_("storecell", one={"rows": [r], "member": ["Main street"]}, press="Close")["stores"])

    def test_the_days_compared(self):
        grid = {**ANSWER, "days": 1, "change": "C1", "drafts": [["C1", "Spring", "dana@ace.example", 0, 0, ""]]}
        out = self.run_("load", grid=GRID, answers={"grid": grid})      # her change has days of its own: the page takes them
        self.assertEqual((out["compare"], "from" in out["sent"][0][1]), (["pick", "2026-08-03", "2027-01-31"], False))
        out = self.run_("load", grid=GRID, compare="year", answers={"grid": grid})
        # yesterday is 11 February 2027; 52 weeks before it, 12 February 2026; 90 days up to that day begin on 15 November 2025
        self.assertEqual((sent(out, "grid")["from"], sent(out, "grid")["to"], sent(out, "grid")["picked"], out["compare"][0]), ("2025-11-15", "2026-02-12", 1, "year"))

    def test_one_store_in_words(self):
        # sold, a day, in stock, on order, sizes ordered, ran out, levels, quantities
        rows = [["runner", "Runner", "", 1, 8, 1, [], ["Main street"], [118, 0.648, 39, 6, 8, 0, 1, 3, 3, 8], 0, 1, 1], ["oat", "Oat", "", 0, 1, 1, [], ["Main street"], [0, 0, 14, 0, 1, 0, 21, 21, 84, 84], 0, 1, 1],
                ["kids", "Kids", "", 1, 6, None, [], [], [41, 0.225, 6, 0, 3, 0, 1, 1, 2, 2], 0, 1, 1], ["aero", "Aero", "", 1, 8, [1, "2027-03-01", "", ""], [], ["Main street"], 0, 0, 1, 1],
                ["tempo", "Tempo", "", 1, 8, [1, "", "2027-02-24", "2027-03-31"], [], ["Main street"], [19, 0.1, 7, 2, 8, 0, 1, 1, 2, 2], 0, 1, 1]]
        out = self.run_("store", one={"rows": rows, "member": ["Main street"]})
        self.assertEqual(out["levels"], ["All 8 sizes: levels of 1 to 3, orders of 3 to 8", "Level 21, order 84", "3 of 6 sizes: levels of 1, orders of 2", "None", "All 8 sizes: levels of 1, orders of 2"])
        self.assertEqual(out["know"], [["", ""], ["look", "In its range, and sold none in these days."], ["look", "Ordered here, though it is not in this store's range."],
                                       ["join", "Joins on 1 Mar 2027. Its reorder levels start on 20 Feb 2027."], ["leave", "Ordering stops 24 Feb 2027, in range until 31 Mar 2027. 7 in stock and 2 on order."]])
        self.assertIn("4Items in its range178Sold in these days", out["cards"])

    # ---- the view Buy ----
    ROW = {"name": "L1", "item": "TR2", "item_name": "TR2", "color": "Slate", "cluster": "Main street", "store": "", "similar_item": "RUNNER", "similar_name": "Runner", "similar_color": "", "by_size": "", "filled_from": "", "level_too": "", "size_curve": "", "modified": "10",
           "image": "", "from_date": "2027-03-14", "first": 0, "in_packs": 0, "a_store_gets": 0, "pack_size": 0, "for_warehouse": 0, "style": 1}
    LINE = {"first_order": "The same for each store", "a_store_gets": 6, "in_packs": 0, "pack_size": 0, "by_size": "", "for_warehouse": 0, "filled_from": "", "level_too": "", "size_curve": "", "similar_color": "", "modified": "11", "first": 1}
    FIG = {"words": ["First order: 6 for each of 22 stores, 132 in all (9: 44, 10: 88).", "About 2 weeks of sales: Runner sells 2.9 a week in a store that has it."], "look": ["TR2, Slate: size 10 ran out."], "week": 2.9, "rate": 2.9, "whose": "Runner", "colors": [], "likes": ["Black"], "sized": 1,
           "bought": 0, "a_store": 6, "names": ["9", "10"], "units": 132, "sent": 132, "made": 132, "value": 15840, "stores": 22, "sizes": [["9", 44, 33.3, 0], ["10", 88, 66.7, 1]], "line": LINE}
    EMPTY = {**FIG, "words": [], "look": [], "a_store": 0, "units": 0, "sent": 0, "made": 0, "value": 0, "stores": 0, "sizes": [], "line": {**LINE, "first_order": "None", "a_store_gets": 0, "first": 0, "modified": "10"}}

    def buy(self, rows, figs, todo=(), **more):
        a = {"state": "ok", "rows": rows, "elsewhere": 0, "items": sorted({r["item"] for r in rows}), "cluster": "Main street", "clusters": ["Main street", "Small"], "of": 22, "start_levels": 1, "warehouses": ["Central"], "stores": 32, "from": "2026-08-03", "to": "2027-01-31",
             "read_at": "2027-02-12 08:10:00", "left": 0, "unread": 0, "days": 0, "change": "C1", "drafts": [["C1", "Spring", "dana@ace.example", 0, 0, ""]], "lines": [], "moved": [], **more.pop("buy", {})}
        return self.run_("buy", grid=GRID, state={"change": "C1", "plans": more.pop("plans", True), "all": [["Main street", 22, ""]]}, do=list(todo), copy=more.pop("copy", 0), answers={"buy": a, "split": {"state": "ok", "figs": figs, "currency": "USD", "left": 0}, **more})

    def test_weeks_of_sales_typed_in_place_of_pieces(self):
        """The walk of 26 December 2026: *enough for about six weeks* was worked out with a calculator, for each group of stores."""
        ok, like = {"state": "ok", "figs": {}, "currency": "", "clash": [], "gone": []}, {"similar_item": "RUNNER"}
        out = self.buy([self.ROW], {"L1": self.EMPTY}, [["way", 0, "weeks"], ["type", 0, "6"]], first=ok)
        self.assertEqual(sent(out, "first")["put"][0]["set"], {"first_order": "The same for each store", "a_store_gets": 17})      # 6 x 2.9 = 17.4
        self.assertEqual(out["toasts"], ["6 weeks of 2.9 a week is 17 a store."])
        # two colors of one style share the customers its similar item had: 8.7 for each
        out = self.buy([{**self.ROW, **like}, {**self.ROW, **like, "name": "L2", "color": "Sand"}], {"L1": self.EMPTY, "L2": self.EMPTY}, [["way", 0, "weeks"], ["type", 0, "6"]], first=ok)
        self.assertEqual((sent(out, "first")["put"][0]["set"]["a_store_gets"], out["toasts"]), (9, ["6 weeks of 2.9 a week, shared by its 2 colors, is 9 a store."]))
        # a total that is shared stays one, with what is held back on top: 22 stores x 17.4 = 382.8, and a quarter held back: 510
        shared = {"first_order": "By share", "share_total": 480, "shared": 1, "first": 1, "held_back": 25, "a_store_gets": 0}
        out = self.buy([{**self.ROW, **shared}], {"L1": {**self.FIG, "line": {**self.LINE, **shared}}}, [["way", 0, "weeks"], ["type", 0, "6"]], first=ok)
        self.assertEqual((sent(out, "first")["put"][0]["set"], out["toasts"]), ({"first_order": "By share", "share_total": 510}, ["6 weeks of 2.9 a week is 510 in all, with what is held back."]))

    def test_choosing_weeks_changes_nothing_until_they_are_typed(self):
        typed = {**self.ROW, "first": 1, "a_store_gets": 6}
        out = self.buy([typed], {"L1": self.FIG}, [["way", 0, "weeks"]])
        self.assertEqual(([v for v, _b in out["sent"] if v == "first"], out["typed"]), ([], [["", "weeks"]]))
        self.assertEqual(self.buy([typed], {"L1": self.FIG}, [["way", 0, "weeks"], ["way", 0, "The same for each store"]])["typed"], [["6", "The same for each store"]])
        out = self.buy([self.ROW], {"L1": {**self.EMPTY, "week": 0, "rate": 0}}, [["way", 0, "weeks"], ["type", 0, "6"]])
        self.assertEqual(([v for v, _b in out["sent"] if v == "first"], out["toasts"][0][:43]), ([], "Nothing like it was sold here in these days"))
        fig = {**self.FIG, "line": {**self.LINE, "a_store_gets": 17, "modified": "12"}}      # typed over what stood: the box then holds what they came to
        out = self.buy([typed], {"L1": self.FIG}, [["way", 0, "weeks"], ["type", 0, "6"]], first={"state": "ok", "figs": {"L1": fig}, "currency": "USD", "clash": [], "gone": []})
        self.assertEqual(out["typed"], [["17", "The same for each store"]])
        self.assertIn("6 weeks of 2.9 a weekSizes", out["rows"][0][0])      # her 6 did not vanish: what it became says so, under its box
        self.assertNotIn("6 weeks of 2.9 a week", self.buy([typed], {"L1": self.FIG}, [["way", 0, "weeks"], ["type", 0, "6"], ["type", 0, "9"]], first=[{"state": "ok", "figs": {"L1": f}, "currency": "USD", "clash": [], "gone": []} for f in (fig, {**fig, "line": {**fig["line"], "a_store_gets": 9, "modified": "13"}})])["rows"][0][0])

    def test_weeks_of_another_season_say_so_and_the_old_order_says_it_stands(self):
        """The walk of 26 December 2026: six weeks of a sandal at the pace of October was one pair a store; and 144 pairs stood beside an empty box."""
        ok = {"state": "ok", "figs": {"L1": {**self.FIG, "line": {**self.LINE, "a_store_gets": 17, "modified": "12"}}}, "currency": "USD", "clash": [], "gone": []}
        typed = lambda **line: self.buy([{**self.ROW, **line}], {"L1": self.EMPTY}, [["way", 0, "weeks"], ["type", 0, "6"]], first=ok)["rows"][0][0]      # noqa: E731
        other = "As sold 3 Aug 2026 to 31 Jan 2027, another season: pick its days under Sales compared with"
        self.assertNotIn(other, typed())                     # it joins on 14 March; a year before is 15 March 2026, outside 3 August to 31 January, but it joins within 45 days of them
        self.assertIn(other, typed(from_date="2027-05-01"))
        self.assertNotIn(other, typed(from_date="2027-10-01"))      # October a year before is among them
        out = self.buy([{**self.ROW, "first": 1, "a_store_gets": 24}], {"L1": {**self.FIG, "line": {**self.LINE, "a_store_gets": 24}}}, [["way", 0, "weeks"]])
        self.assertIn("24 a store, until you type the weeks", out["rows"][0][0])

    def test_a_copy_pressed_right_after_typing_is_of_nothing_older(self):
        """The line was right and the sentence under it was the one from before: one sheet, two answers."""
        fig = lambda q, m: {**self.FIG, "called": "TR2, Slate", "code": "TR2", "at": "Main street", "a_store": q, "line": {**self.LINE, "a_store_gets": q, "modified": m}}      # noqa: E731
        a = lambda q, m: {"state": "ok", "figs": {"L1": fig(q, m)}, "buys": {"TR2": [["Ace", "TR2-9", "2027-03", q]]}, "orders": {"TR2": []}, "currency": "USD", "left": 0, "clash": [], "gone": []}      # noqa: E731
        more = lambda: {"split": a(6, "11"), "first": {**a(18, "12"), "wait": 40}, "beside": [{"state": "ok", "said": ["buys 6"]}, {"state": "ok", "said": ["buys 18"], "wait": 40}]}      # noqa: E731
        out = self.buy([{**self.ROW, "first": 1, "a_store_gets": 6}], {}, [["typecopy", 0, "18"]], **more())
        self.assertEqual((out.get("clip"), out["toasts"]), (None, ["Still being worked out. Press Copy again in a moment."]))
        self.assertEqual(self.buy([{**self.ROW, "first": 1, "a_store_gets": 6}], {}, [["typecopy", 0, "18"]], copy=1, **more())["clip"].split("\n")[-1], "buys 18")

    def test_a_line_with_no_first_order_still_says_what_needs_a_look(self):
        """A sandal with no first order could never have arrived, and she read so once her change had gone."""
        out = self.buy([self.ROW], {"L1": {**self.EMPTY, "look": ["TR2, Slate: buy it for the warehouse first."]}})
        self.assertEqual(out["rows"][0][2], "1 thing needs a look")

    def test_every_empty_line_reads_as_it_shows(self):
        """One selector turned, and the next empty line showed the one while it was read as the other: 6 weeks became 6 pieces."""
        two = [self.ROW, {**self.ROW, "name": "L2", "item": "TR3"}]
        out = self.buy(two, {"L1": self.EMPTY, "L2": self.EMPTY}, [["way", 0, "weeks"]])
        self.assertEqual(out["typed"], [["", "weeks"], ["", "weeks"]])
        first = [{**self.ROW, "first": 1, "a_store_gets": 6}, {**self.ROW, "name": "L2", "item": "TR3"}]
        out = self.buy(first, {"L1": self.FIG, "L2": self.EMPTY}, [["way", 0, "weeks"], ["type", 1, "6"]], first={"state": "ok", "figs": {}, "currency": "", "clash": [], "gone": []})
        self.assertEqual((out["typed"][1][1], sent(out, "first")["put"][0]["set"]["a_store_gets"]), ("The same for each store", 17))      # 17 pieces for its 6 weeks, and the list says so at once
        self.assertEqual(self.buy(first, {"L1": self.FIG, "L2": self.EMPTY}, [["way", 0, "weeks"], ["open", 0]])["typed"][0], ["6", "The same for each store"])      # in its dialog a number is a number

    def test_a_slow_seller_and_figures_still_on_their_way(self):
        slow = {**self.EMPTY, "week": 0.14, "rate": 0.1401}
        out = self.buy([self.ROW], {"L1": slow}, [["way", 0, "weeks"], ["type", 0, "13"]], first={"state": "ok", "figs": {}, "currency": "", "clash": [], "gone": []})
        self.assertEqual((out["like"], sent(out, "first")["put"][0]["set"]["a_store_gets"], out["toasts"]), (["0.14 a week a store: Runner"], 2, ["13 weeks of 0.14 a week is 2 a store."]))
        out = self.buy([self.ROW], {}, [["way", 0, "weeks"], ["type", 0, "6"]])
        self.assertEqual(([v for v, _b in out["sent"] if v == "first"], out["toasts"]), ([], ["Its sales are still being read. Type the weeks again in a moment."]))

    def test_a_clearance_left_out_of_the_rate_is_said_beside_it(self):
        out = self.buy([self.ROW], {"L1": {**self.EMPTY, "week": 2.3, "cut": "1 Aug 2026 to 31 Aug 2026, sold mostly at 30% off or more"}})
        self.assertEqual((out["like"], out["rows"][0][0].endswith("Left out: 1 Aug 2026 to 31 Aug 2026, sold mostly at 30% off or more")), (["2.3 a week a store: Runner"], True))

    def test_the_change_stands_beside_its_budget_and_the_order_is_one_table(self):
        """The walk of 26 December 2026: the cost stood on one page and the budget on another, and the order went into her sheet by hand."""
        said = ["Shoes, March 2027: this change buys 7,920 USD. 7,000 is open. It passes the budget by 920.", "Orders and receipts as of 12 Feb 2027, 06:00."]
        fig = {**self.FIG, "called": "TR2, Slate", "code": "TR2", "at": "Main street", "cost": 6600, "buys": 0, "buys_cost": 0, "bought": 144, "bought_cost": 7200, "held_back": 12}
        out = self.buy([{**self.ROW, "first": 1, "a_store_gets": 6}], {}, copy=1, split={"state": "ok", "figs": {"L1": fig}, "buys": {"TR2": [["Ace", "TR2-9", "2027-03", 144]]}, "orders": {"TR2": [["TR2, Slate", "TR2", "Central", "2027-02-12", "9", 48, 50, "Shoes Co"], ["TR2, Slate", "TR2", "Central", "2027-02-12", "10", 96, 50, "Shoes Co"]]}, "currency": "USD", "cost_money": "USD", "left": 0}, beside={"state": "ok", "said": said})
        self.assertEqual([b["buys"] for v, b in out["sent"] if v == "beside"], [[["Ace", "TR2-9", "2027-03", 144]]])
        self.assertEqual(out["budget"], [[said[0], "rng-otb-over"], [said[1], ""]])
        self.assertEqual([r.split("\t") for r in out["clip"].split("\n")], [      # a size a column; and what is bought apart, the part held back in it
            ["What the stores get", "Code", "Where", "Stores", "9", "10", "In all", "Ordered there already", "Held back", "Lasts", "At list price, USD", "At cost, USD"], ["TR2, Slate", "TR2", "Main street", "22", "44", "88", "132", "", "12", "About 2 weeks", "15840", "6600"], ["The whole change", "", "", "", "44", "88", "132", "", "12", "", "15840", "6600"], [""],
            ["To buy, with what is held back", "Code", "Supplier", "For", "Needed by", "9", "10", "In all", "Cost of one, USD", "At cost, USD"], ["TR2, Slate", "TR2", "Shoes Co", "Central", "2027-02-12", "48", "96", "144", "50", "7200"], ["To buy in all", "", "", "", "", "48", "96", "144", "", "7200"], [""], *([w] for w in said)])

    def test_a_quantity_is_typed_saved_and_its_split_shown(self):
        out = self.buy([self.ROW], {"L1": self.EMPTY}, [["type", 0, "6"]], first={"state": "ok", "figs": {"L1": self.FIG}, "currency": "USD", "clash": [], "gone": []})
        self.assertEqual(sent(out, "first")["put"], [{"name": "L1", "seen": "10", "set": {"first_order": "The same for each store", "a_store_gets": 6}}])
        self.assertEqual(sent(out, "split")["clusters"], ["Main street", "Small"])
        self.assertEqual(out["rows"][0][1:], ["944" + "1088", "132 in 22 stores$15,840.00 at list priceAbout 2 weeks of sales1 thing needs a look"])
        self.assertEqual(out["foot"], "Main street: 132 units on 1 line, $15,840.00 at list price.")

    def test_what_is_ordered_there_already_is_not_counted_again(self):
        out = self.buy([{**self.ROW, "first": 1, "a_store_gets": 6}], {"L1": {**self.FIG, "sent": 60, "made": 60, "value": 7200, "look": []}})
        self.assertTrue(out["rows"][0][2].startswith("60 of 132 in 22 storesThe rest is ordered there already$7,200.00"), out["rows"][0][2])
        self.assertEqual(out["foot"], "Main street: 60 units on 1 line, $7,200.00 at list price.")

    def test_emptied_it_has_no_first_order(self):
        out = self.buy([{**self.ROW, "first": 1, "a_store_gets": 6}], {"L1": self.FIG}, [["type", 0, ""]], first={"state": "ok", "figs": {"L1": {**self.EMPTY, "line": {**self.EMPTY["line"], "modified": "12"}}}, "currency": "", "clash": [], "gone": []})
        self.assertEqual(sent(out, "first")["put"][0]["set"], {"first_order": "None", "a_store_gets": 0, "share_total": 0})
        self.assertIn("Type a quantity to see its sizes.", out["rows"][0][1])

    def test_figures_asked_before_a_save_never_come_over_it(self):
        out = self.buy([{**self.ROW, "modified": "20", "first": 1, "a_store_gets": 9}], {"L1": self.FIG})      # its figures are of 6, at 11
        self.assertEqual((out["boxes"], out["rows"][0][1]), (["9"], "Working it out"))

    def test_a_line_changed_by_somebody_else_shows_what_is_there(self):
        out = self.buy([self.ROW], {"L1": self.EMPTY}, [["type", 0, "9"]], first={"state": "ok", "figs": {"L1": self.FIG}, "currency": "", "clash": ["L1"], "gone": []})
        self.assertIn("TR2, Slate was changed by somebody else meanwhile, so nothing was written.", out["toasts"][0])
        self.assertEqual(out["boxes"], ["6"])

    # ---- a total, shared ----
    RULES = [["Launch", "This category's weekly sales", 18, 48, 40]]
    SHARED = {"shared": 1, "first": 1, "share_total": 480, "share_rule": "Launch", "share_by": "", "least_a_store": 18, "most_a_store": 48, "held_back": 40}

    def test_a_total_is_typed_in_the_row_and_the_next_empty_lines_open_on_it(self):
        fig = {"L1": {**self.FIG, "a_store": 36, "units": 288, "sent": 288, "made": 288, "stores": 8, "held_back": 192, "line": {**self.LINE, **self.SHARED, "first_order": "By share", "a_store_gets": 0}}}
        out = self.buy([self.ROW, {**self.ROW, "name": "L2", "color": "Sand"}], {"L1": self.EMPTY, "L2": {**self.EMPTY, "line": {**self.EMPTY["line"]}}}, [["way", 0, "By share"], ["type", 0, "480"], ["open", 0], ["box", "b-share-rule", "Launch"], ["type", 1, "90"]],
                       first={"state": "ok", "figs": fig, "currency": "USD", "clash": [], "gone": []}, buy={"rules": self.RULES})
        put = [b["put"][0]["set"] for v, b in out["sent"] if v == "first"]
        self.assertEqual(put, [{"first_order": "By share", "share_total": 480}, {"share_rule": "Launch"}, {"first_order": "By share", "share_total": 90, "share_rule": "Launch"}])      # the way alone writes nothing; the rule she picked goes with the next
        self.assertEqual(out["boxes"][0], "480")
        self.assertIn("Launch, 18 to 48, 40% held back", out["seen"][1][0][0][0])
        self.assertIn("288 in 8 stores, 192 held back", out["seen"][1][0][0][2])

    def test_new_dates_say_that_first_orders_are_worked_out_again(self):
        """The second walk of 26 December 2026: the sizes she had told her head of buying changed when she looked at another season for the next shoe."""
        dates = lambda fig, **line: self.buy([{**self.ROW, **line}], {"L1": fig}, [["dates", "2026-03-01", "2026-07-31"]])["toasts"]      # noqa: E731
        self.assertIn("worked out again from these dates", dates(self.FIG, first=1, a_store_gets=6)[-1])
        self.assertEqual(dates(self.EMPTY, first=0), [])

    def test_a_stores_quantity_becomes_the_clusters_total_and_back(self):
        out = self.buy([{**self.ROW, "first": 1, "a_store_gets": 6}], {"L1": self.FIG}, [["way", 0, "By share"]], first={"state": "ok", "figs": {}, "currency": "", "clash": [], "gone": []})
        self.assertEqual(sent(out, "first")["put"][0]["set"], {"first_order": "By share", "share_total": 132})      # 6 in each of 22 stores
        self.assertIn("6 a store is 132 in all. If 6 was the total, type it again.", out["toasts"])
        out = self.buy([{**self.ROW, **self.SHARED}], {"L1": {**self.FIG, "a_store": 36, "line": {**self.LINE, **self.SHARED}}}, [["way", 0, "The same for each store"]], first={"state": "ok", "figs": {}, "currency": "", "clash": [], "gone": []})
        self.assertEqual(sent(out, "first")["put"][0]["set"], {"first_order": "The same for each store", "a_store_gets": 36})
        out = self.buy([{**self.ROW, **self.SHARED}], {"L1": {**self.FIG, "line": {**self.LINE, **self.SHARED}}}, [["type", 0, ""]], first={"state": "ok", "figs": {}, "currency": "", "clash": [], "gone": []})
        self.assertEqual(sent(out, "first")["put"][0]["set"], {"first_order": "None", "a_store_gets": 0, "share_total": 0})

    # ---- a slow site: what she typed or picked stands until the answer to the last of it is here ----
    WAIT = [["none", 0, ""]] * 6

    def slow(self, row, todo, *lines, figs=None, **more):
        """A line, what she does on it while each save takes a while, and what the site holds after each."""
        said = [{"state": "ok", "figs": {"L1": {**self.FIG, "line": {**self.LINE, "modified": str(12 + i), "first": 1, "shared": 0, "a_store_gets": 0, "share_total": 0, **x}}}, "currency": "", "clash": [], "gone": [], "wait": 300} for i, x in enumerate(lines)]
        out = self.buy([{**self.ROW, **row}], {"L1": figs or (self.FIG if row.get("first") else self.EMPTY)}, [*todo, *self.WAIT], first=said, **more)
        return out, [b["put"][0]["set"] for v, b in out["sent"] if v == "first"]

    def test_a_number_typed_and_then_called_a_total_stays_that_number(self):
        """The hosted walk of 27 December 2026: 240, then *in all, shared* while the 240 was still being saved, came back as 240 a store: 1,440 pairs."""
        out, sets = self.slow({}, [["type", 0, "240"], ["way", 0, "By share"]], {"a_store_gets": 240}, {"shared": 1, "share_total": 240})
        self.assertEqual(sets, [{"first_order": "The same for each store", "a_store_gets": 240}, {"first_order": "By share", "share_total": 240}])
        self.assertEqual([b["put"][0]["seen"] for v, b in out["sent"] if v == "first"], ["10", "12"])
        self.assertEqual(out["typed"], [["240", "By share"]])
        self.assertIn("240 in all, shared by 22 stores.", out["toasts"])
        self.assertTrue(all(x[0][0][1] == "Working it out" for x in out["seen"][:3]), out["seen"][:3])      # never the sizes of 240 a store

    def test_a_total_typed_over_a_turned_number_is_a_total(self):
        """The page says *type it again*: typed before the turn was saved, it was read as a quantity for each store."""
        out, sets = self.slow({"first": 1, "a_store_gets": 6}, [["way", 0, "By share"], ["type", 0, "240"]], {"shared": 1, "share_total": 132}, {"shared": 1, "share_total": 240})
        self.assertEqual(sets, [{"first_order": "By share", "share_total": 132}, {"first_order": "By share", "share_total": 240}])
        self.assertEqual(out["typed"], [["240", "By share"]])

    def test_a_number_turned_and_turned_back_is_what_it_was(self):
        _out, sets = self.slow({"first": 1, "shared": 1, "share_total": 490}, [["way", 0, "The same for each store"], ["way", 0, "By share"]], {"a_store_gets": 22}, {"shared": 1, "share_total": 490})
        self.assertEqual([x.get("a_store_gets") or x["share_total"] for x in sets], [6, 490])      # not 6 in each of 22 stores, 132
        _out, sets = self.slow({"first": 1, "a_store_gets": 6}, [["type", 0, "240"], ["way", 0, "By share"], ["way", 0, "The same for each store"]], {"a_store_gets": 240}, {"shared": 1, "share_total": 240}, {"a_store_gets": 240})
        self.assertEqual(sets[-1], {"first_order": "The same for each store", "a_store_gets": 240})      # what the box and the list beside it say

    def test_a_quantity_whose_figures_she_saw_is_turned_into_the_total(self):
        _out, sets = self.slow({}, [["type", 0, "12"], *self.WAIT, ["way", 0, "By share"]], {"a_store_gets": 12}, {"shared": 1, "share_total": 264})
        self.assertEqual(sets[-1], {"first_order": "By share", "share_total": 264})

    def test_weeks_picked_right_after_the_number_are_weeks(self):
        out, sets = self.slow({"similar_item": "RUNNER"}, [["type", 0, "6"], ["way", 0, "weeks"]], {"a_store_gets": 6}, {"a_store_gets": 17}, figs={**self.EMPTY, "rate": 2.8, "week": 2.8, "stores": 22})
        self.assertEqual(sets[-1], {"first_order": "The same for each store", "a_store_gets": 17})
        self.assertEqual(out["typed"], [["17", "The same for each store"]])

    def test_a_number_stays_in_its_box_while_another_is_saved(self):
        """The same walk: the second color's number went away when the first one's sizes came, and was back half a minute later."""
        fig = lambda k, m, q: {"state": "ok", "figs": {k: {**self.FIG, "line": {**self.LINE, "modified": m, "a_store_gets": q}}, **({"L2": self.EMPTY} if k == "L1" else {})}, "currency": "", "clash": [], "gone": []}      # noqa: E731
        out = self.buy([self.ROW, {**self.ROW, "name": "L2", "color": "Sand"}], {"L1": self.EMPTY, "L2": self.EMPTY}, [["type", 0, "40"], ["type", 1, "41"], ["none", 0, ""]], first=[{**fig("L1", "12", 40), "wait": 200}, {**fig("L2", "13", 41), "wait": 1500}])
        self.assertEqual(out["boxes"], ["40", "41"])

    def test_the_page_read_again_during_a_save_keeps_what_is_being_saved(self):
        out, sets = self.slow({}, [["type", 0, "240"], ["reload", 0, ""], ["way", 0, "By share"]], {"a_store_gets": 240}, {"shared": 1, "share_total": 240}, split=[{"state": "ok", "figs": {"L1": self.EMPTY}, "currency": ""}, {"state": "ok", "figs": {}, "currency": "", "wait": 900}])
        self.assertEqual((sets[-1], out["typed"], [x[2] for x in out["seen"][:3]]), ({"first_order": "By share", "share_total": 240}, [["240", "By share"]], [["240"]] * 3))

    def test_another_item_group_picked_during_a_save_stops_nothing(self):
        """The answer found no rows and broke the line of saves: nothing typed after it was sent, and *Send for approval* never came back."""
        out, sets = self.slow({}, [["type", 0, "9"], ["away", 0, ""], *self.WAIT, ["reload", 0, ""], ["type", 0, "12"]], {"a_store_gets": 9}, {"a_store_gets": 12})
        self.assertEqual(([x["a_store_gets"] for x in sets], out["boxes"]), ([9, 12], ["12"]))

    def test_a_change_is_not_sent_with_the_number_before(self):
        out = self.buy([{**self.ROW, "first": 1, "a_store_gets": 6}], {"L1": self.FIG}, [["typesend", 0, "240"]], first={"state": "refused", "why": "No answer."})
        self.assertNotIn("send", [v for v, _b in out["sent"]])
        self.assertIn("Not sent. TR2, Slate: No answer. The page shows what is saved: look, and type it again.", out["note"])
        out = self.buy([{**self.ROW, "first": 1, "a_store_gets": 6}], {"L1": self.FIG}, [["type", 0, "240"], ["send", 0, ""]], first={"state": "refused", "why": "No answer."}, send={"state": "ok", "sent": 0, "said": "", "look": []})
        self.assertIn("send", [v for v, _b in out["sent"]])      # she has read it, and presses again

    def test_what_she_typed_after_somebody_elses_change_is_not_written_over_it(self):
        out = self.buy([self.ROW], {"L1": self.EMPTY}, [["type", 0, "9"], ["way", 0, "By share"], *self.WAIT], first={"state": "ok", "figs": {"L1": {**self.FIG, "line": {**self.LINE, "shared": 0, "share_total": 0}}}, "currency": "", "clash": ["L1"], "gone": [], "wait": 300})
        self.assertEqual((sum(v == "first" for v, _b in out["sent"]), out["boxes"]), (1, ["6"]))

    def test_a_change_of_two_item_groups_keeps_its_numbers_without_figures(self):
        line = lambda m, **x: {"state": "ok", "figs": {}, "currency": "", "left": 0, "wider": "All Item Groups", "lines": {"L1": {**self.LINE, "modified": m, **x}}, "clash": [], "gone": [], "wait": 200}      # noqa: E731
        out = self.buy([self.ROW], {}, [["type", 0, "240"], ["way", 0, "By share"], *self.WAIT], split={"state": "ok", "figs": {}, "currency": "", "wider": "All Item Groups"}, first=[line("12", a_store_gets=240), line("13", shared=1, share_total=240)])
        self.assertEqual(([b["put"][0]["seen"] for v, b in out["sent"] if v == "first"], out["typed"]), (["10", "12"], [["240", "By share"]]))

    def test_the_figures_of_a_save_answered_from_another_cluster_are_kept(self):
        """Four lines typed, the next cluster opened: *Copy the order* gave one of the four."""
        other = {**self.ROW, "name": "L9", "cluster": "Small"}
        b = lambda rows, c: {"state": "ok", "rows": rows, "elsewhere": 0, "items": ["TR2"], "cluster": c, "clusters": ["Main street", "Small"], "of": 22, "start_levels": 1, "warehouses": [], "stores": 32, "from": "2026-08-03", "to": "2027-01-31", "read_at": "2027-02-12 08:10:00", "left": 0, "unread": 0, "days": 0, "change": "C1", "drafts": [["C1", "Spring", "dana@ace.example", 0, 0, ""]], "lines": [], "moved": []}      # noqa: E731
        first = {"state": "ok", "figs": {"L1": {**self.FIG, "line": {**self.LINE, "modified": "12", "a_store_gets": 6}}}, "currency": "", "clash": [], "gone": [], "wait": 400}
        out = self.run_("buy", grid=GRID, state={"change": "C1", "plans": True, "all": [["Main street", 22, ""]]}, do=[["type", 0, "6"], ["reload", 0, ""], *self.WAIT], answers={"buy": [b([self.ROW], "Main street"), b([other], "Small")], "split": {"state": "ok", "figs": {"L1": self.EMPTY, "L9": self.EMPTY}, "currency": ""}, "first": first})
        self.assertIn("132 units on 1 line", out["foot"])

    def test_weeks_picked_again_while_the_last_weeks_are_saved_stay_weeks(self):
        out, sets = self.slow({"similar_item": "RUNNER"}, [["way", 0, "weeks"], ["type", 0, "3"], ["way", 0, "weeks"], ["none", 0, ""], ["none", 0, ""], ["none", 0, ""], ["type", 0, "4"]], {"a_store_gets": 8}, {"a_store_gets": 11}, figs={**self.EMPTY, "rate": 2.8, "week": 2.8, "stores": 22})
        self.assertEqual([x["a_store_gets"] for x in sets], [8, 12])      # four weeks at 2.9 a week, not 4 pieces

    def test_a_refused_save_is_said_with_its_line_until_that_line_is_saved(self):
        ok = lambda k, m: {"state": "ok", "figs": {k: {**self.FIG, "line": {**self.LINE, "modified": m}}}, "currency": "", "clash": [], "gone": []}      # noqa: E731
        two = [self.ROW, {**self.ROW, "name": "L2", "color": "Sand"}]
        out = self.buy(two, {"L1": self.EMPTY, "L2": self.EMPTY}, [["type", 0, "5"], ["type", 1, "6"], ["none", 0, ""]], first=[{"state": "refused", "why": "No answer."}, ok("L2", "12")])
        self.assertIn("TR2, Slate: No answer.", out["note"])
        out = self.buy(two, {"L1": self.EMPTY, "L2": self.EMPTY}, [["type", 0, "5"], ["type", 0, "6"], ["none", 0, ""]], first=[{"state": "refused", "why": "No answer."}, ok("L1", "12")])
        self.assertNotIn("No answer.", out["note"])

    def test_the_boxes_of_a_pack_keep_what_she_typed_while_they_are_saved(self):
        out = self.buy([{**self.ROW, "first": 1, "a_store_gets": 24}], self.full("11", a_store_gets=24)["figs"], [["open", 0], ["tick", "b-in-packs", True], ["box", "b-pack-9", "4"], ["box", "b-pack-10", "8"], ["none", 0, ""], ["none", 0, ""], ["none", 0, ""], ["box", "b-pack-9", "5"]],
                       first=[{**self.full("13", (4, 0), in_packs=1, by_size="9: 4", a_store_gets=6), "wait": 200}, {**self.full("14", (4, 8), in_packs=1, by_size="9: 4, 10: 8", a_store_gets=2), "wait": 1500}, self.full("15", (5, 8), in_packs=1, by_size="9: 5, 10: 8", a_store_gets=2)])
        self.assertEqual([b["put"][0]["set"]["by_size"] for v, b in out["sent"] if v == "first"][:2], ["9: 4", "9: 4, 10: 8"])
        self.assertIn('"8"', json.dumps(out["packs"][5]))      # the first answer, of one box, came between

    def test_packs_are_not_unticked_from_the_figures_before(self):
        out = self.buy([{**self.ROW, "first": 1, "a_store_gets": 30}], self.full("11", a_store_gets=30)["figs"], [["open", 0], ["tick", "b-in-packs", True], ["box", "b-units-in-a-pack", "12"], ["tick", "b-in-packs", False]], first={**self.full("12", (4, 8), in_packs=1, pack_size=12, a_store_gets=3), "wait": 700})
        self.assertEqual(len([v for v, _b in out["sent"] if v == "first"]), 1)
        self.assertIn("Its packs are still being saved.", out["seen"][-1][1])

    def test_nothing_is_typed_on_a_style_before_its_colors_are_known(self):
        out = self.buy([{**self.ROW, "color": "", "style": 1}, {**self.ROW, "name": "L2", "color": "", "style": 0}], {}, [], split={"state": "ok", "figs": {}, "currency": "", "wait": 900})
        self.assertEqual(out["off"], [True, False])
        self.assertEqual(self.buy([{**self.ROW, "color": "", "style": 1}], {"L1": {**self.EMPTY, "colors": []}})["off"], [False])
        style = {**self.ROW, "color": "", "style": 1}
        self.assertEqual(self.buy([style], {}, [], split={"state": "refused", "why": "x"})["off"], [False])      # no figures will come: it is hers to type
        self.assertEqual(self.buy([style], {}, [], buy={"unread": 1})["off"], [False])
        out = self.buy([style, {**style, "name": "L2", "item": "TR3"}], {}, [], buy={"items": ["TR2", "TR3", *(f"A{i:02}" for i in range(45))]}, split=[{"state": "ok", "figs": {"L1": {**self.EMPTY, "colors": []}}, "currency": ""}, {"state": "ok", "figs": {}, "currency": "", "wait": 900}])
        self.assertEqual(out["off"], [False, True])      # its own are here, the next ones' are not
        self.assertIn("The 9 typed for the whole style is not used.", self.buy([{**self.ROW, "color": "", "first": 1, "a_store_gets": 9}], {"L1": {**self.EMPTY, "colors": ["Sand", "Slate"], "line": {**self.LINE, "first": 1, "a_store_gets": 9}}})["rows"][0][0])

    def test_a_way_with_no_number_yet_is_saved_and_the_part_held_back_survives_the_round_trip(self):
        ok = {"state": "ok", "figs": {}, "currency": "", "clash": [], "gone": []}
        out = self.buy([{**self.ROW, "first": 1}], {"L1": {**self.EMPTY, "line": {**self.EMPTY["line"], "first": 1}}}, [["way", 0, "By share"]], first=ok)      # imported: the same for each store, and no number
        self.assertEqual(sent(out, "first")["put"][0]["set"], {"first_order": "By share"})
        line = {**self.LINE, **self.SHARED, "shared": 0, "share_total": 480, "a_store_gets": 36}      # 480 with 40% held gave 36 a store
        out = self.buy([{**self.ROW, **line}], {"L1": {**self.FIG, "stores": 8, "line": line}}, [["way", 0, "By share"]], first=ok)
        self.assertEqual(sent(out, "first")["put"][0]["set"], {"first_order": "By share", "share_total": 480})

    def test_a_quantity_that_takes_a_rule_with_a_part_held_back_sends_what_it_sent(self):
        ok, fig = {"state": "ok", "figs": {}, "currency": "", "clash": [], "gone": []}, {**self.FIG, "stores": 8, "line": {**self.LINE, "a_store_gets": 24}}
        out = self.buy([{**self.ROW, **self.SHARED}, {**self.ROW, "name": "L2", "color": "Sand", "first": 1, "a_store_gets": 24}], {"L1": {**self.FIG, "line": {**self.LINE, **self.SHARED}}, "L2": fig}, [["open", 0], ["box", "b-share-rule", "Launch"], ["way", 1, "By share"]], first=ok, buy={"rules": self.RULES})
        self.assertEqual([b["put"][0]["set"] for v, b in out["sent"] if v == "first"][-1], {"first_order": "By share", "share_total": 320, "share_rule": "Launch"})      # 24 in 8 stores is 192, and 40% of 320 is held

    HERS = {"first": 1, "shared": 1, "share_total": 240, "share_by": "The similar item's weekly sales", "held_back": 25, "least_a_store": 0, "most_a_store": 0, "share_rule": ""}

    def test_the_next_color_is_shared_as_the_last_one_with_the_part_held_back(self):
        """Forgotten on the second color, the quarter she keeps would have gone out with the rest."""
        ok, sand = {"state": "ok", "figs": {}, "currency": "", "clash": [], "gone": []}, {**self.ROW, "name": "L2", "color": "Sand"}
        figs = {"L1": {**self.FIG, "line": {**self.LINE, **self.HERS}}, "L2": {**self.EMPTY, "stores": 8}}
        told = lambda out: [b["put"][0]["set"] for v, b in out["sent"] if v == "first"]      # noqa: E731
        out = self.buy([{**self.ROW, **self.HERS}, sand], figs, [["way", 1, "By share"], ["type", 1, "144"]], first=ok)
        self.assertEqual(told(out), [{"first_order": "By share", "share_total": 144, "share_rule": "", "share_by": "The similar item's weekly sales", "least_a_store": 0, "most_a_store": 0, "held_back": 25}])
        self.assertIn("TR2, Sand is shared as Slate is: by the similar item's sales, 25% held back.", out["toasts"])
        self.assertIn("by the similar item's sales, 25% held back", out["rows"][1][0])
        out = self.buy([{**self.ROW, **self.HERS}, {**sand, "first": 1, "a_store_gets": 18}], {**figs, "L2": {**self.FIG, "stores": 8, "line": {**self.LINE, "a_store_gets": 18}}}, [["way", 1, "By share"]], first=ok)
        self.assertEqual((told(out)[0]["share_total"], told(out)[0]["held_back"]), (192, 25))      # 18 in 8 stores is 144, and a quarter of 192 is kept
        # one whose figures she took off keeps none; another style, and a style whole, take none
        out = self.buy([{**self.ROW, **self.HERS}, {**sand, "first": 1, "shared": 1, "share_total": 100}], {**figs, "L2": {**self.FIG, "line": {**self.LINE, "shared": 1, "share_total": 100, "a_store_gets": 0}}}, [["type", 1, "144"]], first=ok)
        self.assertEqual(told(out), [{"first_order": "By share", "share_total": 144}])
        out = self.buy([{**self.ROW, **self.HERS}, {**sand, "item": "TR3"}], figs, [["way", 1, "By share"], ["type", 1, "144"]], first=ok)
        self.assertEqual(told(out), [{"first_order": "By share", "share_total": 144}])

    def test_a_rule_picked_and_the_next_color_typed_before_the_site_answers(self):
        """The rule's name stood on the line and its figures did not yet: the next color was sent with nothing held back."""
        slow, sand = {"state": "ok", "figs": {}, "currency": "", "clash": [], "gone": [], "wait": 400}, {**self.ROW, "name": "L2", "color": "Sand"}
        was = {"first": 1, "shared": 1, "share_total": 240, "held_back": 25}      # which the rule takes the place of
        out = self.buy([{**self.ROW, **was}, sand], {"L1": {**self.FIG, "line": {**self.LINE, **was, "a_store_gets": 0}}, "L2": self.EMPTY}, [["open", 0], ["box", "b-share-rule", "Launch"], ["way", 1, "By share"], ["type", 1, "144"], *self.WAIT, *self.WAIT], first=slow, buy={"rules": self.RULES})
        self.assertEqual([b["put"][0]["set"] for v, b in out["sent"] if v == "first"], [{"share_rule": "Launch"}, {"first_order": "By share", "share_total": 144, "share_rule": "Launch"}])
        was = {**was, "held_back": 0}
        named = {**self.ROW, **was, "share_rule": "Launch"}      # named in a sheet, and nobody has filled it in yet
        out = self.buy([named, sand], {"L1": {**self.FIG, "line": {**self.LINE, **was, "share_rule": "Launch"}}, "L2": self.EMPTY}, [["way", 1, "By share"], ["type", 1, "144"]], first={**slow, "wait": 0}, buy={"rules": self.RULES})
        self.assertEqual([b["put"][0]["set"] for v, b in out["sent"] if v == "first"], [{"first_order": "By share", "share_total": 144, "share_rule": "Launch"}])

    def test_the_color_she_forgot_takes_the_figures_and_never_takes_them_away(self):
        ok, sand = {"state": "ok", "figs": {}, "currency": "", "clash": [], "gone": []}, {**self.ROW, "name": "L2", "color": "Sand", "first": 1, "shared": 1, "share_total": 144}
        figs = {"L1": {**self.FIG, "line": {**self.LINE, **self.HERS}}, "L2": {**self.FIG, "line": {**self.LINE, "shared": 1, "share_total": 144, "a_store_gets": 0}}}
        out = self.buy([{**self.ROW, **self.HERS}, sand], figs, [["open", 1], ["press", "b-press-share-this-color-as-slate-is"]], first=ok)
        self.assertNotIn("Share Slate as this color is", out["seen"][0][1])
        self.assertEqual([(b["put"][0]["name"], b["put"][0]["set"]["held_back"]) for v, b in out["sent"] if v == "first"], [("L2", 25)])

    def test_a_color_given_before_the_part_was_held_back_is_asked_about(self):
        ok, sand = {"state": "ok", "figs": {}, "currency": "", "clash": [], "gone": []}, {**self.ROW, "name": "L2", "color": "Sand", "first": 1, "shared": 1, "share_total": 144}
        figs = {"L1": {**self.FIG, "line": {**self.LINE, **self.HERS}}, "L2": {**self.FIG, "line": {**self.LINE, "shared": 1, "share_total": 144, "a_store_gets": 0}}}
        out = self.buy([{**self.ROW, **self.HERS}, sand], figs, [["open", 0], ["press", "b-press-share-sand-as-this-color-is"]], first=ok)
        self.assertIn("Sand: nothing held back, by what each store sells.Share Sand as this color is", out["seen"][0][1])
        self.assertEqual([b["put"][0] for v, b in out["sent"] if v == "first"], [{"name": "L2", "seen": self.LINE["modified"], "set": {"share_rule": "", "share_by": "The similar item's weekly sales", "least_a_store": 0, "most_a_store": 0, "held_back": 25}}])
        self.assertNotIn("as this color is", out["seen"][1][1])      # they are alike now
        self.assertNotIn("as this color is", self.buy([{**self.ROW, **self.HERS}], figs, [["open", 0]])["seen"][0][1])

    def test_the_rule_picked_last_never_replaces_what_a_line_has(self):
        row, ok = {**self.ROW, "name": "L2", "color": "Sand", "least_a_store": 5}, {"state": "ok", "figs": {}, "currency": "", "clash": [], "gone": []}
        out = self.buy([{**self.ROW, **self.SHARED}, row], {"L1": {**self.FIG, "line": {**self.LINE, **self.SHARED}}, "L2": {**self.EMPTY, "line": {**self.EMPTY["line"], "least_a_store": 5}}}, [["open", 0], ["box", "b-share-rule", "Launch"], ["way", 1, "By share"], ["type", 1, "90"]], first=ok, buy={"rules": self.RULES})
        self.assertEqual([b["put"][0]["set"] for v, b in out["sent"] if v == "first"][-1], {"first_order": "By share", "share_total": 90})

    def test_the_lines_own_figures_and_what_each_store_gets(self):
        full = {"by": [["Harbour Mall", [16, 32]]], "held": [64, 128], "share": [["Harbour Mall", 62, 48], ["Airport", 12, 18]], "curve": None, "rows": [], "pack": []}
        line = {**self.LINE, **self.SHARED, "a_store_gets": 0}
        out = self.buy([{**self.ROW, **self.SHARED}], {"L1": {**self.FIG, "full": full, "line": line}}, [["open", 0], ["box", "b-held-back-", "30"], ["box", "b-share-by", "The similar item's weekly sales"]], first={"state": "ok", "figs": {}, "currency": "", "clash": [], "gone": []}, buy={"rules": self.RULES})
        self.assertEqual([b["put"][0]["set"] for v, b in out["sent"] if v == "first"], [{"held_back": 30}, {"share_by": "The similar item's weekly sales"}])
        self.assertIn("StoreSells a weekGetsHarbour Mall6248Airport1218", out["seen"][0][1])
        self.assertNotIn("In packs", out["seen"][0][1])

    # ---- what the page filters by, and the options ----
    MADE = {"state": "ok", "attributes": [["Color", 1, ["Sand", "Slate"]], ["Size", 0, ["9", "10"]]], "has": {"runner": [0, 2], "runner 2": [1, 3], "TR2": [0, 1, 2]}}

    def test_only_the_items_made_in_the_value_picked_are_shown(self):
        out = self.run_("made", grid=GRID, pick=["0", "3"], answers={"grid": ANSWER, "attributes": self.MADE})
        self.assertEqual(out["list"], ["Any color, size", ["Color", ["Sand", "Slate"]], ["Size", ["9", "10"]]])
        self.assertEqual((len(out["rows"][""]), out["rows"]["0"], out["rows"]["3"]), (6, ["runner"], ["runner 2"]))
        self.assertEqual(sum(v == "attributes" for v, _b in out["sent"]), 1)

    def test_in_the_buy_a_line_for_one_color_is_of_that_color(self):
        rows = [self.ROW, {**self.ROW, "name": "L2", "color": "Sand"}, {**self.ROW, "name": "L3", "item": "CAP", "color": ""}]
        got = lambda v: self.buy(rows, {"L1": self.EMPTY}, [["made", None, v]], attributes=self.MADE)["kept"]      # noqa: E731
        self.assertEqual((got("0"), got("2"), got("")), (["L2"], ["L1", "L2"], ["L1", "L2", "L3"]))

    def test_the_heading_counts_the_options_again_after_a_press(self):
        grid = {**GRID, "options": {"Main street": "3 of the 4 options set for it"}}
        self.assertIn("1 leaving. 3 of the 4 options set for it", self.run_("heads", grid=grid)["heads"][1])
        out = self.run_("recount", grid=grid, answers={"lines": {"state": "ok", "change": "C1", "title": "t", "put": [line("runner 2")], "dropped": [], "clash": []}, "options": {"state": "ok", "options": {"Main street": "5 options, 1 over the 4 set for it"}}})
        self.assertIn("5 options, 1 over the 4 set for it", out["heads"][1])
        self.assertFalse([v for v, _b in self.run_("recount", grid=GRID, answers={"lines": {"state": "ok", "change": "C1", "title": "t", "put": [], "dropped": [], "clash": []}})["sent"] if v == "options"])
        self.assertIn("Main street: 38 of the 40 options set for it.", self.buy([self.ROW], {"L1": self.EMPTY}, buy={"options": {"Main street": "38 of the 40 options set for it"}})["foot"])

    def test_a_style_in_several_colors_is_planned_by_color(self):
        out = self.buy([{**self.ROW, "color": ""}], {"L1": {**self.EMPTY, "colors": ["Sand", "Slate"]}})
        self.assertEqual((out["rows"][0][0], out["boxes"]), ("Made in 2 colors: a first order is given color by color.Plan it by color", [None]))

    def full(self, n, pack=(), **line):
        rows = [["9", 100, 33.3, "", 33.3, "", 44, 44, 1], ["10", 200, 66.7, "", 66.7, "", 88, 88, 1]]
        return {"state": "ok", "figs": {"L1": {**self.FIG, "full": {"by": [["Oak Street", [2, 4]]], "held": [], "curve": {"name": "S1", "called": "its size curve", "words": "", "sold": 300}, "rows": rows, "pack": list(pack)}, "line": {**self.LINE, "modified": n, **line}}}, "currency": "", "clash": [], "gone": [], "said": ""}

    def test_units_become_whole_packs_and_it_says_so(self):
        out = self.buy([{**self.ROW, "first": 1, "a_store_gets": 30}], self.full("11", a_store_gets=30)["figs"], [["open", 0], ["tick", "b-in-packs", True], ["box", "b-units-in-a-pack", "12"]],
                       first=[self.full("12", (4, 8), in_packs=1, pack_size=12, a_store_gets=3)])
        put = [b["put"][0] for v, b in out["sent"] if v == "first"]
        self.assertEqual([(x["seen"], x["set"]) for x in put], [("11", {"pack_size": 12, "a_store_gets": 3, "in_packs": 1, "first_order": "The same for each store"})])      # nothing before the pack's size is known: 30 would be 30 packs
        self.assertIn("30 a store is 2.5 packs: 3 packs, 36.", out["seen"][-1][1])
        self.assertEqual(out["boxes"], ["3"])

    def test_a_pack_typed_box_by_box_is_counted_again_at_each(self):
        out = self.buy([{**self.ROW, "first": 1, "a_store_gets": 24}], self.full("11", a_store_gets=24)["figs"], [["open", 0], ["tick", "b-in-packs", True], ["box", "b-pack-9", "4"], ["box", "b-pack-10", "8"]],
                       first=[self.full("13", (4, 0), in_packs=1, by_size="9: 4", a_store_gets=6), self.full("14", (4, 8), in_packs=1, by_size="9: 4, 10: 8", a_store_gets=2)])
        self.assertEqual([(b["put"][0]["set"]["by_size"], b["put"][0]["set"]["a_store_gets"]) for v, b in out["sent"] if v == "first"], [("9: 4", 6), ("9: 4, 10: 8", 2)])      # 24 a store all the way
        self.assertIn("24 a store is 2 packs: 2 packs, 24.", out["seen"][-1][1])

    def test_packs_unticked_give_the_units_back(self):
        out = self.buy([{**self.ROW, "first": 1, "a_store_gets": 3, "in_packs": 1, "pack_size": 12}], {"L1": {**self.full("11", (4, 8), in_packs=1, pack_size=12, a_store_gets=3)["figs"]["L1"], "a_store": 36}}, [["open", 0], ["tick", "b-in-packs", False]], first=[self.full("12", a_store_gets=36)])
        self.assertEqual(sent(out, "first")["put"][0]["set"], {"in_packs": 0, "by_size": "", "pack_size": 0, "a_store_gets": 36, "first_order": "The same for each store"})

    def test_a_save_that_is_refused_says_why_and_it_stays(self):
        out = self.buy([self.ROW], {"L1": self.EMPTY}, [["type", 0, "6"]], first={"state": "refused", "why": "This change was sent meanwhile."})
        self.assertTrue(out["note"].startswith("TR2, Slate: This change was sent meanwhile. The page shows what is saved"), out["note"])
        self.assertEqual(sum(v == "buy" for v, _b in out["sent"]), 2)

    def test_send_waits_for_what_was_typed_just_now(self):
        out = self.buy([self.ROW], {"L1": self.EMPTY}, [["typesend", 0, "6"]], first={"state": "ok", "figs": {"L1": self.FIG}, "currency": "USD", "clash": [], "gone": [], "wait": 40}, send={"state": "refused", "why": "x"})
        self.assertEqual(([v for v, _b in out["sent"] if v in ("first", "check", "send")], out["together"]), (["first", "check", "send"], 1))

    def test_an_item_added_for_one_store_only_gets_its_first_order_there(self):
        r = ["TR2", "TR2", "", 1, 4, None, [], [], 0, 0, 1, 1, [], [], {}, 0]
        mine = {**line("TR2", cluster="", store="Oak Street"), "color": "Slate", "first": 0}
        none = {**self.EMPTY, "names": ["9", "10"], "full": None}
        out = self.run_("own", one={"rows": [r], "member": ["Main street"]}, lines=[mine], type="5", answers={"split": {"state": "ok", "figs": {"L1": none}, "left": 0}, "own": {"state": "ok", "line": "L1"}, "store": {"state": "slow"}})
        self.assertEqual((out["values"], sent(out, "own")["sizes"]), (["", "", ""], [["9", 5], ["10", 0]]))      # how many in all, and its two sizes
        self.assertIn("This store gets no first order then. Where reorder levels start for this item, its level orders it, on its day.", out["body"])

    def test_a_reader_types_nothing(self):
        out = self.buy([{**self.ROW, "first": 1, "a_store_gets": 6}], {"L1": self.FIG}, plans=False)
        self.assertEqual(out["off"], [True])

    def test_the_levels_tick_is_sent_as_it_stands(self):
        out = self.buy([self.ROW], {"L1": self.EMPTY}, [["levels", None, False]], first={"state": "ok", "figs": {}, "currency": "", "clash": [], "gone": []})
        self.assertEqual((sent(out, "first")["levels"], sent(out, "first")["put"]), (0, []))

    def test_shares_typed_one_after_the_other_wait_for_each_other(self):
        full = {"by": [["Oak Street", [2, 4]]], "held": [], "curve": {"name": "S1", "called": "its size curve", "words": "", "sold": 300}, "rows": [["9", 100, 33.3, "", 33.3, "", 44, 44, 1], ["10", 200, 66.7, "", 66.7, "", 88, 88, 1]], "pack": []}
        fig = {"L1": {**self.FIG, "full": full}}
        out = self.buy([{**self.ROW, "first": 1, "a_store_gets": 6}], fig, [["open", 0], ["both", ["b-size-9", "b-size-10"], "30"]], share=[{"state": "ok", "figs": fig, "said": "", "wait": 40}, {"state": "ok", "figs": fig, "said": ""}])
        self.assertEqual([(b["size"], b["value"]) for v, b in out["sent"] if v == "share"], [("9", "30"), ("10", "30")])
        self.assertEqual(out["together"], 1)                 # the second was sent once the first had answered

    def test_more_than_eight_clusters_are_read_eight_at_a_time(self):
        names = [f"C{i}" for i in range(10)]
        buy = {"state": "ok", "rows": [], "elsewhere": 0, "items": [], "cluster": "C0", "clusters": names, "of": 2, "start_levels": 1, "warehouses": [], "stores": 20, "from": "2026-08-03", "to": "2027-01-31", "read_at": "", "left": 20, "unread": 20, "days": 0, "change": "C1", "drafts": [], "lines": [], "moved": []}
        out = self.run_("buy", grid=GRID, at="C0", state={"change": "C1", "all": [["C0", 2, ""]]}, answers={"buy": [buy, {**buy, "left": 0, "unread": 0}], "read": [{"state": "ok", "since": "s", "done": 16, "of": 16}, {"state": "ok", "since": "s", "done": 4, "of": 4}]})
        self.assertEqual([b["clusters"] for v, b in out["sent"] if v == "read"], [names[:8], names[8:]])

    def test_a_change_of_more_than_one_group_says_which_to_pick(self):
        out = self.run_("buy", grid=GRID, state={"change": "C1", "all": [["Main street", 22, ""]]}, answers={"buy": {"state": "ok", "rows": [self.ROW], "elsewhere": 1, "items": ["TR2"], "cluster": "Main street", "clusters": ["Main street"], "of": 22, "start_levels": 1, "warehouses": [], "stores": 22, "from": "", "to": "", "read_at": "",
                        "left": 0, "unread": 0, "days": 0, "change": "C1", "drafts": [], "lines": [], "moved": []}, "split": {"state": "ok", "figs": {}, "currency": "", "left": 0, "wider": "Footwear"}})
        self.assertEqual(out["rows"][0][1], "Its sizes show under Footwear")
        self.assertIn("Pick Footwear under Item group to see how they split", out["foot"])

    def test_no_item_of_the_change_joins_the_cluster(self):
        out = self.buy([], {})
        self.assertEqual(out["none"], [False, "No item of this change joins Main streetAdd items under By cluster, then say here how many each store gets first.By cluster"])
        out = self.buy([], {}, buy={"elsewhere": 2})
        self.assertIn("2 items of it are in another item group: pick that group above.", out["none"][1])

    def test_one_stores_sizes(self):
        r = ["TR2", "TR2", "", 1, 4, None, [], [], 0, 0, 1, 1, [], [], {}, 0]
        mine = {**line("TR2", similar_item="RUNNER"), "color": "Slate", "first": 1}
        fig = {**self.FIG, "full": {"by": [["Mill Road", [3, 3]], ["Oak Street", [2, 4]]], "held": [], "curve": None, "rows": [], "pack": []}}
        out = self.run_("own", one={"rows": [r], "member": ["Main street"]}, lines=[mine], type="5", answers={"split": {"state": "ok", "figs": {"L1": fig}, "left": 0}, "own": {"state": "ok", "line": "L2"}, "store": {"state": "slow"}})
        self.assertEqual((out["know"], out["values"]), (["join", "Adding Slate, not sent yet."], ["2", "4"]))
        x = sent(out, "own")
        self.assertEqual((x["line"], x["store"], x["sizes"]), ("L1", "Oak Street", [["9", 5], ["10", 4]]))

    def test_a_store_follows_its_cluster_again(self):
        r = ["runner", "Runner", "", 1, 3, [0, "", "2027-01-05", ""], [], [""], [26, 0.143, 7, 0, 0, 0, 0, 0, 0, 0], 0, 1, 1, [], [], {}, 1]
        out = self.run_("storecell", one={"rows": [r], "member": ["Main street"]}, press="Follow its cluster again", answers={"lines": {"state": "ok", "change": "C1", "title": "t", "put": [], "dropped": [], "clash": []}})
        (x,) = sent(out, "lines")["put"]
        self.assertEqual(x, {"item": "runner", "cluster": "", "store": "Oak Street", "does": "Follow its cluster", "similar_item": "", "seen": [[0, "", "2027-01-05", ""], []]})
        self.assertNotIn("Follow its cluster again", self.run_("storecell", one={"rows": [r[:15] + [0]], "member": ["Main street"]}, answers={})["buttons"])

    def test_the_new_sizes_of_one_color(self):
        g = {**GRID, "rows": [row("kids", [None, NONE, {"colors": ["Slate"], "fresher": {"Slate": ["13"]}}], [1, SELLS])]}
        out = self.run_("cell", grid=g, press="Start the new sizes of Slate", answers={"lines": {"state": "ok", "change": "C1", "title": "t", "put": [], "dropped": [], "clash": []}})
        (x,) = sent(out, "lines")["put"]
        self.assertEqual((x["color"], x["similar_item"], x["does"], x["from_date"], x["cluster"]), ("Slate", "kids", "Add", "2027-02-12", "Main street"))
        self.assertIn("New size with no level: Slate 13", self.run_("cells", grid=g)["cells"][0][0])
        self.assertEqual(self.run_("cells", grid=g, lines=[{**line("kids"), "color": "Moss"}])["cells"][0][0][0], "Adding Moss, not sent yet")


if __name__ == "__main__":
    unittest.main()
