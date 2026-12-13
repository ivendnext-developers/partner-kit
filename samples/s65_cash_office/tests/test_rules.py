"""S65's pure core: the cent, the cash method, a pick-up by its reason only, a review's size and route, the notes kept
by their value, the banking's expected, the audit's spot counts of the day.

    python3 -m unittest discover -s samples/s65_cash_office/tests -p 'test_*.py'
"""

import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cof  # noqa: E402

D = Decimal


class Core(unittest.TestCase):
    def test_amounts_are_rounded_to_the_cent_half_up_and_nothing_reads_as_zero(self):
        self.assertEqual([cof.money(v) for v in (0.005, "2.675", None, "", "x", True, float("nan"))],
                         [D("0.01"), D("2.68"), D("0"), D("0"), D("0"), D("0"), D("0")])

    def test_the_cash_method_is_the_one_of_type_cash(self):
        self.assertEqual(cof.cash_modes([{"name": "Cash", "type": "Cash"}, {"name": "Petty", "type": "Cash"},
                                         {"name": "M-Pesa", "type": "Custom"}]), {"Cash", "Petty"})

    def test_a_ticked_reason_is_a_pick_up_on_a_cash_out_and_change_on_a_cash_in(self):
        lines, _ = cof.safe_lines([{"name": "O1", "pos_profile": "T"}], [], [
            {"parent": "O1", "transaction_type": "Cash Out", "reason_code": "PICK", "amount": 10},
            {"parent": "O1", "transaction_type": "Cash Out", "reason_code": "OTHER", "amount": 20},
            {"parent": "O1", "transaction_type": "Expense", "reason_code": "PICK", "amount": 30},
            {"parent": "O1", "transaction_type": "Cash In", "reason_code": "PICK", "amount": 40},
            {"parent": "O2", "transaction_type": "Cash Out", "reason_code": "PICK", "amount": 50}],
            {"PICK"}, [], [], {"Cash"}, [])
        self.assertEqual([(x["kind"], x["amount_in"], x["amount_out"]) for x in lines],
                         [("Float issued", D("0"), D("40.00")), ("Pick-up", D("10.00"), D("0"))])

    def test_a_till_day_that_names_no_terminal_takes_its_closes_lane(self):
        """The supermarket walk (COFDESKWALK 4): floats read *MVF Thika Road — Checkout* (the profile) beside *Lane 1*."""
        lines, _ = cof.safe_lines(
            [{"name": "O1", "pos_profile": "MVF Thika Road — Checkout"}, {"name": "O2", "pos_profile": "MVF Thika Road — Checkout"}],
            [{"parent": "O1", "mode_of_payment": "Cash", "opening_amount": 5000},
             {"parent": "O2", "mode_of_payment": "Cash", "opening_amount": 5000}], [], set(),
            [{"name": "C1", "pos_profile": "MVF Thika Road — Checkout", "custom_pos_terminal": "Lane 1", "pos_opening_entry": "O1"}],
            [{"parent": "C1", "mode_of_payment": "Cash", "closing_amount": 6515}], {"Cash"}, [])
        self.assertEqual([(x["kind"], x["till"]) for x in lines],
                         [("Float issued", "Lane 1"), ("Float issued", "MVF Thika Road — Checkout"), ("Till close", "Lane 1")])

    def test_a_reviews_size_adds_each_methods_difference_without_its_sign(self):
        closes = [{"name": "C1", "pos_profile": "T"}, {"name": "C2", "pos_profile": "T"}]
        rows = [{"parent": "C1", "mode_of_payment": "Cash", "expected_amount": 100, "closing_amount": 60},
                {"parent": "C1", "mode_of_payment": "Card", "expected_amount": 100, "closing_amount": 140},
                {"parent": "C2", "mode_of_payment": "Cash", "expected_amount": 100, "closing_amount": 100}]
        out = cof.reviews_of(closes, rows, set(), 79.99, "S")
        self.assertEqual([(r["close"], r["difference"], r["size"], r["route"]) for r in out],
                         [("C1", D("0.00"), D("80.00"), "Treasury")])
        self.assertEqual(cof.reviews_of(closes, rows, set(), 80, "S")[0]["route"], "Store")
        self.assertEqual(cof.reviews_of(closes, rows, {"C1"}, 0, "S"), [])

    def test_the_notes_keep_their_counts_by_value_and_a_hand_added_note_stays(self):
        out = cof.notes_of([{"code": "A", "description": "100", "value": 100}, {"code": "B", "description": "50",
                                                                                  "value": 50}],
                           [{"denomination": "100", "value": 100, "count": 3},
                            {"denomination": "Old 20", "value": 20, "count": 2}])
        self.assertEqual([(r["denomination"], r["count"], r["amount"]) for r in out],
                         [("100", 3, D("300.00")), ("50", 0, D("0.00")), ("Old 20", 2, D("40.00"))])

    def test_the_bankings_expected_leaves_out_its_other_bankings(self):
        out = cof.work_banking(1000, [{"prepared": 300}], [{"amount": D("650")}])
        self.assertEqual((out["expected"], out["prepared"], out["difference"]), (D("700.00"), D("650"), D("-50.00")))

    def test_an_empty_safe_counted_as_zero_is_a_count(self):
        out = cof.work_safe({"counted": 0}, 0, [], [])
        self.assertTrue(out["counted_in"])
        self.assertFalse(cof.work_safe({"counted": 0}, 10, [], [])["counted_in"])


if __name__ == "__main__":
    unittest.main()
