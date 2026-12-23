"""S84's rules: which store rows a record must have. Pure.   python3 -m unittest discover -s samples/s84_store_groups/tests -p 'test_*.py'"""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import store_groups as sg  # noqa: E402

TODAY = datetime.date(2026, 12, 24)


def row(store, mark=None, kind="Warehouse", **more):
    return {"name": f"r-{store}", "idx": 9, "source_type": kind, "source": store, sg.MARK: mark, **more}


def after(rows, stores):
    got = sg.plan(rows, set(stores))
    return None if got is None else [(r["source"], r[sg.MARK]) for r in got]


class PlanTest(unittest.TestCase):
    def setUp(self):
        sg.use_prefix("PP GRP")

    def test_the_groups_stores_are_added_and_the_typed_one_is_marked(self):
        self.assertEqual(after([row("A")], "ABC"), [("A", "A"), ("B", "B"), ("C", "C")])

    def test_a_marked_store_that_left_the_groups_goes_and_a_persons_stays(self):
        self.assertEqual(after([row("A", "A"), row("B", "B"), row("E")], "A"), [("A", "A"), ("E", None)])

    def test_nothing_changes_when_every_row_is_right(self):
        self.assertIsNone(after([row("A", "A"), row("B", "B"), row("E"), row("L", None, "Loyalty Level")], "AB"))

    def test_a_marked_row_retyped_to_another_store_is_a_persons(self):
        self.assertEqual(after([row("E", "C"), row("A", "A")], "A"), None)
        self.assertEqual(after([row("E", "C"), row("A", "A")], "AC"), [("E", "C"), ("A", "A"), ("C", "C")])

    def test_two_rows_for_one_store_are_both_left(self):
        self.assertIsNone(after([row("A", "A"), row("A", "A")], "A"))
        self.assertEqual(after([row("A", "A"), row("A")], "A"), [("A", "A"), ("A", "A")])

    def test_a_row_of_another_kind_is_never_touched(self):
        self.assertEqual(after([row("A", "A", "Loyalty Level"), row("B", "B")], "C"), [("A", "A"), ("C", "C")])

    def test_a_row_goes_back_with_every_column_and_the_rows_are_numbered(self):
        got = sg.plan([row("A", "A", another_app="keep", owner="ann"), row("B", "B"), row("E", None, another_app="also")], {"A", "D"})
        self.assertEqual([(r["idx"], r.get("another_app"), r.get("owner")) for r in got], [(1, "keep", "ann"), (2, "also", None), (3, None, None)])
        self.assertNotIn("name", got[2])

    def test_a_missing_row_or_column_fails_the_read(self):
        with self.assertRaises(sg.Unread):
            sg.must([], ("name",), "x")
        with self.assertRaises(sg.Unread):
            sg.must([{"name": 1, sg.MARK: None}, {"name": 2}], ("name", sg.MARK), "x")

    def test_a_record_is_left_alone_two_days_after_its_end(self):
        def rec(end, on=1):
            return {"has_valid_date": on, "end_date": end}
        self.assertTrue(sg.ended(rec("2026-12-22"), TODAY))
        self.assertFalse(sg.ended(rec("2026-12-23"), TODAY))
        self.assertFalse(sg.ended(rec("2020-01-01", 0), TODAY))
        self.assertFalse(sg.ended(rec(None), TODAY))


class NoteTest(unittest.TestCase):
    def test_a_line_a_record_in_one_order_with_words_or_without(self):
        lines = [(sg.PROMOTION, "Winter", "Item  <b>MILK</b> is excluded."), (sg.COUPON, "TEN", ""), (sg.PROMOTION, "Autumn", "No.")]
        want = "Coupon TEN: iVendNext refused the save and gave no reason.\nPromotion Autumn: No.\nPromotion Winter: Item bMILK/b is excluded."
        self.assertEqual(sg.note(lines), want)
        self.assertEqual(sg.note(lines[::-1] + lines), want)
        self.assertEqual(sg.note([]), "")

    def test_a_long_note_says_how_many_more(self):
        said = sg.note([(sg.PROMOTION, f"P{i:03d}", "No.") for i in range(103)]).split("\n")
        self.assertEqual((len(said), said[-1]), (101, "And 3 more."))


if __name__ == "__main__":
    unittest.main()
