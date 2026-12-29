"""The service over a day: the passes, what each leaves on the site, and the answer at Pay from what they kept."""

import base64
import contextlib
import datetime
import hashlib
import hmac
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import standin  # noqa: E402
import app as A  # noqa: E402
import gold  # noqa: E402
from standin import World  # noqa: E402
sys.path.append(os.path.join(HERE, "..", "..", "..", "tools", "contracts"))
from reading_point import ReadingPoint  # noqa: E402


class Quiet(unittest.TestCase):
    def setUp(self):
        gold.use_prefix("PP GLD")
        out = contextlib.redirect_stdout(io.StringIO())
        self.said = out.__enter__()
        self.addCleanup(out.__exit__, None, None, None)

    def refused(self, answer, words):
        self.assertEqual(answer["verdict"], "refuse", answer)
        self.assertIn(words, answer["reason"])
        self.assertLessEqual(len(answer["reason"]), 140)


def shop(last=None, **kw):
    """A jeweller before the first rate: old prices, and items the app cannot price. ``last``: with a rate confirmed on an earlier day."""
    w = World(**kw)
    if last:
        w.store.put("gold|shop", {"last": last, "looked_back": 1})
    s = w.site
    s.item("COIN", 10, "24K", 15, price=700, uoms={"Box": 10})
    s.item("RING", 4.375, "22K", 40, price=350)
    s.item("BAR", 50, "24K")
    s.item("OUNCE", 1, "24K", unit="Ounce", price=2000)
    s.item("TEA", purity=None, price=9)
    return w


LAST = {"24K": "72", "22K": "66"}


