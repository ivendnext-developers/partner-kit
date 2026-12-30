"""S95's sums, as the service writes them on a plan: the design's two worked examples to the cent, its variants, and the cases a real plan meets."""

import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(SAMPLE, "service"), SAMPLE]
import app  # noqa: E402
import mdp  # noqa: E402
from standin import TODAY, Door, ago  # noqa: E402

CONF = {"IVN_SHOP_URL": "https://ace.example", "IVN_SHOP_KEY": "k:s", "IVN_WORK_SECRET": "w", "IVN_ADD_SECRET": "a", "IVN_SEND_SECRET": "s"}


class Case(unittest.TestCase):
    today = TODAY

    def setUp(self):
        mdp.use_prefix("PP MDP")
        self.d = Door(mdp, app, self.today)
        at = datetime.datetime.combine(self.today, datetime.time(9, 30), datetime.timezone.utc).timestamp()
        self.svc = app.Service(CONF, tenant=self.d, now=lambda: at)

    def work(self, name):
        """The press, and the plan after it."""
        self.said = self.svc.work(self.d, name, {})
        p = self.d.t[mdp.PLAN][name]
        self.lines = {x["item"]: x for x in p["lines"]}
        return p

    def steps(self, p, *fields):
        return [tuple(s[f] for f in fields) for s in p["steps"]]


COLD = [("PARKA", "Quilted parka", 412, 72.0, 189.0, 1236, 164), ("OVERCOAT", "Wool-blend overcoat", 388, 98.0, 249.0, 356, 52), ("JACKET", "Fleece-lined jacket", 540, 41.5, 119.0, 1020, 120),
        ("VEST", "Puffer vest", 265, 27.0, 79.0, 310, 40), ("KIDS", "Kids' snow jacket", 150, 36.0, 89.0, 450, 60)]


def cold(self):
    """Example A's stores, goods and plan."""
    self.stores = [self.d.store(f"Cold {i:02}") for i in range(18)]
    self.d.store("Warm")
    for code, name, hand, cost, price, sold, four in COLD:
        self.d.item(code, name, has_variants=1)
        sizes = [self.d.item(f"{code}-{z}", f"{name} {z}", of=code, price=price, last_purchase_rate=cost) for z in "SL"]
        spread = [(z, s) for z in sizes for s in self.stores]
        for i, (z, s) in enumerate(spread):
            def part(n):
                return n // len(spread) + (i < n % len(spread))
            self.d.stock(z, s, part(hand), cost)
            self.d.moved(z, s, -part(four), ago(1 + 7))                 # in the last four whole weeks
            self.d.moved(z, s, -part(sold - four), "2026-09-15")
        self.d.moved(sizes[0], self.stores[0], -9, "2026-08-31")         # before the day sold is counted from
        self.d.moved(sizes[0], self.stores[0], -5, "2026-12-28")         # today: not yet
        self.d.stock(sizes[0], "Warm", 7, cost)
        self.d.moved(sizes[0], "Warm", -50, "2026-12-01")
    self.name = self.d.plan("Winter outerwear, cold-weather stores", self.stores, [("2027-01-04", 30), ("2027-01-18", 50), ("2027-02-01", 70)],
                            [("PARKA", {"starts_at": "2"}), ("OVERCOAT", {"own_1": "40"}), "JACKET", "VEST", "KIDS"], last="2027-02-14", sold_from="2026-09-01")


