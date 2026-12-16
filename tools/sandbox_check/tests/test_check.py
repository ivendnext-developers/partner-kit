"""Laptop tests of the sandbox check, no site: the whole script — its own requests and the request collection's runner
(curl and jq) — against a local stand-in that answers with a good site's recorded answers, then with each planted fault.

    python3 -m unittest discover -s tools/sandbox_check/tests -p 'test_*.py'
"""

import copy
import http.client
import io
import json
import os
import shutil
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import check as C  # noqa: E402

with open(os.path.join(HERE, "answers_good.json")) as _f:
    GOOD = json.load(_f)
KEY, SECRET, NAME = "k1", "s1", "demo.sandbox.test"


class StandIn(ThreadingHTTPServer):
    """Answers by path; refuses a wrong key (401) and a request that lost the site's name (421)."""

    def __init__(self, answers):
        self.answers = answers
        super().__init__(("127.0.0.1", 0), Handler)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        if not self.headers.get("Host", "").startswith(NAME):
            status, body = 421, {"exc_type": "SiteNotFound"}
        elif path != "/api/method/ping" and self.headers.get("Authorization") != f"token {KEY}:{SECRET}":
            status, body = 401, {"exc_type": "AuthenticationError"}
        else:
            status, body = self.server.answers.get(path, [404, {"exc_type": "DoesNotExistError"}])
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a):
        pass


