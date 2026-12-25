"""S70 0.8, the check before an offer's first day: the pure sums (``offer.py``), then the press through the real service against a
stand-in site. The prices in ``TILL`` are what the till itself charged for each kind of offer (its own preview, 25 December
2026), so a change here is checked against the till, never against this file alone.

    python3 -m unittest discover -s samples/s70_supplier_funding/tests -p 'test_*.py'
"""

import copy
import datetime
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import offer  # noqa: E402
import spf  # noqa: E402
from test_service import CONF, NOW, Clock, body_for, signed  # noqa: E402

A, B, C = "Gateway - R1", "Sandton - R1", "Rosebank - R1"
OWN = {"basis": spf.OWN, "rate": 0.0, "cap": 0.0}
D = datetime.date


def side(key="", qty=1, kind="Item", pct=0, amount=0, must=1, uom="Nos", bill=0):
    return {"source_type": kind if key else "", "source_key": key, "quantity": qty, "is_mandatory": must, "amount": bill,
            "discount_type": "Amount" if amount else "Percent", "discount": amount or pct, "uom": uom if kind == "Item" and key else ""}


ANY = side(must=0)
G = "Snacks"


def master(buy, get, fixed=None, out=()):
    return {"promotion_type": "Fixed Price" if fixed else "Bonus Buys", "get_item_at_fixed_price": fixed or 0, "table_buy_items": buy,
            "table_get_items": get, "table_promotion_exclusion_list": [{"source_type": k, "source": v} for k, v in out]}


# (the offer, the item, a deal's units in stock units, what the till charged for them). List: X 100, Y 60, Z 40 (in the group)
TILL = {
    "20% off each": (master([ANY], [side("X", pct=20, must=0)]), "X", 1, 80),
    "20% off two at a time": (master([ANY], [side("X", 2, pct=20, must=0)]), "X", 2, 160),
    "buy one, get one 20% off": (master([side("X")], [side("X", pct=20)]), "X", 2, 180),
    "20% on both sides: the Get row's alone": (master([side("X", pct=20)], [side("X", pct=20)]), "X", 2, 180),
    "an amount on both sides": (master([side("X", 2, amount=10)], [side("X", amount=10)]), "X", 3, 290),
    "three for two": (master([side("X", 2)], [side("X", pct=100)]), "X", 3, 200),
    "buy X, half off Y: X": (master([side("X")], [side("Y", pct=50)]), "X", 1, 100),
    "buy X, half off Y: Y": (master([side("X")], [side("Y", pct=50)]), "Y", 1, 30),
    "10% off X with Y at half: X": (master([side("X", pct=10)], [side("Y", pct=50)]), "X", 1, 90),
    "10.00 off two X with Y at half: X": (master([side("X", 2, amount=10)], [side("Y", pct=50)]), "X", 2, 190),
    "15.00 off each": (master([ANY], [side("X", amount=15, must=0)]), "X", 1, 85),
    "15.00 off three": (master([ANY], [side("X", 3, amount=15, must=0)]), "X", 3, 285),
    "three for 240.00": (master([ANY], [side("X", 3)], 240), "X", 3, 240),
    "buy three, three more for 240.00": (master([side("X", 3)], [side("X", 3)], 240), "X", 6, 540),
    "X and Y for 120.00: X": (master([ANY], [side("X"), side("Y")], 120), "X", 1, 75),
    "X and Y for 120.00: Y": (master([ANY], [side("X"), side("Y")], 120), "Y", 1, 45),
    "a fixed price on rows to choose from counts none": (master([ANY], [side("X", 2, must=0)], 120), "X", 2, 200),
    "two of the group for 70.00": (master([ANY], [side(G, 2, "Item Group")], 70), "Z", 2, 70),
    "a fixed price above the list": (master([ANY], [side(G, 2, "Item Group")], 100), "Z", 2, 80),
    "25% off the group": (master([ANY], [side(G, kind="Item Group", pct=25, must=0)]), "Z", 1, 30),
    "a group's own Buy row takes nothing off": (master([side(G, kind="Item Group", pct=25)], [side("Y", pct=100)]), "Z", 1, 40),
    "bought by amount": (master([side("X", 0, bill=150)], [side("X", pct=50)]), "X", 2, 150),
    "20% off a box of six": (master([ANY], [side("X", pct=20, must=0, uom="Box")]), "X", 6, 480),
    "two rows to choose from: the one that leaves the least": (master([ANY], [side("X", pct=10, must=0), side("X", pct=30, must=0)]), "X", 1, 70),
}
LIST = {"X": 100.0, "Y": 60.0, "Z": 40.0}


