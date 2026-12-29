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

    def test_what_customers_have_ordered_is_not_offered_and_newer_stock_serves_them_first(self):
        runs = {90: [row("GRILL", "G", 2, 2, 400), row("LAMP", "G", 10, 10, 300), row("RUG", "G", 10, 6, 200), row("VASE", "G", 10, 10, 150)]}
        got = ags.candidates(runs, {"G": 90}, set(), {"VASE": 3}, {"GRILL": 2, "LAMP": 3, "RUG": 2, "VASE": 2})
        # both grills are ordered; 7 of 10 lamps are free; the rugs' 4 newer ones serve the 2 ordered; 3 vases are on a draft and 2 ordered
        self.assertEqual({c["item"]: (c["stock"], c["aged_qty"]) for c in got}, {"LAMP": (10, 7), "RUG": (10, 6), "VASE": (10, 5)})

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
        got = ags.actions_of(self.review(), "mgr@a")[0]
        self.assertEqual([(a["item"], a["treatment"], a["action_owner"], a["workflow_state"]) for a in got],
                         [("A", "Transfer", "mgr@a", ags.A_OPEN), ("B", "Transfer", "mgr@a", ags.A_OPEN),
                          ("C", "Write off", "mgr@a", ags.A_OPEN)])

    def test_one_transfer_per_destination_and_one_write_off_left_as_drafts(self):
        acts = ags.actions_of(self.review(), "mgr@a")[0]
        got = ags.drafts_of("Store A", "Co", "AGS-1", acts, "2026-12-16")
        self.assertEqual([(d, b["docstatus"], idx) for d, b, idx in got], [("Stock Entry", 0, [0, 1]), ("Stock Entry", 0, [2])])
        mr, se = got[0][1], got[1][1]
        self.assertEqual((mr["stock_entry_type"], [(i["item_code"], i["s_warehouse"], i["t_warehouse"]) for i in mr["items"]]),
                         ("Material Transfer", [("A", "Store A", "Store B"), ("B", "Store A", "Store B")]))
        self.assertEqual((se["stock_entry_type"], se["items"]), ("Material Issue", [{"item_code": "C", "qty": 2, "s_warehouse": "Store A"}]))



