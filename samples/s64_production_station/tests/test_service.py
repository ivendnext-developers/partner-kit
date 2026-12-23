"""S64's service against a stand-in shop (``fakeshop.py``): the Make link press, the station's four calls (the board, a
tag, undo, Cart full) and the Work out press. Cart full is the stock code: a double tap, a retry after a lost answer and
a failure between the two entries each post nothing twice; a taken-back tag is never received; the receipt's quantity of
each item is the cart's tags'.

    python3 -m unittest discover -s samples/s64_production_station/tests -p 'test_*.py'
"""

import base64
import datetime
import hashlib
import hmac
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "service"), os.path.dirname(HERE)]
import app  # noqa: E402
import fakeshop as F  # noqa: E402
import pst  # noqa: E402

UTC = datetime.timezone.utc


class Clock:
    def __init__(self, when=datetime.datetime(2026, 11, 4, 14, 30, tzinfo=UTC)):
        self.t = when.timestamp()

    def __call__(self):
        return self.t


def service(shop, clock):
    conf = {"IVN_SHOP_URL": f"https://{F.SITE}", "IVN_SHOP_KEY": "k:s", "IVN_LINK_SECRET": F.SECRET,
            "IVN_WORK_SECRET": F.WORK_SECRET, "IVN_DAY_SECRET": F.DAY_SECRET, "PST_PAGE_URL": F.PAGE}
    return app.Service(conf, tenant=shop, now=clock, clock=clock)


def signed(svc, route, doctype, names, secret, ts):
    raw = json.dumps({"point": "desk_action/1", "context": {"v": 1, "user": "lead@thrift", "lang": "en",
                                                            "records": [{"doctype": doctype, "name": n} for n in names]}}).encode()
    ts = str(int(ts))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    code, body, _ = svc.handle("POST", route, {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}, raw)
    return code, json.loads(body)


