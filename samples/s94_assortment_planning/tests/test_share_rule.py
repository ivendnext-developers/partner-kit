"""S94's share rule at work, against the stand-in retailer: a total shared among a cluster's stores, what is held back, what cannot be placed,
a rule's own figures on a line, the options counted against a cluster's number, and the filter by a color or a size. The day is 12 February 2027."""

import json
import unittest

from standin import ahead
from test_buyview import BuyCase
from test_orders import MR, Firsts
from test_page import PageCase

import buy  # noqa: E402, I001
import rng  # noqa: E402

EIGHT = {"Harbour Mall": 62, "Pier 90": 48, "Union Square": 44, "Riverside": 36, "Northgate": 30, "Old Town": 26, "Station Hall": 22, "Airport": 12}      # a week of running shoes
SIZES = ("7", "8", "9", "10", "11", "12", "13")
SHARE = {"first_order": buy.SHARED}
LAUNCH = {"share_by": buy.BY_CATEGORY, "least_a_store": 18, "most_a_store": 48, "held_back": 40}


def rule(d, name="Launch", **more):
    return d.put(rng.RULE, name, rule_name=name, **{**LAUNCH, **more})


class FlagshipTest(Firsts):
    """Example B of the design: 480 pairs for eight stores that Central warehouse fills, 40% held back, 18 to 48 a store."""

    def setUp(self):
        super().setUp()
        self.d.store("Central", custom_is_retail_store=0)
        for s in EIGHT:
            self.d.store(s)
        self.d.cluster("Flagship", *EIGHT)
        moved = {"warehouse": "Central", "default_material_request_type": "Material Transfer"}
        old = self.d.style("TRAIL", SIZES, **moved)
        self.two = self.d.style("TRAIL2", SIZES, ("Slate",), **moved)
        for z, q in zip(SIZES, (57, 143, 190, 209, 181, 114, 57)):      # 951, all at Harbour Mall
            self.d.sold(old["Black", z], "Harbour Mall", q)
            self.d.level(old["Black", z], "Harbour Mall", 1, 4, kind="Transfer")      # these stores are filled from a warehouse
        self.d.item("BASIC")
        for s, week in EIGHT.items():
            self.d.sold("BASIC", s, week * 26 - (951 if s == "Harbour Mall" else 0))      # 26 weeks
            self.d.level("BASIC", s, 1, 4, kind="Transfer")
        rule(self.d)

    def send(self, change):
        """Eight stores are more than a press waits for: the pass works them out."""
        super().send(change)
        self.run_pass()
        return self.c(change)["needs_look"], ""

    def plan(self, total=480, item="TRAIL2/Slate", where="Flagship", **more):
        return self.d.change("Launch", ("Add", item, where, {**SHARE, "similar_item": "TRAIL", "share_total": total, "share_rule": "Launch", "from_date": ahead(30), **more}), sales_from="2026-08-03", sales_to="2027-01-31")

    def by_store(self, change):
        out = {}
        for (s, z), p in self.lines(change).items():
            out.setdefault(s, {})[z.rsplit("-", 1)[1]] = p["first_qty"]
        return {s: [v.get(z, 0) for z in SIZES] for s, v in out.items()}

    def test_the_share_the_sizes_and_the_warehouses_buy(self):
        c = self.plan()
        self.approve(c)
        got = self.by_store(c)
        self.assertEqual({s: sum(got[s]) for s in EIGHT}, dict(zip(EIGHT, (48, 48, 48, 40, 33, 29, 24, 18))))
        self.assertEqual([got[s] for s in EIGHT], [[3, 7, 10, 10, 9, 6, 3], [3, 7, 9, 11, 9, 6, 3], [3, 8, 10, 10, 9, 5, 3], [2, 6, 8, 9, 8, 5, 2], [2, 5, 6, 8, 6, 4, 2], [2, 4, 6, 6, 6, 3, 2], [1, 4, 5, 5, 5, 3, 1], [1, 2, 4, 4, 3, 3, 1]])
        self.assertEqual(got["Central"], [29, 72, 96, 105, 91, 58, 29])      # 480: the eight stores' 288 and the 192 held back
        self.assertEqual({k: sum(x["qty"] for x in r["items"]) for k, r in self.requests(c).items()}, {("Purchase", "Central"): 480, **{("Material Transfer", s): q for s, q in zip(EIGHT, (48, 48, 48, 40, 33, 29, 24, 18))}})
        x = self.line(c)
        self.assertIn("First order: 288 shared among 8 stores by their weekly sales of this category, 18 to 48 a store (7: 17, 8: 43, 9: 58, 10: 63, 11: 55, 12: 35, 13: 17). 192 of the 480 held back.", x["what_happens"])
        self.assertIn("Central buys 480: 288 to send and 192 to keep.", x["what_happens"])
        self.assertEqual({k: x[k] for k in LAUNCH}, LAUNCH)      # the rule's four figures stand on the line now
        self.assertNotIn("a_store_gets", {k for k, v in x.items() if v})

    def test_a_size_that_no_store_gets_at_first_is_no_word_that_the_warehouse_was_told_nothing(self):
        """The walk of 26 December 2026: the change bought 190 pairs for the center, and said of the same shoe *none in stock or on order: buy it for the warehouse first*, for the sizes a store got none of."""
        c = self.plan(16, share_rule="", least_a_store=0, most_a_store=0, held_back=0)
        self.send(c)
        self.assertIn(0, [q for s, v in self.by_store(c).items() if s != "Central" for q in v])
        self.assertNotIn("none in stock or on order", self.c(c)["needs_look"])

    def test_nothing_to_buy_is_said_where_the_warehouse_has_it_all(self):
        for z in self.two.values():
            self.d.put("Bin", f"{z}@Central", item_code=z, warehouse="Central", actual_qty=500, ordered_qty=0, indented_qty=0)
        c = self.plan()
        self.send(c)
        self.assertEqual(self.c(c)["first_orders"].split("\n")[1], "Nothing is to be bought: the warehouses have it.")

    def test_what_the_whole_buy_costs_has_what_is_held_back_in_it(self):
        """The walk of 26 December 2026: 490 pairs for the stores read 20,150 at cost, and the 60 held back stood beside them without their 2,700. Here 288 go to stores and 192 stay, at 50 each: 24,000."""
        for z in self.two.values():
            self.d.put("Item Price", f"P{z}", item_code=z, price_list="Buying", currency="USD", price_list_rate=50, uom="Nos", supplier=None, customer=None, batch_no=None, valid_from=None, valid_upto=None)
        c = self.plan()
        self.approve(c)
        said = self.c(c)["first_orders"].split("\n")
        self.assertEqual((said[0], said[1:3]), ("288 units for 8 stores, 14,400 USD at cost.", ["480 bought for the warehouses that fill them.", "To buy in all: 480 units, 24,000 USD at cost."]))

    def test_a_least_that_cannot_be_met_holds_the_send(self):
        c = self.plan(200)                                   # 120 to send, and 8 x 18 is 144
        said, _ = self.send(c)
        self.assertIn("TRAIL2, Slate cannot be shared out. 8 stores with a least of 18 need 144, more than the 120 being sent. Lower the least, send more, or hold back less.", said)
        self.assertEqual((self.c(c)["workflow_state"], self.d.all(rng.NOTICE, range_change=c), self.c(c)["progress"]), (rng.DRAFT, [], ""))

    def test_what_no_store_may_take_is_bought_and_stays_and_the_total_that_avoids_it_is_named(self):
        c = self.plan(800)                                   # 480 to send; 8 x 48 is 384: 96 more than they may take
        self.approve(c)
        self.assertIn("TRAIL2, Slate: 96 could not be placed: every store is at its most of 48. They are bought and stay at Central. Make the total 639 to buy only what the stores get and what is held back.", self.c(c)["needs_look"])
        self.assertEqual(sum(self.by_store(c)["Central"]), 800)
        c = self.plan(639)                                   # 255 held back, 384 to send
        self.send(c)
        self.assertNotIn("could not be placed", self.c(c)["needs_look"])

    def test_a_figure_typed_over_stands_and_a_rule_changed_later_changes_no_line(self):
        c = self.plan(most_a_store=40)
        self.send(c)
        self.assertEqual({k: self.line(c)[k] for k in LAUNCH}, {**LAUNCH, "most_a_store": 40})
        self.d.step(c, "Take back")
        self.d.t[rng.RULE]["Launch"].update(least_a_store=1, held_back=0)
        x = self.line(c)
        x["held_back"] = 0                                   # and a nought typed over the 40 is a nought
        self.send(c)
        self.assertEqual({k: x[k] for k in LAUNCH}, {**LAUNCH, "most_a_store": 40, "held_back": 0})

    def test_another_rule_picked_on_the_form_brings_its_figures(self):
        c = self.plan(most_a_store=40)
        self.send(c)
        self.d.step(c, "Take back")
        rule(self.d, "Top-up", least_a_store=6, held_back=0)
        self.line(c)["share_rule"] = "Top-up"
        self.send(c)
        self.assertEqual({k: self.line(c)[k] for k in LAUNCH}, {**LAUNCH, "least_a_store": 6, "most_a_store": 40, "held_back": 0})

    def test_a_store_that_orders_it_already_gets_none_and_the_others_what_they_had(self):
        for z in self.two.values():
            self.d.level(z, "Harbour Mall", 1, 4, kind="Transfer")
        c = self.plan()
        self.send(c)
        got = self.by_store(c)
        self.assertEqual({s: sum(got[s]) for s in EIGHT}, dict(zip(EIGHT, (0, 48, 48, 40, 33, 29, 24, 18))))      # shared first, left out after
        self.assertIn("1 store orders it already: 240 of the 288 are drafted.", self.line(c)["what_happens"])

    def test_a_store_with_a_line_of_its_own_is_left_out_of_the_share(self):
        c = self.d.change("Launch", ("Add", "TRAIL2/Slate", "Flagship", {**SHARE, "similar_item": "TRAIL", "share_total": 90, "from_date": ahead(30)}),
                          ("Add", "TRAIL2/Slate", "Harbour Mall", {"first_order": buy.SAME, "a_store_gets": 10, "similar_item": "TRAIL", "from_date": ahead(30)}), sales_from="2026-08-03", sales_to="2027-01-31")
        self.send(c)
        got = self.by_store(c)
        # 90 by 48, 44, 36, 30, 26, 22 and 12 of 218: 19.8, 18.2, 14.9, 12.4, 10.7, 9.1, 5.0
        self.assertEqual({s: sum(got[s]) for s in EIGHT}, dict(zip(EIGHT, (10, 20, 18, 15, 12, 11, 9, 5))))

    def test_what_is_held_back_is_bought_though_every_store_orders_the_item_already(self):
        for z in self.two.values():
            for s in EIGHT:
                self.d.level(z, s, 1, 4, kind="Transfer")
        c = self.plan()
        self.send(c)
        got = self.by_store(c)
        self.assertEqual({s: sum(v) for s, v in got.items() if sum(v)}, {"Central": 192})
        self.assertIn("8 stores order it already: 0 of the 288 are drafted.", self.line(c)["what_happens"])

    def test_all_held_back_leaves_nothing_to_send(self):
        for held in (100, 400):
            said, _ = self.send(self.plan(held_back=held))
            self.assertIn("all of it is held back, so nothing is left to send. Hold back less than 100%, or set its first order to None", said)


