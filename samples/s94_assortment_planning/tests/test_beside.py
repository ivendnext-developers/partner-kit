"""What a planner kept in a spreadsheet beside the app (the walk of 26 December 2026), end to end against the stand-in retailer: a clearance told apart in a week's sales, what a buy costs beside its
budget before it is sent, what can still be bought where a category is over, which stores get nothing of a delivery and why, the day the rest goes out, the styles and sizes behind a store's weak
category, and which categories *ABC classes* holds. The day is 12 February 2027; every figure is worked out by hand."""

import datetime
import unittest

from test_budgets import FEB, MAR, Money
from test_buyview import SAME, SIZES, BuyCase
from test_deliveries import FLAGSHIP, Out
from test_orders import Firsts
from test_service import TODAY, ago, rng
from test_trading import LAST, YEAR_AGO, Trading
from test_worth import Worth

import buy  # noqa: E402, I001
import otb  # noqa: E402
import send  # noqa: E402
import worth  # noqa: E402

D = datetime.date


class ClearanceTest(unittest.TestCase):
    """100 a day for ten days, 60 of them sold at full price in the first six; ``sold`` {day: [(price, units)]}."""

    @staticmethod
    def cut(sold, last=10):
        return buy.cleared([{"item": (x[2:] or ("TR2-9",))[0], "day": f"2026-08-{d:02}", "net": x[0] * x[1], "units": x[1]} for d, xs in sold.items() for x in xs], D(2026, 8, last))

    def test_each_size_has_a_full_price_of_its_own_by_the_piece(self):
        """A king at 200 beside a twin at 100, and a case of twelve at 120 beside a bottle at 10: none of them is marked down."""
        self.assertIsNone(self.cut({d: [(200, 2, "KING"), (100, 5, "TWIN")] for d in range(1, 11)}))
        self.assertEqual(self.cut({**{d: [(200, 2, "KING"), (100, 5, "TWIN")] for d in range(1, 7)}, **{d: [(200, 1, "KING"), (50, 5, "TWIN")] for d in range(7, 11)}})["days"], 4)      # the twins alone were

    def test_the_days_of_a_clearance_are_left_out_of_the_rate(self):
        # six days of 2 at 79, four days of 5 at 39.50: 32 in ten days are 3.2 a day, 12 in six days are 2 a day: 0.625 of it
        got = self.cut({**{d: [(79, 2)] for d in range(1, 7)}, **{d: [(39.5, 5)] for d in range(7, 11)}})
        self.assertEqual((round(got["rate"], 6), got["units"], got["since"], got["until"], got["days"]), (0.625, 20, D(2026, 8, 7), D(2026, 8, 10), 4))
        self.assertEqual(buy.cut_words(got), "7 Aug 2026 to 10 Aug 2026, sold mostly at 30% off or more")

    def test_a_day_that_sold_none_is_as_the_last_one_that_did(self):
        # sold off from the 7th: the 8th and the 9th sold none, and are no days at full price
        got = self.cut({1: [(79, 6)], 7: [(39.5, 5)], 10: [(39.5, 5)]})
        self.assertEqual((got["days"], round(got["rate"], 6)), (4, round((6 / 6) / (16 / 10), 6)))

    def test_what_is_no_clearance(self):
        self.assertIsNone(self.cut({1: [(79, 6)], 5: [(63.2, 6)]}))      # a member's fifth off
        self.assertIsNone(self.cut({1: [(79, 6)], 5: [(79, 3), (39.5, 2)]}))      # two damaged pairs of a day's five
        self.assertIsNone(self.cut({}))
        self.assertIsNone(self.cut({1: [(0, 4)], 2: [(-79, -1)]}))      # given away; brought back

    def test_the_full_price_is_that_of_the_dearest_tenth_not_of_a_slip(self):
        # one of thirty rung at 790 by mistake makes no clearance of the others; and where most of a season went at half price, the tenth that did not still says what full was
        self.assertIsNone(self.cut({1: [(790, 1)], 2: [(79, 29)]}, 2))
        self.assertEqual(self.cut({1: [(79, 5)], 2: [(39.5, 45)]}, 2)["units"], 45)

    def test_a_clearance_that_came_and_went_says_how_many_days(self):
        self.assertEqual(buy.cut_words(self.cut({1: [(79, 2)], 3: [(39, 3)], 5: [(79, 2)], 7: [(39, 3)], 8: [(79, 2)]})), "3 days between 3 Aug 2026 and 7 Aug 2026, sold mostly at 30% off or more")