class ShareTest(unittest.TestCase):
    """The room worked out by hand: what a store sold in the group's days, less what it holds and what is promised to it."""

    def setUp(self):
        ags.use_prefix("PP AGS")
        self.sold = {90: {("SHIRT", "B"): 50, ("SHIRT", "E"): 20, ("SHIRT", "A"): 70}}
        self.held = {("SHIRT", "B"): 5, ("SHIRT", "E"): 0, ("SHIRT", "A"): 90}          # A sells the most and is full
        self.of, self.most, self.taken = {s: "Co" for s in "ABCDE"}, {}, {}

    def line(self, aged, oldest, **more):
        return dict({"item": "SHIRT", "item_group": "G", "aged_qty": aged, "oldest_days": oldest}, **more)

    def share(self, *wants):
        wants = [(w[0], "Co", w[1]) if len(w) == 2 else w for w in wants]
        ags.share(wants, {"G": 180}, self.sold, self.held, self.most, self.of, self.taken)
        return [(w[2]["suggested_store"], w[2]["sold_there"], w[2]["could_send"]) for w in wants]

    def test_one_stores_room_is_given_once_the_oldest_stock_first_then_the_next_best_then_none(self):
        # B has room for 50 - 5 = 45 and E for 20. D (400 days) sends 30 to B; C (300) finds 15 left there; A (200) goes to E; X finds none
        got = self.share(("A", self.line(60, 200)), ("C", self.line(60, 300)), ("D", self.line(30, 400)), ("X", self.line(5, 100)))
        self.assertEqual(got, [("E", 20, 20), ("B", 50, 15), ("B", 50, 30), (None, None, None)])

    def test_never_its_own_store_nor_one_of_another_company_nor_a_warehouse_that_is_no_store(self):
        self.assertEqual(self.share(("A", self.line(9, 200))), [("B", 50, 9)])            # A sold the most: it is not told to send to itself
        self.of["B"] = "Other Co"
        self.assertEqual(self.share(("A", self.line(9, 200))), [("E", 20, 9)])
        del self.of["E"]                                                                  # the web orders' warehouse
        self.assertEqual(self.share(("A", self.line(9, 200))), [(None, None, None)])

    def test_two_stores_that_sell_what_they_have_are_not_told_to_swap(self):
        self.sold = {90: {("SHIRT", "B"): 20, ("SHIRT", "E"): 18}}
        self.held = {("SHIRT", "B"): 5, ("SHIRT", "E"): 4}
        self.assertEqual(self.share(("B", self.line(5, 200)), ("E", self.line(4, 200))), [(None, None, None)] * 2)
        self.assertEqual(self.share(("C", self.line(60, 200))), [("B", 20, 15)])

    def test_the_stores_maximum_and_what_is_promised_come_off_its_room(self):
        self.most[("SHIRT", "B")] = 25                                                    # 25 - 5 = 20
        self.taken[("SHIRT", "B")] = 12
        self.assertEqual(self.share(("C", self.line(60, 200))), [("B", 50, 8)])

    def test_a_tie_goes_to_the_store_holding_less_then_by_name_and_a_part_of_a_unit_is_not_sent(self):
        self.sold = {90: {("SHIRT", "B"): 20.6, ("SHIRT", "E"): 20.6, ("SHIRT", "D"): 20.6}}
        self.held = {("SHIRT", "B"): 5, ("SHIRT", "D"): 1, ("SHIRT", "E"): 1}
        self.assertEqual(self.share(("C", self.line(60, 200))), [("D", 20.6, 19)])

    def test_a_line_that_names_its_store_is_offered_that_store_alone(self):
        self.assertEqual(self.share(("C", self.line(60, 200, to_store="E"))), [("E", 20, 20)])
        self.assertEqual(self.share(("C", self.line(60, 200, to_store="D"))), [(None, None, None)])

    def test_sales_are_counted_over_the_groups_days_at_most_ninety(self):
        self.assertEqual([ags.counted(d) for d in (30, 90, 180)], [30, 90, 90])


