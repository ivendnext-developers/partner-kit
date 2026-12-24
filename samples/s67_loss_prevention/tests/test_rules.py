"""S67's decisions, with no network: the till's records read as events, a rule met, a case's score and rows.

    python3 -m unittest discover -s samples/s67_loss_prevention/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import lpc  # noqa: E402

PROFILES = {"Store 1 — R1": "Store 1 - QM"}
SALE = {"name": "SINV-1", "owner": "ana@x", "posting_date": "2026-12-10", "posting_time": "9:05:00.123",
        "pos_profile": "Store 1 — R1", "set_warehouse": "", "custom_pos_terminal": "T1", "customer": "C1",
        "grand_total": -120.5, "currency": "KES", "modified": "2026-12-10 09:05:01.000001"}


class TillEventsTest(unittest.TestCase):
    def test_a_return_is_a_refund_and_one_with_no_receipt_is_both(self):
        ev = lpc.refund_events(dict(SALE, return_against="SINV-0"), PROFILES)
        self.assertEqual([e["kind"] for e in ev], [lpc.REFUND])
        self.assertEqual((ev[0]["amount"], ev[0]["store"], ev[0]["till"], ev[0]["cashier"], ev[0]["at"]),
                         (120.5, "Store 1 - QM", "T1", "ana@x", "2026-12-10 09:05:00"))
        ev = lpc.refund_events(SALE, PROFILES)
        self.assertEqual([e["kind"] for e in ev], [lpc.REFUND, lpc.NO_RECEIPT])
        self.assertEqual(len({e["event_key"] for e in ev}), 2)

    def test_each_void_line_in_the_remark_is_one_event_with_its_list_amount(self):
        remarks = ("Paid in cash\nVoid: MILK-1L ×2.0 (list KES 130.0): Wrong item; by ana@x; within authority\n"
                   "Void: BREAD ×1.0 (unpriced): Damaged; by ana@x; ROR-2026-00001; comment: torn bag\n"
                   "Voided by mistake")
        ev = lpc.void_events(dict(SALE, remarks=remarks), PROFILES)
        self.assertEqual([(e["kind"], e["amount"]) for e in ev], [(lpc.VOID, 130.0), (lpc.VOID, 0.0)])
        self.assertTrue(ev[1]["detail"].startswith("Void: BREAD ×1.0 (unpriced)"))
        self.assertEqual([e["event_key"] for e in ev], ["POS Invoice/SINV-1/void/1", "POS Invoice/SINV-1/void/2"])
        self.assertEqual(lpc.void_lines(None), [])

    def test_a_void_line_is_read_in_the_cashiers_language_and_with_an_open_price(self):
        lines = ["Void: DELI ×1.0 (unpriced (reported KES 250.0)): Wrong; by a; ROR-1",
                 "Anulación: LECHE ×1.0 (list KES 65.0): Error; por a; within",
                 "Annulation : LAIT ×1.0 (list KES 65.0) : Erreur ; par a ; x",
                 "إلغاء: حليب ×1.0 (list KES 65.0): خطأ؛ من a؛ x"]
        self.assertEqual([v["amount"] for v in lpc.void_lines("\n".join(lines))], [250.0, 65.0, 65.0, 65.0])
        self.assertEqual(lpc.void_lines("Markdown −5% on X (r; by a)\nWhole-sale discount 10 %: authorized by m"), [])

    def test_an_item_coming_back_that_is_taken_off_the_basket_is_no_void(self):
        """From release 27.1.0 the till remarks an item the customer was handing back, taken off again: nothing sold was
        voided. In each of the till's languages that remark has a comma before its colon, and *Void* has none."""
        back = ["Taken off, coming back: MILK ×1.0 (list KES 65.0): Kept it; by a; within authority",
                "Retirada, devuelto: LECHE ×1.0 (list KES 65.0): Error; por a; within",
                "Retiré, rendu : LAIT ×1.0 (list KES 65.0) : Erreur ; par a ; x",
                "أُزيل، مُرتجع: حليب ×1.0 (list KES 65.0): خطأ؛ من a؛ x"]
        self.assertEqual(lpc.void_lines("\n".join(back)), [])
        real = "Void: BREAD, SLICED ×2.0 (list KES 130.0): Wrong item; by a; within authority"
        ev = lpc.void_events(dict(SALE, remarks="\n".join([*back, real])), PROFILES)      # a real void on the same sale
        self.assertEqual([(e["amount"], e["event_key"]) for e in ev], [(130.0, "POS Invoice/SINV-1/void/1")])

    def test_a_manual_discount_counts_the_cashiers_sale_discount_and_the_lines_marked_by_hand(self):
        e = lpc.discount_event(dict(SALE, discount_amount=10, custom_mpos_sale_discount_pct=5),
                               [{"discount_amount": 2.5, "qty": 2}], PROFILES)
        self.assertEqual((e["kind"], e["amount"]), (lpc.DISCOUNT, 15.0))
        self.assertIn("a sale discount and 1 line discounted by hand", e["detail"])
        self.assertIsNone(lpc.discount_event(dict(SALE, discount_amount=0), [], PROFILES))

    def test_a_basket_promotion_is_no_manual_discount(self):
        self.assertIsNone(lpc.discount_event(dict(SALE, discount_amount=10), [], PROFILES))   # no cashier's stamp
        e = lpc.discount_event(dict(SALE, discount_amount=10), [{"discount_amount": 1, "qty": 1}], PROFILES)
        self.assertEqual(e["amount"], 1.0)                      # the hand line only, not the promotion

    def test_a_typed_price_counts_what_it_took_off_the_list(self):
        e = lpc.price_event(SALE, [{"custom_mpos_list_rate": 50, "custom_mpos_typed_rate": 30, "qty": 3},
                                   {"custom_mpos_list_rate": 10, "custom_mpos_typed_rate": 12, "qty": 1}], PROFILES)
        self.assertEqual((e["kind"], e["amount"]), (lpc.PRICE, 60.0))
        self.assertIsNone(lpc.price_event(SALE, [], PROFILES))

    def test_a_no_sale_open_takes_its_tills_store(self):
        e = lpc.drawer_event({"name": "CDL-1", "cashier": "ana@x", "pos_terminal": "T1", "modified": "m",
                              "cash_drawer_opening_date": "2026-12-10 10:00:00"}, {"T1": "Store 1 - QM"})
        self.assertEqual((e["kind"], e["store"], e["at"], e["till"]), (lpc.NO_SALE, "Store 1 - QM",
                                                                       "2026-12-10 10:00:00", "T1"))

    def test_only_a_managers_answer_is_an_approval_event(self):
        row = {"name": "ROR-1", "request_type": "Void Line", "requested_by": "ana@x", "resolved_approver": "mgr@x",
               "store": "S", "line_amount": 40, "resolved_on": "2026-12-10 11:00:00"}
        self.assertIsNone(lpc.request_event(dict(row, status="Pending")))
        e = lpc.request_event(dict(row, status="Approved"))
        self.assertEqual((e["kind"], e["cashier"], e["amount"]), (lpc.APPROVAL, "ana@x", 40.0))
        self.assertIn("Void Line: Approved by mgr@x", e["detail"])

    def test_an_offline_approval_names_the_till_days_cashier(self):
        e = lpc.override_log_event({"name": "MLOG-1", "user": "mgr@x", "pos_command": "Repost",
                                    "reference_doctype": "POS Opening Entry", "reference_name": "OP-1",
                                    "posting_date": "2026-12-10 12:00:00"},
                                   {"OP-1": {"user": "ana@x", "custom_active_pos_terminal": "T1"}},
                                   {"T1": "Store 1 - QM"}, PROFILES)
        self.assertEqual((e["cashier"], e["till"], e["store"]), ("ana@x", "T1", "Store 1 - QM"))

    def test_only_points_taken_out_on_a_sale_are_a_redemption(self):
        self.assertIsNone(lpc.loyalty_event({"name": "LJ-1", "customer": "C1", "loyalty_points": 50}))
        row = {"name": "LJ-2", "customer": "C1", "loyalty_points": -50, "creation": "2026-12-10 12:00",
               "transaction_type": "POS Invoice", "transaction_id": "SINV-1"}
        e = lpc.loyalty_event(row, dict(SALE, grand_total=80), PROFILES)
        self.assertEqual((e["kind"], e["customer"], e["amount"], e["sale"], e["cashier"], e["store"]),
                         (lpc.LOYALTY, "C1", 50.0, "SINV-1", "ana@x", "Store 1 - QM"))
        self.assertIsNone(lpc.loyalty_event(row, dict(SALE, is_return=1), PROFILES))     # a return's clawback

    def test_a_walk_in_customer_is_no_customer(self):
        self.assertEqual(lpc.without_walk_in(dict(SALE, customer="Walk-in"), {"Walk-in"})["customer"], "")
        self.assertEqual(lpc.without_walk_in(SALE, {"Walk-in"})["customer"], "C1")


