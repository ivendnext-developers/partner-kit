"""S61 1.2.0: a supplier as consignor. *Cost per unit sold* terms pay the supplier's buying Item Price valid on the sale's
date times the units sold in the stock unit; the sale line's tax is shown on each line and never owed (v16's Item Wise Tax
Detail and the customers' release's text alike); share terms answer as before; the reads start at the last paid payout
that held every owed line; a site still on the listed version answers as before.

    python3 -m unittest discover -s samples/s61_consignment_payouts/tests -p 'test_*.py'
"""

import datetime
import json
import os
import sys
import unittest
from decimal import Decimal as D

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import consign  # noqa: E402
from fakeshop import FakeShop  # noqa: E402
from test_service import CONF, ITEM, body, shop, signed  # noqa: E402

DAY = datetime.date


def price(item, rate, start=None, end=None, supplier="SUP-1", uom="Nos", currency="USD", buying=1, pack=0, lot=None):
    return {"item_code": item, "price_list_rate": rate, "valid_from": start, "valid_upto": end, "supplier": supplier,
            "uom": uom, "currency": currency, "buying": buying, "packing_unit": pack, "batch_no": lot}


class CostOn(unittest.TestCase):
    def test_the_latest_valid_from_on_the_day_wins(self):
        ps = [price("A", 10, "2026-10-01"), price("A", 12, "2026-10-15")]
        self.assertEqual(consign.cost_on(ps, DAY(2026, 10, 14), "Nos", "USD"), (D(10), ""))
        self.assertEqual(consign.cost_on(ps, DAY(2026, 10, 15), "Nos", "USD"), (D(12), ""))

    def test_a_price_past_its_valid_upto_or_not_yet_valid_does_not_count(self):
        ps = [price("A", 10, "2026-10-01", "2026-10-10"), price("A", 9, "2026-11-01")]
        self.assertEqual(consign.cost_on(ps, DAY(2026, 10, 20), "Nos", "USD"), (None, "none"))
        self.assertEqual(consign.cost_on(ps, DAY(2026, 10, 10), "Nos", "USD"), (D(10), ""))

    def test_another_unit_never_counts_and_a_blank_unit_does(self):
        self.assertEqual(consign.cost_on([price("A", 60, uom="Box")], DAY(2026, 10, 2), "Nos", "USD"), (None, "none"))
        self.assertEqual(consign.cost_on([price("A", 5, uom=None)], DAY(2026, 10, 2), "Nos", "USD"), (D(5), ""))

    def test_another_currency_is_said_and_two_prices_from_one_day_are_refused(self):
        self.assertEqual(consign.cost_on([price("A", 5, currency="EUR")], DAY(2026, 10, 2), "Nos", "USD"), (None, "currency"))
        ps = [price("A", 5, "2026-10-01"), price("A", 6, "2026-10-01")]
        self.assertEqual(consign.cost_on(ps, DAY(2026, 10, 2), "Nos", "USD"), (None, "two"))
        ps = [price("A", 5, "2026-10-01"), price("A", 5, "2026-10-01")]       # the same cost twice is one cost
        self.assertEqual(consign.cost_on(ps, DAY(2026, 10, 2), "Nos", "USD"), (D(5), ""))

    # 1.6.1: a price by the pack (Packing Unit) is never one unit's cost while the supplier has a price for one
    def test_the_price_each_comes_before_a_newer_one_by_the_ten(self):
        ps = [price("A", 10, "2026-01-01"), price("A", 8, "2026-11-01", pack=10)]
        for some in (ps, ps[::-1]):
            self.assertEqual(consign.cost_on(some, DAY(2026, 12, 10), "Nos", "USD"), (D(10), ""))

    def test_a_price_each_and_one_by_the_ten_from_one_day_are_no_contradiction(self):
        ps = [price("A", 10, "2026-11-01"), price("A", 8, "2026-11-01", pack=10)]
        self.assertEqual(consign.cost_on(ps, DAY(2026, 12, 10), "Nos", "USD"), (D(10), ""))

    def test_a_price_by_the_pack_counts_where_it_is_the_only_one_that_day(self):
        self.assertEqual(consign.cost_on([price("A", 8, "2026-11-01", pack=10)], DAY(2026, 12, 10), "Nos", "USD"), (D(8), ""))
        ps = [price("A", 10, "2026-01-01", "2026-10-31"), price("A", 8, "2026-11-01", pack=10)]
        self.assertEqual(consign.cost_on(ps, DAY(2026, 12, 10), "Nos", "USD"), (D(8), ""))
        self.assertEqual(consign.cost_on(ps, DAY(2026, 10, 10), "Nos", "USD"), (D(10), ""))
        ps = [price("A", 8, "2026-11-01", pack=10), price("A", 7, "2026-12-01", pack=20)]      # the smallest pack's, whichever is newer
        self.assertEqual(consign.cost_on(ps, DAY(2026, 12, 10), "Nos", "USD"), (D(8), ""))

    def test_a_packing_unit_of_one_is_a_price_each(self):
        ps = [price("A", 10, "2026-01-01"), price("A", 9, "2026-11-01", pack=1)]
        self.assertEqual(consign.cost_on(ps, DAY(2026, 12, 10), "Nos", "USD"), (D(9), ""))

    def test_cost_amount_to_the_cent_half_away_from_zero(self):
        self.assertEqual(consign.cost_amount(D("3"), D("1.005")), D("3.02"))
        self.assertEqual(consign.cost_amount(D("-3"), D("1.005")), D("-3.02"))
        self.assertEqual(consign.cost_amount(D("2.5"), D("0.333")), D("0.83"))
        self.assertEqual(consign.cost_amount(D("0.5"), D("0.05")), D("0.03"))    # half up, never half even (0.02)


