"""S70 0.10.1, an offer that leaves goods out: *Work out* counts the offer's own goods, and the claim what the till gave on it.

A 10% offer on the group Dairy that leaves the cheese out. In its days the till sold 15 milk on the offer and 40 cheese at full price, none
of it on the offer; in the days before 10 milk and 40 cheese. Until 0.10.1 the results read 55 units and a margin of 2,530.

    python3 -m unittest discover -s samples/s70_supplier_funding/tests -p 'test_*.py'
"""

import copy
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import offer  # noqa: E402
import spf  # noqa: E402
from test_result import Shop  # noqa: E402
from test_service import CONF, MILK, NOW, Clock, body_for, line, master, promo_row, shape, signed  # noqa: E402

A, B, CHEESE = "Gateway - R1", "Sandton - R1", "CHEESE-500"
ITEM, GROUP = {"source_type": "Item", "source": CHEESE}, {"source_type": "Item Group", "source": "Cheese"}


class Dairy(Shop):
    """The stand-in, whose reads of sales give the items they name."""

    def __init__(self, *out):
        super().__init__()
        self.group = "Cheese" if GROUP in out else "Dairy"
        self.masters = {"P-MILK": master(table_buy_items=[{"source_type": "Item Group", "source_key": "Dairy"}, {"source_type": "Item Group", "source_key": "Cheese"}],
                                         table_promotion_exclusion_list=list(out))}
        self.fundings["SPF-1"].update(basis=spf.PER_UNIT, status=spf.AGREED_TERMS)
        self.online = []
        self.till["during"] += [{"item": CHEESE, "store": A, "units": 40, "sales": 8000}]
        self.till["before"] += [{"item": CHEESE, "store": A, "units": 40, "sales": 8000}]
        self.year += [{"item": CHEESE, "store": A, "units": 60, "sales": 0}]
        self.others, self.count_by_store = [], []

    def sold_before_it_was_left_out(self):
        self.rows_sold.append(shape(A, 3, 60.0, item=CHEESE, list_rate=200, rate=180))

    def rows(self, doctype, fields, filters, timeout=None, group_by="", in_body=False):
        if doctype == "Item":
            return [{"name": MILK, "item_group": "Dairy", "valuation_rate": 50}, {"name": CHEESE, "item_group": self.group, "valuation_rate": 150}]
        got = super().rows(doctype, fields, filters, timeout, group_by, in_body)
        names = next((f[-1] for f in filters if f[-2] == "in" and f[-3] == "item_code"), None)
        if names and "count(distinct" in json.dumps(fields) and not in_body:
            return [{"transactions": (12 if MILK in names else 0) + (30 if CHEESE in names else 0)}] if doctype == "POS Invoice" else []
        return [r for r in got if names is None or r.get("item", names[0]) in names]


