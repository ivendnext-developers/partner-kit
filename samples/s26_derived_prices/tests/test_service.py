"""S26's hosted form, with no network: the settings it refuses, its two routes, and a pass that names each retailer's
state and frees every claim it took.

    python3 -m unittest discover -s samples/s26_derived_prices/tests -p 'test_*.py'
"""

import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "service"))
import app as A  # noqa: E402
import prices as P  # noqa: E402
import shops  # noqa: E402
import sync as S  # noqa: E402


class Hosted(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = shops.FileStore(os.path.join(self.tmp, "shops.json"))
        self.conf = {"IVN_LIBRARY_APP": "pp_dpl", "DPL_PREFIX": "PP DPL", "PP_STATE": os.path.join(self.tmp, "state")}

    def tearDown(self):
        S.use_prefix("PP DPL")

    def test_it_refuses_to_start_without_its_prefix_or_its_app(self):
        with self.assertRaises(SystemExit):
            A.Service({"IVN_LIBRARY_APP": "pp_dpl"}, store=self.store)
        with self.assertRaises(SystemExit):
            A.Service({"DPL_PREFIX": "PP DPL"}, store=self.store)

    def test_the_prefix_names_the_rule_list_and_the_stamp(self):
        A.Service(dict(self.conf, DPL_PREFIX="IVENDNEXT DPL"), store=self.store)
        self.assertEqual((S.RULE, P.STAMP, P.stamp("r", "x")), ("IVENDNEXT DPL Rule", "IVENDNEXT-DPL", "IVENDNEXT-DPL r x"))

    def test_health_answers_and_nothing_else_does(self):
        svc = A.Service(self.conf, store=self.store)
        self.assertEqual(A.handle(svc, "GET", "/health", {}, b""), (200, {"ok": 1}))
        self.assertEqual(A.handle(svc, "GET", "/", {}, b"")[0], 404)
        self.assertEqual(A.handle(svc, "POST", "/dpl", {}, b"")[0], 404)

    def test_a_pass_names_a_retailer_with_no_key_and_frees_its_claims(self):
        self.store.put("a.example", {"url": "https://a.example", "secrets": {}})
        seen = []
        svc = A.Service(self.conf, store=self.store)
        out = svc.pass_all(60)
        self.assertEqual(out, {"a.example": {"state": "no_user"}})
        self.store.put("b.example", {"url": "https://b.example", "secrets": {"user:x": "k:s"}})
        svc.one = lambda site, record: (A.api_of(record), seen.append(site)) and {"refused": 0, "backfill": S.report(), "feed": {}}
        out = svc.pass_all(60)
        self.assertEqual(sorted(out), ["a.example", "b.example"])
        self.assertEqual(seen, ["b.example"])
        self.assertFalse([k for k in json.load(open(os.path.join(self.tmp, "shops.json"))) if "|" in k])   # every claim freed


if __name__ == "__main__":
    unittest.main()