def deal(m, item, prices=LIST):
    return offer.deal_price(offer.offer_of(m), item, G if item == "Z" else "Other", lambda r: r.get("uom") or "Nos",
                            lambda i, u, q: prices.get(i) and prices[i] * (6 if u == "Box" else 1), lambda u: {"Nos": 1, "Box": 6}.get(u))


class Price(unittest.TestCase):
    def test_every_kind_of_offer_as_the_till_charged_it(self):
        for name, (m, item, units, paid) in TILL.items():
            now, there = deal(m, item)
            self.assertAlmostEqual(there * units, paid, 6, name)
            self.assertAlmostEqual(now, LIST[item], 6, name)

    def test_a_price_that_cannot_be_told_says_why(self):
        self.assertEqual(deal(master([ANY], [side("X"), side(G, kind="Item Group")], 120), "X"), offer.MIX)
        self.assertEqual(deal(master([ANY], [side("X"), side("Q")], 120), "X"), "No price for Q")
        self.assertEqual(deal(master([ANY], [side("Q", pct=5)]), "Q"), "No price")
        self.assertEqual(deal(master([ANY], [side("X", pct=5, uom="Crate")]), "X"), "No Crate among its units")

    def test_an_item_the_offer_leaves_out(self):
        o = offer.offer_of(master([ANY], [side(G, kind="Item Group", pct=5)], out=[("Item", "Z"), ("Item Group", "Toys")]))
        self.assertEqual([offer.left_out(o, *x) for x in (("Z", G), ("Q", "Toys"), ("Q", G))], [True, True, False])

    def test_the_list_price_as_the_till_picks_it(self):
        def row(rate, **kw):
            return {"price_list_rate": rate, "uom": "Nos", "packing_unit": 0, "valid_from": None, "valid_upto": None, **kw}
        on = lambda rows, qty=1, unit="Nos", day="2026-12-20": offer.price_on(rows, unit, qty, "Nos", 6.0 if unit == "Box" else 1.0, day)  # noqa: E731
        pack = [row(100), row(90, packing_unit=6, valid_from="2026-01-01")]
        self.assertEqual([on(pack), on(pack, 6), on(pack, 7), on(pack, 12)], [100, 90, 100, 90])
        self.assertIsNone(on([row(90, packing_unit=6)]))
        dated = [row(100, valid_from="2026-01-01"), row(110, valid_from="2026-12-20"), row(120, valid_from="2026-12-21")]
        self.assertEqual([on(dated, day=d) for d in ("2026-12-19", "2026-12-20", "2026-12-21")], [100, 110, 120])       # the offer's first day
        self.assertIsNone(on([row(100, valid_upto="2026-12-19")]))
        self.assertEqual([on([row(100)], unit="Box"), on([row(100), row(540, uom="Box")], unit="Box"), on([row(100, uom="")])], [600, 540, 100])