class FashionTest(Case):
    """Example A: winter outerwear at 18 cold-weather stores, each style in two sizes, read on Monday 28 December 2026."""

    def setUp(self):
        super().setUp()
        cold(self)

    def test_every_figure_of_the_worked_example(self):
        p = self.work(self.name)
        self.assertEqual({k: p[k] for k in ("on_hand", "sold", "sold_through", "cost_value", "ticket_value", "weeks_left", "currency", "stores_words", "in_the_way", "to_know")},
                         {"on_hand": 1755, "sold": 3372, "sold_through": "65.8%", "cost_value": 102653.0, "ticket_value": 273025.0, "weeks_left": 7.0, "currency": "USD", "stores_words": "18 stores", "in_the_way": "",
                          "to_know": "Below cost from step 3: 5 lines, 1,755 units. The stock on hand at that step's prices is $20,745.50 under cost.\nNot as the steps say: Quilted parka from step 2; Wool-blend overcoat 40% at step 1."})
        self.assertEqual({i: (x["on_hand"], x["sold"], x["sold_through"], x["a_week"], x["weeks_of_stock"], x["cost_value"], x["ticket_value"], x["ticket_price"], x["elsewhere"]) for i, x in self.lines.items()}, {
            "PARKA": (412, 1236, "75.0%", 41, "10.0", 29664.0, 77868.0, "$189.00", 7), "OVERCOAT": (388, 356, "47.8%", 13, "29.8", 38024.0, 96612.0, "$249.00", 7), "JACKET": (540, 1020, "65.4%", 30, "18.0", 22410.0, 64260.0, "$119.00", 7),
            "VEST": (265, 310, "53.9%", 10, "26.5", 7155.0, 20935.0, "$79.00", 7), "KIDS": (150, 450, "75.0%", 15, "10.0", 5400.0, 13350.0, "$89.00", 7)})
        self.assertEqual({i: [(x[f"price_{n}"], x[f"value_{n}"], x[f"below_{n}"]) for n in (1, 2, 3)] for i, x in self.lines.items()}, {
            "PARKA": [("$189.00", 77868.0, 0), ("$94.50", 38934.0, 0), ("$56.70", 23360.4, 412)], "OVERCOAT": [("$149.40", 57967.2, 0), ("$124.50", 48306.0, 0), ("$74.70", 28983.6, 388)],
            "JACKET": [("$83.30", 44982.0, 0), ("$59.50", 32130.0, 0), ("$35.70", 19278.0, 540)], "VEST": [("$55.30", 14654.5, 0), ("$39.50", 10467.5, 0), ("$23.70", 6280.5, 265)],
            "KIDS": [("$62.30", 9345.0, 0), ("$44.50", 6675.0, 0), ("$26.70", 4005.0, 150)]})
        self.assertEqual(self.steps(p, "to_date", "lines_on", "own_lines", "stock_value", "taken_off", "against_cost", "below_cost"), [
            ("2027-01-17", 4, 1, 204816.7, 68208.3, "$102,163.70 over", ""), ("2027-01-31", 5, 0, 136512.5, 136512.5, "$33,859.50 over", ""),
            ("2027-02-14", 5, 0, 81907.5, 191117.5, "$20,745.50 under", "5 lines, 1,755 units")])
        self.assertEqual(self.lines["OVERCOAT"]["to_be_gone"], 55.4)
        self.assertEqual([x["item"] for x in p["lines"]], ["OVERCOAT", "VEST", "JACKET", "PARKA", "KIDS"])        # slowest sold through first
        self.assertEqual(self.lines["PARKA"]["till_prices"], "From 4 January: no change yet, $189.00\nFrom 18 January: 50% off, $94.50\nFrom 1 February: 70% off, $56.70")
        self.assertEqual(self.said, ("Worked out: 5 lines at 18 stores, 1,755 units on hand, $102,653.00 at cost, $273,025.00 at ticket prices. Nothing stands in the way of approval. From step 3, 5 lines would sell below cost.", "success"))

    def test_the_same_figures_where_prices_hold_tax_but_for_what_stands_against_cost(self):
        self.d.put("Sales Taxes and Charges Template", "VAT", company="Ace", disabled=0, taxes=[{"charge_type": "On Net Total", "account_head": "VAT - A", "rate": 20, "included_in_print_rate": 1}])
        for t in self.d.t["POS Profile"].values():
            t["taxes_and_charges"] = "VAT"
        p = self.work(self.name)
        # step 2 before tax: 38,934.00 + 48,306.00 + 32,130.00 + 10,467.50 + 6,675.00 = 136,512.50 ÷ 1.2 = 113,760.42; less 102,653.00
        self.assertEqual(self.steps(p, "stock_value", "against_cost", "below_lines"), [(204816.7, "$68,027.58 over", 0), (136512.5, "$11,107.42 over", 0), (81907.5, "$34,396.75 under", 5)])
        self.assertEqual(p["cost_value"], 102653.0)

    def test_tax_added_to_the_price_changes_nothing(self):
        self.d.put("Sales Taxes and Charges Template", "Sales tax", company="Ace", disabled=0, taxes=[{"charge_type": "On Net Total", "account_head": "Tax - A", "rate": 8, "included_in_print_rate": 0}])
        for t in self.d.t["POS Profile"].values():
            t["taxes_and_charges"] = "Sales tax"
        self.assertEqual(self.steps(self.work(self.name), "against_cost")[1], ("$33,859.50 over",))
        self.assertFalse([c for c in self.d.calls if c[1] == "Item Tax Template"])          # and nobody's tax is read for it

    def test_a_tax_nobody_can_be_sure_of_leaves_the_figure_out_and_says_why(self):
        self.d.put("Sales Taxes and Charges Template", "VAT", company="Ace", disabled=0, taxes=[{"charge_type": "On Previous Row Total", "account_head": "VAT - A", "rate": 20, "included_in_print_rate": 1}])
        for t in self.d.t["POS Profile"].values():
            t["taxes_and_charges"] = "VAT"
        p = self.work(self.name)
        self.assertEqual(self.steps(p, "against_cost", "below_cost", "stock_value"), [("prices include tax: not worked out", "prices include tax: not worked out", v) for v in (204816.7, 136512.5, 81907.5)])
        self.assertEqual(p["to_know"], "Not as the steps say: Quilted parka from step 2; Wool-blend overcoat 40% at step 1.\nPrices include tax, and a tax in the price is worked out on another tax: no step is set against cost, and what sells below cost is not counted.")

    def test_an_items_own_rate_and_its_groups_are_taken_out(self):
        self.d.put("Sales Taxes and Charges Template", "VAT", company="Ace", disabled=0, taxes=[{"charge_type": "On Net Total", "account_head": "VAT - A", "rate": 20, "included_in_print_rate": 1}])
        for name, rate, no in (("Low", 5, 0), ("Free", 0, 1)):
            self.d.put("Item Tax Template", name, company="Ace", disabled=0, taxes=[{"tax_type": "VAT - A", "tax_rate": rate, "not_applicable": no}])
        for t in self.d.t["POS Profile"].values():
            t["taxes_and_charges"] = "VAT"
        own = {"tax_category": "", "valid_from": None, "minimum_net_rate": 0, "maximum_net_rate": 0, "custom_warehouse": None}
        self.d.t["Item Group"]["Winter"]["taxes"] = [{"item_tax_template": "Low", **own}]       # two groups up
        for z in "SL":
            self.d.t["Item"][f"KIDS-{z}"]["taxes"] = [{"item_tax_template": "Free", **own}]     # children's clothes at no tax
        p = self.work(self.name)
        # step 3 before tax: (81,907.50 - 4,005.00) ÷ 1.05 + 4,005.00 = 78,197.86; less 102,653.00
        self.assertEqual(p["steps"][2]["against_cost"], "$24,455.14 under")


