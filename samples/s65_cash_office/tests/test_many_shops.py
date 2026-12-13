"""S65 for many retailers (the app template's handshake): each press checked with its own site's secret for its own
button, read and written with that site's own integration key under the library's prefix (record types, workflow
states and the two fields), a press before the site's key arrives answered in words, the record API's door (the
token, a table read through its record type, an insert, no redirect followed, an answer cut short).

    python3 -m unittest discover -s samples/s65_cash_office/tests -p 'test_*.py'
"""

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), HERE]
import app  # noqa: E402
import cof  # noqa: E402
import shops  # noqa: E402
from test_service import body, shop, signed  # noqa: E402

APP, A, B = "ivendnext_cof", "shop-a.ivendnext.com", "shop-b.ivendnext.com"
LIB = {"IVN_LIBRARY_APP": APP, "COF_PREFIX": "IVENDNEXT COF"}


def library_shop():
    """The same retailer with its records under the library's names (built after the prefix is switched)."""
    s = shop()
    for rows in (s.reasons, s.warehouses):
        for r in rows:
            for k in [k for k in r if k.startswith("pp_cof_")]:
                r["ivendnext_cof_" + k[len("pp_cof_"):]] = r.pop(k)
    states = {"PP COF Open": cof.S_OPEN, "PP COF Closed": cof.S_CLOSED, "PP COF Handed over": cof.B_HANDED}
    own = {}
    for doctype, recs in s.own.items():
        for r in recs.values():
            r["workflow_state"] = states.get(r.get("workflow_state"), r.get("workflow_state"))
        own[doctype.replace("PP COF", "IVENDNEXT COF")] = recs
    s.own = own
    return s


