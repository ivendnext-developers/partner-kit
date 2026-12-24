"""S87's service against a stand-in retailer, each case worked out by hand: the night's check, what takes a line away and what
never does, the hour's look, a run that stops early, a full list, both releases' answers for a walk-in customer on another list.

    python3 -m unittest discover -s samples/s87_missing_prices/tests -p 'test_*.py'
"""

import datetime
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakeshop import Shop, app, msp  # noqa: E402

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
BAKERY, CENTRAL = "Bakery list", "Central list"


class Case(unittest.TestCase):
    def setUp(self):
        app.PAGE = 5000
        msp.LINES_MAX = 500
        self.at = datetime.datetime(2026, 12, 24, 2, 10, tzinfo=IST)
        self.tick = 0.0
        self.shop = Shop(lambda: self.at.date().isoformat())
        self.svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=self.shop, now=lambda: self.at.timestamp(),
                               clock=lambda: self.tick)
        for g in (("All", 1, 10), ("Food", 2, 5), ("Bread", 3, 4), ("Hardware", 6, 7)):
            self.shop.group(*g)
        self.shop.till("T1", "S1", CENTRAL)                    # sells everything
        self.shop.till("T2", "S2", CENTRAL, "Food")            # food and bread
        self.shop.till("T3", "S3", BAKERY, "Bread")
        self.shop.item("LOAF", "Bread")
        self.shop.stock("S1", "LOAF", 5)
        self.shop.stock("S2", "LOAF", 7)

    def go(self, day=None, hour=None):
        if day or hour is not None:
            self.at = self.at.replace(day=day or self.at.day, hour=self.at.hour if hour is None else hour)
        return self.svc.pass_site(self.shop, self.tick + 900 - app.KEEP_S)

    def said(self, price_list=CENTRAL):
        return {c: (d["why"], d["stores"], d["on_hand"]) for (p, c), d in self.shop.lines(price_list).items()}


