"""S67's service against a stand-in site: the pass reads the till's records once each, a rule opens a case with its
events and score, an open case gathers its subject's other events, an outside event lands with its clip, a closed case
is stamped and a new one counts only what came after, and *Open a case* on a sale.

    python3 -m unittest discover -s samples/s67_loss_prevention/tests -p 'test_*.py'
"""

import datetime
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fakeshop as fs  # noqa: E402

app = fs.app
lpc = app.lpc
T0 = datetime.datetime(2026, 12, 10, 15, 0, 0, tzinfo=datetime.timezone.utc).timestamp()   # 18:00 in Nairobi


class Base(unittest.TestCase):
    def setUp(self):
        self.t = [T0]
        self.shop = fs.Shop(lambda: self.t[0])
        self.svc = app.Service({"PP_OPEN_SECRET": fs.OPEN_SECRET}, tenant=self.shop, now=lambda: self.t[0])
        self.shop.rule("Refunds by one cashier", lpc.REFUND, at_least=3, score=3, cases_go_to=fs.LP)
        self.shop.rule("No-sale drawer opens by one cashier", lpc.NO_SALE, at_least=3, score=2)

    def at(self, hours_ago: float) -> datetime.datetime:
        return self.shop.now() - datetime.timedelta(hours=hours_ago)

    def run_pass(self) -> dict:
        return self.svc.pass_all()["-"]

    def later(self, minutes: float):
        self.t[0] += minutes * 60