class Window(unittest.TestCase):
    def test_no_payout_settled_reads_everything(self):
        self.assertIsNone(consign.window_from([{"name": "PAY-A", "workflow_state": consign.PAID}], []))

    def test_the_latest_settled_paid_payout_starts_the_reads(self):
        mine = [{"name": "PAY-A", "workflow_state": consign.PAID, "settled_to": "2026-10-31", "modified": "1"},
                {"name": "PAY-B", "workflow_state": consign.PAID, "settled_to": "2026-11-30", "modified": "2"},
                {"name": "PAY-C", "workflow_state": consign.CANCELLED, "settled_to": "2026-12-31", "modified": "3"}]
        self.assertEqual(consign.window_from(mine, []), DAY(2026, 11, 30))

    def test_a_paid_payout_cancelled_later_brings_its_lines_back_in(self):
        mine = [{"name": "PAY-A", "workflow_state": consign.CANCELLED, "lines_paid": 2, "modified": "3"},
                {"name": "PAY-B", "workflow_state": consign.PAID, "settled_to": "2026-11-30", "modified": "2"}]
        lines = [{"parent": "PAY-A", "posting_date": "2026-10-04"}, {"parent": "PAY-A", "posting_date": "2026-10-09"}]
        self.assertEqual(consign.window_from(mine, lines), DAY(2026, 10, 4))
        mine[0]["modified"] = "1"                 # cancelled before PAY-B was paid: PAY-B's own work-out held its lines
        self.assertEqual(consign.window_from(mine, lines), DAY(2026, 11, 30))


