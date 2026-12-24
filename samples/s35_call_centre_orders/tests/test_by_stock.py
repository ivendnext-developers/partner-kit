"""S35 1.2.0's laptop tests: *Ship from: The nearest store with the stock*. The real service on a local port, the shop's
record API stood in by test_service.FakeTenant (its Bin as ``bins``), presses signed as the shop signs them.

    python3 -m unittest discover -s samples/s35_call_centre_orders/tests -p 'test_*.py'

The money itself (the order's total and tax after the move equal to an order made at the new store, to the cent) is the
shop's own save; our test bench proves it on real orders. These prove which store is chosen and what the agent is told."""

import copy
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service")]
import app  # noqa: E402
import route  # noqa: E402
import test_service as ts  # noqa: E402  (a module, so its own tests are not found here a second time)
from test_service import F, WAREHOUSES, FakeTenant, order, territories  # noqa: E402

FROM = "pp_cco_from"
MAADI, CAIRO, ZAMALEK, ALEX = "Maadi Store - S", "Cairo Store - S", "Zamalek Store - S", "Alex Store - S"
STORES = dict(WAREHOUSES, **{ZAMALEK: {"company": "Shop"}, ALEX: {"company": "Shop"}})


def tree(how=route.NEAREST, on="Egypt"):
    """test_service's tree with a neighbouring district (Zamalek, its own store) and another governorate (Alexandria, its
    own store); Ship from on ``on``."""
    t = territories()
    t["Zamalek"] = {"parent_territory": "Cairo", F: ZAMALEK}
    t["Alexandria"] = {"parent_territory": "Egypt", F: ALEX}
    if on:
        t[on] = dict(t[on], **{FROM: how})
    return t


def stocked(*stores, a=2.0, b=1.0):
    """Bin rows: each named store holds A and B (in stock, none reserved)."""
    out = {}
    for s in stores:
        out[("A", s)], out[("B", s)] = (a, 0.0), (b, 0.0)
    return out


def stock_order(**kw):
    """test_service's order with stock figures: A ×2 and B ×1 are stock items, D is supplier-delivered."""
    o = order(**kw)
    for ln in o["items"]:
        ln["stock_qty"], ln["conversion_factor"], ln["is_stock_item"] = ln["qty"], 1.0, 1
    return o