class SandboxCheck(unittest.TestCase):
    def run_check(self, answers, secret=SECRET, extra=()):
        srv = StandIn(answers)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.server_address[1]
        env = {k: os.environ.get(k) for k in ("BASE", "KEY", "SECRET")}
        os.environ.update(BASE=f"http://{NAME}:{port}", KEY=KEY, SECRET=secret)
        out = io.StringIO()
        try:
            code = C.main(["--connect-to", f"127.0.0.1:{port}", *extra], out=out)
        finally:
            srv.shutdown()
            srv.server_close()
            for k, v in env.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        return code, out.getvalue()

    def assertFails(self, out, label):
        self.assertIn(f"FAIL  {label}", out)
        self.assertIn("SANDBOX CHECK RED", out.splitlines()[-1])

    @unittest.skipUnless(shutil.which("curl") and shutil.which("jq"), "the collection's runner needs curl and jq")
    def test_good_site_is_green(self):
        code, out = self.run_check(GOOD)
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines()[-1], "SANDBOX CHECK GREEN — 9 of 9 passed")

    def test_wrong_key_is_red(self):
        code, out = self.run_check(GOOD, secret="not-the-secret")
        self.assertEqual(code, 1)
        self.assertIn("PASS  the site answers", out)          # the site is up; only the key is wrong
        self.assertFails(out, "your key signs in")

    def test_missing_store_is_red(self):
        a = copy.deepcopy(GOOD)
        a["/api/resource/Warehouse"][1]["data"] = [w for w in a["/api/resource/Warehouse"][1]["data"]
                                                   if not w["name"].startswith("Demo Retail — Store 3")]
        code, out = self.run_check(a)
        self.assertEqual(code, 1)
        self.assertFails(out, "3 stores, each with one till profile")

    def test_store_without_till_profile_is_red(self):
        a = copy.deepcopy(GOOD)
        a["/api/resource/POS%20Profile"][1]["data"].pop()
        code, out = self.run_check(a)
        self.assertFails(out, "3 stores, each with one till profile")

    def test_a_shop_on_an_older_release_is_told_to_update(self):
        a = copy.deepcopy(GOOD)
        for name in ("get_logged_user", "get_versions"):     # what the shop answers for a call it does not know
            a[f"/api/method/ivendnext_mpos.api.v1.{name}"] = [417, {"exc_type": "ValidationError", "exception":
                f"ValidationError: Failed to get method for command ivendnext_mpos.api.v1.{name} with No module"}]
        code, out = self.run_check(a)
        self.assertEqual(code, 1)
        self.assertIn("FAIL  your key signs in — " + C.OLD_RELEASE, out)
        self.assertIn("FAIL  the POS apps are installed — " + C.OLD_RELEASE, out)

    def test_site_without_the_pos_app_is_red(self):
        a = copy.deepcopy(GOOD)
        for app in ("ivendnext_pos", "ivendnext_mpos"):
            del a["/api/method/ivendnext_mpos.api.v1.get_versions"][1]["message"][app]
        a["/api/resource/DocType"][1]["data"] = []
        code, out = self.run_check(a)
        self.assertEqual(code, 1)
        self.assertFails(out, "the POS apps are installed")
        self.assertFails(out, "the extension points' record types")

    def test_site_without_the_install_screen_is_red(self):
        a = copy.deepcopy(GOOD)
        del a["/api/method/ivendnext_mpos.api.extension_package.holders"]  # the method does not exist: an error, not a list
        code, out = self.run_check(a)
        self.assertEqual(code, 1)
        self.assertFails(out, "the install screen (for tools/deploy)")

    def test_integration_user_with_admin_rights_is_red(self):
        a = copy.deepcopy(GOOD)
        a["/api/resource/User/integration%40demo-retail.example"][1]["data"]["roles"].append({"role": "System Manager"})
        code, out = self.run_check(a)
        self.assertFails(out, "the integration user")

    def empty_site(self):
        """A hosted sandbox before any demo pack is loaded: no company, no store, no till profile, no item."""
        a = copy.deepcopy(GOOD)
        del a["/api/resource/Company/Demo%20Retail"]
        a["/api/resource/Company"] = [200, {"data": []}]
        a["/api/resource/Warehouse"][1]["data"] = []
        a["/api/resource/POS%20Profile"][1]["data"] = []
        a["/api/resource/Item"][1]["data"] = []
        del a["/api/resource/Item/Demo%20Phone-BLK-128"]
        return a

    def test_an_empty_sandbox_is_green_and_says_what_to_load(self):     # DEMOPACKS: a sandbox starts empty
        code, out = self.run_check(self.empty_site())
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines()[-1], "SANDBOX CHECK GREEN — 9 of 9 passed")
        for label in ("the demo company", "3 stores, each with one till profile", "the request collection's first three files"):
            self.assertIn(f"PASS  {label} — {C.NO_DEMO}", out)

    def test_another_demo_pack_alone_is_green_and_says_multi_category_is_not_loaded(self):   # Travel retail or Electronics, loaded alone
        a = copy.deepcopy(GOOD)
        del a["/api/resource/Company/Demo%20Retail"]
        a["/api/resource/Company"] = [200, {"data": [{"name": "Corvane Travel Retail"}]}]
        a["/api/resource/Warehouse"][1]["data"] = [{"name": "CVN JFK Departures - CVN", "warehouse_name": "CVN JFK Departures", "company": "Corvane Travel Retail"}]
        a["/api/resource/POS%20Profile"][1]["data"] = []
        code, out = self.run_check(a)
        self.assertEqual(code, 0, out)
        for label in ("the demo company", "3 stores, each with one till profile"):
            self.assertIn(f"PASS  {label} — {C.NO_MULTI}", out)
        self.assertNotIn(C.NO_DEMO, out)                                      # the collection still runs: the site has items

    def own_shop(self):
        """A builder's own site: another company, two stores of its own name, its own integration user and role."""
        a = copy.deepcopy(GOOD)
        del a["/api/resource/Company/Demo%20Retail"]
        del a["/api/resource/User/integration%40demo-retail.example"]
        a["/api/resource/Company/My%20Shop"] = [200, {"data": {"name": "My Shop", "abbr": "MS"}}]
        a["/api/resource/Warehouse"] = [200, {"data": [
            {"name": f"My Shop {n} - MS", "warehouse_name": f"My Shop {n}", "company": "My Shop"} for n in ("North", "South")]}]
        a["/api/resource/POS%20Profile"] = [200, {"data": [
            {"name": f"{n} — R1", "warehouse": f"My Shop {n} - MS"} for n in ("North", "South")]}]
        a["/api/resource/User/app%40my-shop.example"] = [200, {"data": {
            "name": "app@my-shop.example", "enabled": 1, "user_type": "System User", "roles": [{"role": "My App"}]}}]
        return a

    def with_env(self, env, fn):
        saved = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        try:
            return fn()
        finally:
            for k, v in saved.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    OWN = {"SANDBOX_COMPANY": "My Shop", "SANDBOX_STORE_PREFIX": "My Shop ", "SANDBOX_STORES": "2",
           "SANDBOX_INTEGRATION_USER": "app@my-shop.example", "SANDBOX_INTEGRATION_ROLE": "My App"}

    def test_own_site_without_its_names_fails_the_three_hosted_checks(self):
        code, out = self.run_check(self.own_shop())
        self.assertEqual(code, 1)
        for label in ("the demo company", "3 stores, each with one till profile", "the integration user"):
            self.assertFails(out, label)
        self.assertIn("PASS  the extension points' record types", out)

    @unittest.skipUnless(shutil.which("curl") and shutil.which("jq"), "the collection's runner needs curl and jq")
    def test_own_site_named_in_the_environment_is_green(self):
        code, out = self.with_env(self.OWN, lambda: self.run_check(self.own_shop()))
        self.assertEqual(code, 0, out)
        self.assertIn("Your own shop's data: company 'My Shop', 2 stores", out)
        self.assertIn("PASS  2 stores, each with one till profile", out)
        self.assertEqual(out.splitlines()[-1], "SANDBOX CHECK GREEN — 9 of 9 passed")

    def test_own_names_are_still_checked(self):
        a = self.own_shop()
        a["/api/resource/User/app%40my-shop.example"][1]["data"]["roles"] = [{"role": "Another Role"}]
        code, out = self.with_env(self.OWN, lambda: self.run_check(a))
        self.assertEqual(code, 1)
        self.assertFails(out, "the integration user")

    def test_empty_variables_keep_the_hosted_sandbox_values(self):
        shop = C.Shop.from_env({"SANDBOX_COMPANY": "", "SANDBOX_STORES": ""})
        self.assertTrue(shop.hosted)
        self.assertEqual((shop.company, shop.stores), ("Demo Retail", 3))

    def test_a_store_count_that_is_not_a_number_is_refused(self):
        out = io.StringIO()
        code = self.with_env({"BASE": "http://x", "KEY": "k", "SECRET": "s", "SANDBOX_STORES": "three"},
                             lambda: C.main([], out=out))
        self.assertEqual(code, 2)
        self.assertIn("SANDBOX_STORES is a whole number of stores", out.getvalue())

    def test_record_carries_no_secret(self):
        path = os.path.join(HERE, "_record.tmp.json")
        try:
            self.run_check(GOOD, extra=["--record", path])
            with open(path) as fh:
                raw = fh.read()
            self.assertIn("/api/resource/Warehouse", json.loads(raw))
            self.assertNotIn(SECRET, raw.replace("SECRET", ""))
            self.assertNotIn(f"token {KEY}", raw)
        finally:
            os.path.exists(path) and os.remove(path)

    def test_missing_settings_refused(self):
        env = {k: os.environ.pop(k, None) for k in ("BASE", "KEY", "SECRET")}
        try:
            self.assertEqual(C.main([], out=io.StringIO()), 2)
        finally:
            os.environ.update({k: v for k, v in env.items() if v is not None})

    def test_https_names_the_site_not_the_address(self):
        """--connect-to over HTTPS: TLS is told the SITE's name (SNI + certificate), not the address dialled. The
        stand-in above speaks plain HTTP only, so this leg is tested here, on the connection itself."""
        seen = {}

        class Ctx:
            def wrap_socket(self, sock, server_hostname=None):
                seen["sni"] = server_hostname
                return sock

        conn = C._SiteHttps("10.0.0.5", 443, "demo.sandbox.test", context=Ctx())
        real = C.http.client.HTTPConnection.connect
        C.http.client.HTTPConnection.connect = lambda self: setattr(self, "sock", object())
        try:
            conn.connect()
        finally:
            C.http.client.HTTPConnection.connect = real
        self.assertEqual(seen["sni"], "demo.sandbox.test")
        site_conn = C.Site("https://demo.sandbox.test", "k", "s", "10.0.0.5:443")._conn()
        self.assertIsInstance(site_conn, C._SiteHttps)          # the check's own requests use it
        self.assertEqual((site_conn.host, site_conn.site_name), ("10.0.0.5", "demo.sandbox.test"))

    def test_point_types_match_the_installer(self):
        # The installer lives in the POS app since row DEPLOY (business_logic/manifest_install.py, POINT_DT), which a
        # laptop does not have, so its list is pinned here as read at iVendNext_PWA development a37bbf6b4 (build 2.1.0.810; the same four since b13203dcf) — re-read it at
        # each re-pin of the kit's checker copy (tools/manifest/validate.py names the same commit).
        point_dt = {"extension_subscriptions": "Retail Extension Subscription", "desk_actions": "Retail Desk Action",
                    "save_rules": "Retail Save Rule", "fiscal_readers": "Retail Fiscal Reader"}
        self.assertIn("a37bbf6b41838ace55125485e04a6cf6b6eda72e",
                      open(os.path.join(HERE, "..", "..", "manifest", "validate.py")).read(1000))
        self.assertEqual(sorted(C.POINT_TYPES), sorted([*point_dt.values(), "Retail Extension Log"]))


class AnswerCutShort(unittest.TestCase):
    """An answer cut short (``http.client.IncompleteRead``) is handled on the path a refused connection already takes."""

    def test_a_site_answer_cut_short_is_no_answer_never_a_crash(self):
        site = C.Site("https://shop.example", "k", "s")
        conn = mock.Mock()
        conn.getresponse.return_value.read.side_effect = http.client.IncompleteRead(b"")
        with mock.patch.object(site, "_conn", return_value=conn):
            status, body = site.get("/api/resource/Item")
        self.assertEqual(status, 0)
        self.assertIn("IncompleteRead", body["error"])
        conn.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
