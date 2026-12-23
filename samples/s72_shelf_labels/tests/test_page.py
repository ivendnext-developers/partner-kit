"""S72's page, run under node through ``tests/page_harness.js`` (a small stand-in for the browser): one tap a right label, the
next scan never lands in a price, a label nobody answered is not lost, a check is on the device before it is sent and off it
only once it is kept, what Done says, and what happens with no signal. Skipped where node is not installed."""

import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NODE = shutil.which("node")
JUICE = {"item": "A", "item_name": "Apple juice", "scanned": "5000001", "lot": 0, "currency": "USD", "decimals": 2, "unit": "Nos",
         "units": [{"unit": "Nos", "price": 2.49}]}
WATER = {"item": "W", "item_name": "Water", "scanned": "6001", "lot": 0, "currency": "USD", "decimals": 2, "unit": "Six",
         "units": [{"unit": "Nos", "price": 1.5}, {"unit": "Six", "price": 9}, {"unit": "Case", "price": None}]}
ROUND = {"compared": 48, "right_labels": 45, "wrong_labels": 3, "charged_more": 2, "charged_less": 1, "no_label": 1, "tags": 1,
         "not_compared": 0, "right_pct": 93.8, "charged_more_pct": 4.2, "labels": 4, "note": ""}


def ok(item):
    return {"state": "ok", "item": item}


