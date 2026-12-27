"""The four promises of a *Biller service* (``service/billers.py``), checked over HTTP: on the kit's stand-in, or on your own
with BILLER_URL, BILLER_KEY and BILLER_ACCOUNT (an account that is found and can be paid a small amount), on a test system.

    BILLER_URL=https://… BILLER_KEY=… BILLER_ACCOUNT=… python3 samples/s96_bill_payments/tests/test_promises.py
"""

import os
import secrets
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(os.path.dirname(HERE), "service"), os.path.join(os.path.dirname(HERE), "standin")]
import billers  # noqa: E402
import biller_service  # noqa: E402
import bills  # noqa: E402

URL = os.environ.get("BILLER_URL")


class PromisesTest(unittest.TestCase):
    def setUp(self):
        self.partner = None
        key, address = os.environ.get("BILLER_KEY") or "standin-key", URL
        if not URL:
            self.partner = biller_service.Biller()
            srv = biller_service.make_server(self.partner, 0)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)
            address = f"http://127.0.0.1:{srv.server_address[1]}"
        self.side = billers.Service({"address": address, "service_key": key, "biller_code": os.environ.get("BILLER_CODE") or "KP"}, "test.example", anywhere=True)
        self.account = os.environ.get("BILLER_ACCOUNT") or "55501234"

    def payment(self, account=None):
        return {"name": secrets.token_hex(5), "account": account or self.account, "amount": 5.0, "digits": 2, "currency": os.environ.get("BILLER_CURRENCY") or "AED"}

    def test_a_lookup_finds_or_says_so(self):
        self.assertIsInstance(self.side.lookup(self.account, "AED", 2, 6), billers.Account)
        self.assertIsInstance(self.side.lookup("no such account", "AED", 2, 6), billers.NotFound)

    def test_1_the_same_reference_never_pays_twice(self):
        p = self.payment()
        first = self.side.pay(p, 6)
        self.assertIsInstance(first, billers.Paid)
        self.assertEqual(self.side.pay(p, 6), first)
        self.assertNotEqual(self.side.pay(self.payment(), 6).reference, first.reference)

    def test_3_a_cancel_wins_over_a_later_pay(self):
        p = self.payment()
        self.assertEqual(self.side.cancel(p, 6), billers.CANCELLED)
        self.assertIsInstance(self.side.pay(p, 6), billers.Refused)

    def test_4_a_repeated_cancel_answers_as_the_first(self):
        p = self.payment()
        self.side.pay(p, 6)
        first = self.side.cancel(p, 6)
        self.assertIn(type(first), (str, billers.Kept))
        self.assertEqual(self.side.cancel(p, 6), first)

    @unittest.skipIf(URL, "the stand-in's own account and faults")
    def test_2_refused_is_final_and_a_passing_fault_is_no_answer(self):
        p = self.payment("55500001")
        self.assertEqual([self.side.pay(p, 6), self.side.pay(p, 6)], [billers.Refused("this account is closed")] * 2)
        for mode in ("down", "lost", "in hand"):
            q, self.partner.mode = self.payment(), mode
            self.assertIsNone(self.side.pay(q, 6), mode)
            self.assertEqual(self.side.cancel(q, 6) is None, True, mode)
            self.partner.mode = "up"
            self.assertIsInstance(self.side.pay(q, 6), (billers.Paid, billers.Refused))
        self.assertEqual(self.partner.seq, len({v["said"]["reference"] for v in self.partner.held.values() if v.get("said", {}).get("reference")}))

    @unittest.skipIf(URL, "the stand-in's own key")
    def test_another_key_is_refused(self):
        self.side.key = "another"
        self.assertIsNone(self.side.lookup(self.account, "AED", 2, 6))


class AnswerTest(unittest.TestCase):
    """What the app does with an answer that breaks the contract: it is no answer, never a guess."""

    def said(self, answer, call="pay"):
        side = billers.Service({"address": "https://b.example", "service_key": "k"}, "s")
        side._call = lambda *a, **k: answer
        p = {"name": "r", "account": "1", "amount": 5, "digits": 2, "currency": "AED"}
        return side.lookup("1", "AED", 2, 1) if call == "lookup" else getattr(side, call)(p, 1)

    def test_only_a_whole_answer_counts(self):
        for bad in (None, {}, {"state": "paid"}, {"state": "paid", "reference": "<b>"}, {"state": "ok", "reference": "1"}, {"state": "in hand"}):
            self.assertIsNone(self.said(bad), bad)
        for bad in (None, {}, {"found": True}, {"found": True, "account": "1", "owed_minor": -1}, {"found": True, "account": "1", "most_minor": 2.5}, {"found": True, "account": "1", "owed_minor": True}, {"found": "yes"}):
            self.assertIsNone(self.said(bad, "lookup"), bad)
        for bad in (None, {}, {"state": "paid"}, {"state": "in hand"}):
            self.assertIsNone(self.said(bad, "cancel"), bad)

    def test_what_the_till_would_not_print_is_left_out(self):
        self.assertEqual(self.said({"state": "paid", "reference": "R1", "lines": ["ok", "<i>", "x" * 49, 7, "two", "three", "four"]}), billers.Paid("R1", ["ok", "two", "three"]))
        self.assertEqual(self.said({"state": "refused", "sentence": "Closed account. "}), billers.Refused("Closed account"))
        self.assertEqual(self.said({"state": "refused", "sentence": "<b>"}), billers.Refused(billers.NO_WORDS))

    def test_an_address_inside_our_hosting_is_never_called(self):
        for address in ("http://biller.example/x", "https://127.0.0.1/x", "https://169.254.169.254/x", "https://localhost/x", "https://db.internal/x", "https://[::1]/x", "https://u:p@biller.example", ""):
            self.assertFalse(billers.outside(address), address)
        for address in ("https://pay.biller.example/v1", "https://8.8.8.8/v1"):
            self.assertTrue(billers.outside(address), address)

    def test_the_stand_in_tells_two_retailers_with_one_reference_apart(self):
        partner = biller_service.Biller()
        said = [partner.answer("pay", {"site": s, "reference": "a1", "account": "55501234", "amount_minor": 100, "currency": "AED"})[1]["reference"] for s in ("one", "two", "one")]
        self.assertEqual((said[0], len(set(said))), (said[2], 2))


class SimulatorTest(unittest.TestCase):
    def test_each_ending(self):
        clock = [1000.0]
        s = billers.Simulator(lambda: clock[0])
        self.assertIsInstance(s.lookup("7000100", "AED", 2, 1), billers.NotFound)
        found = s.lookup("7012345", "AED", 2, 1)
        self.assertEqual((found.owed, found.least, found.most), (13845, 500, 13845))
        p = {"name": "ab", "account": "7000102", "asked_at": 1000.0}
        self.assertIsNone(s.pay(p, 1))
        clock[0] = 1121.0
        self.assertEqual(s.pay(p, 1), billers.Paid("SIM-AB", []))
        self.assertIsInstance(s.pay({**p, "account": "7000101"}, 1), billers.Refused)
        self.assertEqual(s.cancel(p, 1), billers.CANCELLED)
        self.assertEqual(s.cancel({**p, "biller_reference": "SIM-AB"}, 1), billers.REVERSED)
        self.assertEqual(s.cancel({**p, "account": "7000103", "biller_reference": "SIM-AB"}, 1), billers.Kept("SIM-AB"))
        self.assertEqual(bills.SIMULATOR, "Simulator")


if __name__ == "__main__":
    unittest.main()
