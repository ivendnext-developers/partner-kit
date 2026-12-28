"""S94's service against a stand-in retailer (``standin.py``). The figures of the examples are worked out by hand in the
comments: *Harbour Lane Footwear*, whose season runs from 3 August 2026 to 31 January 2027, 182 days."""

import base64
import datetime
import hashlib
import hmac
import json
import os
import sys
import time
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "service")]
import app  # noqa: E402
import rng  # noqa: E402
from standin import NOW, TODAY, Door, ago, ahead  # noqa: E402

SEASON = {"sales_from": "2026-08-03", "sales_to": "2027-01-31"}
AT = datetime.datetime(TODAY.year, TODAY.month, TODAY.day, 6, tzinfo=datetime.timezone.utc)
CONF = {"IVN_SHOP_URL": "https://ace.example", "IVN_SHOP_KEY": "k:s", "IVN_SEND_SECRET": "one", "IVN_SALES_SECRET": "two", "IVN_ORDER_SECRET": "three", "IVN_OPEN_SECRET": "four", "IVN_START_SECRET": "seven", "IVN_SIZES_SECRET": "eight", "IVN_PLAN_SECRET": "five", "IVN_LOOK_SECRET": "six", "IVN_DELIVER_SECRET": "nine", "IVN_OTB_SECRET": "ten", "IVN_OTB_LOOK_SECRET": "eleven", "IVN_WEEK_SECRET": "week-secret"}


class Case(unittest.TestCase):
    def setUp(self):
        rng.use_prefix("PP RNG")
        self.d = Door(rng, app)
        self.day = 0
        self.svc = app.Service(CONF, tenant=self.d, now=lambda: AT.timestamp() + self.day * 86400)
        self.addCleanup(NOW.__setitem__, 0, TODAY)
        for s in ("Oak Street", "Mill Road", "Pier 9"):
            self.d.store(s)
        self.d.cluster("Main street", "Oak Street", "Mill Road", "Pier 9")

    # ---- what people do ----
    def send(self, change):
        return self.svc.send(self.d, change, "dana@ace.example")

    def run_pass(self, days=None):
        """The pass on the day that many days from the first."""
        if days is not None:
            self.day = days
            NOW[0] = TODAY + datetime.timedelta(days=days)
        out = self.svc.pass_site(self.d, 900)
        self.assertFalse([v for v in out.values() if isinstance(v, str) and "Error" in v], out)
        return out

    def standing(self) -> str:
        """Every record of the retailer's, but the day's reading of its sales and the weeks made from it."""
        kept = {k: {n: r for n, r in v.items() if not str(r.get("compared")).startswith("Sales at cost")} for k, v in self.d.t.items() if k != rng.WEEK}
        return json.dumps({k: v for k, v in kept.items() if v}, sort_keys=True, default=str)

    def approve(self, change):
        said = self.send(change)
        self.assertEqual(self.c(change)["workflow_state"], rng.WAITING, said)
        self.d.step(change, "Approve")
        return self.run_pass()

    def c(self, change):
        return self.d.t[rng.CHANGE][change]

    def line(self, change, item=None):
        return next(x for x in self.d.all(rng.LINE, range_change=change) if item in (None, x["item"]))

    def pairs(self, change, **where):
        return [dict(p, store=x["store"]) for x in self.d.all(rng.NOTICE, range_change=change) for p in x["lines"] if all(p.get(k) == v for k, v in where.items())]

    def results(self, change):
        return {(p["store"], p["item"], p["does"]): p["result"] for p in self.pairs(change)}


class ExamplesTest(Case):
    """Section 8 of the design, by hand."""

    def test_a_new_item_starts_from_its_similar_items_sales(self):
        # Trail Runner size 9 at Oak Street: 24 pairs in 182 days = 0.132 a day; x 7 = 0.92, so 1; x 28 = 3.69, so 4.
        # Mill Road had it for 42 days and sold 6: 0.143 a day; 1.0, so 1; 4.0, so 4. Pier 9: 50: 0.275; 1.92, so 2; 7.69, so 8.
        old, new = self.d.style("RUNNER", ("9", "13")), self.d.style("RUNNER2", ("9", "13"))
        for s, units, days in (("Oak Street", 24, None), ("Mill Road", 6, 42), ("Pier 9", 50, None)):
            self.d.sold(old["Black", "9"], s, units, days)
        c = self.d.change("Spring", ("Add", "RUNNER2", "Main street", {"similar_item": "RUNNER", "from_date": "2027-03-01"}), **SEASON)
        said, _ = self.send(c)
        self.assertEqual(self.c(c)["workflow_state"], rng.WAITING, said)
        got = {p["store"]: (p["level"], p["qty"], p["day"]) for p in self.pairs(c, item=new["Black", "9"])}
        # in range from 1 March, less 7 days, less 2: 20 February
        self.assertEqual(got, {"Oak Street": (1, 4, "2027-02-20"), "Mill Road": (1, 4, "2027-02-20"), "Pier 9": (2, 8, "2027-02-20")})
        self.assertEqual({p["result"] for p in self.pairs(c, item=new["Black", "13"])}, {rng.NO_LEVEL})
        x = self.line(c)
        self.assertIn("RUNNER2, Black 13: no starting level in 3 stores. Nothing will be ordered for it there.", x["what_happens"])
        self.assertIn("Reorder levels of 1 to 2 and order quantities of 4 to 8 a size start in 3 stores on 20 Feb 2027.", x["what_happens"])
        self.assertEqual((x["with_level"], x["without_level"], x["level_least"], x["level_most"], x["qty_least"], x["qty_most"]), (3, 3, 1, 2, 4, 8))
        self.assertIn("no starting level in 3 stores", self.c(c)["needs_look"])

    def test_a_week_in_the_stores_that_sold_it(self):
        # Main street's 1,584: 1,557 in 21 stores over 182 days and 27 at Mill Road over 42: 8.555 + 0.643 = 9.198 a day; x 7 / 22 = 2.9
        stores = [f"S{i:02}" for i in range(20)]
        for s in stores:
            self.d.store(s)
        self.d.cluster("Wide", *stores, "Oak Street", "Mill Road")
        self.d.item("RUNNER")
        for s in stores:
            self.d.sold("RUNNER", s, 75)
        self.d.sold("RUNNER", "Oak Street", 57)              # 20 x 75 + 57 = 1,557
        self.d.sold("RUNNER", "Mill Road", 27, 42)
        c = self.d.change("Look", ("Add", "RUNNER", "Wide"), **SEASON)
        self.send(c)
        self.run_pass()                                      # 22 stores: the pass works it out
        x = self.line(c)
        self.assertEqual((x["sold"], x["stores_sold"], x["a_week"]), (1584, 22, 2.9))

    def test_a_supermarkets_new_line(self):
        # 8,100 in 30 stores in 90 days: 3 a day in each; level 21, quantity 84. In range from 2 March: written on 21 February
        self.d.item("OAT")
        self.d.item("HONEY")
        self.d.sold("OAT", "Oak Street", 270)
        c = self.d.change("Honey", ("Add", "HONEY", "Oak Street", {"similar_item": "OAT", "from_date": "2027-03-02"}))
        self.approve(c)
        self.assertEqual([(p["level"], p["qty"], p["day"]) for p in self.pairs(c)], [(21, 84, "2027-02-21")])
        self.run_pass(8)                                     # 20 February
        self.assertIsNone(self.d.row("HONEY", "Oak Street"))
        self.run_pass(9)
        self.assertEqual(self.d.row("HONEY", "Oak Street"), (21, 84, 0, None))
        self.assertEqual((self.c(c)["carried_out"], self.c(c)["how_far"]), (1, "Carried out."))

    def test_b_a_store_that_ran_out_is_marked_and_nothing_is_guessed(self):
        self.d.item("COURT")
        self.d.sold("COURT", "Pier 9", 96)
        self.d.ran_out.add(("Pier 9", "COURT"))
        c = self.d.change("Court", ("Add", "COURT", "Main street"), **SEASON)
        self.send(c)
        x = self.line(c)
        self.assertEqual((x["ran_out"], x["sold"], x["a_week"], x["stores_sold"]), (1, 96, 3.7, 1))      # 96 / 182 x 7 = 3.69

    def test_c_a_store_open_for_six_weeks(self):
        # Mill Road: 114 pairs in 42 days = 19 a week; Oak Street: 520 in 182 = 20 a week
        self.d.item("RUNNER")
        self.d.item("BOOT", group="Boots")
        self.d.sold("RUNNER", "Mill Road", 114, 42)
        self.d.sold("RUNNER", "Oak Street", 520)
        self.d.sold("BOOT", "Oak Street", 999)               # another category
        self.d.t[rng.CLUSTER]["Main street"].update(item_group="Shoes", **SEASON)
        said, level = self.svc.sales(self.d, "Main street", "")
        self.assertEqual((said, level), ("Read the sales of 3 stores.", "success"))
        got = {x["store"]: (x["sold"], x["a_week"], x["note"]) for x in self.d.t[rng.CLUSTER]["Main street"]["stores"]}
        self.assertEqual(got, {"Oak Street": (520, 20.0, ""), "Mill Road": (114, 19.0, "First stocked 6 weeks ago"), "Pier 9": (0, 0, "")})

    def test_c_a_store_stocked_three_weeks_ago_whose_items_have_levels(self):
        self.d.item("RUNNER")
        self.d.sold("RUNNER", "Mill Road", 57, 21)           # the report gives no figure a day in an item's first weeks: 57 / 21 x 7 = 19
        self.d.level("RUNNER", "Mill Road", 5, 20)
        self.d.sold("RUNNER", "Oak Street", 182)
        self.d.level("RUNNER", "Oak Street", 0, 0, stop=ago(3))      # nor for one no longer ordered: 182 / 182 x 7 = 7
        self.d.t[rng.CLUSTER]["Main street"].update(item_group="Shoes", **SEASON)
        self.svc.sales(self.d, "Main street", "")
        self.assertEqual({x["store"]: x["a_week"] for x in self.d.t[rng.CLUSTER]["Main street"]["stores"]}, {"Mill Road": 19.0, "Oak Street": 7.0, "Pier 9": 0})

    def test_d_a_pack_that_leaves(self):
        # it sold 11 in 90 days, in one of the three stores; two order it
        self.d.item("PACK")
        self.d.sold("PACK", "Oak Street", 11, stock=5)
        self.d.level("PACK", "Oak Street", 1, 4)
        self.d.level("PACK", "Pier 9", 0, 0)                 # a row at zero already
        c = self.d.change("Out", ("Take out", "PACK", "Main street"))
        self.approve(c)
        stop = (0, 0, 0, TODAY.isoformat())
        self.assertEqual([self.d.row("PACK", s) for s in ("Oak Street", "Pier 9", "Mill Road")], [stop, stop, None])
        self.assertEqual(self.c(c)["carried_out"], 1)
        self.assertIn("Ordering stops in 2 stores on 12 Feb 2027: 5 in stock and 0 on order there today.", self.line(c)["what_happens"])

    def test_what_leaves_names_the_open_requests_and_orders_that_hold_it(self):
        self.d.item("PACK")
        self.d.level("PACK", "Oak Street", 1, 4)
        self.d.put("Purchase Order", "PO-7", docstatus=1, status="To Receive and Bill", items=[{"item_code": "PACK", "warehouse": "Oak Street"}])
        self.d.put("Purchase Order", "PO-6", docstatus=1, status="Completed", items=[{"item_code": "PACK", "warehouse": "Oak Street"}])
        self.d.put("Material Request", "MAT-3", docstatus=0, status="Draft", items=[{"item_code": "PACK", "warehouse": "Oak Street"}, {"item_code": "OTHER", "warehouse": "Oak Street"}])
        self.d.put("Material Request", "MAT-4", docstatus=1, status="Pending", items=[{"item_code": "PACK", "warehouse": "Quay"}])
        c = self.d.change("Out", ("Take out", "PACK", "Main street"))
        self.send(c)
        self.assertIn("Open: MAT-3, PO-7.", self.line(c)["what_happens"])

    def test_e_a_season_that_returns(self):
        # the boot's level comes from the dates the planner names, never from the last 90 days
        self.d.item("BOOT", group="Boots")
        self.d.sold("BOOT", "Oak Street", 91)                # 0.5 a day in the season: 3.5, so 4; 14
        self.d.level("BOOT", "Oak Street", 0, 0, stop=ago(100))
        c = self.d.change("Winter", ("Add", "BOOT", "Oak Street", {"from_date": "2027-09-01"}), **SEASON)
        self.send(c)
        asked = [x[2] for x in self.d.calls if x[0] == "report"]
        self.assertEqual({(f["from_date"], f["to_date"]) for f in asked}, {("2026-08-03", "2027-01-31")})
        self.assertEqual([(p["level"], p["qty"], p["day"]) for p in self.pairs(c)], [(4, 14, "2027-08-23")])