class Base(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.shop = F.Shop(self.clock)
        self.svc = service(self.shop, self.clock)
        code, a = signed(self.svc, "/pst/link", "PP PST Station", ["PST-S-00001"], F.SECRET, self.clock())
        self.assertEqual(code, 200, a)
        self.token = self.shop.db["PP PST Station"]["PST-S-00001"]["link"].split("&t=")[1]

    def call(self, path, **extra):
        code, body, _ = self.svc.handle("POST", path, {}, json.dumps(dict({"s": F.SITE, "t": self.token}, **extra)).encode())
        return code, json.loads(body)

    def tag(self, price=4.99, category="Women's tops", worker="Ana"):
        code, a = self.call("/pst/tag", worker=worker, category=category, price=price)
        self.assertEqual(code, 200, a)
        return a

    def later(self, seconds):
        self.clock.t += seconds


class MakeLink(Base):
    def test_a_press_writes_a_signed_link_with_a_new_number(self):
        st = self.shop.db["PP PST Station"]["PST-S-00001"]
        self.assertEqual(st["number"], 1)
        self.assertTrue(st["link"].startswith(F.PAGE + "/#s=thrift.example.com&t=PST-S-00001.1."))
        self.assertEqual(st["made_for"], pst.made_for(st))

    def test_the_answer_names_the_station_by_its_title(self):
        code, a = signed(self.svc, "/pst/link", "PP PST Station", ["PST-S-00002"], F.SECRET, self.clock())
        self.assertEqual(code, 200, a)
        body = a["message"]["body"]
        self.assertTrue(body.startswith("Station 4's link is made. Open the link on the station's browser."), body)
        self.assertNotIn("PST-S-00002", body)
        self.assertNotIn("number", body)
        self.shop.db["PP PST Station"]["PST-S-00002"]["settings"] = ""       # a new station's commonest slip
        self.assertTrue(signed(self.svc, "/pst/link", "PP PST Station", ["PST-S-00002"], F.SECRET,
                               self.clock())[1]["message"]["body"].startswith("Station 4: choose its settings, save"))
        self.shop.db["PP PST Station"]["PST-S-00002"]["settings"] = F.COMPANY
        self.shop.db["PP PST Station"]["PST-S-00002"]["title"] = ""          # no title: the record's name
        self.assertTrue(signed(self.svc, "/pst/link", "PP PST Station", ["PST-S-00002"], F.SECRET,
                               self.clock())[1]["message"]["body"].startswith("PST-S-00002's link is made."))

    def test_a_link_made_again_stops_the_old_one(self):
        old = self.token
        signed(self.svc, "/pst/link", "PP PST Station", ["PST-S-00001"], F.SECRET, self.clock())
        self.later(app.STATION_KEEP_S + 1)
        self.assertEqual(self.call("/pst/board"), (404, {"state": "unknown"}))
        self.token = self.shop.db["PP PST Station"]["PST-S-00001"]["link"].split("&t=")[1]
        self.assertNotEqual(old, self.token)
        self.assertEqual(self.call("/pst/board")[1]["state"], "open")

    def test_a_press_signed_with_another_secret_or_too_old_is_refused(self):
        self.assertEqual(signed(self.svc, "/pst/link", "PP PST Station", ["PST-S-00001"], F.WORK_SECRET, self.clock())[0], 401)
        self.assertEqual(signed(self.svc, "/pst/link", "PP PST Station", ["PST-S-00001"], F.SECRET, self.clock() - 1000)[0], 401)
        self.assertEqual(signed(self.svc, "/pst/work", "PP PST Report", ["PST-R-1"], F.SECRET, self.clock())[0], 401)

    def test_a_signed_test_call_is_answered_without_the_handler(self):
        raw = b"{}"
        ts = str(int(self.clock()))
        sig = base64.b64encode(hmac.new(F.SECRET.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        n = len(self.shop.calls)
        code, body, _ = self.svc.handle("POST", "/pst/link", {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig,
                                                              "X-iVendNext-Test": "1"}, raw)
        self.assertEqual((code, json.loads(body)), (200, {"test": "ok", "point": "link"}))
        self.assertEqual(len(self.shop.calls), n)
        self.assertEqual(self.svc.handle("POST", "/pst/nothing", {"X-iVendNext-Test": "1"}, raw)[0], 404)


class Board(Base):
    def test_the_board_shows_the_active_workers_the_price_points_this_weeks_colour_and_the_cart(self):
        self.tag()
        code, a = self.call("/pst/board")
        self.assertEqual(code, 200)
        self.assertEqual((a["title"], a["colour"], a["workers"], a["cart"], a["currency"]), ("Station 3", "Blue", ["Ana", "Ben"], 1, "USD"))
        self.assertEqual(a["categories"], [{"name": "Women's tops", "prices": [4.99, 6.99, 19.99]},
                                           {"name": "Men's shirts", "prices": [6.99]}])
        self.assertEqual([p["label"] for p in a["places"]], ["Store 12", "Outlet", "Keep here"])
        self.assertEqual(a["tag"], {"width_mm": 50, "height_mm": 30})

    def test_the_leads_colour_for_today_is_told_as_todays(self):
        s = self.shop.db["PP PST Settings"][F.COMPANY]
        s["day_colour"], s["day_colour_on"] = "Green", "2026-11-04"
        self.later(app.STATION_KEEP_S + 1)
        a = self.call("/pst/board")[1]
        self.assertEqual((a["colour"], a["one_day"]), ("Green", True))
        self.later(86400)
        self.assertEqual((self.call("/pst/board")[1]["colour"], self.call("/pst/board")[1]["one_day"]), ("Blue", False))

    def test_next_week_is_the_next_colour(self):
        self.later(7 * 86400)
        self.assertEqual(self.call("/pst/board")[1]["colour"], "Green")

    def test_a_bad_link_reads_nothing(self):
        n = len(self.shop.calls)
        self.token = self.token[:-2] + "xx"
        self.assertEqual(self.call("/pst/board"), (404, {"state": "unknown"}))
        self.assertEqual(len(self.shop.calls), n)

    def test_no_right_on_the_sites_time_zone_is_said(self):
        self.shop.settings_rights = False
        self.assertEqual(self.call("/pst/board"), (200, {"state": "not_set_up"}))


class Tagging(Base):
    def test_a_tap_writes_one_tag_with_the_settings_price_the_weeks_colour_and_the_engines_barcode(self):
        a = self.tag(price="19.99")
        self.assertEqual(a["state"], "tagged")
        (t,) = self.shop.tags()
        self.assertEqual((t["item"], t["colour"], t["week_start"], t["price"], t["quantity"], t["worker"], t["station"]),
                         ("TOPS-BLU", "Blue", "2026-11-02", 19.99, 1, "Ana", "PST-S-00001"))
        self.assertEqual((t["barcode"], t["tagged_on"], t["hour"], t["void"]), ("2970102019990", "2026-11-04", 14, 0))
        self.assertEqual(a["tag"], {"name": t["name"], "price": 19.99, "category": "Women's tops", "colour": "Blue",
                                    "barcode": "2970102019990"})

    def test_the_day_and_hour_are_the_sites_own(self):
        self.clock.t = datetime.datetime(2026, 11, 9, 2, 0, tzinfo=UTC).timestamp()   # 21:00 on the 8th in New York
        self.shop.db["System Settings"]["System Settings"]["time_zone"] = "America/New_York"
        self.svc = service(self.shop, self.clock)
        self.tag()
        (t,) = self.shop.tags()
        self.assertEqual((t["tagged_on"], t["hour"], t["colour"], t["week_start"]), ("2026-11-08", 21, "Blue", "2026-11-02"))

    def test_a_site_with_no_time_zone_set_keeps_its_own_default_zones_day(self):
        self.clock.t = datetime.datetime(2026, 11, 8, 20, 0, tzinfo=UTC).timestamp()   # 01:30 on the 9th there
        self.shop.db["System Settings"]["System Settings"]["time_zone"] = ""
        self.svc = service(self.shop, self.clock)
        self.tag(category="Women's tops")
        (t,) = self.shop.tags()
        self.assertEqual((t["tagged_on"], t["hour"], t["colour"]), ("2026-11-09", 1, "Green"))

    def test_a_second_tag_at_a_price_already_read_back_asks_the_engine_nothing(self):
        self.tag()
        n = sum(1 for c in self.shop.calls if c[0] == "engine")
        self.tag()
        self.assertEqual(sum(1 for c in self.shop.calls if c[0] == "engine"), n)
        self.assertEqual(n, 2)                      # the encoder, then the reader, once

    def test_the_leads_colour_for_one_day(self):
        s = self.shop.db["PP PST Settings"][F.COMPANY]
        s["day_colour"], s["day_colour_on"] = "Green", "2026-11-04"
        self.later(app.STATION_KEEP_S + 1)
        self.tag()
        (t,) = self.shop.tags()
        self.assertEqual((t["item"], t["colour"], t["week_start"]), ("TOPS-GRN", "Green", "2026-11-04"))

    def test_each_refusal_writes_nothing_and_says_what_to_do(self):
        cases = [(dict(worker="Cy"), "no_worker"), (dict(worker="Zed"), "no_worker"), (dict(price=5.00), "no_price"),
                 (dict(price=19.99, category="Men's shirts"), "no_price"), (dict(category="Hats"), "no_price"),
                 (dict(price="nine"), "no_price")]
        for args, why in cases:
            self.assertEqual(self.tag(**args), {"state": "refused", "why": why}, args)
        self.assertEqual(self.shop.tags(), [])

    def test_no_item_of_this_weeks_colour(self):
        self.shop.db["Item"]["TOPS-BLU"]["pp_pst_tag_colour"] = "Pink"
        self.assertEqual(self.tag(), {"state": "refused", "why": "no_item", "colour": "Blue", "category": "Women's tops"})

    def test_an_item_with_no_barcode_mask(self):
        self.shop.db["Item"]["TOPS-BLU"]["custom_barcode_mask"] = ""
        self.assertEqual(self.tag(), {"state": "refused", "why": "no_mask", "item": "TOPS-BLU"})

    def test_a_label_the_engine_cannot_make(self):
        self.shop.db["Item"]["TOPS-BLU"]["barcodes"] = []
        self.assertEqual(self.tag(), {"state": "refused", "why": "no_label", "item": "TOPS-BLU"})
        self.assertEqual(self.shop.tags(), [])

    def test_a_site_whose_labels_carry_a_price_their_scan_does_not_read_back_prints_nothing(self):
        self.shop.old_engine = True                 # 19.99 * 100 is 1998.9999999999998: it reads back as 999.98
        self.assertEqual(self.tag(price=19.99), {"state": "refused", "why": "too_old", "item": "TOPS-BLU"})
        self.assertEqual(self.tag(price=4.99)["state"], "tagged")     # a price the old engine wrote right still prints
        self.assertEqual(len(self.shop.tags()), 1)

    def test_undo_takes_back_the_last_tag_of_this_cart_only(self):
        self.tag(4.99)
        self.tag(6.99)
        code, a = self.call("/pst/undo")
        self.assertEqual((a["state"], a["tag"]["price"]), ("undone", 6.99))
        self.assertEqual(sorted((t["price"], t["void"]) for t in self.shop.tags()), [(4.99, 0), (6.99, 1)])
        self.call("/pst/undo")
        self.assertEqual(self.call("/pst/undo")[1], {"state": "refused", "why": "no_undo"})


class Carts(Base):
    def stock(self, item, wh):
        return self.shop.stock.get((item, wh), 0)

    def fill(self):
        for p in (4.99, 4.99, 6.99, 19.99):
            self.tag(p)
        self.tag(6.99, "Men's shirts", "Ben")
        self.tag(6.99, "Men's shirts", "Ben")
        self.call("/pst/undo")                      # the last shirt taken back: never received

    def test_cart_full_receives_at_no_value_into_the_room_then_moves_the_same_lines_to_the_store(self):
        self.fill()
        code, a = self.call("/pst/cart", warehouse=F.STORE)
        self.assertEqual((code, a["state"], a["pieces"], a["place"], a["kept"]), (200, "sent", 5, "Store 12", False))
        (rc,), (tr,) = self.shop.entries("Material Receipt"), self.shop.entries("Material Transfer")
        self.assertEqual(sorted((i["item_code"], i["qty"]) for i in rc["items"]), [("SHIRT-BLU", 1), ("TOPS-BLU", 4)])
        self.assertTrue(all(i["basic_rate"] == 0 and i["allow_zero_valuation_rate"] == 1 and i["conversion_factor"] == 1
                            and i["uom"] == "Nos" and i["t_warehouse"] == F.ROOM for i in rc["items"]))
        self.assertEqual((rc["pp_pst_cart"], tr["pp_pst_cart"], rc["docstatus"], tr["docstatus"]), (a["cart"], a["cart"], 1, 1))
        self.assertEqual([(i["item_code"], i["qty"], i["s_warehouse"], i["t_warehouse"]) for i in tr["items"]],
                         [("SHIRT-BLU", 1, F.ROOM, F.STORE), ("TOPS-BLU", 4, F.ROOM, F.STORE)])
        self.assertEqual((self.stock("TOPS-BLU", F.STORE), self.stock("SHIRT-BLU", F.STORE), self.stock("TOPS-BLU", F.ROOM)), (4, 1, 0))
        self.assertEqual(self.shop.values.get(("TOPS-BLU", F.ROOM)), 0)
        self.assertEqual(sum(c[:2] == ("doc", "Stock Entry") for c in self.shop.calls), 2)      # the two inserts' own answers: neither is opened
        cart = self.shop.db["PP PST Cart"][a["cart"]]
        self.assertEqual((cart["state"], cart["receipt"], cart["transfer"], cart["open_for"], cart["pieces"]),
                         ("Sent", rc["name"], tr["name"], None, 5))
        live = [t for t in self.shop.tags() if not t["void"]]
        self.assertTrue(all(t["cart"] == a["cart"] for t in live))
        self.assertEqual([t.get("cart") for t in self.shop.tags() if t["void"]], [None])    # the taken-back tag stays out
        self.assertEqual(sum(i["qty"] for i in rc["items"]), len(live))

    def test_a_double_tap_posts_nothing_twice(self):
        self.fill()
        first = self.call("/pst/cart", warehouse=F.STORE)[1]
        again = self.call("/pst/cart", warehouse=F.STORE)[1]
        self.assertEqual(again, first)              # the cart just sent, told again
        self.later(app.LEASE_S + 1)
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[1], {"state": "refused", "why": "empty"})
        self.assertEqual((len(self.shop.entries("Material Receipt")), len(self.shop.entries("Material Transfer"))), (1, 1))

    def test_a_tap_while_another_posts_this_stations_cart_is_told_busy(self):
        self.fill()
        self.shop.fail["insert:Stock Entry"] = (0, "down")          # the first call stops after making the cart
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[0], 503)
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[1], {"state": "busy"})
        self.assertEqual(self.shop.entries(), [])

    def test_two_calls_at_once_make_one_cart(self):
        self.fill()
        self.shop.put("PP PST Cart", "PST-C-09999", station="PST-S-00001", state="Sent", destination=F.STORE, open_for="PST-S-00001")
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[1], {"state": "busy"})   # the unique open cart refused
        self.assertEqual(self.shop.entries(), [])

    def test_a_retry_after_a_lost_answer_takes_the_receipt_made_and_posts_it_once(self):
        self.fill()
        self.shop.fail["insert:Stock Entry:lose"] = (0, "lose")     # the receipt is made; its answer never arrives
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE), (503, {"state": "unavailable"}))
        self.assertEqual(len(self.shop.entries("Material Receipt")), 1)
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[1], {"state": "busy"})   # within the minute: wait
        self.tag(4.99)                              # a tag made meanwhile goes on the next cart, not this one
        self.later(app.LEASE_S + 1)
        a = self.call("/pst/cart", warehouse=F.STORE)[1]
        self.assertEqual((a["state"], a["pieces"], a["place"]), ("sent", 5, "Store 12"))
        self.assertEqual((len(self.shop.entries("Material Receipt")), len(self.shop.entries("Material Transfer"))), (1, 1))
        self.assertEqual((self.stock("TOPS-BLU", F.STORE), self.stock("TOPS-BLU", F.ROOM)), (4, 0))
        self.assertEqual(len(self.shop.tags(cart=None, void=0)), 1)
        self.assertEqual(self.call("/pst/board")[1]["cart"], 1)

    def test_a_failure_between_the_two_entries_leaves_the_cart_received_and_a_repeat_finishes_it(self):
        self.fill()
        self.shop.fail["insert:Stock Entry"] = (1, "down")          # the receipt posts, the transfer gets no answer
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[0], 503)
        (cart,) = self.shop.db["PP PST Cart"].values()
        self.assertEqual((cart["state"], self.stock("TOPS-BLU", F.ROOM)), ("Received", 4))
        self.later(app.LEASE_S + 1)
        a = self.call("/pst/cart", warehouse=F.STORE)[1]
        self.assertEqual(a["state"], "sent")
        self.assertEqual((len(self.shop.entries("Material Receipt")), len(self.shop.entries("Material Transfer"))), (1, 1))
        self.assertEqual((self.stock("TOPS-BLU", F.STORE), self.stock("TOPS-BLU", F.ROOM)), (4, 0))

    def test_a_lost_answer_after_the_transfer_posts_nothing_twice(self):
        self.fill()
        self.shop.fail["insert:Stock Entry:lose"] = (1, "lose")
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[0], 503)
        self.later(app.LEASE_S + 1)
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[1]["state"], "sent")
        self.assertEqual((len(self.shop.entries("Material Receipt")), len(self.shop.entries("Material Transfer"))), (1, 1))
        self.assertEqual(self.stock("TOPS-BLU", F.STORE), 4)

    def test_a_cart_kept_in_the_room_is_received_only_and_the_next_cart_starts(self):
        self.fill()
        a = self.call("/pst/cart", warehouse=F.ROOM)[1]
        self.assertEqual((a["state"], a["kept"]), ("sent", True))
        self.assertEqual((len(self.shop.entries("Material Receipt")), len(self.shop.entries("Material Transfer"))), (1, 0))
        self.assertEqual(self.shop.db["PP PST Cart"][a["cart"]]["state"], "Received")
        self.tag()
        self.later(app.LEASE_S + 1)
        b = self.call("/pst/cart", warehouse=F.STORE)[1]
        self.assertEqual((b["state"], b["pieces"]), ("sent", 1))
        self.assertNotEqual(a["cart"], b["cart"])

    def test_an_empty_cart_and_a_place_not_listed_are_refused(self):
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[1], {"state": "refused", "why": "empty"})
        self.tag()
        self.assertEqual(self.call("/pst/cart", warehouse="Elsewhere")[1], {"state": "refused", "why": "no_place"})
        self.assertEqual(self.shop.db.get("PP PST Cart", {}), {})

    def test_a_cart_whose_tags_were_all_taken_back_posts_nothing(self):
        self.tag()
        self.shop.fail["call:bulk_update"] = (0, "refuse")
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[0], 503)
        self.call("/pst/undo")
        self.later(app.LEASE_S + 1)
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[1], {"state": "refused", "why": "empty"})
        self.assertEqual(self.shop.entries(), [])


