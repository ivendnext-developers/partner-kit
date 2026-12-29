"""S70 0.11: a claim holds what the till gave, whatever has left the promotion since; the cost is counted in stock units; and what
is to be settled before a claim goes is said on it, never guessed into its amount.

    python3 -m unittest discover -s samples/s70_supplier_funding/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import spf  # noqa: E402
from test_result import Shop  # noqa: E402
from test_service import CONF, MILK, NOW, SEND_SECRET, Clock, body_for, line, master, shape, signed  # noqa: E402

A, B, COAT, SCARF = "Gateway - R1", "Sandton - R1", "COAT", "SCARF"


class Winter(Shop):
    """10 coats and 20 scarves sold on one offer, 5.00 a unit: 150.00. ``groups``: each item's group now."""

    def __init__(self):
        super().__init__()
        side = lambda i: {"source_type": "Item", "source_key": i}  # noqa: E731
        self.masters = {"P-MILK": master(table_buy_items=[side(COAT), side(SCARF)])}
        self.fundings["SPF-1"].update(basis=spf.PER_UNIT, per_unit=5, status=spf.AGREED_TERMS)
        self.rows_sold = [shape(A, 10, 100.0, item=COAT), shape(A, 20, 200.0, item=SCARF)]
        self.till = {"during": [{"item": COAT, "store": A, "units": 10, "stock": 10, "sales": 900}, {"item": SCARF, "store": A, "units": 20, "stock": 20, "sales": 1800}],
                     "before": [], "transactions": 30}
        self.online, self.others, self.count_by_store, self.year = [], [], [], []
        self.groups = {COAT: "Winter", SCARF: "Winter"}

    def rows(self, doctype, fields, filters, timeout=None, group_by="", in_body=False):
        if doctype == "Item":
            names = next((f[2] for f in filters if f[0] == "name"), None)
            groups = next((f[2] for f in filters if f[0] == "item_group"), None)
            return [{"name": i, "item_group": g, "valuation_rate": 10} for i, g in self.groups.items() if (names is None or i in names) and (groups is None or g in groups)]
        if doctype == "Bin":
            return []
        got = super().rows(doctype, fields, filters, timeout, group_by, in_body)
        names = next((f[-1] for f in filters if f[-2] == "in" and f[-3] == "item_code"), None)
        return [r for r in got if names is None or r.get("item", names[0]) in names]


class Base(unittest.TestCase):
    def setUp(self):
        spf.use_prefix("PP SPF")
        self.shop = Winter()
        self.svc = app.Service(CONF, tenant=self.shop, now=lambda: NOW, clock=Clock())

    def press(self, name="SPF-1"):
        raw = body_for(name)
        code, body, _ = self.svc.handle("POST", "/spf/work", signed(raw), raw)
        self.assertEqual(code, 200, body)
        m = json.loads(body)["message"]
        return m["body"], m["level"]

    def send(self, name="SPF-CLM-1"):
        raw = body_for(name, spf.CLAIM)
        m = json.loads(self.svc.handle("POST", "/spf/send", signed(raw, SEND_SECRET), raw)[1])["message"]
        return m["body"], m["level"]

    @property
    def claim(self):
        return self.shop.claims["SPF-CLM-1"]

    def lines(self):
        return {x["item"]: (x["units"], x["amount"]) for x in self.claim["lines"]}