class NightTest(Case):
    def test_an_item_with_no_price_is_listed_once_with_its_stores_and_stock(self):
        self.go()
        self.assertEqual(self.said(), {"LOAF": (msp.NONE, 2, 12)})
        self.assertEqual(self.shop.lines(CENTRAL)[CENTRAL, "LOAF"]["add_the_price"], "/app/item-price/new?item_code=LOAF&price_list=Central%20list")
        self.go(hour=3)
        self.assertEqual(len(self.shop.checks()), 1)           # once a night, however many calls the night has
        self.go(day=25, hour=2)
        self.assertEqual((len(self.shop.lines(CENTRAL)), [c["new_lines"] for c in self.shop.checks()]), (1, [1, 0]))

    def test_the_check_record(self):
        self.shop.item("ROLL", "Bread", is_stock_item=0)
        self.go()
        (c,) = self.shop.checks()
        self.assertEqual((c["checked_on"][:16], c["missing"], c["new_lines"], c["more"]), ("2026-12-24 02:10", 3, 3, 0))
        self.assertEqual([(r["price_list"], r["stores"], r["missing"], r["new_lines"], r["note"]) for r in c["lists"]], [(BAKERY, 1, 1, 1, ""), (CENTRAL, 2, 2, 2, "")])

    def test_each_way_a_price_can_be_missing_and_each_that_is_none(self):
        s = self.shop
        for code in ("CUST", "CASE", "PACK", "LOT", "ENDED", "LATER", "BESIDE", "GOOD", "BOXED", "FREE", "BLANK"):
            s.item(code, sales_uom="Box" if code in ("BESIDE", "BOXED") else None)
            s.stock("S1", code, 1)
        s.price("CUST", CENTRAL, 7, customer="Asha")
        s.price("CASE", CENTRAL, 60, uom="Case")
        s.price("PACK", CENTRAL, 5, packing_unit=6)
        s.price("LOT", CENTRAL, 4, batch_no="L1")
        s.price("ENDED", CENTRAL, 9, valid_upto="2026-12-23")
        s.price("LATER", CENTRAL, 9, valid_from="2026-12-25")
        s.price("BESIDE", CENTRAL, 2)
        s.price("BESIDE", CENTRAL, 10, uom="Box", packing_unit=6)
        s.price("GOOD", CENTRAL, 2, valid_upto="2026-12-24")
        s.price("BOXED", CENTRAL, 20, uom="Box")
        s.price("FREE", CENTRAL, 0)
        s.price("BLANK", CENTRAL, 3, valid_from=None, uom="")
        self.go()
        self.assertEqual({c: w[0] for c, w in self.said().items()}, {
            "LOAF": msp.NONE, "CUST": msp.NONE, "CASE": msp.UNIT, "PACK": msp.UNIT, "LOT": msp.LOTS, "ENDED": msp.DATES, "LATER": msp.DATES, "BESIDE": msp.UNIT})
        for code in self.said():                               # the unit's price clears each line, and the case's where a pack hides the unit's
            s.price(code, CENTRAL, 5, uom="Box" if code == "BESIDE" else "Nos")
        self.go(hour=9)
        self.assertEqual(self.said(), {})
        self.assertNotIn("GOOD", s.asked)                      # its row says enough
        self.assertIn("BOXED", s.asked)

    def test_a_free_item_beside_a_row_by_the_pack_is_free(self):
        self.shop.item("GIFT", sales_uom="Box")
        self.shop.stock("S1", "GIFT", 1)
        self.shop.price("GIFT", CENTRAL, 0)
        self.shop.price("GIFT", CENTRAL, 9, uom="Box", packing_unit=6)
        self.go()
        self.assertNotIn("GIFT", self.said())

    def test_what_is_not_for_sale_or_priced_at_the_till_is_left_alone(self):
        for code, kw in (("OFF", {"disabled": 1}), ("NOTSOLD", {"is_sales_item": 0}), ("STYLE", {"has_variants": 1}), ("VAN", {"is_fixed_asset": 1}),
                         ("PAST", {"end_of_life": "2026-12-23"}), ("CARD", {"custom_is_gift_card": 1}), ("OPEN", {"custom_change_price": 1}),
                         ("EXTRA", {"custom_mpos_option_only": 1})):
            self.shop.item(code, is_stock_item=0, **kw)
        self.shop.item("NOEND", is_stock_item=0, end_of_life=None)
        self.go()
        self.assertEqual(set(self.said()), {"LOAF", "NOEND"})

    def test_a_dish_is_listed_on_every_list_whose_tills_sell_its_group(self):
        self.shop.item("SOUP", "Food", is_stock_item=0)
        self.shop.item("GLUE", "Hardware", is_stock_item=0)
        self.go()
        self.assertEqual((self.said(), self.said(BAKERY)), ({"LOAF": (msp.NONE, 2, 12), "SOUP": (msp.NONE, 2, 0), "GLUE": (msp.NONE, 1, 0)}, {}))

    def test_stock_held_ordered_owed_or_moved_lately_asks_and_the_long_gone_does_not(self):
        old = "2026-11-01 10:00:00"
        for code, qty, projected, modified in (("HELD", 3, 3, old), ("ORDERED", 0, 9, old), ("OWED", -2, -2, old), ("SOLDTODAY", 0, 0, "2026-12-23 18:00:00"), ("LONGGONE", 0, 0, old)):
            self.shop.item(code)
            self.shop.stock("S1", code, qty, projected, modified)
        self.shop.item("NEVER")
        self.go()
        self.assertEqual({c: w[1:] for c, w in self.said().items()}, {"LOAF": (2, 12), "HELD": (1, 3), "ORDERED": (0, 0), "OWED": (0, 0), "SOLDTODAY": (0, 0)})

    def test_a_store_counts_only_if_its_till_sells_the_item(self):
        self.shop.item("DRILL", "Hardware")
        self.shop.stock("S1", "DRILL", 2)
        self.shop.stock("S2", "DRILL", 9)
        self.go()
        self.assertEqual(self.said()["DRILL"], (msp.NONE, 1, 2))

    def test_stock_owed_with_nothing_on_order_is_asked_about(self):
        self.shop.item("OWED")
        self.shop.stock("S1", "OWED", -2, 0, "2026-11-01 10:00:00")          # two sold before they came, two on order
        self.go()
        self.assertEqual(self.said()["OWED"], (msp.NONE, 0, 0))

    def test_an_ended_price_is_asked_about(self):
        self.shop.price("LOAF", CENTRAL, 9, valid_upto="2026-12-23")
        self.go()
        self.assertEqual(self.said()["LOAF"][0], msp.DATES)

    def test_the_default_list_is_not_read_without_the_fallback(self):
        self.shop.price("LOAF", "Default", 3)
        self.go()
        self.assertEqual(set(self.said()), {"LOAF"})

    def test_a_disabled_till_checks_nothing(self):
        self.shop.till("T9", "S9", "Old list", disabled=1)
        self.shop.item("SOUP", is_stock_item=0)
        self.go()
        self.assertEqual([r["price_list"] for r in self.shop.checks()[0]["lists"]], [BAKERY, CENTRAL])

    def test_the_default_list_counts_only_where_the_till_falls_back_to_it(self):
        self.shop.price("LOAF", "Default", 3)
        self.shop.item("CAKE")
        self.shop.stock("S1", "CAKE", 1)
        self.shop.price("CAKE", "Default", 0)
        self.go()
        self.assertEqual(set(self.said()), {"LOAF", "CAKE"})
        self.shop.fallback, self.shop.asked = "Default", []
        self.go(day=25)
        self.assertEqual((self.said(), set(self.shop.asked)), ({}, {"LOAF", "CAKE"}))
        self.shop.asked = []
        self.go(day=26)
        self.assertEqual((self.said(), self.shop.asked), ({}, []))         # and nothing is asked that the default list prices

    def test_a_walk_in_customer_on_another_list_hides_no_gap(self):
        """27.1.0's till answers at the walk-in customer's own list and names it."""
        self.shop.walk_in["T1"] = "Trade"
        self.shop.price("LOAF", "Trade", 8)
        self.shop.item("CAKE")
        self.shop.stock("S1", "CAKE", 1)
        self.shop.price("CAKE", CENTRAL, 4, uom="Box")
        self.shop.item("PIE", sales_uom="Box")
        self.shop.stock("S1", "PIE", 1)
        self.shop.price("PIE", CENTRAL, 4, uom="Box")
        self.go()
        self.assertEqual({c: w[0] for c, w in self.said().items()}, {"LOAF": msp.NONE, "CAKE": msp.UNIT})
        self.shop.price("LOAF", CENTRAL, 3)
        self.go(hour=9)
        self.assertEqual(set(self.said()), {"CAKE"})

    def test_an_item_the_till_leaves_out_is_not_judged(self):
        self.shop.left_out.add("LOAF")
        self.go()
        self.assertEqual(self.said(), {})
        self.shop.left_out.clear()
        self.go(day=25)
        self.shop.left_out.add("LOAF")
        self.shop.price("LOAF", CENTRAL, 3)
        self.go(day=26)
        self.assertEqual(set(self.said()), {"LOAF"})

    def test_forty_stores_one_line(self):
        for i in range(40):
            self.shop.till(f"C{i:02}", f"A store with quite a long name, number {i:02}", "Chain")
            self.shop.stock(f"A store with quite a long name, number {i:02}", "LOAF", i + 1)
        self.go()
        self.assertEqual(self.said("Chain"), {"LOAF": (msp.NONE, 40, 820)})

    def test_more_lines_than_a_page_of_a_list_are_made_once(self):
        for i in range(25):
            self.shop.item(f"D{i:02}", "Hardware", is_stock_item=0)
        self.go()
        self.go(day=25)
        self.assertEqual((len(self.shop.all(msp.LINE)), self.shop.checks()[1]["new_lines"]), (26, 0))

    def test_the_night_takes_away_what_is_no_longer_for_sale(self):
        self.go()
        self.shop.all("Item")["LOAF"]["is_sales_item"] = 0
        self.go(day=25)
        self.assertEqual(self.said(), {})

    def test_long_reads_come_a_page_at_a_time(self):
        app.PAGE = 7
        for i in range(30):
            self.shop.item(f"I{i:02}")
            self.shop.stock("S1", f"I{i:02}", 1)
            if i % 3:
                self.shop.price(f"I{i:02}", CENTRAL, 1)
        self.go()
        self.assertEqual(set(self.said()), {"LOAF"} | {f"I{i:02}" for i in range(0, 30, 3)})