class GardenTest(Case):
    """Example B: garden furniture at ten North stores, read on Monday 28 June 2027, and the four things that can happen in it."""
    today = datetime.date(2027, 6, 28)
    GOODS = [("DINING", "Patio dining set, 4 seats", 86, 520.0, 899.0, 214, 24), ("CHAIR", "Lounge chair", 340, 78.0, 149.0, 1160, 168), ("UMBRELLA", "Cantilever umbrella", 122, 131.0, 229.0, 278, 20), ("BOX", "Cushion storage box", 95, 96.0, 179.0, 145, 12)]

    def setUp(self):
        super().setUp()
        self.d.price_list("Outlet")
        self.stores = [self.d.store(f"North {i}", "Outlet" if self.id().endswith("outlet") and i == 9 else "Retail") for i in range(10)]
        for code, name, hand, cost, price, sold, four in self.GOODS:
            self.d.item(code, name, group="Garden", price=price)
            self.d.price(code, 799.0 if code == "DINING" else price, "Outlet")
            held = {9: 6, 0: hand - 6} if code == "DINING" else {0: hand - 10, 3: 10}
            for i, n in held.items():
                self.d.stock(code, self.stores[i], n, cost)
            self.d.moved(code, self.stores[0], -four, "2027-06-10")
            self.d.moved(code, self.stores[1], -(sold - four), "2027-04-20")
        self.name = self.d.plan("Garden furniture, North", self.stores, [("2027-07-12", 20), ("2027-08-02", 30), ("2027-08-23", 40)], [("DINING", {"own_1": "25"}), "CHAIR", "UMBRELLA", "BOX"], last="2027-09-12", sold_from="2027-04-01")

    def test_every_figure_of_the_worked_example(self):
        p = self.work(self.name)
        self.assertEqual((p["on_hand"], p["sold"], p["sold_through"], p["cost_value"], p["ticket_value"]), (643, 1797, "73.6%", 96342.0, 172917.0))
        self.assertEqual({i: (x["sold_through"], x["a_week"], x["weeks_of_stock"], x["ticket_value"]) for i, x in self.lines.items()},
                         {"DINING": ("71.3%", 6, "14.3", 77314.0), "CHAIR": ("77.3%", 42, "8.1", 50660.0), "UMBRELLA": ("69.5%", 5, "24.4", 27938.0), "BOX": ("60.4%", 3, "31.7", 17005.0)})
        self.assertEqual({i: [(x[f"price_{n}"], x[f"value_{n}"]) for n in (1, 2, 3)] for i, x in self.lines.items()}, {
            "DINING": [("$674.25", 57985.5), ("$629.30", 54119.8), ("$539.40", 46388.4)], "CHAIR": [("$119.20", 40528.0), ("$104.30", 35462.0), ("$89.40", 30396.0)],
            "UMBRELLA": [("$183.20", 22350.4), ("$160.30", 19556.6), ("$137.40", 16762.8)], "BOX": [("$143.20", 13604.0), ("$125.30", 11903.5), ("$107.40", 10203.0)]})
        self.assertEqual(self.steps(p, "stock_value", "taken_off", "against_cost", "below_cost"), [(134467.9, 38449.1, "$38,125.90 over", ""), (121041.9, 51875.1, "$24,699.90 over", ""), (103750.2, 69166.8, "$7,408.20 over", "")])

    def test_one_store_is_an_outlet(self):
        p = self.work(self.name)
        x = self.lines["DINING"]
        self.assertEqual((x["ticket_price"], x["ticket_value"], [x[f"value_{n}"] for n in (1, 2, 3)], x["price_1"], x["price_3"]),
                         ("$799.00 to $899.00", 76714.0, [57535.5, 53699.8, 46028.4], "$599.25 to $674.25", "$479.40 to $539.40"))
        self.assertEqual(p["in_the_way"], "")

    def test_a_store_receives_more(self):
        self.work(self.name)
        self.d.t["Bin"]["CHAIR@North 3"]["actual_qty"] += 30
        self.work(self.name)
        self.assertEqual((self.lines["CHAIR"]["on_hand"], self.lines["CHAIR"]["price_1"], self.lines["CHAIR"]["value_1"]), (370, "$119.20", 44104.0))

    def test_a_price_saved_to_start_inside_a_step(self):
        self.d.price("UMBRELLA", 199.0, since="2027-07-28")
        p = self.work(self.name)
        x = self.lines["UMBRELLA"]
        self.assertEqual((x["ticket_price"], x["price_1"], x["price_2"], x["price_3"], x["below_3"]), ("$229.00", "$183.20", "$139.30", "$119.40", 122))
        self.assertEqual([s["price_changes"] for s in p["steps"]], ["Cantilever umbrella: from 28 July its price on Retail is $199.00, and the till charges $159.20", "", ""])
        self.assertEqual(p["steps"][2]["below_cost"], "1 line, 122 units")

    def test_a_dated_price_that_ends_inside_a_step(self):
        self.d.price("UMBRELLA", 199.0, since="2027-06-01", upto="2027-08-10")
        p = self.work(self.name)
        self.assertEqual((self.lines["UMBRELLA"]["ticket_price"], self.lines["UMBRELLA"]["price_2"], self.lines["UMBRELLA"]["price_3"]), ("$199.00", "$139.30", "$137.40"))
        self.assertEqual(p["steps"][1]["price_changes"], "Cantilever umbrella: from 11 August its price on Retail is $229.00, and the till charges $160.30")

    def test_a_new_arrival_on_a_plan_whose_first_step_is_over(self):
        self.d.item("LAMP", "Garden lamp", group="Garden")
        self.d.price("LAMP", 40.0, since="2027-08-04")
        self.d.stock("LAMP", self.stores[0], 10, 9)
        self.d.t[mdp.PLAN][self.name]["lines"].append({"name": "new", "idx": 9, "item": "LAMP", "starts_at": ""})
        at = datetime.datetime(2027, 8, 5, 9, tzinfo=datetime.timezone.utc).timestamp()
        self.svc = app.Service(CONF, tenant=self.d, now=lambda: at)
        p = self.work(self.name)
        self.assertEqual((p["in_the_way"], self.lines["LAMP"]["value_1"], self.lines["LAMP"]["value_2"]), ("", 320.0, 280.0))

    def test_a_step_under_way_is_priced_as_it_is_today(self):
        self.d.price("UMBRELLA", 199.0, since="2027-07-28")
        at = datetime.datetime(2027, 7, 29, 9, tzinfo=datetime.timezone.utc).timestamp()
        self.svc = app.Service(CONF, tenant=self.d, now=lambda: at)
        self.work(self.name)
        self.assertEqual((self.lines["UMBRELLA"]["ticket_price"], self.lines["UMBRELLA"]["price_1"]), ("$199.00", "$159.20"))