class PassTest(Base):
    def test_three_refunds_and_a_no_sale_open_in_one_shift_open_one_case_with_all_four(self):
        for i in range(3):
            self.shop.refund(f"RET-{i}", at=self.at(3 - i), against=f"SALE-{i}")
        self.shop.no_sale("CDL-1", at=self.at(1.5))
        self.shop.refund("RET-BEN", cashier=fs.BEN, at=self.at(1), against="SALE-9")
        out = self.run_pass()
        self.assertEqual((out["events"], out["opened"], out["met"]), (5, 1, 1))
        [case] = self.shop.cases()
        self.assertEqual((case["per"], case["cashier"], case["store"], case["status"], case["score"],
                          case["case_owner"]), ("Cashier", fs.ANA, fs.STORE, lpc.OPEN, 3, fs.LP))
        self.assertEqual(sorted(r["kind"] for r in case["events"]), [lpc.NO_SALE] + [lpc.REFUND] * 3)
        self.assertEqual(case["why"], "Refunds by one cashier: 3 in 8 h (+3)")
        self.assertEqual(case["opened_at"], "2026-12-10 18:00:00")

    def test_a_pass_out_of_time_leaves_the_rest_to_the_next_and_still_scores(self):
        for i in range(4):
            self.shop.refund(f"RET-{i}", at=self.at(4 - i), against="S")
        out = self.svc.pass_all(seconds=0)["-"]
        self.assertEqual((out["events"], out["failed"], out["rules"]), (0, {"the time ran out": "4 events wait for the next pass"}, 2))
        self.later(15)
        self.assertEqual(self.run_pass()["events"], 4)

    def test_a_second_pass_writes_nothing_twice(self):
        for i in range(3):
            self.shop.refund(f"RET-{i}", at=self.at(1), against="S")
        self.run_pass()
        self.later(15)
        before = len(self.shop.calls)
        out = self.run_pass()
        self.assertEqual((out["events"], out["opened"], out["cases_written"]), (0, 0, 0))
        self.assertEqual([c for c in self.shop.calls[before:] if c[0] in ("insert", "update")], [])
        self.assertEqual(len(self.shop.events()), 3)
        self.assertEqual(len(self.shop.cases()), 1)

    def test_below_the_threshold_no_case_opens_and_a_fourth_refund_joins_the_open_case(self):
        for i in range(2):
            self.shop.refund(f"RET-{i}", at=self.at(1), against="S")
        self.assertEqual(self.run_pass()["opened"], 0)
        self.shop.refund("RET-2", at=self.at(0.5), against="S")
        self.later(15)
        self.assertEqual(self.run_pass()["opened"], 1)
        self.shop.refund("RET-3", at=self.at(0.1), against="S")
        self.later(15)
        self.run_pass()
        [case] = self.shop.cases()
        self.assertEqual((len(case["events"]), case["score"]), (4, 3))

    def test_events_outside_the_window_do_not_count(self):
        self.shop.refund("RET-OLD", at=self.at(10), against="S")
        for i in range(2):
            self.shop.refund(f"RET-{i}", at=self.at(1), against="S")
        self.assertEqual(self.run_pass()["opened"], 0)

    def test_a_second_rule_met_adds_its_score_once(self):
        for i in range(3):
            self.shop.refund(f"RET-{i}", at=self.at(1), against="S")
            self.shop.no_sale(f"CDL-{i}", at=self.at(1))
        self.run_pass()
        self.later(15)
        self.run_pass()
        [case] = self.shop.cases()
        self.assertEqual(case["score"], 5)
        self.assertEqual(case["rules_met"].split("\n"), ["Refunds by one cashier", "No-sale drawer opens by one cashier"])

    def test_a_till_rule_and_a_store_rule_each_open_their_own_case(self):
        self.shop.rule("Refunds without receipt at one till", lpc.NO_RECEIPT, per="Till", at_least=2, score=3)
        self.shop.rule("Refunds at one store", lpc.REFUND, per="Store", at_least=2, score=1)
        self.shop.refund("RET-1", at=self.at(1))
        self.shop.refund("RET-2", cashier=fs.BEN, at=self.at(1))
        self.run_pass()
        per = sorted((c["per"], c.get("till") or c.get("store")) for c in self.shop.cases())
        self.assertEqual(per, [("Store", fs.STORE), ("Till", fs.TILL1)])

    def test_voids_discounts_typed_prices_approvals_and_redemptions_are_read(self):
        self.shop.rule("Voids", lpc.VOID, at_least=99)
        self.shop.rule("Discounts", lpc.DISCOUNT, at_least=99)
        self.shop.rule("Prices", lpc.PRICE, at_least=99)
        self.shop.rule("Approvals", lpc.APPROVAL, at_least=99)
        self.shop.rule("Loyalty", lpc.LOYALTY, per="Customer", at_least=99)
        self.shop.sale("S-VOID", remarks="Void: MILK ×1.0 (list KES 65.0): Wrong; by ana; within authority")
        self.shop.sale("S-DISC", discount_amount=20, custom_mpos_sale_discount_amt=20)
        self.shop.sale("S-PROMO-BASKET", discount_amount=30)          # a basket promotion: no cashier's stamp
        self.shop.sale("S-LINE", items=[{"custom_discount_source": "Manual Discount", "discount_amount": 5, "qty": 2}])
        self.shop.sale("S-PROMO", items=[{"custom_discount_source": "Promotion Discount", "discount_amount": 5, "qty": 1}])
        self.shop.sale("S-PRICE", items=[{"custom_mpos_price_intent": "Open Price", "custom_mpos_list_rate": 80,
                                          "custom_mpos_typed_rate": 0, "price_list_rate": 60, "qty": 1}])
        self.shop.put("Retail Override Request", "ROR-1", request_type="Markdown", status="Approved",
                      requested_by=fs.ANA, resolved_approver="mgr@x", store=fs.STORE, discount_value=15)
        self.shop.put("Retail Override Request", "ROR-2", request_type="Markdown", status="Pending",
                      requested_by=fs.ANA, store=fs.STORE)
        self.shop.put("Loyalty Journal", "LJ-1", customer="C1", loyalty_points=-200, transaction_type="POS Invoice",
                      transaction_id="S-DISC")
        self.shop.refund("RET-L", against="S-DISC")
        self.shop.put("Loyalty Journal", "LJ-2", customer="C1", loyalty_points=-20, transaction_type="POS Invoice",
                      transaction_id="RET-L")                          # the return's clawback: no redemption
        self.shop.put("POS Opening Entry", "OP-1", user=fs.ANA, pos_profile="Store 1 — R1",
                      custom_active_pos_terminal=fs.TILL1)
        self.shop.put("Manager Override Log", "MLOG-1", user="mgr@x", pos_command="Repost",
                      reference_doctype="POS Opening Entry", reference_name="OP-1")
        self.shop.put("Manager Override Log", "MLOG-2", user="mgr@x", pos_command="Release terminal",
                      reference_doctype="POS Terminal", reference_name=fs.TILL1)
        self.run_pass()
        got = sorted((e["kind"], e.get("sale") or e.get("customer"), e["amount"]) for e in self.shop.events())
        self.assertEqual(got, [(lpc.LOYALTY, "S-DISC", 200.0), (lpc.APPROVAL, None, 0.0), (lpc.APPROVAL, None, 15.0),
                               (lpc.DISCOUNT, "S-DISC", 20.0), (lpc.DISCOUNT, "S-LINE", 10.0),
                               (lpc.PRICE, "S-PRICE", 20.0), (lpc.REFUND, "RET-L", 50.0), (lpc.VOID, "S-VOID", 65.0)])

    def test_only_kinds_an_enabled_rule_watches_are_read(self):
        self.shop.sale("S-VOID", remarks="Void: MILK ×1.0 (list KES 65.0): Wrong; by ana; within authority")
        self.run_pass()
        self.assertEqual(self.shop.events(), [])
        self.assertFalse([c for c in self.shop.calls if c[:2] == ("rows", "POS Invoice") and "remarks" in c[2]])

    def test_a_record_type_the_site_lacks_is_skipped_and_said(self):
        self.shop.rule("Loyalty", lpc.LOYALTY, per="Customer", at_least=3)
        self.shop.fail[("rows", "Loyalty Journal")] = "missing"
        self.shop.refund("RET-1", at=self.at(1))
        out = self.run_pass()
        self.assertEqual(out["missed"], {lpc.LOYALTY: "HTTP 404"})
        self.assertEqual(out["events"], 1)

    def test_the_pass_reads_from_its_newest_event_on(self):
        self.shop.refund("RET-1", at=self.at(1), against="S")
        self.run_pass()
        self.later(120)
        self.run_pass()
        reads = [json.loads(c[2]) for c in self.shop.calls if c[:2] == ("rows", "POS Invoice")]
        starts = [f[2] for r in reads for f in r if f[0] == "modified"]
        self.assertEqual(starts[0], "2026-12-09 16:00:00")      # nothing yet: 26 hours back
        self.assertTrue(starts[-1] > "2026-12-10 16:00:00", starts[-1])   # an hour behind the newest event


    def test_a_rule_switched_on_mid_day_reads_its_kind_from_a_day_back(self):
        self.shop.refund("RET-1", at=self.at(1), against="S")
        self.run_pass()
        self.shop.sale("S-VOID", at=self.at(5), remarks="Void: MILK ×1.0 (list KES 65.0): Wrong; by a; within")
        self.shop.db["POS Invoice"]["S-VOID"]["modified"] = "2026-12-10 13:00:00.000001"   # rung and posted at 13:00
        self.shop.rule("Voids", lpc.VOID, at_least=1)
        self.later(15)
        self.run_pass()
        self.assertTrue([e for e in self.shop.events() if e["kind"] == lpc.VOID])

    def test_a_rule_for_one_store_never_scores_an_open_case_from_another_store(self):
        self.shop.rule("Refunds at store 2", lpc.REFUND, at_least=2, score=7, store=fs.STORE2)
        for i in range(3):
            self.shop.refund(f"RET-{i}", at=self.at(1), against="S")              # Ana, store 1: her case opens
        self.run_pass()
        [case] = self.shop.cases()
        self.assertEqual((case["score"], case["rules_met"]), (3, "Refunds by one cashier"))

    def test_a_rule_for_one_store_counts_that_store_only(self):
        self.shop.rule("Refunds at store 2", lpc.REFUND, per="Store", at_least=2, store=fs.STORE2)
        for i in range(2):
            self.shop.refund(f"RET-{i}", at=self.at(1), against="S")              # store 1
        self.run_pass()
        self.assertEqual([c for c in self.shop.cases() if c["per"] == "Store"], [])

    def test_a_store_case_gathers_no_other_events_and_a_till_case_only_its_kinds(self):
        self.shop.rule("Refunds at one store", lpc.REFUND, per="Store", at_least=2, score=1)
        self.shop.rule("Refunds at one till", lpc.REFUND, per="Till", at_least=2, score=1)
        for i in range(2):
            self.shop.refund(f"RET-{i}", at=self.at(1), against="S")
        self.shop.no_sale("CDL-1", at=self.at(1))
        self.run_pass()
        for c in self.shop.cases():
            if c["per"] in ("Store", "Till"):
                self.assertEqual({r["kind"] for r in c["events"]}, {lpc.REFUND}, c["per"])

    def test_a_walk_in_sale_names_no_customer(self):
        self.shop.put("POS Profile", "Store 1 — R1", warehouse=fs.STORE, customer="Walk-in")
        self.shop.refund("RET-1", at=self.at(1), against="S", customer="Walk-in")
        self.run_pass()
        self.assertFalse(self.shop.events()[0].get("customer"))

    def cash_customer(self, customer="Store B counter"):
        """Store 2's own walk-in customer, named on its Warehouse and on no till's profile."""
        self.shop.put("Warehouse", fs.STORE2, custom_cash_customer=customer)
        return customer

    def test_a_sale_on_a_stores_own_cash_customer_names_no_customer(self):
        nobody = self.cash_customer()
        self.shop.rule("Two refunds by one customer", "Refund", per="Customer", at_least=2)
        for i, c in enumerate((nobody, nobody, "Ann", "Ann")):
            self.shop.refund(f"RET-{i}", till=fs.TILL2, store=fs.STORE2, at=self.at(1 - i * 0.1), against="S", customer=c)
        self.run_pass()
        self.assertEqual(sorted(e.get("customer") or "" for e in self.shop.events()), ["", "", "Ann", "Ann"])
        self.assertEqual([c["customer"] for c in self.shop.cases() if c["per"] == "Customer"], ["Ann"])

    def test_a_site_not_updated_is_read_as_before_and_a_slow_one_stops_the_pass(self):
        nobody = self.cash_customer()
        self.shop.refund("RET-1", store=fs.STORE2, at=self.at(1), against="S", customer=nobody)
        self.shop.fail[("rows", "Warehouse")] = "lose"
        self.assertEqual(list(self.run_pass()), ["error"])
        self.assertEqual(self.shop.events(), [])            # never written with nobody's name on it
        self.shop.fail[("rows", "Warehouse")] = "refuse"
        self.run_pass()
        self.assertEqual(self.shop.events()[0]["customer"], nobody)

    def test_one_refused_event_never_stops_the_rest(self):
        for i in range(3):
            self.shop.refund(f"RET-{i}", at=self.at(1 - i * 0.1), against="S")
        orig = self.shop.insert
        def insert(doctype, body):
            if body.get("sale") == "RET-0":
                raise app.TenantError("POST -> HTTP 417", 417, "LinkValidationError")
            return orig(doctype, body)
        self.shop.insert = insert
        out = self.run_pass()
        self.assertEqual((out["events"], list(out["failed"])), (2, ["POS Invoice/RET-0/refund"]))


