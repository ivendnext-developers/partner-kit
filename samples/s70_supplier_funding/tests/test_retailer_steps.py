"""The change test (S70 0.6): the retailer changes the claim's workflow as an administrator does in its form, and every amount
stays the unchanged workflow's.

(a) another role on a person's step (*Agree*); (b) *Area manager checked* before *Sent*, the app's own row to *Sent* moved to
start there; (c) *Part paid* after *Sent*. The claim is test_service.py's: 15 units at 2.00, 30.00 KES by hand.

    python3 -m unittest discover -s samples/s70_supplier_funding/tests -p 'test_*.py'
"""

import copy
import unittest

import test_service as T
import app
import spf

CHECKED, PAID, AREA, CLM = "Area manager checked", "Part paid", "Area Manager", "SPF-CLM-1"


class Steps(unittest.TestCase):
    def setUp(self):
        spf.use_prefix("PP SPF")
        self.shop, self.clock = T.FakeTenant(), T.Clock()
        self.svc = app.Service(T.CONF, tenant=self.shop, now=lambda: T.NOW, clock=self.clock)

    # the guide's clicks
    def before(self, move=True):
        if move:
            next(s for s in self.shop.flow if s["action"] == "Send")["state"] = CHECKED
        next(s for s in self.shop.flow if s["action"] == "Reopen")["sets"] = {spf.MARK: None}      # Draft's own Update Field, no value
        self.shop.flow += [{"state": spf.DRAFT, "action": "Approve", "next_state": CHECKED, "allowed": AREA},
                           {"state": CHECKED, "action": "Reject", "next_state": spf.DRAFT, "allowed": AREA, "sets": {spf.MARK: None}}]

    def after(self):
        self.shop.flow += [{"state": spf.SENT, "action": "Review", "next_state": PAID, "allowed": "Buyer", "sets": {spf.MARK: "Sent"}},
                           {"state": PAID, "action": "Agree", "next_state": spf.AGREED, "allowed": "Buyer"}]

    def press(self, sub, name):
        raw = T.body_for(name, spf.CLAIM if sub == "send" else spf.FUNDING)
        code, body, _ = self.svc.handle("POST", f"/spf/{sub}", T.signed(raw, T.SEND_SECRET if sub == "send" else T.SECRET), raw)
        said = T.json.loads(body)["message"]["body"]
        self.assertEqual(code, 200, said)
        self.assertFalse(said.endswith("…") and sub == "send", said)          # an answer about a claim is never cut
        return said

    def work(self, name="SPF-1"):
        return self.press("work", name)

    def send(self, name=CLM):
        return self.press("send", name)

    def claim(self, name=CLM):
        c = self.shop.claims[name]
        return c["workflow_state"], c["claim_amount"], c.get("checked_move"), c.get(spf.MARK)

    def waits(self, name=CLM, funding="SPF-1"):
        """Worked out by the promotions team and checked by the area manager."""
        self.work(funding)
        self.shop.person(name, "Approve", AREA)

    def figures(self, name=CLM, shop=None):
        c = (shop or self.shop).claims[name]
        return {k: c.get(k) for k in spf.CLAIM_FIGURES + ("supplier", "lines")}

    def as_ever(self):
        """The same claim on the unchanged workflow: the figures that every claim sent here must equal."""
        s = T.FakeTenant()
        svc = app.Service(T.CONF, tenant=s, now=lambda: T.NOW, clock=T.Clock())
        for sub, name, dt, secret in (("work", "SPF-1", spf.FUNDING, T.SECRET), ("send", CLM, spf.CLAIM, T.SEND_SECRET)):
            raw = T.body_for(name, dt)
            svc.handle("POST", f"/spf/{sub}", T.signed(raw, secret), raw)
        self.assertEqual((s.claims[CLM]["workflow_state"], s.claims[CLM]["claim_amount"]), (spf.SENT, 30.0))
        return self.figures(shop=s)

    def goods_back(self):
        """2 of 4 returned: 13 units, 26.00."""
        self.shop.returns = [{"name": "R1", "return_against": "S1", "source_line": "L1", "qty": -2}]
        self.shop.sold_lines, self.shop.sold_rows = [T.line("S1", 4, 99.2)], [T.promo_row("S1", 4, 3.2)]

    def test_a_another_role_on_agree_changes_nothing_else(self):
        next(s for s in self.shop.flow if s["action"] == "Agree")["allowed"] = AREA
        self.work()
        self.assertTrue(self.send().startswith("Checked: "))
        self.shop.person(CLM, "Agree", AREA)
        self.assertIn("was sent, so it stays as sent.", self.work())
        self.assertEqual((self.claim(), self.figures()), ((spf.AGREED, 30.0, None, "Sent"), self.as_ever()))

    def test_b1_the_button_sends_from_the_retailers_step_and_not_before_it(self):
        self.before()
        self.work()
        self.assertTrue(self.send().startswith("Not sent yet: the claim is right at 30.00 KES, and your own workflow has a step before Sent."))
        self.assertEqual(self.claim(), (spf.DRAFT, 30.0, None, None))
        self.shop.person(CLM, "Approve", AREA)
        self.assertEqual(self.send(), "Checked: SPF-CLM-1 is still right at 30.00 KES. It is now Sent: print it and give it to the supplier.")
        self.assertEqual((self.claim(), self.figures()), ((spf.SENT, 30.0, None, "Sent"), self.as_ever()))

    def test_b2_goods_back_while_it_waits_hold_the_send_until_it_is_checked_again(self):
        self.before()
        self.waits()
        self.goods_back()
        n, was = len(self.shop.writes), copy.deepcopy(self.shop.fundings["SPF-1"])
        for _ in (1, 2):
            self.assertEqual(self.send(), "Not sent: this claim is at Area manager checked with 30.00 KES, and it now comes to 26.00 KES. "
                                          "Have it sent back to Draft (a step in Actions), then press Check and send there. If the supplier already "
                                          "has it, leave it as it is.")
        self.assertEqual((len(self.shop.writes), self.claim(), self.shop.fundings["SPF-1"]), (n, (CHECKED, 30.0, None, None), was))
        self.assertTrue(self.work().startswith("Its claim SPF-CLM-1 is at Area manager checked, so it stays at 30.00 KES; the sales now give "
                                               "26.00 KES. To change it, have it sent back to Draft (a step in Actions), then press Work out again."))
        self.assertEqual((self.claim(), [w[0] for w in self.shop.writes[n:]]), ((CHECKED, 30.0, None, None), [spf.FUNDING]))
        self.shop.person(CLM, "Reject", AREA)
        self.assertIn("worked out again: 26.00 KES (it was 30.00)", self.work())
        self.assertTrue(self.send().startswith("Not sent yet: the claim is right at 26.00 KES"))      # nobody goes round the check
        self.shop.person(CLM, "Approve", AREA)
        self.assertTrue(self.send().startswith("Checked: SPF-CLM-1 is still right at 26.00 KES."))
        self.assertEqual((self.claim(), self.shop.claims[CLM]["returned_units"]), ((spf.SENT, 26.0, None, "Sent"), 2.0))

    def test_b3_a_late_sale_of_the_promotion_holds_it_too(self):
        self.before()
        self.waits()
        self.shop.rows_sold.append(T.shape(T.B, 3, 2.4))             # a till that was offline sends its sales
        self.assertIn("with 30.00 KES, and it now comes to 36.00 KES", self.send())
        self.assertEqual(self.claim(), (CHECKED, 30.0, None, None))

    def test_b4_at_its_cap_it_is_sent_with_its_lines_brought_up_to_date(self):
        self.shop.fundings["SPF-1"]["cap"] = 20
        self.before()
        self.waits()
        self.goods_back()
        self.assertIn("still right at 20.00 KES, with its lines brought up to date", self.send())
        self.assertEqual((self.claim(), self.shop.claims[CLM]["units"]), ((spf.SENT, 20.0, None, "Sent"), 13.0))

    def test_b5_another_supplier_or_another_way_to_pay_is_not_what_was_checked(self):
        for change in ({"supplier": "Another Dairy"}, {"basis": spf.FIXED, "fixed_sum": 30}):
            self.setUp()
            self.before()
            self.waits()
            self.shop.fundings["SPF-1"].update(change)
            n = len(self.shop.writes)
            self.assertTrue(self.send().startswith("Not sent: the supplier or the terms of the funding changed since this claim came to Area "
                                                   "manager checked. Have it sent back to Draft"), change)
            self.assertEqual((len(self.shop.writes), self.claim(), self.shop.claims[CLM]["supplier"]), (n, (CHECKED, 30.0, None, None), "Dairy Co"))
            self.assertTrue(self.work().startswith("Its claim SPF-CLM-1 is at Area manager checked, so it stays as it is, but the supplier or the "
                                                   "terms changed since. To change it, have it sent back to Draft"), change)

    def test_b5b_a_new_rate_cap_or_period_at_the_same_amount(self):
        for first, change in (({"cap": 20}, {"per_unit": 3}), ({}, {"cap": 30})):
            self.setUp()
            self.shop.fundings["SPF-1"].update(first)
            self.before()
            self.waits()
            self.shop.fundings["SPF-1"].update(change)
            self.assertTrue(self.send().startswith("Not sent: the supplier or the terms"), change)
        self.setUp()
        self.before()
        self.waits()
        self.shop.masters["P-MILK"]["start_date"] = "2026-11-30"
        self.assertTrue(self.send().startswith("Not sent: the supplier or the terms"))

    def test_b6_sent_twice_and_a_double_click(self):
        self.before()
        self.waits()
        self.shop.slow["Company"] = lambda: (self.shop.slow.clear(), self.send())      # the other press, from start to end
        self.assertEqual(self.send(), app.TWICE)
        n = len(self.shop.writes)
        self.assertEqual(self.send(), "SPF-CLM-1 was sent already, so it stays as sent. Nothing changed.")
        self.assertEqual((len(self.shop.writes), self.claim(), self.figures()), (n, (spf.SENT, 30.0, None, "Sent"), self.as_ever()))
        self.assertEqual(sum(w[2].get("workflow_state") == spf.SENT for w in self.shop.writes), 1)

    def test_b7_two_suppliers_on_one_promotion_one_claim_waits_and_the_other_is_sent(self):
        self.shop.masters["P-MILK"]["table_buy_items"].append({"source_type": "Item", "source_key": T.BREAD})
        self.shop.rows_sold.append(T.shape(T.A, 6, 6.0, item=T.BREAD))
        self.shop.fundings["SPF-1"]["items"] = [{"item": T.MILK}]
        self.shop.fundings["SPF-2"] = dict(self.shop.fundings["SPF-1"], name="SPF-2", supplier="Bakery Co", per_unit=1.5, items=[{"item": T.BREAD}])
        self.before()
        self.waits()
        self.waits("SPF-CLM-2", "SPF-2")
        self.assertTrue(self.send("SPF-CLM-2").startswith("Checked: SPF-CLM-2 is still right at 9.00 KES."))
        self.assertEqual((self.claim(), self.claim("SPF-CLM-2")), ((CHECKED, 30.0, None, None), (spf.SENT, 9.0, None, "Sent")))
        self.send()
        self.assertEqual((self.claim(), self.figures()), ((spf.SENT, 30.0, None, "Sent"), self.as_ever()))
        self.assertEqual(self.shop.claims["SPF-CLM-2"]["supplier"], "Bakery Co")

    def test_b8_the_next_promotions_claim_while_one_waits(self):
        self.before()
        self.waits()
        self.shop.masters["P-NEXT"] = T.master(name="P-NEXT", start_date="2026-12-08", end_date="2026-12-09")
        self.shop.fundings["SPF-2"] = dict(self.shop.fundings["SPF-1"], name="SPF-2", promotion="P-NEXT", status=spf.AGREED_TERMS, like_funding="SPF-1")
        self.waits("SPF-CLM-2", "SPF-2")
        self.assertEqual(self.shop.fundings["SPF-2"]["forecast_funding"], 30.0)
        self.assertTrue(self.send("SPF-CLM-2").startswith("Checked: "))
        self.assertEqual((self.claim()[0], len(self.shop.claims)), (CHECKED, 2))
        self.work()                                                                    # never a second claim for the first
        self.assertEqual(len(self.shop.claims), 2)
        self.send()
        self.assertEqual((self.claim()[0], self.figures()), (spf.SENT, self.as_ever()))

    def test_b9_the_apps_row_left_out_of_the_retailers_step_and_a_second_check(self):
        finance = "Checked by finance"
        self.before()
        next(s for s in self.shop.flow if s["action"] == "Send")["state"] = finance
        self.shop.flow.append({"state": CHECKED, "action": "Approve", "next_state": finance, "allowed": "Finance"})
        self.waits()
        self.assertEqual(self.send(), "Not sent: the claim is right at 30.00 KES. If another step comes before Sent, have it taken under Actions, "
                                      "then press Check and send again. If none does, and it was never sent, ask your administrator to start the Send "
                                      "step at Area manager checked.")
        self.assertEqual(self.claim(), (CHECKED, 30.0, None, None))
        self.shop.person(CLM, "Approve", "Finance")
        self.send()
        self.assertEqual((self.claim()[0], self.figures()), (spf.SENT, self.as_ever()))

    def test_b10_a_row_left_at_draft_still_sends_a_draft(self):
        """The limit the guide states: the site allows a row that is there, and the service may not read the workflow."""
        self.before(move=False)
        self.work()
        self.assertTrue(self.send().startswith("Checked: "))

    def test_b11_no_answer_is_cut_whatever_the_state_is_called(self):
        long = "Checked and approved by the area manager for the northern region of the country"
        self.before()
        self.waits()
        self.shop.claims[CLM].update(workflow_state=long)
        self.shop.fundings["SPF-1"]["per_unit"] = 12345678.9
        self.assertIn("it now comes to 185,185,183.50 KES", self.send())                 # press() refuses a cut answer
        self.shop.fundings["SPF-1"]["per_unit"] = 2
        self.shop.fundings["SPF-1"]["supplier"] = "Another"
        self.assertIn("Have it sent back to Draft", self.send())
        self.shop.fundings["SPF-1"]["supplier"] = "Dairy Co"
        self.assertIn("start the Send step at", self.send())

    def test_b12_work_out_never_writes_over_the_check_made_meanwhile(self):
        self.before()
        self.work()
        self.goods_back()
        real = self.shop.doc

        def doc(doctype, name, timeout=None):                        # approved right after Work out read the claim in Draft
            got = real(doctype, name, timeout)
            if doctype == spf.CLAIM:
                self.shop.doc = real
                self.shop.person(CLM, "Approve", AREA)
            return got
        self.shop.doc = doc
        self.assertEqual(self.work(), app.MEANWHILE)
        self.assertEqual(self.claim(), (CHECKED, 30.0, None, None))
        self.assertIn("with 30.00 KES, and it now comes to 26.00 KES", self.send())

    def test_c1_moved_on_after_sent_it_stays_sent(self):
        self.after()
        self.work()
        self.send()
        self.shop.person(CLM, "Review", "Buyer")
        self.goods_back()
        n = len(self.shop.writes)
        self.assertEqual(self.send(), "SPF-CLM-1 was sent already, so it stays as sent. Nothing changed. If it was reopened since: have it sent back to "
                                      "Draft (a step in Actions), then press Check and send there.")
        self.assertIn("was sent, so it stays as sent at 30.00 KES; the sales now give 26.00 KES.", self.work())
        self.assertEqual((self.claim(), [w[0] for w in self.shop.writes[n:]]), ((PAID, 30.0, None, "Sent"), [spf.FUNDING]))
        self.shop.person(CLM, "Agree", "Buyer")
        self.assertEqual((self.claim(), self.figures()), ((spf.AGREED, 30.0, None, "Sent"), self.as_ever()))

    def test_c2_reopened_it_is_checked_again_and_sent_at_the_new_amount(self):
        self.before()
        self.waits()
        self.send()
        self.shop.person(CLM, "Reopen", "Buyer")
        self.goods_back()
        self.assertIn("now comes to 26.00 KES, and it was 30.00 KES", self.send())
        self.shop.person(CLM, "Approve", AREA)
        self.assertTrue(self.send().startswith("Checked: "))
        self.assertEqual(self.claim(), (spf.SENT, 26.0, None, "Sent"))

    def test_c3_reopened_on_a_workflow_that_leaves_the_mark(self):
        """The workflow as it ships has no Update Field on *Draft*: any press there clears the mark, and one that reached the
        retailer's step with no press says the way out."""
        self.before()
        for s in self.shop.flow:
            s.pop("sets", None)
        self.waits()
        self.send()
        self.shop.person(CLM, "Reopen", "Buyer")
        self.assertEqual(self.claim(), (spf.DRAFT, 30.0, None, "Sent"))
        self.shop.person(CLM, "Approve", AREA)
        self.assertIn("If it was reopened since: have it sent back to Draft", self.send())
        self.shop.person(CLM, "Reject", AREA)
        self.work()                                                                    # nothing else changed: the mark alone goes
        self.assertEqual(self.claim(), (spf.DRAFT, 30.0, None, None))
        self.shop.person(CLM, "Approve", AREA)
        self.assertTrue(self.send().startswith("Checked: "))
        self.assertEqual((self.claim(), self.figures()), ((spf.SENT, 30.0, None, "Sent"), self.as_ever()))

    def test_c3b_reopened_and_pressed_in_draft_it_is_not_taken_for_sent(self):
        self.before()
        for s in self.shop.flow:
            s.pop("sets", None)
        self.waits()
        self.send()
        self.shop.person(CLM, "Reopen", "Buyer")
        self.assertTrue(self.send().startswith("Not sent yet"))
        self.shop.person(CLM, "Approve", AREA)
        self.assertTrue(self.send().startswith("Checked: "))
        self.assertEqual((self.claim(), self.figures()), ((spf.SENT, 30.0, None, "Sent"), self.as_ever()))

    def test_c4_reopened_on_the_workflow_as_it_ships_one_press_sends_it(self):
        self.work()
        self.send()
        self.shop.person(CLM, "Reopen", "Buyer")
        self.assertTrue(self.send().startswith("Checked: "))
        self.assertEqual((self.claim(), self.figures()), ((spf.SENT, 30.0, None, "Sent"), self.as_ever()))

    def test_c5_sent_and_moved_on_before_the_update_it_has_no_mark_and_nothing_on_it_changes(self):
        self.after()
        self.shop.fundings["SPF-1"]["cap"] = 20
        self.work()
        self.send()
        self.shop.person(CLM, "Review", "Buyer")
        self.shop.claims[CLM][spf.MARK] = None                       # sent by the version before, which wrote no mark
        self.goods_back()                                            # still 20.00, at its cap, on fewer units
        was = self.figures()
        self.assertIn("and it was never sent, ask your administrator", self.send())
        self.work()
        self.assertEqual((self.claim(), self.figures()), ((PAID, 20.0, None, None), was))

    def test_d_a_site_not_updated_sends_as_before(self):
        self.shop.updated = False
        self.work()
        self.assertTrue(self.send().startswith("Checked: "))
        self.assertNotIn(spf.MARK, self.shop.claims[CLM])
        self.assertEqual((self.claim()[0], self.figures()), (spf.SENT, self.as_ever()))
        self.assertIn("was sent, so it stays as sent.", self.work())


if __name__ == "__main__":
    unittest.main()
