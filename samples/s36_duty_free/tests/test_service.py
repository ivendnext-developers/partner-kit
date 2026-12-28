"""S36's service over the wire: the call checked with the check's secret, the shop's settings and item groups read with
the app's key and kept a minute, the basket's items and the passenger's earlier sales read live, one shop or many (the app
template's handshake), and the down cases the till turns into its down answer.

    python3 -m unittest discover -s samples/s36_duty_free/tests -p 'test_*.py'
"""

import base64
import hashlib
import hmac
import http.client
import io
import json
import os
import signal
import socket
import subprocess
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
import dutyfree  # noqa: E402
import shops  # noqa: E402
from test_counted import back, doc, hand_over, order  # noqa: E402
from test_rules import GROUPS, NOW, PASS, SETTINGS, bcbp, context, leg, line  # noqa: E402

CHECK = "check-secret-1"
URL = "https://shop.example"
ONE = {"IVN_CHECK_SECRET": CHECK, "IVN_SHOP_URL": URL, "IVN_SHOP_KEY": "k:s"}
ITEMS = [{"name": "WHISKY-1L", "stock_uom": "Nos", "pp_dfa_counts_as": 1},
         {"name": "VODKA-75", "stock_uom": "Nos", "pp_dfa_counts_as": 0.75},
         {"name": "CIG-CARTON", "stock_uom": "Nos", "pp_dfa_counts_as": 200},
         {"name": "GIN", "stock_uom": "Nos", "pp_dfa_counts_as": None},
         {"name": "BEER", "stock_uom": "Bottle", "pp_dfa_counts_as": 0.5}]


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
    """A stand-in for the shop's reads, keyed by the shop's address; records every call."""

    def __init__(self):
        self.settings_by = {URL: [SETTINGS]}
        self.groups_by = {URL: GROUPS}
        self.items_by = {URL: ITEMS}
        self.uoms_by = {"BEER": [("Bottle", 1), ("Case", 6)]}
        self.open = []                      # the customer's open orders
        self.sales = []                     # the lines of the passenger's till documents (test_counted's ``doc``)
        self.calls, self.down, self.refuse, self.refuse_sales = [], False, False, False

    def _gate(self, what=""):
        if self.refuse or (self.refuse_sales and what == "sales"):
            raise app.KeyRefused("403")
        if self.down:
            raise app.ShopUnreadable("down")

    def settings(self, url, key, prefix):
        self.calls.append(("settings", url, key, prefix))
        self._gate()
        return self.settings_by.get(url)

    def groups(self, url, key, prefix):
        self.calls.append(("groups", url, key, prefix))
        self._gate()
        return self.groups_by.get(url)

    def items(self, url, key, prefix, codes):
        self.calls.append(("items", url, key, tuple(codes)))
        self._gate()
        return [i for i in self.items_by.get(url, []) if i["name"] in codes]

    def uoms(self, url, key, codes):
        self.calls.append(("uoms", url, key, tuple(codes)))
        self._gate()
        return [{"name": c, "unit": u, "holds": n} for c in codes for u, n in self.uoms_by.get(c, [(None, None)])]     # no unit: one blank row

    def open_orders(self, url, key, customer):
        self.calls.append(("open_orders", url, key, customer))
        self._gate("sales")
        return self.open

    def earlier(self, url, key, attribute, like):
        self.calls.append(("earlier", url, key, attribute, like))
        self._gate("sales")
        return self.sales


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class OneShop(unittest.TestCase):
    def setUp(self):
        self.api, self.clock = Api(), Clock()
        self.svc = app.Service(ONE, api=self.api, clock=self.clock, now=lambda: NOW)

    def check(self, ctx, secret=CHECK, ts=None):
        raw = raw_of(ctx)
        return self.svc.answer("/dfa/check", signed(raw, secret, ts), raw)

    def verdict(self, ctx):
        return self.check(ctx)[1]

    def test_a_pass_from_here_today_within_the_allowance_is_allowed(self):
        self.assertEqual(self.check(context([line("WHISKY-1L", "Whisky", 2)])), (200, {"verdict": "allow"}))

    def test_no_pass_is_refused_without_reading_the_shop(self):
        self.assertEqual(self.verdict(context(pass_text="")), {"verdict": "refuse", "reason": app.dutyfree.NO_PASS})
        self.assertEqual(self.api.calls, [])

    def test_a_pass_from_elsewhere_or_another_day_is_refused(self):
        self.assertIn("from LHR", self.verdict(context(pass_text=bcbp(leg("LHR", "DXB"))))["reason"])
        self.assertEqual(self.verdict(context(pass_text=bcbp(leg(day=200))))["reason"], app.dutyfree.OTHER_DAY)

    def test_the_airports_day_comes_from_the_settings(self):
        late = NOW + 9.5 * 3600                     # 21:30 UTC: already the 23rd in Dubai (UTC+4)
        svc = app.Service(ONE, api=self.api, clock=self.clock, now=lambda: late)
        raw = raw_of(context(pass_text=bcbp(leg(day=295))))
        self.assertEqual(svc.answer("/dfa/check", signed(raw, CHECK), raw)[1]["reason"], app.dutyfree.OTHER_DAY)
        raw = raw_of(context(pass_text=bcbp(leg(day=297))))
        self.assertEqual(svc.answer("/dfa/check", signed(raw, CHECK), raw)[1], {"verdict": "allow"})

    def test_past_the_allowance_is_refused_counting_each_items_measure(self):
        out = self.verdict(context([line("WHISKY-1L", "Whisky", 2), line("VODKA-75", "Spirits", 3)]))
        self.assertEqual(out["reason"], "Spirits: 4.25 litres on this boarding pass; the allowance is 4. Take some off the sale.")
        self.assertEqual(self.verdict(context([line("CIG-CARTON", "Tobacco", 2)])), {"verdict": "allow"})
        self.assertIn("Tobacco: 600 cigarettes", self.verdict(context([line("CIG-CARTON", "Tobacco", 3)]))["reason"])

    def test_an_item_with_no_measure_counts_one_per_unit(self):
        self.assertEqual(self.verdict(context([line("GIN", "Spirits", 4)])), {"verdict": "allow"})
        self.assertIn("Spirits: 5 litres", self.verdict(context([line("GIN", "Spirits", 5)]))["reason"])

    def test_a_line_in_another_unit_counts_its_stock_units(self):
        self.api.groups_by[URL] = GROUPS + [{"name": "Beer", "lft": 13, "rgt": 14, "pp_dfa_allowance": 4, "pp_dfa_unit": "litres"}]
        self.assertIn("Beer: 6 litres", self.verdict(context([line("BEER", "Beer", 2, uom="Case")]))["reason"])
        self.assertEqual(self.verdict(context([line("BEER", "Beer", 8, uom="Bottle")])), {"verdict": "allow"})
        self.assertEqual([c[3] for c in self.api.calls if c[0] == "uoms"], [("BEER",)])     # read only for the other unit

    def test_the_units_of_every_such_item_are_read_once_and_a_unit_that_is_not_the_items_is_a_503(self):
        self.api.groups_by[URL] = GROUPS + [{"name": "Beer", "lft": 13, "rgt": 14, "pp_dfa_allowance": 30, "pp_dfa_unit": "litres"}]
        self.api.items_by[URL] = ITEMS + [{"name": "ALE", "stock_uom": "Bottle"}, {"name": "CIDER", "stock_uom": "Bottle"}]
        self.api.uoms_by["ALE"] = [("Bottle", 1), ("Case", 12)]
        both = [line("BEER", "Beer", 2, uom="Case"), line("ALE", "Beer", 2, uom="Case"), line("ALE", "Beer", 5, uom="Bottle")]
        self.assertIn("Beer: 35 litres", self.verdict(context(both))["reason"])                 # 6, 24 and 5
        self.assertEqual([c[3] for c in self.api.calls if c[0] == "uoms"], [("ALE", "BEER")])
        for code, uom in (("BEER", "Pallet"), ("CIDER", "Case")):                # another item's unit; an item with no unit at all
            self.assertEqual(self.check(context([line(code, "Beer", 1, uom=uom)]))[0], 503)

    def test_the_passengers_earlier_sales_on_the_same_pass_count(self):
        self.api.sales = [doc("POS-1", "Sale", 3), doc("POS-2", "Sale", 9, item="BREAD", group="Food")]
        self.assertEqual(self.verdict(context([line("WHISKY-1L", "Whisky", 1)])), {"verdict": "allow"})
        self.assertIn("Spirits: 5 litres", self.verdict(context([line("WHISKY-1L", "Whisky", 2)]))["reason"])
        found = [c for c in self.api.calls if c[0] == "earlier"][0]
        self.assertEqual((found[3], found[4]), ("PP DFA Boarding Pass", app.dutyfree.same_passenger(PASS)))

    def test_an_earlier_return_takes_its_amount_back_and_an_earlier_items_measure_is_read(self):
        self.api.sales = [doc("POS-1", "Sale", 4, item="VODKA-75", group="Spirits"), back("POS-2", "POS-1", 4, item="VODKA-75", group="Spirits")]
        self.assertEqual(self.verdict(context([line("WHISKY-1L", "Whisky", 4)])), {"verdict": "allow"})
        self.assertIn(("items", URL, "k:s", ("VODKA-75",)), self.api.calls)

    def test_an_order_counts_once(self):
        self.api.sales = [order("1", 3, status="Closed"), order("2", 2, "1", "Closed"), hand_over("3", "2", 2)]
        self.assertEqual(self.verdict(context([line("WHISKY-1L", "Whisky", 2)])), {"verdict": "allow"})
        self.assertIn("Spirits: 5 litres", self.verdict(context([line("WHISKY-1L", "Whisky", 3)]))["reason"])

    def test_a_change_is_judged_without_the_order_as_it_was(self):
        """The till asks before it saves the change, with a reference of its own for a change (``dutyfree.CHANGE``)."""
        self.api.sales, self.api.open = [doc("9", "Sale", 1), order("1", 3)], ["1"]
        change = dict(context([line("WHISKY-1L", "Whisky", 3)]), sale_ref="foc-0b7c")
        self.assertEqual(self.verdict(change), {"verdict": "allow"})                                    # 1 and the order's 3
        change["lines"][0]["qty_milli"] = 4000
        self.assertIn("Spirits: 5 litres", self.verdict(change)["reason"])
        self.assertEqual([c[3] for c in self.api.calls if c[0] == "open_orders"], ["Walk In", "Walk In"])
        self.assertIn("Spirits: 5 litres", self.verdict(context([line("WHISKY-1L", "Whisky", 1)]))["reason"])    # a new sale: 1, 3 and 1
        self.assertEqual(len([c for c in self.api.calls if c[0] == "open_orders"]), 2)                          # read for a change alone

    def test_a_change_that_adds_the_pass_to_another_order_opens_no_room(self):
        self.api.sales, self.api.open = [order("1", 3)], ["1", "7"]              # 7 was placed with no pass
        change = dict(context([line("WHISKY-1L", "Whisky", 2)]), sale_ref="foc-0b7c")
        self.assertIn("Spirits: 5 litres", self.verdict(change)["reason"])

    def test_with_two_orders_that_can_change_the_change_must_fit_beside_either(self):
        self.api.sales, self.api.open = [order("1", 1), order("2", 2)], ["1", "2"]
        change = dict(context([line("WHISKY-1L", "Whisky", 3)]), sale_ref="foc-0b7c")
        self.assertIn("Spirits: 5 litres", self.verdict(change)["reason"])
        change["lines"][0]["qty_milli"] = 2000
        self.assertEqual(self.verdict(change), {"verdict": "allow"})

    def swap(self, sells, back, invoice="POS-1", **k):
        """An exchange as the till asks from release 27.1.0: the new goods, and the lines coming back (``exchange_of``)."""
        return dict(context(sells, **k), exchange_of={"invoice": invoice, "channel": "pos", "paid_by": ["Cash"], "lines": back})

    def test_a_fair_swap_at_the_allowance_is_allowed_and_one_too_many_is_not(self):
        self.api.sales = [doc("POS-1", "Sale", 4)]
        one = [line("WHISKY-1L", "Whisky", -1)]
        self.assertEqual(self.verdict(self.swap([line("WHISKY-1L", "Whisky", 1)], one)), {"verdict": "allow"})
        self.assertIn("Spirits: 5 litres", self.verdict(self.swap([line("WHISKY-1L", "Whisky", 2)], one))["reason"])
        self.assertIn("Spirits: 5 litres", self.verdict(context([line("WHISKY-1L", "Whisky", 1)]))["reason"])      # release 26.12.0 says nothing

    def test_a_swap_counts_each_items_own_measure_and_unit(self):
        self.api.groups_by[URL] = GROUPS + [{"name": "Beer", "lft": 13, "rgt": 14, "pp_dfa_allowance": 6, "pp_dfa_unit": "litres"}]
        self.api.sales = [doc("POS-1", "Sale", 12, item="BEER", group="Beer")]                                      # 12 bottles, 6 litres
        case = [line("BEER", "Beer", -1, uom="Case")]                                                              # 6 bottles, 3 litres
        self.assertEqual(self.verdict(self.swap([line("BEER", "Beer", 6, uom="Bottle")], case)), {"verdict": "allow"})
        self.assertIn("Beer: 6.5 litres", self.verdict(self.swap([line("BEER", "Beer", 7, uom="Bottle")], case))["reason"])
        self.api.sales = [doc("POS-1", "Sale", 4, item="VODKA-75", group="Spirits"), doc("POS-2", "Sale", 1)]       # 3 litres and 1
        self.assertEqual(self.verdict(self.swap([line("WHISKY-1L", "Whisky", 0.75)], [line("VODKA-75", "Spirits", -1)])), {"verdict": "allow"})
        self.assertIn("Spirits: 4.25 litres", self.verdict(self.swap([line("WHISKY-1L", "Whisky", 1)], [line("VODKA-75", "Spirits", -1)]))["reason"])

    def test_every_line_that_comes_back_counts_and_one_of_no_limited_group_is_passed_over(self):
        self.api.sales = [doc("POS-1", "Sale", 4), doc("POS-1", "Sale", 2, item="BREAD", group="Food")]
        two = [line("BREAD", "Food", -1), line("WHISKY-1L", "Whisky", -1), line("WHISKY-1L", "Whisky", -1)]
        self.assertEqual(self.verdict(self.swap([line("WHISKY-1L", "Whisky", 2)], two)), {"verdict": "allow"})
        self.assertIn("Spirits: 5 litres", self.verdict(self.swap([line("WHISKY-1L", "Whisky", 3)], two))["reason"])

    def test_a_bottle_from_an_earlier_trip_gives_this_trip_nothing(self):
        self.api.sales = [doc("POS-1", "Sale", 4)]
        out = self.verdict(self.swap([line("WHISKY-1L", "Whisky", 1)], [line("WHISKY-1L", "Whisky", -1)], invoice="LAST-YEAR"))
        self.assertIn("Spirits: 5 litres", out["reason"])

    def test_a_swap_with_the_return_already_booked_counts_it_once(self):
        """The till sends no ``exchange_of`` then: the return is among the passenger's documents."""
        self.api.sales = [doc("POS-1", "Sale", 4), back("POS-2", "POS-1", 1)]
        self.assertEqual(self.verdict(context([line("WHISKY-1L", "Whisky", 1)])), {"verdict": "allow"})
        self.assertIn("Spirits: 5 litres", self.verdict(context([line("WHISKY-1L", "Whisky", 2)]))["reason"])

    def test_a_swap_opens_no_room_where_earlier_sales_are_not_counted(self):
        self.api.settings_by[URL] = [dict(SETTINGS, count_earlier_sales=0)]
        out = self.verdict(self.swap([line("WHISKY-1L", "Whisky", 5)], [line("WHISKY-1L", "Whisky", -1)]))
        self.assertIn("Spirits: 5 litres", out["reason"])

    def test_the_named_order_is_left_out_with_no_read_of_the_open_orders(self):
        self.api.sales, self.api.open = [order("1", 1), order("2", 2)], ["1", "2"]
        change = dict(context([line("WHISKY-1L", "Whisky", 3)]), sale_ref="foc-0b7c", changes_order="2")
        self.assertEqual(self.verdict(change), {"verdict": "allow"})                        # 1 and 3; the older till could not say which
        change["lines"][0]["qty_milli"] = 4000
        self.assertIn("Spirits: 5 litres", self.verdict(change)["reason"])
        self.assertFalse([c for c in self.api.calls if c[0] == "open_orders"])

    def test_a_named_order_placed_with_no_pass_opens_no_room(self):
        self.api.sales, self.api.open = [order("1", 3)], ["1", "7"]
        change = dict(context([line("WHISKY-1L", "Whisky", 2)]), sale_ref="foc-0b7c", changes_order="7")
        self.assertIn("Spirits: 5 litres", self.verdict(change)["reason"])

    def test_an_exchange_or_a_change_it_cannot_read_is_a_400(self):
        good = self.swap([line("WHISKY-1L", "Whisky", 1)], [line("WHISKY-1L", "Whisky", -1)])
        for bad in (dict(good, exchange_of=[]), dict(good, exchange_of={"invoice": "1"}), dict(good, exchange_of={"lines": []}),
                    dict(good, exchange_of={"invoice": "1", "lines": [{}]}), dict(good, changes_order=7)):
            self.assertEqual(self.check(bad)[0], 400)

    def test_a_till_with_a_record_of_its_own_is_judged_by_it(self):
        """A departures store and an arrivals store on one site: the record titled as the POS Profile, else *Default*."""
        self.api.settings_by[URL] = [SETTINGS, dict(SETTINGS, name="arrivals hall", direction="arriving")]
        landed, leaves = bcbp(leg("LHR", "DXB")), PASS
        for profile, good, bad in (("Departures", leaves, landed), ("Arrivals Hall ", landed, leaves)):
            self.assertEqual(self.verdict(dict(context(pass_text=good), pos_profile=profile)), {"verdict": "allow"})
            self.assertEqual(self.verdict(dict(context(pass_text=bad), pos_profile=profile))["verdict"], "refuse")

    def test_earlier_sales_are_not_read_when_the_shop_says_so(self):
        self.api.settings_by[URL] = [dict(SETTINGS, count_earlier_sales=0)]
        self.api.sales = [doc("POS-1", "Sale", 4)]
        self.assertEqual(self.verdict(context([line("WHISKY-1L", "Whisky", 1)])), {"verdict": "allow"})
        self.assertFalse([c for c in self.api.calls if c[0] == "earlier"])

    def test_a_sale_with_no_limited_item_reads_no_items_and_no_earlier_sales(self):
        self.api.sales = [doc("POS-1", "Sale", 9)]
        self.assertEqual(self.verdict(context([line("BREAD", "Food", 3)])), {"verdict": "allow"})
        self.assertEqual(sorted({c[0] for c in self.api.calls}), ["groups", "settings"])

    def test_a_refund_is_allowed_without_reading_anything(self):
        self.assertEqual(self.verdict(context([line("WHISKY-1L", "Whisky", -9)], pass_text="", stage="return")),
                         {"verdict": "allow"})
        self.assertEqual(self.api.calls, [])

    def test_a_basket_that_takes_goods_back_and_sells_others_is_judged_for_both(self):
        """As the till asks about a no-receipt exchange with nothing owed. An exchange against its sale comes as ``exchange_of``."""
        ctx = context([line("WHISKY-1L", "Whisky", -1), line("WHISKY-1L", "Whisky", 5)], stage="return")
        self.assertEqual(self.verdict(ctx), {"verdict": "allow"})                          # 5 sold, 1 back: 4
        ctx["lines"][1]["qty_milli"] = 6000
        self.assertIn("Spirits: 5 litres", self.verdict(ctx)["reason"])

    def test_an_item_on_the_sale_the_shop_does_not_return_is_a_503(self):
        self.assertEqual(self.check(context([line("NEW-RUM", "Spirits", 1)]))[0], 503)

    def test_the_check_takes_only_its_own_secret(self):
        self.assertEqual(self.check(context(), secret="wrong")[0], 401)
        self.assertEqual(self.api.calls, [])

    def test_an_old_timestamp_is_refused(self):
        self.assertEqual(self.check(context(), ts=time.time() - 400)[0], 401)

    def test_a_changed_body_is_refused(self):
        raw = raw_of(context())
        h = signed(raw, CHECK)
        self.assertEqual(self.svc.answer("/dfa/check", h, raw.replace(b"WHISKY", b"WHISKE"))[0], 401)

    def test_a_body_it_cannot_read_is_a_400(self):
        raw = b'{"point":"check/1","context":{}}'
        self.assertEqual(self.svc.answer("/dfa/check", signed(raw, CHECK), raw)[0], 400)

    def test_an_unknown_route_is_a_404(self):
        raw = raw_of(context())
        self.assertEqual(self.svc.answer("/cpn/check", signed(raw, CHECK), raw)[0], 404)

    def test_the_settings_and_groups_are_read_with_the_apps_key_and_kept_a_minute(self):
        self.check(context())
        self.clock.t += 59
        self.check(context())
        self.assertEqual([c for c in self.api.calls if c[0] in ("settings", "groups")],
                         [("settings", URL, "k:s", "PP DFA"), ("groups", URL, "k:s", "PP DFA")])
        self.clock.t += 2
        self.check(context())
        self.assertEqual(len([c for c in self.api.calls if c[0] == "settings"]), 2)

    def test_items_and_earlier_sales_are_never_kept(self):
        self.check(context())
        self.api.sales = [doc("POS-1", "Sale", 4)]
        self.assertEqual(self.verdict(context())["verdict"], "refuse")

    def test_no_settings_record_is_any_airport(self):
        self.api.settings_by[URL] = []
        self.assertEqual(self.verdict(context(pass_text=bcbp(leg("LHR", "JFK", day=295)))), {"verdict": "allow"})

    def test_the_shop_down_is_a_503_so_the_down_answer_applies(self):
        self.api.down = True
        self.assertEqual(self.check(context())[0], 503)

    def test_the_earlier_sales_down_is_a_503_never_an_allow(self):
        self.check(context())                                   # the settings are kept
        self.api.down = True
        self.assertEqual(self.check(context())[0], 503)

    def try_connection(self):
        raw = b'{"test":1}'          # the site's own Test connection
        return self.svc.answer("/dfa/check", {**signed(raw, CHECK), "X-iVendNext-Test": "1"}, raw)

    def test_a_refused_key_is_down_never_a_verdict(self):
        self.api.refuse = True
        self.assertEqual(self.check(context()), (403, {"error": app.NOT_CONNECTED}))
        self.assertEqual(self.verdict(context(pass_text="")), {"verdict": "refuse", "reason": dutyfree.NO_PASS})     # needs no read
        self.assertEqual(self.try_connection(), (403, {"error": app.NOT_CONNECTED}))
        self.api.refuse = False                       # Connect again: the allowance holds at once, nothing of the refusal is kept
        self.api.sales = [doc("POS-1", "Sale", 4)]
        self.assertEqual(self.verdict(context())["verdict"], "refuse")

    def test_a_test_call_passes_only_where_a_sale_could_be_judged(self):
        self.assertEqual(self.try_connection(), (200, {"test": "ok", "point": app.KEY}))
        self.assertEqual(sorted(c[0] for c in self.api.calls), ["earlier", "groups", "items", "settings"])
        self.assertEqual([c[3:] for c in self.api.calls if c[0] in ("items", "earlier")], [(("",),), ("PP DFA Boarding Pass", "-")])     # nothing is anybody's
        self.api.down = True
        self.assertEqual(self.try_connection()[0], 503)

    def test_the_sales_read_alone_refused_is_down_for_a_limited_sale_only(self):
        self.api.refuse_sales = True
        self.assertEqual(self.check(context()), (403, {"error": app.NOT_CONNECTED}))
        self.assertEqual(self.try_connection(), (403, {"error": app.NOT_CONNECTED}))
        self.assertEqual(self.verdict(context([line("BREAD", "Food", 1)])), {"verdict": "allow"})

    def test_groups_that_are_not_records_are_a_503(self):
        self.api.groups_by[URL] = None
        self.assertEqual(self.check(context())[0], 503)

    def test_the_prefix_names_the_sale_detail_and_the_records(self):
        self.api.groups_by[URL] = [{k.replace("pp_dfa_", "ivendnext_dfa_"): v for k, v in g.items()} for g in GROUPS]
        self.api.items_by[URL] = [{k.replace("pp_dfa_", "ivendnext_dfa_"): v for k, v in i.items()} for i in ITEMS]
        svc = app.Service(dict(ONE, DFA_PREFIX="IVENDNEXT DFA"), api=self.api, clock=self.clock, now=lambda: NOW)
        raw = raw_of(context(prefix="IVENDNEXT DFA"))
        svc.answer("/dfa/check", signed(raw, CHECK), raw)
        self.assertEqual(self.api.calls[0][3], "IVENDNEXT DFA")
        self.assertIn("IVENDNEXT DFA Boarding Pass", [c[3] for c in self.api.calls if c[0] == "earlier"])
        raw = raw_of(context(prefix="PP DFA"))                       # another app's sale detail is not this app's pass
        self.assertEqual(svc.answer("/dfa/check", signed(raw, CHECK), raw)[1]["reason"], app.dutyfree.NO_PASS)


