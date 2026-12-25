"""What each item is worth in its category, end to end against the stand-in retailer: sales value, margin, class, sell-through and stock at cost in the grid of *Range plan* and on the range lines; and a
first order at cost beside its list price. Every figure is worked out by hand."""

import unittest

from test_orders import Firsts
from test_page import PageCase

import rng  # noqa: E402, I001


class Worth(PageCase):
    """The chain sold 20 runners for 1,920 that cost 800, so 96 and 40 each: 16 of them in the cluster, the others at Kiosk 7. Two hats for 20 that cost 8. No cap."""

    def setUp(self):
        super().setUp()
        d = self.d
        for i in ("RUN", "HAT", "CAP"):
            d.item(i)
        for item, store, units, stock, cost in (("RUN", "Oak Street", 10, 4, 160), ("RUN", "Mill Road", 6, 2, 80), ("HAT", "Oak Street", 2, 8, 32), ("CAP", "Oak Street", 0, 5, 45)):
            d.sold(item, store, units, stock=stock)
            d.t["Bin"][f"{item}@{store}"]["stock_value"] = cost
        d.till("Oak 1", "Oak Street")
        d.rang("RUN", 1600, 16, "2027-01-10", cost=640)
        d.billed("RUN", 320, 4, "2027-01-20", store="Kiosk 7")
        d.left("RUN", 160, "2027-01-21", kind="Delivery Note", units=4)
        d.rang("HAT", 20, 2, "2027-01-10", cost=8)
        d.rang("RUN", 7000, 7, "2027-02-01", cost=9)               # the days after and before those compared
        d.rang("RUN", 7000, 7, "2026-08-02", cost=9)
        d.left("RUN", 55, "2027-01-10", kind="Stock Entry", units=1)      # written off
        self.open()
        self.read()

    def worth(self, **more):
        a = self.ask("worth", **self.about(**more))
        self.assertEqual(a["state"], "ok", a)
        return a


class GridTest(Worth):
    def test_the_figures_stand_in_each_cell_once_they_are_read(self):
        a = self.grid()
        self.assertEqual((a["worth"], a["money"], self.cell(a, "RUN")[1]), (0, "USD", [16, 2, self.cell(a, "RUN")[1][2], 6, 0, 0, 0, 0, 240, 72.7]))      # 16 of 22
        self.worth()
        a = self.grid()
        # 16 x 96 = 1,536; (96 - 40) / 96; runners make 1,536 of 1,556, so the hat stands after 98.7%
        self.assertEqual((a["worth"], self.cell(a, "RUN")[1][8:], self.cell(a, "HAT")[1][8:], self.cell(a, "CAP")[1][8:]), (1, [240, 72.7, 1536, 58.3, "A", "A"], [32, 20.0, 20, 60, "C", "C"], [45, 0.0, 0, None, "No sales", "No sales"]))

    def test_it_is_read_once_a_day_for_a_category_and_its_days_and_again_when_asked(self):
        self.worth()
        self.d.calls.clear()
        self.worth()
        self.assertEqual([x for x in self.d.calls if x[1] in ("POS Invoice", "Stock Ledger Entry")], [])
        self.d.rang("HAT", 100, 1, "2027-01-25", cost=4)
        self.worth(again=1)
        self.assertEqual(self.cell(self.grid(), "HAT")[1][10], 80)      # 120 for three, two of them here
        self.assertEqual(len([r for r in self.d.all(rng.READING) if not r.get("store")]), 1)

    def test_a_styles_sizes_are_added_up_and_another_category_is_not_read(self):
        self.d.style("TR", ("9", "10"))
        for z, net in (("9", 50), ("10", 150)):
            self.d.sold(f"TR-Black-{z}", "Oak Street", 1, stock=0)
            self.d.rang(f"TR-Black-{z}", net, 1, "2027-01-25", cost=20)
        self.d.item("BOOT", group="Boots")
        self.d.rang("BOOT", 99999, 1, "2027-01-25", cost=1)
        self.d.t[rng.READING].clear()
        self.read()
        self.worth()
        self.assertEqual(self.cell(self.grid(), "TR")[1][10:12], [200, 80])      # two at 100, that cost 20
        self.assertEqual(self.cell(self.grid(), "HAT")[1][13], "C")      # of 2,140: after 99%

    def test_stores_with_books_in_two_moneys_have_no_sales_value(self):
        self.d.put("Company", "Bay", default_currency="EUR", lft=3, rgt=4)
        self.d.t["Warehouse"]["Mill Road"]["company"] = "Bay"
        a = self.ask("worth", **self.about())
        self.assertEqual((a["state"], "more than one money" in a["why"]), ("refused", True))
        self.assertEqual((self.grid()["money"], len(self.cell(self.grid(), "RUN")[1])), ("", 10))


