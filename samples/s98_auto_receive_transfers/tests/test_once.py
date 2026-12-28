"""S98: received once, whatever breaks off and whoever else receives it; and a wrong receipt taken back, or said."""

import unittest

import standin  # noqa: I001
from standin import KEENE, ROAD, UTICA, Standin
import app
import atr

RAKE = [{"item": "rake", "qty": 5}]


class Shop(unittest.TestCase):
    def setUp(self):
        self.s = Standin()
        self.s.on(KEENE)
        self.s.ship([{"item": "rake", "qty": 50}], store=UTICA, hours=300)                     # the same goods on the road for another store: a second receipt has stock to take
        self.n = self.s.ship(RAKE)

    def stands(self, record, receipts, held=5):
        self.assertEqual((self.s.at(self.n), self.s.receipts(self.n), self.s.held("rake", KEENE)), (record, receipts, held))
        self.assertEqual(self.s.held("rake", ROAD), 50 + (0 if held == 10 else 5 - held))

    @property
    def why(self):
        return self.s.record(self.n)["why"]


class OnceTest(Shop):
    def test_two_passes_at_the_same_time(self):
        self.s.before[("POST", atr.RECORD)] = lambda: self.s.work()
        self.s.work()
        self.assertEqual(len(self.s.receipts(self.n)), 1)
        self.stands(("To check", "", 1), self.s.receipts(self.n))

    def test_a_post_that_booked_and_gave_no_answer(self):
        self.s.after[("POST", app.ENTRY)] = standin.broken_off
        self.s.work()
        self.assertEqual((self.s.at(self.n), self.s.record(self.n)["receipt"]), (("Receiving", "", 1), None))
        self.s.later(minutes=4)
        self.assertEqual(self.s.at(self.n)[0], "Receiving")                                     # too soon to tell
        self.s.later()
        self.stands(("To check", "", 1), self.s.receipts(self.n))
        self.assertEqual(self.s.record(self.n)["receipt"], self.s.receipts(self.n)[0])

    def test_a_post_that_did_not_book(self):
        self.s.before[("POST", app.ENTRY)] = standin.broken_off
        self.s.work()
        self.s.later()
        self.stands(("Left to the store", "Left to the store", 0), [], 0)
        self.assertEqual(self.why, atr.SILENT)
        self.s.later()
        self.stands(("Left to the store", "Left to the store", 0), [], 0)
        self.assertEqual([self.s.calls.count(("POST", x)) for x in (app.THE_RECEIPT, atr.RECORD, app.ENTRY)], [1, 1, 1])      # never asked for or sent again

    def test_a_receipt_found_later_is_read_back_as_any_other(self):
        self.s.after[("POST", app.ENTRY)] = standin.broken_off
        self.s.work()
        hand = self.s.by_hand(self.n, race=True)
        self.s.later()
        self.stands(("Left to the store", "Left to the store", 1), [hand])

    def test_it_booked_was_never_read_and_somebody_canceled_it(self):
        self.s.after[("POST", app.ENTRY)] = standin.broken_off
        self.s.work()
        gone = self.s.receipts(self.n)[0]
        self.s.cancel(gone)
        self.s.later()
        self.stands(("Left to the store", "Left to the store", 0), [], 0)
        self.assertEqual(self.why, atr.CANCELED.format(receipt=gone))

    def test_a_record_whose_reason_was_written_and_whose_step_broke_off(self):
        self.s.count("rake")
        self.s.before[("PUT", atr.RECORD)] = standin.broken_off
        self.s.work()
        self.assertEqual(self.s.at(self.n)[0], "Receiving")
        self.s.later()
        self.assertEqual(self.s.at(self.n), ("Left to the store", "Left to the store", 0))
        self.assertIn("counted rake", self.why)

    def test_a_person_before_the_entry_is_offered(self):
        self.s.before[("POST", app.THE_RECEIPT)] = lambda: self.s.by_hand(self.n)
        self.s.work()
        self.stands(None, self.s.receipts(self.n))

    def test_a_receipt_somebody_saved_meanwhile(self):
        """Another shipment came first, and a person saved a draft for this one while the pass was at it."""
        self.s.ship([{"item": "bulb", "qty": 1}], hours=200)
        self.s.before[("POST", app.THE_RECEIPT)] = lambda: self.s.by_hand(self.n, submit=False)
        self.s.work()
        self.stands(None, [], 0)

    def test_a_person_who_began_before_this_shipments_turn(self):
        self.s.before[("GET", app.COUNT)] = lambda: self.s.by_hand(self.n, 2)
        self.s.work()
        self.assertIsNone(self.s.record(self.n))
        self.assertEqual(self.s.held("rake", KEENE), 2)

    def test_a_person_between_the_offer_and_the_post(self):
        self.s.before[("POST", app.ENTRY)] = lambda: self.s.by_hand(self.n)
        self.s.work()
        hand = self.s.receipts(self.n)
        self.stands(("Left to the store", "Left to the store", 1), hand)
        self.assertEqual(self.why, atr.FIRST_BY_HAND.format(receipt=hand[0]))

    def test_both_booked_in_the_same_moment(self):
        self.s.after[("POST", app.ENTRY)] = lambda: self.s.by_hand(self.n, race=True)
        self.s.work()
        hand = [r for r in self.s.receipts(self.n) if self.s.t[app.ENTRY][r]["owner"] == standin.PERSON]
        self.stands(("Left to the store", "Left to the store", 1), hand)
        self.assertEqual(self.why, atr.BY_HAND.format(receipt=self.s.record(self.n)["receipt"], other=hand[0]))

    def test_a_second_receipt_that_shows_after_the_manager_answered(self):
        self.s.work()
        self.s.person_moves(self.n, atr.state("Checked"), "Checked")
        mine = self.s.receipts(self.n)[0]
        hand = self.s.by_hand(self.n, race=True)
        self.assertEqual(self.s.held("rake", KEENE), 10)
        self.s.later()
        self.stands(("Receipt canceled", "Receipt canceled", 1), [hand])
        self.assertEqual(self.why, atr.BY_HAND.format(receipt=mine, other=hand))

    def test_a_count_entered_after_it_was_received_and_dated_before(self):
        """Counted on paper in the evening with the goods on the shelf, received by the app the next morning, typed in that afternoon."""
        self.s.work()
        mine = self.s.receipts(self.n)[0]
        self.s.count("rake", hours=-0.1, posted="2027-02-09", clock="20:00:00")
        self.s.later()
        self.stands(("Receipt canceled", "Receipt canceled", 0), [], 0)
        self.assertEqual(self.why, atr.COUNTED_AFTER.format(items="rake", store=KEENE, count="CNT-" + self.why.split("CNT-")[1][:5], receipt=mine))

    def test_a_count_entered_at_nine(self):
        self.s.work()
        self.s.count("rake", hours=-0.1, posted="2027-02-10", clock="9:05:00.250000")
        self.s.later()
        self.stands(("Receipt canceled", "Receipt canceled", 0), [], 0)

    def test_a_count_entered_in_the_same_second(self):
        self.s.work()
        self.s.count("rake", hours=0, posted="2027-02-09", clock="20:00:00")
        self.s.later()
        self.stands(("Receipt canceled", "Receipt canceled", 0), [], 0)

    def test_other_receipts_are_not_in_the_way(self):
        """Another shipment of the same goods to the same store was received by hand, as it should be."""
        self.s.by_hand(self.s.ship(RAKE, hours=90))
        self.s.work()
        self.stands(("To check", "", 1), self.s.receipts(self.n), 10)

    def test_a_count_that_leaves_the_receipt_alone(self):
        for what, kw in (("dated after it was received", {"posted": "2027-02-10", "clock": "12:05:00"}), ("dated before it was sent", {"posted": "2027-02-05"}), ("of another item", {"item": "bulb"}), ("at another store", {"store": UTICA})):
            with self.subTest(what):
                self.setUp()
                self.s.work()
                self.s.count(**{"item": "rake", "hours": -0.1, "posted": "2027-02-09", "clock": "9:30:00", **kw})
                self.s.later()
                self.stands(("To check", "", 1), self.s.receipts(self.n))