class ManyShops(unittest.TestCase):
    A, B = "shop-a.ivendnext.com", "shop-b.ivendnext.com"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = shops.FileStore(os.path.join(self.tmp, "shops.json"))
        for site, n in ((self.A, "a"), (self.B, "b")):
            self.store.put(site, {"site": site, "url": f"https://{site}", "secrets": {
                "ivendnext_dfa:sub:allowance": f"check-{n}", "user:dfa@x": f"key-{n}:sec-{n}"}})
        self.store.put("shop-c.ivendnext.com", {"site": "shop-c.ivendnext.com", "url": "https://shop-c.ivendnext.com",
                                                "secrets": {"ivendnext_dfa:sub:allowance": "check-c"}})     # no user key
        self.api = Api()
        for site, airports in ((self.A, "DXB"), (self.B, "LHR")):
            u = f"https://{site}"
            self.api.settings_by[u], self.api.groups_by[u], self.api.items_by[u] = [dict(SETTINGS, airports=airports)], GROUPS, ITEMS
        self.svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_dfa"}, store=self.store, api=self.api, clock=Clock(),
                               now=lambda: NOW)

    def check(self, secret, site, ctx=None):
        raw = raw_of(ctx or context())
        return self.svc.answer("/dfa/check", signed(raw, secret, site=site), raw)

    def test_each_shop_is_answered_from_its_own_settings_with_its_own_key(self):
        self.assertEqual(self.check("check-a", self.A)[1]["verdict"], "allow")         # A: Dubai, the pass leaves DXB
        self.assertEqual(self.check("check-b", self.B)[1]["verdict"], "refuse")        # B: London
        seen = sorted({c[1:3] for c in self.api.calls})
        self.assertEqual(seen, [(f"https://{self.A}", "key-a:sec-a"), (f"https://{self.B}", "key-b:sec-b")])

    def test_another_shops_secret_is_refused(self):
        self.assertEqual(self.check("check-b", self.A)[0], 401)
        self.assertEqual(self.check("check-a", self.B)[0], 401)

    def test_a_site_the_app_does_not_know_and_no_site_are_refused(self):
        self.assertEqual(self.check("check-a", "shop-z.ivendnext.com")[0], 401)
        self.assertEqual(self.check("check-a", None)[0], 401)

    def test_a_shop_without_its_integration_key_is_down_never_a_verdict(self):
        self.assertEqual(self.check("check-c", "shop-c.ivendnext.com"), (403, {"error": app.NOT_CONNECTED}))
        h = {**signed(b"{}", "check-c", site="shop-c.ivendnext.com"), "X-iVendNext-Test": "1"}
        self.assertEqual(self.svc.answer("/dfa/check", h, b"{}"), (403, {"error": app.NOT_CONNECTED}))
        self.assertEqual(self.check("check-c", "shop-c.ivendnext.com", context(pass_text=""))[1], {"verdict": "refuse", "reason": dutyfree.NO_PASS})
        self.assertEqual(self.api.calls, [])

    def test_the_settings_are_kept_per_shop(self):
        self.check("check-a", self.A)
        self.check("check-b", self.B)
        self.check("check-a", self.A)
        self.assertEqual(len([c for c in self.api.calls if c[0] == "settings"]), 2)

    def test_a_new_key_reads_the_settings_again(self):
        self.check("check-a", self.A)
        self.store.put(self.A, {"site": self.A, "url": f"https://{self.A}", "secrets": {
            "ivendnext_dfa:sub:allowance": "check-a", "user:dfa@x": "key-a2:sec-a2"}})
        self.check("check-a", self.A)
        self.assertEqual([c[2] for c in self.api.calls if c[0] == "settings"], ["key-a:sec-a", "key-a2:sec-a2"])


