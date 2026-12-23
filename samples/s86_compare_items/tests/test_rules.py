"""S86's pure core (``cmp.py``): the lines a retailer types, a variant and its template, the warranty, the unit, the units
on hand and the alternatives' order.

    python3 -m unittest discover -s samples/s86_compare_items/tests -p 'test_*.py'
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cmp  # noqa: E402


class RulesTest(unittest.TestCase):
    def test_a_line_is_a_name_a_colon_and_a_value(self):
        text = "Screen size: 6.1 in\r\nPorts: USB-C: 2\n\nWater resistant\nCharger in the box:\n: loose\n  Energy   class :  B "
        self.assertEqual(cmp.details(text), [("Screen size", "6.1 in"), ("Ports", "USB-C: 2"), ("Water resistant", "Yes"),
                                             ("Energy class", "B")])
        self.assertEqual(cmp.details(None), [])

    def test_two_cells_pasted_from_a_sheet_and_a_full_width_colon(self):
        self.assertEqual(cmp.details("Screen size\t6.1 in\nPorts\tUSB-C: 2\n屏幕尺寸：6.1 英寸"), [("Screen size", "6.1 in"), ("Ports", "USB-C: 2"), ("屏幕尺寸", "6.1 英寸")])

    def test_one_name_typed_twice_keeps_both_values(self):
        self.assertEqual(cmp.details("Port: USB-C\nPORT: HDMI\nport: HDMI"), [("Port", "USB-C, HDMI")])

    def test_a_variants_own_line_wins_over_its_templates(self):
        got = cmp.details_of("battery: 4,000 mAh\nStylus", "Screen size: 6.1 in\nBattery: 3,349 mAh", [])
        self.assertEqual(got, [("Screen size", "6.1 in"), ("battery", "4,000 mAh"), ("Stylus", "Yes")])

    def test_a_line_named_as_an_attribute_is_left_out(self):
        got = cmp.details_of("storage: 1 TB", "Storage : 128 GB\nBattery: 6 h", [("Storage", "256 GB")])
        self.assertEqual(got, [("Battery", "6 h")])

    def test_only_a_whole_number_of_days_is_a_warranty(self):
        self.assertEqual([cmp.warranty(v) for v in ("365", 730, " 90 ", "1 year", "0", "", None, "-5", "1.5", "²")],
                         [365, 730, 90, 0, 0, 0, 0, 0, 0, 0])

    def test_the_unit_is_the_one_a_tap_rings(self):
        pack = {"stock_uom": "Nos", "sales_uom": "Pack", "is_stock_item": 1}
        self.assertEqual(cmp.unit_of(pack, {"Nos", "Pack"}), "Pack")
        self.assertEqual(cmp.unit_of(pack, {"Nos"}), "Nos")                       # the item's own unit table lacks it
        self.assertEqual(cmp.unit_of(dict(pack, is_stock_item=0)), "Nos")         # a set
        self.assertEqual(cmp.unit_of(pack), "Pack")
        self.assertEqual(cmp.unit_of(dict(pack, has_serial_no=1)), "Nos")
        self.assertEqual(cmp.unit_of(dict(pack, custom_is_weighted_item=1)), "Nos")
        self.assertEqual(cmp.unit_of({"stock_uom": "Nos", "sales_uom": None}), "Nos")

    def test_on_hand_takes_off_what_was_sold_and_what_is_held(self):
        self.assertEqual(cmp.on_hand(5, 2, 1), 2)
        self.assertEqual(cmp.on_hand(1, 2, 0), 0)
        self.assertEqual(cmp.on_hand(2.3, 1.1, None), 1.2)

    def test_the_alternatives_in_the_tills_order(self):
        units = {"A": 1, "B": 5, "C": 5, "D": 9}
        self.assertEqual(cmp.closest({"A": 90, "B": 80, "C": 80, "D": 0}, units), ["A", "B", "C", "D"])
        self.assertEqual(cmp.closest({"A": 80, "B": 80}, units), ["B", "A"])

    def test_an_items_own_rows_else_its_templates(self):
        row = lambda a, b, m=0: {"item_code": a, "alternative_item_code": b, "custom_match_factor": m}  # noqa: E731
        own, back, top = [row("A", "B", 50)], [row("B", "A", 70), row("C", "A", 10)], [row("T", "Z", 99)]
        self.assertEqual(cmp.linked("A", own, back, top), {"B": 70, "C": 10})
        self.assertEqual(cmp.linked("A", [], [], top + [row("T", "A", 5)]), {"Z": 99})

    def test_every_word_typed_once(self):
        self.assertEqual(cmp.words("  galaxy 256  galaxy "), ["galaxy", "256"])
        self.assertIsNone(cmp.typed("a\x00b"))
        self.assertEqual(cmp.typed(" \u0dc1\u0dca\u200d\u0dbb\u0dd3 "), "\u0dc1\u0dca\u200d\u0dbb\u0dd3")      # a Sinhala name keeps its joiner
        self.assertIsNone(cmp.typed(" "))
        self.assertIsNone(cmp.typed("x" * 141))


if __name__ == "__main__":
    unittest.main()
