"""S26's hosted form, with no network: the settings it refuses, its two routes, and a pass that names each retailer's
state and frees every claim it took.

    python3 -m unittest discover -s samples/s26_derived_prices/tests -p 'test_*.py'
"""

import functools
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "service"))
import app as A  # noqa: E402
import prices as P  # noqa: E402
import shops  # noqa: E402
import sync as S  # noqa: E402
sys.path.insert(0, HERE)
from test_s26 import FakeShop, NoEvents, rule  # noqa: E402


class Hosted(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = shops.FileStore(os.path.join(self.tmp, "shops.json"))
        self.conf = {"IVN_LIBRARY_APP": "pp_dpl", "DPL_PREFIX": "PP DPL", "PP_STATE": os.path.join(self.tmp, "state")}

    def tearDown(self):
        S.use_prefix("PP DPL")

    def patch(self, *what):
        p = mock.patch.object(*what)
        p.start()
        self.addCleanup(p.stop)

    def test_it_refuses_to_start_without_its_prefix_or_its_app(self):
        with self.assertRaises(SystemExit):
            A.Service({"IVN_LIBRARY_APP": "pp_dpl"}, store=self.store)
        with self.assertRaises(SystemExit):
            A.Service({"DPL_PREFIX": "PP DPL"}, store=self.store)

    def test_the_prefix_names_the_rule_list_and_the_stamp(self):
        A.Service(dict(self.conf, DPL_PREFIX="IVENDNEXT DPL"), store=self.store)
        self.assertEqual((S.RULE, P.STAMP, P.stamp("r", "x")), ("IVENDNEXT DPL Rule", "IVENDNEXT-DPL", "IVENDNEXT-DPL r x"))

    def test_health_answers_and_nothing_else_does(self):
        svc = A.Service(self.conf, store=self.store)
        self.assertEqual(A.handle(svc, "GET", "/health", {}, b""), (200, {"ok": 1}))
        self.assertEqual(A.handle(svc, "GET", "/", {}, b"")[0], 404)
        self.assertEqual(A.handle(svc, "POST", "/dpl", {}, b"")[0], 404)

    def test_a_pass_names_a_retailer_with_no_key_and_frees_its_claims(self):
        self.store.put("a.example", {"url": "https://a.example", "secrets": {}})
        seen = []
        svc = A.Service(self.conf, store=self.store)
        out = svc.pass_all(60)
        self.assertEqual(out, {"a.example": {"state": "no_user"}})
        self.store.put("b.example", {"url": "https://b.example", "secrets": {"user:x": "k:s"}})
        svc.one = lambda site, record: (A.api_of(record), seen.append(site)) and {"refused": 0, "backfill": S.report(), "feed": {}}
        out = svc.pass_all(60)
        self.assertEqual(sorted(out), ["a.example", "b.example"])
        self.assertEqual(seen, ["b.example"])
        self.assertFalse([k for k in json.load(open(os.path.join(self.tmp, "shops.json"))) if "|" in k])   # every claim freed

    def test_two_copies_read_the_same_marks_and_a_disconnect_forgets_them(self):
        """Each copy of the function has a folder of its own; the rules' marks are in the table both read."""
        shop = FakeShop([rule()])
        shop.put("BUY", "A", 10.0, name="b1")
        self.store.put("a.example", {"url": "https://a.example", "secrets": {"user:x": "k:s"}})
        copies = [A.Service(dict(self.conf, PP_STATE=os.path.join(self.tmp, c)), store=self.store) for c in "AB"]
        with mock.patch.object(S, "Shop", lambda api: shop), mock.patch.object(A.F, "DoorFeed", lambda api: NoEvents()):
            for factor, copy in (("1.5", 0), ("1.5", 1), ("15", 0), ("1.5", 1)):
                shop._rules[0]["factor"] = factor
                self.assertNotIn("error", copies[copy].pass_all(60)["a.example"])
        self.assertEqual(shop.sells("A"), "15.00")
        self.assertEqual((self.store.sites(), sorted(self.store.get("rules|a.example"))), (["a.example"], ["", "R"]))
        with mock.patch.object(shops, "handle", lambda *a: (200, {"disconnected": "a.example"})):
            A.handle(copies[0], "POST", shops.DISCONNECT, {}, b"{}")
        self.assertIsNone(self.store.get("rules|a.example"))

    def test_the_table_not_answering_stops_one_retailers_pass_and_no_others(self):
        for s in "ab":
            self.store.put(f"{s}.example", {"url": f"https://{s}.example", "secrets": {"user:x": "k:s"}})
        svc = A.Service(self.conf, store=self.store)

        class StoreError(Exception):
            pass

        def one(site, record):
            if site == "a.example":
                raise StoreError("GetItem unreachable")
            return {"refused": 0, "backfill": S.report(), "feed": {}}
        svc.one = one
        out = svc.pass_all(60)
        self.assertEqual((out["a.example"], "backfill" in out["b.example"]), ({"error": "StoreError"}, True))

    def test_no_retailer_is_begun_with_too_little_time_left_and_its_claim_is_freed(self):
        for s in "abcd":
            self.store.put(f"{s}.example", {"url": f"https://{s}.example", "secrets": {"user:x": "k:s"}})
        svc, clock = A.Service(self.conf, store=self.store), [0.0]
        self.patch(A, "AT_ONCE", 1)                          # more retailers than one pass serves side by side

        def one(site, record):
            clock[0] += A.SHARE                              # each has a share's worth of work
            return {"refused": 0, "backfill": S.report(), "feed": {}}
        svc.one = one
        with mock.patch.object(A.time, "monotonic", lambda: clock[0]):
            first = svc.pass_all(900)
        self.assertEqual(len(first), 3)                      # 720 of 900 seconds: the fourth waits for the next call
        self.assertFalse([k for k in json.load(open(os.path.join(self.tmp, "shops.json"))) if "|" in k])

    def many(self, shops_: dict):
        """The hosted service over ``{site: its shop}``."""
        for n in shops_:
            self.store.put(n, {"url": n, "secrets": {"user:x": "k:s"}})
        for at, name, new in ((S, "Shop", lambda api: shops_[api.base]), (A.F, "DoorFeed", lambda api: NoEvents())):
            self.patch(at, name, new)
        return A.Service(self.conf, store=self.store)

    def test_sites_that_do_not_answer_hold_up_no_other(self):
        """Two sites take their first call and say nothing until the third retailer's pass is over. A pass that starts meanwhile
        serves the third again and leaves those two alone."""
        over, gone, waited, good = threading.Event(), threading.Event(), [], FakeShop([rule()])
        good.put("BUY", "A", 10.0)

        class Silent:
            def rules(self):
                waited.append(over.wait(10))
                raise A.F.FeedError("unreachable: timed out")
        svc, out, delete = self.many({"a.example": Silent(), "b.example": Silent(), "c.example": good}), {}, self.store.delete

        def released(name):
            delete(name)
            if name == "pass|c.example":
                gone.set()
        self.store.delete = released
        self.patch(A.random, "shuffle", lambda sites: None)      # the two silent ones come first
        first = threading.Thread(target=lambda: out.update(svc.pass_all(60)))
        first.start()
        self.assertTrue(gone.wait(5), "the third retailer waited for the two that do not answer")
        self.assertEqual(good.sells("A"), "15.00")
        self.assertEqual(sorted(svc.pass_all(60)), ["c.example"])
        over.set()
        first.join()
        self.assertEqual((waited, sorted(out), out["a.example"]), ([True, True], ["a.example", "b.example", "c.example"], {"error": "unreachable: timed out"}))
        self.assertFalse([k for k in json.load(open(self.store.path)) if k.startswith("pass|")])

    def test_a_site_that_answers_too_late_gets_its_price_once(self):
        """The site takes too long over the new price, and then says nothing more: whether that save landed or not, the next pass leaves one."""
        sites = {n: FakeShop([rule()]) for n in ("landed.example", "lost.example")}
        svc, inserts = self.many(sites), {n: shop.insert for n, shop in sites.items()}

        def slow(name, doc):
            if name == "landed.example":
                inserts[name](doc)
            raise A.F.FeedError("unreachable: timed out")
        for name, shop in sites.items():
            shop.put("BUY", "A", 10.0)
            shop.insert = functools.partial(slow, name)
        self.assertEqual(svc.pass_all(60), dict.fromkeys(sites, {"error": "unreachable: timed out"}))
        for name, shop in sites.items():
            shop.insert = inserts[name]
        svc.pass_all(60)
        for name, shop in sites.items():
            self.assertEqual([str(r["price_list_rate"]) for r in shop.data.values() if r["price_list"] == "SELL"], ["15.00"], name)


if __name__ == "__main__":
    unittest.main()
