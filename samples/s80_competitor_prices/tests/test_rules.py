"""S80's pure core (``cpc.py``): their price as typed, the week, the device's stamp, the unit a tap rings, the figures a
check keeps, the newest check, the index rows and the one question the page asks."""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cpc  # noqa: E402


class RulesTest(unittest.TestCase):
    def test_their_price_as_typed(self):
        self.assertEqual([cpc.their_price(v) for v in ("19.99", " 19,99 ", "20", 7.5)], [19.99, 19.99, 20.0, 7.5])
        for bad in ("", "abc", "-1", "0", "1.2.3", "19.99 KES", None, True):
            with self.assertRaises(cpc.Refusal):
                cpc.their_price(bad)

    def test_the_week_is_its_monday(self):
        self.assertEqual(cpc.week_of(datetime.date(2026, 12, 20)), datetime.date(2026, 12, 14))
        self.assertEqual(cpc.week_of(datetime.date(2026, 12, 14)), datetime.date(2026, 12, 14))

    def test_the_devices_stamp_is_taken_within_a_week_and_never_ahead(self):
        now = datetime.datetime(2026, 12, 14, 10, 0)
        self.assertEqual(cpc.checked_at("2026-12-10T08:00:00", now), (datetime.datetime(2026, 12, 10, 8, 0), True))
        self.assertEqual(cpc.checked_at("2026-12-14T10:05:00", now), (now, True))       # a clock a little ahead
        zoned = datetime.datetime(2026, 12, 14, 10, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=3)))
        self.assertEqual(cpc.checked_at("2026-12-14T06:30:00Z", zoned), (datetime.datetime(2026, 12, 14, 9, 30), True))
        for stamp in ("2026-12-14T11:00:00", "2026-12-01T08:00:00", "nonsense", None):
            self.assertEqual(cpc.checked_at(stamp, now), (now, False))

    def test_the_unit_a_tap_rings(self):
        tea = {"stock_uom": "Nos", "sales_uom": "Pack", "uoms": [{"uom": "Nos", "conversion_factor": 1},
                                                                 {"uom": "Pack", "conversion_factor": 4}]}
        self.assertEqual(cpc.unit_of(tea), ("Pack", 4.0))
        self.assertEqual(cpc.unit_of(dict(tea, custom_is_weighted_item=1)), ("Nos", 1.0))
        self.assertEqual(cpc.unit_of(dict(tea, has_serial_no=1)), ("Nos", 1.0))
        self.assertEqual(cpc.unit_of(dict(tea, uoms=[])), ("Nos", 1.0))            # not in its own unit table
        self.assertEqual(cpc.unit_of({"stock_uom": "Kg", "sales_uom": ""}), ("Kg", 1.0))

    def test_the_figures_of_a_check(self):
        f = cpc.work_out(110, 120, 95, 1, promotion=False, not_stocked=False, taxes=(0, 0))
        self.assertEqual({k: f[k] for k in ("gap", "item_index", "our_margin", "margin_at_theirs", "counted",
                                            "dearer_here", "our_counted", "their_counted")},
                         {"gap": -10.0, "item_index": 109.1, "our_margin": 20.83, "margin_at_theirs": 13.64,
                          "counted": 1, "dearer_here": 1, "our_counted": 120.0, "their_counted": 110.0})
        promo = cpc.work_out(100, 120, 95, 1, promotion=True, not_stocked=False)
        self.assertEqual((promo["counted"], promo["gap"], promo["our_counted"]), (0, -20.0, 0))
        nocost = cpc.work_out(110, 120, 0, 1, promotion=False, not_stocked=False, taxes=(0, 0))
        self.assertEqual((nocost["cost"], nocost["our_margin"], nocost["margin_at_theirs"]), (0, None, None))
        noprice = cpc.work_out(110, 0, 95, 1, promotion=False, not_stocked=False)
        self.assertEqual((noprice["no_price"], noprice["counted"], noprice["item_index"]), (1, 0, 0))
        same = cpc.work_out(120, 120, 95, 1, promotion=False, not_stocked=False)
        self.assertEqual((same["same_price"], same["dearer_here"], same["cheaper_here"]), (1, 0, 0))

    def test_the_newest_check_counts(self):
        rows = [{"name": "CPC-1", "checked_at": "2026-12-14 09:00:00"}, {"name": "CPC-3", "checked_at": "2026-12-14 08:00:00"},
                {"name": "CPC-2", "checked_at": "2026-12-14 09:00:00"}]
        self.assertEqual(cpc.newest(rows), "CPC-2")
        self.assertIsNone(cpc.newest([]))

    def test_the_index_rows_of_a_week(self):
        g = [{"store": "S1", "competitor": "F", "currency": "KES", "counted": 2, "our_counted": 180, "their_counted": 176,
              "dearer_here": 1, "cheaper_here": 1, "same_price": 0, "their_promotion": 1, "not_stocked": 0, "no_price": 1},
             {"store": "S2", "competitor": "F", "currency": "KES", "counted": 1, "our_counted": 125, "their_counted": 125,
              "same_price": 1},
             {"store": "S3", "competitor": "F", "currency": "USD", "counted": 1, "our_counted": 2, "their_counted": 1}]
        rows = cpc.index_rows("2026-12-14", g)
        self.assertEqual(rows["2026-12-14 · S1 · F"]["price_index"], 102.3)
        kes = rows["2026-12-14 · Whole chain · F · KES"]
        self.assertEqual((kes["items_compared"], kes["our_total"], kes["their_total"], kes["price_index"], kes["store"]),
                         (3, 305.0, 301.0, 101.3, None))
        self.assertEqual(rows["2026-12-14 · Whole chain · F · USD"]["price_index"], 200.0)   # never mixed with KES
        self.assertEqual(len(rows), 5)
        self.assertEqual(cpc.index_key("w", "F", "", ""), "w · Whole chain · F")      # no trailing separator

    def test_a_row_is_written_only_when_a_figure_changed(self):
        new = cpc.index_rows("w", [{"store": "S", "competitor": "F", "counted": 1, "our_counted": 1, "their_counted": 2}])
        row = new["w · S · F"]
        self.assertFalse(cpc.changed(dict(row, price_index=50.0), row))
        self.assertTrue(cpc.changed(dict(row, their_total=2.5), row))

    def test_the_one_question_before_a_save(self):
        self.assertEqual(cpc.warning(1999, 19.99), "Check the price: 1,999.00 is more than double ours (19.99). Save anyway?")
        self.assertEqual(cpc.warning(5, 19.99), "Check the price: 5.00 is less than half ours (19.99). Save anyway?")
        self.assertEqual([cpc.warning(15, 19.99), cpc.warning(15, 0)], ["", ""])

    def test_the_names_follow_the_prefix(self):
        try:
            cpc.use_prefix("IVENDNEXT CPC")
            self.assertEqual((cpc.CHECK, cpc.INDEX, cpc.PRICING, cpc.APP_ID),
                             ("IVENDNEXT CPC Check", "IVENDNEXT CPC Index", "IVENDNEXT CPC Pricing", "ivendnext_cpc"))
        finally:
            cpc.use_prefix("PP CPC")


if __name__ == "__main__":
    unittest.main()
