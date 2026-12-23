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
                                          "custom_mpos_typed_rate": 60, "qty": 1}])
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