class LeftOut(unittest.TestCase):
    def setUp(self):
        spf.use_prefix("PP SPF")

    def shop(self, *out, late=False, **terms):
        shop = Dairy(*out)
        shop.fundings["SPF-1"].update(terms)
        if late:
            shop.sold_before_it_was_left_out()
        return shop

    def press(self, shop, route="work", name="SPF-1"):
        raw = body_for(name, spf.CLAIM if route == "send" else None)
        code, body, _ = app.Service(CONF, tenant=shop, now=lambda: NOW, clock=Clock()).handle(
            "POST", f"/spf/{route}", signed(raw, "s70-send-secret" if route == "send" else "s70-work-secret"), raw)
        self.assertEqual(code, 200)
        return json.loads(body)["message"]["body"], shop.fundings["SPF-1"], shop.claims.get("SPF-CLM-1") or {}

    def figures(self, f, *more):
        return tuple(f[k] for k in ("units", "transactions", "sales", "cost", "margin", "units_before", "lift_words", "units_last_year", "lift_year_words", *more))

    OWN = (15, 12, 1350, 850, 530, 10, "+50%", 20, "-25%")          # 10 at 60.00 and 5 at 50.00; 30.00 from the supplier

    def test_nothing_left_out_counts_every_item(self):
        _says, f, c = self.press(self.shop())
        self.assertEqual(self.figures(f, "promo_units", "funding"), (55, 42, 9350, 6850, 2530, 50, "+10%", 80, "-31.2%", 15, 30))
        self.assertEqual((c["claim_amount"], c["units"]), (30, 15))

    def test_goods_left_out_by_item_or_by_group_are_not_in_the_results(self):
        for out in (ITEM, GROUP):
            _says, f, c = self.press(self.shop(out))
            self.assertEqual(self.figures(f, "promo_units", "discount", "funding", "net_cost"), self.OWN + (15, 12, 30, -18), out)
            self.assertEqual((c["claim_amount"], c["units"], [x["item"] for x in c["lines"]]), (30, 15, [MILK, MILK]))
            self.assertEqual([(r["store"], r["units"], r["units_before"], r["units_last_year"], r["sales"], r["margin"]) for r in f["result_stores"]],
                             [(A, 10, 10, 20, 900, 300), (B, 5, 0, 0, 450, 200)])
            self.assertIn("15 units sold (15 on the promotion), 1,350.00 KES before tax", f["summary"])

    def test_goods_left_out_after_some_sold_on_the_offer_stay_in_the_claim(self):
        shop = self.shop(ITEM, late=True)
        _says, f, c = self.press(shop)
        self.assertEqual((c["claim_amount"], c["units"], c["discount"]), (36, 18, 72))            # 3 units the till gave the discount on
        self.assertEqual(self.figures(f, "promo_units", "discount", "funding", "net_cost"), self.OWN + (18, 72, 36, 36))       # the money is all of it
        self.assertIn("15 units sold (18 on the promotion, 3 of them goods it now leaves out), 1,350.00 KES", f["summary"])
        self.assertEqual((sum(r["units"] for r in f["result_stores"]), sum(r["promo_units"] for r in f["result_stores"]), sum(r["discount"] for r in f["result_stores"])), (15, 18, 72))
        writes = len(shop.writes)
        self.assertTrue(self.press(shop)[0].startswith("Its claim SPF-CLM-1: 36.00 KES, unchanged. No change"))
        self.assertEqual(len(shop.writes), writes)

    def test_leaving_goods_out_moves_no_claim_whatever_the_terms(self):
        for terms in ({}, {"basis": spf.SHARE, "share": 50}, {"basis": spf.FIXED, "fixed_sum": 25}, {"cap": 32}):
            whole, out = (self.press(self.shop(*x, late=True, **terms))[2] for x in ((), (ITEM,)))
            self.assertEqual({k: v for k, v in out.items() if k != "summary"}, {k: v for k, v in whole.items() if k != "summary"}, terms)
            self.assertEqual(out["summary"], whole["summary"])

    def test_a_claim_follows_every_return_and_order_of_goods_left_out_since(self):
        # on the offer before the cheese was left out: 3 sold and 1 brought back; an order of 2 changed to 1; an order of 2 canceled; and an order of
        # 2 milk and 1 cheese whose milk was canceled after the last day
        def shop(*out):
            s = self.shop(*out)
            cheese = lambda n: shape(A, n, 20.0 * n, item=CHEESE, list_rate=200, rate=180)  # noqa: E731
            s.rows_sold += [cheese(3), cheese(2), cheese(1), cheese(2), cheese(1), shape(A, 2, 20.0)]
            s.till["during"] += [{"item": MILK, "store": A, "units": 2, "sales": 180}]
            s.changes = [{"name": "O2", "previous": "O1", "day": "2026-12-04"}]
            back = lambda n, sale, item, qty, day: [line(n, qty, day=day, item=item)]  # noqa: E731
            of = lambda sale, qty, name="L1", idx=1: line(sale, qty, rate=180, item=CHEESE, name=f"{sale}-{name}", list_rate=200, idx=idx)  # noqa: E731
            s.sold_lines = [of("S1", 3), of("O1", 2), of("O2", 1), of("O3", 2), line("O4", 2, name="O4-L1"), of("O4", 1, "L2", 2),
                            *back("R3", "O3", CHEESE, -2, "2026-12-03"), *back("R4", "O4", MILK, -2, "2026-12-09")]
            s.sold_rows = [{**promo_row(p, n, 20 * n), "item": CHEESE} for p, n in (("S1", 3), ("O1", 2), ("O2", 1), ("O3", 2))] + [promo_row("O4", 2, 20), {**promo_row("O4", 1, 20, 2), "item": CHEESE}]
            s.returns = [{"name": "R1", "return_against": "S1", "source_line": "S1-L1", "qty": -1, "item": CHEESE}, {"name": "R3", "return_against": "O3", "source_line": "O3-L1", "qty": -2, "item": CHEESE},
                         {"name": "R4", "return_against": "O4", "source_line": "O4-L1", "qty": -2, "item": MILK}]
            s.cancels = [{"name": "R3", "sale": "O3", "item": CHEESE, "units": -2}, {"name": "R4", "sale": "O4", "item": MILK, "units": -2}]
            return s
        _says, _f, whole = self.press(shop())
        _says, f, c = self.press(shop(ITEM))
        self.assertEqual(({x["item"]: x["units"] for x in c["lines"] if x["store"] == A}, c["returned_units"], c["claim_amount"]), ({MILK: 10, CHEESE: 4}, 3, 38))   # 3 - 1, 1, and 1 of the order part canceled
        self.assertEqual(c, whole)
        self.assertEqual((f["units"], f["sales"]), (15, 1350))                                     # the milk canceled is out of the results

    def test_the_margin_has_what_the_supplier_pays_on_its_own_goods(self):
        for terms, paid, claimed in (({"basis": spf.SHARE, "share": 50}, 6, 36), ({"basis": spf.FIXED, "fixed_sum": 25}, 25, 25), ({"cap": 32}, 30, 32), ({"cap": 20}, 20, 20)):
            _says, f, c = self.press(self.shop(ITEM, late=True, **terms))
            self.assertEqual((f["margin"], f["funding"], c["claim_amount"]), (1350 - 850 + paid, claimed, claimed), terms)

    def test_a_checked_claim_is_sent_at_its_amount(self):
        shop = self.shop(late=True)
        self.press(shop)
        shop.masters["P-MILK"]["table_promotion_exclusion_list"] = [ITEM]                         # left out between the claim and its press
        self.press(shop, "send", "SPF-CLM-1")
        c = shop.claims["SPF-CLM-1"]
        self.assertEqual((c["workflow_state"], c["claim_amount"], c["units"], shop.fundings["SPF-1"]["units"]), (spf.SENT, 36, 18, 15))

    def test_items_listed_by_hand(self):
        listed = lambda *names: {"items": [{"item": n} for n in names]}  # noqa: E731
        _says, f, c = self.press(self.shop(ITEM, **listed(MILK)))
        self.assertEqual((self.figures(f), c["claim_amount"]), (self.OWN, 30))
        _says, f, c = self.press(self.shop(ITEM, **listed(MILK, CHEESE)))                         # the check's rule: listed or not
        self.assertEqual((self.figures(f), c["claim_amount"]), (self.OWN, 30))
        _says, f, c = self.press(self.shop(ITEM, late=True, **listed(CHEESE)))                     # nothing else to show: as before
        self.assertEqual((f["units"], f["promo_units"], f["sales"], c["claim_amount"]), (40, 3, 8000, 6))
        self.assertNotIn("leaves out", f["summary"])

    def test_our_own_promotion(self):
        _says, f, c = self.press(self.shop(ITEM, late=True, basis=spf.OWN, status=spf.OWN_STATUS))
        self.assertEqual((f["units"], f["margin"], f["discount"], f["net_cost"], c), (15, 500, 72, 72, {}))

    def test_an_order_whose_own_goods_were_all_canceled_drops_out(self):
        # ordered: 4 milk and 2 cheese at full price; the milk canceled after the last day: the cheese is no reason to count the order
        shop = self.shop(ITEM)
        shop.till["during"] += [{"item": MILK, "store": A, "units": 4, "sales": 360}]
        shop.cancels = [{"name": "R1", "sale": "O1", "item": MILK, "units": -4}]
        shop.sold_lines = [line("O1", 4), line("O1", 2, item=CHEESE, name="L2", idx=2), line("R1", -4, day="2026-12-09")]
        shop.sold_rows = [promo_row("O1", 4, 40)]
        _says, f, _c = self.press(shop)
        self.assertEqual((f["units"], f["sales"], f["transactions"]), (15, 1350, 11))

    def test_the_last_like_promotions_units_are_its_own_goods(self):
        shop = self.shop()
        shop.masters["P-OLD"] = dict(copy.deepcopy(shop.masters["P-MILK"]), name="P-OLD", table_promotion_exclusion_list=[ITEM])
        shop.fundings["SPF-0"] = {"name": "SPF-0", "promotion": "P-OLD", "items": []}
        svc = app.Service(CONF, tenant=shop, now=lambda: NOW, clock=Clock())
        got = svc.like_units(shop, "SPF-0", app.datetime.date(2026, 12, 10), app.Clock(None, 6))
        self.assertEqual(got["units"], {(MILK, A): 10, (MILK, B): 5})

    def test_goods_left_out_clash_with_nothing(self):
        shop = self.shop(ITEM)
        shop.others = [{"name": "P-CHEESE", "description": "Cheese week", "has_valid_date": 0}]
        shop.other_rows["Promotion Buy Side"] = [{"name": "P-CHEESE", "source_type": "Item", "source_key": CHEESE}]
        self.assertEqual(self.press(shop)[1]["clashes"], [])
        shop.masters["P-MILK"]["table_promotion_exclusion_list"] = []
        self.assertEqual([c["promotion"] for c in self.press(shop)[1]["clashes"]], ["P-CHEESE"])

    def test_the_rule_is_the_checks(self):
        o = offer.offer_of(self.shop(ITEM, {"source_type": "Item Group", "source": "Toys"}).masters["P-MILK"])
        self.assertEqual(offer.goods_of(o, [CHEESE, "CAR", MILK], {"CAR": "Toys", MILK: "Dairy"}), [MILK])
        self.assertEqual(offer.goods_of(o, [CHEESE], {}), [CHEESE])


if __name__ == "__main__":
    unittest.main()
