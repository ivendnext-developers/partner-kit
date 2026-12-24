"""S92's rules and its two signatures, each judged by something else: the ``openssl`` command reads the signatures, and the
cards are read back key by key.

    python3 -m unittest discover -s samples/s92_loyalty_wallet_card/tests -p 'test_*.py'
"""

import base64
import datetime
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
from standin import KEYS, LOGO, SAMPLE, details, wallets, wlc  # noqa: E402

import signing  # noqa: E402


def b64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class NumberTest(unittest.TestCase):
    def test_a_number_can_be_no_barcode_and_reads_one_way(self):
        drawn = {wlc.new_number() for _ in range(3000)}
        self.assertEqual(len(drawn), 3000)
        for n in drawn:
            self.assertRegex(n, r"^WC[A-Z2-9]{16}$")
            self.assertFalse(set(n[2:]) & set("01OIL"))
        self.assertEqual({c for n in drawn for c in n[2:]}, set(wlc.LETTERS))       # every letter is used

    def test_a_link_is_the_retailers_own_for_30_days(self):
        n, now = wlc.new_number(), 1_800_000_000
        link = wlc.link_of("https://cards.example/", "shop.example.com:8210", n, b"k", now)
        self.assertTrue(link.startswith("https://cards.example/#s=shop.example.com%3A8210&t=" + n + "."))
        token = link.partition("&t=")[2]
        self.assertEqual(wlc.number_of("shop.example.com:8210", token, [b"new", b"k"], now + 30 * 86400), n)
        self.assertIsNone(wlc.number_of("shop.example.com:8210", token, [b"k"], now + 30 * 86400 + 1))
        self.assertIsNone(wlc.number_of("shop.example.com", token, [b"k"], now))
        self.assertIsNone(wlc.number_of("shop.example.com:8210", token, [], now))


class SignatureTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def put(self, name: str, data) -> str:
        path = os.path.join(self.dir, name)
        with open(path, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode())
        return path

    def test_openssl_reads_the_card_files_signature_and_a_changed_file_fails(self):
        setup = wlc.SetUp(details(), time.time())
        self.assertEqual(setup.fix, "")
        z = zipfile.ZipFile(io.BytesIO(wallets.card_file(setup, "WC" + "A" * 16, LOGO, time.time())))
        sig, body, ca = self.put("s", z.read("signature")), self.put("m", z.read("manifest.json")), self.put("ca", KEYS["aca.pem"])

        def verify(content):
            return subprocess.run(["openssl", "cms", "-verify", "-binary", "-inform", "DER", "-in", sig, "-content", content, "-CAfile", ca,
                                   "-purpose", "any"], capture_output=True).returncode
        self.assertEqual(verify(body), 0)
        self.assertNotEqual(verify(self.put("m2", z.read("manifest.json") + b" ")), 0)
        shown = subprocess.run(["openssl", "cms", "-cmsout", "-print", "-inform", "DER", "-in", sig], capture_output=True, text=True).stdout
        self.assertIn("signingTime", shown)
        self.assertEqual(shown.count("serialNumber:"), 3)                # the retailer's, Apple's own, and the signer's
        said = json.loads(z.read("manifest.json"))
        files = set(z.namelist()) - {"manifest.json", "signature"}
        self.assertEqual(said, {n: hashlib.sha1(z.read(n)).hexdigest() for n in files})
        self.assertEqual(files, {"pass.json", "icon.png", "icon@2x.png", "icon@3x.png", "logo.png"})
        self.assertEqual(z.read("logo.png"), LOGO)

    def test_openssl_reads_the_google_links_signature(self):
        setup = wlc.SetUp(details(), time.time())
        head, claims, sig = wallets.save_link(setup, "WC" + "A" * 16, "https://shop.example.com", "https://cards.example", 1).removeprefix(wallets.SAVE).split(".")
        cert = self.put("c", KEYS["a.pem"])
        with open(os.path.join(self.dir, "pub"), "wb") as f:
            f.write(subprocess.run(["openssl", "x509", "-in", cert, "-pubkey", "-noout"], capture_output=True, check=True).stdout)
        r = subprocess.run(["openssl", "dgst", "-sha256", "-verify", os.path.join(self.dir, "pub"), "-signature", self.put("s", b64(sig)),
                            self.put("m", f"{head}.{claims}")], capture_output=True, text=True)
        self.assertIn("Verified OK", r.stdout)
        self.assertEqual(json.loads(b64(head)), {"alg": "RS256", "typ": "JWT"})

    def test_a_signature_is_never_the_same_work_twice_and_always_the_same_bytes(self):
        key = signing.private_key(KEYS["a.key"])
        self.assertEqual({signing.sign(key, b"one") for _ in range(5)}, {signing.sign(key, b"one")})
        key.p, key.q = key.p, key.q + 2                                   # a fault in the arithmetic
        with self.assertRaises(ValueError):
            signing.sign(key, b"one")


