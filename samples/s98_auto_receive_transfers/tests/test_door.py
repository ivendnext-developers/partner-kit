"""S98's door to the site, over real sockets: what a call sends, how long a question may be, what a refusal says, and that no call is ever made twice."""

import http.server
import json
import threading
import time
import unittest
import urllib.parse

import standin  # noqa: F401, I001
import app


class Web:
    """A site that answers what it is told to, and keeps what it was asked."""

    def __init__(self):
        self.asked, self.answers = [], []
        web = self

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _do(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                web.asked.append((self.command, self.path, json.loads(body) if body else None, self.headers.get("Authorization"), self.client_address))
                code, out, wait = web.answers.pop(0) if web.answers else (200, {"data": []}, 0)
                time.sleep(wait)
                raw = out if isinstance(out, bytes) else json.dumps(out).encode()
                try:
                    self.send_response(code)
                    self.send_header("Content-Length", str(len(raw)))
                    if code == 302:
                        self.send_header("Location", "http://elsewhere.example/")
                    self.end_headers()
                    self.wfile.write(raw)
                except OSError:
                    pass
            do_GET = do_POST = do_PUT = _do

            def log_message(self, *a):
                pass
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class DoorTest(unittest.TestCase):
    def setUp(self):
        self.web = Web()
        self.site = app.Site(self.web.url, "k:s")

    def tearDown(self):
        self.site.close()
        self.web.close()

    def test_a_short_question_goes_in_the_address_and_a_long_one_in_the_body(self):
        self.site.rows("Stock Entry", ["name"], [["name", "in", ["A"]]])
        self.site.rows("Stock Entry", ["name"], [["name", "in", [f"MAT-STE-2027-{i:05d}" for i in range(200)]]])
        (_, a, none, auth, one), (_, b, body, _, two) = self.web.asked
        self.assertEqual(json.loads(urllib.parse.parse_qs(urllib.parse.urlsplit(a).query)["filters"][0]), [["name", "in", ["A"]]])
        self.assertEqual((none, auth, b), (None, "token k:s", "/api/resource/Stock%20Entry"))
        self.assertEqual((len(json.loads(body["filters"])[0][2]), body["limit_page_length"]), (200, 0))      # each list as JSON text
        self.assertEqual(one, two)                                                                            # one connection for both

    def test_no_address_is_longer_than_a_site_takes(self):
        for n in range(1, 260, 7):
            self.site.rows("Stock Entry", app.LINES, [["name", "in", [f"مخزن {i:05d}" for i in range(n)]]])
        self.assertLess(max(len(a) for _m, a, *_ in self.web.asked), 4000)

    def test_a_name_with_signs_in_it(self):
        self.web.answers = [(200, {"data": {"name": "x"}}, 0)]
        self.site.update("Stock Entry", "A/B?c#1", {"docstatus": 2})
        self.assertEqual(self.web.asked[0][:3], ("PUT", "/api/resource/Stock%20Entry/A%2FB%3Fc%231", {"docstatus": 2}))

    def test_the_entry_is_asked_for_by_post(self):
        self.web.answers = [(200, {"message": {"items": []}}, 0)]
        self.assertEqual(self.site.offered("STE-1"), {"items": []})
        self.assertEqual(self.web.asked[0][:3], ("POST", "/api/method/ivendnext_mpos.api.v1.transfer_to_receipt", {"source_name": "STE-1"}))

    def test_a_refusal_is_a_no_with_the_sites_words(self):
        told = json.dumps([json.dumps({"message": "first"}), json.dumps({"message": "<b>5</b> units of <a href='x'>rake</a>\n needed"})])
        self.web.answers = [(417, {"exc_type": "NegativeStockError", "_server_messages": told}, 0), (403, b"<html>", 0), (500, {"exc_type": "OperationalError"}, 0), (302, b"", 0), (200, b"not json", 0), (200, {"message": 1}, 0)]
        got = []
        for _ in range(6):
            with self.assertRaises(app.SiteError) as e:
                self.site.insert("Stock Entry", {})
            got.append((e.exception.code, e.exception.said_no, e.exception.kind, e.exception.words))
        self.assertEqual(got, [(417, True, "NegativeStockError", "5 units of rake needed"), (403, True, "", ""), (500, False, "OperationalError", ""), (302, False, "", ""), (None, False, "", ""), (None, False, "", "")])

    def test_a_call_that_breaks_off_is_not_made_again(self):
        self.web.answers = [(200, {"data": {}}, 1.5)]
        with self.assertRaises(app.SiteError) as e:
            self.site.insert("Stock Entry", {"docstatus": 1}, 0.4)
        self.assertFalse(e.exception.said_no)
        time.sleep(0.3)
        self.assertEqual(len(self.web.asked), 1)

    def test_no_call_begins_after_its_time(self):
        self.site.until = time.monotonic() + 0.1
        with self.assertRaises(app.SiteError):
            self.site.time_zone()
        self.assertEqual(self.web.asked, [])


if __name__ == "__main__":
    unittest.main()
