"""S61 1.6.3: a return is taken back at what its sale was paid at, whatever the share, the price or the terms are now; and the
draft that *Work out a payout* made and dated itself counts up to today again at its next press.

    python3 -m unittest discover -s samples/s61_consignment_payouts/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import consign  # noqa: E402
from test_orders import ITEM, Base, I, T, days_ago  # noqa: E402
from test_service import body, signed  # noqa: E402

TODAY = datetime.date.today()


class AReturnAsItsSaleWasPaid(Base):
    """``Base``: C1 at 40% owns A, the supplier S1 owns B at 8.00 a unit since ten days ago, 9.00 since two. A line of A is
    100.00 a unit. Each case is sold and paid first; then C1's share is 50% and the price rows read 10.00."""

    def settle(self):
        for who in ("C1", "S1"):
            self.assertIn("Paid", self.pay(self.work(who)))

    def change(self):
        self.s.consignors["C1"]["share"] = 50
        for p in self.s.prices:
            p["price_list_rate"] = 10

    def next_lines(self, who):
        p = self.work(who)
        return {r["sale_line"]: (r["kind"], r["share"], r["unit_cost"], r["payout"]) for r in self.s.payouts[p]["lines"]}

    def test_r1_paid_40_at_40_percent_the_return_takes_off_40_not_50(self):
        self.ring(T, "S1", 1, day=days_ago(5))
        self.settle()
        self.change()
        self.ring(T, "R1", 1, is_return=1, return_against="S1", day=days_ago(0), of="S1")
        self.assertEqual(self.next_lines("C1"), {"R1-A": ("Return", 40.0, None, -40.0)})
        self.assertEqual(self.next_lines("S1"), {"R1-B": ("Return", 0.0, 8.0, -8.0)})

    def test_r2_a_part_of_the_line_and_a_desk_credit_note(self):
        self.ring(I, "D1", 3, day=days_ago(5))
        self.settle()
        self.change()
        self.ring(I, "CN", 1, is_return=1, return_against="D1", day=days_ago(0))
        self.assertEqual(self.next_lines("C1"), {"CN-A": ("Return", 40.0, None, -40.0)})

    def test_r3_the_items_own_share_emptied_since(self):
        self.s.items[0][ITEM + "share"] = 60
        self.ring(T, "S1", 1, day=days_ago(5))
        self.settle()
        self.s.items[0][ITEM + "share"] = 0
        self.ring(T, "R1", 1, is_return=1, return_against="S1", day=days_ago(0), of="S1")
        self.assertEqual(self.next_lines("C1"), {"R1-A": ("Return", 60.0, None, -60.0)})

    def test_r4_an_order_is_taken_back_as_its_hand_over_was_paid_in_two_visits_too(self):
        so = lambda n: {f"{n}-{x}": f"SO-{x}" for x in "AB"}  # noqa: E731
        self.ring(T, "O1", 2, mode="Order", day=days_ago(6), order=so("O1"))
        self.ring(T, "D-O1", 2, mode="Delivery", day=days_ago(5), of="O1", order=so("D-O1"))
        self.ring(I, "SI-1", 1, day=days_ago(5), order=so("SI-1"))
        self.settle()
        self.change()
        self.ring(I, "SI-2", 1, day=days_ago(0), order=so("SI-2"))            # the second visit, not paid yet
        self.ring(T, "R-O1", 1, mode="Sale Return", is_return=1, return_against="O1", day=days_ago(0), of="O1", order=so("R-O1"))
        self.assertEqual(self.next_lines("C1"), {"SI-2-A": ("Sale", 50.0, None, 50.0), "R-O1-A": ("Return", 40.0, None, -40.0)})
        self.assertEqual(self.next_lines("S1")["R-O1-B"], ("Return", 0.0, 8.0, -8.0))

    def test_r5_a_sale_on_no_paid_payout_and_its_return_both_take_todays_share(self):
        self.ring(T, "S1", 1, day=days_ago(5))
        self.change()
        self.ring(T, "R1", 1, is_return=1, return_against="S1", day=days_ago(0), of="S1")
        self.assertEqual(self.next_lines("C1"), {"S1-A": ("Sale", 50.0, None, 50.0), "R1-A": ("Return", 50.0, None, -50.0)})

    def test_r6_a_payout_canceled_since_paid_nothing(self):
        self.ring(T, "S1", 1, day=days_ago(5))
        p = self.work("C1")
        self.pay(p)
        self.s.payouts[p]["workflow_state"] = consign.CANCELLED
        self.change()
        self.ring(T, "R1", 1, is_return=1, return_against="S1", day=days_ago(0), of="S1")
        self.assertEqual(self.next_lines("C1"), {"S1-A": ("Sale", 50.0, None, 50.0), "R1-A": ("Return", 50.0, None, -50.0)})

    def test_r7_paid_at_a_share_on_a_cost_now_and_the_other_way_round(self):
        self.ring(T, "S1", 1, day=days_ago(5))
        self.settle()
        self.s.consignors["C1"].update(terms=consign.COST_TERMS, supplier="SUP")
        self.s.consignors["S1"].update(terms=consign.SHARE_TERMS, share=50)
        self.ring(T, "R1", 1, is_return=1, return_against="S1", day=days_ago(0), of="S1")
        self.assertEqual(self.next_lines("C1"), {"R1-A": ("Return", 40.0, None, -40.0)})
        self.assertEqual(self.next_lines("S1"), {"R1-B": ("Return", 0.0, 8.0, -8.0)})

    def test_r8_the_payout_with_the_return_is_paid_and_nothing_is_left(self):
        self.ring(T, "S1", 1, day=days_ago(5))
        self.settle()
        self.change()
        self.ring(T, "R1", 1, is_return=1, return_against="S1", day=days_ago(0), of="S1")
        self.ring(T, "S2", 1, day=days_ago(0))
        p = self.work("C1")
        self.assertEqual(self.s.payouts[p]["payout_total"], 10.0)             # 50.00 of the new sale less the 40.00 paid
        self.assertIn("Paid", self.pay(p))
        self.assertEqual(self.owed()[0], 0.0)

    def test_r9_a_draft_worked_out_before_this_version_is_worked_out_again_before_it_is_paid(self):
        self.ring(T, "S1", 1, day=days_ago(5))
        self.settle()
        self.change()
        self.ring(T, "R1", 1, is_return=1, return_against="S1", day=days_ago(0), of="S1")
        self.ring(T, "S2", 2, day=days_ago(0))
        p = self.work("C1")
        for r in self.s.payouts[p]["lines"]:
            if r["kind"] == "Return":
                r.update(share=50.0, payout=-50.0)                             # as 1.6.2 wrote it
        self.s.payouts[p]["payout_total"] = 50.0
        self.assertIn("A line has changed since the payout was worked out", self.pay(p))
        self.press(name=p)
        self.assertIn("Paid: 60.00", self.pay(p))

    def test_r10_a_site_still_on_1_1_reads_no_later_field(self):
        self.ring(T, "S1", 1, day=days_ago(5))
        self.settle()
        self.change()
        self.s.listed = True
        self.ring(T, "R1", 1, is_return=1, return_against="S1", day=days_ago(0), of="S1")
        self.s.reads.clear()
        self.assertEqual(self.next_lines("C1")["R1-A"][3], -40.0)
        self.assertFalse([r for r in self.s.reads if r[0] == "rows" and r[1] == consign.LINE and "unit_cost" in r[2]])