class RateTest(BuyCase):
    """RUNNER sold 2.2 a week a store in the 182 days to 31 January: 78 at Oak Street, 39 at Mill Road. The tills' lines say at what price."""

    def sell(self, *lines):
        for on, price, units, store in lines:
            self.d.rang(self.old["Black", "10"], price * units, units, on, store=store)

    def test_weeks_of_sales_are_weeks_at_full_price(self):
        # 60 in the 152 days to 1 January; then 57 in 31 days at half price. In all 117 in 183 - 1 = 182 days: at full price 60 / 151 a day against 117 / 182: 0.618
        self.sell(("2026-08-03", 100, 40, "Oak Street"), ("2026-12-01", 100, 20, "Mill Road"), ("2027-01-01", 50, 57, "Oak Street"), ("2027-01-05", 50, 500, "Kiosk 7"))
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 8}))
        (f,) = self.split(c).values()
        self.assertEqual((f["week"], f["cut"]), (1.4, "1 Jan 2027 to 31 Jan 2027, sold mostly at 30% off or more"))      # 2.25 x 0.618; another cluster's sales are not read
        said = "About 6 weeks of sales: RUNNER sells 1.4 a week in a store that has it, with 1 Jan 2027 to 31 Jan 2027, sold mostly at 30% off or more, left out."
        self.assertIn(said, f["words"])
        self.assertEqual(self.ask("send", **self.about(change=c))["waits"], 1)
        self.assertIn(said, next(iter(self.d.all(rng.LINE, range_change=c)))["what_happens"])      # and the change says the same

    def test_without_a_clearance_the_rate_is_what_it_was(self):
        self.sell(("2026-08-03", 100, 40, "Oak Street"), ("2027-01-10", 85, 20, "Oak Street"))
        (f,) = self.split(self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 8}))).values()
        self.assertEqual((f["week"], f["cut"]), (2.2, ""))

    def test_a_slow_seller_is_counted_as_it_sells_and_not_to_a_tenth(self):
        """0.14 a week read as 0.1 buys a third too few in three hundred stores."""
        for (color, z), i in self.old.items():
            for s in ("Oak Street", "Mill Road"):
                self.d.sold(i, s, 0)
        self.d.sold(self.old["Black", "10"], "Oak Street", 4)      # 4 in 182 days: 0.1538 a week
        self.d.t[rng.READING].clear()
        self.read()
        (f,) = self.split(self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 2}))).values()
        self.assertEqual((f["week"], f["rate"]), (0.15, 0.1538))
        self.assertIn("About 13 weeks of sales: RUNNER sells 0.15 a week in a store that has it.", f["words"])

    def test_the_lines_of_a_cluster_are_read_together(self):
        """Two hundred lines in five clusters are five readings, not two hundred: a page's call is cut at sixty seconds."""
        self.d.style("CAPE", SIZES, supplier="Shoes Co")
        for i in [i for i, r in self.d.t["Item"].items() if r.get("variant_of") == "CAPE"]:
            self.d.sold(i, "Oak Street", 26)
        self.d.t[rng.READING].clear()
        self.read()
        c = self.launch(("TR2/Slate", "Main street", {}), ("TR2/Sand", "Main street", {"similar_item": "CAPE"}))
        self.d.calls.clear()
        self.split(c)
        self.assertEqual(len({str(x) for x in self.d.calls if x[1] in ("POS Invoice", "Sales Invoice")}), 2)      # the tills' and the others', once

    def test_it_is_read_once_for_all_she_types(self):
        c = self.launch(("TR2/Slate", "Main street", {**SAME, "a_store_gets": 8}))
        self.split(c)
        self.d.calls.clear()
        self.type(c, next(iter(self.names(c).values())), a_store_gets=9)
        self.assertEqual([x for x in self.d.calls if x[1] in ("POS Invoice", "Sales Invoice")], [])


