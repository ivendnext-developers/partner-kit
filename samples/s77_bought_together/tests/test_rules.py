"""S77's core rules (``btg.py``, no network): which items are main items, a basket counted once into its week, a
tally's top companions, the three bars, the open suggestions per item, and the companion rows the item is saved with.

    python3 -m unittest discover -s samples/s77_bought_together/tests -p 'test_*.py'
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import btg  # noqa: E402


def setUpModule():
    btg.use_prefix("PP BTG")


class MainItemsTest(unittest.TestCase):
    def test_a_ticked_group_and_every_group_under_it_hold_main_items(self):
        groups = [{"name": "All", "lft": 1, "rgt": 12, "pp_btg_main": 0},
                  {"name": "Garden", "lft": 2, "rgt": 7, "pp_btg_main": 1},
                  {"name": "Barbecues", "lft": 3, "rgt": 4, "pp_btg_main": 0},
                  {"name": "Charcoal", "lft": 5, "rgt": 6, "pp_btg_main": 0},
                  {"name": "Food", "lft": 8, "rgt": 11, "pp_btg_main": 0},
                  {"name": "Milk", "lft": 9, "rgt": 10, "pp_btg_main": 0}]
        self.assertEqual(btg.main_groups(groups), {"Garden", "Barbecues", "Charcoal"})
        self.assertEqual(btg.main_groups([dict(g, pp_btg_main=0) for g in groups]), set())

    def test_the_library_copys_field_starts_with_its_id(self):
        btg.use_prefix("IVENDNEXT BTG")
        try:
            self.assertEqual((btg.field("main"), btg.SUGGESTION, btg.ACCEPTED),
                             ("ivendnext_btg_main", "IVENDNEXT BTG Suggestion", "IVENDNEXT BTG Accepted"))
        finally:
            btg.use_prefix("PP BTG")


class CountTest(unittest.TestCase):
    def test_a_week_starts_on_monday(self):
        self.assertEqual([btg.week_of(d) for d in ("2026-12-14", "2026-12-16", "2026-12-20", "2026-12-21")],
                         ["2026-12-14", "2026-12-14", "2026-12-14", "2026-12-21"])

    def test_moments_compare_as_text_to_the_microsecond(self):
        self.assertEqual(btg.stamp("2026-12-16 10:00:00"), "2026-12-16 10:00:00.000000")
        self.assertLess(btg.stamp("2026-12-16 10:00:00"), btg.stamp("2026-12-16 10:00:00.5"))
        self.assertEqual(btg.stamp(None), "")

    def test_each_basket_counts_once_into_each_main_item_it_holds_and_its_week(self):
        rows = [{"name": "S1", "creation": "2026-12-15 10:00:00", "posting_date": "2026-12-15", "item_code": i}
                for i in ("GRILL", "COAL", "COAL", "TONGS")]
        rows += [{"name": "S2", "creation": "2026-12-22 10:00:00", "posting_date": "2026-12-22", "item_code": i}
                 for i in ("GRILL", "SMOKER", "COAL")]
        got = btg.count(btg.baskets_of(rows), {"GRILL", "SMOKER"}, {})
        self.assertEqual(got[("GRILL", "2026-12-14")], {"baskets": 1, "with": {"COAL": 1, "TONGS": 1}})
        self.assertEqual(got[("GRILL", "2026-12-21")], {"baskets": 1, "with": {"SMOKER": 1, "COAL": 1}})
        self.assertEqual(got[("SMOKER", "2026-12-21")], {"baskets": 1, "with": {"GRILL": 1, "COAL": 1}})
        self.assertEqual(len(got), 3)

    def test_a_basket_made_before_the_tallys_own_counted_up_to_is_left_out(self):
        rows = [{"name": n, "creation": c, "posting_date": "2026-12-15", "item_code": i}
                for n, c in (("S1", "2026-12-15 09:00:00"), ("S2", "2026-12-15 11:00:00")) for i in ("GRILL", "COAL")]
        got = btg.count(btg.baskets_of(rows), {"GRILL"}, {("GRILL", "2026-12-14"): "2026-12-15 10:00:00"})
        self.assertEqual(got[("GRILL", "2026-12-14")], {"baskets": 1, "with": {"COAL": 1}})

    def test_a_tally_keeps_its_most_bought_companions_ties_by_name(self):
        lines = [{"companion": "A", "together": 3}, {"companion": "B", "together": 1}]
        self.assertEqual(btg.merge(lines, {"B": 3, "C": 4, "D": 1}, top=3),
                         [{"companion": "B", "together": 4}, {"companion": "C", "together": 4},
                          {"companion": "A", "together": 3}])


class SuggestTest(unittest.TestCase):
    def setUp(self):
        btg.use_prefix("PP BTG")
        # 13 weeks of a grill: 40 baskets; coal in 20 of them, the bag in 38, tongs in 3, a cover in 12, a brush in 10,
        # a lighter in 6
        rows = [{"name": "T1", "main_item": "GRILL", "baskets": 25, "companion": c, "together": n}
                for c, n in (("COAL", 12), ("BAG", 24), ("TONGS", 2), ("COVER", 8), ("BRUSH", 6), ("LIGHTER", 6))]
        rows += [{"name": "T2", "main_item": "GRILL", "baskets": 15, "companion": c, "together": n}
                 for c, n in (("COAL", 8), ("BAG", 14), ("TONGS", 1), ("COVER", 4), ("BRUSH", 4))]
        self.f = btg.figures(rows)["GRILL"]
        # in all 1,000 baskets: the bag on 950 lines, coal 60, tongs 20, the cover 25, the brush 30, the lighter 20
        self.lines_of = {"BAG": 950, "COAL": 60, "TONGS": 20, "COVER": 25, "BRUSH": 30, "LIGHTER": 20}
        self.items = {c: {"name": c, "is_sales_item": 1} for c in self.lines_of}

    def test_a_tally_with_its_lines_comes_once_into_the_figures(self):
        self.assertEqual(self.f["baskets"], 40)
        self.assertEqual(self.f["with"]["COAL"], 20)

    def test_the_three_bars_and_the_bag_in_every_basket(self):
        m = {c: btg.measure(self.f, c, self.lines_of, 1000) for c in self.lines_of}
        self.assertEqual(m["COAL"], {"together": 20, "baskets": 40, "share": 50.0, "times": 8.33})
        self.assertTrue(btg.passes(m["COAL"]))
        self.assertFalse(btg.passes(m["BAG"]), m["BAG"])           # 95% of the grill's baskets, but 0.99 times
        self.assertFalse(btg.passes(m["TONGS"]), m["TONGS"])       # 3 baskets: fewer than 5
        self.assertEqual(btg.near(self.f), ["BAG", "BRUSH", "COAL", "COVER", "LIGHTER"])

    def test_at_most_three_open_the_most_bought_first(self):
        fresh, changes = btg.plan("GRILL", self.f, self.lines_of, 1000, [], set(), self.items)
        self.assertEqual([s["companion"] for s in fresh], ["COAL", "COVER", "BRUSH"])
        self.assertEqual(fresh[0], {"main_item": "GRILL", "companion": "COAL", "together": 20, "baskets": 40,
                                    "share": 50.0, "times": 8.33})
        self.assertEqual(changes, [])

    def test_never_one_on_the_item_one_suggested_before_or_one_the_till_will_not_offer(self):
        items = dict(self.items, BRUSH={"name": "BRUSH", "is_sales_item": 1, "custom_is_weighted_item": 1})
        existing = [{"name": "BTG-1", "companion": "COVER", "workflow_state": btg.REJECTED}]
        fresh, _ = btg.plan("GRILL", self.f, self.lines_of, 1000, existing, {"COAL"}, items)
        self.assertEqual([s["companion"] for s in fresh], ["LIGHTER"])

    def test_one_at_a_step_the_retailer_added_is_left_alone_and_never_suggested_again(self):
        waiting = [{"name": "BTG-1", "companion": "COAL", "workflow_state": "Area manager checked", "together": 1}]
        fresh, changes = btg.plan("GRILL", self.f, self.lines_of, 1000, waiting, set(), self.items)
        self.assertNotIn("COAL", [s["companion"] for s in fresh])
        self.assertEqual(changes, [])

    def test_an_open_one_takes_a_place_and_its_figures_are_kept_current(self):
        existing = [{"name": "BTG-1", "companion": "COVER", "workflow_state": btg.SUGGESTED, "together": 9,
                     "baskets": 40, "share": 22.5, "times": 7.2},
                    {"name": "BTG-2", "companion": "BRUSH", "workflow_state": btg.SUGGESTED, "together": 10,
                     "baskets": 40, "share": 25.0, "times": 8.33}]
        fresh, changes = btg.plan("GRILL", self.f, self.lines_of, 1000, existing, set(), self.items)
        self.assertEqual([s["companion"] for s in fresh], ["COAL"])
        self.assertEqual(changes, [("BTG-1", {"together": 12, "share": 30.0, "times": 12.0})])


class WhyNotTest(unittest.TestCase):
    def test_the_tills_refusals_in_words(self):
        self.assertEqual(btg.why_not({"is_sales_item": 1}), "")
        self.assertEqual(btg.why_not(None), "The companion is no longer an item in iVendNext.")
        self.assertEqual(btg.why_not({"is_sales_item": 1, "disabled": 1}),
                         "The till does not offer it as a companion: it is disabled.")
        self.assertEqual(btg.why_not({"is_sales_item": 0}),
                         "The till does not offer it as a companion: it is not a sales item.")
        for key in ("has_variants", "custom_is_gift_card", "has_serial_no", "has_batch_no", "custom_is_weighted_item",
                    "custom_is_product_bundle"):
            self.assertTrue(btg.why_not({"is_sales_item": 1, key: 1}), key)


class AdditionsTest(unittest.TestCase):
    def test_the_rows_there_are_sent_back_as_they_were_and_the_new_one_after_them(self):
        rows = [{"name": "r1", "item_code": "LIGHTER", "qty": 2, "price_type": "Amount", "price": 3, "idx": 1},
                {"name": "r2", "item_code": "APRON", "custom_mpos_option_group": "Size", "idx": 2}]
        accepted = [{"name": "BTG-1", "companion": "COAL"}, {"name": "BTG-2", "companion": "LIGHTER"},
                    {"name": "BTG-3", "companion": "BAG"}]
        items = {"COAL": {"is_sales_item": 1}, "LIGHTER": {"is_sales_item": 1}, "BAG": {"is_sales_item": 1, "disabled": 1}}
        new, offered, refused = btg.additions(rows, accepted, items)
        self.assertEqual(new, rows + [{"item_code": "COAL", "qty": 1, "price_type": "System Generated",
                                       "auto_add_to_transaction": 0}])
        self.assertEqual([s["name"] for s in offered], ["BTG-1", "BTG-2"])
        self.assertEqual(refused, [(accepted[2], "The till does not offer it as a companion: it is disabled.")])

    def test_nothing_new_saves_nothing(self):
        new, offered, refused = btg.additions([{"item_code": "COAL"}], [{"name": "BTG-1", "companion": "COAL"}],
                                              {"COAL": {"is_sales_item": 1}})
        self.assertEqual((new, len(offered), refused), (None, 1, []))


if __name__ == "__main__":
    unittest.main()
