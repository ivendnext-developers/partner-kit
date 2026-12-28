"""S25's answer to the extension point ``earn/1``: every answer holds the published contract (``contracts/`` read by
``tools/contracts/check.py``), the line agrees with the card the feed then makes for the same sale, a walk-in is told why
not, the shop's own reasons print nothing, and the door is signed like every call.

    python3 -m unittest discover -s samples/s25_gift_on_spend/tests -p 'test_earn.py'
"""

import base64
import datetime as dt
import functools
import hashlib
import hmac
import json
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [os.path.join(os.path.dirname(HERE), "service"), os.path.join(ROOT, "tools", "contracts")]
import app  # noqa: E402
import cards  # noqa: E402
import check  # noqa: E402
import earn  # noqa: E402
from fake_shop import sale, shop  # noqa: E402
from reading_point import ReadingPoint  # noqa: E402

T0 = dt.datetime(2026, 10, 15, 8, 0, tzinfo=dt.timezone.utc)
SECRET = "earn-secret"


def ctx(invoice, customer="C1", walk_in=False, group="Individual"):
    return {"v": 1, "point": "earn", "call": "sale", "invoice": invoice, "customer": customer,
            "customer_group": group, "walk_in": walk_in, "currency": "ZAR", "currency_exponent": 2}


def held(a):
    """The published contract's errors for an answer; [] in an app made from this sample, which carries no contracts/."""
    return check.errors("earn", "answer", a) if check.available() else []


class Answers(unittest.TestCase):
    def test_over_the_threshold_earns_and_the_feed_makes_that_many_cards(self):
        t = shop()
        sale(t, "S1", grand_total=1200)
        a = earn.answer(t, ctx("S1"))
        self.assertEqual(a, {"verdict": "earned", "lines": ["You earned 1 gift card, ZAR 100.00.", "Usable after 24 hours."]})
        self.assertEqual(held(a), [])
        self.assertEqual(len(cards.on_sale(t, cards.load_settings(t), "S1", T0)["cards"]), 1)   # the same rule

    def test_two_cards_say_each_and_agree_with_the_feed(self):
        t = shop(max_cards_per_sale=3, hold_hours=0)
        sale(t, "S2", grand_total=2500)
        a = earn.answer(t, ctx("S2"))
        self.assertEqual(a, {"verdict": "earned", "lines": ["You earned 2 gift cards, ZAR 100.00 each."]})
        self.assertEqual(held(a), [])
        self.assertEqual(len(cards.on_sale(t, cards.load_settings(t), "S2", T0)["cards"]), 2)

    def test_below_the_threshold_says_how_much_more(self):
        t = shop(threshold=5000)
        sale(t, "S3", grand_total=3799.5)
        a = earn.answer(t, ctx("S3"))
        self.assertEqual(a, {"verdict": "none", "lines": ["Spend ZAR 1,200.50 more for one."]})
        self.assertEqual(held(a), [])
        self.assertEqual(cards.on_sale(t, cards.load_settings(t), "S3", T0)["result"], "0 card(s)")

    def test_stored_value_does_not_earn_at_the_till_either(self):
        t = shop()
        sale(t, "S4", grand_total=1200, payments=[{"type": "Gift Certificate", "amount": 600}, {"type": "Cash", "amount": 600}])
        self.assertEqual(earn.answer(t, ctx("S4"))["lines"], ["Spend ZAR 400.00 more for one."])

    def test_a_walk_in_is_told_why_not(self):
        t = shop()
        sale(t, "S5", customer="Walk-in — Demo")
        for c in (ctx("S5", walk_in=True), ctx("S5", customer="Walk-in — Demo"), ctx("S5", customer="")):
            a = earn.answer(t, c)
            self.assertEqual(a, {"verdict": "none", "lines": [earn.WALK_IN]})
            self.assertEqual(held(a), [])

    def test_the_tills_anonymous_customer_is_told_why_not_even_off_the_list(self):
        # the till names the store's anonymous customer a walk-in; a card made to it (Walk-in customers left empty) is a
        # card no customer can claim, so the receipt never promises it
        t = shop(walk_in_customers="")
        sale(t, "S8", customer="Walk-in — Demo", grand_total=1200)
        self.assertEqual(earn.answer(t, ctx("S8", customer="Walk-in — Demo", walk_in=True)),
                         {"verdict": "none", "lines": [earn.WALK_IN]})

    def test_the_shops_own_reasons_print_nothing(self):
        cases = [(shop(enabled=0), {}), (shop(), {"customer": "STAFF1"}), (shop(), {"currency": "USD"}),
                 (shop(), {"transaction_mode": "Layaway"}), (shop(item={"custom_recharge": 1}), {})]
        for t, extra in cases:
            sale(t, "S6", grand_total=5000, **extra)
            group = "Staff" if extra.get("customer") == "STAFF1" else "Individual"
            a = earn.answer(t, ctx("S6", customer=extra.get("customer", "C1"), group=group))
            self.assertEqual(a, {"verdict": "none"}, extra)
            self.assertEqual(held(a), [])

    def test_a_sale_the_shop_does_not_hold_prints_nothing(self):
        self.assertEqual(earn.answer(shop(), ctx("NOT-THERE")), {"verdict": "none"})

    def test_a_long_amount_falls_back_to_words_that_fit(self):
        t = shop(card_value=123456789012.5, threshold=10, max_cards_per_sale=3, hold_hours=1)
        sale(t, "S7", grand_total=100)
        a = earn.answer(t, ctx("S7"))
        self.assertEqual(a, {"verdict": "earned", "lines": ["You earned 3 gift cards.", "Usable after 1 hour."]})
        self.assertEqual(held(a), [])