class ByStockTest(unittest.TestCase):
    start, tearDown, use, post, press = (ts.ServiceTest.start, ts.ServiceTest.tearDown, ts.ServiceTest.use,
                                         ts.ServiceTest.post, ts.ServiceTest.press)

    def setUp(self):
        self.tenant = FakeTenant([stock_order()], tree=tree(), warehouses=STORES)
        self.start()

    def given(self, bins, orders=None, **kw):
        self.use(FakeTenant(orders or [stock_order()], tree=kw.pop("t", None) or tree(), warehouses=kw.pop("w", STORES),
                            bins=bins, **kw))

    def sent_to(self):
        (name, body), = self.tenant.writes
        self.assertEqual({ln["warehouse"] for ln in body["items"]}, {body["set_warehouse"]})   # header and every line
        return body["set_warehouse"]

    def test_k1_the_districts_own_store_with_the_stock_keeps_the_order_as_before(self):
        self.given(stocked(MAADI, CAIRO, ZAMALEK))
        code, out = self.press()
        self.assertEqual(self.sent_to(), MAADI)
        self.assertEqual(out["message"]["body"], "This order and its 3 lines now ship from Maadi Store - S, the store for Maadi.")

    def test_k2_short_at_its_store_it_goes_to_the_nearest_store_with_every_line(self):
        bins = stocked(CAIRO, ZAMALEK, ALEX)
        bins[("A", MAADI)] = (2.0, 0.0)          # Maadi has A but not B
        self.given(bins)
        code, out = self.press()
        self.assertEqual(self.sent_to(), CAIRO)  # the governorate's store before a neighbouring district's
        self.assertEqual(out["message"]["body"], "This order and its 3 lines now ship from Cairo Store - S, the nearest "
                                                 "store with every line in stock (the store for Maadi has not).")
        self.assertEqual(out["message"]["level"], "success")

    def test_k3_a_neighbouring_district_comes_before_another_governorate(self):
        self.given(stocked(ZAMALEK, ALEX))
        self.press()
        self.assertEqual(self.sent_to(), ZAMALEK)

    def test_k4_only_a_far_store_holds_it(self):
        self.given(stocked(ALEX))
        self.press()
        self.assertEqual(self.sent_to(), ALEX)

    def test_k5_no_store_holds_every_line_keeps_its_own_store_and_says_so(self):
        bins = {("A", ZAMALEK): (2.0, 0.0), ("B", ALEX): (1.0, 0.0)}    # each line somewhere, never both in one store
        self.given(bins)
        code, out = self.press()
        self.assertEqual(self.sent_to(), MAADI)
        self.assertEqual(out["message"]["level"], "warning")
        self.assertTrue(out["message"]["body"].startswith("No store has every line in stock. This order and its 3 lines "
                                                          "now ship from Maadi Store - S, the store for Maadi."))

    def test_k6_its_own_store_on_a_district_wins_over_the_tree_above(self):
        t = tree()
        t["Maadi"][FROM] = route.OWN
        self.given(stocked(ZAMALEK), t=t)
        self.press()
        self.assertEqual(self.sent_to(), MAADI)          # 1.1's routing, stock or not
        self.assertEqual(self.tenant.lists, [])          # and no tree, store or stock read

    def test_k6b_the_closest_territorys_ship_from_wins_even_below_the_store(self):
        t = tree(on="Cairo")                             # Cairo (the store's territory) says the nearest with the stock,
        t["Heliopolis"][FROM] = route.OWN                # Heliopolis below it says its own store
        self.given(stocked(ZAMALEK), t=t, orders=[stock_order(territory="Heliopolis")])
        self.press()
        self.assertEqual(self.sent_to(), CAIRO)
        self.assertEqual(self.tenant.lists, [])

    def test_k7_a_retailer_not_yet_updated_routes_as_before_and_reads_no_stock(self):
        self.given(stocked(ZAMALEK), t=tree(on=None), reads={"Sales Order", "Territory", "Customer", "Warehouse"})
        code, out = self.press()                         # no Ship from anywhere, and no right to read Bin: nothing asks
        self.assertEqual(self.sent_to(), MAADI)
        self.assertEqual(self.tenant.lists, [])

    def test_k8_stock_reserved_for_submitted_orders_is_not_free(self):
        bins = stocked(ALEX)
        bins[("A", ZAMALEK)], bins[("B", ZAMALEK)] = (5.0, 4.0), (1.0, 0.0)   # 1 of A free at Zamalek; the order needs 2
        self.given(bins)
        self.press()
        self.assertEqual(self.sent_to(), ALEX)

    def test_k9_the_stock_unit_counts_and_the_same_item_on_two_lines_adds_up(self):
        o = stock_order()
        o["items"][0].update(qty=1.0, conversion_factor=12.0, stock_qty=12.0)              # a box of 12 of A
        o["items"].append({"name": "row-4", "item_code": "A", "qty": 3.0, "stock_qty": 3.0, "conversion_factor": 1.0,
                           "is_stock_item": 1, "rate": 10.0, "amount": 30.0, "warehouse": "Call Centre - S"})
        bins = stocked(ZAMALEK, a=14.0)                  # 15 of A wanted: 14 is not enough
        bins.update(stocked(ALEX, a=15.0))
        self.given(bins, orders=[o])
        self.press()
        self.assertEqual(self.sent_to(), ALEX)

    def test_k10_a_bundle_needs_its_parts_and_a_service_needs_nothing(self):
        o = stock_order()
        o["items"][1]["is_stock_item"] = 0               # B is a bundle: its parts are packed
        o["items"].append({"name": "row-5", "item_code": "FIT", "qty": 1.0, "stock_qty": 1.0, "is_stock_item": 0,
                           "rate": 5.0, "amount": 5.0, "warehouse": "Call Centre - S"})       # a fitting service
        o["packed_items"] = [{"name": "pk-1", "parent_item": "B", "item_code": "B1", "qty": 2.0, "warehouse": "Call Centre - S"}]
        bins = {("A", ZAMALEK): (2.0, 0.0), ("B1", ZAMALEK): (1.0, 0.0), ("A", ALEX): (2.0, 0.0), ("B1", ALEX): (2.0, 0.0)}
        self.given(bins, orders=[o])
        self.press()
        body = self.tenant.writes[0][1]
        self.assertEqual(body["set_warehouse"], ALEX)
        self.assertEqual([p["warehouse"] for p in body["packed_items"]], [ALEX])

    def test_k11_a_store_that_cannot_ship_is_never_chosen_for_its_stock(self):
        for bad in ({"company": "Other Co"}, {"company": "Shop", "is_group": 1}, {"company": "Shop", "disabled": 1}):
            w = dict(STORES, **{ZAMALEK: bad})
            self.given(stocked(ZAMALEK, ALEX), w=w)
            self.press()
            self.assertEqual(self.sent_to(), ALEX, bad)

    def test_k12_no_store_serves_the_territory_the_stock_still_finds_one(self):
        self.given(stocked(ALEX), orders=[stock_order(territory="Giza")])
        code, out = self.press()
        self.assertEqual(self.sent_to(), ALEX)
        self.assertEqual(out["message"]["body"], "This order and its 3 lines now ship from Alex Store - S, the nearest store "
                                                 "with every line in stock.")

    def test_k12b_no_store_serves_it_and_none_holds_it_writes_nothing(self):
        self.given({}, orders=[stock_order(territory="Giza")])
        code, out = self.press()
        self.assertEqual(out["message"]["level"], "warning")
        self.assertIn("No store has every line of this order in stock, and no store serves Giza", out["message"]["body"])
        self.assertEqual(self.tenant.writes, [])

    def test_k13_a_second_press_changes_nothing_and_says_why_the_store(self):
        self.given(stocked(ZAMALEK))
        self.press()
        code, out = self.press()
        self.assertEqual(len(self.tenant.writes), 1)
        self.assertEqual(out["message"]["body"], "This order already ships from Zamalek Store - S, the nearest store with "
                                                 "every line in stock. Nothing changed.")

    def test_k13b_a_double_click_on_a_stock_move_answers_already(self):
        self.given(stocked(ZAMALEK), routed_before_write=ZAMALEK)
        code, out = self.press()
        self.assertEqual(out["message"]["title"], "Already with its store")
        self.assertIn("nearest store with every line in stock", out["message"]["body"])
        self.assertEqual(self.tenant.writes, [])

    def test_k14_no_right_to_read_stock_asks_for_the_apps_update(self):
        self.given(stocked(ZAMALEK), reads={"Sales Order", "Territory", "Customer", "Warehouse", "Address"})
        code, out = self.press()
        self.assertEqual((code, out["message"]["body"]), (200, app.NO_RIGHT))
        self.assertEqual(self.tenant.writes, [])

    def test_k15_a_total_the_new_store_changes_is_told(self):
        self.given(stocked(ZAMALEK), reprice={ZAMALEK: 241.97})
        code, out = self.press()
        self.assertEqual(out["message"]["level"], "warning")
        self.assertTrue(out["message"]["body"].startswith("Its total is now 241.97 (was 230.46): the store's own tax or "
                                                          "prices apply. This order and its 3 lines now ship from Zamalek"))

    def test_k16_an_order_with_no_stock_line_routes_as_before(self):
        o = stock_order()
        o["items"] = [o["items"][2]]                     # the supplier's line alone
        self.given(stocked(ZAMALEK), orders=[o])
        self.press()
        self.assertEqual(self.sent_to(), MAADI)
        self.assertEqual(self.tenant.lists, [])

    def test_k17_the_whole_order_goes_back_with_only_its_warehouses_changed(self):
        before = copy.deepcopy(self.tenant.orders["SO-0001"])
        self.given(stocked(ZAMALEK))
        self.press()
        (name, sent), = self.tenant.writes
        self.assertEqual(set(sent), {"set_warehouse", "items", "modified"})
        self.assertEqual(sent["modified"], before["modified"])
        for was, now in zip(before["items"], sent["items"]):
            self.assertEqual({k: v for k, v in now.items() if k != "warehouse"}, {k: v for k, v in was.items() if k != "warehouse"})

    def test_k18_its_own_store_cannot_ship_and_none_holds_every_line_is_refused_in_words(self):
        w = dict(STORES, **{MAADI: {"company": "Shop", "disabled": 1}})
        self.given({}, w=w)
        code, out = self.press()
        self.assertIn("Maadi Store - S cannot ship this order", out["message"]["body"])
        self.assertEqual(self.tenant.writes, [])

    def test_k19_its_own_store_with_the_stock_comes_before_a_store_below_it(self):
        t = tree()
        t["Cairo"] = {"parent_territory": "Egypt"}       # an order for Cairo itself: Egypt's store serves it,
        t["Egypt"][F] = ALEX                             # while Maadi and Zamalek are under Cairo, nearer in the tree
        self.given(stocked(MAADI, ZAMALEK, ALEX), t=t, orders=[stock_order(territory="Cairo")])
        self.press()
        self.assertEqual(self.sent_to(), ALEX)

    def test_k20_a_bundles_supplier_part_or_service_part_needs_no_stock(self):
        o = stock_order()
        o["items"][1]["is_stock_item"] = 0               # B is a bundle
        o["packed_items"] = [{"name": "pk-1", "parent_item": "B", "item_code": "B1", "qty": 1.0, "warehouse": "Call Centre - S"},
                             {"name": "pk-2", "parent_item": "B", "item_code": "FIT", "qty": 1.0, "warehouse": "Call Centre - S"},
                             {"name": "pk-3", "parent_item": "B", "item_code": "SUP", "qty": 1.0, "warehouse": "Call Centre - S",
                              "delivered_by_supplier": 1}]
        bins = {("A", ZAMALEK): (2.0, 0.0), ("B1", ZAMALEK): (1.0, 0.0)}
        self.given(bins, orders=[o], nonstock={"FIT"})
        self.press()
        self.assertEqual(self.sent_to(), ZAMALEK)        # FIT (a service) and SUP (the supplier's) are stocked nowhere

    def test_k21_the_old_stores_stock_figures_are_left_for_the_save_to_fill(self):
        o = stock_order()
        for ln in o["items"]:
            ln["actual_qty"], ln["projected_qty"] = 7.0, 5.0
        self.given(stocked(ZAMALEK), orders=[o])
        self.press()
        (name, sent), = self.tenant.writes
        self.assertTrue(all("actual_qty" not in ln and "projected_qty" not in ln for ln in sent["items"]))

    def test_k22_a_store_taken_from_the_region_is_named_by_the_region(self):
        self.given(stocked(ZAMALEK), orders=[stock_order(territory="Heliopolis")])
        code, out = self.press()
        self.assertEqual(self.sent_to(), ZAMALEK)
        self.assertTrue(out["message"]["body"].endswith("the nearest store with every line in stock (the store for Cairo "
                                                        "has not)."), out["message"]["body"])

    def test_k5b_a_call_back_after_no_store_had_it_still_warns(self):
        self.given({})
        self.press()
        code, out = self.press()
        self.assertEqual(len(self.tenant.writes), 1)
        self.assertEqual(out["message"]["level"], "warning")
        self.assertTrue(out["message"]["body"].startswith("No store has every line in stock. This order already ships from "
                                                          "Maadi Store - S"), out["message"]["body"])

    def test_k23_its_own_store_cannot_ship_and_a_neighbour_has_it_is_said(self):
        w = dict(STORES, **{MAADI: {"company": "Shop", "disabled": 1}})
        self.given(stocked(MAADI, ZAMALEK), w=w)
        code, out = self.press()
        self.assertEqual(self.sent_to(), ZAMALEK)
        self.assertEqual(out["message"]["level"], "warning")
        self.assertIn("(the store for Maadi cannot ship it)", out["message"]["body"])


