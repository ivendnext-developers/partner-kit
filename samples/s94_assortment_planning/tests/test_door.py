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

    def test_a_report_moved_to_the_background_is_still_run_now(self):
        """One slow run by anybody, and iVendNext answers no rows from then on, unless they are asked for."""
        self.replies = [(200, {}, {"message": {"result": [{"item_code": "A"}, ["Total"]]}})]
        self.assertEqual(self.door.report("Reorder Levels by Store", {"store": ["Oak"]}), [{"item_code": "A"}])
        self.assertEqual(json.loads(self.asked[0][3]), {"report_name": "Reorder Levels by Store", "filters": {"store": ["Oak"]}, "ignore_prepared_report": 1})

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

    def test_every_read_of_the_page_fits_the_address_a_site_takes(self):
        import page
        asked, long = [], [f"\u062d\u0630\u0627\u0621 \u0631\u064a\u0627\u0636\u064a {i:04} \u0645\u0642\u0627\u0633 \u0643\u0628\u064a\u0631" for i in range(300)]

        class Site(app.Tenant):
            def _once(self, method, url, what, body, timeout):
                asked.append(url)
                one = {"Item Group": [{"name": g, "lft": 2 + i, "rgt": 2 + i} for i, g in enumerate(long)] + [{"name": "All", "lft": 1, "rgt": 999}], rng.CHANGE: [{"name": g, "workflow_state": rng.DRAFT} for g in long],
                       "Warehouse": [{"name": g, "custom_is_retail_store": 1} for g in long], rng.CLUSTER: [{"name": "Wide", "store": g} for g in long]}
                return {"data": {} if "/" in url.split("/api/resource/")[1].split("?")[0] else one.get(what, [])}
        seen = page.Seen(Site("https://ace.example", "k", "s"), AT.timestamp(), "dana@ace.example")
        body, period = {"group": "All"}, seen.period({"from": "2026-08-03", "to": "2027-01-31"})
        seen.styles("All"), seen.lines_of("All"), seen.readings("All", period, seen.selling), seen.work(body), seen.work(body, long)
        self.assertGreater(len(asked), 40)
        self.assertLess(max(len(f"GET {u[19:]} HTTP/1.1") for u in asked), 4094)

    def test_long_names_are_read_in_addresses_a_site_takes(self):
        names = [f"حذاء رياضي {i:04} مقاس كبير" for i in range(300)]
        app.by_names(lambda b: self.door.rows("Item", app.ITEM_FIELDS, [["name", "in", b]]), names)
        self.assertLess(max(len(f"GET {p} HTTP/1.1") for _m, p, _a, _r in self.asked), 4094)


class PartsTest(unittest.TestCase):
    def test_no_two_parts_of_the_service_have_a_name_in_common(self):
        """They are one class: the second of two would never run, and nothing would say so."""
        seen: dict = {}
        for part in app.Service.__mro__[:-1]:
            for name in vars(part):
                if not name.startswith("__"):
                    seen.setdefault(name, []).append(part.__name__)
        self.assertEqual({k: v for k, v in seen.items() if len(v) > 1}, {})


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