def signed(body: bytes, secret=SECRET, ts=None):
    ts = str(int(ts if ts is not None else time.time()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).digest()).decode()
    return {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}


class OneShopDoor(unittest.TestCase):
    def svc(self, t):
        s = app.Service({"PP_EARN_SECRET": SECRET})
        s.caller = lambda headers: ([SECRET], t)      # the door the settings would open, on the fake shop
        return s

    def test_a_signed_call_is_answered(self):
        t = shop()
        sale(t, "S1", grand_total=1200)
        body = json.dumps({"point": "earn/1", "context": ctx("S1")}).encode()
        code, out = app.handle(self.svc(t), "POST", earn.PATH, signed(body), body)
        self.assertEqual((code, out["verdict"]), (200, "earned"))

    def test_a_bad_or_old_signature_is_refused(self):
        body = json.dumps({"point": "earn/1", "context": ctx("S1")}).encode()
        for h in (signed(body, "wrong"), signed(body, ts=time.time() - 600), {}):
            self.assertEqual(app.handle(self.svc(shop()), "POST", earn.PATH, h, body)[0], 401)

    def test_a_shop_that_does_not_answer_is_no_answer_at_the_till(self):
        class Down:
            def get(self, *a):
                raise app.ShopError(0, "the shop did not answer")
        body = json.dumps({"point": "earn/1", "context": ctx("S1")}).encode()
        self.assertEqual(app.handle(self.svc(Down()), "POST", earn.PATH, signed(body), body)[0], 502)
        self.assertEqual(app.handle(self.svc(Down()), "POST", earn.PATH, signed(b"[1]"), b"[1]")[0], 400)

    def test_not_connected_yet_prints_nothing(self):
        body = json.dumps({"point": "earn/1", "context": ctx("S1")}).encode()
        self.assertEqual(app.handle(self.svc(None), "POST", earn.PATH, signed(body), body), (200, {"verdict": "none"}))

    def test_the_one_shop_settings_open_the_door(self):
        s = app.Service({"PP_EARN_SECRET": SECRET, "PP_BASE": "https://shop.example", "PP_KEY": "k", "PP_SECRET": "s"})
        secrets, door = s.caller({})
        self.assertEqual((secrets, door.base, door.timeout), ([SECRET], "https://shop.example", earn.READ_S))


class ManyShopsDoor(unittest.TestCase):
    def test_each_shop_signs_with_its_own_subscription_secret(self):
        record = {"url": "https://a.example", "secrets": {"ivendnext_gcs:sub:earn": "s-a", "user:x@a": "k:s"}}

        class Store:
            def get(self, site):
                return record if site == "a.example" else None

        s = app.Service({"IVN_LIBRARY_APP": "ivendnext_gcs"}, store=Store())
        secrets, door = s.caller({"X-iVendNext-Site": "a.example"})
        self.assertEqual((secrets, door.base), (["s-a"], "https://a.example"))
        self.assertEqual(s.caller({"X-iVendNext-Site": "b.example"}), ([], None))


class TestCall(ReadingPoint, unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``), with the tests every point that reads the site shares."""
    ROUTES = {earn.PATH: ("earn", SECRET)}
    READS = {earn.PATH: {"PP GCS Settings", "POS Invoice", "Item", "Customer"}}

    def make(self, url):
        svc = app.Service({"PP_EARN_SECRET": SECRET, "PP_BASE": url, "PP_KEY": "k", "PP_SECRET": "s"})
        svc.handle = functools.partial(app.handle, svc)
        return svc


if __name__ == "__main__":
    unittest.main()
