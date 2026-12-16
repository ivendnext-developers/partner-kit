"""S76's core: the page's stops in each trip's order, what a proof needs before it is kept, and the proof it makes.

    python3 -m unittest discover -s samples/s76_deliveries/tests -p 'test_*.py'
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import dlv  # noqa: E402


def stop(name="s1"):
    return {"stop": name, "trip": "T1", "delivery_note": "DN1", "customer": "C1",
            "items": [{"row": "r1", "item": "TABLE", "item_name": "Table", "qty": 1, "uom": "Nos"},
                      {"row": "r2", "item": "CHAIR", "item_name": "Chair", "qty": 4, "uom": "Nos"}]}


class StopsTest(unittest.TestCase):
    def setUp(self):
        dlv.use_prefix("PP DLV")

    def test_stops_come_in_each_trips_order_with_their_items_and_proof(self):
        rows = [{"name": "T1", "departure_time": "2026-12-16 08:00:00", "stop": "s2", "idx": 2, "delivery_note": "DN2",
                 "customer": "C2"},
                {"name": "T1", "departure_time": "2026-12-16 08:00:00", "stop": "s1", "idx": 1, "delivery_note": "DN1",
                 "customer": "C1", "customer_address": "1 Main St\nNairobi"}]
        notes = [{"name": "DN1", "customer_name": "Asha", "contact_mobile": "+254700", "row": "r1", "item_code": "TABLE",
                  "item_name": "Table", "qty": 1, "uom": "Nos"}]
        proofs = [{"stop": "s2", "outcome": "Delivered", "received_by": "Ben", "workflow_state": dlv.S_DELIVERED}]
        got = dlv.stops_of(rows, notes, proofs)
        self.assertEqual([s["stop"] for s in got], ["s1", "s2"])
        self.assertEqual((got[0]["customer_name"], got[0]["phone"], len(got[0]["items"]), got[0]["proof"]),
                         ("Asha", "+254700", 1, None))
        self.assertEqual(got[1]["proof"], {"outcome": "Delivered", "received_by": "Ben", "booked_back": False})


class CheckTest(unittest.TestCase):
    def test_what_each_outcome_needs(self):
        s = stop()
        self.assertIn("Pick", dlv.check(s, {"outcome": "Lost"}))
        self.assertIn("name", dlv.check(s, {"outcome": dlv.DELIVERED, "received_by": " "}))
        self.assertEqual(dlv.check(s, {"outcome": dlv.DELIVERED, "received_by": "Asha"}), "")
        self.assertIn("why", dlv.check(s, {"outcome": dlv.NOT}))
        self.assertEqual(dlv.check(s, {"outcome": dlv.NOT, "reason": "Nobody home"}), "")

    def test_a_partial_refusal_names_its_lines_within_what_was_sent(self):
        s = stop()
        base = {"outcome": dlv.PART, "reason": "Damaged"}
        self.assertIn("how many", dlv.check(s, dict(base, lines=[{"row": "r1", "qty": 0}])))
        self.assertIn("more than", dlv.check(s, dict(base, lines=[{"row": "r2", "qty": 5}])))
        self.assertIn("more than", dlv.check(s, dict(base, lines=[{"row": "r9", "qty": 1}])))
        self.assertEqual(dlv.check(s, dict(base, lines=[{"row": "r2", "qty": 2}])), "")


class ProofTest(unittest.TestCase):
    def test_a_partial_refusal_keeps_only_the_lines_that_came_back(self):
        got = dlv.proof_of(stop(), {"outcome": dlv.PART, "reason": "Damaged", "lines": [{"row": "r2", "qty": 2},
                                                                                        {"row": "r1", "qty": 0}]},
                           "DRV-1", "d@x", "2026-12-16 10:00:00")
        self.assertEqual((got["refused"], got["received_by"], got["reason"], got["recorded_by"]),
                         ([{"item": "CHAIR", "qty": 2, "note_row": "r2"}], "", "Damaged", "d@x"))

    def test_not_delivered_brings_every_line_back_and_delivered_none(self):
        self.assertEqual(len(dlv.proof_of(stop(), {"outcome": dlv.NOT, "reason": "Nobody home"}, "D", "u", "t")["refused"]), 2)
        got = dlv.proof_of(stop(), {"outcome": dlv.DELIVERED, "received_by": " Asha ", "reason": "Damaged"}, "D", "u", "t")
        self.assertEqual((got["refused"], got["received_by"], got["reason"]), ([], "Asha", ""))

    def test_the_state_follows_the_outcome(self):
        self.assertEqual([dlv.state_of(o) for o in dlv.OUTCOMES], [dlv.S_DELIVERED, dlv.S_BACK, dlv.S_BACK])


if __name__ == "__main__":
    unittest.main()