class ShopApi(unittest.TestCase):
    """``ShopApi`` against a stand-in shop on a local port: the key, the paths and filters, the pass in the body, a
    refusal, an error, a cut answer, no redirect."""

    @classmethod
    def setUpClass(cls):
        cls.seen, cls.sales, cls.items = [], [], []

        class Shop(BaseHTTPRequestHandler):
            def do_GET(h):
                n = int(h.headers.get("Content-Length") or 0)
                cls.seen.append((h.path, h.headers.get("Authorization"), json.loads(h.rfile.read(n)) if n else None, h.headers.get("Content-Type")))
                path, _, q = h.path.partition("?")
                if "Redirect" in path:
                    h.send_response(302)
                    h.send_header("Location", f"http://{h.headers['Host']}/api/resource/Item%20Group?{q}")
                    h.end_headers()
                    return
                code, body = {
                    "/api/resource/PP%20DFA%20Settings": (200, {"data": [SETTINGS]}),
                    "/api/resource/LOCKED%20Settings": (403, {"exc_type": "PermissionError"}),
                    "/api/resource/BROKEN%20Settings": (500, {"exc_type": "x"}),
                    "/api/resource/CUT%20Settings": (200, None),
                    "/api/resource/Item%20Group": (200, {"data": GROUPS}),
                    "/api/resource/Item": (200, {"data": cls.items}),
                    "/api/resource/POS%20Invoice": (200, {"data": cls.sales}),
                }[path]
                if body is None:                 # an answer cut short: more promised than sent
                    h.send_response(code)
                    h.send_header("Content-Length", "100")
                    h.end_headers()
                    h.wfile.write(b'{"da')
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

    def setUp(self):
        self.sales[:] = [doc("POS-1", "Sale", 2)]
        self.items[:] = ITEMS[:1]

    def args(self):
        return dict(urllib.parse.parse_qsl(self.seen[-1][0].split("?", 1)[1]))

    def test_reads_every_settings_record_with_the_token(self):
        self.assertEqual(self.api.settings(self.url, "k:s", "PP DFA"), [SETTINGS])
        self.assertEqual(self.seen[-1][1], "token k:s")
        self.assertEqual(self.args(), {"fields": '["*"]', "limit_page_length": "0"})

    def test_reads_every_item_group_with_the_apps_two_fields(self):
        self.assertEqual(self.api.groups(self.url, "k:s", "PP DFA"), GROUPS)
        a = self.args()
        self.assertEqual((json.loads(a["fields"]), a["limit_page_length"]),
                         (["name", "lft", "rgt", "pp_dfa_allowance", "pp_dfa_unit"], "0"))

    def test_reads_the_named_items_measure(self):
        """In the body: a shop refuses a request line over 4,094 bytes, which some 130 item codes fill."""
        codes = [f"WHISKY-{n:04d}" for n in range(500)]
        self.api.items(self.url, "k:s", "PP DFA", codes)
        path, _, body, kind = self.seen[-1]
        self.assertEqual((path, kind), ("/api/resource/Item", "application/json"))
        self.assertEqual((json.loads(body["fields"]), json.loads(body["filters"]), body["limit_page_length"]),
                         (["name", "stock_uom", "pp_dfa_counts_as"], [["name", "in", codes]], 0))

    def test_reads_the_named_items_units_and_nothing_else_of_an_item(self):
        """An item's own record holds its cost, its suppliers and customers' own codes: it is never asked for."""
        self.items[:] = [{"name": "BEER/CASE", "unit": "Case", "holds": 6.0}, {"name": "ALE", "unit": None, "holds": None}]
        self.assertEqual(self.api.uoms(self.url, "k:s", ["BEER/CASE", "ALE"]), self.items)
        path, _, body, kind = self.seen[-1]
        self.assertEqual((path, kind), ("/api/resource/Item", "application/json"))
        self.assertEqual((json.loads(body["fields"]), json.loads(body["filters"]), body["limit_page_length"]),
                         (["name", "uoms.uom as unit", "uoms.conversion_factor as holds"], [["name", "in", ["BEER/CASE", "ALE"]]], 0))
        self.items[:] = [{"name": "ANY"}]                                       # the request lost its body on the way
        with self.assertRaises(app.ShopUnreadable):
            self.api.uoms(self.url, "k:s", ["BEER/CASE"])

    def test_reads_the_lines_on_the_passengers_pass_and_the_pass_is_never_in_the_address(self):
        like = app.dutyfree.same_passenger(PASS)
        self.assertEqual(self.api.earlier(self.url, "k:s", "PP DFA Boarding Pass", like), self.sales)
        path, _, body, kind = self.seen[-1]
        self.assertEqual((path, kind), ("/api/resource/POS%20Invoice", "application/json"))
        self.assertEqual(json.loads(body["filters"]), [
            ["POS Invoice Sale Attribute", "sale_attribute", "=", "PP DFA Boarding Pass"],
            ["POS Invoice Sale Attribute", "attribute_value", "like", like], ["docstatus", "=", 1]])
        self.assertEqual(body["limit_page_length"], 0)              # every line: a page would open room

    def test_asks_for_no_customer_no_payment_and_no_sale_detail(self):
        self.api.earlier(self.url, "k:s", "PP DFA Boarding Pass", "M%")
        self.assertEqual(json.loads(self.seen[-1][2]["fields"]), [
            "name", "transaction_mode", "custom_pos_recall_reference", "custom_deliver_against", "return_against",
            "items.name as line_name", "items.item_code as line_item_code", "items.item_group as line_item_group", "items.stock_qty as line_stock_qty"])

    def test_a_line_counts_once_and_a_document_with_no_line_is_left_out(self):
        self.sales[:] = [doc("POS-1", "Sale", 2), doc("POS-1", "Sale", 2), dict(doc("POS-2", "AR-SO", None), line_name=None)]
        self.assertEqual(self.api.earlier(self.url, "k:s", "x", "M%"), [doc("POS-1", "Sale", 2)])

    def test_the_customers_open_orders_are_read_by_name_with_the_customer_in_the_body(self):
        self.sales[:] = [{"name": "POS-7", "transaction_mode": "Order"}]
        self.assertEqual(self.api.open_orders(self.url, "k:s", "Jane Doe"), ["POS-7"])
        path, _, body, _ = self.seen[-1]
        self.assertEqual((path, body["fields"], body["limit_page_length"]), ("/api/resource/POS%20Invoice", '["name", "transaction_mode"]', 0))
        self.assertEqual(json.loads(body["filters"]), [
            ["customer", "=", "Jane Doe"], ["transaction_mode", "=", "Order"], ["is_return", "=", 0], ["docstatus", "=", 1],
            ["status", "not in", ["Closed", "Cancelled"]]])

    def test_an_answer_that_is_not_the_lines_asked_for_is_unreadable(self):
        """What a shop answers when the body is lost on the way: names of any sales, never counted as this passenger's."""
        self.sales[:] = [{"name": "POS-1"}, {"name": "POS-2"}]
        with self.assertRaises(app.ShopUnreadable):
            self.api.earlier(self.url, "k:s", "x", "M%")
        self.items[:] = [{"name": "CIG-CARTON"}]                    # its 200 cigarettes would count as 1
        with self.assertRaises(app.ShopUnreadable):
            self.api.items(self.url, "k:s", "PP DFA", ["CIG-CARTON"])

    def test_a_refusal_is_key_refused_and_an_error_is_unreadable(self):
        with self.assertRaises(app.KeyRefused):
            self.api.settings(self.url, "k:s", "LOCKED")
        with self.assertRaises(app.ShopUnreadable) as e:
            self.api.settings(self.url, "k:s", "BROKEN")
        self.assertNotIsInstance(e.exception, app.KeyRefused)

    def test_a_cut_answer_is_unreadable(self):
        with self.assertRaises(app.ShopUnreadable):
            self.api.settings(self.url, "k:s", "CUT")

    def test_a_redirect_is_not_followed(self):
        with self.assertRaises(app.ShopUnreadable):
            self.api._get(self.url, "k:s", "/api/resource/Redirect")

    def test_an_answer_that_is_not_records_is_unreadable(self):
        with self.assertRaises(app.ShopUnreadable):
            app.ShopApi._data({"data": {}}, list)

    def test_nothing_listening_is_unreadable(self):
        with self.assertRaises(app.ShopUnreadable):
            self.api.groups("http://127.0.0.1:9", "k:s", "PP DFA")