class MoneyBackTest(Base):
    """Every way a till gives money back, each once."""

    def test_money_given_back_each_way_counts_once(self):
        self.shop.rule("Refunds without receipt at one till", lpc.NO_RECEIPT, per="Till", at_least=99)
        back = lambda amount: {"item_code": "A", "transaction_mode": "Item Return", "amount": -amount, "qty": -1}  # noqa: E731
        bought = {"item_code": "B", "transaction_mode": "Sale", "amount": 64, "qty": 1}
        self.shop.refund("RET", against="SALE-1", total=-30.0, transaction_mode="Sale Return")
        self.shop.sale("NO-SALE", total=-160.0, transaction_mode="Item Return", items=[back(100), back(60)])
        self.shop.sale("BESIDE", total=-36.0, transaction_mode="Sale", items=[back(100), bought])
        self.shop.sale("PAID-BACK", total=0, transaction_mode="AR-SO", paid_amount=-110)
        self.shop.sale("INSTALMENT", total=0, transaction_mode="AR-SO", paid_amount=60)     # money in, not back
        self.shop.sale("CANCEL", total=-200.0, is_return=1, transaction_mode="Order", return_against="ORD", paid_amount=-50)
        self.shop.sale("CANCEL-0", total=-300.0, is_return=1, transaction_mode="Order", return_against="ORD-0", paid_amount=0)
        self.shop.sale("PLAIN", items=[bought])
        want = [(lpc.REFUND, "BESIDE", 100.0), (lpc.REFUND, "CANCEL", 50.0), (lpc.REFUND, "NO-SALE", 160.0), (lpc.REFUND, "PAID-BACK", 110.0),
                (lpc.REFUND, "RET", 30.0), (lpc.NO_RECEIPT, "BESIDE", 100.0), (lpc.NO_RECEIPT, "NO-SALE", 160.0)]
        for _ in range(2):                                      # the second pass writes nothing more
            self.run_pass()
            self.assertEqual(sorted((e["kind"], e["sale"], e["amount"]) for e in self.shop.events()), sorted(want))
            self.later(15)

    def test_refunds_with_no_sale_at_one_till_open_a_case(self):
        self.shop.rule("Refunds without receipt at one till", lpc.NO_RECEIPT, per="Till", at_least=2, score=3)
        for i in range(2):
            self.shop.sale(f"NO-SALE-{i}", total=-100.0, transaction_mode="Item Return", at=self.at(1),
                           items=[{"transaction_mode": "Item Return", "amount": -100}])
        self.run_pass()
        [case] = self.shop.cases()
        self.assertEqual((case["per"], case["till"], case["score"], len(case["events"])), ("Till", fs.TILL1, 3, 2))


