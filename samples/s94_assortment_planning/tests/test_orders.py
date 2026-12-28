"""S94's first orders end to end against the stand-in retailer: a color planned by itself, the size split, the drafts, the level that
waits for its goods, what a warehouse buys, and what becomes of each request. The day is 12 February 2027."""

import base64
import hashlib
import hmac
import json
import os
import sys
import time
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "service"), os.path.dirname(HERE)]
import buy  # noqa: E402
import grid  # noqa: E402
import retailer  # noqa: E402
import rng  # noqa: E402
from standin import TODAY, ago, ahead  # noqa: E402
from test_service import SEASON, Case  # noqa: E402

SAME = {"first_order": buy.SAME}
MR, PO = "Material Request", "Purchase Order"


class Firsts(Case):
    def setUp(self):
        super().setUp()
        # last season's runner: at Oak Street 26 of size 9 and 52 of size 10 in 182 days; at Mill Road half of that; never at Pier 9
        self.old = self.d.style("RUNNER", ("9", "10", "11"), supplier="Shoes Co")
        for s, k in (("Oak Street", 2), ("Mill Road", 1)):
            self.d.sold(self.old["Black", "9"], s, 13 * k)
            self.d.sold(self.old["Black", "10"], s, 26 * k)
        self.new = self.d.style("TR2", ("9", "10"), ("Slate", "Sand"), supplier="Shoes Co")
        for z in self.new.values():
            self.d.t["Item"][z]["price"] = 120
        self.d.put("POS Profile", "Oak till", warehouse="Oak Street", disabled=0)

    def launch(self, gets=6, item="TR2/Slate", where="Main street", title="Launch", days=30, **more):
        change = {k: more.pop(k) for k in ("start_levels", "starting_range") if k in more}
        return self.d.change(title, ("Add", item, where, {**SAME, "similar_item": "RUNNER", "a_store_gets": gets, "from_date": ahead(days), **more}), **SEASON, **change)

    def look(self, change):
        """What to do today, without the line that says when it was read."""
        look, _, read = (self.c(change)["first_look"] or "").partition("\nRead at ")
        self.assertEqual(bool(look), bool(read))
        return look

    def requests(self, change=None):
        return {(r["material_request_type"], r["items"][0]["warehouse"]): r for r in self.d.t.get(MR, {}).values() if change in (None, r[rng.FIELD])}

    def lines(self, change, **where):
        return {(p["store"], p["item"]): p for p in self.pairs(change, **where)}

    def sent(self, change):
        """Sent, approved, and every draft submitted."""
        self.approve(change)
        self.d.submit(*(r["name"] for r in self.requests(change).values()))
        return self.requests(change)

    def arrive(self, request, *items):
        for x in list(self.d.t[MR][request]["items"]):
            if not items or x["item_code"] in items:
                self.d.receive(self.d.order(request, x["item_code"]))


class SaidTest(Firsts):
    """What the approver reads: the walk of 26 December 2026."""

    def test_two_colors_of_a_style_are_weeks_of_its_sales_together(self):
        """RUNNER sold in two colors, 2.2 a week in all; Slate and Sand bring 6 a store each. 12 for 2.2 a week is five weeks, not three and three."""
        red = self.d.style("RUNNER", ("9",), ("Red",), supplier="Shoes Co")
        self.d.sold(red["Red", "9"], "Oak Street", 1)
        c = self.d.change("Launch", *(("Add", f"TR2/{z}", "Main street", {**SAME, "similar_item": "RUNNER", "a_store_gets": 6, "from_date": ahead(30)}) for z in ("Slate", "Sand")), **SEASON)
        self.send(c)
        said = [x["what_happens"] for x in self.d.all(rng.LINE) if x["range_change"] == c]
        self.assertEqual(len(said), 2)
        for x in said:
            self.assertIn("With its 2 colors here, about 5 weeks of sales: RUNNER, all its colors together, sells 2.3 a week", x)
        packs = self.d.change("Packs", *(("Add", f"TR2/{z}", "Main street", {**SAME, "similar_item": "RUNNER", "a_store_gets": 2, "in_packs": 1, "by_size": "9: 2, 10: 4", "from_date": ahead(30)}) for z in ("Slate", "Sand")), **SEASON)
        self.send(packs)                                     # two packs of six in each color: 24 a store, whether a pack's size is typed or its sizes are
        self.assertIn("With its 2 colors here, about 11 weeks", next(x["what_happens"] for x in self.d.all(rng.LINE) if x["range_change"] == packs))
        self.send(one := self.launch(title="One"))
        self.assertIn("About 3 weeks of sales: RUNNER, all its colors together, sells 2.3 a week", self.line(one)["what_happens"])

    def test_what_will_not_come_is_read_first_and_a_small_thing_many_lines_share_once(self):
        small = [f"TR2, {z}: in 3 stores the first quantity of some sizes is not above the starting level, so the first reorder follows as soon as the goods arrive. 9 at Oak Street: first 1, level 1, reorders 3." for z in ("Slate", "Sand")]
        look = [small[0], "TR2, Slate: RUNNER was not made in it, so 2 sizes start from Black, the color that sold most in these stores.", small[1], "LARK: no starting level in 2 stores. Nothing will be ordered for it there."]
        self.assertEqual(rng.worst_first(look), [look[3], look[1], "The first quantity of some sizes is not above the starting level, so the first reorder follows as soon as the goods arrive: TR2, Sand in 3 stores, TR2, Slate in 3 stores."])
        self.assertEqual(rng.worst_first([small[0], look[1]]), [look[1], small[0]])      # one line's stays as it is
        self.assertEqual(len(rng.worst_first([*small, *(x.replace("3 stores", "6 stores") for x in small)])), 1)      # the same colors in a second cluster


