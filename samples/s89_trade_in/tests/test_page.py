"""S89's page, run under node through ``tests/page_harness.js`` (a small stand-in for the browser). Skipped where node is not
installed. The barcode's pattern was also read back by a phone's own reader (the sample's README, *What was proven where*)."""

import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NODE = shutil.which("node")
GRADES = [{"grade": "Good", "about": "Light marks", "value": "180"}, {"grade": "Worn", "about": "A fault", "value": "90.5"}]
FOUND = {"state": "value", "serial": "IMEI1", "known": False, "currency": "USD", "decimals": 2, "models": [{"row": "P12", "model": "Phone 12", "grades": GRADES}, {"row": "P13", "model": "Phone 13", "grades": GRADES}]}
AT = {"trade": "TRD-1", "serial": "IMEI1", "value": "180.0", "currency": "USD", "decimals": 2}
READY, WAITING = {"state": "ready", "card": "1234567812345678", "on_sale": True, **AT}, {"state": "waiting", "at_step": "Waiting for a manager", **AT}


def page(steps=(), **opts):
    out = subprocess.run([NODE, os.path.join(HERE, "page_harness.js"), json.dumps(dict(opts, steps=list(steps)))], capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class PageTest(unittest.TestCase):
    TO_VALUE = ({"scan": " imei1 "}, {"find": "13"}, {"model": 0}, {"grade": 0})

    def test_from_the_scan_to_the_credit(self):
        out = page([*self.TO_VALUE, {"take": 1}, {"press": "done"}], answers={"scan": [FOUND], "take": [READY]})
        a = out["after"]
        self.assertEqual((out["to"], a[0]["on"], a[1]["models"], a[2]["models"], a[3]["model"]), ("/trd/", ["scan"], ["Phone 12", "Phone 13"], ["Phone 13"], "Phone 13"))
        self.assertEqual((a[3]["grades"], a[3]["value"], a[4]["value"]), (["GoodLight marks$180.00", "WornA fault$90.50"], None, "180.00"))
        self.assertEqual({k: v for k, v in out["sent"][2].items() if k != "ctx"}, {"verb": "take", "at": "shop.example", "serial": "IMEI1", "row": "P13", "grade": "Good", "value": "180.00"})
        self.assertEqual((a[5]["on"], a[5]["amount"], a[5]["number"]), (["ready"], "$180.00", "1234 5678 1234 5678"))
        self.assertGreater(a[5]["bars"], 30)
        self.assertIn("Press Done, then Apply", a[5]["next"])
        self.assertEqual(out["posted"], [{"type": "ivendnext:done"}])

    def test_a_second_press_sends_nothing(self):
        out = page([*self.TO_VALUE, {"take": 3}], answers={"scan": [FOUND], "take": [READY]})
        self.assertEqual([s["verb"] for s in out["sent"]].count("take"), 1)

    def test_one_model_is_not_asked_for(self):
        out = page([{"scan": "IMEI1"}], answers={"scan": [dict(FOUND, models=FOUND["models"][:1])]})
        self.assertEqual((out["after"][1]["model"], out["after"][1]["models"], len(out["after"][1]["grades"])), ("Phone 12", [], 2))

    def test_a_value_that_reads_two_ways_is_not_sent(self):
        for v in ("1,250", "12.5.0", "-4", ""):
            out = page([*self.TO_VALUE, {"value": v}, {"take": 1}], answers={"scan": [FOUND]})
            self.assertNotIn("take", [s["verb"] for s in out["sent"]])
            self.assertIn("in digits", out["after"][-1]["note"])

    def test_waiting_asks_again_until_it_is_ready(self):
        out = page([*self.TO_VALUE, {"take": 1}, {"later": 1}, {"later": 1}], answers={"scan": [FOUND], "take": [WAITING], "look": [WAITING, READY]})
        a = out["after"]
        self.assertEqual([x["on"] for x in a[5:]], [["wait"], ["wait"], ["ready"]])
        self.assertEqual((a[5]["title"], a[5]["cancel"]), ("Waiting for a manager", True))
        self.assertEqual([s.get("trade") for s in out["sent"][3:]], ["TRD-1", "TRD-1"])

    def test_a_look_that_did_not_get_through_is_asked_again(self):
        out = page([*self.TO_VALUE, {"take": 1}, {"later": 1}, {"later": 1}], answers={"scan": [FOUND], "take": [WAITING], "look": ["lost", READY]})
        self.assertEqual((out["after"][6]["on"], out["after"][7]["on"]), (["wait"], ["ready"]))

    def test_a_step_of_the_retailers_own_is_named(self):
        out = page([*self.TO_VALUE, {"take": 1}], answers={"scan": [FOUND], "take": [dict(WAITING, at_step="Approved", own_step=1)]})
        self.assertEqual(out["after"][-1]["title"], "Waiting at the step Approved")

    def test_cancel_and_a_refusal_go_back_to_the_scan(self):
        out = page([*self.TO_VALUE, {"take": 1}, {"press": "cancel"}], answers={"scan": [FOUND], "take": [WAITING], "cancel": [{"state": "ended", "why": "Cancelled. Hand the device back."}]})
        self.assertEqual((out["after"][-1]["on"], out["after"][-1]["note"]), (["scan"], "Cancelled. Hand the device back."))
        out = page([{"scan": "IMEI1"}], answers={"scan": [{"state": "no", "why": "In stock."}]})
        self.assertEqual((out["after"][-1]["on"], out["after"][-1]["note"]), (["scan"], "In stock."))

    def test_the_next_scan_takes_the_place_of_the_one_refused(self):
        for no in ({"state": "no", "why": "In stock."}, {"state": "ended", "why": "Not approved."}):
            out = page([{"scan": "IMEI1"}, {"scan": "IMEI2"}], answers={"scan": [no, FOUND]})
            self.assertEqual([s["serial"] for s in out["sent"][1:]], ["IMEI1", "IMEI2"])

    def test_the_wrong_device_scanned_goes_back_to_the_scan(self):
        out = page([*self.TO_VALUE, {"press": "again"}, {"scan": "IMEI2"}], answers={"scan": [FOUND, FOUND]})
        self.assertEqual((out["after"][5]["on"], out["sent"][2]["serial"]), (["scan"], "IMEI2"))

    def test_a_credit_that_takes_long_says_what_to_do(self):
        out = page([*self.TO_VALUE, {"take": 1}], answers={"scan": [FOUND], "take": [dict(WAITING, state="working")]})
        self.assertIn("scan the device: the credit's number shows then. Keep the device.", out["after"][-1]["what"])

    def test_a_number_that_is_not_on_the_sale_says_write_it_down(self):
        out = page([{"scan": "IMEI1"}], answers={"scan": [dict(READY, on_sale=False)]})
        self.assertIn("Write it down", out["after"][-1]["next"])

    def test_no_context_and_an_old_one(self):
        self.assertEqual(page(hash="")["after"][0]["note"], "Close this page and press Trade-in again.")
        self.assertEqual(page([{"scan": "IMEI1"}], answers={"scan": [{"state": "late", "why": "Too long."}]})["after"][-1], dict(page()["after"][0], on=[], note="Too long."))

    def test_the_barcode_is_code_128_set_c(self):
        # start C, 12, 34, 56, 78, the check symbol 47 (105 + 12 + 2×34 + 3×56 + 4×78 = 665, less 6×103), stop
        self.assertEqual(page(bars=["12345678"])["bars"], ["211232" + "112232" + "131123" + "331121" + "241112" + "133121" + "2331112"])


if __name__ == "__main__":
    unittest.main()