class OrderTest(Base):
    def test_an_order_changed_handed_over_and_canceled_counts_what_was_given_once(self):
        self.shop.rule("Discounts", lpc.DISCOUNT, at_least=99)
        self.shop.rule("Prices", lpc.PRICE, at_least=99)
        off = lambda n: {"item_code": "A", "custom_discount_source": "Manual Discount", "discount_amount": n, "qty": 1}  # noqa: E731
        typed = {"item_code": "B", "custom_mpos_price_intent": "Open Price", "custom_mpos_list_rate": 80,
                 "custom_mpos_typed_rate": 60, "qty": 1}
        self.shop.sale("ORD-1", transaction_mode="Order", items=[off(10), typed])
        self.shop.sale("ORD-2", transaction_mode="Order", custom_pos_recall_reference="ORD-1", items=[off(10), typed])
        self.shop.sale("ORD-3", transaction_mode="Order", custom_pos_recall_reference="ORD-2", items=[off(15), typed])
        self.shop.sale("DEL-3", transaction_mode="Delivery", items=[off(15), typed])
        self.shop.sale("CAN-3", transaction_mode="Order", is_return=1, return_against="ORD-3", items=[off(15), typed],
                       paid_amount=-40)              # a deposit of 40 paid back
        self.shop.sale("QUO-1", transaction_mode="Order", custom_pos_recall_reference="A-QUOTE", items=[off(7)])
        self.run_pass()
        self.assertEqual(sorted((e["kind"], e["sale"], e["amount"]) for e in self.shop.events()),
                         [(lpc.DISCOUNT, "ORD-1", 10.0), (lpc.DISCOUNT, "ORD-3", 5.0), (lpc.DISCOUNT, "QUO-1", 7.0),
                          (lpc.PRICE, "ORD-1", 20.0), (lpc.REFUND, "CAN-3", 40.0)])

    def test_a_price_typed_on_a_return_with_no_receipt_counts(self):
        self.shop.rule("Prices", lpc.PRICE, at_least=99)
        self.shop.refund("RET-1", items=[{"item_code": "B", "custom_mpos_price_intent": "Open Price", "custom_mpos_list_rate": 80,
                                          "custom_mpos_typed_rate": 60, "qty": -1}])
        self.run_pass()
        self.assertIn((lpc.PRICE, 20.0), [(e["kind"], e["amount"]) for e in self.shop.events()])


class VoidedTest(Base):
    WHY = {"reason_type": "Void Sale", "reason_code": "Changed mind", "comment": "left the queue"}

    def ring(self):
        """The four sales voided whole of a day: kept and approved, kept by the cashier's own right, approved and not kept, and
        one that leaves nothing. Beside them a sale on hold."""
        self.shop.voided("V-1", [{"reason_type": "Line", "reason_code": "x", "comment": "y"}, self.WHY], total=80.0)
        self.shop.approval("ROR-1", "void-sale", 80, consumed_invoice="V-1")
        self.shop.voided("V-2", total=30.0)
        self.shop.approval("ROR-2", "void-sale")
        self.shop.sale("HELD", docstatus=0, remarks="Void: MILK ×1.0 (list KES 65.0): x; by a; y")

    def test_each_sale_voided_whole_is_one_event_whatever_it_left_behind(self):
        self.shop.rule("Voided", lpc.SALE_VOIDED, at_least=3)
        self.shop.rule("Approvals", lpc.APPROVAL, at_least=99)
        self.ring()
        out = self.run_pass()
        got = sorted((e["kind"], e["event_key"], e["amount"], e.get("sale"), e.get("reason"), e.get("detail")) for e in self.shop.events())
        self.assertEqual(got, [
            (lpc.SALE_VOIDED, "POS Invoice/V-2/sale-voided", 30.0, "V-2", None, None),
            (lpc.SALE_VOIDED, "Retail Override Request/ROR-1", 80.0, "V-1", "Changed mind", f"Approved by {fs.BEN}. left the queue"),
            (lpc.SALE_VOIDED, "Retail Override Request/ROR-2", 0.0, None, None,
             f"Approved by {fs.BEN}. Not kept: Save Voided Transaction was off")])
        self.assertEqual((out["opened"], self.shop.cases()[0]["cashier"]), (1, fs.ANA))

    def test_an_approval_counted_before_the_rule_was_on_stays_one_event(self):
        self.shop.rule("Approvals", lpc.APPROVAL, at_least=99)
        self.ring()
        self.run_pass()
        self.assertEqual([e["kind"] for e in self.shop.events()], [lpc.APPROVAL] * 2)       # as before, with no such rule
        self.shop.rule("Voided", lpc.SALE_VOIDED, at_least=99)
        self.later(15)
        self.shop.approval("ROR-3", "void-sale")
        self.run_pass()
        self.assertEqual(sorted((e["kind"], e["event_key"][-5:]) for e in self.shop.events()),
                         [(lpc.APPROVAL, "ROR-1"), (lpc.APPROVAL, "ROR-2"), (lpc.SALE_VOIDED, "ROR-3"), (lpc.SALE_VOIDED, "oided")])

    def test_an_approval_whose_sale_was_not_read_yet_waits(self):
        self.shop.rule("Voided", lpc.SALE_VOIDED, at_least=99)
        self.shop.approval("ROR-1", "void-sale", consumed_invoice="V-9")
        self.run_pass()
        self.assertEqual(self.shop.events(), [])

    def test_items_taken_off_before_the_whole_sale_was_voided_are_voids_and_a_sale_on_hold_has_none(self):
        self.shop.rule("Voids", lpc.VOID, at_least=99)
        self.shop.voided("V-1", remarks="Void: MILK ×1.0 (list KES 65.0): x; by a; y\nVoid: BREAD ×1.0 (list KES 9.0): x; by a; y")
        self.shop.sale("HELD", docstatus=0, remarks="Void: MILK ×1.0 (list KES 65.0): x; by a; y")
        self.run_pass()
        self.assertEqual([(e["sale"], e["amount"]) for e in self.shop.events()], [("V-1", 65.0), ("V-1", 9.0)])

    def test_reprints_and_comps_leave_the_managers_approvals_only_while_a_rule_asks_for_them(self):
        self.shop.rule("Approvals", lpc.APPROVAL, at_least=99)
        self.shop.sale("S-1", at=self.at(2), total=40.0)
        self.shop.put("Reprint Transaction Log", "RPL-1", pos_invoice="S-1", cashier=fs.ANA, manager=fs.BEN,
                      printed_on=self.at(1).isoformat(sep=" "))
        self.shop.approval("ROR-1", "reprint-receipt", verb="reprint", consumed_invoice="S-1")
        self.shop.approval("ROR-2", "check-comp", 3)
        self.run_pass()
        self.assertEqual([(e["kind"], e["amount"]) for e in self.shop.events()], [(lpc.APPROVAL, 0.0)] * 2)
        self.shop.db["PP LPC Event"].clear()
        self.shop.rule("Reprints", lpc.REPRINT, at_least=99)
        self.shop.rule("Comps", lpc.COMP, at_least=99)
        self.run_pass()
        self.assertEqual(sorted((e["kind"], e["cashier"], e["amount"]) for e in self.shop.events()),
                         [(lpc.COMP, fs.BEN, 0.0), (lpc.REPRINT, fs.ANA, 40.0)])

    def test_points_earned_are_read_for_named_customers_alone(self):
        self.shop.put("POS Profile", "Store 1 — R1", warehouse=fs.STORE, customer="Walk-in")
        self.shop.rule("Earned", lpc.EARNED, per="Customer", at_least=2)
        self.shop.sale("S-1", customer="C1")
        self.shop.sale("S-2", customer="Walk-in")
        self.shop.refund("RET-1", against="S-1", customer="C1")
        row = lambda n, points, sale, c="C1": self.shop.put("Loyalty Journal", n, customer=c, loyalty_points=points,  # noqa: E731
                                                            transaction_type="POS Invoice", transaction_id=sale)
        row("LJ-1", 40, "S-1"), row("LJ-2", 5, "S-1"), row("LJ-3", 7, "RET-1"), row("LJ-4", 9, "S-2", "Walk-in"), row("LJ-5", -3, "S-1")
        self.run_pass()
        self.assertEqual([e["amount"] for e in self.shop.events() if e["kind"] == lpc.EARNED], [40.0, 5.0])
        self.assertEqual([c["customer"] for c in self.shop.cases()], ["C1"])


    def test_an_open_cashiers_case_gathers_no_points_her_customers_earned(self):
        self.shop.rule("Earned", lpc.EARNED, per="Customer", at_least=99)
        self.shop.sale("S-1", customer="C1")
        self.shop.put("Loyalty Journal", "LJ-1", customer="C1", loyalty_points=40, transaction_type="POS Invoice", transaction_id="S-1")
        for i in range(3):
            self.shop.refund(f"RET-{i}", at=self.at(1), against="S")
        self.run_pass()
        [case] = self.shop.cases()
        self.assertIn(lpc.EARNED, [e["kind"] for e in self.shop.events()])
        self.assertEqual({x["kind"] for x in case["events"]}, {lpc.REFUND})