class LineGoesTest(Case):
    def test_stock_that_sold_out_keeps_its_line(self):
        self.go()
        for s in ("S1", "S2"):
            self.shop.stock(s, "LOAF", 0, modified="2026-10-01 10:00:00")
        self.go(day=25)
        self.assertEqual(self.said(), {"LOAF": (msp.NONE, 0, 0)})

    def test_a_line_priced_since_goes_the_next_night(self):
        self.go()
        self.shop.price("LOAF", CENTRAL, 4)
        self.go(day=25)
        self.assertEqual(self.said(), {})

    def test_an_item_priced_with_no_last_day_is_not_asked_about(self):
        self.shop.price("LOAF", CENTRAL, 4)
        self.go()
        self.assertEqual((self.said(), self.shop.asked), ({}, []))

    def test_why_follows_within_the_hour(self):
        self.go()
        self.shop.price("LOAF", CENTRAL, 60, uom="Case")
        self.go(hour=9)
        self.assertEqual(self.said(), {"LOAF": (msp.UNIT, 2, 12)})

    def test_the_hours_look_adds_nothing_of_a_list_that_answers_more(self):
        self.go()
        real = self.svc.ask
        self.svc.ask = lambda *a: ({**real(*a)[0], "OTHER": True}, False)
        self.shop.item("OTHER")
        self.go(hour=9)
        self.assertEqual(set(self.said()), {"LOAF"})

    def test_within_the_hour_each_thing_that_puts_it_right(self):
        s = self.shop
        for code in ("PRICED", "ZERO", "UNTICKED", "OPENED", "MOVED", "LATER"):
            s.item(code)
            s.stock("S1", code, 1)
        s.till("T1", "S1", CENTRAL, "Food")
        self.go()
        s.price("PRICED", CENTRAL, 5)
        s.price("ZERO", CENTRAL, 0)
        s.price("LATER", CENTRAL, 5, valid_from="2026-12-30")
        s.all("Item")["UNTICKED"]["is_sales_item"] = 0
        s.all("Item")["OPENED"]["custom_change_price"] = 1
        s.all("Item")["MOVED"]["item_group"] = "Hardware"
        s.asked = []
        self.assertEqual(self.go(hour=9), {"look": {"lines": 7}})
        self.assertEqual(self.said(), {"LOAF": (msp.NONE, 2, 12), "LATER": (msp.DATES, 1, 1)})
        self.assertEqual((len(s.checks()), set(s.asked)), (1, {"LOAF", "PRICED", "ZERO", "LATER"}))

    def test_the_hours_look_adds_nothing_and_reads_nothing_when_the_list_is_empty(self):
        self.shop.price("LOAF", CENTRAL, 5)
        self.go()
        self.shop.item("SOUP", is_stock_item=0)
        self.shop.calls = []
        self.go(hour=9)
        self.assertEqual((self.shop.lines(), {d for _, d in self.shop.calls}), ({}, {"System Settings", msp.CHECK, msp.LINE}))
        self.go(day=25, hour=3)
        self.assertEqual(set(self.said()), {"SOUP"})

    def test_a_list_no_till_uses_any_more_loses_its_lines(self):
        self.shop.item("ROLL", "Bread", is_stock_item=0)
        self.go()
        self.shop.all("POS Profile")["T3"]["disabled"] = 1
        self.go(hour=9)
        self.assertEqual((self.said(BAKERY), set(self.said())), ({}, {"LOAF", "ROLL"}))
        self.shop.all("POS Profile")["T3"]["disabled"] = 0
        self.go(day=25, hour=2)
        self.assertEqual(set(self.said(BAKERY)), {"ROLL"})
        self.shop.all("POS Profile")["T3"]["disabled"] = 1
        self.go(day=26)
        self.assertEqual(self.said(BAKERY), {})

    def test_an_empty_record_somebody_made_stops_nothing(self):
        self.go()
        self.shop.all(msp.LINE)["BLANK"] = {"name": "BLANK"}
        self.shop.price("LOAF", CENTRAL, 4)
        self.go(hour=9)
        self.assertEqual(set(self.shop.all(msp.LINE)), {"BLANK"})
        self.go(day=25, hour=2)
        self.assertEqual([r["note"] for r in self.shop.checks()[-1]["lists"]], ["", ""])

    def test_nothing_is_saved_that_did_not_change(self):
        self.go()
        self.shop.calls = []
        self.go(day=25)
        self.assertEqual([c for c in self.shop.calls if c[0] in ("PUT", "DELETE")], [])
        self.shop.stock("S1", "LOAF", 6)
        self.go(day=26)
        self.assertEqual(self.said(), {"LOAF": (msp.NONE, 2, 13)})


