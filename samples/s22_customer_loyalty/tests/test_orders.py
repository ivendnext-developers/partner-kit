"""What a till order earns, against the in-memory shop: once, when its goods are handed over, whatever was paid when; a sale
paid in full earns on its day and never again; a return finds the hand-over that earned though it names the order; an order
the back office delivers earns once from the daily job. The documents carry what the till writes (measured on a bench and on
a 26.12.0 site). tests/canaries.py breaks each rule and expects a failure here."""

import json
import os
import sys
import unittest
import urllib.parse
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "service")]
import loyalty  # noqa: E402
import shop as shop_client  # noqa: E402
from fake_shop import shop  # noqa: E402

L, D = loyalty.LEDGER, Decimal
DAY = "2026-12-21"


class Orders(unittest.TestCase):
    def setUp(self):
        self.t = shop()
        self.s = loyalty.Settings.load(self.t)

    def book(self, name, mode, lines, paid=0, is_return=0, **kw):
        """``lines``: [(the order's line, quantity, amount)], a hand-over's and a return's naming the order's line."""
        sign = -1 if is_return else 1
        self.t.put("POS Invoice", name, customer="C1", docstatus=1, transaction_mode=mode, is_return=is_return, posting_date=DAY,
                   modified=f"{DAY} 10:00:00", paid_amount=paid, grand_total=sign * sum(ln[2] for ln in lines), **kw,
                   items=[{"name": f"{name}-{ln[0]}", "pos_invoice_item": f"{kw.get('of', '')}-{ln[0]}", "qty": sign * ln[1],
                           "amount": sign * ln[2], "transaction_mode": mode} for ln in lines])
        return loyalty.on_sale(self.t, self.s, name, DAY)

    def order(self, name, lines, paid=50, **kw):
        return self.book(name, "Order", lines, paid, **kw)

    def hand_over(self, name, order, lines, paid=0):
        return self.book(name, "Delivery", lines, paid, custom_deliver_against=order, of=order)

    def give_back(self, name, against, lines, mode="Sale Return"):
        return self.book(name, mode, lines, is_return=1, return_against=against, of=against)

    def stands(self, spend, cash):
        rows = list(self.t.db.get(L, {}).values())
        self.assertEqual(sum((D(str(r["sale_base"])) for r in rows), D(0)), D(spend), rows)
        self.assertEqual(sum((D(str(r["amount"])) for r in rows if r["status"] in ("Pending", "Credited")), D(0)), D(cash), rows)

    def old_row(self, name, value):
        """The row 1.3.2 and earlier wrote for an order with money paid on it."""
        cash = D(value) * 2 / 100
        self.t.insert({"doctype": L, "source_key": f"POS Invoice:{name}:earn", "customer": "C1", "entry_type": "Earn",
                       "status": "Pending", "amount": cash, "earned_amount": cash, "sale_base": D(value), "against_sale": name,
                       "posting_date": DAY, "credit_on": "2027-01-05"})

    def test_an_order_earns_nothing_until_it_is_handed_over_then_once(self):
        for paid, due in ((0, 200), (50, 150), (200, 0)):
            with self.subTest(paid=paid):
                self.setUp()
                self.assertEqual(self.order("O1", [("a", 2, 200)], paid)["result"], "earns when it is handed over")
                self.assertNotIn(L, self.t.db)
                self.assertEqual(self.hand_over("D1", "O1", [("a", 2, 200)], due)["earned"], "4.00")
                self.stands("200", "4.00")

    def test_a_quotation_earns_nothing(self):
        self.book("Q1", "Quotation", [("a", 2, 200)], 10)
        self.assertNotIn(L, self.t.db)

    def test_a_payment_on_an_order_carries_no_goods_and_earns_nothing(self):
        self.assertEqual(self.book("PAY1", "AR-SO", [], 60)["result"], "nothing to earn")
        self.assertNotIn(L, self.t.db)

    def test_an_order_in_two_visits_earns_each_part_once(self):
        self.order("O1", [("a", 1, 100), ("b", 1, D("64.35"))])
        self.hand_over("D1", "O1", [("a", 1, 100)], 50)
        self.hand_over("D2", "O1", [("b", 1, D("64.35"))], D("64.35"))
        self.stands("164.35", "3.29")

    def test_a_changed_order_earns_what_was_handed_over(self):
        self.order("O1", [("a", 2, 200)])
        self.order("O2", [("a", 3, 300)], 0, custom_pos_recall_reference="O1")
        self.assertNotIn(L, self.t.db)
        self.hand_over("D1", "O2", [("a", 3, 300)], 250)
        self.stands("300", "6.00")

    def test_a_cancelled_order_earns_nothing(self):
        self.order("O1", [("a", 2, 200)])
        self.give_back("X1", "O1", [("a", 2, 200)], mode="Order")
        self.assertNotIn(L, self.t.db)

    def test_a_sale_paid_in_full_earns_on_its_day_and_not_at_its_hand_over(self):
        self.book("S1", "Sale", [("a", 2, 200)], 200)
        self.assertEqual(self.hand_over("D1", "S1", [("a", 2, 200)])["result"], "its sale earned")
        self.stands("200", "4.00")
        self.give_back("R1", "S1", [("a", 2, 200)])
        self.stands("0", "0")

    def test_a_return_of_an_orders_goods_finds_the_hand_over_though_it_names_the_order(self):
        self.order("O1", [("a", 3, 300)])
        self.hand_over("D1", "O1", [("a", 3, 300)], 250)
        self.give_back("R1", "O1", [("a", 1, 100)])
        self.stands("200", "4.00")
        self.give_back("R2", "O1", [("a", 2, 200)])
        self.stands("0", "0")
        self.assertEqual({r["against_sale"] for r in self.t.db[L].values()}, {"D1"})

    def test_a_return_goes_back_to_the_visit_that_handed_the_line_over(self):
        self.order("O1", [("a", 1, 100), ("b", 1, 100)])
        self.hand_over("D1", "O1", [("a", 1, 100)], 50)
        self.t.db["PP LYL Member"]["C1"]["plan"] = "Gold"
        self.t.db["PP LYL Plan"]["Gold"]["cash_back_percent"] = 5
        self.s = loyalty.Settings.load(self.t)
        self.hand_over("D2", "O1", [("b", 1, 100)], 100)                     # 2.00 at Bronze, then 5.00 at Gold
        self.give_back("R1", "O1", [("b", 1, 100)])
        self.stands("100", "2.00")
        self.give_back("R2", "O1", [("a", 1, 100)])
        self.stands("0", "0")

    def test_one_return_of_two_visits_takes_back_both_and_a_line_split_over_visits_its_share(self):
        self.order("O1", [("a", 3, 300), ("b", 1, D("64.35"))])
        self.hand_over("D1", "O1", [("a", 1, 100)], 50)
        self.hand_over("D2", "O1", [("a", 2, 200), ("b", 1, D("64.35"))], D("264.35"))
        self.stands("364.35", "7.29")
        self.give_back("R1", "O1", [("a", 3, 300), ("b", 1, D("64.35"))])
        self.stands("0", "0")
        rows = {r["against_sale"]: r["sale_base"] for r in self.t.db[L].values() if r["entry_type"] == "Return"}
        self.assertEqual(rows, {"D1": D("-100"), "D2": D("-264.35")})

    def test_a_return_after_the_credit_comes_off_the_balance(self):
        self.order("O1", [("a", 2, 200)])
        self.hand_over("D1", "O1", [("a", 2, 200)], 150)
        loyalty.credit_due(self.t, self.s, "2027-01-20")
        self.give_back("R1", "O1", [("a", 1, 100)])
        self.assertEqual(loyalty.balance(self.t, "C1"), (D("2.00"), D(0)))

    def test_every_event_again_changes_nothing(self):
        self.order("O1", [("a", 2, 200), ("b", 1, 50)])
        self.hand_over("D1", "O1", [("a", 2, 200)], 50)
        self.hand_over("D2", "O1", [("b", 1, 50)], 150)
        self.give_back("R1", "O1", [("a", 1, 100), ("b", 1, 50)])
        before = json.dumps(self.t.db[L], default=str, sort_keys=True)
        for name in ("O1", "D1", "D2", "R1"):
            loyalty.on_sale(self.t, self.s, name, DAY)
        self.assertEqual(json.dumps(self.t.db[L], default=str, sort_keys=True), before)
        self.stands("100", "2.00")

    def test_member_cash_on_the_order_or_at_the_hand_over_earns_nothing(self):
        self.s.wallet_mode = "Member cash"
        for where in ("O1", "D1"):
            with self.subTest(where):
                self.t.db.pop(L, None)
                self.order("O1", [("a", 2, 200)])
                self.hand_over("D1", "O1", [("a", 2, 200)], 150)
                self.t.db.pop(L)
                self.t.db["POS Invoice"][where]["payments"] = [{"mode_of_payment": "Member cash", "amount": 10}]
                loyalty.on_sale(self.t, self.s, "D1", DAY)
                self.stands("200", "0")                                     # the year's spend still counts it

    def test_the_years_spend_and_the_plan_follow_what_was_handed_over(self):
        self.order("O1", [("a", 6, 600)])
        self.hand_over("D1", "O1", [("a", 6, 600)], 550)
        self.assertEqual(loyalty.spend(self.t, self.s, "C1", "2026-12-22"), D("600"))
        loyalty.evaluate_tiers(self.t, self.s, "2026-12-22")
        self.assertEqual(self.t.db["PP LYL Member"]["C1"]["plan"], "Bronze")  # counted twice, 1,200 would read Silver

    # an order an earlier version earned on

    def test_what_an_order_earned_before_goes_back_when_its_goods_earn(self):
        self.order("O1", [("a", 3, 300)])
        self.order("O2", [("a", 2, 200)], 0, custom_pos_recall_reference="O1")
        self.old_row("O1", 300)
        self.hand_over("D1", "O2", [("a", 2, 200)], 150)
        self.stands("200", "4.00")
        loyalty.on_sale(self.t, self.s, "D1", DAY)
        self.stands("200", "4.00")

    def test_a_visit_made_before_the_order_gave_its_earning_back_earns_its_own(self):
        self.order("O1", [("a", 1, 100), ("b", 1, 64)], 164)
        self.old_row("O1", 164)                                              # the first visit found the order's row, wrote none
        self.t.put("POS Invoice", "D1", customer="C1", docstatus=1, transaction_mode="Delivery", is_return=0, posting_date=DAY,
                   grand_total=100, custom_deliver_against="O1", items=[{"name": "D1-a", "pos_invoice_item": "O1-a", "qty": 1}])
        self.hand_over("D2", "O1", [("b", 1, 64)])
        self.stands("164", "3.28")

    def test_what_an_order_earned_before_goes_back_when_it_is_cancelled(self):
        self.order("O1", [("a", 2, 200)])
        self.order("O2", [("a", 3, 300)], 0, custom_pos_recall_reference="O1")
        self.old_row("O1", 200)
        self.give_back("X1", "O2", [("a", 3, 300)], mode="Order")
        self.stands("0", "0")

    def test_goods_the_order_itself_earned_on_are_taken_back_from_it(self):
        self.order("O1", [("a", 2, 200)], 200)
        self.old_row("O1", 200)
        self.t.put("POS Invoice", "D1", customer="C1", docstatus=1, transaction_mode="Delivery", is_return=0, posting_date=DAY,
                   grand_total=200, custom_deliver_against="O1", items=[{"name": "D1-a", "pos_invoice_item": "O1-a", "qty": 2}])
        self.give_back("R1", "O1", [("a", 1, 100)])
        self.stands("100", "2.00")

    def test_a_return_never_takes_a_visit_below_what_it_earned_on(self):
        # 3 of one line and 1 of another: 1 handed over at the till, the rest by a delivery note, then all returned
        self.order("O1", [("a", 3, 300), ("b", 1, 100)], 400)
        self.hand_over("D1", "O1", [("a", 1, 100)])
        self.give_back("R1", "O1", [("a", 3, 300), ("b", 1, 100)])
        self.stands("0", "0")

    def test_a_return_of_a_line_delivered_without_the_till_leaves_the_visits_earning(self):
        self.order("O1", [("a", 1, 100), ("b", 1, 100)], 200)
        self.hand_over("D1", "O1", [("a", 1, 100)])
        self.give_back("R1", "O1", [("b", 1, 100)])
        self.stands("100", "2.00")

    # delivered without the till

    def closed(self, name, **kw):
        self.t.db["POS Invoice"][name].update(status="Closed", **kw)

    def test_an_order_the_back_office_delivered_earns_once_from_the_daily_job(self):
        self.order("O1", [("a", 2, 200)], 200)
        self.assertEqual(loyalty.earn_delivered(self.t, self.s, "2026-12-23"), [])      # not delivered yet
        self.closed("O1")
        self.assertEqual(loyalty.earn_delivered(self.t, self.s, "2026-12-22"), [])      # closed less than a day ago
        self.assertEqual(loyalty.earn_delivered(self.t, self.s, "2026-12-23"), ["O1"])
        self.assertEqual(loyalty.earn_delivered(self.t, self.s, "2026-12-24"), [])
        self.stands("200", "4.00")
        self.give_back("R1", "O1", [("a", 1, 100)])
        self.stands("100", "2.00")

    def test_the_daily_job_leaves_out_what_was_returned_before_it_ran(self):
        self.order("O1", [("a", 2, 200)], 200)
        self.closed("O1")
        self.give_back("R1", "O1", [("a", 1, 100)])
        loyalty.earn_delivered(self.t, self.s, "2026-12-23")
        self.stands("100", "2.00")
        loyalty.on_sale(self.t, self.s, "R1", DAY)                           # its event again, after the job
        self.stands("100", "2.00")

    def test_the_daily_job_leaves_out_what_was_canceled(self):
        self.order("O1", [("a", 2, 200), ("b", 1, 64)], 264)
        self.give_back("X1", "O1", [("b", 1, 64)], mode="Order")
        self.closed("O1")
        loyalty.earn_delivered(self.t, self.s, "2026-12-23")
        self.stands("200", "4.00")

    def test_the_daily_job_reads_only_the_orders_closed_lately(self):
        self.order("O1", [("a", 2, 200)], 200)
        self.closed("O1", modified="2026-12-01 10:00:00")
        self.book("S1", "Sale", [("a", 1, 100)], 100)
        self.t.db.pop(L)
        self.closed("S1")
        self.assertEqual(loyalty.earn_delivered(self.t, self.s, "2026-12-23"), [])

    def test_the_daily_job_never_counts_an_order_the_till_handed_over_or_a_replaced_one(self):
        self.order("O1", [("a", 2, 200)])
        self.order("O2", [("a", 3, 300)], 0, custom_pos_recall_reference="O1")
        self.hand_over("D1", "O2", [("a", 3, 300)], 250)
        for name in ("O1", "O2"):
            self.closed(name)
        self.assertEqual(loyalty.earn_delivered(self.t, self.s, "2026-12-23"), [])
        self.stands("300", "6.00")

    def test_the_daily_job_reads_the_orders_behind_a_changed_one(self):
        self.s.wallet_mode = "Member cash"
        self.order("O1", [("a", 2, 200)], payments=[{"mode_of_payment": "Member cash", "amount": 50}])
        self.old_row("O1", 200)
        self.order("O2", [("a", 3, 300)], 0, custom_pos_recall_reference="O1")
        self.closed("O2")
        self.assertEqual(loyalty.earn_delivered(self.t, self.s, "2026-12-23"), ["O2"])
        self.stands("300", "0")

    def test_a_busy_week_stays_under_the_sites_request_line(self):
        for i in range(180):
            self.order(f"ACC-PSINV-2026-{i:05d}", [("a", 1, 10)], 10)
            self.closed(f"ACC-PSINV-2026-{i:05d}")
        sizes, real = [], self.t.list

        def listed(dt, filters=None, fields=("name",), order_by="creation asc", limit=0):
            q = urllib.parse.urlencode({"filters": json.dumps(filters or []), "fields": json.dumps(list(fields)),
                                        "order_by": order_by, "limit_page_length": limit})
            sizes.append(len("GET " + shop_client.Shop._q(dt) + "?" + q + " HTTP/1.1"))
            return real(dt, filters, fields, order_by, limit)
        self.t.list = listed
        self.assertEqual(len(loyalty.earn_delivered(self.t, self.s, "2026-12-23")), 180)
        self.assertLess(max(sizes), 4094)


if __name__ == "__main__":
    unittest.main()