class DayTest(Quiet):
    def test_the_first_morning(self):
        w = shop()
        w.site.rate([("24K", 72.5), ("22K", 66.4)])
        self.assertFalse(w.site.offered())                      # nobody confirms what the service has not checked
        w.go()
        self.assertFalse(w.site.offered())                      # nor a first rate, until the person has looked at a price and ticked
        self.assertEqual(w.rec()["says"], "24K has no rate from an earlier day to compare 72.5 with. BAR would sell at 3,625.00.\n22K has no rate from an earlier day to compare 66.4 with. RING would sell at 330.50.\n"
                         "If all these rates are right, tick This change is right and save. If not, fix the figure and save.")
        w.site.rate([("24K", 72.5), ("22K", 66.4)], tick=1)
        w.go()
        self.assertTrue(w.site.offered())
        self.assertEqual([(r["items"], r["words"]) for r in w.rec()["rates"]], [(2, "The first rate, said to be right"), (1, "The first rate, said to be right")])
        self.assertEqual(w.rec()["progress"], "At these rates: BAR 3,625.00, RING 330.50.")
        self.assertEqual((w.site.rings("COIN"), w.site.rings("RING")), (700, 350))      # nothing moves before the yes
        self.assertEqual(w.pay(("COIN", 1), ("TEA", 1)), gold.ALLOW)
        w.site.press("Confirm")
        w.go()
        t = w.site.today
        self.assertEqual(w.site.live("COIN"), [("Box", 7400.0, t, t), ("Nos", 740.0, t, t)])
        self.assertEqual((w.site.live("RING"), w.site.live("BAR")), ([("Nos", 330.5, t, t)], [("Nos", 3625.0, t, t)]))
        self.assertEqual(w.site.live("OUNCE"), [("Nos", 2000, "2026-01-01", None)])
        r = w.rec()
        self.assertTrue(r["progress"].startswith("3 of 3 items written. The last at "))
        self.assertEqual((r["not_priced"], r["replaced"], r["says"] or ""), ("1 item not priced: weight in Ounce, rate per gram. OUNCE", "2 items had another price from today on, now ended: COIN, RING", ""))
        self.assertEqual(w.pay(("COIN", 1), {"item_code": "COIN", "uom": "Box", "qty": 2}, ("RING", 3), ("TEA", 1), ("OUNCE", 1)), gold.ALLOW)
        w.go()
        self.assertEqual((w.did["written"], w.did["ended"]), (0, 0))

    def test_no_item_stands_at_nothing_at_any_moment(self):
        for at in ("first", "second", "correction", "tomorrow first"):
            w = shop(LAST)
            if at != "first":
                w.morning(offset=1 if at == "tomorrow first" else 0)
            if at == "second":
                w.site.tick(86400)
            if at == "correction":
                w.site.press("Correct")
            if at != "tomorrow first":
                w.site.rate([("24K", 73), ("22K", 66)])
                w.go()
                w.site.press("Confirm")
            seen = []
            w.site.before = lambda what: seen.append(min(w.site.rings("COIN"), w.site.rings("RING")))
            w.go(2)
            if at != "second":                                  # a second morning starts with no price: the card says so
                self.assertGreater(min(seen), 0, at)
            self.assertGreater(min(w.site.rings("COIN"), w.site.rings("RING")), 0)

    def test_a_pass_cut_at_any_call_is_finished_by_the_next(self):
        for n in range(60):
            w = shop(LAST)
            w.site.rate([("24K", 72.5), ("22K", 66.4)])
            w.go()
            w.site.press("Confirm")
            left = [n]

            def cut(what):
                left[0] -= 1
                return left[0] < 0
            w.site.fail = cut
            try:
                w.go()
            except A.TenantError:
                pass
            self.assertGreater(min(w.site.rings("COIN"), w.site.rings("RING")), 0, n)
            done = left[0] >= 0
            w.site.fail = None
            w.go(2)
            t = w.site.today
            self.assertEqual((w.site.live("COIN"), w.site.live("RING")), ([("Box", 7400.0, t, t), ("Nos", 740.0, t, t)], [("Nos", 330.5, t, t)]), n)
            self.assertTrue(w.rec()["progress"].startswith("3 of 3"), (n, w.rec()["progress"]))
            self.assertEqual(w.pay(("COIN", 1), ("RING", 1)), gold.ALLOW)
        self.assertTrue(done, "more calls than the loop reaches")

    def test_the_next_day_with_no_rate_and_then_one(self):
        w = shop()
        w.morning()
        w.site.tick(86400)
        w.go()
        self.assertEqual(w.site.rings("COIN"), 0)
        self.refused(w.pay(("TEA", 1), ("COIN", 1)), "There is no gold rate for 24K today. Ask head office to confirm today's rate, then press Checkout again.")
        self.assertEqual(w.pay(("TEA", 1)), gold.ALLOW)
        w.morning((("24K", 73), ("22K", 66.4)))
        self.assertEqual((w.site.rings("COIN"), [r["last_rate"] for r in w.rec()["rates"]]), (745.0, [72.5, 66.4]))
        self.assertEqual(sum(1 for r in w.site.prices.values() if r["item_code"] == "RING"), 2)             # yesterday's row is used again
        self.assertEqual(w.pay(("COIN", 1)), gold.ALLOW)

    def test_a_purity_with_no_rate_today(self):
        w = shop()
        w.morning()
        w.site.tick(86400)
        w.site.rate([("24K", 73)])
        w.go()
        self.assertIn("No rate for 22K: 1 item will have no price that day.", w.rec()["says"])
        w.site.press("Confirm")
        w.go()
        self.refused(w.pay(("RING", 1)), "There is no gold rate for 22K today.")
        self.assertEqual(w.pay(("COIN", 1)), gold.ALLOW)

    def test_a_purity_taken_out_of_todays_rate_loses_todays_price(self):
        """The row is deleted in a correction, or the item's purity is mended to one with no rate today: an offline till would go on at the old price."""
        w = shop()
        w.morning()
        w.site.press("Correct")
        w.site.rate([("24K", 72.5)])
        w.go()
        w.site.press("Confirm")
        w.go()
        self.assertEqual((w.site.rings("RING"), w.site.rings("COIN")), (0, 740.0))
        self.refused(w.pay(("RING", 1)), "There is no gold rate for 22K today.")
        w.site.edit("COIN", **{gold.F_PURITY: "18K"})
        w.go()
        self.assertEqual((w.site.rings("COIN"), w.site.rings("COIN", uom="Box"), w.site.rings("BAR")), (0, 0, 3625.0))
        w.site.tick(86400)                                                            # a day with no rate yet: a price loaded by hand stays
        w.site.price("BAR", 3600, frm=w.site.today, to=w.site.today)
        w.go(12)
        self.assertEqual(w.site.rings("BAR"), 3600)

    def test_the_way_to_stop_using_the_app(self):
        """The guide's words: empty the price lists, wait, then give each item a price that starts tomorrow and has no end."""
        w = shop()
        w.morning()
        w.site.settings["price_lists"].clear()
        w.go(2)
        self.assertEqual((w.site.rings("COIN"), w.pay(("COIN", 1))), (740.0, gold.ALLOW))
        w.site.price("COIN", 755, frm=w.site.day(1))
        w.go(12)
        self.assertEqual((w.site.rings("COIN"), w.site.rings("COIN", on=w.site.day(1)), w.site.rings("COIN", on=w.site.day(9))), (740.0, 755, 755))

    def test_correct_keeps_todays_prices_until_the_next_yes(self):
        w = shop(LAST)
        w.morning()
        w.site.press("Correct")
        w.go()
        self.assertRegex(w.rec()["says"], r"^Today's prices are still the ones confirmed at \d\d:\d\d\. They change when you confirm this record again\.$")
        self.assertEqual((w.site.rings("COIN"), w.pay(("COIN", 1))), (740.0, gold.ALLOW))
        w.site.item("NEW", 1, "24K")                                                 # meanwhile a new item is priced at the rate that stands
        w.go()
        self.assertEqual(w.site.rings("NEW"), 72.5)
        w.site.rate([("24K", 73), ("22K", 66.4)])
        w.go()
        w.site.press("Confirm")
        w.go()
        self.assertEqual((w.site.rings("COIN"), w.site.rings("NEW"), w.pay(("COIN", 1))), (745.0, 73.0, gold.ALLOW))
        w.site.press("Correct")
        w.go()
        w.site.press("Confirm")                                                      # nothing changed
        w.go()
        self.assertEqual((w.site.rings("COIN"), w.did["written"]), (745.0, 0))

    def test_a_slip_of_the_first_day_and_its_correction(self):
        w = shop()
        w.site.rate([("24K", 7.25)])
        w.go()
        self.assertEqual((w.site.offered(), w.rec()["progress"] or ""), (False, ""))
        self.assertIn("BAR would sell at 362.50.", w.rec()["says"])
        w.site.rate([("24K", 72.5)], tick=1)                                         # mended and ticked in one save: this figure was not shown yet
        w.go()
        self.assertFalse(w.site.offered())
        w.site.rate([("24K", 7.25)], tick=1)
        w.go()
        self.assertFalse(w.site.offered())                                           # back to the slip: shown again, not passed
        w.site.rate([("24K", 7.25)], tick=1)
        w.go()
        w.site.press("Confirm")
        w.go()
        self.assertEqual(w.site.rings("COIN"), 87.5)
        w.site.press("Correct")
        w.site.rate([("24K", 72.5)])
        w.go()
        self.assertFalse(w.site.offered())                                           # still the first day: nothing confirmed before it
        self.assertTrue(w.rec()["says"].startswith("24K has no rate from an earlier day to compare 72.5 with. BAR would sell at 3,625.00."))
        w.site.rate([("24K", 72.5)], tick=1)
        w.go()
        w.site.press("Confirm")
        w.go()
        self.assertEqual((w.site.rings("COIN"), w.pay(("COIN", 1))), (740.0, gold.ALLOW))

    def test_a_slip_put_right_the_same_day_needs_no_tick(self):
        w = shop(LAST)
        w.site.rate([("24K", 725), ("22K", 66.4)])
        w.go()
        w.site.rate([("24K", 725), ("22K", 66.4)], tick=1)
        w.go()
        w.site.press("Confirm")
        w.go()
        self.assertEqual(w.site.rings("COIN"), 7265.0)
        w.site.press("Correct")
        w.site.rate([("24K", 72.5), ("22K", 66.4)])
        w.go()
        self.assertEqual((w.site.offered(), w.rec()["rates"][0]["last_rate"], w.rec()["rates"][0]["words"]), (True, 72, "Up 0.69%"))
        w.site.rate([("24K", 720), ("22K", 66.4)])                                   # a figure near the slip is as far as the slip was
        w.go()
        self.assertFalse(w.site.offered())
        w.site.rate([("24K", 72.5), ("22K", 66.4)], offset=1)                        # tomorrow is held against today's confirmed rate
        w.go()
        self.assertIn("24K is about a tenth of the last confirmed rate, 725.", w.rec(1)["says"])

    def test_a_purity_added_later(self):
        w = shop()
        w.morning()
        w.site.tick(86400)
        w.site.item("BAND", 2, "18K", 10)
        w.go()
        w.site.rate([("24K", 73), ("22K", 66.4), ("18K", 543)])
        w.go()
        self.assertFalse(w.site.offered())
        self.assertEqual(w.rec()["says"], "18K has no rate from an earlier day to compare 543 with. It is about ten times 54.75, which this record's 24K rate makes it. BAND would sell at 1,096.00.\n"
                         "If 543 is right, tick This change is right and save. If not, fix the figure and save.")
        self.assertEqual(w.rec()["progress"], "At these rates: BAR 3,650.00, RING 330.50.")
        w.site.rate([("24K", 73), ("22K", 66.4), ("18K", 54.3)])
        w.go()
        self.assertEqual((w.site.offered(), w.rec()["says"].split("\n")[0]), (False, "18K has no rate from an earlier day to compare 54.3 with. BAND would sell at 118.60."))
        w.site.rate([("24K", 73), ("22K", 66.4), ("18K", 54.3)], tick=1)
        w.go()
        self.assertEqual((w.site.offered(), w.rec()["rates"][2]["words"]), (True, "The first rate, said to be right"))

    def test_a_rate_checked_by_the_service_before_this_version_stands(self):
        w = shop()
        rec = w.site.rate([("24K", 72.5)])
        rec["rates"][0].update(checked_rate=72.5, checked_purity="24K")
        rec["checked_rows"] = 1
        w.go()
        self.assertTrue(w.site.offered())

    def test_a_later_day_is_written_at_once_and_taken_back_whole(self):
        w = shop()
        w.morning()
        w.morning((("24K", 73), ("22K", 67)), offset=1)
        tm = w.site.day(1)
        self.assertEqual((w.site.rings("COIN"), w.site.rings("COIN", on=tm), w.site.rings("COIN", uom="Box", on=tm)), (740.0, 745.0, 7450.0))
        self.assertEqual(w.pay(("COIN", 1)), gold.ALLOW)
        w.site.press("Correct", 1)
        w.go()
        self.assertEqual((w.site.rings("COIN", on=tm), w.site.rings("COIN")), (0, 740.0))
        for _ in (1, 2):
            self.assertEqual(w.rec(1)["says"], "The prices written for this day were taken back.")
            w.go()
        w.site.press("Confirm", 1)
        w.go()
        w.site.clock = datetime.datetime.fromisoformat(f"{tm} 00:01:00")             # the site's midnight, before any pass
        self.assertEqual((w.site.rings("COIN"), w.pay(("COIN", 1))), (745.0, gold.ALLOW))
        self.refused(w.pay({"item_code": "COIN", "rate": 740}), "is not at today's gold price. Ring it again as a new line")

    def test_a_taken_back_day_is_ended_though_the_pass_was_cut(self):
        for today in (True, False):                                                  # a day with a rate, and a Sunday with none
            w = shop()
            if today:
                w.morning()
            w.morning(offset=1)
            w.site.press("Correct", 1)
            w.site.fail = lambda what: what[:2] == ("save", A.PRICE)
            w.go()
            w.site.fail = None
            w.go()
            self.assertEqual((w.site.rings("COIN", on=w.site.day(1)), w.site.rings("COIN")), (0, 740.0 if today else 700))

    def test_the_first_rate_is_for_tomorrow(self):
        w = shop()
        w.morning(offset=1)
        self.assertEqual((w.site.rings("COIN"), w.site.rings("COIN", on=w.site.day(1)), w.site.rings("COIN", on=w.site.day(2))), (700, 740.0, 0))
        self.assertEqual(w.pay(("COIN", 1)), gold.ALLOW)                             # today is not the app's yet

    def test_a_figure_changed_under_a_confirmed_rate_prices_nothing(self):
        w = shop()
        w.morning()
        w.rec()["rates"][0]["rate"] = 99
        w.rec()["modified"] = w.site.tick()
        w.go()
        self.assertEqual((w.site.rings("COIN"), w.rec()["says"], w.pay(("COIN", 1))), (740.0, A.CHANGED, gold.ALLOW))
        w.site.tick(86400)
        rec = w.site.rate([("24K", 73)])
        rec.update(workflow_state=gold.CONFIRMED, confirmed_as="Confirmed")          # imported as confirmed: nobody checked it
        w.go()
        self.assertEqual((w.site.rings("COIN"), w.rec()["says"]), (0, A.CHANGED))

    def test_the_far_figure_the_tick_and_a_quick_second_save(self):
        w = shop(LAST)
        w.morning()
        w.site.press("Correct")
        w.site.rate([("24K", 725), ("22K", 66.4)])
        w.go()
        self.assertFalse(w.site.offered())
        self.assertIn("24K is about ten times the last confirmed rate before today, 72.", w.rec()["says"])
        w.site.rate([("24K", 725), ("22K", 66.4)], tick=1)
        w.go()
        self.assertEqual((w.site.offered(), w.rec()["change_is_right"]), (True, 0))
        w.site.rate([("24K", 726), ("22K", 66.4)])
        self.assertFalse(w.site.offered())
        w.go()
        self.assertFalse(w.site.offered())
        w.site.rate([("24K", 72.6), ("22K", 66.4)])
        w.go()
        w.rec()["rates"][1]["purity"] = "18K"
        self.assertFalse(w.site.offered())

    def test_a_save_that_crosses_the_services_own_is_kept(self):
        """The keeper saves another figure at each call of the pass in turn: it is never put back, and is checked at the next pass."""
        for n in range(40):
            w = shop(LAST)
            w.morning()
            w.site.press("Correct")
            w.site.edit("RING", weight_per_unit=4.5)                                 # so that the pass writes prices, and the record more than once:
            w.site.item("NEW", 1, "24K")                                             # the count of items moves after the write
            w.site.rate([("24K", 72.6), ("22K", 66.4)])
            left = [n]

            def person(what):
                left[0] -= 1
                if left[0] == -1:
                    w.site.rate([("24K", 72.9), ("22K", 66.4)])
            w.site.before = person
            w.go()
            self.assertEqual(w.rec()["rates"][0]["rate"], 72.9 if left[0] < 0 else 72.6, n)
            w.site.before = None
            w.go()
            self.assertEqual((w.rec()["rates"][0]["checked_rate"], w.site.offered()), (72.9 if left[0] < 0 else 72.6, True), n)
        self.assertGreaterEqual(left[0], 0, "more calls than the loop reaches")

    def test_a_correction_in_the_middle_of_the_write(self):
        w = shop(LAST)
        for i in range(100):
            w.site.item(f"R{i:03d}", 1 + i, "24K")
        w.morning()
        w.site.press("Correct")
        w.site.rate([("24K", 73), ("22K", 66.4)])
        w.go()
        w.site.press("Confirm")
        writes = []

        def person(what):
            if what[:2] == ("save", A.PRICE):
                writes.append(1)
                if len(writes) == 3:
                    w.site.press("Correct")
        w.site.before = person
        w.go()
        w.site.before = None
        self.assertEqual(w.site.rings("R099"), 7300.0)                               # confirmed once: the day's rate until the next yes
        self.assertEqual(w.pay(("R099", 1), ("COIN", 1)), gold.ALLOW)
        w.site.rate([("24K", 72), ("22K", 66.4)])
        w.go()
        w.site.press("Confirm")
        w.go()
        self.assertEqual({w.site.rings(f"R{i:03d}") for i in range(100)}, {72.0 * (i + 1) for i in range(100)})

    def test_a_correction_stops_the_write_that_runs(self):
        """A rate for tomorrow taken back while its prices are being written: no row of it is written after that."""
        w = shop()
        for i in range(200):
            w.site.item(f"R{i:03d}", 1 + i, "24K")
        w.morning()
        w.site.rate([("24K", 73), ("22K", 66.4)], offset=1)
        w.go()
        w.site.press("Confirm", 1)
        n = [0]

        def person(what):
            if what[:2] == ("insert", A.PRICE):
                n[0] += 1
                if n[0] == 20:
                    w.site.press("Correct", 1)
        w.site.before = person
        w.go()
        w.site.before = None
        self.assertLess(n[0], 100)
        self.assertEqual({w.site.rings(f"R{i:03d}", on=w.site.day(1)) for i in range(200)}, {0})

    def test_a_long_write_goes_on_at_the_next_pass(self):
        """The function's time ends before the write does: every call takes a second here, and a pass has 60."""
        w = shop(LAST)
        for i in range(400):
            w.site.item(f"R{i:03d}", 1, "24K")
        w.site.rate([("24K", 72.5), ("22K", 66.4)])
        w.go()
        w.site.press("Confirm")
        w.site.before = lambda what: w.site.tick(1)
        for n in range(1, 40):
            w.go(until=60)
            done = w.rec()["progress"].split(" ")[0]
            if done == "403":
                break
            self.assertEqual(w.pay(("BAR", 1)), gold.ALLOW)                          # written in the first minute, sold from then on
        self.assertTrue(3 < n < 39, n)
        self.assertEqual({w.site.rings(f"R{i:03d}") for i in range(400)}, {72.5})

    def test_no_item_to_price(self):
        w = World()
        w.morning((("24K", 72.5),))
        self.assertEqual(w.rec()["progress"], "No item to price: set Gold purity and Weight Per Unit, in grams, on your gold items.")

    def test_a_rate_confirmed_while_the_settings_are_wrong(self):
        w = shop(LAST)
        w.morning()
        w.site.press("Correct")
        w.site.rate([("24K", 73), ("22K", 66.4)])
        w.go()
        w.site.press("Confirm")
        w.site.settings["rounding_step"] = 7.005
        w.go()
        self.assertEqual((w.site.rings("COIN"), w.pay(("COIN", 1)), w.book()["days"][w.site.today]["rates"]["24K"]), (740.0, gold.ALLOW, "72.5"))
        w.site.settings["rounding_step"] = 0
        w.go()
        self.assertEqual((w.site.rings("COIN"), w.pay(("COIN", 1))), (745.0, gold.ALLOW))

    def test_a_past_day_says_so(self):
        w = shop()
        w.site.rate([("24K", 72)], offset=-1)
        w.go()
        self.assertEqual((w.rec(-1)["says"], w.site.offered(-1)), ("This day is past: its prices are not changed. Add a Gold rate for today.", False))

    def test_a_store_that_was_lost(self):
        w = shop()
        w.morning()
        w.site.tick(86400)
        w.store.clear()
        w.site.rate([("24K", 725), ("22K", 66.5)])
        w.go()
        self.assertIn("24K is about ten times", w.rec()["says"])                           # the last rate is read from the site again
        w.site.rate([("24K", 73), ("22K", 66.5)])
        w.go()
        w.site.press("Confirm")
        w.go()
        w.store.clear()
        w.go()
        self.assertEqual((w.did["written"], w.pay(("COIN", 1))), (0, gold.ALLOW))
        self.refused(w.pay({"item_code": "COIN", "rate": 700}), "is not at today's gold price")