class StopsEarlyTest(Case):
    def test_a_read_the_site_refuses_closes_nothing_and_the_record_says_so(self):
        self.go()
        self.shop.price("LOAF", CENTRAL, 5)
        for what in (("GET", "Bin"), ("GET", "Item Price"), ("CALL", "item_prices")):
            self.shop.broken = {what}
            self.go(day=self.at.day + 1)
            c = self.shop.checks()[-1]
            self.assertEqual((set(self.said()), c["missing"], c["new_lines"]), ({"LOAF"}, 1, 0), what)
            self.assertIn(msp.NOT_CHECKED, [r["note"] for r in c["lists"]], what)

    def test_no_items_read_no_record_and_the_next_hour_tries_again(self):
        self.shop.broken = {("GET", "Item")}
        with self.assertRaises(app.TenantError):
            self.go()
        self.assertEqual((self.shop.checks(), self.shop.lines()), ([], {}))
        self.shop.broken = set()
        self.go(hour=3)
        self.assertEqual((len(self.shop.checks()), set(self.said())), (1, {"LOAF"}))

    def test_a_list_whose_turn_did_not_come_keeps_its_lines_and_goes_first_the_next_night(self):
        self.shop.item("ROLL", "Bread", is_stock_item=0)
        self.go()
        for p in (BAKERY, CENTRAL):
            self.shop.price("ROLL", p, 2)
        real = self.shop.call

        def slow(name, body):
            self.tick += 850
            return real(name, body)
        self.shop.call = slow
        self.go(day=25)
        self.assertEqual({r["price_list"]: r["note"] for r in self.shop.checks()[-1]["lists"]}, {BAKERY: "", CENTRAL: msp.NOT_CHECKED})
        self.assertEqual((set(self.said(BAKERY)), set(self.said())), (set(), {"LOAF", "ROLL"}))
        self.shop.item("BUN", "Bread", is_stock_item=0)                      # both lists have something to ask: the one left out goes first
        self.go(day=26)
        self.assertEqual({r["price_list"]: r["note"] for r in self.shop.checks()[-1]["lists"]}, {BAKERY: msp.NOT_CHECKED, CENTRAL: ""})
        self.assertEqual((set(self.said()), set(self.said(BAKERY))), ({"LOAF", "BUN"}, set()))

    def test_lines_added_before_a_failure_are_counted_as_new(self):
        for i in range(6):
            self.shop.item(f"D{i}", "Hardware", is_stock_item=0)
        real, app.WRITERS = self.shop.insert, 1
        self.addCleanup(setattr, app, "WRITERS", 4)

        def insert(doctype, body):
            if body.get("item_code") == "D3":
                raise app.TenantError("POST -> HTTP 502", 502)
            return real(doctype, body)
        self.shop.insert = insert
        self.go()
        row = {r["price_list"]: r for r in self.shop.checks()[0]["lists"]}[CENTRAL]
        self.assertEqual((row["new_lines"], row["missing"], row["note"]), (len(self.said()), len(self.said()), msp.NOT_CHECKED))
        self.assertGreater(row["new_lines"], 0)

    def test_one_list_that_fails_in_the_hour_stops_no_other(self):
        self.shop.item("ROLL", "Bread", is_stock_item=0)
        self.go()
        for p in (BAKERY, CENTRAL):
            self.shop.price("ROLL", p, 2)
        real = self.shop.call

        def call(name, body):
            if body.get("pos_profile") == "T3":
                raise app.TenantError("POST item_prices -> TimeoutError")
            return real(name, body)
        self.shop.call = call
        self.go(hour=9)
        self.assertEqual((set(self.said(BAKERY)), set(self.said())), ({"ROLL"}, {"LOAF"}))

    def test_a_list_half_asked_writes_nothing(self):
        msp.PRICES_MAX = 1
        self.addCleanup(setattr, msp, "PRICES_MAX", 500)
        self.shop.item("CAKE", is_stock_item=0)
        real = self.shop.call

        def slow(name, body):
            self.tick += 850
            return real(name, body)
        self.shop.call = slow
        self.go()
        self.assertEqual((self.shop.lines(), {r["note"] for r in self.shop.checks()[0]["lists"]}), ({}, {msp.NOT_CHECKED, ""}))

    def test_an_item_deleted_meanwhile_stops_nothing(self):
        self.shop.item("GONE", is_stock_item=0)
        real = self.shop.insert

        def insert(doctype, body):
            if body.get("item_code") == "GONE":
                raise app.TenantError("POST -> HTTP 417", 417, "LinkValidationError")
            return real(doctype, body)
        self.shop.insert = insert
        self.go()
        self.assertEqual((set(self.said()), [(r["new_lines"], r["note"]) for r in self.shop.checks()[0]["lists"]]), ({"LOAF"}, [(0, ""), (1, "")]))


