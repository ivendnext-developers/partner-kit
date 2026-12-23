"""The rule of service/without_till.py by itself: which goods of a till's order left without the till. Quantities are counted by
hand. Copied from samples/s22_customer_loyalty/tests/test_without_till.py with the rule: keep the two the same."""

import os
import random
import sys
import unittest
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "service")]
import without_till  # noqa: E402

D = Decimal


def note(name, at, *lines, so="SO1", **kw):
    """``lines``: (the order's line, item, quantity in the stock unit)."""
    return [dict({"name": name, "creation": at, "is_return": 0, "return_against": None, "sales_order": so, "so_detail": d, "item_code": i,
                  "stock_qty": q}, **kw) for d, i, q in lines]


def back(name, at, of, *lines, **kw):
    return note(name, at, *[(d, i, -q) for d, i, q in lines], is_return=1, return_against=of, **kw)


def hand(name, at, *lines, so="SO1"):
    return [{"name": name, "creation": at, "sales_order": so, "so_detail": d, "item_code": i, "stock_qty": q} for d, i, q in lines]


def left(notes, hands=()):
    out = {}
    for ln in without_till.without_the_till(list(notes), list(hands)):
        out[ln["name"]] = out.get(ln["name"], D(0)) + ln["left"]
    return out


class Rule(unittest.TestCase):
    def test_a_note_with_no_hand_over_left_without_the_till(self):
        self.assertEqual(left(note("N1", "10:00", ("a", "A", 2), ("b", "B", 1))), {"N1": D(3)})

    def test_a_hand_overs_own_note_is_never_counted_again(self):
        self.assertEqual(left(note("N1", "10:01", ("a", "A", 2)), hand("D1", "10:00", ("a", "A", 2))), {})

    def test_one_line_by_each_and_one_line_split(self):
        self.assertEqual(left(note("N1", "10:01", ("a", "A", 1)) + note("N2", "11:00", ("b", "B", 1)), hand("D1", "10:00", ("a", "A", 1))), {"N2": D(1)})
        self.assertEqual(left(note("N1", "09:00", ("a", "A", 1)) + note("N2", "10:01", ("a", "A", 1)), hand("D1", "10:00", ("a", "A", 1))), {"N1": D(1)})

    def test_a_note_keeps_its_goods_and_its_day_whatever_the_till_hands_over_later(self):
        first = note("N1", "09:00", ("a", "A", 2))
        self.assertEqual(left(first), {"N1": D(2)})
        self.assertEqual(left(first + note("N2", "10:01", ("a", "A", 1)), hand("D1", "10:00", ("a", "A", 1))), {"N1": D(2)})
        self.assertEqual(left(note("N1", "10:01", ("a", "A", 1)) + note("N2", "12:00", ("a", "A", 2)), hand("D1", "10:00", ("a", "A", 1))), {"N2": D(2)})

    def test_a_hand_over_line_that_names_no_line_of_the_order_is_matched_by_item(self):
        notes = note("N1", "10:01", ("a", "A", 1), ("b", "B", 1)) + note("N2", "11:00", ("c", "A", 1))
        self.assertEqual(left(notes, hand("D1", "10:00", (None, "A", 1), ("b", "B", 1))), {"N2": D(1)})
        # the other order's lines are still matched by its own lines
        other = note("N3", "10:01", ("x", "A", 1), so="SO2") + note("N4", "11:00", ("y", "A", 1), so="SO2")
        self.assertEqual(left(notes + other, hand("D1", "10:00", (None, "A", 1), ("b", "B", 1)) + hand("D2", "10:00", ("y", "A", 1), so="SO2")),
                         {"N2": D(1), "N3": D(1)})

    def test_the_till_never_takes_more_than_the_notes_hold_and_never_from_another_order(self):
        self.assertEqual(left(note("N1", "10:01", ("a", "A", 1)) + note("N2", "11:00", ("a", "A", 5), so="SO2"), hand("D1", "10:00", ("a", "A", 3))), {"N2": D(5)})

    def test_goods_returned_to_the_back_office_come_off_the_note_they_name(self):
        n = note("N1", "09:00", ("a", "A", 2)) + note("N2", "09:30", ("a", "A", 2))
        self.assertEqual(left(n + back("R1", "10:00", "N2", ("a", "A", 1))), {"N1": D(2), "N2": D(2), "R1": D(-1)})
        self.assertEqual(sum(left(n + back("R1", "10:00", "N2", ("a", "A", 5))).values()), D(2))     # never more than the note held

    def test_a_return_of_a_note_the_till_made_is_the_tills(self):
        n = note("N1", "10:01", ("a", "A", 1)) + note("N2", "11:00", ("b", "B", 1))
        self.assertEqual(left(n + back("R1", "12:00", "N1", ("a", "A", 1)), hand("D1", "10:00", ("a", "A", 1))), {"N2": D(1)})
        self.assertEqual(left(n + back("R1", "12:00", None, ("b", "B", 1)), hand("D1", "10:00", ("a", "A", 1))), {"N2": D(1)})

    def test_any_order_of_hand_overs_and_notes_adds_up(self):
        """Every mix of visits of one order, against a count kept beside it: what is left is what the back office delivered."""
        rnd = random.Random(46)
        for _ in range(400):
            notes, hands, desk, at = [], [], {}, 0
            linked = rnd.random() < 0.7
            for visit in range(rnd.randint(1, 6)):
                at += 10
                lines = [(d, d.upper()[0], rnd.randint(1, 4)) for d in rnd.sample(["a1", "a2", "b1"], rnd.randint(1, 3))]
                notes += note(f"N{visit}", f"{at + 1:05d}", *lines)
                if rnd.random() < 0.5:
                    hands += hand(f"D{visit}", f"{at:05d}", *[(d if linked else None, i, q) for d, i, q in lines])
                else:
                    desk[f"N{visit}"] = D(sum(q for _d, _i, q in lines))
            rnd.shuffle(notes)
            rnd.shuffle(hands)
            self.assertEqual(left(notes, hands), desk)


if __name__ == "__main__":
    unittest.main()
