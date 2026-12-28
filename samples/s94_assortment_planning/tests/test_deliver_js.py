"""What the page *Send to stores* shows and sends, run under node through ``deliver_harness.js``: the goods picked, the calls until it is worked
out, a figure typed over, a store left out, cases, and what became of it."""

import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NODE = shutil.which("node")
OPEN = {"state": "ok", "t": "t", "lang": "en", "theme": None, "elsewhere": "", "today": "2027-02-12", "groups": [["All", 0], ["Shoes", 1]], "warehouses": [["Depot", 0], ["Oak Street", 1]], "open": [["A1", "Spring", "Draft", 0, ""], ["A0", "Winter", "Sent to the warehouse", 1, "2 transfers"]]}
RECEIPTS = {"state": "ok", "receipts": [["PR-1", "2027-02-12", 2, 58, 0], ["PR-0", "2027-02-01", 1, 5, 1]]}
GOODS = {"state": "ok", "most": 500, "goods": [["TR2", "Slate", "Trail Runner 2", ["T9", "T10"], 58, 58, 8], ["SOCK", "", "Sock", ["SOCK"], 30, 30, 0], ["CAP", "", "Cap", ["CAP"], 9, 0, 3]]}


def item(name, size="", **more):
    return {"name": name, "item": f"T{size}", "item_name": f"Trail Runner 2 Slate {size}", "style": "TR2", "style_name": "Trail Runner 2", "color": "Slate", "size": size, "item_group": "Shoes", "may": 42, "available": 42, "send_percent": 100, "send_now": 42, "send_typed": 0, "least": 0, "most": 0, "in_cases": 0, "case_size": 0, "goes_out": 42, "stays": "", "wrong": "", **more}


def store(name, week, has, coming, gets, ticked=1, typed=0, most=0, note=""):
    return [name, ticked, week, has, coming, most, gets, typed, has + coming + gets, note]


DOC = {"name": "A1", "allocation_title": "Spring", "warehouse": "Depot", "receipt": "PR-1", "share_by": "This category's weekly sales", "state": "Draft", "draft": 1, "worked": 1, "sent": 0, "drafted": 0, "read_on": "2027-02-12", "how_far": "", "needs_look": "", "shared_again": "", "transfers": []}
SHOW = {"state": "ok", "doc": DOC, "items": [item("I9", "9", may=16, send_now=16, goes_out=16), item("I10", "10")], "open": OPEN["open"]}
STORES = {"state": "ok", "stores": {"I9": [store("Airport", 0.9, 1, 0, 4), store("Pier 9", 3.7, 0, 0, 12)], "I10": [store("Airport", 0.9, 4, 0, 0), store("Pier 9", 3.7, 0, 2, 42, typed=1, most=50)]}}
SET = {"state": "ok", "said": "", "items": [item("I10", "10", goes_out=40, stays="2 held back.")], "stores": {"I10": [store("Airport", 0.9, 4, 0, 3, typed=1), store("Pier 9", 3.7, 0, 2, 37)]}}
ANSWERS = {"open": OPEN, "out_receipts": RECEIPTS, "out_goods": GOODS, "out_new": {"state": "ok", "name": "A1"}, "out_show": SHOW, "out_stores": STORES, "out_set": SET,
           "out_work": [{"state": "ok", "since": "S1", "stores": [1, 2], "items": [0, 2], "done": 0}, {"state": "ok", "since": "S1", "stores": [2, 2], "items": [2, 2], "done": 1}]}
OPENED = ["choose", "which", "A1"]


