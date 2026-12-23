"""The change test (S61 1.6): a retailer changes the payout's workflow as an administrator does in its form, and every figure
stays the unchanged workflow's.

``take`` moves a payout as the site does: only from the state it is in, only by the step's role, only while its condition
holds. (a) another role on a person's step; (b) *Checked by finance* before the payout is paid, every row that led on from
*Draft* to *Paying* or *Paid* moved to start there; (c) *Filed* after *Paid*. By hand: C1 is owed 64.00 on ``shop()``'s sales
(test_service.py), and 40% of each coat sold after.

    python3 -m unittest discover -s samples/s61_consignment_payouts/tests -p 'test_*.py'
"""

import unittest

import test_service as T  # noqa: F401  (sets the paths)
import consign

CHECKED, FILED = "Checked by finance", "Filed"
CLERK, MANAGER, FINANCE = "Accounts User", "Accounts Manager", "Finance"


class Base(unittest.TestCase):
    def setUp(self):
        self.s = T.shop()
        for kept in (self.s.heads, self.s.lines):           # the sale after the payout's date: a payout made today would hold it
            kept["POS Invoice"] = [r for r in kept["POS Invoice"] if "PSI-LATE" not in (r["name"], r.get("parent"))]
        self.svc = T.app.Service(T.CONF, self.s)
        self.steps = self.s.flow["transitions"]

    def before(self, app_row=True):
        """The guide's clicks: Approve and Reject by finance; Pay, and the app's own row to Paid, start from the new state."""
        pay = next(t for t in self.steps if t["action"] == "PP CSG Pay")
        self.steps += [dict(pay, action="Approve", next_state=CHECKED, allowed=FINANCE),
                       {"state": CHECKED, "action": "Reject", "next_state": "PP CSG Draft", "allowed": FINANCE}]
        for t in self.steps:
            if t["state"] == "PP CSG Draft" and (t is pay or (app_row and t["next_state"] == "PP CSG Paid")):
                t["state"] = CHECKED

    def after(self):
        self.steps.append({"state": "PP CSG Paid", "action": "File", "next_state": FILED, "allowed": FINANCE})

    def take(self, name, action, role):
        p = self.s.payouts[name]
        self.assertIn(action, self.s.steps(p, {role}))
        p["workflow_state"] = next(t["next_state"] for t in self.steps if t["state"] == p["workflow_state"] and t["action"] == action)
        p["modified"], p["modified_by"] = self.s.stamp(), role

    def press(self, sub, name, user="mary@shop.example"):
        raw = T.body(name, doctype=consign.CONSIGNOR if sub == "owe" else None, user=user)
        code, out = self.svc.handle("POST", f"/csg/{sub}", T.signed(raw, {"work": "w", "pay": "p", "owe": "o"}[sub] + "-secret"), raw)
        self.assertEqual(code, 200, out)
        return out["message"]["body"]

    def coat(self, line, n=100.0):
        self.s.sale("POS Invoice", "PSI-" + line, [(line, "A", n)], day="2026-10-20")

    def cancel(self, sale):
        next(h for h in self.s.heads["POS Invoice"] if h["name"] == sale)["docstatus"] = 2
        for r in self.s.lines["POS Invoice"]:
            if r["parent"] == sale:
                r["docstatus"] = 2

    def waits(self, name="CSG-P-00001", total=64.0):
        """Worked out, filled and checked by finance: it waits in the retailer's state."""
        self.press("work", name)
        p = self.s.payouts[name]
        p.update(paid_with="Cash", paid_on="2026-10-31")
        self.assertEqual(p["payout_total"], total)
        self.take(name, "Approve", FINANCE)
        return p

    def pay_step(self, name):
        """As release 26.12.0 does: the Pay step, then Pay this payout on the payout left Paying."""
        self.take(name, "PP CSG Pay", MANAGER)
        return self.press("pay", name)


