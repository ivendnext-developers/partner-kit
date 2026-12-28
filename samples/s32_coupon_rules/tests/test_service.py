"""S32's service over the wire: the call checked with the check's secret, the shop's rules read with the app's key and kept
a minute, the first purchase counted live, one shop or many (the app template's handshake), and the down cases the till
turns into its down answer.

    python3 -m unittest discover -s samples/s32_coupon_rules/tests -p 'test_*.py'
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
import coupons  # noqa: E402
import shops  # noqa: E402
from test_rules import RECORDS, cancel, context, order, refused, sold  # noqa: E402

CHECK, PRESS = "check-secret-1", "list-secret-1"
HELD = [{"coupon": "SPRING10", "enabled": 1, "segment": "Spring list"}, {"coupon": "ONCE5", "enabled": 1, "once_per_customer": 1},
        {"coupon": "ALL", "enabled": 1, "segment": "Spring list", "once_per_customer": 1, "first_purchase_only": 1}]
ONE = {"IVN_CHECK_SECRET": CHECK, "IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s", "IVN_LIST_SECRET": PRESS}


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
    """A stand-in for the shop's reads: rules and counts from dicts keyed by the shop's address; records every call."""

    def __init__(self, rules=None, sales=None):
        self.rules_by = rules if rules is not None else {"https://shop.example": RECORDS}
        self.sales_by = sales or {}                    # url -> {(doctype, customer): n}
        self.calls, self.down, self.refuse, self.refuse_count = [], False, False, False
        self.lists, self.refuse_lists, self.docs, self.later = {}, False, {}, []    # segment -> its customers; coupon -> documents

    def _gate(self):
        if self.refuse:
            raise app.KeyRefused("403")
        if self.down:
            raise app.ShopUnreadable("down")

    def rules(self, url, key, prefix):
        self.calls.append(("rules", url, key, prefix))
        self._gate()
        return self.rules_by.get(url)

    def count(self, url, key, doctype, filters):
        self.calls.append(("count", url, key, doctype, json.dumps(filters)))
        self._gate()
        if doctype.endswith(" Member"):
            if self.refuse_lists:
                raise app.KeyRefused("403")
            asked = {f[0]: f[2] for f in filters}
            on = self.lists.get(asked["segment"], [])
            return len([c for c in on if c == asked["customer"]]) if "customer" in asked else len(on)
        if self.refuse_count:            # the role reads the rules but was never given read on the sales
            raise app.KeyRefused("403")
        customer = next(f[2] for f in filters if f[0] == "customer")
        return self.sales_by.get(url, {}).get((doctype, customer), 0)

    def oldest(self, url, key, doctype, fields, filters, limit):
        self.calls.append(("oldest", url, key, doctype, fields, filters, limit))
        self._gate()
        if self.refuse_count:
            raise app.KeyRefused("403")
        used = next((f[3] for f in filters if f[0] == "Transaction Coupon"), None)
        if used:
            return self.docs.get(used, [])
        after = next((f for f in filters if f[1] == "in"), None)
        if after:
            return [d for d in self.later if d.get(after[0]) in after[2]]
        orders = ["transaction_mode", "=", "Order"] in filters
        return getattr(self, "oldest_by", {}).get("Order" if orders else "Sale" if doctype == "POS Invoice" else doctype, [])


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
        return self.svc.answer("/cpn/check", signed(raw, secret, ts), raw)

    def try_connection(self):
        raw = b'{"test":1}'          # the site's own Test connection
        return self.svc.answer("/cpn/check", {**signed(raw, CHECK), "X-iVendNext-Test": "1"}, raw)

    def test_a_returning_customer_is_refused_a_first_purchase_coupon(self):
        self.api.sales_by = {"https://shop.example": {("POS Invoice", "CUST-1"): 2}}
        code, out = self.check(context(["WELCOME10"]))
        self.assertEqual(code, 200)
        refused(self, out, coupons.NEW_CUSTOMER, "WELCOME10")

    def test_a_new_customer_is_counted_at_the_till_and_in_the_back_office(self):
        self.assertEqual(self.check(context(["WELCOME10"])), (200, {"verdict": "allow"}))
        counts = sorted((c for c in self.api.calls if c[0] == "count"), key=lambda c: c[3])
        self.assertEqual([c[3] for c in counts], ["POS Invoice", "Sales Invoice"])
        self.assertEqual(json.loads(counts[0][4]), [["customer", "=", "CUST-1"], ["docstatus", "=", 1], ["is_return", "=", 0],
                                                    ["transaction_mode", "not in", ["Order", "Quotation", "AR-SO", "AR / Advance Payment"]]])
        self.assertEqual(json.loads(counts[1][4]), [["customer", "=", "CUST-1"], ["docstatus", "=", 1], ["is_return", "=", 0],
                                                    ["is_consolidated", "=", 0]])

    def test_a_back_office_sale_counts_as_bought_before(self):
        self.api.sales_by = {"https://shop.example": {("Sales Invoice", "CUST-1"): 1}}
        self.assertEqual(self.check(context(["WELCOME10"]))[1]["verdict"], "refuse")

    def test_both_ledgers_are_counted_at_once_and_added(self):
        self.api.sales_by = {"https://shop.example": {("POS Invoice", "CUST-1"): 1}}
        self.assertEqual(self.check(context(["WELCOME10"]))[1]["verdict"], "refuse")
        self.assertEqual(sorted(c[3] for c in self.api.calls if c[0] == "count"), ["POS Invoice", "Sales Invoice"])

    def test_a_canceled_first_order_is_no_purchase_and_the_orders_are_read_only_with_no_other_sale(self):
        """1.2.7: a canceled order stays submitted, and its cancel is a return against it."""
        self.api.oldest_by = {"Order": [order("INV-1")]}
        refused(self, self.check(context(["WELCOME10"]))[1], coupons.NEW_CUSTOMER, "WELCOME10")
        self.api.oldest_by = {"Order": [order("INV-1"), cancel("INV-1")]}
        self.assertEqual(self.check(context(["WELCOME10"])), (200, {"verdict": "allow"}))
        read = [c[3:] for c in self.api.calls if c[0] == "oldest"][-1]
        self.assertEqual(read, ("POS Invoice", app.ORDER_FIELDS, [["customer", "=", "CUST-1"], ["docstatus", "=", 1], ["transaction_mode", "=", "Order"]], app.OLDEST))
        self.api.calls.clear()
        self.api.sales_by = {"https://shop.example": {("Sales Invoice", "CUST-1"): 1}}
        self.assertEqual(self.check(context(["WELCOME10"]))[1]["verdict"], "refuse")
        self.assertFalse([c for c in self.api.calls if c[0] == "oldest"])

    def test_a_changed_first_order_keeps_its_coupon_and_the_oldest_sales_are_read_in_place_of_the_count(self):
        """1.2.6, from release 27.1.0: the till names the order that the change replaces."""
        ctx = dict(context(["WELCOME10"]), changes_order="INV-2")
        self.api.oldest_by = {"Order": [order("INV-1"), order("INV-2", "INV-1", "11")]}
        self.assertEqual(self.check(ctx), (200, {"verdict": "allow"}))
        reads = [c[3:] for c in self.api.calls if c[0] == "oldest"]
        self.assertEqual(sorted((r[0], r[1], r[3]) for r in reads), [("POS Invoice", ["name", "creation"], 1), ("POS Invoice", app.ORDER_FIELDS, app.OLDEST),
                                                                     ("Sales Invoice", ["name", "creation"], 1)])
        self.assertFalse([c for c in self.api.calls if c[0] == "count"])
        for ledger in ("Sale", "Sales Invoice"):          # bought at the till, or from the back office, before that order
            self.api.oldest_by[ledger] = [sold("S-1", "09")]
            refused(self, self.check(ctx)[1], coupons.NEW_CUSTOMER, "WELCOME10")
            del self.api.oldest_by[ledger]
        refused(self, self.check(dict(ctx, changes_order="INV-9"))[1], coupons.NEW_CUSTOMER, "WELCOME10")

    def held(self):
        self.api.rules_by = {"https://shop.example": HELD}
        self.api.lists = {"Spring list": ["CUST-1", "CUST-2"]}

    def test_a_lists_code_asks_for_a_number_and_never_for_a_member(self):
        self.held()
        self.assertEqual(self.check(context(["SPRING10"])), (200, {"verdict": "allow"}))
        self.assertEqual([c[0] for c in self.api.calls], ["rules", "count"])
        self.assertEqual(self.api.calls[1][3:], ("IVENDNEXT SEG Member", json.dumps([["segment", "=", "Spring list"], ["customer", "=", "CUST-1"]])))
        refused(self, self.check(context(["SPRING10"], customer="CUST-9"))[1], coupons.SENT_TO, "SPRING10", absent=("Spring list",))
        self.assertFalse([c for c in self.api.calls if c[0] == "oldest"])             # only a count ever names the members

    def test_a_list_with_nobody_or_of_another_name_is_refused_in_the_offices_words(self):
        self.held()
        for lists in ({}, {"Spring list": []}):
            self.api.lists = lists
            refused(self, self.check(context(["SPRING10"]))[1], coupons.TELL_OFFICE, "SPRING10")

    def test_the_members_refused_is_down_and_the_rest_of_the_app_works(self):
        """No Read on Segment member, or no Customer segments on the site: iVendNext answers 403 to both."""
        self.held()
        self.api.refuse_lists = True
        self.assertEqual(self.check(context(["SPRING10"])), (403, {"error": app.NOT_CONNECTED}))
        self.assertEqual(self.check(context(["ONCE5"])), (200, {"verdict": "allow"}))
        self.assertEqual(self.try_connection(), (403, {"error": app.NOT_CONNECTED}))
        self.api.rules_by = {"https://shop.example": RECORDS}
        self.clock.t += 61
        self.assertEqual(self.try_connection()[0], 200)                               # no rule names a segment: the right is not needed

    def test_a_first_use_is_one_read_and_a_second_is_refused(self):
        self.held()
        self.assertEqual(self.check(context(["ONCE5"])), (200, {"verdict": "allow"}))
        self.assertEqual([c[3:] for c in self.api.calls if c[0] == "oldest"], [("POS Invoice", [*app.ORDER_FIELDS, "transaction_mode"], [
            ["customer", "=", "CUST-1"], ["docstatus", "=", 1], ["is_return", "=", 0], ["transaction_mode", "not in", ["Quotation", "AR-SO", "AR / Advance Payment", "Delivery"]],
            ["Transaction Coupon", "coupon_name", "=", "ONCE5"]], app.OLDEST)])
        self.api.docs = {"ONCE5": [dict(order("S"), transaction_mode="Sale")]}
        self.api.calls.clear()
        refused(self, self.check(context(["ONCE5"]))[1], coupons.USED, "ONCE5")
        self.assertEqual(len(self.api.calls), 1)                                    # a sale is a use: nothing after it is read

    def test_an_order_with_the_code_is_judged_with_what_came_after_it(self):
        self.held()
        self.api.docs = {"ONCE5": [dict(order("O1"), transaction_mode="Order")]}
        refused(self, self.check(context(["ONCE5"]))[1], coupons.USED, "ONCE5")
        self.assertEqual(sorted(c[5][1:] for c in self.api.calls if c[0] == "oldest")[1:], [[["docstatus", "=", 1], ["transaction_mode", "=", "Order"], [f, "in", ["O1"]]]
                                                                                            for f in ("custom_pos_recall_reference", "return_against")])
        for later in (cancel("O1"), order("O2", "O1", "11")):                       # canceled; changed, and the code taken off
            self.api.later = [later]
            self.assertEqual(self.check(context(["ONCE5"])), (200, {"verdict": "allow"}))

    def test_a_changed_order_keeps_the_code_and_reads_nothing(self):
        self.held()
        self.api.docs = {"ONCE5": [dict(order("O1"), transaction_mode="Order")]}
        self.assertEqual(self.check(dict(context(["ONCE5"]), changes_order="O1")), (200, {"verdict": "allow"}))
        self.assertEqual([c[0] for c in self.api.calls], ["rules"])

    def test_a_refusal_stands_when_something_else_cannot_be_read(self):
        self.held()
        self.api.refuse_count = True
        self.assertEqual(self.check(context(["ALL"], customer="CUST-9"))[1]["verdict"], "refuse")
        self.assertEqual(self.check(context(["ALL"]))[0], 403)
        self.api.refuse_count, self.api.refuse_lists, self.api.docs = False, True, {"ALL": [dict(order("S"), transaction_mode="Sale")]}
        refused(self, self.check(context(["ALL"]))[1], coupons.USED, "ALL")          # no Read on Segment member, and the code was used

    def test_a_capped_coupon_is_refused_over_the_wire_and_reads_no_count(self):
        self.api.rules_by = {"https://shop.example": RECORDS + [
            {"name": "C100", "coupon": "C100", "enabled": 1, "first_purchase_only": 0, "customer_group": None,
             "spend_per_use": 1000.0}]}
        code, out = self.check(context(["C100"]))                       # one line of 12.50
        self.assertEqual(code, 200)
        refused(self, out, coupons.ADD_TO_SALE, "C100", amounts=("AED 1,000.00", "AED 12.50"))
        self.assertEqual([c[0] for c in self.api.calls], ["rules"])

    def test_a_retailer_on_1_0_1_is_answered_as_before(self):
        old = [{k: v for k, v in r.items() if k not in ("spend_per_use", "segment", "once_per_customer")} for r in RECORDS]   # its Rule has no such field
        self.api.rules_by = {"https://shop.example": old}
        self.assertEqual(self.check(context(["STAFF15"], group="Staff")), (200, {"verdict": "allow"}))
        self.assertEqual(self.check(context(["STAFF15"], group="Retail"))[1]["verdict"], "refuse")

    def test_the_sales_alone_refused_is_down_for_a_first_purchase_coupon_only(self):
        self.api.refuse_count = True
        self.assertEqual(self.check(context(["WELCOME10"])), (403, {"error": app.NOT_CONNECTED}))
        self.assertEqual(self.try_connection(), (403, {"error": app.NOT_CONNECTED}))
        self.assertEqual(self.check(context(["STAFF15"], group="Staff")), (200, {"verdict": "allow"}))   # no count needed

    def test_a_group_coupon_is_judged_from_the_rules(self):
        self.assertEqual(self.check(context(["STAFF15"], group="Retail"))[1]["verdict"], "refuse")
        self.assertEqual(self.check(context(["STAFF15"], group="Staff"))[1]["verdict"], "allow")

    def test_a_sale_with_no_coupon_reads_nothing(self):
        self.assertEqual(self.check(context([])), (200, {"verdict": "allow"}))
        self.assertEqual(self.api.calls, [])

    def test_the_check_takes_only_its_own_secret(self):
        self.assertEqual(self.check(context(["WELCOME10"]), secret="wrong")[0], 401)
        self.assertEqual(self.api.calls, [])

    def test_an_old_timestamp_is_refused(self):
        self.assertEqual(self.check(context(), ts=time.time() - 400)[0], 401)

    def test_a_changed_body_is_refused(self):
        raw = raw_of(context(["STAFF15"], group="Staff"))
        h = signed(raw, CHECK)
        self.assertEqual(self.svc.answer("/cpn/check", h, raw.replace(b"Staff", b"Staf2"))[0], 401)

    def test_a_body_it_cannot_read_is_a_400(self):
        raw = b'{"point":"check/1","context":{}}'
        self.assertEqual(self.svc.answer("/cpn/check", signed(raw, CHECK), raw)[0], 400)

    def test_an_unknown_route_is_a_404(self):
        raw = raw_of(context())
        self.assertEqual(self.svc.answer("/tgr/check", signed(raw, CHECK), raw)[0], 404)

    def test_the_rules_are_read_with_the_apps_key_and_kept_a_minute(self):
        self.check(context(["STAFF15"], group="Staff"))
        self.clock.t += 59
        self.check(context(["STAFF15"], group="Staff"))
        rules = [c for c in self.api.calls if c[0] == "rules"]
        self.assertEqual(rules, [("rules", "https://shop.example", "k:s", "PP CPN")])
        self.clock.t += 2
        self.check(context(["STAFF15"], group="Staff"))
        self.assertEqual(len([c for c in self.api.calls if c[0] == "rules"]), 2)

    def test_the_count_is_never_kept(self):
        self.check(context(["WELCOME10"]))
        self.api.sales_by = {"https://shop.example": {("POS Invoice", "CUST-1"): 1}}
        self.assertEqual(self.check(context(["WELCOME10"]))[1]["verdict"], "refuse")

    def test_the_shop_down_is_a_503_so_the_down_answer_applies(self):
        self.api.down = True
        self.assertEqual(self.check(context(["STAFF15"]))[0], 503)

    def test_the_count_down_is_a_503_never_an_allow(self):
        self.check(context(["STAFF15"], group="Staff"))        # the rules are kept
        self.api.down = True
        self.assertEqual(self.check(context(["WELCOME10"]))[0], 503)

    def test_the_orders_not_read_is_a_503_never_an_allow(self):
        def down(*a):
            raise app.ShopUnreadable("down")
        self.api.oldest = down
        self.assertEqual(self.check(context(["WELCOME10"]))[0], 503)

    def test_a_refused_key_is_down_never_a_verdict(self):
        self.api.refuse = True
        self.assertEqual(self.check(context(["WELCOME10"])), (403, {"error": app.NOT_CONNECTED}))
        self.assertEqual(self.check(context(["NO-RULE"])), (403, {"error": app.NOT_CONNECTED}))     # which coupons have a rule is not known
        self.assertEqual(self.check(context([])), (200, {"verdict": "allow"}))
        self.assertEqual(self.try_connection(), (403, {"error": app.NOT_CONNECTED}))
        self.api.refuse = False                       # Connect again: the rules hold at once, nothing of the refusal is kept
        self.assertEqual(self.check(context(["STAFF15"], group="Retail"))[1]["verdict"], "refuse")

    def test_a_test_call_passes_only_where_a_sale_could_be_judged(self):
        self.assertEqual(self.try_connection(), (200, {"test": "ok", "point": app.KEY}))
        self.assertEqual(sorted((c[0], c[3]) for c in self.api.calls), [("count", "POS Invoice"), ("count", "Sales Invoice"), ("oldest", "POS Invoice"), ("rules", "PP CPN")])
        self.assertTrue(all(["customer", "=", "-"] in (json.loads(c[4]) if c[0] == "count" else c[5]) for c in self.api.calls if c[0] != "rules"))   # nobody's; blank reads them all
        self.api.down = True
        self.assertEqual(self.try_connection()[0], 503)

    def test_rules_that_are_not_records_are_a_503(self):
        self.api.rules_by = {"https://shop.example": None}
        self.assertEqual(self.check(context(["WELCOME10"]))[0], 503)

    def test_the_prefix_names_the_rule_record_type(self):
        svc = app.Service(dict(ONE, CPN_PREFIX="IVENDNEXT CPN"), api=self.api, clock=self.clock)
        raw = raw_of(context(["STAFF15"], group="Staff"))
        svc.answer("/cpn/check", signed(raw, CHECK), raw)
        self.assertEqual(self.api.calls[-1][3], "IVENDNEXT CPN")


class TheButton(unittest.TestCase):
    """*Check the list* on a rule in Desk: how many can use the code, or the first thing to put right."""

    def setUp(self):
        self.api = Api()
        self.api.lists = {"Spring list": ["CUST-1", "CUST-2"]}
        self.svc = app.Service(ONE, api=self.api, clock=Clock())

    def press(self, segment="Spring list", secret=PRESS, body=None):
        raw = json.dumps(body or {"point": "desk_action/1", "context": {"v": 1, "records": [{"doctype": "PP CPN Rule", "name": "SPRING10", "fields": {"name": "SPRING10", "segment": segment}}]}}).encode()
        return self.svc.answer("/cpn/list", signed(raw, secret), raw)

    def says(self, *a):
        code, out = self.press(*a)
        self.assertEqual(code, 200)
        return out["message"]["level"], out["message"]["body"]

    def test_it_says_how_many_and_reads_nothing_else(self):
        level, body = self.says()
        self.assertEqual((level, "2 customers are on Spring list" in body), ("success", True))
        self.assertEqual([c[3:] for c in self.api.calls], [("IVENDNEXT SEG Member", json.dumps([["segment", "=", "Spring list"]]))])

    def test_it_says_the_first_thing_to_put_right(self):
        self.assertIn("Nobody is on Sprng list", self.says("Sprng list")[1])
        self.api.refuse_lists = True
        self.assertEqual(self.says(), ("warning", coupons.NOT_READ))
        for blank in ("", "  ", None):                  # Desk shows no button there
            self.assertEqual(self.press(blank)[0], 400)

    def test_it_takes_only_its_own_secret_and_a_press_it_can_read(self):
        self.assertEqual(self.press(secret=CHECK)[0], 401)
        self.assertEqual(self.press(body={"context": {}})[0], 400)
        self.assertEqual(self.api.calls, [])
        self.api.down = True
        self.assertEqual(self.press()[0], 503)

    def test_with_no_secret_of_its_own_nothing_is_answered(self):
        self.svc = app.Service({k: v for k, v in ONE.items() if k != "IVN_LIST_SECRET"}, api=self.api)
        for secret in ("", CHECK, PRESS):
            self.assertEqual(self.press(secret=secret)[0], 401)

    def test_a_renamed_segments_app_is_read_by_its_prefix(self):
        self.svc = app.Service(dict(ONE, CPN_SEGMENT_PREFIX="ACME SEG"), api=self.api)
        self.press()
        self.assertEqual(self.api.calls[-1][3], "ACME SEG Member")


class ManyShops(unittest.TestCase):
    A, B = "shop-a.ivendnext.com", "shop-b.ivendnext.com"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = shops.FileStore(os.path.join(self.tmp, "shops.json"))
        for site, n in ((self.A, "a"), (self.B, "b")):
            self.store.put(site, {"site": site, "url": f"https://{site}", "secrets": {
                "ivendnext_cpn:sub:coupons": f"check-{n}", "ivendnext_cpn:sub:list": f"list-{n}", "user:cpn@x": f"key-{n}:sec-{n}"}})
        self.store.put("shop-c.ivendnext.com", {"site": "shop-c.ivendnext.com", "url": "https://shop-c.ivendnext.com",
                                                "secrets": {"ivendnext_cpn:sub:coupons": "check-c", "ivendnext_cpn:sub:list": "list-c"}})     # no user key
        self.api = Api(rules={f"https://{self.A}": RECORDS, f"https://{self.B}": []},
                       sales={f"https://{self.A}": {("POS Invoice", "CUST-1"): 1}})
        self.svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_cpn", "CPN_PREFIX": "IVENDNEXT CPN"}, store=self.store,
                               api=self.api, clock=Clock())

    def check(self, secret, site, ctx=None):
        raw = raw_of(ctx or context(["WELCOME10"]))
        return self.svc.answer("/cpn/check", signed(raw, secret, site=site), raw)

    def test_each_shop_is_answered_from_its_own_rules_with_its_own_key(self):
        self.assertEqual(self.check("check-a", self.A)[1]["verdict"], "refuse")        # A: WELCOME10 ruled, CUST-1 bought
        self.assertEqual(self.check("check-b", self.B)[1]["verdict"], "allow")         # B: no rules
        seen = sorted({c[1:3] for c in self.api.calls})
        self.assertEqual(seen, [(f"https://{self.A}", "key-a:sec-a"), (f"https://{self.B}", "key-b:sec-b")])

    def test_the_button_answers_each_shop_from_its_own_lists_with_its_own_key(self):
        self.api.lists = {"Spring list": ["CUST-1"]}
        raw = json.dumps({"context": {"records": [{"fields": {"segment": "Spring list"}}]}}).encode()
        press = lambda secret, site: self.svc.answer("/cpn/list", signed(raw, secret, site=site), raw)      # noqa: E731
        self.assertIn("1 customer is on Spring list", press("list-a", self.A)[1]["message"]["body"])
        self.assertEqual(self.api.calls[-1][1:4], (f"https://{self.A}", "key-a:sec-a", "IVENDNEXT SEG Member"))
        self.api.calls.clear()
        for secret, site in (("check-a", self.A), ("list-b", self.A), ("list-a", self.B), ("list-a", "shop-z.ivendnext.com")):
            self.assertEqual(press(secret, site)[0], 401)
        self.assertEqual(press("list-c", "shop-c.ivendnext.com"), (200, coupons.message(coupons.NOT_READ)))
        self.assertEqual(self.api.calls, [])

    def test_another_shops_secret_is_refused(self):
        self.assertEqual(self.check("check-b", self.A)[0], 401)
        self.assertEqual(self.check("check-a", self.B)[0], 401)

    def test_a_site_the_app_does_not_know_and_no_site_are_refused(self):
        self.assertEqual(self.check("check-a", "shop-z.ivendnext.com")[0], 401)
        self.assertEqual(self.check("check-a", None)[0], 401)

    def test_a_shop_without_its_integration_key_is_down_never_a_verdict(self):
        self.assertEqual(self.check("check-c", "shop-c.ivendnext.com"), (403, {"error": app.NOT_CONNECTED}))
        h = {**signed(b"{}", "check-c", site="shop-c.ivendnext.com"), "X-iVendNext-Test": "1"}
        self.assertEqual(self.svc.answer("/cpn/check", h, b"{}"), (403, {"error": app.NOT_CONNECTED}))
        self.assertEqual(self.api.calls, [])

    def test_a_shop_without_its_key_and_no_coupon_is_still_allowed(self):
        raw = raw_of(context([]))
        self.assertEqual(self.svc.answer("/cpn/check", signed(raw, "check-c", site="shop-c.ivendnext.com"), raw),
                         (200, {"verdict": "allow"}))

    def test_the_rules_are_kept_per_shop(self):
        self.check("check-a", self.A)
        self.check("check-b", self.B)
        self.check("check-a", self.A)
        self.assertEqual(len([c for c in self.api.calls if c[0] == "rules"]), 2)

    def test_a_new_key_reads_the_rules_again(self):
        self.check("check-a", self.A)
        self.store.put(self.A, {"site": self.A, "url": f"https://{self.A}", "secrets": {
            "ivendnext_cpn:sub:coupons": "check-a", "user:cpn@x": "key-a2:sec-a2"}})
        self.check("check-a", self.A)
        self.assertEqual([c[2] for c in self.api.calls if c[0] == "rules"], ["key-a:sec-a", "key-a2:sec-a2"])


class ShopApi(unittest.TestCase):
    """``ShopApi`` against a stand-in shop on a local port: the key, the paths, a refusal, an error, no redirect."""

    @classmethod
    def setUpClass(cls):
        cls.seen = []

        class Shop(BaseHTTPRequestHandler):
            def do_GET(h):
                cls.seen.append((h.path, h.headers.get("Authorization")))
                path, q = h.path.split("?", 1)
                args = dict(urllib.parse.parse_qsl(q))
                if path.endswith("get_count"):
                    who = json.loads(args["filters"])[0][2]
                    code, body = {"CUST-1": (200, {"message": 4}), "CUST-0": (200, {"message": 0}),
                                  "BOOL": (200, {"message": True}), "TEXT": (200, {"message": "4"}),
                                  "DENIED": (403, {"exc_type": "PermissionError"}),
                                  "CUT": (200, None)}[who]
                elif "Redirect" in path:
                    h.send_response(302)
                    h.send_header("Location", f"http://{h.headers['Host']}/api/resource/PP%20CPN%20Rule?{q}")
                    h.end_headers()
                    return
                else:
                    code, body = {"/api/resource/PP%20CPN%20Rule": (200, {"data": RECORDS}),
                                  "/api/resource/POS%20Invoice": (200, {"data": [{"name": "INV-1"}]}),
                                  "/api/resource/Sales%20Invoice": (200, {"data": [{"creation": "x"}]}),
                                  "/api/resource/Gone%20Rule": (404, {"exc_type": "DoesNotExistError"}),
                                  "/api/resource/Locked%20Rule": (401, {"exc_type": "AuthenticationError"}),
                                  "/api/resource/Broken%20Rule": (500, {"exc_type": "x"})}[path]
                if body is None:                 # an answer cut short: more promised than sent
                    h.send_response(code)
                    h.send_header("Content-Length", "100")
                    h.end_headers()
                    h.wfile.write(b'{"mess')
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

    def test_the_oldest_sales_are_asked_for_oldest_first(self):
        api = app.ShopApi()
        self.assertEqual(api.oldest(self.url, "k:s", "POS Invoice", ["name"], [["customer", "=", "C"]], 50), [{"name": "INV-1"}])
        args = dict(urllib.parse.parse_qsl(self.seen[-1][0].split("?", 1)[1]))
        self.assertEqual((args["order_by"], args["limit_page_length"], json.loads(args["filters"])), ("creation asc", "50", [["customer", "=", "C"]]))
        self.assertNotIn("group_by", args)
        with self.assertRaises(app.ShopUnreadable):
            api.oldest(self.url, "k:s", "Sales Invoice", ["name"], [], 1)

    def test_a_sale_with_the_coupon_on_three_lines_is_asked_for_once(self):
        app.ShopApi().oldest(self.url, "k:s", "POS Invoice", ["name"], [["Transaction Coupon", "coupon_name", "=", "X"]], 50)
        self.assertEqual(dict(urllib.parse.parse_qsl(self.seen[-1][0].split("?", 1)[1]))["group_by"], "name")

    def test_reads_every_switched_on_rule_with_the_token(self):
        self.assertEqual(self.api.rules(self.url, "k:s", "PP CPN"), RECORDS)
        path, auth = self.seen[-1]
        self.assertEqual(auth, "token k:s")
        args = dict(urllib.parse.parse_qsl(path.split("?", 1)[1]))
        self.assertEqual((json.loads(args["filters"]), args["limit_page_length"]), ([["enabled", "=", 1]], "0"))
        self.assertEqual(json.loads(args["fields"]), ["*"])     # every field: a retailer on 1.0.1 has no spend_per_use

    def test_counts_through_the_shops_ivendnext_name(self):
        self.assertEqual(self.api.count(self.url, "k:s", "POS Invoice", [["customer", "=", "CUST-1"]]), 4)
        path, auth = self.seen[-1]
        self.assertTrue(path.startswith("/api/method/ivendnext_mpos.api.v1.get_count?"))
        self.assertEqual(dict(urllib.parse.parse_qsl(path.split("?", 1)[1]))["doctype"], "POS Invoice")
        self.assertEqual(self.api.count(self.url, "k:s", "POS Invoice", [["customer", "=", "CUST-0"]]), 0)

    def test_a_count_that_is_not_a_whole_number_is_unreadable(self):
        for who in ("BOOL", "TEXT"):
            with self.assertRaises(app.ShopUnreadable):
                self.api.count(self.url, "k:s", "POS Invoice", [["customer", "=", who]])

    def test_a_refusal_is_key_refused_and_an_error_or_404_is_unreadable(self):
        with self.assertRaises(app.KeyRefused):
            self.api.rules(self.url, "k:s", "Locked")
        with self.assertRaises(app.KeyRefused):
            self.api.count(self.url, "k:s", "POS Invoice", [["customer", "=", "DENIED"]])
        for prefix in ("Broken", "Gone"):
            with self.assertRaises(app.ShopUnreadable) as e:
                self.api.rules(self.url, "k:s", prefix)
            self.assertNotIsInstance(e.exception, app.KeyRefused)

    def test_a_cut_answer_is_unreadable(self):
        with self.assertRaises(app.ShopUnreadable):
            self.api.count(self.url, "k:s", "POS Invoice", [["customer", "=", "CUT"]])

    def test_a_redirect_is_not_followed(self):
        with self.assertRaises(app.ShopUnreadable):
            self.api.rules(self.url, "k:s", "Redirect")

    def test_nothing_listening_is_unreadable(self):
        with self.assertRaises(app.ShopUnreadable):
            self.api.rules("http://127.0.0.1:9", "k:s", "PP CPN")


class AsAFunction(unittest.TestCase):
    """The function entry (CitiXsys hosting): the load balancer's event in, its response out, the same answers."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = shops.FileStore(os.path.join(self.tmp, "shops.json"))
        self.store.put("shop-a.ivendnext.com", {"site": "shop-a.ivendnext.com", "url": "https://shop-a.ivendnext.com",
                                                "secrets": {"ivendnext_cpn:sub:coupons": "check-a", "user:cpn@x": "k:s"}})
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_cpn"}, store=self.store,
                          api=Api(rules={"https://shop-a.ivendnext.com": RECORDS}))
        self.entry = app.function.entry(lambda: svc, app.handle)

    def event(self, path, raw=b"", headers=None, method="POST", b64=False):
        return {"httpMethod": method, "path": path, "headers": {k.lower(): v for k, v in (headers or {}).items()},
                "body": base64.b64encode(raw).decode() if b64 else raw.decode(), "isBase64Encoded": b64}

    def test_health_a_signed_check_either_body_form_and_a_refusal(self):
        self.assertEqual(json.loads(self.entry(self.event("/health", method="GET"))["body"]), {"status": "ok"})
        raw = raw_of(context(["STAFF15"], group="Retail"))
        for b64 in (False, True):
            out = self.entry(self.event("/cpn/check", raw, signed(raw, "check-a", site="shop-a.ivendnext.com"), b64=b64))
            self.assertEqual((out["statusCode"], json.loads(out["body"])["verdict"]), (200, "refuse"))
        out = self.entry(self.event("/cpn/check", raw, signed(raw, "check-b", site="shop-a.ivendnext.com")))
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
            raw = raw_of(context(["STAFF15"], customer="SECRET-CUSTOMER", group="Retail"))
            req = urllib.request.Request(base + "/cpn/check", data=raw, headers=signed(raw, CHECK), method="POST")
            with urllib.request.urlopen(req, timeout=5) as r:
                self.assertEqual(json.loads(r.read())["verdict"], "refuse")
            bad = urllib.request.Request(base + "/cpn/check", data=raw, headers=signed(raw, "x"), method="POST")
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
        self.assertNotIn(CHECK, text)


class TestCall(unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py) at each signed point route: checked
    exactly as a real call to that route, then answered 200 {"test": "ok", "point": <key>} without the point's handler;
    a route the service does not have is 404."""
    BAD = b"not a call"          # a body the point's handler refuses: a real call with it is never answered 200

    def setUp(self):
        self.svc = app.Service(ONE, api=Api())       # a test call reads the site as a sale does, and judges nothing
        # route -> (the point's key as the site knows it, its secret)
        self.routes = {app.ROUTE: (app.KEY, CHECK), app.LIST_ROUTE: (app.LIST, PRESS)}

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