class Folds(Base):
    """The review's folds: a kept cart never moves when the room changes, a tap or an undo whose answer was lost counts
    once, a place refused for good is swapped for another, the read-back is asked again when the item changes, and a
    second station is left alone."""
    stock, fill = Carts.stock, Carts.fill

    def test_a_kept_cart_never_moves_when_the_settings_room_changes(self):
        self.fill()
        kept = self.call("/pst/cart", warehouse=F.ROOM)[1]
        self.assertTrue(kept["kept"])
        self.shop.db["PP PST Settings"][F.COMPANY]["room"] = F.OUTLET            # the lead moves the processing room
        self.shop.db["PP PST Settings"][F.COMPANY]["places"].append({"warehouse": F.OUTLET, "label": "Outlet room", "idx": 4})
        self.later(app.LEASE_S + 1)
        self.tag()
        b = self.call("/pst/cart", warehouse=F.STORE)[1]
        self.assertEqual((b["state"], b["pieces"]), ("sent", 1))
        self.assertNotEqual(b["cart"], kept["cart"])
        moves = self.shop.entries("Material Transfer")
        self.assertEqual([m["pp_pst_cart"] for m in moves], [b["cart"]])           # the kept cart moved nowhere
        self.assertEqual((self.stock("TOPS-BLU", F.ROOM), self.stock("SHIRT-BLU", F.ROOM)), (4, 1))
        self.assertEqual(self.shop.db["PP PST Cart"][kept["cart"]]["state"], "Received")

    def test_a_tap_whose_answer_was_lost_counts_once_when_tapped_again(self):
        self.shop.fail["insert:PP PST Tag:lose"] = (0, "lose")      # the tag is made; its answer never arrives
        req = "a1b2c3d4e5f60708"
        self.assertEqual(self.call("/pst/tag", worker="Ana", category="Women's tops", price=4.99, req=req)[0], 503)
        code, a = self.call("/pst/tag", worker="Ana", category="Women's tops", price=4.99, req=req)
        self.assertEqual((code, a["state"]), (200, "tagged"))
        (t,) = self.shop.tags()
        self.assertEqual((a["tag"]["name"], a["tag"]["barcode"], a["tag"]["price"]), (t["name"], t["barcode"], 4.99))
        self.assertEqual(self.call("/pst/board")[1]["cart"], 1)

    def test_an_undo_whose_answer_was_lost_takes_back_one_tag(self):
        self.tag(4.99)
        last = self.tag(6.99)["tag"]["name"]
        self.shop.fail["update:PP PST Tag:lose"] = (0, "lose")
        self.assertEqual(self.call("/pst/undo", tag=last)[0], 503)
        writes = sum(1 for c in self.shop.calls if c[:2] == ("update", "PP PST Tag"))
        a = self.call("/pst/undo", tag=last)[1]
        self.assertEqual((a["state"], a["tag"]["name"]), ("undone", last))
        self.assertEqual(sum(1 for c in self.shop.calls if c[:2] == ("update", "PP PST Tag")), writes)   # nothing written again
        self.assertEqual(sorted((t["price"], t["void"]) for t in self.shop.tags()), [(4.99, 0), (6.99, 1)])

    def test_an_undo_of_a_tag_written_since_it_was_read_takes_nothing_back(self):
        last = self.tag()["tag"]["name"]
        self.shop.hooks["update:PP PST Tag"] = lambda: self.shop.touch("PP PST Tag", last)
        self.assertEqual(self.call("/pst/undo", tag=last)[1], {"state": "refused", "why": "no_undo"})
        self.assertEqual([t["void"] for t in self.shop.tags()], [0])

    def test_a_place_refused_for_good_is_swapped_and_the_receipt_is_not_posted_again(self):
        self.fill()
        self.shop.fail["refuse:Material Transfer"] = (0, "refuse")
        a = self.call("/pst/cart", warehouse=F.STORE)[1]
        self.assertEqual(a, {"state": "refused", "why": "no_move", "place": "Store 12"})
        self.later(app.LEASE_S + 1)
        b = self.call("/pst/cart", warehouse=F.OUTLET)[1]
        self.assertEqual((b["state"], b["place"]), ("sent", "Outlet"))
        self.assertEqual((len(self.shop.entries("Material Receipt")), len(self.shop.entries("Material Transfer"))), (1, 1))
        self.assertEqual((self.stock("TOPS-BLU", F.OUTLET), self.stock("TOPS-BLU", F.STORE), self.stock("TOPS-BLU", F.ROOM)),
                         (4, 0, 0))

    def test_a_refused_place_then_keep_in_the_room_keeps_it_there(self):
        self.fill()
        self.shop.fail["refuse:Material Transfer"] = (0, "refuse")
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[1]["why"], "no_move")
        self.later(app.LEASE_S + 1)
        b = self.call("/pst/cart", warehouse=F.ROOM)[1]
        self.assertEqual((b["state"], b["kept"]), ("sent", True))
        self.assertEqual(self.shop.entries("Material Transfer"), [])
        self.assertEqual(self.shop.db["PP PST Cart"][b["cart"]]["open_for"], None)

    def test_a_cart_written_by_another_call_between_the_read_and_the_hold_posts_nothing(self):
        self.fill()
        self.shop.fail["insert:Stock Entry"] = (0, "down")         # the first call stops after making the cart
        self.call("/pst/cart", warehouse=F.STORE)
        (cart,) = self.shop.db["PP PST Cart"]
        self.later(app.LEASE_S + 1)
        self.shop.hooks["update:PP PST Cart"] = lambda: self.shop.touch("PP PST Cart", cart)   # just before this call's hold
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[1], {"state": "busy"})
        self.assertEqual(self.shop.entries(), [])
        self.later(app.LEASE_S + 1)
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[1]["state"], "sent")
        self.assertEqual(len(self.shop.entries("Material Receipt")), 1)

    def test_the_engine_is_asked_again_when_the_items_mask_changes(self):
        self.tag()
        asked = sum(1 for c in self.shop.calls if c[0] == "engine")
        self.shop.db["Item"]["TOPS-BLU"]["custom_barcode_mask"] = "Another label"
        self.later(app.ITEM_KEEP_S + 1)
        self.tag()
        self.assertEqual(sum(1 for c in self.shop.calls if c[0] == "engine"), asked + 2)

    def test_a_second_station_is_left_alone(self):
        signed(self.svc, "/pst/link", "PP PST Station", ["PST-S-00002"], F.SECRET, self.clock())
        other = self.shop.db["PP PST Station"]["PST-S-00002"]["link"].split("&t=")[1]
        mine = self.token
        self.token = other
        b_tag = self.tag(19.99)["tag"]["name"]
        self.token = mine
        self.tag(4.99)
        self.call("/pst/undo")
        self.tag(6.99)
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[1]["pieces"], 1)
        self.token = other
        self.assertEqual(self.call("/pst/board")[1]["cart"], 1)
        b = self.shop.db["PP PST Tag"][b_tag]
        self.assertEqual((b["void"], b.get("cart")), (0, None))
        self.token = mine
        c = self.tag(19.99)["tag"]["name"]                                   # A's tag, not sent
        self.token = other
        self.assertEqual(self.call("/pst/undo", tag=c)[1], {"state": "refused", "why": "no_undo"})
        self.assertEqual(self.shop.db["PP PST Tag"][c]["void"], 0)

    def test_a_station_moved_to_other_settings_stops_its_link(self):
        self.shop.put("PP PST Settings", "Other Co", company="Other Co")
        self.shop.db["PP PST Station"]["PST-S-00001"]["settings"] = "Other Co"
        self.later(app.STATION_KEEP_S + 1)
        self.assertEqual(self.call("/pst/board"), (404, {"state": "unknown"}))

    def test_health_says_whether_this_runtime_has_zone_data(self):
        code, body, _ = self.svc.handle("GET", "/health", {}, b"")
        self.assertEqual((code, json.loads(body)), (200, {"ok": 1, "zones": True}))

    def test_an_unknown_zone_name_is_the_sites_own_default_not_utc(self):
        self.clock.t = datetime.datetime(2026, 11, 8, 20, 0, tzinfo=UTC).timestamp()   # 01:30 on the 9th in the default
        self.shop.db["System Settings"]["System Settings"]["time_zone"] = "Mars/Olympus"
        self.svc = service(self.shop, self.clock)
        self.tag()
        (t,) = self.shop.tags()
        self.assertEqual((t["tagged_on"], t["hour"]), ("2026-11-09", 1))


