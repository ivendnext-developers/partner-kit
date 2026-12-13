"""S44's answer to the extension point ``earn/1``: the entries a booked sale earns in each running campaign, counted by
``draw.entries_of`` exactly as the *Count entries* press counts them; a walk-in told why not; a sale outside a campaign's
tills or groups says nothing; every answer holds the published contract; the door is signed like a press.

    python3 -m unittest discover -s samples/s44_lucky_draw/tests -p 'test_earn.py'
"""

import base64
import copy
import hashlib
import hmac
import json
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), os.path.join(ROOT, "tools", "contracts")]
import app  # noqa: E402
import check  # noqa: E402
import draw  # noqa: E402
from test_service import GROUPS, campaign, sale  # noqa: E402

SECRET = "s44-earn-secret"


def held(a):
    """The published contract's errors for an answer; [] in an app made from this sample, which carries no contracts/."""
    return check.errors("earn", "answer", a) if check.available() else []


class Door:
    """The shop's record API for one earn call: one sale, the campaigns, the customer group tree."""

    def __init__(self, s, campaigns):
        self.s, self.c, self.reads = s, {c["name"]: c for c in campaigns}, []

    def doc(self, doctype, name, timeout=None):
        self.reads.append(doctype)
        if doctype == "POS Invoice" and name == self.s["name"]:
            return copy.deepcopy(self.s)
        if doctype == draw.CAMPAIGN and name in self.c:
            return copy.deepcopy(self.c[name])
        raise app.TenantError("GET -> HTTP 404", 404)

    def rows(self, doctype, fields, filters, timeout=None):
        self.reads.append(doctype)
        if doctype == draw.CAMPAIGN:
            ok = [c for c in self.c.values() if c["company"] == filters[0][2] and c["from_date"] <= filters[1][2]
                  and c["to_date"] >= filters[2][2]]
            return [{"name": c["name"]} for c in ok]
        if doctype == "Customer Group":
            return copy.deepcopy(GROUPS)
        return []


def svc():
    return app.Service({"PP_COUNT_SECRET": "c", "PP_DRAW_SECRET": "d", "PP_EARN_SECRET": SECRET}, now=0)


def answer(s, campaigns, walk_in=False):
    return svc().earn_read(Door(s, campaigns), {"invoice": s["name"], "walk_in": walk_in}, time.monotonic())


class Answers(unittest.TestCase):
    def test_a_named_customer_earns_what_the_press_will_count(self):
        s, c = sale("S1", "C1", 650, group="Gold"), campaign(currency="AED")
        a = answer(s, [c])
        self.assertEqual(a, {"verdict": "earned", "lines": ["3 entries in Summer draw 2026."]})
        self.assertEqual(held(a), [])
        self.assertEqual(draw.entries_of([s], [], set(), draw.rules_of(c), None)[0][2], 3)   # the press's own count

    def test_one_entry_says_entry_and_a_long_title_still_fits(self):
        a = answer(sale("S2", "C1", 200), [campaign(title="The Great Festive Season Mega Draw for Members 2026")])
        self.assertEqual(a, {"verdict": "earned", "lines": ["1 draw entry."]})
        self.assertEqual(held(a), [])

    def test_below_one_entry_says_how_much_more(self):
        a = answer(sale("S3", "C1", 150), [campaign(currency="AED")])
        self.assertEqual(a, {"verdict": "none", "lines": ["Spend AED 50.00 more for an entry."]})
        self.assertEqual(held(a), [])

    def test_a_three_digit_currency_is_never_told_too_little(self):
        s = svc()
        door = Door(sale("S3b", "C1", 198.755), [campaign(currency="KWD")])
        a = s.earn_read(door, {"invoice": "S3b", "currency_exponent": 3}, time.monotonic())
        self.assertEqual(a["lines"], ["Spend KWD 1.245 more for an entry."])

    def test_a_walk_in_is_told_why_not_only_while_a_campaign_runs(self):
        for s, w in ((sale("S4", "WALK-IN", 1000), True), (sale("S5", None, 1000), False)):
            a = answer(s, [campaign()], walk_in=w)
            self.assertEqual(a, {"verdict": "none", "lines": [draw.EARN_WALK_IN]})
            self.assertEqual(held(a), [])
        self.assertEqual(answer(sale("S6", "WALK-IN", 1000), [], walk_in=True), {"verdict": "none"})
        # a walk-in at a till no running campaign takes hears nothing about a draw it is not in
        self.assertEqual(answer(sale("S6b", "WALK-IN", 1000, till="POS-Z"), [campaign(tills=[{"pos_profile": "POS-A"}])],
                                walk_in=True), {"verdict": "none"})

    def test_a_title_with_markup_marks_is_written_without_them(self):
        a = answer(sale("S6c", "C1", 400), [campaign(title="Win <3> prizes")])
        self.assertEqual(a["lines"], ["2 entries in Win 3 prizes."])

    def test_a_sale_outside_the_campaigns_tills_groups_or_days_says_nothing(self):
        cases = [(sale("S7", "C1", 900, till="POS-Z"), campaign(tills=[{"pos_profile": "POS-A"}])),
                 (sale("S8", "C1", 900, group="Commercial"), campaign(customer_groups=[{"customer_group": "Members"}])),
                 (sale("S9", "C1", 900, day="2026-11-05"), campaign())]
        for s, c in cases:
            self.assertEqual(answer(s, [c]), {"verdict": "none"})

    def test_a_group_below_a_chosen_one_earns(self):
        a = answer(sale("S10", "C1", 400, group="Gold"), [campaign(customer_groups=[{"customer_group": "Members"}])])
        self.assertEqual(a["lines"], ["2 entries in Summer draw 2026."])

    def test_a_sale_that_is_not_a_till_invoice_says_nothing(self):
        s = svc()
        self.assertEqual(s.earn_read(Door(sale("S14", "C1", 900), [campaign()]), {"invoice": "SINV-1"}, time.monotonic()),
                         {"verdict": "none"})

    def test_a_drawn_campaign_is_not_running(self):
        self.assertEqual(answer(sale("S11", "C1", 900), [campaign(status="Drawn")]), {"verdict": "none"})

    def test_one_line_a_campaign_at_most_three(self):
        cs = [campaign(name=f"D{i}", title=f"Draw {i}") for i in range(5)]
        a = answer(sale("S12", "C1", 400), cs)
        self.assertEqual(a["lines"], ["2 entries in Draw 0.", "2 entries in Draw 1.", "2 entries in Draw 2."])
        self.assertEqual(held(a), [])

    def test_a_slow_shop_stops_reading_past_the_budget(self):
        s = svc()
        s.clock = iter([0, 0, 10, 10, 10]).__next__          # the second read finds the budget spent
        with self.assertRaises(app.TenantError):
            s.earn_read(Door(sale("S13", "C1", 900), [campaign()]), {"invoice": "S13"}, 0)