class Sums(unittest.TestCase):
    def test_the_days(self):
        self.assertEqual(offer.last_year(D(2027, 1, 8), D(2027, 1, 14)), (D(2026, 1, 9), D(2026, 1, 15)))
        self.assertEqual(D(2027, 1, 8).weekday(), D(2026, 1, 9).weekday())
        self.assertEqual(offer.lately(D(2027, 1, 8), D(2027, 1, 14), D(2026, 12, 25)), (D(2026, 12, 18), D(2026, 12, 24)))

    def test_the_share_before_tax_is_the_items_own(self):
        def r(item, store, net, gross, lines=1):
            return {"item": item, "store": store, "net": net, "gross": gross, "lines": lines}
        s = offer.shares_of([r("X", A, 80, 100), r("X", B, 100, 120), r("F", A, 100, 100)], [r("X", A, 50, 100), r("S", A, 50, 100), r("Q", A, 0, 0)])
        self.assertEqual([round(v, 6) for v in (s("X", A), s("X", B), s("S", A), s("F", B))], [0.8, 0.833333, 0.5, 1.0])
        self.assertIsNone(s("NEW", A))                              # they differ, so a new item's is not known
        self.assertAlmostEqual(offer.shares_of([r("X", A, 86.96, 100), r("Y", A, 869.57, 1000)])("NEW", A), 1 / 1.15, 9)

    def test_the_rate_behind_sums_rounded_to_the_cent(self):
        for net, gross, lines, rate in ((173.91, 200, 1, 0.15), (156.53, 180, 1, 0.15), (108.88, 118.54, 1, 0.08875), (47.62, 50, 1, 0.05), (8695.70, 10000, 100, 0.15),
                                        (100, 100, 3, 0), (99.99, 100, 1, 0), (92.17, 100.00, 1, 0.085)):
            self.assertAlmostEqual(offer.share_of(net, gross, lines), 1 / (1 + rate), 9, (net, gross))
        self.assertAlmostEqual(offer.share_of(0.01, 0.02, 1), 0.5, 2)          # nothing to tell a rate by
        self.assertIsNone(offer.shares_of([])("X", A))

    def test_below_cost_to_the_cent(self):
        self.assertEqual([offer.below(p, 60) for p in (59.99, 60, 60.01, 59.996)], [True, False, False, False])
        self.assertEqual([offer.below(0.030, 0.034), offer.below(0.034, 0.034)], [True, False])

    def test_the_units_that_earn_the_same(self):
        n = lambda *a: offer.needed_of(*a)[1]  # noqa: E731
        self.assertEqual(n(100, 1000, 400, spf.OWN, 0, 0), "250 units (+150%)")
        self.assertEqual(n(100, 1000, 300, spf.OWN, 0, 0), "334 units (+234%)")                 # 333.3 is not a unit
        self.assertEqual(n(100, 1000, 400, spf.PER_UNIT, 400, 0), "125 units (+25%)")           # 10 now, 4 + 4 a unit
        self.assertEqual(n(100, 1000, 400, spf.PER_UNIT, 400, 450), "138 units (+38%)")         # 112.5 units reach the cap: (1000 - 450) / 4
        self.assertEqual(n(100, 1000, 400, spf.FIXED, 600, 0), "100 units (+0%)")
        self.assertEqual(n(100, 1000, 400, spf.FIXED, 1200, 0), "None: the supplier's money covers it")
        self.assertEqual(n(100, 1000, -50, spf.OWN, 0, 0), "No number of units: each one sold loses money")
        self.assertEqual(n(100, 1000, -50, spf.PER_UNIT, 150, 100), "No number of units: each one sold loses money")    # past the cap
        self.assertEqual((n(100, 0, 5, spf.OWN, 0, 0), n(0, 0, 0, spf.OWN, 0, 0)), ("These units earn nothing now", ""))


def price(rate, item="X", **kw):
    return {"item_code": item, "price_list_rate": rate, "uom": "Nos", "packing_unit": 0, "currency": "KES", **kw}


def check(m=None, terms=OWN, items=("X",), stores=(A, B), sold=None, stock=None, costs=None, like=None, prices=None, lists=None, share=None, mine=None):
    rows = {i: {"name": i, "item_name": f"{i} name", "stock_uom": "Nos", "is_stock_item": 1, "item_group": "Other"} for i in items}
    return offer.check_of(offer.offer_of(m or master([ANY], [side("X", pct=20, must=0)])), terms, rows, list(stores),
                          prices or {("Retail", i): [price(LIST.get(i, 100), i)] for i in items}, lists or dict.fromkeys(stores, "Retail"), {},
                          share or (lambda i, s: 0.8), costs or {(i, ""): 50 for i in items}, stock or {}, sold or {}, like, "2026-12-20", "KES", mine)


