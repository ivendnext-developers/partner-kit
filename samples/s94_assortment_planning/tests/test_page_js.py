"""What the page *Range plan* works out by itself, run under node through ``page_harness.js``: what needs a look, the words of a
cell, a press saved, a cell somebody changed meanwhile, the first plan, many rows at once and a spreadsheet's rows."""

import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NODE = shutil.which("node")
#        sold, stores that sold it, a week, in stock, on order, stores that order it, ran out, sold or ordered and not in range
SELLS = [1584, 22, 2.9, 840, 12, 22, 3, 0]
NONE = 0


def row(code, *cells, new=0, like="", brand="Velo", lead=0):
    return [code, code.title(), brand, "", new, 0, like, lead, [list(c) for c in cells]]


GRID = {"clusters": [["Main street", 22, 1], ["Small", 10, 1]], "rows": [
    row("runner", [1, SELLS], [1, [21, 3, 0.3, 62, 0, 10, 0, 0], {"parts": {"Dockside": 9, "Ferry Gate": 7, "Hill Stop": 5}}]),
    row("runner 2", [None, NONE], [None, NONE], new=1),
    row("road", [1, SELLS], [None, [38, 2, 0.7, 5, 0, 1, 0, 2]]),
    row("tempo", [[1, "", "2027-02-24", "2027-03-31"], [286, 18, 0.6, 118, 12, 22, 0, 0]], [None, NONE]),
    row("aero", [[1, "2027-03-01", "", ""], NONE], [None, NONE], new=1, like="runner"),
    row("kids", [None, NONE, {"w": [["sam@ace.example", 1, "2027-03-15", "", "", 1, "Kids"]]}], [1, SELLS[:6] + [0, 0], {"fresh": ["Black 13"]}])]}


def line(item, does="Add", cluster="Main street", name="L1", **more):
    return {"name": name, "item": item, "item_name": item.title(), "cluster": cluster, "store": "", "does": does, "from_date": "2027-03-01" if does == "Add" else "", "stop_on": "" if does == "Add" else "2027-02-20", "last_day": "", "similar_item": "", "moved": 0, **more}


