"""S39's service against a stand-in shop: signed calls on each route, the reads it makes, the dispensing it reserves (and
the one it keeps when Pay is pressed again), the statuses the shop gives back, two tills on one fill, the Desk chain, a
shop that cannot be read, and the real web server."""
import base64
import hashlib
import hmac
import json
import re
import os
import socket
import sys
import threading
import time
import unittest
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "service"), str(HERE.parent), str(HERE)]
sys.path.append(str(HERE.parents[2] / "tools" / "contracts"))
import app  # noqa: E402
import rxrules as RX  # noqa: E402
import rxrules  # noqa: E402
from fake_shop import FakeShop  # noqa: E402
from reading_point import ReadingPoint  # noqa: E402

P = "PP RXC"
KEYS = ("dispensary", "front", "desk_order", "desk_delivery", "desk_invoice")
CONF = dict({f"IVN_SECRET_{k.upper()}": f"secret-{k}" for k in KEYS}, IVN_SHOP_URL="https://shop.example", IVN_SHOP_KEY="k:s")
FILLED = {"verdict": "fill", "fields": {"pp_rxc_rx_date": "2026-10-20"}}     # the Desk's answer: the prescription's date
NOW = time.mktime((2026, 10, 22, 12, 0, 0, 0, 0, 0)) - time.timezone      # noon UTC, 22 Oct 2026


def sign(raw: bytes, secret: str, ts=None):
    ts = str(int(ts or time.time()))
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
    return {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}


def till_body(lines, customer="Ann", rx=None, sale_ref="sale-1", operator="ph@shop", stage="sale", return_of=None,
              opening="DAY-1", details=None):
    attrs = [{"name": f"{P} Rx Number", "value": rx}] if rx else []
    attrs += [{"name": f"{P} {k}", "value": v} for k, v in (details or {}).items()]
    ctx = {"v": 1, "point": "check", "stage": stage, "currency_exponent": 2, "sale_ref": sale_ref, "store": "Dispensary - S",
           "pos_profile": "Dispensary", "company": "Shop", "currency": "KES", "lang": "en", "operator": operator,
           "customer": customer, "customer_group": "Individual", "price_list": "Standard Selling", "coupon_codes": [],
           "pos_opening": opening, "pos_terminal": "T1", "sale_attributes": attrs,
           "lines": [{"line_no": i + 1, "item_code": c, "item_name": c, "item_group": g, "qty_milli": int(q * 1000), "uom": "Nos",
                      "rate_minor": 100, "amount_minor": int(q * 100), "discount_minor": 0, "line_attributes": []}
                     for i, (c, g, q) in enumerate(lines)],
           "totals": {"net_minor": 0, "tax_minor": 0, "discount_minor": 0, "grand_minor": 0}, "offered_tenders": ["Cash"]}
    if return_of:
        ctx["return_of"] = {"invoice": return_of, "channel": "pos", "paid_by": ["Cash"]}
    return {"point": "check/1", "context": ctx}


def desk_body(doctype, name, items, customer="Ann", rx="", user="ph@shop", is_return=0, against="", rx_date=""):
    return {"point": "doccheck/1", "context": {"v": 1, "event": "submit", "doctype": doctype, "name": name, "user": user,
            "company": "Shop", "lang": "en",
            "fields": {"name": name, "customer": customer, "pp_rxc_rx_number": rx, "pp_rxc_rx_date": rx_date,
                       "is_return": is_return,
                       "return_against": against, "items": items}}}


class Base(unittest.TestCase):
    def setUp(self):
        self.shop = FakeShop().pharmacy()
        self.svc = app.Service(CONF, api=self.shop, now=lambda: NOW)

    def call(self, route, body, secret=None):
        raw = json.dumps(body).encode()
        key = app.ROUTES[route][0]
        return self.svc.handle("POST", route, sign(raw, secret or f"secret-{key}"), raw)

    def sell(self, *lines, route="/rxc/dispensary", **k):
        return self.call(route, till_body(list(lines), **k))


class Calls(Base):
    def test_each_route_takes_only_its_own_secret(self):
        body = till_body([("BREAD", "Food", 1)])
        self.assertEqual(self.call("/rxc/dispensary", body)[0], 200)
        self.assertEqual(self.call("/rxc/dispensary", body, secret="secret-front")[0], 401)
        self.assertEqual(self.svc.handle("POST", "/rxc/nowhere", {}, b"{}")[0], 404)

    def test_a_stale_timestamp_is_refused(self):
        raw = json.dumps(till_body([("BREAD", "Food", 1)])).encode()
        self.assertEqual(self.svc.handle("POST", "/rxc/front", sign(raw, "secret-front", time.time() - 3600), raw)[0], 401)

    def test_a_desk_route_takes_only_its_record_type(self):
        body = desk_body("Sales Invoice", "SI-1", [{"item_code": "BREAD", "item_group": "Food", "stock_qty": 1000}])
        self.assertEqual(self.call("/rxc/desk/order", body)[0], 400)
        self.assertEqual(self.call("/rxc/desk/invoice", body), (200, {"verdict": "allow"}))

    def test_a_shop_that_cannot_be_read_is_503_so_the_down_answer_applies(self):
        self.shop.fail = True
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX1")[0], 503)

    def test_a_sale_with_no_medicine_reads_no_patient_and_writes_nothing(self):
        self.assertEqual(self.sell(("BREAD", "Food", 2)), (200, {"verdict": "allow"}))
        kinds = {c[1] for c in self.shop.calls if c[0] == "list"}
        self.assertFalse(kinds & {f"{P} Prescription", "Customer", f"{P} Pharmacist"})
        self.assertFalse([c for c in self.shop.calls if c[0] == "insert"])


