"""S51's service over the wire: the call checked with the check's secret, the retailer's settings read with the app's key and
kept a minute, one retailer or many (the app template's
handshake), and the down cases the till turns into its down answer.

    python3 -m unittest discover -s samples/s51_refund_rules/tests -p 'test_*.py'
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
sys.path.append(str(HERE.parents[2] / "tools" / "contracts"))
import app  # noqa: E402
import shops  # noqa: E402
from test_rules import CARD, CASH, DOC, ONLINE, context, cut, line  # noqa: E402
from reading_point import ReadingPoint  # noqa: E402

CHECK, APPROVE = "check-secret-1", "check-secret-2"
ONE = {"IVN_CHECK_SECRET": CHECK, "IVN_APPROVE_SECRET": APPROVE, "IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}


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
    """A stand-in for the retailer's reads: settings keyed by the retailer's address; sales, refunds and requests by their
    fields; records every call."""

    def __init__(self, docs=None):
        self.docs = docs if docs is not None else {"https://shop.example": DOC}
        self.calls, self.down, self.fails = [], False, None
        self.sales, self.refunds, self.payments, self.requests = {}, [], [], []

    def rows(self, url, key, doctype, fields, filters, timeout):
        self.calls.append((doctype, tuple(fields)))
        if self.fails and self.fails in (doctype, fields[0]):
            raise app.ShopUnreadable("down")
        assert 0 < timeout <= app.READ_TIMEOUT
        by = {f[-3]: f[-1] for f in filters}
        if "name" in by:
            return [{k: self.sales[by["name"]].get(k) for k in fields}] if by["name"] in self.sales else []
        if "custom_sale_order_reference_number" in by:
            assert by["transaction_mode"] == "Order"
            return [{"name": n} for n, r in self.sales.items() if r["transaction_mode"] == "Order" and r.get("custom_sale_order_reference_number") == by["custom_sale_order_reference_number"]]
        if "pos_invoice" in by:         # as a site answers: the table is named, and a payment taken on the order comes too unless it is left out
            assert ["AR Payment", "pos_invoice", "in", by["pos_invoice"]] in filters and (doctype, by["transaction_mode"], by["docstatus"]) == ("POS Invoice", "AR-SO", 1)
            only = (lambda r: r["paid_amount"] < 0) if ["paid_amount", "<", 0] in filters else (lambda r: True)
            return [{k: r.get(k) for k in fields} for r in self.payments if r["order"] in by["pos_invoice"] and r["customer"] == by["customer"] and only(r)]
        if doctype == "POS Invoice":
            assert (by["is_return"], by["docstatus"]) == (1, 1)
            return [{k: r.get(k) for k in fields} for r in self.refunds if r["return_against"] in by["return_against"]]
        assert (doctype, by["finished_as"]) == ("PP RFR Refund Approval", "Approved")
        return [{"amount": r["amount"]} for r in self.requests if r["sale"] in by["sale"] and r["finished_as"] == "Approved"]

    def settings(self, url, key, prefix):
        self.calls.append(("settings", url, key, prefix))
        if self.down:
            raise app.ShopUnreadable("down")
        return self.docs.get(url)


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
        return self.svc.answer("/rfr/check", signed(raw, secret, ts), raw)

    def test_a_card_sales_refund_keeps_the_card_and_store_credit(self):
        code, out = self.check(context())
        self.assertEqual((code, out["verdict"], out["exclude_tenders"]), (200, "allow", [CASH, ONLINE]))
        self.assertTrue(out["reason"])          # a reason, in words the partner may change

    def test_the_settings_are_read_with_the_apps_key_and_kept_a_minute(self):
        self.check(context())
        self.clock.t += 59
        self.check(context(paid_by=(CASH,)))
        self.assertEqual(self.api.calls, [("settings", "https://shop.example", "k:s", "PP RFR")])
        self.clock.t += 2
        self.check(context())
        self.assertEqual(len([c for c in self.api.calls if c[0] == "settings"]), 2)

    def test_a_return_without_its_sale_reads_the_settings_alone(self):
        self.check(context(channel="none"))
        self.assertEqual([c[0] for c in self.api.calls], ["settings"])

    def test_a_sale_and_a_refund_of_nothing_read_nothing(self):
        self.assertEqual(self.check(context(stage="sale", lines=[line(qty=1)])), (200, {"verdict": "allow"}))
        self.assertEqual(self.check(context(grand=0)), (200, {"verdict": "allow"}))
        self.assertEqual(self.api.calls, [])

    def test_no_settings_record_lets_every_refund_through(self):
        self.api.docs = {"https://shop.example": None}
        self.assertEqual(self.check(context()), (200, {"verdict": "allow"}))

    def test_the_check_takes_only_its_own_secret(self):
        self.assertEqual(self.check(context(), secret="wrong")[0], 401)
        self.assertEqual(self.api.calls, [])

    def test_an_old_timestamp_is_refused(self):
        self.assertEqual(self.check(context(), ts=time.time() - 400)[0], 401)

    def test_a_changed_body_is_refused(self):
        raw = raw_of(context())
        h = signed(raw, CHECK)
        self.assertEqual(self.svc.answer("/rfr/check", h, raw.replace(b"Credit Card", b"Cash Card")[:])[0], 401)

    def test_a_body_it_cannot_read_is_a_400(self):
        raw = b'{"point":"check/1","context":{"v":1,"stage":"return"}}'
        self.assertEqual(self.svc.answer("/rfr/check", signed(raw, CHECK), raw)[0], 400)

    def test_an_unknown_route_is_a_404(self):
        raw = raw_of(context())
        self.assertEqual(self.svc.answer("/rsd/check", signed(raw, CHECK), raw)[0], 404)

    def test_the_retailer_down_is_a_503_so_the_down_answer_applies(self):
        self.api.down = True
        self.assertEqual(self.check(context())[0], 503)
        self.assertNotIn("-", self.svc.kept)

    def test_settings_that_are_not_a_record_are_a_503(self):
        self.api.docs = {"https://shop.example": []}
        self.assertEqual(self.check(context())[0], 503)

    def test_the_library_copy_never_starts_without_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_rfr"}, store=object(), api=self.api)

    def test_the_prefix_names_the_settings_record_type(self):
        svc = app.Service(dict(ONE, RFR_PREFIX="IVENDNEXT RFR"), api=self.api, clock=self.clock)
        raw = raw_of(context())
        svc.answer("/rfr/check", signed(raw, CHECK), raw)
        self.assertIn(("settings", "https://shop.example", "k:s", "IVENDNEXT RFR"), self.api.calls)


def refund(amount, against="ACC-PSINV-1", key="other", mode="Sale Return", paid=0, held=0):
    return {"return_against": against, "transaction_mode": mode, "grand_total": -amount, "paid_amount": -paid, "custom_ar_payment_total": -(held or paid), "custom_mpos_idempotency_key": key}


def payback(amount, order="ORD-1", key="other"):
    """Money paid back at the till on an order or a plan that now costs less: no goods, no ``return_against``."""
    return {"order": order, "customer": context()["customer"], "transaction_mode": "AR-SO", "grand_total": 0, "paid_amount": -amount, "custom_mpos_idempotency_key": key}


def request(amount, sale="ACC-PSINV-1", finished_as="Approved"):
    return {"sale": sale, "amount": amount, "finished_as": finished_as}


class Limits(unittest.TestCase):
    """The two checks with limits: from 100 a manager at the till, from 250 a request in Desk (AED)."""
    SET = dict(DOC, same_methods=0, without_sale=[], till_from=100, desk_from=250, limit_currency="AED")

    def setUp(self):
        self.api = Api({"https://shop.example": self.SET})
        self.svc = app.Service(ONE, api=self.api)

    def both(self, minor, lines=None, **kw):
        """What each check says of a refund: its verdict, or the status when it gave none."""
        raw, out = raw_of(context(grand=-minor, lines=lines, **kw)), []
        for path, secret in (("/rfr/check", CHECK), ("/rfr/approve", APPROVE)):
            code, got = self.svc.answer(path, signed(raw, secret), raw)
            out.append(got["verdict"] if code == 200 else code)
        return out

    def test_each_limit(self):
        for minor, want in ((9999, ["allow", "allow"]), (10000, ["allow", "approve"]), (24999, ["allow", "approve"]), (25000, ["refuse", "approve"])):
            self.assertEqual(self.both(minor), want, minor)

    def test_a_refund_in_parts_meets_the_same_limits(self):
        self.api.refunds = [refund(60), refund(500, against="ACC-PSINV-2")]
        self.assertEqual(self.both(3999), ["allow", "allow"])
        self.assertEqual(self.both(4000), ["allow", "approve"])
        self.api.refunds.append(refund(150))
        self.assertEqual(self.both(4000), ["refuse", "approve"])

    def test_the_refund_in_hand_is_not_counted_twice(self):         # asked again after it was booked
        self.api.refunds = [refund(240, key="r-1")]
        self.assertEqual(self.both(24000), ["allow", "approve"])

    def test_only_an_approved_request_for_this_sale_covers_it(self):
        for waiting in ([request(300, finished_as=None)], [request(300, finished_as="Rejected")], [request(300, sale="ACC-PSINV-2")], [request(249.99)]):
            self.api.requests = waiting
            self.assertEqual(self.both(25000), ["refuse", "approve"], waiting)
        self.api.requests = [request(150), request(150)]             # two approvals are never added up
        self.assertEqual(self.both(25000), ["refuse", "approve"])
        self.api.requests = [request(10), request(250)]
        self.assertEqual(self.both(25000), ["allow", "allow"])

    def test_requests_are_read_only_from_a_limit(self):
        self.both(9999)
        self.assertEqual({c[0] for c in self.api.calls}, {"settings", "POS Invoice"})
        self.assertEqual(len([c for c in self.api.calls if c[0] == "POS Invoice"]), 4)      # each check: the sale, then its refunds

    def test_an_orders_delivered_goods_are_summed_against_the_order(self):
        self.api.sales = {"DLV-1": {"transaction_mode": "Delivery", "custom_deliver_against": "ORD-1"}}
        self.api.refunds = [refund(200, against="ORD-1")]
        self.assertEqual(self.both(5000, channel="order", invoice="DLV-1"), ["refuse", "approve"])
        for name in ("ORD-1", "DLV-1"):              # the request may name either
            self.api.requests = [request(250, sale=name)]
            self.assertEqual(self.both(5000, channel="order", invoice="DLV-1"), ["allow", "allow"], name)

    def test_goods_paid_now_and_handed_over_later_are_summed_against_their_sale(self):
        self.api.sales = {"DLV-9": {"transaction_mode": "Delivery", "custom_deliver_against": "ACC-PSINV-1"}}
        self.api.refunds = [refund(200)]
        self.assertEqual(self.both(5000, invoice="DLV-9"), ["refuse", "approve"])
        self.api.requests = [request(250)]
        self.assertEqual(self.both(5000, invoice="DLV-9"), ["allow", "allow"])

    def test_a_canceled_part_of_the_order_counts_for_the_money_that_went_back(self):     # its credit note carries the goods' whole value
        self.api.sales = {"DLV-1": {"transaction_mode": "Delivery", "custom_deliver_against": "ORD-1"}}
        self.api.refunds = [refund(400, against="ORD-1", mode="Order", paid=50)]
        self.assertEqual(self.both(4999, channel="order", invoice="DLV-1"), ["allow", "allow"])
        self.assertEqual(self.both(5000, channel="order", invoice="DLV-1"), ["allow", "approve"])

    def test_money_the_store_kept_on_a_cancel_does_not_count(self):         # a plan's fee, or a cancel in Desk that paid out less than it held
        for invoice, channel in (("ORD-1", "layaway"), ("ORD-1", "order")):
            self.api.sales = {"ORD-1": {"transaction_mode": "Order", "custom_deliver_against": None}}
            self.api.refunds = [refund(200, against="ORD-1", mode="Order", paid=50, held=100)]
            self.assertEqual(self.both(4999, channel=channel, invoice=invoice), ["allow", "allow"])
            self.assertEqual(self.both(5000, channel=channel, invoice=invoice), ["allow", "approve"])
            self.api.refunds = [refund(200, against="ORD-1", mode="Order", paid=0, held=100)]
            self.assertEqual(self.both(9999, channel=channel, invoice=invoice), ["allow", "allow"])

    def test_an_orders_pay_back_counts(self):
        self.api.sales = {"DLV-1": {"transaction_mode": "Delivery", "custom_deliver_against": "ORD-1"}}
        self.api.refunds = [refund(100, against="ORD-1", mode="Order", paid=0, held=100)]        # canceled in Desk with nothing paid out
        self.api.payments = [payback(100), payback(500, order="ORD-2"), payback(-60)]            # then paid back at the till; 60 was an instalment
        self.assertEqual(self.both(14999, channel="order", invoice="DLV-1"), ["allow", "approve"])
        self.assertEqual(self.both(15000, channel="order", invoice="DLV-1"), ["refuse", "approve"])
        self.api.refunds, self.api.payments = [], [payback(240)]
        self.assertEqual(self.both(1000, channel="layaway", invoice="ORD-1"), ["refuse", "approve"])
        self.api.payments = [payback(240, key="r-1")]                                            # this one, asked again after it was booked
        self.assertEqual(self.both(9999, channel="layaway", invoice="ORD-1"), ["allow", "allow"])

    def test_a_changed_order_is_one_order(self):            # each change is a new document on the same Sales Order; Desk may pay back on the first
        self.api.sales = {"DLV-1": {"transaction_mode": "Delivery", "custom_deliver_against": "ORD-1B", "custom_sale_order_reference_number": "SO-1"},
                          "ORD-1": {"transaction_mode": "Order", "custom_sale_order_reference_number": "SO-1"},
                          "ORD-1B": {"transaction_mode": "Order", "custom_sale_order_reference_number": "SO-1"},
                          "ORD-2": {"transaction_mode": "Order", "custom_sale_order_reference_number": "SO-2"}}
        self.api.payments = [payback(100), payback(500, order="ORD-2")]
        self.assertEqual(self.both(14999, channel="order", invoice="DLV-1"), ["allow", "approve"])
        self.assertEqual(self.both(15000, channel="order", invoice="DLV-1"), ["refuse", "approve"])
        self.assertEqual(self.both(15000, channel="layaway", invoice="ORD-1B"), ["refuse", "approve"])

    def test_only_an_order_is_asked_for_pay_backs(self):
        self.both(9999)
        self.assertEqual(len([c for c in self.api.calls if c[0] == "POS Invoice"]), 4)
        self.api.calls.clear()
        self.both(9999, channel="order")
        self.assertEqual(len([c for c in self.api.calls if c[0] == "POS Invoice"]), 6)

    def test_a_discounted_line_of_an_order_is_paid_back_only_before_its_goods_are_handed_over(self):
        self.api.docs["https://shop.example"] = dict(DOC, same_methods=0, no_discounted=1)
        self.api.sales = {"ORD-1": {"transaction_mode": "Order", "custom_deliver_against": None},
                          "DLV-1": {"transaction_mode": "Delivery", "custom_deliver_against": "ORD-1"}}
        lines = [cut(discount_minor=-499)]
        self.assertEqual(self.both(100, lines, channel="order", invoice="ORD-1"), ["allow", "allow"])
        self.assertEqual(self.both(100, lines, channel="order", invoice="DLV-1"), ["refuse", "allow"])
        self.api.calls.clear()
        self.assertEqual(self.both(100, lines), ["refuse", "allow"])
        self.assertEqual(self.api.calls, [])            # a sale's own line: refused with no read

    def test_without_its_sale_a_manager_signs_and_nobody_is_refused(self):
        self.assertEqual(self.both(900000, channel="none"), ["allow", "approve"])
        self.assertEqual([c[0] for c in self.api.calls], ["settings"])

    def test_the_sales_refunds_unread(self):
        self.api.fails = "POS Invoice"
        self.assertEqual(self.both(9999), [503, 503])            # nobody knows what went back before
        self.assertEqual(self.both(10000), [503, "approve"])     # large enough by itself: the manager is asked all the same
        self.api.fails = "PP RFR Refund Approval"
        self.assertEqual(self.both(25000), [503, "approve"])

    def test_a_field_left_out_is_a_right_not_given(self):
        real = self.api.rows
        self.api.rows = lambda *a: [{"name": "ACC-PSINV-9"}] if a[2] == "POS Invoice" else real(*a)
        self.assertEqual(self.both(9999), [503, 503])

    def test_the_reads_stop_in_time(self):
        self.addCleanup(setattr, app, "ANSWER_S", app.ANSWER_S)
        app.ANSWER_S = -1
        self.assertEqual(self.both(9999), [503, 503])

    def test_no_limit_reads_nothing_of_the_sale(self):           # a retailer on the listed version, or with the new fields blank
        for more in ({}, {"till_from": 0, "desk_from": 0, "no_discounted": 0}):
            self.api.docs["https://shop.example"] = dict(DOC, **more)
            self.svc.kept.clear()
            self.api.calls.clear()
            self.assertEqual(self.both(900000), ["allow", "allow"])
            self.assertEqual(self.both(900000, channel="order"), ["allow", "allow"])
            self.assertEqual([c[0] for c in self.api.calls], ["settings"])

    def test_each_check_takes_only_its_own_secret(self):
        raw = raw_of(context())
        self.assertEqual(self.svc.answer("/rfr/check", signed(raw, APPROVE), raw)[0], 401)
        self.assertEqual(self.svc.answer("/rfr/approve", signed(raw, CHECK), raw)[0], 401)

    def test_without_its_secret_the_second_check_answers_nobody(self):
        svc = app.Service({k: v for k, v in ONE.items() if k != "IVN_APPROVE_SECRET"}, api=self.api)
        raw = raw_of(context())
        self.assertEqual(svc.answer("/rfr/approve", signed(raw, ""), raw)[0], 401)


class ManyShops(unittest.TestCase):
    A, B = "shop-a.ivendnext.com", "shop-b.ivendnext.com"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = shops.FileStore(os.path.join(self.tmp, "shops.json"))
        for site, n in ((self.A, "a"), (self.B, "b")):
            self.store.put(site, {"site": site, "url": f"https://{site}", "secrets": {
                "ivendnext_rfr:sub:refunds": f"check-{n}", "user:rfr@x": f"key-{n}:sec-{n}"}})
        self.store.put("shop-c.ivendnext.com", {"site": "shop-c.ivendnext.com", "url": "https://shop-c.ivendnext.com",
                                                "secrets": {"ivendnext_rfr:sub:refunds": "check-c"}})     # no user key
        self.api = Api(docs={f"https://{self.A}": DOC, f"https://{self.B}": None})
        self.svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_rfr", "RFR_PREFIX": "IVENDNEXT RFR"}, store=self.store,
                               api=self.api, clock=Clock())

    def check(self, secret, site, ctx=None):
        raw = raw_of(ctx or context())
        return self.svc.answer("/rfr/check", signed(raw, secret, site=site), raw)

    def test_each_retailer_is_answered_from_its_own_settings_with_its_own_key(self):
        self.assertIn("exclude_tenders", self.check("check-a", self.A)[1])     # A: the methods rule on
        self.assertEqual(self.check("check-b", self.B)[1], {"verdict": "allow"})     # B: no settings record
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

    def test_the_settings_are_kept_per_retailer(self):
        self.check("check-a", self.A)
        self.check("check-b", self.B)
        self.check("check-a", self.A)
        self.assertEqual(len([c for c in self.api.calls if c[0] == "settings"]), 2)

    def test_a_new_key_reads_the_settings_again(self):
        self.check("check-a", self.A)
        self.store.put(self.A, {"site": self.A, "url": f"https://{self.A}", "secrets": {
            "ivendnext_rfr:sub:refunds": "check-a", "user:rfr@x": "key-a2:sec-a2"}})
        self.check("check-a", self.A)
        self.assertEqual([c[2] for c in self.api.calls if c[0] == "settings"], ["key-a:sec-a", "key-a2:sec-a2"])


class ShopApi(unittest.TestCase):
    """``ShopApi`` against a stand-in retailer on a local port: the key, the path, a missing record, a refusal, no redirect."""

    @classmethod
    def setUpClass(cls):
        cls.seen = []
        doc = {"data": DOC}

        class Shop(BaseHTTPRequestHandler):
            def do_GET(h):
                cls.seen.append((h.path, h.headers.get("Authorization")))
                path = h.path.partition("?")[0]
                if "Redirect" in path:
                    h.send_response(302)
                    h.send_header("Location", f"http://{h.headers['Host']}/api/resource/PP%20RFR%20Settings/Default")
                    h.end_headers()
                    return
                code, body = {"/api/resource/PP%20RFR%20Settings/Default": (200, doc),
                              "/api/resource/POS%20Invoice": (200, {"data": [{"grand_total": -5.0}]}),
                              "/api/resource/Odd%20List": (200, {"data": {}}),
                              "/api/resource/None%20Settings/Default": (404, {"exc_type": "DoesNotExistError"}),
                              "/api/resource/Locked%20Settings/Default": (403, {"exc_type": "PermissionError"}),
                              "/api/resource/Broken%20Settings/Default": (500, {"exc_type": "x"}),
                              "/api/resource/Cut%20Settings/Default": (200, None),
                              "/api/resource/Empty%20Settings/Default": (200, {"data": None}),
                              "/api/resource/Odd%20Settings/Default": (200, {"message": "ok"}),
                              }[path]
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

    def test_reads_the_default_settings_record_with_the_token(self):
        self.assertEqual(self.api.settings(self.url, "k:s", "PP RFR"), DOC)
        self.assertEqual(self.seen[-1], ("/api/resource/PP%20RFR%20Settings/Default?", "token k:s"))

    def test_no_settings_record_is_none(self):
        self.assertIsNone(self.api.settings(self.url, "k:s", "None"))

    def test_a_refusal_an_error_a_cut_answer_or_a_200_without_a_record_is_unreadable(self):
        for prefix in ("Locked", "Broken", "Cut", "Empty", "Odd"):
            with self.assertRaises(app.ShopUnreadable):
                self.api.settings(self.url, "k:s", prefix)

    def test_records_are_asked_for_by_field_and_filter(self):
        out = self.api.rows(self.url, "k:s", "POS Invoice", ["grand_total"], [["return_against", "in", ["A", "B"]]])
        self.assertEqual(out, [{"grand_total": -5.0}])
        path, _, query = self.seen[-1][0].partition("?")
        self.assertEqual((path, urllib.parse.parse_qs(query)), ("/api/resource/POS%20Invoice", {
            "fields": ['["grand_total"]'], "filters": ['[["return_against", "in", ["A", "B"]]]'], "limit_page_length": ["0"]}))
        with self.assertRaises(app.ShopUnreadable):
            self.api.rows(self.url, "k:s", "Odd List", ["x"], [])

    def test_a_refused_key_is_named_apart_from_an_outage(self):
        with self.assertRaises(app.KeyRefused):
            self.api.settings(self.url, "k:s", "Locked")
        with self.assertRaises(app.ShopUnreadable) as e:
            self.api.settings(self.url, "k:s", "Broken")
        self.assertNotIsInstance(e.exception, app.KeyRefused)

    def test_a_redirect_is_not_followed(self):
        with self.assertRaises(app.ShopUnreadable):
            self.api.settings(self.url, "k:s", "Redirect")

    def test_nothing_listening_is_unreadable(self):
        with self.assertRaises(app.ShopUnreadable):
            self.api.settings("http://127.0.0.1:9", "k:s", "PP RFR")


class AsAFunction(unittest.TestCase):
    """The function entry (CitiXsys hosting): the load balancer's event in, its response out, the same answers."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = shops.FileStore(os.path.join(self.tmp, "shops.json"))
        self.store.put("shop-a.ivendnext.com", {"site": "shop-a.ivendnext.com", "url": "https://shop-a.ivendnext.com",
                                                "secrets": {"ivendnext_rfr:sub:refunds": "check-a", "user:rfr@x": "k:s"}})
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_rfr", "RFR_PREFIX": "IVENDNEXT RFR"}, store=self.store,
                          api=Api(docs={"https://shop-a.ivendnext.com": dict(DOC, store_credit="")}))
        self.entry = app.function.entry(lambda: svc, app.handle)

    def event(self, path, raw=b"", headers=None, method="POST", b64=False):
        return {"httpMethod": method, "path": path, "headers": {k.lower(): v for k, v in (headers or {}).items()},
                "body": base64.b64encode(raw).decode() if b64 else raw.decode(), "isBase64Encoded": b64}

    def test_health_a_signed_check_either_body_form_and_a_refusal(self):
        self.assertEqual(json.loads(self.entry(self.event("/health", method="GET"))["body"]), {"status": "ok"})
        raw = raw_of(context())
        for b64 in (False, True):
            out = self.entry(self.event("/rfr/check", raw, signed(raw, "check-a", site="shop-a.ivendnext.com"), b64=b64))
            self.assertEqual(out["statusCode"], 200)
            self.assertEqual(json.loads(out["body"])["exclude_tenders"], ["Cash", "Store Credit", "Online Refund"])
        out = self.entry(self.event("/rfr/check", raw, signed(raw, "check-b", site="shop-a.ivendnext.com")))
        self.assertEqual(out["statusCode"], 401)

    def test_the_module_entry_is_the_templates(self):
        self.assertTrue(callable(app.lambda_handler))