class WhatTheTillGave(Base):
    def test_g1_an_item_taken_off_the_promotion_stays_in_its_claim(self):
        self.press()
        self.assertEqual((self.claim["claim_amount"], self.lines()), (150.0, {COAT: (10.0, 50.0), SCARF: (20.0, 100.0)}))
        del self.shop.masters["P-MILK"]["table_buy_items"][1]
        said, _ = self.press()
        self.assertIn("150.00 KES, unchanged", said)
        self.assertEqual((self.claim["claim_amount"], self.lines()[SCARF]), (150.0, (20.0, 100.0)))
        f = self.shop.fundings["SPF-1"]
        self.assertEqual((f["units"], f["promo_units"], f["funding"]), (10.0, 30.0, 150.0))        # the results count what is on it
        self.assertIn("20 of them goods it now leaves out", f["summary"])
        self.assertEqual(f["margin"], 900 - 100 + 50)                                                # and only their part of the funding

    def test_g2_an_item_moved_out_of_the_promotions_group_too(self):
        self.shop.masters["P-MILK"]["table_buy_items"] = [{"source_type": "Item Group", "source_key": "Winter"}]
        self.press()
        self.assertEqual(self.claim["claim_amount"], 150.0)
        self.shop.groups[SCARF] = "Clearance"
        self.press()
        self.assertEqual((self.claim["claim_amount"], self.lines()[SCARF]), (150.0, (20.0, 100.0)))

    def test_g3_a_funding_that_lists_its_items_claims_no_other(self):
        self.shop.fundings["SPF-1"]["items"] = [{"item": COAT}]
        del self.shop.masters["P-MILK"]["table_buy_items"][0:2]
        self.shop.masters["P-MILK"]["table_buy_items"] = [{"source_type": "Item", "source_key": "HAT"}]
        self.press()
        self.assertEqual(self.lines(), {COAT: (10.0, 50.0)})

    def test_g4_every_item_gone_the_results_keep_them_and_nothing_sold_still_says_so(self):
        self.shop.masters["P-MILK"]["table_buy_items"] = [{"source_type": "Item", "source_key": "HAT"}]
        self.shop.fundings["SPF-1"]["items"] = [{"item": COAT}, {"item": SCARF}]
        self.press()
        f = self.shop.fundings["SPF-1"]
        self.assertEqual((self.claim["claim_amount"], f["units"], f["cost"]), (150.0, 30.0, 300.0))
        self.shop.fundings["SPF-1"]["items"], self.shop.masters["P-MILK"]["table_buy_items"] = [], []     # none listed: their own cost is read too
        self.press()
        self.assertEqual((self.claim["claim_amount"], f["units"], f["cost"]), (150.0, 30.0, 300.0))
        self.shop.fundings["SPF-1"]["items"] = [{"item": COAT}]
        self.shop.given = []
        self.assertIn("none of the funding's items is on the promotion", self.press()[0])

    def test_g5_before_the_first_day_the_sales_are_not_asked(self):
        self.shop.masters["P-MILK"].update(start_date="2026-12-20", end_date="2026-12-27")
        self.press()
        self.assertFalse([c for c in self.shop.calls if c[0] == "rows" and c[2] == json.dumps([f"{app._c(app.ROW, 'item_code')} as item"])])


class TheCost(Base):
    def test_u1_a_box_of_six_costs_six_pieces(self):
        # 2 boxes of six at 90.00 before tax, a piece costing 10.00, 5.00 a unit as sold: cost 120.00, margin 180 - 120 + 10
        self.shop.masters["P-MILK"]["table_buy_items"].pop()
        self.shop.rows_sold = [shape(A, 2, 20.0, item=COAT)]
        self.shop.till["during"] = [{"item": COAT, "store": A, "units": 2, "stock": 12, "sales": 180}]
        self.press()
        f = self.shop.fundings["SPF-1"]
        self.assertEqual((f["units"], f["cost"], f["margin"], self.claim["claim_amount"]), (2.0, 120.0, 70.0, 10.0))
        (store,) = [r for r in f["result_stores"] if r["store"] == A]
        self.assertEqual(store["margin"], 60.0)

    def test_u2_a_replaced_order_takes_its_pieces_out(self):
        # O1, 1 box, was changed to 2 boxes (O2): the sums by day hold 3 boxes, 18 pieces; 2 boxes, 12 pieces are right
        self.shop.masters["P-MILK"]["table_buy_items"].pop()
        self.shop.till["during"] = [{"item": COAT, "store": A, "units": 3, "stock": 18, "sales": 270}]
        self.shop.changes = [{"name": "O2", "previous": "O1", "day": "2026-12-03"}]
        self.shop.sold_lines = [line("O1", 1, item=COAT, stock=6)]
        self.press()
        f = self.shop.fundings["SPF-1"]
        self.assertEqual((f["units"], f["cost"]), (2.0, 120.0))

    def test_u3_a_row_with_no_stock_units_counts_as_sold(self):
        self.assertEqual(spf.cost_of([{"item": COAT, "store": A, "units": 3}, {"item": COAT, "store": A, "units": 1, "stock": 6}], {(COAT, ""): 10.0}), (90.0, True))
        self.assertEqual(spf.cost_of([{"item": COAT, "store": A, "units": 1, "stock": 6}], {}), (0.0, False))


