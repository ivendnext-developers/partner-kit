"""S94's own door over a real connection, and one pass over many retailers."""

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from test_service import AT, Case, Door, app, rng


class DoorTest(unittest.TestCase):
    def setUp(self):
        self.asked, self.replies = [], [(200, {}, {"data": []})]
        test = self

        class Handler(BaseHTTPRequestHandler):
            def _any(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                test.asked.append((self.command, self.path, self.headers.get("Authorization"), raw))
                code, headers, body = test.replies.pop(0) if len(test.replies) > 1 else test.replies[0]
                out = json.dumps(body).encode()
                self.send_response(code)
                for k, v in {**headers, "Content-Length": str(len(out))}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(out)
            do_GET = do_POST = do_PUT = do_DELETE = _any

            def log_message(self, *a):
                pass
        self.servers = [HTTPServer(("127.0.0.1", 0), Handler) for _ in range(2)]
        for s in self.servers:
            threading.Thread(target=s.serve_forever, daemon=True).start()
            self.addCleanup(s.server_close)
            self.addCleanup(s.shutdown)
        self.door = app.Tenant(f"http://127.0.0.1:{self.servers[0].server_port}", "key", "secret")

    def test_two_saves_that_met_are_sent_again(self):
        self.replies = [(500, {}, {"exc_type": "QueryDeadlockError"}), (200, {}, {"data": {"name": "N"}})]
        self.assertEqual(self.door.insert("Store Range Notice", {"store": "A"}), {"name": "N"})
        self.assertEqual(len(self.asked), 2)

    def test_any_other_refusal_is_sent_once_and_its_words_stay_out_of_the_log(self):
        self.replies = [(417, {}, {"exc_type": "ValidationError", "_server_messages": json.dumps([json.dumps({"message": "Item MILK is odd"})])})]
        with self.assertRaises(app.TenantError) as e:
            self.door.insert("Store Range Notice", {"store": "A"})
        self.assertEqual((len(self.asked), e.exception.words, str(e.exception)), (1, "Item MILK is odd", "POST Store Range Notice -> HTTP 417"))

    def test_a_key_follows_no_redirect(self):
        self.replies = [(302, {"Location": f"http://127.0.0.1:{self.servers[1].server_port}/elsewhere"}, {})]
        with self.assertRaises(app.TenantError):
            self.door.rows("Item", ["name"], [])
        self.assertEqual(len(self.asked), 1)

    def test_long_names_are_read_in_addresses_a_site_takes(self):
        names = [f"حذاء رياضي {i:04} مقاس كبير" for i in range(300)]
        app.by_names(lambda b: self.door.rows("Item", app.ITEM_FIELDS, [["name", "in", b]]), names)
        self.assertLess(max(len(f"GET {p} HTTP/1.1") for _m, p, _a, _r in self.asked), 4094)


class ManyTest(Case):
    def test_one_retailers_trouble_never_stops_the_next_ones_levels(self):
        good = self.d
        good.item("OLD")
        good.level("OLD", "Oak Street", 3, 9)
        c = good.change("Out", ("Take out", "OLD", "Main street"))
        self.send(c)
        good.step(c, "Approve")
        odd, away = Door(rng, app), Door(rng, app)
        odd.rows = lambda *a, **k: [{}["nothing"]]           # an odd record
        away.fail = lambda *a: app.TenantError("GET -> URLError")

        class Shops:
            def sites(self):
                return ["away.example", "good.example", "new.example", "odd.example"]

            def get(self, site):
                return None if site == "new.example" else {"url": f"https://{site}", "secrets": {"user:x": "k:s"}}

            def claim(self, *a):
                return True

            def delete(self, *a):
                pass
        doors = {"https://good.example": good, "https://odd.example": odd, "https://away.example": away}
        svc = app.Service({"IVN_LIBRARY_APP": "acme_rng", "RNG_PREFIX": "PP RNG"}, store=Shops(), tenants=lambda url, key: doors[url], now=lambda: AT.timestamp())
        out = svc.pass_all(900)
        self.assertEqual((out["new.example"], out["odd.example"], "error" in out["away.example"]), ({"state": "not_set_up"}, {"error": "KeyError"}, True))
        self.assertEqual(good.row("OLD", "Oak Street")[:2], (0, 0))


if __name__ == "__main__":
    unittest.main()