def supplier_shop(release=16):
    s = shop()
    s.release = release
    s.consignors["S1"] = {"share": None, "since": "2026-10-01", "terms": consign.COST_TERMS, "supplier": "SUP-1"}
    s.items += [{"name": "MILK", "item_name": "Milk 1L", "stock_uom": "Nos", ITEM + "consignor": "S1"},
                {"name": "BREAD", "item_name": "Bread", "stock_uom": "Nos", ITEM + "consignor": "S1"}]
    s.prices = [price("MILK", 0.8, "2026-09-01"), price("MILK", 0.9, "2026-10-10"), price("BREAD", 1.1, "2026-09-01"),
                price("BREAD", 2.0, "2026-09-01", supplier="SUP-2"), price("BREAD", 1.3, "2026-09-01", buying=0)]
    s.sale("POS Invoice", "SP-1", [("m1", "MILK", 3.0), ("b1", "BREAD", 4.0)], day="2026-10-05", qty=2)
    s.sale("POS Invoice", "SP-2", [("m2", "MILK", 1.5)], day="2026-10-12")
    s.sale("POS Invoice", "SP-R", [("m3", "MILK", -1.5)], day="2026-10-13", is_return=1)
    s.sale("Sales Invoice", "SS-1", [("s1", "MILK", 15.0)], day="2026-10-20", qty=10)
    s.tax_rows = [{"parent": "SP-1", "parenttype": "POS Invoice", "item_row": "m1", "amount": 0.48},
                  {"parent": "SP-1", "parenttype": "POS Invoice", "item_row": "b1", "amount": 0.64},
                  {"parent": "SS-1", "parenttype": "Sales Invoice", "item_row": "s1", "amount": 2.4}]
    s.tax_v15 = [{"parent": "SP-1", "parenttype": "POS Invoice",
                  "item_wise_tax_detail": json.dumps({"MILK": [16, 0.48], "BREAD": [16, 0.64]})},
                 {"parent": "SS-1", "parenttype": "Sales Invoice",
                  "item_wise_tax_detail": json.dumps({"MILK": {"tax_rate": 16, "tax_amount": 2.4}})}]
    s.payout("SUP-P-1", consignor="S1")
    return s