class UndoTest(Shop):
    def test_a_cancel_the_site_refuses_is_said_and_tried_again(self):
        self.s.after[("POST", app.ENTRY)] = lambda: self.s.by_hand(self.n, race=True)
        self.s.no_cancel = "3 units of rake needed in Keene."
        self.s.work()
        r = self.s.record(self.n)
        hand = next(x for x in self.s.receipts(self.n) if x != r["receipt"])
        self.assertEqual((self.s.at(self.n), r["undo_owed"], r["why"]), (("To check", "", 2), 1, atr.STUCK_TWICE.format(receipt=r["receipt"], other=hand, words="3 units of rake needed in Keene.")))
        self.s.later()
        self.assertEqual((self.s.at(self.n)[2], self.s.record(self.n)["undo_owed"]), (2, 1))
        self.s.no_cancel = ""
        self.s.later()
        self.stands(("Receipt canceled", "Receipt canceled", 1), [hand])
        self.assertEqual(self.s.record(self.n)["undo_owed"], 0)

    def test_a_wrong_receipt_the_site_will_not_cancel_names_what_is_wrong(self):
        book = self.s._book
        self.s._book = lambda b, owner, race=False: (b["items"][0].update(transfer_qty=4), book(b, owner, race))[1]
        self.s.no_cancel = "The books are closed."
        self.s.work()
        r = self.s.record(self.n)
        self.assertEqual((r["undo_owed"], r["why"]), (1, atr.STUCK_DIFFERENT.format(receipt=r["receipt"], items="rake", words="The books are closed.")))

    def test_a_later_second_receipt_whose_cancel_is_refused(self):
        self.s.work()
        self.s.by_hand(self.n, race=True)
        self.s.no_cancel = "The books are closed."
        self.s.later()
        self.assertEqual((self.s.at(self.n)[0], self.s.record(self.n)["undo_owed"]), ("To check", 1))
        self.assertIn("The shipment is in stock twice", self.why)
        self.s.later()
        self.s.no_cancel = ""
        self.s.later()
        self.assertEqual(self.s.at(self.n), ("Receipt canceled", "Receipt canceled", 1))

    def test_a_cancel_no_longer_owed_is_not_made(self):
        """Told that the shipment is in stock twice, the store cancels its own receipt: the app's is the only one left."""
        self.s.work()
        mine, hand = self.s.receipts(self.n)[0], self.s.by_hand(self.n, race=True)
        self.s.no_cancel = "The books are closed."
        self.s.later()
        self.s.no_cancel = ""
        self.s.cancel(hand)
        self.s.later()
        self.stands(("To check", "", 1), [mine])
        self.assertEqual((self.s.record(self.n)["undo_owed"], self.why), (0, ""))

    def test_one_the_stock_controller_canceled_while_it_was_owed(self):
        self.s.work()
        hand = self.s.by_hand(self.n, race=True)
        self.s.no_cancel = "The books are closed."
        self.s.later()
        self.s.no_cancel = ""
        self.s.cancel(self.s.record(self.n)["receipt"])
        self.s.later()
        self.stands(("Receipt canceled", "Receipt canceled", 1), [hand])

    def test_only_a_receipt_of_its_own_and_of_that_shipment_is_ever_canceled(self):
        """Asked outright: a person's receipt, one of the app's own for another shipment, and an entry that is not there."""
        self.s.work()
        other = self.s.ship([{"item": "bulb", "qty": 1}])
        self.s.later()
        hand = self.s.by_hand(self.s.ship([{"item": "seed", "qty": 1}]))
        door, rec = app.Pass(self.s, self.s.now), self.s.record(self.n)
        for name in (hand, self.s.receipts(other)[0], self.n, "STE-99999"):
            self.assertEqual(door.cancel(name, rec), "it is not a receipt of the app's.")
        self.assertEqual(door.cancel(self.s.receipts(self.n)[0], {**rec, "owner": standin.PERSON}), "it is not a receipt of the app's.")
        self.assertEqual((self.s.calls.count(("PUT", app.ENTRY)), len(self.s.receipts(self.n)), len(self.s.receipts(other))), (0, 1, 1))

    def test_a_post_that_never_booked_and_a_persons_part_receipt(self):
        self.s.before[("POST", app.ENTRY)] = standin.broken_off
        self.s.work()
        hand = self.s.by_hand(self.n, 2)
        self.s.later()
        self.stands(("Left to the store", "Left to the store", 1), [hand], 2)
        self.assertEqual(self.s.calls.count(("PUT", app.ENTRY)), 0)

    def test_a_cancel_that_gave_no_answer_is_judged_by_what_the_site_holds(self):
        self.s.after[("POST", app.ENTRY)] = lambda: self.s.by_hand(self.n, race=True)
        self.s.after[("PUT", app.ENTRY)] = standin.broken_off
        self.s.work()
        self.assertEqual((self.s.at(self.n)[0], self.s.at(self.n)[2]), ("Left to the store", 1))

    def test_a_cancel_that_gave_no_answer_and_did_nothing(self):
        self.s.after[("POST", app.ENTRY)] = lambda: self.s.by_hand(self.n, race=True)
        self.s.before[("PUT", app.ENTRY)] = standin.broken_off
        self.s.work()
        self.assertEqual((self.s.at(self.n)[0], self.s.at(self.n)[2], self.s.record(self.n)["undo_owed"]), ("To check", 2, 1))

    def test_a_person_cancels_it_in_desk(self):
        self.s.work()
        mine = self.s.receipts(self.n)[0]
        self.s.cancel(mine)
        self.s.later()
        self.stands(("Receipt canceled", "Receipt canceled", 0), [], 0)
        self.assertEqual(self.why, atr.CANCELED.format(receipt=mine))
        saves = self.s.calls.count(("PUT", atr.RECORD))
        self.s.later(hours=100)                                                                 # the site stamped the shipment at the cancel: its hours pass again
        self.stands(("Receipt canceled", "Receipt canceled", 0), [], 0)
        self.assertEqual(self.s.calls.count(("PUT", atr.RECORD)), saves)

    def test_a_person_cancels_it_and_receives_it_by_hand(self):
        self.s.work()
        mine = self.s.receipts(self.n)[0]
        self.s.cancel(mine)
        hand = self.s.by_hand(self.n, 4)
        self.s.later()
        self.assertEqual((self.s.at(self.n), self.why), (("Receipt canceled", "Receipt canceled", 1), atr.CANCELED_AND_RECEIVED.format(receipt=mine, other=hand)))

    def test_it_never_cancels_a_persons_receipt(self):
        hand = self.s.by_hand(self.n)
        for _ in range(3):
            self.s.later()
        self.assertEqual((self.s.receipts(self.n), self.s.calls.count(("PUT", app.ENTRY))), ([hand], 0))