class AStepBeforePaid(Base):
    def setUp(self):
        super().setUp()
        self.before()

    def test_b1_a_payout_that_waits_is_the_consignors_open_one(self):
        self.waits()
        self.coat("new")
        writes = len(self.s.writes)
        said = self.press("owe", "C1", None)
        self.assertEqual(len(self.s.payouts), 1)                     # no second payout, and nothing written on the first
        self.assertEqual(len(self.s.writes), writes)
        self.assertIn("CSG-P-00001 for this consignor is at Checked by finance and not paid yet", said)
        # one made by hand is not worked out over it either
        self.s.payout("HAND")
        self.assertIn("CSG-P-00001 for this consignor is at Checked by finance", self.press("work", "HAND"))
        self.assertFalse(self.s.payouts["HAND"]["lines"])

    def test_b2_dropped_after_a_wait_its_lines_are_owed_again(self):
        """The four sales are days old. Before 1.6 the second payout, paid first, moved the reads past them: 64.00 was never
        owed again."""
        for kept in (self.s.heads, self.s.lines):
            for r in kept["POS Invoice"] + kept["Sales Invoice"]:
                r["modified"] = r["creation"] = "2026-10-20 10:00:00"
        self.waits()
        self.coat("new")
        self.press("owe", "C1", None)
        for n in [n for n in self.s.payouts if n != "CSG-P-00001"]:
            self.s.payouts[n].update(paid_with="Cash", paid_on=T.app.datetime.date.today().isoformat())
            self.take(n, "Approve", FINANCE)
            self.pay_step(n)
        self.take("CSG-P-00001", "Reject", FINANCE)
        self.take("CSG-P-00001", "PP CSG Drop", CLERK)
        said = self.press("owe", "C1", None)
        self.assertEqual(sum(p["payout_total"] for n, p in self.s.payouts.items() if n != "CSG-P-00001"), 104.0, said)

    def test_b3_pay_on_a_draft_never_goes_round_the_step(self):
        self.press("work", "CSG-P-00001")
        p = self.s.payouts["CSG-P-00001"]
        p.update(paid_with="Cash", paid_on="2026-10-31")
        said = self.press("pay", "CSG-P-00001")
        self.assertEqual((p["workflow_state"], p.get("paid_by"), p.get("lines_paid"), p.get("checked_move")), (consign.DRAFT, None, 0, None))
        self.assertIn("Nothing was paid: in your workflow a payout at Draft does not go straight to Paid", said)
        self.assertNotIn("rights", said)
        for who in (CLERK, MANAGER):
            self.assertNotIn("PP CSG Pay", self.s.steps(p, {who}))

    def test_b3b_the_apps_own_row_left_at_draft_still_pays_a_draft(self):
        """The limit the recipe states: the site allows a row that is there, and the service may not read the workflow."""
        self.s = T.shop()
        self.svc = T.app.Service(T.CONF, self.s)
        self.steps = self.s.flow["transitions"]
        self.before(app_row=False)
        self.press("work", "CSG-P-00001")
        self.s.payouts["CSG-P-00001"].update(paid_with="Cash", paid_on="2026-10-31")
        self.assertIn("Paid: 64.00 USD", self.press("pay", "CSG-P-00001"))

    def test_b4_checked_it_is_paid_by_the_button_or_the_step(self):
        for way in (lambda n: self.press("pay", n), self.pay_step):
            self.setUp()
            p = self.waits()
            self.assertIn("Paid: 64.00 USD", way("CSG-P-00001"))
            self.assertEqual((p["workflow_state"], p["paid_by"], p["lines_paid"]), (consign.PAID, "mary@shop.example", 4))
            self.assertFalse(p.get("checked_move"))
            self.assertIn("Nothing owed", self.press("owe", "C1", None))

    def test_b5_sent_back_worked_out_again_and_paid(self):
        p = self.waits()
        self.coat("new")
        self.assertIn("This one is at Checked by finance: have it sent back to Draft first", self.press("work", "CSG-P-00001"))
        self.assertEqual(p["payout_total"], 64.0)
        self.take("CSG-P-00001", "Reject", FINANCE)
        self.press("work", "CSG-P-00001")
        self.assertEqual(p["payout_total"], 104.0)
        self.take("CSG-P-00001", "Approve", FINANCE)
        self.assertIn("Paid: 104.00 USD", self.pay_step("CSG-P-00001"))

    def test_b6_a_sale_made_meanwhile_is_on_the_next_payout(self):
        self.waits()
        self.coat("new")
        self.assertIn("Paid: 64.00 USD", self.pay_step("CSG-P-00001"))
        self.assertIn("Owed 40.00 USD on 100.00 USD", self.press("owe", "C1", None))

    def test_b7_a_sale_cancelled_meanwhile_is_not_paid(self):
        p = self.waits()
        self.cancel("PSI-1")
        said = self.press("pay", "CSG-P-00001")
        self.assertEqual((p["workflow_state"], p.get("paid_by")), (CHECKED, None))
        self.assertIn("This payout is at Checked by finance: to change it, have it sent back to Draft first.", said)

    def test_b8_a_check_that_refuses_a_paying_payout_sends_it_back_to_draft_and_finance_checks_again(self):
        p = self.waits()
        self.cancel("PSI-1")
        self.pay_step("CSG-P-00001")
        self.assertEqual(p["workflow_state"], consign.DRAFT)
        self.assertNotIn("PP CSG Pay", self.s.steps(p, {MANAGER}))

    def test_b9_two_consignors_each_wait_and_neither_holds_up_the_other(self):
        self.waits()
        self.s.consignors["C2"].update(share=25)
        self.s.payouts.pop("CSG-P-00002", None)
        self.press("owe", "C2", None)
        self.assertEqual([p["consignor"] for p in self.s.payouts.values()], ["C1", "C2"])

    def test_b10_a_mark_left_by_a_lost_answer_does_not_make_a_waiting_payout_paid(self):
        p = self.waits()
        p.update(paid_by="mary@shop.example", lines_paid=4, checked_move="Paid")
        self.assertIn("is at Checked by finance", self.press("owe", "C1", None))
        self.assertIn("Paid: 64.00 USD", self.press("pay", "CSG-P-00001"))