@unittest.skipUnless(NODE, "node is not here")
class PageTest(unittest.TestCase):
    maxDiff = None

    def run_(self, case, **opts):
        p = subprocess.run([NODE, os.path.join(HERE, "page_harness.js")], input=json.dumps({"case": case, **opts}), capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr[-1500:])
        return json.loads(p.stdout)

    def test_what_needs_a_look(self):
        out = self.run_("tally", grid=GRID, lines=[line("runner 2")])
        got = {k: (v["items"], v["stores"]) for k, v in out["tally"].items()}
        self.assertEqual(got, {"nolevel": (1, 22),                   # runner 2 is being added to 22 stores, with nothing to start from; aero has a similar item
                               "outside": (1, 2),                    # road at 2 of the Small stores
                               "nosale": (1, 7),                     # runner: 3 of Small's 10 sold it
                               "ranout": (2, 6), "leaving": (1, 22), "newsize": (1, 10)})
        self.assertEqual((out["tally"]["leaving"]["stock"], out["tally"]["leaving"]["coming"]), (118, 12))
        self.assertEqual({k: out["rows"][k] for k in ("new", "ending", "changed", "nosale", "newsize")}, {"new": ["runner 2", "aero"], "ending": ["tempo"], "changed": ["runner 2", "kids"], "nosale": ["runner"], "newsize": ["kids"]})

    def test_a_similar_item_answers_the_missing_level(self):
        self.assertEqual(self.run_("tally", grid=GRID, lines=[line("runner 2", similar_item="runner")])["tally"]["nolevel"]["items"], 0)

    def test_a_similar_item_in_somebody_elses_change_counts_too(self):
        rows = [row("runner 2", [None, NONE, {"w": [["sam@ace.example", 1, "2027-03-01", "", "", 1, "Spring", like]]}], [None, NONE], new=1) for like in ("runner", "")]
        self.assertEqual([self.run_("tally", grid={**GRID, "rows": [r]})["tally"]["nolevel"]["items"] for r in rows], [0, 1])

    def test_the_words_of_a_cell(self):
        c = self.run_("cells", grid=GRID, lines=[line("road", "Take out")])["cells"]
        self.assertEqual(c[0], [["In range", "1,584 sold in 22 of 22 stores", "2.9 a week a store", "840 in stock", "3 stores ran out"], ["In range", "21 sold in 3 of 10 stores", "0.3 a week in those 3", "62 in stock"]])
        self.assertEqual(c[2], [["Taking out: ordering stops 20 Feb 2027, not sent yet", "1,584 sold in 22 of 22 stores", "2.9 a week a store", "840 in stock", "3 stores ran out"], ["Not in range", "38 sold in 2 of 10 stores", "0.7 a week in those 2", "5 in stock", "Ordered in 1 store"]])
        self.assertEqual(c[3][0][0], "Ordering stops 24 Feb 2027, in range until 31 Mar 2027")
        self.assertEqual(c[4][0], ["New from 1 Mar 2027", "No sales of its own. Runner here:", "1,584 sold, 2.9 a week a store"])
        self.assertEqual((c[5][0][0], c[5][1][-1]), ("Joins 15 Mar 2027, waiting for approval", "New size with no level: Black 13"))

    def test_the_box_names_what_can_be_done_and_chooses_nothing(self):
        out = self.run_("cell", grid=GRID)
        self.assertEqual((out["now"], out["fields"], out["buttons"]), ("In range.", ["stop", "last"], ["Close", "Take out of Main street"]))
        out = self.run_("cell", grid=GRID, row=1)
        self.assertEqual((out["now"], out["fields"], out["buttons"]), ("Not in range.", ["from", "like"], ["Close", "Add to Main street"]))
        out = self.run_("cell", grid=GRID, row=2, at=1)      # one store orders it, though it is not in the range
        self.assertEqual((out["now"], out["buttons"]), ("Not in range. 1 store orders it all the same.", ["Close", "Stop ordering it in this store", "Add to Small"]))
        out = self.run_("cell", grid=GRID, row=5)            # it waits for its approver
        self.assertEqual((out["buttons"], "waits for its approver" in out["stores"]), (["Close"], True))
        self.assertEqual(self.run_("cell", grid=GRID, state={"plans": False})["buttons"], ["Close"])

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
        out = self.run_("cell", grid=GRID, press="Take out of Main street", answers={"lines": "lost"})
        self.assertIn("The app did not answer", out["note"])
        self.assertEqual((out["mine"], out["toasts"]), ([], []))

    def test_the_first_plan_takes_what_half_the_stores_sold(self):
        grid = {"clusters": [["Main street", 22, 0], ["Small", 10, 0]], "rows": [row("half", [None, [11, 11, 1, 0, 0, 0, 0, 11]], [None, NONE]), row("less", [None, [10, 10, 1, 0, 0, 0, 0, 10]], [None, [5, 5, 1, 0, 0, 0, 0, 5]])]}
        out = self.run_("first", grid=grid, answers={"start": {"state": "ok", "change": "C9", "made": 2}, "send": {"state": "ok", "sent": 1, "level": "success", "said": "Worked out and sent for approval."}})
        self.assertIn("2 items were sold or ordered in these stores between 3 Aug 2026 and 31 Jan 2027", out["first"][1])
        self.assertEqual(sorted(out["suggested"]), [["half", "Main street"], ["less", "Small"]])
        self.assertEqual([s[0] for s in out["sent"]][:2], ["start", "send"])
        self.assertEqual((out["sent"][1][1]["change"], out["said"][0]), ("C9", "Sent for approval"))

    def test_many_rows_leave_out_what_is_so_already_or_waits(self):
        out = self.run_("many", grid=GRID, does="Add", sel=["runner", "road", "kids", "tempo"], at=[0, 1])
        # Main street: runner and road are in, kids waits, tempo is leaving and is kept; Small: runner and kids are in, road and tempo join
        self.assertEqual([(x["item"], x["cluster"]) for x in out["lines"]], [("road", "Small"), ("tempo", "Main street"), ("tempo", "Small")])
        self.assertIn("4 items, 2 clusters: 32 stores. 5 are so already or wait for approval, and are left as they are.", out["count"])
        out = self.run_("many", grid=GRID, does="Take out", sel=["road", "tempo"], at=[1])
        self.assertEqual([(x["item"], x["cluster"]) for x in out["lines"]], [("road", "Small")])      # one store orders road there

    def test_a_spreadsheets_rows(self):
        p = self.run_("parse", text="Item\tMain street\tSmall\tSimilar item\tDate\r\nrunner 2\tYes\tNo\trunner\t2027-03-01\r\n\r\nroad\tNo\t\t\t\r\n")["parsed"]
        self.assertEqual(p, {"heads": ["Main street", "Small"], "rows": [["runner 2", ["Yes", "No"], "runner", "2027-03-01"], ["road", ["No", ""], "", ""]]})
        p = self.run_("parse", text='Item;"Main street"\nroad;Yes')["parsed"]
        self.assertEqual(p, {"heads": ["Main street"], "rows": [["road", ["Yes"], "", ""]]})
        out = self.run_("paste", grid=GRID, text="Item\tMain street\tDockside\nroad\tNo\tYes", answers={"paste": {"state": "ok", "change": "C1", "title": "t", "put": [line("road", "Take out")], "same": 0, "wrong": ["There is no cluster or store called Dockside: its column was left out"]}})
        self.assertEqual(out["said"][0], "1 line added to this change")
        self.assertIn("1 thing needs a look, and was left out:There is no cluster or store called Dockside", out["said"][1])

    def test_one_store_in_words(self):
        # sold, a day, in stock, on order, sizes ordered, ran out, levels, quantities
        rows = [["runner", "Runner", "", 1, 8, 1, [], ["Main street"], [118, 0.648, 39, 6, 8, 0, 1, 3, 3, 8], 0], ["oat", "Oat", "", 0, 1, 1, [], ["Main street"], [0, 0, 14, 0, 1, 0, 21, 21, 84, 84], 0],
                ["kids", "Kids", "", 1, 6, None, [], [], [41, 0.225, 6, 0, 3, 0, 1, 1, 2, 2], 0], ["aero", "Aero", "", 1, 8, [1, "2027-03-01", "", ""], [], ["Main street"], 0, 0],
                ["tempo", "Tempo", "", 1, 8, [1, "", "2027-02-24", "2027-03-31"], [], ["Main street"], [19, 0.1, 7, 2, 8, 0, 1, 1, 2, 2], 0]]
        out = self.run_("store", one={"rows": rows, "member": ["Main street"]})
        self.assertEqual(out["levels"], ["All 8 sizes: levels of 1 to 3, orders of 3 to 8", "Level 21, order 84", "3 of 6 sizes: levels of 1, orders of 2", "None", "All 8 sizes: levels of 1, orders of 2"])
        self.assertEqual(out["know"], [["", ""], ["look", "In its range, and sold none in these days."], ["look", "Sold and ordered here, though it is not in this store's range."],
                                       ["join", "Joins on 1 Mar 2027. Its reorder levels start on 20 Feb 2027."], ["leave", "Ordering stops 24 Feb 2027, in range until 31 Mar 2027. 7 in stock and 2 on order."]])
        self.assertIn("4Items in its range178Sold in these days", out["cards"])


if __name__ == "__main__":
    unittest.main()