class FullListTest(Case):
    def setUp(self):
        super().setUp()
        msp.LINES_MAX = 5
        for i in range(8):
            self.shop.item(f"D{i}", "Hardware", is_stock_item=0)

    def test_a_list_holds_so_many_and_says_that_more_follow(self):
        self.go()
        c = self.shop.checks()[-1]
        self.assertEqual((len(self.said()), "LOAF" in self.said(), c["more"], {r["price_list"]: r["note"] for r in c["lists"]}[CENTRAL]), (5, True, 1, msp.FULL))
        for i in range(4):
            self.shop.price(f"D{i}", CENTRAL, 1)
        self.go(day=25)
        c = self.shop.checks()[-1]
        self.assertEqual((set(self.said()), c["new_lines"], c["more"]), ({"LOAF", "D4", "D5", "D6", "D7"}, 4, 0))        # D0 to D3 went, D4 to D7 followed

    def test_exactly_full_is_not_more(self):
        for i in range(4):
            self.shop.price(f"D{i}", CENTRAL, 1)
        self.go()
        c = self.shop.checks()[-1]
        self.assertEqual((len(self.said()), c["more"]), (5, 0))

    def test_a_full_list_of_items_the_till_left_out_takes_no_new_one(self):
        self.go()
        was = set(self.said())
        self.shop.left_out |= was
        self.go(day=25)
        self.assertEqual(set(self.said()), was)


