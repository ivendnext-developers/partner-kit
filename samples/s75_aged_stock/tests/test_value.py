"""S75 0.3.0: what each line is worth at the store's own shelf price, what the store itself sold and how long its stock lasts,
the totals by company, and what is left of a part move listed again.

    python3 -m unittest discover -s samples/s75_aged_stock/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_service as base  # noqa: E402
import test_suggestions as chain  # noqa: E402
from test_service import ags, app  # noqa: E402

TODAY = "2025-12-16"


def price(item, rate, plist="Retail", **more):
    return dict({"item_code": item, "price_list": plist, "price_list_rate": rate, "uom": "Nos", "currency": "USD", "valid_from": "2025-01-01"}, **more)


class PriceTest(unittest.TestCase):
    def of(self, rows, qty=1):
        return ags.price_of(rows, qty, "Nos", TODAY)

    def test_the_newest_row_in_force_in_the_stock_unit(self):
        rows = [price("X", 10, valid_upto="2025-11-30"), price("X", 7.5, valid_from="2025-12-01"), price("X", 99, valid_from="2026-01-01"), price("X", 80, uom="Box", valid_from="2025-12-10")]
        self.assertEqual(self.of(rows), 7.5)
        self.assertEqual(self.of([price("X", 4, uom=None, valid_from=None)]), 4)
        self.assertEqual(self.of([price("X", 0)]), 0)                                   # a price of 0 is a price
        self.assertIsNone(self.of([price("X", 80, uom="Box")]))
        self.assertIsNone(self.of(rows[:1]))                                            # ended on 30 November

    def test_a_price_by_the_pack_counts_for_whole_packs_only(self):
        rows = [price("X", 5, packing_unit=6, valid_from="2025-06-01"), price("X", 6)]
        self.assertEqual([self.of(rows, q) for q in (18, 20, 6)], [5, 6, 5])
        self.assertIsNone(self.of(rows[:1], 20))

    def test_the_stores_list_is_the_one_on_its_warehouse_unless_every_till_sells_from_another(self):
        self.assertEqual(ags.list_of("Retail", [("T1", "Retail"), ("T2", "Rand")]), "Retail")
        self.assertEqual(ags.list_of("Retail", [("T1", "Rand"), ("T2", "Retail")]), "Retail")
        self.assertEqual(ags.list_of("Retail", [("T2", "Rand")]), "Rand")
        self.assertEqual([ags.list_of("Retail", []), ags.list_of("", [("T2", "B"), ("T1", "A")]), ags.list_of("", [])], ["Retail", "A", ""])

    def test_the_weeks_a_stock_lasts(self):
        self.assertEqual([ags.weeks_of(5, 6, 90), ags.weeks_of(18, 0, 90), ags.weeks_of(18, -2, 90), ags.weeks_of(50000, 1, 90)], [10.7, 999, 999, 999])

    def test_a_line_is_worth_its_quantity_or_all_of_its_aged_stock_while_nobody_decided(self):
        line = {"item": "X", "aged_qty": 18, "suggested_store": "Best", "could_send": 6}
        for more, want in (({}, 180), ({"treatment": ags.TRANSFER}, 60), ({"treatment": ags.TRANSFER, "qty": 9}, 90), ({"treatment": ags.MARK_DOWN}, 180)):
            ln = dict(line, **more)
            ags.value_line(ln, "Retail", [price("X", 10)], "Nos", TODAY)
            self.assertEqual((ln["price"], ln["value"], ln["no_value"], ags.stale(ln)), (10, want, "", False))
        ln = dict(line)
        ags.value_line(ln, "Retail", [], "Nos", TODAY)
        self.assertEqual((ln["value"], ln["no_value"], ags.stale(ln)), (0, "No price on Retail for a quantity of 18", False))
        ags.value_line(ln, "", [], "Nos", TODAY)
        self.assertEqual(ln["no_value"], "This store has no price list")


class ValueTest(chain.Chain):
    """The chain of three stores with an old drill (30, 60 and 20), at 10.00 a drill."""

    def setUp(self):
        super().setUp()
        for st in self.shop.stores.values():
            st["custom_selling_price_list"] = "Retail"
        for t in self.shop.tills:
            t.update(name=f"Till {t['warehouse']}", selling_price_list="Retail")
        self.shop.prices = [price("DRILL", 10), *(price("DRILL", n, valid_from="2025-12-01", **k) for n, k in ((1, {"customer": "Hotel"}), (2, {"supplier": "Maker"}), (3, {"batch_no": "L1"})))]

    def totals(self):
        return {v["company"]: {k: v[k] for k in ("transfers", "markdowns", "not_decided", "total") if v[k]} for v in self.shop.all(ags.VALUE).values()}

    def propose(self, store, **line):
        self.line(store).update(line)
        self.shop.person(ags.REVIEW, self.of(store)["name"], ags.R_PROPOSED)

    def test_each_line_says_its_worth_and_the_review_adds_them_up(self):
        self.reviewed()
        self.assertEqual([(self.line(s)["price"], self.line(s)["value"]) for s in ("Store A", "Store B", "Store C")], [(10, 300), (10, 600), (10, 200)])
        r = self.of("Store B")
        self.assertEqual((r["company"], r["currency"], r["value"]), ("Co", "USD", 600))
        self.assertEqual(self.totals(), {"Co": {"not_decided": 1100, "total": 1100}})
        writes = self.shop.n
        self.reviewed()
        self.assertEqual(self.shop.n, writes)                                           # nothing changed: nothing written

    def test_what_the_store_sold_itself_the_weeks_and_the_last_sale_there(self):
        self.shop.sell("DRILL", "Store C", 9, on="2025-12-02")
        self.shop.sell("DRILL", "Best", -1, on="2025-12-15")                            # brought back later: no sale
        self.reviewed()
        c, a = self.line("Store C"), self.line("Store A")
        self.assertEqual((c["sold_here"], c["weeks_left"], a["sold_here"], a["weeks_left"]), (9, 28.6, 0, 999))      # 20 / (9 / (90 / 7))
        self.assertEqual((a["suggested_store"], a["last_sold_there"], c["last_sold_there"]), ("Best", "2025-12-01", None))

    def test_two_companies_in_two_currencies_are_never_added_together(self):
        self.shop.stores["Store C"].update(company="Co CA", custom_selling_price_list="Canada")
        self.shop.tills[2]["selling_price_list"] = "Canada"
        self.shop.money["Co CA"] = "CAD"
        self.shop.prices.append(price("DRILL", 12.5, plist="Canada", currency="CAD"))
        self.reviewed()
        self.assertEqual({v["currency"]: v["total"] for v in self.shop.all(ags.VALUE).values()}, {"USD": 900, "CAD": 250})
        self.assertEqual(self.of("Store C")["currency"], "CAD")

    def test_the_service_asks_for_the_pack_and_the_dates_of_a_price(self):
        self.shop.prices = [price("DRILL", 10), price("DRILL", 8, packing_unit=20, valid_from="2025-03-01"), price("DRILL", 1, valid_from="2025-04-01", valid_upto="2025-05-01"),
                            price("DRILL", 2, valid_from="2026-04-01"), price("DRILL", 70, valid_from="2025-05-01", uom="Box")]
        self.reviewed()
        self.assertEqual([(self.line(s)["aged_qty"], self.line(s)["price"], self.line(s)["value"]) for s in ("Store A", "Store B")], [(30, 10, 300), (60, 8, 480)])

    def test_a_decided_review_leaves_the_totals_and_its_own_value_stays(self):
        self.reviewed()
        self.propose("Store A", treatment=ags.MARK_DOWN)
        self.approve("Store A")
        self.svc.pass_site(self.shop)
        self.assertEqual((self.totals()["Co"], self.of("Store A")["value"]), ({"not_decided": 800, "total": 800}, 300))

    def test_a_review_proposed_before_the_update_gets_its_figures_at_the_next_pass(self):
        self.shop.new = 2
        self.shop.sell("DRILL", "Store B", 9)
        self.reviewed()
        self.propose("Store B", treatment=ags.TRANSFER)
        self.svc.pass_site(self.shop)
        self.shop.new = 3
        self.assertNotIn("value", self.of("Store B"))
        self.svc.pass_site(self.shop)
        ln, r = self.line("Store B"), self.of("Store B")
        self.assertEqual((ln["qty"], ln["value"], ln["weeks_left"], ln["last_sold_there"]), (15, 150, 85.7, "2025-12-01"))      # 60 / (9 / (90 / 7))
        self.assertEqual((r["company"], r["currency"], r["value"], self.totals()["Co"]["transfers"]), ("Co", "USD", 150, 150))

    def test_a_line_with_no_price_says_so_and_another_quantity_may_have_one(self):
        self.shop.prices = [price("DRILL", 4, packing_unit=20)]
        self.reviewed()
        self.assertEqual((self.line("Store A")["value"], self.line("Store A")["no_value"], self.of("Store A")["currency"]), (0, "No price on Retail for a quantity of 30", "USD"))
        self.propose("Store A", treatment=ags.MARK_DOWN, qty=30)
        writes = self.shop.n
        self.svc.pass_site(self.shop)
        self.svc.pass_site(self.shop)
        self.assertEqual(self.shop.n, writes + 1)                                       # the to-do closed; the review not read or written again
        self.line("Store A")["qty"] = 20
        self.svc.pass_site(self.shop)
        self.assertEqual((self.line("Store A")["value"], self.line("Store A")["no_value"], self.totals()["Co"]["markdowns"]), (80, "", 80))

    def test_a_line_with_no_price_is_not_read_again(self):
        self.shop.prices = []
        self.reviewed()
        self.propose("Store A", treatment=ags.MARK_DOWN, qty=30)
        self.svc.pass_site(self.shop)
        self.shop.reads.clear()
        self.svc.pass_site(self.shop)
        self.assertNotIn("Item Price", {dt for dt, _f, _w in self.shop.reads})

    def test_a_review_somebody_saved_a_moment_ago_is_left_alone(self):
        """Or whoever goes on typing on it is refused the next save."""
        self.reviewed()
        self.propose("Store B", treatment=ags.MARK_DOWN, qty=60)
        self.svc.pass_site(self.shop)
        self.line("Store B")["qty"] = 4
        at = self.svc.local(self.shop)
        self.of("Store B")["modified"] = f"{at - datetime.timedelta(minutes=5):%Y-%m-%d %H:%M:%S}.000001"
        self.svc.pass_site(self.shop)
        self.assertEqual(self.line("Store B")["value"], 600)
        self.of("Store B")["modified"] = f"{at - datetime.timedelta(minutes=11):%Y-%m-%d %H:%M:%S}.000001"
        self.svc.pass_site(self.shop)
        self.assertEqual(self.line("Store B")["value"], 40)

    def test_what_is_approved_is_done_before_a_proposed_review_is_valued(self):
        self.reviewed()
        self.propose("Store A", treatment=ags.TRANSFER)
        self.propose("Store B", treatment=ags.MARK_DOWN)
        self.approve("Store B")
        done, act, fill = [], self.svc.act_on, self.svc.fill
        self.svc.act_on = lambda *a: (done.append("approved"), act(*a))[1]
        self.svc.fill = lambda *a: (done.append("proposed"), fill(*a))[1]
        self.svc.pass_site(self.shop)
        self.assertEqual(done, ["approved", "proposed"])

    def test_a_changed_quantity_is_valued_again_and_an_unchanged_review_is_left_alone(self):
        self.reviewed()
        self.propose("Store B", treatment=ags.TRANSFER)
        self.svc.pass_site(self.shop)
        self.assertEqual((self.line("Store B")["qty"], self.line("Store B")["value"], self.of("Store B")["value"]), (15, 150, 150))
        stamp = self.of("Store B")["modified"]
        self.svc.pass_site(self.shop)
        self.assertEqual(self.of("Store B")["modified"], stamp)
        self.line("Store B")["qty"] = 4                                                 # head office's own figure
        self.svc.pass_site(self.shop)
        self.assertEqual((self.line("Store B")["value"], self.totals()["Co"]["transfers"]), (40, 40))

    def test_a_treatment_changed_alone_moves_in_the_totals(self):
        self.reviewed()
        self.propose("Store A", treatment=ags.TRANSFER)
        self.svc.pass_site(self.shop)
        self.line("Store A")["treatment"] = ags.MARK_DOWN
        self.svc.pass_site(self.shop)
        self.assertEqual(self.totals()["Co"], {"markdowns": 300, "not_decided": 800, "total": 1100})

    def test_proposed_and_approved_between_two_passes_it_is_written_in_and_valued(self):
        self.reviewed()
        self.propose("Store B", treatment=ags.TRANSFER)
        self.approve("Store B")
        self.svc.pass_site(self.shop)
        self.assertEqual((self.line("Store B")["qty"], self.line("Store B")["to_store"], self.line("Store B")["value"], self.of("Store B")["value"]), (15, "Best", 150, 150))
        self.assertEqual(self.actions()["Store B"]["qty"], 15)

    def test_a_site_that_refuses_the_prices_still_gets_its_reviews(self):
        rows = self.shop.rows
        self.shop.rows = lambda dt, *a, **k: (_ for _ in ()).throw(app.TenantError("GET Item Price -> HTTP 403", 403)) if dt == "Item Price" else rows(dt, *a, **k)
        self.assertEqual(self.reviewed()["made"], 3)
        self.assertEqual(self.says("Store A"), ("Best", 50, 30, 0))
        self.propose("Store A", treatment=ags.TRANSFER)
        self.assertEqual(self.svc.pass_site(self.shop)["failed"], 0)
        self.assertEqual(self.line("Store A")["qty"], 30)
        stamp = self.of("Store A")["modified"]
        self.svc.pass_site(self.shop)
        self.assertEqual(self.of("Store A")["modified"], stamp)                          # nothing changed: not written again

    def test_the_first_review_ever_is_made_alone(self):
        """The site makes the number series with it: made side by side, only one of them could."""
        shop, insert, busy = self.shop, self.shop.insert, []

        def one(doctype, body):
            if doctype != ags.REVIEW:
                return insert(doctype, body)
            if busy and not shop.all(ags.REVIEW):
                raise app.TenantError("POST Review -> HTTP 500", 500)
            busy.append(1)
            time.sleep(0.02)
            try:
                return insert(doctype, body)
            finally:
                busy.pop()
        shop.insert = one
        self.shop.ageing["Best"] = []                                                   # the first store read has nothing to list
        self.shop.stores["Best"]["pp_ags_reviewer"] = "mgr@best"
        self.assertEqual((self.reviewed()["made"], len(shop.all(ags.REVIEW))), (3, 3))


class ReinstalledTest(chain.Chain):
    """The app was removed and installed again: the open to-dos of the records that went are still on the site."""

    def test_a_to_do_of_a_record_that_is_gone_does_not_stop_the_pass(self):
        self.reviewed()
        old = self.shop.insert("ToDo", {"reference_type": ags.REVIEW, "reference_name": "gone", "allocated_to": "mgr@a", "description": ""})["name"]
        update = self.shop.update

        def refusing(doctype, name, body):
            if name == old:
                raise app.TenantError("PUT ToDo -> HTTP 417", 417, "LinkValidationError")
            return update(doctype, name, body)
        self.shop.update = refusing
        self.line("Store A")["treatment"] = ags.MARK_DOWN
        self.shop.person(ags.REVIEW, self.of("Store A")["name"], ags.R_SENT_BACK)
        self.assertEqual(self.svc.pass_site(self.shop)["failed"], 0)


class ListedTest(chain.ShareTest):
    """The new service on a site still on 0.2.0: the same answers, no price asked for and nothing new written."""

    def setUp(self):
        super().setUp()
        self.shop.new = 2

    def tearDown(self):
        got = {k for r in self.shop.all(ags.REVIEW).values() for ln in [r, *r["lines"]] for k in ln}
        self.assertFalse(got & (base.NEWEST[ags.REVIEW] | base.NEWEST[ags.LINE]))
        self.assertNotIn("Item Price", {dt for dt, _f, _w in self.shop.reads})


class RestTest(chain.Chain):
    """Store B's 60 old drills, 15 of them approved to Best."""

    def setUp(self):
        super().setUp()
        self.reviewed()
        self.line("Store B")["treatment"] = ags.TRANSFER
        self.approve("Store B")

    def rest(self):
        return [(r["name"], ln["aged_qty"], ln["stock"]) for r in self.shop.all(ags.REVIEW).values() if r["store"] == "Store B" and not r["actions_made"] and ags.deciding(r) for ln in r["lines"]]

    def test_what_an_open_move_leaves_is_listed_the_next_night(self):
        self.svc.pass_site(self.shop)
        self.reviewed()
        self.assertEqual([r[1:] for r in self.rest()], [(45, 60)])

    def test_approved_and_not_yet_made_it_is_the_same(self):
        self.reviewed()
        self.assertEqual([r[1:] for r in self.rest()], [(45, 60)])

    def test_once_the_move_is_done_the_report_counts_what_is_left_at_once(self):
        self.svc.pass_site(self.shop)
        next(iter(self.shop.all("Stock Entry").values()))["docstatus"] = 1
        self.shop.ageing["Store B"] = [chain.old("DRILL", 45, 300)]
        self.svc.pass_site(self.shop)
        self.assertEqual(self.actions()["Store B"]["workflow_state"], ags.A_DONE)
        self.reviewed()
        self.assertEqual([r[1:] for r in self.rest()], [(45, 45)])

    def test_a_done_markdown_keeps_the_item_off_for_its_days(self):
        self.line("Store C")["treatment"] = ags.MARK_DOWN
        self.approve("Store C")
        self.svc.pass_site(self.shop)
        a = self.actions()["Store C"]
        self.shop.all(ags.ACTION)[a["name"]].update(workflow_state=ags.A_DONE, finished_as=ags.DONE)
        self.reviewed()
        self.assertEqual(len([r for r in self.shop.all(ags.REVIEW).values() if r["store"] == "Store C"]), 1)
        self.shop.all(ags.ACTION)[a["name"]]["act_by"] = "2025-11-01"
        self.reviewed()
        self.assertEqual(len([r for r in self.shop.all(ags.REVIEW).values() if r["store"] == "Store C"]), 2)

    def second(self):
        self.svc.pass_site(self.shop)
        self.reviewed()
        r = self.shop.all(ags.REVIEW)[self.rest()[0][0]]
        r["lines"][0].update(treatment=ags.WRITE_OFF, qty=45)
        self.shop.person(ags.REVIEW, r["name"], ags.R_APPROVED)
        return r

    def test_a_second_draft_of_the_same_stock_takes_only_what_the_first_leaves(self):
        r = self.second()
        self.shop.bins[("DRILL", "Store B")] = 50                                       # ten sold since
        self.svc.pass_site(self.shop)
        a = next(a for a in self.shop.all(ags.ACTION).values() if a["review"] == r["name"])
        self.assertEqual((a["qty"], a["note"]), (35, f"45 approved, 35 in stock on {chain.DAY} besides what another draft takes."))

    def test_a_first_draft_submitted_a_moment_before_is_not_taken_off_twice(self):
        r = self.second()
        next(iter(self.shop.all("Stock Entry").values()))["docstatus"] = 1
        self.shop.bins[("DRILL", "Store B")] = 45
        self.svc.pass_site(self.shop)
        a = next(a for a in self.shop.all(ags.ACTION).values() if a["review"] == r["name"])
        self.assertEqual((a["qty"], a["note"]), (45, ""))

    def test_a_move_whose_draft_went_and_that_waits_for_the_retailers_own_check_takes_nothing_off(self):
        self.svc.pass_site(self.shop)
        a = self.actions()["Store B"]
        self.shop.all(ags.ACTION)[a["name"]].update(checked_move=ags.DONE)
        self.shop.ageing["Store B"] = [chain.old("DRILL", 45, 300)]
        self.reviewed()
        self.assertEqual([r[1:] for r in self.rest()], [(45, 45)])


if __name__ == "__main__":
    unittest.main()