class SupplierService(unittest.TestCase):
    def setUp(self):
        self.s = supplier_shop()
        self.svc = app.Service(CONF, self.s)

    def tearDown(self):
        consign.use_prefix("PP CSG")

    def press(self, sub="work", name="SUP-P-1"):
        raw = body(name)
        return self.svc.handle("POST", f"/csg/{sub}", signed(raw, CONF[f"PP_{sub.upper()}_SECRET"]), raw)

    def lines(self, name="SUP-P-1"):
        return {r["sale_line"]: (r["kind"], r["qty"], r["unit_cost"], r["payout"], r["tax_amount"])
                for r in self.s.payouts[name]["lines"]}

    def test_cost_terms_pay_the_units_at_the_price_valid_that_day(self):
        code, out = self.press()
        self.assertEqual(code, 200, out)
        self.assertEqual(self.lines(), {
            "m1": ("Sale", 2, 0.8, 1.6, 0.48),        # 2 at 0.80: the price before 10 October
            "b1": ("Sale", 2, 1.1, 2.2, 0.64),        # SUP-1's buying price, never another supplier's or a selling one
            "m2": ("Sale", 1, 0.9, 0.9, None),        # the price from 10 October on
            "m3": ("Return", -1, 0.9, -0.9, None),    # a return takes the units back at that day's cost
            "s1": ("Sale", 10, 0.9, 9.0, 2.4)})       # a Desk invoice
        p = self.s.payouts["SUP-P-1"]
        self.assertEqual((p["payout_total"], p["tax_total"], p["supplier"], p["terms"]),
                         (12.8, 3.52, "SUP-1", consign.COST_TERMS))   # the tax shown, never owed
        self.assertEqual(p["summary"], "5 lines: 4 sales, 1 return. Sold for 22.00 USD; owed to SUP-1 at the agreed cost "
                                       "12.80 USD. Tax on these sales 3.52 USD, not part of the payout.")
        reads = [r for r in self.s.reads if r[1] == "Item Price"]
        self.assertEqual(len(reads), 1)

    def test_the_customers_release_reads_the_tax_from_each_tax_rows_text(self):
        self.s.release = 15
        self.press()
        self.assertEqual({k: v[4] for k, v in self.lines().items()},
                         {"m1": 0.48, "b1": 0.64, "m2": None, "m3": None, "s1": 2.4})

    def test_on_the_customers_release_the_tax_text_is_already_in_the_company_currency(self):
        self.s.release = 15
        self.s.sale("Sales Invoice", "SS-EUR", [("x1", "MILK", 3.0)], day="2026-10-21", qty=2, conversion_rate=2)
        self.s.tax_v15.append({"parent": "SS-EUR", "parenttype": "Sales Invoice",
                               "item_wise_tax_detail": json.dumps({"MILK": [16, 0.48]})})
        self.press()
        self.assertEqual(self.lines()["x1"][4], 0.48)          # never 0.96

    def test_on_the_customers_release_one_items_tax_is_shared_by_its_lines_net(self):
        self.s.release = 15
        self.s.sale("POS Invoice", "SP-3", [("m4", "MILK", 3.0), ("m5", "MILK", 1.0)], day="2026-10-21")
        self.s.tax_v15.append({"parent": "SP-3", "parenttype": "POS Invoice",
                               "item_wise_tax_detail": json.dumps({"MILK": [16, 0.64]})})
        self.press()
        got = self.lines()
        self.assertEqual((got["m4"][4], got["m5"][4]), (0.48, 0.16))

    def test_a_sale_with_no_price_that_day_works_nothing_out_and_says_what_to_add(self):
        self.s.prices = [p for p in self.s.prices if p["item_code"] != "BREAD" or p["supplier"] != "SUP-1"]
        code, out = self.press()
        self.assertEqual(out["message"]["level"], "warning")
        self.assertEqual(out["message"]["body"], "Item BREAD sold on 2026-10-05 has no buying price from SUP-1 per Nos "
                         "that day: the agreed cost. Add it (Item Price, Buying, supplier SUP-1, no Batch No, valid from on "
                         "or before that day), then work the payout out again.")
        self.assertEqual(self.s.payouts["SUP-P-1"]["lines"], [])

    def test_cost_terms_need_the_supplier(self):
        self.s.consignors["S1"]["supplier"] = None
        code, out = self.press()
        self.assertIn("Choose the supplier on the consignor first", out["message"]["body"])

    def test_pay_checks_the_agreed_cost_too(self):
        self.press()
        self.s.payouts["SUP-P-1"].update(paid_with="Cash", paid_on="2026-10-31")
        self.s.payouts["SUP-P-1"]["lines"][0]["unit_cost"] = 0.5
        self.assertIn("A line has changed", self.press("pay")[1]["message"]["body"])
        self.press()
        self.s.prices.append(price("MILK", 1.0, "2026-10-12"))        # a price added after the work-out
        self.assertIn("A line has changed", self.press("pay")[1]["message"]["body"])

    def test_a_complete_pay_starts_the_next_reads_and_nothing_is_paid_twice(self):
        self.press()
        self.s.payouts["SUP-P-1"].update(paid_with="Cash", paid_on="2026-10-31")
        self.assertIn("Paid:", self.press("pay")[1]["message"]["body"])
        self.assertEqual(self.s.payouts["SUP-P-1"]["settled_to"], "2026-10-31")
        self.s.sale("POS Invoice", "SP-4", [("m6", "MILK", 1.5)], day="2026-10-25")   # rung late: made today
        self.s.payout("SUP-P-2", consignor="S1")
        self.s.reads.clear()
        self.press(name="SUP-P-2")
        self.assertEqual(set(self.lines("SUP-P-2")), {"m6"})
        line_reads = [r for r in self.s.reads if r[1] == "POS Invoice Item"]
        self.assertTrue(line_reads)

    def test_the_window_filter_reaches_the_line_reads(self):
        seen = []
        rows = self.s.rows
        self.s.rows = lambda dt, f, flt, parent=None, timeout=None: (seen.append((dt, flt)), rows(dt, f, flt, parent))[1]
        self.press()
        self.s.payouts["SUP-P-1"].update(paid_with="Cash", paid_on="2026-10-31")
        self.press("pay")
        self.s.payout("SUP-P-2", consignor="S1")
        seen.clear()
        self.press(name="SUP-P-2")
        flt = [f for dt, f in seen if dt == "POS Invoice Item"][0]
        self.assertIn(["modified", ">=", "2026-10-31"], flt)

    def test_a_first_payouts_reads_start_at_consigned_since(self):
        seen = []
        rows = self.s.rows
        self.s.rows = lambda dt, f, flt, parent=None, timeout=None: (seen.append((dt, flt)), rows(dt, f, flt, parent))[1]
        self.press()                                         # no complete payout yet: Consigned since bounds every read
        lines = [f for dt, f in seen if dt == "POS Invoice Item"][0]
        cancelled = [f for dt, f in seen if dt == "POS Invoice" and ["docstatus", "=", 2] in f][0]
        self.assertIn(["modified", ">=", "2026-10-01"], lines)
        self.assertIn(["modified", ">=", "2026-10-01"], cancelled)

    def test_a_payout_that_left_a_line_off_settles_nothing(self):
        self.press()
        self.s.sale("POS Invoice", "SP-5", [("m7", "MILK", 1.5)], day="2026-10-26")   # sold after the work-out
        self.s.payouts["SUP-P-1"].update(paid_with="Cash", paid_on="2026-10-31")
        self.assertIn("Paid:", self.press("pay")[1]["message"]["body"])
        self.assertIsNone(self.s.payouts["SUP-P-1"]["settled_to"])

    def test_a_cancelled_sale_is_taken_back_however_long_ago_until_a_complete_payout_carries_it(self):
        self.press()
        self.s.sale("POS Invoice", "SP-5", [("m7", "MILK", 1.5)], day="2026-10-26")   # sold after the work-out:
        self.s.payouts["SUP-P-1"].update(paid_with="Cash", paid_on="2026-10-31")         # the payout is not complete
        self.press("pay")
        self.assertIsNone(self.s.payouts["SUP-P-1"]["settled_to"])
        head = next(h for h in self.s.heads["POS Invoice"] if h["name"] == "SP-2")
        head["docstatus"], head["modified"] = 2, "2026-10-15 10:00:00"                 # weeks ago: no window yet
        self.s.payout("SUP-P-2", consignor="S1")
        self.press(name="SUP-P-2")
        self.assertEqual(self.lines("SUP-P-2"), {"m2/1": ("Taken back", 0, None, -0.9, None),
                                                 "m7": ("Sale", 1.0, 0.9, 0.9, None)})
        self.s.payouts["SUP-P-2"].update(paid_with="Cash", paid_on="2026-11-02")
        self.assertIn("Paid:", self.press("pay", name="SUP-P-2")[1]["message"]["body"])
        self.assertIsNotNone(self.s.payouts["SUP-P-2"]["settled_to"])   # it carried every line owed, the take-back too
        self.s.payout("SUP-P-3", consignor="S1")
        self.press(name="SUP-P-3")
        self.assertEqual(self.lines("SUP-P-3"), {})           # carried by the complete payout: never twice

    def test_a_cancellation_before_the_window_is_not_read_again(self):
        self.press()
        self.s.payouts["SUP-P-1"].update(paid_with="Cash", paid_on="2026-10-31")
        self.press("pay")
        head = next(h for h in self.s.heads["POS Invoice"] if h["name"] == "SP-2")
        head["docstatus"], head["modified"] = 2, datetime.date.today().isoformat() + " 08:00:00"
        self.s.reads.clear()
        self.s.payout("SUP-P-2", consignor="S1")
        self.press(name="SUP-P-2")
        flt = [r for r in self.s.reads if r[1] == "POS Invoice" and r[2] == ("name",)]
        self.assertEqual(len(flt), 2)                # the cancelled sales, and (1.5.0) the paid lines' till orders
        self.assertEqual(self.lines("SUP-P-2"), {"m2/1": ("Taken back", 0, None, -0.9, None)})

