"""S84's own door over a real connection: the site's words of an error never reach the service's log, and the key never follows a
redirect to another address.   python3 -m unittest discover -s samples/s84_store_groups/tests -p 'test_*.py'"""

import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "service"))
import app  # noqa: E402


class DoorTest(unittest.TestCase):
    def setUp(self):
        self.asked, self.reply = [], (200, {}, {"data": []})
        test = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                test.asked.append((self.server.server_port, self.path, self.headers.get("Authorization")))
                code, headers, body = test.reply
                raw = json.dumps(body).encode()
                self.send_response(code)
                for k, v in {**headers, "Content-Length": str(len(raw))}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *a):
                pass
        self.servers = [HTTPServer(("127.0.0.1", 0), Handler) for _ in range(2)]
        for s in self.servers:
            threading.Thread(target=s.serve_forever, daemon=True).start()
            self.addCleanup(s.server_close)
            self.addCleanup(s.shutdown)
        self.door = app.Tenant(f"http://127.0.0.1:{self.servers[0].server_port}", "key", "secret")

    def read(self):
        return self.door.rows("Coupon", ["name"], [], "name asc")

    def test_a_read_carries_the_key_and_asks_for_every_row(self):
        self.reply = (200, {}, {"data": [{"name": "TEN"}]})
        self.assertEqual(self.read(), [{"name": "TEN"}])
        (_, path, key), = self.asked
        self.assertIn("limit_page_length=0", path)
        self.assertEqual(key, "token key:secret")

    def test_an_error_gives_its_kind_and_never_the_sites_words(self):
        self.reply = (417, {}, {"exc_type": "ValidationError", "exception": "Item MILK", "_server_messages": json.dumps([json.dumps({"message": "Item MILK"})])})
        with self.assertRaises(app.TenantError) as e:
            self.read()
        self.assertEqual((e.exception.code, e.exception.kind, e.exception.words, str(e.exception)), (417, "ValidationError", "", "GET Coupon -> HTTP 417"))

    def test_a_redirect_is_an_error_and_the_key_goes_nowhere_else(self):
        self.reply = (302, {"Location": f"http://127.0.0.1:{self.servers[1].server_port}/elsewhere"}, {})
        with self.assertRaises(app.TenantError) as e:
            self.read()
        self.assertEqual((e.exception.code, len(self.asked)), (302, 1))

    def test_an_answer_that_is_no_list_is_an_error(self):
        self.reply = (200, {}, {"message": "ok"})
        with self.assertRaises(app.TenantError):
            self.read()


if __name__ == "__main__":
    unittest.main()