class DraftTest(Firsts):
    def test_a_first_order_is_split_by_what_the_similar_item_sold_and_drafted_a_store(self):
        c = self.launch()
        self.approve(c)
        # 39 of size 9 and 78 of size 10 sold: a third and two thirds, dealt over three stores of six: 2 and 4 in each
        got = {k: (p["first_qty"], p["first_kind"], p["first_state"]) for k, p in self.lines(c).items()}
        z9, z10 = self.new["Slate", "9"], self.new["Slate", "10"]
        self.assertEqual(got, {(s, z): (q, "Purchase", "Drafted") for s in ("Oak Street", "Mill Road", "Pier 9") for z, q in ((z9, 2), (z10, 4))})
        self.assertEqual({(p["color"], p["size"]) for p in self.lines(c).values()}, {("Slate", "9"), ("Slate", "10")})      # a store reads its sizes in the list: the item's number is cut short there
        oak = next(x for x in self.d.all(rng.NOTICE) if x["range_change"] == c and x["store"] == "Oak Street")
        self.assertEqual([p["size"] for p in oak["lines"]], ["9", "10"])      # in their own order: the item number of 10 comes before that of 9
        r = self.requests(c)
        self.assertEqual({k: sorted((x["item_code"], x["qty"]) for x in v["items"]) for k, v in r.items()}, {("Purchase", s): sorted([(z9, 2), (z10, 4)]) for s in ("Oak Street", "Mill Road", "Pier 9")})
        one = r["Purchase", "Oak Street"]
        # in range from 14 March, a lead time of 7 days: submit by 7 March
        self.assertEqual((one["title"], one["schedule_date"], one["docstatus"], one[rng.FIELD]), ("Oak Street: submit by 7 Mar 2027, Launch", "2027-03-14", 0, c))
        x, d = self.line(c), self.c(c)
        self.assertIn("First order: 6 for each of 3 stores, 18 in all (9: 6, 10: 12). About 3 weeks of sales: RUNNER sells 2.2 a week in a store that has it. 2,160 USD at list price.", x["what_happens"])      # 78 and 39 in 26 weeks: 3 and 1.5; 2.25 on average
        self.assertEqual(d["first_orders"].split("\n"), ["18 units for 3 stores, 2,160 USD at list price.", "3 draft requests: 3 to buy. Your buyer submits them: nothing is ordered before that.", "Submit the first by 7 Mar 2027."])
        self.assertEqual((d["submit_by"], d["to_draft"]), ("2027-03-07", 0))

    def test_the_store_that_sells_most_is_dealt_first(self):
        # one pair each, two sizes that sold alike: the first goes to size 9, the second to size 10
        self.d.sold(self.old["Black", "9"], "Oak Street", 52)
        self.d.sold(self.old["Black", "9"], "Mill Road", 26)
        c = self.launch(1)
        self.send(c)
        got = {s: z[-1] for (s, z), p in self.lines(c).items() if p["first_qty"]}
        self.assertEqual(got, {"Oak Street": "9", "Mill Road": "0", "Pier 9": "9"})      # Mill Road comes before Oak Street by name

    def test_the_figures_drafted_are_the_figures_approved(self):
        c = self.launch()
        self.send(c)
        before = {k: p["first_qty"] for k, p in self.lines(c).items()}
        self.d.sold(self.old["Black", "9"], "Oak Street", 900)      # sales that came in while it waited
        self.d.step(c, "Approve")
        self.run_pass()
        self.assertEqual({(r["items"][0]["warehouse"], x["item_code"]): x["qty"] for r in self.requests(c).values() for x in r["items"]}, before)

    def test_only_the_color_named_is_ranged_and_the_plan_names_it(self):
        c = self.launch()
        self.approve(c)
        self.assertEqual({p["item"] for p in self.pairs(c)}, {self.new["Slate", "9"], self.new["Slate", "10"]})
        (x,) = self.d.all(rng.RANGE)
        self.assertEqual((x["item"], x["color"], x["cluster"]), ("TR2", "Slate", "Main street"))

    def test_what_is_wrong_with_a_first_order_is_said_before_the_send(self):
        self.d.item("CAP")
        for line, words in (({"item": "TR2"}, "is made in 2 colors: Sand, Slate. A first order is given color by color: name one"), ({"item": "TR2/Pink"}, "TR2 is not made in Pink: it is made in Sand, Slate"),
                            ({"item": "TR2/Slate", "gets": 0}, "say how many of TR2, Slate a store gets, or set its first order to None"), ({"item": "TR2/Slate", "gets": 2.5}, "a first order is in whole units"),
                            ({"item": "TR2/Slate", "similar_color": "Pink"}, "the similar item RUNNER is not made in Pink"), ({"item": "CAP/Red", "similar_item": None}, "CAP is not made in Red, or in any color: leave Color blank"),
                            ({"item": "TR2/Slate", "starting_range": 1}, "a starting range writes down what the stores sell already, so it carries no first order")):
            c = self.launch(**{"gets": 6, **line})
            said, _ = self.send(c)
            self.assertIn(words, said)
            self.assertEqual((self.c(c)["workflow_state"], self.d.all(rng.NOTICE, range_change=c)), (rng.DRAFT, []))

    def test_a_similar_item_that_sold_nothing_gives_no_split_and_the_line_says_what_to_do(self):
        self.d.style("QUIET", ("9", "10"))
        c = self.launch(similar_item="QUIET")
        said, _ = self.send(c)
        self.assertIn("Nothing was sold in these stores and dates, so there is no split. Type the shares, or pick a size curve that has some.", said)
        (curve,) = self.d.all(rng.CURVE)                     # it is there to be typed on
        for r, share in zip(curve["sizes"], ("40", "60")):
            r["yours"] = share
        self.approve(c)
        self.assertEqual(sorted(p["first_qty"] for p in self.pairs(c)), [2, 2, 3, 3, 4, 4])      # 40 and 60 of 18: 7.2 and 10.8

    def test_more_for_a_warehouse_nobody_named_is_not_ordered_and_says_so(self):
        c = self.launch(for_warehouse=40)
        self.approve(c)
        self.assertIn("TR2, Slate: the 40 for the warehouse are not ordered. These stores buy direct: name a warehouse under Filled from to buy them.", self.c(c)["needs_look"])
        self.assertEqual({k[1] for k in self.requests(c)}, {"Oak Street", "Mill Road", "Pier 9"})

    def test_shares_typed_after_a_refused_send_stand_the_next_day_with_no_dates_typed(self):
        self.d.style("QUIET", ("9", "10"))
        c = self.d.change("Launch", ("Add", "TR2/Slate", "Oak Street", {**SAME, "similar_item": "QUIET", "a_store_gets": 10, "from_date": ahead(40)}))
        self.send(c)
        (curve,) = self.d.all(rng.CURVE)
        self.assertEqual(self.line(c)["size_curve"], curve["name"])      # the line leads to where she types them
        for r, share in zip(curve["sizes"], ("40", "60")):
            r["yours"] = share
        self.run_pass(1)                                     # the 90 days before today are others by now
        self.approve(c)
        self.assertEqual((len(self.d.all(rng.CURVE)), sorted(p["first_qty"] for p in self.pairs(c))), (1, [4, 6]))

    def test_a_style_made_in_colors_alone_takes_a_first_order(self):
        for code, colors in (("BAG", ("Black",)), ("BAG2", ("Tan", "Red"))):
            self.d.item(code, has_variants=1)
            for k in colors:
                self.d.item(f"{code}-{k}", of=code, attrs={"Color": k}, supplier="Shoes Co")
        self.d.sold("BAG-Black", "Oak Street", 52)
        c = self.launch(5, "BAG2/Tan", where="Oak Street", similar_item="BAG")
        self.approve(c)
        self.assertEqual([(x["item_code"], x["qty"]) for x in self.requests(c)["Purchase", "Oak Street"]["items"]], [("BAG2-Tan", 5)])
        self.assertEqual((self.d.all(rng.CURVE), self.line(c)["size_curve"]), ([], None))
        self.assertIn("First order: 5 for 1 store. About 2 weeks of sales: BAG sells 2 a week", self.line(c)["what_happens"])

    def test_a_warehouse_named_for_stores_that_buy_direct_is_said(self):
        self.d.store("Central", custom_is_retail_store=0)
        c = self.launch(filled_from="Central", for_warehouse=40)
        self.send(c)
        self.assertIn("TR2, Slate: 3 stores buy direct, so Central sends them nothing. A store's reorder levels say how it is supplied: Purchase, or Material Transfer.", self.c(c)["needs_look"])
        self.assertIn("Central buys 40 to keep 40.", self.line(c)["what_happens"])

    def test_a_quantity_with_no_first_order_asked_for_is_said(self):
        c = self.launch(first_order="None", where="Oak Street")
        self.approve(c)
        self.assertIn("TR2, Slate at Oak Street: 6 a store stands on its line, and its First order is None, so nothing is drafted.", self.c(c)["needs_look"])
        self.assertFalse(self.requests(c))

    def test_what_the_approver_reads_of_a_curve_too_few_sold_for(self):
        few = self.d.style("FEW", ("9", "10"), supplier="Shoes Co")
        self.d.sold(few["Black", "9"], "Oak Street", 5)
        c = self.launch(where="Oak Street", similar_item="FEW")
        self.send(c)
        self.assertIn("TR2, Slate: its sizes are split by only 5 sold: too few to trust.", self.c(c)["needs_look"])
        c = self.launch(1, where="Oak Street")
        self.send(c)
        self.assertIn("First order: 1 for 1 store (9: 0, 10: 1). Less than a week of sales: RUNNER sells 2.2 a week in a store that has it.", self.line(c)["what_happens"])

    def test_a_buy_is_raised_to_the_least_order_and_rounded_to_whole_cases(self):
        self.d.item("OAT", purchase_uom="Case", uoms=[{"uom": "Case", "conversion_factor": 12}, {"uom": "Nos", "conversion_factor": 1}], min_order_qty=50, supplier="Foods Co")
        c = self.launch(30, "OAT", similar_item=None)
        self.approve(c)
        self.assertEqual([(x["qty"], x["uom"], x["conversion_factor"], x["stock_qty"]) for r in self.requests(c).values() for x in r["items"]], [(5, "Case", 12, 60)] * 3)
        self.assertIn("180 for 90 planned: 90 added in the stores that buy, to reach whole units of 12 and the item's least order of 50.", self.line(c)["what_happens"])

    def test_an_item_with_no_usual_supplier_is_named_before_the_approval(self):
        self.d.item("NEW")
        self.d.item("OLD", brand="Acme")
        self.d.put("Brand", "Acme", item_defaults=[{"company": "Ace", "default_supplier": "Acme Co"}])
        self.d.tables["Item Default"] = "item_defaults"
        c = self.d.change("Two", *(("Add", i, "Main street", {**SAME, "a_store_gets": 5}) for i in ("NEW", "OLD")))
        self.send(c)
        self.assertIn("NEW has no usual supplier on the item, its group or its brand: PO Builder will leave it out of the orders.", self.c(c)["needs_look"])
        self.assertNotIn("OLD has no usual supplier", self.c(c)["needs_look"])

    def test_a_change_approved_after_its_day_drafts_requests_required_today_and_says_so(self):
        c = self.launch(days=3)
        self.send(c)
        self.assertIn("TR2, Slate: in range from 15 Feb 2027, which is too soon for its first order to arrive in time in 3 stores: submit it today.", self.c(c)["needs_look"])
        self.d.step(c, "Approve")
        self.run_pass(9)                                     # 21 February
        r = self.requests(c)["Purchase", "Oak Street"]
        self.assertEqual((r["title"], r["schedule_date"]), ("Oak Street: submit by 21 Feb 2027, Launch", "2027-02-21"))

    def test_a_change_approved_weeks_late_says_so_and_waits_a_week_from_today(self):
        c = self.launch(where="Oak Street", days=20)         # to be submitted by 25 February
        self.send(c)
        self.run_pass(40)
        self.d.step(c, "Approve")
        self.run_pass()
        (p, _q), today = self.pairs(c), ahead(40)
        self.assertEqual((p["first_by"], p["first_submit"]), (today, today))
        self.assertIn("The change was approved 27 days after the first was to be submitted, so goods may come after their first day.", self.look(c))
        self.d.submit(*(r["name"] for r in self.requests(c).values()))
        self.run_pass(41)
        self.assertNotIn("nothing arrived a week after", self.look(c) or "")
        self.assertIn("This press is for", self.svc.start(self.d, c, "")[0])

    def test_a_pass_cut_off_after_a_draft_makes_no_second_one(self):
        c = self.launch()
        self.send(c)
        self.d.step(c, "Approve")
        writes = []

        def fail(what, *about):
            if what == "update" and about[0] == rng.NOTICE and self.d.t.get(MR):
                writes.append(1)
                return self.svc_error()
        self.d.fail = fail
        self.svc.pass_site(self.d, 900)
        self.assertTrue(writes and len(self.d.t[MR]) == 1)
        self.d.fail = None
        self.run_pass()
        self.assertEqual((len(self.d.t[MR]), {p["first_state"] for p in self.pairs(c)}), (3, {"Drafted"}))

    @staticmethod
    def svc_error():
        import app
        return app.TenantError("PUT -> timed out")

    def test_a_request_the_site_refuses_says_why_and_is_tried_again_the_next_day(self):
        c = self.launch()
        z = self.new["Slate", "9"]
        self.d.t["Item"][z]["refused"] = 1
        self.approve(c)
        self.assertEqual((len(self.d.t.get(MR, {})), {p["first_state"] for p in self.pairs(c)}), (0, {f"iVendNext refused the request: Item {z} is not active or end of life has been reached"}))
        self.assertIn(f"Not drafted for Mill Road, Oak Street, Pier 9: iVendNext refused the request: Item {z}", self.look(c))
        self.d.t["Item"][z]["refused"] = 0
        self.run_pass()
        self.assertFalse(self.d.t.get(MR))                   # not every five minutes
        self.run_pass(1)
        # and the buyer reads which to submit, for whom and by when, weeks before the day (the walk of 26 December 2026: the number stood only in the window of one size)
        by = {r["items"][0]["warehouse"]: r["name"] for r in self.d.t[MR].values()}
        self.assertEqual((len(self.d.t[MR]), self.look(c)), (3, "Drafted, to buy: " + ", ".join(f"{by[s]} for {s} by 7 Mar 2027" for s in sorted(by, key=by.get)) + "."))