class TheDayOfADraft(Base):
    def ask(self, who="C1"):
        raw = body(who, doctype=consign.CONSIGNOR)
        code, out = self.svc.handle("POST", "/csg/owe", signed(raw, "o-secret"), raw)
        self.assertEqual(code, 200, out)
        return out["message"]["body"], self.s.payouts[self.s.consignors[who]["owed_payout"]]

    def older(self, p, n=10):
        """The draft as the button left it ``n`` days ago."""
        p["summary"] = p["summary"].replace(consign.asked_on(TODAY), consign.asked_on(TODAY - datetime.timedelta(days=n)))
        p.update(up_to=days_ago(n), creation=days_ago(n) + " 09:00:00")

    def test_d1_the_buttons_own_draft_counts_up_to_today_again(self):
        words, p = self.ask()
        self.assertIn("Nothing owed", words)
        self.older(p)
        self.ring(T, "S1", 2, day=days_ago(1))
        words, again = self.ask()
        self.assertIs(again, p)
        self.assertEqual((p["payout_total"], p["up_to"], self.s.consignors["C1"]["owed_on"]), (80.0, TODAY.isoformat(), TODAY.isoformat()))
        self.assertIn("Owed 80.00 USD", words)
        self.assertNotIn("the day this draft is dated", words)
        self.older(p, 3)
        p["creation"] = days_ago(30) + " 09:00:00"                              # moved before: the summary says whose day it is
        self.assertEqual(self.ask()[1]["up_to"], TODAY.isoformat())

    def test_d2_a_draft_of_an_earlier_version_keeps_its_day_and_the_answer_says_so(self):
        _words, p = self.ask()
        self.older(p)
        p["summary"] = "Nothing owed: no sold line of this consignor's items is waiting to be paid up to this date."
        self.ring(T, "S1", 2, day=days_ago(1))
        words, p = self.ask()
        self.assertEqual((p["up_to"], p["payout_total"]), (days_ago(10), 0.0))
        self.assertIn("the day this draft is dated", words)

    def test_d3_a_day_the_back_office_gave_it_stays_however_often_the_counter_asks(self):
        # month end: the counter's press made the draft today, the clerk dates it yesterday, worked out by the clerk or not
        for n, worked_out in ((1, True), (1, False), (5, True)):
            self.s.payouts.clear()
            self.s.lines[T], self.s.heads[T] = [], []
            self.ring(T, "S1", 1, day=days_ago(n))
            self.ring(T, "S2", 3, day=days_ago(0))
            _words, p = self.ask()
            self.assertEqual(p["payout_total"], 160.0)
            p["up_to"] = days_ago(n)
            if worked_out:
                self.press(name=p["name"])
            for _ in range(3):
                words, p = self.ask()
                self.assertEqual((p["up_to"], p["payout_total"]), (days_ago(n), 40.0))
                self.assertIn(consign.day_words(TODAY - datetime.timedelta(days=n)) + ", the day this draft is dated", words)
            self.assertIn("Paid: 40.00", self.pay(p["name"]))

    def test_d7_a_draft_the_clerk_already_paid_from_stays_as_it_was_paid(self):
        self.ring(T, "S1", 1, day=days_ago(1))
        _words, p = self.ask()
        self.older(p, 1)
        p.update(paid_with="Cash", paid_on=days_ago(1))                         # 40.00 handed over yesterday
        self.ring(T, "S2", 1, day=days_ago(0))
        words, p = self.ask()
        self.assertEqual((p["up_to"], p["payout_total"]), (days_ago(1), 40.0))
        self.assertIn("the day this draft is dated", words)
        self.assertIn("Paid: 40.00", self.pay(p["name"]))
        self.assertEqual(self.ask()[1]["payout_total"], 40.0)                  # the new sale, on the next one

    def test_d4_a_draft_a_person_made_keeps_its_day(self):
        self.s.payout("P-9", consignor="C1", up_to=days_ago(4), owner="back@shop.example", creation=days_ago(4) + " 09:00:00")
        self.ring(T, "S1", 2, day=days_ago(1))
        self.assertEqual(self.ask()[1]["up_to"], days_ago(4))

    def test_d5_worked_out_on_the_payout_the_buttons_day_is_still_the_buttons(self):
        _words, p = self.ask()
        self.press(name=p["name"])
        self.assertIn(consign.asked_on(TODAY), p["summary"])
        self.older(p)
        p["creation"] = days_ago(30) + " 09:00:00"
        self.press(name=p["name"])
        self.assertEqual(p["up_to"], days_ago(10))                             # that button moves no day
        self.assertEqual(self.ask()[1]["up_to"], TODAY.isoformat())

    def test_d6_the_longest_answer_fits(self):
        self.s.payout("CSG-P-1234567", consignor="C1", up_to=days_ago(4), owner="back@shop.example", currency="KES")
        self.ring(T, "S1", 98765, day=days_ago(5))
        words, _p = self.ask()                                                 # cut, it would end in …
        self.assertTrue(words.endswith("on this form."), words)


if __name__ == "__main__":
    unittest.main()