class Station030(Base):
    """0.3.0, from the thrift walk: the worker's own count today, this cart's tags each taken back on its own, and a cart
    that books exactly the tags left in it."""
    def test_the_board_read_for_a_worker_counts_her_tags_today_at_every_station(self):
        self.tag(); self.tag(6.99); self.tag(6.99, "Men's shirts", "Ben")
        signed(self.svc, "/pst/link", "PP PST Station", ["PST-S-00002"], F.SECRET, self.clock())
        mine, self.token = self.token, self.shop.db["PP PST Station"]["PST-S-00002"]["link"].split("&t=")[1]
        self.tag(19.99)                                                        # Ana at the other station too
        self.token = mine
        self.call("/pst/undo")                                                 # Ben's shirt taken back: not counted
        self.assertEqual(self.call("/pst/board", worker="Ana")[1]["today"], 3)
        self.assertEqual(self.call("/pst/board", worker="Ben")[1]["today"], 0)
        self.assertIsNone(self.call("/pst/board")[1]["today"])                 # no worker named: no count
        self.assertIsNone(self.call("/pst/board", worker="Zed")[1]["today"])   # not one of the settings' workers
        self.later(86400)                                                      # tomorrow: a new day
        self.assertEqual(self.call("/pst/board", worker="Ana")[1]["today"], 0)

    def test_the_carts_tags_are_listed_newest_first_and_any_one_is_taken_back(self):
        a = self.tag(4.99)["tag"]["name"]; b = self.tag(6.99)["tag"]["name"]; c = self.tag(6.99, "Men's shirts", "Ben")["tag"]["name"]
        got = self.call("/pst/tags")[1]
        self.assertEqual(([t["name"] for t in got["tags"]], got["more"]), ([c, b, a], False))
        self.assertEqual(got["tags"][0], {"name": c, "price": 6.99, "category": "Men's shirts", "worker": "Ben"})
        u = self.call("/pst/undo", tag=b)[1]
        self.assertEqual((u["state"], u["tag"]["name"], u["tag"]["worker"]), ("undone", b, "Ana"))
        self.assertEqual([t["name"] for t in self.call("/pst/tags")[1]["tags"]], [c, a])

    def test_a_cart_after_a_middle_tag_is_taken_back_books_exactly_the_tags_left(self):
        self.tag(4.99); mid = self.tag(19.99)["tag"]["name"]; self.tag(6.99, "Men's shirts", "Ben")
        self.call("/pst/undo", tag=mid)
        a = self.call("/pst/cart", warehouse=F.STORE)[1]
        self.assertEqual((a["state"], a["pieces"]), ("sent", 2))
        (rc,), (tr,) = self.shop.entries("Material Receipt"), self.shop.entries("Material Transfer")
        self.assertEqual(sorted((i["item_code"], i["qty"]) for i in rc["items"]), [("SHIRT-BLU", 1), ("TOPS-BLU", 1)])
        self.assertEqual(sorted((i["item_code"], i["qty"]) for i in tr["items"]), [("SHIRT-BLU", 1), ("TOPS-BLU", 1)])
        self.assertEqual(self.shop.db["PP PST Tag"][mid].get("cart"), None)
        self.assertEqual(self.call("/pst/undo", tag=mid)[1]["state"], "undone")            # still taken back (an answer lost)
        sent = [t["name"] for t in self.shop.tags() if t.get("cart") == a["cart"]][0]
        self.assertEqual(self.call("/pst/undo", tag=sent)[1], {"state": "refused", "why": "no_undo"})   # in a sent cart
        self.assertEqual(self.call("/pst/tags")[1]["tags"], [])

    def test_a_cart_received_but_not_sent_shows_on_the_board_as_open(self):
        self.tag()
        self.assertFalse(self.call("/pst/board")[1]["open_cart"])
        self.shop.fail["insert:Stock Entry"] = (1, "down")          # the receipt posts, the transfer gets no answer
        self.assertEqual(self.call("/pst/cart", warehouse=F.STORE)[0], 503)
        b = self.call("/pst/board")[1]
        self.assertEqual((b["cart"], b["open_cart"]), (0, True))        # stamped, received, not sent: Send cart continues
        self.later(app.LEASE_S + 1)
        self.assertEqual(self.call("/pst/cart", warehouse=F.OUTLET)[1]["state"], "sent")
        self.assertFalse(self.call("/pst/board")[1]["open_cart"])

    def test_only_the_last_hundred_are_listed(self):
        for _ in range(app.TAGS_SHOWN + 1):
            self.tag()
        got = self.call("/pst/tags")[1]
        self.assertEqual((len(got["tags"]), got["more"]), (app.TAGS_SHOWN, True))