class LevelTest(Firsts):
    """A first order and a starting level never order the same goods."""

    def test_nothing_starts_the_level_but_the_goods(self):
        z9, z10 = self.new["Slate", "9"], self.new["Slate", "10"]
        self.d.put("Bin", f"{z9}@Oak Street", item_code=z9, warehouse="Oak Street", actual_qty=2, ordered_qty=0, indented_qty=0)      # two old pairs
        c = self.launch()
        r = self.sent(c)["Purchase", "Oak Street"]["name"]
        self.run_pass(40)                                    # its day has long passed
        self.assertEqual([self.d.row(z, s) for z in (z9, z10) for s in ("Oak Street", "Mill Road", "Pier 9")], [None] * 6)
        self.assertEqual(self.c(c)["how_far"], "Under way: 3 requests submitted, goods still to come, 6 levels wait for their first order.")
        self.arrive(r, z9)
        self.run_pass(41)
        # Oak Street's own sales of the old size 9: 26 in 182 days, so 1 and 4; its size 10 has not come
        self.assertEqual((self.d.row(z9, "Oak Street"), self.d.row(z10, "Oak Street"), self.d.row(z9, "Mill Road")), ((1, 4, 0, None), None, None))
        self.assertEqual((self.lines(c)["Oak Street", z9]["first_state"], self.lines(c)["Oak Street", z9]["result"]), ("Arrived 2", rng.STARTED))

    def test_one_sent_and_sold_before_the_pass_starts_it_all_the_same(self):
        c = self.launch(1, where="Oak Street")
        r = self.sent(c)["Purchase", "Oak Street"]
        self.arrive(r["name"])                               # and its shelf is empty again: the request still says it came
        self.run_pass(1)
        self.assertEqual(self.d.row(r["items"][0]["item_code"], "Oak Street")[:2], (2, 8))      # size 10: 52 in 182 days: 2 and 8

    def test_a_size_that_gets_none_of_the_first_order_starts_on_its_own_day(self):
        c = self.launch(1, where="Oak Street")               # one pair: size 10 gets it
        self.approve(c)
        self.run_pass(21)                                    # in range from 14 March, less 7, less 2: 5 March
        self.assertEqual((self.d.row(self.new["Slate", "9"], "Oak Street"), self.d.row(self.new["Slate", "10"], "Oak Street")), ((1, 4, 0, None), None))

    def test_a_first_quantity_at_its_level_is_said_before_the_approval(self):
        c = self.launch(3, where="Oak Street")               # 1 and 2; the levels are 1 and 2
        self.send(c)
        self.assertIn("TR2, Slate: in 1 store the first quantity is not above the starting level, so the first reorder follows as soon as the goods arrive. 9 at Oak Street: first 1, level 1, reorders 4.", self.c(c)["needs_look"])

    def test_a_press_that_starts_levels_in_many_stores_says_how_many_are_left(self):
        # four seconds a notice: Desk waits ten, so the first store is done and the press says to press again
        c = self.launch()
        self.approve(c)
        stores = {s for (_k, s) in self.requests(c)}
        for r in list(self.d.t[MR]):
            del self.d.t[MR][r]
        self.run_pass(40)
        real, late, update = time.monotonic, [0.0], self.d.update

        def slow(doctype, *about):
            late[0] += 4 * (doctype == rng.NOTICE)
            return update(doctype, *about)
        said = []
        for _ in stores:
            late[0] = 0.0
            with unittest.mock.patch.object(self.d, "update", slow), unittest.mock.patch.object(time, "monotonic", lambda: real() + late[0]):
                said.append(self.svc.start(self.d, c, ""))
            self.assertLessEqual(late[0], 8)
        self.assertGreater(len(stores), 1)
        self.assertIn("more are left: press Start the levels now again.", said[0][0])
        self.assertEqual((said[0][1], said[-1][1], "left" in said[-1][0]), ("warning", "success", False))
        self.run_pass()
        self.assertEqual(self.c(c)["how_far"], "Carried out.")

    def test_a_deleted_draft_starts_nothing_until_a_person_says_so(self):
        c = self.launch(where="Oak Street")
        self.approve(c)
        del self.d.t[MR][self.requests(c)["Purchase", "Oak Street"]["name"]]
        self.run_pass(40)
        self.assertEqual([self.d.row(z, "Oak Street") for z in self.new.values()], [None] * 4)
        self.assertIn("TR2, Slate at Oak Street: its first order was deleted, and none arrived. Press Start the levels now, or leave it.", self.look(c))
        self.assertEqual((self.c(c)["carried_out"], self.c(c)["how_far"]), (0, "Not yet: 2 levels wait for their first order."))
        self.assertEqual(self.svc.start(self.d, c, "")[0], "2 levels start within five minutes, and order their items from then on.")
        self.run_pass()
        self.assertEqual((self.d.row(self.new["Slate", "9"], "Oak Street"), self.c(c)["how_far"], self.look(c)), ((1, 4, 0, None), "Carried out.", ""))

    def test_a_press_leaves_the_levels_whose_goods_are_coming(self):
        c = self.launch()
        r = self.sent(c)
        del self.d.t[MR][r["Purchase", "Mill Road"]["name"]]
        self.run_pass(1)
        n = next(x["name"] for x in self.d.all(rng.NOTICE, range_change=c) if x["store"] == "Oak Street")
        said, _ = self.svc.start(self.d, n, "", True)
        self.assertTrue(said.startswith("2 levels here wait for their first order to arrive, and start then."), said)
        self.assertIn("2 levels start", self.svc.start(self.d, c, "")[0])
        self.assertEqual({p["store"] for p in self.pairs(c) if not p["waits"]}, {"Mill Road"})

    def test_sent_a_week_ago_with_nothing_arrived_may_be_handed_over(self):
        c = self.launch(where="Oak Street", days=10)
        r = self.sent(c)["Purchase", "Oak Street"]["name"]
        self.run_pass(16)                                    # six days after its day
        self.assertIn("wait for their first order", self.svc.start(self.d, c, "")[0])
        self.run_pass(17)
        self.assertEqual(self.look(c), f"Submitted, and nothing arrived a week after its day: {r} for Oak Street.")
        self.assertIn("2 levels start", self.svc.start(self.d, c, "")[0])

    def test_an_order_closed_with_none_delivered_and_one_with_some(self):
        c = self.launch(where="Oak Street")
        z9, z10 = self.new["Slate", "9"], self.new["Slate", "10"]
        r = self.sent(c)["Purchase", "Oak Street"]["name"]
        some, none = self.d.order(r, z10), self.d.order(r, z9)
        self.d.receive(some, 3)
        for p in (some, none):
            self.d.t[PO][p]["status"] = "Closed"
        self.run_pass(1)
        got = self.lines(c)
        self.assertEqual((got["Oak Street", z10]["first_state"], got["Oak Street", z9]["first_state"]), ("Closed with 1 not delivered", "Closed with 2 not delivered"))
        self.assertEqual((self.d.row(z10, "Oak Street"), self.d.row(z9, "Oak Street")), ((2, 8, 0, None), None))
        self.assertEqual(self.look(c).split("\n"), ["TR2, Slate at Oak Street: its first order was closed, and none arrived. Press Start the levels now, or leave it.", "TR2, Slate at Oak Street: closed with some not delivered."])

    def test_a_request_canceled_and_amended_is_followed_under_its_new_number(self):
        c = self.launch(where="Oak Street")
        r = self.sent(c)["Purchase", "Oak Street"]
        r.update(docstatus=2, status="Cancelled")
        self.d.put(MR, r["name"] + "-1", **{**{k: v for k, v in r.items() if k not in ("name", "doctype", "creation", "modified")}, "docstatus": 1, "status": "Pending", "amended_from": r["name"], "items": [dict(x, name=x["name"] + "b") for x in r["items"]]})
        self.run_pass(1)
        self.assertEqual({(p["request"], p["first_state"]) for p in self.pairs(c)}, {(r["name"] + "-1", "Submitted")})

    def test_no_level_where_none_was_asked_for(self):
        for change, line, want in ((0, rng.AS_THE_CHANGE, 0), (0, "Yes", 2), (1, "No", 0)):
            with self.subTest(change=change, line=line):
                c = self.launch(where="Oak Street", title=f"One-off {change} {line}", start_levels=change, level_too=line)
                self.send(c)
                self.assertEqual((sum(p["waits"] for p in self.pairs(c)), {p["result"] for p in self.pairs(c)}), (want, {"" if want else rng.NEVER}))
                self.assertEqual("No reorder level starts: none was asked for." in self.line(c)["what_happens"], not want)
                self.d.step(c, "Take back")
                self.run_pass()

    def test_how_far_it_is_is_never_cut_inside_a_word(self):
        days = [(rng.JOIN, "2026-12-31"), (rng.LEAVE, "2027-08-16")]
        said = rng.carried(days, 0, 2241, 2283, (122, 104))
        self.assertEqual((said, len(said) <= 140), ("Under way: 104 requests submitted, 122 still drafts, levels start on 31 Dec 2026 and ordering stops on 16 Aug 2027.", True))
        self.assertTrue(all(len(rng.carried(days, 0, 2241, 2283, asked, begun)) <= 140 for asked in ((0, 0), (1122, 0), (0, 1122), (1122, 1104)) for begun in (True, False)))

    def test_a_request_submitted_is_read_by_the_next_pass(self):
        """Ten minutes after the buyer had submitted all ten, the change still told her to."""
        c = self.launch()
        self.approve(c)
        self.assertEqual(self.c(c)["how_far"], "Under way: 3 requests drafted for a buyer to submit, 6 levels wait for their first order.")
        first = self.requests(c)["Purchase", "Oak Street"]["name"]
        self.d.submit(first)
        self.d._stamp(self.d.t[MR][first])
        self.run_pass()
        self.assertEqual(self.c(c)["how_far"], "Under way: 1 request submitted, 2 still drafts, 6 levels wait for their first order.")
        self.assertNotIn(first, self.c(c)["first_look"])
        self.d.calls.clear()
        for r in self.d.t[MR].values():                      # nothing has moved for an hour: nothing is read again
            r["modified"] = "2027-02-12 05:00:00.000001"
        self.run_pass()
        self.assertEqual([k for k in self.d.calls if k[0] == "update" and k[1] == rng.CHANGE], [])

    def test_two_changes_whose_requests_moved_take_turns(self):
        """A pass begins none after a minute: were they read by name, the first would be read at each pass and the second not before tomorrow."""
        a, b = self.launch(title="A"), self.launch(title="B", item="TR2/Sand")
        for c in (a, b):
            self.approve(c)
            for r in self.requests(c).values():
                self.d._stamp(self.d.t[MR][r["name"]])
        from retailer import Site
        read, was = [], self.svc.follow_change
        self.svc.follow_change = lambda door, site, name, since, again=False: (read.append(name), was(door, site, name, since, again))
        for late in (a, b):                                  # the one saved last waits
            self.d._stamp(self.d.t[rng.CHANGE][late])
            read.clear()
            self.svc.follow_moved(self.d, Site(self.d, self.svc.now()), float("inf"))
            self.assertEqual(read, [c for c in (a, b) if c != late] + [late])

    def test_approved_with_no_request_yet_it_has_not_begun(self):
        self.assertEqual(rng.carried([], 0, 6, 6), "Not yet: its first orders are still to be drafted, 6 levels wait for their first order.")
        self.assertEqual(rng.carried([(rng.JOIN, "2027-02-20")], 0), "Not yet: reorder levels start on 20 Feb 2027.")
        self.assertEqual(rng.carried([(rng.JOIN, "2027-02-20")], 0, begun=True), "Under way: reorder levels start on 20 Feb 2027.")

    def test_a_one_off_buy_is_carried_out_once_it_has_arrived(self):
        c = self.launch(where="Oak Street", start_levels=0)
        r = self.sent(c)["Purchase", "Oak Street"]["name"]
        self.run_pass(1)
        self.assertEqual((self.c(c)["carried_out"], self.c(c)["how_far"]), (0, "Under way: 1 request submitted, goods still to come."))
        self.arrive(r)
        self.run_pass(2)
        self.assertEqual((self.c(c)["carried_out"], [self.d.row(z, "Oak Street") for z in self.new.values()]), (1, [None] * 4))

    def test_a_store_that_orders_it_already_gets_no_first_order(self):
        z9, z10 = self.new["Slate", "9"], self.new["Slate", "10"]
        for z in (z9, z10):
            self.d.level(z, "Oak Street", 3, 9)
        c = self.launch()
        self.approve(c)
        self.assertEqual(set(self.requests(c)), {("Purchase", "Mill Road"), ("Purchase", "Pier 9")})
        self.assertIn("1 store orders it already: 12 of the 18 are drafted.", self.line(c)["what_happens"])
        self.assertEqual({p["first_qty"] for k, p in self.lines(c).items() if k[0] == "Mill Road"}, {2, 4})      # what the rest get does not change

    def test_a_second_change_drafts_no_second_first_order(self):
        a = self.launch(title="Spring")
        self.approve(a)
        b = self.launch(title="Again")
        self.send(b)
        self.assertIn("3 stores have a first order in Spring that has not arrived: 0 of the 18 are drafted.", self.line(b)["what_happens"])
        self.assertEqual({(p["first_qty"], p["result"]) for p in self.pairs(b)}, {(0, rng.NOT_NEEDED)})

    def test_of_two_sent_side_by_side_the_second_approved_drafts_none(self):
        a, b = self.launch(title="One"), self.launch(title="Two")
        for c in (a, b):
            self.send(c)
        for c in (a, b):
            self.d.step(c, "Approve")
        self.run_pass()
        self.assertEqual([len(self.requests(c)) for c in (a, b)], [3, 0])
        self.assertEqual({(p["first_state"], p["result"], p["waits"]) for p in self.pairs(b)}, {("Not drafted: One has its first order here", rng.NOT_NEEDED, 0)})
        self.assertEqual(self.c(b)["carried_out"], 1)

    def test_a_store_with_a_line_of_its_own_takes_its_own_quantity_alone(self):
        self.approve(self.d.change("Launch", *(("Add", "TR2/Slate", w, {**SAME, "similar_item": "RUNNER", "a_store_gets": q}) for w, q in (("Main street", 6), ("Oak Street", 9))), **SEASON))
        self.assertEqual({s: sum(x["qty"] for x in r["items"]) for (_k, s), r in self.requests().items()}, {"Oak Street": 9, "Mill Road": 6, "Pier 9": 6})
        c = self.d.all(rng.CHANGE)[0]["name"]
        self.assertIn("6 for each of 2 stores, 12 in all", next(x for x in self.d.all(rng.LINE, range_change=c) if x.get("cluster"))["what_happens"])

    def test_a_store_of_two_clusters_gets_it_once(self):
        self.d.cluster("Coast", "Pier 9")
        self.d.sold(self.old["Black", "9"], "Pier 9", 13)
        c = self.d.change("Launch", *(("Add", "TR2/Slate", w, {**SAME, "similar_item": "RUNNER", "a_store_gets": 6}) for w in ("Main street", "Coast")), **SEASON)
        self.approve(c)
        self.assertEqual(sum(x["qty"] for x in self.requests(c)["Purchase", "Pier 9"]["items"]), 6)
        self.assertIn("1 store has a first order in another line of this change: 0 of the 6 are drafted.", " ".join(x["what_happens"] for x in self.d.all(rng.LINE, range_change=c)))
        self.assertEqual(len(self.d.all(MR)), 3)

    def test_an_item_taken_out_while_its_level_waits_for_goods_that_will_not_come(self):
        c = self.launch(where="Oak Street")
        self.approve(c)
        self.approve(self.d.change("Out", ("Take out", "TR2/Slate", "Oak Street")))
        self.d.t[MR].clear()
        self.run_pass(1)
        self.assertEqual(({p["result"] for p in self.pairs(c)}, self.c(c)["carried_out"]), ({rng.NOT_NEEDED}, 1))


    def levels(self, store="Oak Street"):
        return [self.d.row(self.new["Slate", z], store) for z in ("9", "10")]

    def test_the_press_finds_a_draft_deleted_the_same_day(self):
        c = self.launch(where="Oak Street")
        self.approve(c)
        self.assertIn("2 levels here wait", self.svc.start(self.d, c, "")[0])
        self.d.t[MR].clear()
        self.assertIn("2 levels start within five minutes", self.svc.start(self.d, c, "")[0])

    def test_a_request_of_which_one_size_came_is_not_called_silent(self):
        c = self.launch(where="Oak Street")
        r = self.sent(c)["Purchase", "Oak Street"]["name"]
        self.arrive(r, self.new["Slate", "9"])
        self.run_pass(40)
        self.assertEqual(self.look(c), f"Only some arrived, a week after its day: {r} for Oak Street. Stop it if no more is coming.")

    def test_draft_the_order_says_what_waits_for_a_first_order(self):
        c = self.launch(where="Oak Street")
        self.approve(c)
        self.run_pass(40)
        said, _ = self.svc.order(self.d, self.d.all(rng.NOTICE, range_change=c)[0]["name"], "")
        self.assertIn("2 levels wait for their first order, which has a request of its own.", said)
        self.assertNotIn("press again then", said)

    def test_a_first_day_moved_later_leaves_the_level_to_the_first_order_of_the_change_before(self):
        a = self.launch(title="Launch", where="Oak Street")
        self.approve(a)
        self.approve(self.d.change("Two weeks later", ("Add", "TR2/Slate", "Oak Street", {"from_date": ahead(44), "similar_item": "RUNNER"}), **SEASON))
        b = self.d.all(rng.CHANGE)[-1]["name"]
        self.run_pass(40)                                    # the second's own day has come; the draft is still a draft
        self.assertEqual((self.levels(), {p["result"] for p in self.pairs(b)}), ([None, None], {rng.NOT_NEEDED}))
        self.assertEqual({p["why"] for p in self.pairs(b)}, {"Its first order here is in Launch, which starts its level."})
        r = self.requests(a)["Purchase", "Oak Street"]["name"]
        self.d.submit(r)
        self.arrive(r)
        self.run_pass(41)
        self.assertEqual((self.levels(), self.c(a)["carried_out"]), ([(1, 4, 0, None), (2, 8, 0, None)], 1))

    def test_a_first_order_of_a_later_change_leaves_the_level_to_the_first_one(self):
        a, b = self.launch(title="Launch", where="Oak Street"), self.launch(title="Later", where="Oak Street", days=44)
        r = self.sent(a)
        self.approve(b)
        self.arrive(r["Purchase", "Oak Street"]["name"])
        self.run_pass(30)
        self.assertEqual((self.levels(), [self.c(c)["carried_out"] for c in (a, b)]), ([(1, 4, 0, None), (2, 8, 0, None)], [1, 1]))

    def test_a_one_off_buy_on_its_way_leaves_a_later_change_its_own_level(self):
        self.approve(self.launch(title="One-off", where="Oak Street", start_levels=0))
        b = self.launch(title="For good", where="Oak Street")
        self.approve(b)
        self.assertEqual((len(self.d.all(MR)), {(p["first_qty"], p["result"]) for p in self.pairs(b)}), (1, {(0, "")}))
        self.run_pass(30)
        self.assertEqual(self.levels(), [(1, 4, 0, None), (2, 8, 0, None)])

    def test_a_store_of_two_clusters_with_a_first_order_in_one_waits_for_it(self):
        self.d.cluster("Coast", "Pier 9")
        c = self.d.change("Launch", ("Add", "TR2/Slate", "Main street", {**SAME, "similar_item": "RUNNER", "a_store_gets": 6}), ("Add", "TR2/Slate", "Coast", {"similar_item": "RUNNER"}), **SEASON)
        self.d.sold(self.old["Black", "9"], "Pier 9", 13)
        self.approve(c)
        self.run_pass(1)
        self.assertEqual(self.levels("Pier 9"), [None, None])

    def test_a_corrected_change_whose_first_one_is_canceled_starts_its_levels(self):
        a = self.launch(title="Six", where="Oak Street")
        self.approve(a)
        b = self.launch(8, title="Eight", where="Oak Street")
        self.approve(b)
        self.assertEqual((self.c(b)["carried_out"], {p["result"] for p in self.pairs(b)}), (1, {rng.NOT_NEEDED}))
        self.d.step(a, "Cancel")
        self.run_pass()
        self.assertEqual((self.d.all(MR), self.c(b)["carried_out"]), ([], 0))
        self.assertIn("Six was canceled, and its first orders with it: the levels of TR2 at Oak Street start on their own day. For a first order, send a new change.", self.c(b)["needs_look"])
        self.run_pass(30)
        self.assertEqual((self.levels(), self.c(b)["carried_out"]), ([(1, 4, 0, None), (2, 8, 0, None)], 1))

    def test_an_item_out_of_the_range_is_not_drafted_and_a_draft_of_one_is_named(self):
        c = self.d.change("Two", *(("Add", f"TR2/{k}", "Oak Street", {**SAME, "similar_item": "RUNNER", "a_store_gets": 6, "from_date": ahead(30)}) for k in ("Slate", "Sand")), **SEASON)
        self.send(c)
        gone = next(x["name"] for x in self.d.all(rng.LINE, range_change=c) if x["color"] == "Sand")
        del self.d.t[rng.LINE][gone]                         # Desk lets a planner delete a line of a change that was sent
        self.d.step(c, "Approve")
        self.run_pass()
        (r,) = self.d.all(MR)
        self.assertEqual({x["item_code"] for x in r["items"]}, {self.new["Slate", z] for z in ("9", "10")})
        self.assertIn("TR2, Sand at Oak Street: not drafted. It is not in this store's range.", self.look(c))
        self.approve(self.d.change("Dropped", ("Take out", "TR2/Slate", "Oak Street"), **SEASON))
        self.run_pass(20)
        self.assertIn(f"TR2, Slate is not in the range any more. Take its lines off {r['name']} if the goods are not wanted.", self.look(c))

    def test_a_one_off_buy_that_will_not_come_is_named(self):
        c = self.launch(where="Oak Street", start_levels=0)
        self.approve(c)
        self.d.t[MR].clear()
        self.run_pass(1)
        self.assertEqual((self.c(c)["carried_out"], self.look(c)), (1, "TR2, Slate at Oak Street: its first order was deleted, and none arrived."))
        self.run_pass(30)
        self.assertFalse(self.look(c))            # what to do today, of a change long done