class ShareTest(Firsts):
    """Main street: Oak Street sells twice what Mill Road does, Pier 9 nothing. They buy direct."""

    def share(self, total, item="TR2/Slate", **more):
        return self.launch(0, item, **{**SHARE, "share_total": total, **more})

    def got(self, change):
        out = {}
        for (s, _z), p in self.lines(change).items():
            out[s] = out.get(s, 0) + p["first_qty"]
        return out

    def test_by_the_similar_items_sales_a_store_that_sold_none_gets_the_least(self):
        self.d.item("BASIC")
        self.d.sold("BASIC", "Pier 9", 600)                  # by the category it would lead
        c = self.share(33, share_by=buy.BY_SIMILAR, least_a_store=3)
        self.approve(c)
        self.assertEqual(self.got(c), {"Oak Street": 20, "Mill Road": 10, "Pier 9": 3})      # 30 by two and one
        self.assertIn("33 shared among 3 stores by their weekly sales of RUNNER, 3 to 20 a store", self.line(c)["what_happens"])

    def test_by_the_similar_color_alone_where_one_is_named(self):
        old = self.d.style("GLIDE", ("9", "10"), ("Red", "Blue"))
        for c, s, q in (("Red", "Oak Street", 30), ("Red", "Mill Road", 10), ("Blue", "Mill Road", 200)):
            self.d.sold(old[c, "9"], s, q)
        c = self.share(40, similar_item="GLIDE", similar_color="Red", share_by=buy.BY_SIMILAR)
        self.send(c)
        self.assertEqual(self.got(c), {"Oak Street": 30, "Mill Road": 10, "Pier 9": 0})

    def test_with_no_warehouse_nothing_can_be_held(self):
        c = self.share(50, held_back=40, most_a_store=12)      # 30 to send, 20 held; by 2 to 1: 12 and 10... 12 and 12, and Pier 9 has no sales
        self.approve(c)
        self.assertEqual(self.got(c), {"Oak Street": 12, "Mill Road": 12, "Pier 9": 0})
        look = self.c(c)["needs_look"]
        self.assertIn("TR2, Slate: the 20 held back are not ordered. These stores buy direct, so there is no warehouse to hold them: name one under Filled from, or hold back nothing.", look)
        self.assertIn("TR2, Slate: 6 could not be placed: every store with sales is at its most of 12. They are not ordered.", look)
        self.assertEqual(sum(x["qty"] for r in self.requests(c).values() for x in r["items"]), 24)

    def test_no_store_sold_any_so_it_is_shared_evenly(self):
        self.d.item("CAP", supplier="Shoes Co")
        self.d.item("HAT")
        c = self.share(10, "CAP", similar_item="HAT", share_by=buy.BY_SIMILAR)
        self.send(c)
        self.assertEqual(sorted(self.got(c).values()), [3, 3, 4])
        self.assertIn("CAP: no store here sold any of HAT in these days, so it is shared evenly.", self.c(c)["needs_look"])
        self.assertIn("10 shared among 3 stores evenly, 3 to 4 a store", self.line(c)["what_happens"])

    def case(self, **more):
        self.d.item("OAT", supplier="Foods Co", purchase_uom="Case", uoms=[{"uom": "Case", "conversion_factor": 12}], **more)

    def test_what_is_bought_in_cases_is_shared_in_cases(self):
        self.case()
        c = self.share(100, "OAT", similar_item=None, most_a_store=70, least_a_store=6)      # 8 cases; 6 is one case, 70 is 5: 5, 2 or 3, 1
        self.approve(c)
        self.assertEqual(self.got(c), {"Oak Street": 60, "Mill Road": 24, "Pier 9": 12})      # 4.67 and 2.33 of the 7 that are left: 5 and 2
        self.assertIn("in whole units of 12", self.line(c)["what_happens"])
        self.assertIn("OAT: 4 of the total are less than a whole unit of 12, so no store gets them and they are not ordered.", self.c(c)["needs_look"])
        self.assertEqual({x["qty"] for r in self.requests(c).values() for x in r["items"]}, {5, 2, 1})
        said, _ = self.send(self.share(30, "OAT", similar_item=None, least_a_store=6, title="Small"))
        self.assertIn("3 stores with a least of 12, in whole units of 12, need 36, more than the 30 being sent. Lower the least, or send more.", said)

    def test_less_than_a_case_stays_at_the_warehouse_and_is_bought(self):
        self.case()
        self.d.store("Central", custom_is_retail_store=0)
        # 1,000, a quarter held: 750 to send is 62 cases and 6 more; 250 and those 6 are kept: 256, so 22 cases
        c = self.share(1000, "OAT", similar_item=None, held_back=25, filled_from="Central")
        self.approve(c)
        self.assertEqual((sum(v for s, v in self.got(c).items() if s != "Central"), self.got(c)["Central"]), (744, 264))
        self.assertIn("OAT: 6 of the total are less than a whole unit of 12, so no store gets them: they stay at Central.", self.c(c)["needs_look"])
        c = self.share(1000, "OAT", similar_item=None, held_back=25, filled_from="Central", most_a_store=240, title="Most")
        self.send(c)
        # Oak Street and Mill Road take 240 each, and Pier 9 has no sales: 264 of the 744 are left, with the 6
        self.assertIn("OAT: 264 could not be placed: every store with sales is at its most of 240. They are bought and stay at Central. Make the total 639 to buy only what the stores get and what is held back.", self.c(c)["needs_look"])
        self.assertIn("to keep 520", self.line(c)["what_happens"])

    def test_a_most_smaller_than_a_case_says_to_raise_it(self):
        self.case()
        c = self.share(100, "OAT", similar_item=None, most_a_store=10)
        self.send(c)
        self.assertIn("OAT: its most a store, 10, is less than one whole unit of 12, so no store gets any. Raise it.", self.c(c)["needs_look"])
        self.assertNotIn("Make the total", self.c(c)["needs_look"])

    def test_what_a_warehouse_sends_is_shared_in_single_units(self):
        self.case(warehouse="Central", default_material_request_type="Material Transfer")
        self.d.store("Central", custom_is_retail_store=0)
        c = self.share(100, "OAT", similar_item=None, for_warehouse=20)
        self.approve(c)
        self.assertEqual(self.got(c), {"Oak Street": 67, "Mill Road": 33, "Pier 9": 0, "Central": 120})      # 100 to send and 20 to keep: ten cases

    def test_what_cannot_be_shared_is_said_before_any_sale_is_read(self):
        for more, words in (({"total": 0}, "say how many of TR2, Slate the cluster gets in all, under Total for the cluster, or set its first order to None"), ({"total": 9.5}, "a total is shared in whole units"),
                            ({"in_packs": 1, "pack_size": 6}, "TR2, Slate is shared, and a pack is the same for each store: untick In packs, or choose The same for each store"), ({"by_size": "9: 2"}, "typed sizes are the same for each store: clear Size by size"),
                            ({"least_a_store": 9, "most_a_store": 6}, "its most a store, 6, is under its least, 9")):
            c = self.share(**{"total": 30, **more})
            self.d.calls.clear()
            said, _ = self.send(c)
            self.assertIn(words, said)
            self.assertFalse([x for x in self.d.calls if x[0] == "report"])

    def test_a_total_that_stands_beside_no_first_order_is_said(self):
        c = self.share(40, first_order=buy.NONE)
        self.send(c)
        self.assertIn("TR2, Slate at Main street: 40 in all stands on its line, and its First order is None, so nothing is drafted. Set it to By share, or clear the quantity.", self.c(c)["needs_look"])
        self.assertEqual(self.d.t.get(MR, {}), {})


