"""S95's own door over a real connection, and what it asks of a site."""

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import test_sums
from test_sums import app


class DoorTest(unittest.TestCase):
    def setUp(self):
        self.asked, self.replies = [], [(200, {}, {"data": []})]
        test = self

        class Handler(BaseHTTPRequestHandler):
            def _any(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                test.asked.append((self.command, self.path))
                code, headers, body = test.replies.pop(0) if len(test.replies) > 1 else test.replies[0]
                out = json.dumps(body).encode()
                self.send_response(code)
                for k, v in {**headers, "Content-Length": str(len(out))}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(out)
            do_GET = do_POST = do_PUT = _any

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
        self.assertEqual((self.door.update("Plan", "N", {}), len(self.asked)), ({"name": "N"}, 2))

    def test_any_other_refusal_is_sent_once_and_its_words_stay_out_of_the_log(self):
        self.replies = [(417, {}, {"exc_type": "ValidationError", "_server_messages": json.dumps([json.dumps({"message": "Item CAP is odd"})])})]
        with self.assertRaises(app.TenantError) as e:
            self.door.update("Plan", "N", {})
        self.assertEqual((len(self.asked), e.exception.words, str(e.exception)), (1, "Item CAP is odd", "PUT Plan -> HTTP 417"))

    def test_a_field_the_site_leaves_out_is_said_and_never_counted_as_nothing(self):
        self.replies = [(200, {}, {"data": [{"item_code": "CAP", "warehouse": "Duluth", "actual_qty": 3}]})]
        with self.assertRaises(app.TenantError) as e:
            self.door.rows("Bin", ["item_code", "warehouse", "actual_qty", "valuation_rate"], [])
        self.assertEqual(e.exception.words, "The app's user may not read valuation_rate of Bin. Ask your administrator to let its role read it.")
        self.replies = [(200, {}, {"data": [{"item": "CAP", "units": 3, "plain": 1}]})]
        self.assertEqual(len(self.door.rows("POS Invoice", ["`tabPOS Invoice Item`.`item_code` as item", "sum(`tabPOS Invoice Item`.stock_qty) as units", "plain"], [])), 1)

    def test_a_key_follows_no_redirect(self):
        self.replies = [(302, {"Location": f"http://127.0.0.1:{self.servers[1].server_port}/elsewhere"}, {})]
        with self.assertRaises(app.TenantError):
            self.door.rows("Item", ["name"], [])
        self.assertEqual(len(self.asked), 1)


class AddressTest(test_sums.Case):
    def test_every_read_of_a_large_plan_fits_the_address_a_site_takes(self):
        """A site refuses a request line over 4,094 bytes; a letter of a name that is not Latin takes six."""
        long = [f"معطف شتوي طويل {i:03} مقاس كبير" for i in range(300)]
        self.d.put("Sales Taxes and Charges Template", "VAT", company="Ace", disabled=0, taxes=[{"charge_type": "On Net Total", "account_head": "VAT - A", "rate": 20, "included_in_print_rate": 1}])
        stores = [self.d.store(f"متجر المدينة {i:02}", tax="VAT") for i in range(40)]
        for i in long:
            self.d.item(i, price=100.0, uoms=[])
        self.d.item("PACK", uoms=[{"uom": "Six", "conversion_factor": 6}])
        self.d.price("PACK", 60.0, uom="Six")
        name = self.d.plan("P", stores, [("2027-01-04", 50)], [*long[:299], "PACK"], last="2027-01-31")
        asked, door = [], self.d
        real = app.Tenant("https://ace.example", "k", "s")
        real._once = lambda method, url, what, body, timeout: asked.append(url) or {"data": []}
        rows = door.rows
        door.rows = lambda *a, **k: (real.rows(*a, **k), rows(*a, **k))[1]
        self.svc.work(door, name, {})
        self.svc.add(door, name, {"item_group": "All Item Groups", "in_stock": 1})
        self.assertGreater(len(asked), 60)
        self.assertLess(max(len(f"GET {u[19:]} HTTP/1.1") for u in asked), 4094)


if __name__ == "__main__":
    unittest.main()