class HandedTest(Shop):
    """A shipment the app left to people, and what they did with it."""

    def setUp(self):
        super().setUp()
        self.s.count("rake")
        self.s.work()
        self.stands(("Left to the store", "Left to the store", 0), [], 0)

    def test_received_whole_by_hand_since(self):
        hand = self.s.by_hand(self.n)
        self.s.later()
        self.stands(("Received by hand", "Received by hand", 1), [hand])
        self.assertEqual(self.why, atr.SINCE.format(receipt=hand))
        before = len(self.s.moves)
        self.s.later()
        self.s.cancel(hand)
        self.s.later()
        self.assertEqual(len(self.s.moves), before)                    # said once, and no receipt of the app's to look after

    def test_in_part_or_not_yet_it_still_waits(self):
        self.s.by_hand(self.n, submit=False)
        self.s.later()
        self.assertEqual(self.s.at(self.n)[0], "Left to the store")
        self.s.by_hand(self.n, qty=2)
        self.s.later()
        self.assertEqual((self.s.at(self.n)[0], self.why.startswith(KEENE)), ("Left to the store", True))

    def test_a_reason_that_names_the_receipt_is_kept(self):
        n = self.s.ship([{"item": "bulb", "qty": 1}])
        self.s.before[("POST", app.ENTRY)] = lambda: self.s.by_hand(n)
        self.s.work()
        why = self.s.record(n)["why"]
        self.s.later()
        self.assertEqual((self.s.at(n)[0], self.s.record(n)["why"]), ("Received by hand", why))