class ItemTest(Quiet):
    def setUp(self):
        super().setUp()
        self.w = shop(LAST)
        self.w.morning()

    def test_a_changed_item_is_priced_again_today_and_tomorrow(self):
        w = self.w
        w.morning(offset=1)
        w.site.edit("RING", weight_per_unit=4.5)
        self.assertEqual(w.pay(("RING", 1)), gold.ALLOW)                             # until the next pass the price that stands is the price
        w.go()
        self.assertEqual((w.site.rings("RING"), w.site.rings("RING", on=w.site.day(1))), (338.8, 338.8))
        self.assertEqual((w.pay(("RING", 1)), w.rec()["repriced"]), (gold.ALLOW, "RING: 330.50 → 338.80"))
        self.refused(w.pay({"item_code": "RING", "rate": 330.5}), "is not at today's gold price")

    def test_a_new_item_and_a_new_unit_at_noon(self):
        w = self.w
        w.site.item("STUD", 2, "22K", 5)
        w.site.edit("BAR", uoms={"Nos": 1, "Pair": 2})
        w.go()
        self.assertEqual((w.site.rings("STUD"), w.site.rings("BAR", uom="Pair"), w.rec()["repriced"]), (137.8, 7250.0, "STUD: no price → 137.80"))
        self.assertEqual(w.pay(("STUD", 1), {"item_code": "BAR", "uom": "Pair"}), gold.ALLOW)

    def test_an_item_that_can_no_longer_be_priced(self):
        w = self.w
        for code, kw, why in (("COIN", {"weight_per_unit": 0}, "its weight is 0"), ("RING", {"custom_is_weighted_item": 1}, "sold by weight"), ("BAR", {"disabled": 1}, "disabled")):
            w.site.edit(code, **kw)
            w.go()
            self.assertEqual(w.site.live(code), [], code)
            self.refused(w.pay((code, 1)), f"{code} has no gold price: {why}. Ask head office.")
            self.assertIn(why, w.rec()["not_priced"])
        w.site.edit("COIN", weight_per_unit=10)
        w.go()
        self.assertEqual((w.site.rings("COIN"), w.site.rings("COIN", uom="Box"), w.pay(("COIN", 1))), (740.0, 7400.0, gold.ALLOW))

    def test_an_item_whose_purity_was_taken_off_is_the_retailers_again(self):
        w = self.w
        w.site.edit("RING", **{gold.F_PURITY: None})
        w.site.tick(A.FULL_S)
        w.go()
        self.assertEqual(w.site.live("RING"), [])
        w.site.price("RING", 345, frm=w.site.today)
        w.go()
        self.assertEqual((w.site.rings("RING"), w.pay(("RING", 1))), (345, gold.ALLOW))

    def test_the_apps_own_writes_bring_no_second_reading(self):
        w = self.w
        for i in range(30):
            w.site.item(f"R{i:03d}", 1, "24K")
        w.go(12)
        w.morning(offset=1)
        w.site.calls.clear()
        w.go()
        self.assertEqual([c[:2] for c in w.site.calls if c[1] in ("Item", A.PRICE)], [("rows", "Item"), ("rows", A.PRICE)])

    def test_a_unit_that_left_the_item(self):
        w = self.w
        w.site.edit("COIN", uoms={"Nos": 1})
        w.site.press("Correct")
        w.site.rate([("24K", 73), ("22K", 66.4)])
        w.go()
        w.site.press("Confirm")
        w.go()
        self.assertEqual((w.site.rings("COIN"), w.did["refused"]), (745.0, 0))
        self.refused(w.pay({"item_code": "COIN", "uom": "Box", "rate": 7400}), "COIN has no gold price: none for Box. Ask head office.")

    def test_a_price_someone_else_wrote_is_put_back_and_shown(self):
        w = self.w
        w.go(25)                                                                     # nothing was saved for a while
        mine = next(n for n, r in w.site.prices.items() if r["item_code"] == "RING" and r["valid_from"] == w.site.today)
        w.site.prices[mine].update(price_list_rate=300, modified=w.site.tick(), modified_by="a manager")      # a manager's discounted sale, the site's own switch
        w.go()
        self.assertEqual((w.site.rings("RING"), w.pay(("RING", 1))), (330.5, gold.ALLOW))
        self.assertIn("RING", w.rec()["replaced"])
        w.go(25)
        del w.site.prices[mine]                                                      # a deleted row makes no sign: found within the half hour
        w.go(31)
        self.assertEqual(w.site.rings("RING"), 330.5)

    def test_a_price_the_site_refuses(self):
        w = self.w
        w.site.press("Correct")
        w.site.rate([("24K", 73), ("22K", 66.4)])
        w.go()
        w.site.press("Confirm")
        real, w.site.refuses = w.site.refuses, lambda row: "engine.X: held" if row["item_code"] == "BAR" else real(row)
        w.go()
        self.assertEqual((w.site.rings("BAR"), w.site.rings("COIN")), (3625.0, 745.0))
        self.assertEqual(w.rec()["progress"].split(".")[0], "2 of 3 items written")
        self.assertIn("1 item not priced: its price was refused (Store: held). BAR", w.rec()["not_priced"])
        self.assertEqual(w.pay(("BAR", 1), ("COIN", 1)), gold.ALLOW)                 # the price that stands is what the site holds
        w.go(12)
        w.site.refuses = real
        w.go()
        self.assertEqual((w.site.rings("BAR"), w.rec()["progress"].split(".")[0]), (3650.0, "3 of 3 items written"))

    def test_an_old_price_stays_while_the_site_refuses_the_new_one(self):
        w = shop()
        w.site.refuses, real = lambda row: "engine.X: held" if row["item_code"] == "COIN" and row["valid_from"] == w.site.today else real(row), w.site.refuses
        w.morning()
        self.assertEqual((w.site.rings("COIN"), w.site.rings("RING"), w.pay(("COIN", 1))), (700, 330.5, gold.ALLOW))
        w.site.refuses = real
        w.go()
        self.assertEqual((w.site.rings("COIN"), w.pay(("COIN", 1))), (740.0, gold.ALLOW))

    def test_a_new_rounding_prices_everything_again_at_once(self):
        w = self.w
        w.go(15)
        w.site.settings["rounding_step"] = 5
        w.go()
        self.assertEqual((w.site.rings("RING"), w.pay(("RING", 1))), (330.0, gold.ALLOW))

    def test_the_settings_stop_the_app_and_no_gold_is_refused_for_it(self):
        w = self.w
        w.site.settings["rounding_step"] = 7.005
        w.go()
        self.assertIn("finer than USD allows", w.site.settings["says"])
        self.assertIn("finer than USD allows", w.rec()["says"])
        w.site.press("Correct")
        w.site.press("Confirm")                                                      # confirmed again meanwhile
        w.go()
        self.assertEqual((w.site.rings("COIN"), w.pay(("COIN", 1))), (740.0, gold.ALLOW))
        w.go(15)
        w.site.settings["rounding_step"] = 5
        w.go()
        self.assertEqual((w.site.rings("RING"), w.site.settings["says"], w.pay(("RING", 1))), (330.0, "", gold.ALLOW))


