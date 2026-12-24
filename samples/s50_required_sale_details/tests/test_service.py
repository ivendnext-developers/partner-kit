"""S50's service over the wire: the call checked with the check's secret, the retailer's rules and group tree read at
the same time with the app's key and kept a minute, one retailer or many (the app template's handshake), and the down cases
the till turns into its down answer.

    python3 -m unittest discover -s samples/s50_required_sale_details/tests -p 'test_*.py'
"""

import base64
import hashlib
import hmac
import io
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "service"), str(HERE)]
import app  # noqa: E402
import shops  # noqa: E402
from test_rules import RECORDS, TREE_ROWS, context  # noqa: E402

CHECK = "check-secret-1"
ONE = {"IVN_CHECK_SECRET": CHECK, "IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}


def raw_of(ctx):
    return json.dumps({"point": "check/1", "context": ctx}, sort_keys=True, separators=(",", ":")).encode()


def signed(raw, secret, ts=None, site=None):
    ts = str(int(ts if ts is not None else time.time()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    h = {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig, "Content-Type": "application/json"}
    if site:
        h[shops.SITE_HEADER] = site
    return h


class Api:
    """A stand-in for the retailer's reads: rules and trees from dicts keyed by the retailer's address; records every call.
    ``updated``: the site has Account buyers, with the setting ``detail`` and the lists ``people`` ({customer: rows})."""

    def __init__(self, rules=None, trees=None, updated=False, detail="Buyer", people=None, zones=("Asia/Dubai", "")):
        self.is_updated, self.detail, self.people_by, self.zones, self.broken = updated, detail, people or {}, zones, set()
        self.rules_by = rules if rules is not None else {"https://shop.example": RECORDS}
        self.trees_by = trees if trees is not None else {"https://shop.example": TREE_ROWS}
        self.calls, self.down, self.tree_down = [], False, False

    def rules(self, url, key, prefix):
        self.calls.append(("rules", url, key, prefix))
        if self.down:
            raise app.ShopUnreadable("down")
        return self.rules_by.get(url)

    def updated(self, url, key, prefix):
        self._new("updated", url, key, prefix)
        return self.is_updated

    def tree(self, url, key):
        self.calls.append(("tree", url, key))
        if self.down or self.tree_down:
            raise app.ShopUnreadable("down")
        return self.trees_by.get(url, [])

    def _new(self, name, url, key, *more):
        self.calls.append((name, url, key, *more))
        if name in self.broken:
            raise app.ShopUnreadable("down")

    def buyer_detail(self, url, key, prefix):
        self._new("buyer_detail", url, key, prefix)
        return self.detail

    def methods(self, url, key):
        self._new("methods", url, key)
        return frozenset({"On Account", "House account"})

    def listed(self, url, key, prefix):
        self._new("listed", url, key, prefix)
        return frozenset(self.people_by)

    def people(self, url, key, prefix, customer):
        self._new("people", url, key, prefix, customer)
        return self.people_by.get(customer, [])

    def site_zone(self, url, key):
        self._new("site_zone", url, key)
        return self.zones[0]

    def store_zone(self, url, key, store):
        self._new("store_zone", url, key, store)
        return self.zones[1]


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class OneShop(unittest.TestCase):
    def setUp(self):
        self.api, self.clock = Api(), Clock()
        self.svc = app.Service(ONE, api=self.api, clock=self.clock)

    def check(self, ctx, secret=CHECK, ts=None):
        raw = raw_of(ctx)
        return self.svc.answer("/rsd/check", signed(raw, secret, ts), raw)

    def test_a_needed_detail_left_empty_is_refused_in_words(self):
        code, out = self.check(context())
        self.assertEqual((code, out), (200, {"verdict": "refuse", "reason": "Customers in Account customers need Purchase "
                                                                             "order number. Fill in the sale's details, then Checkout."}))

    def test_the_detail_filled_lets_the_sale_go_on(self):
        self.assertEqual(self.check(context(attrs={"Purchase order number": "PO-4471"})), (200, {"verdict": "allow"}))

    def test_a_group_takes_the_rule_above_it_from_the_retailers_tree(self):
        self.assertEqual(self.check(context(group="Gold accounts"))[1]["verdict"], "refuse")
        self.assertEqual(self.check(context(group="Retail"))[1], {"verdict": "allow"})

    def test_the_rules_and_the_tree_are_read_with_the_apps_key_and_kept_a_minute(self):
        self.check(context())
        self.clock.t += 59
        self.check(context(group="Insured"))
        self.assertEqual(sorted(c for c in self.api.calls if c[0] in ("rules", "tree")), [("rules", "https://shop.example", "k:s", "PP RSD"),
                                                                                          ("tree", "https://shop.example", "k:s")])
        self.clock.t += 2
        self.check(context())
        self.assertEqual(len([c for c in self.api.calls if c[0] == "rules"]), 2)
        self.assertEqual(len([c for c in self.api.calls if c[0] == "tree"]), 2)

    def test_a_refund_reads_nothing(self):
        self.assertEqual(self.check(context(group="Insured", stage="return")), (200, {"verdict": "allow"}))
        self.assertEqual(self.api.calls, [])

    def test_the_check_takes_only_its_own_secret(self):
        self.assertEqual(self.check(context(), secret="wrong")[0], 401)
        self.assertEqual(self.api.calls, [])

    def test_an_old_timestamp_is_refused(self):
        self.assertEqual(self.check(context(), ts=time.time() - 400)[0], 401)

    def test_a_changed_body_is_refused(self):
        raw = raw_of(context(group="Retail"))
        h = signed(raw, CHECK)
        self.assertEqual(self.svc.answer("/rsd/check", h, raw.replace(b"Retail", b"Talaba"))[0], 401)

    def test_a_body_it_cannot_read_is_a_400(self):
        raw = b'{"point":"check/1","context":{}}'
        self.assertEqual(self.svc.answer("/rsd/check", signed(raw, CHECK), raw)[0], 400)

    def test_an_unknown_route_is_a_404(self):
        raw = raw_of(context())
        self.assertEqual(self.svc.answer("/cpn/check", signed(raw, CHECK), raw)[0], 404)

    def test_the_retailer_down_is_a_503_so_the_down_answer_applies(self):
        self.api.down = True
        self.assertEqual(self.check(context(group="Insured"))[0], 503)

    def test_the_tree_down_is_a_503_never_an_answer_from_half_the_rules(self):
        self.api.tree_down = True
        self.assertEqual(self.check(context(group="Gold accounts"))[0], 503)
        self.assertNotIn("-", self.svc.kept)           # nothing half-read is kept

    def test_rules_that_are_not_records_are_a_503(self):
        self.api.rules_by = {"https://shop.example": None}
        self.assertEqual(self.check(context())[0], 503)

    def test_the_prefix_names_the_rule_record_type(self):
        svc = app.Service(dict(ONE, RSD_PREFIX="IVENDNEXT RSD"), api=self.api, clock=self.clock)
        raw = raw_of(context())
        svc.answer("/rsd/check", signed(raw, CHECK), raw)
        self.assertIn(("rules", "https://shop.example", "k:s", "IVENDNEXT RSD"), self.api.calls)


def person(name, customer="CUST-1", **more):
    return {"customer": customer, "buyer": name, "number": None, "until": None, "largest_sale": 0, **more}


class AccountBuyers(unittest.TestCase):
    """The customer's list, asked after the rules: what is read, what is kept, and what a failed read does."""
    WITHOUT = {"verdict": "allow", "exclude_tenders": ["On Account"]}

    def setUp(self):
        self.api = Api(updated=True, people={"CUST-1": [person("Joana Perez", number="1042"), person("Last Day", until="2026-12-24")]})
        self.clock, self.at = Clock(), 1798048800.0           # 23 December 2026, 22:00 in Dubai (18:00 UTC)
        self.svc = app.Service(ONE, api=self.api, clock=self.clock, now=lambda: self.at)

    def ask(self, buyer=None, customer="CUST-1", **more):
        raw = raw_of({**context(group="Retail", customer=customer, attrs={"Buyer": buyer} if buyer else None), **more})
        return self.svc.answer("/rsd/check", signed(raw, CHECK), raw)

    def names(self):
        return [c[0] for c in self.api.calls]

    def test_a_stranger_loses_on_account_alone_and_a_buyer_nothing(self):
        code, out = self.ask("Jo Perez")
        self.assertEqual((code, {k: out[k] for k in self.WITHOUT}), (200, self.WITHOUT))
        self.assertEqual(self.ask("Joana Perez"), (200, {"verdict": "allow"}))
        self.assertEqual(self.ask("1042")[1]["verdict"], "ask")

    def test_the_rule_answers_first(self):
        raw = raw_of(context(attrs={"Buyer": "Jo Perez"}))
        for self.api.broken in (set(), {"updated"}, {"buyer_detail"}):      # and still, when what the lists need cannot be read
            self.svc.kept.clear()
            self.assertEqual(self.svc.answer("/rsd/check", signed(raw, CHECK), raw)[1]["verdict"], "refuse")
        self.assertNotIn("people", self.names())

    def test_a_site_not_updated_is_answered_as_before_and_nothing_new_is_read(self):
        self.api.is_updated, self.api.broken = False, {"buyer_detail"}
        self.assertEqual(self.ask("Jo Perez"), (200, {"verdict": "allow"}))
        self.assertEqual(sorted(self.names()), ["buyer_detail", "rules", "tree", "updated"])
        self.clock.t += 61
        self.assertEqual(self.ask("Jo Perez"), (200, {"verdict": "allow"}))
        self.assertEqual(sorted(self.names()[4:]), ["rules", "tree", "updated"])       # known by then: its setting is not asked for
        self.clock.t += 61
        self.api.is_updated, self.api.broken = True, set()                             # it updates
        self.assertEqual(self.ask("Jo Perez")[1]["exclude_tenders"], ["On Account"])

    def test_with_the_setting_empty_nothing_changes_whatever_else_fails(self):
        self.api.detail, self.api.broken = "", {"methods", "listed", "people", "site_zone", "store_zone"}
        self.assertEqual(self.ask("Jo Perez"), (200, {"verdict": "allow"}))
        self.assertEqual(sorted(self.names()), ["buyer_detail", "rules", "tree", "updated"])      # one step, side by side

    def test_a_retailer_whose_setting_was_empty_is_answered_as_before_when_it_cannot_be_read(self):
        self.api.detail = ""
        self.ask("Jo Perez")
        self.clock.t += 61
        self.api.broken = {"buyer_detail"}
        self.assertEqual(self.ask("Jo Perez"), (200, {"verdict": "allow"}))
        self.api.broken, self.api.detail = set(), "Buyer"
        self.assertEqual(self.ask("Jo Perez")[1]["exclude_tenders"], ["On Account"])       # and nothing of it was kept
        self.clock.t += 61
        self.api.broken = {"buyer_detail"}
        self.assertEqual(self.ask("Jo Perez")[0], 503)

    def test_the_first_reads_of_a_minute_are_made_side_by_side(self):
        together = threading.Barrier(4, timeout=5)
        for name in ("rules", "tree", "updated", "buyer_detail"):
            real = getattr(self.api, name)
            setattr(self.api, name, lambda *a, real=real: (together.wait(), real(*a))[1])
        self.api.detail = ""
        self.assertEqual(self.ask("Jo Perez")[0], 200)

    def test_a_customer_with_no_list_costs_no_read_once_kept(self):
        self.ask("Joana Perez")
        n = len(self.api.calls)
        self.assertEqual(self.ask(customer="CUST-2"), (200, {"verdict": "allow"}))
        self.assertEqual(self.ask(customer=None), (200, {"verdict": "allow"}))
        self.assertEqual(len(self.api.calls), n)

    def test_the_list_is_read_at_each_sale_and_never_kept(self):
        self.assertEqual(self.ask("Joana Perez")[1], {"verdict": "allow"})
        self.api.people_by["CUST-1"] = [person("Other")]
        self.assertEqual(self.ask("Joana Perez")[1]["exclude_tenders"], ["On Account"])

    def test_a_first_list_counts_within_a_minute(self):
        self.ask(customer="CUST-2")
        self.api.people_by["CUST-2"] = [person("Someone", customer="CUST-2")]
        self.clock.t += 61
        self.assertEqual(self.ask(customer="CUST-2")[1]["exclude_tenders"], ["On Account"])

    def test_a_list_with_no_rows_lets_nobody_buy_and_a_deleted_one_everybody(self):
        self.api.people_by["CUST-1"] = [person(None)]
        self.assertEqual(self.ask("Joana Perez")[1]["exclude_tenders"], ["On Account"])
        self.api.people = lambda *a: []                 # deleted since the customers with a list were read
        self.assertEqual(self.ask("Jo Perez"), (200, {"verdict": "allow"}))

    def test_a_till_without_on_account_is_not_judged(self):
        self.assertEqual(self.ask("Jo Perez", offered_tenders=["Cash"]), (200, {"verdict": "allow"}))

    def test_a_needed_read_that_fails_is_no_answer_never_no_list(self):
        for name, kept in (("updated", 0), ("buyer_detail", 0), ("methods", 0), ("listed", 0), ("people", 1)):
            with self.subTest(name):
                self.svc.lists.clear()
                self.svc.kept.clear()
                self.api.broken = {name}
                self.assertEqual(self.ask("Joana Perez")[0], 503)
                self.assertEqual((len(self.svc.kept), len(self.svc.lists)), (int(name not in ("updated", "buyer_detail")), kept))   # nothing half-read

    def test_the_last_day_counts_on_the_stores_clock_else_the_sites(self):
        for hours, zones, stays in ((0, ("Asia/Dubai", ""), True), (25, ("Asia/Dubai", ""), True), (27, ("Asia/Dubai", ""), False),
                                    (27, ("Asia/Dubai", "America/New_York"), True), (25, ("Asia/Dubai", "Asia/Tokyo"), False)):
            with self.subTest((hours, zones)):
                self.svc.lists.clear()
                self.at, self.api.zones = 1798048800.0 + hours * 3600, zones
                self.assertEqual("exclude_tenders" not in self.ask("Last Day")[1], stays)

    def test_a_time_zone_that_cannot_be_read_stops_only_a_buyer_with_a_last_day(self):
        for broken in ({"site_zone"}, {"store_zone"}):
            with self.subTest(broken):
                self.svc.lists.clear()
                self.api.broken = broken
                self.assertEqual(self.ask("Joana Perez"), (200, {"verdict": "allow"}))
                self.assertEqual(self.ask("Last Day")[0], 503)
        self.api.broken, self.api.zones = {"site_zone"}, ("", "Asia/Dubai")
        self.assertEqual(self.ask("Last Day"), (200, {"verdict": "allow"}))             # the store's own is enough

    def test_a_call_without_the_amount_is_a_503_only_where_a_list_is_judged(self):
        self.assertEqual(self.ask("Joana Perez", totals={})[0], 503)
        self.assertEqual(self.ask(customer="CUST-2", totals={})[0], 200)


class ManyShops(unittest.TestCase):
    A, B = "shop-a.ivendnext.com", "shop-b.ivendnext.com"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = shops.FileStore(os.path.join(self.tmp, "shops.json"))
        for site, n in ((self.A, "a"), (self.B, "b")):
            self.store.put(site, {"site": site, "url": f"https://{site}", "secrets": {
                "ivendnext_rsd:sub:details": f"check-{n}", "user:rsd@x": f"key-{n}:sec-{n}"}})
        self.store.put("shop-c.ivendnext.com", {"site": "shop-c.ivendnext.com", "url": "https://shop-c.ivendnext.com",
                                                "secrets": {"ivendnext_rsd:sub:details": "check-c"}})     # no user key
        self.api = Api(rules={f"https://{self.A}": RECORDS, f"https://{self.B}": []},
                       trees={f"https://{self.A}": TREE_ROWS, f"https://{self.B}": TREE_ROWS})
        self.svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_rsd", "RSD_PREFIX": "IVENDNEXT RSD"}, store=self.store,
                               api=self.api, clock=Clock())

    def check(self, secret, site, ctx=None):
        raw = raw_of(ctx or context())
        return self.svc.answer("/rsd/check", signed(raw, secret, site=site), raw)

    def test_each_retailer_is_answered_from_its_own_rules_with_its_own_key(self):
        self.assertEqual(self.check("check-a", self.A)[1]["verdict"], "refuse")      # A: account customers ruled
        self.assertEqual(self.check("check-b", self.B)[1], {"verdict": "allow"})     # B: no rules
        seen = sorted({c[1:3] for c in self.api.calls})
        self.assertEqual(seen, [(f"https://{self.A}", "key-a:sec-a"), (f"https://{self.B}", "key-b:sec-b")])

    def test_another_retailers_secret_is_refused(self):
        self.assertEqual(self.check("check-b", self.A)[0], 401)
        self.assertEqual(self.check("check-a", self.B)[0], 401)

    def test_a_site_the_app_does_not_know_and_no_site_are_refused(self):
        self.assertEqual(self.check("check-a", "shop-z.ivendnext.com")[0], 401)
        self.assertEqual(self.check("check-a", None)[0], 401)

    def test_a_retailer_without_its_integration_key_is_a_503(self):
        self.assertEqual(self.check("check-c", "shop-c.ivendnext.com")[0], 503)

    def test_the_rules_are_kept_per_retailer(self):
        self.check("check-a", self.A)
        self.check("check-b", self.B)
        self.check("check-a", self.A)
        self.assertEqual(len([c for c in self.api.calls if c[0] == "rules"]), 2)

    def test_one_retailers_lists_never_answer_for_another(self):
        self.api.is_updated = True
        self.api.people = lambda url, key, prefix, customer: [person("Ann" if url.endswith(self.A) else "Bob", customer=customer)]
        self.api.listed = lambda url, *a: frozenset({"CUST-1"} | ({"CUST-9"} if url.endswith(self.A) else set()))
        self.assertIn("exclude_tenders", self.check("check-a", self.A, context(group="Retail", customer="CUST-9"))[1])
        self.assertEqual(self.check("check-b", self.B, context(group="Retail", customer="CUST-9"))[1], {"verdict": "allow"})
        for secret, site, name, ok in (("check-a", self.A, "Ann", True), ("check-b", self.B, "Ann", False), ("check-b", self.B, "Bob", True), ("check-a", self.A, "Bob", False)):
            out = self.check(secret, site, context(group="Retail", attrs={"Buyer": name}))[1]
            self.assertEqual("exclude_tenders" not in out, ok, (site, name))

    def test_a_new_key_reads_the_rules_again(self):
        self.api.is_updated, self.api.people_by = True, {"CUST-1": [person("Ann")]}
        self.check("check-a", self.A, context(group="Retail"))
        self.store.put(self.A, {"site": self.A, "url": f"https://{self.A}", "secrets": {
            "ivendnext_rsd:sub:details": "check-a", "user:rsd@x": "key-a2:sec-a2"}})
        self.check("check-a", self.A, context(group="Retail"))
        for name in ("rules", "listed"):
            self.assertEqual([c[2] for c in self.api.calls if c[0] == name], ["key-a:sec-a", "key-a2:sec-a2"])


class ShopApi(unittest.TestCase):
    """``ShopApi`` against a stand-in shop on a local port: the key, the paths, a refusal, an error, no redirect."""

    @classmethod
    def setUpClass(cls):
        cls.seen = []

        class Shop(BaseHTTPRequestHandler):
            def do_GET(h):
                cls.seen.append((h.path, h.headers.get("Authorization")))
                path, q = h.path.split("?", 1)
                if "Redirect" in path:
                    h.send_response(302)
                    h.send_header("Location", f"http://{h.headers['Host']}/api/resource/PP%20RSD%20Rule?{q}")
                    h.end_headers()
                    return
                code, body = {"/api/resource/PP%20RSD%20Rule": (200, {"data": [{"with_buyers": 0}] if "with_buyers" in q else RECORDS}),
                              "/api/resource/Customer%20Group": (200, {"data": TREE_ROWS}),
                              "/api/resource/Listed%20Rule": (417, {"exc_type": "DataError"}) if "with_buyers" in q else (200, {"data": RECORDS}),
                              "/api/resource/Quiet%20Rule": (200, {"data": [{}]}),
                              "/api/resource/None%20Rule": (200, {"data": []}),
                              "/api/resource/Odd%20Rule": (417, {"exc_type": "ValidationError"}),
                              "/api/resource/PP%20RSD%20Account%20Buyers": (200, {"data": [{"customer": "CUST-1", "buyer": "Joana Perez"}]}),
                              "/api/resource/PP%20RSD%20Account%20Buyers%20Settings/PP%20RSD%20Account%20Buyers%20Settings": (200, {"data": {"name": "x"}}),
                              "/api/resource/Mode%20of%20Payment": (200, {"data": [{"name": "On Account"}, {"name": "House account"}]}),
                              "/api/resource/Warehouse": (200, {"data": [{"custom_mpos_time_zone": None}]}),
                              "/api/resource/System%20Settings/System%20Settings": (200, {"data": {"time_zone": "Africa/Nairobi"}}),
                              "/api/resource/Gone%20Rule": (404, {"exc_type": "DoesNotExistError"}),
                              "/api/resource/Locked%20Rule": (403, {"exc_type": "PermissionError"}),
                              "/api/resource/Broken%20Rule": (500, {"exc_type": "x"}),
                              "/api/resource/Cut%20Rule": (200, None)}[path]
                if body is None:                 # an answer cut short: more promised than sent
                    h.send_response(code)
                    h.send_header("Content-Length", "100")
                    h.end_headers()
                    h.wfile.write(b'{"dat')
                    h.wfile.flush()
                    h.connection.shutdown(socket.SHUT_RDWR)
                    return
                data = json.dumps(body).encode()
                h.send_response(code)
                h.send_header("Content-Length", str(len(data)))
                h.end_headers()
                h.wfile.write(data)

            def log_message(h, *a):
                pass

        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Shop)
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.api = app.ShopApi()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def test_reads_every_switched_on_rule_with_its_details_and_the_token(self):
        self.assertEqual(self.api.rules(self.url, "k:s", "PP RSD"), RECORDS)
        path, auth = self.seen[-1]
        self.assertEqual(auth, "token k:s")
        args = dict(urllib.parse.parse_qsl(path.split("?", 1)[1]))
        self.assertEqual((json.loads(args["filters"]), args["limit_page_length"]), ([["enabled", "=", 1]], "0"))
        self.assertEqual(json.loads(args["fields"]), list(app.details.RULE_FIELDS))
        self.assertIn("details.sale_attribute", json.loads(args["fields"]))

    def asked(self, n=-1):
        path = self.seen[n][0]
        return path.split("?", 1)[0], {k: json.loads(v) for k, v in urllib.parse.parse_qsl(path.split("?", 1)[1])}

    def test_a_site_without_the_field_is_not_updated(self):
        self.assertIs(self.api.updated(self.url, "k:s", "Listed"), False)
        self.assertIs(self.api.updated(self.url, "k:s", "Quiet"), False)         # a release that leaves an unknown field out
        self.assertIs(self.api.updated(self.url, "k:s", "None"), True)           # updated, and no rule yet
        self.assertIs(self.api.updated(self.url, "k:s", "PP RSD"), True)
        self.assertEqual(self.asked()[1], {"fields": ["with_buyers"], "filters": [], "limit_page_length": 1})

    def test_another_417_is_no_answer_never_an_older_site(self):
        n = len(self.seen)
        with self.assertRaises(app.ShopUnreadable):
            self.api.updated(self.url, "k:s", "Odd")
        self.assertEqual(len(self.seen), n + 1)

    def test_the_reads_of_account_buyers(self):
        self.assertEqual(self.api.people(self.url, "k:s", "PP RSD", "CUST-1"), [{"customer": "CUST-1", "buyer": "Joana Perez"}])
        self.assertEqual(self.asked()[1], {"fields": list(app.buyers.FIELDS), "filters": [["customer", "=", "CUST-1"]], "limit_page_length": 0})
        self.assertEqual(self.api.listed(self.url, "k:s", "PP RSD"), {"CUST-1"})       # by the field, never the record's name
        self.assertEqual(self.asked()[1], {"fields": ["customer"], "filters": [], "limit_page_length": 0})
        self.assertEqual(self.api.methods(self.url, "k:s"), {"On Account", "House account"})
        self.assertEqual(self.asked()[1]["filters"], [["type", "=", "On Account"]])
        self.assertEqual(self.api.store_zone(self.url, "k:s", "Main - S"), "")
        self.assertEqual(self.asked()[1], {"fields": ["custom_mpos_time_zone"], "filters": [["name", "=", "Main - S"]], "limit_page_length": 0})
        self.assertEqual(self.api.site_zone(self.url, "k:s"), "Africa/Nairobi")
        self.assertEqual(self.api.buyer_detail(self.url, "k:s", "PP RSD"), "")         # chosen by nobody: the site leaves it out

    def test_reads_the_whole_group_tree(self):
        self.assertEqual(self.api.tree(self.url, "k:s"), TREE_ROWS)
        args = dict(urllib.parse.parse_qsl(self.seen[-1][0].split("?", 1)[1]))
        self.assertEqual((json.loads(args["fields"]), args["limit_page_length"]), (["name", "lft", "rgt"], "0"))

    def test_a_refusal_an_error_or_a_404_is_unreadable(self):
        for prefix in ("Locked", "Broken", "Gone"):
            with self.assertRaises(app.ShopUnreadable):
                self.api.rules(self.url, "k:s", prefix)

    def test_a_refused_key_is_named_apart_from_an_outage(self):
        with self.assertRaises(app.KeyRefused):
            self.api.rules(self.url, "k:s", "Locked")
        for prefix in ("Broken", "Gone"):
            with self.assertRaises(app.ShopUnreadable) as e:
                self.api.rules(self.url, "k:s", prefix)
            self.assertNotIsInstance(e.exception, app.KeyRefused)

    def test_a_cut_answer_is_unreadable(self):
        with self.assertRaises(app.ShopUnreadable):
            self.api.rules(self.url, "k:s", "Cut")

    def test_a_redirect_is_not_followed(self):
        with self.assertRaises(app.ShopUnreadable):
            self.api.rules(self.url, "k:s", "Redirect")

    def test_nothing_listening_is_unreadable(self):
        with self.assertRaises(app.ShopUnreadable):
            self.api.rules("http://127.0.0.1:9", "k:s", "PP RSD")


class AsAFunction(unittest.TestCase):
    """The function entry (CitiXsys hosting): the load balancer's event in, its response out, the same answers."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = shops.FileStore(os.path.join(self.tmp, "shops.json"))
        self.store.put("shop-a.ivendnext.com", {"site": "shop-a.ivendnext.com", "url": "https://shop-a.ivendnext.com",
                                                "secrets": {"ivendnext_rsd:sub:details": "check-a", "user:rsd@x": "k:s"}})
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_rsd"}, store=self.store,
                          api=Api(rules={"https://shop-a.ivendnext.com": RECORDS},
                                  trees={"https://shop-a.ivendnext.com": TREE_ROWS}))
        self.entry = app.function.entry(lambda: svc, app.handle)

    def event(self, path, raw=b"", headers=None, method="POST", b64=False):
        return {"httpMethod": method, "path": path, "headers": {k.lower(): v for k, v in (headers or {}).items()},
                "body": base64.b64encode(raw).decode() if b64 else raw.decode(), "isBase64Encoded": b64}

    def test_health_a_signed_check_either_body_form_and_a_refusal(self):
        self.assertEqual(json.loads(self.entry(self.event("/health", method="GET"))["body"]), {"status": "ok"})
        raw = raw_of(context())
        for b64 in (False, True):
            out = self.entry(self.event("/rsd/check", raw, signed(raw, "check-a", site="shop-a.ivendnext.com"), b64=b64))
            self.assertEqual(out["statusCode"], 200)
            self.assertEqual(json.loads(out["body"])["verdict"], "refuse")
        out = self.entry(self.event("/rsd/check", raw, signed(raw, "check-b", site="shop-a.ivendnext.com")))
        self.assertEqual(out["statusCode"], 401)

    def test_the_module_entry_is_the_templates(self):
        self.assertTrue(callable(app.lambda_handler))


class OverTheWire(unittest.TestCase):
    """The real server on a local port: health, a signed check, and one log line that carries no shop data."""

    def test_health_a_signed_check_and_a_clean_log(self):
        log = io.StringIO()
        srv = app.make_server(app.Service(ONE, api=Api()), 0, log=log)
        srv.daemon_threads = False   # server_close() then waits for each call's thread, which writes its log line after answering
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            with urllib.request.urlopen(base + "/health", timeout=5) as r:
                self.assertEqual(json.loads(r.read()), {"status": "ok"})
            raw = raw_of(context(customer="SECRET-CUSTOMER", attrs={"Purchase order number": "SECRET-PO"}))
            req = urllib.request.Request(base + "/rsd/check", data=raw, headers=signed(raw, CHECK), method="POST")
            with urllib.request.urlopen(req, timeout=5) as r:
                self.assertEqual(json.loads(r.read()), {"verdict": "allow"})
            bad = urllib.request.Request(base + "/rsd/check", data=raw, headers=signed(raw, "x"), method="POST")
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(bad, timeout=5)
            self.assertEqual(e.exception.code, 401)
            e.exception.close()
        finally:
            srv.shutdown()
            srv.server_close()
        text = log.getvalue()
        self.assertIn('"status": 200', text)
        self.assertNotIn("SECRET-CUSTOMER", text)
        self.assertNotIn("SECRET-PO", text)
        self.assertNotIn(CHECK, text)


class TestCall(unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py) at each signed point route: checked
    exactly as a real call to that route, then answered 200 {"test": "ok", "point": <key>} without the point's handler;
    a route the service does not have is 404."""
    BAD = b"not a call"          # a body the point's handler refuses: a real call with it is never answered 200

    def setUp(self):
        self.svc = app.Service(ONE)
        # route -> (the point's key as the site knows it, its secret)
        self.routes = {app.ROUTE: (app.KEY, CHECK)}

    def call(self, path, raw, secret, test=True):
        import base64, hashlib, hmac, time
        ts = str(int(time.time()))
        sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        h = {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}
        if test:
            h["X-iVendNext-Test"] = "1"
        return self.svc.handle("POST", path, h, raw)

    def test_a_signed_test_call_is_answered_ok_without_the_handler(self):
        for path, (key, secret) in self.routes.items():
            with self.subTest(path):
                self.assertNotEqual(self.call(path, self.BAD, secret, test=False)[0], 200)   # the handler ran, and refused
                self.assertEqual(self.call(path, self.BAD, secret), (200, {"test": "ok", "point": key}))   # it did not run

    def test_a_mis_signed_test_call_gets_the_real_refusal(self):
        for path in self.routes:
            with self.subTest(path):
                real = self.call(path, self.BAD, "not-the-secret", test=False)
                self.assertEqual(real[0], 401)
                self.assertEqual(self.call(path, self.BAD, "not-the-secret"), real)

    def test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404(self):
        path, (_, secret) = next(iter(self.routes.items()))
        for wrong in ("/point/nothing", path + "/extra", path.rsplit("/", 1)[0] + "/nothing"):
            with self.subTest(wrong):
                self.assertEqual(self.call(wrong, self.BAD, secret)[0], 404)


if __name__ == "__main__":
    unittest.main()