class ManyRetailersTest(Case):
    def test_each_retailer_gets_an_equal_share_of_the_run_and_one_that_fails_stops_no_other(self):
        class Store:
            claims = []

            def sites(self):
                return ["a", "b", "c"]

            def claim(self, key, at, stale):
                return key != "pass|c"                         # another copy is working on it

            def delete(self, key):
                self.claims.append(key)

            def get(self, site):
                return {"url": f"https://{site}", "secrets": {"user:x": "k:s"}}
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_msp", "MSP_PREFIX": "PP MSP"}, store=Store(), tenants=lambda url, key: url, now=lambda: 0, clock=lambda: self.tick)
        seen = {}

        def one(door, deadline, by_hand=False):
            seen[door] = deadline - self.tick
            self.tick += 300
            if door == "https://a":
                raise app.TenantError("down")
            return {}
        svc.pass_site = one
        out = svc.pass_all(900)
        self.assertEqual((seen, out["a"], sorted(Store.claims)), ({"https://a": 405, "https://b": 510}, {"error": "down"}, ["pass|a", "pass|b"]))
        self.assertNotIn("c", out)

    def test_twelve_retailers_are_all_checked_and_all_looked_at(self):
        doors = {f"https://r{i:02}": Shop(lambda: self.at.date().isoformat()) for i in range(12)}

        class Store:
            def sites(self):
                return [u[8:] for u in doors]

            def claim(self, *a):
                return True

            def delete(self, key):
                pass

            def get(self, site):
                return {"url": f"https://{site}", "secrets": {"user:x": "k:s"}}
        for shop in doors.values():
            shop.till("T1", "S1", CENTRAL)
            shop.item("LOAF")
            shop.stock("S1", "LOAF", 5)
            real = shop.call

            def call(name, body, real=real):
                self.tick += 5
                return real(name, body)
            shop.call = call
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_msp", "MSP_PREFIX": "PP MSP"}, store=Store(), tenants=lambda url, key: doors[url],
                          now=lambda: self.at.timestamp(), clock=lambda: self.tick)
        svc.pass_all(900)
        self.assertEqual([[r["note"] for r in s.checks()[0]["lists"]] for s in doors.values()], [[""]] * 12)
        for shop in doors.values():
            shop.price("LOAF", CENTRAL, 3)
        self.at = self.at.replace(hour=9)
        svc.pass_all(900)
        self.assertEqual([s.lines() for s in doors.values()], [{}] * 12)


