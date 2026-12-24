"""S89's laptop tests: the real service on a stand-in for the retailer's site (``fakeshop.py``), with contexts and presses signed as
the site signs them. Every figure was worked out by hand.

    python3 -m unittest discover -s samples/s89_trade_in/tests -p 'test_*.py'
"""

import base64
import concurrent.futures
import copy
import hmac
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fakeshop import CO, LIABILITY, PLACE, STORE, STORE2, TILL, TILL2, Shop  # noqa: E402
import app  # noqa: E402
import trd  # noqa: E402

PAGE_SECRET, SETUP_SECRET = "s89-page-secret", "s89-setup-secret"
CONF = {"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s", "IVN_PAGE_SECRET": PAGE_SECRET, "IVN_SETUP_SECRET": SETUP_SECRET}
AREA = "Area manager checked"


def context(now, secret=PAGE_SECRET, **more):
    n = context.n = getattr(context, "n", 0) + 1
    sale = {"sale_ref": "sale-1", "store": STORE, "pos_profile": TILL, "company": CO, "currency": "USD", "operator": "tess@acme.example", "customer": "CUST-1", "lines": [{"item_code": "NEW", "qty": 1, "uom": "Nos", "delivery_date": "2027-02-14"}]}
    p = {"v": 1, "nonce": f"nonce-{n}", "iat": int(now), "exp": int(now) + 900, "store": STORE, "sale": {**sale, **more}}
    raw = json.dumps(p).encode()
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()                        # noqa: E731
    return f"{b64(raw)}.{b64(hmac.new(secret.encode(), raw, 'sha256').digest())}", p["nonce"]


class Till:
    """One opening of the page."""

    def __init__(self, case, **sale):
        self.case, (self.ctx, self.nonce) = case, context(case.now, **sale)

    def call(self, verb, **body):
        code, raw, _ = self.case.svc.handle("POST", f"/trd/api/{verb}", {}, json.dumps({"ctx": self.ctx, "at": "shop.example", **body}).encode())
        self.case.assertEqual(code, 200)
        return json.loads(raw)

    def scan(self, serial="IMEI0001"):
        return self.call("scan", serial=serial)

    def take(self, serial="IMEI0001", grade="Good", value="180", row="P13"):
        return self.call("take", serial=serial, row=row, grade=grade, value=value)

    def look(self, trade):
        return self.call("look", trade=trade)

    def on_sale(self):
        return self.case.shop.answers.get(self.nonce, ({},))[0]


class Case(unittest.TestCase):
    def setUp(self):
        trd.use_prefix("PP TRD")
        self.shop, self.now = Shop(), 1_800_000_000.0
        self.svc = app.Service(CONF, tenant=self.shop, now=lambda: self.now)

    def trade(self, name=None):
        return self.shop.t[trd.TRADE][name] if name else self.shop.trades()[-1]

    def state(self, name=None):
        t = self.trade(name)
        return trd.words_of(t["workflow_state"]), t.get("finished_as") or ""

    def run_pass(self, later=0):
        self.now += later
        out = self.svc.pass_all()["shop.example"]
        self.assertFalse(out.get("error"), out)
        return out

    def whole(self, name, value):
        """One receipt, one card and one balance record, each at ``value``: the one agreed figure."""
        self.assertEqual(self.shop.made(name), ([1], [[value, value]], [value]))
        t = self.trade(name)
        r = self.shop.t["Stock Entry"][t["stock_receipt"]]
        self.assertEqual((r["items"][0]["basic_rate"], r["items"][0]["expense_account"], r["items"][0]["t_warehouse"], r["items"][0]["serial_no"]), (value, LIABILITY, PLACE, t["serial"]))
        self.assertEqual((self.state(name), t["open_serial"], t["agreed_value"]), (("Taken in", "Taken in"), None, value))

    def nothing(self, name):
        self.assertEqual(self.shop.made(name), ([], [], []))

    def waiting(self, serial="IMEI0001", **kw):
        a = Till(self, **kw).take(serial, "Like new", "250")
        self.assertEqual(a["state"], "waiting", a)
        return a["trade"]

    def approved(self, serial="IMEI0001"):
        n = self.waiting(serial)
        self.shop.person(n, "PP TRD Approve")
        return n


