"""One service, many retailers (the app template's handshake): each call checked with its own site's secret, read with that site's own key, and nothing of one
retailer's reached by another's name, key or link."""

import json
import os
import tempfile
import unittest

import standin  # noqa: I001
import app
import retailer
import shops
import stc
from standin import World, campaign

APP, A, B, C = "ivendnext_stc", "a.example.com", "b.example.com", "c.example.com"


class ManyRetailersTest(unittest.TestCase):
    def setUp(self):
        stc.use_prefix("IVENDNEXT STC")
        self.store = shops.FileStore(os.path.join(tempfile.mkdtemp(), "shops.json"))
        for site in (A, B, C):
            self.store.put(site, {"site": site, "url": f"https://{site}", "secrets": {
                f"{APP}:sub:check": f"check {site}", f"{APP}:sub:earn": f"earn {site}", f"{APP}:sub:look": f"look {site}", f"{APP}:{APP}_card": f"key {site}", **({"user:x": f"k:{site}"} if site != C else {})}})
        self.worlds = {A: World(), B: World(campaign(giving=0))}
        self.worlds[A].sale(180)
        worlds, self.keys = self.worlds, []
        test = self

        class Door(retailer.Site):
            def _call(self, path, timeout, query=None, body=None):
                test.keys.append((self.url, self.key))
                return worlds[self.url[8:]].answer(path, query, body)
        svc = app.Service({"IVN_LIBRARY_APP": APP, "STC_PREFIX": "IVENDNEXT STC", "STC_PAGE_URL": standin.PAGE}, store=self.store, site=Door,
                          now=lambda: standin.NOW, clock=lambda: 0)
        for w in self.worlds.values():
            w.svc, w.at = svc, [standin.NOW]
        self.svc = svc

    def tearDown(self):
        stc.use_prefix("PP STC")

    def ask(self, site, secret_of=None, coupon="HALF6"):
        body = {"point": "check/1", "context": {"v": 1, "stage": "sale", "sale_ref": "s", "coupon_codes": [coupon], "customer": "C-1", "customer_group": "Retail", "company": standin.CO,
                                                "pos_profile": standin.TILL, "currency_exponent": 2}}
        return self.worlds[A].post("check", body, secret=f"check {secret_of or site}", headers={shops.SITE_HEADER: site})

    def test_each_site_reads_its_own_and_no_others(self):
        self.assertEqual(self.ask(A), (200, {"verdict": "allow"}))
        self.assertEqual(self.ask(B)[1]["verdict"], "refuse")                       # its own campaign is paused, though A's list of campaigns is still kept
        self.assertEqual(self.ask(A), (200, {"verdict": "allow"}))
        self.assertEqual(set(self.keys), {(f"https://{A}", f"k:{A}"), (f"https://{B}", f"k:{B}")})
        self.assertEqual((len(self.worlds[A].cards), self.worlds[B].cards), (1, []))

    def test_another_sites_secret_and_a_site_we_do_not_know(self):
        self.assertEqual((self.ask(B, secret_of=A)[0], self.ask("d.example.com", secret_of=A)[0], self.keys), (401, 401, []))

    def look(self, site, secret):
        body = {"point": "desk_action/1", "context": {"records": [{"name": "Spring stamps"}]}}
        self.worlds[A].looking = True
        return self.worlds[A].post("look", body, secret=secret, headers={shops.SITE_HEADER: site})

    def test_the_button_has_a_secret_of_its_own(self):
        self.assertEqual((self.look(A, f"look {A}")[0], self.look(A, f"check {A}")[0], self.look(B, f"look {A}")[0]), (200, 401, 401))
        self.assertEqual(self.look(C, f"look {C}")[1]["message"]["body"], app.NOT_SET_UP)                  # its key has not reached the app yet

    def test_a_link_opens_its_own_card_alone(self):
        self.ask(A)
        link = self.worlds[A].cards[0]["page_link"]
        self.assertEqual(self.worlds[A].open(link)[1]["held"], 9)
        n = len(self.keys)
        self.assertEqual(self.worlds[A].open(link, s=B), (404, {"state": "unknown"}))
        self.assertEqual(len(self.keys), n)

    def test_the_key_and_earn_have_secrets_of_their_own(self):
        w = self.worlds[A]
        body = {"app": APP, "key": f"{APP}_card", "context": {"customer": "C-1", "company": standin.CO, "pos_profile": standin.TILL}}
        self.assertEqual(w.post("card", body, secret=f"check {A}", headers={shops.SITE_HEADER: A})[0], 401)
        self.assertIn("holds 9 stamps", w.post("card", body, secret=f"key {A}", headers={shops.SITE_HEADER: A})[1]["message"]["body"])
        self.assertEqual(self.worlds[A].open(w.cards[0]["page_link"])[0], 200)         # signed with the check's secret, whichever call wrote it

    def test_before_the_sites_key_arrives(self):
        self.assertEqual(self.ask(C)[0], 503)                                          # nothing was judged: the retailer's down answer applies
        w = self.worlds[A]
        said = w.post("card", {"context": {"customer": "C-1"}}, secret=f"key {C}", headers={shops.SITE_HEADER: C})[1]["message"]["body"]
        self.assertIn("Connect again", said)
        self.assertEqual(w.post("earn", {"point": "earn/1", "context": {"customer": "C-1"}}, secret=f"earn {C}", headers={shops.SITE_HEADER: C}), (200, {"verdict": "none"}))

    def test_as_a_function(self):
        app._KEPT["svc"] = self.svc
        try:
            out = app.lambda_handler({"httpMethod": "GET", "path": "/health", "headers": {}, "body": ""})
            self.assertEqual((out["statusCode"], json.loads(out["body"])), (200, {"ok": 1}))
            self.assertIn("text/html", app.lambda_handler({"httpMethod": "GET", "path": "/", "headers": {}, "body": ""})["headers"]["Content-Type"])
        finally:
            app._KEPT.clear()


if __name__ == "__main__":
    unittest.main()