class NightTest(Base):
    def stock(self):
        return {e["event_key"].split("/", 1)[1]: e for e in self.shop.events() if e["source"] == lpc.STOCK}

    def next_night(self):
        self.t[0] += 86400

    def test_the_months_counts_and_write_offs_become_events_by_store_and_reason(self):
        self.shop.put("POS Profile", "Store 2 — R1", warehouse=fs.STORE2, custom_mpos_return_warehouse="Returns - QM", disabled=0)
        self.shop.put("Stock Entry Type", "Cleaning goods", purpose="Material Issue", pp_lpc_not_a_loss=1)
        self.shop.stock_entry("STE-1", [(fs.STORE, 100), (fs.STORE, 20), (fs.STORE2, 5)], kind="Write-off (damaged)")
        self.shop.stock_entry("STE-2", [("Returns - QM", 30)], day="2026-11-01")
        self.shop.put("Comment", "C-1", reference_doctype="Stock Entry", reference_name="STE-2", comment_type="Comment",
                      content='<div class="ql-editor read-mode"><p>broken in the stockroom</p></div>')
        self.shop.stock_entry("STE-3", [(fs.STORE, 1)], day="2026-10-31")                       # two months back: not read
        self.shop.stock_entry("STE-4", [(fs.STORE, 1)], kind="Cleaning goods")
        self.shop.stock_entry("STE-5", [(fs.STORE, 1)], remarks="IVENDNEXT RBO: the ingredients of 31 sales at S on D")
        self.shop.stock_entry("STE-6", [(fs.STORE, 1)], ivendnext_rpr_repair="RPR-1")
        self.shop.stock_entry("STE-7", [(fs.STORE, 1)], purpose="Material Transfer")
        self.shop.count("REC-1", [(fs.STORE, -3, -5000), (fs.STORE, 2, 4800), (fs.STORE, 0, -900)])     # the last: a price put right
        self.shop.count("REC-2", [(fs.STORE, 9, 700)], purpose="Opening Stock")
        self.assertEqual(self.run_pass()["stock"], {"done": True, "new": 4, "put_right": 0})
        self.assertEqual({k: (e["store"], e["reason"], e["loss"], e.get("short"), e.get("over")) for k, e in self.stock().items()}, {
            f"STE-1/{fs.STORE}": (fs.STORE, "Write-off (damaged)", 120.0, None, None),
            f"STE-1/{fs.STORE2}": (fs.STORE2, "Write-off (damaged)", 5.0, None, None),
            "STE-2/Returns - QM": (fs.STORE2, "See note", 30.0, None, None),
            f"REC-1/{fs.STORE}": (fs.STORE, "Count", 200.0, 5000.0, 4800.0)})
        self.assertEqual(self.stock()["STE-2/Returns - QM"]["detail"], f"broken in the stockroom; entered by {fs.BEN}")

    def test_the_stock_is_read_once_a_day_from_two_in_the_morning(self):
        self.shop.stock_entry("STE-1", [(fs.STORE, 10)])
        self.assertIn("stock", self.run_pass())
        self.later(15)
        self.assertNotIn("stock", self.run_pass())
        self.t[0] = T0 + 7.9 * 3600                                        # 01:54 the next day
        self.assertNotIn("stock", self.run_pass())
        self.later(15)
        self.assertIn("stock", self.run_pass())

    def test_the_next_night_puts_right_what_moved_and_a_canceled_one_counts_no_more(self):
        for n, v in (("STE-1", 150), ("STE-2", 40), ("STE-3", 9)):
            self.shop.stock_entry(n, [(fs.STORE, v)])
        self.shop.db["Stock Entry"]["STE-2"]["docstatus"] = 0
        self.run_pass()
        quiet = self.shop.db["Stock Entry"]["STE-1"]["modified"]
        self.shop.db["Stock Entry"]["STE-1"]["items"][0]["amount"] = 140         # valued again: *modified* does not move
        self.shop.db["Stock Entry"]["STE-1"]["modified"] = quiet
        self.shop.db["Stock Entry"]["STE-3"]["docstatus"] = 2
        self.shop.stock_entry("STE-4", [(fs.STORE2, 7)])
        self.next_night()
        self.assertEqual(self.run_pass()["stock"], {"done": True, "new": 1, "put_right": 2})
        got = {k[:5]: (e["amount"], e["loss"], e["reason"]) for k, e in self.stock().items()}
        self.assertEqual(got, {"STE-1": (140.0, 140.0, "Not given"), "STE-3": (0.0, 0.0, "Canceled"), "STE-4": (7.0, 7.0, "Not given")})
        self.shop.rule("Two write-offs", lpc.WRITE_OFF, per="Store", at_least=2, within_hours=168, score=1)
        self.shop.rule("Three write-offs", lpc.WRITE_OFF, per="Store", at_least=3, within_hours=168, score=5)
        self.later(15)
        self.run_pass()
        self.assertEqual(self.shop.cases(), [])                                   # the canceled one is no second write-off
        self.shop.db["Stock Entry"]["STE-2"]["docstatus"] = 1
        self.next_night()
        self.run_pass()
        [case] = self.shop.cases()
        self.assertEqual((case["store"], case["score"], [r["amount"] for r in case["events"]]), (fs.STORE, 1, [140.0, 40.0]))

    def test_a_site_not_updated_reads_no_stock_and_goes_on(self):
        self.shop.lacks = {("PP LPC Event", "document")}
        self.shop.stock_entry("STE-1", [(fs.STORE, 10)])
        self.shop.refund("RET-1", at=self.at(1), against="S")
        out = self.run_pass()
        self.assertEqual((out["events"], "stock" in out), (1, False))
        self.assertFalse([c for c in self.shop.calls if c[1] in ("Stock Entry", "Stock Reconciliation")])
        self.shop.lacks = set()                                                   # updated: the next pass reads it, whole
        self.later(15)
        self.assertEqual(self.run_pass()["stock"]["new"], 1)

    def test_a_site_with_no_repairs_app_is_read_without_its_field(self):
        self.shop.lacks = {("Stock Entry", "ivendnext_rpr_repair")}
        self.shop.stock_entry("STE-1", [(fs.STORE, 10)])
        self.assertEqual(self.run_pass()["stock"]["new"], 1)

    def test_a_refused_read_of_the_stock_never_stops_the_tills_events_and_is_tried_again(self):
        self.shop.fail[("rows", "Stock Entry")] = "refuse"
        self.shop.stock_entry("STE-1", [(fs.STORE, 10)])
        for i in range(3):
            self.shop.refund(f"RET-{i}", at=self.at(1), against="S")
        out = self.run_pass()
        self.assertEqual((out["opened"], list(out["stock"])), (1, ["error"]))
        self.shop.fail.clear()
        self.later(15)
        self.assertEqual(self.run_pass()["stock"]["new"], 1)

    def test_one_refused_loss_never_stops_the_night(self):
        for i in range(3):
            self.shop.stock_entry(f"STE-{i}", [(fs.STORE, 10)])
        orig = self.shop.insert
        def insert(doctype, body):
            if body.get("document") == "STE-1":
                raise app.TenantError("POST -> HTTP 417", 417, "LinkValidationError")
            return orig(doctype, body)
        self.shop.insert = insert
        self.assertEqual(self.run_pass()["stock"], {"done": True, "new": 3, "put_right": 0, "failed": ["POST -> HTTP 417"]})
        self.assertEqual(len(self.stock()), 2)

    def test_a_rule_of_a_shift_counts_the_write_off_of_the_day_before(self):
        self.shop.rule("Write-offs", lpc.WRITE_OFF, per="Store", at_least=1, within_hours=8)
        self.shop.stock_entry("OLD", [(fs.STORE, 9)], day="2026-12-07")
        self.shop.stock_entry("STE-1", [(fs.STORE, 5)])                       # booked at 09:05, read from 02:00 the night after
        self.next_night()
        self.run_pass()
        [case] = self.shop.cases()
        self.assertEqual(([r["amount"] for r in case["events"]], case["why"]), ([5.0], "Write-offs: 1 in 1 day (+1)"))

    def test_a_loss_booked_before_a_stores_case_was_closed_and_read_after_counts_for_a_new_one(self):
        self.shop.rule("Write-offs", lpc.WRITE_OFF, per="Store", at_least=1, within_hours=168)
        self.shop.stock_entry("STE-1", [(fs.STORE, 10)])
        self.run_pass()
        [case] = self.shop.cases()
        self.later(120)
        self.shop.stock_entry("STE-2", [(fs.STORE, 7)])                       # booked at 09:05, on no night yet
        self.shop.update("PP LPC Case", case["name"], {"status": "Closed", "finding": "x"})
        self.next_night()
        self.run_pass()
        self.assertEqual([[r["amount"] for r in c["events"]] for c in self.shop.cases()], [[10.0], [7.0]])

    def test_a_case_closed_as_old_as_the_rule_never_opens_again_on_the_same_loss(self):
        self.shop.rule("Write-offs", lpc.WRITE_OFF, per="Store", at_least=1, within_hours=168)
        self.t[0] += 9 * 3600                                                  # 03:00 of the 11th
        self.shop.stock_entry("STE-1", [(fs.STORE, 10)])                       # of that day, at 09:05
        self.run_pass()
        [case] = self.shop.cases()
        self.later(30)
        self.shop.update("PP LPC Case", case["name"], {"status": "Closed", "finding": "x"})
        self.run_pass()                                                        # the close is stamped at 03:30
        self.t[0] += 7 * 86400 + 5 * 3600                                      # seven days on, at 08:00: that whole day still counts
        self.run_pass()
        self.assertEqual(len(self.shop.cases()), 1)

    def test_a_night_that_runs_out_of_time_goes_on_at_the_next_pass(self):
        for i in range(90):
            self.shop.stock_entry(f"STE-{i:02d}", [(fs.STORE, 10)])
        self.assertEqual(self.svc.pass_all(seconds=0)["-"]["stock"], {"done": False, "new": 0, "put_right": 0})
        whole = self.svc.write_all
        self.svc.write_all = lambda jobs, deadline, failed: whole(jobs[:40], deadline, failed)        # the time ends part-way
        self.later(15)
        self.assertEqual(self.run_pass()["stock"], {"done": False, "new": 40, "put_right": 0})
        self.svc.write_all = whole
        self.later(15)
        self.assertEqual(self.run_pass()["stock"], {"done": True, "new": 50, "put_right": 0})

    def test_many_retailers_a_night_is_claimed_once_and_yesterdays_claim_goes(self):
        class Store:
            def __init__(self):
                self.taken = {}

            def claim(self, name, now, stale_s):
                if self.taken.get(name, 0) > now - stale_s:
                    return False
                self.taken[name] = now
                return True

            def delete(self, name):
                self.taken.pop(name, None)
        self.svc.app, self.svc.store = "acme_lpc", Store()
        now = self.shop.now()
        self.assertTrue(self.svc.night_due("a", now))
        self.assertFalse(self.svc.night_due("a", now))
        self.assertTrue(self.svc.night_due("b", now))
        self.svc.night_over("b", now, False)
        self.assertTrue(self.svc.night_due("b", now))
        tomorrow = now + datetime.timedelta(days=1)
        self.next_night()
        self.assertTrue(self.svc.night_due("a", tomorrow))
        self.svc.night_over("a", tomorrow, True)
        self.assertEqual(sorted(self.svc.store.taken), ["stock|a|2026-12-11", "stock|b|2026-12-10"])