class SupplierFolds(unittest.TestCase):
    """The review's cases: units by the case, a return across a cost change, a late submit, a late item, an old take-back."""

    setUp, tearDown, press, lines = SupplierService.setUp, SupplierService.tearDown, SupplierService.press, \
        SupplierService.lines

    def test_a_case_of_24_is_paid_and_printed_as_24_units(self):
        self.s.sale("POS Invoice", "SP-C", [("c1", "MILK", 20.0)], day="2026-10-21", qty=2, stock_qty=24)
        self.press()
        self.assertEqual(self.lines()["c1"], ("Sale", 24.0, 0.9, 21.6, None))

    def test_a_return_is_priced_on_its_sales_day_not_its_own(self):
        self.s.sale("POS Invoice", "SP-R2", [("r1", "MILK", -1.5)], day="2026-10-15", is_return=1, return_against="SP-1")
        self.press()
        self.assertEqual(self.lines()["r1"], ("Return", -1.0, 0.8, -0.8, None))   # sold 5 Oct at 0.80, never 0.90

    def _paid_once(self):
        self.press()
        self.s.payouts["SUP-P-1"].update(paid_with="Cash", paid_on="2026-10-31")
        self.assertIn("Paid:", self.press("pay")[1]["message"]["body"])
        self.s.payout("SUP-P-2", consignor="S1")

    def test_a_draft_invoice_submitted_after_the_pay_is_owed_next_time(self):
        self._paid_once()
        self.s.sale("Sales Invoice", "SS-LATE", [("s9", "MILK", 3.0)], day="2026-10-28", made="2026-10-28",
                    changed="2026-11-03", qty=2)
        self.press(name="SUP-P-2")
        self.assertEqual(set(self.lines("SUP-P-2")), {"s9"})

    def test_an_item_named_after_the_pay_brings_its_earlier_sales(self):
        self._paid_once()
        self.s.items.append({"name": "EGGS", "item_name": "Eggs", "stock_uom": "Nos", ITEM + "consignor": "S1",
                             "modified": datetime.date.today().isoformat() + " 09:00:00"})
        self.s.prices.append(price("EGGS", 2.0, "2026-09-01"))
        self.s.sale("POS Invoice", "SP-E", [("e1", "EGGS", 3.0)], day="2026-10-20", made="2026-10-20")
        self.press(name="SUP-P-2")
        self.assertEqual(set(self.lines("SUP-P-2")), {"e1"})

    def test_a_take_back_whose_paying_payout_is_old_never_flips(self):
        self.press()
        old = (datetime.date.today() - datetime.timedelta(days=consign.SETTLE_DAYS + 30)).isoformat()
        self.s.payouts["SUP-P-1"].update(paid_with="Cash", paid_on=datetime.date.today().isoformat())
        self.press("pay")
        next(h for h in self.s.heads["POS Invoice"] if h["name"] == "SP-2")["docstatus"] = 2
        self.s.sale("POS Invoice", "SP-6", [("m10", "MILK", 3.0)], day="2026-10-22", qty=2)
        self.s.payout("SUP-P-2", consignor="S1")
        self.press(name="SUP-P-2")
        self.assertEqual(self.lines("SUP-P-2"), {"m2/1": ("Taken back", 0, None, -0.9, None),
                                                 "m10": ("Sale", 2.0, 0.9, 1.8, None)})
        self.s.payouts["SUP-P-2"].update(paid_with="Cash", paid_on=datetime.date.today().isoformat())
        self.assertIn("Paid:", self.press("pay", name="SUP-P-2")[1]["message"]["body"])
        self.s.payouts["SUP-P-1"]["paid_on"] = old           # the payout that paid the sale ages out of the bound
        self.s.payout("SUP-P-3", consignor="S1")
        self.press(name="SUP-P-3")
        self.assertEqual(self.lines("SUP-P-3"), {})           # the take-back still balances it: no Correction

    def test_the_refusals_name_what_to_add(self):
        self.s.prices.append(price("MILK", 0.95, "2026-10-10"))
        out = self.press()[1]["message"]["body"]
        self.assertTrue(out.startswith("Item MILK has two different buying prices from SUP-1 from the same day"), out)
        self.assertIn("with the same Packing Unit. Keep one of the two", out)
        self.s.prices = [price("MILK", 0.8, "2026-09-01", currency="EUR"), price("BREAD", 1.1, "2026-09-01")]
        out = self.press()[1]["message"]["body"]
        self.assertEqual(out, "Item MILK's buying price from SUP-1 on 2026-10-05 is not in USD, the company's currency. "
                              "Add one in USD per Nos (Item Price), then work the payout out again.")
        self.s.prices = []
        out = self.press()[1]["message"]["body"]
        self.assertTrue(out.startswith("2 items have no single buying price from SUP-1 in USD on the day they sold: "
                                       "MILK on 2026-10-05, BREAD on 2026-10-05."), out)