class OtherPricesTest(Quiet):
    def test_a_list_the_settings_do_not_name_is_shown_and_never_changed(self):
        w = shop()
        w.site.list("Airport", named=False)
        w.site.list("Dubai", "AED", named=False)
        w.site.price("COIN", 699, "Airport")
        w.site.price("COIN", 2600, "Dubai")
        w.site.price("RING", 1, "Airport", frm="2026-01-01", to="2026-02-01")          # past: not shown
        w.morning()
        self.assertEqual(w.rec()["other_lists"], "Airport holds 1 gold price this app did not write (COIN). Ask your administrator to add Airport in Gold pricing settings, or end that price.\n"
                         "Dubai is in AED and holds 1 gold price (COIN). The app cannot price it: end that price, or accept that gold is refused on it.")
        self.assertEqual(w.site.rings("COIN", "Airport"), 699)
        self.refused(w.pay(("COIN", 1), price_list="Airport"), "COIN is not at today's gold price: this sale's price list has its own price. Ask head office.")
        self.refused(w.pay({"item_code": "COIN", "rate": 730}), "Ring it again as a new line")      # another sale's old price is not that list's doing
        self.refused(w.pay(("COIN", 1), currency="AED"), "COIN has no gold price: this sale is in AED. Ask head office.")
        w.site.settings["price_lists"].append({"price_list": "Airport"})
        w.go()
        self.assertEqual((w.site.rings("COIN", "Airport"), w.rec()["other_lists"].count("\n"), w.pay(("COIN", 1), price_list="Airport")), (740.0, 0, gold.ALLOW))

    def test_a_customers_row_and_a_batchs_are_counted_and_never_read_whole(self):
        w = shop()
        w.morning()
        hers = w.site.price("COIN", 680, customer="ANA")
        w.site.price("BAR", 3000, batch="B-1")
        w.site.price("BAR", 3000, customer="ANA", to="2026-02-01")
        w.go()
        self.assertEqual(w.rec()["named_prices"], "Store holds 2 gold prices for one customer or one batch (BAR, COIN). At Checkout, gold at that price is refused: end the customer's price, delete the batch's.")
        self.assertEqual((w.site.prices[hers]["price_list_rate"], w.site.rings("COIN", customer="ANA")), (680, 680))
        self.refused(w.pay({"item_code": "COIN", "rate": 680}), "COIN: not today's gold price. Ring it again. If refused again, a customer or batch price is on record: ask head office.")
        self.refused(w.pay({"item_code": "RING", "rate": 1}), "RING is not at today's gold price. Ring it again as a new line, or in a new sale.")
        w.site.prices[hers].update(valid_upto="2026-12-01", modified=w.site.tick())
        w.go()
        self.assertIn("1 gold price", w.rec()["named_prices"])

    def test_every_read_names_its_fields_and_a_named_row_arrives_as_three(self):
        w = shop()
        w.morning()
        w.site.price("COIN", 680, customer="ANA")
        w.go()
        for what, doctype, *rest in w.site.calls:
            self.assertIn((what, doctype), {("rows", d) for d in ("Item", A.PRICE, "Price List", gold.RATE)} | {("me", "me"), ("doc", gold.SETTINGS), ("save", gold.SETTINGS), ("save", gold.RATE), ("save", A.PRICE), ("insert", A.PRICE)})
            if doctype == A.PRICE and what == "rows":
                fields, filters = rest
                self.assertFalse({"customer", "batch_no", "supplier"} & set(fields))
                if not all(str(f) in filters for f in A.FOR_ALL):
                    self.assertLessEqual(set(fields), {"name", "item_code", "price_list"})
            if doctype == "Item":
                self.assertFalse({"item_name", "description", "valuation_rate", "last_purchase_rate"} & set(rest[0]))
            if doctype == gold.RATE and what == "rows":
                self.assertFalse({"owner", "modified_by"} & set(rest[0]))
        kept = json.dumps(w.store)
        for word in ("ANA", "the name", "the description"):
            self.assertNotIn(word, kept)


