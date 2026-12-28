"""The tests of the test call at a point that reads the site, one set for every sample that has such a point (``testcall.answer``'s ``read``): a real
web server stands in for the site, so the key, the refusals and the reads are the service's own.

    class TestCall(ReadingPoint, unittest.TestCase):
        ROUTES = {"/pmr/check": ("methods", CHECK)}                             # route: (the point's key, its secret)
        READS = {"/pmr/check": {"PP PMR Rule", "Customer Group"}}               # route: the record types a test there reads
        def make(self, url): return app.Service({**ONE, "IVN_SHOP_URL": url})   # one shop, its real reads
"""
import base64
import contextlib
import hashlib
import hmac
import io
import json
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class StandIn:
    """A site that holds no records but those of ``data`` ({record type: its rows, or its one record}); ``code``: the status a record type answers
    (``"*"``: every one)."""

    def __init__(self, data: dict):
        self.data, self.code, self.asked, site = data, {}, [], self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _any(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                at = [urllib.parse.unquote(x) for x in urllib.parse.urlsplit(self.path).path.strip("/").split("/")]     # api, resource, type, record
                site.asked.append((self.command, at[2]))
                code = site.code.get(at[2], site.code.get("*", 200))
                body = json.dumps({"data": site.data.get(at[2], {"name": at[3]} if len(at) > 3 else [])} if code == 200 else {}).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            do_GET = do_POST = do_PUT = do_DELETE = _any

            def log_message(self, *a):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class ReadingPoint:
    BAD = b"not a call"          # a body the point's handler refuses: a real call with it is never answered 200
    DATA = {}                    # what the stand-in site holds, where an empty list is not enough

    def setUp(self):
        self.site = StandIn(self.DATA)
        self.addCleanup(self.site.close)
        self.svc = self.make(self.site.url)

    def warm(self):
        """What a sale just before would have kept."""

    @staticmethod
    def no_key(caller: tuple) -> tuple:
        """``Service.caller``'s answer for a site that has handed over no key yet."""
        return (*caller[:-1], None)

    def forget_key(self):
        """The service as it is before the site has handed over a key; a sample whose service has no ``caller`` says its own."""
        real = self.svc.caller
        self.svc.caller = lambda *a: self.no_key(real(*a))

    def call(self, path, secret, raw=BAD, test=True):
        ts = str(int(time.time()))
        sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        h = {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig, **({"X-iVendNext-Test": "1"} if test else {})}
        with contextlib.redirect_stderr(io.StringIO()):
            return self.svc.handle("POST", path, h, raw)

    def every_route(self):
        for path, (key, secret) in self.ROUTES.items():
            self.site.asked.clear()
            yield path, key, secret

    def not_connected(self, path, secret, why=""):
        status, out = self.call(path, secret)
        self.assertEqual((status, out.get("error", "").split(":")[0]), (403, "not connected"), f"{path} {why}")

    def test_a_signed_test_call_makes_the_points_reads_and_never_runs_its_handler(self):
        self.assertEqual(set(self.ROUTES), set(self.READS))
        for path, key, secret in self.every_route():
            self.assertNotEqual(self.call(path, secret, test=False)[0], 200)            # the handler ran, and refused
            self.site.asked.clear()
            self.assertEqual(self.call(path, secret), (200, {"test": "ok", "point": key}), path)      # it did not run
            self.assertEqual({kind for _, kind in self.site.asked}, self.READS[path], path)
            self.assertEqual({verb for verb, _ in self.site.asked}, {"GET"})            # nothing is written

    def test_a_key_the_site_refuses_is_said(self):
        self.warm()
        self.site.code["*"] = 401
        for path, _, secret in self.every_route():
            self.not_connected(path, secret)

    def test_each_right_taken_away_is_said(self):
        self.warm()
        for path, _, secret in self.every_route():
            for kind in sorted(self.READS[path]):
                self.site.code = {kind: 403}
                self.not_connected(path, secret, kind)

    def test_a_site_that_has_handed_over_no_key_is_said(self):
        self.forget_key()
        for path, _, secret in self.every_route():
            self.not_connected(path, secret)
            self.assertEqual(self.site.asked, [])

    def test_a_site_that_is_down_is_never_called_not_connected(self):
        self.site.code["*"] = 500
        for path, _, secret in self.every_route():
            self.assertEqual(self.call(path, secret), (503, {"error": "the site cannot be read"}))

    def test_a_mis_signed_test_call_gets_the_real_refusal(self):
        for path, _, _secret in self.every_route():
            real = self.call(path, "not-the-secret", test=False)
            self.assertEqual(real[0], 401)
            self.assertEqual(self.call(path, "not-the-secret"), real)
            self.assertEqual(self.site.asked, [])

    def test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404(self):
        path, (_, secret) = next(iter(self.ROUTES.items()))
        for wrong in ("/point/nothing", path + "/extra", path.rsplit("/", 1)[0] + "/nothing"):
            with self.subTest(wrong):
                self.assertEqual(self.call(wrong, secret)[0], 404)