class BesideTest(Money, Firsts):
    """The first order of test_budgets: 6 pairs of TR2 in Slate for each of three stores at 50 a pair, needed on 14 March: 900."""

    def setUp(self):
        super().setUp()
        for z in self.new.values():
            self.d.put("Item Price", f"IP-{self.d.count}", item_code=z, price_list="Buying", currency="USD", price_list_rate=50, uom="Nos")
        self.open()
        self.read()

    def beside(self, c):
        a = self.ask("split", **self.about(change=c, items=["TR2"]))
        self.assertEqual(a["state"], "ok", a)
        b = self.ask("beside", **self.about(change=c, fresh=1, buys=[x for xs in a["buys"].values() for x in xs]))
        self.assertEqual(b["state"], "ok", b)
        return b["said"]

    def test_a_buy_says_before_it_is_sent_what_the_change_will_say(self):
        self.put(("Shoes", MAR, "1000"))
        self.d.buy("SHOE", 1, 300, "2027-03-20")
        c = self.launch()
        said = self.beside(c)
        self.assertEqual(said, ["Shoes, March 2027: this change buys 900 USD. 700 is open. It passes the budget by 200.", "Orders and receipts as of 12 Feb 2027, 06:00."])
        self.send(c)
        self.assertEqual((self.d.t[rng.CHANGE][c]["against_budget"]).split("\n"), said)
        self.assertEqual(self.beside(c), said)               # once it waits it is in what is planned: it is not counted twice

    def test_what_is_bought_is_given_by_size_with_the_part_held_back(self):
        """The walk of 26 December 2026: 180 to buy beside sizes that added up to 150; the sizes of the 30 held back stood nowhere."""
        a = self.ask("split", **self.about(change=self.launch(), items=["TR2"]))
        rows = a["orders"]["TR2"]
        self.assertEqual({(r[0], r[1], r[3], r[6], r[7]) for r in rows}, {("TR2, Slate", "TR2", "2027-03-14", 50, "Shoes Co")})
        self.assertEqual((sum(r[5] for r in rows), sorted({r[4] for r in rows}), sum(q for *_k, q in a["buys"]["TR2"])), (18, ["10", "9"], 18))

    def test_the_supplier_is_the_buying_companys_own(self):
        for z in self.new.values():
            self.d.t["Item"][z]["item_defaults"].append({"company": "Bay", "default_warehouse": "", "default_supplier": "Maple Shoes"})
        self.assertEqual({r[7] for r in self.ask("split", **self.about(change=self.launch(), items=["TR2"]))["orders"]["TR2"]}, {"Shoes Co"})      # Ace's; the row that comes last is Bay's

    def test_a_month_with_no_budget_is_said_and_a_chain_with_none_hears_nothing(self):
        c = self.launch()
        self.assertEqual(self.beside(c), [])
        self.put(("Shoes", FEB, "1000"))
        self.assertEqual(self.beside(c)[0], "Shoes, March 2027: this change buys 900 USD, and there is no budget yet. Make one under Open to buy, in the menu.")
        self.put(("All Item Groups", MAR, "5000"))           # one above it is one
        self.assertEqual(self.beside(c)[0], "All Item Groups, March 2027: this change buys 900 USD. 5,000 is open. It fits: 4,100 stays open.")

    def test_a_size_with_no_buying_price_is_said_and_not_counted(self):
        self.put(("Shoes", MAR, "1000"))
        for n in [n for n, p in self.d.t["Item Price"].items() if p["price_list"] == "Buying"]:
            del self.d.t["Item Price"][n]
        self.assertEqual(self.beside(self.launch())[0], "TR2 has no buying price: the 18 it would buy are not counted. Put a price on the site's buying price list.")

    def test_each_company_buys_in_its_own_money(self):
        """A cluster over two countries: the page said its goods had no buying price, and asked for one that was there."""
        self.d.put("Company", "Bay", default_currency="EUR", lft=3, rgt=4)
        self.d.t["Warehouse"]["Pier 9"]["company"] = "Bay"
        self.put(("Shoes", MAR, "1000"))
        c = self.launch()
        self.assertEqual(self.beside(c)[0], "Shoes, March 2027: this change buys 600 USD. 1,000 is open. It fits: 400 stays open.")      # Ace's two stores

    def test_a_person_kept_to_some_stores_is_told_no_budget_of_the_chain(self):
        self.put(("Shoes", MAR, "1000"))
        c = self.launch()
        self.d.put("User Permission", "UP1", user=self.who, allow="Warehouse", for_value="Oak Street", applicable_for=None, hide_descendants=0)
        self.d.put("User Permission", "UP2", user=self.who, allow="Warehouse", for_value="Kiosk 7", applicable_for=None, hide_descendants=0)
        a = self.ask("beside", **self.about(change=c, buys=[["Ace", self.new["Slate", "9"], MAR, 18]]))
        self.assertEqual(a, {"state": "ok", "said": []})