class Check(unittest.TestCase):
    def test_the_margins_and_the_units_needed_by_hand(self):
        # list 100, 80 before tax, cost 50: earns 30 a unit now; 20% off: 64, earns 14. 10 units: 300 and 140; 300 / 14 = 21.4
        c = check(sold={("X", A): 6, ("X", B): 4}, stock={("X", A): (6, 0), ("X", B): (1, 2)})
        self.assertEqual((c["check_units"], c["check_margin_now"], c["check_margin_offer"], c["check_needed"]), (10, 300, 140, "22 units (+120%)"))
        (x,) = c["check_items"]
        self.assertEqual([x[k] for k in ("price_now", "price_offer", "cost", "margin_now", "margin_offer", "units_before", "look")], [80, 64, 50, 30, 14, 10, "Short at 1 of 2 stores"])
        self.assertEqual([(s["store"], s["units_before"], s["on_hand"], s["on_order"], s["short"], s["short_items"]) for s in c["check_stores"]],
                         [(B, 4, 1, 2, 1, "X (1)"), (A, 6, 6, 0, 0, "")])
        self.assertEqual((c["check_below"], c["check_left_out"], c["check_short"]), (0, 0, 1))

    def test_the_suppliers_money_is_in_the_margin_up_to_its_cap(self):
        sold, per = {("X", A): 10}, {"basis": spf.PER_UNIT, "rate": 4.0, "cap": 0.0}
        self.assertEqual(check(terms=per, sold=sold)["check_margin_offer"], 180)                            # 140 + 10 x 4
        self.assertEqual(check(terms={**per, "cap": 25.0}, sold=sold)["check_margin_offer"], 165)
        self.assertEqual(check(terms={"basis": spf.SHARE, "rate": 50.0, "cap": 0.0}, sold=sold)["check_margin_offer"], 240)      # half of 20.00 a unit
        self.assertEqual(check(terms={"basis": spf.FIXED, "rate": 90.0, "cap": 0.0}, sold=sold)["check_margin_offer"], 230)

    def test_an_item_below_cost_by_name_and_one_a_cent_above(self):
        m = master([ANY], [side("X", pct=20, must=0), side("Y", pct=20, must=0)])
        c = check(m, items=("X", "Y"), costs={("X", ""): 64.01, ("Y", ""): 38.39}, sold={("Y", A): 3})
        self.assertEqual([(x["item"], x["look"].split(".")[0]) for x in c["check_items"]], [("X", "Below cost"), ("Y", "Short")])     # Y: 60 x 0.8 x 0.8 = 38.40
        self.assertEqual((c["check_below"], c["_"]["under"]), (1, ["X name"]))
        c = check(terms={"basis": spf.PER_UNIT, "rate": 1.0, "cap": 0.0}, costs={("X", ""): 64.5})
        self.assertTrue(c["check_items"][0]["look"].startswith("Below cost, covered by the supplier"))

    def test_where_stores_differ_the_line_is_the_store_that_earns_the_least(self):
        c = check(costs={("X", A): 50, ("X", B): 70}, sold={("X", A): 1, ("X", B): 1})
        (x,) = c["check_items"]
        self.assertEqual((x["store"], x["cost"], x["margin_offer"], x["look"]), (B, 70, -6, "Below cost at 1 of 2 stores. Short at every store"))
        self.assertEqual((c["check_margin_now"], c["check_margin_offer"]), (40, 8))         # 30 + 10, 14 - 6

    def test_an_item_with_no_cost_price_or_tax_is_left_out_and_named(self):
        for kw, why in (({"costs": {("Q", ""): 1}}, "No cost"), ({"prices": {("x", "x"): []}}, "No price on Retail"), ({"lists": {A: ""}}, "No price list"),
                        ({"share": lambda i, s: None}, offer.NO_TAX), ({"prices": {("Retail", "X"): [price(100, currency="USD")]}}, "No price on Retail")):
            c = check(sold={("X", A): 5}, stock={("X", A): (9, 0)}, stores=(A,), **kw)
            self.assertEqual((c["check_items"][0]["look"], c["check_left_out"], c["check_margin_now"], c["check_needed"]), (why, 1, 0, ""), why)

    def test_an_item_with_no_cost_still_shows_its_prices(self):
        x = check(costs={("Q", ""): 1})["check_items"][0]
        self.assertEqual((x["price_now"], x["price_offer"], x["cost"], x["margin_now"], x["currency"]), (80, 64, 0, 0, "KES"))

    def test_no_stock_and_goods_the_site_keeps_no_stock_of(self):
        c = check(sold={("X", A): 3}, stock={("X", A): (9, 0)})
        self.assertEqual([(s["store"], s["short"], s["short_items"]) for s in c["check_stores"]], [(B, 1, "None of these items is in stock"), (A, 0, "")])
        self.assertEqual(check()["check_items"][0]["look"], "No stock")                      # nowhere, and never sold
        self.assertEqual(check(stores=(A,), sold={("X", A): 3}, stock={("X", A): (-2, 0)})["check_stores"][0]["short_items"], "X (3)")

    def test_the_like_promotions_units_by_store(self):
        c = check(like={("X", A): 7, ("W", A): 2, ("X", C): 9})
        self.assertEqual({s["store"]: s["like_units"] for s in c["check_stores"]}, {A: 7, B: 0})

    def test_an_item_beside_the_fundings_own_is_priced_and_not_listed(self):
        c = check(master([ANY], [side("X"), side("Y")], 120), items=("X", "Y"), mine=["X"])
        self.assertEqual([(x["item"], round(x["price_offer"], 4)) for x in c["check_items"]], [("X", 60)])      # 75 of the 120, before tax

    def test_the_words(self):
        c = check(costs={("X", ""): 70}, sold={("X", A): 10}, stock={("X", A): (50, 0)}, stores=(A,))
        w = (D(2026, 1, 9), D(2026, 1, 15))
        self.assertEqual(offer.summary_of(c, w, True, ["P-JAN"], "KES"),
                         "1 of 1 items sells below cost: X name. On the 10 units of the same days last year you would earn -60.00 KES (-9%) in the offer "
                         "and 100.00 KES (12%) without it. To earn the same: no number of units: each one sold loses money. "
                         "Some of last year's units sold on another promotion: P-JAN.")
        self.assertEqual(offer.days_words(w, True), "The same weekdays last year, 2026-01-09 to 2026-01-15")
        self.assertIn("Nothing sold in these days last year or lately", offer.summary_of(check(), w, False, [], ""))


