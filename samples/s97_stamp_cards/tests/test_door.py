"""S97's own door over real connections: they are kept open for one call of the till, one the site closed is opened again in the time that is left, and a save
that is sent twice changes nothing."""

import json
import socket
import threading
import time
import unittest
import urllib.parse
import warnings
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import standin  # noqa: I001
import app
import retailer
import stc
from standin import World


class DoorTest(unittest.TestCase):
    def setUp(self):
        warnings.simplefilter("ignore", ResourceWarning)        # a Site's connections close with it, when its call is answered
        self.w, self.asked, self.paths, self.lines, self.cut, self.lock = World(), [], [], [], None, threading.Lock()
        self.w.sale(180)
        test = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self):
                super().setup()
                test.lines.append(self)
                self.nth = 0

            def _any(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                at = urllib.parse.urlsplit(self.path)
                q = dict(urllib.parse.parse_qsl(at.query))
                test.paths.append((at.path, self.headers.get("User-Agent")))
                q["limit_page_length"] = int(q.get("limit_page_length") or 0)
                self.nth += 1
                with test.lock:
                    test.asked.append((self.command, urllib.parse.unquote(at.path).rsplit("/", 1)[-1]))
                    cut = test.cut(self) if test.cut else ""
                    if cut == "before":                     # the site closes the connection as the call arrives
                        return self.hang_up()
                    try:
                        code, out = 200, test.w.answer(at.path, q, json.loads(raw) if raw else None)
                    except retailer.SiteError as e:
                        code, out = e.code, {"exc_type": e.kind, "exception": "words"}
                    if cut == "after":                      # it does what was asked, and closes before it answers
                        return self.hang_up()
                body = json.dumps(out).encode() if cut != "words" else b"<html>Bad Gateway</html>"
                self.send_response(code)
                self.send_header("Content-Length", str(len(body) + (9 if cut == "short" else 0)))
                if cut == "last":
                    self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)
                if cut == "short":                          # half an answer
                    self.hang_up()
            do_GET = do_POST = _any

            def hang_up(self):
                self.close_connection = True
                self.connection.shutdown(socket.SHUT_RDWR)

            def log_message(self, *a):
                pass

        class Server(ThreadingHTTPServer):
            daemon_threads = True

        self.server = Server(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.site = retailer.Site(self.url, "k:s")

    def service(self):
        self.w.at = [standin.NOW]
        self.w.svc = app.Service({"IVN_SHOP_URL": self.url, "IVN_SHOP_KEY": "k:s", "STC_PAGE_URL": standin.PAGE,
                                  **{f"IVN_{'KEY' if k == 'card' else k.upper()}_SECRET": v for k, v in standin.SECRETS.items()}}, now=lambda: self.w.at[0])

    @staticmethod
    def left():
        return 2.0

    def test_reads_and_saves_of_one_call_share_a_connection(self):
        self.site.campaigns(self.left)
        self.site.new_card({"card_number": "N1", "campaign": "Spring stamps", "customer": "C-1"}, self.left)
        self.assertEqual(self.site.card("N1", self.left)["customer"], "C-1")
        self.assertEqual((len(self.asked), len(self.lines)), (3, 1))
        retailer.Site(self.url, "k:s").campaigns(self.left)                 # another call of the till has its own
        self.assertEqual(len(self.lines), 2)

    def test_a_whole_check_on_a_bench_opens_no_more_than_it_reads_side_by_side(self):
        self.service()
        self.assertEqual(self.w.ask("HALF6"), "allow")
        self.assertGreater(len(self.asked), 9)
        self.assertLessEqual(len(self.lines), app.READERS)

    def test_a_connection_the_site_closed_is_opened_again_once(self):
        for closes, asks in (((2,), 3), ((2, 1), 3)):
            self.asked.clear()
            nth, site = iter(closes), retailer.Site(self.url, "k:s")
            self.cut = None
            site.campaigns(self.left)
            want = [next(nth)]

            def cut(line, want=want, nth=nth):
                if line.nth == want[0]:
                    want[0] = next(nth, 0)
                    return "before"
                return ""
            self.cut = cut
            if len(closes) == 1:
                self.assertEqual(len(site.campaigns(self.left)), 3)         # a row for each step of the one campaign
            else:
                with self.assertRaises(retailer.SiteError):                 # the new one was closed too: said, not asked for ever
                    site.campaigns(self.left)
            self.assertEqual(len(self.asked), asks)

    def test_a_new_connection_that_fails_is_not_asked_again(self):
        self.cut = lambda line: "before"
        with self.assertRaises(retailer.SiteError):
            self.site.campaigns(self.left)
        self.assertEqual(len(self.asked), 1)

    def test_a_hold_that_was_saved_when_the_connection_closed_is_one_hold(self):
        """The save did its work and its answer never came: sent again it finds the card changed, reads this sale's own hold, and lets the reward through."""
        self.service()
        self.assertEqual(self.w.ask("HALF6", sale="first"), "allow")        # the card is made
        self.w.at[0] += stc.HOLD_S + 1
        once = []

        def cut(line):
            if line.command == "POST" and line.nth > 1 and not once:
                once.append(1)
                return "after"
            return ""
        self.cut = cut
        self.assertEqual(self.w.ask("HALF6", sale="second"), "allow")
        self.assertEqual(once, [1])
        self.assertEqual([(r["sale"], r["stamps"]) for r in json.loads(self.w.card()["in_use"])], [("second", 6)])
        self.cut = None
        self.assertIn("being used", self.w.ask("HALF6", sale="third", terminal="Counter 2"))

    def test_a_first_card_that_was_saved_when_the_connection_closed_is_one_card(self):
        self.service()
        once = []

        def cut(line):
            if line.command == "POST" and line.nth > 1 and not once:
                once.append(1)
                return "after"
            return ""
        self.cut = cut
        self.assertEqual(self.w.ask("HALF6"), "allow")
        self.assertEqual((once, len(self.w.cards), len(json.loads(self.w.card()["in_use"]))), ([1], 1, 1))

    def test_a_slow_site_is_not_asked_again_and_the_second_try_has_only_the_time_left(self):
        gave, kept = [], []

        class Line:
            def __init__(self, host, timeout):
                gave.append(timeout)
                self.sock = self

            def settimeout(self, s):
                kept.append(s)

            def request(self, *a, **k):
                time.sleep(0.2)
                raise self.why

            def close(self):
                pass
        real = retailer.http.client.HTTPConnection
        retailer.http.client.HTTPConnection = Line
        self.addCleanup(setattr, retailer.http.client, "HTTPConnection", real)
        for why, tries in ((TimeoutError(), 0), (ConnectionResetError(), 1)):
            Line.why = why
            gave.clear()
            site = retailer.Site("http://x", "k:s")
            site._idle.append(Line.__new__(Line))
            site._idle[0].sock = site._idle[0]
            with self.assertRaises(retailer.SiteError):
                site.campaigns(lambda: 1.0)
            self.assertEqual(len(gave), tries)
        self.assertLessEqual(gave[0], 0.81)
        self.assertEqual(kept, [1.0, 1.0])                                  # a kept connection waits this read's time, not the first one's

    def test_the_first_read_of_a_far_site_opens_the_others_beside_it(self):
        made, tried, lock = [], [], threading.Condition()

        class Line:
            def __init__(self, host, timeout, context):
                self.sock, self.asks = self, 0
                made.append(self)

            def settimeout(self, s):
                pass

            def connect(self):
                with lock:
                    tried.append(self)
                    lock.notify_all()
                    if len(tried) == 1:
                        raise OSError                                       # one that cannot be opened costs nothing

            def request(self, *a, **k):
                self.asks += 1

            def getresponse(self):
                with lock:                                                  # the site is far: the others are open before it answers
                    lock.wait_for(lambda: len(tried) == retailer.AHEAD, 5)
                return type("R", (), {"status": 200, "will_close": False, "read": lambda s: b'{"data": []}'})()

            def close(self):
                pass
        real = retailer.http.client.HTTPSConnection
        retailer.http.client.HTTPSConnection = Line
        self.addCleanup(setattr, retailer.http.client, "HTTPSConnection", real)
        site = retailer.Site("https://far.example", "k:s")
        for nth in (1, 2):                                                  # opened once, whatever else is read
            site.campaigns(self.left)
            for _ in range(500):                                            # each is kept a moment after it opened
                if len(site._idle) == retailer.AHEAD:
                    break
                time.sleep(0.01)
            self.assertEqual(len(site._idle), retailer.AHEAD)               # the first read's own, and all but the one that failed
            self.assertEqual((len(made), len(tried), sum(x.asks for x in made)), (1 + retailer.AHEAD, retailer.AHEAD, nth))
        self.assertFalse(tried[0] in site._idle)

    def test_a_connection_the_site_ends_is_not_kept(self):
        self.cut = lambda line: "last"
        self.site.campaigns(self.left)
        self.site.campaigns(self.left)
        self.assertEqual((len(self.asked), len(self.lines)), (2, 2))

    def test_a_refusal_says_its_kind_and_a_redirect_is_one(self):
        self.w.down = (417, "ValidationError")
        with self.assertRaises(retailer.SiteError) as e:
            self.site.campaigns(self.left)
        self.assertEqual((e.exception.code, e.exception.kind, str(e.exception)), (417, "ValidationError", "PP%20STC%20Campaign -> HTTP 417"))
        self.w.down = (302, "")
        with self.assertRaises(retailer.SiteError) as e:                    # a key never travels to another host
            self.site.campaigns(self.left)
        self.assertEqual((e.exception.code, len(self.asked)), (302, 2))
        self.w.down = None
        self.assertEqual((len(self.site.campaigns(self.left)), len(self.lines)), (3, 1))

    def test_an_answer_that_is_not_ours_to_read_is_a_site_that_cannot_be_read(self):
        """A web server's own page while the site is updated, a page where data should be, and half an answer: none is judged, and none stops the service."""
        for down, cut, code in (((502, ""), "words", 502), (None, "words", None), (None, "short", None)):
            self.w.down, self.cut, site = down, None, retailer.Site(self.url, "k:s")
            self.cut = lambda line, cut=cut: cut
            with self.assertRaises(retailer.SiteError) as e:
                site.campaigns(self.left)
            self.assertEqual(e.exception.code, code)

    def test_a_site_under_a_path_is_asked_there(self):
        self.cut = lambda line: "before"
        with self.assertRaises(retailer.SiteError):
            retailer.Site(self.url + "/uk/", "k:s").campaign("Spring stamps", self.left)
        self.assertEqual(self.paths, [("/uk/api/resource/PP%20STC%20Campaign/Spring%20stamps", "stamp-cards")])


if __name__ == "__main__":
    unittest.main()
