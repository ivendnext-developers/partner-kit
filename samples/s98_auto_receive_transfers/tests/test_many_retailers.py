"""One service, many retailers (the app template's handshake): each is worked with its own key and on its own clock, side by side, and one whose site is down holds
up no other."""

import datetime
import json
import os
import tempfile
import threading
import time
import unittest

import standin  # noqa: I001
from standin import KEENE, Standin
import app
import atr
import shops

APP, A, B, C = "ivendnext_atr", "a.example.com", "b.example.com", "c.example.com"
AT = datetime.datetime(2027, 2, 10, 17, 0, tzinfo=datetime.timezone.utc).timestamp()        # noon in New York


class ManyRetailersTest(unittest.TestCase):
    def setUp(self):
        atr.use_prefix("IVENDNEXT ATR")
        self.store = shops.FileStore(os.path.join(tempfile.mkdtemp(), "shops.json"))
        for site in (A, B, C):
            self.store.put(site, {"site": site, "url": f"https://{site}", "secrets": {"user:x": f"k:{site}"} if site != C else {}})
        self.worlds, self.keys = {A: Standin(), B: Standin()}, []
        for w in self.worlds.values():
            w.on(KEENE)
            w.rules = [tuple(x.replace("PP ATR", "IVENDNEXT ATR") for x in r) for r in w.rules]
        self.svc = app.Service({"IVN_LIBRARY_APP": APP, "ATR_PREFIX": "IVENDNEXT ATR"}, store=self.store, sites=self.door, now=lambda: AT)

    def tearDown(self):
        atr.use_prefix("PP ATR")

    def door(self, url, key):
        self.keys.append((url, key))
        return self.worlds[url[8:]]

    def test_each_site_with_its_own_key_and_its_own_shipments(self):
        a, b = self.worlds[A].ship([{"item": "rake", "qty": 5}]), self.worlds[B].ship([{"item": "bulb", "qty": 1}], hours=10)
        out = self.svc.run()
        self.assertEqual((out[A]["received"], out[B]["received"], out[C]), (1, 0, {"state": "not_set_up"}))
        self.assertEqual((self.worlds[A].at(a)[2], self.worlds[B].record(b)), (1, None))
        self.assertEqual(sorted(self.keys), [(f"https://{A}", f"k:{A}"), (f"https://{B}", f"k:{B}")])
        self.assertEqual(self.worlds[A].until < time.monotonic() + 900 - app.STOP_S + 1, True)

    def test_each_on_its_own_clock(self):
        self.assertEqual(self.svc.local(self.worlds[A]), standin.NOW)
        self.worlds[A].time_zone = lambda: "Pacific/Auckland"
        self.assertEqual(self.svc.local(self.worlds[A]), datetime.datetime(2027, 2, 11, 6, 0))
        self.worlds[A].time_zone = lambda: "Nowhere/None"
        self.assertEqual(self.svc.local(self.worlds[A]), datetime.datetime(2027, 2, 10, 22, 30))

    def test_a_site_that_is_down_holds_up_no_other(self):
        gone = threading.Event()

        def down():
            gone.wait(5)
            raise app.SiteError("GET System Settings -> TimeoutError")
        self.worlds[A].time_zone = down
        n = self.worlds[B].ship([{"item": "rake", "qty": 5}])
        t = threading.Thread(target=self.svc.run)
        t.start()
        for _ in range(100):
            if self.worlds[B].at(n):
                break
            time.sleep(0.02)
        self.assertEqual(self.worlds[B].at(n), ("To check", "", 1))                               # while the other still waits
        gone.set()
        t.join()

    def test_two_copies_never_work_one_site_at_once(self):
        self.worlds[A].ship([{"item": "rake", "qty": 5}])
        other = []
        self.worlds[A].before[("GET", "Warehouse")] = lambda: other.append(self.svc.run())
        self.svc.run()
        self.assertNotIn(A, other[0])
        self.assertIn(A, self.svc.run())                                                          # and it is freed after

    def test_the_library_app_needs_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": APP}, store=self.store)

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
