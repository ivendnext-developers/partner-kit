"""The button's door, one service for many retailers, and the calls the service makes of a real server."""

import base64
import datetime
import hashlib
import hmac
import http.server
import json
import os
import tempfile
import threading
import time
import unittest

import standin  # noqa: I001
from standin import BUYER, Standin
import app
import shops
import slt

APP, A, B, C = "ivendnext_slt", "a.example.com", "b.example.com", "c.example.com"
AT = datetime.datetime(2027, 2, 10, 3, 0, tzinfo=datetime.timezone.utc).timestamp()


def fill(s: Standin) -> Standin:
    s.item("milk", 7)
    s.bought("Brindle", [14, 16, 18], ["milk"])
    return s


class ManyTest(unittest.TestCase):
    def setUp(self):
        self.store = shops.FileStore(os.path.join(tempfile.mkdtemp(), "shops.json"))
        for site in (A, B, C):
            self.store.put(site, {"site": site, "url": f"https://{site}", "secrets": {f"{APP}:sub:use": f"secret {site}", **({"user:x": f"k:{site}"} if site != C else {})}})
        self.worlds = {A: fill(Standin()), B: Standin()}
        self.keys: list = []
        self.svc = app.Service({"IVN_LIBRARY_APP": APP, "SLT_PREFIX": "PP SLT"}, store=self.store, sites=self.door, now=lambda: AT)

    def door(self, url, key):
        self.keys.append((url, key))
        return standin.door(self.worlds[url[8:]])(url, key)

    def press(self, names=("Brindle",), doctype=None, site=A, secret=None, at=AT, test=False, body=None):
        raw = json.dumps(body or {"point": "desk_action/1", "context": {"v": 1, "user": BUYER, "records": [{"doctype": doctype or slt.SUPPLIER, "name": n, "fields": {}} for n in names]}}).encode()
        sig = base64.b64encode(hmac.new((secret or f"secret {site}").encode(), str(int(at)).encode() + b"." + raw, hashlib.sha256).digest()).decode()
        h = app.function.Headers({shops.SITE_HEADER: site, "X-iVendNext-Timestamp": str(int(at)), "X-iVendNext-Signature": sig, **({"X-iVendNext-Test": "1"} if test else {})})
        return self.svc.handle("POST", "/slt/use", h, raw)

    def test_a_pass_works_each_site_with_its_own_key(self):
        out = self.svc.run()
        self.assertEqual((out[A]["to_correct"], out[B]["to_correct"], out[C]), (1, 0, {"state": "not_set_up"}))
        self.assertEqual(sorted(self.keys), [(f"https://{A}", f"k:{A}"), (f"https://{B}", f"k:{B}")])

    def test_the_press_of_a_supplier_and_of_ticked_items(self):
        self.svc.run()
        code, out = self.press()
        self.assertEqual((code, out), (200, {"message": {"title": "Lead times saved", "body": "Saved on 1 item.", "level": "success"}, "refresh": True}))
        self.assertEqual((self.worlds[A].lead("milk"), self.worlds[A].change("milk")["saved_by"]), (16, BUYER))
        self.assertEqual(self.press(["milk"], slt.CHANGE)[1]["message"]["body"], "1 stood there already.")

    def test_only_the_retailers_own_press_is_taken(self):
        self.svc.run()
        for bad in ({"secret": "another"}, {"at": AT - 600}, {"site": "nobody.example.com"}, {"secret": f"secret {B}"}):
            self.assertEqual(self.press(**bad), (401, {"error": "the signature does not match"}))
        self.assertEqual(self.worlds[A].lead("milk"), 7)
        for body in ({"point": "desk_action/1"}, {"point": "desk_action/1", "context": {"v": 1, "records": []}}, {"point": "desk_action/1", "context": {"v": 1, "records": [{"doctype": "Item", "name": "milk"}]}}):
            self.assertEqual(self.press(body=body)[0], 400)
        self.assertEqual(self.press(["Brindle", "Corran"])[0], 400)

    def test_the_test_call_reads_what_a_press_reads(self):
        self.assertEqual(self.press(test=True), (200, {"test": "ok", "point": "use"}))
        self.assertEqual((self.press(test=True, site=C)[0], self.press(test=True, secret="another")[0]), (403, 401))
        w = self.worlds[A]
        for code, answer in ((403, 403), (None, 503)):
            def refuse(c=code):
                raise app.SiteError("GET Item", c)
            w.before[("GET", "Item")] = refuse
            self.assertEqual(self.press(test=True)[0], answer)
        self.assertEqual(w.t[slt.SUPPLIER], {})

    def test_what_a_person_reads_when_the_site_does_not_answer(self):
        self.assertEqual(self.press(site=C)[1]["message"]["body"], app.NOT_SET_UP)
        self.svc.run()
        for code, words, title in ((403, app.REFUSED, "No lead time saved"), (None, app.SLOW, "Not finished")):
            def refuse(c=code):
                raise app.SiteError("GET", c)
            self.worlds[A].before[("GET", slt.CHANGE)] = refuse
            m = self.press()[1]
            self.assertEqual((m["message"]["body"], m["message"]["title"], "refresh" in m), (words, title, code is None))
        self.svc.run()
        self.assertEqual(self.worlds[A].lead("milk"), 16)          # it was asked for: the next pass saves it

    def test_a_site_that_is_down_holds_up_no_other(self):
        gone = threading.Event()

        def down():
            gone.wait(5)
            raise app.SiteError("GET System Settings -> TimeoutError")
        self.worlds[A].before[("GET", "System Settings")] = down
        done = threading.Thread(target=self.svc.run)
        done.start()
        t0 = time.monotonic()
        while not self.worlds[B].calls and time.monotonic() - t0 < 3:
            time.sleep(0.01)
        self.assertTrue(self.worlds[B].calls and not gone.is_set())
        gone.set()
        done.join()

    def test_each_on_its_own_clock(self):
        d = self.door(f"https://{A}", "k")
        for zone, want in (("UTC", standin.NOW), ("Pacific/Auckland", datetime.datetime(2027, 2, 10, 16, 0)), ("Nowhere/None", datetime.datetime(2027, 2, 10, 8, 30))):
            self.worlds[A].settings["System Settings"]["time_zone"] = zone
            self.assertEqual(self.svc.local(d), want)

    def test_the_other_routes(self):
        h = app.function.Headers({})
        self.assertEqual([self.svc.handle(m, p, h, b"")[0] for m, p in (("GET", "/health"), ("GET", "/slt/use"), ("GET", "/"), ("POST", "/slt/use"))], [200, 404, 404, 401])
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": APP}, store=self.store)