class OverTheWire(unittest.TestCase):
    """The real server on a local port: health, a signed check, and one log line that carries no retailer data."""

    def test_health_a_signed_check_and_a_clean_log(self):
        log = io.StringIO()
        srv = app.make_server(app.Service(ONE, api=Api()), 0, log=log)
        srv.daemon_threads = False   # server_close() then waits for each call's thread, which writes its log line after answering
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            with urllib.request.urlopen(base + "/health", timeout=5) as r:
                self.assertEqual(json.loads(r.read()), {"status": "ok"})
            ctx = context(paid_by=(CASH, CARD, ONLINE))
            ctx["customer"] = "SECRET-CUSTOMER"
            raw = raw_of(ctx)
            req = urllib.request.Request(base + "/rfr/check", data=raw, headers=signed(raw, CHECK), method="POST")
            with urllib.request.urlopen(req, timeout=5) as r:
                self.assertEqual(json.loads(r.read()), {"verdict": "allow"})
            bad = urllib.request.Request(base + "/rfr/check", data=raw, headers=signed(raw, "x"), method="POST")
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
        self.assertNotIn("ACC-PSINV-1", text)
        self.assertNotIn(CHECK, text)


class TestCall(ReadingPoint, unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py), with the tests every point that reads the site shares."""
    ROUTES = {app.ROUTE: (app.KEY, CHECK), app.ROUTE2: (app.KEY2, APPROVE)}
    READS = dict.fromkeys(ROUTES, {"PP RFR Settings"})

    def make(self, url):
        return app.Service({**ONE, "IVN_SHOP_URL": url})

    def warm(self):
        self.svc.settings("-", self.svc.shop)


class TestCallWithALimit(TestCall):
    """With a limit set, a test reads what a refund at the limit reads."""
    READS = dict.fromkeys(TestCall.ROUTES, {"PP RFR Settings", "POS Invoice", "PP RFR Refund Approval"})
    DATA = {"PP RFR Settings": {"name": "Default", "desk_from": 250}}


class TestCallWithTheDiscountRule(TestCallWithALimit):
    """So does a test where discounted lines are refused: an order's refund reads what became of its goods."""
    DATA = {"PP RFR Settings": {"name": "Default", "no_discounted": 1}}


if __name__ == "__main__":
    unittest.main()
