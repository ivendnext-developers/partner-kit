"""A site's address that keeps its connections open for one call (``service/keepopen.py``), against a real web server.

    python3 -m unittest discover -s tools/app_template/tests -p 'test_keepopen.py' -v
"""
import pathlib
import socket
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / "service")]
import keepopen  # noqa: E402


class KeepOpen(unittest.TestCase):
    def setUp(self):
        self.lines, self.asked, self.cut, test = [], [], lambda line: "", self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self):
                super().setup()
                self.nth = 0
                test.lines.append(self)

            def _any(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self.nth += 1
                test.asked.append((self.command, self.path, self.headers.get("Authorization"), self.headers.get("User-Agent"), body))
                cut = test.cut(self)
                if cut == "closed":                         # the site closes the connection as the call arrives
                    self.close_connection = True
                    return self.connection.shutdown(socket.SHUT_RDWR)
                if cut == "slow":
                    threading.Event().wait(0.4)
                self.send_response(302 if cut == "elsewhere" else 200)
                if cut == "elsewhere":
                    self.send_header("Location", "/elsewhere")
                if cut == "last":
                    self.send_header("Connection", "close")
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"ok")
            do_GET = do_POST = _any

            def log_message(self, *a):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads, self.server.handle_error = True, lambda *a: None        # a caller that stopped waiting
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.site = keepopen.Site(self.url + "/")

    def send(self, url=None, method="GET", timeout=2.0, **k):
        return keepopen.send(url or self.site, method, "/api/x?y=1", {"Authorization": "token k:s"}, timeout=timeout, **k)

    def test_it_is_the_address(self):
        self.assertEqual((self.site, hash(self.site), f"{self.site}/a"), (self.url, hash(self.url), self.url + "/a"))

    def test_the_calls_of_one_site_share_a_connection_and_another_has_its_own(self):
        for _ in range(3):
            self.assertEqual(self.send(), (200, b"ok"))
        self.assertEqual(self.asked[0], ("GET", "/api/x?y=1", "token k:s", "ivendnext-app", b""))
        self.assertEqual(len(self.lines), 1)
        self.send(keepopen.Site(self.url))
        self.assertEqual(len(self.lines), 2)

    def test_a_plain_address_is_one_connection_a_call(self):
        self.send(self.url)
        self.send(self.url)
        self.assertEqual(len(self.lines), 2)

    def test_calls_side_by_side_have_a_connection_each(self):
        self.cut = lambda line: "slow"
        calls = [threading.Thread(target=self.send) for _ in range(3)]
        [c.start() for c in calls]
        [c.join() for c in calls]
        self.assertEqual((len(self.lines), len(self.site.idle)), (3, 3))

    def test_one_the_site_ends_is_not_kept(self):
        self.cut = lambda line: "last"
        self.send()
        self.assertEqual(self.site.idle, [])

    def test_a_kept_connection_the_site_closed_is_opened_again_once(self):
        self.send()
        self.cut = lambda line: "closed" if line.nth == 2 else ""
        self.assertEqual(self.send(), (200, b"ok"))
        self.assertEqual((len(self.asked), len(self.lines)), (3, 2))

    def test_a_new_connection_that_is_closed_too_is_said_not_asked_for_ever(self):
        self.send()
        self.cut = lambda line: "closed"
        with self.assertRaises(ConnectionError):
            self.send()
        self.assertEqual(len(self.asked), 3)

    def test_a_site_that_closes_without_a_word_is_met_once_in_a_call(self):
        """It ends every connection after its answer and does not say so: a save after the first surprise goes on a new one."""
        self.cut = lambda line: "closed" if line.nth > 1 else ""
        self.send()
        self.send()
        self.assertEqual(self.site.idle, [])
        self.assertEqual(self.send(method="POST", body=b"{}", again=False), (200, b"ok"))
        self.assertEqual([a[0] for a in self.asked], ["GET", "GET", "GET", "POST"])

    def test_a_call_that_must_not_be_sent_twice_is_not(self):
        self.send()
        self.cut = lambda line: "closed"
        with self.assertRaises(ConnectionError):
            self.send(method="POST", body=b"{}", again=False)
        self.assertEqual([a[0] for a in self.asked], ["GET", "POST"])

    def test_a_slow_site_is_not_asked_again_and_a_kept_connection_waits_this_calls_time(self):
        self.send(timeout=5.0)
        self.cut = lambda line: "slow"
        with self.assertRaises(TimeoutError):
            self.send(timeout=0.1)
        self.assertEqual(len(self.asked), 2)

    def test_a_redirect_is_an_answer_and_the_key_goes_nowhere(self):
        self.cut = lambda line: "elsewhere"
        self.assertEqual(self.send()[0], 302)
        self.assertEqual(len(self.asked), 1)

    def test_nobody_listening(self):
        with self.assertRaises(keepopen.ERRORS):
            self.send("http://127.0.0.1:9", timeout=0.5)


if __name__ == "__main__":
    unittest.main()