class CardTest(unittest.TestCase):
    """Each card key by key: it is made from the settings and the number alone (the file a member with a name, an address and
    points receives is read in test_service)."""

    def setUp(self):
        self.setup, self.number = wlc.SetUp(details(), time.time()), wlc.new_number()

    def test_the_apple_card_holds_these_keys_and_nothing_else(self):
        self.assertEqual(wallets.pass_words(self.setup, self.number), {
            "formatVersion": 1, "passTypeIdentifier": "pass.example.a", "teamIdentifier": "TEAMAAAAAA", "organizationName": "Club A",
            "description": "Club A", "logoText": "Club A", "serialNumber": self.number, "foregroundColor": "rgb(29, 36, 51)",
            "labelColor": "rgb(29, 36, 51)", "backgroundColor": "rgb(255, 255, 255)", "storeCard": {},
            "barcodes": [{"format": "PKBarcodeFormatQR", "message": self.number, "messageEncoding": "iso-8859-1", "altText": self.number}]})

    def test_the_google_card_holds_these_keys_and_nothing_else(self):
        link = wallets.save_link(self.setup, self.number, "https://shop.example.com", "https://cards.example", 1_800_000_000)
        claims = json.loads(b64(link.split(".")[-2]))
        cls = claims["payload"]["loyaltyClasses"][0]["id"]
        self.assertRegex(cls, r"^3388000000000000001\.wlc_[0-9a-f]{12}$")
        self.assertEqual(claims, {
            "iss": "cards@a.example", "aud": "google", "typ": "savetowallet", "iat": 1_800_000_000, "origins": ["https://cards.example"], "payload": {
                "loyaltyClasses": [{"id": cls, "issuerName": "Club A", "programName": "Club A", "reviewStatus": "UNDER_REVIEW",
                                    "programLogo": {"sourceUri": {"uri": "https://shop.example.com/files/club%20logo.png"}}}],
                "loyaltyObjects": [{"id": f"3388000000000000001.{self.number}", "classId": cls, "state": "ACTIVE", "accountId": self.number,
                                    "barcode": {"type": "QR_CODE", "value": self.number, "alternateText": self.number}}]}})
        self.assertLess(len(link) - len(wallets.SAVE), wallets.LINK_MAX)
        renamed = wlc.SetUp({**details(), "card_name": "Club Z"}, time.time())
        self.assertNotEqual(wallets.card_words(renamed, self.number, "https://shop.example.com")["loyaltyClasses"][0]["id"], cls)

    def test_a_name_in_arabic_reaches_the_card_as_written(self):
        setup = wlc.SetUp({**details(), "card_name": "نادي المتجر"}, time.time())
        z = zipfile.ZipFile(io.BytesIO(wallets.card_file(setup, self.number, b"", time.time())))
        self.assertEqual(json.loads(z.read("pass.json").decode("utf-8"))["organizationName"], "نادي المتجر")
        self.assertNotIn("logo.png", z.namelist())


class DetailsTest(unittest.TestCase):
    def fix(self, **kw) -> str:
        return wlc.SetUp({**details(), **kw}, time.time()).fix

    def test_each_mistake_in_the_wallet_details_is_named(self):
        own, apples, key = KEYS["a.pem"], KEYS["aca.pem"], KEYS["a.key"]
        for what, kw, said in (
                ("the order they are pasted in does not matter", {"apple_certificate": apples + own}, ""),
                ("text around them does not matter", {"apple_certificate": "Bag Attributes\n" + own + "\nmine\n" + apples}, ""),
                ("Apple's own is missing", {"apple_certificate": own}, "Apple Wallet: paste Apple's own certificate"),
                ("Apple's own alone", {"apple_certificate": apples}, "do not belong together"),
                ("another issuer's", {"apple_certificate": own + KEYS["bca.pem"]}, "Apple Wallet: paste Apple's own certificate"),
                ("another key", {"apple_key": KEYS["b.key"]}, "do not belong together"),
                ("a locked key", {"apple_key": KEYS["locked.key"]}, "has a password"),
                ("no key in it", {"apple_key": own}, "Certificate key cannot be read"),
                ("half a certificate", {"apple_certificate": own[:200]}, "Certificate cannot be read"),
                ("a damaged certificate", {"apple_certificate": own.replace(own[100:140], "A" * 40) + apples}, "Apple Wallet: "),
                ("another pass type", {"apple_pass_type_id": "pass.example.z"}, "Certificate was made for the Pass type ID pass.example.a"),
                ("another team", {"apple_team_id": "TEAMZZZZZZ"}, "Certificate was made for the Team ID TEAMAAAAAA"),
                ("an issuer that is no number", {"google_issuer_id": "BCR2DN"}, "Google Wallet: Issuer ID is a number"),
                ("half a file", {"google_key": '{"client_email": "a@b.example"'}, "Google Wallet: Service account key cannot be read"),
                ("a file with no key", {"google_key": '{"client_email": "a@b.example"}'}, "Google Wallet: Service account key cannot be read"),
                ("no issuer", {"google_issuer_id": ""}, "Google Wallet: fill in Issuer ID."),
                ("no logo for Google", {"logo": ""}, "Attach your Logo")):
            with self.subTest(what):
                got = self.fix(**{"apple_key": key, **kw})
                self.assertTrue(got == said if not said else said in got, got)

    def test_a_logo_is_not_needed_for_apple_alone(self):
        self.assertEqual(self.fix(logo="", google_issuer_id="", google_key=""), "")

    def test_a_key_as_openssl_writes_it_the_older_way_is_read_too(self):
        r = subprocess.run(["openssl", "rsa", "-traditional"], input=KEYS["a.key"], capture_output=True, text=True)
        if "BEGIN RSA PRIVATE KEY" not in r.stdout:                      # an older openssl writes that form without the option
            r = subprocess.run(["openssl", "rsa"], input=KEYS["a.key"], capture_output=True, text=True)
        self.assertIn("BEGIN RSA PRIVATE KEY", r.stdout)
        self.assertEqual(self.fix(apple_key=r.stdout), "")

    def test_no_mistake_quotes_a_key(self):
        for kw in ({"apple_key": KEYS["b.key"]}, {"google_key": KEYS["a.key"]}, {"apple_certificate": KEYS["a.key"]}):
            self.assertFalse(re.search(r"[A-Za-z0-9+/]{30,}", self.fix(**kw)))