class StillTest(Money):
    def test_what_can_still_be_bought_where_another_category_is_over(self):
        self.put(("Shoes", FEB, "1000"), ("Boots", FEB, "300"), ("Shoes", "2027-01", "50"))
        self.d.buy("BOOT", 10, 700, "2027-02-20")            # boots are 400 over, shoes 1,000 open: 600 in the total
        a = self.otb()
        self.assertEqual((a["totals"][1][4], a["totals"][1][10], a["totals"][0][10]), (600, 1000, None))      # a month that is over can buy nothing
        self.assertEqual([next(r for r in a["rows"] if r[0] == g)[3] for g in ("All Item Groups", "Shoes", "Boots")], [1350, 1050, 300])      # a row's months added up; one with no budget of its own, those under it


    def test_a_buy_that_is_planned_can_not_be_bought_twice(self):
        """The walk of 26 December 2026: with 22,850 of February's 27,545 approved and not ordered yet, the page still said 27,545 can be bought."""
        o = otb.Open(otb.Tree([{"name": n, "lft": a, "rgt": b} for n, a, b in (("All", 1, 6), ("Shoes", 2, 3), ("Boots", 4, 5))]), otb.Basis(FEB, {}, {("Boots", FEB): 700.0}, {}, [otb.Buy("C", "Shoes", FEB, 850.0, "S", 10)], "2027-02-12 06:00"), {("Shoes", FEB): 1000.0, ("Boots", FEB): 300.0}, D(2027, 2, 12))
        self.assertEqual((o.total(FEB).open, o.still(FEB)), (600, 150))

    def test_which_goods_an_order_still_owes(self):
        """She was told that an order was late, and not of what: the number was no link, and she has no orders in her menu."""
        ten = self.d.style("WELLY", ("9", "10"), ("Navy",), group="Boots")
        n = self.d.buy(ten["Navy", "10"], 6, 300, "2027-01-20", got=2)      # 4 of 6 still to come: 200
        self.d.t["Purchase Order"][n]["items"].append({**self.d.t["Purchase Order"][n]["items"][0], "name": f"{n}/9", "item_code": ten["Navy", "9"], "qty": 1, "stock_qty": 1, "received_qty": 0, "base_net_amount": 50})
        self.assertEqual([self.ask("otb_lines", "otb", company="Ace", category=g, month=FEB, order=n)["lines"] for g in ("Boots", "Shoes")], [[["WELLY", "Navy 9", "2027-01-20", 1, 50], ["WELLY", "Navy 10", "2027-01-20", 4, 200]], []])


