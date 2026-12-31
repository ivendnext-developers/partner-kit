"""The four promises of an insurer's *Service* (``service/insurers.py``), checked over HTTP: on the kit's pretend insurer, or on your own
with INSURER_URL, INSURER_KEY and INSURER_MEMBER (a member whose cover approves one item of 10.00, of which 8.00 is asked for), on a
test system. INSURER_GTIN, INSURER_CURRENCY and INSURER_CODE say which item, money and insurer.

    INSURER_URL=https://… INSURER_KEY=… INSURER_MEMBER=… python3 samples/s43_third_party_payer/tests/test_promises.py
"""

import os
import secrets
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(SAMPLE, "service"), SAMPLE, os.path.join(SAMPLE, "standin")]
import insurer_service  # noqa: E402
import insurers as I  # noqa: E402

URL, WAIT = os.environ.get("INSURER_URL"), 3


class PromisesTest(unittest.TestCase):
    def setUp(self):
        self.insurer, key, address = None, os.environ.get("INSURER_KEY") or "standin-key", URL
        if not URL:
            self.insurer = insurer_service.Insurer()
            srv = insurer_service.make_server(self.insurer, 0)
            threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True).start()
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)
            address = f"http://127.0.0.1:{srv.server_address[1]}"
        self.side = I.Service({"address": address, "service_key": key, "insurer_code": os.environ.get("INSURER_CODE") or "KM"}, "test.example", anywhere=True)
        self.sale = "TEST-" + secrets.token_hex(8)
        self.addCleanup(lambda: self.side.cancel(sale=self.sale, ask=99, approval=None))        # nothing of a test is left open

    def q(self, ask=1, member=None, **kw):
        line = {"line": "L1", "item_code": "TEST-1", "gtin": os.environ.get("INSURER_GTIN") or "06001234567895", "qty": 1, "uom": "Nos", "conversion_factor": 1,
                "amount_minor": 1000, "payer_share_minor": 800}
        return dict({"sale": self.sale, "ask": ask, "date": "2026-12-31", "store": "Test store", "approval": None, "request": None, "plan": "Test plan",
                     "member": {"number": member or os.environ.get("INSURER_MEMBER") or "KM-000123", "card_serial": None, "policy_number": None},
                     "prescription": {"reference": "RX-1", "prescriber": "Dr Test", "prescriber_licence": "L-1"},
                     "currency": os.environ.get("INSURER_CURRENCY") or "USD", "currency_exponent": 2, "lines": [line]}, **kw)

    def approved(self, *a, **kw):
        got = self.side.ask(self.q(*a, **kw), WAIT)
        self.assertIsInstance(got, I.Approved)
        return got

    def test_1_the_same_question_never_makes_a_second_approval(self):
        first = self.approved()
        self.assertEqual(self.approved(), first)

    def test_2_a_new_question_replaces_the_last(self):
        first = self.approved()
        second = self.approved(2, approval=first.approval)
        if self.insurer:                                    # an insurer that changes an approval may keep its number
            self.assertNotEqual(second.approval, first.approval)
            self.assertEqual(self.insurer.open(), {self.sale: second.approval})

    def test_3_a_cancel_closes_its_question_and_never_a_later_one(self):
        self.approved()
        second = self.approved(2)
        self.assertTrue(self.side.cancel(sale=self.sale, ask=1, approval=None))
        self.assertEqual(self.approved(2), second)
        self.assertTrue(self.side.cancel(sale=self.sale, ask=2, approval=second.approval))
        self.assertIsInstance(self.side.ask(self.q(2), WAIT), I.Refused)
        self.approved(3)

    def test_3_a_cancel_of_a_question_that_never_arrived_closes_what_the_sale_had(self):
        self.approved()
        self.assertTrue(self.side.cancel(sale=self.sale, ask=2, approval=None))
        self.assertIsInstance(self.side.ask(self.q(2), WAIT), I.Refused)
        if self.insurer:
            self.assertEqual(self.insurer.open(), {})

    def test_4_a_cancel_and_a_return_can_come_twice(self):
        got = self.approved()
        back = {"sale": self.sale, "ask": 1, "approval": got.approval, "return": "RET-1", "lines": [{"line": "L1", "qty": 1, "back_minor": 800}], "back_minor": 800, "left_minor": 0}
        self.assertEqual([self.side.returned(**back), self.side.returned(**back)], [True, True])
        self.assertEqual([self.side.cancel(sale=self.sale, ask=1, approval=got.approval) for _ in "ab"], [True, True])
        if self.insurer:
            self.assertEqual([len(s["returns"]) for s in self.insurer.sales.values()], [1])

    @unittest.skipIf(URL, "the pretend insurer's own members and faults")
    def test_the_pretend_insurers_members(self):
        self.assertEqual(self.side.ask(self.q(1, "KM-00"), WAIT), I.Refused("the cover of this member has ended"))
        clock = [self.insurer.now()]
        self.insurer.now = lambda: clock[0]
        self.assertEqual(self.side.ask(self.q(2, "KM-02"), WAIT), I.Waiting("RQ-2"))
        clock[0] += 21
        self.assertIsInstance(self.side.ask(self.q(2, "KM-02", request="RQ-2"), WAIT), I.Approved)
        for mode in ("down", "lost"):
            self.insurer.mode = mode
            self.assertIsNone(self.side.ask(self.q(3), WAIT), mode)
            self.assertFalse(self.side.cancel(sale=self.sale, ask=2, approval=None), mode)
        self.insurer.mode = "up"
        self.assertEqual(self.side.cancel(sale=self.sale, ask=3, approval=None), True)

    def test_a_call_signed_with_another_key_is_not_answered(self):
        key, self.side.key = self.side.key, "another"
        self.assertIsNone(self.side.ask(self.q(), WAIT))
        self.side.key = key

    def test_two_retailers_with_one_sale_number_are_two_sales(self):
        first = self.approved()
        self.side.common["site"] = "other.example"
        self.addCleanup(self.side.common.update, site="test.example")
        self.approved()
        self.assertTrue(self.side.cancel(sale=self.sale, ask=1, approval=None))         # the other retailer's own
        self.side.common["site"] = "test.example"
        self.assertEqual(self.approved(), first)


if __name__ == "__main__":
    unittest.main()