class RuleTest(unittest.TestCase):
    RULE = {"name": "Refunds by one cashier", "title": "Refunds by one cashier", "kind": lpc.REFUND, "per": "Cashier",
            "at_least": 3, "within_hours": 8, "score": 3, "enabled": 1, "amount_at_least": 0}

    def test_a_rule_is_met_at_its_count_and_amount(self):
        self.assertFalse(lpc.met(self.RULE, 2, 500))
        self.assertTrue(lpc.met(self.RULE, 3, 0))
        self.assertFalse(lpc.met(dict(self.RULE, amount_at_least=200), 3, 199.99))
        self.assertTrue(lpc.met(dict(self.RULE, amount_at_least=200), 3, 200))

    def test_a_rule_that_cannot_count_is_left_out(self):
        self.assertTrue(lpc.rule_ok(self.RULE))
        for bad in ({"enabled": 0}, {"kind": "Theft"}, {"per": "Region"}, {"at_least": 0}, {"within_hours": 0}):
            self.assertFalse(lpc.rule_ok(dict(self.RULE, **bad)), bad)

    def test_the_pass_reads_from_an_hour_behind_its_newest_event_never_more_than_26_hours_back(self):
        now = datetime.datetime(2026, 12, 10, 12, 0, 0)
        self.assertEqual(lpc.since(now, "2026-12-10 11:30:00.5"), "2026-12-10 10:30:00")
        self.assertEqual(lpc.since(now, None), "2026-12-09 10:00:00")
        self.assertEqual(lpc.since(now, "2026-12-01 00:00:00"), "2026-12-09 10:00:00")

    def test_a_case_scores_each_rule_once_and_holds_each_event_once(self):
        c = lpc.Case(None, "Cashier", "ana@x")
        ev = [{"name": f"E{i}", "kind": lpc.REFUND, "at": f"2026-12-10 0{i}:00:00", "amount": 10, "store": "S1"}
              for i in range(1, 4)]
        self.assertEqual(c.add(ev), 3)
        self.assertEqual(c.add(ev[:2]), 0)
        self.assertTrue(c.meet(self.RULE, 3, 30))
        self.assertFalse(c.meet(self.RULE, 4, 40))
        body = c.body("2026-12-10 12:00:00")
        self.assertEqual((body["score"], body["status"], body["cashier"], body["store"], len(body["events"])),
                         (3, lpc.OPEN, "ana@x", "S1", 3))
        self.assertEqual(body["why"], "Refunds by one cashier: 3 in 8 h (+3)")

    def test_an_unchanged_case_writes_nothing_and_a_read_case_keeps_its_rows_and_owner(self):
        doc = {"name": "C1", "per": "Cashier", "cashier": "ana@x", "score": 3, "rules_met": "R1", "why": "x",
               "case_owner": "lp@x", "modified": "m1", "events": [{"name": "row1", "event": "E1"}]}
        c = lpc.Case(doc)
        self.assertIsNone(c.body("now"))
        c.add([{"name": "E2", "at": "2026-12-10 10:00:00"}])
        body = c.body("now")
        self.assertEqual([r.get("event") for r in body["events"]], ["E1", "E2"])
        self.assertEqual(body["events"][0]["name"], "row1")
        self.assertEqual(body["modified"], "m1")
        self.assertNotIn("case_owner", body)
        self.assertNotIn("status", body)

    def test_an_owner_set_on_the_rule_later_reaches_its_open_case(self):
        c = lpc.Case({"name": "C1", "per": "Cashier", "cashier": "a", "rules_met": "R1", "modified": "m"})
        self.assertFalse(c.meet({"name": "R1", "score": 3, "cases_go_to": "lp@x"}, 3, 0))
        self.assertEqual((c.body("now")["case_owner"], c.score), ("lp@x", 0))

    def test_a_new_case_counts_only_events_after_its_subjects_last_case_closed(self):
        ev = [{"name": "E1", "at": "2026-12-10 08:00:00"}, {"name": "E2", "at": "2026-12-10 10:00:00"}]
        self.assertEqual([e["name"] for e in lpc.after_close(ev, "2026-12-10 09:00:00")], ["E2"])
        self.assertEqual(len(lpc.after_close(ev, None)), 2)