class NothingTest(Out):
    def who_gets(self, name):
        return self.out("who", name=name)

    def due(self):
        return self.out("receipts", warehouse="Depot")["due"]

    def test_which_stores_get_nothing_and_why_before_it_is_sent(self):
        self.d.store("Far Quay")                             # in no cluster: it ranges none of it
        name = self.example()                                # 42 of size 10 among eight: the Airport has its share already
        self.set(name, store="Old Town", ticked=0)
        self.set(name, store="Riverside", gets=0)
        a = self.who_gets(name)
        got = {r[0]: r for r in a["rows"]}
        self.assertEqual({s: got[s][4] for s in ("Old Town", "Riverside", "Far Quay", "Pier Nine")}, {"Old Town": "You left it out", "Riverside": "You typed 0", "Far Quay": "None of these is in its range", "Pier Nine": ""})
        self.assertEqual({s: r[1] for s, r in got.items() if s in FLAGSHIP}, {s: g or 0 for s, g in self.gets(name).items()})
        self.assertIn("Old Town gets nothing: you left it out.", a["said"])
        self.assertIn("Riverside gets nothing: you typed 0.", a["said"])
        self.assertEqual(a["said"][-1][:9], "Far Quay,")     # those that range none of it stand last

    def test_the_words_of_each_reason(self):
        r = {"lines": 2, "ticked": 2, "typed": 0, "gets": 0, "has": 12, "coming": 0, "a_week": 3}
        self.assertEqual([send.nothing_why({**r, **more}) for more in ({}, {"coming": 4}, {"has": 0}, {"a_week": 0}, {"ticked": 0, "note": "Joins on 1 Mar 2027"}, {"gets": 5})],
                         ["It has 12: the others have less for what they sell", "It has 16 with what is coming: the others have less for what they sell", "Too few to go round: the others sell more", "It sold none of this in the days looked at", "Joins on 1 Mar 2027", ""])
        self.assertEqual(send.nothing_said([("Boone", "It has 12: " + send.MORE), ("Beaufort", "It has 16 with what is coming: " + send.MORE), ("Hickory", send.LEFT_OUT), ("Far Quay", send.NOT_RANGED), ("Asheville", ""), ("Pier", "Joins on 1 Mar 2027")]),
                         ["Pier gets nothing: joins on 1 Mar 2027.", "Hickory gets nothing: you left it out.", "Beaufort, Boone get nothing: for what they sell, they have more already than the others.", "Far Quay gets nothing: none of these is in its range."])

    def test_an_item_the_warehouse_has_none_of_is_said(self):
        self.range("SOCK", "Flagship")
        self.d.put("Bin", f"{self.ten}@Depot", item_code=self.ten, warehouse="Depot", actual_qty=42, ordered_qty=0, indented_qty=0)
        self.d.put("Bin", f"{self.nine}@Depot", item_code=self.nine, warehouse="Depot", actual_qty=0, ordered_qty=0, indented_qty=0)
        a = self.out("goods", warehouse="Depot", receipt="", group="Shoes")
        self.assertEqual((a["none"], [(g[0], g[5], g[7:]) for g in a["goods"]]), ([["SOCK", 8]], [("TR2", 42, ["9"])]))      # eight stores range the sock; of the runner no size 9
        self.assertEqual(self.out("goods", warehouse="Depot", receipt="PR-1")["none"], [])

    def test_the_day_the_rest_goes_out_stands_on_the_delivery_and_is_said_when_it_comes(self):
        name = self.example()
        self.set(name, set={"send_percent": 50})
        self.out("set", name=name, items=[], rest_on="2027-02-20")
        self.assertEqual(self.out("send", name=name)["sent"], 1)
        self.assertEqual(self.out("show", name=name)["doc"]["rest_on"], "2027-02-20")
        self.assertIn("; the rest on 20 Feb 2027", next(r for r in self.out("show", name=name)["open"] if r[0] == name)[4])
        self.assertEqual(self.out("receipts", warehouse="Depot")["receipts"][0][4:], [1, "", "20 Feb 2027"])
        self.assertEqual(self.due(), [])
        self.out("set", name=name, items=[], rest_on=TODAY.isoformat())      # moved after it was sent: it is her note
        left = 58 - sum(self.gets(name).values())            # 42 and 16 came; the nines were not in it
        self.assertEqual(self.due(), [f"{self.a(name)['allocation_title']}: the rest was to go out on 12 Feb 2027. {left:g} of receipt PR-1 are still at Depot: pick it below to send them."])
        self.out("set", name=name, items=[], rest_on="")
        self.assertEqual((self.a(name)["rest_on"], self.due()), (None, []))

    def test_a_rest_held_for_weeks_can_still_be_picked(self):
        """Forty days on the receipt has left the list of the last thirty, and the page says to pick it."""
        self.d.t["Purchase Receipt"]["PR-1"]["posting_date"] = ago(40)
        self.assertEqual(self.out("receipts", warehouse="Depot")["receipts"], [])
        name = self.example()
        self.set(name, set={"send_percent": 50})
        self.out("set", name=name, items=[], rest_on=TODAY.isoformat())
        self.out("send", name=name)
        self.assertEqual((len(self.due()), [r[0] for r in self.out("receipts", warehouse="Depot")["receipts"]]), (1, ["PR-1"]))
        # a top-up for one store before the day, with no day of its own, takes the first one's away from nobody
        part = self.begin([self.nine])
        self.work(part)
        self.set(part, self.nine, set={"send_percent": 25})
        self.out("send", name=part)
        self.assertEqual((len(self.due()), [r[0] for r in self.out("receipts", warehouse="Depot")["receipts"]]), (1, ["PR-1"]))

    def test_a_part_held_back_and_then_sent_has_no_day(self):
        for i in (self.ten, self.nine):
            self.d.put("Bin", f"{i}@Depot", item_code=i, warehouse="Depot", actual_qty=42, ordered_qty=0, indented_qty=0)
        name = self.example(receipt="")                      # what was there, not what a receipt brought
        self.set(name, set={"send_percent": 50})
        self.out("set", name=name, items=[], rest_on="2027-02-20")
        self.set(name, set={"send_percent": 100, "most": 0})
        self.out("send", name=name)
        self.assertIsNone(self.a(name)["rest_on"])           # nobody is mailed of a rest there is not

    def test_the_rest_sent_before_its_day_takes_the_day_with_it(self):
        """Else every planner and buyer is mailed on the 20th of goods that went on the 12th, and the delivery stands as not carried out."""
        name = self.example()
        self.set(name, set={"send_percent": 50})
        self.out("set", name=name, items=[], rest_on="2027-02-20")
        self.out("send", name=name)
        self.d.t["Purchase Receipt"]["PR-1"]["items"].append({**self.d.t["Purchase Receipt"]["PR-1"]["items"][0], "name": "PR-1/9", "item_code": "FREIGHT"})      # a delivery charge is nothing to send
        self.d.item("FREIGHT", is_stock_item=0)
        rest = self.begin([self.ten])
        self.work(rest)
        self.out("send", name=rest)
        self.assertEqual(self.a(name)["rest_on"], "2027-02-20")      # the nines are still there
        nines = self.begin([self.nine])
        self.work(nines)
        self.set(nines, self.nine, set={"most": 0, "send_percent": 100})
        self.out("send", name=nines)
        self.assertEqual((self.a(name)["rest_on"], self.due()), (None, []))

    def test_a_receipt_whose_rest_is_due_is_listed_however_many_came_since(self):
        self.d.t["Purchase Receipt"]["PR-1"]["posting_date"] = ago(25)
        for k in range(205):
            self.d.brought(f"PX-{k}", "Depot", (self.ten, 1))
        name = self.example()
        self.set(name, set={"send_percent": 50})
        self.out("set", name=name, items=[], rest_on=TODAY.isoformat())
        self.out("send", name=name)
        a = self.out("receipts", warehouse="Depot")
        self.assertEqual((a["receipts"][-1][0], len(a["receipts"]), len(a["due"])), ("PR-1", 201, 1))      # in its place by its day, after the newest
        self.assertEqual(self.out("receipts", warehouse="Oak Street")["due"], [])      # it is not there to be picked

    def test_the_rest_sent_out_is_due_no_more(self):
        name = self.example()
        self.set(name, set={"send_percent": 50})
        self.out("set", name=name, items=[], rest_on=ago(1))
        self.out("send", name=name)
        self.assertEqual(len(self.due()), 1)
        part = self.begin([self.nine])                       # a part of the rest, and the day moved for what is left: the first delivery's day has had its say
        self.work(part)
        self.out("send", name=part)
        self.out("set", name=part, items=[], rest_on="2027-02-20")
        self.assertEqual(self.due(), [])
        self.out("set", name=part, items=[], rest_on=TODAY.isoformat())
        self.assertEqual(len(self.due()), 1)
        rest = self.begin([self.ten])
        self.work(rest)
        self.out("send", name=rest)
        self.assertEqual(self.due(), [])