def signed(body: bytes, secret=SECRET, ts=None):
    ts = str(int(ts if ts is not None else time.time()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).digest()).decode()
    return {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}


class TheDoor(unittest.TestCase):
    def test_a_shop_that_does_not_answer_is_no_answer_at_the_till(self):
        class Down(Door):
            def doc(self, *a, **k):
                raise app.TenantError("GET POS Invoice -> URLError")
        s = app.Service({"PP_COUNT_SECRET": "c", "PP_DRAW_SECRET": "d", "PP_EARN_SECRET": SECRET}, tenant=Down({}, []))
        self.assertEqual(s.handle("POST", app.EARN_PATH, signed(self.body()), self.body())[0], 502)
        self.assertEqual(s.handle("POST", app.EARN_PATH, signed(b"not json"), b"not json")[0], 400)

    def body(self):
        return json.dumps({"point": "earn/1", "context": {"invoice": "S1", "walk_in": False}}).encode()

    def test_a_signed_call_is_answered(self):
        s = app.Service({"PP_COUNT_SECRET": "c", "PP_DRAW_SECRET": "d", "PP_EARN_SECRET": SECRET},
                        tenant=Door(sale("S1", "C1", 650), [campaign()]))
        self.assertEqual(s.handle("POST", app.EARN_PATH, signed(self.body()), self.body()),
                         (200, {"verdict": "earned", "lines": ["3 entries in Summer draw 2026."]}))

    def test_a_bad_signature_or_no_earn_secret_is_refused(self):
        s = app.Service({"PP_COUNT_SECRET": "c", "PP_DRAW_SECRET": "d", "PP_EARN_SECRET": SECRET}, tenant=Door({}, []))
        self.assertEqual(s.handle("POST", app.EARN_PATH, signed(self.body(), "wrong"), self.body())[0], 401)
        bare = app.Service({"PP_COUNT_SECRET": "c", "PP_DRAW_SECRET": "d"}, tenant=Door({}, []))
        self.assertEqual(bare.handle("POST", app.EARN_PATH, signed(self.body()), self.body())[0], 401)

    def test_a_test_call_reads_nothing_and_not_connected_prints_nothing(self):
        s = app.Service({"PP_COUNT_SECRET": "c", "PP_DRAW_SECRET": "d", "PP_EARN_SECRET": SECRET}, tenant=None)
        h = dict(signed(b"{}"), **{"X-iVendNext-Test": "1"})
        self.assertEqual(s.handle("POST", app.EARN_PATH, h, b"{}"), (200, {"test": "ok", "point": "earn"}))
        self.assertEqual(s.handle("POST", app.EARN_PATH, signed(self.body()), self.body()), (200, {"verdict": "none"}))

    def test_many_shops_sign_with_their_own_earn_secret(self):
        record = {"url": "https://a.example", "secrets": {"ivendnext_ldw:sub:earn": "e-a", "user:x@a": "k:s"}}

        class Store:
            def get(self, site):
                return record if site == "a.example" else None

        s = app.Service({"IVN_LIBRARY_APP": "ivendnext_ldw", "LDW_PREFIX": "IVENDNEXT LDW"}, store=Store())
        site, secrets, door = s.caller({"X-iVendNext-Site": "a.example"}, "earn")
        self.assertEqual((site, secrets, door.base), ("a.example", ["e-a"], "https://a.example"))
        draw.use_prefix("PP LDW")


if __name__ == "__main__":
    unittest.main()
