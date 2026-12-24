"""S87's rules, each worked out by hand: which items the till is asked about, what its answer means, why a price is missing,
and which groups a till sells.

    python3 -m unittest discover -s samples/s87_missing_prices/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import msp  # noqa: E402

TODAY = "2026-12-24"
GROUPS = [{"name": "All", "lft": 1, "rgt": 10}, {"name": "Food", "lft": 2, "rgt": 5}, {"name": "Bread", "lft": 3, "rgt": 4},
          {"name": "Hardware", "lft": 6, "rgt": 7}]


def item(code="A", **kw):
    return {"name": code, "item_group": "Food", "stock_uom": "Nos", "sales_uom": None, "is_stock_item": 1, **kw}


def row(uom="Nos", pack=0, **kw):
    return {"item_code": "A", "uom": uom, "packing_unit": pack, **kw}


class RulesTest(unittest.TestCase):
    def test_a_row_one_unit_can_ring(self):
        boxed = item(sales_uom="Box")
        self.assertEqual([msp.usable(r, boxed) for r in (row(), row(""), row(None), row("Box"), row(pack=1), row("Case"), row(pack=6))],
                         [True, True, True, True, True, False, False])

    def test_the_rows_alone_are_sure_only_with_the_stock_units_price_and_no_pack_beside_it(self):
        boxed = item(sales_uom="Box")
        for rows, sure in (([row()], True), ([row("")], True), ([row("Box")], False), ([row(), row("Box", 6)], False), ([], False)):
            self.assertEqual(msp.sure(boxed, {"A": rows}), sure, rows)

    def test_what_the_tills_answer_means(self):
        a = item()
        self.assertIs(msp.missing(a, 0, set(), True, {}), True)
        self.assertIs(msp.missing(a, 5, set(), True, {}), False)
        self.assertIs(msp.missing(a, 0, {"A"}, True, {}), False)                       # free on purpose
        self.assertIs(msp.missing(a, None, set(), True, {}), None)                     # left out: not said
        # the till spoke of its walk-in customer's list: the rows of this one decide, whatever it gave
        self.assertIs(msp.missing(a, 8, set(), False, {}), True)
        self.assertIs(msp.missing(a, 8, set(), False, {"A": [row()]}), False)
        self.assertIs(msp.missing(a, 8, set(), False, {"A": [row("Case")]}), True)

    def test_why_the_first_that_fits(self):
        now, ended, later = {}, {"valid_upto": "2026-12-23"}, {"valid_from": "2026-12-25"}
        lot = {"batch_no": "L1"}
        for rows, why in (([], msp.NONE), ([ended], msp.DATES), ([later], msp.DATES), ([{**lot, **ended}], msp.NONE), ([lot], msp.LOTS),
                          ([lot, ended], msp.LOTS), ([lot, now], msp.UNIT), ([now, ended], msp.UNIT)):
            self.assertEqual(msp.why(rows, TODAY), why, rows)

    def test_a_price_is_valid_on_its_first_and_its_last_day_and_a_blank_is_no_limit(self):
        self.assertEqual([msp.valid(r, TODAY) for r in ({"valid_from": TODAY, "valid_upto": TODAY}, {"valid_from": None, "valid_upto": ""},
                                                        {"valid_from": "2026-12-25"}, {"valid_upto": "2026-12-23"})], [True, True, False, False])

    def test_a_till_sells_its_groups_and_those_under_them_and_one_that_names_none_sells_all(self):
        profiles = [{"name": "T2", "warehouse": "S1", "selling_price_list": "L"}, {"name": "T1", "warehouse": "S2", "selling_price_list": "L"},
                    {"name": "T3", "warehouse": "S3", "selling_price_list": "M"}, {"name": "T4", "warehouse": "S3", "selling_price_list": ""},
                    {"name": "T5", "warehouse": "S3", "selling_price_list": "M"}]
        got = msp.lists_of(profiles, [{"parent": "T2", "item_group": "Food"}, {"parent": "T3", "item_group": "Bread"},
                                      {"parent": "T5", "item_group": "Hardware"}], GROUPS)
        self.assertEqual(got, {"L": {"till": "T1", "stores": {"S1": {"Food", "Bread"}, "S2": None}},
                               "M": {"till": "T3", "stores": {"S3": {"Bread", "Hardware"}}}})       # two tills of one store: both ranges
        self.assertEqual(msp.ranges({"S1": {"Food"}, "S2": None, "S0": {"Food"}}), [(frozenset({"Food"}), ["S0", "S1"]), (None, ["S2"])])

    def test_what_is_asked_and_in_what_order(self):
        items = {i["name"]: i for i in (item("FEW"), item("MOST"), item("MUCH"), item("GONE"), item("SURE"), item("LISTED"), item("OTHER", item_group="Hardware"),
                                        item("DISH", is_stock_item=0))}
        rows = {"SURE": [row()], "LISTED": [row()]}
        stores = {"S1": {"Food"}, "S2": {"Food"}}
        held = {"FEW": (1, 2.0), "MOST": (2, 3.0), "MUCH": (1, 90.0)}
        got = msp.questions(items, rows, stores, {"FEW", "MOST", "MUCH", "SURE", "OTHER"}, held, {"LISTED", "NOT FOR SALE"})
        # the one listed first though priced and out of stock; the dish at two stores with no stock; then stores, then on hand
        self.assertEqual(got, ["LISTED", "MOST", "DISH", "MUCH", "FEW"])

    def test_the_night_starts_once_between_two_and_six(self):
        at = lambda h: datetime.datetime(2026, 12, 24, h, 5)  # noqa: E731
        self.assertEqual([msp.night_due(at(h), "2026-12-23 02:04:00") for h in (1, 2, 5, 6, 12)], [False, True, True, False, False])
        self.assertFalse(msp.night_due(at(3), "2026-12-24 02:04:00"))
        self.assertTrue(msp.night_due(at(2), ""))

    def test_a_list_not_reached_goes_first(self):
        self.assertEqual(msp.in_turn(["A", "B", "C"], [{"price_list": "C", "note": msp.NOT_CHECKED}, {"price_list": "B", "note": msp.FULL}]), ["C", "A", "B"])

    def test_the_link_fills_in_the_item_its_unit_and_the_list(self):
        self.assertEqual(msp.link(item("A&B 1/2"), "Shop & Go", []), "/app/item-price/new?item_code=A%26B%201%2F2&uom=Nos&price_list=Shop%20%26%20Go")

    def test_the_links_unit_is_the_one_whose_price_clears_the_line(self):
        boxed = item(sales_uom="Box")
        for rows, unit in (([], "Nos"), ([row("Case")], "Nos"), ([row("Box", 6)], "Nos"), ([row(), row("Box", 6)], "Box"), ([row(""), row("Box", 6)], "Box")):
            self.assertIn(f"&uom={unit}&", msp.link(boxed, "L", rows), rows)
        self.assertIn("&uom=Nos&", msp.link(item(), "L", [row()]))

    def test_a_read_by_name_stays_short_as_sent(self):
        import json
        import urllib.parse
        parts = msp.chunks([f"صنف {i}" for i in range(400)])
        self.assertEqual(sum(len(p) for p in parts), 400)
        self.assertLess(max(len(urllib.parse.quote_plus(json.dumps(p))) for p in parts), 2700)


if __name__ == "__main__":
    unittest.main()