class TaxTest(Case):
    """One coat of $120.00 that cost $90.00, marked down by nothing at 1%: what is left of the price once its tax is out says which tax was taken."""

    def rate(self, *, templates=(), own=(), group=(), head="VAT", tills=1, **store):
        """The percent of tax the plan took out of the price, or why it took none."""
        self.d = Door(mdp, app, self.today)
        at = datetime.datetime.combine(self.today, datetime.time(9), datetime.timezone.utc).timestamp()
        self.svc = app.Service(CONF, tenant=self.d, now=lambda: at)
        for name, rate in (("VAT", 20), ("Low", 5)):
            self.d.put("Sales Taxes and Charges Template", name, company="Ace", disabled=0, taxes=[{"charge_type": "On Net Total", "account_head": "VAT - A", "rate": rate, "included_in_print_rate": 1}])
        for name, rate in templates:
            self.d.put("Item Tax Template", name, company="Ace", disabled=0, taxes=[{"tax_type": "VAT - A", "tax_rate": rate, "not_applicable": 0}])
        self.d.store("Duluth", tax=head, **store)
        if tills == 2:
            self.d.put("POS Profile", "Second", **{**{k: v for k, v in self.d.t["POS Profile"]["Duluth till"].items() if k != "name"}, "taxes_and_charges": "Low"})
        self.d.store("Fargo", tax="VAT")
        row = {"tax_category": "", "valid_from": None, "minimum_net_rate": 0, "maximum_net_rate": 0, "custom_warehouse": None}
        self.d.item("COAT", price=100000.0, taxes=[{**row, **x} for x in own])
        self.d.t["Item Group"]["Coats"]["taxes"] = [{**row, **x} for x in group]
        self.d.stock("COAT", "Duluth", 1, 1.0)
        p = self.work(self.d.plan("Coats", ["Duluth"], [("2027-01-04", 1)], ["COAT"], last="2027-01-31"))
        says = p["steps"][0]["against_cost"]
        return round((99000 / (float(says.split()[0].strip("$").replace(",", "")) + 1) - 1) * 100, 2) if says.startswith("$") else p["to_know"].split("Prices include tax, and ")[1].split(":")[0]

    def test_whose_tax_is_in_the_price(self):
        for want, case in ((20, {}), (5, {"head": "Low"}),
                           (5, {"templates": [("Five", 5)], "custom_item_tax_template": "Five"}),                                              # the warehouse's own default
                           (12, {"templates": [("Five", 5), ("Twelve", 12)], "custom_item_tax_template": "Five", "own": [{"item_tax_template": "Twelve"}]}),     # the item's comes first
                           (12, {"templates": [("Twelve", 12)], "group": [{"item_tax_template": "Twelve"}]}),
                           (20, {"templates": [("Twelve", 12)], "own": [{"item_tax_template": "Twelve", "custom_warehouse": "Fargo"}]}),          # a row for another store
                           (12, {"templates": [("Twelve", 12)], "own": [{"item_tax_template": "Twelve", "custom_warehouse": "Duluth"}]}),
                           (20, {"templates": [("Twelve", 12)], "own": [{"item_tax_template": "Twelve", "valid_from": "2027-02-01"}]}),           # not yet
                           ("a store's till profile names no tax template", {"head": ""}),
                           ("a store's tills are taxed differently", {"tills": 2}),
                           ("an item's tax goes by the tax category of the sale", {"category": "Eat in", "modes": ["Take away"], "templates": [("Zero", 0)], "own": [{"item_tax_template": "Zero", "tax_category": "Take away"}]}),
                           ("an item's tax goes by its price", {"templates": [("Zero", 0), ("Twelve", 12)], "own": [{"item_tax_template": "Zero", "maximum_net_rate": 90000}, {"item_tax_template": "Twelve", "minimum_net_rate": 90001, "maximum_net_rate": 999999}]})):
            with self.subTest(case):
                self.assertEqual(self.rate(**case), want)


class CentTest(unittest.TestCase):
    """What a till charges, measured on our test bench under the three rounding methods, online and on a till cut off from the network."""

    def test_the_price_is_rounded_never_the_discount(self):
        for method in (mdp.LEGACY, mdp.BANKERS, mdp.COMMERCIAL):
            m = mdp.Money(method=method)
            self.assertEqual([m.off(p, o) for p, o in ((19.99, 50), (19.95, 50), (24.99, 30), (0.99, 70), (899, 25), (229, 30), (33.33, 15))], [10.0, 9.98, 17.49, 0.3, 674.25, 160.3, 28.33], method)

    def test_exactly_half_a_cent_goes_by_the_sites_method(self):
        self.assertEqual([mdp.Money(method=m).off(24.85, 50) for m in (mdp.LEGACY, mdp.BANKERS, mdp.COMMERCIAL)], [12.43, 12.42, 12.43])

    def test_a_currency_with_no_cents(self):
        self.assertEqual([mdp.Money("JPY", "¥", 0, m).off(2505, 50) for m in (mdp.LEGACY, mdp.BANKERS, mdp.COMMERCIAL)], [1252, 1252, 1253])
        self.assertEqual(mdp.Money("JPY", "¥", 0).say(1253), "¥1,253")
        self.assertEqual(mdp.Money("AED", "د.إ", 2, after=True).say(12.5), "12.50 د.إ")


class PricesTest(Case):
    def one(self, *, steps=(("2027-01-04", 50),), **item):
        self.d.store("Duluth")
        self.d.item("CAP", "Knit cap", **item)
        self.d.stock("CAP", "Duluth", 12, 2)
        return self.d.plan("Caps", ["Duluth"], steps, ["CAP"], last="2027-01-31")

    def test_an_item_priced_by_the_pack_alone(self):
        name = self.one(uoms=[{"uom": "Six", "conversion_factor": 6}])
        self.d.price("CAP", 49.95, uom="Six")
        self.work(name)
        x = self.lines["CAP"]
        # the till takes 49.95 at 50% for six: 24.98, 4.1633 for one; 12 of them 49.96
        self.assertEqual((x["ticket_price"], x["ticket_value"], x["price_1"], x["value_1"]), ("$8.33", 99.9, "$4.16", 49.96))

    def test_the_price_of_one_comes_before_a_packs(self):
        name = self.one(price=10.0, uoms=[{"uom": "Six", "conversion_factor": 6}])
        self.d.price("CAP", 49.95, uom="Six", since="2026-12-01")
        self.d.price("CAP", 7.0, since="2026-12-15", packing_unit=12)       # a price for a dozen at a time
        self.work(name)
        self.assertEqual((self.lines["CAP"]["ticket_price"], self.lines["CAP"]["price_1"]), ("$10.00", "$5.00"))

    def test_a_customers_a_suppliers_and_a_lots_price_never_leave_the_site(self):
        name = self.one(price=10.0)
        for k in ("customer", "supplier", "batch_no"):
            self.d.t["Item Price"][self.d.price("CAP", 1.0, since="2026-12-20")][k] = "X"
        self.work(name)
        self.assertEqual(self.lines["CAP"]["ticket_price"], "$10.00")

    def test_the_sites_default_list_where_it_falls_back_to_it(self):
        self.d.price_list("Outlet")
        name = self.one(price=10.0)
        for t in ("Warehouse", "POS Profile"):
            for r in self.d.t[t].values():
                r.update({"custom_selling_price_list" if t == "Warehouse" else "selling_price_list": "Outlet"})
        p = self.work(name)
        self.assertEqual(p["in_the_way"], "Knit cap has no price on the price list of Duluth. Give it a price there, or take the line or the store off this plan.")
        self.d.t["Selling Settings"]["Selling Settings"]["fallback_to_default_price_list"] = 1
        p = self.work(name)
        self.assertEqual((p["in_the_way"], self.lines["CAP"]["ticket_price"]), ("", "$10.00"))

    def test_a_list_the_till_uses_wins_over_the_warehouses_own(self):
        self.d.price_list("Outlet")
        name = self.one(price=10.0)
        self.d.price("CAP", 8.0, "Outlet")
        self.d.t["POS Profile"]["Duluth till"]["selling_price_list"] = "Outlet"
        self.work(name)
        self.assertEqual(self.lines["CAP"]["ticket_price"], "$8.00")