class BeforeItGoes(Base):
    def test_n1_goods_back_with_no_sale_named_are_said_and_not_taken_off(self):
        self.shop.loose = [{"store": A, "units": -3}, {"store": "Elsewhere", "units": -9}]
        said, level = self.press()
        self.assertEqual((self.claim["claim_amount"], self.claim["loose_units"], level), (150.0, 3.0, "success"))
        self.assertIn("3 units came back without their sale: not taken off.", said)
        (ask,) = [json.loads(c[3]) for c in self.shop.calls if c[0] == "rows" and json.dumps([app.TILL_LINE, "qty", "<", 0]) in c[3]]
        self.assertIn(["is_return", "=", 0], ask)
        self.assertTrue([c for c in self.shop.calls if c[0] == "rows" and json.dumps([app.TILL_LINE, "qty", "<", 0]) in c[3] and c[4] == "`tabPOS Invoice`.set_warehouse"])
        self.assertIn(["posting_date", "between", ["2026-12-01", "2026-12-07"]], ask)
        self.shop.loose = [{"store": A, "units": -1}]
        self.assertIn("1 unit came back without its sale", self.press()[0])
        self.assertEqual(self.claim["loose_units"], 1.0)                        # the claim's figures stand, its note moves

    def test_n2_a_second_funding_of_the_same_items_is_named_where_the_claim_is_made(self):
        self.shop.fundings["SPF-2"] = {"name": "SPF-2", "promotion": "P-MILK", "supplier": "Knit Co", "basis": spf.SHARE, "share": 50, "status": spf.ENDED, "items": []}
        said, level = self.press()
        self.assertEqual((level, self.claim["also_claimed"], self.claim["claim_amount"]), ("warning", "SPF-2 (Knit Co)", 150.0))
        self.assertTrue(said.startswith("Claim SPF-CLM-1 made: 150.00 KES, in Draft. Billed twice? See also SPF-2 (Knit Co). "), said)
        said, level = self.press()                                              # the second press says it too
        self.assertIn("unchanged. Billed twice?", said)
        said, level = self.send()
        self.assertEqual((self.claim["workflow_state"], level), (spf.SENT, "warning"))
        self.assertEqual(said, "Sent: SPF-CLM-1, 150.00 KES. Before you give it to the supplier: Billed twice? See also SPF-2 (Knit Co).")
        said, level = self.press()                                              # it left: nothing more to settle
        self.assertEqual((level, "Billed twice" in said), ("success", False))

    def test_n3_who_does_not_bill_the_same_goods_is_not_named(self):
        other = {"name": "SPF-2", "promotion": "P-MILK", "supplier": "Knit Co", "basis": spf.PER_UNIT, "per_unit": 1, "status": spf.AGREED_TERMS, "items": [{"item": SCARF}]}
        self.shop.fundings["SPF-1"]["items"] = [{"item": COAT}]
        for change in ({}, {"status": spf.PROPOSED, "items": []}, {"basis": spf.OWN, "items": []}, {"promotion": "P-OTHER", "items": []}):
            self.shop.fundings["SPF-2"] = {**other, **change}
            self.assertEqual((self.press()[1], self.claim["also_claimed"]), ("success", ""), change)
        self.shop.fundings["SPF-2"] = {**other, "items": [{"item": SCARF}, {"item": COAT}]}
        self.assertEqual((self.press()[1], self.claim["also_claimed"]), ("warning", "SPF-2 (Knit Co)"))

    def test_n4_the_promotions_own_supplier_and_share(self):
        self.shop.masters["P-MILK"].update(custom_mpos_funding_supplier="Knit Co", custom_mpos_funding_share=0)
        self.assertEqual(self.press()[1], "success")
        self.shop.masters["P-MILK"]["custom_mpos_funding_share"] = 25
        said, level = self.press()
        self.assertEqual(level, "warning")
        self.assertIn("See also the promotion's own Funded By Supplier (Knit Co)", said)

    def test_n8_both_notes_are_whole_in_every_answer(self):
        self.shop.loose = [{"store": A, "units": -3}]
        long = "Knitwear Wholesale and Import Company (Pty) Ltd"
        self.shop.masters["P-MILK"].update(custom_mpos_funding_supplier=long, custom_mpos_funding_share=25)
        self.shop.fundings["SPF-2"] = {"name": "SPF-2", "promotion": "P-MILK", "supplier": long, "basis": spf.FIXED, "fixed_sum": 9, "status": spf.AGREED_TERMS, "items": []}
        want = f"Billed twice? See also SPF-2 ({long}) and 1 more. 3 units came back without their sale: not taken off."
        self.assertIn(want, self.press()[0])
        self.assertEqual(self.claim["also_claimed"], f"SPF-2 ({long}); the promotion's own Funded By Supplier ({long})")
        self.shop.rows_sold[0] = shape(A, 9, 90.0, item=COAT)
        said, level = self.send()                                               # the amount moved: said while the buyer can still act
        self.assertEqual((self.claim["workflow_state"], level), (spf.DRAFT, "warning"))
        self.assertIn(want[:-1], said)
        self.assertIn(want, self.send()[0])

    def test_n9_a_fixed_sum_says_nothing_of_goods_that_came_back(self):
        self.shop.fundings["SPF-1"].update(basis=spf.FIXED, fixed_sum=90)
        self.shop.loose = [{"store": A, "units": -3}]
        said, _ = self.press()
        self.assertEqual((self.claim["claim_amount"], self.claim["loose_units"], "came back" in said), (90.0, 0.0, False))

    def test_n5_our_own_promotion_and_one_still_running_ask_nothing_more(self):
        self.shop.fundings["SPF-1"].update(basis=spf.OWN)
        self.press()
        self.shop.fundings["SPF-1"].update(basis=spf.PER_UNIT, status=spf.AGREED_TERMS)
        self.shop.masters["P-MILK"]["end_date"] = "2026-12-20"
        self.press()
        self.assertFalse([c for c in self.shop.calls if c[0] == "rows" and c[1] == spf.FUNDING])

    def test_n6_a_site_not_yet_updated_writes_a_claim_once(self):
        real = self.shop.insert
        self.shop.insert = lambda dt, body, timeout=None: real(dt, {k: v for k, v in body.items() if k not in spf.CLAIM_NOTES}, timeout)
        self.shop.loose = [{"store": A, "units": -3}]
        self.press()
        writes = len(self.shop.writes)
        said, _ = self.press()
        self.assertEqual(len(self.shop.writes), writes)
        self.assertIn("unchanged. 3 units came back", said)

    def test_n7_the_suppliers_statement_does_not_carry_them(self):
        with open(os.path.join(os.path.dirname(HERE), "manifest.json"), encoding="utf-8") as f:
            man = json.load(f)
        (claim,) = [d for d in man["doctypes"] if d["name"] == "PP SPF Claim"]
        self.assertLessEqual(set(spf.CLAIM_NOTES), {f["fieldname"] for f in claim["fields"] if f.get("read_only")})
        for p in man["print_formats"]:
            for k in spf.CLAIM_NOTES:
                self.assertNotIn(k, p["html"])


if __name__ == "__main__":
    unittest.main()
