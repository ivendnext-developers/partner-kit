"""S72's shelf price check, against the stand-in for the retailer's iVendNext (``test_service.Shop``): what the rate counts, one
list a round that holds each label once at the till's price at Done and never hides a price change from the hourly lists,
a price the app cannot be sure of is not compared, a check is kept once however often it is sent, a late check opens its
round again, the pass ends a round nobody ended on a day with no price change, and the page is signed.

    python3 -m unittest discover -s samples/s72_shelf_labels/tests -p 'test_*.py'
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_service as ts  # noqa: E402
from test_service import app, at, shelf, slp  # noqa: E402

SECRET, ANA = "desk-secret-for-tests", "ana@chain.example.com"
S1 = "Store 1"


def context(now: float, user: str | None = ANA, secret: str = SECRET, life: int = 900) -> str:
    """A page context as the retailer's site signs it (base64url payload . base64url HMAC-SHA256)."""
    raw = json.dumps(dict({"v": 1, "nonce": "n" * 32, "iat": int(now), "exp": int(now) + life, "lang": "en"},
                          **({"user": user} if user else {}))).encode()
    b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode()   # noqa: E731
    return b(raw) + "." + b(hmac.new(secret.encode(), raw, hashlib.sha256).digest())


class RoundTest(unittest.TestCase):
    def setUp(self):
        self.now, self.n = at("2026-12-15T09:00:00"), 0
        self.shop = ts.Shop()
        self.shop.clock = lambda: datetime.datetime.fromtimestamp(self.now, ts.zoneinfo.ZoneInfo(ts.ZONE)).strftime(slp.STAMP)
        self.svc = app.Service({"IVN_SHOP_URL": "https://chain.example.com", "IVN_SHOP_KEY": "k:s", "IVN_DESK_SECRET": SECRET},
                               tenant=self.shop, now=lambda: self.now, clock=lambda: self.now, sleep=lambda s: None)
        for n, (code, rate) in enumerate((("A", 2.49), ("B", 1.10))):
            self.shop.price(f"p{n}", code, rate, "2026-12-01 08:00:00.000000")
        self.shop.put("Item", "WATER", item_name="Water", stock_uom="Nos", is_sales_item=1, disabled=0, has_variants=0)
        self.shop.put("UOM Conversion Detail", "w1", parent="WATER", uom="Nos", conversion_factor=1)
        self.shop.put("UOM Conversion Detail", "w6", parent="WATER", uom="Six", conversion_factor=6)
        self.shop.price("pw", "WATER", 1.50, "2026-12-01 08:00:00.000000")
        self.shop.till["WATER"] = 1.50
        self.shop.codes["6001-SIX"] = {"item_code": "WATER", "uom": "Six"}
        self.t = self.call("open", ctx=context(self.now))["t"]

    def call(self, verb, **body):
        code, raw, _ = self.svc.handle("POST", f"/slp/api/{verb}", {}, json.dumps(body).encode())
        return json.loads(raw)

    def find(self, code, **more):
        return self.call("find", t=self.t, store=S1, code=code, **more)["item"]

    def check(self, code, answer, price="", rnd="round-0001", unit=None, **more):
        """One label as the page sends it: found, then answered with the price that stood on the screen."""
        self.n += 1
        it = self.find(code)
        unit = unit or it["unit"]
        till = next(u["price"] for u in it["units"] if u["unit"] == unit)
        return self.save(item=it["item"], item_name=it["item_name"], unit=unit, currency=it["currency"], scanned=code,
                         till="unknown" if till is None else till, answer=answer, price=price, round=rnd, **more)

    def save(self, **body):
        self.n += 1
        return self.call("save", **{"t": self.t, "store": S1, "key": f"key-{self.n:06d}", "at": "", "round": "round-0001", **body})

    def done(self, rnd="round-0001"):
        return self.call("done", t=self.t, store=S1, round=rnd)

    def lists(self):
        return [m for m in self.shop.db.get(slp.LIST, {}).values() if m.get(shelf.LIST_FIELD)]

    def printed(self):
        return [{(r["item"], r["uom"]): (r["price"], r["quantity_to_print"]) for r in m[slp.ROWS]} for m in self.lists()]

    def round(self, n=1):
        return self.shop.db[shelf.ROUND][f"SLP-{n:04d}"]

    # ── the rate and the list ──
    def test_done_gives_the_rate_by_hand_and_one_list_at_the_tills_price(self):
        self.check("5000001", "Right")
        self.check("B", "Wrong", "0.99")                       # the till charges 1.10: more than the label
        self.check("5000001", "Wrong", "2.29")                 # 2.49: more
        self.check("6001-SIX", "Wrong", "9.50")                # a six at the unit's price: 9.00, less than the label
        self.check("5000001", "No label")
        self.check("B", "Promotion or markdown tag")
        out = self.done()
        self.assertEqual(out["state"], "done")
        want = {"compared": 4, "right_labels": 1, "wrong_labels": 3, "charged_more": 2, "charged_less": 1, "no_label": 1, "tags": 1,
                "not_compared": 0, "right_pct": 25.0, "charged_more_pct": 50.0, "labels": 4, "note": ""}
        self.assertEqual(out["round"], dict(want, no_format=0))
        self.assertEqual({k: self.round()[k] for k in want}, want)
        self.assertEqual(self.printed(), [{("A", "Nos"): (2.49, 2), ("B", "Nos"): (1.10, 1), ("WATER", "Six"): (9.0, 1)}])
        self.assertEqual((self.lists()[0]["warehouse"], self.lists()[0]["format"], self.lists()[0][shelf.LIST_FIELD]), (S1, "Shelf 40x30", "SLP-0001"))

    def test_the_same_item_on_two_shelves_is_two_labels(self):
        self.check("B", "Wrong", "0.99")
        self.check("B", "Right")
        self.check("B", "Wrong", "0.95")
        out = self.done()["round"]
        self.assertEqual((out["compared"], out["right_labels"], out["labels"]), (3, 1, 2))
        self.assertEqual(self.printed(), [{("B", "Nos"): (1.10, 2)}])       # one row, two labels: the printer adds rows up

    def test_a_typed_price_that_is_the_tills_is_right(self):
        self.assertEqual(self.check("B", "Wrong", "1,10")["check"]["answer"], "Right")

    def test_a_slip_taken_back_counts_nowhere_and_nothing_is_taken_back_after_done(self):
        slip = self.check("B", "Wrong", "9.99", key="slip-000001")
        self.assertEqual(slip["state"], "saved")
        self.assertEqual(self.save(key="slip-000001", item="B", till=1.1, answer="Wrong", price="9.99", taken_back=1)["check"]["taken_back"], 1)
        self.check("B", "Right", key="right-00001")
        out = self.done()["round"]
        self.assertEqual((out["compared"], out["right_pct"], out["labels"]), (1, 100.0, 0))
        self.assertEqual(self.save(key="right-00001", item="B", till=1.1, answer="Right", taken_back=1)["why"], app.IS_DONE)
        self.assertEqual(self.round()["compared"], 1)

    def test_take_back_that_overtakes_its_check_still_holds(self):
        self.save(key="slip-000001", item="B", till=1.1, answer="Wrong", price="9.99", taken_back=1)
        self.save(key="slip-000001", item="B", till=1.1, answer="Wrong", price="9.99")
        self.check("B", "Right")
        self.assertEqual(self.done()["round"]["compared"], 1)

    def test_a_take_back_that_crosses_its_own_check_still_holds(self):
        insert, sent = self.shop.insert, {"key": "slip-000001", "item": "B", "till": 1.1, "answer": "Wrong", "price": "9.99"}

        def crossed(doctype, body):                             # the check arrives between the take-back's look and its insert
            if doctype == shelf.CHECK and body["taken_back"]:
                self.shop.insert = insert
                self.save(**sent)
            return insert(doctype, body)
        self.shop.insert = crossed
        self.assertEqual(self.save(**sent, taken_back=1)["check"]["taken_back"], 1)
        self.check("B", "Right")
        self.assertEqual((self.done()["round"]["compared"], len(self.lists())), (1, 0))

    def test_done_twice_makes_one_list_and_a_late_label_goes_on_a_second(self):
        self.check("B", "Wrong", "0.99")
        self.assertEqual((self.done()["round"], len(self.lists())), (self.done()["round"], 1))
        late = self.check("5000001", "No label", at="2026-12-15T05:55:00Z")
        self.assertEqual((late["again"], self.round()["done_at"]), (1, None))         # its round is open again
        out = self.done()["round"]
        self.assertEqual((out["no_label"], out["labels"]), (1, 2))
        self.assertEqual(self.printed(), [{("B", "Nos"): (1.10, 1)}, {("A", "Nos"): (2.49, 1)}])

    def test_a_check_sent_twice_is_kept_once_and_does_not_open_a_done_round(self):
        for _ in range(2):
            self.assertEqual(self.check("B", "Wrong", "0.99", key="same-000001")["state"], "saved")
        self.done()
        self.assertEqual(self.check("B", "Wrong", "0.99", key="same-000001")["again"], 0)
        self.assertEqual((len(self.shop.db[shelf.CHECK]), self.round()["wrong_labels"], bool(self.round()["done_at"])), (1, 1, True))

    def test_two_dones_at_once_never_make_two_lists(self):
        self.check("B", "Wrong", "0.99")
        self.assertTrue(self.svc._claim("round|chain.example.com|SLP-0001"))         # another call is adding it up
        self.assertEqual(self.pages_done_while_busy(), ("unavailable", 0))
        self.svc._claim("round|chain.example.com|SLP-0001", take=False)
        self.assertEqual((self.done()["state"], len(self.lists())), ("done", 1))

    def pages_done_while_busy(self):
        self.svc.sleep = lambda s: setattr(self, "now", self.now + s)
        return self.done()["state"], len(self.lists())

    def test_the_list_carries_the_price_at_done_and_leaves_out_a_label_that_is_right_by_then(self):
        self.check("B", "Wrong", "0.99")
        self.check("5000001", "Wrong", "2.59")
        self.shop.till.update(A=2.59, B=1.20)                  # both prices changed while they walked
        out = self.done()["round"]
        self.assertEqual(self.printed(), [{("B", "Nos"): (1.20, 1)}])
        self.assertEqual((out["wrong_labels"], out["labels"]), (2, 1))                # a mistake stays counted

    def test_a_wrong_label_stays_counted_and_the_next_round_sees_the_new_one_right(self):
        self.check("B", "Wrong", "0.99")
        self.done()
        self.check("B", "Right", rnd="round-0002")
        self.assertEqual(self.done("round-0002")["round"]["right_pct"], 100.0)
        self.assertEqual(self.round(1)["right_pct"], 0)

    # ── ⛔ the hourly lists ──
    def test_a_rounds_list_never_hides_a_price_change_from_the_hourly_lists(self):
        self.shop.put(slp.LIST, "LAST", warehouse=S1, format="Shelf 40x30", **{slp.FIELD: "2026-12-15 09:00:00.000000", slp.ROWS: []})
        self.now = at("2026-12-15T09:20:00")
        self.shop.price("p1", "B", 1.20, "2026-12-15 09:10:00.000000")            # changed ten minutes before Done
        self.shop.till["B"] = 1.20
        self.check("5000001", "Wrong", "2.00")
        self.done()
        self.assertNotIn(slp.FIELD, self.lists()[0])
        self.now = at("2026-12-15T10:00:00")
        self.svc.pass_all()
        hourly = [m for m in self.shop.lists() if m["name"] != "LAST"]
        self.assertEqual([[(r["item"], r["price"]) for r in m[slp.ROWS]] for m in hourly], [[("B", 1.20)]])

    def test_an_hourly_list_in_the_middle_of_a_round_misses_nothing(self):
        self.check("B", "Wrong", "0.99")
        self.shop.price("p1", "B", 1.20, "2026-12-15 09:05:00.000000")
        self.shop.till["B"] = 1.20
        self.now = at("2026-12-15T09:30:00")
        self.svc.pass_all()                                     # the round is young: the pass leaves it
        self.assertFalse(self.round().get("done_at"))
        self.check("5000001", "No label")
        self.done()
        self.assertEqual(self.printed(), [{("A", "Nos"): (2.49, 1), ("B", "Nos"): (1.20, 1)}])
        self.assertEqual([[(r["item"], r["price"]) for r in m[slp.ROWS]] for m in self.shop.lists()], [[("B", 1.20)]])

    def hourly(self, when):
        self.now, n = at(when), len(self.shop.lists())
        self.svc.pass_all()
        return [{(r["item"], r["uom"]): r["price"] for r in m[slp.ROWS]} for m in self.shop.lists()[n:]]

    def test_a_wrong_price_a_round_printed_and_somebody_put_right_before_the_next_pass_is_corrected(self):
        self.shop.price("p1", "B", 1.10, "2026-12-15 08:30:00.000000")
        self.assertEqual(self.hourly("2026-12-15T09:00:00"), [{("B", "Nos"): 1.10}])
        self.shop.price("p1", "B", 1.20, "2026-12-15 09:15:00.000000")            # mistyped
        self.shop.till["B"], self.now = 1.20, at("2026-12-15T09:20:00")
        self.check("B", "Wrong", "1.10")
        self.done()                                             # the round prints 1.20
        self.shop.price("p1", "B", 1.10, "2026-12-15 09:40:00.000000")
        self.shop.till["B"] = 1.10
        self.assertEqual(self.hourly("2026-12-15T10:00:00"), [{("B", "Nos"): 1.10}])
        self.assertEqual(self.hourly("2026-12-15T11:00:00"), [])

    def test_a_wrong_price_a_round_printed_and_somebody_deleted_before_the_next_pass_is_corrected(self):
        self.shop.price("p0", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.assertEqual(self.hourly("2026-12-15T09:00:00"), [{("A", "Nos"): 2.49}])
        self.shop.price("wrong", "B", 11.0, "2026-12-15 09:15:00.000000", frm="2026-12-15")
        self.shop.till["B"], self.now = 11.0, at("2026-12-15T09:20:00")
        self.check("B", "Wrong", "1.10")
        self.done()
        del self.shop.db["Item Price"]["wrong"]
        self.shop.till["B"] = 1.10
        self.assertEqual(self.hourly("2026-12-15T10:00:00"), [{("B", "Nos"): 1.10}])
        self.assertEqual(self.hourly("2026-12-15T11:00:00"), [])

    def test_a_round_that_printed_the_new_price_does_not_hold_the_hourly_label_back(self):
        self.assertEqual(self.hourly("2026-12-15T09:00:00"), [])
        self.shop.price("p1", "B", 1.20, "2026-12-15 09:15:00.000000")
        self.shop.till["B"], self.now = 1.20, at("2026-12-15T09:20:00")
        self.check("B", "Wrong", "1.10")
        self.done()
        self.assertEqual(self.hourly("2026-12-15T10:00:00"), [{("B", "Nos"): 1.20}])       # the item may stand on a second shelf

    def test_a_pack_the_page_could_not_compare_is_not_listed_with_its_unit(self):
        self.shop.db["Warehouse"][S1][slp.WALK_IN] = "Mall walk-in"
        self.shop.price("own", "WATER", 1.0, "2026-12-01 08:00:00.000000", customer="Mall walk-in")
        self.shop.till["WATER"] = 1.0                           # a six rings 6.00 here, which no read tells the app
        self.shop.put("Bin", "W-S1", item_code="WATER", warehouse=S1)
        self.svc._kept_.clear()
        self.check("6001-SIX", "Not compared")
        self.check("6001-SIX", "No label")
        self.shop.price("pw", "WATER", 1.60, "2026-12-15 09:30:00.000000")
        self.assertEqual(self.hourly("2026-12-15T10:00:00"), [{("WATER", "Nos"): 1.0}])

    def test_the_pass_ends_a_round_nobody_ended_on_a_day_with_no_price_change(self):
        self.check("B", "Wrong", "0.99")
        self.now = at("2026-12-15T10:59:00")
        self.svc.pass_all()
        self.assertFalse(self.round().get("done_at"))          # under two hours
        self.now = at("2026-12-15T11:00:01")
        self.assertEqual(self.svc.pass_all()["chain.example.com"]["rounds"], 1)
        self.assertEqual((self.round()["wrong_labels"], self.round()["labels"], len(self.lists()), len(self.shop.lists())), (1, 1, 1, 0))
        self.assertEqual(self.svc.pass_all()["chain.example.com"].get("rounds"), None)

    def test_a_long_round_is_not_ended_while_its_checks_still_come(self):
        self.check("B", "Right")
        self.now = at("2026-12-15T10:30:00")
        self.check("5000001", "Right")
        self.now = at("2026-12-15T11:30:00")                    # two and a half hours old, its last check one hour
        self.svc.pass_all()
        self.assertFalse(self.round().get("done_at"))

    def test_a_round_that_fails_stops_no_price_list_and_a_price_list_that_fails_stops_no_round(self):
        self.check("B", "Wrong", "0.99")
        self.now = at("2026-12-15T12:00:00")
        self.shop.price("p1", "B", 1.10, "2026-12-15 11:30:00.000000")
        self.shop.fail[("update", shelf.ROUND)] = 500
        out = self.svc.pass_all()["chain.example.com"]
        self.assertEqual((out["lists"], self.round().get("done_at")), (1, None))
        self.shop.fail[("call", "Store 1 POS")] = 504
        self.shop.price("p0", "A", 2.49, "2026-12-15 12:30:00.000000")
        self.now = at("2026-12-15T13:00:00")
        self.svc.pass_all()                                     # one till call is refused: the round's or the list's
        self.svc.pass_all()
        self.assertTrue(self.round()["done_at"])
        self.assertEqual(len(self.lists()), 1)                 # the first try had made it: never twice

    # ── the till's price ──
    def test_a_scanned_six_shows_the_six_and_the_single_is_one_tap_away(self):
        it = self.find("6001-SIX")
        self.assertEqual((it["unit"], it["units"]), ("Six", [{"unit": "Nos", "price": 1.5}, {"unit": "Six", "price": 9.0}]))

    def test_a_price_the_app_cannot_be_sure_of_is_not_compared(self):
        six = lambda: next(u["price"] for u in self.find("6001-SIX")["units"] if u["unit"] == "Six")   # noqa: E731
        self.assertEqual(six(), 9.0)
        self.shop.till["WATER"] = 1.40                         # the till answers from something the app does not read
        self.assertIsNone(six())
        self.shop.till["WATER"] = 1.50
        self.shop.db["Warehouse"][S1][slp.WALK_IN] = "Mall walk-in"
        self.svc._kept_.clear()
        self.shop.price("own", "WATER", 8.0, "2026-12-01 08:00:00.000000", customer="Mall walk-in")
        self.shop.db["Item Price"]["own"]["uom"] = "Six"       # its own price for the six: the page says it cannot tell
        self.assertIsNone(six())
        self.shop.db["Item Price"]["own"]["valid_upto"] = "2026-12-14"
        self.assertEqual(six(), 9.0)
        self.shop.till["WATER"] = 1.40
        self.assertEqual(self.check("6001-SIX", "Not compared")["check"]["answer"], "Not compared")
        self.check("6001-SIX", "No label")
        out = self.done()["round"]
        self.assertEqual((out["compared"], out["not_compared"], out["labels"], out["note"]), (0, 1, 0, "Print at a till: Water (Six)."))

    def test_an_item_with_no_price_is_named_for_the_pricing_team_and_never_free(self):
        self.shop.till["B"] = 0
        self.assertEqual(self.find("B")["units"], [{"unit": "Nos", "price": 0}])
        self.check("B", "No label")
        out = self.done()["round"]
        self.assertEqual((out["labels"], out["note"]), (0, "No price at the till, tell the pricing team: Bread (Nos)."))
        self.assertEqual((out["compared"], out["right_pct"]), (0, 0))

    def test_an_item_switched_off_has_no_price_and_a_serial_numbered_one_is_sold_by_the_unit_alone(self):
        self.shop.db["Item"]["B"]["disabled"] = 1
        self.assertEqual((self.find("B")["off"], self.find("B")["units"]), (1, [{"unit": "Nos", "price": 0}]))
        self.shop.db["Item"]["WATER"]["has_serial_no"] = 1
        self.assertEqual([u["unit"] for u in self.find("6001-SIX")["units"]], ["Nos"])

    def test_a_zero_price_is_not_compared(self):
        self.shop.till["B"] = 0
        self.assertEqual(self.save(item="B", till=0, answer="Wrong", price="1.10")["check"]["answer"], "Not compared")

    def test_a_price_by_the_pack_is_not_the_price_of_one(self):
        self.shop.price("six", "WATER", 8.40, "2026-12-01 08:00:00.000000", frm="2026-01-01")
        self.shop.price("six-by-5", "WATER", 7.0, "2026-12-01 08:00:00.000000", frm="2026-11-01", packing_unit=5)
        for n in ("six", "six-by-5"):
            self.shop.db["Item Price"][n]["uom"] = "Six"
        self.assertEqual([u["price"] for u in self.find("6001-SIX")["units"]], [1.5, 8.4])

    def test_a_price_list_in_another_currency_than_the_till_is_not_compared_unless_the_till_converts_it(self):
        for r in self.shop.db["Item Price"].values():
            r["currency"] = "EUR"                               # the till is in dollars
        prices = lambda: [u["price"] for u in self.find("6001-SIX")["units"]]    # noqa: E731
        self.assertEqual(prices(), [None, None])                # 26.12.0 answers the list's own 1.50
        self.shop.till["WATER"] = 1.65                         # 27.1.0 answers in the till's money
        self.assertEqual(prices(), [1.65, None])
        for r in self.shop.db["Item Price"].values():
            r["currency"] = "USD"
        self.shop.till["WATER"] = 1.50
        self.assertEqual(prices(), [1.5, 9.0])

    def test_a_dinar_has_three_coins(self):
        self.shop.currency = "KWD"
        self.shop.till["B"] = 1.105
        it = self.find("B")
        self.assertEqual((it["decimals"], self.check("B", "Wrong", "1.100")["check"]["answer"], self.check("B", "Wrong", "1.105")["check"]["answer"]),
                         (3, "Wrong", "Right"))

    def test_no_label_format_still_gives_the_rate_and_says_what_to_set(self):
        self.shop.db["Warehouse"][S1]["custom_hh_default_label_format"] = None
        self.svc._kept_.clear()
        self.check("B", "Wrong", "0.99")
        out = self.done()["round"]
        self.assertEqual((out["wrong_labels"], out["labels"], out["note"], self.lists()), (1, 0, shelf.NO_FORMAT, []))
        self.assertEqual(out["no_format"], 1)
        self.shop.db["Warehouse"][S1][slp.FORMAT_FIELD] = "Peg 30x20"            # set a minute later: Done again makes it
        self.assertEqual((self.done()["round"]["labels"], len(self.lists())), (1, 1))

    # ── with no signal, and what is refused ──
    def test_a_check_made_with_no_signal_is_compared_when_it_arrives(self):
        out = self.save(scanned="5000001", answer="Wrong", price="2.00", at="2026-12-15T05:30:00Z")["check"]
        self.assertEqual((out["item"], out["unit"], out["till_price"], out["difference"], out["answer"]), ("A", "Nos", 2.49, 0.49, "Wrong"))
        self.assertEqual([c["checked_at"] for c in self.shop.db[shelf.CHECK].values()], ["2026-12-15 08:30:00"])   # the site's clock
        self.assertEqual(self.save(scanned="999", answer="Wrong", price="2.00")["why"], "No item with this code.")

    def test_a_price_that_is_not_one_and_an_unknown_store_are_refused_in_words(self):
        self.assertIn("for example 19.99", self.save(item="B", till=1.1, answer="Wrong", price="abc")["why"])
        self.assertEqual(self.call("find", t=self.t, store="DC", code="B")["why"], app.NO_STORE)
        self.assertEqual(self.call("done", t=self.t, store=S1, round="round-0009")["state"], "refused")

    def test_a_code_that_names_nothing_says_to_search_by_name(self):
        self.assertEqual(self.call("find", t=self.t, store=S1, code="999"), {"state": "not_found", "why": app.NOT_FOUND})
        self.assertEqual(self.call("find", t=self.t, store=S1, text="wat")["items"], [{"item": "WATER", "item_name": "Water"}])

    # ── who opened the page ──
    def test_the_page_opens_for_the_person_the_site_signed_and_nobody_else(self):
        out = self.call("open", ctx=context(self.now))
        self.assertEqual((out["state"], out["user"], out["stores"]), ("open", ANA, [S1]))
        self.assertEqual(self.call("open", ctx=context(self.now, secret="other"))["state"], "unknown")
        self.assertEqual(self.call("open", ctx=context(self.now, user=None))["state"], "no_user")
        self.assertEqual(self.call("open", ctx=context(self.now - 2000))["state"], "late")
        self.assertEqual(self.call("find", t=self.t[:-3] + "abc", store=S1, code="B")["state"], "late")
        self.now += 13 * 3600
        self.assertEqual(self.call("find", t=self.t, store=S1, code="B")["why"], app.LATE)

    def test_no_secret_signs_nothing(self):
        svc = app.Service({"IVN_SHOP_URL": "https://chain.example.com", "IVN_SHOP_KEY": "k:s"}, tenant=self.shop, now=lambda: self.now)
        body = json.dumps({"ctx": context(self.now, secret="")}).encode()
        self.assertEqual(json.loads(svc.handle("POST", "/slp/api/open", {}, body)[1])["state"], "unknown")

    def test_the_app_librarys_app_serves_each_retailers_page_with_its_own_secret(self):
        store = app.shops.FileStore(os.path.join(tempfile.mkdtemp(), "shops.json"))
        for site, secret in (("chain.example.com", SECRET), ("other.example.com", "their-secret")):
            store.put(site, {"url": f"https://{site}", "secrets": {"ivendnext_slp:sub:desk": secret, "user:slp": "k:s"}})
        self.addCleanup(shelf.use_prefix, slp.PREFIX)
        self.svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_slp", "SLP_PREFIX": "PP SLP", "IVN_SHOPS_FILE": "x"}, store=store,
                               tenants=lambda url, key: self.shop, now=lambda: self.now, sleep=lambda s: None)
        self.assertEqual(self.call("open", ctx=context(self.now, secret="nobodys"))["state"], "unknown")
        self.t = self.call("open", ctx=context(self.now))["t"]
        self.assertEqual(app.session.session_claims(self.t)["s"], "chain.example.com")
        self.check("B", "Wrong", "0.99")
        self.assertTrue(store.claim("round|chain.example.com|SLP-0001", self.now, app.CLAIM_S))
        self.svc.clock = lambda: self.now
        self.assertEqual(self.pages_done_while_busy(), ("unavailable", 0))              # another copy is adding it up
        store.delete("round|chain.example.com|SLP-0001")
        self.assertEqual((self.done()["round"]["labels"], len(self.lists())), (1, 1))
        self.assertNotIn("|", "".join(store.sites()))

    def test_a_call_that_names_no_site_is_refused_and_asks_the_store_for_none(self):
        class Table(app.shops.FileStore):                       # the hosting's table refuses an empty name
            def get(self, site):
                assert site, "an empty name"
                return super().get(site)
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_slp", "SLP_PREFIX": "PP SLP", "IVN_SHOPS_FILE": "x"},
                          store=Table(os.path.join(tempfile.mkdtemp(), "shops.json")), now=lambda: self.now)
        self.assertEqual(svc.handle("POST", "/slp/desk/", {"X-iVendNext-Test": "1"}, b"{}")[0], 401)
        nobodys = app.session.make_session("x", "", "a", self.now)
        self.assertEqual(json.loads(svc.handle("POST", "/slp/api/find", {}, json.dumps({"t": nobodys}).encode())[1])["state"], "late")

    def test_each_person_has_a_round_of_their_own(self):
        self.check("B", "Right")
        self.t = self.call("open", ctx=context(self.now, user="ben@chain.example.com"))["t"]
        self.assertEqual(self.done()["state"], "refused")      # Ana's round is not Ben's to end

    def test_the_page_and_its_files_are_served_and_the_sites_test_call_is_answered(self):
        for path, kind in (("/slp/desk/", "text/html"), ("/slp/desk/page.js", "text/javascript"), ("/slp/desk/ivn-kit.css", "text/css")):
            code, body, hdrs = self.svc.handle("GET", path, {}, b"")
            self.assertEqual((code, hdrs["Content-Type"].split(";")[0], bool(body)), (200, kind, True))
            self.assertIn("default-src 'none'", hdrs["Content-Security-Policy"])
        self.assertEqual(self.svc.handle("GET", "/slp/desk/app.py", {}, b"")[0], 404)
        sign = lambda k: base64.b64encode(hmac.new(k, b"1." + b"{}", hashlib.sha256).digest()).decode()      # noqa: E731
        for key, want in ((SECRET.encode(), 200), (b"x", 401)):
            heads = {"X-iVendNext-Test": "1", "X-iVendNext-Timestamp": "1", "X-iVendNext-Signature": sign(key)}
            self.assertEqual(self.svc.handle("POST", "/slp/desk/", heads, b"{}")[0], want)

    def test_it_writes_only_its_checks_and_label_lists(self):
        self.check("B", "Wrong", "0.99")
        self.done()
        self.assertEqual({d for op, d in self.shop.calls if op in ("insert", "update")}, {shelf.ROUND, shelf.CHECK, slp.LIST})


if __name__ == "__main__":
    unittest.main()