class ChangeTest(Case):
    def test_a_new_color_starts_from_the_color_that_sold_most_and_the_change_says_so(self):
        # last season in Main street: Red 182 (1 a day: 7 and 28), Black 91; the other cluster's Black, 900, says nothing of these stores
        old, new = self.d.style("OLD", ("9",), ("Black", "Red")), self.d.style("NEW", ("9", "10"), ("Sand",))
        self.d.store("Quay")
        self.d.cluster("Small", "Quay")
        self.d.sold(old["Red", "9"], "Oak Street", 182)
        self.d.sold(old["Black", "9"], "Oak Street", 91)
        self.d.sold(old["Black", "9"], "Quay", 900)
        c = self.d.change("New", ("Add", "NEW", "Main street", {"similar_item": "OLD"}), ("Add", "NEW", "Small", {"similar_item": "OLD"}), **SEASON)
        self.send(c)
        got = {(p["store"], p["item"]): (p["level"], p["qty"], p["result"]) for p in self.pairs(c)}
        self.assertEqual((got["Oak Street", new["Sand", "9"]], got["Oak Street", new["Sand", "10"]]), ((7, 28, ""), (0, 0, rng.NO_LEVEL)))
        self.assertIn("NEW, Sand: OLD was not made in it, so 1 size starts from Red, the color that sold most in these stores.", self.c(c)["needs_look"])
        self.assertIn("1 size starts from Black", self.c(c)["needs_look"])

    def test_a_color_made_without_this_size_is_said_so(self):
        old = self.d.style("OLD", ("9",), ("Black",))
        old["Red", "10"] = self.d.item("OLD-Red-10", of="OLD", attrs={"Color": "Red", "Size": "10"})
        self.d.style("NEW", ("10",), ("Black",))
        self.d.sold(old["Red", "10"], "Oak Street", 90)
        c = self.d.change("New", ("Add", "NEW", "Oak Street", {"similar_item": "OLD"}))
        self.send(c)
        self.assertIn("NEW, Black: OLD was not made in it in this size, so 1 size starts from Red", self.c(c)["needs_look"])

    def test_a_season_that_returns_with_some_left_is_warned_of_the_reports_offer(self):
        self.d.item("BOOT")
        self.d.sold("BOOT", "Oak Street", 91, stock=3)
        self.d.level("BOOT", "Oak Street", 0, 0, stop=ago(100))
        c = self.d.change("Winter", ("Add", "BOOT", "Oak Street", {"from_date": ahead(30)}), sales_from=ago(360), sales_to=ago(180))
        self.send(c)
        self.assertIn("1 store still holds some from before. Reorder Levels by Store leaves its level alone for the first weeks. If it has not sold there by then, the report offers to lower it", self.c(c)["needs_look"])

    def test_a_store_that_never_sold_the_similar_item_takes_the_lowest_of_its_cluster(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 182)                # 1 a day: 7 and 28
        self.d.sold("OLD", "Pier 9", 364)                    # 2 a day: 14 and 56
        c = self.d.change("New", ("Add", "NEW", "Main street", {"similar_item": "OLD"}), **SEASON)
        self.send(c)
        self.assertEqual({p["store"]: (p["level"], p["qty"], p["starts_like"]) for p in self.pairs(c)},
                         {"Oak Street": (7, 28, "As OLD sold here"), "Pier 9": (14, 56, "As OLD sold here"), "Mill Road": (7, 28, "As OLD sold at Oak Street")})

    def test_a_similar_item_that_sold_nothing_gives_no_level_though_it_keeps_a_safety_stock(self):
        self.assertIsNone(rng.figure({"sold": 0, "level_new": 2, "qty_new": 2}))
        self.assertEqual(rng.figure({"sold": 1, "level_new": 2, "qty_new": 2, "store": "A"})[:2], (2, 2))

    def test_an_item_that_replaces_its_similar_item(self):
        # the old one is stopped by the same change and disabled before the new one starts: the figure was fixed when it was sent
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        self.d.level("OLD", "Oak Street", 7, 28)
        c = self.d.change("Swap", ("Add", "NEW", "Main street", {"similar_item": "OLD", "from_date": ahead(20)}), ("Take out", "OLD", "Main street"))
        self.approve(c)
        self.assertEqual(self.d.row("OLD", "Oak Street"), (0, 0, 0, TODAY.isoformat()))
        self.d.t["Item"]["OLD"]["disabled"] = 1
        self.assertEqual(self.c(c)["how_far"], "Under way: reorder levels start on 23 Feb 2027.")
        self.run_pass(11)
        self.assertEqual(self.d.row("NEW", "Oak Street"), (7, 28, 0, None))
        # and a change sent once it is gone still reads what it sold
        self.d.item("THIRD")
        c = self.d.change("Later", ("Add", "THIRD", "Pier 9", {"similar_item": "OLD"}))
        self.send(c)
        self.assertEqual([(p["level"], p["qty"]) for p in self.pairs(c)], [(7, 28)])

    def test_an_item_that_left_and_returns_starts_from_its_own_sales_without_its_old_maximum(self):
        self.d.item("RET")
        self.d.sold("RET", "Oak Street", 90)
        self.d.level("RET", "Oak Street", 0, 0, most=5, stop=ago(30))
        self.d.sales[("Oak Street", "RET")] = (90, None, 0)
        c = self.d.change("Back", ("Add", "RET", "Oak Street"))
        self.approve(c)
        self.assertEqual(self.d.row("RET", "Oak Street"), (7, 28, 0, None))      # an old maximum of 5 would cut the order of 28

    def test_a_store_that_keeps_a_maximum_gets_the_reports(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        self.d.level("OLD", "Oak Street", 1, 2, most=20)
        c = self.d.change("Max", ("Add", "NEW", "Oak Street", {"similar_item": "OLD"}))
        self.approve(c)
        self.assertEqual(self.d.row("NEW", "Oak Street"), (7, 28, 35, None))

    def test_an_item_the_store_orders_already_keeps_its_level(self):
        self.d.item("HAS")
        self.d.sold("HAS", "Oak Street", 90)
        self.d.level("HAS", "Oak Street", 3, 9)
        c = self.d.change("Same", ("Add", "HAS", "Oak Street"))
        self.approve(c)
        self.assertEqual(self.d.row("HAS", "Oak Street"), (3, 9, 0, None))
        self.assertIn("1 store orders it already, and nothing changes there.", self.line(c)["what_happens"])
        self.assertEqual(self.c(c)["carried_out"], 1)

    def test_a_press_on_a_site_that_reads_slowly_is_left_to_the_pass(self):
        # Desk waits ten seconds. Five of them went on reading one store: writing would pass the rest, and Desk would say that nothing answered
        self.d.item("PACK")
        self.d.sold("PACK", "Oak Street", 90)
        c, real, late, report = self.d.change("New", ("Add", "PACK", "Oak Street", {"similar_item": "PACK"})), time.monotonic, [0.0], self.d.report

        def slow(*about, **more):
            late[0] = 5.0                                    # once, however many reports it reads
            return report(*about, **more)
        with unittest.mock.patch.object(self.d, "report", slow), unittest.mock.patch.object(app.time, "monotonic", lambda: real() + late[0]):
            self.assertIn("It goes to its approver by itself", self.send(c)[0])
        self.assertEqual((self.c(c)["workflow_state"], self.pairs(c)), (rng.DRAFT, []))
        self.run_pass()
        self.assertEqual(self.c(c)["workflow_state"], rng.WAITING)

    def test_a_press_on_a_site_that_saves_slowly_is_left_to_the_pass(self):
        # read in a moment, then two seconds a notice: five of them would pass Desk's ten seconds; the pass writes each store's one notice
        for s in ("Quay", "Harbor"):
            self.d.store(s)
        self.d.cluster("Five", "Oak Street", "Mill Road", "Pier 9", "Quay", "Harbor")
        self.d.item("PACK")
        self.d.sold("PACK", "Oak Street", 90)
        c, real, late, insert = self.d.change("New", ("Add", "PACK", "Five", {"similar_item": "PACK"})), time.monotonic, [0.0], self.d.insert

        def slow(doctype, body):
            late[0] += 2 * (doctype == rng.NOTICE)
            return insert(doctype, body)
        with unittest.mock.patch.object(self.d, "insert", slow), unittest.mock.patch.object(app.time, "monotonic", lambda: real() + late[0]):
            self.assertIn("It goes to its approver by itself", self.send(c)[0])
        self.assertLessEqual(late[0], 6)
        self.run_pass()
        self.assertEqual((self.c(c)["workflow_state"], sorted(n["store"] for n in self.d.all(rng.NOTICE, range_change=c))), (rng.WAITING, ["Harbor", "Mill Road", "Oak Street", "Pier 9", "Quay"]))

    def test_the_pages_own_send_has_the_time_it_had(self):
        # the page waits longer than Desk: a site that reads for ten seconds is still worked out while she looks
        self.d.item("PACK")
        self.d.sold("PACK", "Oak Street", 90)
        c, real, late, report = self.d.change("New", ("Add", "PACK", "Oak Street", {"similar_item": "PACK"})), time.monotonic, [0.0], self.d.report

        def slow(*about, **more):
            late[0] = 14.0
            return report(*about, **more)
        with unittest.mock.patch.object(self.d, "report", slow), unittest.mock.patch.object(app.time, "monotonic", lambda: real() + late[0]):
            self.svc.send(self.d, c, "dana@ace.example", 25)
        self.assertEqual(self.c(c)["workflow_state"], rng.WAITING)

    def test_a_level_kept_for_its_season_is_ordered_and_keeps_its_figures(self):
        # train T101: the report leaves such a level alone until a day, and says what its sales alone call for under the names of an item no longer ordered
        self.d.item("COAT")
        self.d.sold("COAT", "Oak Street", 90)
        self.d.level("COAT", "Oak Street", 30, 60, kept=ahead(40))
        c = self.d.change("Same", ("Add", "COAT", "Oak Street"))
        self.approve(c)
        self.assertEqual(self.d.row("COAT", "Oak Street"), (30, 60, 0, None))
        self.assertIn("1 store orders it already, and nothing changes there.", self.line(c)["what_happens"])

    def test_a_size_ordered_by_its_styles_level_stands_on_it(self):
        # the level sits on the style, with a maximum and without one, kept for a season and not: nothing is written, and no size gets a row of its own
        for n, (most, kept) in enumerate(((0, None), (90, None), (0, ahead(40)), (90, ahead(40)))):
            z = self.d.style(f"BOOT{n}", ("9", "10"))
            for i in z.values():
                self.d.sold(i, "Oak Street", 90)
            self.d.level(f"BOOT{n}", "Oak Street", 30, 60, most, kept=kept)
            c = self.d.change("Same", ("Add", f"BOOT{n}", "Oak Street"))
            self.approve(c)
            self.assertEqual(({p["result"] for p in self.pairs(c) if not p["style"]}, [self.d.row(i, "Oak Street") for i in z.values()]), ({rng.ALREADY}, [None, None]), (most, kept))
            self.assertEqual((self.d.row(f"BOOT{n}", "Oak Street"), self.c(c)["carried_out"]), ((30, 60, most, None), 1))

    def test_a_season_the_app_started_again_is_ordered_the_day_after(self):
        # the site keeps a level that starts again for a new item's days: a second change finds it ordered
        self.d.item("BOOT")
        self.d.sold("BOOT", "Oak Street", 91)
        self.d.level("BOOT", "Oak Street", 0, 0, stop=ago(100))
        self.approve(self.d.change("Winter", ("Add", "BOOT", "Oak Street"), **SEASON))
        self.run_pass()
        has = self.d.row("BOOT", "Oak Street")
        self.assertGreater(has[0], 0)
        self.d.sold("BOOT", "Oak Street", 900)               # by its sales since, a second start would write another figure
        c = self.d.change("Again", ("Add", "BOOT", "Oak Street"), **SEASON)
        self.approve(c)
        self.run_pass()
        self.assertEqual(self.d.row("BOOT", "Oak Street"), has)
        self.assertIn("1 store orders it already, and nothing changes there.", self.line(c)["what_happens"])

    def test_a_change_canceled_the_day_before_its_first_day(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.item("GONE")
        self.d.sold("OLD", "Oak Street", 90)
        self.d.level("GONE", "Oak Street", 2, 5)
        first = self.d.change("First", ("Add", "GONE", "Main street"))
        self.approve(first)
        c = self.d.change("Off", ("Add", "NEW", "Main street", {"similar_item": "OLD", "from_date": ahead(15)}), ("Take out", "GONE", "Main street", {"stop_on": ahead(6)}))
        self.approve(c)
        self.assertEqual(len(self.d.all(rng.RANGE)), 2)
        self.run_pass(5)                                     # the day before
        self.d.step(c, "Cancel")
        self.run_pass()
        self.run_pass(30)
        self.assertEqual((self.d.row("GONE", "Oak Street"), self.d.row("NEW", "Oak Street")), ((2, 5, 0, None), None))
        self.assertEqual(self.c(c)["how_far"], "Canceled: no level was started and none was stopped.")
        (left,) = self.d.all(rng.RANGE)                      # the range is as it was
        self.assertEqual((left["item"], left["in_range"], left["stop_on"], left["range_change"]), ("GONE", 1, None, first))
        self.assertEqual({x["status"] for x in self.d.all(rng.NOTICE, range_change=c)}, {rng.NO})
        self.assertIn(("oak.street@ace.example", rng.NO, "Oak Street"), self.d.mail)
        self.assertIn(("readers", "Canceled", c), self.d.mail)
        self.assertIn("was canceled", self.svc.order(self.d, self.d.all(rng.NOTICE, range_change=c)[0]["name"], "")[0])

    def test_it_cannot_be_canceled_once_a_level_has_started(self):
        self.d.item("GONE")
        self.d.level("GONE", "Oak Street", 2, 5)
        c = self.d.change("Out", ("Take out", "GONE", "Main street"))
        self.approve(c)
        with self.assertRaises(app.TenantError):
            self.d.step(c, "Cancel")

    def test_a_later_change_is_never_undone_by_an_earlier_one(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        one = self.d.change("In", ("Add", "NEW", "Main street", {"similar_item": "OLD", "from_date": ahead(20)}))
        self.approve(one)
        two = self.d.change("Out again", ("Take out", "NEW", "Main street"))
        self.approve(two)
        self.run_pass(12)
        self.assertEqual(self.d.row("NEW", "Oak Street"), (0, 0, 0, TODAY.isoformat()))
        self.assertEqual({p["result"] for p in self.pairs(one, does="Join")}, {rng.NOT_NEEDED})
        self.assertEqual(self.c(one)["carried_out"], 1)

    def test_a_renamed_item_keeps_its_one_range_line(self):
        self.d.item("OLD")
        self.approve(self.d.change("In", ("Add", "OLD", "Main street")))
        self.d.item("NEWNAME")                               # the site renames it: every link follows
        for x in self.d.all(rng.RANGE):
            x["item"] = "NEWNAME"
        self.approve(self.d.change("Out", ("Take out", "NEWNAME", "Main street")))
        self.assertEqual(len(self.d.all(rng.RANGE)), 1)

    def test_an_item_kept_after_all_and_approved_after_its_stop_is_ordered_again(self):
        self.d.item("X")
        self.d.sold("X", "Oak Street", 90)
        self.d.level("X", "Oak Street", 3, 9, most=20)
        self.approve(self.d.change("Out", ("Take out", "X", "Main street", {"stop_on": ahead(5)})))
        self.day = 2
        keep = self.d.change("Keep it", ("Add", "X", "Main street"))
        self.send(keep)
        self.assertIn("1 store orders it already", self.line(keep)["what_happens"])
        self.run_pass(5)
        self.assertEqual(self.d.row("X", "Oak Street")[:2], (0, 0))
        self.d.step(keep, "Approve")
        self.run_pass(6)
        self.assertEqual(self.d.row("X", "Oak Street"), (3, 9, 20, None))      # as it stood before the stop
        self.assertEqual({p["result"] for p in self.pairs(keep, item="X") if p["store"] == "Oak Street"}, {rng.STARTED})

    def test_of_two_changes_that_start_one_item_the_later_ones_figure_stands(self):
        for i, units in (("OLD", 90), ("BIG", 180), ("NEW", 0)):
            self.d.item(i)
            self.d.sold(i, "Oak Street", units, stock=0)
        for name, like in (("First", "OLD"), ("Second", "BIG")):
            self.approve(self.d.change(name, ("Add", "NEW", "Oak Street", {"similar_item": like, "from_date": ahead(20)})))
            self.day = 1
        self.run_pass(11)
        self.assertEqual(self.d.row("NEW", "Oak Street"), (14, 56, 0, None))

    def test_two_changes_canceled_one_after_the_other(self):
        self.d.item("X")
        self.d.level("X", "Oak Street", 3, 9)
        self.approve(self.d.change("In", ("Add", "X", "Main street")))
        a = self.d.change("Out", ("Take out", "X", "Main street", {"stop_on": ahead(20)}))
        self.approve(a)
        self.day = 1
        b = self.d.change("Out sooner", ("Take out", "X", "Main street", {"stop_on": ahead(10)}))
        self.approve(b)
        for c, stop in ((b, ahead(20)), (a, None)):
            self.d.step(c, "Cancel")
            self.run_pass()
            (line,) = self.d.all(rng.RANGE)
            self.assertEqual((line["in_range"], line["stop_on"]), (1, stop))

    def test_what_the_writer_says_to_a_person_stands_on_the_change(self):
        self.d.item("X")
        self.d.level("X", "Oak Street", 3, 9)
        self.d.note = "Sizes now keep their own levels."
        c = self.d.change("Out", ("Take out", "X", "Main street"))
        self.approve(c)
        self.assertEqual(self.c(c)["needs_look"], "Sizes now keep their own levels.")

    def test_a_launch_that_slips_starts_on_its_new_day_alone(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        one = self.d.change("March", ("Add", "NEW", "Oak Street", {"similar_item": "OLD", "from_date": ahead(20)}))
        self.approve(one)
        self.approve(self.d.change("April", ("Add", "NEW", "Oak Street", {"similar_item": "OLD", "from_date": ahead(50)})))
        self.run_pass(11)
        self.assertEqual((self.d.row("NEW", "Oak Street"), self.pairs(one)[0]["result"], self.pairs(one)[0]["why"]), (None, rng.NOT_NEEDED, "A later change starts it on 3 Apr 2027."))
        self.run_pass(40)
        self.assertIsNone(self.d.row("NEW", "Oak Street"))
        self.run_pass(41)
        self.assertEqual(self.d.row("NEW", "Oak Street"), (7, 28, 0, None))

    def test_a_return_planned_before_the_exit_does_not_keep_it_on_order_all_summer(self):
        self.d.item("BOOT")
        self.d.sold("BOOT", "Oak Street", 90)
        self.d.level("BOOT", "Oak Street", 5, 20)
        self.approve(self.d.change("In", ("Add", "BOOT", "Oak Street")))
        self.approve(self.d.change("Exit", ("Take out", "BOOT", "Oak Street", {"stop_on": ahead(17)})))
        back = self.d.change("Return", ("Add", "BOOT", "Oak Street", {"from_date": ahead(200)}))
        self.approve(back)
        self.assertEqual([(p["day"], p["result"]) for p in self.pairs(back)], [(ahead(191), "")])
        self.run_pass(17)
        self.assertEqual(self.d.row("BOOT", "Oak Street"), (0, 0, 0, ahead(17)))
        self.run_pass(190)
        self.assertEqual(self.d.row("BOOT", "Oak Street")[:2], (0, 0))
        self.run_pass(191)
        self.assertEqual(self.d.row("BOOT", "Oak Street"), (7, 28, 0, None))

    def test_an_end_given_after_the_launch_was_approved_and_before_it_started(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        self.approve(self.d.change("Launch", ("Add", "NEW", "Oak Street", {"similar_item": "OLD", "from_date": ahead(20)})))
        self.approve(self.d.change("End", ("Take out", "NEW", "Oak Street", {"stop_on": ahead(100)})))
        self.run_pass(11)
        self.assertEqual(self.d.row("NEW", "Oak Street"), (7, 28, 0, None))
        self.run_pass(100)
        self.assertEqual(self.d.row("NEW", "Oak Street"), (0, 0, 0, ahead(100)))

    def test_what_a_store_still_holds_with_no_level_is_stopped_too(self):
        self.d.item("LAST")
        self.d.sold("LAST", "Oak Street", 0, stock=4)
        c = self.d.change("Out", ("Take out", "LAST", "Main street"))
        self.approve(c)
        self.assertEqual((self.d.row("LAST", "Oak Street"), self.d.row("LAST", "Pier 9")), ((0, 0, 0, TODAY.isoformat()), None))

    def test_a_change_approved_after_its_first_day_starts_the_same_day(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        c = self.d.change("Late", ("Add", "NEW", "Oak Street", {"similar_item": "OLD", "from_date": ahead(12)}))
        self.send(c)
        self.day = 7                                         # its level was to start on the 3rd
        NOW[0] = TODAY + datetime.timedelta(days=7)
        self.d.step(c, "Approve")
        self.run_pass()
        self.assertEqual(self.d.row("NEW", "Oak Street"), (7, 28, 0, None))

    def test_a_season_that_starts_and_ends(self):
        self.d.item("OLD")
        self.d.item("XMAS")
        self.d.sold("OLD", "Oak Street", 90)
        c = self.d.change("Christmas", ("Add", "XMAS", "Oak Street", {"similar_item": "OLD", "from_date": ahead(20), "stop_on": ahead(40), "last_day": ahead(60)}))
        self.approve(c)
        (said,) = self.d.all(rng.NOTICE)                     # it joins, and stops at its season's end: it does not leave the range on the day it is approved
        self.assertEqual((said["joins"], said["leaves"], "Leaves your range" in said["summary"], "Ordering stops at the end of the season" in said["summary"]), (1, 0, False, True))
        self.run_pass(11)
        self.assertEqual(self.d.row("XMAS", "Oak Street"), (7, 28, 0, None))
        self.assertEqual(self.c(c)["how_far"], "Under way: ordering stops on 24 Mar 2027.")
        self.run_pass(40)
        self.assertEqual(self.d.row("XMAS", "Oak Street"), (0, 0, 0, ahead(40)))
        (line,) = self.d.all(rng.RANGE)
        self.assertEqual(line["in_range"], 1)                # it sells until its last day
        self.run_pass(61)
        self.assertEqual((line["in_range"], self.c(c)["carried_out"]), (0, 1))

    def test_a_stop_is_suggested_from_the_last_day(self):
        self.d.item("OLD")
        self.d.level("OLD", "Oak Street", 7, 28)
        c = self.d.change("Ends", ("Take out", "OLD", "Main street", {"last_day": ahead(60)}))
        self.send(c)
        self.assertEqual(self.line(c)["stop_on"], ahead(60 - 7 - 28))
        self.assertIn("arrives 7 days later and is meant to last 28", self.line(c)["what_happens"])

    def test_a_suggested_stop_follows_the_suppliers_time_and_a_last_day_moved_later(self):
        self.d.item("FAR", lead_time_days=60)
        self.d.level("FAR", "Oak Street", 7, 28)
        c = self.d.change("Ends", ("Take out", "FAR", "Main street", {"last_day": ahead(120)}))
        self.send(c)
        self.assertEqual(self.line(c)["stop_on"], ahead(120 - 60 - 28))
        self.assertIn("arrives 60 days later", self.line(c)["what_happens"])
        self.d.step(c, "Take back")
        self.d.update(rng.LINE, self.line(c)["name"], {"last_day": ahead(200)})
        self.send(c)
        self.assertEqual(self.line(c)["stop_on"], ahead(200 - 60 - 28))
        self.d.step(c, "Take back")
        self.d.update(rng.LINE, self.line(c)["name"], {"stop_on": ahead(90)})      # her own day stands
        self.send(c)
        self.assertEqual(self.line(c)["stop_on"], ahead(90))

    def test_the_lead_time_is_the_items_own_or_the_sites_usual_one(self):
        self.d.item("OLD")
        self.d.item("FAR", lead_time_days=30)
        self.d.item("NEAR")
        self.d.sold("OLD", "Oak Street", 90)
        self.d.t["Retail AI Agents"]["Retail AI Agents"]["usual_lead_time"] = 10
        c = self.d.change("Two", *[("Add", i, "Oak Street", {"similar_item": "OLD", "from_date": ahead(50)}) for i in ("FAR", "NEAR")])
        self.send(c)
        self.assertEqual({p["item"]: p["day"] for p in self.pairs(c)}, {"FAR": ahead(50 - 32), "NEAR": ahead(50 - 12)})

    def test_a_line_with_a_cluster_and_a_store_is_the_stores_own(self):
        self.d.item("GONE")
        for s in ("Oak Street", "Pier 9"):
            self.d.level("GONE", s, 2, 5)
        c = self.d.change("Both")
        self.d.insert(rng.LINE, {"range_change": c, "does": "Take out", "item": "GONE", "cluster": "Main street", "store": "Pier 9"})
        self.approve(c)
        self.assertEqual((self.d.row("GONE", "Oak Street"), self.d.row("GONE", "Pier 9")), ((2, 5, 0, None), (0, 0, 0, TODAY.isoformat())))
        self.assertEqual([(x["cluster"] or "", x["store"]) for x in self.d.all(rng.RANGE)], [("", "Pier 9")])

    def test_a_store_that_never_had_a_dropped_style_gets_no_e_mail(self):
        z = self.d.style("STY", ("8",))
        self.d.level(z["Black", "8"], "Oak Street", 2, 5)
        self.approve(self.d.change("Out", ("Take out", "STY", "Main street")))
        self.assertEqual([m[0] for m in self.d.mail if m[0] != "readers"], ["oak.street@ace.example"])

    def test_the_store_reads_each_day_and_what_is_there(self):
        self.d.style("RUN", ("8", "9"))
        self.d.style("RUN2", ("8", "9"))
        for z, units in (("8", 90), ("9", 180)):             # 1 and 2 a day: levels 7 and 14, quantities 28 and 56
            self.d.sold(f"RUN-Black-{z}", "Oak Street", units)
        self.d.item("PACK")
        self.d.level("PACK", "Oak Street", 1, 4)
        self.d.sold("PACK", "Oak Street", 1, stock=6)
        self.d.t["Bin"]["PACK@Oak Street"].update(ordered_qty=12, indented_qty=5)
        c = self.d.change("Read", ("Add", "RUN2", "Oak Street", {"similar_item": "RUN", "from_date": ahead(20)}), ("Take out", "PACK", "Oak Street", {"stop_on": ahead(3), "last_day": ahead(30)}))
        self.send(c)
        words = self.d.all(rng.NOTICE)[0]["summary"]
        self.assertIn("<td>RUN2</td><td>4 Mar 2027</td><td>level 7 to 14 and order 28 to 56 a size, from 23 Feb 2027</td>", words)
        self.assertIn("<td>PACK</td><td>15 Feb 2027</td><td>6</td><td>17</td><td>14 Mar 2027</td>", words)
        self.assertIn("6 in stock and 17 on order there today.", self.line(c, "PACK")["what_happens"])

    def test_a_dropped_style_stops_its_sizes_and_the_ones_made_later(self):
        z = self.d.style("STY", ("8", "9"))
        self.d.level(z["Black", "8"], "Oak Street", 2, 5)
        self.d.level(z["Black", "8"], "Pier 9", 2, 5)
        self.d.sold(z["Black", "9"], "Oak Street", 9)
        c = self.d.change("Out", ("Take out", "STY", "Oak Street"))
        self.approve(c)
        stop = (0, 0, 0, TODAY.isoformat())
        self.assertEqual([self.d.row(i, "Oak Street") for i in (z["Black", "8"], z["Black", "9"], "STY")], [stop] * 3)
        self.assertEqual(self.d.row(z["Black", "8"], "Pier 9"), (2, 5, 0, None))      # its other store goes on
        # it comes back: the style's own stop goes too, or a size made later would stay stopped
        self.d.sales[("Oak Street", z["Black", "9"])] = (90, None, 0)
        self.d.sales[("Oak Street", z["Black", "8"])] = (90, None, 0)
        c = self.d.change("Back", ("Add", "STY", "Oak Street"))
        self.approve(c)
        self.assertEqual([self.d.row(i, "Oak Street") for i in (z["Black", "8"], z["Black", "9"], "STY")], [(7, 28, 0, None), (7, 28, 0, None), (0, 0, 0, None)])

    def test_the_stores_own_line_wins(self):
        self.d.item("SPEC")
        self.d.item("OLD")
        for s in ("Oak Street", "Pier 9"):
            self.d.sold("OLD", s, 90)
        a = self.d.change("Not at the pier", ("Take out", "SPEC", "Pier 9"))
        self.approve(a)
        b = self.d.change("In", ("Add", "SPEC", "Main street", {"similar_item": "OLD"}))
        self.approve(b)
        self.assertEqual((self.d.row("SPEC", "Oak Street"), self.d.row("SPEC", "Pier 9")), ((7, 28, 0, None), None))
        self.assertIn("1 store has it from its own range line or another cluster, which stands.", self.line(b)["what_happens"])

    def test_the_starting_range_starts_nothing_stops_nothing_and_tells_no_store(self):
        self.d.item("A")
        self.d.item("B")
        self.d.sold("A", "Oak Street", 90)
        self.d.level("B", "Oak Street", 2, 5)
        c = self.d.change("What we sell", ("Add", "A", "Main street"), ("Take out", "B", "Main street"), starting_range=1)
        self.approve(c)
        self.run_pass(30)
        self.assertEqual((self.d.row("A", "Oak Street"), self.d.row("B", "Oak Street"), self.d.all(rng.NOTICE), self.d.mail), (None, (2, 5, 0, None), [], []))
        self.assertEqual({x["item"]: x["in_range"] for x in self.d.all(rng.RANGE)}, {"A": 1, "B": 0})
        self.assertEqual((self.c(c)["carried_out"], self.c(c)["how_far"]), (1, "Carried out: the starting range is written down."))
        self.assertFalse([x for x in self.d.calls if x[0] == app.WRITER])
        self.assertEqual({x["item"]: (x["sold"], x["stores_sold"], x["in_stock"], x["stores_ordering"]) for x in self.d.all(rng.RANGE)}, {"A": (90, 1, 10, 0), "B": (0, 0, 0, 1)})

    def test_a_change_taken_back_and_one_rejected_edited_and_sent_again(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        c = self.d.change("Twice", ("Add", "NEW", "Main street", {"similar_item": "OLD"}))
        self.send(c)
        self.assertEqual(len(self.d.all(rng.NOTICE)), 3)
        self.assertIn("It stands at Waiting for approval", self.send(c)[0])
        with self.assertRaises(app.TenantError):             # a sent change's lines cannot be changed
            self.d.update(rng.LINE, self.line(c)["name"], {"from_date": ahead(50)})
        self.d.step(c, "Take back")
        self.run_pass()
        self.assertEqual(self.d.all(rng.NOTICE), [])
        self.send(c)
        self.d.step(c, "Reject")
        self.assertIn("Edit and send again", self.send(c)[0])
        self.run_pass()
        self.d.step(c, "Edit and send again")
        self.d.update(rng.LINE, self.line(c)["name"], {"from_date": ahead(50)})
        self.approve(c)
        self.assertEqual({p["day"] for p in self.pairs(c)}, {ahead(41)})
        self.assertEqual(len(self.d.all(rng.NOTICE)), 3)
        self.assertIsNone(self.d.row("NEW", "Oak Street"))

    def test_each_store_is_told_at_its_own_address_alone_and_the_readers_once(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        self.d.t["Warehouse"]["Pier 9"]["email_id"] = ""
        c = self.d.change("Told", ("Add", "NEW", "Main street", {"similar_item": "OLD"}))
        self.send(c)
        self.assertEqual(self.d.mail, [])                    # nobody is told of a change nobody approved
        self.d.step(c, "Approve")
        self.run_pass()
        self.run_pass(1)
        self.assertEqual(sorted(self.d.mail), [("mill.road@ace.example", "Approved", "Mill Road"), ("oak.street@ace.example", "Approved", "Oak Street"), ("readers", "Approved", c)])
        oak = next(x for x in self.d.all(rng.NOTICE) if x["store"] == "Oak Street")
        self.assertIn("Joins your range", oak["summary"])
        self.assertNotIn("Mill Road", oak["summary"])

    def test_what_is_wrong_is_said_before_anything_is_worked_out(self):
        z = self.d.style("STY", ("9",))
        self.d.item("OFF", disabled=1)
        c = self.d.change("Wrong", ("Add", z["Black", "9"], "Main street"), ("Add", "OFF", "Main street"), ("Add", "STY", "Main street", {"similar_item": z["Black", "9"]}))
        said, level = self.send(c)
        self.assertEqual((level, self.c(c)["workflow_state"], self.d.all(rng.NOTICE)), ("warning", rng.DRAFT, []))
        self.assertIn("Put 3 lines right first.", said)
        self.assertIn("is one size. Range its style, STY", self.c(c)["needs_look"])
        self.assertIn("OFF is disabled", self.c(c)["needs_look"])
        self.d.item("MUG")
        c = self.d.change("Unlike", ("Add", "MUG", "Main street", {"similar_item": "STY"}))
        self.send(c)
        self.assertIn("one has sizes and the other has none", self.c(c)["needs_look"])
        self.assertIn("It has no lines yet.", self.send(self.d.change("Empty"))[0])

    def test_a_line_changed_while_the_pass_works_it_out_is_no_timeout(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        c = self.d.change("Edit", ("Add", "NEW", "Main street", {"similar_item": "OLD"}))
        self.d.update(rng.CHANGE, c, {"asked": 1})
        once = []

        def edit(what, *about):
            if what == "report" and not once:
                once.append(1)
                self.d.update(rng.LINE, self.line(c)["name"], {"from_date": ahead(30)})
        self.d.fail = edit
        self.run_pass()
        self.assertEqual((self.c(c)["asked"], self.c(c).get("needs_look") or ""), (1, ""))
        self.run_pass()
        self.assertEqual((self.c(c)["workflow_state"], self.c(c)["asked"], {p["day"] for p in self.pairs(c)}), (rng.WAITING, 0, {ahead(21)}))

    def test_a_pass_that_meets_a_press_leaves_its_notices_alone(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        c = self.d.change("Meet", ("Add", "NEW", "Main street", {"similar_item": "OLD"}))
        wrote = []

        def meet(what, *about):
            if what == "insert" and about[0] == rng.NOTICE:
                wrote.append(1)
                if len(wrote) == 3:
                    self.svc.pass_site(self.d, 900)
        self.d.fail = meet
        self.send(c)
        self.d.fail = None
        self.assertEqual((len(self.d.all(rng.NOTICE)), self.c(c)["progress"], self.c(c)["workflow_state"]), (3, "", rng.WAITING))

    def test_a_line_added_while_the_notices_are_written_is_worked_out_too(self):
        self.d.item("OLD")
        self.d.level("OLD", "Oak Street", 2, 5)
        self.d.item("LATE")
        self.d.level("LATE", "Oak Street", 2, 5)
        c = self.d.change("Add", ("Take out", "OLD", "Main street"))
        once = []

        def add(what, *about):
            if what == "insert" and about[0] == rng.NOTICE and not once:
                once.append(1)
                self.d.insert(rng.LINE, {"range_change": c, "does": "Take out", "item": "LATE", "cluster": "Main street"})
        self.d.fail = add
        self.send(c)
        self.assertEqual(self.c(c)["workflow_state"], rng.DRAFT)
        self.run_pass()
        self.assertEqual({p["item"] for p in self.pairs(c)}, {"OLD", "LATE"})

    def test_many_things_to_look_at_fit_the_field(self):
        for i in range(120):
            self.d.item(f"N{i:03}")
        c = self.d.change("Many", *[("Add", f"N{i:03}", "Oak Street") for i in range(120)])
        self.send(c)
        self.assertEqual(len(self.c(c)["needs_look"].split("\n")), 51)
        self.assertIn("And 70 more: each line says its own, under What happens.", self.c(c)["needs_look"])

    def test_a_change_too_large_for_one_go_is_said_before_any_sale_is_read(self):
        self.d.style("BIG", ("9",))
        self.addCleanup(setattr, app, "PAIRS_MAX", app.PAIRS_MAX)
        app.PAIRS_MAX = 2
        said, level = self.send(self.d.change("Big", ("Add", "BIG", "Main street")))
        self.assertEqual((level, [x for x in self.d.calls if x[0] == "report"]), ("warning", []))
        self.assertIn("It is about 3 pairs of a store and a size, too many for one change.", said)

    def test_a_line_changed_while_the_change_is_worked_out_starts_it_again(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        c = self.d.change("Edit", ("Add", "NEW", "Main street", {"similar_item": "OLD"}))
        once = []

        def edit(what, *about):
            if what == "report" and not once:
                once.append(1)
                self.d.update(rng.LINE, self.line(c)["name"], {"from_date": ahead(30)})
        self.d.fail = edit
        self.assertIn("It is being worked out", self.send(c)[0])
        self.assertEqual((self.c(c)["workflow_state"], self.d.all(rng.NOTICE)), (rng.DRAFT, []))
        self.run_pass()
        self.assertEqual((self.c(c)["workflow_state"], {p["day"] for p in self.pairs(c)}), (rng.WAITING, {ahead(21)}))


class CountTest(Case):
    def test_a_shoe_in_two_colors_is_one_item_as_its_stores_notices_count_it(self):
        """*3 items join* was said of one shoe, beside a notice that said one."""
        self.d.style("TR2", ("9",), ("Sand", "Slate"))
        c = self.d.change("Two colors", ("Add", "TR2/Sand", "Main street"), ("Add", "TR2/Slate", "Main street"), ("Add", "TR2", "Oak Street"))
        self.send(c)
        self.assertEqual(self.c(c)["totals"], "Main street (3 stores): 1 item joins.\nOak Street: 1 item joins.")
        self.assertEqual({x["joins"] for x in self.d.all(rng.NOTICE)}, {1})


class WarehouseTest(Case):
    def setUp(self):
        super().setUp()
        self.d.store("Central")
        self.d.item("OLD", warehouse="Central")
        self.d.item("NEW", warehouse="Central")
        for s in ("Oak Street", "Pier 9"):
            self.d.sold("OLD", s, 90)
            self.d.level("OLD", s, 7, 28, kind="Transfer")

    def test_stores_filled_from_a_warehouse_nobody_told_to_buy(self):
        c = self.d.change("New", ("Add", "NEW", "Main street", {"similar_item": "OLD"}))
        self.send(c)
        self.assertIn("In the plan, not bought: NEW for 3 stores. Central has none of it in stock or on order and no level for it, and no first order is asked for here. Planned by dana@ace.example. Give it a first order, or buy it for the warehouse.", self.c(c)["needs_look"])
        self.assertIn("In the plan, not bought: NEW for 3 stores.", self.d.all(rng.LINE, range_change=c)[0]["what_happens"])
        self.d.step(c, "Take back")
        self.d.level("NEW", "Central", 10, 50)
        self.send(c)
        self.assertNotIn("not bought", self.c(c)["needs_look"])
        self.d.step(c, "Approve")
        self.run_pass()
        self.assertEqual(self.d.t["Item"]["NEW"]["reorder_levels"][-1]["material_request_type"], "Transfer")

    def test_a_store_filled_from_the_warehouse_stays_so_though_its_figure_comes_from_another(self):
        self.d.t["Item"]["OLD"]["reorder_levels"][0]["material_request_type"] = "Purchase"      # Oak Street buys it; Pier 9 has it sent, and sold none
        self.d.sales[("Pier 9", "OLD")] = (0, None, 5)
        c = self.d.change("New", ("Add", "NEW", "Main street", {"similar_item": "OLD"}))
        self.send(c)
        self.assertEqual({p["store"]: p["request_type"] for p in self.pairs(c)}, {"Oak Street": "Purchase", "Pier 9": "Transfer", "Mill Road": "Purchase"})
        self.assertIn("In the plan, not bought: NEW for 1 store.", self.c(c)["needs_look"])

    def test_all_that_nobody_bought_is_one_sentence_with_its_stores_and_who_planned_it(self):
        """Four paragraphs said nearly the same thing of one shoe, a cluster each, and none said that it was planned and not bought."""
        self.d.item("NEWER", warehouse="Central")
        self.d.item("LOOSE")                                 # it names no warehouse
        self.d.cluster("Small", "Pier 9")
        lines = [("Add", "NEW", "Main street"), ("Add", "NEW", "Small"), ("Add", "NEWER", "Small"), ("Add", "LOOSE", "Pier 9")]
        c = self.d.change("New", *((*x, {"similar_item": "OLD"}) for x in lines))
        self.send(c)
        look = self.c(c)["needs_look"].split("\n")
        self.assertEqual(look[0], "In the plan, not bought: NEW for 3 stores, NEWER for 1 store. Central has none of them in stock or on order and no level for them, and no first order is asked for here. Planned by dana@ace.example. Give each a first order, or buy them for the warehouse.")
        self.assertEqual([w for w in look[1:] if "bought" in w], [])
        self.assertIn("1 store of these is filled by transfer, and LOOSE names no usual warehouse: whoever sends it chooses one.", look)

    def test_the_last_stores_a_warehouse_fills(self):
        self.d.level("OLD", "Central", 100, 500)
        c = self.d.change("Out", ("Take out", "OLD", "Main street"))
        self.send(c)
        self.assertIn("To stop it there too, add a line: Take out, store Central.", self.c(c)["needs_look"])
        self.d.step(c, "Take back")
        self.d.insert(rng.LINE, {"range_change": c, "does": "Take out", "item": "OLD", "store": "Central"})
        self.approve(c)
        self.assertEqual(self.d.row("OLD", "Central"), (0, 0, 0, TODAY.isoformat()))

    def test_one_store_that_leaves_says_nothing_of_the_warehouse(self):
        self.d.level("OLD", "Central", 100, 500)
        c = self.d.change("Out", ("Take out", "OLD", "Pier 9"))
        self.send(c)
        self.assertEqual(self.c(c)["needs_look"], "")


class WritingTest(Case):
    """Only what is read back counts."""

    def setUp(self):
        super().setUp()
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)

    def test_two_levels_at_one_store_are_never_said_to_be_stopped(self):
        self.d.level("OLD", "Oak Street", 5, 10)
        self.d.level("OLD", "Oak Street", 5, 10, kind="Transfer")
        c = self.d.change("Out", ("Take out", "OLD", "Main street"))
        self.approve(c)
        (p,) = self.pairs(c)
        self.assertEqual((p["result"], p["why"][:24], self.c(c)["carried_out"]), (rng.NOT_STOPPED, "Two levels at this store", 0))
        self.assertIn("Not finished: 1 line could not be done:", self.c(c)["how_far"])
        writes = len([x for x in self.d.calls if x[0] == app.WRITER])
        self.run_pass()                                      # tried once a day, not every five minutes
        self.assertEqual(len([x for x in self.d.calls if x[0] == app.WRITER]), writes)
        self.d.t["Item"]["OLD"]["reorder_levels"].pop()      # the buyer takes one off
        self.run_pass(1)
        self.assertEqual((self.pairs(c)[0]["result"], self.c(c)["carried_out"], self.c(c)["how_far"]), (rng.STOPPED, 1, "Carried out."))

    def test_the_writers_word_alone_is_not_believed(self):
        c = self.d.change("New", ("Add", "NEW", "Oak Street", {"similar_item": "OLD"}))
        self.d._set_reorder_levels = lambda rows: {"rows": [{"item_code": r["item_code"], "store": r["store"], "written": True, "why": None} for r in rows], "note": None}
        self.approve(c)
        self.assertEqual((self.pairs(c)[0]["result"], self.c(c)["carried_out"]), (rng.NOT_STARTED, 0))

    def test_a_level_somebody_set_meanwhile_is_kept(self):
        c = self.d.change("New", ("Add", "NEW", "Oak Street", {"similar_item": "OLD", "from_date": ahead(20)}))
        self.approve(c)
        self.d.level("NEW", "Oak Street", 3, 6)
        self.run_pass(11)
        self.assertEqual((self.d.row("NEW", "Oak Street"), self.pairs(c)[0]["result"]), ((3, 6, 0, None), rng.ALREADY))

    def test_a_level_changed_before_the_stop_is_stopped_and_written_down(self):
        self.d.level("OLD", "Oak Street", 7, 28)
        c = self.d.change("Out", ("Take out", "OLD", "Oak Street", {"stop_on": ahead(5)}))
        self.approve(c)
        self.d.t["Item"]["OLD"]["reorder_levels"][0].update(warehouse_reorder_level=9, warehouse_reorder_qty=30)
        self.run_pass(5)
        (p,) = self.pairs(c)
        self.assertEqual((self.d.row("OLD", "Oak Street"), p["result"], p["was_level"], p["was_qty"]), ((0, 0, 0, ahead(5)), rng.STOPPED, 9, 30))

    def test_a_pass_cut_off_after_the_write_finds_it_done(self):
        c = self.d.change("New", ("Add", "NEW", "Oak Street", {"similar_item": "OLD"}))
        self.send(c)
        self.d.step(c, "Approve")

        def cut(what, *about):
            if what == "update" and about[0] == rng.NOTICE and "lines" in about[2]:
                return app.TenantError("PUT -> TimeoutError")
        self.d.fail = cut
        self.svc.pass_site(self.d, 900)
        self.assertEqual((self.d.row("NEW", "Oak Street"), self.pairs(c)[0]["result"]), ((7, 28, 0, None), ""))
        self.d.fail = None
        self.run_pass()
        self.assertEqual((self.pairs(c)[0]["result"], self.c(c)["carried_out"]), (rng.STARTED, 1))

    def test_a_season_of_many_items_goes_two_hundred_at_a_time(self):
        for i in range(450):
            self.d.item(f"N{i:03}")
            self.d.level(f"N{i:03}", "Oak Street", 1, 1)
        c = self.d.change("Clear out", *[("Take out", f"N{i:03}", "Main street") for i in range(450)])
        self.approve(c)                                      # the stand-in refuses more than 200 items a call
        self.assertEqual({p["result"] for p in self.pairs(c)}, {rng.STOPPED})
        self.assertEqual(len([x for x in self.d.calls if x[0] == app.WRITER]), 3)

    def test_a_style_of_many_sizes_is_stopped_after_all_of_them(self):
        z = self.d.style("A", [f"{i:03}" for i in range(210)])       # sizes with no level that sold: once the style's row stands, each reads it
        for i in z.values():
            self.d.sold(i, "Oak Street", 9)
        c = self.d.change("Out", ("Take out", "A", "Oak Street"))
        self.approve(c)
        self.assertEqual({p["result"] for p in self.pairs(c)}, {rng.STOPPED})
        self.assertEqual({self.d.row(i, "Oak Street") for i in z.values()}, {(0, 0, 0, TODAY.isoformat())})

    def test_the_notices_of_a_change_finished_over_a_year_ago_go(self):
        self.d.level("OLD", "Oak Street", 5, 10)
        c = self.d.change("Out", ("Take out", "OLD", "Main street"))
        self.approve(c)
        self.run_pass(400)
        self.assertEqual(len(self.d.all(rng.NOTICE)), 1)
        self.run_pass(402)
        self.assertEqual((self.d.all(rng.NOTICE), self.c(c)["how_far"]), ([], "Carried out."))

    def test_what_cannot_be_done_is_given_up_after_fourteen_days(self):
        self.d.level("OLD", "Oak Street", 5, 10)
        self.d.level("OLD", "Oak Street", 5, 10, kind="Transfer")
        self.approve(self.d.change("Out", ("Take out", "OLD", "Main street")))
        self.run_pass(14)
        writes = len([x for x in self.d.calls if x[0] == app.WRITER])
        self.run_pass(15)
        self.assertEqual(len([x for x in self.d.calls if x[0] == app.WRITER]), writes)

    def test_a_change_approved_late_is_tried_again_from_its_approval(self):
        self.d.level("OLD", "Oak Street", 5, 10)
        self.d.level("OLD", "Oak Street", 5, 10, kind="Transfer")
        c = self.d.change("Out", ("Take out", "OLD", "Main street"))
        self.send(c)
        self.d.step(c, "Approve")
        self.run_pass(20)
        self.assertEqual(self.pairs(c)[0]["result"], rng.NOT_STOPPED)
        self.d.t["Item"]["OLD"]["reorder_levels"].pop()
        self.run_pass(21)
        self.assertEqual(self.pairs(c)[0]["result"], rng.STOPPED)

    def test_a_size_that_failed_once_is_stopped_with_its_style(self):
        z = self.d.style("STY", ("8",))["Black", "8"]
        self.d.level("STY", "Oak Street", 4, 8)              # typed on the style: the size reads it
        c = self.d.change("Out", ("Take out", "STY", "Oak Street"))
        self.send(c)
        self.d.step(c, "Approve")
        write = self.d._set_reorder_levels
        self.d._set_reorder_levels = lambda rows: {"rows": [{"item_code": r["item_code"], "store": r["store"], "written": False, "why": "busy"} for r in rows if r["item_code"] == z] + write([r for r in rows if r["item_code"] != z])["rows"], "note": None}
        self.run_pass()
        self.d._set_reorder_levels = write
        self.run_pass(1)
        self.assertEqual(({p["result"] for p in self.pairs(c)}, self.c(c)["carried_out"]), ({rng.STOPPED}, 1))

    def test_a_store_with_more_than_a_thousand_lines_gets_two_notices_and_one_e_mail(self):
        for i in range(1100):
            self.d.item(f"N{i:04}")
            self.d.level(f"N{i:04}", "Oak Street", 1, 1)
        c = self.d.change("Clear out", *[("Take out", f"N{i:04}", "Oak Street") for i in range(1100)])
        self.approve(c)
        self.assertEqual([(x["part"], x["parts"], len(x["lines"]), x["leaves"]) for x in self.d.all(rng.NOTICE)], [(1, 2, 1000, 1100), (2, 2, 100, 0)])
        self.assertEqual([m for m in self.d.mail if m[0] != "readers"], [("oak.street@ace.example", "Approved", "Oak Street")])


class ClusterTest(Case):
    def test_a_store_moved_to_another_cluster(self):
        for i in ("BOTH", "ONLYMAIN", "ONLYSMALL"):
            self.d.item(i)
            self.d.sold(i, "Oak Street", 90)
        self.d.store("Quay")
        self.d.cluster("Small", "Quay")
        for i in ("BOTH", "ONLYSMALL"):
            self.d.level(i, "Quay", 2, 5)
        self.approve(self.d.change("Main", ("Add", "BOTH", "Main street"), ("Add", "ONLYMAIN", "Main street")))
        self.approve(self.d.change("Small", ("Add", "BOTH", "Small"), ("Add", "ONLYSMALL", "Small")))
        self.d.t[rng.CLUSTER]["Small"]["stores"] = []
        self.d.t[rng.CLUSTER]["Main street"]["stores"].append({"name": "x", "store": "Quay"})
        self.run_pass()
        self.run_pass()                                      # drafted once
        (c,) = [x for x in self.d.all(rng.CHANGE) if "joins" in x["change_title"]]
        self.assertEqual((c["change_title"], c["workflow_state"]), ("Quay joins Main street, leaves Small", rng.DRAFT))
        self.assertEqual({(x["item"], x["does"], x["cluster"], x["store"]) for x in self.d.all(rng.LINE, range_change=c["name"])},
                         {("ONLYMAIN", "Add", "Main street", "Quay"), ("ONLYSMALL", "Take out", "Small", "Quay")})
        self.assertEqual((self.d.row("ONLYMAIN", "Quay"), self.d.row("ONLYSMALL", "Quay")), (None, (2, 5, 0, None)))      # not until it is approved
        ranges = len(self.d.all(rng.RANGE))
        self.approve(c["name"])
        self.assertEqual((self.d.row("ONLYMAIN", "Quay"), self.d.row("ONLYSMALL", "Quay"), self.d.row("BOTH", "Quay")), ((7, 28, 0, None), (0, 0, 0, TODAY.isoformat()), (2, 5, 0, None)))
        self.assertEqual(len(self.d.all(rng.RANGE)), ranges)      # the clusters' own lines say what the store sells

    def test_a_store_that_joins_starts_a_new_item_like_the_cluster_did(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        self.approve(self.d.change("New", ("Add", "NEW", "Main street", {"similar_item": "OLD"})))
        self.d.store("Quay")
        self.d.t[rng.CLUSTER]["Main street"]["stores"].append({"name": "x", "store": "Quay"})
        self.run_pass()
        (c,) = [x for x in self.d.all(rng.CHANGE) if "joins" in x["change_title"]]
        self.approve(c["name"])
        self.assertEqual(self.d.row("NEW", "Quay"), (7, 28, 0, None))

    def test_a_store_that_joins_takes_the_days_still_to_come(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        self.approve(self.d.change("Later", ("Add", "NEW", "Main street", {"similar_item": "OLD", "from_date": ahead(60), "stop_on": ahead(90), "last_day": ahead(120)})))
        self.d.store("Quay")
        self.d.t[rng.CLUSTER]["Main street"]["stores"].append({"name": "x", "store": "Quay"})
        self.run_pass()
        (c,) = [x for x in self.d.all(rng.CHANGE) if "joins" in x["change_title"]]
        x = self.line(c["name"])
        self.assertEqual((x["from_date"], x["stop_on"], x["last_day"], x["similar_item"]), (ahead(60), ahead(90), ahead(120), "OLD"))
        self.approve(c["name"])
        self.assertIsNone(self.d.row("NEW", "Quay"))
        self.run_pass(51)
        self.run_pass(90)
        self.assertEqual(self.d.row("NEW", "Quay"), self.d.row("NEW", "Oak Street"))
        self.assertEqual(self.d.row("NEW", "Quay"), (0, 0, 0, ahead(90)))

    def test_a_line_deleted_after_the_change_was_sent_is_said_on_it(self):
        for i in ("OLD", "NEW", "NEWER"):
            self.d.item(i)
        self.d.sold("OLD", "Oak Street", 90)
        c = self.d.change("Season", *[("Add", i, "Main street", {"similar_item": "OLD"}) for i in ("NEW", "NEWER")])
        self.send(c)
        del self.d.t[rng.LINE][self.line(c, "NEWER")["name"]]
        self.d.step(c, "Approve")
        self.run_pass()
        self.assertTrue(self.c(c)["needs_look"].startswith("1 line deleted after it was sent: nothing happens for it"), self.c(c)["needs_look"])
        self.assertEqual((self.d.row("NEW", "Oak Street"), self.d.row("NEWER", "Oak Street")), ((7, 28, 0, None), None))

    def test_a_store_that_joins_while_a_change_waits_gets_one_of_its_own(self):
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        c = self.d.change("Season", ("Add", "NEW", "Main street", {"similar_item": "OLD"}))
        self.send(c)
        self.d.store("Quay")
        self.d.t[rng.CLUSTER]["Main street"]["stores"].append({"name": "x", "store": "Quay"})
        self.run_pass()                                      # nothing in the range yet, so nothing to draft
        self.assertEqual(len(self.d.all(rng.CHANGE)), 1)
        self.d.step(c, "Approve")
        self.run_pass()
        (late,) = [x for x in self.d.all(rng.CHANGE) if "joins" in x["change_title"]]
        self.approve(late["name"])
        self.assertEqual(self.d.row("NEW", "Quay"), (7, 28, 0, None))

    def test_a_new_cluster_drafts_nothing(self):
        self.d.t[rng.CLUSTER]["Main street"]["known_stores"] = None
        self.run_pass()
        self.assertEqual((self.d.all(rng.CHANGE), json.loads(self.d.t[rng.CLUSTER]["Main street"]["known_stores"])), ([], ["Mill Road", "Oak Street", "Pier 9"]))


class OrderTest(Case):
    def setUp(self):
        super().setUp()
        self.d.item("OLD")
        self.d.item("NEW")
        self.d.sold("OLD", "Oak Street", 90)
        self.c1 = self.d.change("New", ("Add", "NEW", "Oak Street", {"similar_item": "OLD"}))

    def test_the_change_says_how_each_kind_of_site_orders(self):
        for auto, agent, words in ((0, 1, rng.DRAFTS), (1, 1, rng.SUBMITS), (0, 0, rng.BY_HAND)):
            self.d.t["Stock Settings"]["Stock Settings"]["auto_indent"] = auto
            self.d.t["Retail AI Agents"]["Retail AI Agents"]["agents"][0]["enabled"] = agent
            c = self.d.change("How", ("Add", "NEW", "Oak Street", {"similar_item": "OLD"}))
            self.send(c)
            self.assertEqual(self.c(c)["how_ordered"], words + " Approved after a day it names, what was due that day is done at once.")

    def test_one_press_drafts_the_stores_order(self):
        self.approve(self.c1)
        (notice,) = self.d.all(rng.NOTICE)
        said, level = self.svc.order(self.d, notice["name"], "")
        self.assertEqual((said[:40], level), ("Drafted for Oak Street: MAT-1 (1 item). ", "success"))
        said, level = self.svc.order(self.d, notice["name"], "")
        self.assertIn("1 item waits for the draft MAT-1", said)
        self.assertEqual(self.d.t[rng.NOTICE][notice["name"]]["lines"][0]["why"], "Started, not yet asked for: the draft MAT-1 is still open.")

    def test_pressed_before_the_levels_start_it_says_when_and_what_has_none(self):
        self.d.item("BARE")
        c = self.d.change("Soon", ("Add", "NEW", "Oak Street", {"similar_item": "OLD", "from_date": ahead(30)}), ("Add", "BARE", "Oak Street"))
        self.approve(c)
        said, _ = self.svc.order(self.d, self.d.all(rng.NOTICE)[0]["name"], "")
        self.assertIn("This notice's new levels start on 5 Mar 2027: press again then. 1 item on it has no level: order it by hand.", said)

    def test_a_transfer_is_drafted_too_and_what_is_left_out_says_why(self):
        self.d.level("OLD", "Oak Street", 7, 28, kind="Transfer")
        self.approve(self.c1)
        notice = self.d.all(rng.NOTICE)[0]["name"]
        self.assertIn("MAT-", self.svc.order(self.d, notice, "")[0])
        self.assertEqual({x[1] for x in self.d.drafts}, {"Transfer"})      # the new item is supplied as its similar one is here
        plain = self.d._replenishment_draft
        self.d._replenishment_draft = lambda store, request_type: {"skipped": False, "drafts": [{"store": store, "lines": [], "not_drafted": [{"item_code": "NEW", "why_not": "the draft MAT-9 was already made today"}]}]} if request_type == "Transfer" else plain(store, request_type)
        said, level = self.svc.order(self.d, notice, "")
        self.assertEqual(level, "warning")
        self.assertIn("Not drafted: 1 item, the draft MAT-9 was already made today.", said)

    def test_a_notice_nobody_approved_drafts_nothing(self):
        self.send(self.c1)
        (notice,) = self.d.all(rng.NOTICE)
        self.assertIn("not approved", self.svc.order(self.d, notice["name"], "")[0])
        self.assertEqual(self.d.drafts, [])

    def test_a_site_that_submits_its_own_requests(self):
        self.approve(self.c1)
        self.d.t["Stock Settings"]["Stock Settings"]["auto_indent"] = 1
        self.assertIn("submits its own requests", self.svc.order(self.d, self.d.all(rng.NOTICE)[0]["name"], "")[0])


class PressTest(Case):
    def press(self, path, body, secret="one", at=None):
        raw, ts = json.dumps(body).encode(), str(int(at or time.time()))
        sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        code, out, _ = self.svc.handle("POST", path, {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}, raw)
        return code, json.loads(out)

    def body(self, doctype, name):
        return {"point": "desk_action/1", "context": {"v": 1, "user": "dana@ace.example", "records": [{"doctype": doctype, "name": name}]}}

    def test_a_press_is_checked_against_its_own_secret(self):
        c = self.d.change("Empty")
        self.assertEqual(self.press("/rng/send", self.body(rng.CHANGE, c))[1]["message"]["level"], "warning")
        for secret, at in (("two", None), ("one", time.time() - 600)):
            self.assertEqual(self.press("/rng/send", self.body(rng.CHANGE, c), secret, at)[0], 401)
        self.assertEqual(self.press("/rng/send", self.body(rng.CLUSTER, "Main street"))[0], 400)

    def test_the_planner_is_named_on_the_change(self):
        self.d.item("OLD")
        self.d.sold("OLD", "Oak Street", 90)
        c = self.d.change("Mine", ("Add", "OLD", "Oak Street"))
        code, out = self.press("/rng/send", self.body(rng.CHANGE, c))
        self.assertEqual((code, out["message"]["body"], self.c(c)["asked_by"]), (200, "Worked out and sent for approval.", "dana@ace.example"))

    def test_a_refusal_and_a_silent_site_are_said_in_words(self):
        c = self.d.change("Down")
        for e, words in ((app.TenantError("x", 403), "Connect again"), (app.TenantError("x"), "did not answer in time")):
            self.d.fail = lambda *a, e=e: e
            self.assertIn(words, self.press("/rng/send", self.body(rng.CHANGE, c))[1]["message"]["body"])

    def test_health(self):
        self.assertEqual(self.svc.handle("GET", "/health", {}, b"")[0], 200)
        self.assertEqual(self.svc.handle("GET", "/", {}, b"")[0], 404)


if __name__ == "__main__":
    unittest.main()