class Site:
    """The record API's answers to a check, by record type and the days asked for."""

    def __init__(self):
        self.funding = {"name": "SPF-1", "promotion": "P-X", "basis": spf.OWN, "items": [], "status": spf.OWN_STATUS, "check_units": 0.0, "promo_units": 0.0}
        self.like = {"name": "SPF-0", "promotion": "P-OLD", "basis": spf.OWN, "items": []}
        at = {"has_valid_date": 1, "active": 1, "table_applicable_source": [{"source_type": "Warehouse", "source": s} for s in (A, B)]}
        self.masters = {"P-X": {"name": "P-X", "description": "X week", "start_date": "2026-12-18", "end_date": "2026-12-24", **at, **master([ANY], [side("X", pct=20, must=0)])},
                        "P-OLD": {"name": "P-OLD", "description": "X in May", "start_date": "2026-05-01", "end_date": "2026-05-07", **at, **master([ANY], [side("X", pct=10, must=0)])}}
        self.sold = {"2025-12-19": [{"item": "X", "store": A, "units": 6}, {"item": "X", "store": B, "units": 4}],
                     "2026-12-03": [{"item": "X", "store": A, "units": 2}], "2026-05-01": [{"item": "X", "store": A, "units": 7}]}
        self.online = {}
        self.changes, self.lines_of, self.cancels, self.till_orders, self.on_offer = [], [], [], [], []
        self.bins = [{"item_code": "X", "warehouse": A, "valuation_rate": 50, "actual_qty": 6, "ordered_qty": 0},
                     {"item_code": "X", "warehouse": B, "valuation_rate": 50, "actual_qty": 0, "ordered_qty": 0}]
        self.taxes = [{"item": "X", "store": A, "plist": "Retail", "net": 80, "gross": 100}]
        self.sample = []
        self.homes = {A: "Retail", B: "Retail"}
        self.prices = [price(100)]
        self.items = [{"name": "X", "item_group": "Other", "item_name": "X name", "stock_uom": "Nos", "is_stock_item": 1, "valuation_rate": 0}]
        self.calls, self.writes = [], []

    def doc(self, doctype, name, timeout=None):
        self.calls.append((doctype, name))
        if doctype == "System Settings":
            return {"time_zone": "Africa/Nairobi"}
        found = {spf.FUNDING: {"SPF-1": self.funding, "SPF-0": self.like}, app.MASTER: self.masters}[doctype].get(name)
        if not found:
            raise app.TenantError("not found", 404)
        return copy.deepcopy(found)

    def rows(self, doctype, fields, filters, timeout=None, group_by="", most=0):
        text, day = json.dumps(fields), next((f[2] for f in filters if f[:2] == ["posting_date", ">="]), "")
        self.calls.append((doctype, text, json.dumps(filters), most))
        got = {"Company": [{"name": "Demo", "default_currency": "KES"}], "Bin": self.bins, "Item Price": self.prices, app.MASTER: [],
               "Warehouse": [{"name": s, app.STORE_LIST: p} for s, p in self.homes.items()]}.get(doctype)
        if got is not None:
            return copy.deepcopy(got)
        if doctype == "Item":
            return [{"name": "X", "uom": "Box", "size": 6}] if "conversion_factor" in text else copy.deepcopy(self.items)
        if doctype == "Sales Invoice":
            return copy.deepcopy(self.online.get(day, []))
        if " as previous" in text:
            return copy.deepcopy([c for c in self.changes if day <= c["day"]])
        if app.TILL_ORDER in text:
            return copy.deepcopy(self.till_orders)
        if "return_against as sale" in text:
            return copy.deepcopy(self.cancels)
        if " as list_rate" in text:
            return copy.deepcopy([x for x in self.lines_of if x["parent"] in next(f[2] for f in filters if f[0] == "name")])
        if " as gross" in text:
            return copy.deepcopy(self.sample if most else self.taxes)
        if " as promotion" in text:
            return copy.deepcopy(self.on_offer)
        if " as units" in text:
            return copy.deepcopy(self.sold.get(day, []))
        raise AssertionError(f"the stand-in does not know {doctype} {text}")

    def update(self, doctype, name, body, timeout=None):
        self.writes.append(copy.deepcopy(body))
        self.funding.update(copy.deepcopy(body))
        return self.funding