class PayTest(Quiet):
    def setUp(self):
        super().setUp()
        self.w = shop()
        self.w.morning()

    def test_discounts_and_free_rows_are_the_retailers(self):
        pay = self.w.pay
        self.assertEqual(pay({"item_code": "COIN", "off": 74}, {"item_code": "RING", "qty": 3, "off": 33.05}, {"item_code": "COIN", "off": 740}), gold.ALLOW)
        self.assertEqual(pay({"item_code": "COIN", "rate": 0, "free": 1}), gold.ALLOW)
        self.refused(pay({"item_code": "COIN", "rate": 0}), "is not at today's gold price")
        self.refused(pay({"item_code": "COIN", "rate": 730, "off": 10}), "is not at today's gold price")
        self.refused(pay({"item_code": "COIN", "rate": 739.99}), "is not at today's gold price")          # to the cent where nothing was taken off

    def test_a_discount_the_till_rounded_is_no_other_price(self):
        line = {"rate_minor": 3334, "discount_minor": 1667, "qty_milli": 1000}
        price, slack = gold.before_discount(line)
        self.assertLessEqual(abs(price - 5000), slack)
        self.assertEqual(gold.before_discount({"rate_minor": 3333, "discount_minor": 5000, "qty_milli": 3000}), (5000, 1))

    def test_a_gold_line_coming_back(self):
        back = {"item_code": "COIN", "qty": -1}
        for more in ({"stage": "return", "return_of": {"channel": "none", "invoice": "", "paid_by": []}}, {"stage": "sale"}):
            self.refused(self.w.pay(("BAR", 1), back, **more), "COIN is priced by the day's gold rate. Find its sale and return it against that.")
        for channel in ("pos", "order", "layaway", "something new"):
            self.assertEqual(self.w.pay(back, stage="return", return_of={"channel": channel, "invoice": "X"}), gold.ALLOW)
        self.assertEqual(self.w.pay({"item_code": "TEA", "qty": -1}, stage="return", return_of={"channel": "none"}), gold.ALLOW)
        self.w.site.tick(86400)
        self.refused(self.w.pay({**back, "rate": 740}, ("RING", 1)), "Find its sale")                      # before the day's rate: still the reason that helps

    def test_an_exchange_and_a_changed_order_from_27_1_0_send_more_and_are_judged_the_same(self):
        more = {"exchange_of": {"invoice": "S-1", "channel": "pos", "paid_by": ["Cash"], "lines": [{"item_code": "COIN", "qty_milli": -1000, "amount_minor": -70000}]}, "changes_order": "SO-1"}
        self.assertEqual(self.w.pay(("BAR", 1), **more), gold.ALLOW)
        self.refused(self.w.pay({"item_code": "BAR", "rate": 3600}, **more), "is not at today's gold price")

    def test_while_the_write_runs(self):
        w = self.w
        for i in range(90):
            w.site.item(f"R{i:03d}", 1 + i, "24K")
        w.site.tick(86400)
        w.site.rate([("24K", 73), ("22K", 66.4)])
        w.go()
        w.site.press("Confirm")
        answers, stale = {}, set()

        def cashier(what):
            if what[:2] == ("save", A.PRICE):
                stale.add(w.pay({"item_code": "BAR", "rate": 1}).get("reason"))
            if what[:2] in (("insert", A.PRICE), ("save", A.PRICE)):
                for code in ("BAR", "RING"):
                    answers.setdefault(code, set()).add(w.pay((code, 1)).get("reason", "allow"))
        w.site.before = cashier
        w.go()
        w.site.before = None
        self.assertEqual(stale, {gold.WRITING})
        self.assertEqual(answers["RING"], {gold.WRITING})                            # among the last written
        self.assertIn("allow", answers["BAR"])                                       # sold as soon as it was
        self.assertEqual(w.pay(("RING", 1), ("BAR", 1)), gold.ALLOW)