class TakeIn(Case):
    def test_an_unknown_device_within_the_limit(self):
        g = Till(self)
        a = g.scan()
        self.assertEqual((a["state"], a["known"], a["currency"], a["decimals"]), ("value", False, "USD", 2))
        self.assertEqual([(m["model"], [(x["grade"], x["value"]) for x in m["grades"]]) for m in a["models"]], [("Phone 12", [("Like new", "150"), ("Worn", "40")]), ("Phone 13", [("Like new", "250"), ("Good", "180"), ("Worn", "90")])])
        b = g.take()
        n = b["trade"]
        self.assertEqual((b["state"], float(b["value"]), b["currency"], b["decimals"], b["on_sale"], len(b["card"])), ("ready", 180, "USD", 2, True, 16))
        self.whole(n, 180)
        t = self.trade(n)
        self.assertEqual((t["item"], t["stock_item"], t["own_item"], t["taken_by"], t["customer"], t["needs_manager"], t.get("approved_by")), ("P13", "U13", 0, "tess@acme.example", "CUST-1", 0, None))
        self.assertEqual(g.on_sale(), {"PP TRD Trade-in": n, "PP TRD Trade-in credit": b["card"]})

    def test_a_device_the_chain_sold_comes_back_under_its_own_item(self):
        self.shop.t["Serial No"]["IMEI0001"] = {"name": "IMEI0001", "item_code": "P13", "warehouse": None}
        a = Till(self).scan()
        self.assertEqual((a["known"], [m["model"] for m in a["models"]]), (True, ["Phone 13"]))
        n = Till(self).take()["trade"]
        self.assertEqual((self.trade(n)["stock_item"], self.trade(n)["own_item"]), ("P13", 1))
        self.assertEqual(self.shop.t["Stock Entry"][self.trade(n)["stock_receipt"]]["items"][0]["item_code"], "P13")
        self.whole(n, 180)

    def test_a_used_phone_the_chain_sold_before_finds_the_models_that_lead_to_its_item(self):
        self.shop.t["Serial No"]["IMEI0001"] = {"name": "IMEI0001", "item_code": "U13", "warehouse": None}
        self.assertEqual([m["model"] for m in Till(self).scan()["models"]], ["Phone 12", "Phone 13"])
        n = Till(self).take()["trade"]
        self.assertEqual((self.trade(n)["stock_item"], self.trade(n)["own_item"]), ("U13", 1))

    def test_a_lower_value_typed_is_the_one_figure(self):
        n = Till(self).take(value="99.95")["trade"]
        self.whole(n, 99.95)
        self.assertEqual(self.trade(n)["list_value"], 180)

    def test_a_value_that_is_no_amount_is_refused(self):
        for v in ("0", "-5", "10.123", "abc", "", "1e99", "NaN"):
            a = Till(self).take(value=v)
            self.assertEqual((a["state"], a["why"]), ("no", "Type a value above 0, with at most 2 decimals."), v)
        self.assertEqual(self.shop.trades(), [])

    def test_a_currency_with_no_decimals(self):
        self.shop.t["Company"][CO]["default_currency"] = "JPY"
        self.assertEqual(Till(self).take(value="99.5")["why"], "Type a value above 0, with no decimals.")

    def test_two_devices_on_one_sale_both_numbers_on_it(self):
        a = Till(self).take("IMEI0001")
        g = Till(self)
        b = g.take("IMEI0002", "Worn", "90")
        self.assertEqual(g.on_sale(), {"PP TRD Trade-in": f"{a['trade']}, {b['trade']}", "PP TRD Trade-in credit": f"{a['card']}, {b['card']}"})
        h = Till(self, sale_ref="sale-2")
        c = h.take("IMEI0003", "Worn", "90")
        self.assertEqual(h.on_sale()["PP TRD Trade-in"], c["trade"])           # another sale's stay on theirs

    def test_no_card_before_the_receipt_is_read_as_booked(self):
        Till(self).take()
        made = [x[1] for x in self.shop.log if x[0] == "insert"]
        self.assertEqual(made, [trd.TRADE, "Stock Entry", "Gift Card", "Gift Card Balance"])

    def test_a_receipt_the_site_refuses_ends_it_in_the_sites_words(self):
        self.shop.fail("insert", "Stock Entry", error=app.TenantError("no", 417, "ValidationError", "Stock transactions before today are frozen"))
        a = Till(self).take()
        self.assertEqual((a["state"], a["why"]), ("ended", "Not taken in: Stock transactions before today are frozen. Scan the device again, or hand it back."))
        n = self.trade()["name"]
        self.assertEqual((self.state(n), self.trade(n)["open_serial"]), (("Not taken in", "Not taken in"), None))
        self.nothing(n)
        b = Till(self).take()                             # and the cashier may start again
        self.assertNotEqual(b["trade"], n)
        self.whole(b["trade"], 180)

    def test_the_number_that_could_not_be_put_on_the_sale_is_said(self):
        self.shop.fail("answer", "page")
        a = Till(self).take()
        self.assertEqual((a["state"], a["on_sale"]), ("ready", False))


