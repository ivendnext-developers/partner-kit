"""S80's page, run under node through ``tests/page_harness.js`` (a small stand-in for the browser): a check is kept on the
device before it is sent and taken off only on a kept or refused answer; the one question before a save is cpc's, word
for word; what a kept check says. Skipped where node is not installed."""

import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import cpc  # noqa: E402

NODE = shutil.which("node")
MILK = {"item": "MILK-1L", "item_name": "Milk 1 l", "unit": "Nos", "our_price": 120, "currency": "KES", "note": ""}


def page(**opts):
    out = subprocess.run([NODE, os.path.join(HERE, "page_harness.js"), json.dumps(opts)], capture_output=True, text=True,
                         timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class PageTest(unittest.TestCase):
    def test_a_check_is_on_the_device_before_it_is_sent_and_off_it_once_kept(self):
        saved = {"state": "saved", "check": dict(MILK, their_price=110, our_price=120, not_stocked=0, their_promotion=0)}
        out = page(case="save", item=MILK, price="110", answers={"save": saved})
        (s,) = out["sent"]
        self.assertEqual(s["body"]["item"], "MILK-1L")
        self.assertIn(s["body"]["key"], s["unsent_then"])          # kept before the call went out
        self.assertEqual((out["unsent"], out["bar"]), ({}, ""))
        self.assertEqual(out["done"][0]["text"], "Milk 1 l: theirs 110.00 · ours 120.00 · we are 10.00 dearer")
        self.assertEqual(out["focused"][-1], "scan")               # ready for the next scan

    def test_with_no_signal_the_check_stays_on_the_device(self):
        for lost in ("lost", {"state": "unavailable"}):
            out = page(case="save", item=MILK, price="110", answers={"save": lost})
            self.assertEqual(len(out["unsent"]), 1)
            self.assertEqual(out["bar"], "1 check is not sent yet.")
            self.assertTrue(out["done"][0]["text"].startswith("Not sent yet: Milk 1 l"))
        out = page(case="save", item=None, scanned="777", price="10", answers={"save": "lost"})
        self.assertEqual(out["done"][0]["text"], "Not sent yet: 777: theirs 10.00 · ours when it is sent")

    def test_a_refused_check_is_taken_off_and_says_why(self):
        out = page(case="save", item=MILK, price="110", answers={"save": {"state": "refused", "why": "Pick the competitor first."}})
        self.assertEqual(out["unsent"], {})
        self.assertEqual(out["done"][0], {"cls": "is-unsent", "text": "Not kept: Milk 1 l. Pick the competitor first."})

    def test_a_price_that_looks_mistyped_is_asked_once_in_cpcs_words(self):
        saved = {"state": "saved", "check": dict(MILK, their_price=1999, our_price=120)}
        out = page(case="save", item=MILK, price="1999", presses=2, answers={"save": saved})
        self.assertEqual(out["ask_0"], cpc.warning(1999, 120))
        self.assertEqual(out["button_0"], "Save anyway")
        self.assertEqual(len(out["sent"]), 1)                        # the second press saves

    def test_no_price_typed_is_never_sent(self):
        out = page(case="save", item=MILK, price="", answers={})
        self.assertEqual((out["sent"], out["note"]), ([], "Type their price, for example 19.99."))
        out = page(case="save", item=MILK, not_stocked=1, answers={"save": {"state": "saved", "check": dict(MILK, not_stocked=1)}})
        self.assertEqual((out["sent"][0]["body"]["not_stocked"], out["sent"][0]["body"]["price"]), (1, ""))

    def test_a_code_with_no_item_is_sent_with_the_code(self):
        out = page(case="save", item=None, scanned="777", price="10", answers={})
        self.assertEqual((out["sent"][0]["body"]["item"], out["sent"][0]["body"]["scanned"]), ("", "777"))

    def test_the_next_scan_is_ready_while_a_save_still_waits_for_its_answer(self):
        out = page(case="save", item=MILK, price="110", answers={"save": "hang"})
        self.assertEqual(out["focused"][-1], "scan")
        self.assertEqual(len(out["unsent"]), 1)                    # kept on the device meanwhile
        self.assertEqual((out["bar"], out["done"]), ("", [{"cls": "", "text": "Sending: Milk 1 l: theirs 110.00 · ours 120.00 · we are 10.00 dearer"}]))

    def test_send_again_sends_only_this_persons_checks_oldest_first_and_stops_at_no_signal(self):
        mine = lambda k, at: {"key": k, "user": "ana@chain.example.com", "item_name": k, "at": at, "their_price": 1}  # noqa: E731
        unsent = {"k2": mine("k2", "2026-12-19T09:02:00Z"), "k1": mine("k1", "2026-12-19T09:01:00Z"),
                  "k3": mine("k3", "2026-12-19T09:03:00Z"),
                  "kb": {"key": "kb", "user": "ben@chain.example.com", "item_name": "kb", "at": "2026-12-19T08:00:00Z"}}
        saved = {"state": "saved", "check": {"item_name": "x", "their_price": 1, "our_price": 1}}
        out = page(case="resend", unsent=unsent, answers={"save": [saved, "lost", saved]})
        self.assertEqual(out["sent"], ["k1", "k2"])                 # oldest first, stopped at the first with no signal
        self.assertEqual(sorted(out["unsent"]), ["k2", "k3"])
        self.assertIn("kb", out["all_kept"])                        # another person's check is never sent as this one's
        self.assertEqual(out["note"], "iVendNext did not answer. Tap Send again.")

    def test_send_again_leaves_a_check_already_on_its_way_and_takes_one_tap(self):
        one = {"key": "k1", "user": "ana@chain.example.com", "item_name": "k1", "at": "x", "their_price": 1}
        out = page(case="resend", unsent={"k1": one}, taps=2, answers={"save": "hang"})
        self.assertEqual((out["sent"], out["disabled"]), (["k1"], True))

    def test_a_page_that_ran_out_says_to_open_it_again_not_send_again(self):
        unsent = {"k1": {"key": "k1", "user": "ana@chain.example.com", "item_name": "k1", "at": "x", "their_price": 1}}
        late = {"state": "late", "why": "Your page ran out. Open Competitor prices again: your checks are kept on this device."}
        out = page(case="resend", unsent=unsent, answers={"save": late})
        self.assertEqual(out["note"], late["why"])
        self.assertEqual(out["unsent"], ["k1"])

    def test_with_no_signal_a_scan_still_takes_their_price(self):
        out = page(case="find", code="5012345678900", answers={"find": "lost"})
        self.assertFalse(out["item_hidden"])
        self.assertEqual(out["item_name"], "Code 5012345678900")
        self.assertTrue(out["ours"].startswith("No signal"))
        self.assertEqual(out["focused"][-1], "price")

    def test_a_scanned_code_of_another_unit_says_which_unit_to_price(self):
        tea = {"item": "TEA", "item_name": "Tea", "unit": "Pack", "our_price": 480, "scanned_unit": "Nos", "note": ""}
        out = page(case="find", code="6001-NOS", answers={"find": {"state": "ok", "item": tea}})
        self.assertEqual(out["ours"], "Ours: 480.00 (Pack). The code you scanned is for another unit (Nos). Type their price for: Pack.")

    def test_a_check_for_another_unit_says_that_it_is_not_compared(self):
        why = cpc.OTHER_UNIT.format("Nos", "Pack")
        kept = {"item": "TEA-100", "item_name": "Tea 100 bags", "unit": "Pack", "their_price": 130, "our_price": 480, "gap": 0, "item_index": 0, "in_index": 0, "note": why}
        out = page(case="save", item=None, scanned="6001-NOS", price="130", answers={"save": {"state": "saved", "check": kept}})
        self.assertEqual(out["done"][0], {"cls": "is-unsent", "text": f"Tea 100 bags: theirs 130.00. {why}"})

    def test_not_stocked_then_the_next_item_gives_the_price_box_back(self):
        out = page(case="not_stocked_then_scan", item=MILK)
        self.assertEqual((out["disabled_after_tap"], out["disabled_after_next"], out["pressed"]), (True, False, "false"))

    def test_the_words_match_cpc(self):
        pairs = [[1999, 19.99], [5, 19.99], [15, 19.99], [15, 0]]
        out = page(case="words", pairs=pairs, checks=[
            {"item_name": "Bread", "their_price": 66, "our_price": 60},
            {"item_name": "Tea", "their_price": 480, "our_price": 480, "their_promotion": 1},
            {"item_name": "Salt", "their_price": 25, "our_price": 0},
            {"item_name": "Milk", "not_stocked": 1},
            {"item_name": "Salt", "their_price": 25, "our_price": 0, "unsent": 1}])
        self.assertEqual(out["warnings"], [cpc.warning(t, o) for t, o in pairs])
        self.assertEqual(out["said"], ["Bread: theirs 66.00 · ours 60.00 · we are 6.00 cheaper",
                                       "Tea: theirs 480.00 · ours 480.00 · the same price (their promotion)",
                                       "Salt: theirs 25.00 · no price of ours", "Milk: not stocked there",
                                       "Salt: theirs 25.00 · ours when it is sent"])


if __name__ == "__main__":
    unittest.main()