class WordsTest(unittest.TestCase):
    def test_every_answer_of_the_button_fits_the_screen(self):
        import app
        longest = wlc.site_fix({"allow_customer_scanning": 1}, [], {}, [dict(name="N" * 40, enabled=1, condition="", event="", channel="")])
        for said in (app.SENT + app.STOPPED + app.GOOGLE_STILL, app.NOT_SAVED + " The earlier card still works at the till.", app.NOT_SAVED + app.STOPPED,
                     app.NO_ADDRESS, app.NO_CONSENT, app.NOT_A_MEMBER, app.NOT_SET_UP, app.REFUSED, app.SLOW, app.LOGO_AWAY, app.LONG_NAME,
                     app.CONSENT_UNREAD, app.MAIL_BROKEN, longest):
            self.assertLessEqual(len(said), 280, said)

    def test_a_days_round_is_kept_and_a_new_day_starts_again(self):
        m = wlc.Mark("", "2026-12-24")
        m.down, m.said = "2026-12-01 10:00:00.000001", "Customer A could not be saved."
        m.refuse("A", "9"), m.refuse("A", "9"), m.refuse("B", "8")
        m.top, m.mail, m.since = "7", "Your card|1", "5"
        again = wlc.Mark(m.stored(), "2026-12-24")
        self.assertEqual((again.down, again.refused, again.names, again.said), (m.down, 2, {"A": "9", "B": "8"}, m.said))
        self.assertTrue(again.tried({"name": "A", "modified": "9"}) and not again.tried({"name": "A", "modified": "10"}))
        again.saved("A"), again.saved("Nobody")
        self.assertEqual((again.refused, wlc.refused_words(again)), (1, "Customer B could not be saved. Open it in Desk, change any field and press Save: Desk says why."))
        self.assertEqual(wlc.Mark(m.stored(), "2026-12-25").down, m.down)          # not ended: it goes on
        m.done = True
        tomorrow = wlc.Mark(m.stored(), "2026-12-25")
        self.assertEqual((tomorrow.down, tomorrow.refused, tomorrow.names, tomorrow.said), ("", 0, {}, m.said))
        self.assertEqual((tomorrow.top, tomorrow.mail, tomorrow.since), ("7", "Your card|1", "5"))
        many = wlc.Mark("", "2026-12-24")
        for i in range(300):
            many.refuse(f"C{i}", f"{500 - i:04d}")                         # read newest first
        self.assertEqual((many.refused, len(many.names), "C0" in many.names, "C299" in many.names), (300, 200, True, False))
        for bad in ("not json", "[]", None):
            self.assertEqual(wlc.Mark(bad, "2026-12-24").down, "")

    def test_the_page_speaks_each_language_whole(self):
        with open(os.path.join(SAMPLE, "service", "page.js"), encoding="utf-8") as f:
            js = f.read()
        words = {lang: set(re.findall(r"(\w+): \"", body)) for lang, body in re.findall(r"^    (\w\w): \{(.*?)\}", js, re.S | re.M)}
        self.assertEqual(set(words), {"en", "ar", "es"})
        self.assertEqual(len({frozenset(w) for w in words.values()}), 1)
        self.assertIn("This link no longer works. Ask the store for a new card.", js)


if __name__ == "__main__":
    unittest.main()