class CountTest(Case):
    def setUp(self):
        super().setUp()
        self.d.store("Duluth"), self.d.store("Fargo")
        self.d.item("CAP", "Knit cap", price=10.0)

    def go(self, *lines, **more):
        return self.work(self.d.plan("Caps", ["Duluth"], [("2027-01-04", 50)], lines or ["CAP"], last="2027-01-31", **more))

    def test_what_tills_have_sold_and_not_posted_is_off_the_shelf(self):
        self.d.stock("CAP", "Duluth", 20, 2)
        self.d.rung("CAP", "Duluth", 3)
        self.d.rung("CAP", "Duluth", -1, mode="Sale Return", line_mode="Sale Return")                        # brought back today
        self.d.rung("CAP", "Duluth", 4, invoice="SINV-1", line_mode="FulFillment")                            # paid for, not handed over
        self.d.rung("CAP", "Duluth", 5, invoice="SINV-2", line_mode="FulFillment", custom_is_fulfillment_delivered=1)
        self.d.rung("CAP", "Duluth", 6, invoice="SINV-3")                                                     # its day is closed: the stock shows it
        self.d.rung("CAP", "Duluth", 7, mode="Order", line_mode="Order")                                      # an order takes nothing off the shelf
        self.d.rung("CAP", "Duluth", 8, mode="Delivery")
        self.d.rung("CAP", "Duluth", 9, credit="SINV-9")
        self.d.rung("CAP", "Duluth", 2, docstatus=2)
        self.d.rung("CAP", "Fargo", 2)
        self.go()
        self.assertEqual(self.lines["CAP"]["on_hand"], 20 - 3 + 1 - 4)

    def test_the_parts_of_a_set_sold_today_are_off_the_shelf(self):
        self.d.stock("CAP", "Duluth", 20, 2)
        self.d.rung("GIFTSET", "Duluth", 2, parts=[("CAP", 2)])
        self.d.rung("GIFTSET", "Duluth", 5, parts=[("CAP", 5)], invoice="SINV-1")
        self.d.rung("GIFTSET", "Duluth", 4, parts=[("CAP", 4)], mode="Order", line_mode="Order")
        self.go()
        self.assertEqual(self.lines["CAP"]["on_hand"], 18)

    def test_the_parts_of_a_set_paid_for_and_not_collected_are_off_the_shelf(self):
        """However its sale was booked, a part is held as the line of its own set was sold."""
        self.d.stock("CAP", "Duluth", 20, 2)
        self.d.rung("GIFTSET", "Duluth", 1, parts=[("CAP", 2)], invoice="SINV-1", line_mode="FulFillment")
        self.d.rung("GIFTSET", "Duluth", 1, parts=[("CAP", 3)], invoice="SINV-2", line_mode="FulFillment", custom_is_fulfillment_delivered=1)
        self.d.rung("GIFTSET", "Duluth", 1, parts=[("CAP", 4)], invoice="SINV-3", line_mode="FulFillment", custom_is_fulfillment_returned=1)
        self.d.rung("GIFTSET", "Duluth", 1, parts=[("CAP", 5)], line_mode="Order")                               # a set ordered beside goods taken now
        mixed = self.d.rung("GIFTSET", "Duluth", 1, parts=[("CAP", 6)], invoice="SINV-4")                        # one set taken away, a mug to be collected
        self.d.t["POS Invoice"][mixed]["items"].append({**self.d.t["POS Invoice"][mixed]["items"][0], "name": "MUG-1", "item_code": "MUG", "transaction_mode": "FulFillment"})
        self.d.rung("CAP", "Duluth", 7, line_mode="FulFillment"), self.d.rung("GIFTSET", "Duluth", 1, parts=[("CAP", 1)], line_mode="FulFillment")      # in a day not closed: each once
        self.go()
        self.assertEqual(self.lines["CAP"]["on_hand"], 20 - 2 - 7 - 1)

    def test_goods_sent_from_another_store_are_off_its_shelf_and_not_this_ones(self):
        """Sold at Duluth, sent from Fargo: the caps stand on Fargo's shelf, whether this plan marks them down there or not."""
        self.d.store("Fargo")
        for s in ("Duluth", "Fargo"):
            self.d.stock("CAP", s, 20, 2)
        self.d.rung("CAP", "Duluth", 4, invoice="SINV-1", line_mode="FulFillment", sent_from="Fargo")
        self.d.rung("GIFTSET", "Duluth", 1, parts=[("CAP", 2)], invoice="SINV-2", line_mode="FulFillment", sent_from="Fargo")
        hand = app.Site(self.d, 0).shelf(["CAP"], {"Duluth", "Fargo"})[0]
        self.assertEqual(hand, {("CAP", "Duluth"): 20, ("CAP", "Fargo"): 14})

    def test_a_sale_not_posted_is_looked_for_in_the_last_two_weeks_alone(self):
        """At a chain with a long history the read takes seconds longer without it; goods paid for and not collected count however old."""
        self.d.stock("CAP", "Duluth", 100, 2)
        self.d.rung("CAP", "Duluth", 1, on=ago(14)), self.d.rung("CAP", "Duluth", 10, on=ago(15))
        self.d.rung("GIFTSET", "Duluth", 1, parts=[("CAP", 2)], on=ago(14)), self.d.rung("GIFTSET", "Duluth", 1, parts=[("CAP", 20)], on=ago(15))
        self.d.rung("CAP", "Duluth", 4, invoice="SINV-1", line_mode="FulFillment", on=ago(300))
        self.d.rung("GIFTSET", "Duluth", 1, parts=[("CAP", 8)], invoice="SINV-2", line_mode="FulFillment", on=ago(300))
        self.go()
        self.assertEqual(self.lines["CAP"]["on_hand"], 100 - 1 - 2 - 4 - 8)

    def test_no_read_of_the_tills_asks_for_more_than_25_items(self):
        """It looks at every sale an item ever had: with a hundred everyday ones, among a million sales, it never came back."""
        items = [self.d.item(f"HAT-{i:03}", price=10.0) for i in range(120)]
        for i in items:
            self.d.stock(i, "Duluth", 5, 2), self.d.rung(i, "Duluth", 1)
        self.go(*items)
        self.assertEqual({x["on_hand"] for x in self.lines.values()}, {4})
        asked = [next(f[3] for f in c[2] if f[1:3] == ["item_code", "in"]) for c in self.d.calls if c[1] == "POS Invoice"]
        self.assertEqual(sorted(len(a) for a in asked), [20] * 4 + [25] * 16)
        self.d.calls.clear()                                  # and what a season sold
        app.Site(self.d, 0).rung("MDP-00001", items, TODAY, TODAY)
        asked = [next((f[3] for f in c[2] if f[1:3] == ["item_code", "in"]), []) for c in self.d.calls if c[1] == "POS Invoice"]
        self.assertEqual(sorted(len(a) for a in asked if a), [20] * 2 + [25] * 8)

    def test_the_tills_reads_are_s35s_word_for_word(self):
        other = os.path.join(SAMPLE, "..", "s35_call_centre_orders", "service", "app.py")
        if not os.path.exists(other):
            self.skipTest("a copy of this sample alone")
        with open(other, encoding="utf-8") as f, open(os.path.join(SAMPLE, "service", "retailer.py"), encoding="utf-8") as g:
            theirs, ours = f.read(), g.read()
        self.assertIn(theirs[theirs.index("def held_by_tills("):].split("\n\n\n", 1)[0] + "\n\n\n", ours)
        for rule in ('\nNOT_BOOKED, NOT_BOOKED_DAYS = ["consolidated_invoice", "is", "not set"], 14\n',
                     '        lately = ["posting_date", ">=", ', "datetime.timedelta(days=NOT_BOOKED_DAYS)).isoformat()]\n",
                     "        def till_rows(doctype, fields, filters, **more):\n",
                     "(doctype, fields, filters + ([lately] if NOT_BOOKED in filters else []), "):
            self.assertEqual((theirs.count(rule), ours.count(rule)), (1, 1), rule)

    def test_a_season_planned_a_quarter_ahead_counts_the_last_13_weeks(self):
        self.d.stock("CAP", "Duluth", 10, 2)
        self.d.moved("CAP", "Duluth", -90, "2026-12-21"), self.d.moved("CAP", "Duluth", -7, "2026-09-20")
        p = self.work(self.d.plan("Caps", ["Duluth"], [("2027-04-05", 50)], ["CAP"], last="2027-05-31"))
        self.assertEqual((self.lines["CAP"]["sold"], self.lines["CAP"]["sold_through"], p["to_know"]), (90, "90.0%", "Sold is counted from 28 September 2026, 13 weeks before today."))

    def test_below_cost_where_one_lines_tax_is_not_known(self):
        self.d.put("Sales Taxes and Charges Template", "VAT", company="Ace", disabled=0, taxes=[{"charge_type": "On Net Total", "account_head": "VAT - A", "rate": 20, "included_in_print_rate": 1}])
        for t in self.d.t["POS Profile"].values():
            t["taxes_and_charges"] = "VAT"
        self.d.put("Item Tax Template", "Odd", company="Ace", disabled=0, taxes=[{"tax_type": "Eco levy - A", "tax_rate": 5, "not_applicable": 0}])
        self.d.item("HAT", "Wool hat", price=20.0, taxes=[{"item_tax_template": "Odd", "tax_category": "", "valid_from": None, "minimum_net_rate": 0, "maximum_net_rate": 0, "custom_warehouse": None}])
        for i in ("CAP", "HAT"):
            self.d.stock(i, "Duluth", 10, 9.0)
        p = self.work(self.d.plan("Caps", ["Duluth"], [("2027-01-04", 50)], ["CAP", "HAT"], last="2027-01-31", sold_from="2026-10-01"))
        self.assertEqual((self.lines["CAP"]["below_1"], p["steps"][0]["below_lines"]), (10, 0))
        self.assertNotIn("Below cost", p["to_know"])
        self.assertIn("what sells below cost is not counted", p["to_know"])

    def test_a_tax_unread_at_one_store_counts_no_line_below_cost(self):
        self.d.put("Sales Taxes and Charges Template", "VAT", company="Ace", disabled=0, taxes=[{"charge_type": "On Net Total", "account_head": "VAT - A", "rate": 20, "included_in_print_rate": 1}])
        self.d.t["POS Profile"]["Duluth till"]["taxes_and_charges"] = "VAT"
        for s in ("Duluth", "Fargo"):
            self.d.stock("CAP", s, 10, 9.0)
        p = self.work(self.d.plan("Caps", ["Duluth", "Fargo"], [("2027-01-04", 50)], ["CAP"], last="2027-01-31"))
        self.assertEqual((self.lines["CAP"]["below_1"], p["steps"][0]["below_lines"], p["steps"][0]["against_cost"]), (0, 0, "prices include tax: not worked out"))
        self.assertIn("a store's till profile names no tax template", p["to_know"])

    def test_a_store_below_nought_holds_none(self):
        self.d.store("Bangor")
        self.d.stock("CAP", "Duluth", -4, 2)
        self.d.stock("CAP", "Bangor", 6, 2)
        self.work(self.d.plan("Caps", ["Duluth", "Bangor"], [("2027-01-04", 50)], ["CAP"], last="2027-01-31"))
        self.assertEqual((self.lines["CAP"]["on_hand"], self.lines["CAP"]["cost_value"]), (6, 12.0))

    def test_only_sales_count_as_sold_and_what_came_back_is_taken_off(self):
        self.d.stock("CAP", "Duluth", 10, 2)
        for qty, kind, canceled in ((-8, "Sales Invoice", 0), (-2, "Delivery Note", 0), (1, "Sales Invoice", 0), (-5, "Stock Entry", 0), (-7, "Sales Invoice", 1), (-3, "Stock Reconciliation", 0)):
            self.d.moved("CAP", "Duluth", qty, "2026-12-20", kind, canceled)
        self.go()
        self.assertEqual((self.lines["CAP"]["sold"], self.lines["CAP"]["a_week"]), (9, 2.25))

    def test_the_last_four_whole_weeks_go_by_the_sites_first_day(self):
        self.assertEqual(mdp.last_weeks(TODAY, "Monday"), (datetime.date(2026, 11, 30), datetime.date(2026, 12, 27)))
        self.assertEqual(mdp.last_weeks(TODAY, "Sunday"), (datetime.date(2026, 11, 29), datetime.date(2026, 12, 26)))
        self.assertEqual(mdp.last_weeks(TODAY, "Saturday"), (datetime.date(2026, 11, 28), datetime.date(2026, 12, 25)))

    def test_a_line_with_no_stock_and_one_with_no_sales(self):
        self.d.item("GONE", "Sold out scarf", price=20.0), self.d.item("NEW", "New glove", price=30.0), self.d.item("NEVER", "Never here", price=5.0)
        self.d.moved("GONE", "Duluth", -8, "2026-12-15")
        self.d.stock("NEW", "Duluth", 4, 9, ordered=12)
        p = self.go("NEVER", "GONE", "NEW")
        self.assertEqual([x["item"] for x in p["lines"]], ["NEW", "GONE", "NEVER"])
        self.assertEqual({i: (x["on_hand"], x["sold_through"], x["weeks_of_stock"], x["value_1"], x["on_order"], x["price_1"]) for i, x in self.lines.items()},
                         {"NEW": (4, "0.0%", "none sold in 4 weeks", 60.0, 12, "$15.00"), "GONE": (0, "100.0%", "0.0", 0.0, 0, "$10.00"), "NEVER": (0, "", "", 0.0, 0, "$2.50")})
        self.assertEqual((p["in_the_way"], p["steps"][0]["lines_on"]), ("", 3))

    def test_goods_sold_in_parts_of_a_unit_and_a_gift_card_are_listed_and_not_marked_down(self):
        self.d.item("CLOTH", "Winter cloth", price=12.0), self.d.item("NUTS", "Roasted nuts", price=8.0, custom_is_weighted_item=1), self.d.item("CARD", "Gift card", price=50.0, custom_is_gift_card=1)
        self.d.stock("CLOTH", "Duluth", 10, 2), self.d.stock("NUTS", "Duluth", 5, 2)
        self.d.moved("CLOTH", "Duluth", -1.5, "2026-12-15")
        p = self.go("CAP", "CLOTH", "NUTS", "CARD")
        self.assertEqual([self.lines[i]["till_prices"] for i in ("CLOTH", "NUTS", "CARD")], [mdp.IN_PARTS, mdp.IN_PARTS, mdp.GIFT_CARD])
        self.assertEqual((p["steps"][0]["lines_on"], self.lines["CLOTH"]["value_1"], self.lines["CLOTH"]["price_1"]), (1, 120.0, "$12.00"))

    def test_a_disabled_size_is_left_out(self):
        self.d.item("BOOT", "Snow boot", has_variants=1), self.d.item("BOOT-7", of="BOOT", price=80.0), self.d.item("BOOT-8", of="BOOT", disabled=1)
        self.d.stock("BOOT-7", "Duluth", 3, 9), self.d.stock("BOOT-8", "Duluth", 5, 9)
        self.assertEqual((self.go("BOOT")["in_the_way"], self.lines["BOOT"]["on_hand"]), ("", 3))

    def test_stock_with_no_cost_is_said(self):
        self.d.stock("CAP", "Duluth", 10, 0)
        p = self.go()
        self.assertEqual((p["cost_value"], p["to_know"]), (0.0, "Sold is counted from 28 September 2026, 13 weeks before today.\n10 of Knit cap have no cost in iVendNext and count as nothing at cost."))

    def test_below_cost_is_tested_against_both_costs(self):
        self.d.t["Item"]["CAP"]["last_purchase_rate"] = 6.0
        self.d.stock("CAP", "Duluth", 10, 4.0)
        p = self.go()
        self.assertEqual((p["steps"][0]["below_cost"], p["steps"][0]["against_cost"]), ("1 line, 10 units", "$10.00 over"))      # 5.00: over the stock's cost, under the last purchase

    def test_with_no_store_typed_every_selling_store(self):
        self.d.store("Depot", custom_is_retail_store=0, till=False, plist=None)
        self.d.stock("CAP", "Duluth", 3, 2), self.d.stock("CAP", "Fargo", 4, 2), self.d.stock("CAP", "Depot", 90, 2)
        p = self.work(self.d.plan("Caps", [], [("2027-01-04", 50)], ["CAP"], last="2027-01-31"))
        self.assertEqual((p["stores_words"], self.lines["CAP"]["on_hand"], self.lines["CAP"]["elsewhere"]), ("Every selling store: 2", 7, 90))

    def test_the_cost_in_another_currency_is_never_set_against_the_price(self):
        self.d.t["Company"]["Ace"]["default_currency"] = "EUR"
        self.d.stock("CAP", "Duluth", 3, 2)
        p = self.go()
        self.assertEqual((p["steps"][0]["against_cost"], p["steps"][0]["below_cost"]), ("", ""))
        self.assertIn("in another currency than they sell in", p["to_know"])