class BlankTest(unittest.TestCase):
    def setUp(self):
        ags.use_prefix("PP AGS")

    def got(self, **line):
        return ags.filled(dict({"treatment": "Transfer", "aged_qty": 60, "suggested_store": "B", "could_send": 12}, **line))

    def test_a_blank_quantity_is_what_the_suggested_store_could_take_else_all_of_the_old_stock(self):
        self.assertEqual(self.got(), ("B", 12))
        self.assertEqual(self.got(to_store="B"), ("B", 12))                               # the suggested store typed by hand
        self.assertEqual(self.got(to_store="E"), ("E", 60))
        self.assertEqual(self.got(treatment="Mark down"), ("", 60))
        self.assertEqual((self.got(qty=7), self.got(to_store="E", qty=7)), (("B", 7), ("E", 7)))
        self.assertEqual(self.got(aged_qty=8), ("B", 8))                                  # some was sold since the line was marked

    def test_a_draft_is_for_no_more_than_is_there_and_with_none_left_there_is_no_action(self):
        review = {"name": "AGS-1", "store": "A", "lines": [
            {"name": "l1", "item": "I1", "treatment": "Transfer", "aged_qty": 60, "qty": 30, "to_store": "B"},
            {"name": "l2", "item": "I2", "treatment": "Write off", "aged_qty": 4},
            {"name": "l3", "item": "I3", "treatment": "Transfer", "aged_qty": 9, "suggested_store": "B", "could_send": 5},
            {"name": "l4", "item": "I4", "treatment": "Mark down", "aged_qty": 6}]}
        acts, gone = ags.actions_of(review, "m", blanks=True, stock={"I1": 22, "I2": -3, "I3": 8}, day="24 Dec 2026")
        self.assertEqual([(a["item"], a["qty"], a["to_store"], a["note"]) for a in acts],
                         [("I1", 22, "B", "30 approved, 22 in stock on 24 Dec 2026."), ("I3", 5, "B", ""), ("I4", 6, "", "")])
        self.assertEqual(gone, {"l2": "None left on 24 Dec 2026."})

    def test_a_draft_leaves_what_customers_have_ordered_on_the_shelf_and_says_so(self):
        review = {"name": "AGS-1", "store": "A", "lines": [
            {"name": "l1", "item": "I1", "treatment": "Transfer", "aged_qty": 10, "qty": 10, "to_store": "B"},
            {"name": "l2", "item": "I2", "treatment": "Write off", "aged_qty": 2},
            {"name": "l3", "item": "I3", "treatment": "Write off", "aged_qty": 4},
            {"name": "l4", "item": "I4", "treatment": "Transfer", "aged_qty": 9, "qty": 9, "to_store": "B"}]}
        acts, gone = ags.actions_of(review, "m", blanks=True, stock={"I1": 10, "I2": 2, "I3": 9, "I4": 9}, day="24 Dec 2026", going={"I4": 3},
                                    ordered={"I1": 3, "I2": 2, "I3": 5, "I4": 1})
        self.assertEqual([(a["item"], a["qty"], a["note"]) for a in acts], [
            ("I1", 7, "10 approved, 7 in stock on 24 Dec 2026 besides what customers have ordered."), ("I3", 4, ""),
            ("I4", 5, "9 approved, 5 in stock on 24 Dec 2026 besides what another draft takes and what customers have ordered.")])
        self.assertEqual(gone, {"l2": "None left on 24 Dec 2026 besides what customers have ordered."})

    def test_a_line_approved_after_its_date_is_due_a_fortnight_from_that_day(self):
        lines = [{"treatment": "Transfer", "act_by": "2026-12-15"}, {"treatment": "Keep", "act_by": "2026-12-28"}, {"treatment": "Mark down", "act_by": "2026-12-29"},
                 {"treatment": "Write off", "act_by": None}, {"treatment": "", "act_by": "2026-12-01"}]
        self.assertTrue(ags.due_again(lines, datetime.date(2026, 12, 29)))
        self.assertEqual([ln["act_by"] for ln in lines], ["2027-01-12", "2027-01-12", "2026-12-29", None, "2026-12-01"])
        self.assertFalse(ags.due_again(lines, datetime.date(2026, 12, 29)))

    def test_whoever_submits_a_draft_is_told_to_check_the_shelf_first(self):
        a = {"treatment": "Transfer", "qty": 5, "item": "I", "store": "A", "to_store": "B"}
        self.assertIn("checks the quantity on the shelf, then submits", ags.subject(a))
        self.assertIn("check the quantity on the shelf, then submit", ags.subject(dict(a, treatment="Write off", to_store="")))
        self.assertNotIn("submit", ags.subject(dict(a, treatment="Mark down", to_store="")))
        self.assertIn("no draft could be made, so do it the usual way", ags.subject(a, drafted=False))


class FirstNightTest(unittest.TestCase):
    """The night after the update: the quantities 0.1.0 wrote itself are cleared once, a manager's own kept."""

    def refresh(self, first, **old):
        kept = [dict({"name": "r1", "item": "A", "aged_qty": 60, "stock": 80}, **old)]
        return ags.refresh(kept, [{"item": "A", "item_group": "G", "stock": 80, "aged_qty": 61, "oldest_days": 200}], TODAY, True, first)[0]

    def test_a_line_not_decided_and_a_transfer_of_all_the_old_stock_lose_their_quantity_once(self):
        self.assertEqual(self.refresh(True, treatment="", qty=60)["qty"], 0)
        self.assertEqual(self.refresh(True, treatment="Transfer", to_store="B", qty=60)["qty"], 0)
        self.assertEqual(self.refresh(False, treatment="Transfer", to_store="B", qty=60)["qty"], 60)     # the manager's own by now

    def test_a_managers_own_figure_and_another_treatment_stay(self):
        self.assertEqual(self.refresh(True, treatment="Transfer", to_store="B", qty=25)["qty"], 25)
        self.assertEqual(self.refresh(True, treatment="Write off", qty=60)["qty"], 60)


if __name__ == "__main__":
    unittest.main()