class MoveTest(Firsts):
    """Stores filled from a warehouse."""

    def setUp(self):
        super().setUp()
        self.d.store("Central", custom_is_retail_store=0)
        self.d.item("OAT", supplier="Foods Co")
        self.d.item("HONEY", warehouse="Central", supplier="Foods Co", purchase_uom="Case", uoms=[{"uom": "Case", "conversion_factor": 12}])
        for s in ("Oak Street", "Mill Road", "Pier 9"):
            self.d.sold("OAT", s, 270)                       # 3 a day in 90 days
            self.d.level("OAT", s, 21, 84, kind="Transfer")

    def honey(self, gets=30, days=18, **more):
        return self.d.change("Honey", ("Add", "HONEY", "Main street", {**SAME, "similar_item": "OAT", "a_store_gets": gets, "from_date": ahead(days), **more}))

    def test_example_c_each_store_a_transfer_and_the_warehouse_one_purchase_in_whole_cases(self):
        c = self.honey()                                     # in range from 2 March
        self.approve(c)
        r = self.requests(c)
        self.assertEqual({k: (v["items"][0]["qty"], v["items"][0].get("uom"), v["items"][0]["from_warehouse"], v["title"]) for k, v in r.items()},
                         {**{(buy.TO_MOVE, s): (30, None, "Central", f"{s}: submit by 23 Feb 2027, Honey") for s in ("Oak Street", "Mill Road", "Pier 9")},
                          # 90 to send: 7.5 cases, so 8 of 12. Needed there 7 and 2 days before; its supplier takes 7 more
                          (buy.TO_BUY, "Central"): (8, "Case", None, "Central: to send on, submit by 14 Feb 2027, Honey")})
        self.assertEqual(r[buy.TO_BUY, "Central"]["schedule_date"], "2027-02-21")
        x, look = self.line(c)["what_happens"], self.c(c)["needs_look"]
        self.assertIn("Central buys 96 to send 90. 6 more, to reach what the supplier sells.", x)
        self.assertIn("Central has no reorder level for HONEY: after this first order nothing reorders it for the warehouse. Add to And for the warehouse, or set its level.", look)
        self.assertNotIn("buy it for the warehouse first", look)      # it is bought: 1.0's warning would be untrue
        self.assertIn("4 draft requests: 1 to buy and 3 to move.", self.c(c)["first_orders"])

    def test_what_the_warehouse_has_and_has_coming_is_taken_off_and_what_it_promised_is_not(self):
        self.d.put("Bin", "HONEY@Central", item_code="HONEY", warehouse="Central", actual_qty=40, ordered_qty=20, indented_qty=0)
        self.d.put(MR, "MAT-9", docstatus=0, status="Draft", material_request_type=buy.TO_BUY, amended_from=None, transfer_status="", items=[{"item_code": "HONEY", "warehouse": "Central", "from_warehouse": None, "stock_qty": 24, "ordered_qty": 0}])
        self.d.put(MR, "MAT-8", docstatus=1, status="Pending", material_request_type=buy.TO_MOVE, amended_from=None, transfer_status="", items=[{"item_code": "HONEY", "warehouse": "Elsewhere", "from_warehouse": "Central", "stock_qty": 50, "ordered_qty": 6}])
        c = self.honey()
        self.send(c)
        # 40 there, 44 coming, 44 promised: 40 free; 90 - 40 = 50, five cases
        (p,) = self.pairs(c, does=rng.BUY)
        self.assertEqual((p["store"], p["first_qty"]), ("Central", 60))
        self.assertIn("Central has 40 of HONEY and 44 on the way, of which 44 are promised to stores: 40 are taken off its buy.", self.c(c)["needs_look"])

    def test_a_warehouse_with_enough_buys_nothing(self):
        self.d.put("Bin", "HONEY@Central", item_code="HONEY", warehouse="Central", actual_qty=500, ordered_qty=0, indented_qty=0)
        c = self.honey()
        self.approve(c)
        self.assertEqual({k[0] for k in self.requests(c)}, {buy.TO_MOVE})
        self.assertIn("Central has enough to send 90, so nothing is bought.", self.line(c)["what_happens"])
        self.assertNotIn("taken off its buy", self.c(c)["needs_look"])

    def test_and_for_the_warehouse_is_bought_beyond_what_the_stores_are_sent(self):
        c = self.honey(for_warehouse=252)                    # 90 + 252 = 342: 28.5 cases, so 29
        self.approve(c)
        self.assertEqual(self.requests(c)[buy.TO_BUY, "Central"]["items"][0]["stock_qty"], 348)
        self.assertIn("Central buys 348: 90 to send and 252 to keep. 6 more, to reach what the supplier sells.", self.line(c)["what_happens"])

    def test_a_warehouse_named_on_the_line_wins_and_none_at_all_is_said(self):
        self.d.store("North", custom_is_retail_store=0)
        c = self.honey(filled_from="North")
        self.send(c)
        self.assertEqual({p["first_from"] for p in self.pairs(c, does=rng.JOIN)}, {"North"})
        self.d.t["Item"]["HONEY"]["item_defaults"] = []
        c = self.honey()
        self.send(c)
        self.assertIn("HONEY names no usual warehouse, and some of these stores are filled by transfer: name the warehouse under Filled from", self.c(c)["needs_look"])
        self.assertFalse(self.pairs(c, does=rng.BUY))
        self.d.store("Abroad", company="Other")
        self.assertIn("Abroad is another company's warehouse, so it cannot fill these stores", self.send(self.honey(filled_from="Abroad"))[0])

    def test_goods_moved_in_one_step_and_through_another_warehouse(self):
        c = self.honey()
        r = self.sent(c)
        self.d.send_on(r[buy.TO_MOVE, "Oak Street"]["name"], "HONEY")
        road = r[buy.TO_MOVE, "Mill Road"]["name"]
        self.d.send_on(road, "HONEY", road=True)
        self.d.moved("Stock Entry", "HONEY", "Mill Road", 30, on=ago(3))      # another one, before this was approved
        self.run_pass(10)
        got = {k[0]: p["first_state"] for k, p in self.lines(c, does=rng.JOIN).items()}
        self.assertEqual(got, {"Oak Street": "Arrived 30", "Mill Road": "On its way: 30", "Pier 9": "Submitted"})
        self.assertEqual((self.d.row("HONEY", "Oak Street"), self.d.row("HONEY", "Mill Road")), ((21, 84, 0, None), None))
        self.d.moved("Stock Entry", "HONEY", "Mill Road", 30, on=ahead(11))      # received; the request still reads In Transit for another line's sake
        self.run_pass(11)
        self.assertEqual(self.d.row("HONEY", "Mill Road"), (21, 84, 0, None))

    def test_a_store_that_fills_others_gets_two_requests(self):
        self.d.t["Item"]["HONEY"]["item_defaults"][0]["default_warehouse"] = "Oak Street"
        c = self.honey()
        self.approve(c)
        r = [x for x in self.d.all(MR) if x["items"][0]["warehouse"] == "Oak Street"]
        self.assertEqual(sorted((x["title"], x["items"][0]["stock_qty"], len(x["items"])) for x in r), [("Oak Street: submit by 23 Feb 2027, Honey", 36, 1), ("Oak Street: to send on, submit by 14 Feb 2027, Honey", 60, 1)])
        self.assertIn("4 draft requests: 2 to buy and 2 to move.", self.c(c)["first_orders"])
        self.assertEqual({p["request"] for p in self.pairs(c) if p["store"] == "Oak Street"}, {x["name"] for x in r})

    def test_of_two_side_by_side_the_warehouse_buys_once(self):
        a, b = self.honey(), self.honey()
        for c in (a, b):
            self.send(c)
        for c in (a, b):
            self.d.step(c, "Approve")
        self.run_pass()
        self.assertEqual([len([x for x in self.d.all(MR) if x[rng.FIELD] == c]) for c in (a, b)], [4, 0])
        self.assertIn("HONEY at Central: not drafted. The stores it was to fill get none from this change.", self.c(b)["first_look"])
        self.assertEqual(self.c(b)["carried_out"], 1)

    def test_a_warehouse_buys_less_where_one_of_its_stores_is_supplied_already(self):
        a, b = self.d.change("One", ("Add", "HONEY", "Oak Street", {**SAME, "similar_item": "OAT", "a_store_gets": 30, "from_date": ahead(18)})), self.honey()
        for c in (a, b):
            self.send(c)
        for c in (a, b):
            self.d.step(c, "Approve")
        self.run_pass()
        self.assertEqual([x["items"][0]["stock_qty"] for c in (a, b) for x in self.d.all(MR) if x[rng.FIELD] == c and x["items"][0]["warehouse"] == "Central"], [36, 60])      # 60 of the 90: five cases

    def test_a_warehouses_buy_that_was_deleted_and_a_transfer_sent_short_are_named(self):
        c = self.honey()
        r = self.sent(c)
        del self.d.t[MR][r[buy.TO_BUY, "Central"]["name"]]
        short = r[buy.TO_MOVE, "Oak Street"]["name"]
        self.d.send_on(short, "HONEY", 28)
        self.run_pass(1)
        self.assertIn("Central: its buy of HONEY was deleted, and none arrived. The stores it fills still wait for it.", self.look(c))
        self.run_pass(30)
        self.assertIn(f"Only some arrived, a week after its day: {short} for Oak Street. Stop it if no more is coming.", self.look(c))

    def test_a_change_is_not_carried_out_before_its_warehouses_buy_has_arrived(self):
        c = self.honey(for_warehouse=30)
        r = self.sent(c)
        for (k, _s), x in r.items():
            if k == buy.TO_MOVE:
                self.d.send_on(x["name"], "HONEY")
        self.run_pass(20)
        self.assertEqual((self.c(c)["carried_out"], self.c(c)["how_far"]), (0, "Under way: 4 requests submitted, goods still to come."))
        self.assertIn("120 bought for the warehouses that fill them.", self.c(c)["first_orders"])

    def test_a_level_waits_while_some_of_its_goods_are_on_the_road(self):
        c = self.honey()
        road = self.sent(c)[buy.TO_MOVE, "Mill Road"]["name"]
        self.d.send_on(road, "HONEY", road=True)
        self.d.moved("Stock Entry", "HONEY", "Mill Road", 10, on=ahead(9))
        self.run_pass(10)
        (p,) = [p for p in self.pairs(c, does=rng.JOIN) if p["store"] == "Mill Road"]
        self.assertEqual((p["first_state"], p["waits"], self.d.row("HONEY", "Mill Road")), ("Arrived 10 of 30. On its way: 20", 1, None))
        self.d.moved("Stock Entry", "HONEY", "Mill Road", 20, on=ahead(12))
        self.run_pass(12)
        self.assertEqual(self.d.row("HONEY", "Mill Road"), (21, 84, 0, None))

    def test_two_lines_that_fill_from_one_warehouse_are_bought_together(self):
        self.d.store("Quay")
        self.d.cluster("Small", "Quay")
        self.d.level("OAT", "Quay", 5, 10, kind="Transfer")
        c = self.d.change("Honey", *(("Add", "HONEY", w, {**SAME, "similar_item": "OAT", "a_store_gets": q, "from_date": ahead(18)}) for w, q in (("Main street", 30), ("Small", 5))))
        self.send(c)
        self.assertEqual([p["first_qty"] for p in self.pairs(c, does=rng.BUY)], [96])      # 95, so eight cases, once


