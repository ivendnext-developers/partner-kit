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
        self.assertEqual(self.s.held("rake", ROAD), 55 - held)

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
        self.stands(("Not received", "Not received", 0), [], 0)
        self.assertEqual(self.why, atr.SILENT)
        self.s.later()
        self.stands(("Not received", "Not received", 0), [], 0)
        self.assertEqual([self.s.calls.count(("POST", x)) for x in (app.THE_RECEIPT, atr.RECORD, app.ENTRY)], [1, 1, 1])      # never asked for or sent again

    def test_a_receipt_found_later_is_read_back_as_any_other(self):
        self.s.after[("POST", app.ENTRY)] = standin.broken_off
        self.s.work()
        hand = self.s.by_hand(self.n, race=True)
        self.s.later()
        self.stands(("Not received", "Not received", 1), [hand])

    def test_it_booked_was_never_read_and_somebody_canceled_it(self):
        self.s.after[("POST", app.ENTRY)] = standin.broken_off
        self.s.work()
        gone = self.s.receipts(self.n)[0]
        self.s.cancel(gone)
        self.s.later()
        self.stands(("Not received", "Not received", 0), [], 0)
        self.assertEqual(self.why, atr.CANCELED.format(receipt=gone))

    def test_a_record_whose_reason_was_written_and_whose_step_broke_off(self):
        self.s.count("rake")
        self.s.before[("PUT", atr.RECORD)] = standin.broken_off
        self.s.work()
        self.assertEqual(self.s.at(self.n)[0], "Receiving")
        self.s.later()
        self.assertEqual(self.s.at(self.n), ("Not received", "Not received", 0))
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
        self.stands(("Not received", "Not received", 1), hand)
        self.assertEqual(self.why, atr.FIRST_BY_HAND.format(receipt=hand[0]))

    def test_both_booked_in_the_same_moment(self):
        self.s.after[("POST", app.ENTRY)] = lambda: self.s.by_hand(self.n, race=True)
        self.s.work()
        hand = [r for r in self.s.receipts(self.n) if self.s.t[app.ENTRY][r]["owner"] == standin.PERSON]
        self.stands(("Not received", "Not received", 1), hand)
        self.assertEqual(self.why, atr.BY_HAND.format(receipt=hand[0]))

    def test_a_second_receipt_that_shows_after_the_manager_answered(self):
        self.s.work()
        self.s.person_moves(self.n, atr.state("Checked"), "Checked")
        mine = self.s.receipts(self.n)[0]
        hand = self.s.by_hand(self.n, race=True)
        self.assertEqual(self.s.held("rake", KEENE), 10)
        self.s.later()
        self.stands(("Undone", "Undone", 1), [hand])
        self.assertEqual(self.why, atr.CANCELED_AND_RECEIVED.format(receipt=mine, other=hand))

    def test_two_receipts_of_the_apps_own_leave_the_earlier(self):
        self.s.work()
        mine = self.s.receipts(self.n)[0]
        self.s._book({**self.s._offer(self.n, race=True), "docstatus": 1}, standin.ME, race=True)
        self.s.later()
        self.stands(("To check", "", 1), [mine])

    def test_an_earlier_receipt_is_not_taken_back_for_a_later_one_of_its_own(self):
        self.s.after[("POST", app.ENTRY)] = lambda: self.s._book({**self.s._offer(self.n, race=True), "docstatus": 1}, standin.ME, race=True)
        self.s.work()
        first = self.s.record(self.n)["receipt"]
        self.assertEqual(self.s.at(self.n)[0], "To check")
        self.s.later()
        self.stands(("To check", "", 1), [first])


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
        self.stands(("Undone", "Undone", 1), [hand])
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
        self.assertIn("It is in your stock twice", self.why)
        self.s.later()
        self.s.no_cancel = ""
        self.s.later()
        self.assertEqual(self.s.at(self.n), ("Undone", "Undone", 1))

    def test_a_cancel_that_gave_no_answer_is_judged_by_what_the_site_holds(self):
        self.s.after[("POST", app.ENTRY)] = lambda: self.s.by_hand(self.n, race=True)
        self.s.after[("PUT", app.ENTRY)] = standin.broken_off
        self.s.work()
        self.assertEqual((self.s.at(self.n)[0], self.s.at(self.n)[2]), ("Not received", 1))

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
        self.stands(("Undone", "Undone", 0), [], 0)
        self.assertEqual(self.why, atr.CANCELED.format(receipt=mine))
        saves = self.s.calls.count(("PUT", atr.RECORD))
        self.s.later(hours=100)                                                                 # the site stamped the shipment at the cancel: its hours pass again
        self.stands(("Undone", "Undone", 0), [], 0)
        self.assertEqual(self.s.calls.count(("PUT", atr.RECORD)), saves)

    def test_a_person_cancels_it_and_receives_it_by_hand(self):
        self.s.work()
        mine = self.s.receipts(self.n)[0]
        self.s.cancel(mine)
        hand = self.s.by_hand(self.n, 4)
        self.s.later()
        self.assertEqual((self.s.at(self.n), self.why), (("Undone", "Undone", 1), atr.CANCELED_AND_RECEIVED.format(receipt=mine, other=hand)))

    def test_it_never_cancels_a_persons_receipt(self):
        hand = self.s.by_hand(self.n)
        for _ in range(3):
            self.s.later()
        self.assertEqual((self.s.receipts(self.n), self.s.calls.count(("PUT", app.ENTRY))), ([hand], 0))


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
        self.stands(("Area manager checked", "Undone", 0), [], 0)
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