class ManyShops(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = shops.FileStore(os.path.join(self.tmp, "shops.json"))
        for site, n in ((A, "a"), (B, "b")):
            sec = {f"{APP}:sub:{k}": f"{k}-{n}" for k in app.KEYS}
            sec["user:cof@x"] = f"key-{n}:sec-{n}"
            self.store.put(site, {"site": site, "url": f"https://{site}", "secrets": sec})
        self.store.put("shop-c.ivendnext.com", {"site": "shop-c.ivendnext.com", "url": "https://shop-c.ivendnext.com",
                                                "secrets": {f"{APP}:sub:safe": "safe-c"}})     # no user key yet
        self.doors, self.refuse = {}, None
        self.svc = app.Service(LIB, store=self.store, tenants=self.door)

    def tearDown(self):
        cof.use_prefix("PP COF")

    def door(self, url, key):
        if url not in self.doors:
            self.doors[url] = library_shop()
            self.doors[url].refuse, self.doors[url].key = self.refuse, key
        return self.doors[url]

    def press(self, secret, site, svc=None, sub="safe"):
        raw = body(doctype=cof.SAFE)
        h = signed(raw, secret)
        if site:
            h[shops.SITE_HEADER] = site
        return (svc or self.svc).handle("POST", f"/cof/{sub}", h, raw)

    def test_each_site_is_written_with_its_own_key_under_the_librarys_prefix(self):
        for secret, site in (("safe-a", A), ("safe-b", B)):
            self.assertIn("Expected 54,350.00 (opening", self.press(secret, site)[1]["message"]["body"])
        self.assertEqual({u: d.key for u, d in self.doors.items()},
                         {f"https://{A}": "key-a:sec-a", f"https://{B}": "key-b:sec-b"})
        self.assertEqual((cof.SAFE, cof.FIELD, cof.R_TREAS),
                         ("IVENDNEXT COF Safe Day", "ivendnext_cof_", "IVENDNEXT COF With treasury"))
        for d in self.doors.values():
            self.assertEqual([w[0] for w in d.writes], ["IVENDNEXT COF Variance Review", "IVENDNEXT COF Safe Day"])
            self.assertEqual({r["workflow_state"] for r in d.own["IVENDNEXT COF Variance Review"].values()
                              if r["name"] != "VAR-OLD"},
                             {"IVENDNEXT COF To review", "IVENDNEXT COF With treasury"})

    def test_each_button_has_its_own_secret(self):
        self.assertEqual(self.press("safe-a", A, sub="close")[0], 401)
        self.assertEqual(self.press("close-a", A, sub="close")[0], 200)

    def test_another_sites_secret_an_unknown_site_and_no_site_are_refused(self):
        for secret, site in (("safe-b", A), ("safe-a", B), ("safe-a", "shop-z.ivendnext.com"), ("safe-a", None)):
            code, out = self.press(secret, site)
            self.assertEqual((code, out["error"]), (401, "the signature does not match"), (secret, site))
        self.assertEqual(sum(len(d.reads) + len(d.writes) for d in self.doors.values()), 0)

    def test_a_press_before_connect_again_is_answered_in_words_and_writes_nothing(self):
        code, out = self.press("safe-c", "shop-c.ivendnext.com")
        self.assertEqual((code, out["message"]["level"], out["message"]["body"]), (200, "warning", app.NOT_SET_UP))
        self.assertEqual(self.doors, {})

    def test_a_site_that_refuses_the_apps_key_is_told_to_connect_again(self):
        self.refuse = (401, "AuthenticationError")
        self.assertEqual(self.press("safe-a", A)[1]["message"]["body"], app.REFUSED + app.CONNECT_AGAIN)

    def test_many_sites_without_the_librarys_prefix_refuses_to_start(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": APP}, store=self.store)

    def test_a_sites_table_that_does_not_answer_is_a_503(self):
        class Down:
            def get(self, site):
                raise OSError("down")

        self.assertEqual(self.press("safe-a", A, svc=app.Service(LIB, store=Down())), (503, {"error": "unavailable"}))


class SiteApi(unittest.TestCase):
    """``Tenant`` against a stand-in site on a local port: the token, a table read's ``parent``, an insert, the site's
    error type read (never its message), no redirect followed, an answer cut short an unknown outcome."""

    def setUp(self):
        seen = self.seen = []

        class Site(BaseHTTPRequestHandler):
            def _answer(self, code, body=b"", headers=()):
                self.send_response(code)
                for k, v in headers:
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                seen.append((self.command, self.path, self.headers.get("Authorization")))
                if "Cash%20In%20Out" in self.path:
                    return self._answer(302, headers=(("Location", "http://127.0.0.1:9/elsewhere"),))
                if "Warehouse" in self.path or "Detail" in self.path:
                    return self._answer(200, json.dumps({"data": [{"name": "W"}]}).encode())
                self._answer(200, json.dumps({"data": {"name": "SAFE-1"}}).encode())

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                seen.append((self.command, self.path, json.loads(self.rfile.read(n))))
                self._answer(200, json.dumps({"data": {"name": "VAR-00001"}}).encode())

            def do_PUT(self):
                n = int(self.headers.get("Content-Length") or 0)
                seen.append((self.command, self.path, json.loads(self.rfile.read(n))))
                if "stale" in self.path:
                    return self._answer(417, json.dumps({"exc_type": "TimestampMismatchError",
                                                         "exception": "a message never shown"}).encode())
                self.send_response(200)
                self.send_header("Content-Length", "100")
                self.end_headers()
                self.wfile.write(b'{"data": ')        # the connection closes before the rest

            def log_message(self, *a):
                pass

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.t = app.tenant_of(f"http://127.0.0.1:{self.srv.server_address[1]}", "k:s")

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def test_a_record_a_list_and_an_insert_with_the_token(self):
        self.assertEqual(self.t.doc("PP COF Safe Day", "SAFE-1"), {"name": "SAFE-1"})
        self.assertEqual(self.t.rows("Warehouse", ["name"], [], order_by="name desc", limit=1), [{"name": "W"}])
        self.assertEqual(self.t.insert("PP COF Variance Review", {"close": "C"}), {"name": "VAR-00001"})
        self.assertEqual(self.seen[0], ("GET", "/api/resource/PP%20COF%20Safe%20Day/SAFE-1", "token k:s"))
        self.assertIn("limit_page_length=1", self.seen[1][1])
        self.assertIn("order_by=name+desc", self.seen[1][1])
        self.assertEqual(self.seen[2], ("POST", "/api/resource/PP%20COF%20Variance%20Review", {"close": "C"}))

    def test_a_tables_rows_are_read_through_their_record_type(self):
        self.t.rows("POS Closing Entry Detail", ["parent"], [], parent="POS Closing Entry")
        self.assertIn("parent=POS+Closing+Entry", self.seen[-1][1])

    def test_a_record_name_is_one_path_segment(self):
        self.t.doc("PP COF Safe Day", "D/../../User/Administrator")
        self.assertEqual(self.seen[-1][1], "/api/resource/PP%20COF%20Safe%20Day/D%2F..%2F..%2FUser%2FAdministrator")

    def test_a_redirect_is_not_followed_and_the_key_goes_nowhere_else(self):
        with self.assertRaises(app.TenantError) as e:
            self.t.rows("Cash In Out", ["name"], [], parent="POS Opening Entry")
        self.assertEqual(e.exception.code, 302)

    def test_the_sites_error_type_is_read_never_its_message(self):
        with self.assertRaises(app.TenantError) as e:
            self.t.update("PP COF Safe Day", "stale", {"x": 1})
        self.assertEqual((e.exception.code, e.exception.kind), (417, "TimestampMismatchError"))
        self.assertNotIn("never shown", str(e.exception))

    def test_an_answer_cut_short_is_an_unknown_outcome(self):
        with self.assertRaises(app.TenantError) as e:
            self.t.update("PP COF Safe Day", "SAFE-1", {"x": 1})
        self.assertIsNone(e.exception.code)


if __name__ == "__main__":
    unittest.main()