class StylesTest(Trading):
    """Last week at Oak Street: SHOE 900 for 9 against 1,000 for 10 a year ago."""

    def setUp(self):
        super().setUp()
        self.trail = self.d.style("TRAIL", ("9", "10"), ("Slate",))
        nine, ten = self.trail["Slate", "9"], self.trail["Slate", "10"]
        self.d.rang(nine, 80, 1, LAST)
        self.d.rang(ten, 400, 5, YEAR_AGO)
        self.d.rang(ten, 9000, 90, YEAR_AGO, till="Mill 1", store="Mill Road")      # another store's
        self.d.billed(ten, 70, 1, LAST)                      # beside the tills
        self.d.billed(ten, 7000, 70, LAST, store="Mill Road")
        self.d.rang(ten, 5000, 50, "2027-01-27")             # another week
        self.d.worth(nine, 120, units=3)
        self.d.worth(ten, 0, units=0)

    def styles(self, **more):
        return self.where(category="Shoes", store="Oak Street", **more)

    def test_the_styles_and_sizes_behind_a_stores_category(self):
        a = self.styles()
        # TRAIL 80 + 70 for 2 against 400 for 5: 250 less; SHOE 100 less. Size 10 is out
        self.assertEqual([[r[1], r[2], r[3]] for r in a["styles"]], [["TRAIL", [150, 2, 400, 5, 3], "Slate 10"], ["SHOE", [900, 9, 1000, 10, 40], ""]])
        self.assertEqual((a["styles"][0][4], a["styles"][1][4]), ([["Slate 9", [80, 1, 0, 0, 3]], ["Slate 10", [70, 1, 400, 5, 0]]], []))
        self.assertEqual(a["said"], "Oak Street sold 350 less than last year in Shoes. Most of it: TRAIL, 250 less and SHOE, 100 less.")
        week = next(r for r in self.where(store="Oak Street")["rows"] if r[0] == "Shoes")[2]
        self.assertEqual([sum(r[2][k] for r in a["styles"]) for k in range(4)], week[:4])      # they add up to the store's own line

    def test_a_style_that_left_its_range_says_so_and_one_long_gone_is_left_out(self):
        self.d.item("OLD")
        self.d.worth("OLD", 0, units=0)
        self.d.insert(rng.RANGE, {"item": "SHOE", "color": "", "cluster": "", "store": "Oak Street", "in_range": 1, "from_date": ago(90), "to_date": None, "stop_on": None, "pair_key": "k"})
        self.assertEqual([(r[0], r[5]) for r in self.styles()["styles"]], [("TRAIL", "Not in its range now"), ("SHOE", "")])

    def test_a_color_that_is_gone_from_the_store_is_no_size_that_ran_out(self):
        red = self.d.style("TRAIL2", ("9",), ("Slate", "Red"))
        self.d.rang(red["Slate", "9"], 100, 1, LAST)
        self.d.worth(red["Slate", "9"], 40, units=1)
        self.d.worth(red["Red", "9"], 0, units=0)            # last year's color: its empty shelf is still on record
        self.assertEqual(next(r[3:5] for r in self.styles()["styles"] if r[0] == "TRAIL2"), ["", [["Slate 9", [100, 1, 0, 0, 1]]]])

    def test_a_store_with_no_last_year_is_not_said_to_have_gained(self):
        self.d.till("Pier 1", "Pier 9")
        self.d.rang("SHOE", 700, 7, LAST, till="Pier 1", store="Pier 9")
        self.assertEqual(self.where(category="Shoes", store="Pier 9")["said"], "Pier 9 sold nothing of Shoes in these weeks last year.")
        for k in [k for k, x in self.d.t["POS Invoice"].items() if x["posting_date"] < "2027-01-01"]:
            del self.d.t["POS Invoice"][k]
        self.wk(fresh=1)
        self.assertEqual(self.where(category="Shoes", store="Oak Street")["said"], "")      # a chain in its first year: iVendNext holds no last year to say that of

    def test_what_is_late_from_the_suppliers_stands_beside_what_is_missing(self):
        """Roanoke's nines were on an order eleven days late, and the page that missed them did not say so."""
        self.d.buy("SHOE", 10, 500, "2027-02-01", got=4)
        self.d.buy("SHOE", 10, 500, "2027-02-20")            # not due yet
        self.d.buy("SHOE", 10, 500, "2026-01-20")            # a year old: nobody closed it
        self.wk(fresh=1)
        self.assertEqual(self.styles()["late"], "6 units of Shoes are late from your suppliers, for the whole chain, since 1 Feb 2027: press Late on Open to buy to see which.")
        self.d.buy("SHOE", 1, 50, "2027-01-20")              # before the first month with a budget: Late does not count it
        self.wk(fresh=1)
        self.assertEqual(self.styles()["late"], "7 units of Shoes are late from your suppliers, for the whole chain, since 20 Jan 2027.")

    def test_nothing_is_kept_and_a_reader_may_ask(self):
        self.wk()
        self.d.calls.clear()
        self.styles()
        self.assertEqual({c[0] for c in self.d.calls} & {"insert", "update", "delete", "insert_many"}, set())
        self.assertEqual(self.ask("otb_where", "otb", company="Ace", category="Shoes", store="Nowhere")["state"], "refused")

    def test_four_weeks_are_read_as_one(self):
        self.assertEqual(next(r[2][:2] for r in self.styles(span="4")["styles"] if r[0] == "TRAIL"), [5150, 52])      # with the week of 24 January