class WayTest(Case):
    """What stands in the way of approval, each worded as what to do."""

    def setUp(self):
        super().setUp()
        self.d.store("Duluth")
        for code, name in (("PARKA", "Blue parka"), ("VEST", "Puffer vest")):
            self.d.item(code, name, price=100.0)

    def way(self, steps=(("2027-01-04", 30), ("2027-01-18", 50)), lines=("PARKA",), last="2027-02-14", stores=("Duluth",)):
        return self.work(self.d.plan("P", stores, steps, lines, last=last))["in_the_way"].split("\n")

    def test_the_steps_dates(self):
        self.assertEqual(self.way([("2027-01-18", 30), ("2027-01-18", 50)]), ["Step 2 starts on or before step 1. Give it a later date."])
        self.assertEqual(self.way(last="2027-01-17"), ["The last day is before the first day of step 2. Give the plan a later last day."])
        self.assertEqual(self.way([(None, 30), ("2027-01-18", 50)], last=None), ["The plan has no last day. Give it one: the last day of the last step.", "Step 1 has no first day. Give it one."])

    def test_a_percentage_is_between_1_and_99(self):
        self.assertEqual(self.way([("2027-01-04", 30), ("2027-01-18", 0)]), ["Step 2 has no percentage. Type one between 1 and 99."])
        self.assertEqual(self.way([("2027-01-04", 100)]), ["Step 1 has 100%. Type one between 1 and 99."])
        self.assertEqual(self.way(lines=[("PARKA", {"own_2": "half"})]), ["Blue parka has half at step 2. Type a percentage between 1 and 99, or clear it. To hold it back from the first steps, use Starts at."])
        self.assertEqual([mdp.own({"own_1": x}, 1) for x in ("40", " 40 % ", "12,5", "", None, "0", "100", "nan")], [40, 40, 12.5, 0, 0, None, None, None])
        self.assertEqual(self.way(lines=[("PARKA", {"own_2": "120"})]), ["Blue parka has 120 at step 2. Type a percentage between 1 and 99, or clear it. To hold it back from the first steps, use Starts at."])

    def test_a_typed_0_is_not_the_steps_percentage(self):
        self.assertEqual(self.way(lines=[("PARKA", {"own_1": "0"})]), ["Blue parka has 0 at step 1. Type a percentage between 1 and 99, or clear it. To hold it back from the first steps, use Starts at."])

    def test_a_later_step_is_never_less(self):
        self.assertEqual(self.way(lines=[("PARKA", {"own_1": "60"})]),
                         ["Blue parka is 60% at step 1 and 50% at step 2. A later step cannot be less: its price would go back up. Raise step 2 or lower step 1."])
        self.assertEqual(self.way([("2027-01-04", 50), ("2027-01-18", 30)], ["PARKA", "VEST"]),
                         ["Step 2 is 30% and step 1 is 50%. A later step cannot be less: prices would go back up. Raise step 2 or lower step 1."])        # once, not for every line
        self.assertEqual(self.way([("2027-01-04", 30), ("2027-01-18", 50)], [("PARKA", {"starts_at": "2"})]), [""])

    def test_a_percentage_before_the_line_starts(self):
        self.assertEqual(self.way(lines=[("PARKA", {"starts_at": "2", "own_1": "60"})]), ["Blue parka starts at step 2 and has 60% at step 1. Clear the percentage, or start it earlier."])

    def test_a_percentage_for_a_step_the_plan_has_not(self):
        self.assertEqual(self.way(lines=[("PARKA", {"own_3": "60"})]), ["Blue parka has 60 at step 3, and the plan has 2 steps. Clear it, or add the step."])

    def test_a_last_day_that_has_passed(self):
        self.assertEqual(self.way([("2026-11-01", 30)], last="2026-12-27"), ["The last day, 27 December 2026, has passed. Give the plan a later one."])
        self.assertEqual(self.way([("2026-11-01", 30)], last="2026-12-28"), [""])

    def test_an_item_stands_on_one_line(self):
        self.assertEqual(self.way(lines=["PARKA", "VEST", "PARKA"]), ["Blue parka is on two lines. Take one off."])
        self.d.item("BOOT", "Snow boot", has_variants=1), self.d.item("BOOT-7", "Snow boot 7", of="BOOT", price=80.0)
        self.assertEqual(self.way(lines=["BOOT", "BOOT-7"]), ["Snow boot 7 is a size of Snow boot, which is on the plan too. Take one of the two off."])

    def test_a_line_that_starts_after_the_last_step(self):
        self.assertEqual(self.way(lines=[("PARKA", {"starts_at": "3"})]), ["Blue parka starts at step 3, and the plan has 2 steps. Give it an earlier one."])

    def test_an_item_with_no_price_at_a_store(self):
        self.d.price_list("Outlet")
        self.d.store("Fargo", "Outlet"), self.d.store("Bangor", "Outlet")
        self.assertEqual(self.way(stores=("Duluth", "Fargo", "Bangor")), ["Blue parka has no price on the price list of Fargo and Bangor. Give it a price there, or take the line or the stores off this plan."])

    def test_a_size_with_no_price_matters_where_it_is_in_stock(self):
        self.d.item("BOOT", "Snow boot", has_variants=1), self.d.item("BOOT-7", "Snow boot 7", of="BOOT", price=80.0), self.d.item("BOOT-8", "Snow boot 8", of="BOOT")
        self.assertEqual(self.way(lines=["BOOT"]), [""])
        self.d.stock("BOOT-8", "Duluth", 2, 9)
        self.assertEqual(self.way(lines=["BOOT"]), ["Snow boot has no price on the price list of Duluth. Give it a price there, or take the line or the store off this plan."])

    def test_a_price_that_ends_before_a_step(self):
        self.d.item("HAT", "Felt hat")
        self.d.price("HAT", 40.0, upto="2027-01-10")
        self.assertEqual(self.way(lines=["HAT"]), ["Felt hat has no price on the price list of Duluth. Give it a price there, or take the line or the store off this plan."])

    def test_two_currencies(self):
        self.d.price_list("Canada", "CAD")
        self.d.store("Toronto", "Canada")
        self.d.price("PARKA", 130.0, "Canada")
        self.assertEqual(self.way(stores=("Duluth", "Toronto")), ["These stores sell in 2 currencies (CAD and USD). Make a plan for each."])

    def test_an_empty_plan_says_what_it_needs(self):
        self.assertEqual(self.way([], [], None), ["The plan has no step. Add one: its first day and its percentage off the ticket price.", "The plan has no last day. Give it one: the last day of the last step.",
                                                  "The plan has no lines. Add them by hand, paste a column of item codes, or press Add lines."])
        self.assertEqual(self.said, ("3 things stand in the way of approval. The plan has no step. Add one: its first day and its percentage off the ticket price. The rest are on the plan.", "warning"))

    def test_a_store_that_sells_nothing(self):
        self.d.store("Depot", None, till=False)
        self.assertEqual(self.way(stores=("Duluth", "Depot")), ["Depot has no selling price list, or is closed. Take it off this plan, or give it one."])

    def test_more_than_a_plan_holds(self):
        self.assertEqual(self.way(lines=[f"I{i}" for i in range(301)]), ["The plan has 301 lines. A plan holds 300: put the others on a second plan."])
        self.assertFalse([c for c in self.d.calls if c[0] == "rows" and c[1] in ("Bin", "Item", "Item Price")])          # and nothing is read of them
        self.assertEqual(self.way([(f"2027-01-0{n}", 10 * n) for n in range(1, 6)])[0], "The plan has 5 steps. A plan holds 4: take out the others.")


if __name__ == "__main__":
    unittest.main()
