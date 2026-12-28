"""S56's service against a stand-in shop (``fakeshop.py``): the press that makes a code, and the guest's two calls."""

import base64
import hashlib
import hmac
import json
import os
import re
import sys
import time
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "service"), os.path.dirname(HERE)]
sys.path.append(os.path.join(os.path.dirname(HERE), "..", "..", "tools", "contracts"))
import app  # noqa: E402
import fakeshop as F  # noqa: E402
import gor  # noqa: E402
from reading_point import ReadingPoint  # noqa: E402

ORDER = "6f1c2b9e-0d4a-4c1e-9a3b-1f2e3d4c5b6a"


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


def service(shop, clock=None):
    conf = {"IVN_SHOP_URL": f"https://{F.SITE}", "IVN_SHOP_KEY": "k:s", "IVN_CODE_SECRET": F.SECRET, "GOR_PAGE_URL": F.PAGE}
    clock = clock or Clock()
    return app.Service(conf, tenant=shop, clock=clock)


def press(svc, names, secret=F.SECRET, ts=None, doctype="PP GOR Code"):
    raw = json.dumps({"point": "desk_action/1", "context": {"v": 1, "user": "manager@bistro", "lang": "en",
                                                            "records": [{"doctype": doctype, "name": n} for n in names]}}).encode()
    ts = str(int(ts or time.time()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    return svc.handle("POST", "/gor/code", {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}, raw)


def answer(res):
    code, body, _ = res
    return code, json.loads(body)


def token_of(shop, name):
    return shop.codes[name]["link"].split("&t=")[1]


def guest(svc, path, t, **extra):
    return answer(svc.handle("POST", path, {}, json.dumps(dict({"s": F.SITE, "t": t}, **extra)).encode()))


def made(shop, svc, name="GOR-CODE-00001"):
    """The code made by a press, and its token as printed."""
    code, out = answer(press(svc, [name]))
    assert code == 200 and out["message"]["level"] == "success", out
    return token_of(shop, name.replace("%", ""))


def latte(**kw):
    return dict({"item_code": "LATTE", "qty": 1, "options": ["OAT"]}, **kw)


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.shop = F.FakeTenant(codes=[F.code("GOR-CODE-00001"), F.code("GOR-CODE-00002", kind="Kiosk",
                                                                          kiosk_name="By the door")])
        self.clock = Clock()
        self.svc = service(self.shop, self.clock)

    # ── Make code ──
    def test_c1_an_unsigned_or_wrongly_signed_press_is_refused(self):
        self.assertEqual(answer(press(self.svc, ["GOR-CODE-00001"], secret="wrong"))[0], 401)
        self.assertEqual(answer(press(self.svc, ["GOR-CODE-00001"], ts=time.time() - 3600))[0], 401)
        self.assertEqual(self.shop.calls, [])

    def test_c2_make_code_writes_a_signed_link_its_qr_and_what_it_was_made_for(self):
        t = made(self.shop, self.svc)
        c = self.shop.codes["GOR-CODE-00001"]
        self.assertEqual(c["number"], 1)
        self.assertTrue(c["link"].startswith(F.PAGE + "/#s=" + F.SITE + "&t="))
        self.assertEqual(gor.code_of(F.SITE, t.replace("%2E", "."), [F.SECRET.encode()]), ("GOR-CODE-00001", 1))
        self.assertTrue(c["qr"].startswith("data:image/svg+xml;base64,"))
        self.assertEqual(c["made_for"], "Table|Bistro - BC|FP-T12")

    def test_c2b_one_code_says_print_its_card_and_several_say_print_each_card(self):
        code, out = answer(press(self.svc, ["GOR-CODE-00001"]))
        self.assertIn("Print its card", out["message"]["body"])
        code, out = answer(press(self.svc, ["GOR-CODE-00001", "GOR-CODE-00002"]))
        self.assertIn("2 codes are made", out["message"]["body"])
        self.assertIn("Print each card", out["message"]["body"])
        self.assertNotIn("Print its card", out["message"]["body"])

    def test_c3_make_code_again_stops_the_old_card(self):
        old = made(self.shop, self.svc)
        self.assertEqual(guest(self.svc, "/gor/menu", old)[1]["state"], "open")
        new = made(self.shop, self.svc)
        self.assertEqual(self.shop.codes["GOR-CODE-00001"]["number"], 2)
        self.clock.t += app.CODE_KEEP_S                                  # a copy that read the old code keeps it this long
        self.assertEqual(guest(self.svc, "/gor/menu", old), (404, {"state": "unknown"}))
        self.assertEqual(guest(self.svc, "/gor/menu", new)[1]["state"], "open")

    def test_c4_a_table_not_on_the_floor_and_a_nameless_kiosk_get_no_code(self):
        self.shop.codes["GOR-CODE-00001"]["place"] = "FP-GONE"
        self.shop.codes["GOR-CODE-00002"]["kiosk_name"] = " "
        code, out = answer(press(self.svc, ["GOR-CODE-00001", "GOR-CODE-00002"]))
        self.assertEqual(out["message"]["level"], "warning")
        self.assertIn("not an active table", out["message"]["body"])
        self.assertIn("name the kiosk", out["message"]["body"])
        self.assertEqual(self.shop.codes["GOR-CODE-00001"]["number"], 0)

    def test_c5_a_code_changed_a_moment_ago_is_not_overwritten(self):
        self.shop.stale_code = 1
        out = answer(press(self.svc, ["GOR-CODE-00001"]))[1]
        self.assertIn("changed a moment ago", out["message"]["body"])
        self.assertEqual(self.shop.codes["GOR-CODE-00001"]["number"], 0)

    def test_c6_a_press_on_another_record_type_is_refused_before_anything_is_read(self):
        self.assertEqual(answer(press(self.svc, ["GOR-CODE-00001"], doctype="PP GOR Settings"))[0], 400)
        self.assertEqual(self.shop.calls, [])

    # ── the guest's link ──
    def test_g1_a_forged_or_edited_link_is_refused_before_the_shop_is_read(self):
        t = made(self.shop, self.svc)
        self.shop.calls.clear()
        record, number, sig = t.replace("%2E", ".").rsplit(".", 2)
        for bad in (f"GOR-CODE-00002.{number}.{sig}", f"{record}.9.{sig}", f"{record}.{number}.{'A' * 22}", "", "x" * 300):
            self.assertEqual(guest(self.svc, "/gor/menu", bad), (404, {"state": "unknown"}), bad)
        self.assertEqual(answer(self.svc.handle("POST", "/gor/menu", {}, json.dumps({"s": "other.example.com", "t": t}).encode())),
                         (404, {"state": "unknown"}))
        self.assertEqual(self.shop.calls, [])

    def test_g2_a_code_whose_table_changed_since_it_was_made_is_refused(self):
        t = made(self.shop, self.svc)
        self.shop.codes["GOR-CODE-00001"]["place"] = F.T14
        self.clock.t += app.CODE_KEEP_S
        self.assertEqual(guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()]), (404, {"state": "unknown"}))
        self.assertEqual(self.shop.checks, {})

    def test_g3_the_stores_switch_off_answers_ask_staff(self):
        t = made(self.shop, self.svc)
        self.shop.settings[F.CO]["stores"][0]["tables_on"] = 0
        self.clock.t += app.CODE_KEEP_S
        code, out = guest(self.svc, "/gor/menu", t)
        self.assertEqual((code, out["state"], out["say"]), (200, "closed", "ask_staff"))

    # ── the menu ──
    def test_m1_the_menu_is_the_registers_groups_dishes_choices_and_prices(self):
        t = made(self.shop, self.svc)
        code, out = guest(self.svc, "/gor/menu", t)
        self.assertEqual((code, out["state"], out["where"], out["currency"]), (200, "open", "Table 12", "EUR"))
        self.assertEqual([s["group"] for s in out["menu"]], ["Drinks", "Mains"])
        dishes = gor.dishes_of(out["menu"])
        self.assertNotIn("OAT", dishes)                                  # sold only as a choice
        latte_ = dishes["LATTE"]
        self.assertEqual(latte_["price"], 3.2)
        milk = {c["code"]: c["price"] for c in latte_["groups"][0]["choices"]}
        self.assertEqual(milk, {"OAT": 0.6, "COW": 0.0})                 # the row's Amount, else the list price
        self.assertEqual(latte_["groups"][1]["choices"][0]["price"], 0.4)  # the list price less the row's 50%
        bacon = [c for c in dishes["BURGER"]["groups"][0]["choices"] if c["code"] == "BACON"][0]
        self.assertEqual(bacon["price"], 1.0)                             # 1.50 less 0.50
        self.assertEqual((out["most_lines"], out["most_qty"]), (50, 99))

    def test_m2_a_register_with_no_menu_groups_answers_ask_staff(self):
        self.shop.register["item_groups"] = []
        t = made(self.shop, self.svc)
        self.assertEqual(guest(self.svc, "/gor/menu", t)[1]["say"], "ask_staff")

    def test_m3_the_menu_is_kept_two_minutes(self):
        t = made(self.shop, self.svc)
        guest(self.svc, "/gor/menu", t)
        self.assertEqual(self.shop.calls.count("LIST POS Profile"), 1)
        guest(self.svc, "/gor/menu", t)
        self.assertEqual(self.shop.calls.count("LIST POS Profile"), 1)

    def test_m8_the_menu_keeps_the_registers_order_of_groups_whatever_order_they_are_read_in(self):
        self.shop.register["item_groups"].reverse()                      # read last first; their own numbers are unchanged
        t = made(self.shop, self.svc)
        self.assertEqual([s["group"] for s in guest(self.svc, "/gor/menu", t)[1]["menu"]], ["Drinks", "Mains"])

    def test_m9_a_register_the_apps_user_may_not_see_is_unavailable_never_a_menu_less_store(self):
        self.shop.register_hidden = True
        t = made(self.shop, self.svc)
        self.assertEqual(guest(self.svc, "/gor/menu", t), (503, {"state": "unavailable"}))

    # ── an order at a table ──
    def test_m10_without_the_dishes_choices_there_is_no_menu_and_no_order(self):
        """What a site answers once the app's role has lost *Read* on Item: 200, each dish by its name and a few words, and no error."""
        real, t = self.shop.rows, made(self.shop, self.svc)

        def rows(doctype, fields, *a, **k):
            got = real(doctype, fields, *a, **k)
            if doctype not in ("Item", "Cross Selling Product Detail", "Item Variant Attribute"):
                return got
            with unittest.mock.patch.object(app.Tenant, "_data", return_value=[{f: r[f] for f in ("name", "item_name", "item_group") if f in r} for r in got]):
                return app.Tenant("https://x.example", "k", "s").rows(doctype, fields, [])
        self.shop.rows = rows
        self.assertEqual(guest(self.svc, "/gor/menu", t), (503, {"state": "unavailable"}))
        self.assertEqual(guest(self.svc, "/gor/order", t, key=ORDER, lines=[{"item_code": "LATTE", "qty": 1, "options": []}]), (503, {"state": "unavailable"}))
        self.assertEqual(self.shop.checks, {})
        self.shop.rows = real                   # given back: the next guest has the choices, the one a latte must have too
        code, out = guest(self.svc, "/gor/menu", t)
        self.assertEqual((code, [g["label"] for s in out["menu"] for d in s["dishes"] if d["code"] == "LATTE" for g in d["groups"]]), (200, ["Milk", "Extras"]))

    def test_o1_no_bill_at_the_table_opens_one_and_adds_the_lines_unsent_under_the_course(self):
        t = made(self.shop, self.svc)
        code, out = guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte(note="extra hot\n<b>"), {"item_code": "SALAD", "qty": 2}])
        self.assertEqual((code, out["state"], out["say"]), (200, "sent", "sent_table"))
        (chk,) = self.shop.checks.values()
        self.assertEqual((chk["place"], chk["source_ref"]), (F.T12, "GOR-CODE-00001"))
        self.assertEqual([ln["item_code"] for ln in chk["lines"]], ["LATTE", "SALAD"])
        self.assertEqual({ln["course"] for ln in chk["lines"]}, {"Guest order"})
        self.assertEqual(chk["lines"][0]["options"], [{"item_code": "OAT", "option_group": "Milk"}])
        self.assertEqual(chk["lines"][0]["note"], "extra hot <b>")
        opened = [s for s in self.shop.sent if isinstance(s, dict) and "pos_profile" in s][0]
        self.assertEqual((opened["store"], opened["pos_profile"], opened["source"]), (F.STORE, F.REG, "guest_ordering"))
        self.assertNotEqual(opened["key"], ORDER)                          # the door's key is made from the page's

    def test_o2_one_bill_at_the_table_gets_the_lines(self):
        self.shop.checks["CHK-SRV"] = {"check": "CHK-SRV", "place": F.T12, "lines": [{"item_code": "WATER"}]}
        t = made(self.shop, self.svc)
        self.assertEqual(guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])[1]["state"], "sent")
        self.assertEqual(list(self.shop.checks), ["CHK-SRV"])
        self.assertEqual(len(self.shop.checks["CHK-SRV"]["lines"]), 2)
        self.assertNotIn("CALL check_open", self.shop.calls)

    def test_o3_two_bills_at_the_table_are_refused_and_nothing_is_written(self):
        for c in ("CHK-A", "CHK-B"):
            self.shop.checks[c] = {"check": c, "place": F.T12, "lines": []}
        t = made(self.shop, self.svc)
        out = guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])[1]
        self.assertEqual((out["state"], out["say"]), ("refused", "many_bills"))
        self.assertEqual([c["lines"] for c in self.shop.checks.values()], [[], []])

    def test_o4_a_retry_after_a_lost_answer_opens_and_adds_once(self):
        t = made(self.shop, self.svc)
        self.shop.lose = {"check_open": 1}
        self.assertEqual(guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()]), (503, {"state": "unavailable"}))
        self.assertEqual(guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])[1]["state"], "sent")
        self.shop.lose = {"check_add_lines": 1}
        k2 = "1f1c2b9e-0d4a-4c1e-9a3b-1f2e3d4c5b6a"
        self.assertEqual(guest(self.svc, "/gor/order", t, key=k2, lines=[latte()])[0], 503)
        self.assertEqual(guest(self.svc, "/gor/order", t, key=k2, lines=[latte()])[1]["state"], "sent")
        (chk,) = self.shop.checks.values()
        self.assertEqual(len(chk["lines"]), 2)

    def test_o5_two_guests_at_a_free_table_land_on_one_check(self):
        t = made(self.shop, self.svc)
        self.assertEqual(guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])[1]["state"], "sent")
        k2 = "2f1c2b9e-0d4a-4c1e-9a3b-1f2e3d4c5b6a"
        self.assertEqual(guest(self.svc, "/gor/order", t, key=k2, lines=[latte()])[1]["state"], "sent")
        (chk,) = self.shop.checks.values()
        self.assertEqual(len(chk["lines"]), 2)

    def test_o5b_a_guest_beaten_to_a_free_table_adds_to_the_first_guests_check(self):
        t = made(self.shop, self.svc)
        self.shop.beaten_to_it = {"check": "CHK-FIRST", "place": F.T12, "lines": []}     # after this guest's floor read
        self.assertEqual(guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])[1]["state"], "sent")
        self.assertEqual(list(self.shop.checks), ["CHK-FIRST"])
        self.assertEqual(len(self.shop.checks["CHK-FIRST"]["lines"]), 1)

    def test_o5c_a_tables_first_order_asks_for_a_free_table(self):
        t = made(self.shop, self.svc)
        guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])
        self.assertTrue([s for s in self.shop.sent if isinstance(s, dict) and s.get("only_if_free") is True and s.get("place")])

    def test_o5d_a_dish_sold_out_since_the_menu_says_so(self):
        t = made(self.shop, self.svc)
        self.shop.door_refuse = ("check_add_lines", "ItemUnavailableError", 417)
        self.assertEqual(guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])[1]["say"], "item_refused")

    def test_o5e_a_dish_the_till_refuses_by_name_is_said_in_the_tills_words(self):
        t = made(self.shop, self.svc)
        said = "Not available now: Latte (sold out). Take it off to carry on."
        self.shop.door_refuse = ("check_add_lines", "ItemUnavailableError", 417, said)
        out = guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])[1]
        self.assertEqual((out["state"], out["words"]), ("refused", said))             # the page shows the words as they are
        with open(os.path.join(os.path.dirname(HERE), "service", "page.js")) as f:
            self.assertNotIn(out["say"], f.read())                                   # the page has no sentence of its own for it
        self.assertEqual(app._said({"_server_messages": json.dumps([json.dumps({"message": "Not <b>now</b>: Latte &amp; Tea\n(sold out)"})])}),
                         "Not now : Latte & Tea (sold out)")
        self.assertEqual(app._said({"_server_messages": "not json"}), "")

    def test_o6_a_retry_of_lines_since_moved_says_it_was_sent_once(self):
        t = made(self.shop, self.svc)
        self.shop.checks["CHK-SRV"] = {"check": "CHK-SRV", "place": F.T12, "lines": []}
        guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])
        self.shop.checks.pop("CHK-SRV")                                 # paid at the till since
        out = guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])[1]
        self.assertEqual((out["state"], out["say"]), ("refused", "sent_twice"))

    def test_o7_the_apps_set_up_refused_by_the_door_answers_ask_staff(self):
        t = made(self.shop, self.svc)
        self.shop.door_refuse = ("check_open", "TableServiceOffError", 417)
        self.assertEqual(guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])[1]["say"], "ask_staff")

    def test_o8_the_order_is_checked_against_the_menu_and_the_stores_limits(self):
        t = made(self.shop, self.svc)
        bad = [[], [{"item_code": "OAT"}], [{"item_code": "NOPE"}], [latte(qty=100)], [latte(qty=0)], [latte(qty="2")],
               [latte(qty=1.5)], [latte(options=[])], [latte(options=["OAT", "COW"])], [latte(options=["OAT", "OAT"])],
               [latte(options=["OAT", "CHEESE"])], [latte(options=["OAT", "SHOT", "SHOT"])], [latte()] * 51, "x"]
        for i, lines in enumerate(bad):
            out = guest(self.svc, "/gor/order", t, key=f"{ORDER[:-2]}{i:02d}", lines=lines)[1]
            self.assertEqual(out["state"], "refused", lines)
        self.assertEqual(self.shop.checks, {})

    def test_o9_a_key_that_is_not_a_fresh_value_is_refused(self):
        t = made(self.shop, self.svc)
        for k in ("", "short", "x" * 70, "../../etc", None, 7):
            self.assertEqual(guest(self.svc, "/gor/order", t, key=k, lines=[latte()]), (400, {"state": "unknown"}))
        self.assertEqual(self.shop.checks, {})

    def test_o10_a_bill_being_paid_takes_no_guest_order(self):
        self.shop.checks["CHK-PAY"] = {"check": "CHK-PAY", "place": F.T12, "lines": [], "paying": 1}
        t = made(self.shop, self.svc)
        out = guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])[1]
        self.assertEqual((out["state"], out["say"]), ("refused", "paying"))
        self.assertEqual(self.shop.checks["CHK-PAY"]["lines"], [])

    def test_o11_one_check_a_table_even_with_two_cards_on_it(self):
        self.shop.codes["GOR-CODE-00003"] = F.code("GOR-CODE-00003")      # a second card at the same table
        t1, t3 = made(self.shop, self.svc), made(self.shop, self.svc, "GOR-CODE-00003")
        self.assertEqual(guest(self.svc, "/gor/order", t1, key=ORDER, lines=[latte()])[1]["state"], "sent")
        k2 = "3f1c2b9e-0d4a-4c1e-9a3b-1f2e3d4c5b6a"
        self.assertEqual(guest(self.svc, "/gor/order", t3, key=k2, lines=[latte()])[1]["state"], "sent")
        self.assertEqual(len(self.shop.checks), 1)

    def test_o12_a_body_the_page_never_sends_is_refused_and_nothing_is_written(self):
        t = made(self.shop, self.svc)
        for i, lines in enumerate(([{"item_code": ["LATTE"]}], [latte(options=[{"a": 1}])], [latte(options=[["OAT"]])],
                                   [{"item_code": {"x": 1}}])):
            code, out = guest(self.svc, "/gor/order", t, key=f"{ORDER[:-2]}{i:02d}", lines=lines)
            self.assertEqual((code, out["state"]), (200, "refused"), lines)
        self.assertEqual(guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()], s=["x"])[0], 400)
        self.assertEqual(self.shop.checks, {})

    def test_o13_a_table_switched_off_after_the_floor_read_is_ask_staff_not_sent(self):
        t = made(self.shop, self.svc)
        self.shop.door_refuse = ("check_open", "CheckRequestError", 417)
        out = guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])[1]
        self.assertEqual((out["state"], out["say"]), ("closed", "ask_staff"))

    def test_m4_a_gift_card_in_a_menu_group_is_not_on_the_menu(self):
        t = made(self.shop, self.svc)
        self.assertNotIn("GIFT", gor.dishes_of(guest(self.svc, "/gor/menu", t)[1]["menu"]))

    def test_m5_a_menu_is_priced_in_one_call_and_asks_nothing_again_inside_the_cache_window(self):
        t = made(self.shop, self.svc)
        dishes = gor.dishes_of(guest(self.svc, "/gor/menu", t)[1]["menu"])
        asked = [c for c in self.shop.calls if c == "CALL item_prices"]
        self.assertEqual(len(asked), 1)                               # every dish and choice in one read
        self.assertNotIn("CALL get_item_details", self.shop.calls)
        self.assertEqual((dishes["LATTE"]["price"], dishes["BURGER"]["price"], dishes["COLD-L"]["price"]), (3.2, 11.0, 4.5))
        guest(self.svc, "/gor/menu", t)
        self.assertEqual(len([c for c in self.shop.calls if c == "CALL item_prices"]), 1)

    def test_m6_a_list_of_more_than_500_codes_is_read_in_two_calls_and_an_item_left_out_is_blank(self):
        codes = ["LATTE", "GHOST-1"] + [f"X{i}" for i in range(598)]
        got = self.svc.prices(self.shop, F.REG, codes, self.clock())
        self.assertEqual(len([c for c in self.shop.calls if c == "CALL item_prices"]), 2)
        self.assertEqual((got["LATTE"], got["GHOST-1"], got["X7"], len(got)), (3.2, None, 0.0, 600))

    def test_m5b_a_menu_the_time_budget_cut_prices_only_what_it_missed_soon_after(self):
        t = made(self.shop, self.svc)
        self.shop.slow, self.shop.tick = {"BURGER"}, self.clock     # the first batch takes the budget
        real, app.PRICE_BATCH = app.PRICE_BATCH, 2
        try:
            first = gor.dishes_of(guest(self.svc, "/gor/menu", t)[1]["menu"])
            self.assertEqual((first["BURGER"]["price"], first["SALAD"]["price"]), (11.0, None))
            self.shop.slow = set()
            asked = len([c for c in self.shop.calls if c == "CALL item_prices"])
            self.clock.t += app.MENU_SHORT_S
            second = gor.dishes_of(guest(self.svc, "/gor/menu", t)[1]["menu"])
        finally:
            app.PRICE_BATCH = real
        self.assertEqual((second["BURGER"]["price"], second["SALAD"]["price"]), (11.0, 7.5))
        self.assertEqual(len([c for c in self.shop.calls if c == "CALL item_prices"]) - asked, 3)   # the batches it missed: never the first again
        self.clock.t += app.MENU_SHORT_S
        guest(self.svc, "/gor/menu", t)
        self.assertEqual(len([c for c in self.shop.calls if c == "CALL item_prices"]) - asked, 3)   # full: 2 minutes

    def test_s1_a_dish_sold_in_sizes_is_one_family_with_its_picture(self):
        t = made(self.shop, self.svc)
        dishes = gor.dishes_of(guest(self.svc, "/gor/menu", t)[1]["menu"])
        self.assertNotIn("COLD", dishes)                                  # the template is never a dish
        self.assertEqual([(dishes[c]["family"], dishes[c]["base"], dishes[c]["size"]) for c in ("COLD-L", "COLD-R")],
                         [("COLD", "Cold brew", "Large"), ("COLD", "Cold brew", "Regular")])
        self.assertEqual(dishes["COLD-R"]["image"], f"https://{F.SITE}/files/cold.jpg")   # the template's picture
        self.assertEqual(dishes["LATTE"]["image"], f"https://{F.SITE}/files/latte%20one.jpg")
        self.assertEqual(dishes["BURGER"]["image"], "")
        self.assertNotIn("family", dishes["LATTE"])
        self.assertEqual((dishes["COLD-R"]["price"], dishes["COLD-L"]["price"]), (4.0, 4.5))

    def test_s2_a_retailer_that_does_not_let_the_app_read_sizes_gets_them_as_separate_dishes(self):
        self.shop.refuse = ("LIST Item Variant", 403)
        t = made(self.shop, self.svc)
        code, out = guest(self.svc, "/gor/menu", t)
        dishes = gor.dishes_of(out["menu"])
        self.assertEqual(code, 200)
        self.assertEqual((dishes["COLD-R"]["name"], "family" in dishes["COLD-R"]), ("Cold brew / Regular", False))

    def test_s3_a_busy_shop_leaves_the_prices_to_the_next_read(self):
        t = made(self.shop, self.svc)
        self.shop.refuse = ("CALL item_prices", 429)
        first = gor.dishes_of(guest(self.svc, "/gor/menu", t)[1]["menu"])
        self.assertIsNone(first["LATTE"]["price"])
        self.shop.refuse = None
        self.clock.t += app.MENU_SHORT_S
        self.assertEqual(gor.dishes_of(guest(self.svc, "/gor/menu", t)[1]["menu"])["LATTE"]["price"], 3.2)

    def test_s3b_a_lost_answer_is_asked_again_like_a_busy_store(self):
        t = made(self.shop, self.svc)
        self.shop.lose_price = True
        first = gor.dishes_of(guest(self.svc, "/gor/menu", t)[1]["menu"])
        self.assertIsNone(first["LATTE"]["price"])
        self.shop.lose_price = False
        self.clock.t += app.MENU_SHORT_S
        self.assertEqual(gor.dishes_of(guest(self.svc, "/gor/menu", t)[1]["menu"])["LATTE"]["price"], 3.2)
        self.assertLess(app.MENU_SHORT_S, 3)                          # the page asks again after 3 (page.js): the late menu is gone by then

    def test_s4_a_till_that_refuses_the_read_shows_no_prices_and_the_menu_still_loads(self):
        t = made(self.shop, self.svc)
        self.shop.refuse = ("CALL item_prices", 417)                  # a till before POS 2.1.0.697 does not know the verb
        code, out = guest(self.svc, "/gor/menu", t)
        self.assertEqual(code, 200)
        self.assertIsNone(gor.dishes_of(out["menu"])["LATTE"]["price"])
        asked = len([c for c in self.shop.calls if c == "CALL item_prices"])
        self.shop.refuse = None
        self.clock.t += app.MENU_SHORT_S
        self.assertIsNone(gor.dishes_of(guest(self.svc, "/gor/menu", t)[1]["menu"])["LATTE"]["price"])
        self.assertEqual(len([c for c in self.shop.calls if c == "CALL item_prices"]), asked)   # kept the full window, not asked again

    def test_n1_a_guest_in_spanish_reads_the_stores_translations_and_the_rest_as_written(self):
        t = made(self.shop, self.svc)
        menu = guest(self.svc, "/gor/menu", t, lang="es-AR")[1]["menu"]
        dishes = gor.dishes_of(menu)
        self.assertEqual(len(self.shop.named), 1)                                     # every name on the menu in one read
        self.assertEqual((dishes["LATTE"]["name"], dishes["BURGER"]["name"]), ("Café con leche", "Hamburguesa"))
        self.assertEqual(dishes["SALAD"]["name"], "Green salad")                       # no translation: as written
        self.assertEqual(dishes["COLD-L"]["base"], "Café frío")                        # a size shows its dish's name
        self.assertEqual(dishes["COLD-L"]["size"], "Large")
        self.assertEqual([c["name"] for g in dishes["LATTE"]["groups"] if g["group"] == "Milk" for c in g["choices"]],
                         ["Oat milk", "Leche entera"])                                 # a choice the store translated
        self.assertEqual((dishes["LATTE"]["code"], dishes["LATTE"]["price"]), ("LATTE", 3.2))   # codes and prices stay

    def test_n2_no_language_or_one_the_till_does_not_take_asks_nothing(self):
        t = made(self.shop, self.svc)
        for extra in ({}, {"lang": "x"}, {"lang": "es; DROP"}, {"lang": ["es"]}, {"lang": "zh-Hant-TW"}):
            self.assertEqual(gor.dishes_of(guest(self.svc, "/gor/menu", t, **extra)[1]["menu"])["LATTE"]["name"], "Latte")
        self.assertEqual(self.shop.named, [])

    def test_n3_the_names_are_kept_per_language_and_asked_again_after_two_minutes(self):
        t = made(self.shop, self.svc)
        guest(self.svc, "/gor/menu", t, lang="es")
        guest(self.svc, "/gor/menu", t, lang="es")
        self.assertEqual(len(self.shop.named), 1)
        guest(self.svc, "/gor/menu", t, lang="fr")                                    # another language: its own read
        self.assertEqual(len(self.shop.named), 2)
        self.clock.t += app.MENU_KEEP_S
        guest(self.svc, "/gor/menu", t, lang="es")
        self.assertEqual(len(self.shop.named), 3)

    def test_n4_a_till_that_refuses_or_is_busy_leaves_the_names_as_written_and_the_menu_loads(self):
        t = made(self.shop, self.svc)
        for why in (417, 429):                                                        # an older till, then a busy one
            self.shop.refuse = ("CALL item_names", why)
            code, out = guest(self.svc, "/gor/menu", t, lang="es")
            self.assertEqual((code, out["state"], gor.dishes_of(out["menu"])["LATTE"]["name"]), (200, "open", "Latte"))
            seen = len(self.shop.named)
            guest(self.svc, "/gor/menu", t, lang="es")                                # inside the short window: not asked again
            self.assertEqual(len(self.shop.named), seen)
            self.shop.refuse = None
            self.clock.t += app.MENU_SHORT_S                                          # asked again soon, not hammered
        self.assertEqual(gor.dishes_of(guest(self.svc, "/gor/menu", t, lang="es")[1]["menu"])["LATTE"]["name"], "Café con leche")

    def test_n4b_a_menu_that_has_spent_the_time_budget_is_not_named_and_not_late(self):
        t = made(self.shop, self.svc)
        self.shop.slow, self.shop.tick = {"BURGER"}, self.clock                    # the price read takes the budget
        code, out = guest(self.svc, "/gor/menu", t, lang="es")
        self.assertEqual((code, out["state"], gor.dishes_of(out["menu"])["LATTE"]["name"]), (200, "open", "Latte"))
        self.assertEqual(self.shop.named, [])

    def test_n5_a_menu_of_70_dishes_is_named_in_one_call_and_one_of_600_in_two(self):
        def menu_of(n):
            return [{"group": "G", "dishes": [{"code": f"D{i}", "name": f"Dish {i}", "price": 1.0, "groups": []} for i in range(n)]}]
        self.svc.names(self.shop, F.SITE, F.STORE, "es", menu_of(70))
        self.assertEqual([len(r["items"]) for r in self.shop.named], [70])
        self.shop.named.clear()
        self.svc.names(self.shop, F.SITE, F.STORE, "fr", menu_of(600))
        self.assertEqual([len(r["items"]) for r in self.shop.named], [500, 100])

    def test_n6_every_file_the_service_serves_is_in_the_apps_package(self):
        with open(os.path.join(os.path.dirname(HERE), "app.json"), encoding="utf-8") as f:
            pkg = json.load(f)["package"]
        for path, (fname, _) in app.STATIC.items():
            self.assertEqual(self.svc.handle("GET", path, {}, b"")[0], 200, path)
            self.assertIn("samples/s56_guest_ordering/service/" + fname, pkg, fname)   # else the hosted page loses its look
        with open(os.path.join(HERE, "..", "service", "page.html"), encoding="utf-8") as f:
            linked = re.findall(r'(?:href|src)="([^"]+)"', f.read())
        self.assertIn("guest.css", linked)
        for ref in linked:
            self.assertIn("/" + ref, app.STATIC, ref)                                   # a file the page asks for, the service serves

    def test_m7_a_flood_on_a_replaced_card_reads_the_retailer_once_a_copy(self):
        old = made(self.shop, self.svc)
        made(self.shop, self.svc)
        self.clock.t += app.CODE_KEEP_S
        self.assertEqual(guest(self.svc, "/gor/menu", old), (404, {"state": "unknown"}))
        before = list(self.shop.calls)
        for _ in range(50):
            self.assertEqual(guest(self.svc, "/gor/menu", old)[0], 404)
        self.assertEqual(self.shop.calls, before)

    def test_m6_a_flood_of_calls_on_one_code_reads_the_retailer_once_a_copy(self):
        t = made(self.shop, self.svc)
        guest(self.svc, "/gor/menu", t)
        before = list(self.shop.calls)
        for _ in range(50):
            guest(self.svc, "/gor/menu", t)
        self.assertEqual(self.shop.calls, before)

    def test_c7_a_link_too_long_for_a_qr_code_is_said_and_nothing_written(self):
        svc = app.Service({"IVN_SHOP_URL": f"https://{F.SITE}", "IVN_SHOP_KEY": "k:s", "IVN_CODE_SECRET": F.SECRET,
                           "GOR_PAGE_URL": "https://" + "p" * 150 + ".example.app"}, tenant=self.shop)
        out = answer(press(svc, ["GOR-CODE-00001"]))[1]
        self.assertIn("too long for a QR code", out["message"]["body"])
        self.assertEqual(self.shop.codes["GOR-CODE-00001"]["number"], 0)

    # ── the kiosk ──
    def test_k1_a_kiosk_order_opens_a_tab_named_by_its_code_and_a_retry_opens_none(self):
        t = made(self.shop, self.svc, "GOR-CODE-00002")
        out = guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])[1]
        self.assertEqual((out["state"], out["say"], out["code"]), ("sent", "sent_kiosk", gor.kiosk_code(ORDER, F.SECRET.encode())))
        (chk,) = self.shop.checks.values()
        self.assertEqual((chk["place"], chk["label"], chk["covers"]), (None, f"Kiosk {out['code']}", 1))
        self.assertEqual(guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])[1]["code"], out["code"])
        self.assertEqual(len(self.shop.checks), 1)
        self.assertEqual(len(chk["lines"]), 1)

    def test_k2_the_stores_kiosk_switch_off_answers_order_at_the_counter(self):
        self.shop.settings[F.CO]["stores"][0]["kiosk_on"] = 0
        t = made(self.shop, self.svc, "GOR-CODE-00002")
        self.assertEqual(guest(self.svc, "/gor/menu", t)[1]["say"], "ask_staff_kiosk")

    # ── every call ──
    def test_e1_the_page_is_served_with_its_own_rules(self):
        code, body, hdrs = self.svc.handle("GET", "/", {}, b"")
        self.assertEqual(code, 200)
        csp = hdrs["Content-Security-Policy"]
        self.assertIn("script-src 'self'", csp)
        self.assertIn("connect-src 'self'", csp)
        self.assertNotIn("unsafe-inline", csp)
        self.assertEqual(hdrs["Referrer-Policy"], "no-referrer")
        html = body.decode()
        self.assertNotIn("<script>", html)
        self.assertNotRegex(html, r"\son[a-z]+=")
        self.assertEqual(self.svc.handle("GET", "/../app.py", {}, b"")[0], 404)

    def test_e5_the_kiosks_guards_are_in_the_pages_text(self):
        """A text pin, not a run (the page's run is in test_page.py): the kiosk keeps no key in the browser,
        its idle clock restarts on every touch, it waits one idle period after a lost answer and no longer."""
        js = open(os.path.join(os.path.dirname(HERE), "service", "page.js")).read()
        self.assertIn("function keptKey(sig) {\n    if (kiosk()) { return null; }", js)
        self.assertIn("function keepKey(sig, k) {\n    if (kiosk()) { return; }", js)
        self.assertIn('["pointerdown", "keydown", "input"]', js)            # the idle clock restarts on every touch
        self.assertIn("if (lost && Date.now() - lostAt < KIOSK_IDLE_MS) { return resetLater(KIOSK_IDLE_MS - (Date.now() - lostAt)); }", js)
        self.assertEqual(js.count("lostAt = Date.now()"), 2)                 # set at both ways an answer is lost
        self.assertIn('note(""); drawMenu();', js)                            # the clear removes open choices
        self.assertIn("basket = []; key = null; lost = false;", js)         # the hold ends with the clear
        self.assertIn("var KIOSK_IDLE_MS = 2 * 60 * 1000;", js)

    def test_e4_the_page_sets_every_word_as_text_never_as_markup(self):
        js = open(os.path.join(os.path.dirname(HERE), "service", "page.js")).read()
        for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "setAttribute(\"on"):
            self.assertNotIn(sink, js, sink)
        self.assertIn("textContent", js)

    def test_c8_the_apps_user_refused_by_the_retailer_is_said_in_words(self):
        self.shop.refuse = ("GET PP GOR Code", 403)
        out = answer(press(self.svc, ["GOR-CODE-00001"]))[1]
        self.assertEqual((out["message"]["level"], out["message"]["body"]), ("warning", app.REFUSED))

    def test_o14_a_dish_the_door_refuses_is_said_to_ask_staff(self):
        t = made(self.shop, self.svc)
        self.shop.door_refuse = ("check_add_lines", "ItemRefusedError", 417)
        out = guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte()])[1]
        self.assertEqual((out["state"], out["say"]), ("refused", "item_refused"))

    def test_e3_no_line_the_service_sends_carries_a_price(self):
        t = made(self.shop, self.svc)
        guest(self.svc, "/gor/order", t, key=ORDER, lines=[latte(), {"item_code": "BURGER", "options": ["BACON"]}])
        for s in self.shop.sent:
            for ln in (s or {}).get("lines") or []:
                self.assertFalse(set(ln) - {"item_code", "qty", "options", "note", "course"}, ln)


class TestCall(ReadingPoint, unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py), with the tests every point that reads the site shares."""
    ROUTES = {"/gor/code": (app.SUB, F.SECRET)}
    READS = {"/gor/code": {"PP GOR Code", "PP GOR Settings", "POS Profile", "Retail Option Group", "Item"}}

    def make(self, url):
        return app.Service({"IVN_SHOP_URL": url, "IVN_SHOP_KEY": "k:s", "IVN_CODE_SECRET": F.SECRET, "GOR_PAGE_URL": F.PAGE})

    def call(self, *a, **k):
        code, body, _ = super().call(*a, **k)
        return code, json.loads(body)

    def forget_key(self):
        real = self.svc.retailer
        self.svc.retailer = lambda *a: self.no_key(real(*a))

    def test_an_item_that_comes_by_name_alone_is_a_right_lost(self):
        self.site.data = {"Item": [{"name": "LATTE"}]}
        self.not_connected("/gor/code", F.SECRET)


if __name__ == "__main__":
    unittest.main()
