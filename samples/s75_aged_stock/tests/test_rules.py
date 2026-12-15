"""S75's core: an item group's days, the review's lines from the report, a refresh that keeps the store's decisions, the
actions and drafts an approved review makes.

    python3 -m unittest discover -s samples/s75_aged_stock/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ags  # noqa: E402

TODAY = datetime.date(2026, 12, 16)
D = "pp_ags_days"


def group(name, lft, rgt, days=None):
    return {"name": name, "lft": lft, "rgt": rgt, D: days}


def row(item, grp, qty, aged, oldest):
    return {"item_code": item, "item_group": grp, "qty": qty, "range2": aged, "earliest": oldest}


class DaysTest(unittest.TestCase):
    def setUp(self):
        ags.use_prefix("PP AGS")

    def test_the_nearest_group_with_a_figure_counts(self):
        groups = [group("All", 1, 20), group("Hardware", 2, 9, 180), group("Tools", 3, 4), group("Paint", 5, 6, 90),
                  group("Food", 10, 11)]
        self.assertEqual(ags.days_of(groups), {"Hardware": 180, "Tools": 180, "Paint": 90})


class CandidatesTest(unittest.TestCase):
    def test_only_the_quantity_past_the_groups_days_oldest_first(self):
        days = {"Hardware": 180, "Paint": 90}
        runs = {180: [row("HAMMER", "Hardware", 5, 2, 300), row("PAINT", "Paint", 8, 0, 120), row("SAW", "Hardware", 3, 3, 400)],
                90: [row("HAMMER", "Hardware", 5, 4, 300), row("PAINT", "Paint", 8, 3, 120)]}
        got = ags.candidates(runs, days, set())
        self.assertEqual([(c["item"], c["aged_qty"], c["oldest_days"]) for c in got],
                         [("SAW", 3, 400), ("HAMMER", 2, 300), ("PAINT", 3, 120)])

    def test_an_item_with_an_open_action_or_kept_is_skipped_and_nothing_past_the_age_is_not_listed(self):
        runs = {90: [row("A", "G", 5, 0, 60), row("B", "G", 5, 2, 100)]}
        self.assertEqual(ags.candidates(runs, {"G": 90}, {"B"}), [])

    def test_a_review_lists_at_most_two_hundred(self):
        runs = {30: [row(f"I{i:03d}", "G", 1, 1, 40 + i) for i in range(250)]}
        got = ags.candidates(runs, {"G": 30}, set())
        self.assertEqual((len(got), got[0]["item"]), (ags.MAX_LINES, "I249"))


class RefreshTest(unittest.TestCase):
    def test_the_stores_decisions_are_kept_and_the_figures_brought_up_to_date(self):
        kept = [{"name": "r1", "item": "A", "stock": 5, "aged_qty": 3, "oldest_days": 200, "treatment": "Transfer",
                 "qty": 3, "to_store": "Store B", "act_by": "2026-12-20", "note": "ask B"},
                {"name": "r2", "item": "GONE", "stock": 1, "aged_qty": 1, "oldest_days": 190, "treatment": "", "qty": 1}]
        fresh = [{"item": "A", "item_group": "G", "stock": 4, "aged_qty": 4, "oldest_days": 201},
                 {"item": "NEW", "item_group": "G", "stock": 2, "aged_qty": 2, "oldest_days": 181}]
        got = ags.refresh(kept, fresh, TODAY)
        self.assertEqual([(g["item"], g.get("name"), g["treatment"], g["qty"], g["to_store"]) for g in got],
                         [("A", "r1", "Transfer", 3, "Store B"), ("NEW", None, "", 2, "")])
        self.assertEqual((got[0]["stock"], got[1]["act_by"]), (4, "2026-12-30"))

    def test_a_quantity_above_the_stock_now_comes_down_to_whats_aged(self):
        kept = [{"name": "r1", "item": "A", "treatment": "Write off", "qty": 9}]
        got = ags.refresh(kept, [{"item": "A", "item_group": "G", "stock": 4, "aged_qty": 2, "oldest_days": 200}], TODAY)
        self.assertEqual(got[0]["qty"], 2)


class ActionsTest(unittest.TestCase):
    def setUp(self):
        ags.use_prefix("PP AGS")

    def review(self):
        return {"name": "AGS-1", "store": "Store A", "lines": [
            {"name": "l1", "item": "A", "treatment": "Transfer", "qty": 3, "to_store": "Store B", "act_by": "2026-12-30"},
            {"name": "l2", "item": "B", "treatment": "Transfer", "qty": 1, "to_store": "Store B", "act_by": "2026-12-30"},
            {"name": "l3", "item": "C", "treatment": "Write off", "qty": 2, "act_by": "2026-12-30"},
            {"name": "l4", "item": "D", "treatment": "Keep", "qty": 1}, {"name": "l5", "item": "E", "treatment": "", "qty": 1},
            {"name": "l6", "item": "F", "treatment": "Mark down", "qty": 0}]}

    def test_each_line_that_needs_doing_is_an_action_for_the_stores_reviewer(self):
        got = ags.actions_of(self.review(), "mgr@a")
        self.assertEqual([(a["item"], a["treatment"], a["action_owner"], a["workflow_state"]) for a in got],
                         [("A", "Transfer", "mgr@a", ags.A_OPEN), ("B", "Transfer", "mgr@a", ags.A_OPEN),
                          ("C", "Write off", "mgr@a", ags.A_OPEN)])

    def test_one_transfer_per_destination_and_one_write_off_left_as_drafts(self):
        acts = ags.actions_of(self.review(), "mgr@a")
        got = ags.drafts_of("Store A", "Co", "AGS-1", acts, "2026-12-16")
        self.assertEqual([(d, b["docstatus"], idx) for d, b, idx in got], [("Stock Entry", 0, [0, 1]), ("Stock Entry", 0, [2])])
        mr, se = got[0][1], got[1][1]
        self.assertEqual((mr["stock_entry_type"], [(i["item_code"], i["s_warehouse"], i["t_warehouse"]) for i in mr["items"]]),
                         ("Material Transfer", [("A", "Store A", "Store B"), ("B", "Store A", "Store B")]))
        self.assertEqual((se["stock_entry_type"], se["items"]), ("Material Issue", [{"item_code": "C", "qty": 2, "s_warehouse": "Store A"}]))


if __name__ == "__main__":
    unittest.main()