def page(steps, **opts):
    opts.setdefault("answers", {})
    opts["answers"].setdefault("save", "keep")
    opts["answers"].setdefault("find", ok(JUICE))
    opts["answers"].setdefault("done", {"state": "done", "round": ROUND})
    out = subprocess.run([NODE, os.path.join(HERE, "page_harness.js"), json.dumps(dict(opts, steps=steps))], capture_output=True,
                         text=True, timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class PageTest(unittest.TestCase):
    def test_a_right_label_is_one_scan_and_one_tap(self):
        out = page([["scan", "5000001"], ["tap", "right"]])
        first, last = out["seen"]
        self.assertEqual((first["item"]["name"], first["item"]["price"], first["focused"]), ("Apple juice", "2.49 USD · Nos", "scan"))
        (s,) = [x for x in out["sent"] if x["verb"] == "save"]
        self.assertEqual((s["answer"], s["item"], s["unit"], s["till"], s["price"], s["scanned"]), ("Right", "A", "Nos", 2.49, "", "5000001"))
        self.assertEqual(out["kept_first"], [True])                # on the device before the call went out
        self.assertEqual((last["item"], last["checks"], last["unsent"], last["count"], last["focused"]),
                         (None, ["Apple juice (Nos): right, 2.49"], 0, "1 label checked", "scan"))

    def test_a_wrong_label_takes_its_price_and_the_cursor_goes_there_only_then(self):
        out = page([["scan", "5000001"], ["tap", "wrong"], ["type", "1.99"], ["save"]])
        self.assertEqual([s["focused"] for s in out["seen"]], ["scan", "price", "price", "scan"])
        self.assertTrue(out["seen"][2]["item"]["hint"])             # lower than the till's: it may be a promotion's
        self.assertEqual(out["seen"][3]["checks"], ["Apple juice (Nos): label 1.99, till 2.49. The till charges 0.50 more."])
        out = page([["scan", "5000001"], ["tap", "wrong"], ["type", "2.99"], ["save"]])
        self.assertFalse(out["seen"][2]["item"]["hint"])
        self.assertIn("0.50 less", out["seen"][3]["checks"][0])

    def test_a_price_that_looks_mistyped_is_asked_once(self):
        out = page([["scan", "5000001"], ["tap", "wrong"], ["type", "249"], ["save"], ["save"]], pairs=[[1, 2.49, 2], [2, 2.49, 2], [0.5, 1.105, 3], [2, 0, 2]])
        self.assertEqual(out["seen"][3]["item"]["ask"], "Check the price: 249.00 is more than double the till's (2.49). Save anyway?")
        self.assertEqual((out["seen"][3]["item"]["save"], out["seen"][4]["item"]), ("Save anyway", None))
        self.assertEqual(out["warnings"], ["Check the price: 1.00 is less than half the till's (2.49). Save anyway?", "",
                                           "Check the price: 0.500 is less than half the till's (1.105). Save anyway?", ""])
        out = page([["scan", "5000001"], ["tap", "wrong"], ["type", "5000001234567"], ["save"]])       # a scan that landed there
        self.assertEqual((out["seen"][3]["note"], len([s for s in out["sent"] if s["verb"] == "save"])), ("Type the price on the label, for example 19.99.", 0))

    def test_another_unit_is_one_tap_away(self):
        out = page([["scan", "6001"], ["pick", "others"], ["tap", "right"]], answers={"find": ok(WATER)})
        self.assertEqual((out["seen"][0]["item"]["price"], out["seen"][0]["item"]["others"]), ("9.00 USD · Six", ["Nos", "Case"]))
        self.assertEqual(out["seen"][1]["item"]["price"], "1.50 USD · Nos")
        self.assertEqual([(s["unit"], s["till"]) for s in out["sent"] if s["verb"] == "save"], [("Nos", 1.5)])

    def test_a_label_with_no_sure_price_needs_no_tap_and_is_kept_as_not_compared(self):
        for price, words, till in ((None, "cannot give this app the till's price", "unknown"), (0, "Tell the pricing team", 0)):
            it = dict(JUICE, units=[{"unit": "Nos", "price": price}])
            out = page([["scan", "5000001"], ["scan", "5000001"]], answers={"find": [ok(it), ok(JUICE)]})
            self.assertIn(words, out["seen"][0]["item"]["why"])
            self.assertEqual((out["seen"][0]["item"]["right"], out["seen"][0]["item"]["wrong"]), (False, ""))
            self.assertEqual([(s["answer"], s["till"]) for s in out["sent"] if s["verb"] == "save"], [("Not compared", till)])

    def test_a_scan_without_an_answer_waits_and_done_asks_once(self):
        out = page([["scan", "5000001"], ["scan", "6001"], ["tap", "right"], ["tap", "done"], ["pick", "open"], ["tap", "right"], ["tap", "done"]],
                   answers={"find": [ok(JUICE), ok(WATER)]})
        s = out["seen"]
        self.assertEqual((s[1]["open"], s[2]["open"]), (["Apple juice (Nos)"], ["Apple juice (Nos)"]))
        self.assertEqual(s[3]["note"], "1 label not answered. Answer it, or tap Done again to leave it out.")
        self.assertEqual((s[4]["item"]["name"], s[4]["open"]), ("Apple juice", []))
        self.assertEqual(s[6]["result"][0], "93.8% right")
        out = page([["scan", "5000001"], ["tap", "right"], ["scan", "5000001"], ["tap", "done"], ["tap", "done"]])
        self.assertEqual((out["seen"][3]["result"], out["seen"][4]["result"][0]), ([], "93.8% right"))

    def test_an_answer_that_comes_after_the_next_scan_is_not_lost(self):
        out = page([["scan", "5000001"], ["scan", "6001"], ["wait", 80]], answers={"find": [[50, ok(JUICE)], ok(WATER)]})
        self.assertEqual((out["seen"][2]["item"]["name"], out["seen"][2]["open"]), ("Water", ["Apple juice (Nos)"]))

    def test_done_says_the_servers_figures_in_words(self):
        out = page([["scan", "5000001"], ["tap", "right"], ["tap", "done"]])
        self.assertEqual(out["seen"][2]["result"], [
            "93.8% right", "Of the labels you checked.", "Store 1. 48 labels compared, 45 right.",
            "The till charges more than the label on 2, less on 1.", "No label: 1.", "Promotion or markdown tags, not compared: 1.",
            "4 labels are on a list to print, in Item Label Printing."])
        self.assertEqual((out["seen"][2]["checks"], out["seen"][2]["count"]), ([], "0 labels checked"))     # a new round
        none = dict(ROUND, compared=0, right_labels=0, charged_more=0, charged_less=0, labels=0, no_label=0, note="No label list was made.")
        out = page([["scan", "5000001"], ["tap", "tag"], ["tap", "done"]], answers={"done": {"state": "done", "round": none}})
        self.assertEqual(out["seen"][2]["result"], ["Store 1. No label was compared, so there is no rate.",
                                                    "Promotion or markdown tags, not compared: 1.", "No label list was made."])
        self.assertEqual(page([["tap", "done"]])["seen"][0]["note"], "No label is checked in this round yet.")

    def test_a_slip_is_taken_back_and_the_server_told(self):
        out = page([["scan", "5000001"], ["tap", "right"], ["back", 0]])
        self.assertEqual((out["seen"][2]["checks"], out["seen"][2]["count"]), ([], "0 labels checked"))
        a, b = [s for s in out["sent"] if s["verb"] == "save"]
        self.assertEqual((a["key"], a["taken_back"], b["taken_back"]), (b["key"], 0, 1))
        self.assertEqual(out["seen"][2]["unsent"], 0)

    def test_a_label_checked_before_says_so(self):
        out = page([["scan", "5000001"], ["tap", "wrong"], ["type", "1.99"], ["save"], ["scan", "5000001"]])
        self.assertEqual(out["seen"][4]["item"]["why"], "Already checked: 1 wrong.")

    def test_with_no_signal_a_check_waits_on_the_device_and_done_says_what_to_do(self):
        out = page([["scan", "5000001"], ["tap", "wrong"], ["type", "1.99"], ["save"], ["tap", "done"], ["wait", 30]],
                   answers={"find": "lost", "save": "lost"})
        it = out["seen"][0]["item"]
        self.assertEqual((it["name"], it["right"], it["wrong"]), ("Code 5000001", False, "Type the price"))
        self.assertEqual((out["seen"][3]["checks"], out["seen"][3]["count"], out["seen"][3]["resend"]),
                         (["Not sent yet: 5000001: label 1.99, compared when it is sent"], "1 check is not sent yet.", True))
        self.assertNotIn("till", [s for s in out["sent"] if s["verb"] == "save"][0])        # the server compares it
        self.assertEqual(out["seen"][5]["note"], "No signal. Your checks are on this device. Tap Done when you have a signal.")
        self.assertEqual([s for s in out["sent"] if s["verb"] == "done"], [])

    def test_send_again_ends_the_round_whose_done_found_no_signal(self):
        out = page([["scan", "5000001"], ["tap", "right"], ["tap", "done"], ["wait", 30], ["tap", "resend"], ["wait", 30]],
                   answers={"save": ["lost", "lost", "keep"]})
        self.assertEqual((out["seen"][3]["result"], out["seen"][5]["result"][0], out["seen"][5]["unsent"]), ([], "93.8% right", 0))
        self.assertEqual([s["verb"] for s in out["sent"]], ["find", "save", "save", "save", "done"])

    def test_a_late_check_that_opened_its_round_again_ends_it_with_send_again(self):
        late = {"key": "old-check-1", "round": "old-round-1", "user": "ana@chain.example.com", "store": "Store 1", "item": "A", "answer": "Right",
                "till": 2.49, "at": "2026-12-15T06:00:00Z", "price": ""}
        theirs = dict(late, key="ben-check-1", user="ben@chain.example.com")
        saved = {"state": "saved", "again": 1, "check": {"answer": "Right"}}
        out = page([["tap", "resend"], ["wait", 30]], answers={"save": saved}, kept={"slp:unsent": json.dumps({"old-check-1": late, "ben-check-1": theirs})})
        self.assertEqual([(s["verb"], s["round"]) for s in out["sent"]], [("save", "old-round-1"), ("done", "old-round-1")])
        self.assertIn("ben-check-1", out["kept"]["slp:unsent"])     # never sent as Ana's

    def test_a_round_lives_through_a_closed_page_and_two_hours_end_it(self):
        out = page([["scan", "5000001"], ["tap", "right"]])
        again = page([["scan", "5000001"], ["tap", "right"]], kept=out["kept"])
        self.assertEqual(again["seen"][1]["count"], "2 labels checked")
        key = [s["round"] for s in out["sent"] if s["verb"] == "save"][0]
        self.assertEqual([s["round"] for s in again["sent"] if s["verb"] == "save"], [key])
        later = page([["hours", 3], ["scan", "5000001"], ["tap", "right"]], kept=out["kept"])
        self.assertNotEqual([s["round"] for s in later["sent"] if s["verb"] == "save"], [key])
        self.assertEqual((later["seen"][2]["count"], later["seen"][2]["note"]), ("1 label checked", "A new round started: the last one ended two hours after its last check."))

    def test_a_code_with_no_item_is_looked_up_by_name(self):
        found = [{"state": "not_found", "why": "No item with this code. Search for it by name."}, {"state": "ok", "items": [{"item": "W", "item_name": "Water"}]}, ok(WATER)]
        out = page([["scan", "wat"], ["pick", "found"]], answers={"find": found})
        self.assertEqual((out["seen"][0]["found"], out["seen"][1]["item"]["name"]), (["WaterW"], "Water"))
        self.assertEqual([(s.get("code"), s.get("text"), s.get("item")) for s in out["sent"]], [("wat", None, None), (None, "wat", None), (None, None, "W")])
        out = page([["scan", "999"]], answers={"find": [found[0], {"state": "ok", "items": []}]})
        self.assertEqual(out["seen"][0]["note"], "Nothing found for 999. Check the spelling, or scan the label.")

    def test_done_on_a_round_that_ended_by_itself_says_so(self):
        out = page([["scan", "5000001"], ["tap", "right"]])
        later = page([["hours", 3], ["tap", "done"], ["tap", "done"]], kept=out["kept"])
        self.assertEqual((later["seen"][1]["note"], later["seen"][1]["checks"], later["seen"][1]["count"]), (
            "That round ended two hours after its last check. Scan a label to start a new one.", [], "0 labels checked"))
        self.assertEqual(later["sent"], [])

    def test_a_scanner_can_go_on_after_every_button(self):
        out = page([["scan", "5000001"], ["tap", "right"], ["back", 0], ["scan", "5000001"], ["tap", "right"], ["tap", "done"], ["tap", "done"]])
        self.assertEqual([out["seen"][n]["focused"] for n in (2, 4, 5, 6)], ["scan"] * 4)
        self.assertEqual((out["seen"][6]["note"], out["seen"][6]["result"][0]), ("", "93.8% right"))        # a second tap says nothing new

    def test_a_scan_with_the_cursor_nowhere_goes_to_the_scan_box(self):
        out = page([["key", "4"], ["key", "4", "BUTTON"], ["key", "4", "INPUT"], ["key", " ", "BUTTON"], ["key", "Tab"]])
        self.assertEqual([s["focused"] for s in out["seen"]], ["scan", "scan", "nowhere", "nowhere", "nowhere"])

    def test_a_store_with_no_label_format_keeps_its_round_until_it_has_one(self):
        none = dict(ROUND, labels=0, no_format=1, note="No label list was made.")
        out = page([["scan", "5000001"], ["tap", "right"], ["tap", "done"], ["tap", "done"]],
                   answers={"done": [{"state": "done", "round": none}, {"state": "done", "round": ROUND}]})
        self.assertEqual((out["seen"][2]["result"][-1], out["seen"][2]["count"]), ("No label list was made. Then tap Done again.", "1 label checked"))
        self.assertEqual((out["seen"][3]["result"][-1], out["seen"][3]["count"]), ("4 labels are on a list to print, in Item Label Printing.", "0 labels checked"))

    def test_a_price_is_read_as_the_page_writes_it(self):
        dear = dict(JUICE, units=[{"unit": "Nos", "price": 1499}])
        for typed, sent in (("1,399.00", "1399"), ("1,399", "1399"), ("1399,5", "1399.5")):
            out = page([["scan", "5000001"], ["tap", "wrong"], ["type", typed], ["save"]], answers={"find": ok(dear)})
            self.assertEqual([s["price"] for s in out["sent"] if s["verb"] == "save"], [sent], typed)
        dinar = dict(JUICE, decimals=3, currency="KWD", units=[{"unit": "Nos", "price": 1.6}])
        out = page([["scan", "5000001"], ["tap", "wrong"], ["type", "1,499"], ["save"]], answers={"find": ok(dinar)})
        self.assertEqual([s["price"] for s in out["sent"] if s["verb"] == "save"], ["1.499"])

    def test_a_label_on_the_screen_waits_when_the_store_is_changed(self):
        out = page([["pick", "stores", 0], ["scan", "5000001"], ["tap", "change"], ["pick", "stores", 1], ["tap", "change"], ["pick", "stores", 0]], stores=["Store 1", "Store 2"])
        self.assertEqual((out["seen"][3]["open"], out["seen"][5]["open"]), ([], ["Apple juice (Nos)"]))

    def test_an_item_switched_off_says_to_take_its_label_down(self):
        out = page([["scan", "5000001"]], answers={"find": ok(dict(JUICE, off=1, units=[{"unit": "Nos", "price": 0}]))})
        self.assertIn("Take its label off the shelf", out["seen"][0]["item"]["why"])

    def test_a_refused_check_says_why_and_is_not_counted(self):
        out = page([["scan", "5000001"], ["tap", "right"]], answers={"save": {"state": "refused", "why": "This item is not in iVendNext any more."}})
        self.assertEqual((out["seen"][1]["checks"], out["seen"][1]["count"], out["seen"][1]["unsent"]),
                         (["Not kept: Apple juice (Nos). This item is not in iVendNext any more."], "0 labels checked", 0))

    def test_the_store_is_picked_once(self):
        out = page([["pick", "stores", 1]], stores=["Store 1", "Store 2"])
        self.assertEqual(out["kept"]["slp:store:ana@chain.example.com"], "Store 2")
        out = page([["scan", "5000001"]], stores=["Store 1", "Store 2"], kept=out["kept"])
        self.assertEqual((out["seen"][0]["stores"], out["sent"][0]["store"]), ([], "Store 2"))


if __name__ == "__main__":
    unittest.main()