class OutsideTest(Base):
    def test_an_outside_event_naming_a_sale_gets_its_cashier_and_lands_on_the_open_case_with_its_clip(self):
        for i in range(3):
            self.shop.refund(f"RET-{i}", at=self.at(1), against="S")
        self.run_pass()
        self.shop.put("PP LPC Event", "CCTV-1", kind=lpc.OUTSIDE, source="CCTV", at=self.at(0.5).isoformat(sep=" "),
                      sale="RET-1", clip="https://video.example/clip/42", event_key="CCTV/42",
                      detail="Refund with no customer at the counter")
        self.later(15)
        out = self.run_pass()
        self.assertEqual(out["outside_completed"], 1)
        ev = self.shop.db["PP LPC Event"]["CCTV-1"]
        self.assertEqual((ev["cashier"], ev["store"], ev["till"]), (fs.ANA, fs.STORE, fs.TILL1))
        [case] = self.shop.cases()
        row = [r for r in case["events"] if r["event"] == "CCTV-1"]
        self.assertEqual(row[0]["clip"], "https://video.example/clip/42")

    def test_a_late_clip_for_a_sale_lands_even_outside_the_window(self):
        for i in range(3):
            self.shop.refund(f"RET-{i}", at=self.at(7), against="S")
        self.run_pass()
        self.later(6 * 60)
        self.shop.put("PP LPC Event", "CCTV-2", kind=lpc.OUTSIDE, source="CCTV", at=self.at(12).isoformat(sep=" "),
                      sale="RET-0", clip="https://video.example/clip/7", event_key="CCTV/7", cashier=fs.ANA)
        self.run_pass()
        [case] = self.shop.cases()
        self.assertIn("CCTV-2", [r["event"] for r in case["events"]])

    def test_an_eas_rule_counts_only_eas_events(self):
        self.shop.rule("EAS alarms at one store", lpc.OUTSIDE, per="Store", at_least=2, within_hours=1, source="EAS")
        self.shop.put("PP LPC Event", "EAS-0", kind=lpc.OUTSIDE, source="EAS", store=fs.STORE2,
                      at=self.at(0.2).isoformat(sep=" "), event_key="EAS/0")
        self.shop.put("PP LPC Event", "CCTV-8", kind=lpc.OUTSIDE, source="CCTV", store=fs.STORE2,
                      at=self.at(0.2).isoformat(sep=" "), event_key="CCTV/8")
        self.run_pass()
        self.assertEqual(self.shop.cases(), [])

    def test_an_eas_rule_never_scores_an_open_store_case_on_cctv_events(self):
        self.shop.rule("Refunds at one store", lpc.REFUND, per="Store", at_least=1, score=1)
        self.shop.rule("EAS alarms at one store", lpc.OUTSIDE, per="Store", at_least=2, within_hours=1, source="EAS",
                       score=5)
        self.shop.refund("RET-1", at=self.at(0.5), against="S")
        self.shop.put("PP LPC Event", "EAS-0", kind=lpc.OUTSIDE, source="EAS", store=fs.STORE,
                      at=self.at(0.2).isoformat(sep=" "), event_key="EAS/0")
        self.shop.put("PP LPC Event", "CCTV-8", kind=lpc.OUTSIDE, source="CCTV", store=fs.STORE,
                      at=self.at(0.2).isoformat(sep=" "), event_key="CCTV/8")
        self.run_pass()
        [case] = [c for c in self.shop.cases() if c["per"] == "Store"]
        self.assertEqual(case["score"], 1)

    def test_an_eas_rule_counts_outside_events_by_store(self):
        self.shop.rule("EAS alarms at one store", lpc.OUTSIDE, per="Store", at_least=2, within_hours=1, source="EAS")
        for i in range(2):
            self.shop.put("PP LPC Event", f"EAS-{i}", kind=lpc.OUTSIDE, source="EAS", store=fs.STORE2,
                          at=self.at(0.2).isoformat(sep=" "), event_key=f"EAS/{i}")
        self.shop.put("PP LPC Event", "CCTV-9", kind=lpc.OUTSIDE, source="CCTV", store=fs.STORE2,
                      at=self.at(0.2).isoformat(sep=" "), event_key="CCTV/9")
        self.run_pass()
        [case] = self.shop.cases()
        self.assertEqual((case["per"], case["store"], case["score"]), ("Store", fs.STORE2, 1))


