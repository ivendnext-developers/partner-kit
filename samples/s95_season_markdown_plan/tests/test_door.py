"""S95's own door over a real connection, and what it asks of a site."""

import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer

import test_sums
from test_sums import app

import retailer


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

    def test_a_kept_connection_the_site_closed_is_opened_again(self):
        """Reads share open connections; one the site has closed meanwhile is opened again, and a save has a new one each time."""
        class Line:
            made: list = []

            def __init__(self, *a, **k):
                self.asks = 0
                Line.made.append(self)

            def request(self, method, *a):
                self.asks += 1
                if self.asks > 2:
                    raise ConnectionResetError
                self.method = method

            def getresponse(self):
                return type("R", (), {"status": 200, "will_close": False, "read": lambda s: b'{"data": []}' if self.method == "GET" else b'{"data": {}}'})()

            def close(self):
                pass
        real = retailer.http.client.HTTPConnection
        retailer.http.client.HTTPConnection = Line
        self.addCleanup(setattr, retailer.http.client, "HTTPConnection", real)
        door = app.Tenant("http://127.0.0.1:1", "k", "s")
        for _ in range(4):
            door.rows("Item", ["name"], [])
        self.assertEqual([x.asks for x in Line.made], [3, 2])
        door.update("Plan", "N", {})
        self.assertEqual([x.asks for x in Line.made], [3, 2, 1])

    def test_a_press_waits_for_no_read_past_its_end(self):
        """On a new connection and on a kept one; a save of the same press, and any other read, waits as long as it did."""
        go, test = threading.Event(), self
        self.addCleanup(go.set)

        class Slow(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _any(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if "Slow" in self.path:
                    go.wait(5)
                    test.asked.append(self.path)
                out = b'{"data": []}' if self.command == "GET" else b'{"data": {"name": "N"}}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)
            do_GET = do_PUT = _any

            def log_message(self, *a):
                pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
        server.handle_error = lambda *a: None                 # the caller left: what this test is about
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        door = app.Tenant(f"http://127.0.0.1:{server.server_port}", "key", "secret")
        door.rows("Item", ["name"], [])                       # leaves a connection open
        for _ in range(2):
            t0 = time.monotonic()
            with self.assertRaises(app.Late):
                door.until(t0 + 0.3).rows("Slow", ["name"], [])
            self.assertLess(time.monotonic() - t0, 2)
        with self.assertRaises(app.Late):                     # none is begun after it
            door.until(time.monotonic() - 1).rows("Item", ["name"], [])
        self.assertEqual(door.until(time.monotonic() - 1).update("Plan", "N", {}), {"name": "N"})
        self.assertIsNone(door.end)
        threading.Timer(0.3, go.set).start()
        self.assertEqual(door.rows("Slow", ["name"], []), [])

    def test_a_key_follows_no_redirect(self):
        self.replies = [(302, {"Location": f"http://127.0.0.1:{self.servers[1].server_port}/elsewhere"}, {})]
        with self.assertRaises(app.TenantError) as e:
            self.door.rows("Item", ["name"], [])
        self.assertEqual((e.exception.code, len(self.asked)), (302, 1))


class AddressTest(test_sums.Case):
    def large(self):
        """300 lines with long names that are not Latin, at 40 stores; every address asked for is kept."""
        long = [f"معطف شتوي طويل {i:03} مقاس كبير" for i in range(300)]
        self.d.put("Sales Taxes and Charges Template", "VAT", company="Ace", disabled=0, taxes=[{"charge_type": "On Net Total", "account_head": "VAT - A", "rate": 20, "included_in_print_rate": 1}])
        stores = [self.d.store(f"متجر المدينة {i:02}", tax="VAT") for i in range(40)]
        for i in long:
            self.d.item(i, price=100.0, uoms=[])
        self.d.item("PACK", uoms=[{"uom": "Six", "conversion_factor": 6}])
        self.d.price("PACK", 60.0, uom="Six")
        name = self.d.plan("P", stores, [("2026-12-28", 50)], [*long[:299], "PACK"], last="2027-01-31")
        self.asked, door = [], self.d
        real = app.Tenant("https://ace.example", "k", "s")
        real._once = lambda method, url, what, body, timeout: self.asked.append(url) or {"data": []}
        rows = door.rows
        door.rows = lambda *a, **k: (real.rows(*a, **k), rows(*a, **k))[1]
        return name, door

    def fits(self, least):
        self.assertGreater(len(self.asked), least)
        self.assertLess(max(len(f"GET {u[19:]} HTTP/1.1") for u in self.asked), 4094)

    def test_every_read_of_a_large_plan_fits_the_address_a_site_takes(self):
        """A site refuses a request line over 4,094 bytes; a letter of a name that is not Latin takes six."""
        name, door = self.large()
        self.svc.work(door, name, {})
        self.svc.add(door, name, {"item_group": "All Item Groups", "in_stock": 1})
        self.fits(60)

    def test_the_end_of_a_large_plan_fits_the_address_a_site_takes(self):
        """Set up, compared, stopped and counted, at a chain where 150 orders were changed meanwhile."""
        name, door = self.large()
        for i in range(150):
            door.rung("PACK", "متجر المدينة 00", 1, mode="Order", older=door.rung("PACK", "متجر المدينة 00", 1, mode="Order"))
        self.svc.send_for_approval(door, name, {})
        door.step(name, "Approve")
        self.assertEqual(self.svc.pass_site(door), {"approved": 1})
        door.step(name, "Stop the plan")
        self.assertEqual(self.svc.pass_site(door), {"stopped": 1})
        self.fits(200)


if __name__ == "__main__":
    unittest.main()