class WorkOut(Base):
    def setUp(self):
        super().setUp()
        self.shop.put("PP PST Report", "PST-R-00001", from_date="2026-11-04", to_date="2026-11-04", settings="")

    def press(self):
        code, a = signed(self.svc, "/pst/work", "PP PST Report", ["PST-R-00001"], F.WORK_SECRET, self.clock())
        self.assertEqual(code, 200, a)
        return a["message"]["body"], self.shop.db["PP PST Report"]["PST-R-00001"]

    def day(self):
        for p in (4.99, 6.99, 19.99):
            self.tag(p)
        self.later(3600)
        self.tag(4.99)
        self.tag(6.99, "Men's shirts", "Ben")
        self.tag(6.99, "Men's shirts", "Ben")
        self.call("/pst/undo")
        self.call("/pst/cart", warehouse=F.STORE)

    def test_the_rows_by_worker_add_up_to_the_tags_and_the_cart(self):
        self.day()
        body, r = self.press()
        self.assertEqual(r["worker_rows"], [
            {"day": "2026-11-04", "station": "PST-S-00001", "worker": "Ana", "pieces": 4, "hours": 2, "per_hour": 2.0},
            {"day": "2026-11-04", "station": "PST-S-00001", "worker": "Ben", "pieces": 1, "hours": 1, "per_hour": 1.0}])
        (rc,) = self.shop.entries("Material Receipt")
        self.assertEqual(sum(x["pieces"] for x in r["worker_rows"]), len(self.shop.tags(void=0)))
        self.assertEqual(sum(x["pieces"] for x in r["worker_rows"]), sum(i["qty"] for i in rc["items"]))
        self.assertEqual(self.svc.last_read, "grouped")
        self.assertTrue(body.startswith("2 worker rows and 1 colour row written. 2026-11-04 to 2026-11-04: 5 pieces"))

    def test_the_summary_writes_its_dates_as_the_site_does(self):
        self.shop.db["System Settings"]["System Settings"]["date_format"] = "mm-dd-yyyy"
        self.day()
        body, r = self.press()
        self.assertTrue(r["summary"].startswith("11-04-2026 to 11-04-2026: 5 pieces"), r["summary"])
        self.assertIn("11-04-2026 to 11-04-2026", body)
        self.assertEqual(r["worker_rows"][0]["day"], "2026-11-04")             # the rows stay dates, Desk writes them

    def test_sell_through_reads_the_colours_items_in_the_stores_in_the_weeks_window(self):
        self.day()
        self.shop.sales += [("2026-11-05", F.STORE, "TOPS-BLU", 2), ("2026-11-06", F.OUTLET, "SHIRT-BLU", 1),
                            ("2026-11-05", F.STORE, "TOPS-GRN", 5), ("2026-11-05", F.ROOM, "TOPS-BLU", 9),
                            ("2026-11-20", F.STORE, "TOPS-BLU", 7)]
        self.later(3 * 86400)                       # today is the 7th: the window ends today, not on the 15th
        _, r = self.press()
        self.assertEqual(r["colour_rows"], [{"colour": "Blue", "week_start": "2026-11-02", "tagged": 5, "sold": 3.0,
                                             "sell_through": 60.0}])
        reads = [c[2] for c in self.shop.calls if c[:2] == ("rows", app.TILL)]
        self.assertTrue(reads)
        for f in reads:
            self.assertIn([app.TILL_LINE, "warehouse", "in", [F.STORE, F.OUTLET]], f)                 # the room is no store
            self.assertIn(["posting_date", ">=", "2026-11-02"], f)
            self.assertIn(["posting_date", "<=", "2026-11-07"], f)

    def test_sell_through_counts_a_piece_once_when_it_leaves_the_store(self):
        self.day()
        self.shop.sales += [("2026-11-04", F.STORE, "TOPS-BLU", 1, {"transaction_mode": "FulFillment"}),       # paid now,
                            ("2026-11-04", F.STORE, "TOPS-BLU", 1, {"transaction_mode": "Delivery"})]          # collected
        _, r = self.press()
        self.assertEqual(r["colour_rows"][0]["sold"], 1.0)

    def test_a_shop_that_refuses_a_grouped_read_is_read_a_page_at_a_time_with_the_same_rows(self):
        self.day()
        _, grouped = self.press()
        rows = json.loads(json.dumps(grouped["worker_rows"]))
        self.shop.no_grouping = True
        _, paged = self.press()
        self.assertEqual(self.svc.last_read, "pages")
        self.assertEqual(paged["worker_rows"], rows)

    def test_a_misfilled_report_says_what_to_fix_and_reads_no_tag(self):
        r = self.shop.db["PP PST Report"]["PST-R-00001"]
        for frm, to, words in (("", "2026-11-04", "fill From and To"), ("2026-11-05", "2026-11-04", "fill From and To"),
                               ("2026-01-01", "2026-11-04", "at most 92 days")):
            r["from_date"], r["to_date"] = frm, to
            body, _ = self.press()
            self.assertIn(words, body)
        self.assertFalse(any(c[0] == "rows" and c[1] == "PP PST Tag" for c in self.shop.calls))

    def test_two_settings_records_and_none_named_asks_which(self):
        self.shop.put("PP PST Settings", "Other Co", company="Other Co")
        body, _ = self.press()
        self.assertIn("choose the settings", body)


if __name__ == "__main__":
    unittest.main()