class CancelTest(Firsts):
    def test_a_change_canceled_the_day_before_takes_its_drafts_with_it_and_names_what_was_submitted(self):
        c = self.launch()
        self.approve(c)
        r = {k[1]: v["name"] for k, v in self.requests(c).items()}
        self.d.submit(r["Oak Street"])
        self.d.t[MR][r["Pier 9"]]["items"].append({"name": "x", "item_code": "HIS OWN", "warehouse": "Pier 9", "stock_qty": 1, "ordered_qty": 0, "received_qty": 0})      # a buyer's own line
        self.run_pass(20)
        self.assertEqual(self.d.step(c, "Cancel"), rng.CANCELED)
        self.run_pass()
        self.assertEqual(set(self.d.t[MR]), {r["Oak Street"], r["Pier 9"]})
        self.assertEqual(self.c(c)["first_look"].split("\n"), [f"1 request was submitted before this was canceled: {r['Oak Street']}. Stop it if the goods are not wanted.",
                                                             f"{r['Pier 9']}: somebody added lines to this draft, so it was left. Delete it if the goods are not wanted."])
        self.run_pass(60)
        self.assertEqual([self.d.row(z, s) for z in self.new.values() for s in ("Oak Street", "Mill Road", "Pier 9")], [None] * 12)

    def test_once_goods_have_arrived_it_cannot_be_canceled(self):
        c = self.launch(start_levels=0)
        self.arrive(self.sent(c)["Purchase", "Oak Street"]["name"])
        self.run_pass(1)
        with self.assertRaises(Exception):
            self.d.step(c, "Cancel")