class CloseTest(Base):
    def test_a_closed_case_is_stamped_and_a_new_one_counts_only_what_came_after(self):
        for i in range(3):
            self.shop.refund(f"RET-{i}", at=self.at(2), against="S")
        self.run_pass()
        [case] = self.shop.cases()
        case.update(status=lpc.CLOSED, finding="Customer returns were genuine")
        closed_when = case["modified"][:19]                   # the save that closed it
        self.later(15)
        self.assertEqual(self.run_pass()["closed"], 1)
        self.assertEqual(self.shop.cases()[0]["closed_at"], closed_when)
        self.later(15)
        self.shop.refund("RET-3", at=self.at(0.1), against="S")     # rung after the close: it counts
        self.assertEqual(self.run_pass()["opened"], 0)
        self.later(15)
        for i in (4, 5):
            self.shop.refund(f"RET-{i}", at=self.at(0.05), against="S")
        self.assertEqual(self.run_pass()["opened"], 1)
        mine = sorted(e["name"] for e in self.shop.events() if e["sale"] in ("RET-3", "RET-4", "RET-5"))
        self.assertEqual(sorted(r["event"] for r in self.shop.cases()[1]["events"]), mine)
        self.later(15)
        self.run_pass()                                   # a pass later: still never the closed case's events
        self.assertEqual(sorted(r["event"] for r in self.shop.cases()[1]["events"]), mine)

    def test_an_edit_in_desk_meanwhile_is_never_written_over(self):
        for i in range(3):
            self.shop.refund(f"RET-{i}", at=self.at(1), against="S")
        self.run_pass()
        self.shop.refund("RET-3", at=self.at(0.5), against="S")
        case = self.shop.cases()[0]
        self.shop.hooks[("update", "PP LPC Case")] = lambda: case.update(status=lpc.INVESTIGATING,
                                                                         modified="edited in Desk")
        self.later(15)
        self.run_pass()
        case = self.shop.cases()[0]
        self.assertEqual((case["status"], len(case["events"])), (lpc.INVESTIGATING, 3))
        self.later(15)
        self.run_pass()
        self.assertEqual(len(self.shop.cases()[0]["events"]), 4)


