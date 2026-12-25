"""S75 0.5.0: what sold since a move or a markdown. A finished transfer counts the receiving store's sales from the moment the
first of it arrived, a finished markdown the store's own from the moment it was done; a return comes off, an order counts when
it leaves the store (the ledger holds it once; proved on the bench), and the first day is no verdict.

    python3 -m unittest discover -s samples/s75_aged_stock/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_service import NOW, Shop, ags, app  # noqa: E402

TODAY = datetime.date(2025, 12, 16)


class SinceTest(unittest.TestCase):
    def setUp(self):
        self.shop = Shop()
        self.svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=self.shop, now=lambda: NOW)

    def done(self, name, item, treatment=ags.TRANSFER, qty=8, on="2025-12-09 10:00:00", came=((8, "2025-12-09 10:00:00"),), **more):
        """A finished action; a transfer with its draft submitted, and what arrived at Store B in the ledger."""
        move = treatment == ags.TRANSFER
        self.shop.all(ags.ACTION)[name] = dict({
            "name": name, "store": "Store A", "item": item, "treatment": treatment, "qty": qty, "to_store": "Store B" if move else None, "act_by": "2025-12-20",
            "draft": f"STE-{name}" if move else None, "workflow_state": ags.A_DONE, "finished_as": ags.DONE, "review": "AGS-0", "modified": on}, **more)
        if move:
            self.shop.all("Stock Entry")[f"STE-{name}"] = {"name": f"STE-{name}", "docstatus": 1}
            for units, at in came:
                self.arrive(f"STE-{name}", item, units, at)

    def arrive(self, voucher, item, units, at, store="Store B", **more):
        self.shop.sell(item, store, -units, on=at, kind="Stock Entry", voucher_no=voucher, **more)

    def night(self):
        return self.svc.review_site(self.shop, now=True)["counted"]

    def says(self, name):
        a = self.shop.all(ags.ACTION)[name]
        return a.get("sold_since"), a.get("since_then")

    def test_a_move_of_eight_that_sold_five_and_one_that_sold_none(self):
        self.done("A1", "SAW")
        self.done("A2", "BOX")
        self.shop.sell("SAW", "Store B", 9, on="2025-12-08")                        # before it arrived
        self.shop.sell("SAW", "Store B", 2, on="2025-12-09 09:59:59")               # the same day, an hour too early
        self.shop.sell("SAW", "Store B", 3, on="2025-12-09 15:00:00")
        self.shop.sell("SAW", "Store B", 2, on="2025-12-14", kind="Delivery Note")
        self.shop.sell("SAW", "Store A", 7, on="2025-12-14")                        # the store that sent it
        self.shop.sell("SAW", "Store B", 4, on="2025-12-14", is_cancelled=1)
        self.assertEqual(self.night(), 2)
        self.assertEqual(self.says("A1"), (5, "5 sold since 9 Dec 2025; 8 arrived"))
        self.assertEqual(self.says("A2"), (0, "None sold since 9 Dec 2025; 8 arrived"))
        self.assertEqual(self.shop.all(ags.ACTION)["A1"]["counted_from"], "2025-12-09 10:00:00")
        self.assertEqual(self.night(), 0)                                          # nothing sold since last night: nothing written

    def test_a_markdown_that_sold_out_counts_from_when_it_was_done_and_keeps_that_day(self):
        self.done("A1", "TAPE", ags.MARK_DOWN, qty=12)
        self.shop.sell("TAPE", "Store A", 3, on="2025-12-01")
        self.shop.sell("TAPE", "Store A", 7, on="2025-12-10")
        self.shop.sell("TAPE", "Store B", 9, on="2025-12-10")
        self.night()
        self.assertEqual(self.says("A1"), (7, "7 sold since 9 Dec 2025; 12 marked down"))
        self.shop.sell("TAPE", "Store A", 5, on="2025-12-15")                        # and the service's own save is no new start
        self.night()
        self.assertEqual(self.says("A1"), (12, "12 sold since 9 Dec 2025; 12 marked down"))
        self.assertEqual(self.shop.all(ags.ACTION)["A1"]["counted_from"], "2025-12-09 10:00:00")

    def test_a_markdown_finished_late_counts_from_when_it_was_done_not_from_the_pass_that_took_late_off(self):
        self.done("A1", "TAPE", ags.MARK_DOWN, late=1, act_by="2025-12-05")
        self.svc.pass_site(self.shop)
        a = self.shop.all(ags.ACTION)["A1"]
        self.assertEqual((a["late"], a["counted_from"]), (0, "2025-12-09 10:00:00"))

    def test_a_sale_brought_back_comes_off_and_never_under_none(self):
        self.done("A1", "SAW")
        self.done("A2", "BOX")
        for item, sold in (("SAW", 5), ("BOX", 0)):
            if sold:
                self.shop.sell(item, "Store B", sold, on="2025-12-10")
            self.shop.sell(item, "Store B", -1, on="2025-12-11")
        self.night()
        self.assertEqual((self.says("A1")[0], self.says("A2")), (4, (0, "None sold since 9 Dec 2025; 8 arrived")))

    def test_a_move_received_in_two_parts_counts_from_the_first(self):
        self.done("A1", "SAW", came=())
        self.arrive("STE-A1", "SAW", 8, "2025-12-08 09:00:00", store="In transit")
        self.assertEqual(self.night(), 1)
        self.assertEqual((self.says("A1"), self.shop.all(ags.ACTION)["A1"]["counted_from"]), ((0, "Nothing has arrived there yet"), None))
        for n, units, at in ((1, 5, "2025-12-10 09:00:00"), (2, 3, "2025-12-13 09:00:00")):
            self.shop.all("Stock Entry")[f"IN-{n}"] = {"name": f"IN-{n}", "docstatus": 1, "outgoing_stock_entry": "STE-A1"}
            self.arrive(f"IN-{n}", "SAW", units, at)
            self.shop.sell("SAW", "Store B", 2, on=f"{at[:10]} 16:00:00")
            self.night()
            self.assertEqual(self.says("A1"), (2 * n, f"{2 * n} sold since 10 Dec 2025; {(5, 8)[n - 1]} arrived"))

    def test_fewer_sent_than_approved_says_how_many_arrived(self):
        self.done("A1", "SAW", came=((6, "2025-12-09 10:00:00"),))
        self.night()
        self.assertEqual(self.says("A1")[1], "None sold since 9 Dec 2025; 6 arrived")

    def test_finished_today_is_no_verdict_until_a_whole_day_has_passed(self):
        self.done("A1", "SAW", on="2025-12-16 01:00:00", came=((8, "2025-12-16 01:00:00"),))
        self.done("A2", "TAPE", ags.MARK_DOWN, on="2025-12-15 09:00:00")
        self.done("A3", "BOX", on="2025-12-14 09:00:00", came=((8, "2025-12-14 09:00:00"),))
        self.assertEqual(self.svc.pass_site(self.shop)["counted"], 3)                # within a quarter of an hour, not the next night
        self.assertEqual([self.says(n) for n in ("A1", "A2", "A3")], [
            (0, "Too early to say; 8 arrived on 16 Dec 2025"), (0, "Too early to say; 8 marked down on 15 Dec 2025"), (0, "None sold since 14 Dec 2025; 8 arrived")])
        self.assertEqual(ags.since_then(ags.TRANSFER, 8, 2, "2025-12-16 01:00:00", TODAY), "2 sold since 16 Dec 2025; 8 arrived")

    def test_the_pass_leaves_a_counted_one_to_the_night(self):
        self.done("A1", "SAW")
        self.svc.pass_site(self.shop)
        self.shop.sell("SAW", "Store B", 1, on="2025-12-15")
        self.assertEqual(self.svc.pass_site(self.shop)["counted"], 0)
        self.assertEqual((self.night(), self.says("A1")[0]), (1, 1))

    def test_only_a_finished_transfer_or_markdown_says_it(self):
        self.done("A1", "SAW", workflow_state=ags.A_OPEN, finished_as="")
        self.done("A2", "BOX", workflow_state=ags.A_CANCELLED, finished_as=ags.CANCELLED)
        for n, what in (("A3", ags.WRITE_OFF), ("A4", ags.RETURN)):
            self.done(n, "PEN", what)
        self.done("A5", "NUT", workflow_state="Filed")                              # moved on to a step of the retailer's own
        self.night()
        self.assertEqual([self.says(f"A{n}")[1] for n in (1, 2, 3, 4)], [None] * 4)
        self.assertEqual(self.says("A5")[1], "None sold since 9 Dec 2025; 8 arrived")

    def test_two_moves_to_one_store_each_count_from_their_own_day(self):
        self.done("A1", "SAW")
        self.done("A2", "SAW", qty=4, on="2025-12-12 10:00:00", came=((4, "2025-12-12 10:00:00"),))
        self.shop.sell("SAW", "Store B", 2, on="2025-12-10")
        self.shop.sell("SAW", "Store B", 3, on="2025-12-13")
        self.night()
        self.assertEqual((self.says("A1")[1], self.says("A2")[1]), ("5 sold since 9 Dec 2025; 8 arrived", "3 sold since 12 Dec 2025; 4 arrived"))

    def test_a_transfer_done_by_hand_counts_from_when_it_was_done(self):
        self.done("A1", "SAW", draft=None, came=())
        self.shop.sell("SAW", "Store B", 2, on="2025-12-10")
        self.night()
        self.assertEqual(self.says("A1"), (2, "2 sold since 9 Dec 2025; marked done by hand"))           # no document says that anything arrived

    def test_a_transfer_canceled_and_amended_is_followed(self):
        self.done("A1", "SAW", came=())
        self.arrive("STE-A1", "SAW", 8, "2025-12-09 10:00:00", is_cancelled=1)
        self.shop.all("Stock Entry")["STE-A1"]["docstatus"] = 2
        self.shop.all("Stock Entry")["STE-A1-1"] = {"name": "STE-A1-1", "docstatus": 1, "amended_from": "STE-A1"}
        self.arrive("STE-A1-1", "SAW", 7, "2025-12-10 10:00:00")
        self.shop.all("Stock Entry")["IN-1"] = {"name": "IN-1", "docstatus": 1, "outgoing_stock_entry": "STE-A1-1"}
        self.arrive("IN-1", "SAW", 1, "2025-12-11 10:00:00")
        self.night()
        self.assertEqual(self.says("A1")[1], "None sold since 10 Dec 2025; 8 arrived")

    def test_a_long_night_of_stores_still_leaves_time_to_count(self):
        self.done("A1", "SAW")
        self.shop.sell("SAW", "Store B", 5, on="2025-12-10")
        clock, real = [0.0], self.shop.report
        self.shop.report = lambda *a: (clock.__setitem__(0, 700.0), real(*a))[1]        # past the hour for reading stores, not past the run's own end
        with unittest.mock.patch.object(app.time, "monotonic", lambda: clock[0]):
            self.svc.review_site(self.shop, seconds=900, now=True)
        self.assertEqual(self.says("A1")[0], 5)

    def test_a_store_not_reached_in_time_is_left_for_the_next_night(self):
        self.done("A1", "SAW", counted_from="2025-12-09 10:00:00", sold_since=5, since_then="5 sold since 9 Dec 2025; 8 arrived")
        self.assertEqual((self.svc.sold_since(self.shop, TODAY, app.time.monotonic() - 1), self.says("A1")[0]), (0, 5))

    def test_it_counts_ninety_days_then_the_figure_stands(self):
        self.done("A1", "SAW", on="2025-09-16 10:00:00", came=((8, "2025-09-16 10:00:00"),), modified="2025-12-15 02:00:00")
        self.done("A2", "BOX", on="2025-06-01 10:00:00", came=((8, "2025-06-01 10:00:00"),), counted_from="2025-06-01 10:00:00", modified="2025-12-15 02:00:00", since_then="as it was")
        self.shop.sell("SAW", "Store B", 6, on="2025-12-15 09:00:00")
        self.shop.sell("SAW", "Store B", 1, on="2025-12-15 11:00:00")                # the ninety-first day
        self.night()
        self.assertEqual(self.says("A1"), (6, "6 sold in 90 days from 16 Sep 2025; 8 arrived"))
        self.assertEqual(self.says("A2")[1], "as it was")

    def test_two_companies_stores_never_share_a_figure(self):
        self.shop.stores["Toronto"] = {"company": "Co CA", "pp_ags_reviewer": "mgr@ca"}
        self.done("A1", "SAW")
        self.done("A2", "SAW", ags.MARK_DOWN, qty=4, store="Toronto")
        self.shop.sell("SAW", "Store B", 5, on="2025-12-10")
        self.shop.sell("SAW", "Toronto", 3, on="2025-12-10")
        self.night()
        self.assertEqual((self.says("A1")[0], self.says("A2")[0]), (5, 3))
        self.assertEqual([self.shop.all(ags.ACTION)[n]["company"] for n in ("A1", "A2")], ["Co", "Co CA"])       # so a planner kept to one company reads that one's

    def test_a_new_action_carries_its_company_from_the_start(self):
        self.shop.bins[("SAW", "Store A")] = 5
        self.shop.all(ags.REVIEW)["AGS-1"] = {"name": "AGS-1", "store": "Store A", "workflow_state": ags.R_APPROVED, "finished_as": ags.APPROVED, "actions_made": 0, "modified": "2025-12-01",
                                              "currency": "USD", "lines": [{"name": "l1", "item": "SAW", "treatment": ags.TRANSFER, "qty": 2, "to_store": "Store B", "act_by": "2025-12-30"}]}
        self.svc.pass_site(self.shop)
        self.assertEqual([a["company"] for a in self.shop.all(ags.ACTION).values()], ["Co"])

    def test_a_site_not_updated_is_left_as_it_is_and_the_pass_goes_on(self):
        self.shop.new = 4
        self.done("A1", "SAW")
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["counted"], self.says("A1")), (0, (None, None)))

    def test_a_failed_read_costs_these_figures_alone(self):
        self.done("A1", "SAW")
        self.shop.silent.add("Stock Ledger Entry")
        self.assertEqual(self.svc.pass_site(self.shop)["counted"], 0)
        self.shop.silent.clear()
        self.assertEqual(self.svc.pass_site(self.shop)["counted"], 1)

    def test_a_list_shows_the_figure_first(self):
        said = [ags.since_then(ags.TRANSFER, 8, n, on, TODAY) for n, on in ((5, "2025-12-09 10:00:00"), (0, "2025-12-09 10:00:00"), (0, "2025-12-16 01:00:00"), (0, ""))]
        self.assertEqual([s[:9] for s in said], ["5 sold si", "None sold", "Too early", "Nothing h"])


if __name__ == "__main__":
    unittest.main()