class CurveTest(Firsts):
    def test_it_is_made_once_and_a_share_typed_on_it_stands_at_the_next_send(self):
        self.d.moved("Purchase Receipt", self.old["Black", "11"], "Oak Street", 6, on=ago(60))
        self.d.moved("Purchase Receipt", self.old["Black", "11"], "Mill Road", 6, on=ago(5))      # after the days compared with
        self.d.ran_out.add(("Oak Street", self.old["Black", "10"]))
        c = self.launch(where="Oak Street")
        self.send(c)
        (curve,) = self.d.all(rng.CURVE)
        self.assertEqual((curve["curve_title"], curve["sold"]), ("TR2, Slate at Oak Street", 117))      # a store's sizes are its cluster's
        self.assertEqual([(r["size"], r["sold"], r["from_sales"], r["note"]) for r in curve["sizes"]], [("9", 39, 33.3, ""), ("10", 78, 66.7, "Ran out in 1 of 1 store, so this share is too low. Raise it yourself: it is not corrected."), ("11", 0, 0, "Received in 1 store, sold none. None planned: type a share to keep it.")])
        self.assertIn("TR2, Slate: size 10 ran out in some of these stores, so its share is too low. To raise it, take the change back, type a share on its size curve, and send it again.", self.c(c)["needs_look"])
        self.assertEqual(self.line(c)["size_curve"], curve["name"])
        self.d.step(c, "Take back")
        self.run_pass()
        curve["sizes"][1]["yours"] = "50"
        self.send(c)
        self.assertEqual((len(self.d.all(rng.CURVE)), sorted(p["first_qty"] for p in self.pairs(c))), (1, [3, 3]))

    def out_for_half(self):
        """Size 10 was gone after 91 of the 182 days at Oak Street and at Mill Road; size 9 stood there on all of them."""
        self.d.had = {(s, self.old["Black", "10"]): 91 for s in ("Oak Street", "Mill Road")}
        self.d.ran_out |= {(s, self.old["Black", "10"]) for s in ("Oak Street", "Mill Road")}

    def test_a_size_out_of_stock_for_half_the_time_counts_for_all_of_it(self):
        self.out_for_half()
        c = self.launch(10)
        self.send(c)
        (curve,) = self.d.all(rng.CURVE)
        # 39 of size 9, and 78 of size 10 in half the days, which counts as 156: a fifth and four fifths of 30
        self.assertEqual([(r["size"], r["sold"], r["in_stock"], r["days_of"], r["from_sales"], r["share"], r["note"]) for r in curve["sizes"]][:2],
                         [("9", 39, 100, 182, 20.0, 20.0, ""), ("10", 78, 50, 182, 80.0, 80.0, "In stock 50% of the time, so 78 sold counts as 156.")])
        self.assertEqual({z: sum(p["first_qty"] for (_s, i), p in self.lines(c).items() if i == self.new["Slate", z]) for z in ("9", "10")}, {"9": 6, "10": 24})
        self.assertIn("Corrected for the time out of stock: size 10 (in stock 50% of the time).", self.line(c)["what_happens"])
        self.assertNotIn("its share is too low", self.c(c)["needs_look"] or "")
        self.d.step(c, "Take back")
        self.run_pass()
        curve["sizes"][1]["yours"] = "50"                    # hers wins
        self.send(c)
        self.assertEqual([(r["share"], r["note"]) for r in self.d.all(rng.CURVE)[0]["sizes"]][:2], [(50, ""), (50, "Your share.")])
        self.assertNotIn("Corrected", self.line(c)["what_happens"])

    def test_a_curve_that_was_kept_is_used_as_it_was_corrected(self):
        self.out_for_half()
        name = self.d.insert(rng.CURVE, {"curve_title": "Runner", "item": "RUNNER", "cluster": "Main street", **SEASON, "sizes": []})["name"]
        self.svc.sizes(self.d, name, "")
        self.d.had = None
        c = self.launch(10, size_curve=name)
        self.send(c)
        self.assertEqual([r["share"] for r in self.d.t[rng.CURVE][name]["sizes"]], [20.0, 80.0, 0])
        self.assertEqual({z: sum(p["first_qty"] for (_s, i), p in self.lines(c).items() if i == self.new["Slate", z]) for z in ("9", "10")}, {"9": 6, "10": 24})

    def test_too_few_sold_of_a_size_to_correct_it_is_said(self):
        self.d.sold(self.old["Black", "11"], "Oak Street", 1)
        self.d.had = {("Oak Street", self.old["Black", "11"]): 1}
        new = self.d.style("TR3", ("9", "10", "11"), supplier="Shoes Co")
        c = self.launch(6, item="TR3")
        self.send(c)
        self.assertEqual(len(new), 3)
        self.assertIn("size 11 was out of stock for a part of the time and is not corrected, so its share is too low.", self.c(c)["needs_look"])

    def test_a_share_changed_for_one_cluster_moves_no_other(self):
        self.d.store("Quay")
        self.d.cluster("Small", "Quay")
        self.d.sold(self.old["Black", "9"], "Quay", 30)
        self.d.sold(self.old["Black", "10"], "Quay", 60)
        c = self.d.change("Both", *(("Add", "TR2/Slate", w, {**SAME, "similar_item": "RUNNER", "a_store_gets": 6}) for w in ("Main street", "Small")), **SEASON)
        self.send(c)
        self.d.step(c, "Take back")
        self.run_pass()
        next(x for x in self.d.all(rng.CURVE) if x["cluster"] == "Main street")["sizes"][0]["yours"] = "50"
        self.send(c)
        got = self.lines(c)
        self.assertEqual((got["Quay", self.new["Slate", "9"]]["first_qty"], got["Oak Street", self.new["Slate", "9"]]["first_qty"]), (2, 3))

    def test_a_share_typed_for_one_color_moves_no_other_and_the_record_shows_what_is_used(self):
        c = self.d.change("Both", *(("Add", f"TR2/{k}", "Oak Street", {**SAME, "similar_item": "RUNNER", "a_store_gets": 6}) for k in ("Slate", "Sand")), **SEASON)
        self.send(c)
        self.d.step(c, "Take back")
        self.run_pass()
        mine = next(x["size_curve"] for x in self.d.all(rng.LINE, range_change=c) if x["color"] == "Slate")
        self.d.t[rng.CURVE][mine]["sizes"][1]["yours"] = "0"
        self.send(c)
        self.assertEqual({k: p["first_qty"] for (_s, k), p in self.lines(c).items()}, {self.new["Slate", "9"]: 6, self.new["Slate", "10"]: 0, self.new["Sand", "9"]: 2, self.new["Sand", "10"]: 4})
        self.assertEqual([(r["yours"], r["share"], r["note"]) for r in self.d.t[rng.CURVE][mine]["sizes"]][:2], [("", 100, ""), ("0", 0, "Your share.")])

    def test_a_similar_item_changed_on_the_page_is_read_anew(self):
        city = self.d.style("CITY", ("9", "10"))
        self.d.sold(city["Black", "9"], "Oak Street", 90)
        self.d.sold(city["Black", "10"], "Oak Street", 10)
        self.d.style("ONE", ("9", "10"), supplier="S")
        c = self.launch(10, "ONE", where="Oak Street")
        self.send(c)
        self.d.step(c, "Take back")
        self.run_pass()
        self.svc.write_lines(self.d, c, [{"item": "ONE", "cluster": "", "store": "Oak Street", "does": "Add", "similar_item": "CITY", "from_date": ahead(30)}])
        self.send(c)
        self.assertEqual(({p["item"][-1]: p["first_qty"] for p in self.pairs(c)}, len(self.d.all(rng.CURVE))), ({"9": 9, "0": 1}, 1))

    def test_a_similar_item_changed_with_shares_typed_starts_anew(self):
        city = self.d.style("CITY", ("9", "10"))
        self.d.sold(city["Black", "9"], "Oak Street", 90)
        c = self.launch(10, where="Oak Street")
        self.send(c)
        self.d.step(c, "Take back")
        self.run_pass()
        self.d.all(rng.CURVE)[0]["sizes"][1]["yours"] = "100"
        self.line(c)["similar_item"] = "CITY"
        self.send(c)
        self.assertEqual(sorted(p["first_qty"] for p in self.pairs(c)), [0, 10])
        self.assertEqual([r["yours"] for r in self.d.all(rng.CURVE)[0]["sizes"]], ["", ""])

    def test_a_lines_own_curve_read_from_the_whole_category_stands_at_the_next_send(self):
        few = self.d.style("FEW", ("9", "10"))
        self.d.sold(few["Black", "9"], "Oak Street", 5)
        c = self.launch(12, where="Oak Street", similar_item="FEW")
        self.send(c)
        self.assertIn("too few to trust", self.c(c)["needs_look"])
        self.d.step(c, "Take back")
        self.run_pass()
        (curve,) = self.d.all(rng.CURVE)
        curve["item_group"] = "Shoes"                        # she fills the category beside the style, and presses
        self.assertEqual(self.svc.sizes(self.d, curve["name"], "")[0], "Read: 122 sold in 3 stores.")
        self.send(c)
        self.assertEqual(({p["item"][-1]: p["first_qty"] for p in self.pairs(c)}, len(self.d.all(rng.CURVE)), self.d.all(rng.CURVE)[0]["sold"]), ({"9": 4, "0": 8}, 1, 122))      # 44 and 78 of 122
        self.assertNotIn("too few to trust", self.c(c)["needs_look"])

    def test_one_the_planner_makes_of_a_whole_category_and_picks(self):
        boot = self.d.style("CITY", ("9", "10"), ("Tan",))
        self.d.sold(boot["Tan", "9"], "Oak Street", 78)
        name = self.d.insert(rng.CURVE, {"curve_title": "Shoes, Main street", "item_group": "Shoes", "cluster": "Main street", **SEASON, "sizes": []})["name"]
        c = self.launch(size_curve=name)
        self.assertIn("the size curve Shoes, Main street: it has no sizes yet: open it and press Read the sizes", self.send(c)[0])
        said, level = self.svc.sizes(self.d, name, "")
        self.assertEqual((said, level), ("Read: 195 sold in 3 stores.", "success"))      # 39 + 78 of size 9, 78 of size 10
        self.assertEqual([(r["size"], r["sold"], r["share"]) for r in self.d.t[rng.CURVE][name]["sizes"]], [("9", 117, 60.0), ("10", 78, 40.0), ("11", 0, 0)])
        self.send(c)
        self.assertEqual({p["first_qty"] for p in self.pairs(c) if p["item"].endswith("9")} , {3, 4})      # 60% of 18 is 10.8: 4, 4, 3

    def test_read_again_the_shares_a_person_typed_stand(self):
        name = self.d.insert(rng.CURVE, {"curve_title": "Runner", "item": "RUNNER", "store": "Oak Street", **SEASON, "sizes": [{"size": "10", "yours": "80"}, {"size": "14", "yours": "5"}]})["name"]
        self.svc.sizes(self.d, name, "")
        self.assertEqual([(r["size"], r["yours"], r["share"]) for r in self.d.t[rng.CURVE][name]["sizes"]], [("9", "", 15.0), ("10", "80", 80.0), ("11", "", 0), ("14", "5", 5.0)])

    def test_a_curve_of_many_stores_is_read_by_the_pass(self):
        stores = [f"S{i}" for i in range(8)]
        for s in stores:
            self.d.store(s)
            self.d.sold(self.old["Black", "9"], s, 5)
        self.d.cluster("Wide", *stores)
        name = self.d.insert(rng.CURVE, {"curve_title": "Wide", "item": "RUNNER", "cluster": "Wide", **SEASON, "sizes": []})["name"]
        self.assertEqual(self.svc.sizes(self.d, name, "")[1], "info")
        self.run_pass()
        self.assertEqual((self.d.t[rng.CURVE][name]["sold"], self.d.t[rng.CURVE][name]["asked"]), (40, 0))

    def test_letters_stand_in_the_retailers_own_order_and_a_waist_with_its_length(self):
        for code, sizes in (("TEE", ("L", "S", "XS", "M")),):
            tee = self.d.style(code, sizes, supplier="Shoes Co")
            for v in sizes:
                self.d.sold(tee["Black", v], "Oak Street", 20)
        self.d.item("JEAN", has_variants=1)
        for w, l in (("34", "32"), ("32", "34"), ("32", "32")):
            self.d.sold(self.d.item(f"JEAN-{w}-{l}", of="JEAN", attrs={"Color": "Blue", "Waist": w, "Length": l}), "Oak Street", 20)
        c = self.d.change("Two", *(("Add", i, "Pier 9", {**SAME, "a_store_gets": 12, "similar_item": i}) for i in ("TEE", "JEAN")), **SEASON)
        self.send(c)
        self.assertEqual({x["item"]: [r["size"] for r in x["sizes"]] for x in self.d.all(rng.CURVE)}, {"TEE": ["XS", "S", "M", "L"], "JEAN": ["32 / 32", "32 / 34", "34 / 32"]})

    def test_the_similar_color_alone_is_read_where_the_planner_names_it(self):
        red = self.d.style("RUNNER", ("9", "10", "11"), ("Black", "Red"), supplier="Shoes Co")
        self.d.sold(red["Red", "9"], "Oak Street", 104)      # red sold in size 9 alone
        c = self.launch(where="Oak Street", similar_color="red")
        self.send(c)
        got = self.lines(c)
        self.assertEqual((got["Oak Street", self.new["Slate", "9"]]["first_qty"], got["Oak Street", self.new["Slate", "10"]]["first_qty"]), (6, 0))
        self.assertEqual((got["Oak Street", self.new["Slate", "9"]]["level"], got["Oak Street", self.new["Slate", "10"]]["result"]), (4, rng.NO_LEVEL))      # 104 in 182 days: 4 and 16
        self.assertNotIn("the color that sold most", self.c(c)["needs_look"])