class ViewTest(BuyCase):
    def test_what_the_view_shows_is_what_the_send_writes(self):
        rule(self.d, least_a_store=2, most_a_store=20, held_back=0)
        c = self.launch(("TR2/Slate", "Main street", {}), ("TR2/Sand", "Main street", {"first_order": buy.SAME, "a_store_gets": 5}))
        x = self.names(c)["TR2", "Slate", "Main street"]
        a = self.call("buy", c, cluster="Main street")
        self.assertEqual(a["rules"], [["Launch", buy.BY_CATEGORY, 2, 20, 0]])
        got = self.type(c, x, full=x, first_order=buy.SHARED, share_total=30, share_rule="Launch")["figs"][x]
        self.assertEqual({k: got["line"][k] for k in ("shared", "first", "share_total", "share_rule", *buy.OF_A_RULE)}, {"shared": 1, "first": 1, "share_total": 30, "share_rule": "Launch", "share_by": buy.BY_CATEGORY, "least_a_store": 2, "most_a_store": 20, "held_back": 0})
        self.assertEqual({s: v for s, _w, v in got["full"]["share"]}, {"Oak Street": 19, "Mill Road": 9, "Pier 9": 2})      # 28 by 3 and 1.5: 18.67 and 9.33
        self.assertEqual([w for _s, w, _v in got["full"]["share"]], [3.0, 1.5, 0])
        shown = {(s, self.new["Slate", z]): q for s, qs in got["full"]["by"] for (z, *_u), q in zip(got["sizes"], qs) if q}
        self.assertEqual(self.ask("send", **self.about(change=c))["waits"], 1)
        self.assertEqual(shown, {k: q for k, q in self.first(c).items() if "Slate" in k[1]})

    def test_what_it_is_shared_by_is_typed_on_the_page(self):
        self.d.item("BASIC")
        self.d.sold("BASIC", "Pier 9", 2000)
        self.d.t[rng.READING].clear()
        self.read()
        c = self.launch(("TR2/Slate", "Main street", {**SHARE, "share_total": 30}))
        x = self.names(c)["TR2", "Slate", "Main street"]
        self.assertEqual(max(self.split(c, full=x)[x]["full"]["share"], key=lambda v: v[2])[0], "Pier 9")
        f = self.type(c, x, full=x, share_by=buy.BY_SIMILAR)["figs"][x]
        self.assertEqual({s: v for s, _w, v in f["full"]["share"]}, {"Oak Street": 20, "Mill Road": 10, "Pier 9": 0})
        self.assertEqual(self.d.t[rng.LINE][x]["share_by"], buy.BY_SIMILAR)

    def test_a_least_too_high_is_said_on_the_line_and_the_others_stay(self):
        c = self.launch(("TR2/Slate", "Main street", {**SHARE, "share_total": 30, "least_a_store": 11}), ("TR2/Sand", "Main street", {"first_order": buy.SAME, "a_store_gets": 5}))
        x, y = (self.names(c)["TR2", k, "Main street"] for k in ("Slate", "Sand"))
        f = self.split(c, full=x)
        self.assertEqual((f[x]["wrong"], f[x]["units"]), ("TR2, Slate cannot be shared out. 3 stores with a least of 11 need 33, more than the 30 being sent. Lower the least, or send more.", 0))
        self.assertEqual((f[y].get("wrong"), f[y]["units"]), (None, 15))
        f = self.type(c, x, full=x, least_a_store=10)["figs"][x]      # three tens
        self.assertEqual(({v for _s, _w, v in f["full"]["share"]}, "wrong" in f), ({10}, False))

    def test_another_rule_replaces_the_last_ones_figures_and_none_leaves_them(self):
        rule(self.d)
        rule(self.d, "Top-up", share_by=buy.BY_SIMILAR, least_a_store=0, most_a_store=12, held_back=0)
        c = self.launch(("TR2/Slate", "Main street", {**SHARE, "share_total": 90}))
        x = self.names(c)["TR2", "Slate", "Main street"]
        self.type(c, x, share_rule="Launch")
        self.type(c, x, least_a_store=5)
        ln = self.d.t[rng.LINE][x]
        self.assertEqual([ln[k] for k in buy.OF_A_RULE], [buy.BY_CATEGORY, 5, 48, 40])
        self.type(c, x, share_rule="Top-up")
        self.assertEqual([ln[k] for k in buy.OF_A_RULE], [buy.BY_SIMILAR, 0, 12, 0])
        self.type(c, x, share_rule="")
        self.assertEqual((ln["share_rule"], [ln[k] for k in buy.OF_A_RULE]), (None, [buy.BY_SIMILAR, 0, 12, 0]))

    def test_a_rule_named_on_the_form_is_filled_in_with_what_is_typed_over_it(self):
        rule(self.d)
        c = self.launch(("TR2/Slate", "Main street", {**SHARE, "share_total": 90, "share_rule": "Launch"}))
        x = self.names(c)["TR2", "Slate", "Main street"]
        f = self.split(c)[x]["line"]
        self.assertEqual([f[k] for k in buy.OF_A_RULE], [buy.BY_CATEGORY, 18, 48, 40])      # shown, and not saved yet
        self.assertEqual(self.type(c, x, held_back=0)["figs"][x]["line"]["held_back"], 0)
        self.assertEqual([self.d.t[rng.LINE][x][k] for k in buy.OF_A_RULE], [buy.BY_CATEGORY, 18, 48, 0])

    def test_a_rule_deleted_meanwhile_is_said(self):
        c = self.launch(("TR2/Slate", "Main street", {**SHARE, "share_total": 90}))
        x = self.names(c)["TR2", "Slate", "Main street"]
        a = self.ask("first", **self.about(change=c, put=[{"name": x, "seen": self.d.t[rng.LINE][x]["modified"], "set": {"share_rule": "Gone"}}]))
        self.assertEqual((a["state"], a["why"]), ("refused", "This share rule was deleted meanwhile. Pick another."))