class TreeTest(unittest.TestCase):
    def setUp(self):
        route.use_prefix("PP CCO")

    def test_near_is_the_shops_own_tree(self):
        t = tree()
        self.assertEqual(route.by_distance("Maadi", t), [MAADI, CAIRO, ZAMALEK, ALEX])
        self.assertEqual(route.by_distance("Heliopolis", t), [CAIRO, MAADI, ZAMALEK, ALEX])
        self.assertEqual(route.by_distance("Alexandria", t), [ALEX, CAIRO, MAADI, ZAMALEK])

    def test_a_regions_own_store_comes_before_a_neighbouring_districts_whatever_their_names(self):
        t = {"Root": {"parent_territory": ""}, "Zed": {"parent_territory": "Root", F: "Zed Store"},
             "Mine": {"parent_territory": "Zed", F: "Mine Store"}, "Aaa": {"parent_territory": "Zed", F: "Aaa Store"},
             "Bbb": {"parent_territory": "Zed", F: "Bbb Store"}}
        self.assertEqual(route.by_distance("Mine", t), ["Mine Store", "Zed Store", "Aaa Store", "Bbb Store"])

    def test_ship_from_is_read_above_the_store_and_blank_is_its_own_store(self):
        t = tree()
        self.assertEqual(route.walk("Maadi", t.get), (MAADI, "Maadi", route.NEAREST, None, ""))
        self.assertEqual(route.walk("Maadi", tree(on=None).get), (MAADI, "Maadi", route.OWN, None, ""))
        self.assertEqual(route.walk("Giza", t.get), (None, None, route.NEAREST, None, ""))

    def test_a_looping_tree_ends(self):
        loop = {"A": {"parent_territory": "B"}, "B": {"parent_territory": "A", F: MAADI}}
        self.assertEqual(route.walk("A", loop.get), (MAADI, "B", route.OWN, None, ""))
        self.assertEqual(route.by_distance("A", loop), [MAADI])

    def test_the_library_prefix_names_both_fields(self):
        route.use_prefix("IVENDNEXT CCO")
        try:
            self.assertEqual((route.FIELD, route.FROM), ("ivendnext_cco_store", "ivendnext_cco_from"))
        finally:
            route.use_prefix("PP CCO")


if __name__ == "__main__":
    unittest.main()