class LinesTest(Worth):
    def two_moneys(self):
        """Kiosk 7 keeps its books in euros: a cluster of its own, where 5 runners sold for 500 that cost 100."""
        d = self.d
        d.put("Company", "Bay", default_currency="EUR", lft=3, rgt=4)
        d.t["Warehouse"]["Kiosk 7"]["company"] = "Bay"
        d.t["Sales Invoice"].clear()                         # Ace's own four there
        d.sold("RUN", "Kiosk 7", 5, stock=5)
        d.billed("RUN", 500, 5, "2027-01-10", store="Kiosk 7", company="Bay")
        d.left("RUN", 100, "2027-01-10", store="Kiosk 7", company="Bay", units=5)

    def test_each_money_has_its_own_figures_on_its_own_stores(self):
        self.two_moneys()
        ours, theirs = self.range("RUN"), self.range("RUN", store="Kiosk 7")
        self.d.t[rng.READING].clear()
        self.read()
        self.worth(clusters=["Main street"])
        self.worth(clusters=["Small"])
        self.run_pass()
        x = self.d.t[rng.RANGE]
        self.assertEqual([(x[n]["currency"], x[n]["sales_value"], x[n]["margin"]) for n in (ours, theirs)], [("USD", 1600, 60), ("EUR", 500, 80)])      # sold at 100 and cost 40; sold at 100 and cost 20

    def test_the_whole_chain_is_every_company_that_keeps_its_books_in_that_money(self):
        self.d.put("Company", "Bay", default_currency="USD", lft=3, rgt=4)
        self.d.t["Warehouse"]["Kiosk 7"]["company"] = "Bay"
        self.d.billed("CAP", 1000, 10, "2027-01-10", store="Kiosk 7", company="Bay")
        self.worth(clusters=["Main street"])                 # asked for Ace's own cluster
        self.assertEqual(self.cell(self.grid(), "CAP")[1][12:], ["No sales", "A"])      # not sold here, and in the chain it is 1,000 of 2,940 after the runners' 1,920

    def test_the_pass_writes_them_on_the_range_lines_that_were_read(self):
        run, hat, own, gone, away = self.range("RUN"), self.range("HAT"), self.range("RUN", store="Oak Street"), self.range("CAP", in_range=0), self.range("HAT", store=self.d.store("Far Quay"))
        color = self.range("RUN", color="Slate", pair_key="c")
        self.worth()
        self.run_pass()
        x = self.d.t[rng.RANGE]
        keys = ("sales_value", "margin", "sell_through", "class_here", "stock_at_cost", "class_in_chain", "classed_in", "currency", "worth_from", "worth_to")
        self.assertEqual([x[run][k] for k in keys], [1536, 58.3, 72.7, "A", 240, "A", "Shoes", "USD", "2026-08-03", "2027-01-31"])
        self.assertEqual([x[own][k] for k in keys[:5]], [960, 58.3, 71.4, "A", 160])      # Oak Street alone: 10 x 96, 10 of 14
        self.assertEqual(x[hat]["class_here"], "C")
        self.assertEqual([x[n].get("class_here") for n in (gone, away, color)], [None] * 3)      # out of the range; a store whose sales were not read; one color of a style
        self.d.calls.clear()
        self.run_pass()
        self.assertEqual([c for c in self.d.calls if c[0] == "update" and c[1] == rng.RANGE], [])

    def test_an_item_with_nothing_sold_and_nothing_in_stock_reads_no_sales(self):
        self.d.item("NEW")
        n = self.range("NEW")
        self.worth()
        self.run_pass()
        self.assertEqual([self.d.t[rng.RANGE][n][k] for k in ("sales_value", "class_here", "sell_through", "class_in_chain")], [0, "No sales", 0, "No sales"])


class CostTest(Firsts):
    def test_a_first_order_says_what_it_costs_beside_its_list_price(self):
        """The budget is kept at cost, so a buy is read at both."""
        for z in ("9", "10"):
            self.d.put("Item Price", f"P{z}", item_code=f"TR2-Slate-{z}", price_list="Buying", currency="USD", price_list_rate=50, uom="Nos", supplier=None, customer=None, batch_no=None, valid_from=None, valid_upto=None)
        c = self.launch()
        self.send(c)
        self.assertIn("2,160 USD at list price, 900 USD at cost.", self.line(c)["what_happens"])      # 18 at 120, and at 50
        self.assertEqual(self.c(c)["first_orders"].split("\n")[0], "18 units for 3 stores, 2,160 USD at list price, 900 USD at cost.")
        self.d.t["Item Price"].pop("P9")
        self.d.step(c, "Take back")
        self.run_pass()
        self.send(c)
        self.assertIn("2,160 USD at list price.", self.line(c)["what_happens"])      # one size has no buying price: no half a sum


if __name__ == "__main__":
    unittest.main()