class Press(unittest.TestCase):
    def setUp(self):
        spf.use_prefix("PP SPF")
        self.site = Site()
        self.svc = app.Service(CONF, tenant=self.site, now=lambda: NOW, clock=Clock())      # 10 December 2026

    def press(self):
        raw = body_for("SPF-1")
        code, body, _ = self.svc.handle("POST", "/spf/work", signed(raw), raw)
        return code, json.loads(body)["message"]["body"]

    def test_c1_before_the_first_day_the_press_checks_the_offer(self):
        code, says = self.press()
        f = self.site.funding
        self.assertEqual((code, f["check_units"], f["check_margin_now"], f["check_margin_offer"], f["check_needed"]), (200, 10, 300, 140, "22 units (+120%)"))
        self.assertTrue(says.startswith("Checked: it starts 2026-12-18. On the 10 units of the same days last year you would earn 140.00 KES (22%)"), says)
        self.assertEqual((f["check_days"], f["lift_words"], f["units"], f["checked_at"]), ("The same weekdays last year, 2025-12-19 to 2025-12-25", "Not started", 0, f["worked_out_at"]))
        self.assertTrue(f["summary"].startswith("It starts 2026-12-18: nothing has sold on it yet."))
        self.assertEqual([(s["store"], s["short_items"]) for s in f["check_stores"]], [(B, "X (4)"), (A, "")])
        self.assertIn("None is named", f["check_like"])
        self.assertNotIn("Press Work out again", says)

    def test_c2_pressed_again_nothing_is_written(self):
        self.press()
        _code, says = self.press()
        self.assertEqual(len(self.site.writes), 1)
        self.assertTrue(says.startswith("No change"), says)
        self.site.bins[0]["actual_qty"] = 7                                       # one more at a store: only its line in the table moves
        self.press()
        self.assertEqual((len(self.site.writes), [x["on_hand"] for x in self.site.funding["check_stores"]]), (2, [0, 7]))

    def test_c3_a_site_not_yet_updated_is_answered_as_before_and_no_price_is_read(self):
        del self.site.funding["check_units"]
        _code, says = self.press()
        self.assertTrue(says.startswith("Worked out. 0.00 units sold (0.00 on the promotion)"), says)
        self.assertFalse([c for c in self.site.calls if c[0] == "Item Price"])
        self.assertFalse([k for w in self.site.writes for k in w if k.startswith("check")])
        self.assertEqual(self.site.funding["lift_words"], spf.NOTHING_BEFORE)

    def test_c4_from_the_first_day_on_the_check_stays_as_it_was(self):
        self.press()
        self.site.masters["P-X"]["start_date"] = "2026-12-10"
        self.svc.sold = lambda *a: dict(app.NONE_SOLD)
        self.press()
        self.assertFalse([k for k in self.site.writes[-1] if k.startswith("check")])
        self.assertEqual(self.site.funding["check_units"], 10)

    def test_c5_nothing_sold_a_year_ago_the_last_days_instead(self):
        del self.site.sold["2025-12-19"]
        _code, says = self.press()
        f = self.site.funding
        self.assertEqual((f["check_units"], f["check_days"]), (2, "Nothing sold in these days last year: the last days instead, 2026-12-03 to 2026-12-09"))
        self.assertIn("On the 2 units of the last days", says)

    def test_c6_another_promotion_ran_then(self):
        self.site.on_offer = [{"promotion": "P-XMAS"}, {"promotion": "P-X"}]
        self.press()
        self.assertTrue(self.site.funding["check_summary"].endswith("sold on another promotion: P-XMAS."))

    def test_c7_the_last_like_promotion_by_store(self):
        self.site.funding["like_funding"] = "SPF-0"
        self.press()
        f = self.site.funding
        self.assertEqual({s["store"]: s["like_units"] for s in f["check_stores"]}, {A: 7, B: 0})
        self.assertEqual(f["check_like"], "X in May: 2026-05-01 to 2026-05-07, 7 days")
        self.site.masters["P-OLD"].update(start_date="2026-12-20", end_date="2026-12-21")
        self.press()
        self.assertEqual(self.site.funding["check_like"], "P-OLD: it has not run")

    def test_c8_an_order_a_year_ago_counts_once(self):
        # 2 ordered on the 20th and changed to 3 on the 21st: the sums hold both, 5; another placed then and canceled whole, 1
        row = {"idx": 1, "is_return": 0, "item": "X", "store": A, "sales": 0, "rate": 90, "list_rate": 100}
        self.site.sold["2025-12-19"] = [{"item": "X", "store": A, "units": 6}]
        self.site.changes = [{"name": "O-2", "previous": "O-1", "day": "2025-12-21"}]
        self.site.cancels = [{"name": "R-3", "sale": "O-3", "item": "X", "units": -1}]
        self.site.lines_of = [{**row, "parent": "O-1", "day": "2025-12-20", "qty": 2}, {**row, "parent": "O-2", "day": "2025-12-21", "qty": 3},
                              {**row, "parent": "O-3", "day": "2025-12-20", "qty": 1}, {**row, "parent": "R-3", "day": "2026-01-20", "qty": -1, "is_return": 1}]
        self.press()
        self.assertEqual(self.site.funding["check_units"], 3)
        asked = [json.loads(c[2]) for c in self.site.calls if c[0] == app.TILL and " as previous" in c[1]]
        self.assertIn([["posting_date", ">=", "2025-12-19"], ["posting_date", "<=", "2026-03-25"]], [f[-2:] for f in asked])

    def test_c9_an_online_order_counts_and_the_invoice_of_a_tills_order_does_not(self):
        self.site.online["2025-12-19"] = [{"item": "X", "store": A, "units": 5, "sales_order": "SO-1"}, {"item": "X", "store": A, "units": 2, "sales_order": "SO-2"}]
        self.site.till_orders = [{"sales_order": "SO-1"}]
        self.press()
        self.assertEqual(self.site.funding["check_units"], 12)

    def test_c10_only_prices_for_everyone_and_sales_with_no_discount_on_the_whole(self):
        self.press()
        (ask,) = [json.loads(c[2]) for c in self.site.calls if c[0] == "Item Price"]
        self.assertEqual(ask, [["price_list", "=", "Retail"], ["item_code", "in", ["X"]], *app.GENERAL])
        self.assertIn("packing_unit", app.PRICE_FIELDS)
        for c in [c for c in self.site.calls if c[0] == app.TILL and " as gross" in c[1]]:
            self.assertIn(["discount_amount", "=", 0], json.loads(c[2]))

    def test_c11_a_store_that_names_no_price_list_takes_the_one_its_till_sold_from(self):
        self.site.homes = {A: "", B: ""}
        self.site.taxes += [{"item": "X", "store": A, "plist": "Staff", "net": 8, "gross": 10}]
        self.press()
        asked = [json.loads(c[2])[0] for c in self.site.calls if c[0] == "Item Price"]
        self.assertEqual(asked, [["price_list", "=", "Retail"]])
        self.assertIn("No price list at 1 of 2 stores", self.site.funding["check_items"][0]["look"])

    def test_c12_goods_that_never_sold_take_the_tax_of_what_the_stores_sell(self):
        self.site.taxes, self.site.sample = [], [{"item": "W", "net": 80, "gross": 100}]
        self.press()
        self.assertEqual(self.site.funding["check_items"][0]["price_now"], 80)
        self.site.sample = []
        self.press()
        self.assertTrue(self.site.funding["check_items"][0]["look"].startswith(offer.NO_TAX))

    def test_c13_a_box_is_read_by_its_size(self):
        self.site.masters["P-X"]["table_get_items"] = [side("X", pct=20, must=0, uom="Box")]
        self.press()
        self.assertEqual((self.site.funding["check_items"][0]["price_offer"], self.site.funding["check_items"][0]["price_now"]), (64, 80))

    def test_c14_an_agreed_funding_is_checked_and_no_claim_is_talked_of_yet(self):
        self.site.funding.update(basis=spf.PER_UNIT, per_unit=4, supplier="Dairy Co", status=spf.AGREED_TERMS)
        _code, says = self.press()
        self.assertTrue(says.startswith("Checked: it starts"), says)
        self.assertEqual((self.site.funding["check_margin_offer"], self.site.funding["status"]), (180, spf.AGREED_TERMS))

    def test_c15_every_store_is_the_stores_that_sold_it(self):
        self.site.masters["P-X"]["table_applicable_source"] = []
        self.site.bins.append({"item_code": "X", "warehouse": "Main depot", "valuation_rate": 50, "actual_qty": 900, "ordered_qty": 0})
        self.press()
        self.assertEqual({s["store"] for s in self.site.funding["check_stores"]}, {A, B})

    def test_c16_every_address_stays_under_the_sites_limit(self):
        import urllib.parse
        names = [f"PROMOTED-ITEM-{i:05d}-LARGE" for i in range(400)]
        self.site.items = [{"name": n, "item_group": "Other", "stock_uom": "Nos", "is_stock_item": 1} for n in names]
        self.site.masters["P-X"]["table_get_items"] = [side("Other", kind="Item Group", pct=20, must=0)]
        self.site.masters["P-X"]["table_applicable_source"] = [{"source_type": "Warehouse", "source": f"Store {i:04d} - Long name - R1"} for i in range(300)]
        self.press()
        for doctype, fields, filters, _most in [c for c in self.site.calls if len(c) == 4]:
            url = f"/api/resource/{doctype}?" + urllib.parse.urlencode({"fields": fields, "filters": filters, "group_by": "x" * 200, "limit_page_length": 0})
            self.assertLess(len(url), 4094, (doctype, fields[:80]))
        self.assertEqual((len(self.site.funding["check_items"]), len(self.site.funding["check_stores"])), (offer.MOST_ROWS, offer.MOST_ROWS))
        self.assertIn("The tables hold 200 rows", self.site.funding["check_summary"])


if __name__ == "__main__":
    unittest.main()