class OptionsTest(PageCase):
    """Three options are in Main street's range: CAP, and TR2 in Slate and in Sand. The planner wants four at most."""

    def setUp(self):
        super().setUp()
        self.d.t[rng.CLUSTER]["Main street"]["most_options"] = 4
        for i in ("CAP", "HAT", "BAG", "MUG"):
            self.d.item(i, group="Boots" if i == "MUG" else "Shoes")
        self.d.style("TR2", ("9", "10"), ("Slate", "Sand"))
        self.range("CAP")
        for k in ("Slate", "Sand"):
            self.range("TR2", color=k, pair_key=rng.key_of("TR2", "Main street", "", k))
        self.range("BAG", store="Oak Street")                # a store's own line is not its cluster's
        self.open()

    def said(self, *lines, **more):
        c = self.d.change("Spring", *lines, asked_by=self.who) if lines else ""
        return self.grid(change=c, **more)["options"]

    def test_a_style_in_one_color_is_one_and_so_is_an_item_with_no_colors(self):
        self.assertEqual(self.said(), {"Main street": "3 of the 4 options set for it"})      # Small has no number
        self.range("HAT", from_date=ahead(12))               # approved, and still to come
        self.assertEqual(self.said(), {"Main street": f"4 of the 4 options set for it on {rng.said(ahead(12))}"})

    def test_what_the_change_adds_and_takes_out_is_counted_on_the_day_the_last_has_joined(self):
        day = rng.said(ahead(20))
        self.assertEqual(self.said(("Add", "HAT", "Main street", {"from_date": ahead(5)}), ("Add", "MUG", "Main street", {"from_date": ahead(20)})), {"Main street": f"5 options on {day}, 1 over the 4 set for it"})      # MUG is of another item group
        # CAP's last day is before that day, and Slate's after it
        self.assertEqual(self.said(("Add", "HAT", "Main street", {"from_date": ahead(20)}), ("Take out", "CAP", "Main street", {"last_day": ahead(10)}), ("Take out", "TR2/Slate", "Main street", {"last_day": ahead(25)})), {"Main street": f"3 of the 4 options set for it on {day}"})
        self.assertEqual(self.said(("Take out", "TR2", "Main street")), {"Main street": "1 of the 4 options set for it"})      # the style goes in both its colors

    def test_the_heading_is_counted_again_after_a_press_and_the_approver_reads_it(self):
        a = self.grid()
        got = self.put({"item": "HAT", "cluster": "Main street", "does": "Add", "from_date": ahead(3), "seen": self.seen(a, "HAT")}, {"item": "BAG", "cluster": "Main street", "does": "Add", "from_date": ahead(3), "seen": self.seen(a, "BAG")})
        words = f"5 options on {rng.said(ahead(3))}, 1 over the 4 set for it"
        self.assertEqual(self.ask("options", **self.about(change=got["change"]))["options"], {"Main street": words})
        self.send(got["change"])
        d = self.c(got["change"])
        self.assertEqual((d["workflow_state"], d["totals"]), (rng.WAITING, f"Main street (3 stores): 2 items join. {words}."))      # it is said, never refused
        self.assertIn(f"Main street: {words}.", d["needs_look"])

    def test_a_first_plan_is_counted_too(self):
        c = self.d.change("First plan", ("Add", "HAT", "Main street"), ("Add", "MUG", "Main street"), starting_range=1)
        self.send(c)
        self.assertEqual((self.c(c)["totals"], self.c(c)["needs_look"]), ("Main street (3 stores): 2 items join. 5 options, 1 over the 4 set for it.", "Main street: 5 options, 1 over the 4 set for it."))

    def test_with_no_number_nothing_is_read_or_said(self):
        self.d.t[rng.CLUSTER]["Main street"]["most_options"] = 0
        self.d.calls.clear()
        self.assertEqual(self.said(), {})
        self.assertFalse([x for x in self.d.calls if x[:2] == ("rows", rng.RANGE) and x[2][0][0] == "cluster"])