class PackCosts(unittest.TestCase):
    """1.6.1. Jam at 10.00 each since January, 8.00 each by the ten since November,
    6.00 for one lot since December; 14 sold one at a time in December. Owed: 140.00."""

    def setUp(self):
        self.s = shop()
        self.s.consignors["S1"] = {"share": None, "since": "2026-01-01", "terms": consign.COST_TERMS, "supplier": "SUP-1"}
        self.s.items.append({"name": "JAM", "item_name": "Fig jam", "stock_uom": "Nos", ITEM + "consignor": "S1"})
        self.each, self.ten = price("JAM", 10, "2026-01-01"), price("JAM", 8, "2026-11-01", pack=10)
        self.lot = price("JAM", 6, "2026-12-01", lot="JAM-L1")
        self.s.sale("POS Invoice", "J-1", [("j1", "JAM", 280.0)], day="2026-12-05", qty=14)
        self.s.payout("P-1", consignor="S1", up_to="2026-12-31")
        self.svc = app.Service(CONF, self.s)

    def tearDown(self):
        consign.use_prefix("PP CSG")

    def press(self, sub="work", name="P-1"):
        raw = body(name)
        return self.svc.handle("POST", f"/csg/{sub}", signed(raw, CONF[f"PP_{sub.upper()}_SECRET"]), raw)[1]["message"]["body"]

    def owed(self, *prices, name="P-1"):
        self.s.prices = list(prices)
        self.press(name=name)
        return [(r["unit_cost"], r["payout"]) for r in self.s.payouts[name]["lines"]]

    def test_every_mix_of_prices_pays_the_price_each(self):
        both_one_day = dict(self.ten, valid_from="2026-01-01")
        for prices in ((self.each,), (self.each, self.ten), (self.ten, self.each), (self.each, both_one_day),
                       (self.each, self.lot), (self.each, self.ten, self.lot)):
            with self.subTest(prices=[(p["price_list_rate"], p["packing_unit"]) for p in prices]):
                self.assertEqual(self.owed(*prices), [(10.0, 140.0)])
        self.assertEqual(self.owed(self.ten), [(8.0, 112.0)])                   # the only one there is

    def test_a_lots_own_price_stays_on_the_site(self):
        self.s.prices = [self.lot]
        self.assertTrue(self.press().startswith("Item JAM sold on 2026-12-05 has no buying price from SUP-1 per Nos that day"))

    def test_a_payout_paid_too_little_is_cancelled_and_worked_out_again(self):
        """What the guide says to do: 112.00 was paid by 1.6.0; *Cancel* it, work out a new one, and pay the difference."""
        self.paid_low()
        day = datetime.date.today().isoformat()
        self.s.payout("P-2", consignor="S1", up_to="2026-12-31")
        self.assertIn("Nothing", self.press(name="P-2"))                               # never changed by itself
        self.assertEqual(self.s.payouts["P-2"]["lines"], [])
        self.s.payouts["P-1"].update(workflow_state=consign.CANCELLED, modified=day + " 10:00:00")
        self.press(name="P-2")
        self.assertEqual([(r["unit_cost"], r["payout"]) for r in self.s.payouts["P-2"]["lines"]], [(10.0, 140.0)])


    def paid_low(self):
        """P-1 as 1.6.0 paid it: 14 at 8.00."""
        day = datetime.date.today().isoformat()
        self.s.prices = [self.each, self.ten]
        self.press()
        self.s.payouts["P-1"]["lines"][0].update(unit_cost=8.0, payout=112.0)
        self.s.payouts["P-1"].update(workflow_state=consign.PAID, payout_total=112.0, paid_with="Cash", paid_on=day,
                                     lines_paid=1, settled_to=(datetime.date.today() - datetime.timedelta(days=1)).isoformat(),
                                     modified=day + " 09:00:00")

    def test_a_return_takes_back_what_its_sale_was_paid_at(self):
        self.paid_low()
        self.s.sale("POS Invoice", "J-R", [("jr", "JAM", -280.0)], day="2026-12-20", is_return=1, qty=14, return_against="J-1")
        self.s.payout("P-2", consignor="S1", up_to="2026-12-31")
        self.press(name="P-2")
        self.assertEqual([(r["unit_cost"], r["payout"]) for r in self.s.payouts["P-2"]["lines"]], [(8.0, -112.0)])    # never -140.00
        self.s.payouts["P-1"].update(workflow_state=consign.CANCELLED)      # put right: the sale and its return at the right cost
        self.press(name="P-2")
        self.assertEqual([(r["unit_cost"], r["payout"]) for r in self.s.payouts["P-2"]["lines"]], [(10.0, 140.0), (10.0, -140.0)])