class HeldTest(Worth):
    """*ABC classes* lists the range lines that have a class. Runners, hats and caps are shoes; the boots were never read."""

    def held(self):
        rows = [r for r in self.d.all(rng.RANGE, in_range=1) if r.get("class_here")]
        return [(r["item"], r["class_here"]) for r in sorted(rows, key=lambda r: r["class_place"])]

    def test_one_reading_of_everything_is_a_class_for_each_department(self):
        """The walk of 26 December 2026: *that list for every department* came out as one list, with the whole chain's best sellers on top and the classes read before written over."""
        self.d.item("BOOT", group="Boots")
        self.d.sold("BOOT", "Oak Street", 1, stock=3)
        self.d.rang("BOOT", 5, 1, "2027-01-10", cost=2)
        for i in ("RUN", "HAT", "BOOT"):
            self.range(i)
        self.d.t[rng.READING].clear()
        self.read(group="All Item Groups")
        self.worth(group="All Item Groups")
        self.run_pass()
        # the boots sold 5 of 1,561 in the chain: C among everything, A among the boots
        self.assertEqual([(r["classed_in"], r["item"], r["class_here"]) for r in sorted((r for r in self.d.all(rng.RANGE, in_range=1)), key=lambda r: r["class_place"])], [("Boots", "BOOT", "A"), ("Shoes", "RUN", "A"), ("Shoes", "HAT", "C")])

    def test_a_class_written_before_has_its_place_after_the_update(self):
        a, b = self.range("RUN", class_here="B", classed_in="Shoes", sales_value=10), self.range("HAT", class_here="A", classed_in="Shoes", sales_value=90)
        self.run_pass()
        self.assertEqual([self.d.t[rng.RANGE][n]["class_place"] for n in (b, a)], ["1 Shoes 00000", "1 Shoes 00001"])
        self.worth()
        self.run_pass()
        for n in (a, b):                                     # as 0.11.0 left them: no place, and nothing of the chain
            self.d.update(rng.RANGE, n, {"class_place": "", "sales_in_chain": 0})
        self.run_pass()
        self.run_pass()
        self.assertEqual([self.d.t[rng.RANGE][n]["sales_in_chain"] for n in (a, b)], [1920, 20])

    def test_a_department_none_of_whose_categories_is_read_says_so_once(self):
        """Two hundred categories nobody has read are no two hundred lines before the first class."""
        self.d.t["Item Group"]["Boots"].update(lft=10, rgt=20)
        self.d.put("Item Group", "Rain", lft=11, rgt=12)
        self.d.put("Item Group", "Snow", lft=13, rgt=14)
        self.d.t["Item Group"]["All Item Groups"]["rgt"] = 99
        for i, g in (("WELLY", "Rain"), ("PAC", "Snow")):
            self.d.item(i, group=g)
            self.range(i)
        self.run_pass()
        self.assertEqual([(r["classed_in"], r["class_here"]) for r in self.d.all(rng.RANGE, in_range=1) if r.get("class_here")], [("Boots", worth.NOT_READ)])
        n = next(k for k, r in self.d.t[rng.RANGE].items() if r["item"] == "PAC")
        self.d.update(rng.RANGE, n, {"class_here": "A", "classed_in": "Snow", "sales_value": 5})
        self.run_pass()
        self.assertEqual({(r["classed_in"], r["class_here"]) for r in self.d.all(rng.RANGE, in_range=1) if r.get("class_here")}, {("Rain", worth.NOT_READ), ("Snow", "A")})

    def test_a_category_nobody_has_read_says_so_once_and_first(self):
        self.d.item("BOOT", group="Boots")
        self.d.item("WADER", group="Boots")
        for i in ("RUN", "HAT", "BOOT", "WADER"):
            self.range(i)
        self.run_pass()
        self.assertEqual(self.held(), [("BOOT", worth.NOT_READ), ("RUN", worth.NOT_READ)])      # a line for each category, not for each item
        self.worth()
        self.run_pass()
        self.assertEqual(self.held(), [("BOOT", worth.NOT_READ), ("RUN", "A"), ("HAT", "C")])      # the shoes were read: what sold most in them first
        self.d.calls.clear()
        self.run_pass()
        self.assertEqual([c for c in self.d.calls if c[0] == "update" and c[1] == rng.RANGE], [])

    def test_the_line_that_says_it_leaves_the_range_and_another_takes_it_over(self):
        self.d.item("BOOT", group="Boots")
        self.d.item("WADER", group="Boots")
        first, second = self.range("BOOT"), self.range("WADER")
        self.run_pass()
        self.d.update(rng.RANGE, first, {"in_range": 0})
        self.run_pass()
        self.assertEqual([self.d.t[rng.RANGE][n]["class_here"] for n in (first, second)], ["", worth.NOT_READ])


if __name__ == "__main__":
    unittest.main()
