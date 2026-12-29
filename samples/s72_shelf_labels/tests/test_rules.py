"""S72's rules (the pure core, ``slp.py``): which stores, which price list and format, what counts as a change, the price
on a label, the barcode and the list.

    python3 -m unittest discover -s samples/s72_shelf_labels/tests -p 'test_*.py'
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import unittest
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import slp  # noqa: E402

NOW = datetime.datetime(2026, 12, 15, 9, 0, 0)
TODAY = NOW.date()
LAST = datetime.datetime(2026, 12, 14, 18, 0, 0)          # the store's last list: yesterday evening


def row(item="A", uom="Nos", rate=10, frm=None, upto=None, modified="2026-12-01 08:00:00", **more):
    return dict({"item_code": item, "uom": uom, "price_list_rate": rate, "valid_from": frm, "valid_upto": upto,
                 "modified": modified}, **more)


class StoreTest(unittest.TestCase):
    def test_a_store_sells_from_its_profiles_list_and_the_warehouses_own_wins_when_a_profile_uses_it(self):
        store = {"name": "S1", "custom_selling_price_list": "Store 1 List"}
        profiles = [{"name": "Till B", "warehouse": "S1", "selling_price_list": "Store 1 List"},
                    {"name": "Till A", "warehouse": "S1", "selling_price_list": "Standard Selling"},
                    {"name": "Till X", "warehouse": "S2", "selling_price_list": "Other"}]
        self.assertEqual(slp.store_list(store, profiles), ("Store 1 List", "Till B"))
        store["custom_selling_price_list"] = "Not Used"
        self.assertEqual(slp.store_list(store, profiles), ("Standard Selling", "Till A"))

    def test_a_disabled_profile_is_not_the_stores_and_with_no_profile_the_warehouses_list_has_no_till(self):
        store = {"name": "S1", "custom_selling_price_list": "Store 1 List"}
        profiles = [{"name": "Till", "warehouse": "S1", "selling_price_list": "Other", "disabled": 1}]
        self.assertEqual(slp.store_list(store, profiles), ("Store 1 List", ""))

    def test_the_handhelds_format_wins_else_the_only_item_format_else_none(self):
        formats = [{"name": "Shelf 40x30", "label_type": "Item"}]
        self.assertEqual(slp.label_format({"name": "S", slp.HH_FORMAT: "Peg 30x20"}, formats), "Peg 30x20")
        self.assertEqual(slp.label_format({"name": "S"}, formats), "Shelf 40x30")
        self.assertEqual(slp.label_format({"name": "S"}, formats + [{"name": "Peg", "label_type": "Item"}]), "")
        self.assertEqual(slp.label_format({"name": "S"}, []), "")

    def test_a_store_is_marked_retail_or_sold_from_by_a_profile_and_not_disabled(self):
        got = slp.stores([{"name": "S1", "custom_is_retail_store": 1}, {"name": "DC", "custom_is_retail_store": 0},
                          {"name": "Old", "custom_is_retail_store": 1, "disabled": 1}, {"name": "S2"}, {"name": "S3"}],
                         [{"name": "Till 2", "warehouse": "S2"}, {"name": "Till 3", "warehouse": "S3", "disabled": 1}], [])
        self.assertEqual([s["name"] for s in got], ["S1", "S2"])

    def test_the_apps_own_format_wins_over_the_handhelds(self):
        store = {"name": "S", slp.FORMAT_FIELD: "Shelf 60x40", slp.HH_FORMAT: "Peg 30x20"}
        self.assertEqual(slp.label_format(store, []), "Shelf 60x40")


class ChangeTest(unittest.TestCase):
    def test_a_row_changed_since_the_last_list_counts(self):
        self.assertEqual(slp.changes_for([row(modified="2026-12-15 08:10:00.123456")], LAST, TODAY), {("A", "Nos")})
        self.assertEqual(slp.changes_for([row(modified="2026-12-14 17:57:59")], LAST, TODAY), set())

    def test_a_dated_row_counts_on_its_first_day_and_not_before(self):
        rows = [row(frm="2026-12-15"), row("B", frm="2026-12-16", modified="2026-12-15 08:00:00")]
        self.assertEqual(slp.changes_for(rows, LAST, TODAY), {("A", "Nos")})
        later = slp.changes_for(rows, datetime.datetime(2026, 12, 15, 18, 0), datetime.date(2026, 12, 16))
        self.assertEqual(later, {("B", "Nos")})

    def test_a_row_that_ended_yesterday_counts_and_one_ending_today_does_not_yet(self):
        rows = [row(upto="2026-12-14"), row("B", upto="2026-12-15")]
        self.assertEqual(slp.changes_for(rows, LAST, TODAY), {("A", "Nos")})

    def test_a_dated_row_already_listed_today_does_not_count_again(self):
        listed_today = datetime.datetime(2026, 12, 15, 0, 30)
        self.assertEqual(slp.changes_for([row(frm="2026-12-15"), row("B", upto="2026-12-14")], listed_today, TODAY),
                         set())

    def test_a_store_with_no_list_looks_back_a_day(self):
        self.assertEqual(slp.since_of(None, NOW), NOW - datetime.timedelta(days=1))
        self.assertEqual(slp.since_of("2026-12-14 18:00:00.000000", NOW), LAST)

    def test_a_store_that_moves_looks_at_every_price_in_force_that_is_not_the_same_on_both_lists(self):
        was = [row(), row("B"), row("GONE"), row("ENDED", rate=7), row("ENDED", rate=6, frm="2026-12-02", upto="2026-12-14"), row("PACK", uom="Case", rate=33)]
        now = [row(), row("B", rate=11), row("CAME"), row("ENDED", rate=7), row("A", rate=12, frm="2026-12-16"),
               row("PACK", uom="Case", rate=33), row("PACK", uom="Case", rate=29, packing_unit=5, frm="2026-12-10")]
        self.assertEqual(slp.moved(was, now, TODAY), {("B", "Nos"), ("GONE", "Nos"), ("CAME", "Nos")})


class PriceTest(unittest.TestCase):
    ITEM = {"name": "A", "stock_uom": "Nos", "sales_uom": None, "item_name": "Apple juice 1L"}

    def test_the_unit_a_tap_rings_is_the_sales_unit_the_till_sells_in_else_the_stock_unit(self):
        box, sized = dict(self.ITEM, sales_uom="Box"), {("A", "Box"): 6}
        self.assertEqual(slp.tap_unit(box, sized), "Box")
        self.assertEqual(slp.tap_unit(box, {}), "Nos")                       # not in the item's own unit table
        self.assertEqual(slp.tap_unit(dict(box, has_serial_no=1), sized), "Nos")
        self.assertEqual(slp.tap_unit(dict(box, custom_is_weighted_item=1), sized), "Nos")
        self.assertEqual(slp.tap_unit(self.ITEM, {}), "Nos")
        rows = slp.by_item([row(uom="Box", rate=22), row(rate=4)])
        self.assertEqual(slp.price_of(box, "Box", {"A": 21}, rows, sized, TODAY), 21)      # the till's own answer
        self.assertEqual(slp.price_of(box, "Nos", {"A": 21}, rows, sized, TODAY), 4)      # never a box's price on a unit
        self.assertFalse(slp.rung(box, "", sized))                           # a row with no unit is the stock unit's

    def test_the_tap_unit_takes_the_tills_own_price_and_zero_there_is_no_price(self):
        rows = slp.by_item([row(rate=9)])
        self.assertEqual(slp.price_of(self.ITEM, "Nos", {"A": 2.49}, rows, {}, TODAY), 2.49)
        self.assertIsNone(slp.price_of(self.ITEM, "Nos", {"A": 0}, rows, {}, TODAY))

    def test_another_unit_takes_the_newest_row_in_force_today(self):
        item = dict(self.ITEM, sales_uom="Box")
        rows = slp.by_item([row(uom="Box", rate=20, frm="2026-12-01"), row(uom="Box", rate=22, frm="2026-12-10"),
                            row(uom="Box", rate=25, frm="2026-12-16"), row(uom="Box", rate=19, upto="2026-12-14"),
                            row(uom="Box", rate=30, frm="2026-12-11", upto="2026-12-14")])
        self.assertEqual(slp.price_of(item, "Box", {"A": 2.49}, rows, {}, TODAY), 22)

    def test_a_row_with_no_unit_prices_any_unit_and_the_units_own_row_wins(self):
        item = dict(self.ITEM, sales_uom="Box")
        self.assertEqual(slp.price_of(item, "Box", {}, slp.by_item([row(uom="", rate=18)]), {}, TODAY), 18)
        both = slp.by_item([row(uom="", rate=18), row(uom="Box", rate=21)])
        self.assertEqual(slp.price_of(item, "Box", {}, both, {}, TODAY), 21)

    def test_a_box_with_no_price_of_its_own_rings_the_unit_price_times_its_size(self):
        item = dict(self.ITEM, sales_uom="Box")
        rows = slp.by_item([row(uom="Nos", rate=2.5), row(uom="Box", rate=12, upto="2026-12-14")])   # the offer ended
        self.assertEqual(slp.price_of(item, "Box", {}, rows, {("A", "Box"): 6}, TODAY), 15.0)
        self.assertIsNone(slp.price_of(item, "Box", {}, rows, {}, TODAY))

    def test_a_variant_with_no_row_of_its_own_takes_its_templates(self):
        variant = {"name": "SHIRT-RED", "stock_uom": "Nos", "sales_uom": "Pack", "variant_of": "SHIRT"}
        rows = slp.by_item([row("SHIRT", uom="Pack", rate=40)])
        self.assertEqual(slp.price_of(variant, "Pack", {}, rows, {}, TODAY), 40)
        self.assertEqual(slp.with_variants({("SHIRT", "Pack")}, {"SHIRT": ["SHIRT-RED", "SHIRT-BLUE"]}),
                         {("SHIRT", "Pack"), ("SHIRT-RED", "Pack"), ("SHIRT-BLUE", "Pack")})

    def test_the_barcode_for_the_unit_else_the_one_with_no_unit(self):
        codes = slp.by_item([{"parent": "A", "barcode": "111", "uom": ""}, {"parent": "A", "barcode": "222", "uom": "Box"},
                             {"parent": "B", "barcode": "333", "uom": ""}], "parent")
        self.assertEqual(slp.barcode_of(codes, "A", "Box"), "222")
        self.assertEqual(slp.barcode_of(codes, "A", "Nos"), "111")
        self.assertEqual(slp.barcode_of(codes, "C", "Nos"), "")


class ListTest(unittest.TestCase):
    def test_one_row_an_item_the_store_stocks_with_a_price_today(self):
        items = {"A": {"name": "A", "stock_uom": "Nos", "item_name": "Apple juice 1L"},
                 "B": {"name": "B", "stock_uom": "Nos", "item_name": "Bread"},
                 "C": {"name": "C", "stock_uom": "Nos", "item_name": "Gone", "disabled": 1},
                 "D": {"name": "D", "stock_uom": "Nos", "item_name": "No price"},
                 "T": {"name": "T", "stock_uom": "Nos", "item_name": "A template", "has_variants": 1}}
        rows = slp.label_rows({("A", "Nos"), ("A", ""), ("B", "Nos"), ("C", "Nos"), ("D", "Nos"), ("E", "Nos"),
                               ("T", "Nos")}, items, {"A", "C", "D", "E", "T"},
                              {"A": 2.49, "B": 1.10, "C": 1, "D": 0, "T": 5}, {},
                              slp.by_item([{"parent": "A", "barcode": "5000", "uom": ""}], "parent"), {}, TODAY)
        self.assertEqual(rows, [{"item": "A", "description": "Apple juice 1L", "uom": "Nos", "quantity_to_print": 1,
                                 "price": 2.49, "bar_code": "5000"}])

    def test_what_the_last_list_holds_at_the_same_price_is_not_listed_again(self):
        items = {"A": {"name": "A", "stock_uom": "Nos", "item_name": "Apple"},
                 "B": {"name": "B", "stock_uom": "Nos", "item_name": "Bread"}}
        held = slp.held([{"item": "A", "uom": "Nos", "price": 2.49}, {"item": "B", "uom": "Nos", "price": 1.00}])
        rows = slp.label_rows({("A", "Nos"), ("B", "Nos")}, items, {"A", "B"}, {"A": 2.49, "B": 1.10}, {}, {}, {},
                              TODAY, held)
        self.assertEqual([(r["item"], r["price"]) for r in rows], [("B", 1.1)])

    def test_a_change_saved_just_before_the_last_mark_is_read_again(self):
        mark = datetime.datetime(2026, 12, 15, 9, 0, 0)
        self.assertEqual(slp.changes_for([row(modified="2026-12-15 08:59:30")], mark, TODAY), {("A", "Nos")})
        self.assertEqual(slp.changes_for([row(modified="2026-12-15 08:55:00")], mark, TODAY), set())

    def test_the_list_carries_the_store_its_format_and_its_mark(self):
        body = slp.new_list({"name": "S1", "format": "Shelf", "price_list": "Retail"}, [{"item": "A"}], NOW)
        self.assertEqual((body["warehouse"], body["format"], body["source"], body[slp.FIELD], body[slp.ROWS]),
                         ("S1", "Shelf", "None", "2026-12-15 09:00:00.000000", [{"item": "A"}]))

    def test_the_library_copy_names_its_field_from_its_prefix(self):
        try:
            slp.use_prefix("IVENDNEXT SLP")
            self.assertEqual((slp.FIELD, slp.LABELS, slp.INTEGRATION),
                             ("ivendnext_slp_changes_to", "IVENDNEXT SLP Labels", "IVENDNEXT SLP Integration"))
        finally:
            slp.use_prefix("PP SLP")

    def test_a_long_in_list_is_cut_by_bytes_and_by_count(self):
        codes = [f"ITEM-{i:05d}" for i in range(1200)]
        parts = slp.chunks(codes, slp.PRICES_MAX)
        self.assertEqual(sum(parts, []), codes)
        self.assertTrue(all(len(p) <= slp.PRICES_MAX and len(urllib.parse.quote_plus(json.dumps(p))) <= slp.CHUNK_BYTES + 6
                            for p in parts))
        short = slp.chunks([f"{i:03d}" for i in range(999)])      # a short code costs its quotes and comma as sent
        self.assertLessEqual(max(len(urllib.parse.quote_plus(json.dumps(p))) for p in short), slp.CHUNK_BYTES + 6)
        body = slp.chunks(codes, slp.PRICES_MAX, by_bytes=False)      # a POST body: by count only
        self.assertEqual([len(p) for p in body], [500, 500, 200])


if __name__ == "__main__":
    unittest.main()