class DoorTest(unittest.TestCase):
    def test_what_is_sent(self):
        sent = []
        door = app.Tenant("https://shop.example", "k", "s")

        def open_(method, url, what, body):
            sent.append((method, url, json.loads(body) if body else None))
            return {"data": [], "message": {"failed_docs": [1]}}
        door._open = open_
        door.rows("Bin", ["item_code"], [["warehouse", "in", ["S1"]]], [["actual_qty", "!=", 0]], order_by="item_code asc", limit=5, group_by="item_code")
        self.assertEqual(door.save_many("PP MSP Missing Price", {"L1": {"stores": 2}}), 1)
        self.assertIn("or_filters=", sent[0][1])
        self.assertNotIn("parent=", sent[0][1])
        self.assertTrue(sent[1][1].endswith("/api/method/ivendnext_mpos.api.v1.bulk_update"))
        self.assertEqual(json.loads(sent[1][2]["docs"]), [{"stores": 2, "doctype": "PP MSP Missing Price", "docname": "L1"}])

    def test_a_line_a_person_deleted_first_is_gone_all_the_same(self):
        door = app.Tenant("https://shop.example", "k", "s")
        for code, fails in ((404, False), (500, True)):
            def open_(*a, code=code):
                raise app.TenantError("x", code)
            door._open = open_
            if fails:
                self.assertRaises(app.TenantError, door.delete, "PP MSP Missing Price", "L1")
            else:
                door.delete("PP MSP Missing Price", "L1")


if __name__ == "__main__":
    unittest.main()