class ThriftUnchanged(unittest.TestCase):
    """A consignor with no terms and no supplier answers exactly as 1.1 did: no tax is read for it."""

    def tearDown(self):
        consign.use_prefix("PP CSG")

    def run_one(self, listed):
        s = shop()
        s.listed = listed
        s.tax_rows = [{"parent": "PSI-1", "parenttype": "POS Invoice", "item_row": "pl1", "amount": 16.0}]
        svc = app.Service(CONF, s)
        raw = body()
        code, out = svc.handle("POST", "/csg/work", signed(raw, CONF["PP_WORK_SECRET"]), raw)
        return code, out, s

    def test_a_thrift_consignor_on_the_new_or_the_listed_version(self):
        for listed in (False, True):
            code, out, s = self.run_one(listed)
            self.assertEqual(code, 200, out)
            got = {r["sale_line"]: (r["kind"], r["sale_amount"], r["share"], r["payout"], r["unit_cost"], r["tax_amount"])
                   for r in s.payouts["CSG-P-00001"]["lines"]}
            self.assertEqual(got, {"pl1": ("Sale", 100.0, 40, 40.0, None, None), "pl3": ("Sale", 50.0, 60, 30.0, None, None),
                                   "pl4": ("Return", -25.0, 40, -10.0, None, None), "sl1": ("Sale", 10.0, 40, 4.0, None, None)})
            self.assertEqual(out["message"]["body"], "4 lines: 3 sales, 1 return. Sold for 135.00 USD; the consignor's "
                                                     "share 64.00 USD.")

    def test_a_line_worked_out_before_1_2_has_no_cost_and_still_pays(self):
        _, _, s = self.run_one(False)
        rows = s.payouts["CSG-P-00001"]["lines"]
        for r in rows[:2]:                        # worked out by 1.1: no such fields
            r.pop("unit_cost"), r.pop("tax_amount")
        for r in rows[2:]:                        # the new manifest stores a blank cost as 0
            r["unit_cost"] = 0.0
        s.payouts["CSG-P-00001"].update(paid_with="Cash", paid_on="2026-10-31")
        svc = app.Service(CONF, s)
        raw = body()
        code, out = svc.handle("POST", "/csg/pay", signed(raw, CONF["PP_PAY_SECRET"]), raw)
        self.assertIn("Paid: 64.00 USD", out["message"]["body"])


if __name__ == "__main__":
    unittest.main()