class Dispensing(Base):
    def test_an_allowed_prescription_reserves_the_patients_next_number(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, fills=2)
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX1"), (200, {"verdict": "allow"}))
        (d,) = self.shop.dispensings()
        self.assertEqual((d["name"], d["status"], d["sale_ref"], d["prescription"], d["pos_opening"], d["day"]),
                         (f"{RX.patient_key('Ann')}~0001", "Reserved", "sale-1", "RX1", "DAY-1", "2026-10-22"))
        self.assertEqual(json.loads(d["lines_json"])["lines"][0]["qty"], 21)

    def test_pay_pressed_again_keeps_the_same_reservation(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        self.sell(("AMOX", "Rx", 21), rx="RX1")
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX1"), (200, {"verdict": "allow"}))
        self.assertEqual([(d["name"], d["status"]) for d in self.shop.dispensings()], [(f"{RX.patient_key('Ann')}~0001", "Reserved")])

    def test_a_changed_basket_replaces_and_releases_its_earlier_reservation(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        self.sell(("AMOX", "Rx", 21), rx="RX1")
        self.sell(("AMOX", "Rx", 14), rx="RX1")
        k = RX.patient_key("Ann")
        self.assertEqual([(d["name"], d["status"]) for d in self.shop.dispensings()],
                         [(f"{k}~0001", "Released"), (f"{k}~0002", "Reserved")])

    def test_the_medicine_taken_off_releases_the_reservation(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        self.sell(("AMOX", "Rx", 21), rx="RX1")
        self.assertEqual(self.sell(("BREAD", "Food", 1)), (200, {"verdict": "allow"}))
        self.assertEqual(self.shop.dispensings()[0]["status"], "Released")

    def test_another_sale_cannot_take_a_reserved_fill(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-x")
        code, out = self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-y")
        self.assertIn("is held by an unpaid sale", out["reason"])

    def test_a_booked_sale_reads_dispensed_and_its_status_is_written_back(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, fills=2)
        self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="Sale-X")
        self.shop.booked("Sale-X")
        self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-y")
        self.assertEqual([d["status"] for d in self.shop.dispensings()], ["Dispensed", "Reserved"])

    def test_the_sweep_reads_a_booked_sale_dispensed_whoever_its_patient(self):
        # 0.1.6: the day's prescriptions register reads the medicine sold to Ann as dispensed at the next sweep
        # (each minute, on its own schedule), not only at Ann's next visit; a reservation older than the sweep's days waits
        # for its patient; an abandoned sale's fill, its day closed, is released
        k = RX.patient_key("Ann")
        self.shop.prescription("RX1", "Ann", "AMOX", 21, fills=2)
        self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="Sale-X")
        self.shop.add(f"{P} Dispensing", name="Old~0001", key="Old~0001", seq=1, customer="Old", status="Reserved",
                      source="till", sale_ref="sale-old", pos_opening="DAY-0", day="2026-10-01", lines_json="{}")
        self.shop.add(f"{P} Dispensing", name="Gone~0001", key="Gone~0001", seq=1, customer="Gone", status="Reserved",
                      source="till", sale_ref="sale-gone", pos_opening="DAY-9", day="2026-10-22", lines_json="{}")
        self.shop.add("POS Opening Entry", name="DAY-9", status="Closed")
        self.shop.booked("Sale-X")
        self.shop.booked("sale-old")
        self.assertEqual(self.svc.sweep_all(), {"-": 2})
        status = {d["name"]: d["status"] for d in self.shop.dispensings()}
        self.assertEqual((status[f"{k}~0001"], status["Old~0001"], status["Gone~0001"]),
                         ("Dispensed", "Reserved", "Released"))

    def test_a_check_never_sweeps_and_a_sweep_writes_at_most_its_cap(self):
        # the till's 5 s are the decision's alone; a sweep that finds more than its cap writes the cap, the next the rest
        for n in range(app.SWEEP_WRITES + 3):
            self.shop.add(f"{P} Dispensing", name=f"P{n}~0001", key=f"P{n}~0001", seq=1, customer=f"P{n}", status="Reserved",
                          source="till", sale_ref=f"sold-{n}", pos_opening="DAY-1", day="2026-10-22", lines_json="{}")
            self.shop.booked(f"sold-{n}")
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-a")
        self.assertFalse([c for c in self.shop.calls if c[0] == "list" and any(f[0] == "day" for f in c[2] or [])])
        self.assertEqual(self.svc.sweep_all(), {"-": app.SWEEP_WRITES})
        self.assertEqual(self.svc.sweep_all(), {"-": 3})

    def test_a_sweep_that_cannot_read_the_shop_writes_nothing_and_says_so(self):
        self.shop.fail = True
        self.assertEqual(self.svc.sweep_all(), {"-": 0})

    def test_an_unbooked_sale_releases_its_fill_only_when_its_day_closes(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-x", opening="DAY-1")
        self.shop.add("POS Opening Entry", name="DAY-1", status="Open")
        self.assertIn("held by an unpaid sale", self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-y", opening="DAY-2")[1]["reason"])
        self.shop.rows("POS Opening Entry")[0]["status"] = "Closed"
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-z", opening="DAY-2")[1], {"verdict": "allow"})
        self.assertEqual(self.shop.dispensings()[0]["status"], "Released")

    def test_two_tills_one_fill_one_insert_wins_and_the_other_decides_again(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21)

        def other_till(doc):          # the other till takes Ann's next number between our read and our insert
            self.shop.rows(f"{P} Dispensing").append(dict(doc, name=doc["key"], sale_ref="sale-other",
                                                           lines_json=doc["lines_json"]))
        self.shop.before_insert = other_till
        code, out = self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-mine")
        self.assertIn("is held by an unpaid sale", out["reason"])
        self.assertEqual(len(self.shop.dispensings()), 1)

    def test_two_tills_at_once_on_real_threads(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        outs = []
        barrier = threading.Barrier(2)

        def till(ref):
            barrier.wait()
            outs.append(self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref=ref)[1]["verdict"])
        ts = [threading.Thread(target=till, args=(f"sale-{i}",)) for i in range(2)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(sorted(outs), ["allow", "refuse"])
        self.assertEqual([d["status"] for d in self.shop.dispensings()], ["Reserved"])

    def test_a_return_of_returnable_medicine_records_a_give_back_that_counts_once_booked(self):
        self.shop.add(f"{P} Dispensing", name="Ann~0001", key="Ann~0001", seq=1, customer="Ann", status="Dispensed",
                      source="till", sale_ref="sale-0", day="2026-10-21",
                      lines_json=json.dumps({"lines": [{"item": "PARA", "qty": 2, "rx": "", "schedules": ["PMED"]}]}))
        self.shop.booked("sale-0", name="INV-0")
        code, out = self.sell(("PARA", "OTC", -2), stage="return", sale_ref="ret-key-1", return_of="INV-0")
        self.assertEqual(out, {"verdict": "allow"})
        give = self.shop.dispensings()[1]
        self.assertEqual((give["status"], give["give_back"], json.loads(give["lines_json"])["lines"][0]["qty"]),
                         ("Reserved", 1, -2))

    def test_a_dispensed_return_is_refused_at_the_till(self):
        code, out = self.sell(("AMOX", "Rx", -21), stage="return", sale_ref="ret-key", return_of="INV-0")
        self.assertEqual(out["reason"], "Line 1: AMOX: Dispensed medicine cannot be taken back.")


class SentSale(Base):
    """0.1.5: the pharmacist rings a prescription, presses Pay (the check reserves the fill) and sends the sale
    to the dispensary's cash till; a counter assistant who is not a pharmacist rings it up there and takes the money."""

    def setUp(self):
        super().setUp()
        self.shop.prescription("RX1", "Ann", "AMOX", 21)            # one fill
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="Sale-PH")[1], {"verdict": "allow"})

    def pay(self, qty=21, operator="cash@shop", sale_ref="sale-cash"):
        return self.sell(("AMOX", "Rx", qty), rx="RX1", sale_ref=sale_ref, operator=operator, opening="DAY-CASH")[1]

    def test_the_cashier_pays_it_in_one_press_and_the_dispensing_names_both(self):
        self.shop.sent()
        self.assertEqual(self.pay(), {"verdict": "allow"})
        old, new = self.shop.dispensings()
        self.assertEqual(old["status"], "Released")                 # the pharmacist's reservation, taken over
        self.assertEqual((new["status"], new["sale_ref"], new["operator"], new["pharmacist_name"], new["park"],
                          new["pos_opening"]),
                         ("Reserved", "sale-cash", "cash@shop", "P. Pharmacist", "PARK-1", "DAY-CASH"))
        self.shop.booked("sale-cash")                               # paid: the till deletes the park as it books
        self.shop.gone("PARK-1", "PARK-1-DRAFT")
        self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-next")
        self.assertEqual([d["status"] for d in self.shop.dispensings()], ["Released", "Dispensed"])

    def test_pay_pressed_again_keeps_the_taken_over_reservation(self):
        self.shop.sent()
        self.pay()
        self.assertEqual(self.pay(), {"verdict": "allow"})
        self.assertEqual([d["status"] for d in self.shop.dispensings()], ["Released", "Reserved"])

    def test_more_than_the_pharmacist_sent_is_refused_with_the_way_back(self):
        self.shop.prescription("RX2", "Ann", "AMOX", 42)
        self.shop.sent()
        out = self.sell(("AMOX", "Rx", 42), rx="RX2", sale_ref="sale-cash", operator="cash@shop")[1]
        self.assertEqual(out["reason"], "Line 1: AMOX: Only a pharmacist may sell this: it is more than the pharmacist "
                                        "sent. Take the extra off, or ask a pharmacist.")
        self.assertEqual([d["status"] for d in self.shop.dispensings()], ["Reserved"])   # refused: nothing taken over

    def test_a_park_another_cashier_rang_up_is_not_this_sale(self):
        self.shop.sent(rung_by="other@shop")
        out = self.pay()
        self.assertEqual(out["reason"], "Line 1: AMOX: Only a pharmacist may sell this. Ask a pharmacist to ring it up; "
                                        "they can send it to this till.")

    def test_a_park_nobody_rang_up_yet_is_not_this_sale(self):
        self.shop.sent(rung=False)
        self.assertIn("Ask a pharmacist to ring it up", self.pay()["reason"])

    def test_a_park_sent_by_someone_who_is_not_a_pharmacist_today_is_refused(self):
        self.shop.sent(owner="old@shop")                            # their licence ran out yesterday
        self.assertIn("the one who sent it can't today. Void it; ask a pharmacist to ring it up.", self.pay()["reason"])
        self.shop.gone("PARK-1", "PARK-1-DRAFT")
        self.shop.sent(owner="nobody@shop")                         # not on the Pharmacist list at all
        self.assertIn("the one who sent it can't today", self.pay()["reason"])

    def test_a_park_that_shares_no_item_is_not_this_sale(self):
        self.shop.sent(items=(("PARA", 1),))                         # the sent sale held something else
        self.assertIn("Ask a pharmacist to ring it up", self.pay()["reason"])
        self.assertEqual([d["status"] for d in self.shop.dispensings()], ["Reserved"])   # its reservation untouched

    def test_a_park_for_another_customer_is_not_this_sale(self):
        self.shop.sent(customer="Bob")
        self.assertIn("Ask a pharmacist to ring it up", self.pay()["reason"])

    def test_voided_at_the_cash_till_its_fill_comes_back(self):
        self.shop.sent()
        self.pay()
        self.shop.gone("PARK-1", "PARK-1-DRAFT")                    # the cashier voids it: the park and its draft go
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-again")[1], {"verdict": "allow"})
        self.assertEqual([d["status"] for d in self.shop.dispensings()], ["Released", "Released", "Reserved"])

    def test_still_parked_its_fill_stays_held(self):
        self.shop.sent()
        self.pay()
        out = self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-again")[1]
        self.assertIn("is held by an unpaid sale", out["reason"])

    def test_a_park_the_shop_will_not_show_is_never_read_as_gone(self):
        self.shop.sent()
        self.pay()
        self.shop.gone("PARK-1", "PARK-1-DRAFT")
        real = self.shop.get_one

        def hidden(url, key, doctype, name):
            if doctype == "POS Invoice":
                raise app.ShopUnreadable("the shop answered 403")
            return real(url, key, doctype, name)
        self.shop.get_one = hidden
        self.assertIn("is held by an unpaid sale", self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-again")[1]["reason"])

    def test_the_park_is_read_before_the_sale(self):
        self.shop.sent()
        self.pay()
        self.shop.calls.clear()
        self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-again")
        reads = [c for c in self.shop.calls if c[0] == "list" and c[1] == "POS Invoice"]
        park = next(i for i, c in enumerate(reads) if c[2] == [["name", "in", ["PARK-1"]]])
        sale = next(i for i, c in enumerate(reads) if "custom_mpos_sale_ref" in c[3] and "docstatus" in c[3]
                    and any(f[0] == "custom_mpos_sale_ref" for f in c[2]))
        self.assertLess(park, sale)

    def test_a_sent_sale_is_paid_once_a_fresh_basket_is_not_the_sent_sale(self):
        self.shop.sent()
        self.assertEqual(self.pay(), {"verdict": "allow"})          # rung up from the park and paid (not booked yet)
        # the cashier clears that basket and rings the line again: the park is taken, so this is the cashier's own sale
        self.assertIn("Ask a pharmacist to ring it up", self.pay(sale_ref="sale-cash-2")["reason"])

    def test_a_shop_on_0_1_4_offers_no_sent_sale(self):
        real = self.shop.get_list

        def old_shop(url, key, doctype, fields, filters=None, *a, **k):
            if doctype == f"{P} Dispensing" and ("park" in fields or any(f[0] == "park" for f in filters or [])):
                raise app.ShopUnreadable("the shop answered 417")
            return real(url, key, doctype, fields, filters, *a, **k)
        self.shop.get_list = old_shop
        self.shop.sent()
        self.assertIn("Ask a pharmacist to ring it up", self.pay()["reason"])

    def test_a_shop_still_on_0_1_4_is_read_without_the_park(self):
        real = self.shop.get_list

        def old_shop(url, key, doctype, fields, *a, **k):
            if doctype == f"{P} Dispensing" and "park" in fields:
                raise app.ShopUnreadable("the shop answered 417")
            return real(url, key, doctype, fields, *a, **k)
        self.shop.get_list = old_shop
        self.shop.prescription("RX2", "Ann", "AMOX", 21, fills=2)
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX2", sale_ref="sale-2")[1], {"verdict": "allow"})


class SentWalkIn(Base):
    def test_a_walk_in_sale_with_a_pharmacist_only_line_sent_to_the_cash_till(self):
        self.shop.add(f"{P} Drug Schedule", name="P1", axis="Pharmacy", pharmacist_only=1, returnable=1)
        self.shop.add(f"{P} Item Schedule", parent="PARA", schedule="P1", effective_from=None)
        self.shop.sent(park="PARK-W", sale_ref="walk-ph", customer="Cash Sale", items=(("PARA", 1),))
        out = self.sell(("PARA", "OTC", 1), customer="Cash Sale", sale_ref="walk-cash", operator="cash@shop")[1]
        self.assertEqual(out, {"verdict": "allow"})
        (d,) = self.shop.dispensings()                             # recorded, so the park is paid once
        self.assertEqual((d["customer"], d["park"], d["operator"], d["pharmacist_name"]),
                         ("Cash Sale", "PARK-W", "cash@shop", "P. Pharmacist"))
        self.assertIn("Ask a pharmacist", self.sell(("PARA", "OTC", 1), customer="Cash Sale", sale_ref="w2",
                                                     operator="other@shop")[1]["reason"])
        self.assertIn("Ask a pharmacist", self.sell(("PARA", "OTC", 1), customer="Cash Sale", sale_ref="w3",
                                                     operator="cash@shop")[1]["reason"])   # a fresh basket: not sent


class People(Base):
    def test_an_operator_with_no_pharmacist_record_is_stopped(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        out = self.sell(("AMOX", "Rx", 21), rx="RX1", operator="assistant@shop")[1]
        self.assertIn("Only a pharmacist may sell this", out["reason"])
        self.assertFalse(self.shop.dispensings())

    def test_a_lapsed_licence_is_refused(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        self.assertIn("ran out on 2026-10-21", self.sell(("AMOX", "Rx", 21), rx="RX1", operator="old@shop")[1]["reason"])

    def test_the_profiles_own_default_customer_is_a_walk_in(self):
        self.shop.prescription("RX1", "Walk-in", "AMOX", 21)
        self.shop.add("Customer", name="Walk-in")
        self.assertIn("walk-in", self.sell(("AMOX", "Rx", 21), rx="RX1", customer="Walk-in")[1]["reason"])

    def test_another_profiles_default_customer_is_a_walk_in_on_the_desk_too(self):
        self.shop.add("POS Profile", name="Front", customer="Front Walk-in")
        self.shop.add("Customer", name="Front Walk-in")
        self.shop.prescription("RX1", "Front Walk-in", "AMOX", 21)
        out = self.call("/rxc/desk/invoice", desk_body("Sales Invoice", "SI-1", [{"item_code": "AMOX", "item_group": "Rx",
                                                                                  "stock_qty": 21000}], customer="Front Walk-in",
                                                       rx="RX1"))[1]
        self.assertIn("walk-in", out["reason"])

    def cold_relief(self):
        """A medicine sold by itself, two a month to one customer; store B's own walk-in customer is on no till's profile."""
        self.shop.add(f"{P} Drug Schedule", name="CODEINE", axis="Pharmacy", freq_qty=2, freq_days=30, returnable=1, return_gives_back=1)
        self.shop.add("Item", name="COLD", stock_uom="Nos", variant_of=None, pp_rxc_directions="")
        self.shop.add(f"{P} Item Schedule", parent="COLD", schedule="CODEINE", effective_from=None)
        self.shop.add("Customer", name="Store B Walk-in")
        self.shop.add("Warehouse", name="Store B", custom_cash_customer="Store B Walk-in")
        self.shop.add("Warehouse", name="Store C", custom_cash_customer="")

    def cold(self, customer, sale_ref="sale-1", n=1, route="/rxc/dispensary"):
        return self.sell(("COLD", "Food", n), customer=customer, sale_ref=sale_ref, route=route)

    def test_the_shops_own_refusal_carries_its_status(self):
        from unittest import mock
        for status, kind in ((401, app.KeyRefused), (403, app.KeyRefused), (500, app.ShopUnreadable), (302, app.ShopUnreadable)):
            with mock.patch.object(app.keepopen, "send", return_value=(status, b"{}")), self.assertRaises(app.ShopUnreadable) as e:
                app.ShopApi().get_list("https://x", "k:s", "Warehouse", ["custom_cash_customer"])
            self.assertEqual((e.exception.code, type(e.exception)), (status, kind))

    def test_a_stores_own_cash_customer_is_a_walk_in_at_the_till_and_on_the_desk(self):
        self.cold_relief()
        for route in ("/rxc/dispensary", "/rxc/front"):
            code, out = self.cold("Store B Walk-in", route=route)
            self.assertEqual((code, out["verdict"]), (200, "refuse"))
            self.assertIn("needs a named customer, not a walk-in sale.", out["reason"])
        out = self.call("/rxc/desk/invoice", desk_body("Sales Invoice", "SI-1", [{"item_code": "COLD", "item_group": "Food", "stock_qty": 1000}],
                                                       customer="Store B Walk-in"))[1]
        self.assertIn("needs a named customer", out["reason"])
        self.assertFalse(self.shop.dispensings())
        self.assertEqual(self.cold("Ann"), (200, {"verdict": "allow"}))         # a real customer beside them
        self.assertEqual(self.sell(("PARA", "OTC", 2), customer="Store B Walk-in", sale_ref="sale-2"), (200, {"verdict": "allow"}))   # needs no name

    def test_the_stores_are_asked_for_the_one_field_alone(self):
        self.cold_relief()
        self.cold("Ann")
        self.assertEqual([c[2:] for c in self.shop.calls if c[1] == "Warehouse"], [([["custom_cash_customer", "is", "set"]], ["custom_cash_customer"])])

    def test_stores_that_cannot_be_read_never_let_a_sale_through_that_may_be_to_nobody(self):
        self.cold_relief()
        for status in (500, 417, 401, 403):                                      # 403: the app's role has no right on Warehouse
            self.shop.refuses["Warehouse"] = status
            self.assertEqual(self.cold("Store B Walk-in")[0], 503)
            self.assertEqual(self.cold("Ann")[0], 503)                           # nobody knows yet whether she is a store's walk-in
        self.assertFalse(self.shop.dispensings())                                # nothing was reserved
        self.assertIn("walk-in", self.cold("Walk-in")[1]["reason"])              # what is known is said
        self.assertEqual(self.sell(("PARA", "OTC", 2)), (200, {"verdict": "allow"}))      # a sale that needs no name goes on
        self.assertIn("No more than 2", self.sell(("PARA", "OTC", 3))[1]["reason"])
        self.assertIn("at the dispensary", self.sell(("AMOX", "Rx", 21), route="/rxc/front")[1]["reason"])     # still refused, never flagged on
        linked = desk_body("Delivery Note", "DN-1", [{"item_code": "COLD", "item_group": "Food", "stock_qty": 1000, "against_sales_order": "SO-1", "so_detail": "r1"}])
        self.assertEqual(self.call("/rxc/desk/delivery", linked)[1]["verdict"], "allow")      # judged when its order was submitted
        self.shop.refuses.clear()
        self.assertEqual(self.cold("Ann"), (200, {"verdict": "allow"}))          # the failure was not kept

    def test_the_minutes_sweep_reads_the_walk_ins_ahead_of_the_sale(self):
        self.cold_relief()
        tick = [0.0]
        self.svc.clock = lambda: tick[0]
        shop = {"url": self.svc.shop["url"], "key": self.svc.shop["key"]}
        asked = lambda: [c for c in self.shop.calls if c[1] in ("Warehouse", "POS Profile")]      # noqa: E731
        self.svc.sweep("-", shop)
        self.assertEqual(len(asked()), 2)
        tick[0] = 100.0                                                          # the next sweep is late
        self.assertIn("walk-in", self.cold("Store B Walk-in")[1]["reason"])
        self.assertEqual(len(asked()), 2)                                        # the sale read neither
        self.shop.rows("Warehouse").append({"name": "Store D", "custom_cash_customer": "Bob"})
        self.svc.sweep("-", shop)
        self.assertIn("walk-in", self.cold("Bob")[1]["reason"])                  # each sweep reads them afresh
        tick[0] = 260.0                                                          # a copy the sweep no longer reaches reads them itself
        self.shop.rows("Warehouse").append({"name": "Store E", "custom_cash_customer": "Ann"})
        self.assertIn("walk-in", self.cold("Ann")[1]["reason"])
        self.shop.rows("Warehouse").pop()
        self.shop.refuses["Warehouse"] = 500                                     # a sweep that cannot read them still does its own work
        self.shop.add(f"{P} Dispensing", name="Ann~0001", key="Ann~0001", seq=1, customer="Ann", status="Reserved", source="till", sale_ref="sold",
                      pos_opening="DAY-1", day="2026-10-22", lines_json="{}")
        self.shop.booked("sold")
        self.assertEqual(self.svc.sweep("-", shop), 1)

    def test_a_medicine_sold_to_nobody_before_is_taken_back(self):
        self.cold_relief()
        store = next(r for r in self.shop.rows("Warehouse") if r["name"] == "Store B")
        store["custom_cash_customer"] = ""                                       # she stood for somebody then
        self.cold("Store B Walk-in", sale_ref="old-sale")
        self.shop.booked("old-sale", name="INV-OLD")
        store["custom_cash_customer"] = "Store B Walk-in"
        self.svc.nobody.clear()
        self.assertEqual(self.sell(("COLD", "Food", -1), customer="Store B Walk-in", sale_ref="back", stage="return", return_of="INV-OLD"), (200, {"verdict": "allow"}))

    def test_the_identity_values_never_leave_the_shop_only_whether_they_are_set(self):
        self.shop.prescription("RX1", "Ann", "TRAM", 10)
        self.assertEqual(self.sell(("TRAM", "CD", 10), rx="RX1")[1], {"verdict": "allow"})
        reads = [c for c in self.shop.calls if c[0] == "list" and c[1] == f"{P} Patient"]
        self.assertTrue(reads)
        self.assertTrue(all(fields == ["name", "customer"] for *_x, fields in reads))   # never a value, only whose record
        self.assertIn([["customer", "=", "Ann"], ["id_number", "is", "set"]], [c[2] for c in reads])
        # 0.1.2: nothing about the patient is asked of Customer but that the customer exists
        self.assertEqual([c[2] for c in self.shop.calls if c[0] == "list" and c[1] == "Customer"], [[["name", "=", "Ann"]]])

    def test_a_schedule_that_needs_consent_reads_only_whether_the_patients_consent_date_has_come(self):
        sched = next(r for r in self.shop.rows(f"{P} Drug Schedule") if r["name"] == "POM")
        sched["needs_consent"] = 1
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        self.assertIn("consent to keep their records", self.sell(("AMOX", "Rx", 21), rx="RX1")[1]["reason"])
        reads = [c for c in self.shop.calls if c[0] == "list" and c[1] == f"{P} Patient"]
        self.assertTrue(all(fields == ["name", "customer"] for *_x, fields in reads))   # the date never leaves the shop
        ann = next(r for r in self.shop.rows(f"{P} Patient") if r["customer"] == "Ann")
        ann["consent_date"] = "2026-11-01"                                       # dated ahead: a mis-keyed consent
        self.assertIn("consent to keep their records", self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-2")[1]["reason"])
        self.assertIn(["consent_date", "<=", "2026-10-22"], [c[2][1] for c in self.shop.calls
                                                             if c[0] == "list" and c[1] == f"{P} Patient" and len(c[2]) > 1])
        ann["consent_date"] = "2026-10-01"
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-3")[1], {"verdict": "allow"})

    def test_a_shop_that_drops_a_filter_on_a_patient_field_is_unreadable_never_a_field_filled_in(self):
        # a field the service's user may not read, its filter dropped by the shop: the record would answer "set" both ways
        real = self.shop._match
        self.shop._match = lambda r, filters: real(r, [x for x in filters or [] if x[0] not in ("id_number", "birth_date")])
        self.shop.add(f"{P} Patient", name="f6e5d4c3b2", customer="Bob", id_number="", birth_date="", authority="")
        self.shop.prescription("RX1", "Bob", "TRAM", 10)
        self.assertEqual(self.sell(("TRAM", "CD", 10), rx="RX1", customer="Bob")[0], 503)

    def test_a_shop_that_answers_a_field_for_a_patient_record_it_does_not_list_is_unreadable(self):
        # the shop lists no patient record for Bob, yet answers a field of one: never trusted
        self.shop.add(f"{P} Patient", name="f6e5d4c3b2", customer="Bob", id_number="", birth_date="", authority="")
        real = self.shop._match
        self.shop._match = lambda r, filters: False if filters == [["customer", "=", "Bob"]] else real(r, filters)
        self.shop.prescription("RX1", "Bob", "TRAM", 10)
        self.assertEqual(self.sell(("TRAM", "CD", 10), rx="RX1", customer="Bob")[0], 503)

    def test_an_answer_about_another_customers_patient_record_is_unreadable(self):
        # a shop that drops only the customer filter, where every patient's ID is set: never read as this patient's
        real = self.shop._match
        self.shop._match = lambda r, filters: real(r, [x for x in filters or [] if x[0] != "customer"])
        self.shop.prescription("RX1", "Bob", "TRAM", 10)
        self.assertEqual(self.sell(("TRAM", "CD", 10), rx="RX1", customer="Bob")[0], 503)

    def test_a_customer_with_no_patient_record_has_nothing_on_record(self):
        self.shop.prescription("RX1", "Bob", "TRAM", 10)
        self.assertFalse([r for r in self.shop.rows(f"{P} Patient") if r["customer"] == "Bob"])
        self.assertIn("national or residence ID", self.sell(("TRAM", "CD", 10), rx="RX1", customer="Bob")[1]["reason"])
        self.shop.add(f"{P} Patient", name="f6e5d4c3b2", customer="Bob", id_number="ID-2", birth_date="1990-02-02")
        self.assertEqual(self.sell(("TRAM", "CD", 10), rx="RX1", customer="Bob", sale_ref="sale-2")[1], {"verdict": "allow"})

    def test_the_settings_walk_in_list_counts_too(self):
        self.assertIn("walk-in", self.sell(("AMOX", "Rx", 21), rx="RX1", customer="Cash Sale")[1]["reason"])

    def test_a_controlled_sale_needs_the_customers_id(self):
        self.shop.prescription("RX1", "Bob", "TRAM", 10)
        self.assertIn("national or residence ID", self.sell(("TRAM", "CD", 10), rx="RX1", customer="Bob")[1]["reason"])

    def test_a_strip_counts_seven_against_the_prescription(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 14)
        body = till_body([("AMOX", "Rx", 3)], rx="RX1")
        body["context"]["lines"][0]["uom"] = "Strip"
        self.assertIn("has only 14", self.call("/rxc/dispensary", body)[1]["reason"])

    def test_the_front_sends_prescription_medicine_to_the_dispensary(self):
        self.assertIn("Sell this at the dispensary", self.sell(("AMOX", "Rx", 21), route="/rxc/front")[1]["reason"])
        self.assertEqual(self.sell(("PARA", "OTC", 2), route="/rxc/front")[1], {"verdict": "allow"})


class Register(Base):
    """0.1.3: what the prescriptions register reads, written on the dispensing the service reserves (K1-c)."""
    def test_the_reserved_dispensing_keeps_the_prescriber_the_dose_and_the_pharmacists_name(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions="1 capsule three times a day")
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX1")[1], {"verdict": "allow"})
        (d,) = self.shop.dispensings()
        self.assertEqual((d["prescriber"], d["directions"], d["pharmacist_name"]),
                         ("Dr Who", "AMOX: 1 capsule three times a day", "P. Pharmacist"))

    def test_only_a_licensed_pharmacist_is_named_never_a_delegate(self):
        self.shop.add(f"{P} Pharmacist", name="tech@shop", user="tech@shop", full_name="T. Technician", active=1,
                      valid_until="2027-10-22", delegate=1)
        self.shop.add(f"{P} Drug Schedule", name="RXONLY", axis="Prescription only", needs_prescription=1, returnable=0,
                      return_gives_back=1)
        self.shop.add("Item", name="CREAM", stock_uom="Nos", variant_of=None, pp_rxc_directions="apply twice a day")
        self.shop.add(f"{P} Item Schedule", parent="CREAM", schedule="RXONLY", effective_from=None)
        self.shop.prescription("RX5", "Ann", "CREAM", 1)
        self.assertEqual(self.sell(("CREAM", "Food", 1), rx="RX5", operator="tech@shop")[1], {"verdict": "allow"})
        (d,) = self.shop.dispensings()
        self.assertEqual(d["pharmacist_name"], "")

    def test_a_0_1_2_shop_is_answered_as_before(self):
        # the service may move first: a shop without the newer ticks refuses a list that names one, so none is named, and a Desk
        # subscription that does not send the date is answered allow, never fill
        self.shop.lacks = {"register_books_rx_date", "any_cashier"}
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        body = desk_body("Sales Invoice", "SI-1", [{"item_code": "AMOX", "item_group": "Rx", "stock_qty": 21000}], rx="RX1")
        del body["context"]["fields"]["pp_rxc_rx_date"]
        self.assertEqual(self.call("/rxc/desk/invoice", body), (200, {"verdict": "allow"}))
        self.assertEqual(len([c for c in self.shop.calls if c[1] == f"{P} Drug Schedule"]), 1)

    def test_schedules_that_come_back_as_names_alone_are_not_judged(self):
        self.shop.lacks = {"needs_prescription"}
        self.assertEqual(self.sell(("AMOX", "Rx", 21))[0], 503)

    def test_a_shop_that_refuses_the_key_is_asked_once(self):
        asked = []

        def refused(url, key, doctype, fields, *a, **k):
            asked.append(doctype)
            raise app.ShopUnreadable("the shop answered 401")
        self.shop.get_list = refused
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX1")[0], 503)
        self.assertLessEqual(asked.count(f"{P} Drug Schedule"), 1)

    def test_the_schedule_tick_is_read_and_the_till_asks_for_the_date(self):
        self.shop.add(f"{P} Drug Schedule", name="DATED", axis="Register", needs_prescription=1, pharmacist_only=1,
                      register_books_rx_date=1, returnable=0, return_gives_back=1)
        self.shop.add("Item", name="MORPH", stock_uom="Nos", variant_of=None, pp_rxc_directions="")
        self.shop.add(f"{P} Item Schedule", parent="MORPH", schedule="DATED", effective_from=None)
        self.shop.prescription("RX9", "Ann", "MORPH", 5, written="2026-10-21")
        out = self.sell(("MORPH", "CD", 5), rx="RX9")[1]
        self.assertIn("needs the prescription's date in Sale details: 2026-10-21.", out["reason"])
        out = self.sell(("MORPH", "CD", 5), rx="RX9", details={"Rx Date": "2026-10-21"})[1]
        self.assertEqual(out, {"verdict": "allow"})


class TillFill(Base):
    """0.1.4: the dispensary's check at its filling address answers with the prescription's date (``PB-27``)."""
    def setUp(self):
        super().setUp()
        self.shop.prescription("RX1", "Ann", "AMOX", 21, fills=2, written="2026-10-19")

    def test_the_filling_address_fills_the_date_and_the_second_call_is_answered_the_same(self):
        first = self.sell(("AMOX", "Rx", 21), rx="RX1", route="/rxc/dispensary/fill")
        self.assertEqual(first, (200, {"verdict": "allow", "fill": {f"{P} Rx Date": "2026-10-19"}}))
        # the till writes it, prices the sale again and asks once more on the filled sale: the same value, one reservation
        again = self.sell(("AMOX", "Rx", 21), rx="RX1", route="/rxc/dispensary/fill", details={"Rx Date": "2026-10-19"})
        self.assertEqual(again, first)
        (d,) = self.shop.dispensings()
        self.assertEqual(d["status"], RX.RESERVED)

    def test_the_0_1_6_address_fills_the_prescriber_and_the_licence_as_the_date(self):
        # the HMO's claims file copies them from the sale (via the payer record): filled from the prescription
        # at Pay, as the date is, never over what the pharmacist typed; 0.1.4's address, whose list names the date only,
        # is answered with the date only (a fill outside a subscription's list is refused whole)
        want = {f"{P} Rx Date": "2026-10-19", f"{P} Prescriber": "Dr Who", f"{P} Prescriber Licence": "MDCN/12345"}
        first = self.sell(("AMOX", "Rx", 21), rx="RX1", route="/rxc/dispensary/fills")
        self.assertEqual(first, (200, {"verdict": "allow", "fill": want}))
        # a prescriber typed (a locum's) stops both: a claim never pairs one doctor with another's licence
        typed = self.sell(("AMOX", "Rx", 21), rx="RX1", route="/rxc/dispensary/fills", details={"Prescriber": "Dr Ade"})
        self.assertEqual(typed[1]["fill"], {f"{P} Rx Date": "2026-10-19"})
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX1", route="/rxc/dispensary/fill")[1]["fill"],
                         {f"{P} Rx Date": "2026-10-19"})

    def test_the_0_2_4_address_fills_the_prescribers_address_too_so_kenyas_book_line_prints_whole(self):
        # PH-AF-KIT (KE-BOOK-DETAILS b): the walk's Prescription Book read "Incomplete: Prescriber's address" on every
        # line the pharmacist did not type it on; the address is now kept on the prescription and filled at Pay
        self.shop.rows(f"{P} Prescription")[-1].update(prescriber_address="Parklands Family Clinic, Nairobi",
                                                        fills_authorised=3)     # three sales below, one fill each
        route = "/rxc/dispensary/fills-address"
        want = {f"{P} Rx Date": "2026-10-19", f"{P} Prescriber": "Dr Who", f"{P} Prescriber Licence": "MDCN/12345",
                f"{P} Prescriber Address": "Parklands Family Clinic, Nairobi"}
        first = self.sell(("AMOX", "Rx", 21), rx="RX1", route=route)
        self.assertEqual(first, (200, {"verdict": "allow", "fill": want}))
        reads = [c for c in self.shop.calls if c[0] == "list" and c[1] == f"{P} Prescription"]
        self.assertTrue(reads and all("prescriber_address" in c[3] for c in reads))
        # the till writes the fill and asks again on the filled sale: what it holds stays (the date is answered again,
        # as at 0.1.6), one reservation
        again = self.sell(("AMOX", "Rx", 21), rx="RX1", route=route, details={k.split(" ", 2)[2]: v for k, v in want.items()})
        self.assertEqual(again, (200, {"verdict": "allow", "fill": {f"{P} Rx Date": "2026-10-19"}}))
        self.assertEqual(len(self.shop.dispensings()), 1)
        # an address the pharmacist typed is kept, the rest still fills; a typed prescriber stops the address too
        typed = self.sell(("AMOX", "Rx", 21), rx="RX1", route=route, sale_ref="sale-2",
                          details={"Prescriber Address": "Ward 4, Kenyatta Hospital"})[1]["fill"]
        self.assertEqual(typed, {k: v for k, v in want.items() if k != f"{P} Prescriber Address"})
        locum = self.sell(("AMOX", "Rx", 21), rx="RX1", route=route, sale_ref="sale-3", details={"Prescriber": "Dr Ade"})
        self.assertEqual(locum[1]["fill"], {f"{P} Rx Date": "2026-10-19"})

    def test_a_prescription_with_no_address_fills_the_rest_and_the_old_addresses_never_ask_for_one(self):
        # a shop still on 0.2.3 has no prescriber_address field and calls 0.1.6's address: never asked for it there
        route = "/rxc/dispensary/fills-address"
        out = self.sell(("AMOX", "Rx", 21), rx="RX1", route=route)[1]
        self.assertNotIn(f"{P} Prescriber Address", out["fill"])
        self.assertEqual(out["fill"][f"{P} Prescriber"], "Dr Who")
        self.shop.calls.clear()
        self.shop.rows(f"{P} Prescription")[-1]["prescriber_address"] = "Parklands Family Clinic, Nairobi"
        old = self.sell(("AMOX", "Rx", 21), rx="RX1", route="/rxc/dispensary/fills", sale_ref="sale-9")[1]
        self.assertNotIn(f"{P} Prescriber Address", old["fill"])
        reads = [c for c in self.shop.calls if c[0] == "list" and c[1] == f"{P} Prescription"]
        self.assertTrue(reads and not any("prescriber_address" in c[3] for c in reads))

    def test_two_addresses_for_one_prescriber_fill_none_of_them(self):
        self.shop.rows(f"{P} Prescription")[-1]["prescriber_address"] = "Parklands Family Clinic, Nairobi"
        self.shop.prescription("RX2", "Ann", "PARA", 7, written="2026-10-19", directions="one a day",
                               address="Westlands Medical Centre, Nairobi")
        out = self.sell(("AMOX", "Rx", 21), ("PARA", "Rx", 7), rx="RX1, RX2", route="/rxc/dispensary/fills-address")[1]
        self.assertEqual(out["fill"][f"{P} Prescriber"], "Dr Who")
        self.assertNotIn(f"{P} Prescriber Address", out["fill"])

    def test_two_prescribers_at_one_address_fill_no_address(self):
        # the address goes only with the one prescriber it fills: two doctors fill none of the three
        self.shop.rows(f"{P} Prescription")[-1]["prescriber_address"] = "Parklands Family Clinic, Nairobi"
        self.shop.prescription("RX2", "Ann", "PARA", 7, written="2026-10-19", directions="one a day",
                               address="Parklands Family Clinic, Nairobi")
        self.shop.rows(f"{P} Prescription")[-1]["prescriber"] = "Dr Ade"
        out = self.sell(("AMOX", "Rx", 21), ("PARA", "Rx", 7), rx="RX1, RX2", route="/rxc/dispensary/fills-address")[1]
        self.assertEqual(out.get("fill"), {f"{P} Rx Date": "2026-10-19"})

    def test_two_prescribers_on_one_sale_fill_neither(self):
        self.shop.prescription("RX2", "Ann", "AMOX", 7, written="2026-10-19", directions="one a day")
        self.shop.rows(f"{P} Prescription")[-1]["prescriber"] = "Dr Ade"
        out = self.sell(("AMOX", "Rx", 21), ("PARA", "OTC", 1), rx="RX1, RX2", route="/rxc/dispensary/fills")[1]
        self.assertEqual(out.get("fill"), {f"{P} Rx Date": "2026-10-19"})

    def test_the_old_address_never_fills_so_a_shop_still_on_0_1_3_is_answered_as_before(self):
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX1"), (200, {"verdict": "allow"}))
        out = self.sell(("AMOX", "Rx", 21), rx="RX1", sale_ref="sale-2", details={"Rx Date": "2026-10-01"})[1]
        self.assertIn("was written on 2026-10-19. Correct the date in Sale details.", out["reason"])

    def test_a_return_is_never_filled_and_the_front_has_no_filling_address(self):
        # a return without its sale may carry a line being sold (an exchange on the selling screen): never filled there
        body = till_body([("AMOX", "Rx", 21)], rx="RX1", stage="return")
        self.assertEqual(self.call("/rxc/dispensary/fill", body)[1], {"verdict": "allow"})
        self.assertEqual(self.svc.handle("POST", "/rxc/front/fill", {}, b"{}")[0], 404)


def press_body(name, user="officer@shop", reference=None, doctype=f"{P} Erasure"):
    inputs = {"reference": reference} if reference is not None else {}
    return {"point": "desk_action/1", "context": {"v": 1, "action": "a1", "idempotency_key": "k1", "label": "x",
            "lang": "en", "inputs": inputs, "user": user,
            "records": [{"doctype": doctype, "name": name, "fields": {"name": name}}]}}


class Erasure(Base):
    """0.1.4 (R-16): after the keeping period the Records Officer lists the patients due and erases them; never a timer."""
    ERA = "RXC-ERA-00001"

    def setUp(self):
        super().setUp()
        self.svc = app.Service(dict(CONF, IVN_SECRET_LIST_DUE="secret-list_due", IVN_SECRET_ERASE="secret-erase"),
                               api=self.shop, now=lambda: NOW)
        self.shop.rows(f"{P} Settings")[0]["keep_years"] = 2          # today 2026-10-22: due if nothing since 2024-10-22
        self.shop.add(f"{P} Erasure", name=self.ERA, status="Draft")
        for c in ("Old", "Mixed", "OnlyPatient", "Moved"):
            self.shop.add("Customer", name=c)
        for c, day, written in (("Old", "2023-05-01", "2023-04-30"), ("Mixed", "2023-01-01", "2025-06-01"),
                                ("Moved", "2023-02-01", "2023-02-01")):
            self.shop.add(f"{P} Prescription", name=f"RX-{c}", customer=c, date_written=written)
            self.shop.add(f"{P} Dispensing", name=f"{c}~0001", key=f"{c}~0001", customer=c, day=day, seq=1,
                          status="Dispensed", lines_json="{}")
        self.shop.add(f"{P} Patient", name="p-old", customer="Old", creation="2023-04-01 10:00:00",
                      modified="2023-04-01 10:00:00")
        self.shop.add(f"{P} Patient", name="p-only", customer="OnlyPatient", creation="2022-01-05 09:00:00",
                      modified="2022-01-05 09:00:00")
        self.shop.rows("Customer")[-1]["pp_rxc_id_number"] = "ID-9"      # Moved still holds 0.1.1's ID on the customer
        self.shop.prescription("RX1", "Ann", "AMOX", 21, written="2026-10-19")

    def press(self, route, body, secret=None):
        raw = json.dumps(body).encode()
        return self.svc.handle("POST", route, sign(raw, secret or f"secret-{app.PRESSES[route]}"), raw)

    def record(self):
        return next(r for r in self.shop.rows(f"{P} Erasure") if r["name"] == self.ERA)

    def listed(self):
        return self.press("/rxc/erasure/list", press_body(self.ERA))

    def test_an_erasure_begun_in_arabic_is_finished_in_english(self):
        """Each outcome is read again at the next press, whoever pressed the first: one record is never counted twice, nor lost."""
        said = []
        for lang, route in (("ar", "list"), ("ar", "erase"), ("en", "erase")):
            body = press_body(self.ERA, reference="Minutes 12/2026")
            body["context"]["lang"] = lang
            raw = json.dumps(body).encode()
            said.append(self.svc.handle("POST", f"/rxc/erasure/{route}", sign(raw, f"secret-{app.PRESSES[f'/rxc/erasure/{route}']}"), raw)[1])
            if route == "erase" and lang == "ar":
                rec = self.shop.rows(f"{P} Erasure")[0]
                self.assertEqual((rec["status"], rec["erased_count"], rec["kept_count"]), ("Erased", 2, 1))
                self.assertTrue(all(re.search("[\u0600-\u06ff]", r["outcome"]) for r in rec["patients"]))
                rec["status"], rec["patients"][0]["outcome"] = "Listed", ""       # as if the first press had stopped before one
        self.assertTrue(all(re.search("[\u0600-\u06ff]", s["message"]["body"]) for s in said[:2]))
        self.assertTrue(said[2]["message"]["body"].startswith("Erased 1 patient. 1 kept"), said[2])
        rec = self.shop.rows(f"{P} Erasure")[0]
        self.assertEqual((rec["status"], rec["erased_count"], rec["kept_count"]), ("Erased", 2, 1))

    def test_nobody_is_listed_until_the_shop_sets_its_period(self):
        del self.shop.rows(f"{P} Settings")[0]["keep_years"]
        code, out = self.listed()
        self.assertEqual((code, out["message"]["level"]), (200, "warning"))
        self.assertIn("Keep a patient's records for (years)", out["message"]["body"])
        self.assertEqual(self.record()["status"], "Draft")

    def test_the_list_holds_each_patient_whose_newest_record_of_every_kind_is_older_than_the_period(self):
        code, out = self.listed()
        self.assertEqual(code, 200)
        self.assertIn("3 patients with no record since 2024-10-22", out["message"]["body"])
        rec = self.record()
        self.assertEqual((rec["status"], rec["keep_years"], rec["cut_off"]), ("Listed", 2, "2024-10-22"))
        # Mixed's prescription of 2025 keeps them; Ann buys today; Moved is listed (the act keeps them, below)
        self.assertEqual([(r["customer"], r["last_record"], r["prescriptions"], r["dispensings"]) for r in rec["patients"]],
                         [("OnlyPatient", "2022-01-05", 0, 0), ("Moved", "2023-02-01", 1, 1), ("Old", "2023-05-01", 1, 1)])

    def test_erase_deletes_the_dispensings_then_the_prescriptions_then_the_patient_and_keeps_the_record(self):
        self.listed()
        code, out = self.press("/rxc/erasure/erase", press_body(self.ERA, reference="Minutes 12/2026"))
        self.assertEqual(code, 200)
        self.assertEqual(out["message"]["body"], "Erased 2 patients. 1 kept: each row says why. This erasure is done. "
                                                 + RX.COPIES_KEPT)
        old = [x for x in self.shop.deleted if x[1] in ("Old~0001", "RX-Old", "p-old")]     # rows run side by side
        self.assertEqual(old, [(f"{P} Dispensing", "Old~0001"), (f"{P} Prescription", "RX-Old"), (f"{P} Patient", "p-old")])
        self.assertIn((f"{P} Patient", "p-only"), self.shop.deleted)
        # 0.1.1's Customer fields are asked set or not: their values never leave the shop
        reads = [c for c in self.shop.calls if c[0] == "list" and c[1] == "Customer"]
        self.assertTrue(reads and all(c[3] == ["name"] for c in reads))
        rec = self.record()
        self.assertEqual((rec["status"], rec["erased_by"], rec["reference"], rec["erased_count"], rec["kept_count"]),
                         ("Erased", "officer@shop", "Minutes 12/2026", 2, 1))
        self.assertEqual({r["customer"]: r["outcome"] for r in rec["patients"]},
                         {"OnlyPatient": "Erased", "Old": "Erased", "Moved": RX.KEPT_MOVED})
        self.assertTrue(self.shop.rows(f"{P} Dispensing"))           # Ann's, Mixed's and Moved's are untouched
        self.assertEqual(self.press("/rxc/erasure/erase", press_body(self.ERA, reference="x"))[1]["message"]["body"],
                         "This erasure is done.")

    def test_a_begun_erasure_is_never_listed_again_its_rows_are_the_record(self):
        self.listed()
        t = iter([0.0, 0.0] + [100.0] * 50)        # the press starts; the first patient begins; the rest run out of time
        self.svc.clock = lambda: next(t)
        self.press("/rxc/erasure/erase", press_body(self.ERA, reference="Minutes"))
        self.assertTrue(any(r["outcome"] for r in self.record()["patients"]))
        before = [dict(r) for r in self.record()["patients"]]
        out = self.listed()[1]
        self.assertIn("This erasure has begun", out["message"]["body"])
        self.assertEqual(self.record()["patients"], before)

    def test_a_patient_record_changed_since_the_cut_off_keeps_the_patient(self):
        next(r for r in self.shop.rows(f"{P} Patient") if r["name"] == "p-only")["modified"] = "2026-10-01 09:00:00"
        self.listed()
        self.assertNotIn("OnlyPatient", [r["customer"] for r in self.record()["patients"]])

    def test_a_patient_who_came_back_since_the_list_is_kept(self):
        self.listed()
        self.shop.add(f"{P} Dispensing", name="Old~0002", key="Old~0002", customer="Old", day="2026-10-20", seq=2,
                      status="Dispensed", lines_json="{}")
        self.press("/rxc/erasure/erase", press_body(self.ERA, reference="Minutes"))
        rows = {r["customer"]: r["outcome"] for r in self.record()["patients"]}
        self.assertEqual(rows["Old"], "Kept: a record dated 2026-10-20 is inside the period")
        self.assertTrue([r for r in self.shop.rows(f"{P} Patient") if r["customer"] == "Old"])

    def test_a_period_lengthened_after_the_list_keeps_everyone_it_now_covers(self):
        self.listed()
        self.shop.rows(f"{P} Settings")[0]["keep_years"] = 5           # the shop read its law again: 5 years
        self.press("/rxc/erasure/erase", press_body(self.ERA, reference="Minutes"))
        self.assertFalse(getattr(self.shop, "deleted", []))
        self.assertTrue(all(r["outcome"].startswith("Kept") for r in self.record()["patients"]))

    def test_a_shop_that_answers_for_another_customer_erases_nothing(self):
        self.listed()
        real = self.shop.get_list

        def dropped(url, key, doctype, fields, filters=None, *a, **k):   # the customer filter dropped on the patient's reads
            if doctype == f"{P} Dispensing" and filters == [["customer", "=", "Old"]]:
                filters = None
            return real(url, key, doctype, fields, filters, *a, **k)
        self.shop.get_list = dropped
        out = self.press("/rxc/erasure/erase", press_body(self.ERA, reference="Minutes"))[1]
        self.assertFalse([x for x in getattr(self.shop, "deleted", []) if x[0] == f"{P} Dispensing"])
        self.assertEqual(out["message"]["level"], "warning")

    def test_a_done_erasure_is_never_listed_again(self):
        self.listed()
        self.press("/rxc/erasure/erase", press_body(self.ERA, reference="Minutes"))
        self.assertEqual(self.record()["status"], "Erased")
        self.assertIn("This erasure is done", self.listed()[1]["message"]["body"])

    def test_erase_needs_the_list_and_a_destruction_record(self):
        out = self.press("/rxc/erasure/erase", press_body(self.ERA, reference="Minutes"))[1]
        self.assertEqual(out["message"]["body"], "List the patients due first.")
        self.listed()
        out = self.press("/rxc/erasure/erase", press_body(self.ERA, reference="  "))[1]
        self.assertIn("Type your destruction record", out["message"]["body"])
        self.assertFalse(getattr(self.shop, "deleted", []))

    def test_a_long_erasure_stops_in_time_and_the_next_press_goes_on(self):
        self.listed()
        t = iter([0.0] + [100.0] * 50)              # the press started at 0; every row's check reads 100 s later
        self.svc.clock = lambda: next(t)
        out = self.press("/rxc/erasure/erase", press_body(self.ERA, reference="Minutes"))[1]
        self.assertIn("3 still to do: press Erase these patients again.", out["message"]["body"])
        self.assertEqual(self.record()["status"], "Listed")
        self.svc.clock = lambda: 0.0
        self.press("/rxc/erasure/erase", press_body(self.ERA, reference="Minutes"))
        self.assertEqual(self.record()["status"], "Erased")

    def test_a_shop_that_refuses_a_delete_stops_the_act_and_says_so(self):
        self.listed()
        def refuse(*a):
            raise app.ShopUnreadable("the shop answered 417")
        self.shop.delete = refuse
        out = self.press("/rxc/erasure/erase", press_body(self.ERA, reference="Minutes"))[1]
        self.assertEqual(out["message"]["level"], "warning")
        self.assertIn("press Erase again", out["message"]["body"])
        self.assertEqual(self.record()["status"], "Listed")

    def test_each_button_takes_only_its_own_secret_and_one_shop_without_it_refuses(self):
        body = press_body(self.ERA, reference="Minutes")
        self.assertEqual(self.press("/rxc/erasure/erase", body, secret="secret-list_due")[0], 401)
        self.assertEqual(self.press("/rxc/erasure/erase", body, secret="secret-dispensary")[0], 401)
        plain = app.Service(CONF, api=self.shop, now=lambda: NOW)          # a 0.1.3 shop's settings: no button secrets
        raw = json.dumps(body).encode()
        self.assertEqual(plain.handle("POST", "/rxc/erasure/erase", sign(raw, "secret-erase"), raw)[0], 401)
        self.assertEqual(self.press("/rxc/erasure/list", press_body(self.ERA, doctype="Customer"))[0], 400)
        self.assertFalse(getattr(self.shop, "deleted", []))


class Desk(Base):
    def item(self, code="AMOX", group="Rx", qty=21, **parents):
        return dict({"item_code": code, "item_group": group, "stock_qty": int(qty * 1000)}, **parents)

    def test_an_invoice_with_no_prescription_number_is_refused(self):
        out = self.call("/rxc/desk/invoice", desk_body("Sales Invoice", "SI-1", [self.item()]))[1]
        self.assertIn("Add a prescription number field", out["reason"])

    def test_the_chain_spends_one_fill(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        self.assertEqual(self.call("/rxc/desk/order", desk_body("Sales Order", "SO-1", [self.item()], rx="RX1"))[1],
                         FILLED)
        self.shop.add("Sales Order", name="SO-1", docstatus=1)
        dn = desk_body("Delivery Note", "DN-1", [self.item(against_sales_order="SO-1", so_detail="r1")], rx="RX1", user="clerk@shop")
        self.assertEqual(self.call("/rxc/desk/delivery", dn)[1], FILLED)     # 0.1.3: the date filled on each document
        si = desk_body("Sales Invoice", "SI-1", [self.item(sales_order="SO-1", so_detail="r1", delivery_note="DN-1",
                                                          dn_detail="r2")], rx="RX1",
                       user="clerk@shop")
        self.assertEqual(self.call("/rxc/desk/invoice", si)[1], FILLED)
        (d,) = self.shop.dispensings()
        self.assertEqual((d["source"], d["document_type"], d["document"]), ("desk", "Sales Order", "SO-1"))
        again = desk_body("Sales Invoice", "SI-2", [self.item()], rx="RX1")
        self.assertIn("nothing left", self.call("/rxc/desk/invoice", again)[1]["reason"])

    def test_a_parents_name_alone_never_skips_the_check(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        dn = desk_body("Delivery Note", "DN-9", [self.item(against_sales_order="SO-1")], user="clerk@shop")
        self.assertIn("Only a pharmacist", self.call("/rxc/desk/delivery", dn)[1]["reason"])

    def test_a_document_the_shop_will_not_show_keeps_its_fill(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        self.call("/rxc/desk/order", desk_body("Sales Order", "SO-1", [self.item()], rx="RX1"))
        real_one = self.shop.get_one

        def hidden(url, key, doctype, name):        # a User Permission hides the order from the app's user
            if doctype == "Sales Order":
                raise app.ShopUnreadable("the shop answered 403")
            return real_one(url, key, doctype, name)
        self.shop.get_one = hidden
        out = self.call("/rxc/desk/invoice", desk_body("Sales Invoice", "SI-2", [self.item()], rx="RX1"))[1]
        self.assertIn("nothing left", out["reason"])

    def test_a_reservation_is_never_made_after_the_tills_budget(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        ticks = iter([0.0] + [9.0] * 50)
        self.svc.clock = lambda: next(ticks)
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX1")[0], 503)
        self.assertFalse(self.shop.dispensings())

    def test_a_cancelled_order_gives_its_fill_back(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        self.call("/rxc/desk/order", desk_body("Sales Order", "SO-1", [self.item()], rx="RX1"))
        self.shop.add("Sales Order", name="SO-1", docstatus=2)
        out = self.call("/rxc/desk/invoice", desk_body("Sales Invoice", "SI-2", [self.item()], rx="RX1"))[1]
        self.assertEqual(out, FILLED)
        self.assertEqual(self.shop.dispensings()[0]["status"], "Released")

    def test_a_clerk_cannot_begin_a_chain_of_pharmacist_only_medicine(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        out = self.call("/rxc/desk/order", desk_body("Sales Order", "SO-1", [self.item()], rx="RX1", user="clerk@shop"))[1]
        self.assertIn("Only a pharmacist", out["reason"])

    def test_a_credit_note_of_dispensed_medicine_is_refused(self):
        cn = desk_body("Sales Invoice", "SI-9", [self.item(qty=-21, sales_order="SO-1")], is_return=1, against="SI-1")
        self.assertIn("cannot be taken back", self.call("/rxc/desk/invoice", cn)[1]["reason"])

    def test_a_drafts_save_is_never_judged(self):
        body = desk_body("Sales Invoice", "SI-1", [self.item()])
        body["context"]["event"] = "validate"
        self.assertEqual(self.call("/rxc/desk/invoice", body), (200, {"verdict": "allow"}))


def scan_body(item="AMOX", customer="Ann", event="scan", group="Rx", operator="ph@shop"):
    """A scan capture (``capture/1``) as the till sends it when the item is scanned or picked: the sale's customer, never
    its details."""
    ctx = {"v": 1, "point": "capture", "event": event, "sale_ref": "sale-1", "store": "Dispensary - S",
           "pos_profile": "Dispensary", "operator": operator, "customer": customer, "lang": "en",
           "line": {"item_code": item, "item_group": group, "qty_milli": 1000, "uom": "Nos", "batch_no": "", "serial_no": "",
                    "scanned_code": item}}
    if event == "qty_change":
        ctx["seq"] = 2
        ctx["line"] = {"line_ref": "q8k2", "item_code": item, "item_group": group, "uom": "Nos",
                       "qty_milli_answered": 1000, "qty_milli": 2000}
    return {"point": "capture/1", "context": ctx}


class Dose(Base):
    """0.2.5 (RXC-DOSE-FROM-RX): the line's *Dose*, which the dispensing label prints, from the prescription's own
    directions for that medicine, at the scan: the pharmacist no longer types it again at every dispensed medicine."""
    TAKE = "1 tablet twice a day for 5 days"

    def setUp(self):
        super().setUp()
        self.svc = app.Service(dict(CONF, IVN_SECRET_DOSE="secret-dose"), api=self.shop, now=lambda: NOW)

    def scan(self, *a, secret="secret-dose", **k):
        raw = json.dumps(scan_body(*a, **k)).encode()
        return self.svc.handle("POST", "/rxc/dose", sign(raw, secret), raw)

    def dose(self, out):
        return [r["value"] for r in out.get("line_attributes") or [] if r["name"] == "Dose"]

    def test_the_scanned_medicine_takes_its_dose_from_the_customers_prescription(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions=self.TAKE)
        code, out = self.scan("AMOX")
        self.assertEqual(code, 200)
        self.assertEqual(out, {"verdict": "notice", "message": "Directions from prescription PAPER-RX1 of 20 Oct 2026, Dr Who.",
                               "line_attributes": [{"name": "Dose", "value": self.TAKE}]})
        self.assertFalse([c for c in self.shop.calls if c[0] in ("insert", "update", "delete")])     # it writes nothing

    def test_only_an_active_pharmacist_on_the_list_is_shown_a_prescriptions_directions(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions=self.TAKE)
        self.shop.add(f"{P} Pharmacist", name="off@shop", user="off@shop", full_name="Off Duty", active=0,
                      valid_until="2027-10-22")
        for operator in ("cash@shop", "off@shop", ""):
            with self.subTest(operator):
                self.assertEqual(self.scan("AMOX", operator=operator), (200, {"verdict": "allow"}))
        self.assertEqual(self.dose(self.scan("AMOX", operator="ph@shop")[1]), [self.TAKE])

    def test_a_tapering_dose_listed_twice_on_one_prescription_is_one_dose(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions="2 tablets a day for 3 days")
        self.shop.add(f"{P} Prescription Item", parent="RX1", item_code="AMOX", qty=3, directions="then 1 a day for 3 days")
        self.shop.add(f"{P} Prescription Item", parent="RX1", item_code="AMOX", qty=3, directions="then 1 a day for 3 days")
        self.assertEqual(self.dose(self.scan("AMOX")[1]), ["2 tablets a day for 3 days; then 1 a day for 3 days"])
        self.shop.add(f"{P} Prescription Item", parent="RX1", item_code="AMOX", qty=3, directions="then half " * 12)
        code, out = self.scan("AMOX")
        self.assertEqual((code, self.dose(out)), (200, []))                    # over 140: typed, never cut
        self.assertIn("Type them on the line", out["message"])

    def test_the_newest_active_prescription_that_lists_the_medicine_gives_the_dose(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, written="2026-09-01", directions="1 tablet a day")
        self.shop.prescription("RX2", "Ann", "AMOX", 14, written="2026-10-20", directions=self.TAKE)
        self.shop.prescription("RX3", "Ann", "PARA", 10, written="2026-10-21", directions="2 tablets as needed")
        self.shop.prescription("RX4", "Ann", "AMOX", 7, written="2026-10-22", directions="stopped", status="Cancelled")
        self.assertEqual(self.dose(self.scan("AMOX")[1]), [self.TAKE])
        self.assertEqual(self.dose(self.scan("PARA")[1]), ["2 tablets as needed"])

    def test_a_medicine_on_none_of_the_customers_prescriptions_stays_empty(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions=self.TAKE)
        self.shop.prescription("RX2", "Bob", "TRAM", 10, directions="1 at night")
        self.assertEqual(self.scan("TRAM"), (200, {"verdict": "allow"}))         # Bob's, not Ann's
        self.assertEqual(self.scan("PARA"), (200, {"verdict": "allow"}))         # on no prescription

    def test_the_newest_prescription_with_no_directions_gives_no_older_dose(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, written="2026-09-01", directions="1 tablet a day")
        self.shop.prescription("RX2", "Ann", "AMOX", 14, written="2026-10-20", directions="")
        self.assertEqual(self.scan("AMOX"), (200, {"verdict": "allow"}))

    def test_a_prescription_past_its_life_is_not_read(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, written="2025-01-01", directions=self.TAKE)
        self.assertEqual(self.scan("AMOX"), (200, {"verdict": "allow"}))

    def test_directions_on_two_lines_are_one_and_directions_too_long_are_never_cut(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions="1 tablet\ntwice a day")
        self.assertEqual(self.dose(self.scan("AMOX")[1]), ["1 tablet twice a day"])
        self.shop.prescription("RX2", "Ann", "PARA", 10, directions="take one " * 20)
        code, out = self.scan("PARA")
        self.assertEqual((code, out["verdict"], self.dose(out)), (200, "notice", []))
        self.assertIn("Type them on the line", out["message"])

    def test_no_customer_on_the_sale_yet_reads_nothing(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions=self.TAKE)
        self.assertEqual(self.scan("AMOX", customer=None), (200, {"verdict": "allow"}))
        self.assertFalse(self.shop.calls)

    def test_a_quantity_change_never_fills_so_a_typed_dose_stays(self):
        # only a scan's line is new; a quantity change's line may carry a dose the pharmacist typed, which a value would
        # replace: it is never answered with one
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions=self.TAKE)
        self.assertEqual(self.scan("AMOX", event="qty_change"), (200, {"verdict": "allow"}))
        self.assertFalse(self.shop.calls)

    def test_the_check_at_pay_never_touches_a_typed_dose(self):
        # Pay's check fills sale details only; a dose typed on the line is the pharmacist's, and stays
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions=self.TAKE)
        body = till_body([("AMOX", "Rx", 21)], rx="RX1")
        body["context"]["lines"][0]["line_attributes"] = [{"name": "Dose", "value": "typed by the pharmacist"}]
        code, out = self.call("/rxc/dispensary/fills-address", body)
        self.assertEqual((code, out["verdict"]), (200, "allow"))
        self.assertNotIn("Dose", json.dumps(out))
        self.assertNotIn("line_attributes", out)

    def test_signed_with_its_own_secret_and_503_when_the_shop_cannot_be_read(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions=self.TAKE)
        self.assertEqual(self.scan("AMOX", secret="secret-dispensary")[0], 401)
        self.shop.fail = True
        self.assertEqual(self.scan("AMOX")[0], 503)          # the till adds the item, flagged, with no dose
        self.assertEqual(app.Service(CONF, api=self.shop).handle("POST", "/rxc/dose", {}, b"{}")[0], 401)   # no secret set

    def test_many_shops_take_the_dose_secret_the_site_handed_over(self):
        import tempfile
        import shops
        store = shops.FileStore(tempfile.mkdtemp() + "/shops.json")
        store.put("a.example.com", {"url": "https://a.example.com",
                                    "secrets": {"user:svc": "k:s", "ivendnext_rxc:sub:dose": "secret-dose"}})
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions=self.TAKE)
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_rxc"}, store=store, api=self.shop, now=lambda: NOW)
        raw = json.dumps(scan_body("AMOX")).encode()
        h = dict(sign(raw, "secret-dose"), **{shops.SITE_HEADER: "a.example.com"})
        self.assertEqual(self.dose(svc.handle("POST", "/rxc/dose", h, raw)[1]), [self.TAKE])



def select_body(customer="Ann", operator="ph@shop", event="customer_select"):
    """A customer-select capture (``capture/1``) as the shop sends it when a customer is put on the sale: no lines."""
    ctx = {"v": 1, "point": "capture", "event": event, "challenge_id": "c" * 32, "sale_ref": "sale-1",
           "store": "Dispensary - S", "pos_profile": "Dispensary", "operator": operator, "lang": "en",
           "customer": {"customer": customer, "customer_name": customer, "phone": "", "email": "", "customer_group": ""}}
    return {"point": "capture/1", "context": ctx}


class Doses(Base):
    """1.3.0 (Partner KE-POS-ASKS H2, POS build 2.1.0.749 and later): the medicines rung before the patient was put on take
    their *Dose* when the patient is: the select names no lines, so every medicine on the patient's prescriptions is
    named by item, and the till fills only the rung lines of those items whose *Dose* is empty."""
    TAKE = "1 tablet twice a day for 5 days"

    def setUp(self):
        super().setUp()
        self.svc = app.Service(dict(CONF, IVN_SECRET_DOSE="secret-dose", IVN_SECRET_DOSES="secret-doses"), api=self.shop,
                               now=lambda: NOW)

    def select(self, *a, secret="secret-doses", **k):
        raw = json.dumps(select_body(*a, **k)).encode()
        return self.svc.handle("POST", "/rxc/doses", sign(raw, secret), raw)

    def test_each_medicine_on_the_patients_prescriptions_is_named_with_its_dose(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, written="2026-10-01", directions=self.TAKE)
        self.shop.prescription("RX2", "Ann", "PARA", 10, written="2026-10-20", directions="2 tablets as needed")
        code, out = self.select()
        self.assertEqual(code, 200)
        self.assertEqual(out, {"verdict": "allow", "line_attributes": [
            {"item_code": "PARA", "name": "Dose", "value": "2 tablets as needed"},
            {"item_code": "AMOX", "name": "Dose", "value": self.TAKE}]})
        self.assertFalse([c for c in self.shop.calls if c[0] in ("insert", "update", "delete")])     # it writes nothing

    def test_the_newest_prescription_that_lists_a_medicine_decides_and_never_an_older_dose(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, written="2026-09-01", directions="1 tablet a day")
        self.shop.prescription("RX2", "Ann", "AMOX", 14, written="2026-10-20", directions=self.TAKE)
        self.shop.prescription("RX3", "Ann", "TRAM", 7, written="2026-09-02", directions="1 at night")
        self.shop.prescription("RX4", "Ann", "TRAM", 7, written="2026-10-21", directions="")
        self.shop.prescription("RX5", "Ann", "PARA", 7, written="2026-10-22", directions="stopped", status="Cancelled")
        self.assertEqual(self.select()[1]["line_attributes"], [{"item_code": "AMOX", "name": "Dose", "value": self.TAKE}])

    def test_only_an_active_pharmacist_on_the_list_is_answered(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions=self.TAKE)
        for operator in ("cash@shop", ""):
            with self.subTest(operator):
                self.assertEqual(self.select(operator=operator), (200, {"verdict": "allow"}))

    def test_nothing_to_fill_is_allow_alone(self):
        self.assertEqual(self.select(), (200, {"verdict": "allow"}))                      # no prescription
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions="take one " * 20)    # too long for a line detail
        self.assertEqual(self.select(), (200, {"verdict": "allow"}))
        self.shop.prescription("RX2", "Bob", "TRAM", 10, directions="1 at night")         # another patient's
        self.assertEqual(self.select(), (200, {"verdict": "allow"}))

    def test_directions_the_till_would_refuse_are_left_out_never_sent(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, written="2026-10-01", directions="1 tablet if pain > 5")
        self.shop.prescription("RX2", "Ann", "PARA", 10, written="2026-10-02", directions="2 tablets as needed")
        self.assertEqual(self.select()[1]["line_attributes"], [{"item_code": "PARA", "name": "Dose", "value": "2 tablets as needed"}])

    def test_a_row_naming_no_item_is_skipped(self):
        import rxrules
        out = rxrules.doses_answer([{"name": "RX1", "date_written": "2026-10-01", "status": "Active"}],
                                   [{"parent": "RX1", "item_code": None, "directions": "1 a day"},
                                    {"parent": "RX1", "item_code": "AMOX", "directions": self.TAKE}])
        self.assertEqual(out["line_attributes"], [{"item_code": "AMOX", "name": "Dose", "value": self.TAKE}])

    def test_at_most_ten_medicines_the_newest_prescriptions_first(self):
        for n in range(12):
            self.shop.prescription(f"RX{n:02d}", "Ann", f"MED{n:02d}", 7, written=f"2026-10-{n + 1:02d}", directions=f"dose {n}")
        rows = self.select()[1]["line_attributes"]
        self.assertEqual([r["item_code"] for r in rows], [f"MED{n:02d}" for n in range(11, 1, -1)])

    def test_another_event_and_a_missing_customer_read_nothing(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions=self.TAKE)
        self.assertEqual(self.select(event="customer_add"), (200, {"verdict": "allow"}))
        self.assertEqual(self.select(customer=""), (200, {"verdict": "allow"}))
        self.assertFalse(self.shop.calls)

    def test_signed_with_its_own_secret_and_503_when_the_shop_cannot_be_read(self):
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions=self.TAKE)
        self.assertEqual(self.select(secret="secret-dose")[0], 401)
        self.shop.fail = True
        self.assertEqual(self.select()[0], 503)          # the customer goes on, flagged, with no dose
        self.assertEqual(app.Service(CONF, api=self.shop).handle("POST", "/rxc/doses", {}, b"{}")[0], 401)   # no secret set

class WebServer(unittest.TestCase):
    def test_the_real_server_answers_a_signed_call_and_health(self):
        shop = FakeShop().pharmacy()
        svc = app.Service(CONF, api=shop)
        import io
        srv = app.make_server(svc, 0, log=io.StringIO())
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            raw = json.dumps(till_body([("BREAD", "Food", 1)])).encode()
            req = urllib.request.Request(f"http://127.0.0.1:{port}/rxc/front", data=raw, method="POST",
                                         headers=dict(sign(raw, "secret-front"), **{"Content-Type": "application/json"}))
            with urllib.request.urlopen(req, timeout=5) as r:
                self.assertEqual(json.loads(r.read()), {"verdict": "allow"})
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
                self.assertEqual(json.loads(r.read()), {"status": "ok"})
        finally:
            srv.shutdown()
            srv.server_close()


class Connections(Base):
    """1.4.4: one call of the till keeps its connections to the site open, over a real web server that answers from the stand-in."""

    def setUp(self):
        super().setUp()
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        self.lines, self.cut, self.silent, test = [], None, False, self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self):
                super().setup()
                test.lines.append(self)

            def _any(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"null")
                at = urllib.parse.urlsplit(self.path)
                path, q = [urllib.parse.unquote(x) for x in at.path.strip("/").split("/")], dict(urllib.parse.parse_qsl(at.query))
                try:
                    if self.command == "POST":
                        code, out = 200, test.shop.insert("", "", path[2], body)
                        if test.cut:                    # it did what was asked, and the connection closed before its answer
                            test.cut = None
                            self.close_connection = True
                            return self.connection.shutdown(socket.SHUT_RDWR)
                    elif self.command == "PUT":
                        code, out = 200, test.shop.update("", "", path[2], path[3], body)
                    elif len(path) > 3:
                        out = test.shop.get_one("", "", path[2], path[3])
                        code = 200 if out else 404
                    else:
                        code, out = 200, test.shop.get_list("", "", path[2], json.loads(q["fields"]), json.loads(q.get("filters", "null")), q.get("parent"),
                                                            q.get("order_by"), int(q["limit_page_length"]), q.get("group_by"))
                except app.Taken:
                    code, out = 409, None
                data = json.dumps({"data": out}).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                self.close_connection = test.silent         # closed after the answer, with no word of it
            do_GET = do_POST = do_PUT = _any

            def log_message(self, *a):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.svc = app.Service({**CONF, "IVN_SHOP_URL": f"http://127.0.0.1:{server.server_port}"}, now=lambda: NOW)

    def test_each_call_of_each_site_has_its_own(self):
        import tempfile
        import shops
        store = shops.FileStore(tempfile.mkdtemp() + "/shops.json")
        store.put("a.example.com", {"url": "https://a.example.com", "secrets": {"ivendnext_rxc:sub:front": "s", "user:svc": "k:s"}})
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_rxc"}, store=store)
        one, two = (svc.caller("front", {shops.SITE_HEADER: "a.example.com"})[2]["url"] for _ in range(2))
        self.assertEqual((one, type(one)), ("https://a.example.com", app.keepopen.Site))
        self.assertIsNot(one, two)

    def test_a_prescription_sale_opens_few_connections(self):
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX1"), (200, {"verdict": "allow"}))
        self.assertGreater(len(self.shop.calls), 14)
        self.assertLessEqual(len(self.lines), 8)                    # no more than it reads side by side
        before = len(self.lines)
        self.sell(("AMOX", "Rx", 21), rx="RX1")
        self.assertGreater(len(self.lines), before)                 # the next call has its own

    def test_a_site_that_closes_each_connection_without_a_word_is_still_sold_to(self):
        self.silent = True
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX1"), (200, {"verdict": "allow"}))
        self.assertEqual([(d["status"], d["sale_ref"]) for d in self.shop.dispensings()], [("Reserved", "sale-1")])

    def test_a_reservation_whose_answer_never_came_is_kept_once(self):
        self.cut = True
        self.assertEqual(self.sell(("AMOX", "Rx", 21), rx="RX1"), (200, {"verdict": "allow"}))
        self.assertIsNone(self.cut)
        self.assertEqual([(d["status"], d["sale_ref"]) for d in self.shop.dispensings()], [("Reserved", "sale-1")])
        self.assertEqual(len([c for c in self.shop.calls if c[0] == "insert"]), 1)


class TestCall(ReadingPoint, unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py), with the tests every point that reads the site shares."""
    ROUTES = {p: (k, f"secret-{k}") for p, k in [*((p, k) for p, (k, _) in app.ROUTES.items()), *app.CAPTURES.items(), *app.PRESSES.items()]}
    READS = {p: {*(f"{P} {x}" for x in app.READS[k][0]), *app.READS[k][1], *((f"{P} Settings", f"{P} Drug Schedule", "Item Group", "Item") if k in dict(app.ROUTES.values()) else ())}
             for p, (k, _) in ROUTES.items()}
    DATA = {"Item Group": [{"name": "All Item Groups", "lft": 1, "rgt": 2, "pp_rxc_schedule": None, "pp_rxc_needs_directions": 0}], "Item": [{"name": "AMOX", "stock_uom": "Nos"}]}

    def make(self, url):
        return app.Service(dict(CONF, IVN_SHOP_URL=url, **{f"IVN_SECRET_{k.upper()}": f"secret-{k}" for k in (*app.CAPTURES.values(), *app.PRESSES.values())}))

    def warm(self):
        self.svc.basics("-", self.svc.shop)

    def test_a_sales_own_reads_are_among_them(self):
        """A read added to the check later shows here until it is in ``READS``, or is one that a sale does without."""
        shop = FakeShop().pharmacy()
        shop.prescription("RX1", "Ann", "AMOX", 21, fills=2)
        svc = app.Service(CONF, api=shop, now=lambda: NOW)
        for ref in ("sale-1", "sale-2"):                    # the second reads the first one's sale and its day too
            raw = json.dumps(till_body([("AMOX", "Rx", 21)], rx="RX1", sale_ref=ref)).encode()
            self.assertEqual(svc.handle("POST", "/rxc/dispensary/fills-address", sign(raw, "secret-dispensary"), raw)[0], 200)
        asked = {c[1] for c in shop.calls if c[0] in ("list", "one")}
        parts = {f"{P} Item Schedule", f"{P} Prescription Item", "UOM Conversion Detail"}       # tables, read by their record's own right
        self.assertEqual(asked - parts - self.READS["/rxc/dispensary/fills-address"], set())

    def test_read_on_item_or_item_group_taken_away_brings_no_error_and_is_said(self):
        for kind in ("Item", "Item Group"):
            self.site.data = {**self.DATA, kind: [{"name": "AMOX", "item_name": "Amoxicillin"}]}
            for path, (key, secret) in self.ROUTES.items():
                if key in dict(app.ROUTES.values()):
                    self.not_connected(path, secret, (key, kind))

    def test_the_reads_of_each_point_are_said_whole(self):
        """What a retailer's administrator takes away shows here only if the point is known to read it."""
        self.assertEqual(self.READS["/rxc/dispensary/fills-address"] - {f"{P} {x}" for x in (
            "Settings", "Drug Schedule", "Pharmacist", "Prescription", "Dispensing", "Patient")},
            {"Item", "Item Group", "Customer", "POS Profile", "Warehouse", "POS Invoice", "POS Opening Entry"})
        self.assertEqual({k: app.READS[k][1][-1] for k in app.DESK_DOCTYPE}, app.DESK_DOCTYPE)
        self.assertEqual(self.READS["/rxc/dose"], {f"{P} Pharmacist", f"{P} Prescription"})


if __name__ == "__main__":
    unittest.main()


class Function(unittest.TestCase):
    """0.1.6: on CitiXsys hosting the sweep is the schedule's own call (app.json), one claim a shop."""
    def test_the_schedule_sweeps_every_shop_it_claims(self):
        import tempfile
        import shops
        d = tempfile.mkdtemp()
        store = shops.FileStore(d + "/shops.json")
        for site in ("a.example.com", "b.example.com"):
            store.put(site, {"url": f"https://{site}", "secrets": {"user:svc": "k:s"}})
        store.claim("sweep|b.example.com", time.time() + 600, 0)       # another copy is sweeping b
        shop = FakeShop().pharmacy()
        shop.add(f"{P} Dispensing", name="Ann~0001", key="Ann~0001", seq=1, customer="Ann", status="Reserved",
                 source="till", sale_ref="sold", pos_opening="DAY-1", day="2026-10-22", lines_json="{}")
        shop.booked("sold")
        svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_rxc"}, store=store, api=shop, now=lambda: NOW)
        self.assertEqual(app.scheduled(svc, "sweep", 60), {"a.example.com": 1})
        self.assertEqual(shop.dispensings()[0]["status"], "Dispensed")
        self.assertIsNone((store._read().get("sweep|a.example.com")))          # its claim freed when its shop ended
        self.assertEqual(json.load(open(os.path.join(HERE.parent, "app.json")))["schedule"],
                         {"sweep": "rate(1 minute)", "match": "rate(15 minutes)"})