class CallTest(Quiet):
    """The till's call at the service's own door, and the many retailers."""

    def setUp(self):
        super().setUp()
        self.w = shop()
        self.w.morning()
        self.now = 1_800_000_000
        table = standin.Store({"a.example.com": {"url": "https://a.example.com", "secrets": {"ivendnext_gld:sub:gold": "s3cret", "user:x@y": "k:s"}}, "b.example.com": {"url": "https://b.example.com", "secrets": {}}})
        table.sites = lambda: [k for k in table if "|" not in k]
        table.claim = lambda name, now, stale: name not in table and not dict.__setitem__(table, name, {"at": now})
        self.table = table
        self.svc = A.Service({"IVN_LIBRARY_APP": "ivendnext_gld", "GLD_PREFIX": "PP GLD"}, store=table, tenants=lambda url, key: self.w.site, now=lambda: self.now)

    def call(self, body, secret=b"s3cret", site="a.example.com", at=None, **more):
        raw, stamp = json.dumps(body).encode(), str(at or self.now)
        sign = base64.b64encode(hmac.new(secret, stamp.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        return self.svc.handle("POST", A.ROUTE, {"X-iVendNext-Site": site, "X-iVendNext-Timestamp": stamp, "X-iVendNext-Signature": sign, **more}, raw)

    def body(self, rate=74000):
        return {"point": "check/1", "context": {"v": 1, "stage": "sale", "currency": "USD", "price_list": "Store", "operator": "ana@shop.example", "customer": "CUST-1",
                                                "lines": [{"item_code": "COIN", "item_name": "Coin", "qty_milli": 1000, "uom": "Nos", "rate_minor": rate, "discount_minor": 0, "is_free_item": 0, "promo_qty_milli": 0}]}}

    def pass_(self):
        self.now = int((self.w.site.clock - datetime.datetime(1970, 1, 1)).total_seconds() - 5.5 * 3600)
        return self.svc.run()

    def test_from_the_pass_to_the_answer(self):
        self.assertEqual(self.call(self.body()), (200, gold.ALLOW))                  # nothing worked yet: nothing judged
        self.assertEqual(set(self.pass_()), {"a.example.com", "b.example.com"})
        self.assertEqual(self.call(self.body()), (200, gold.ALLOW))
        code, answer = self.call(self.body(70000))
        self.assertEqual((code, answer["verdict"]), (200, "refuse"))
        logged = self.said.getvalue()
        for word in ("ana@shop", "CUST-1", "COIN", "s3cret", "74000"):
            self.assertNotIn(word, logged)
        self.assertNotIn("CUST-1", json.dumps(self.table))
        self.assertEqual([k for k in self.table if k.startswith("pass|")], [])

    def test_signature_age_test_call_and_shape(self):
        self.assertEqual(self.call(self.body(), secret=b"other")[0], 401)
        self.assertEqual(self.call(self.body(), site="b.example.com")[0], 401)
        self.assertEqual(self.call(self.body(), at=self.now - 400)[0], 401)
        self.assertEqual(self.call({"point": "check/1"}), (400, {"error": "not a check call"}))
        self.assertEqual(self.svc.handle("GET", "/health", {}, b""), (200, {"ok": 1}))
        self.assertEqual(self.svc.handle("POST", "/", {}, b"")[0], 404)

    def test_a_store_that_does_not_answer_gives_the_till_no_answer(self):
        self.pass_()
        real = self.table.get
        self.table.get = lambda k, d=None: real(k, d) if "|" not in k else (_ for _ in ()).throw(OSError("down"))
        self.assertEqual(self.call(self.body())[0], 503)

    def test_ones_trouble_stops_no_other_and_a_retailer_that_leaves_is_forgotten(self):
        self.table.put("b.example.com", {"url": "https://b.example.com", "secrets": {"user:x@y": "k:s"}})
        good, bad = self.w.site, standin.Site()
        bad.doc = lambda *a: {}["a fault of our own"]
        self.svc.tenants = lambda url, key: bad if "b." in url else good
        out = self.pass_()
        self.assertIn("error", out["b.example.com"])
        self.assertIn("written", out["a.example.com"])
        self.assertTrue([k for k in self.table if k.startswith("gold|a.example.com")])
        real = standin.A.shops.handle
        self.addCleanup(setattr, A.shops, "handle", real)
        A.shops.handle = lambda *a: (200, {"disconnected": "a.example.com"})             # the template's own test covers the key
        self.svc.handle("POST", A.shops.DISCONNECT, {}, b"{}")
        self.assertFalse([k for k in self.table if k.startswith("gold|a.example.com")])

    def test_sites_that_do_not_answer_hold_up_no_other(self):
        """Two sites take their first call and say nothing until the third retailer's pass is over. A pass that starts meanwhile
        serves the third again and leaves those two alone."""
        for n in ("b.example.com", "c.example.com"):
            self.table.put(n, {"url": f"https://{n}", "secrets": {"user:x@y": "k:s"}})
        over, gone, waited, out, delete = threading.Event(), threading.Event(), [], {}, self.table.delete

        class Silent:
            def doc(self, *a):
                waited.append(over.wait(10))
                raise A.TenantError("GET System Settings -> TimeoutError")
        self.svc.tenants = lambda url, key: self.w.site if "a." in url else Silent()

        def released(name):
            delete(name)
            if name == "pass|a.example.com":
                gone.set()
        self.table.delete = released
        self.w.site.edit("COIN", **{gold.F_MAKING: 25})
        self.addCleanup(setattr, A.random, "shuffle", A.random.shuffle)
        A.random.shuffle = lambda sites: sites.reverse()                             # the two silent ones come first
        first = threading.Thread(target=lambda: out.update(self.pass_()))
        first.start()
        self.assertTrue(gone.wait(5), "the other retailer waited for the two that do not answer")
        self.assertEqual(self.w.site.rings("COIN"), 750)
        self.assertEqual(sorted(self.pass_()), ["a.example.com"])
        over.set()
        first.join()
        self.assertEqual((waited, sorted(out), out["b.example.com"]), ([True, True], ["a.example.com", "b.example.com", "c.example.com"], {"error": "GET System Settings -> TimeoutError"}))
        self.assertEqual([k for k in self.table if k.startswith("pass|")], [])

    def test_the_days_clock_is_the_sites_never_the_hosts(self):
        self.pass_()
        kolkata_midnight = datetime.datetime(2026, 12, 24, 18, 30, tzinfo=datetime.timezone.utc).timestamp()
        self.now = int(kolkata_midnight) - 60
        self.assertEqual(self.call(self.body())[1], gold.ALLOW)
        self.now = int(kolkata_midnight) + 60
        self.assertEqual(self.call(self.body())[0], 503)                             # a new day, its rates not read yet: no answer
        self.svc.run()
        self.assertIn("There is no gold rate for 24K today", self.call(self.body())[1]["reason"])

    def test_a_store_west_of_the_host(self):
        self.w.site.zone = "America/New_York"
        self.now = int(datetime.datetime(2026, 12, 25, 3, 0, tzinfo=datetime.timezone.utc).timestamp())        # the 24th, 22:00 in New York
        self.svc.run()
        self.assertEqual(self.call(self.body())[1], gold.ALLOW)
        self.assertEqual(self.call(self.body(70000))[1]["verdict"], "refuse")
        self.now += 2 * 3600
        self.svc.run()
        self.assertIn("There is no gold rate for 24K today", self.call(self.body())[1]["reason"])

    def lost(self, where):
        """The site as it is without the app's key (``key``), or without one right of the app's role (a record type; ``write``, ``create``)."""
        site, real = self.w.site, {k: getattr(self.w.site, k) for k in ("doc", "rows", "save", "insert")}

        def reads(verb):
            def go(doctype, *a, **k):
                if where in ("key", doctype):
                    raise A.KeyRefused(f"GET {doctype} -> HTTP 403", 403)
                return real[verb](doctype, *a, **k)
            return go

        def writes(verb):
            def go(doctype, body):
                if where == "key":
                    raise A.KeyRefused(f"{verb} -> HTTP 401", 401)
                if doctype != A.PRICE or where != "write" and (where, verb) != ("create", "insert"):
                    return real[verb](doctype, body)
                if verb == "insert":
                    raise A.KeyRefused("POST Item Price -> HTTP 403", 403, A.Denied("the app's role may not write it"))
                return {d["docname"]: A.Denied("the app's role may not write it") for d in body}
            return go
        site.doc, site.rows, site.save, site.insert = reads("doc"), reads("rows"), writes("save"), writes("insert")

        def back():
            site.doc, site.rows, site.save, site.insert = real.values()
        self.addCleanup(back)
        return back

    TEA = {"item_code": "TEA", "item_name": "Tea", "qty_milli": 1000, "uom": "Nos", "rate_minor": 900, "discount_minor": 0, "is_free_item": 0, "promo_qty_milli": 0}

    def test_with_the_key_or_a_right_lost_no_gold_is_judged_and_the_retailers_setting_decides(self):
        """The same day and the next: never *There is no gold rate*, never a pass for a price nobody could look at."""
        for where in ("key", "System Settings", gold.SETTINGS, gold.RATE, "Price List", "Item", A.PRICE):
            self.setUp()
            self.w.site.item("NEW", 10, "24K")                       # so that the pass has an item to read and to price
            self.pass_()
            tea = {"point": "check/1", "context": {**self.body()["context"], "lines": [self.TEA]}}
            back = self.lost(where)
            for day in (0, 1):
                self.w.site.tick(86400 * day)
                self.w.site.edit("NEW", weight_per_unit=11)
                self.assertIn("error", self.pass_()["a.example.com"], where)
                for rate in (74000, 70000):
                    self.assertEqual(self.call(self.body(rate))[0], 403, (where, day, rate))
                self.assertEqual(self.call(tea), (200, gold.ALLOW), (where, day))                # no gold on it: the app has nothing to say
                refund = {"point": "check/1", "context": {**self.body()["context"], "stage": "return", "return_of": {"channel": "till"}}}
                self.assertEqual(self.call(refund), (200, gold.ALLOW), (where, day))
            back()
            self.pass_()
            self.assertIn("There is no gold rate for 24K today", self.call(self.body())[1]["reason"], where)      # judged again, by the site as it is

    def test_with_the_right_to_write_prices_lost_no_gold_is_judged(self):
        self.pass_()
        back = self.lost("write")
        self.w.site.tick(86400)
        self.w.site.rate([("24K", 73), ("22K", 66)])
        self.pass_()
        self.w.site.press("Confirm")
        self.pass_()
        self.assertIn("the app's role may not write it", self.w.rec()["not_priced"])
        self.assertEqual(self.call(self.body())[0], 403)
        back()
        self.pass_()
        self.assertEqual(self.call(self.body(74500)), (200, gold.ALLOW))

    def test_a_new_piece_the_app_may_not_price_never_sells_unseen(self):
        """*Create* alone lost: the piece came in today, so the app has never priced it, and somebody typed a price."""
        for where in ("create", "key"):
            self.setUp()
            self.pass_()
            self.w.site.item("NEW", 10, "24K")
            if where == "key":
                back = self.lost("create")                          # refused once while the site was read, then the key went too
                self.pass_()
                back()
            self.lost(where)
            self.pass_()
            new = self.body(10)
            new["context"]["lines"][0]["item_code"] = "NEW"
            self.assertEqual(self.call(new)[0], 403, where)
            self.assertEqual(self.call(self.body())[0], 403, where)

    def test_gold_back_without_its_sale_is_refused_whatever_the_key(self):
        self.pass_()
        self.lost("key")
        self.pass_()
        back = self.body()
        back["context"]["lines"][0]["qty_milli"] = -1000
        self.assertIn("Find its sale and return it against that.", self.call(back)[1]["reason"])

    def test_a_refusal_that_needs_no_rate_does_not_wait_for_the_days_first_pass(self):
        self.pass_()
        self.now += 86400
        back = self.body()
        back["context"]["lines"][0]["qty_milli"] = -1000
        self.assertIn("Find its sale", self.call(back)[1]["reason"])
        self.assertEqual(self.call(self.body())[0], 503)

    def test_a_rate_the_app_may_not_write_on_stops_no_sale_of_today(self):
        self.pass_()
        real = self.w.site.save
        self.w.site.save = lambda doctype, docs: {d["docname"]: A.Denied("the app's role may not write it") for d in docs} if doctype == gold.RATE else real(doctype, docs)
        self.w.site.rate([("24K", 74)], 1)
        self.pass_()
        self.assertEqual(self.call(self.body()), (200, gold.ALLOW))

    def test_before_the_first_whole_pass_nobody_knows_which_items_are_gold(self):
        self.lost("key")
        self.pass_()
        self.assertEqual(self.call(self.body())[0], 403)
        self.assertEqual(self.call({"point": "check/1", "context": {**self.body()["context"], "lines": [self.TEA]}})[0], 403)

    def test_a_site_that_has_handed_over_no_key(self):
        self.table.put("b.example.com", {"url": "https://b.example.com", "secrets": {"ivendnext_gld:sub:gold": "s3cret"}})
        self.assertEqual(self.call(self.body(), site="b.example.com")[0], 403)

    def test_a_site_that_is_slow_for_one_pass_is_still_judged(self):
        self.pass_()
        self.w.site.fail = lambda what: True
        self.assertIn("error", self.pass_()["a.example.com"])
        self.assertEqual(self.call(self.body()), (200, gold.ALLOW))
        self.assertEqual(self.call(self.body(70000))[1]["verdict"], "refuse")

    def test_the_library_copy_must_name_its_prefix(self):
        with self.assertRaises(SystemExit):
            A.Service({"IVN_LIBRARY_APP": "ivendnext_gld"}, store=self.table)


class Web(BaseHTTPRequestHandler):
    answers, seen = [], []

    def _go(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        type(self).seen.append((self.command, self.path, raw, self.client_address))
        code, body = type(self).answers.pop(0)
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        if code == 302:
            self.send_header("Location", "http://127.0.0.1:1/")
        self.end_headers()
        self.wfile.write(data)
    do_GET = do_POST = _go
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass


class DoorTest(Quiet):
    def setUp(self):
        super().setUp()
        Web.seen, Web.answers = [], []
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Web)
        srv.daemon_threads, srv.block_on_close = True, False
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.door = A.tenant_of(f"http://127.0.0.1:{srv.server_address[1]}", "k:s")

    def test_a_refused_save_answers_200_and_is_read(self):
        Web.answers = [(200, {"message": {"failed_docs": [{"doc": {"docname": "P1"}, "exc": "Traceback\n  x\nengine.exceptions.ValidationError: UOM <b>Box</b> not found in Item A\n"}]}}), (200, {"message": {"failed_docs": []}}), (200, {})]
        self.assertEqual(self.door.save(A.PRICE, [{"docname": "P1", "price_list_rate": 1}]), {"P1": "UOM Box not found in Item A"})
        self.assertEqual(json.loads(json.loads(Web.seen[0][2])["docs"]), [{"docname": "P1", "price_list_rate": 1, "doctype": "Item Price"}])
        self.assertEqual(self.door.save(A.PRICE, [{"docname": "P1"}]), {})
        with self.assertRaises(A.TenantError):
            self.door.save(A.PRICE, [{"docname": "P1"}])

    def test_a_read_without_the_field_it_asked_for_is_a_right_lost(self):
        Web.answers = [(200, {"data": [{"name": "COIN", "item_name": "Coin"}]}), (200, {"data": [{"name": "TEA", gold.F_PURITY: None}]})]
        with self.assertRaises(A.KeyRefused):
            self.door.rows("Item", ["name", gold.F_PURITY], [])
        self.assertEqual(self.door.rows("Item", ["name", gold.F_PURITY], []), [{"name": "TEA", gold.F_PURITY: None}])

    def test_a_save_refused_for_want_of_a_right_is_told_apart(self):
        Web.answers = [(200, {"message": {"failed_docs": [{"doc": {"docname": "P1"}, "exc": "Traceback\n  x\nengine.exceptions.PermissionError\n"}]}}),
                       (200, {"message": {"failed_docs": [{"doc": {"docname": "P1"}, "exc": "engine.exceptions.ValidationError: held\n"}]}})]
        self.assertEqual([isinstance(self.door.save(A.PRICE, [{"docname": "P1"}])["P1"], A.Denied) for _ in range(2)], [True, False])

    def test_one_connection_the_whole_list_and_no_redirect(self):
        Web.answers = [(200, {"data": []}), (200, {"data": []}), (302, {}), (417, {"exc_type": "ValidationError", "exception": "words of the site's"})]
        self.door.rows("Item", ["name"], [["name", "=", "A/B&C"]])
        self.door.rows("Item", ["name"], [])
        self.assertIn("limit_page_length=0", Web.seen[0][1])
        self.assertEqual(Web.seen[0][3], Web.seen[1][3])
        with self.assertRaises(A.TenantError) as e:
            self.door.rows("Item", ["name"], [])
        self.assertEqual(e.exception.code, 302)
        with self.assertRaises(A.TenantError) as e:
            self.door.insert(A.PRICE, {})
        self.assertEqual((e.exception.code, e.exception.why, "words" in str(e.exception)), (417, "words of the site's", False))
        self.door.close()

    def test_a_page_never_cuts_an_items_units(self):
        w = World()
        for i in range(7):
            w.site.item(f"I{i}", 1, "24K", uoms={"Box": 10, "Pair": 2})
        page, A.PAGE = A.PAGE, 4
        self.addCleanup(setattr, A, "PAGE", page)
        p = A.Pass(w.site, A.Memory(w.store, "s"), w.site.clock, time.monotonic() + 99)
        got = p.items()
        self.assertEqual((len(got), {len(i.units) for i in got.values()}), (7, {3}))


class TestCall(ReadingPoint, unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``), with the tests every point that reads the site shares: here the pass reads it, and the check answers from what the pass kept."""
    ROUTES = {A.ROUTE: (A.KEY, "s3cret")}
    READS = {A.ROUTE: {"System Settings", "PP GLD Gold Pricing Settings", "PP GLD Gold Rate", "Price List", "Item", "Item Price"}}

    def setUp(self):
        gold.use_prefix("PP GLD")
        super().setUp()

    def make(self, url):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        return A.Service({"IVN_SHOP_URL": url, "IVN_SHOP_KEY": "k:s", "IVN_CHECK_SECRET": "s3cret", "PP_STATE": state.name})

    def forget_key(self):
        self.svc.tenant = lambda: None

    def test_read_on_item_taken_away_brings_no_error_and_is_said(self):
        self.site.data = {"Item": [{"name": "COIN", "item_name": "Coin"}]}
        self.not_connected(A.ROUTE, "s3cret")


if __name__ == "__main__":
    unittest.main()
