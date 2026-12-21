"""S64 for many retailers (the app template's handshake, ``tools/app_template/service/shops.py``) and its door
(``app.Tenant``): each retailer's presses and links are checked with its own secrets and read with its own key under the
library's prefix; a record name is one path segment, a redirect is never followed, a report is a form post and the
engine's label calls name their arguments.

    python3 -m unittest discover -s samples/s64_production_station/tests -p 'test_*.py'
"""

import base64
import datetime
import hashlib
import hmac
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(SAMPLE, "service"), SAMPLE,
                os.path.join(SAMPLE, "..", "..", "tools", "app_template", "service")]
import app  # noqa: E402
import fakeshop as F  # noqa: E402
import pst  # noqa: E402
import shops  # noqa: E402

APP = "ivendnext_pst"


class Clock:
    t = datetime.datetime(2026, 11, 4, 14, 30, tzinfo=datetime.timezone.utc).timestamp()

    def __call__(self):
        return self.t


class ManyRetailers(unittest.TestCase):
    def setUp(self):
        self.store = shops.FileStore(os.path.join(tempfile.mkdtemp(), "shops.json"))
        for site, n in (("shop-a.ivendnext.com", "a"), ("shop-b.ivendnext.com", "b")):
            self.store.put(site, {"site": site, "url": f"https://{site}", "secrets": {
                f"{APP}:sub:link": f"link-{n}", f"{APP}:sub:work": f"work-{n}", "user:pst@x": f"key-{n}:sec-{n}"}})
        self.store.put("shop-c.ivendnext.com", {"site": "shop-c.ivendnext.com", "url": "https://shop-c.ivendnext.com",
                                                "secrets": {f"{APP}:sub:link": "link-c"}})     # no user key yet
        self.doors, self.clock = {}, Clock()
        self.svc = app.Service({"IVN_LIBRARY_APP": APP, "PST_PREFIX": "IVENDNEXT PST", "PST_PAGE_URL": F.PAGE},
                               store=self.store, tenants=self.door, now=self.clock, clock=self.clock)

    def tearDown(self):
        pst.use_prefix("PP PST")

    def door(self, url, key):
        if url not in self.doors:
            bars = ("81102", "81103", "81302", "81303") if "shop-b" in url else ("70102", "70103", "70302", "70303")
            shop = F.Shop(self.clock, bars=bars)
            st = shop.db.pop("PP PST Station")["PST-S-00001"]
            shop.db["IVENDNEXT PST Station"] = {"PST-S-00001": st}
            shop.key = key
            self.doors[url] = shop
        return self.doors[url]

    def press(self, route, doctype, secret, site):
        raw = json.dumps({"point": "desk_action/1", "context": {"v": 1, "records": [{"doctype": doctype,
                                                                                    "name": "PST-S-00001"}]}}).encode()
        ts = str(int(self.clock()))
        sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        code, out, _ = self.svc.handle("POST", route, {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig,
                                                       shops.SITE_HEADER: site}, raw)
        return code, json.loads(out)

    def test_each_retailer_with_its_own_secrets_and_key_under_the_librarys_prefix(self):
        self.assertEqual(self.press("/pst/link", "IVENDNEXT PST Station", "link-b", "shop-a.ivendnext.com")[0], 401)
        self.assertEqual(self.press("/pst/link", "IVENDNEXT PST Station", "work-a", "shop-a.ivendnext.com")[0], 401)
        code, out = self.press("/pst/link", "IVENDNEXT PST Station", "link-a", "shop-a.ivendnext.com")
        self.assertEqual(code, 200, out)
        door = self.doors["https://shop-a.ivendnext.com"]
        self.assertEqual(door.key, "key-a:sec-a")
        link = door.db["IVENDNEXT PST Station"]["PST-S-00001"]["link"]
        self.assertIn("#s=shop-a.ivendnext.com&t=PST-S-00001.1.", link)
        self.assertNotIn("https://shop-b.ivendnext.com", self.doors)
        token = link.split("&t=")[1]
        _, body, _ = self.svc.handle("POST", "/pst/board", {}, json.dumps({"s": "shop-b.ivendnext.com", "t": token}).encode())
        self.assertEqual(json.loads(body), {"state": "unknown"})       # another retailer's link reads nothing

    def test_two_retailers_with_the_same_item_and_price_each_get_their_own_engines_barcode(self):
        got = {}
        for site, n in (("shop-a.ivendnext.com", "a"), ("shop-b.ivendnext.com", "b")):
            self.press("/pst/link", "IVENDNEXT PST Station", f"link-{n}", site)
            door = self.doors[f"https://{site}"]
            door.db["IVENDNEXT PST Settings"] = door.db.pop("PP PST Settings")
            door.db["IVENDNEXT PST Tag"] = {}
            for it in door.db["Item"].values():
                it["ivendnext_pst_tag_colour"] = it.pop("pp_pst_tag_colour")
            token = door.db["IVENDNEXT PST Station"]["PST-S-00001"]["link"].split("&t=")[1]
            _, body, _ = self.svc.handle("POST", "/pst/tag", {}, json.dumps({"s": site, "t": token, "worker": "Ana",
                                         "category": "Women's tops", "price": 19.99}).encode())
            got[n] = json.loads(body)["tag"]["barcode"]
        self.assertEqual(got, {"a": "2970102019990", "b": "2981102019990"})

    def test_a_press_before_the_key_arrives_is_answered_in_words_and_reads_nothing(self):
        code, out = self.press("/pst/link", "IVENDNEXT PST Station", "link-c", "shop-c.ivendnext.com")
        self.assertEqual(code, 200)
        self.assertIn("not set up yet", out["message"]["body"])
        self.assertEqual(self.doors, {})

    def test_the_library_prefix_is_required(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": APP, "PST_PAGE_URL": F.PAGE}, store=self.store)


class ShopApi(unittest.TestCase):
    def test_a_site_gets_at_most_eight_list_reads_at_once(self):
        most, now, lock = [0], [0], threading.Lock()

        class Door(app.Tenant):
            def _data(self, *a, **k):
                with lock:
                    now[0] += 1
                    most[0] = max(most[0], now[0])
                time.sleep(0.02)
                with lock:
                    now[0] -= 1
                return []
        t = Door("https://a.example", "k", "s")
        jobs = [threading.Thread(target=t.rows, args=("Item", ["name"], [])) for _ in range(40)]
        [j.start() for j in jobs]
        [j.join() for j in jobs]
        self.assertEqual(most[0], 8)

    def test_one_path_segment_no_redirect_and_the_engines_calls(self):
        seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def _r(self):
                n = int(self.headers.get("Content-Length") or 0)
                seen.append((self.command, self.path, self.headers.get("Content-Type"), self.rfile.read(n).decode()))
                self.send_response(302)
                self.send_header("Location", "https://elsewhere.example/")
                self.end_headers()
            do_GET = do_POST = do_PUT = _r

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            t = app.Tenant(f"http://127.0.0.1:{srv.server_port}", "k", "s")
            for go in (lambda: t.doc("PP PST Station", "A/B"),
                       lambda: t.engine(app.LABEL, {"item_code": "TOPS BLU", "price": "19.99"}),
                       lambda: t.rows("PP PST Tag", ["worker", "sum(quantity) as pieces"], [], group_by="worker")):
                with self.assertRaises(app.TenantError) as e:
                    go()
                self.assertEqual(e.exception.code, 302)
            self.assertEqual(seen[0][:2], ("GET", "/api/resource/PP%20PST%20Station/A%2FB"))
            self.assertEqual(seen[1][:2], ("GET", "/api/method/ivendnext_pos.api.label_printing.get_item_barcode_for_label"
                                                  "?item_code=TOPS+BLU&price=19.99"))
            self.assertIn("group_by=worker", seen[2][1])
        finally:
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()