class AsAFunction(unittest.TestCase):
    """The function entry (CitiXsys hosting): the load balancer's event in, its response out, the same answers."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = shops.FileStore(os.path.join(self.tmp, "shops.json"))
        self.store.put("shop-a.ivendnext.com", {"site": "shop-a.ivendnext.com", "url": URL,
                                                "secrets": {"ivendnext_dfa:sub:allowance": "check-a", "user:dfa@x": "k:s"}})
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_dfa"}, store=self.store, api=Api(), now=lambda: NOW)
        self.entry = app.function.entry(lambda: svc, app.handle)

    def event(self, path, raw=b"", headers=None, method="POST", b64=False):
        return {"httpMethod": method, "path": path, "headers": {k.lower(): v for k, v in (headers or {}).items()},
                "body": base64.b64encode(raw).decode() if b64 else raw.decode(), "isBase64Encoded": b64}

    def test_health_a_signed_check_either_body_form_and_a_refusal(self):
        self.assertEqual(json.loads(self.entry(self.event("/health", method="GET"))["body"]), {"status": "ok"})
        raw = raw_of(context(pass_text=""))
        for b64 in (False, True):
            out = self.entry(self.event("/dfa/check", raw, signed(raw, "check-a", site="shop-a.ivendnext.com"), b64=b64))
            self.assertEqual((out["statusCode"], json.loads(out["body"])["verdict"]), (200, "refuse"))
        out = self.entry(self.event("/dfa/check", raw, signed(raw, "check-b", site="shop-a.ivendnext.com")))
        self.assertEqual(out["statusCode"], 401)

    def test_the_module_entry_is_the_templates(self):
        self.assertTrue(callable(app.lambda_handler))


@unittest.skipIf(os.name == "nt", "a platform's SIGTERM is not a Windows signal")
class Stop(unittest.TestCase):
    """As a container: a call in hand is answered before the service stops (the app template's test, a call never signed)."""

    def test_a_call_in_hand_at_sigterm_is_answered_and_the_exit_is_0(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("IVN_")}
        proc = subprocess.Popen([sys.executable, str(HERE.parent / "service" / "app.py")], stdout=subprocess.PIPE, text=True,
                                env={**env, **ONE, "PORT": "0"})
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        port = json.loads(proc.stdout.readline())["listening"]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        self.addCleanup(conn.close)
        conn.putrequest("POST", "/dfa/check")
        conn.putheader("Content-Length", "2")
        conn.endheaders()
        conn.send(b"{")                             # the call is in hand: the service is reading it
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
            r.read()                                # a later connection was answered, so the service has taken the first
        proc.send_signal(signal.SIGTERM)
        with self.assertRaises(subprocess.TimeoutExpired):
            proc.wait(1.5)                          # it waits for the call
        conn.send(b"}")
        self.assertEqual(conn.getresponse().status, 401)
        self.assertEqual(proc.wait(5), 0)


class OverTheWire(unittest.TestCase):
    """The real server on a local port: health, a signed check, and one log line that carries no shop data."""

    def test_health_a_signed_check_and_a_clean_log(self):
        log = io.StringIO()
        srv = app.make_server(app.Service(ONE, api=Api(), now=lambda: NOW), 0, log=log)
        srv.daemon_threads = False   # server_close() then waits for each call's thread, which writes its log line after answering
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            with urllib.request.urlopen(base + "/health", timeout=5) as r:
                self.assertEqual(json.loads(r.read()), {"status": "ok"})
            raw = raw_of(context([line("WHISKY-1L", "Whisky", 9)], pass_text=bcbp(name="SECRET/PASSENGER")))
            req = urllib.request.Request(base + "/dfa/check", data=raw, headers=signed(raw, CHECK), method="POST")
            with urllib.request.urlopen(req, timeout=5) as r:
                self.assertEqual(json.loads(r.read())["verdict"], "refuse")
            bad = urllib.request.Request(base + "/dfa/check", data=raw, headers=signed(raw, "x"), method="POST")
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(bad, timeout=5)
            self.assertEqual(e.exception.code, 401)
            e.exception.close()
        finally:
            srv.shutdown()
            srv.server_close()
        text = log.getvalue()
        self.assertIn('"status": 200', text)
        self.assertNotIn("SECRET", text)
        self.assertNotIn(CHECK, text)


class TestCall(unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py) at each signed point route: checked
    exactly as a real call to that route, then answered 200 {"test": "ok", "point": <key>} without the point's handler;
    a route the service does not have is 404."""
    BAD = b"not a call"          # a body the point's handler refuses: a real call with it is never answered 200

    def setUp(self):
        self.svc = app.Service(ONE, api=Api(), now=lambda: NOW)       # a test call reads the site as a sale does, and judges nothing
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



class TestReadTime(unittest.TestCase):
    def test_a_site_slow_for_a_second_is_waited_for_and_three_reads_fit_in_the_checks_time(self):
        checks = json.loads((Path(app.__file__).resolve().parents[1] / "manifest.json").read_text())["extension_subscriptions"]
        self.assertGreater(app.READ_TIMEOUT, 1.0)
        self.assertLess(3 * app.READ_TIMEOUT, checks[0]["timeout_seconds"] - 0.5)

if __name__ == "__main__":
    unittest.main()