class PressTest(Base):
    def press(self, body, secret=fs.OPEN_SECRET):
        headers, raw = fs.press(body, secret, now=self.t[0])
        return self.svc.handle("POST", "/lpc/open", headers, raw)

    def test_open_a_case_on_a_sale_makes_its_event_and_its_cashiers_case(self):
        self.shop.sale("SALE-7", cashier=fs.BEN, store=fs.STORE2, till=fs.TILL2, total=999)
        code, out = self.press(fs.press_body("SALE-7", clip="https://video.example/c/1"))
        self.assertEqual(code, 200)
        [case] = self.shop.cases()
        self.assertEqual(out["open_record"], {"doctype": "PP LPC Case", "name": case["name"]})
        self.assertEqual((case["cashier"], case["store"], case["case_owner"], case["score"]),
                         (fs.BEN, fs.STORE2, fs.LP, 0))
        self.assertIn("Flagged by hand by lp@chain.example.com on SALE-7: Customer swapped tags", case["why"])
        [ev] = self.shop.events()
        self.assertEqual((ev["kind"], ev["sale"], ev["clip"], ev["amount"]),
                         (lpc.BY_HAND, "SALE-7", "https://video.example/c/1", 999.0))
        self.assertIn("opened for ben@chain.example.com", out["message"]["body"])

    def test_the_same_press_twice_makes_one_event_and_a_second_sale_joins_the_open_case(self):
        self.shop.sale("SALE-7", cashier=fs.BEN)
        self.shop.sale("SALE-8", cashier=fs.BEN)
        self.press(fs.press_body("SALE-7"))
        self.press(fs.press_body("SALE-7"))
        self.assertEqual(self.press(fs.press_body("SALE-7"))[0], 200)
        code, out = self.press(fs.press_body("SALE-8", key="k2"))
        [case] = self.shop.cases()
        self.assertEqual((len(self.shop.events()), len(case["events"])), (2, 2))
        self.assertIn("is on ben@chain.example.com's open case", out["message"]["body"])

    def test_a_press_needs_a_reason_and_a_signature(self):
        self.shop.sale("SALE-7")
        code, out = self.press(fs.press_body("SALE-7", why=" "))
        self.assertEqual((code, out["message"]["body"]), (200, app.NO_WHY))
        code, _ = self.press(fs.press_body("SALE-7"), secret="wrong")
        self.assertEqual(code, 401)
        self.assertEqual(self.shop.cases(), [])

    def test_open_a_case_on_a_stores_own_cash_customers_sale_names_no_customer(self):
        self.shop.put("Warehouse", fs.STORE2, custom_cash_customer="Store B counter")
        for sale, customer in (("SALE-7", "Store B counter"), ("SALE-8", "Ann")):
            self.shop.sale(sale, till=fs.TILL2, store=fs.STORE2, customer=customer)
            self.assertEqual(self.press(fs.press_body(sale, key=sale))[0], 200)
        self.assertEqual([e.get("customer") or "" for e in self.shop.events()], ["", "Ann"])
        asked = [json.loads(c[2]) for c in self.shop.calls if c[:2] == ("rows", "Warehouse")]
        self.assertEqual(asked, [[["custom_cash_customer", "=", "Store B counter"]], [["custom_cash_customer", "=", "Ann"]]])

    def test_open_a_case_asks_for_the_named_fields_alone(self):
        self.shop.sale("SALE-7", cashier=fs.BEN, contact_mobile="+254 1", contact_email="c@chain.example.com")
        rows, asked = self.shop.rows, []
        self.shop.rows = lambda dt, fields, filters, **k: (asked.append((dt, list(fields), filters)), rows(dt, fields, filters, **k))[1]
        self.assertEqual(self.press(fs.press_body("SALE-7"))[0], 200)
        self.assertEqual([a[1:] for a in asked if a[0] == "POS Invoice"], [([
            "name", "owner", "posting_date", "posting_time", "pos_profile", "set_warehouse", "custom_pos_terminal", "customer",
            "grand_total", "currency", "is_return", "modified", "creation"], [["name", "=", "SALE-7"]])])
        [event] = self.shop.events()
        self.assertEqual((event["sale"], event["cashier"], event["till"], event["store"], event["amount"], event["at"][:10]),
                         ("SALE-7", fs.BEN, fs.TILL1, fs.STORE, 100.0, self.shop.now().date().isoformat()))

    def test_a_missing_sale_and_a_refused_read_answer_in_words(self):
        code, out = self.press(fs.press_body("NOPE"))
        self.assertEqual(out["message"]["body"], app.GONE)
        self.shop.sale("SALE-7")
        self.shop.fail[("rows", "POS Invoice")] = "refuse"
        code, out = self.press(fs.press_body("SALE-7"))
        self.assertEqual((code, out["message"]["body"]), (200, app.REFUSED))

    def test_health_and_unknown_routes(self):
        self.assertEqual(self.svc.handle("GET", "/health", {}, b"")[0], 200)
        self.assertEqual(self.svc.handle("POST", "/lpc/other", {}, b"")[0], 404)


if __name__ == "__main__":
    unittest.main()