class WireTest(unittest.TestCase):
    """The real ``Site`` against a real server."""

    def setUp(self):
        seen = self.seen = []
        self.answers = answers = []

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _any(self):
                seen.append((self.command, self.path, self.rfile.read(int(self.headers.get("Content-Length") or 0)), self.headers["Authorization"]))
                code, body = answers.pop(0)
                raw = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Location", "https://elsewhere.example/")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            do_GET = do_POST = do_DELETE = _any

            def log_message(self, *a):
                pass
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.site = app.Site(f"http://127.0.0.1:{self.srv.server_address[1]}", "k:s")

    def tearDown(self):
        self.site.close()
        self.srv.shutdown()
        self.srv.server_close()

    def test_a_short_question_goes_in_the_address_and_a_long_one_in_the_body(self):
        self.answers += [(200, {"data": []})] * 2
        self.site.rows("Item", ["name"], [["name", "in", ["a"]]])
        self.site.named("Item", ["name"], [f"ITEM-{i:06d}" for i in range(300)])
        self.assertIn("filters=", self.seen[0][1])
        self.assertEqual((self.seen[0][2], self.seen[1][1]), (b"", "/api/resource/Item"))
        self.assertEqual(len(json.loads(json.loads(self.seen[1][2])["filters"])[0][2]), 300)
        self.assertEqual(self.seen[0][3], "token k:s")

    def test_a_refused_save_among_many_is_asked_once_more_for_its_words(self):
        bad = {"doc": {"docname": "b"}, "exc": "Traceback\nsite.exceptions.ValidationError: no\n"}
        self.answers += [(200, {"message": {"failed_docs": [bad]}, "_server_messages": "[]"}), (200, {"message": {"failed_docs": [bad]}, "_server_messages": json.dumps([json.dumps({"message": "<b>Tax</b> is needed"})])})]
        self.assertEqual(self.site.save("Item", {"a": {"lead_time_days": 1}, "b": {"lead_time_days": 2}}), {"b": ("ValidationError", "Tax is needed")})
        self.assertEqual(json.loads(json.loads(self.seen[1][2])["docs"]), [{"lead_time_days": 2, "doctype": "Item", "docname": "b"}])

    def test_a_refusal_or_a_redirect_is_no_answer(self):
        for code in (302, 403, 500):
            self.answers.append((code, {"data": []}))
            with self.assertRaises(app.SiteError) as e:
                self.site.rows("Item", ["name"], [])
            self.assertEqual(e.exception.code, code)
        self.assertEqual(len(self.seen), 3)

    def test_no_call_begins_after_its_time(self):
        self.site.until = time.monotonic()
        with self.assertRaisesRegex(app.SiteError, "out of time"):
            self.site.rows("Item", ["name"], [])
        self.assertEqual(self.seen, [])


if __name__ == "__main__":
    unittest.main()