class ColorTest(Firsts):
    """One color of a style in the range."""

    def start(self, *lines, **more):
        c = self.d.change("Plan", *lines, **{**SEASON, **more})
        self.approve(c)
        return c

    def test_in_one_place_a_colors_line_wins_over_its_styles(self):
        c = self.start(("Add", "TR2", "Main street", {"similar_item": "RUNNER"}), ("Add", "TR2/Slate", "Main street", {"similar_item": "RUNNER", "from_date": ahead(60)}))
        sand, slate = (self.lines(c)["Oak Street", self.new[k, "9"]] for k in ("Sand", "Slate"))
        self.assertEqual((sand["day"], slate["day"], len(self.pairs(c, does=rng.JOIN))), (TODAY.isoformat(), ahead(51), 12))      # each size once
        self.assertIn("Slate has a line of its own here, which stands.", self.line(c)["what_happens"])

    def test_a_stores_own_line_wins_over_its_clusters_color(self):
        self.start(("Add", "TR2/Slate", "Main street", {"similar_item": "RUNNER"}))
        self.start(("Take out", "TR2", "Oak Street"))
        self.assertEqual((self.d.row(self.new["Slate", "9"], "Oak Street")[3], self.d.row(self.new["Slate", "9"], "Mill Road")[3]), (TODAY.isoformat(), None))

    def test_one_color_in_for_another_joins_and_leaves(self):
        """Both are the style's, and the color that leaves was read to the store as the end of a season."""
        self.start(("Add", "TR2/Slate", "Main street", {"similar_item": "RUNNER"}))
        c = self.start(("Add", "TR2/Sand", "Main street", {"similar_item": "RUNNER", "from_date": ahead(20)}), ("Take out", "TR2/Slate", "Main street", {"stop_on": ahead(20)}))
        said = next(x for x in self.d.all(rng.NOTICE) if x["range_change"] == c)
        self.assertEqual((said["joins"], said["leaves"], "Leaves your range" in said["summary"], "end of the season" in said["summary"]), (1, 1, True, False))

    def test_one_color_taken_out_leaves_the_others_and_the_sizes_made_later(self):
        self.start(("Add", "TR2", "Main street", {"similar_item": "RUNNER"}))
        self.start(("Take out", "TR2/Slate", "Main street"))
        stop = (0, 0, 0, TODAY.isoformat())
        self.assertEqual((self.d.row(self.new["Slate", "9"], "Oak Street"), self.d.row(self.new["Sand", "9"], "Oak Street"), self.d.row("TR2", "Oak Street")), (stop, (1, 4, 0, None), None))
        self.assertEqual({(x["color"], x["in_range"]) for x in self.d.all(rng.RANGE)}, {("", 1), ("Slate", 0)})
        self.assertFalse(self.pairs(self.d.all(rng.CHANGE)[-1]["name"], style=1))      # the style whole is not stopped

    def test_a_style_taken_out_whole_takes_its_colors_with_it_and_a_cancel_gives_them_back(self):
        self.start(("Add", "TR2/Slate", "Main street", {"similar_item": "RUNNER"}))
        c = self.start(("Take out", "TR2", "Main street", {"stop_on": ahead(5)}))
        self.assertEqual({(x["color"], x["stop_on"]) for x in self.d.all(rng.RANGE)}, {("", ahead(5)), ("Slate", ahead(5))})
        self.d.step(c, "Cancel")
        self.run_pass(1)
        self.assertEqual({(x["color"], x["stop_on"]) for x in self.d.all(rng.RANGE)}, {("Slate", None)})
        self.run_pass(6)
        self.assertEqual(self.d.row(self.new["Slate", "9"], "Oak Street"), (1, 4, 0, None))

    def test_a_store_that_joins_the_cluster_gets_the_color_and_not_the_style(self):
        self.start(("Add", "TR2/Slate", "Main street", {"similar_item": "RUNNER", "similar_color": "Black"}))
        self.d.store("Quay")
        self.d.t[rng.CLUSTER]["Main street"]["stores"].append({"name": "q", "store": "Quay"})
        self.run_pass()
        (x,) = [x for x in self.d.all(rng.LINE) if x.get("store") == "Quay"]
        self.assertEqual((x["item"], x["color"], x["similar_item"], x["similar_color"], x["does"]), ("TR2", "Slate", "RUNNER", "Black", rng.ADD))

    def test_a_style_taken_out_with_one_color_kept_reads_the_same_in_either_order(self):
        self.start(("Add", "TR2", "Main street", {"similar_item": "RUNNER"}), ("Add", "TR2/Slate", "Main street", {"similar_item": "RUNNER"}))
        self.start(("Add", "TR2/Slate", "Main street", {"similar_item": "RUNNER"}), ("Take out", "TR2", "Main street"))
        self.assertEqual((self.d.row(self.new["Slate", "9"], "Oak Street"), self.d.row(self.new["Sand", "9"], "Oak Street")), ((1, 4, 0, None), (0, 0, 0, TODAY.isoformat())))

    def test_colors_that_went_out_with_their_style_are_named_when_it_comes_back(self):
        self.start(*(("Add", f"TR2/{k}", "Main street", {"similar_item": "RUNNER"}) for k in ("Slate", "Sand")))
        self.start(("Take out", "TR2", "Main street"))
        self.run_pass(5)
        c = self.d.change("Back", ("Add", "TR2", "Main street", {"similar_item": "RUNNER"}), **SEASON)
        self.send(c)
        self.assertIn("TR2: Sand, Slate were taken out here and stay out. To bring one back, add a line that names the color.", self.c(c)["needs_look"])

    def test_one_store_shows_a_color_only_where_that_store_has_it(self):
        self.start(("Add", "TR2/Slate", "Main street", {"similar_item": "RUNNER"}))
        self.start(("Take out", "TR2", "Oak Street"))
        cells = grid.Cells(retailer.Site(self.d, self.svc.now()).book({"TR2"}), {}, [], TODAY)
        self.assertEqual([cells.colors("TR2", "", s) for s in ("Oak Street", "Mill Road")], [[], ["Slate"]])

    def test_a_color_is_kept_as_the_item_spells_it(self):
        self.start(("Add", "TR2/slate", "Main street", {"similar_item": "RUNNER"}))
        self.assertEqual([x["color"] for x in self.d.all(rng.RANGE)], ["Slate"])


class PressTest(Firsts):
    def test_the_two_new_presses_know_their_records(self):
        c = self.launch(where="Oak Street")
        self.approve(c)
        (n,) = self.d.all(rng.NOTICE, range_change=c)
        press = lambda key, doctype, name: self.press(key, doctype, name)["message"]["body"]      # noqa: E731
        self.assertIn("wait for their first order", press("start", rng.CHANGE, c))
        self.assertIn("wait for their first order", press("start", rng.NOTICE, n["name"]))
        self.assertIn("Read: 117 sold", press("sizes", rng.CURVE, self.d.all(rng.CURVE)[0]["name"]))

    def press(self, key, doctype, name):
        raw, ts = json.dumps({"point": "desk_action/1", "context": {"v": 1, "user": "dana@ace.example", "records": [{"doctype": doctype, "name": name}]}}).encode(), str(int(time.time()))
        sig = base64.b64encode(hmac.new(self.svc.secrets[key].encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        code, got = self.svc.press(key, {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}, raw)
        self.assertEqual(code, 200)
        return got


if __name__ == "__main__":
    unittest.main()
