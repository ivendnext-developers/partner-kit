"""The figure: what each supplier's deliveries say an item's lead time should be. Every expected number is worked out by hand in the test."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import slt  # noqa: E402


def came(who, *orders):
    """Each order: the days it took; a list for one that came in parts; (days, by when it was asked for)."""
    out = []
    for i, x in enumerate(orders):
        days, asked = x if isinstance(x, tuple) else (x, 0)
        for d in days if isinstance(days, list) else [days]:
            out.append(slt.Came(who, f"{who}{i}", d, d <= asked))
    return out


def ask(record, *mine, others=()):
    goods = {}
    for c in [*mine, *others]:
        goods.setdefault(c.supplier, []).append(c)
    return slt.proposal(record, list(mine), lambda who, rec: slt.orders(goods[who], rec))


class FigureTest(unittest.TestCase):
    def test_too_short_takes_three_orders_and_more_than_a_fifth(self):
        p = ask(7, *came("A", 14, 16, 18))
        self.assertEqual((p.days, p.supplier, p.why), (16, "A", "3 orders took 14 to 18 days, half of them 16 or more."))
        self.assertIsNone(ask(7, *came("A", 14, 16)))                              # two orders, and the supplier has no other
        self.assertIsNone(ask(10, *came("A", 12, 12, 12)))                         # a fifth, and no more
        self.assertEqual(ask(10, *came("A", 13, 13, 13)).days, 13)

    def test_one_late_order_or_one_booked_late_moves_nothing(self):
        self.assertIsNone(ask(7, *came("A", 7, 7, 7, 7, 30)))
        self.assertIsNone(ask(7, *came("A", 6, 7, 8, 21)))                         # the middle of 7 and 8

    def test_goods_in_parts_are_one_order_and_its_middle_day_stands(self):
        self.assertEqual(slt.orders(came("A", [5, 20]), 7), {"A0": (13, False)})   # 12.5, rounded up
        self.assertEqual(slt.orders(came("A", [5, 5, 5, 9]), 7), {"A0": (7, False)})      # the days it came, each once
        self.assertIsNone(ask(7, *came("A", [14, 15, 16], [15, 16])))              # five deliveries, two orders

    def test_a_middle_between_two_days_is_rounded_up(self):
        self.assertEqual(ask(7, *came("A", 14, 15, 16, 18)).days, 16)              # 15.5

    def test_with_fewer_orders_all_the_suppliers_goods_must_say_it_too(self):
        mine = came("A", 20, 22)
        p = ask(7, *mine, others=[c._replace(order="x" + c.order) for c in came("A", 14, 15, 16)])
        self.assertEqual(p.days, 16)                                               # its own middle is 21, all five orders' 16: the smaller
        self.assertEqual(p.why, "2 orders took 20 to 22 days. All its goods: 5 orders took 14 to 22 days, half of them 16 or more.")
        self.assertIsNone(ask(7, *mine, others=[c._replace(order="x" + c.order) for c in came("A", 5, 5, 6, 7)]))

    def test_too_long_takes_six_orders_and_the_slowest_delivery_stands(self):
        p = ask(14, *came("A", 3, 4, 4, 5, 4, 5))
        self.assertEqual((p.days, p.why), (5, "6 orders took 3 to 5 days, half of them 4 or more. No delivery took longer than 5 days."))
        self.assertIsNone(ask(14, *came("A", 3, 4, 4, 5, 4)))                      # five
        self.assertIsNone(ask(14, *came("A", 3, 4, 4, 5, 4, 12)))                  # one took 12: 14 is no more than a fifth over
        self.assertEqual(ask(14, *came("A", 3, 4, 4, 5, 4, [3, 11])).days, 11)     # one part of one order

    def test_an_order_asked_for_later_counts_as_the_record(self):
        self.assertIsNone(ask(7, *came("A", (40, 45), (42, 45), (44, 45))))
        p = ask(7, *came("A", (30, 30), (34, 30), (41, 30)))                       # 7, 34, 41
        self.assertEqual((p.days, p.why), (34, "2 orders took 34 to 41 days; 1 more came by the later day you asked for and counts as 7."))
        self.assertIsNone(ask(7, *came("A", (30, 30), (32, 32), (41, 30))))        # 7, 7, 41

    def test_paperwork_says_nothing(self):
        self.assertEqual(slt.orders(came("A", 0, -2, 5), 7), {"A2": (5, False)})
        self.assertIsNone(ask(7, *came("A", 0, 0, 20, 20)))
        self.assertIsNone(ask(7, *came("A", 0, 0, 0)))

    def test_of_two_suppliers_the_one_who_brings_it_most_is_asked(self):
        self.assertIsNone(ask(7, *came("A", 14, 16, 18), *came("B", 4, 4, 5, 6)))
        p = ask(7, *came("A", 14, 16, 18, 16), *came("B", 4, 4, 5))
        self.assertEqual((p.days, p.supplier), (16, "A"))
        self.assertEqual(ask(7, *came("A", 14, 16, 18), *came("B", 20, 20, 20)).days, 20)    # as often: the slower
        p = ask(30, *came("A", 14, 16, 18, 16), *came("B", 4, 4, 5))
        self.assertEqual((p.days, p.why), (18, "7 orders took 4 to 18 days, half of them 14 or more, 1 other supplier included. No delivery took longer than 18 days."))

    def test_the_buyers_answer_stands_until_it_moves_by_more_than_a_fifth(self):
        self.assertTrue(slt.stands(12, 10) and slt.stands(8, 10) and slt.stands(16, 16))
        self.assertFalse(slt.stands(13, 10) or slt.stands(7, 10))

    def test_a_suppliers_line(self):
        self.assertEqual(slt.summary(came("A", 14, 16, 18), 7), ("3 orders took 14 to 18 days, half of them 16 or more", slt.SLOWER, "16"))
        self.assertEqual(slt.summary(came("A", 14, 18), 7).state, slt.FEW)
        self.assertEqual(slt.summary(came("A", 6, 7, 8), 7).state, slt.AS)
        self.assertEqual(slt.summary(came("A", 3, 3, 3, 3, 3, 3), 7), ("6 orders took 3 days", slt.QUICKER, "3"))
        self.assertEqual(slt.summary(came("A", 3, 3, 3, 3, 3), 7).state, slt.AS)
        self.assertEqual(slt.summary([], 7), ("No delivery in the last 90 days", slt.FEW, ""))
        self.assertEqual(slt.summary(came("A", (20, 21), (20, 21), (20, 21)), 7), ("3 orders came by the later day you asked for", slt.AS, "7"))
        self.assertEqual(slt.summary(came("A", 1), 7).took, "1 order took 1 day")
        self.assertEqual(slt.summary(came("A", 0, 0), 7).took, "Received the day it was ordered: not counted")
        self.assertEqual(slt.summary(came("A", 34, 41, (40, 45), (42, 45)), 7).took, "2 orders took 34 to 41 days; 2 more came by the later day you asked for and count as 7")

    def test_how_a_delivery_came(self):
        self.assertEqual([slt.how(*x) for x in ((None, 0, 1), ("d", 0, 0), ("d", 1, 0), ("d", 0, 1), ("d", 1, 1))], ["Never came", "On time", "Late", "Short", "Late, short"])

    def test_the_states_that_wait_stand_first(self):
        states = {slt.DECIDE, slt.TO_SAVE, slt.NOT_SAVED, *slt.ANSWERED}
        self.assertEqual(set(sorted(states, reverse=True)[:3]), set(slt.OPEN))

    def test_the_lead_time_most_items_hold(self):
        self.assertEqual([slt.most([7, 7, 14]), slt.most([7, 14]), slt.most([])], [7, 14, 0])


ROW = {"supplier": "A", "on_record": 7, "proposed": 16, "why": "w", "keep": 0, "state": slt.DECIDE, "note": "", "saved_by": "", "saved_on": None}
P16, P18, P22 = (slt.Proposal(n, "A", "w" if n == 16 else "new") for n in (16, 18, 22))
TODAY = "2027-02-10"


def settle(typed, p, style=None, **row):
    return slt.settle({**ROW, **row}, typed, p, TODAY, style)


class AnswerTest(unittest.TestCase):
    def test_nothing_to_correct_leaves_no_record(self):
        self.assertIsNone(slt.settle(None, 7, None, TODAY))
        self.assertEqual(slt.settle(None, 7, P16, TODAY)["state"], slt.DECIDE)
        self.assertIsNone(settle(7, None))                                         # the orders no longer say so
        self.assertIsNone(settle(16, None))                                        # somebody typed the very figure
        self.assertIsNone(settle(None, None))                                      # no such item any more

    def test_a_figure_to_decide_follows_the_deliveries(self):
        self.assertEqual(settle(7, P16), {})
        self.assertEqual(settle(7, P18)["proposed"], 18)
        self.assertEqual(settle(7, P16, state=slt.NOT_SAVED, note="refused"), {})
        self.assertEqual(settle(7, P18, state=slt.NOT_SAVED, note="refused")["note"], "")

    def test_a_kept_figure_comes_back_only_when_the_deliveries_move(self):
        self.assertEqual(settle(7, P16, keep=1), {"state": slt.KEPT, "note": ""})
        self.assertEqual(settle(7, P18, keep=1, state=slt.KEPT), {})               # 18 is within a fifth of 16
        self.assertEqual(settle(7, None, keep=1, state=slt.KEPT), {})
        new = settle(7, P22, keep=1, state=slt.KEPT)
        self.assertEqual((new["state"], new["proposed"], new["keep"]), (slt.DECIDE, 22, 0))
        self.assertEqual(settle(7, P16, keep=0, state=slt.KEPT), {"state": slt.DECIDE})      # no longer ticked

    def test_a_figure_someone_typed_since_stands_as_an_answer(self):
        self.assertEqual(settle(10, P16), {"on_record": 10, "state": slt.CHANGED, "note": slt.TYPED})
        self.assertEqual(settle(10, P18, state=slt.CHANGED, on_record=10), {})
        self.assertEqual(settle(10, P22, state=slt.CHANGED, on_record=10)["state"], slt.DECIDE)
        self.assertEqual(settle(10, None, state=slt.SAVED), {"on_record": 10, "state": slt.CHANGED, "note": slt.TYPED})      # typed over a saved one

    def test_a_saved_one_is_kept_90_days_and_asked_again_when_the_deliveries_move(self):
        self.assertEqual(settle(16, None, state=slt.SAVED, on_record=16, saved_on="2027-01-10 09:00:00"), {})
        self.assertIsNone(settle(16, None, state=slt.SAVED, on_record=16, saved_on="2026-11-10 09:00:00"))
        self.assertEqual(settle(16, P22, state=slt.SAVED, saved_on="2027-01-10 09:00:00")["proposed"], 22)

    def test_a_style_that_put_its_own_figure_back_is_said_and_asked_again(self):
        new = settle(7, P16, style=7, state=slt.SAVED)
        self.assertEqual((new["state"], new["why"]), (slt.DECIDE, "w" + slt.STYLE_BACK))
        self.assertEqual(settle(7, P16, why="w" + slt.STYLE_BACK), {})             # and still says so the next night
        self.assertEqual(settle(9, P16, style=7, state=slt.SAVED)["state"], slt.CHANGED)     # a person's own

    def test_what_waits_to_be_saved_is_left_alone(self):
        self.assertEqual(settle(7, P22, state=slt.TO_SAVE), {})

    def test_the_words_of_a_press(self):
        t = slt.Tally()
        self.assertEqual(t.message(), {"title": "No lead time saved", "body": "No item here waits for a lead time.", "level": "info"})
        t.saved, t.later, t.stood = 14, 24, 1
        self.assertEqual(t.message(), {"title": "Lead times saved", "body": "Saved on 14 items; the other 24 are saved within five minutes. 1 stood there already.", "level": "success"})
        t.changed, t.refused, t.kept = ["Olive oil"], ["Black tea"], 2
        self.assertEqual(t.message()["body"], "Saved on 14 items; the other 24 are saved within five minutes. Not saved (open to read why): Black tea. Left (another typed since): Olive oil. 1 stood there already. 2 passed over: you keep your figure.")
        t.saved, t.later = 370, 130
        t.changed, t.refused, t.styles = ([f"{w} with quite a long name indeed {i}" for i in range(12)] for w in ("One item", "Another item", "A style"))
        m = t.message()
        self.assertLessEqual(len(m["body"]), 280)                                  # what needs an answer is never the part left out
        for words in ("Not saved (open to read why): Another item with quite a l… and 11 more.", "Left (another typed since): One item with quite a long…", "Set it on the style too: A style"):
            self.assertIn(words, m["body"])
        self.assertEqual(m["level"], "warning")
        t = slt.Tally()
        t.later = 3
        self.assertEqual((t.message()["title"], t.message()["body"]), ("Lead times are being saved", "3 items are saved within five minutes."))


if __name__ == "__main__":
    unittest.main()