class MadeTest(PageCase):
    def test_the_values_of_an_item_groups_styles_in_the_retailers_own_order(self):
        self.d.style("TR2", ("9", "10", "XS"), ("Slate", "Sand"))
        self.d.style("RUNNER", ("9",), ("Slate",))
        self.d.item("CAP")
        self.d.style("BOOT", ("12",), ("Tan",), group="Boots")
        self.d.t["Item"]["RUNNER-Slate-9"]["disabled"] = 1
        self.d.item("RUNNER-Sand-10", of="RUNNER", attrs={"Color": "Sand", "Size": "10"})
        self.open()
        a = self.ask("attributes", **self.about())
        self.assertEqual(a["attributes"], [["Color", 1, ["Sand", "Slate"]], ["Size", 0, ["XS", "9", "10"]]])
        self.assertEqual({k: sorted(v) for k, v in a["has"].items()}, {"TR2": [0, 1, 2, 3, 4], "RUNNER": [0, 4]})      # the size that is disabled counts no more


class FigureTest(unittest.TestCase):
    def test_a_line_takes_a_rules_figures_once(self):
        r = {"name": "Launch", **LAUNCH}
        got = buy.of_rule({"most_a_store": 40}, r)
        self.assertEqual({k: got.get(k) for k in buy.OF_A_RULE}, {**LAUNCH, "most_a_store": None})
        self.assertEqual(buy.of_rule({**got, "most_a_store": 40}, {**r, "least_a_store": 1}), {})
        self.assertEqual(json.loads(got["rule_filled"])["rule"], "Launch")

    def test_what_is_held_back_is_rounded_down(self):
        self.assertEqual([buy.held_of({"share_total": t, "held_back": h}) for t, h in ((480, 40), (101, 33.3), (7, 0))], [(288, 192), (68, 33), (7, 0)])


if __name__ == "__main__":
    unittest.main()
