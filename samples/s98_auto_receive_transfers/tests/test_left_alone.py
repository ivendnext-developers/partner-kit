"""S98: which shipments the app takes, which it passes over without a word, and which it leaves to people with why."""

import datetime
import unittest

import standin  # noqa: I001
from standin import KEENE, UTICA, Standin, ago
import app
import atr

RAKE = [{"item": "rake", "qty": 5}]


class WhichTest(unittest.TestCase):
    def setUp(self):
        self.s = Standin()
        self.s.on(KEENE)

    def silent(self, n, booked=0):
        self.s.work()
        self.assertEqual((self.s.record(n), [r for r in self.s.receipts(n) if self.s.t[app.ENTRY][r]["owner"] == standin.ME]), (None, []))
        self.assertEqual(self.s.held("rake", KEENE), booked)

    def test_one_unit_of_a_hundred_thousand_received_by_hand(self):
        n = self.s.ship([{"item": "rake", "qty": 100000}])
        self.s.by_hand(n, 1)
        self.s.t[app.ENTRY][n].update(modified=ago(hours=100))
        self.assertEqual(self.s.t[app.ENTRY][n]["per_transferred"], 0.0)                       # it rounds: the lines say it
        self.silent(n, 1)

    def test_a_receipt_somebody_saved_or_made_and_canceled(self):
        n = self.s.ship(RAKE)
        self.s.by_hand(n, submit=False)
        self.silent(n)
        n = self.s.ship(RAKE)
        self.s.cancel(self.s.by_hand(n))
        self.s.t[app.ENTRY][n].update(modified=ago(hours=100))
        self.silent(n)

    def test_shipments_that_somebody_began_take_nobodys_turn(self):
        for _ in range(app.MOST + 5):
            self.s.by_hand(self.s.ship([{"item": "bulb", "qty": 1}], hours=500), submit=False)
        n = self.s.ship(RAKE)
        self.assertEqual((self.s.work()["received"], self.s.at(n)), (1, ("To check", "", 1)))

    def test_no_request_two_stores_and_one_line_with_none(self):
        self.s.on(UTICA)
        self.silent(self.s.ship(RAKE, request=False))
        self.silent(self.s.ship([{"item": "rake", "qty": 5}, {"item": "bulb", "qty": 1, "store": UTICA}]))
        self.silent(self.s.ship([{"item": "rake", "qty": 5}, {"item": "bulb", "qty": 1, "request": False}]))

    def test_the_hours_are_counted_from_the_sending(self):
        self.s.on(UTICA, hours=4)                                                              # another store's shorter wait, and its earlier start, are its own
        self.silent(self.s.ship(RAKE, hours=71.99))
        n = self.s.ship([{"item": "bulb", "qty": 1}], hours=71, posted=ago(days=8))             # a posting date typed a week back
        self.s.work()
        self.assertIsNone(self.s.record(n))
        self.s.later(hours=1)
        self.assertEqual(self.s.at(n), ("To check", "", 1))

    def test_nothing_from_before_the_start_date_by_either_of_its_dates(self):
        self.s.on(KEENE, start="2027-02-01")
        self.s.on(UTICA, start="2026-12-01")
        self.silent(self.s.ship(RAKE, hours=24 * 10))
        self.silent(self.s.ship(RAKE, hours=80, posted="2027-01-31"))
        n = self.s.ship([{"item": "bulb", "qty": 1}], hours=80, posted="2027-02-01")
        self.s.work()
        self.assertEqual(self.s.at(n), ("To check", "", 1))

    def test_a_store_with_one_of_its_three_settings_blank(self):
        for off in ({"hours": 0}, {"start": None}, {"people": ()}):
            with self.subTest(off):
                self.s.on(KEENE, **off)
                self.silent(self.s.ship(RAKE))
        self.s.t["Warehouse"][KEENE]["disabled"] = 1
        self.s.on(KEENE)
        self.silent(self.s.ship(RAKE))

    def test_a_site_with_no_store_on_is_asked_nothing_more(self):
        self.s.on(KEENE, hours=0)
        self.s.ship(RAKE)
        self.s.work()
        self.assertNotIn(("GET", app.REQUEST), self.s.calls)
        self.assertEqual(self.s.calls[-1], ("GET", "Warehouse"))

    def test_a_store_that_counted_since(self):
        n = self.s.ship([{"item": "rake", "qty": 5}, {"item": "bulb", "qty": 2}])
        self.s.count("bulb", hours=30)
        self.s.work()
        self.assertEqual(self.s.at(n), ("Left to the store", "Left to the store", 0))
        self.assertEqual(self.s.record(n)["why"], atr.COUNTED.format(store=KEENE, items="bulb"))
        self.assertEqual(len(self.s.record(n)["goods"]), 2)
        self.assertNotIn(("POST", app.THE_RECEIPT), self.s.calls)

    def test_a_count_that_is_not_in_the_way(self):
        for what, kw in (("before it was sent", {"hours": 101}), ("at another store", {"store": UTICA}), ("of another item", {"item": "bulb"}), ("a draft", {"docstatus": 0}), ("an old one the site worked on again", {"hours": 2, "posted": "2027-01-02"})):
            with self.subTest(what):
                s = Standin()
                s.on(KEENE)
                n = s.ship(RAKE)
                s.count(**{"item": "rake", "hours": 5, **kw})
                s.work()
                self.assertEqual(s.at(n), ("To check", "", 1))

    def test_a_count_of_the_transit_warehouse(self):
        n = self.s.ship(RAKE)
        self.s.count("rake", standin.ROAD, hours=30)
        self.s.work()
        self.assertEqual((self.s.at(n), self.s.record(n)["why"]), (("Left to the store", "Left to the store", 0), atr.COUNTED_ROAD.format(place=standin.ROAD, items="rake")))

    def test_goods_that_left_transit_by_an_entry_of_their_own(self):
        """A plain transfer into the store, one back to the sender, a write-off: the shipment still reads as not received, and what is left on the road is another store's."""
        for what, to, left in (("into the store", KEENE, True), ("back to the sender", standin.DEPOT, True), ("written off", None, True), ("to the store whose goods they were", UTICA, False)):
            with self.subTest(what):
                s = Standin()
                s.on(KEENE)
                s.ship([{"item": "rake", "qty": 11}], store=UTICA, hours=90)
                n = s.ship(RAKE)
                entry = s.moved("rake", 5, to, hours=20)
                s.work()
                self.assertEqual(s.at(n), ("Left to the store", "Left to the store", 0) if left else ("To check", "", 1))
                if left:
                    self.assertEqual(s.record(n)["why"], atr.MOVED.format(items="rake", place=standin.ROAD, entry=entry))
                    self.assertEqual(s.held("rake", standin.ROAD), 11)

    def test_goods_moved_before_it_was_sent_or_of_another_item_are_not_in_the_way(self):
        self.s.ship([{"item": "rake", "qty": 11}, {"item": "bulb", "qty": 4}], store=UTICA, hours=300)
        self.s.moved("rake", 2, KEENE, hours=101)
        self.s.moved("bulb", 2, KEENE, hours=5)
        n = self.s.ship(RAKE)
        self.s.work()
        self.assertEqual(self.s.at(n), ("To check", "", 1))

    def test_what_the_site_refuses_is_said_in_its_own_words_and_not_tried_again(self):
        n = self.s.ship(RAKE)

        def no():
            raise app.SiteError("POST Stock Entry -> HTTP 417", 417, "ValidationError", "Stock transactions before 2027-02-11 are frozen")
        self.s.before[("POST", app.ENTRY)] = no
        self.s.work()
        self.assertEqual((self.s.at(n), self.s.record(n)["why"]), (("Left to the store", "Left to the store", 0), atr.REFUSED.format(words="Stock transactions before 2027-02-11 are frozen")))
        self.s.later()
        self.assertEqual(self.s.at(n), ("Left to the store", "Left to the store", 0))

    def test_a_site_that_does_not_offer_the_entry_for_a_moment_is_asked_again(self):
        n = self.s.ship(RAKE)
        self.s.before[("POST", app.THE_RECEIPT)] = standin.broken_off
        self.assertEqual(self.s.work()["errors"], 1)
        self.assertIsNone(self.s.record(n))                                                    # nothing was begun
        self.s.later()
        self.assertEqual(self.s.at(n), ("To check", "", 1))

    def test_a_shipment_the_site_will_not_offer_an_entry_for_is_left_with_why(self):
        n = self.s.ship(RAKE)

        def no():
            raise app.SiteError("POST -> HTTP 417", 417, "ValidationError", "Cannot map because following condition fails: docstatus=1")
        self.s.before[("POST", app.THE_RECEIPT)] = no
        self.s.work()
        self.assertEqual(self.s.at(n), ("Left to the store", "Left to the store", 0))

    def test_on_an_earlier_release_nothing_is_received_and_no_record_is_made(self):
        for _ in range(3):
            self.s.ship(RAKE)

        def no():
            raise app.SiteError("POST -> HTTP 417", 417, "ValidationError", "Failed to get method for command ivendnext_mpos.api.v1.transfer_to_receipt with module has no attribute")
        self.s.before[("POST", app.THE_RECEIPT)] = no
        self.assertEqual(self.s.work()["state"], "needs release 27.1.0")
        self.assertEqual((self.s.t[atr.RECORD], self.s.calls.count(("POST", app.THE_RECEIPT))), ({}, 1))

    def test_fifty_a_pass_the_oldest_first(self):
        names = [self.s.ship([{"item": "rake", "qty": 1}], hours=400 - i) for i in range(120)]
        got = [self.s.work()["received"], self.s.later()["received"], self.s.later()["received"], self.s.later()["received"]]
        self.assertEqual(got, [50, 50, 20, 0])
        self.assertEqual([m[0] for m in self.s.moves if m[1] == "To check"], names)

    def test_more_than_a_page_of_shipments_that_are_nobodys_hide_none(self):
        for _ in range(app.PAGE + 5):
            self.s.ship([{"item": "bulb", "qty": 1}], request=False, hours=500)
        n = self.s.ship(RAKE)
        self.s.work()
        self.assertEqual(self.s.at(n), ("To check", "", 1))

    def test_a_pass_begins_no_shipment_it_has_no_time_to_finish(self):
        n = self.s.ship(RAKE)
        self.s.until = app.NEEDS_S - 1
        self.assertEqual((self.s.work()["later"], self.s.record(n)), (1, None))

    def test_one_shipment_the_site_cannot_answer_for_stops_no_other(self):
        a, b = self.s.ship(RAKE, hours=200), self.s.ship([{"item": "bulb", "qty": 1}], hours=100)

        def down():
            raise app.SiteError("GET -> HTTP 500", 500)
        self.s.before[("GET", app.COUNT)] = down
        self.assertEqual(self.s.work()["errors"], 1)
        self.assertEqual((self.s.record(a), self.s.at(b)), (None, ("To check", "", 1)))


class WordsTest(unittest.TestCase):
    def test_a_sentence_names_three_and_counts_the_rest(self):
        self.assertEqual([atr.named(x) for x in (["a"], ["a", "a", "b"], list("abcde"))], ["a", "a, b", "a, b, c and 2 more"])

    def test_a_moment_the_site_writes(self):
        self.assertEqual(atr.when("2027-02-10 12:00:00.123456"), datetime.datetime(2027, 2, 10, 12))
        self.assertIsNone(atr.when(None))


if __name__ == "__main__":
    unittest.main()
