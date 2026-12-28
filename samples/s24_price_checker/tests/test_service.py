"""S24's service: the kiosk's call answered only for a known shop and a switched-on kiosk, the shop read with the app's key
(the Kiosk record kept a minute), the shop's refusals turned into the kiosk's words, the page served with a strict
content policy, one shop or many (the app template's handshake), the function entry, and the three shop reads against a
stand-in shop over HTTP.

    python3 -m unittest discover -s samples/s24_price_checker/tests -p 'test_*.py'
"""

import contextlib
import http.client
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "service"), str(HERE)]
import app  # noqa: E402
import shops  # noqa: E402
from test_price import KIOSK, TODAY, details  # noqa: E402

CODE = "k3v9q0abcd"
ONE = {"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}


class Api:
    """A stand-in for the shop: kiosks by (url, code), items by scan text, prices by item; counts every read."""

    def __init__(self):
        self.kiosks = {("https://shop.example", CODE): dict(KIOSK)}
        self.items = {"4006381333931": {"barcode": "4006381333931", "item_code": "PEN-01", "uom": "Nos"}}
        self.prices = {"PEN-01": details(image="/files/pen.jpg")}
        self.calls, self.down, self.refuse = [], False, set()
        self.offers = {}          # item → the offer's words, or None: the key as a shop on 27.1.0 answers; no item, no key
        self.labels = {}          # a price-and-weight label → the item code it names (the site decodes it as the till does)

    def kiosk(self, url, key, prefix, code):
        self.calls.append(("kiosk", url, key, prefix, code))
        if self.down:
            raise app.ShopUnreadable("down")
        return self.kiosks.get((url, code))

    def check(self, url, key, text, args):
        self.calls.append(("check", url, key, text, args))
        if self.down:
            raise app.ShopUnreadable("down")
        hit = dict(self.items.get(text) or ({"item_code": self.labels[text], "label": {"price": 6.71, "qty": 0.559}}
                                            if text in self.labels else {}))
        if hit.get("item_code") in self.refuse:
            raise app.NotPriced("417")
        out = {"scan": hit, "price": dict(self.prices[hit["item_code"]], item_code=hit["item_code"]) if hit else None}
        return dict(out, offer=self.offers[hit["item_code"]]) if hit.get("item_code") in self.offers else out


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def body(kiosk=CODE, scan="4006381333931", shop=None, date="2026-10-15"):
    return json.dumps({"kiosk": kiosk, "scan": scan, "shop": shop, "date": date}).encode()


def one(api=None, clock=None, **conf):
    return app.Service(dict(ONE, **conf), api=api or Api(), clock=clock or Clock(), today=lambda: TODAY)


class OneShop(unittest.TestCase):
    def test_a_scan_is_priced_by_the_shop_with_the_apps_key(self):
        api = Api()
        code, out = one(api).price(body())
        self.assertEqual((code, out["status"], out["item"], out["price"], out["currency"]), (200, "found", "Blue pen", 10.0, "USD"))
        self.assertEqual(out["image"], "https://shop.example/files/pen.jpg")
        self.assertEqual([c[:3] for c in api.calls], [("kiosk", "https://shop.example", "k:s"),
                                                      ("check", "https://shop.example", "k:s")])
        self.assertEqual(api.calls[0][3], "PP PRC")
        self.assertEqual(api.calls[1][3], "4006381333931")
        args = api.calls[1][4]
        self.assertEqual((args["selling_price_list"], args["customer"], args["transaction_date"]),
                         ("Standard Selling", "Walk-in", "2026-10-15"))
        self.assertFalse({"item_code", "uom", "batch_no", "rate"} & set(args))   # the site's own scan supplies the item and its unit

    def test_on_a_site_with_the_price_check_one_call_prices_a_scale_label(self):
        api = Api()
        api.labels = {"2011010067113": "PEN-01"}        # a price-and-weight label the site decodes as the till does
        code, out = one(api).price(body(scan="2011010067113"))
        self.assertEqual((code, out["status"], out["item"], out["price"]), (200, "found", "Blue pen", 10.0))  # one unit, never the label's 6.71
        self.assertEqual([c[0] for c in api.calls], ["kiosk", "check"])
        args = api.calls[1][4]
        self.assertNotIn("item_code", args)
        self.assertNotIn("rate", args)
        self.assertEqual((args["selling_price_list"], args["customer"], args["qty"]), ("Standard Selling", "Walk-in", 1))
        self.assertEqual(one(api).price(body(scan="NO-SUCH"))[1]["status"], "not_found")
        api.refuse.add("PEN-01")
        self.assertEqual(one(api).price(body(scan="2011010067113"))[1]["status"], "not_on_sale")

    def test_the_offers_words_are_handed_on_and_the_price_is_never_touched(self):
        api = Api()
        plain = one(api).price(body())
        api.offers = {"PEN-01": "Buy 2, get 1 free"}
        code, out = one(api).price(body())
        self.assertEqual((code, out["offer"], out["price"]), (200, "Buy 2, get 1 free", 10.0))
        self.assertEqual({k: v for k, v in out.items() if k != "offer"}, plain[1])

    def test_no_offer_and_a_shop_that_does_not_say_answer_as_before(self):
        api = Api()
        unsaid = one(api).price(body())                              # an earlier release, or no right to read promotions
        self.assertNotIn("offer", unsaid[1])
        api.offers = {"PEN-01": None}
        self.assertEqual(one(api).price(body()), unsaid)

    def test_an_item_with_no_price_names_no_offer(self):
        api = Api()
        api.offers, api.prices["PEN-01"] = {"PEN-01": "Half price"}, details(price_list_rate=0)
        self.assertEqual(one(api).price(body())[1], app.price.refusal("no_price"))

    def test_the_prefix_names_the_record_type(self):
        api = Api()
        one(api, PRC_PREFIX="IVENDNEXT PRC").price(body())
        self.assertEqual(api.calls[0][3], "IVENDNEXT PRC")

    def test_nothing_found_is_said_in_plain_words(self):
        code, out = one().price(body(scan="NO-SUCH"))
        self.assertEqual((code, out["status"]), (200, "not_found"))

    def test_an_item_the_shop_refuses_to_price_is_not_on_sale(self):
        api = Api()
        api.refuse.add("PEN-01")
        self.assertEqual(one(api).price(body())[1]["status"], "not_on_sale")

    def test_an_unknown_or_switched_off_kiosk_is_not_set_up(self):
        api = Api()
        self.assertEqual(one(api).price(body(kiosk="zzzzzzzzzz")), (403, app.price.refusal("not_set_up")))
        api.kiosks[("https://shop.example", CODE)]["enabled"] = 0
        self.assertEqual(one(api).price(body()), (403, app.price.refusal("not_set_up")))
        self.assertNotIn("check", [c[0] for c in api.calls])          # the shop's items are never read for it

    def test_a_malformed_code_never_reaches_the_shop(self):
        api = Api()
        for bad in ("../x", "", None, "k3v9q0abc/"):
            self.assertEqual(one(api).price(body(kiosk=bad))[0], 403)
        self.assertEqual(api.calls, [])

    def test_a_bad_scan_or_body_is_refused_without_reading_the_shop(self):
        api = Api()
        svc = one(api)
        self.assertEqual(svc.price(body(scan=""))[0], 400)
        self.assertEqual(svc.price(b"not json")[0], 400)
        self.assertEqual(svc.price(b"[1]")[0], 400)
        self.assertEqual(api.calls, [])

    def test_the_shops_store_down_is_unavailable(self):
        class Down:
            def get(self, site):
                raise RuntimeError("store down")
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_prc"}, store=Down(), api=Api(), clock=Clock(), today=lambda: TODAY)
        self.assertEqual(svc.price(body(shop="shop.example")), (503, app.price.refusal("unavailable")))

    def test_the_shop_down_is_unavailable(self):
        api = Api()
        api.down = True
        self.assertEqual(one(api).price(body()), (503, app.price.refusal("unavailable")))

    def test_the_kiosk_record_is_kept_a_minute_so_switching_off_stops_it_within_a_minute(self):
        api, clock = Api(), Clock()
        svc = one(api, clock)
        self.assertEqual(svc.price(body())[0], 200)
        api.kiosks[("https://shop.example", CODE)]["enabled"] = 0
        clock.t += 59
        self.assertEqual(svc.price(body())[0], 200)
        self.assertEqual([c[0] for c in api.calls].count("kiosk"), 1)
        clock.t += 2
        self.assertEqual(svc.price(body())[0], 403)
        self.assertEqual([c[0] for c in api.calls].count("kiosk"), 2)

    def test_the_kiosks_date_reaches_the_pricer_only_within_a_day(self):
        api = Api()
        one(api).price(body(date="2026-10-16"))
        one(api).price(body(date="2027-01-01"))
        self.assertEqual([c[4]["transaction_date"] for c in api.calls if c[0] == "check"], ["2026-10-16", "2026-10-15"])


class Page(unittest.TestCase):
    def test_the_page_is_served_with_a_strict_content_policy_and_no_inline_script(self):
        code, data, h = one().handle("GET", "/", {}, None)
        self.assertEqual((code, h["Content-Type"].split(";")[0]), (200, "text/html"))
        html = data.decode()
        self.assertIn('<script src="kiosk.js" defer></script>', html)
        self.assertEqual(html.count("<script"), 1)
        self.assertNotIn("onclick", html)
        csp = h["Content-Security-Policy"]
        for part in ("default-src 'none'", "script-src 'self'", "connect-src 'self'", "frame-ancestors 'none'"):
            self.assertIn(part, csp)
        self.assertNotIn("unsafe", csp)
        self.assertEqual(h["Referrer-Policy"], "no-referrer")

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_no_offer_stays_on_the_page_for_the_next_item(self):
        pen = {"status": "found", "item": "Blue pen", "unit": "Nos", "currency": "USD", "price": 10.0, "image": None}
        ink = dict(pen, item="Ink")
        said = json.loads(subprocess.run(["node", str(HERE / "page_harness.js"), json.dumps(
            [dict(pen, offer="Buy 2, get 1 free"), dict(ink, offer=None), dict(pen, offer="Half price"), ink,
             dict(pen, offer="Half price"), app.price.refusal("not_found"), ink])],
            capture_output=True, text=True, timeout=60, check=True).stdout)
        self.assertEqual([(s["item"], s["offer"], s["before"], s["note"]) for s in said],
                         [("Blue pen", "Buy 2, get 1 free", True, False), ("Ink", "", False, True), ("Blue pen", "Half price", True, False),
                          ("Ink", "", False, True), ("Blue pen", "Half price", True, False), ("", "", False, False), ("Ink", "", False, True)])
        self.assertEqual([s["kept"] for s in said if s["item"] == "Ink"], ["", "", ""])
        self.assertIn("could not find", said[5]["message"])

    def test_every_price_says_offers_are_worked_out_at_the_till(self):
        html = one().handle("GET", "/", {}, None)[1].decode()
        i = html.index('id="price"')
        under = html[i:html.index("</section>", i)]
        self.assertIn(">Any offer is worked out at the till.<", under)
        self.assertIn(">The price above does not include the offer. The till works it out.<", under)
        self.assertIn('id="words" dir="auto"', under)                # the retailer's words, in their own direction

    def test_the_script_draws_with_text_only(self):
        js = (HERE.parent / "service" / "kiosk.js").read_text()
        self.assertNotIn("innerHTML", js)
        self.assertNotIn("eval(", js)
        self.assertIn("location.hash", js)                         # the shop and kiosk come from the fragment
        self.assertIn('fetch("/prc/price"', js)        # from the root: the page works at / and at /prc/ in an app of several

    def test_a_shop_on_plain_http_may_show_its_pictures_on_the_bench_only(self):
        csp = one(IVN_SHOP_URL="http://localhost:8110").csp()
        self.assertIn("img-src https: http://localhost:8110;", csp)
        self.assertIn("img-src https:;", one().csp())

    def test_other_paths(self):
        svc = one()
        self.assertEqual(svc.handle("GET", "/../app.py", {}, None)[0], 404)
        self.assertEqual(svc.handle("GET", "/health", {}, None)[0], 200)
        self.assertEqual(svc.handle("POST", "/ivendnext/connect", {}, b"{}")[0], 404)   # one shop: no handshake


class ManyShops(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = shops.FileStore(os.path.join(self.tmp.name, "shops.json"))
        self.api = Api()
        self.api.kiosks[("https://b.example.com", CODE)] = dict(KIOSK, currency="ZAR")
        self.svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_prc", "PRC_PREFIX": "IVENDNEXT PRC"}, store=self.store,
                               api=self.api, clock=Clock(), today=lambda: TODAY)

    def tearDown(self):
        self.tmp.cleanup()

    def connect(self, site, **secrets):
        self.store.put(site, {"site": site, "url": f"https://{site}", "secrets": secrets, "previous": {}})

    def test_a_shop_that_did_not_connect_is_not_set_up_and_is_not_read(self):
        self.assertEqual(self.svc.price(body(shop="a.example.com"))[0], 403)
        self.assertEqual(self.svc.price(body(shop="not a site"))[0], 403)
        self.assertEqual(self.api.calls, [])

    def test_a_shop_that_has_not_handed_over_its_user_key_is_not_set_up(self):
        self.connect("a.example.com", **{"ivendnext_prc:sub:x": "s"})
        self.assertEqual(self.svc.price(body(shop="a.example.com"))[0], 403)
        self.assertEqual(self.api.calls, [])

    def test_each_shop_is_read_at_its_own_address_with_its_own_key(self):
        self.connect("shop.example", **{"user:apps@a": "ka:sa"})
        self.connect("b.example.com", **{"user:apps@b": "kb:sb"})
        a, b = self.svc.price(body(shop="shop.example"))[1], self.svc.price(body(shop="B.Example.com"))[1]
        self.assertEqual((a["currency"], b["currency"]), ("USD", "ZAR"))
        self.assertEqual(b["image"], "https://b.example.com/files/pen.jpg")
        self.assertEqual({(c[1], c[2]) for c in self.api.calls},
                         {("https://shop.example", "ka:sa"), ("https://b.example.com", "kb:sb")})

    def test_the_sites_address_copied_from_a_browser_finds_the_same_shop(self):
        self.connect("shop.example", **{"user:apps@a": "ka:sa"})
        for named in ("https://shop.example", "https://Shop.Example/", "http://shop.example/app/kiosk", " shop.example/ ",
                      "shop.example?x=1", "shop.example#top"):
            self.assertEqual(self.svc.price(body(shop=named))[1]["status"], "found", named)
        self.assertEqual({c[1] for c in self.api.calls}, {"https://shop.example"})
        self.assertEqual(self.svc.price(body(shop="https://a.example.com"))[0], 403)   # still only a shop that connected

    def test_the_handshake_routes_are_the_templates(self):
        code, data, _ = self.svc.handle("POST", shops.CONNECT, {}, b"{}")
        self.assertEqual((code, json.loads(data)), (400, {"refused": "bad_request"}))


class Wire(unittest.TestCase):
    def test_the_web_server_and_the_function_answer_alike(self):
        srv = app.make_server(one(), 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            with urllib.request.urlopen(base + "/") as r:
                page = (r.status, r.headers["Content-Type"], r.headers["Content-Security-Policy"])
            req = urllib.request.Request(base + "/prc/price", data=body(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req) as r:
                over_wire = json.loads(r.read())
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(page[:2], (200, "text/html; charset=utf-8"))
        self.assertEqual(over_wire["status"], "found")
        app._KEPT["svc"] = one()
        try:
            got = app.lambda_handler({"httpMethod": "POST", "path": "/prc/price", "headers": {"content-type": "application/json"},
                                      "body": body().decode(), "isBase64Encoded": False})
            pg = app.lambda_handler({"httpMethod": "GET", "path": "/", "headers": {}, "body": ""})
        finally:
            app._KEPT.clear()
        self.assertEqual((got["statusCode"], json.loads(got["body"])), (200, over_wire))
        self.assertEqual((pg["statusCode"], pg["headers"]["Content-Type"], pg["headers"]["Content-Security-Policy"]),
                         (200, page[1], page[2]))


class FakeShop(BaseHTTPRequestHandler):
    """A stand-in for the shop's own API, answering as the shop does (bodies as read on the test bench)."""
    script, seen = {}, []

    def _go(self):
        n = int(self.headers.get("Content-Length") or 0)
        FakeShop.seen.append((self.command, self.path, self.headers.get("Authorization"), self.rfile.read(n) if n else b""))
        code, out = FakeShop.script.get(self.path.split("?")[0], (404, {"exc_type": "DoesNotExistError"}))
        data = json.dumps(out).encode()
        self.send_response(code)
        if code in (301, 302):
            self.send_header("Location", "http://%s:%d/steal" % self.server.server_address)   # the redirect comes back here
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = _go

    def log_message(self, *a):
        pass


class ShopApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeShop)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        FakeShop.script, FakeShop.seen = {}, []
        self.api = app.ShopApi()

    K = "/api/resource/PP%20PRC%20Kiosk/" + CODE

    def test_the_kiosk_is_read_with_the_apps_key(self):
        FakeShop.script = {self.K: (200, {"data": KIOSK})}
        self.assertEqual(self.api.kiosk(self.url, "k:s", "PP PRC", CODE), KIOSK)
        self.assertEqual(FakeShop.seen[0][:3], ("GET", self.K, "token k:s"))

    def test_a_404_naming_the_record_is_no_kiosk_in_any_words_the_shop_has_for_the_record_type(self):
        for name in ("PP PRC Kiosk", "Price-checker kiosk", "Terminal de precios"):       # the shop translates the record type's name
            FakeShop.script = {self.K: (404, {"exc_type": "DoesNotExistError", "_server_messages": json.dumps([json.dumps(
                {"message": f"{name} {CODE} not found"})])})}
            self.assertIsNone(self.api.kiosk(self.url, "k:s", "PP PRC", CODE), name)
        self.assertEqual(self.scan()[:2], (403, app.price.refusal("not_set_up")))

    def test_a_404_that_does_not_name_the_record_is_the_shop_refusing_never_no_kiosk(self):
        for code, out in ((404, {"exception": "DocType PP PRC Kiosk not found"}), (403, {"exc_type": "PermissionError"}),
                          (401, {"exc_type": "AuthenticationError"})):
            FakeShop.script = {self.K: (code, out)}
            with self.assertRaises(app.ShopRefused):
                self.api.kiosk(self.url, "k:s", "PP PRC", CODE)
        FakeShop.script = {self.K: (502, {})}
        with self.assertRaises(app.ShopUnreadable):
            self.api.kiosk(self.url, "k:s", "PP PRC", CODE)

    def test_the_price_check_is_one_whitelisted_call(self):
        FakeShop.script = {app.PRICE_CHECK: (200, {"message": {"scan": {"item_code": "PEN-01", "uom": "Nos"}, "price": details()}})}
        both = self.api.check(self.url, "k:s", "4006381333931", {"qty": 1})
        self.assertEqual((both["scan"]["item_code"], both["price"]["price_list_rate"]), ("PEN-01", 10.0))
        (m, p, a, b), = FakeShop.seen
        self.assertEqual((m, p, a, json.loads(b)), ("POST", app.PRICE_CHECK, "token k:s",
                                                    {"search_value": "4006381333931", "args": {"qty": 1}, "with_offer": 1}))

    def test_the_shops_refusals(self):
        FakeShop.script = {app.PRICE_CHECK: (417, {"exc_type": "ValidationError"})}
        with self.assertRaises(app.NotPriced):                       # the shop will not price what it found
            self.api.check(self.url, "k:s", "OLD", {"qty": 1})
        for codes, meant in (((401, 403, 404), "ShopRefused"),       # the store's to put right
                             ((429, 500, 502, 503), "ShopUnreadable")):        # never "not on sale", never the store's fault
            for code in codes:
                FakeShop.script = {app.PRICE_CHECK: (code, {})}
                with self.assertRaises(getattr(app, meant)):
                    self.api.check(self.url, "k:s", "x", {"qty": 1})

    def scan(self, url=None):
        """One scan through the service's own entry against this stand-in: (its status, its answer, its log line)."""
        svc, out = app.Service({"IVN_SHOP_URL": url or self.url, "IVN_SHOP_KEY": "k:s"}, today=lambda: TODAY), io.StringIO()
        with contextlib.redirect_stdout(out):
            code, data, _ = app.handle(svc, "POST", "/prc/price", {}, body())
        line = json.loads(out.getvalue())
        self.assertEqual({k: line[k] for k in ("route", "status")}, {"route": "/prc/price", "status": code})
        return code, json.loads(data), line

    def test_a_shop_that_refuses_is_a_store_to_set_up_and_the_log_names_its_code(self):
        for code in (401, 403, 404):
            for script in ({self.K: (code, {})},                                                  # refused at the kiosk
                           {self.K: (200, {"data": KIOSK}), app.PRICE_CHECK: (code, {})}):        # refused at the price
                FakeShop.script = script
                got, said, line = self.scan()
                self.assertEqual((got, said["status"], line.get("site")), (403, "refused", code))
                self.assertIn("not set up for price checks", said["message"])

    def test_a_shop_that_is_down_is_unavailable_and_the_log_names_its_code_if_it_gave_one(self):
        FakeShop.script = {self.K: (502, {})}
        got, said, line = self.scan()
        self.assertEqual((got, said, line.get("site")), (503, app.price.refusal("unavailable"), 502))
        got, said, line = self.scan("http://127.0.0.1:9")            # nobody answers; and the code of the call before is gone
        self.assertEqual((got, said), (503, app.price.refusal("unavailable")))
        self.assertNotIn("site", line)

    def test_a_good_scan_logs_no_code_of_the_shop(self):
        FakeShop.script = {self.K: (200, {"data": KIOSK}),
                           app.PRICE_CHECK: (200, {"message": {"scan": {"item_code": "PEN-01"}, "price": details()}})}
        got, said, line = self.scan()
        self.assertEqual((got, said["status"], said["price"], "site" in line), (200, "found", 10.0, False))

    def test_never_a_rate(self):
        with self.assertRaises(ValueError):
            self.api.check(self.url, "k:s", "x", {"qty": 1, "rate": 1})
        self.assertEqual(FakeShop.seen, [])

    def test_a_redirect_is_not_followed(self):
        FakeShop.script = {self.K: (302, {})}
        with self.assertRaises(app.ShopUnreadable):
            self.api.kiosk(self.url, "k:s", "PP PRC", CODE)
        self.assertEqual([s[1] for s in FakeShop.seen], [self.K])        # never a second call, with the key, elsewhere

    def test_a_shop_that_does_not_answer_is_unreadable(self):
        with self.assertRaises(app.ShopUnreadable):
            self.api.check("http://127.0.0.1:9", "k:s", "x", {"qty": 1})


def cut_answer(*args, **kwargs):
    """What ``urlopen`` / ``opener.open`` give back when the answer starts and the connection closes before its end: reading it
    raises ``http.client.IncompleteRead``, an ``HTTPException`` that is not an ``OSError``."""
    class Answer:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self, *n):
            raise http.client.IncompleteRead(b"")
    return Answer()


class AnswerCutShort(unittest.TestCase):
    """An answer cut short (``http.client.IncompleteRead``) is handled on the path a refused connection already takes."""

    def test_an_error_answer_cut_short_still_says_what_its_code_means(self):
        for code, meant in ((502, app.ShopUnreadable), (403, app.ShopRefused), (404, app.ShopRefused)):
            err = urllib.error.HTTPError("https://shop.example", code, "", {}, None)
            with mock.patch.object(err, "read", side_effect=http.client.IncompleteRead(b"")), mock.patch.object(err, "close"), \
                    mock.patch.object(app, "_call", side_effect=err), self.assertRaises(meant):
                app.ShopApi().kiosk("https://shop.example", "k:s", "PP PRC", CODE)

    def test_a_shop_answer_cut_short_is_the_shop_unreadable_never_a_crash(self):
        with mock.patch.object(app.urllib.request, "build_opener", return_value=mock.Mock(open=cut_answer)):
            with self.assertRaises(app.ShopUnreadable) as e:
                app._call("https://shop.example", "k:s", "/api/resource/Item")
        self.assertIn("IncompleteRead", str(e.exception))


if __name__ == "__main__":
    unittest.main()