class StepsTest(Shop):
    """The retailer changes the workflow: a state of its own before the app's last one, and one after it."""

    def setUp(self):
        super().setUp()
        checked, own = atr.state("Checked"), "Area manager checked"
        self.s.rules = [(a, own if b == checked else b, r) for a, b, r in self.s.rules] + [(own, checked, "Stock Manager"), (checked, "Filed", "Stock Manager")]

    def test_a_record_that_waits_there_is_left_there(self):
        self.s.work()
        self.s.person_moves(self.n, "Area manager checked")
        self.s.later()
        self.stands(("Area manager checked", "", 1), self.s.receipts(self.n))

    def test_a_receipt_canceled_there_is_written_down_once_and_the_record_stays(self):
        self.s.work()
        self.s.person_moves(self.n, "Area manager checked")
        self.s.cancel(self.s.receipts(self.n)[0])
        self.assertEqual(self.s.later()["undone"], 1)
        self.stands(("Area manager checked", "Receipt canceled", 0), [], 0)
        self.assertIn("was canceled", self.why)
        self.assertEqual(self.s.later()["undone"], 0)

    def test_one_past_the_apps_last_state_stays_finished_and_the_next_is_received(self):
        self.s.work()
        self.s.person_moves(self.n, "Filed", "Checked")
        b = self.s.ship([{"item": "bulb", "qty": 1}])
        self.s.later()
        self.assertEqual((self.s.at(self.n), self.s.at(b)), (("Filed", "Checked", 1), ("To check", "", 1)))

    def test_the_service_names_no_state_of_a_persons(self):
        import os
        with open(os.path.join(standin.SAMPLE, "service", "app.py"), encoding="utf-8") as f:
            code = f.read()
        for name in ("Checked", "Missing or wrong", "Corrected"):
            self.assertNotIn(f'"{name}"', code)


if __name__ == "__main__":
    unittest.main()
