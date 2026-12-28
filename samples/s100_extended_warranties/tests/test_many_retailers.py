"""One service, many retailers (the app template's handshake): each with its own key and its own place, side by side, and one whose site is down holds up no other."""

import datetime
import json
import os
import tempfile
import threading
import time
import unittest

import standin  # noqa: F401, I001
from standin import LAPTOP, PLAN, Standin
import app
import exw
import shops

APP, A, B, C = "ivendnext_exw", "a.example.com", "b.example.com", "c.example.com"
AT = datetime.datetime(2027, 2, 10, 17, 0, tzinfo=datetime.timezone.utc).timestamp()


class ManyRetailersTest(unittest.TestCase):
    def setUp(self):
        self.store = shops.FileStore(os.path.join(tempfile.mkdtemp(), "shops.json"))
        for site in (A, B, C):
            self.store.put(site, {"site": site, "url": f"https://{site}", "secrets": {"user:x": f"k:{site}"} if site != C else {}})
        self.worlds, self.keys = {A: Standin(), B: Standin()}, []
        self.svc = app.Service({"IVN_LIBRARY_APP": APP, "EXW_PREFIX": "PP EXW"}, store=self.store, sites=self.door, now=lambda: AT)
        self.svc.run()
        for w in self.worlds.values():
            w.now += datetime.timedelta(minutes=5)

    def door(self, url, key):
        self.keys.append((url, key))
        return self.worlds[url[8:]]

    def test_each_site_with_its_own_key_and_place(self):
        self.worlds[A].sale((LAPTOP, 1, ["A1"]), (PLAN, 1, None, 0))
        out = self.svc.run()
        self.assertEqual((out[A]["kept"], out[B]["kept"], out[C]), (1, 0, {"state": "not_set_up"}))
        self.assertEqual(set(self.keys), {(f"https://{A}", f"k:{A}"), (f"https://{B}", f"k:{B}")})
        self.assertNotEqual(app.Marks(self.store, A).get(), app.Marks(self.store, B).get())
        self.assertEqual(self.store.sites(), [A, B, C])                                           # a place is never taken for a retailer

    def test_a_site_that_is_down_holds_up_no_other(self):
        gone, real = threading.Event(), self.worlds[A].rows

        def down(*a, **k):
            gone.wait(5)
            raise app.SiteError("GET Item -> TimeoutError")
        self.worlds[A].rows = down
        self.worlds[B].sale((LAPTOP, 1, ["B1"]), (PLAN, 1, None, 0))
        t = threading.Thread(target=self.svc.run)
        t.start()
        for _ in range(100):
            if self.worlds[B].recs():
                break
            time.sleep(0.02)
        self.assertEqual(self.worlds[B].said(), [("Covered", "B1")])                              # while the other still waits
        gone.set()
        t.join()
        self.worlds[A].rows = real

    def test_two_copies_never_work_one_site_at_once(self):
        other, real = [], self.worlds[A].rows

        def rows(*a, **k):
            self.worlds[A].rows = real
            other.append(self.svc.run())
            return real(*a, **k)
        self.worlds[A].rows = rows
        self.svc.run()
        self.assertNotIn(A, other[0])
        self.assertIn(A, self.svc.run())                                                          # and it is freed after

    def test_a_plan_is_covered_on_its_last_day_everywhere(self):
        self.assertEqual(self.svc.today(), datetime.date(2027, 2, 10))
        self.svc.now = lambda: AT - 6 * 3600                                                      # 11:00 UTC: still the 9th in Hawaii
        self.assertEqual(self.svc.today(), datetime.date(2027, 2, 9))

    def test_the_time_since_it_connected(self):
        at = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertAlmostEqual(app.since_connected({"connected": at}), 180, delta=3)
        self.assertEqual((app.since_connected({}), app.since_connected(None)), (0, 0))

    def test_the_first_pass_goes_back_to_the_connect(self):
        at = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        w = self.worlds[A] = Standin()
        for n, m in (("OLD", 0), ("NEW", 20), ("NEWER", 5)):
            w.now += datetime.timedelta(minutes=m)
            w.sale((LAPTOP, 1, [n]), (PLAN, 1, None, 0))
        self.store.delete(app.Marks(self.store, A).name)
        self.store.put(A, {**self.store.get(A), "connected": at})
        self.svc.run()
        self.assertEqual(w.said(), [("Covered", "NEW"), ("Covered", "NEWER")])

    def test_the_library_app_needs_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": APP}, store=self.store)

    def test_the_prefix_names_the_record_and_the_fields(self):
        exw.use_prefix("IVENDNEXT EXW")
        self.assertEqual((exw.RECORD, exw.MONTHS, exw.FROM), ("IVENDNEXT EXW Extended Warranty", "ivendnext_exw_months", "ivendnext_exw_from"))
        exw.use_prefix("PP EXW")

    def test_as_a_function(self):
        self.assertEqual(self.svc.handle("GET", "/health", {}, b""), (200, {"ok": 1}))
        self.assertEqual(self.svc.handle("GET", "/", {}, b"")[0], 404)
        self.assertEqual(self.svc.handle("POST", shops.CONNECT, {}, b"{}")[0] >= 400, True)       # no key, no connection
        real, app.Service = app.Service, lambda conf: self.svc
        try:
            handler = app.function.entry(lambda: app.Service({}), lambda svc, *call: svc.handle(*call), lambda svc, name, seconds: svc.run(seconds))
            self.assertEqual(handler({"ivn_schedule": "pass"})["shops"], 3)
            self.assertEqual(json.loads(handler({"httpMethod": "GET", "path": "/health", "headers": {}, "body": ""})["body"]), {"ok": 1})
        finally:
            app.Service = real


if __name__ == "__main__":
    unittest.main()