class Refusals(Case):
    def no(self, why, serial="IMEI0001", **sale):
        a = Till(self, **sale).scan(serial)
        self.assertEqual((a["state"], a["why"]), ("no", why))
        self.assertEqual(Till(self, **sale).take(serial)["why"], why)
        self.assertEqual([t for t in self.shop.trades() if t["serial"] == serial and not t.get("finished_as")], [])

    def test_what_is_not_set_up_is_one_line_at_the_till_and_named_by_the_button(self):
        for (dt, name, field, value), words in (
                ((trd.SETTINGS, trd.THE_ONE, "enabled", 0), "Trade-in is switched off"), ((trd.SETTINGS, trd.THE_ONE, "card_item", None), "Choose the gift card item"),
                (("Item", "CREDIT", "custom_allow_multiple_redemptions", 0), "tick Allow Multiple Redemptions"), (("Item", "CREDIT", "custom_expiry_days", 30), "set Expiry Days to 0"),
                (("Item", "CREDIT", "custom_cashback", 1), "untick Cashback"), (("Item", "CREDIT", "custom_recharge", 1), "untick Recharge"), (("Item", "CREDIT", "custom_use_as_store_credit", 1), "untick Use as Store Credit"),
                (("Item", "CREDIT", "disabled", 1), "switch it on"), (("Stock Settings", "Stock Settings", "allow_existing_serial_no", 0), "Allow existing Serial No"),
                (("Warehouse", STORE, "pp_trd_location", STORE), "where a till sells from"), (("Warehouse", PLACE, "disabled", 1), "is switched off"), (("Warehouse", PLACE, "is_group", 1), "is a group"),
                (("Warehouse", PLACE, "company", "Other"), "another company"), (("Company", CO, "enable_perpetual_inventory", 0), "perpetual inventory"),
                (("Account", LIABILITY, "account_type", "Stock"), "need a liability account"), (("Mode of Payment", "Gift card", "accounts", [{"company": CO, "default_account": None}]), "an account for Acme"),
                (("POS Profile", TILL, "payments", [{"mode_of_payment": "Cash"}]), "offers no gift card payment")):
            with self.subTest(words):
                self.setUp()
                self.shop.t[dt][name][field] = value
                self.no(app.NOT_SET_UP)
                said, missing = self.press()
                self.assertIn(words, missing)
                self.assertIn("to put right", said)

    def press(self):
        raw = json.dumps({"point": "desk_action/1", "context": {"v": 1, "user": "m", "records": [{"doctype": trd.SETTINGS, "name": trd.THE_ONE}]}}).encode()
        ts = str(int(self.now))
        code, body, _ = self.svc.handle("POST", "/trd/setup", {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": trd.sign(SETUP_SECRET, ts, raw)}, raw)
        self.assertEqual(code, 200, body)
        return json.loads(body)["message"]["body"], self.shop.t[trd.SETTINGS][trd.THE_ONE]["missing"]

    def test_a_store_with_no_location_takes_none(self):
        self.shop.t["Warehouse"][STORE]["pp_trd_location"] = None
        self.no(app.NOT_SET_UP)
        self.assertIn("1 more store sells at a till and names no Trade-in location", self.press()[1])

    def test_every_gift_card_method_shares_one_account(self):
        self.shop.put("Account", "Other - A", account_type="", is_group=0, disabled=0)
        self.shop.put("Mode of Payment", "Mall card", type="Gift Certificate", enabled=1, accounts=[{"company": CO, "default_account": "Other - A"}])
        self.no(app.NOT_SET_UP)
        self.assertIn("more than one account", self.press()[1])
        self.shop.t["Mode of Payment"]["Mall card"]["enabled"] = 0
        self.assertEqual(Till(self).scan()["state"], "value")

    def test_a_payment_template_is_read_in_place_of_the_tills_own_rows(self):
        self.shop.t["POS Profile"][TILL]["custom_payment_template"] = "All tills"
        self.shop.put("Payment Template", "All tills", payment_details=[{"mode_of_payment": "Cash"}])
        self.no(app.NOT_SET_UP)
        self.shop.t["Payment Template"]["All tills"]["payment_details"].append({"mode_of_payment": "Gift card"})
        self.shop.t["POS Profile"][TILL]["payments"] = []
        self.whole(Till(self).take()["trade"], 180)

    def test_two_companies(self):
        self.shop.put("Company", "Acme Canada", default_currency="CAD", enable_perpetual_inventory=1)
        self.shop.put("Account", "Gift cards - C", account_type="", is_group=0, disabled=0)
        self.shop.t["Mode of Payment"]["Gift card"]["accounts"].append({"company": "Acme Canada", "default_account": "Gift cards - C"})
        for w in (STORE2, "Trade-ins Mall - A"):
            self.shop.t["Warehouse"][w]["company"] = "Acme Canada"
        said, missing = self.press()
        self.assertIn("Stores of Acme and Acme Canada name a Trade-in location", missing)
        self.assertIn("1 thing to put right", said)

    def test_everything_right(self):
        said, missing = self.press()
        self.assertEqual((said, missing), ("Trade-in is ready.", app.MISSING_NOTHING))

    def test_a_till_in_another_currency_and_an_average_cost_are_said_not_refused(self):
        self.shop.t["POS Profile"][TILL]["currency"] = "EUR"
        self.shop.t["Item"]["U13"]["use_serial_no_wise_valuation"] = 0
        said, missing = self.press()
        self.assertTrue(said.startswith("Trade-in is ready."), said)
        self.assertIn("sells in EUR", missing)
        self.assertIn("average cost", missing)
        self.assertEqual(Till(self).take()["state"], "ready")

    def test_a_device_in_stock(self):
        self.shop.t["Serial No"]["IMEI0001"] = {"name": "IMEI0001", "item_code": "P13", "warehouse": STORE2}
        self.no(f"Your stock shows this device in {STORE2}. Check the number, or ask a manager.")

    def test_a_known_model_that_cannot_be_received(self):
        self.shop.t["Serial No"]["IMEI0001"] = {"name": "IMEI0001", "item_code": "P13", "warehouse": None}
        for field, value, why in (("disabled", 1, "is switched off. Ask the back office to switch the item on again"), ("valuation_method", "Standard Cost", "is valued at standard cost and cannot be traded in"),
                                  ("end_of_life", "2020-01-01", "is past its end of life. Ask the back office to change the item's date")):
            was = self.shop.t["Item"]["P13"][field]
            self.shop.t["Item"]["P13"][field] = value
            self.no(f"Phone 13 {why}.")
            self.shop.t["Item"]["P13"][field] = was
        self.shop.t[trd.PRICE]["P13"]["enabled"] = 0
        self.no(app.NOT_LISTED)

    def test_an_unknown_device_is_offered_no_model_that_cannot_be_received(self):
        self.shop.put("Item", "U12", item_name="Used Phone 12", disabled=0, is_stock_item=1, has_serial_no=1, valuation_method="Standard Cost")
        self.shop.t[trd.PRICE]["P12"]["stock_item"] = "U12"
        self.assertEqual([m["model"] for m in Till(self).scan()["models"]], ["Phone 13"])
        self.assertEqual(Till(self).take(row="P12", grade="Worn", value="40")["why"], app.NO_GRADE)
        self.shop.t["Item"]["U13"]["has_serial_no"] = 0
        self.no(app.NO_MODELS)

    def test_a_condition_with_no_value_any_more(self):
        self.shop.t[trd.PRICE]["P13"]["good"] = 0
        self.assertEqual(Till(self).take()["why"], app.NO_GRADE)

    def test_two_numbers_in_one_box(self):
        for s in ("IMEI1,IMEI2", "IMEI1\nIMEI2", "", "A1", "<b>X</b>", None, ["x"]):
            a = Till(self).scan(s)
            if s == "IMEI1\nIMEI2":                       # a pasted line end is a space: one text, no device's number on two lines reaches the site
                self.assertNotIn("\n", json.dumps(self.shop.trades()))
            else:
                self.assertEqual(a["why"], app.BAD_SERIAL, s)


class Manager(Case):
    def test_above_the_limit_waits_and_books_nothing(self):
        n = self.waiting()
        self.nothing(n)
        self.assertEqual((self.state(n), self.trade(n)["needs_manager"]), (("Waiting for a manager", ""), 1))
        self.assertEqual(Till(self).look(n)["state"], "waiting")
        self.nothing(n)

    def test_above_the_price_list_within_the_limit_needs_one_too(self):
        self.assertEqual(Till(self).take(value="180.01")["state"], "waiting")
        self.assertEqual(Till(self).take("IMEI0002", value="180")["state"], "ready")

    def test_no_limit_means_every_one(self):
        for limit in (0, None):
            self.setUp()
            self.shop.t["Warehouse"][STORE]["pp_trd_limit"] = limit
            self.assertEqual(Till(self).take(grade="Worn", value="1")["state"], "waiting")

    def test_the_open_page_takes_an_approved_one_in(self):
        g = Till(self)
        n = g.take(grade="Like new", value="250")["trade"]
        self.shop.person(n, "PP TRD Approve")
        a = g.look(n)
        self.assertEqual(a["state"], "ready")
        self.whole(n, 250)
        self.assertEqual((self.trade(n)["approved_by"], g.on_sale()["PP TRD Trade-in"]), ("maya@acme.example", n))

    def test_closed_meanwhile_the_next_scan_finishes_it(self):
        n = self.approved()
        self.now += 1200                                  # the first page's fifteen minutes are over
        g = Till(self, sale_ref="sale-9")
        a = g.scan()
        self.assertEqual((a["state"], a["trade"]), ("ready", n))
        self.whole(n, 250)
        self.assertEqual(g.on_sale()["PP TRD Trade-in"], n)
        b = Till(self).scan()                             # and once more today: its own credit, never "in stock"
        self.assertEqual((b["state"], b["card"]), ("ready", a["card"]))
        self.whole(n, 250)

    def test_the_pass_never_starts_a_take_in(self):
        n = self.approved()
        for later in (0, 400, 4000):
            self.run_pass(later)
        was = self.trade(n)["modified"]
        self.assertEqual((self.state(n)[0], was), ("Approved", self.trade(n)["modified"]))
        self.nothing(n)
        self.shop.day = "2027-02-11"
        self.assertEqual(self.run_pass()["dropped"], 1)
        self.assertEqual(self.state(n), ("Dropped", "Dropped"))
        self.nothing(n)

    def test_only_approved_is_past_a_manager_whatever_the_tick_says(self):
        n = self.waiting()
        self.trade(n)["needs_manager"] = 0
        self.assertEqual(Till(self).scan()["state"], "waiting")
        self.nothing(n)
        # left at Valued by a press that broke off, the tick gone and the limit lowered meanwhile
        self.trade(n).update(workflow_state="PP TRD Valued")
        self.assertEqual(Till(self).scan()["state"], "waiting")
        self.nothing(n)

    def test_who_approved_is_the_manager_after_a_try_that_failed(self):
        n = self.approved()
        self.shop.fail("method", "apply_workflow")
        self.assertEqual(Till(self).look(n)["why"], app.UNREACHABLE)
        self.assertEqual(Till(self).look(n)["state"], "ready")
        self.assertEqual(self.trade(n)["approved_by"], "maya@acme.example")
        self.whole(n, 250)

    def test_dropped_then_started_again_at_once(self):
        n = self.waiting()
        self.shop.person(n, "PP TRD Drop")
        self.assertEqual(Till(self).look(n), {"state": "ended", "why": app.HAND_BACK})
        a = Till(self).take()
        self.assertNotEqual(a["trade"], n)
        self.whole(a["trade"], 180)

    def test_cancelled_at_the_counter(self):
        g = Till(self)
        n = g.take(grade="Like new", value="250")["trade"]
        self.assertEqual(g.call("cancel", trade=n), {"state": "ended", "why": app.CANCELLED})
        self.assertEqual((self.state(n), self.trade(n)["cancelled"]), (("Dropped", "Dropped"), 1))
        with self.assertRaises(app.TenantError):
            self.shop.person(n, "PP TRD Approve")
        self.nothing(n)

    def test_cancel_wins_over_an_approval_that_lands_in_between(self):
        n, real = self.waiting(), self.shop.update

        def approve_first(dt, name, body):
            self.shop.update = real
            self.shop.person(n, "PP TRD Approve")
            return real(dt, name, body)
        self.shop.update = approve_first
        self.assertEqual(Till(self).call("cancel", trade=n)["why"], app.CANCELLED)
        self.assertEqual(self.state(n), ("Dropped", "Dropped"))
        self.nothing(n)

    def test_cancel_after_it_was_taken_in_changes_nothing(self):
        a = Till(self).take()
        self.assertEqual(Till(self).call("cancel", trade=a["trade"])["state"], "ready")
        self.whole(a["trade"], 180)

    def test_another_store(self):
        n = self.waiting()
        other = dict(store=STORE2, pos_profile=TILL2)
        self.assertEqual(Till(self, **other).scan()["why"], app.OTHER_STORE)
        for verb in ("look", "cancel"):
            self.assertEqual(Till(self, **other).call(verb, trade=n)["state"], "unknown")
        self.assertEqual(self.state(n)[0], "Waiting for a manager")


class OneWinner(Case):
    def at_once(self, f, k=4):
        with concurrent.futures.ThreadPoolExecutor(k) as pool:
            return list(pool.map(lambda _: f(), range(k)))

    def test_pages_at_the_same_moment_on_an_approved_one(self):
        for i in range(12):
            n = self.approved(f"IMEI1{i:03d}")
            self.at_once(lambda i=i: Till(self).scan(f"IMEI1{i:03d}"))
            self.whole(n, 250)

    def test_presses_at_the_same_moment_on_a_new_device(self):
        for i in range(12):
            self.at_once(lambda i=i: Till(self).take(f"IMEI2{i:03d}"))
            mine = [t for t in self.shop.trades() if t["serial"] == f"IMEI2{i:03d}"]
            (n,) = [t["name"] for t in mine if t["finished_as"] == "Taken in"]      # a press that lost by a hair may leave a record that ended with nothing: the site receives a serial once
            self.whole(n, 180)
            for t in mine:
                if t["name"] != n:
                    self.assertEqual(self.state(t["name"])[1], "Not taken in")
                    self.nothing(t["name"])

    def test_a_second_writer_of_the_claim_is_refused(self):
        n = self.approved()
        old = copy.deepcopy(self.trade(n))
        self.svc.move(self.shop, old, "Take in")
        won = copy.deepcopy(self.trade(n))
        with self.assertRaises(app.Lost):
            self.svc.move(self.shop, old, "Take in", problem="mine")
        self.assertEqual(self.trade(n), won)              # the one that lost wrote nothing

    def test_the_pass_leaves_a_claim_alone_for_five_minutes(self):
        self.shop.fail("insert", "Gift Card")
        a = Till(self).take()
        self.assertEqual(a["state"], "working")
        n = a["trade"]
        self.run_pass(299)
        self.assertEqual(self.state(n)[0], "Taking in")
        self.shop.fail("insert", "Gift Card Balance")     # the card is there with nothing on it until its balance record books
        self.run_pass(5)
        self.assertEqual(self.shop.made(n), ([1], [[0, 180]], []))
        self.assertEqual(self.run_pass()["finished"], 1)
        self.whole(n, 180)


class Stopped(Case):
    def test_an_answer_lost_or_a_call_that_failed_at_each_point(self):
        for verb, what, after, booked in (("insert", "Stock Entry", True, True), ("update", trd.TRADE, True, None), ("insert", "Gift Card", False, True), ("insert", "Gift Card", True, True),
                                          ("insert", "Gift Card Balance", False, True), ("insert", "Gift Card Balance", True, True), ("insert", "Stock Entry", False, False)):
            with self.subTest(f"{verb} {what} {'done, its answer lost' if after else 'not done'}"):
                self.setUp()
                self.shop.fail(verb, what, after=after)
                Till(self).take()
                n = self.trade()["name"]
                self.shop.t[trd.PRICE]["P13"]["good"] = 5              # the price list changes meanwhile: nothing is read from it again
                self.run_pass(400)
                self.run_pass(400)
                if booked is False:
                    self.assertEqual(self.state(n), ("Not taken in", "Not taken in"))
                    self.nothing(n)
                else:
                    self.whole(n, 180)

    def test_a_press_that_stopped_before_its_claim_ends_with_nothing(self):
        self.shop.fail("method", "apply_workflow")
        self.assertEqual(Till(self).take()["why"], app.UNREACHABLE)
        n = self.trade()["name"]
        self.assertEqual(self.run_pass(400)["refused"], 1)
        self.assertEqual((self.state(n), self.trade(n)["problem"]), (("Not taken in", "Not taken in"), app.NOT_FINISHED))
        self.nothing(n)

    def test_a_step_that_fails_after_its_mark_is_taken_up_again(self):
        """The service writes the step's name, then takes the step. Between the two: the site does not answer, or it answered and the answer was lost."""
        for after in (False, True):
            for step, begin, end in (("Finish", lambda: Till(self).take(), "Taken in"), ("Refuse", lambda: (self.shop.fail("insert", "Stock Entry", error=app.TenantError("no", 417, "ValidationError", "Frozen")), Till(self).take()), "Not taken in"),
                                     ("Cancel", lambda: Till(self).call("cancel", trade=self.approved()), "Dropped")):
                with self.subTest(f"{step} {'done, its answer lost' if after else 'not done'}"):
                    self.setUp()
                    real = self.shop.method

                    def method(name, body, real=real, step=step):
                        if body.get("action") == f"PP TRD {step}":
                            self.shop.method = real
                            if after:
                                real(name, body)
                            raise app.TenantError("no answer")
                        return real(name, body)
                    self.shop.method = method
                    begin()
                    n = self.trade()["name"]
                    self.run_pass(400)
                    self.assertEqual(self.state(n), (end, end))
                    self.whole(n, 180) if step == "Finish" else self.nothing(n)
                    self.assertNotEqual(Till(self).scan()["state"], "working")

    def test_a_claim_with_no_receipt_ends_and_the_device_may_be_scanned_again(self):
        self.shop.fail("method", "apply_workflow", after=True)
        Till(self).take()
        n = self.trade()["name"]
        self.assertEqual(Till(self).scan()["state"], "working")
        self.run_pass(400)                                # claimed, no receipt: not taken in
        self.assertEqual(self.state(n), ("Not taken in", "Not taken in"))
        self.assertEqual(Till(self).scan()["state"], "value")

    def test_one_that_fails_never_stops_the_next(self):
        a, b = self.approved("IMEI0001"), self.approved("IMEI0002")
        self.shop.day = "2027-02-11"
        self.shop.fail("update", trd.TRADE, error=app.TenantError("no", 500))
        out = self.run_pass()
        self.assertEqual((out["failed"], out["dropped"]), (1, 1))
        self.run_pass()
        self.assertEqual([self.state(n)[1] for n in (a, b)], ["Dropped", "Dropped"])


class Undo(Case):
    def asked(self):
        a = Till(self).take()
        self.shop.person(a["trade"], "PP TRD Undo")
        return a["trade"], a["card"]

    def test_unspent(self):
        n, card = self.asked()
        self.assertEqual(Till(self).scan()["why"], app.BEING_UNDONE)
        self.assertEqual(self.run_pass()["undone"], 1)
        self.assertEqual((self.state(n), self.shop.made(n)), (("Undone", "Undone"), ([2], [[0, 180]], [180, 0])))
        self.assertEqual(self.shop.log[-3:], [("insert", "Gift Card Balance", "BAL-2"), ("update", "Stock Entry", "STE-1"), ("update", trd.TRADE, n)])       # the receipt last
        self.assertEqual(Till(self).scan()["state"], "value")

    def test_the_only_entry_it_cancels_is_its_own(self):
        """Two trade-ins and a receipt of the store's own are booked: Undo of the second cancels its receipt and no other, by the link the service wrote."""
        self.shop.put("Stock Entry", "MINE", company="Co", items=[{"serial_no": "X9", "t_warehouse": STORE}]).update(docstatus=1)
        Till(self).take("IMEI0002")
        n, _ = self.asked()
        self.assertEqual(self.run_pass()["undone"], 1)
        self.assertEqual({k: r["docstatus"] for k, r in self.shop.t["Stock Entry"].items() if r["docstatus"] == 2}, {self.shop.t[trd.TRADE][n]["stock_receipt"]: 2})
        self.assertFalse([x for x in self.shop.log if x[1] == "Serial and Batch Bundle"])

    def test_spent_or_on_a_parked_sale_is_kept(self):
        for spent, balance in ((True, 180), (False, 100)):
            self.setUp()
            n, card = self.asked()
            self.shop.used[card] = spent
            self.shop.t["Gift Card"][card]["balance"] = balance
            self.assertEqual(self.run_pass()["kept"], 1)
            self.assertEqual((self.state(n), self.trade(n)["undo_problem"], self.shop.made(n)[0], self.shop.t["Gift Card"][card]["balance"]), (("Taken in", "Taken in"), app.USED, [1], balance))

    def test_the_device_has_left_the_location(self):
        n, card = self.asked()
        self.shop.t["Serial No"]["IMEI0001"]["warehouse"] = STORE
        self.run_pass()
        self.assertEqual((self.trade(n)["undo_problem"], self.shop.t["Gift Card"][card]["balance"]), (app.MOVED, 180))

    def test_a_cancel_the_site_refuses_gives_the_credit_back(self):
        n, card = self.asked()
        self.shop.fail("update", "Stock Entry", error=app.TenantError("no", 417, "ValidationError", "Stock is frozen"))
        self.assertEqual(self.run_pass()["kept"], 1)
        self.assertEqual((self.state(n), self.trade(n)["undo_problem"], self.shop.made(n)), (("Taken in", "Taken in"), "Stock is frozen", ([1], [[180, 180]], [180, 0, 180])))

    def test_an_answer_lost_never_leaves_value_without_a_receipt(self):
        for verb, what, after in (("update", "Stock Entry", True), ("update", "Stock Entry", False), ("insert", "Gift Card Balance", True), ("insert", "Gift Card Balance", False)):
            with self.subTest(f"{verb} {what} {after}"):
                self.setUp()
                n, card = self.asked()
                self.shop.fail(verb, what, after=after)
                self.run_pass()
                rec, cards, _ = self.shop.made(n)
                self.assertFalse(rec == [2] and cards[0][0] > 0)
                self.run_pass(400)
                self.assertEqual((self.state(n)[1], self.shop.made(n)[0], self.shop.made(n)[1]), ("Undone", [2], [[0, 180]]))

    def test_a_sale_that_uses_the_credit_while_it_is_undone(self):
        n, card = self.asked()
        real = self.shop.insert

        def sale_first(dt, body):
            if dt == "Gift Card Balance":
                self.shop.used[card] = True
            return real(dt, body)
        self.shop.insert = sale_first
        self.assertEqual(self.run_pass()["kept"], 1)
        self.assertEqual((self.state(n), self.trade(n)["undo_problem"], self.shop.made(n)[0]), (("Taken in", "Taken in"), app.RACED, [1]))

    def test_nobody_but_a_manager_asks(self):
        n = Till(self).take()["trade"]
        with self.assertRaises(app.TenantError):
            self.shop.person(n, "PP TRD Undo", role="Retail Cashier")

    def test_no_person_is_given_the_services_steps_whatever_roles_they_hold(self):
        """The Administrator holds every role: at each state that has a step of the service's, it is refused."""
        for action, reach in (("Take in", self.approved), ("Cancel", self.waiting), ("Cancel", self.approved), ("Start undo", lambda: self.asked()[0]), ("Keep", lambda: self.asked()[0])):
            with self.subTest(action):
                self.setUp()
                n = reach()
                at, _ = self.state(n)
                self.trade(n)["checked_move"] = action     # even with the mark there: a person was the last to save it
                self.trade(n)["modified_by"] = "Administrator"
                with self.assertRaises(app.TenantError):
                    self.shop.person(n, f"PP TRD {action}", role="PP TRD Integration", user="Administrator")
                self.assertEqual(self.state(n)[0], at)


class Flag(Case):
    def test_a_first_sale_returned_after_the_trade_in(self):
        self.shop.t["Serial No"]["IMEI0001"] = {"name": "IMEI0001", "item_code": "P13", "warehouse": None}
        n = Till(self).take()["trade"]
        self.shop.put("POS Invoice", "S-1")["creation"] = "2026-05-01 10:00:00"
        self.shop.put("POS Invoice", "S-2")["creation"] = f"{self.shop.day} 12:00:00"
        row = lambda name, against, at: self.shop.put("POS Invoice", name, return_against=against, is_return=1, posting_date=self.shop.day, items=[{"serial_no": "X9\nimei0001"}]).update(docstatus=1, creation=at)      # noqa: E731
        row("R-0", "S-1", f"{self.shop.day} 08:00:00")     # before the trade-in: how the device was freed, no flag
        row("R-2", "S-2", f"{self.shop.day} 13:00:00")     # a sale made after it
        self.assertEqual(self.run_pass()["flagged"], 0)
        row("R-1", "S-1", f"{self.shop.day} 14:00:00")
        self.assertEqual(self.run_pass()["flagged"], 0)    # once a day
        self.assertEqual(self.run_pass(86400)["flagged"], 1)
        self.assertEqual((self.trade(n)["sold_return"], self.trade(n)["sold_return_no"]), (1, "R-1"))
        self.assertEqual(self.run_pass(86400)["flagged"], 0)

    def test_returns_are_not_read_when_no_device_came_back_under_its_own_item(self):
        Till(self).take()
        self.run_pass()
        self.assertFalse([s for s in self.shop.seen if s[1] == "POS Invoice"])


class RetailersSteps(Case):
    """The change test: another role on a person's step; a state of theirs before the app's; one after it."""

    def before(self, theirs=AREA):
        for t in self.shop.steps:
            if t["action"] == "PP TRD Approve":
                t["state"] = theirs
        self.shop.states.append({"state": theirs, "allow_edit": "Retail Manager"})
        self.shop.steps += [{"state": "PP TRD Waiting for a manager", "action": "Check", "next_state": theirs, "allowed": "Area Manager"}, {"state": theirs, "action": "PP TRD Drop", "next_state": "PP TRD Dropped", "allowed": "Retail Manager"}]

    def test_a_state_of_theirs_with_one_of_our_words(self):
        """Every site ships a workflow state *Approved*; the app's own is *PP TRD Approved*."""
        self.before("Approved")
        n = self.waiting()
        self.shop.person(n, "Check", "Area Manager", "ada@acme.example")
        was = copy.deepcopy(self.trade(n))
        a = Till(self).scan()
        self.assertEqual((a["state"], a["at_step"], a["own_step"]), ("waiting", "Approved", 1))
        self.shop.day = "2027-02-11"
        self.run_pass(4000)
        self.assertEqual(self.trade(n), was)               # nothing written, nothing dropped: it is where they put it
        self.shop.person(n, "PP TRD Approve")
        Till(self).scan()
        self.whole(n, 250)
        self.assertEqual(self.trade(n)["approved_by"], "maya@acme.example")

    def test_a_step_of_theirs_before_approve(self):
        self.before()
        g = Till(self)
        n = g.take(grade="Like new", value="250")["trade"]
        with self.assertRaises(app.TenantError):
            self.shop.person(n, "PP TRD Approve")
        self.shop.person(n, "Check", "Area Manager")
        self.assertEqual((g.look(n)["at_step"], Till(self).scan()["trade"], len(self.shop.trades())), (AREA, n, 1))
        self.shop.day = "2027-02-11"
        self.run_pass(4000)
        self.assertEqual(self.state(n)[0], AREA)           # theirs: the pass leaves it where it is
        self.nothing(n)
        self.shop.person(n, "PP TRD Approve")
        self.assertEqual(Till(self).scan()["state"], "ready")
        self.whole(n, 250)

    def test_cancelled_while_it_waits_at_their_step(self):
        self.before()
        g = Till(self)
        n = g.take(grade="Like new", value="250")["trade"]
        self.shop.person(n, "Check", "Area Manager")
        self.assertEqual(g.call("cancel", trade=n)["why"], app.CANCELLED)
        self.assertEqual(Till(self).scan()["why"], app.STUCK_CANCELLED.format(AREA))
        self.shop.person(n, "PP TRD Approve")
        self.assertEqual(Till(self).scan()["why"], app.BEING_CANCELLED)
        self.assertEqual(Till(self).look(n)["state"], "ended")
        self.nothing(n)
        self.assertEqual(self.run_pass()["dropped"], 1)
        self.assertEqual(self.state(n), ("Dropped", "Dropped"))

    def test_a_step_of_theirs_after_taken_in(self):
        self.shop.states.append({"state": "Counted", "allow_edit": "Retail Manager"})
        self.shop.steps.append({"state": "PP TRD Taken in", "action": "Count", "next_state": "Counted", "allowed": "Retail Manager"})
        a = Till(self).take()
        self.shop.person(a["trade"], "Count")
        self.assertEqual((self.state(), Till(self).scan()["card"]), (("Counted", "Taken in"), a["card"]))
        self.run_pass(4000)
        self.assertEqual(self.shop.made(a["trade"]), ([1], [[180, 180]], [180]))

    def test_another_role_on_approve(self):
        for t in self.shop.steps:
            if t["action"] == "PP TRD Approve":
                t["allowed"] = "Area Manager"
        n = self.waiting()
        with self.assertRaises(app.TenantError):
            self.shop.person(n, "PP TRD Approve")
        self.shop.person(n, "PP TRD Approve", "Area Manager", "ada@acme.example")
        Till(self).look(n)
        self.whole(n, 250)
        self.assertEqual(self.trade(n)["approved_by"], "ada@acme.example")


class Door(Case):
    def test_an_altered_an_old_and_a_foreign_context(self):
        ctx, _ = context(self.now)
        body, sig = ctx.split(".")
        for bad, state in ((f"{body}x.{sig}", "unknown"), (context(self.now, "another")[0], "unknown"), (context(self.now - 901)[0], "late"), ("", "unknown"), (None, "unknown")):
            g = Till(self)
            g.ctx = bad
            self.assertEqual(g.scan()["state"], state)
        g = Till(self, store="")
        self.assertEqual(g.scan()["state"], "unknown")
        self.assertEqual(self.shop.seen, [])

    def test_the_answer_is_signed_with_the_pages_secret(self):
        g = Till(self)
        g.take()
        _, raw, ts, sig = self.shop.answers[g.nonce]
        self.assertEqual(sig, trd.sign(PAGE_SECRET, ts, raw))

    def test_an_unset_secret_signs_nothing(self):
        self.svc.secrets["page"] = ""
        g = Till(self)
        g.ctx = context(self.now, "")[0]
        self.assertEqual(g.scan()["state"], "unknown")

    def test_the_button_needs_its_own_secret_and_its_own_record(self):
        ts = str(int(self.now))

        def press(raw, secret, **h):
            return self.svc.handle("POST", "/trd/setup", {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": trd.sign(secret, ts, raw), **h}, raw)[0]
        good = json.dumps({"context": {"records": [{"doctype": trd.SETTINGS, "name": trd.THE_ONE}]}}).encode()
        self.assertEqual([press(good, PAGE_SECRET), press(b"{}", SETUP_SECRET), press(good, SETUP_SECRET)], [401, 400, 200])
        self.shop.t[trd.SETTINGS][trd.THE_ONE]["missing"] = "as it was"
        self.assertEqual(press(good, SETUP_SECRET, **{"X-iVendNext-Test": "1"}), 200)
        self.assertEqual(self.shop.t[trd.SETTINGS][trd.THE_ONE]["missing"], "as it was")

    def test_the_sites_test_call_to_the_page(self):
        ts = str(int(self.now))
        for secret, code in ((PAGE_SECRET, 200), (SETUP_SECRET, 401)):
            self.assertEqual(self.svc.handle("POST", "/trd/", {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": trd.sign(secret, ts, b"{}"), "X-iVendNext-Test": "1"}, b"{}")[0], code)

    def test_the_pages_files_and_nothing_else(self):
        for path, code in (("/trd/", 200), ("/trd/page.js", 200), ("/trd/app.py", 404), ("/trd/../app.py", 404), ("/health", 200), ("/", 404)):
            got = self.svc.handle("GET", path, {}, b"")
            self.assertEqual(got[0], code, path)
        self.assertIn("default-src 'none'", self.svc.handle("GET", "/trd/", {}, b"")[2]["Content-Security-Policy"])

    def test_no_customer_is_read_and_every_list_names_its_fields(self):
        self.approved()
        Till(self).scan()
        self.run_pass()
        whole = {dt for kind, dt, _ in self.shop.seen if kind == "doc"}
        self.assertEqual(whole, {trd.SETTINGS, "Stock Settings"})
        self.assertNotIn("Customer", {dt for _, dt, _ in self.shop.seen})

    def test_a_refused_key_and_a_silent_site_are_said(self):
        for code, why in ((403, app.REFUSED), (None, app.UNREACHABLE), (500, app.UNREACHABLE)):
            self.shop.fail("doc", trd.SETTINGS, error=app.TenantError("x", code))
            self.assertEqual(Till(self).scan()["why"], why)

    def test_many_retailers_each_with_its_own_secrets_and_a_pass_for_each(self):
        class Store:
            def __init__(self):
                self.claims = {}
                self.r = {s: {"url": f"https://{s}", "secrets": {"user:u": f"k{i}:s", "ivendnext_trd:sub:page": f"page-{i}", "ivendnext_trd:sub:setup": f"setup-{i}"}} for i, s in enumerate(("one.example.com", "two.example.com"))}

            def sites(self):
                return list(self.r)

            def get(self, site):
                return self.r.get(site)

            def claim(self, key, at, stale):
                return key not in self.claims and not self.claims.update({key: at})

            def delete(self, key):
                self.claims.pop(key, None)
        trd.use_prefix("PP TRD")
        two = {"https://one.example.com": Shop(), "https://two.example.com": Shop()}
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_trd", "TRD_PREFIX": "PP TRD"}, store=Store(), tenants=lambda url, key: two[url], now=lambda: self.now)
        ctx, _ = context(self.now, "page-1")
        got = json.loads(svc.handle("POST", "/trd/api/scan", {}, json.dumps({"ctx": ctx, "serial": "IMEI0001"}).encode())[1])
        self.assertEqual((got["state"], bool(two["https://one.example.com"].seen), bool(two["https://two.example.com"].seen)), ("value", False, True))
        self.assertEqual(set(svc.pass_all()), {"one.example.com", "two.example.com"})
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_trd"}, store=Store())


if __name__ == "__main__":
    unittest.main()