class AStepAfterPaid(Base):
    def setUp(self):
        super().setUp()
        self.before()
        self.after()
        self.p = self.waits()
        self.pay_step("CSG-P-00001")
        self.take("CSG-P-00001", "File", FINANCE)

    def test_c1_it_stays_paid(self):
        self.assertIn("Nothing owed", self.press("owe", "C1", None))
        self.assertIn("already paid", self.press("pay", "CSG-P-00001"))
        self.assertIn("already paid", self.press("work", "CSG-P-00001"))
        self.assertEqual((self.p["workflow_state"], self.p["payout_total"]), (FILED, 64.0))

    def test_c2_a_sale_cancelled_after_it_is_taken_back_on_the_next(self):
        gone = sum(r["payout"] for r in self.p["lines"] if r["sale"] == "PSI-1")
        self.cancel("PSI-1")
        self.coat("n1", 200.0)
        said = self.press("owe", "C1", None)
        (b,) = [p for n, p in self.s.payouts.items() if n != "CSG-P-00001"]
        self.assertEqual(b["payout_total"], 80.0 - gone, said)
        self.assertGreater(gone, 0)

    def test_c3_lines_changed_after_it_stop_the_next(self):
        self.p["lines"].pop()
        self.assertIn("Paid payout CSG-P-00001 no longer has the lines it was paid with", self.press("owe", "C1", None))