class PressTest(unittest.TestCase):
    def test_a_press_names_one_sale_and_carries_the_inputs(self):
        body = {"point": "desk_action/1", "context": {"v": 1, "user": "lp@x", "idempotency_key": "k",
                                                      "inputs": {"why": "x"},
                                                      "records": [{"doctype": "POS Invoice", "name": "S1"}]}}
        self.assertEqual(lpc.press_of(body), ("S1", "lp@x", {"why": "x"}, "k"))
        for bad in ({"point": "page/1"}, {**body, "context": {**body["context"], "records": []}},
                    {**body, "context": {**body["context"], "records": [{"doctype": "Item", "name": "S1"}]}}):
            with self.assertRaises(ValueError):
                lpc.press_of(bad)

    def test_a_press_is_checked_over_its_raw_bytes_and_its_time(self):
        import base64
        import hashlib
        import hmac
        raw, ts = b'{"a":1}', "1000"
        sig = base64.b64encode(hmac.new(b"s", ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        self.assertEqual(lpc.verify(ts, sig, raw, "s", now=1000), "")
        self.assertNotEqual(lpc.verify(ts, sig, raw + b" ", "s", now=1000), "")
        self.assertNotEqual(lpc.verify(ts, sig, raw, "s", now=1000 + lpc.SKEW_S + 1), "")


if __name__ == "__main__":
    unittest.main()