@unittest.skipUnless(NODE, "node is not here")
class DeliverTest(unittest.TestCase):
    maxDiff = None

    def run_(self, *do, rest=40, **more):
        p = subprocess.run([NODE, os.path.join(HERE, "deliver_harness.js")], input=json.dumps({"answers": {**ANSWERS, **more}, "do": do, "rest": rest}), capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr[-1500:])
        return json.loads(p.stdout)

    def sent(self, out, verb):
        return [{k: v for k, v in b.items() if k != "t"} for w, b in out["sent"] if w == verb]

    def test_a_receipts_goods_come_ticked_but_those_nobody_can_get(self):
        out = self.run_(["choose", "receipt", "PR-1"])
        self.assertEqual([r[0] for r in out["goods"]], [True, False, False])
        self.assertIn("In no store's range", out["goods"][1][1])
        self.assertIn("None can be sent", out["goods"][2][1])
        self.assertEqual((out["count"], out["make"]), ("1 item ticked, 58 units", True))

    WHO = {"state": "ok", "rows": [["Pier 9", 54, 0, 2, ""], ["Airport", 4, 5, 0, ""], ["Old Town", 0, 9, 0, "You left it out"]], "said": ["Old Town gets nothing: you left it out."]}

    def test_what_each_store_gets_of_it_all_is_said_before_it_is_sent(self):
        """The walk of 26 December 2026: nine transfers, not thirteen; four stores got nothing, and nobody said so."""
        out = self.run_(OPENED, rest=450, out_who=self.WHO)
        self.assertEqual(self.sent(out, "out_who"), [{"name": "A1"}])
        self.assertEqual(out["who"], [["2 stores get 58 units.", "Old Town gets nothing: you left it out."], [["Pier 9", "54", "0", "2", ""], ["Airport", "4", "5", "0", ""], ["Old Town", "0", "9", "0", "You left it out"]]])
        self.assertEqual(len(self.sent(self.run_(OPENED, ["type", "Airport gets, size 10", "3"], rest=450, out_who=self.WHO), "out_who")), 2)      # and again after what she typed
        self.assertIsNone(self.run_(OPENED, rest=450, out_show={**SHOW, "doc": {**DOC, "worked": 0}}, out_who=self.WHO)["who"])

    def test_the_day_the_rest_goes_out_is_typed_once_and_stands_on_the_delivery(self):
        held = {**SHOW, "items": [item("I9", "9", may=16, send_now=10, goes_out=10), item("I10", "10", goes_out=22)]}
        out = self.run_(OPENED, ["choose", "rest", "2027-02-20"], out_show=held, out_set={"state": "ok", "items": [], "stores": {}, "said": ""})
        self.assertEqual((out["rest"], self.sent(out, "out_set")), (["The 26 that stay go out on", "2027-02-20"], [{"name": "A1", "items": [], "rest_on": "2027-02-20"}]))
        self.assertIn("What stays at the warehouse goes out on 20 Feb 2027.", out["told"])
        self.assertIn("Early on that day planners and readers get a mail", out["restSays"])
        now = self.run_(OPENED, ["choose", "rest", "2027-02-12"], out_show=held, out_set={"state": "ok", "items": [], "stores": {}, "said": ""})["restSays"]      # today: the site mailed this morning, before she picked it
        self.assertIn("No mail goes for a day picked on the day itself", now)
        self.assertNotIn("on that day", now)
        self.assertIn("It is due now.", self.run_(OPENED, out_show={**held, "doc": {**DOC, "rest_on": "2027-02-10"}})["restSays"])
        self.assertIsNone(self.run_(OPENED)["rest"])         # all of it goes: there is no rest
        self.assertNotIn("goes out on", self.run_(OPENED, out_show={**SHOW, "doc": {**DOC, "rest_on": "2027-02-20"}})["told"])      # she held some back, and then sent it all
        sent = self.run_(OPENED, out_show={**held, "doc": {**DOC, "draft": 0, "sent": 1, "rest_on": "2027-02-20"}})
        self.assertEqual(sent["rest"], ["What stays goes out on", "2027-02-20"])      # hers to move after it was sent
        self.assertEqual(self.run_(out_receipts={**RECEIPTS, "due": ["Northgate: 214 held back were to go out on 12 Feb 2027."]})["due"], "Northgate: 214 held back were to go out on 12 Feb 2027.")

    def test_a_store_left_out_of_it_all_says_so_in_its_row(self):
        """The walk of 26 December 2026: the same link, still there: she scrolled to the top to see whether it had worked."""
        off = {**STORES, "stores": {k: [[*r[:1], 0, *r[2:]] if r[0] == "Airport" else r for r in v] for k, v in STORES["stores"].items()}}
        out = self.run_(OPENED, ["press", "Send Airport nothing of this delivery"], out_show={**SHOW, "items": [*SHOW["items"], item("S1", item="SOCK", item_name="Sock", style="SOCK", color="")]}, out_stores=off, out_set={**SET, "items": [], "stores": {}})
        self.assertIn("It gets nothing of this delivery", str(out["stores"]))

    def test_what_is_not_carried_out_yet_stands_on_the_page(self):
        """She opened it for *is anything still to go out?*, and it looked empty."""
        rows = [["A1", "Spring", "Draft", 0, ""], ["A0", "Boots", "Sent to the warehouse", 1, "9 transfers: 3 drafts, 6 submitted or received"], ["A8", "Truck", "Sent to the warehouse", 1, "9 transfers: 9 submitted or received. Carried out; the rest on 15 Jan 2027"], ["A9", "Old", "Sent to the warehouse", 1, "2 transfers: 2 submitted or received. Carried out"]]
        self.assertEqual(self.run_(open={**OPEN, "open": rows})["still"], ["Not carried out yet", "Spring: not sent yet", "Boots: 9 transfers: 3 drafts, 6 submitted or received", "Truck: 9 transfers: 9 submitted or received. Carried out; the rest on 15 Jan 2027"])

    def test_a_year_half_typed_is_no_day(self):
        held = {**SHOW, "items": [item("I10", "10", goes_out=22)]}
        out = self.run_(OPENED, ["choose", "rest", "0002-02-20"], out_show=held)
        self.assertEqual((self.sent(out, "out_set"), out["note"]), ([], ""))      # she is still typing it
        out = self.run_(OPENED, ["choose", "rest", "2026-02-20"], out_show=held)      # last year's: the slip of every January, and nobody would ever have been told
        self.assertEqual((self.sent(out, "out_set"), out["note"], out["rest"][1]), ([], "20 Feb 2026 has gone by. Pick the day the rest is to go out.", ""))

    def test_the_table_is_copied_once_it_is_worked_out(self):
        """The walk of 26 December 2026: 88 pairs on the sheet and 42 on the screen, twice: the table was of the split before."""
        after = {**self.WHO, "rows": [["Pier 9", 38, 0, 2, ""], ["Airport", 4, 5, 0, ""]], "said": []}
        out = self.run_(OPENED, ["typecopy", "Airport gets, size 10", "3"], rest=450, out_who=[self.WHO, after])
        self.assertEqual((out.get("clip"), out["toast"]), (None, "Still being worked out. Press Copy again in a moment."))
        out = self.run_(OPENED, ["typecopy", "Airport gets, size 10", "3"], ["click", "who-copy"], rest=450, out_who=[self.WHO, after])
        self.assertEqual([r.split("\t") for r in out["clip"].split("\n")], [["Spring", "Gets in all", "Has of these", "Coming", "Why nothing"], ["Pier 9", "38", "0", "2", ""], ["Airport", "4", "5", "0", ""], ["All stores", "42", "5", "2"], ["Stays at the warehouse", "2"]])
        self.assertEqual(out["copies"], 1)

    def test_the_warehouses_list_is_copied_a_line_for_each_size(self):
        picks = {"state": "ok", "list": [["Airport", "TR2", "Slate", "9", "TR2-S-9", 1], ["Airport", "TR2", "Slate", "10", "TR2-S-10", 3], ["Pier 9", "TR2", "Slate", "10", "TR2-S-10", 38]]}
        out = self.run_(OPENED, ["click", "who-list"], rest=450, out_who=self.WHO, out_picks=picks)
        rows = [r.split("\t") for r in out["clip"].split("\n")]
        self.assertEqual(rows[:3] + [rows[4]], [["Store", "Item", "Color", "Size", "Code", "Units"], ["Airport", "TR2", "Slate", "9", "TR2-S-9", "1"], ["Airport", "TR2", "Slate", "10", "TR2-S-10", "3"], ["All stores", "", "", "", "", "42"]])

    def test_what_the_warehouse_has_none_of_is_said(self):
        out = self.run_(["click", "from-here"], ["choose", "group", "Shoes"], out_goods={**GOODS, "goods": [[*GOODS["goods"][0], "11, 12"]], "none": [["Isla Wedge", 9], ["Sock", 1]]})
        self.assertEqual(out["none"], "Nothing to send of Isla Wedge (in the range of 9 stores), Sock (in the range of 1 store): none is in stock here, or all of it is asked for.")
        self.assertIn("None to send of 11, 12", out["goods"][0][1])

    def test_the_receipts_say_whose_they_are_and_when_the_rest_is_due(self):
        out = self.run_(out_receipts={"state": "ok", "receipts": [["PR-1", "2027-02-12", 2, 58, 1, "Northgate Shoe Works", "20 Feb 2027"]]})
        self.assertIn("12 Feb 2027, Northgate Shoe Works, PR-1: 2 lines, 58 units, some sent out already, the rest on 20 Feb 2027", str(out["receipts"]))

    def test_what_is_there_comes_with_nothing_ticked(self):
        out = self.run_(["click", "from-here"], ["choose", "group", "Shoes"])
        self.assertEqual(([r[0] for r in out["goods"]], out["make"]), ([False, False, False], False))
        self.assertEqual(self.sent(out, "out_goods"), [{"warehouse": "", "receipt": "", "group": "Shoes"}])

    def test_one_press_makes_it_and_works_it_out_to_the_end(self):
        out = self.run_(["choose", "receipt", "PR-1"], ["click", "make"])
        self.assertEqual(self.sent(out, "out_new")[0]["items"], ["T9", "T10"])
        self.assertEqual([(b["name"], b["since"]) for b in self.sent(out, "out_work")], [("A1", ""), ("A1", "S1")])
        self.assertEqual((out["title"], out["fresh"], out["send"]), ("Trail Runner 2, Slate: its stores", False, True))

    def test_a_styles_sizes_stand_side_by_side(self):
        out = self.run_(OPENED)
        self.assertEqual(out["heads"], ["Send", "Store", "Sells a week", "9", "10", "In all", "What to know"])
        self.assertEqual([r[:6] for r in out["stores"]], [[True, "Airport", "0.9", "4", "0", "4"], [True, "Pier 9", "3.7", "12", "42", "54"]])
        self.assertEqual(out["items"][0][1:6], ["58", "100", "", "", "58"])
        self.assertIn("Shared by what each store sells of Shoes,", out["foot"])
        self.assertIn("take Cancel under Actions", out["told"])
        self.assertEqual(out["which"][1:], [["Not sent yet", ["Spring"]], ["Sent to the warehouse", ["Winter (2 transfers)"]]])

    def test_what_a_style_holds_back_is_said_once_and_what_must_be_put_right_by_its_size(self):
        out = self.run_(OPENED, out_show={**SHOW, "items": [item("I9", "9", may=20, goes_out=12, stays="8 held back."), item("I10", "10", goes_out=30, stays="No store has sold any yet: shared evenly. 12 held back.")]})
        self.assertEqual(out["items"][0][6], "20 of 62 stay at the warehouse.10: No store has sold any yet: shared evenly.")
        out = self.run_(OPENED, out_show={**SHOW, "items": [item("I9", "9"), item("I10", "10", wrong="Lower the least.")]})
        self.assertEqual(out["items"][0][6], "10: Lower the least.")

    def test_one_size_shows_what_each_store_has_and_ends_with(self):
        out = self.run_(OPENED, ["choose", "size", "I10"])
        self.assertEqual(out["heads"], ["Send", "Store", "Sells a week", "Has", "Coming", "Gets", "Ends with", "What to know"])
        self.assertEqual(out["stores"][1], [True, "Pier 9", "3.7", "0", "2", "42", "44", "Its maximum is 50"])

    def test_a_figure_typed_over_and_the_box_emptied(self):
        out = self.run_(OPENED, ["type", "Airport gets, size 10", "3"], ["type", "Airport gets, size 10", ""])
        self.assertEqual(self.sent(out, "out_set"), [{"name": "A1", "items": ["I10"], "set": {}, "store": "Airport", "gets": 3}, {"name": "A1", "items": ["I10"], "set": {}, "store": "Airport", "gets": None}])
        self.assertEqual(out["stores"][0][3:5], ["4", "3"])

    def test_a_store_left_out_is_left_out_of_every_size(self):
        out = self.run_(OPENED, ["tick", "Send to Airport", False])
        self.assertEqual(self.sent(out, "out_set"), [{"name": "A1", "items": ["I9", "I10"], "set": {}, "store": "Airport", "ticked": 0}])

    def test_a_rows_least_is_each_sizes(self):
        out = self.run_(OPENED, ["type", "Least a store of Trail Runner 2, Slate", "2"], ["type", "Send now of Trail Runner 2, Slate, percent", "60"])
        self.assertEqual([(b["items"], b["set"]) for b in self.sent(out, "out_set")], [(["I9", "I10"], {"least": 2}), (["I9", "I10"], {"send_percent": 60})])

    def test_figures_typed_fast_are_sent_one_after_the_other(self):
        out = self.run_(OPENED, ["quick", [["Airport gets, size 9", "5"], ["Pier 9 gets, size 9", "6"], ["Airport gets, size 10", "7"]]], out_set={**SET, "wait": 15}, rest=90)
        self.assertEqual(([b["gets"] for b in self.sent(out, "out_set")], out["together"]), ([5, 6, 7], 1))

    def test_a_part_of_everything_and_nothing_for_one_store_are_said_once_for_the_whole_delivery(self):
        """The walk of 26 December 2026: a third of six shoes held back meant 67 typed six times, and a store shut for a refit was ticked again under the next shoe."""
        two = [*SHOW["items"], item("B1", "", item="BOOT", style="BOOT", style_name="", color="", item_name="Boot")]
        out = self.run_(OPENED, ["type", "Send now of everything, percent", "67"], out_show={**SHOW, "items": two})
        self.assertEqual([(b["items"], b["set"]) for b in self.sent(out, "out_set")], [([x["name"] for x in two], {"send_percent": 67})])
        shut = {k: [store("Airport", 62, 2, 0, 0, ticked=0), store("Pier 9", 48, 0, 0, 12)] for k in ("I9", "I10")}
        out = self.run_(OPENED, ["press", "Send Airport nothing of this delivery"], out_show={**SHOW, "items": two}, out_stores={"state": "ok", "stores": shut})
        self.assertEqual([(b["items"], b["store"], b["ticked"]) for b in self.sent(out, "out_set")], [([x["name"] for x in two], "Airport", 0)])

    def test_what_is_half_typed_survives_the_answer(self):
        out = self.run_(OPENED, ["half", ["Airport gets, size 10", "3"], ["Pier 9 gets, size 10", "1"]], out_set={**SET, "wait": 15}, rest=60)
        self.assertEqual((out["at"], len(self.sent(out, "out_set"))), (["Pier 9 gets, size 10", "1"], 1))

    def test_whole_cases_are_shown_and_typed_in_cases(self):
        corn = item("C", size="", item="CORN", style="CORN", style_name="", color="", item_name="Corn flakes", in_cases=1, case_size=12, may=1152, available=1152, send_now=1152, goes_out=1152, least=48)
        out = self.run_(OPENED, ["type", "Least a store of Corn flakes", "5"], ["type", "Quay Road gets", "9"], out_show={**SHOW, "items": [corn]}, out_stores={"state": "ok", "stores": {"C": [store("Quay Road", 380, 62, 0, 108)]}}, out_set={"state": "refused", "why": "x"})
        self.assertEqual([b["set"] or b["gets"] for b in self.sent(out, "out_set")][:2], [{"least": 60}])      # refused: what is saved is shown again, and 9 is what it says already
        self.assertEqual((out["items"][0][1:6], out["stores"][0][3:7]), (["96", "100", "4", "", "96"], ["5.2", "0", "9", "14.2"]))
        self.assertIn("x The page shows what is saved", out["note"])

    def test_sent_it_is_read_only_and_says_what_became_of_each(self):
        doc = {**DOC, "draft": 0, "sent": 1, "drafted": 1, "state": "Sent to the warehouse", "how_far": "1 transfer: 1 draft.", "shared_again": "Size 10: 38 here now, not 42.", "transfers": [["Pier 9", "STE-1", 42, 0, "Drafted"]]}
        out = self.run_(OPENED, out_show={**SHOW, "doc": doc})
        self.assertTrue(out["off"] and not out["send"])
        for words in ("1 transfer: 1 draft.", "38 here now, not 42", "Pier 9|STE-1|42||Drafted", "take Cancel under Actions"):
            self.assertIn(words, out["told"])

    def test_the_press_says_what_was_drafted_or_what_to_put_right(self):
        out = self.run_(OPENED, ["click", "send"], out_send={"state": "ok", "sent": 1, "said": "7 transfers: 7 drafts.", "look": []})
        self.assertEqual(out["said"], ["Sent to the warehouse", "7 transfers: 7 drafts.Nothing leaves the warehouse until somebody there submits its transfers."])
        out = self.run_(OPENED, ["click", "send"], out_send={"state": "ok", "sent": 0, "said": "Put 1 item right first.", "look": ["Size 10: lower the least"]})
        self.assertEqual(out["said"], ["Not sent yet", "Put 1 item right first.Size 10: lower the least"])

    def test_a_figure_that_was_not_saved_is_never_sent(self):
        out = self.run_(OPENED, ["choose", "size", "I10"], ["typesend", "Airport gets, size 10", "3"], out_set={"state": "slow", "why": "It did not answer."}, rest=80)
        self.assertEqual(self.sent(out, "out_send"), [])
        self.assertIn("It did not answer.", out["note"])
        self.assertEqual(([r[5] for r in out["stores"]], out["send"]), (["0", "42"], True))      # what is saved, and the button

    def test_nor_one_that_was_held_to_a_stores_maximum_before_she_has_seen_it(self):
        out = self.run_(OPENED, ["typesend", "Pier 9 gets, size 10", "60"], out_set={**SET, "said": "Pier 9 keeps a maximum of 50, so it gets 48."}, rest=80)
        self.assertEqual(self.sent(out, "out_send"), [])
        self.assertIn("it gets 48. Nothing was sent: look, then press again.", out["note"])
        out = self.run_(OPENED, ["typesend", "Pier 9 gets, size 10", "60"], ["click", "send"], out_set={**SET, "said": "x."}, out_send={"state": "ok", "sent": 1, "said": "ok", "look": []}, rest=80)
        self.assertEqual(len(self.sent(out, "out_send")), 1)

    def test_a_save_and_the_reload_after_it_that_fail_leave_no_figure_that_is_not_saved(self):
        out = self.run_(OPENED, ["type", "Airport gets, size 10", "3"], out_set={"state": "slow", "why": "x"}, out_show=[SHOW, {"state": "slow", "why": "y"}])
        self.assertEqual((out["stores"][0][4], out["send"]), ("0", True))

    def test_a_press_that_is_not_answered_can_be_made_again(self):
        out = self.run_(OPENED, ["click", "send"], out_send={"state": "slow", "why": "It did not answer."}, out_show=[SHOW, {"state": "slow", "why": "It did not answer."}])
        self.assertTrue(out["send"])

    def test_a_step_of_the_retailers_own_is_not_called_sent(self):
        out = self.run_(OPENED, ["click", "send"], out_send={"state": "ok", "sent": 0, "waits": 1, "said": "It stands at Head office checked.", "look": []})
        self.assertEqual(out["said"], ["It waits for the next step", "It stands at Head office checked."])

    def test_whole_cases_when_the_goods_are_not(self):
        corn = item("C", size="", item="CORN", style="CORN", style_name="", color="", item_name="Corn flakes", in_cases=1, case_size=12, may=100, available=100, send_now=100, goes_out=96, least=5)
        out = self.run_(OPENED, out_show={**SHOW, "items": [corn]}, out_stores={"state": "ok", "stores": {"C": [store("Quay Road", 380, 62, 0, 96)]}})
        self.assertEqual((out["one"], out["items"][0][3]), (["8", True], "1"))

    def test_a_store_ticked_for_some_sizes_reads_so(self):
        some = {**STORES, "stores": {**STORES["stores"], "I9": [store("Airport", 0.9, 1, 0, 0, ticked=0), store("Pier 9", 3.7, 0, 0, 12)]}}
        self.assertEqual(self.run_(OPENED, out_stores=some)["half"], [True, False])

    def test_nothing_is_typed_while_it_is_split_again(self):
        out = self.run_(OPENED, ["click", "again"], out_work=[{"state": "ok", "since": "S", "stores": [2, 2], "items": [2, 2], "done": 1, "wait": 250}])
        self.assertTrue(out["off"])

    def test_an_old_split_says_so(self):
        out = self.run_(OPENED, out_show={**SHOW, "doc": {**DOC, "read_on": "2027-02-10"}})
        self.assertIn("Sales and stock read on 10 Feb 2027. Press Work it out again to count what the stores sold and asked for since", out["items_foot"])

    def test_its_name_is_saved_when_the_box_is_left(self):
        out = self.run_(OPENED, ["choose", "title", "Spring drop"], out_set={"state": "ok", "items": [], "stores": {}, "said": ""})
        self.assertEqual((self.sent(out, "out_set"), out["which"][1]), ([{"name": "A1", "items": [], "title": "Spring drop"}], ["Not sent yet", ["Spring drop"]]))

    def test_a_store_limited_person_sees_why_and_nothing_else(self):
        out = self.run_(open={**OPEN, "elsewhere": "Goods are sent out for the whole chain."})
        self.assertEqual((out["note"], [v for v, _b in out["sent"]]), ("Goods are sent out for the whole chain.", ["open"]))

    def test_enter_goes_to_the_next_stores_box(self):
        self.assertEqual(self.run_(OPENED, ["enter", "Airport gets, size 10"])["at"][0], "Pier 9 gets, size 10")


if __name__ == "__main__":
    unittest.main()