class WhatWasPaidBefore(unittest.TestCase):
    """Payouts a site already has: P1 (S1, 100.00 sold on 1 November, 40.00) and P2 (S2, 50.00 sold on the 8th, 20.00), P2
    paid on the 12th with every line it saw, so the reads start on the 11th. By hand, 40% of each sale once."""

    def setUp(self):
        self.s = T.FakeShop()
        self.s.consignors = {"C1": {"share": 40, "since": "2026-10-01"}}
        self.s.items = [{"name": "A", "item_name": "A", "modified": "2026-10-01", T.ITEM + "consignor": "C1", T.ITEM + "share": 0}]
        for n, amount, day in (("S1", 100.0, "2026-11-01"), ("S2", 50.0, "2026-11-08")):
            self.s.sale("POS Invoice", n, [(n + "-1", "A", amount)], day=day, made=day)
        self.svc = T.app.Service(T.CONF, self.s)
        self.p1 = self.s.payout("P1", up_to="2026-11-05", lines=[self.line("S1", 100.0, 40.0, "2026-11-01")], paid_with="Cash", paid_on="2026-11-05",
                                payout_total=40.0, sales_total=100.0, worked_out_by="m")
        self.p2 = self.s.payout("P2", up_to="2026-11-12", state=consign.PAID, lines=[self.line("S2", 50.0, 20.0, "2026-11-08")], paid_with="Cash",
                                paid_on="2026-11-12", payout_total=20.0, sales_total=50.0, paid_by="m", lines_paid=1,
                                settled_to="2026-11-11", modified="2026-11-12 10:00:00")

    @staticmethod
    def line(sale, amount, part, day):
        return {"sale_type": "POS Invoice", "sale": sale, "sale_row": sale + "-1", "sale_line": sale + "-1", "kind": "Sale",
                "posting_date": day, "item_code": "A", "item_name": "A", "qty": 1, "sale_amount": amount, "share": 40, "payout": part}

    press = Base.press

    def owed(self):
        said = self.press("owe", "C1", None)
        (d,) = [p for p in self.s.payouts.values() if p["workflow_state"] == consign.DRAFT]
        return d["payout_total"], said

    def test_e1_a_payout_canceled_before_a_later_one_is_filed_frees_its_lines(self):
        self.p1.update(workflow_state=consign.CANCELLED, lines_paid=1, paid_by="m", modified="2026-11-13 10:00:00")
        self.assertEqual(self.owed()[0], 40.0)
        self.s.payouts = {"P1": self.p1, "P2": self.p2}
        self.p2.update(workflow_state=FILED, modified="2026-11-14 10:00:00")        # the retailer's step after Paid
        self.assertEqual(self.owed()[0], 40.0)

    def test_e2_one_that_waited_while_a_second_was_paid_is_paid_or_worked_out_or_dropped(self):
        steps = self.s.flow["transitions"]
        steps.append(dict(next(t for t in steps if t["next_state"] == "PP CSG Paid"), state=CHECKED))
        self.p1["workflow_state"] = CHECKED
        self.assertIn("Paid: 40.00 USD", self.press("pay", "P1"))
        self.setUp()
        self.press("work", "P1")
        self.assertEqual((self.p1["payout_total"], len(self.p1["lines"])), (40.0, 1))
        self.setUp()
        self.p1.update(workflow_state=consign.CANCELLED, modified=self.s.stamp())   # sent back and dropped, never paid
        self.assertEqual(self.owed()[0], 40.0)

    def test_e3_a_paid_payout_taken_back_to_draft_keeps_its_lines(self):
        self.p1.update(lines_paid=1, paid_by="m", settled_to="2026-11-04")
        self.press("work", "P1")
        self.assertEqual((self.p1["payout_total"], len(self.p1["lines"]), self.p1["lines_paid"]), (40.0, 1, 0))

    def test_e4_a_sale_canceled_on_a_filed_payout_that_an_earlier_version_missed_is_taken_back(self):
        self.p1.update(workflow_state=FILED, lines_paid=1, paid_by="m", settled_to="2026-11-04")
        head = next(h for h in self.s.heads["POS Invoice"] if h["name"] == "S1")
        head.update(docstatus=2, modified="2026-11-08 12:00:00")
        self.s.lines["POS Invoice"][0]["docstatus"] = 2
        self.s.sale("POS Invoice", "S3", [("S3-1", "A", 300.0)], day="2026-11-20")
        self.assertEqual(self.owed()[0], 80.0)                                     # 120.00 less S1's 40.00
        # with no payout moved on, the reads are as before
        self.s.payouts = {"P1": self.p1, "P2": self.p2}
        self.p1["workflow_state"] = consign.PAID
        self.assertEqual(self.owed()[0], 120.0)


class TheRest(Base):
    def test_a_another_role_takes_pay(self):
        self.before()
        next(t for t in self.steps if t["action"] == "PP CSG Pay")["allowed"] = FINANCE
        p = self.waits()
        self.assertEqual(self.s.steps(p, {MANAGER}), [])
        self.take("CSG-P-00001", "PP CSG Pay", FINANCE)
        self.assertIn("Paid: 64.00 USD", self.press("pay", "CSG-P-00001"))

    def test_d1_the_unchanged_workflow(self):
        p = self.s.payouts["CSG-P-00001"]
        self.press("work", "CSG-P-00001")
        p.update(paid_with="Cash", paid_on="2026-10-31")
        self.assertIn("Paid: 64.00 USD", self.press("pay", "CSG-P-00001"))     # one press, as before
        self.assertEqual((p["workflow_state"], p["lines_paid"]), (consign.PAID, 4))

    def test_d2_a_draft_copied_from_a_paid_payout_is_worked_out_as_unpaid(self):
        """A site not updated yet copies *Marked paid by* and *Lines paid*."""
        self.before()
        self.s.payouts["CSG-P-00001"].update(paid_by="mary@shop.example", lines_paid=4)
        self.waits()
        self.assertIn("is at Checked by finance", self.press("owe", "C1", None))

    def test_d3_a_payout_being_paid_is_said_to_be(self):
        self.s.payouts["CSG-P-00001"]["workflow_state"] = consign.PAYING
        self.assertIn("This one is at Paying: have it sent back to Draft first", self.press("work", "CSG-P-00001"))


if __name__ == "__main__":
    unittest.main()
