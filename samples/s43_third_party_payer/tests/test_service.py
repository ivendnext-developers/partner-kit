"""S43's service against a stand-in shop: the payer door's two calls, claims from the feed's booked sales and returns,
the claims file, a remittance, the bill-back, and every refusal (a bad signature, a down shop, another customer's
member).

    python3 -m unittest discover -s samples/s43_third_party_payer/tests -p 'test_*.py'
"""

import base64
import csv
import hashlib
import hmac
import io
import itertools
import json
import os
import sys
import time
import unittest
import unittest.mock
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(SAMPLE, "service"), SAMPLE, HERE]
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(SAMPLE)), "contracts"))
import app  # noqa: E402
import copay  # noqa: E402
try:
    import extension_contract_check as contract  # noqa: E402
except ModuleNotFoundError:  # an app folder carries no contracts: these checks run in the kit
    contract = None
from fake_shop import FakeShop  # noqa: E402
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(SAMPLE)), "tools", "contracts"))
from reading_point import ReadingPoint  # noqa: E402

SECRETS = {k: f"s-{k}" for k in ("payer", "claims", "file", "remit", "ready", "settle", "billback", "report")}
NOW = time.mktime((2026, 10, 23, 12, 0, 0, 0, 0, -1))


def conf(**kw):
    c = {f"IVN_SECRET_{k.upper()}": v for k, v in SECRETS.items()}
    c.update(IVN_SHOP_URL="https://shop.example", IVN_SHOP_KEY="k:s")
    c.update(kw)
    return c


def signed(body, key, ts=None, secret=None):
    raw = json.dumps(body).encode()
    ts = str(int(ts or time.time()))
    sig = base64.b64encode(hmac.new((SECRETS[key] if secret is None else secret).encode(), ts.encode() + b"." + raw,
                                    hashlib.sha256).digest()).decode()
    return {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}, raw


def press(record, name):
    return {"point": "desk_action/1", "context": {"v": 1, "records": [{"doctype": record, "name": name}]}}


LINES = [{"line_id": "r1", "item_code": "PHD-AMOX-500", "qty": 2, "uom": "Nos", "amount": 240, "discount": 0},
         {"line_id": "r2", "item_code": "PHD-PARA-500", "qty": 2, "uom": "Nos", "amount": 50, "discount": 0}]


def one_claim(doctype, fields, filters=None, *a):
    """A list read that is one claim's, whole with its lines."""
    return doctype == "PP ICP Claim" and bool(filters) and filters[0][:2] == ["name", "="]


def door_line(l):
    if "amount" not in l:
        return dict(l)
    out = {k: v for k, v in l.items() if k not in ("amount", "discount")}
    amount, disc = round(float(l["amount"]) * 100), round(float(l.get("discount") or 0) * 100)
    out = dict({"item_group": "", "gtin": None, "uom": "Nos", "conversion_factor": 1}, **out)
    out.update(amount_minor=amount, discount_minor=disc, rate_minor=round(amount / float(out.get("qty") or 1)))
    return out


class Base(unittest.TestCase):
    def setUp(self):
        self.shop = FakeShop().generic()
        self.svc = app.Service(conf(), api=self.shop, now=lambda: NOW)

    def call(self, path, body, key, **kw):
        headers, raw = signed(body, key, **kw)
        return self.svc.handle("POST", path, headers, raw)

    def payer(self, body):
        """A signed call as the door sends it: ``{"point": "payer/1", "context": {v, point, call, …}}``."""
        return self.call("/icp/payer", {"point": "payer/1", "context": dict({"v": 1, "point": "payer"}, **body)},
                         "payer")

    def coverage(self, **kw):
        """The door's coverage ask; a test line's ``amount`` and ``discount`` (in KES) are sent in minor units."""
        lines = [door_line(l) for l in kw.pop("lines", LINES)]
        body = {"call": "coverage", "sale_ref": "PHD-26-0001", "customer": "C1", "member": "m1", "date": "2026-10-23",
                "currency": "KES", "currency_exponent": 2, "store": "Pharmacy Dispensary", "pos_profile": "PHD",
                "operator": "cashier@example.com", "price_list": "Generic Insurer Prices", "tax_included": True,
                "prescription": None, "lines": lines, "total_minor": sum(l["amount_minor"] for l in lines),
                "rounding_minor": 0}
        body.update(kw)
        return self.payer(body)


class Calls(Base):
    def test_covers_lists_the_customers_cover_with_the_member_number_masked(self):
        code, out = self.payer({"call": "covers", "customer": "C1", "date": "2026-10-23"})
        self.assertEqual(code, 200)
        self.assertEqual(out["covers"][0] | {}, {"member": "m1", "payer": "GEN-INS", "payer_title": "Generic Insurer",
                                                 "payer_customer": "Generic Insurer", "plan": "Generic Silver",
                                                 "plan_title": "Generic Silver", "member_label": "…0123",
                                                 "valid_to": "2026-12-31", "price_list": "Generic Insurer Prices",
                                                 "promotions_apply": True})
        self.assertNotIn("GEN-000123", json.dumps(out))

    def test_a_barred_customer_has_no_cover(self):
        code, out = self.payer({"call": "covers", "customer": "C2", "date": "2026-10-23"})
        self.assertEqual((code, out["covers"], out["refused"]["code"]), (200, [], "barred"))

    def test_coverage_answers_the_contract(self):
        code, out = self.coverage()
        self.assertEqual((code, out["answer"], out["claim_ref"]), (200, "cover", "GEN-INS-PHD-26-0001"))
        self.assertEqual(out["totals"], {"payer_share_minor": 22880, "patient_share_minor": 6120, "total_minor": 29000})
        self.assertEqual(set(out), {"answer", "payer", "plan", "member", "claim_ref", "no_partial_refund", "lines",
                                    "totals"})
        for l in out["lines"]:
            self.assertEqual(set(l), {"line_id", "covered", "sellable", "payer_share_minor", "patient_share_minor",
                                      "covered_qty", "qty_limit", "reason", "message"})

    def test_an_item_off_the_insurers_list_is_the_customers_on_the_same_sale(self):
        code, out = self.coverage(lines=LINES + [{"line_id": "r3", "item_code": "PHD-VITC", "qty": 1, "amount": 30}])
        self.assertEqual((code, out["answer"]), (200, "cover"))
        self.assertEqual(out["lines"][2], {"line_id": "r3", "covered": False, "sellable": True, "reason": "not_on_list",
                                           "message": "PHD-VITC is not on Generic Insurer's list: the customer pays it.",
                                           "covered_qty": 0.0, "qty_limit": None, "payer_share_minor": 0,
                                           "patient_share_minor": 3000})

    def test_an_item_at_zero_on_the_list_is_the_customers_whatever_the_line_says(self):
        code, out = self.coverage(lines=[LINES[0], {"line_id": "r3", "item_code": "PHD-TRAM-50", "qty": 1,
                                                    "amount": 180}])
        self.assertEqual((out["answer"], out["lines"][1]["reason"]), ("cover", "zero_on_list"))
        self.assertEqual((out["lines"][1]["payer_share_minor"], out["lines"][1]["patient_share_minor"]), (0, 18000))

    def test_a_list_row_counts_only_as_the_engine_applies_it(self):
        # the plan's list carries the item only in another unit, for another customer, for a supplier, or for a batch: not listed
        para = {"item_code": "PHD-PARA-500", "price_list": "Generic Insurer Prices", "price_list_rate": 25}
        for extra in ({"uom": "Box"}, {"customer": "C9"}, {"supplier": "S9"}, {"batch_no": "LOT-1"}):
            self.shop.tables["Item Price"] = [dict({"item_code": "PHD-AMOX-500", "price_list": "Generic Insurer Prices",
                                                    "price_list_rate": 120}, **extra), dict(para)]
            out = self.coverage()[1]
            self.assertEqual((out["answer"], out["lines"][0]["reason"], out["lines"][0]["payer_share_minor"]),
                             ("cover", "not_on_list", 0), extra)
        self.shop.tables["Item Price"] = [{"item_code": "PHD-AMOX-500", "price_list": "Generic Insurer Prices",
                                           "price_list_rate": 120, "customer": "C1"}]
        self.assertEqual(self.coverage(lines=[dict(LINES[0])])[1]["answer"], "cover")   # this customer's own row

    def test_a_price_for_another_customer_a_supplier_or_a_batch_never_leaves_the_store(self):
        """What one payer sale receives of the list: the rows for everyone and this customer's own, and no name on them."""
        plain = self.coverage()[1]                              # the ordinary day: general rows alone
        self.shop.sent.clear()
        for i, extra in enumerate(({"customer": "C1"}, {"customer": "C9"}, {"supplier": "S9"}, {"batch_no": "LOT-1"},
                                   {"customer": "C9", "batch_no": "LOT-1"}, {"valid_from": "2026-10-24"},
                                   {"customer": "C9", "valid_from": "2026-10-24"})):
            self.shop.add("Item Price", item_code="PHD-AMOX-500", price_list="Generic Insurer Prices", uom="Nos",
                          price_list_rate=200 + i, **extra)
        self.assertEqual(self.coverage()[1], plain)             # and no figure moves
        got = [r for doctype, r in self.shop.sent if doctype == "Item Price"]
        self.assertEqual(sorted(r["price_list_rate"] for r in got), [25, 120, 200, 205])
        self.assertEqual({r["customer"] for r in got}, {None, "C1"})      # no name but this sale's own customer's
        self.assertEqual({k for r in got for k in r}, {"item_code", "uom", "customer", "price_list_rate", "packing_unit", "valid_from", "valid_upto"})

    def test_of_two_prices_in_force_the_plan_takes_the_one_the_engine_takes_however_they_were_written(self):
        """This customer's own first, then the newest *Valid From*; the line's unit before the stock unit. Each case is
        (the rows, the one the engine takes); an empty *Customer* is None or "", and the store sends rows in the order written."""
        old, new, ends, later = ({"valid_from": "2026-01-01"}, {"valid_from": "2026-10-23"}, {"valid_from": "2026-01-01", "valid_upto": "2026-10-22"},
                                 {"valid_from": "2026-10-24"})
        mine, none = {"customer": "C1"}, {"customer": ""}
        for rows, takes in (([(0, old), (120, new)], 120), ([(120, old), (0, new)], 0),                 # starts to pay, stops paying
                            ([(0, old | none), (120, new)], 120), ([(120, old | none), (0, new)], 0),   # an emptied Customer
                            ([(0, {}), (120, new)], 120), ([(120, {}), (0, new)], 0),                   # no Valid From at all
                            ([(120, ends), (0, new)], 0), ([(0, ends), (120, new)], 120), ([(120, ends)], None),
                            ([(120, old), (0, later)], 120), ([(0, old), (120, later)], 0),
                            ([(90, old | mine), (0, new)], 90), ([(0, old | mine), (120, new)], 0),     # their own, though older
                            ([(0, old | mine), (90, new | mine), (0, new)], 90),
                            ([(0, old), (12, new | {"uom": "Box"})], 0),                                # another unit's is no price of this line
                            ([(100, old), (120, new), (0, old)], 120), ([(120, old | {"uom": ""}), (0, old)], 0)):
            for some in (rows, rows[::-1]):
                self.shop.tables["Item Price"] = [{"item_code": "PHD-AMOX-500", "price_list": "Generic Insurer Prices", "uom": "Nos",
                                                   "price_list_rate": rate} | extra for rate, extra in some]
                line = self.svc.list_prices(self.svc.shop, {"price_list": "Generic Insurer Prices"}, [
                    {"line_id": "r1", "item_code": "PHD-AMOX-500", "uom": "Nos"}], "2026-10-23", "C1")["r1"]
                self.assertEqual(line, takes, some)
        self.shop.tables["Item Price"] = [{"item_code": "PHD-AMOX-500", "price_list": "Generic Insurer Prices", "uom": u, "price_list_rate": rate} | extra
                                          for u, rate, extra in (("Box", 0, old), ("Nos", 12, new), ("Box", 100, new), ("Nos", 0, old), ("Nos", 13, old | mine))]
        for uom, takes in (("Box", 130), ("Nos", 13), ("Strip", 130)):      # her own is per tablet; the box's 100 pays too, so nothing is asked
            self.assertEqual(self.svc.list_prices(self.svc.shop, {"price_list": "Generic Insurer Prices"}, [
                {"line_id": "r1", "item_code": "PHD-AMOX-500", "uom": uom, "conversion_factor": 10}], "2026-10-23", "C1")["r1"], takes, uom)

    def two_units(self, box, tablet, everyones=None, **more):
        """Amoxicillin on the plan's list by the box of ten for everyone, and by the tablet for this customer."""
        rows = [(box, {"uom": "Box"} | more), (tablet, {"uom": "Nos", "customer": "C1"})] + ([(everyones, {"uom": "Nos"})] if everyones is not None else [])
        self.shop.tables["Item Price"] = [{"item_code": "PHD-AMOX-500", "price_list": "Generic Insurer Prices", "price_list_rate": r} | e for r, e in rows] + [
            {"item_code": "PHD-PARA-500", "price_list": "Generic Insurer Prices", "uom": "Nos", "price_list_rate": 25}]

    def of_the_box(self, qty=1, uom="Box", factor=10, amount=120):
        """The plan's share of that line (the plan pays 80%), why not, and how often the store was asked for its price."""
        self.shop.asked.clear()
        code, out = self.coverage(lines=[LINES[1], dict(LINES[0], uom=uom, conversion_factor=factor, qty=qty, amount=amount)])
        self.assertEqual((code, out["answer"]), (200, "cover"))
        return out["lines"][1]["payer_share_minor"] / 100, out["lines"][1]["reason"], len(self.shop.asked)

    def test_a_plan_with_an_order_never_set_splits_as_its_default(self):
        """A store leaves an empty field out of a record and sends it empty in a list: both are the plan's default."""
        plain = self.coverage()[1]
        self.shop.find("PP ICP Plan", "Generic Silver").update(discount_order=None, copay_order=None, no_partial_refund=None)
        lines = [dict(LINES[0], amount=200, discount=40), LINES[1]]
        out = self.coverage(lines=lines)[1]
        self.shop.find("PP ICP Plan", "Generic Silver").update(discount_order="Before the limit", copay_order="Before the discount")
        self.assertEqual((plain["answer"], out), ("cover", self.coverage(lines=lines)[1]))

    def test_a_customers_own_price_by_the_tablet_beside_everyones_by_the_box_goes_by_the_release_the_store_runs(self):
        """26.12.0 sells a box at the box's price, 27.1.0 at the customer's own by the tablet. The till charges that, or the
        store's own price where it is 0."""
        paid, zero = (96.0, None), (0.0, "zero_on_list")
        for box, tablet, by_release in ((0, 12, (zero, paid)), (120, 0, (paid, zero))):
            for some in (0, 1):
                self.two_units(box, tablet)
                self.shop.tables["Item Price"][:2] = self.shop.tables["Item Price"][:2][::1 - 2 * some]
                for self.shop.release, takes in zip(("26.12.0", "27.1.0"), by_release):
                    self.assertEqual(self.of_the_box(), (*takes, 1), (box, tablet, self.shop.release))
                    self.assertEqual(self.of_the_box(uom="Nos", factor=1)[:2], paid if tablet else zero)     # by the tablet: her own, on both

    def test_the_store_is_asked_for_its_price_only_where_the_releases_part(self):
        self.assertEqual(self.of_the_box(uom="Nos", factor=1), (96.0, None, 0))                 # the ordinary day
        for box, tablet in ((120, 13), (0, 0)):
            self.two_units(box, tablet)
            self.assertEqual(self.of_the_box(), (96.0, None, 0) if box else (0.0, "zero_on_list", 0))
        self.two_units(0, 12)
        self.of_the_box(qty=3)
        (ask,) = self.shop.asked
        self.assertEqual({k: ask[k] for k in ("item_code", "customer", "uom", "stock_uom", "conversion_factor", "qty", "price_list", "currency", "transaction_date")},
                         {"item_code": "PHD-AMOX-500", "customer": "C1", "uom": "Box", "stock_uom": "Nos", "conversion_factor": 10, "qty": 3,
                          "price_list": "Generic Insurer Prices", "currency": "KES", "transaction_date": "2026-10-23"})
        self.assertNotIn("rate", ask)                           # with a rate in it a store may write a price of its own
        self.assertEqual((ask["ignore_pricing_rule"], ask["price_list_uom_dependant"]), (1, 0))     # the list's price, by the unit, as the till asks
        self.assertEqual((ask["doctype"], ask["company"], "warehouse" in ask), ("POS Invoice", "-", False))      # with a store, stock would answer too

    def test_a_store_that_falls_back_to_its_default_list_still_pays_nothing_for_an_item_at_zero(self):
        self.shop.default_list = {"PHD-AMOX-500": 150}
        for (box, tablet), self.shop.release in (((0, 12), "26.12.0"), ((120, 0), "27.1.0")):
            self.two_units(box, tablet)
            self.assertEqual(self.of_the_box(), (0.0, "zero_on_list", 1))
        self.two_units(0, "0.0004")                             # a price of a fraction of a cent is a price
        self.shop.default_list, self.shop.tables["Item Price"][1]["price_list_rate"] = {}, 0.0004
        self.assertEqual(self.of_the_box()[1], None)
        self.shop.release = "26.12.0"
        self.assertEqual(self.of_the_box()[1], "zero_on_list")

    def test_a_store_that_does_not_answer_its_price_splits_nothing(self):
        def down(*a):
            raise app.ShopUnreadable("the shop answered 403")
        self.two_units(0, 12)
        box, real, clock = dict(LINES[0], uom="Box", conversion_factor=10, qty=1, amount=120), app.time.monotonic, [0.0]
        self.shop.line_price, price = down, self.shop.line_price
        self.assertEqual(self.coverage(lines=[LINES[1], box])[0], 503)
        app.time.monotonic = lambda: clock[0]                   # nor one that takes the door's time: no line is asked for after it
        self.addCleanup(setattr, app.time, "monotonic", real)

        def slow(*a):
            clock[0] += app.ANSWER_BY + 0.1
            return price(*a)
        self.shop.line_price, keep = slow, app.AT_ONCE
        app.AT_ONCE = 1
        self.addCleanup(setattr, app, "AT_ONCE", keep)
        self.shop.asked.clear()
        self.assertEqual(self.coverage(lines=[LINES[1], box, dict(box, line_id="r3")])[0], 503)
        self.assertEqual(len(self.shop.asked), 1)

    def test_a_price_whose_packing_unit_the_quantity_does_not_fit_is_passed_over(self):
        old, new = {"valid_from": "2026-01-01"}, {"valid_from": "2026-10-23"}
        for rows, few, ten in (([(0, old), (120, new | {"packing_unit": 10})], (0.0, "zero_on_list"), (96.0, None)),
                               ([(120, old), (0, new | {"packing_unit": 10})], (96.0, None), (0.0, "zero_on_list")),
                               ([(120, new | {"packing_unit": 10})], (0.0, "not_on_list"), (96.0, None))):
            for some in (rows, rows[::-1]):
                self.shop.tables["Item Price"] = [{"item_code": "PHD-AMOX-500", "price_list": "Generic Insurer Prices", "uom": "Nos", "price_list_rate": r} | e
                                                  for r, e in some] + [{"item_code": "PHD-PARA-500", "price_list": "Generic Insurer Prices", "uom": "Nos", "price_list_rate": 25}]
                self.assertEqual([self.of_the_box(qty=q, uom="Nos", factor=1)[:2] for q in (3, 10)], [few, ten], some)

    def test_a_box_kept_in_stock_and_sold_by_the_tablet_is_a_whole_box_at_thirty(self):
        """Stock by the box of thirty; everyone's tablet at 0, her own box at 360.00 by the whole box. A tablet is 0.033333333 of a box."""
        self.shop.find("Item", "PHD-AMOX-500")["stock_uom"], self.shop.release = "Box", "27.1.0"
        self.two_units(360, 0)
        her, everyones = self.shop.tables["Item Price"][:2]
        her.update(customer="C1", packing_unit=1)
        everyones.update(customer=None)
        self.assertEqual(self.of_the_box(qty=30, uom="Nos", factor=0.033333333, amount=360), (288.0, None, 1))
        self.assertEqual(self.of_the_box(qty=20, uom="Nos", factor=0.033333333, amount=240)[:2], (0.0, "zero_on_list"))

    def test_the_service_agrees_with_both_releases_on_any_list(self):
        """Two thousand random lists: whether the plan pays is always what the release's own price says."""
        import random
        rnd, asked = random.Random(77), 0
        for n in range(2000):
            some = [{"item_code": "PHD-AMOX-500", "price_list": "Generic Insurer Prices", "uom": rnd.choice(["Nos", "Box", "Box", "", None, "Strip"]),
                     "price_list_rate": rnd.choice([0, 0, 12, 90]), "customer": rnd.choice([None, "", "C1"]), "packing_unit": rnd.choice([0, 0, 0, 2, 5]),
                     "valid_from": rnd.choice([None, "2026-01-01", "2026-10-23", "2026-10-24"]), "valid_upto": rnd.choice([None, None, "2026-10-22"])}
                    for _ in range(rnd.randint(1, 5))]                 # two of one unit, customer and day: no release says which is first
            self.shop.tables["Item Price"] = list({(r["uom"] or "", r["customer"] or "", r["valid_from"]): r for r in some}.values())
            uom = rnd.choice(["Box", "Box", "Nos"])
            line = {"line_id": "r1", "item_code": "PHD-AMOX-500", "uom": uom, "conversion_factor": 10 if uom == "Box" else 1, "qty": rnd.choice([1, 2, 5])}
            for self.shop.release in ("26.12.0", "27.1.0"):
                self.shop.asked.clear()
                got = self.svc.list_prices(self.svc.shop, {"price_list": "Generic Insurer Prices"}, [dict(line)], "2026-10-23", "C1")["r1"]
                asked += len(self.shop.asked)
                takes = self.shop.line_price("", "", {"item_code": "PHD-AMOX-500", "price_list": "Generic Insurer Prices", "customer": "C1", "uom": uom, "stock_uom": "Nos",
                                                      "conversion_factor": line["conversion_factor"], "qty": line["qty"], "transaction_date": "2026-10-23"})
                self.assertEqual((got or 0) > 0, (takes or 0) > 0, (self.shop.release, line, self.shop.tables["Item Price"]))
        self.assertTrue(20 < asked < 1000, asked)

    def test_a_payer_that_starts_or_stops_paying_on_a_day_splits_the_sale_so(self):
        for rates, reason, share in (((0, 120), None, 22880), ((120, 0), "zero_on_list", 0)):
            self.shop.tables["Item Price"] = [{"item_code": c, "price_list": "Generic Insurer Prices", "uom": "Nos", "price_list_rate": r, "valid_from": day}
                                              for c in ("PHD-AMOX-500", "PHD-PARA-500") for r, day in zip(rates, ("2026-01-01", "2026-10-23"))]
            out = self.coverage()[1]
            self.assertEqual((out.get("totals", {}).get("payer_share_minor", 0), out["lines"][0]["reason"]) if out["answer"] == "cover" else (0, reason),
                             (share, reason))
            self.assertEqual(out["answer"], "cover" if share else "no_cover")

    def test_a_price_that_starts_later_lists_the_item_from_its_day(self):
        self.shop.tables["Item Price"] = [{"item_code": "PHD-AMOX-500", "price_list": "Generic Insurer Prices", "uom": "Nos",
                                           "price_list_rate": 120, "valid_from": "2026-10-24"},
                                          {"item_code": "PHD-PARA-500", "price_list": "Generic Insurer Prices", "uom": "Nos",
                                           "price_list_rate": 25}]
        self.assertEqual([self.coverage(date=day)[1]["lines"][0]["reason"] for day in ("2026-10-23", "2026-10-24")],
                         ["not_on_list", None])

    def test_two_lines_of_one_item_in_two_units_are_judged_each_on_its_own_unit(self):
        self.shop.tables["Item Price"] = [{"item_code": "PHD-AMOX-500", "price_list": "Generic Insurer Prices",
                                           "uom": "Nos", "price_list_rate": 120},
                                          {"item_code": "PHD-AMOX-500", "price_list": "Generic Insurer Prices",
                                           "uom": "Box", "price_list_rate": 0}]
        out = self.coverage(lines=[dict(LINES[0]), dict(LINES[0], line_id="r9", uom="Box", amount=1200)])[1]
        self.assertEqual([l["reason"] for l in out["lines"]], [None, "zero_on_list"])

    def test_a_sale_in_another_currency_than_the_plans_list_has_no_cover(self):
        out = self.coverage(currency="USD")[1]
        self.assertEqual((out["answer"], out["code"]), ("no_cover", "plan_currency"))

    def test_a_line_in_a_pack_unit_takes_the_stock_units_price_times_the_pack(self):
        # listed per tablet (the stock unit), sold by the box of 10: the engine prices it 10 x; it is on the list
        self.shop.tables["Item Price"] = [{"item_code": "PHD-AMOX-500", "price_list": "Generic Insurer Prices",
                                           "uom": "Nos", "price_list_rate": 12}]
        out = self.coverage(lines=[dict(LINES[0], uom="Box", conversion_factor=10, qty=1, amount=120)])[1]
        self.assertEqual((out["answer"], out["lines"][0]["reason"]), ("cover", None))
        self.shop.tables["Item Price"][0]["price_list_rate"] = 0
        self.shop.tables["Item Price"].append({"item_code": "PHD-PARA-500", "price_list": "Generic Insurer Prices",
                                               "uom": "Nos", "price_list_rate": 25})
        self.assertEqual(self.coverage(lines=[dict(LINES[0], uom="Box", conversion_factor=10, qty=1,
                                                   amount=120), LINES[1]])[1]["lines"][0]["reason"], "zero_on_list")

    def test_a_line_not_at_the_sales_precision_or_a_repeated_line_id_is_refused(self):
        self.assertEqual(self.coverage(lines=[dict(door_line(LINES[0]), amount_minor=3333.0)], total_minor=3333)[0], 400)
        self.assertEqual(self.coverage(lines=[dict(LINES[0]), dict(LINES[1], line_id="r1")])[0], 400)

    def test_a_slow_shop_answers_503_before_the_doors_five_seconds(self):
        slow = self.shop.get_list
        self.shop.get_list = lambda *a, **k: (time.sleep(0.05), slow(*a, **k))[1]
        keep, app.ANSWER_BY = app.ANSWER_BY, 0.01
        try:
            self.assertEqual(self.coverage()[0], 503)
        finally:
            app.ANSWER_BY = keep

    def test_the_item_group_is_read_from_the_shop_when_the_door_does_not_send_it(self):
        out = self.coverage()[1]       # the door sends item_group "": OTC carries 2 a unit of extra-item pay
        self.assertEqual(out["lines"][1]["patient_share_minor"], 1320)     # 4.00 + 20% of 46.00; uncovered: 5000

    def test_another_customers_member_reference_is_no_cover(self):
        out = self.coverage(member="m2")[1]
        self.assertEqual((out["answer"], out["code"]), ("no_cover", "no_member"))

    def test_a_bad_signature_an_old_one_and_a_wrong_route_secret_are_refused(self):
        body = {"contract": "payer/1", "call": "covers", "customer": "C1"}
        self.assertEqual(self.call("/icp/payer", body, "payer", secret="nope")[0], 401)
        self.assertEqual(self.call("/icp/payer", body, "payer", ts=time.time() - 3600)[0], 401)
        self.assertEqual(self.call("/icp/payer", body, "claims")[0], 401)      # another subscription's secret

    def test_a_route_whose_secret_is_not_set_refuses_every_call(self):
        self.svc = app.Service(conf(IVN_SECRET_PAYER=""), api=self.shop)
        body = {"contract": "payer/1", "call": "covers", "customer": "C1"}
        self.assertEqual(self.call("/icp/payer", body, "payer", secret="")[0], 401)   # signed with the empty secret

    def test_a_shop_that_is_down_answers_503_and_the_door_says_no_cover(self):
        self.shop.fail = True
        self.assertEqual(self.coverage()[0], 503)

    def test_a_call_that_is_not_payer_1_is_refused(self):
        self.assertEqual(self.call("/icp/payer", {"contract": "check/1"}, "payer")[0], 400)
        self.assertEqual(self.payer({"call": "coverage", "customer": "C1", "lines": []})[0], 400)

    def test_health(self):
        self.assertEqual(self.svc.handle("GET", "/health", {}, b""), (200, {"status": "ok"}))


class Allowance(Base):
    """A plan's *Monthly allowance per customer*: what the payer has already paid for this customer in the sale's calendar month,
    counted from the customer's booked sales, and the share cut to what is left. The plan here pays everything (no co-pay, no
    list), so each figure is the allowance's alone; the sale is asked on 23 October."""

    THREE = [{"line_id": "r1", "item_code": "PHD-AMOX-500", "qty": 1, "amount": 33.35}, {"line_id": "r2", "item_code": "PHD-PARA-500", "qty": 1, "amount": 7.77},
             {"line_id": "r3", "item_code": "PHD-VITC", "qty": 1, "amount": 100}]

    def setUp(self):
        super().setUp()
        self.plan = self.shop.find("PP ICP Plan", "Generic Silver")
        self.plan.update(covers="Every item", copay_percent=0, invoice_upper_limit=0, max_patient_amount=0, price_list=None, allowance=500)
        self.shop.find("PP ICP Formulary", self.plan["formulary"])["rows"] = []

    def sold(self, name, share, day="2026-10-05", **kw):
        return self.shop.book(name, [{"name": f"{name}-1", "item_code": "PHD-AMOX-500", "qty": 1, "payer_share": str(share), "patient_share": "0"}], posting_date=day, **kw)

    def gave_back(self, name, of, back, day="2026-10-06", billed=0, **kw):
        doc = self.shop.book(name, [{"name": f"{name}-1", "item_code": "PHD-AMOX-500", "qty": -1, "payer_back": str(back)}], posting_date=day, is_return=1,
                              payer_claim_ref=kw.pop("payer_claim_ref", f"GEN-INS-{of}"), **kw)
        self.shop.record_of(name, doc.get("doctype") or kw.get("doctype", "POS Invoice"))["back_billed"] = str(billed)
        return doc

    def pays(self, amount=1000, **kw):
        """(what the payer pays of a sale of ``amount``, its code). With 1,000 to pay and no rule but the allowance, what is left."""
        kw.setdefault("lines", [{"line_id": "r1", "item_code": "PHD-AMOX-500", "qty": 1, "amount": amount}])
        code, out = self.coverage(**kw)
        self.assertEqual(code, 200)
        self.assertEqual(contract_errors("coverage_answer", out), [], out) if contract else None
        if out["answer"] == "cover":
            self.assertEqual(out["totals"]["payer_share_minor"] + out["totals"]["patient_share_minor"], out["totals"]["total_minor"])
        self.said = out.get("message")
        return out.get("totals", {}).get("payer_share_minor", 0) / 100, out.get("code")

    def test_a_plan_with_no_allowance_is_unchanged_and_no_sale_is_read(self):
        self.sold("S1", 400)
        for none in (0, None, "0"):
            self.plan["allowance"] = none
            self.shop.calls.clear()
            self.assertEqual((self.pays(), self.said), ((1000.0, None), None))
            self.assertEqual({c[1] for c in self.shop.calls if c[0] == "list"} & {"POS Invoice", "Sales Invoice", app.RECORD}, set())

    def test_nothing_used_and_a_sale_below_it_is_split_by_the_plan_alone(self):
        self.assertEqual((self.pays(300), self.said), ((300.0, None), None))
        self.assertEqual((self.pays(500), self.said), ((500.0, None), None))          # exactly what is left: nothing is cut, nothing said
        self.assertEqual((self.pays(500.01), self.said), ((500.0, "allowance"), "500.00 KES left this month on Generic Silver: the customer pays the rest."))

    def test_part_left_is_spread_over_three_lines_to_the_cent(self):
        """399.99 used of 500: 100.01 left on a sale of 33.35 + 7.77 + 100.00 = 141.12. In proportion 23.634…, 5.506… and 70.868…: down to
        23.63, 5.50 and 70.86, and the two cents over to the largest parts of a cent, the third line and the second."""
        self.sold("S1", "399.99")
        out = self.coverage(lines=self.THREE)[1]
        self.assertEqual([(l["payer_share_minor"], l["patient_share_minor"]) for l in out["lines"]], [(2363, 972), (551, 226), (7087, 2913)])
        self.assertEqual(out["totals"], {"payer_share_minor": 10001, "patient_share_minor": 4111, "total_minor": 14112})
        self.assertEqual((out["code"], out["message"]), ("allowance", "100.01 KES left this month on Generic Silver: the customer pays the rest."))

    def test_used_up_and_over_it_pay_nothing_and_say_so(self):
        self.sold("S1", 500)
        words = "Generic Silver has no allowance left for this customer this month: they pay it all."
        self.assertEqual((self.pays(), self.said), ((0, "no_allowance"), words))
        self.plan["allowance"] = 300                                                # lowered in the month: what was used stays used
        self.assertEqual((self.pays(), self.said), ((0, "no_allowance"), words))
        self.plan["allowance"] = "500.01"
        self.assertEqual(self.pays(), (0.01, "allowance"))

    def test_a_return_of_this_months_sale_gives_back_and_last_months_does_not(self):
        self.sold("SEP", 200, "2026-09-30")
        self.sold("S1", 300)
        self.gave_back("R1", "S1", 120)
        self.gave_back("R2", "SEP", 200, "2026-10-02")
        self.assertEqual(self.pays(), (320.0, "allowance"))                         # 500 - (300 - 120)
        self.gave_back("R3", "S1", 180)
        self.assertEqual(self.pays()[0], 500.0)
        self.assertEqual(self.pays(date="2026-09-30")[0], 500.0)                    # September's: 200 paid, 200 given back in October

    def test_a_return_whose_share_was_billed_back_carries_no_journal_and_gives_back(self):
        self.sold("S1", 300)
        self.gave_back("R1", "S1", 300, payer_journal=None, billed=300)
        self.assertEqual(self.pays()[0], 500.0)

    def test_a_return_whose_closing_was_cancelled_gives_nothing_back(self):
        """The payer owes the sale's share again. Of 300, 100 had been billed to the customer before the return: that part stands."""
        self.sold("S1", 300)
        self.gave_back("R1", "S1", 300, payer_journal=None)
        self.assertEqual(self.pays()[0], 200.0)
        self.shop.record_of("R1")["back_billed"] = "100"
        self.assertEqual(self.pays()[0], 300.0)

    def test_a_cancelled_sale_and_a_cancelled_return_are_not_counted(self):
        """Cancelled before its day was posted, a sale keeps its journal's number on its record: the sale itself says it is cancelled."""
        self.sold("S1", 300, docstatus=2)
        self.sold("S2", 100)
        self.gave_back("R2", "S2", 100, docstatus=2)
        self.assertEqual(self.pays()[0], 400.0)
        self.sold("S3", 50, docstatus=0)
        self.assertEqual(self.pays()[0], 400.0)                                     # a draft is no sale either

    def test_a_sale_whose_days_closing_was_cancelled_is_not_counted(self):
        self.sold("S1", 300, payer_journal=None)
        self.assertEqual(self.pays()[0], 500.0)

    def test_an_invoice_made_in_desk_and_its_credit_note_count(self):
        self.sold("S1", 100)
        self.sold("SINV-1", 250, doctype="Sales Invoice")
        self.assertEqual(self.pays()[0], 150.0)
        self.gave_back("SINV-2", "SINV-1", 250, doctype="Sales Invoice")
        self.assertEqual(self.pays()[0], 400.0)

    def test_every_plan_of_the_payer_counts_and_another_payers_does_not(self):
        """Moved from Gold to Silver in the month: one allowance with that payer. Another payer's sales are its own."""
        self.sold("S1", 200, payer_plan="Generic Gold", payer_member="m9")
        self.sold("S2", 150, payer_code="UNION", payer_claim_ref="UNION-S2")
        self.assertEqual(self.pays()[0], 300.0)

    def test_a_customer_enrolled_twice_has_one_allowance_and_another_customer_their_own(self):
        self.shop.add("PP ICP Member", name="m1b", customer="C1", plan="Generic Silver", payer="GEN-INS", active=1, valid_to="2026-12-31")
        self.sold("S1", 200)
        self.sold("S2", 100, payer_member="m1b")
        self.sold("S3", 450, customer="C3")
        self.assertEqual([self.pays(member=m)[0] for m in ("m1", "m1b")], [200.0, 200.0])

    def test_the_month_is_the_sales_own_from_its_first_day_to_its_last(self):
        for day, share in (("2026-09-30", 1), ("2026-10-01", 2), ("2026-10-31", 4), ("2026-11-01", 8), ("2026-11-30", 16), ("2026-12-31", 32), ("2027-01-01", 64)):
            self.sold(f"D{day}", share, day)
        self.shop.find("PP ICP Member", "m1")["valid_to"] = None
        for day, used in (("2026-09-30", 1), ("2026-10-01", 6), ("2026-10-31", 6), ("2026-11-01", 24), ("2026-12-01", 32), ("2027-01-31", 64), ("2027-02-28", 0)):
            self.assertEqual(self.pays(date=day)[0], 500.0 - used, day)

    def test_the_lowest_of_the_plans_rules_the_rounded_total_and_what_is_left(self):
        self.sold("S1", 300)                                                        # 200 left
        for more, amount, rounding, share, code in (({"invoice_upper_limit": 150}, 1000, 0, 150.0, None), ({"invoice_upper_limit": 250}, 1000, 0, 200.0, "allowance"),
                                                    ({"copay_percent": 20}, 240, 0, 192.0, None), ({"copay_percent": 20}, 260, 0, 200.0, "allowance"),
                                                    ({"copay_percent": 20, "max_patient_amount": 10}, 260, 0, 200.0, "allowance"),      # what is past it is no co-pay
                                                    ({}, 200.03, -3, 200.0, None), ({}, 199.99, -4, 199.95, None)):
            keep = dict(self.plan)
            self.plan.update(more)
            self.assertEqual(self.pays(amount, rounding_minor=rounding), (share, code), (more, amount))
            self.plan.clear()
            self.plan.update(keep)

    def test_a_line_the_plan_does_not_cover_stays_the_customers_when_the_share_is_cut(self):
        self.plan.update(covers="Formulary items")
        self.shop.find("PP ICP Formulary", self.plan["formulary"])["rows"] = [{"item_code": "PHD-AMOX-500", "covered": 1}]
        self.sold("S1", 480)
        out = self.coverage(lines=self.THREE)[1]
        self.assertEqual([(l["covered"], l["payer_share_minor"], l["patient_share_minor"]) for l in out["lines"]], [(True, 2000, 1335), (False, 0, 777), (False, 0, 10000)])

    def test_a_part_of_a_minor_unit_left_is_taken_down(self):
        for left, exp, pays in (("0.019", 2, 1), ("0.009", 2, 0), ("10.9", 0, 10), ("0.0019", 3, 1)):
            self.plan["allowance"] = left
            out = self.coverage(currency_exponent=exp, lines=[dict(door_line(self.THREE[0]), amount_minor=3335, rate_minor=3335)])[1]
            self.assertEqual((out["answer"], out.get("totals", {}).get("payer_share_minor", 0)), ("cover" if pays else "no_cover", pays), left)
        self.assertEqual(out["message"], "0.001 KES left this month on Generic Silver: the customer pays the rest.")

    def test_a_record_that_names_another_sale_is_not_this_sales(self):
        """An invoice amended in Desk carries the cancelled one's record until it is asked again."""
        self.sold("SINV-1", 300, doctype="Sales Invoice", docstatus=2)
        self.shop.add("Sales Invoice", **dict(self.shop.find("Sales Invoice", "SINV-1"), name="SINV-1-1", docstatus=1))
        self.shop.add("POS Invoice", **dict(self.shop.find("Sales Invoice", "SINV-1"), docstatus=1))      # one number in both record types
        self.assertEqual(self.pays()[0], 500.0)

    def test_nothing_is_paid_on_a_count_that_could_not_be_read(self):
        self.sold("S1", 300)
        read, whole = self.shop.get_list, self.shop.tables[app.RECORD]
        self.shop.tables[app.RECORD] = []                                           # a sale whose record does not come back
        self.assertEqual(self.coverage()[0], 503)
        self.shop.tables[app.RECORD] = whole
        for dt, field in (("PP ICP Plan", "allowance"), ("POS Invoice", "posting_date"), ("Sales Invoice", "posting_date"), (app.RECORD, "sale")):
            for why in ("TimeoutError: timed out", "the shop answered 417", "the shop answered 403", "the shop answered 500"):
                def down(url, key, doctype, fields, *a, **k):
                    if doctype == dt and field in fields:
                        raise app.ShopUnreadable(why)
                    return read(url, key, doctype, fields, *a, **k)
                self.shop.get_list = down
                self.assertEqual(self.coverage()[0], 503, (dt, why))
        self.shop.get_list = lambda url, key, doctype, fields, *a, **k: [] if "allowance" in fields else read(url, key, doctype, fields, *a, **k)
        self.assertEqual(self.coverage()[0], 503)                                   # the plan's row itself did not come
        self.shop.get_list = read
        self.assertEqual(self.pays()[0], 200.0)

    def test_a_slow_count_answers_503_before_the_doors_five_seconds(self):
        self.sold("S1", 300)
        read, clock, real = self.shop.get_list, [0.0], app.time.monotonic
        app.time.monotonic = lambda: clock[0]
        self.addCleanup(setattr, app.time, "monotonic", real)

        def slow(url, key, doctype, fields, *a, **k):
            clock[0] += 4.1 * (doctype == "POS Invoice")
            return read(url, key, doctype, fields, *a, **k)
        self.shop.get_list = slow
        self.assertEqual(self.coverage()[0], 503)
        self.shop.get_list = read                   # beside the split's reads, by the call's own time
        with self.assertRaises(app.ShopUnreadable):
            self.svc.left(self.svc.shop, self.plan, "C1", "2026-10-23", clock[0] - 4.1)

    def test_a_store_that_has_not_taken_the_update_keeps_its_payer(self):
        """It has no such field, and says so by a refusal of its own kind. A plan that comes without the field is another thing: its
        level was raised, and nothing is paid on a limit that cannot be read."""
        self.sold("S1", 400)
        read = self.shop.get_list

        def refuses(url, key, doctype, fields, *a, **k):
            if "allowance" in fields:
                raise app.NoSuchField("the shop answered 417")
            return read(url, key, doctype, fields, *a, **k)

        def leaves_out(url, key, doctype, fields, *a, **k):
            return [{k_: v for k_, v in r.items() if k_ != "allowance"} for r in read(url, key, doctype, fields, *a, **k)]
        self.shop.get_list = refuses
        self.assertEqual((self.pays(), self.said), ((1000.0, None), None))
        self.shop.get_list = leaves_out
        self.assertEqual(self.coverage()[0], 503)

    def test_the_stores_refusal_of_a_read_reaches_the_service_as_a_missing_field(self):
        """Through the real reader: a store that has not taken the update keeps its payer; a refused bill-back keeps its words."""
        import urllib.error
        import urllib.request
        kinds = ["DataError", "PermissionError"]

        class Opener:
            def open(self, req, timeout=None):
                raise urllib.error.HTTPError(req.full_url, 417, "E", {}, io.BytesIO(json.dumps({"exc_type": kinds[0]}).encode()))
        self.addCleanup(setattr, urllib.request, "build_opener", urllib.request.build_opener)
        urllib.request.build_opener = lambda *a: Opener()
        svc = app.Service(conf())
        self.assertEqual(svc.allowance(svc.shop, {"name": "P"}), 0)
        kinds.pop(0)
        with self.assertRaises(app.ShopUnreadable) as e:
            svc.allowance(svc.shop, {"name": "P"})
        self.assertNotIsInstance(e.exception, app.NoSuchField)

    def test_a_field_the_store_does_not_have_is_told_by_its_kind_not_its_words(self):
        def got(body):
            err = app.urllib.error.HTTPError("https://shop.example", 417, "", {}, io.BytesIO(body))
            return type(app._refused_read(err)), str(app._refused_read(app.urllib.error.HTTPError("https://shop.example", 417, "", {}, io.BytesIO(body))))
        arabic = json.dumps({"exc_type": "DataError", "_server_messages": "[\"الحقل غير مسموح به في الاستعلام: allowance\"]"}).encode()
        self.assertEqual(got(arabic), (app.NoSuchField, "the shop answered 417"))
        for other in (b'{"exc_type": "ValidationError", "exception": "Field not permitted in query: allowance"}', b"", b"[]", b"<html>", b'{"exc_type": null}'):
            self.assertEqual(got(other), (app.ShopUnreadable, "the shop answered 417"), other)

    def test_what_the_count_reads_is_numbers_dates_and_amounts(self):
        self.sold("S1", 300, contact_mobile="0700 000 001")
        self.pays()
        self.assertEqual({k for d, r in self.shop.sent if d == "POS Invoice" for k in r}, {"name", "posting_date", "is_return", app.LINK})
        self.assertEqual({k for d, r in self.shop.sent if d == app.RECORD for k in r}, {"name", "sale_doctype", "sale", "payer_code", "claim_ref", "payer_share", "back", "back_billed", "journal"})
        self.assertEqual({k for d, r in self.shop.sent if d == "PP ICP Member" for k in r}, {*app.COVER_FIELDS})   # no policy, card or member number at the press
        mine = [c[2] for c in self.shop.calls if c[0] == "list" and c[1] == "Sales Invoice"]
        self.assertEqual(mine, [[["customer", "=", "C1"], ["docstatus", "=", 1], ["posting_date", ">=", "2026-10-01"], [app.LINK, "is", "set"]]])

    def test_a_month_of_many_sales_reads_their_records_in_lists_that_fit_an_address(self):
        for i in range(400):
            self.sold(f"WLD-26-{i:06d}", "1.25")
        self.assertEqual(self.pays(100, date="2026-10-31"), (0, "no_allowance"))    # 400 x 1.25 = 500
        self.assertGreater(len([c for c in self.shop.calls if c[0] == "list" and c[1] == app.RECORD]), 1)

    def test_a_long_plan_name_is_cut_and_never_the_figure(self):
        self.plan.update(title="Monthly meals for the staff of " + "the head office " * 7, allowance="123456.78")
        self.assertEqual(self.pays(200000)[0], 123456.78)
        self.assertEqual(len(self.said), 140)
        self.assertTrue(self.said.startswith("123456.78 KES left this month on Monthly meals") and self.said.endswith("…: the customer pays the rest."), self.said)
        self.plan["allowance"] = "0.001"
        self.pays()
        self.assertTrue(self.said.endswith("… has no allowance left for this customer this month: they pay it all.") and len(self.said) == 140, self.said)

    def test_random_months_never_pass_the_allowance_and_every_split_adds_up(self):
        """Two hundred months of one customer: each sale asked, booked as answered, some returned in part or whole, some cancelled. What
        the payer owes for the month's standing sales, less their returns, never passes the allowance, and nothing is held back that is left."""
        import random
        rnd = random.Random(101)
        for n in range(200):
            self.setUp()
            self.plan.update(allowance=rnd.choice([50, 120.55, 300]), copay_percent=rnd.choice([0, 20, 33]))
            most, stands = Decimal(str(self.plan["allowance"])), {}
            for i in range(rnd.randint(2, 9)):
                lines = [{"line_id": f"r{j}", "item_code": "PHD-AMOX-500", "qty": 1, "amount": rnd.randint(1, 9000) / 100} for j in range(rnd.randint(1, 4))]
                out = self.coverage(lines=lines, sale_ref=f"{n}-{i}")[1]
                total, used = sum(Decimal(str(l["amount"])) for l in lines), sum(stands.values())
                self.assertEqual(out["answer"], "cover" if used < most else "no_cover", (n, i))
                if out["answer"] == "cover":
                    share = Decimal(out["totals"]["payer_share_minor"]) / 100
                    self.assertEqual(sum(l["payer_share_minor"] for l in out["lines"]), out["totals"]["payer_share_minor"])
                    self.assertEqual(out["totals"]["total_minor"], int(total * 100))
                    rule = total - (total * self.plan["copay_percent"] / 100)
                    self.assertAlmostEqual(share, min(rule, most - used), delta=Decimal("0.005"))
                    self.sold(f"S{i}", share)
                    stands[f"S{i}"] = share
                    self.assertLessEqual(sum(stands.values()), most)
                if stands and rnd.random() < 0.4:
                    of = rnd.choice(sorted(stands))
                    if rnd.random() < 0.3 and not any(r["name"].startswith(f"R-{of}") for r in self.shop.rows("POS Invoice")):
                        self.shop.find("POS Invoice", of)["docstatus"] = 2
                        stands.pop(of)
                    else:
                        back = (stands[of] * rnd.choice([1, 2, 4]) / 4).quantize(Decimal("0.01"))
                        self.gave_back(f"R-{of}-{i}", of, back)
                        stands[of] -= back


SCHEMA = contract._schema("payer") if contract else None


def contract_errors(kind, answer):
    """What the payer door's own contract (the kit's copy, equal to the POS app's) finds wrong with an answer."""
    if contract is None:
        raise unittest.SkipTest("the contracts folder is missing from this copy of the kit")
    return contract._errors(SCHEMA["$defs"][kind], answer, SCHEMA)


copay_keys = {"copay_percent", "copay_order", "buy_units", "free_units", "patient_units", "patient_days"}


class Program(Base):
    """A plan's patient program: after 2 packs bought, 1 free, counted from the customer's own booked sales. Each sale is asked of the
    service, then booked as the till books it: on the payer with the answer it gave, or as an ordinary sale when it pays nothing."""

    PACK = "PHD-AMOX-500"

    def setUp(self):
        super().setUp()
        self.plan = self.shop.find("PP ICP Plan", "Generic Silver")
        self.plan.update(covers="Every item", copay_percent=100, invoice_upper_limit=0, max_patient_amount=0, price_list=None, copay_order="After the discount",
                         buy_units=2, free_units=1, patient_units=0, patient_days=0)
        self.shop.find("PP ICP Formulary", self.plan["formulary"])["rows"] = []
        self.shop.find("PP ICP Member", "m1")["creation"] = "2026-01-01 09:00:00"
        self.n = 0

    def ask(self, *lines, day="2026-10-23", **kw):
        """Each line (item, units, conversion factor) at 100.00 a unit: the door's answer."""
        code, out = self.coverage(date=day, price_list="", lines=[
            {"line_id": f"L{i}", "item_code": c, "qty": q / cf, "conversion_factor": cf, "amount": q * 100} for i, (c, q, cf) in enumerate(lines, 1)], **kw)
        self.assertEqual(code, 200, out)
        self.assertEqual(contract_errors("coverage_answer", out), [], out) if contract else None
        return out

    def ring(self, *lines, day="2026-10-23", payer=True, doctype="POS Invoice", **kw):
        """Ask (``payer``), then book. (the sale's name, what the customer paid)."""
        lines = [l if isinstance(l, tuple) else (self.PACK, l, 1) for l in lines]
        out = self.ask(*lines, day=day) if payer else {"answer": "no_cover"}
        self.n += 1
        name, said = f"S{self.n}", {l["line_id"]: l for l in out.get("lines", [])}
        items = [{"name": f"{name}-{i}", "item_code": c, "qty": q / cf, "conversion_factor": cf, "uom": "Nos", "amount": q * 100,
                  "payer_share": said.get(f"L{i}", {}).get("payer_share_minor", 0) / 100, "patient_share": said.get(f"L{i}", {}).get("patient_share_minor", 0) / 100,
                  "payer_covered_qty": said.get(f"L{i}", {}).get("covered_qty")} for i, (c, q, cf) in enumerate(lines, 1)]
        if out["answer"] == "cover":
            self.shop.book(name, items, doctype=doctype, posting_date=day, **kw)
            self.shop.record_of(name, doctype)["answer"] = json.dumps(out)
        else:
            self.shop.add(doctype, name=name, docstatus=1, customer="C1", posting_date=day, is_return=0, **{app.LINK: None},
                          items=[{"idx": i, **{k: v for k, v in it.items() if "pay" not in k and k != "patient_share"}} for i, it in enumerate(items, 1)], **kw)
        return name, sum(q for _, q, _ in lines) * 100 - out.get("totals", {}).get("payer_share_minor", 0) / 100

    def back(self, sale, units, line=1, day="2026-10-23", doctype="POS Invoice"):
        self.n += 1
        doc = self.shop.find(doctype, sale)
        row = doc["items"][line - 1]
        self.shop.add(doctype, name=f"R{self.n}", docstatus=1, customer="C1", posting_date=day, is_return=1, **{app.LINK: doc.get(app.LINK) and "PR-of-the-return"},
                      items=[{"idx": 1, "name": f"R{self.n}-1", "item_code": row["item_code"], "qty": -units, "conversion_factor": 1, "amount": -units * 100,
                              "sales_invoice_item" if doctype == "Sales Invoice" else "pos_invoice_item": row["name"]}])
        if doc.get(app.LINK):
            self.shop.add(app.RECORD, name="PR-of-the-return", sale_doctype=doctype, sale=f"R{self.n}", plan="Generic Silver", journal="J", answer=None)

    def held(self, item=PACK, day="2026-10-23", days=0):
        h = self.svc.held(self.svc.shop, "Generic Silver", "C1", {item}, day, days)[item]
        return tuple(int(h[k]) if h[k] == int(h[k]) else h[k] for k in ("bought", "free", "used"))

    def test_the_third_purchase_is_free_and_the_customer_paid_the_first_two(self):
        self.assertEqual([self.ring(1)[1] for _ in range(7)], [100, 100, 0, 100, 100, 0, 100])
        self.assertEqual(self.held(), (5, 2, 2))

    def test_a_pack_bought_without_the_payer_counts_and_one_on_another_plan_does_not(self):
        self.ring(1, payer=False)
        self.ring(1, payer=False, doctype="Sales Invoice")
        self.assertEqual(self.held(), (2, 0, 0))
        self.shop.book("other", [{"name": "o1", "item_code": self.PACK, "qty": 2, "amount": 200, "payer_share": "160"}], payer_plan="Generic Gold")
        self.shop.record_of("other")["answer"] = '{"another": "plan"}'
        self.shop.sent.clear()
        self.assertEqual(self.held(), (2, 0, 0))
        self.assertNotIn("another", json.dumps(self.shop.sent))                 # its answer never left the store
        self.assertEqual(self.ask((self.PACK, 1, 1))["totals"]["payer_share_minor"], 10000)

    def test_a_till_sales_own_posting_is_not_a_second_purchase(self):
        self.ring(1, payer=False)
        row = {"idx": 1, "item_code": self.PACK, "qty": 1, "conversion_factor": 1, "amount": 100}
        self.shop.add("Sales Invoice", name="posted", docstatus=1, customer="C1", posting_date="2026-10-23", is_consolidated=1, items=[dict(row, name="p1")])
        self.assertEqual(self.held(), (1, 0, 0))

    def test_an_order_counts_when_it_is_delivered_once(self):
        """As the site books one: the order, a delivery for each visit, and an invoice posted from each delivery. The return of a delivered
        pack names the order's line."""
        def doc(doctype, name, qty, mode=None, was=None, of=None, order=None, **kw):
            item = {"idx": 1, "name": f"{name}-1", "item_code": self.PACK, "qty": qty, "conversion_factor": 1, "amount": qty * 100, "sales_order": order,
                    "transaction_mode": mode, "custom_original_transaction_mode": was, "pos_invoice_item": of}
            self.shop.add(doctype, name=name, docstatus=1, customer="C1", posting_date="2026-10-23", items=[item], **kw)
        doc("POS Invoice", "ORD", 3, "Order", custom_sale_order_reference_number="SO-1")
        doc("POS Invoice", "QUO", 5, "Quotation")
        self.assertEqual(self.held(), (0, 0, 0))
        doc("POS Invoice", "DLV", 1, "Delivery", "Order", "ORD-1")
        doc("Sales Invoice", "POSTED", 1, order="SO-1")
        self.assertEqual(self.held(), (1, 0, 0))
        doc("POS Invoice", "DLV2", 2, "Delivery", "Order", "ORD-1")
        self.assertEqual(self.held(), (3, 0, 0))
        doc("POS Invoice", "BACK", -1, "Sale Return", None, "ORD-1")
        self.assertEqual(self.held(), (2, 0, 0))
        doc("POS Invoice", "PAID", 1, "FulFillment")                             # paid today, collected tomorrow
        doc("POS Invoice", "HAND", 1, "Delivery", "FulFillment", "PAID-1")
        self.assertEqual(self.held(), (3, 0, 0))
        doc("Sales Invoice", "DESK", 1, order="SO-9")                            # an order taken in Desk, invoiced there
        self.assertEqual(self.held(), (4, 0, 0))

    def test_a_cancelled_sale_a_gift_and_another_customers_do_not_count(self):
        for more in ({"docstatus": 2}, {"docstatus": 0}, {"customer": "C2"}):
            self.shop.add("POS Invoice", **dict({"name": f"x{more}", "docstatus": 1, "customer": "C1", "posting_date": "2026-10-23",
                                                 "items": [{"idx": 1, "name": f"x1{more}", "item_code": self.PACK, "qty": 5, "amount": 500}]}, **more))
        self.shop.add("POS Invoice", name="gift", docstatus=1, customer="C1", posting_date="2026-10-23", items=[{"idx": 1, "name": "g1", "item_code": self.PACK, "qty": 1, "amount": 0}])
        self.assertEqual(self.held(), (0, 0, 0))

    def test_the_count_starts_when_the_customer_joined_and_a_renewal_goes_on(self):
        self.ring(1, day="2025-12-30", payer=False)
        self.ring(1, day="2026-02-01", payer=False)
        self.assertEqual(self.held(), (1, 0, 0))
        m = self.shop.find("PP ICP Member", "m1")
        m["valid_from"] = None                                                  # no day typed: the day they were enrolled
        self.assertEqual(self.held(), (1, 0, 0))
        m["valid_from"], m["creation"] = "2026-06-01", "2026-05-30 09:00:00"
        self.assertEqual(self.held(), (0, 0, 0))
        self.shop.add("PP ICP Member", name="m0", customer="C1", plan="Generic Silver", active=0, valid_from="2026-01-01", valid_to="2026-05-31", creation="2026-01-01 09:00:00")
        self.assertEqual(self.held(), (1, 0, 0))

    def test_what_comes_back_is_to_buy_or_to_be_given_again(self):
        first, _ = self.ring(1)
        self.ring(1)
        third, paid = self.ring(1)
        self.assertEqual((paid, self.held()), (0, (2, 1, 1)))
        self.back(third, 1)                                                     # the free one: owed again
        self.assertEqual((self.held(), self.ring(1)[1]), ((2, 0, 0), 0))
        self.back(first, 1)                                                     # one of the two bought: one free for one bought, so two more to buy before the next
        self.assertEqual(self.held(), (1, 1, 1))
        self.assertEqual([self.ring(1)[1] for _ in range(4)], [100, 100, 100, 0])

    def test_part_of_a_line_that_comes_back_is_whole_units(self):
        sale, paid = self.ring(3)
        self.assertEqual((paid, self.held()), (200, (2, 1, 1)))
        for n, held in ((1, (1, 1, 1)), (1, (1, 0, 0)), (1, (0, 0, 0))):
            self.back(sale, n)
            self.assertEqual(self.held(), held)

    def test_a_return_without_its_receipt_is_a_unit_bought_less(self):
        self.ring(2, payer=False)
        self.shop.add("POS Invoice", name="blind", docstatus=1, customer="C1", posting_date="2026-10-23", is_return=1,
                      items=[{"idx": 1, "name": "b1", "item_code": self.PACK, "qty": -1, "conversion_factor": 1, "amount": -100}])
        self.assertEqual(self.held(), (1, 0, 0))
        self.shop.add("POS Invoice", name="old", docstatus=1, customer="C1", posting_date="2025-12-30", is_return=1,
                      items=[{"idx": 1, "name": "b2", "item_code": self.PACK, "qty": -1, "conversion_factor": 1, "amount": -100}])
        self.assertEqual(self.held(), (1, 0, 0))                                # from before the customer joined

    def test_an_invoice_made_in_desk_and_its_credit_note(self):
        sale, _ = self.ring(2, payer=False, doctype="Sales Invoice")
        self.back(sale, 1, doctype="Sales Invoice")
        self.assertEqual(self.held(), (1, 0, 0))

    def test_terms_changed_since_never_count_a_free_pack_again(self):
        for _ in range(3):
            self.ring(1)
        self.plan.update(buy_units=1)                                           # 2 bought, 1 had free: one more is owed now
        self.assertEqual([self.ring(1)[1] for _ in range(3)], [0, 100, 0])

    def test_a_box_counts_its_packs_and_two_lines_count_on(self):
        self.assertEqual(self.ring((self.PACK, 6, 3))[1], 400)
        self.assertEqual(self.held(), (4, 2, 2))
        self.assertEqual(self.ring((self.PACK, 1, 1), ("PHD-PARA-500", 1, 1), (self.PACK, 2, 1))[1], 300)
        self.assertEqual((self.held(), self.held("PHD-PARA-500")), ((6, 3, 3), (1, 0, 0)))

    def test_the_most_units_of_a_customer_in_so_many_days(self):
        self.plan.update(copay_percent=20, buy_units=0, free_units=0, patient_units=9, patient_days=30)
        self.ring(2, day="2026-09-23")                                          # 30 days before: out of the last 30
        self.ring(2, day="2026-09-24")
        self.plan["patient_units"] = 3
        self.assertEqual((self.held(days=30)[2], self.held()[2]), (2, 4))
        out = self.ask((self.PACK, 2, 1))
        self.assertEqual((out["totals"]["payer_share_minor"], out["lines"][0]["covered_qty"], out["lines"][0]["reason"]), (8000, 1, "over_limit"))
        self.ring(2)
        self.assertEqual(self.ask((self.PACK, 1, 1))["message"], "Generic Silver covers 3 of PHD-AMOX-500 for one customer in 30 days: the customer pays the rest.")
        self.plan.update(patient_days=0)
        self.assertEqual(self.ask((self.PACK, 1, 1))["answer"], "no_cover")

    def test_a_sale_whose_day_closing_was_cancelled_is_not_counted(self):
        self.ring(1), self.ring(1)
        third, _ = self.ring(1)
        self.shop.record_of(third)[app.DOOR["journal"]] = None
        self.assertEqual(self.held(), (2, 0, 0))

    def test_a_plan_with_no_program_reads_no_sale_and_a_store_not_updated_keeps_its_payer(self):
        self.plan.update(copay_percent=20, buy_units=0)                         # one number of the two is no program
        self.shop.calls.clear()
        self.assertEqual(self.ask((self.PACK, 1, 1))["totals"]["payer_share_minor"], 8000)
        self.assertFalse([c for c in self.shop.calls if c[1] in ("POS Invoice", "Sales Invoice")])
        read, new = self.shop.get_list, {"buy_units", "no_copay", "units"}

        def older(url, key, doctype, fields, *a, **k):
            if {f.split(" as ")[0].split(".")[-1] for f in fields} & new:
                raise app.NoSuchField("the shop answered 417")
            return read(url, key, doctype, fields, *a, **k)
        self.shop.get_list = older
        self.assertEqual(self.ask((self.PACK, 1, 1))["totals"]["payer_share_minor"], 8000)

    def test_a_count_that_cannot_be_read_is_no_answer(self):
        self.ring(1), self.ring(1), self.ring(1)
        read = self.shop.get_list
        for dt, field in (("PP ICP Plan", "buy_units"), ("PP ICP Member", "creation"), ("POS Invoice", "posting_date"), ("Sales Invoice", "posting_date"), (app.RECORD, "answer")):
            def broken(url, key, doctype, fields, *a, dt=dt, field=field, **k):
                if doctype == dt and field in fields:
                    raise app.ShopUnreadable("TimeoutError: timed out")
                return read(url, key, doctype, fields, *a, **k)
            self.shop.get_list = broken
            code, _ = self.coverage(price_list="", lines=[{"line_id": "L1", "item_code": self.PACK, "qty": 1, "amount": 100}])
            self.assertEqual(code, 503, (dt, field))
        self.shop.get_list = read
        self.shop.rows(app.RECORD).clear()                                      # a record that did not come: never part of the count
        self.assertEqual(self.coverage(price_list="", lines=[{"line_id": "L1", "item_code": self.PACK, "qty": 1, "amount": 100}])[0], 503)

    def test_random_histories_give_what_a_card_of_stamps_gives(self):
        """By hand: a card a customer, each unit bought or free; every return brings a whole line back."""
        import random
        rnd = random.Random(9)
        for _ in range(25):
            buy, gift = rnd.choice(((1, 1), (2, 1), (3, 2)))
            self.shop.tables["POS Invoice"], self.shop.tables[app.RECORD] = [], []
            self.plan.update(buy_units=buy, free_units=gift)
            bought = free = 0
            sold = []
            for _ in range(14):
                if sold and rnd.random() < .25:
                    name, q, f = sold.pop(rnd.randrange(len(sold)))
                    self.back(name, q)
                    bought, free = bought - (q - f), free - f
                    continue
                q, f, pays = rnd.randint(1, 4), 0, rnd.random() < .8
                for _ in range(q):
                    if pays and free < bought // buy * gift:
                        free, f = free + 1, f + 1
                    else:
                        bought += 1
                name, paid = self.ring(q, payer=pays)
                self.assertEqual(paid, (q - f) * 100)
                sold.append((name, q, f))
            self.assertEqual(self.held()[:2], (bought, free))

    def test_the_claim_and_the_sponsors_report_have_the_free_units(self):
        self.plan["copay_percent"] = 20
        for q in (2, 1, 3):
            self.ring(q)
        self.assertEqual(self.call("/icp/press/claims", press("PP ICP Payer", "GEN-INS"), "claims")[0], 200)
        claims = self.shop.rows("PP ICP Claim")
        self.assertEqual([[(float(l["units"]), float(l["free_units"]), float(l["payer_share"])) for l in c["lines"]] for c in claims], [[(2, 0, 160)], [(1, 1, 100)], [(3, 1, 260)]])
        code, out = self.call("/icp/press/report", press("PP ICP Plan", "Generic Silver"), "report")
        self.assertEqual(code, 200)
        self.assertIn("is made: 12 months of Generic Silver.", out["message"]["body"])
        (rep,) = self.shop.rows("PP ICP Sponsor Report")
        lines = rep["csv"].splitlines()
        self.assertEqual((len(lines), lines[1], lines[-1]), (13, "2025-11,0,0,0,0.00", "2026-10,1,6,2,520.00"))
        self.assertEqual([f["file_name"] for f in self.shop.rows("File")], [f"{rep['name']}.csv"])
        self.assertNotIn("C1", rep["csv"])
        self.plan["name_patients"] = 1
        self.call("/icp/press/report", press("PP ICP Plan", "Generic Silver"), "report")
        rep, files = self.shop.rows("PP ICP Sponsor Report")[-1], self.shop.rows("File")[1:]
        self.assertEqual([f["file_name"] for f in files], [f"{rep['name']}.csv", f"{rep['name']}-patients.csv"])
        self.assertNotIn("C1", rep["csv"])
        self.assertEqual(files[1]["content"].splitlines()[1:], ["2026-10,C1,GEN-000123,6,2,520.00"])

    def test_a_server_updated_before_its_store_still_starts(self):
        """One shop on its own server: with no secret for the newest button yet, only that button is refused."""
        env = {k: v for k, v in conf(PORT="0").items() if k != "IVN_SECRET_REPORT"}
        with unittest.mock.patch.dict(os.environ, env, clear=True), unittest.mock.patch.object(app, "make_server", side_effect=RuntimeError("started")), \
                unittest.mock.patch.object(sys, "argv", ["app.py"]):
            self.assertRaisesRegex(RuntimeError, "started", app.main)
            del os.environ["IVN_SECRET_PAYER"]
            self.assertRaises(SystemExit, app.main)

    def test_the_sample_program_from_the_first_pack_to_the_report(self):
        """The data set's own terms (2 bought, 1 free, the patient pays 100%, at most 4 free in 365 days): sales, claims, a return, the report."""
        import dataset
        terms = dataset.load("datasets/patient_program.json")["plans"][0]
        self.plan.update({k: v for k, v in terms.items() if k in copay_keys})
        self.assertEqual([self.ring(1)[1] for _ in range(6)], [100, 100, 0, 100, 100, 0])
        self.assertEqual(self.ring(9)[1], 700)                                  # 3 more are owed, 2 are left of the 4
        self.call("/icp/press/claims", press("PP ICP Payer", "GEN-INS"), "claims")
        report = lambda: (self.call("/icp/press/report", press("PP ICP Plan", "Generic Silver"), "report"), self.shop.rows("PP ICP Sponsor Report")[-1]["csv"].splitlines()[-1])[1]  # noqa: E731
        self.assertEqual(report(), "2026-10,1,4,4,400.00")
        self.shop.book("RET", [{"name": "RET-1", "item_code": self.PACK, "qty": -1, "payer_back": "100", "pos_invoice_item": "S3-1"}], is_return=1, payer_claim_ref="GEN-INS-S3")
        self.call("/icp/press/claims", press("PP ICP Payer", "GEN-INS"), "claims")
        self.assertEqual(report(), "2026-10,1,3,3,300.00")
        self.shop.find("PP ICP Claim", "GEN-INS-S6")["status"] = "Rejected"
        self.assertEqual(report(), "2026-10,1,2,2,200.00")

    def test_the_report_says_when_there_is_nothing_and_when_the_file_was_refused(self):
        said = lambda: self.call("/icp/press/report", press("PP ICP Plan", "Generic Silver"), "report")[1]["message"]["body"]  # noqa: E731
        self.assertEqual(said(), "No claim of Generic Silver in the last 12 months. Press Build claims first.")
        self.ring(3)
        self.call("/icp/press/claims", press("PP ICP Payer", "GEN-INS"), "claims")
        insert = self.shop.insert
        self.shop.insert = lambda u, k, dt, doc: (_ for _ in ()).throw(app.ShopUnreadable("417")) if dt == "File" else insert(u, k, dt, doc)
        self.assertIn("Copy its file from The report (CSV).", said())


class LostRight(Base):
    """*Read* on Item taken away from the app's role: the site answers 200, the items' names, and no error."""

    def test_a_list_without_a_field_that_was_asked_for_is_a_right_lost(self):
        names = {"data": [{"name": "A", "item_group": "G"}]}
        with unittest.mock.patch.object(app.ShopApi, "_call", return_value=names):
            self.assertEqual(app.ShopApi().get_list("u", "k", "Item", ["name", "item_group"]), names["data"])
            with self.assertRaises(app.KeyRefused):
                app.ShopApi().get_list("u", "k", "Item", ["name", "stock_uom"])

    def test_a_sale_is_not_split_without_the_items_units(self):
        real = self.shop.get_list

        def lost(url, key, doctype, fields, *a, **k):
            got = real(url, key, doctype, fields, *a, **k)
            if doctype != "Item":
                return got
            with unittest.mock.patch.object(app.ShopApi, "_call", return_value={"data": [{f: r[f] for f in ("name", "item_group") if f in r} for r in got]}):
                return app.ShopApi().get_list(url, key, doctype, fields)
        box = [dict(LINES[0], uom="Box", conversion_factor=10, qty=1)]
        self.assertEqual(self.coverage(lines=box)[1]["answer"], "cover")
        self.shop.get_list = lost
        self.assertEqual(self.coverage(lines=box)[0], 503)          # the till then says that the payer cannot be reached


class Door(Base):
    """Every answer this service gives the door is one the door's contract takes, and its arithmetic the door's."""

    def test_every_answer_is_one_the_doors_contract_takes(self):
        answers = [self.payer({"call": "covers", "customer": "C1", "date": "2026-10-23", "store": "S",
                               "pos_profile": "PHD", "operator": "o"})[1],
                   self.payer({"call": "covers", "customer": "C2", "date": "2026-10-23", "store": "S",
                               "pos_profile": "PHD", "operator": "o"})[1]]
        for a in answers:
            self.assertEqual(contract_errors("covers_answer", a), [], a)
        vitc = {"line_id": "r3", "item_code": "PHD-VITC", "qty": 1, "amount": 30}
        asks = ({}, {"lines": LINES + [vitc]}, {"lines": [vitc]}, {"currency": "USD"}, {"member": "m2"})
        for kw in asks:
            out = self.coverage(**kw)[1]
            self.assertEqual(contract_errors("coverage_answer", out), [], (kw, out))
        self.assertEqual([self.coverage(**kw)[1]["answer"] for kw in asks],
                         ["cover", "cover", "no_cover", "no_cover", "no_cover"])

    def test_a_cover_answers_each_line_once_its_shares_adding_up_to_the_line(self):
        ask = self.coverage()[1]
        sent = {l["line_id"]: door_line(l) for l in LINES}
        for l in ask["lines"]:
            self.assertEqual(l["payer_share_minor"] + l["patient_share_minor"], sent[l["line_id"]]["amount_minor"])
        self.assertEqual(sorted(l["line_id"] for l in ask["lines"]), sorted(sent))

    def test_a_pack_lines_covered_quantity_is_in_the_lines_own_unit(self):
        self.shop.tables["Item Price"] = [{"item_code": "PHD-AMOX-500", "price_list": "Generic Insurer Prices",
                                           "uom": "Nos", "price_list_rate": 12}]
        out = self.coverage(lines=[dict(LINES[0], uom="Box", conversion_factor=10, qty=1, amount=120)])[1]
        self.assertEqual((out["answer"], out["lines"][0]["covered_qty"]), ("cover", 1.0))   # 10 tablets: 1 box

    def test_the_payers_share_never_passes_the_rounded_total(self):
        plan = self.shop.find("PP ICP Plan", "Generic Silver")
        plan.update(copay_percent=0, invoice_upper_limit=0)
        self.shop.find("PP ICP Formulary", plan["formulary"])["rows"] = [{"item_group": "Prescription Medicines",
                                                                         "covered": 1}]
        line = [dict(LINES[0], amount=240.03)]
        full = self.coverage(lines=line)[1]
        self.assertEqual(full["totals"]["patient_share_minor"], 0)
        down = self.coverage(lines=line, rounding_minor=-3)[1]                  # the till rounds 240.03 to 240.00
        self.assertEqual((down["totals"]["payer_share_minor"], down["totals"]["patient_share_minor"]), (24000, 3))

    def test_a_tax_excluded_sales_discount_is_read_with_its_tax(self):
        plan = self.shop.find("PP ICP Plan", "Generic Silver")
        plan.update(copay_percent=20, copay_order="Before the discount", invoice_upper_limit=0, max_patient_amount=0)
        # 2 x 100 before tax, 20 off, 16% tax: the line costs 208.80; the discount on the amount's basis is 23.20
        line = {"line_id": "r1", "item_code": "PHD-AMOX-500", "item_group": "", "gtin": None, "qty": 2, "uom": "Nos",
                "conversion_factor": 1, "rate_minor": 9000, "discount_minor": 2000, "amount_minor": 20880}
        inc = self.coverage(lines=[dict(line)], tax_included=True)[1]
        exc = self.coverage(lines=[dict(line)], tax_included=False)[1]
        self.assertEqual(inc["totals"]["patient_share_minor"], round(0.2 * (20880 + 2000)))
        self.assertEqual(exc["totals"]["patient_share_minor"], round(0.2 * (20880 + 2320)))

    def test_a_cover_that_would_pay_nothing_is_no_cover(self):
        out = self.coverage(lines=[{"line_id": "r1", "item_code": "PHD-PARA-500", "qty": 1, "amount": 2}])[1]
        self.assertEqual((out["answer"], out["code"]), ("no_cover", "pays_nothing"))
        self.assertEqual(contract_errors("coverage_answer", out), [])

    def test_a_payer_whose_customer_is_the_sales_own_is_never_offered(self):
        self.shop.find("PP ICP Payer", "GEN-INS")["customer"] = "C1"
        self.assertEqual(self.payer({"call": "covers", "customer": "C1", "date": "2026-10-23"})[1]["covers"], [])

    def test_every_exponent_the_door_sends_gets_an_answer_it_takes(self):
        for exp in range(5):                       # JPY 0 · a 1-digit currency · USD 2 · KWD 3 · a 4-digit unit
            f = 10 ** exp
            lines = [{"line_id": "r1", "item_code": "PHD-AMOX-500", "item_group": "", "gtin": None, "qty": 3,
                      "uom": "Nos", "conversion_factor": 1, "rate_minor": 120 * f, "discount_minor": 0,
                      "amount_minor": 360 * f + (1 if exp else 0)},
                     {"line_id": "r2", "item_code": "PHD-PARA-500", "item_group": "", "gtin": None, "qty": 2,
                      "uom": "Nos", "conversion_factor": 1, "rate_minor": 25 * f, "discount_minor": 0,
                      "amount_minor": 50 * f}]
            out = self.coverage(lines=lines, currency_exponent=exp, rounding_minor=-1 if exp else 0)[1]
            self.assertEqual(contract_errors("coverage_answer", out), [], exp)
            self.assertEqual(out["answer"], "cover", exp)
            for l in out["lines"]:
                sent = next(x for x in lines if x["line_id"] == l["line_id"])
                self.assertEqual(l["payer_share_minor"] + l["patient_share_minor"], sent["amount_minor"], exp)
            self.assertEqual(out["totals"]["total_minor"], sum(x["amount_minor"] for x in lines), exp)
            self.assertGreaterEqual(out["totals"]["patient_share_minor"] + (-1 if exp else 0), 0, exp)

    def test_a_disabled_payer_customer_leaves_that_cover_out_not_the_answer(self):
        self.shop.find("Customer", "Generic Insurer")["disabled"] = 1
        code, out = self.payer({"call": "covers", "customer": "C1", "date": "2026-10-23"})
        self.assertEqual((code, out["covers"], out["refused"]), (200, [], None))
        self.assertEqual(contract_errors("covers_answer", out), [])

    def test_a_title_with_markup_is_sent_as_text_the_door_takes(self):
        self.shop.find("PP ICP Plan", "Generic Silver")["title"] = "Silver <Rx>\u202e plan"
        covers = self.payer({"call": "covers", "customer": "C1", "date": "2026-10-23"})[1]
        self.assertEqual(covers["covers"][0]["plan_title"], "Silver Rx plan")
        out = self.coverage(lines=LINES + [{"line_id": "r3", "item_code": "PHD-VITC", "qty": 1, "amount": 30}])[1]
        for l in out["lines"]:
            self.assertFalse(set(l.get("message") or "") & set("<>\u202e"), l)

    def test_a_sales_discount_on_prices_without_tax_is_read_with_at_most_its_tax(self):
        # one line at 100.00 before tax, a 50.00 discount on the whole sale, 10% tax: the line costs 55.00, and the
        # door sends discount_minor 5000 on the price's basis. The ratio is then 55/100 < 1: the discount is read as
        # sent (the bound), never with less than itself (a co-pay of 20% before the discount: 21.00, never 16.50)
        plan = self.shop.find("PP ICP Plan", "Generic Silver")
        plan.update(copay_percent=20, copay_order="Before the discount", invoice_upper_limit=0, max_patient_amount=0)
        line = {"line_id": "r1", "item_code": "PHD-AMOX-500", "item_group": "", "gtin": None, "qty": 1, "uom": "Nos",
                "conversion_factor": 1, "rate_minor": 10000, "discount_minor": 5000, "amount_minor": 5500}
        out = self.coverage(lines=[line], tax_included=False)[1]
        self.assertEqual(out["totals"]["patient_share_minor"], 2100)

    # --- a discount on the whole sale on prices without tax: the line's own net (``net_minor``, asked for in the
    # manifest) puts it on the amount's basis exactly. The till's measured sale (Sandton, 15% tax on prices without tax,
    # 20% off the whole sale, a 20% co-pay taken before the discount): two lines at 25.00 and 30.00.
    def whole_sale_discount_plan(self):
        plan = self.shop.find("PP ICP Plan", "Generic Silver")
        plan.update(copay_percent=20, copay_order="Before the discount", invoice_upper_limit=0, max_patient_amount=0)
        self.shop.find("PP ICP Formulary", plan["formulary"])["rows"] = [
            {"covered": 1, "item_group": "Prescription Medicines"}, {"covered": 1, "item_group": "Over-the-Counter Medicines"}]
        for r in self.shop.tables["Item Price"]:
            r["price_list_rate"] = {"PHD-AMOX-500": 25, "PHD-PARA-500": 30}.get(r["item_code"], r["price_list_rate"])

    @staticmethod
    def sale_line(line_id, code, rate, discount, amount, net=None, qty=1):
        out = {"line_id": line_id, "item_code": code, "item_group": "", "gtin": None, "qty": qty, "uom": "Nos",
               "conversion_factor": 1, "rate_minor": rate, "discount_minor": discount, "amount_minor": amount}
        if net is not None:
            out["net_minor"] = net
        return out

    def measured_sale(self, with_net):
        return [self.sale_line("r1", "PHD-AMOX-500", 2500, 500, 2300, 2000 if with_net else None),
                self.sale_line("r2", "PHD-PARA-500", 3000, 600, 2760, 2400 if with_net else None)]

    def test_a_whole_sale_discount_bills_the_plan_to_the_cent_when_the_line_carries_its_net(self):
        self.whole_sale_discount_plan()
        # 50.60 paid; before the discount the lines cost 63.25; the customer's 20% co-pay is 12.65, the plan's 37.95
        out = self.coverage(lines=self.measured_sale(True), tax_included=False)[1]
        self.assertEqual(out["totals"], {"payer_share_minor": 3795, "patient_share_minor": 1265, "total_minor": 5060})
        # a till that does not send the net: the old answer, 0.33 too much to the plan (co-pay 20% x 11.00 x 15%)
        old = self.coverage(lines=self.measured_sale(False), tax_included=False)[1]
        self.assertEqual(old["totals"]["payer_share_minor"], 3828)
        self.assertEqual(contract_errors("coverage_answer", out), [])      # last: an app's copy has no contracts folder

    def test_a_tax_included_price_list_is_read_as_before_whatever_the_line_carries(self):
        self.whole_sale_discount_plan()
        lines = [self.sale_line("r1", "PHD-AMOX-500", 2500, 500, 2000, 1740),     # the price holds its tax: net < amount
                 self.sale_line("r2", "PHD-PARA-500", 3000, 600, 2400, 2087)]
        with_net = self.coverage(lines=lines, tax_included=True)[1]
        without = self.coverage(lines=[{k: v for k, v in l.items() if k != "net_minor"} for l in lines],
                                tax_included=True)[1]
        self.assertEqual(with_net, without)
        self.assertEqual(with_net["totals"]["patient_share_minor"], round(0.2 * (4400 + 1100)))

    def test_a_free_line_is_never_divided_by_and_a_sale_with_one_is_split_to_the_cent(self):
        self.whole_sale_discount_plan()
        free = self.sale_line("r1", "PHD-AMOX-500", 2500, 2500, 0, 0)               # net 0: 25.00 off 25.00
        paid = self.sale_line("r2", "PHD-PARA-500", 3000, 0, 3450, 3000)
        out = self.coverage(lines=[free, paid], tax_included=False, total_minor=3450)[1]
        self.assertEqual(out["answer"], "cover")
        by = {l["line_id"]: l for l in out["lines"]}
        self.assertEqual((by["r1"]["payer_share_minor"], by["r1"]["patient_share_minor"]), (0, 0))
        self.assertEqual((by["r2"]["payer_share_minor"], by["r2"]["patient_share_minor"]), (2760, 690))
        self.assertEqual(out["totals"]["total_minor"], 3450)

    def test_each_case_puts_the_discount_on_the_amounts_basis_the_way_its_line_allows(self):
        seen = []
        real = copay.coverage
        copay.coverage = lambda request, *a, **k: (seen.append([l["discount"] for l in request["lines"]]),
                                                   real(request, *a, **k))[1]
        try:
            self.whole_sale_discount_plan()
            line = self.sale_line("r1", "PHD-AMOX-500", 2500, 500, 2300, 2000)
            cases = [("net 2000", dict(line), False, Decimal("5.75")),                # 5.00 x 23.00 / 20.00
                     ("free line, as sent", dict(line, net_minor=0, amount_minor=0), False, Decimal("5.00")),
                     ("free line with a charge, as sent", dict(line, net_minor=0, amount_minor=100), False, Decimal("5.00")),
                     ("no net: the floor", {k: v for k, v in line.items() if k != "net_minor"}, False, Decimal("5.00")),
                     ("tax in the price: untouched", dict(line), True, Decimal("5.00"))]
            for name, l, included, want in cases:
                seen.clear()
                self.coverage(lines=[l], tax_included=included, total_minor=l["amount_minor"])
                self.assertEqual(seen[0], [want], name)
        finally:
            copay.coverage = real

    def test_a_net_that_is_not_a_whole_number_is_refused_like_any_other_money(self):
        line = self.sale_line("r1", "PHD-AMOX-500", 2500, 500, 2300, 20.5)
        self.assertEqual(self.coverage(lines=[line], tax_included=False)[0], 400)

    def test_a_whole_sale_discount_is_within_a_cent_a_line_of_what_the_till_booked_across_sales(self):
        """The till's own spread, run for a sweep of taxes and discounts: the plan's share is what the sale paid less
        the co-pay on what the lines cost before the discount, to within one minor unit a line; the old reading
        was off by up to the co-pay on the discount's tax."""
        self.whole_sale_discount_plan()
        worst_new = worst_old = 0
        for tax in (5, 8, 15, 20):
            for off in (5, 10, 20, 35):
                gross = [2500, 3000]
                net = [round(g * (100 - off) / 100) for g in gross]
                amount = [n + round(n * tax / 100) for n in net]
                full = [g + round(g * tax / 100) for g in gross]
                truth = sum(amount) - round(0.2 * sum(full))
                for with_net in (True, False):
                    lines = [self.sale_line("r1", "PHD-AMOX-500", 2500, 2500 - net[0], amount[0], net[0] if with_net else None),
                             self.sale_line("r2", "PHD-PARA-500", 3000, 3000 - net[1], amount[1], net[1] if with_net else None)]
                    got = self.coverage(lines=lines, tax_included=False, total_minor=sum(amount))[1]["totals"]
                    err = abs(got["payer_share_minor"] - truth)
                    if with_net:
                        worst_new = max(worst_new, err)
                        self.assertEqual(got["payer_share_minor"] + got["patient_share_minor"], sum(amount))
                    else:
                        worst_old = max(worst_old, err)
        self.assertLessEqual(worst_new, 2)
        self.assertGreater(worst_old, worst_new)

    def test_a_return_after_a_whole_sale_discount_gives_back_exactly_what_was_paid(self):
        self.whole_sale_discount_plan()
        lines = [self.sale_line("r1", "PHD-AMOX-500", 2500, 500, 2300, 2000, qty=1),
                 self.sale_line("r2", "PHD-PARA-500", 1000, 600, 2760, 2400, qty=3)]      # three at 10.00, 6.00 off
        out = self.coverage(lines=lines, tax_included=False, total_minor=5060)[1]
        self.assertEqual(out["totals"]["total_minor"], 5060)
        claim = [{"line_id": l["line_id"], "qty": q, "amount": f"{(l['payer_share_minor'] + l['patient_share_minor']) / 100:.2f}",
                  "payer_share": f"{l['payer_share_minor'] / 100:.2f}"} for l, q in zip(out["lines"], (1, 3))]
        first = copay.return_split(claim, [{"line_id": "r2", "qty": 1}])
        second = copay.return_split(claim, [{"line_id": "r2", "qty": 2}], earlier=[
            {"line_id": "r2", "qty": 1, "payer_back": first["lines"][0]["payer_back"],
             "amount_back": first["lines"][0]["amount_back"]}])
        rest = copay.return_split(claim, [{"line_id": "r1", "qty": 1}])
        for r in (first, second, rest):
            for l in r["lines"]:
                self.assertEqual(Decimal(l["payer_back"]) + Decimal(l["patient_back"]), Decimal(l["amount_back"]))
        back = sum(Decimal(r["totals"]["payer_back"]) + Decimal(r["totals"]["patient_back"]) for r in (first, second, rest))
        self.assertEqual(back, Decimal("50.60"))                                    # every line back: what was paid
        self.assertEqual(sum(Decimal(r["totals"]["payer_back"]) for r in (first, second, rest)),
                         Decimal(out["totals"]["payer_share_minor"]) / 100)

    def test_an_ask_naming_no_list_on_a_plan_with_one_is_no_cover(self):
        self.assertEqual(self.coverage(price_list="")[1]["code"], "plan_list")

    def test_a_desk_invoice_not_priced_on_the_plans_list_is_no_cover_in_words(self):
        # a Desk invoice keeps its own list (payer.md §7); split on the store's price it would claim the wrong tariff
        out = self.coverage(price_list="Standard Selling")[1]
        self.assertEqual((out["answer"], out["code"]), ("no_cover", "plan_list"))
        self.assertIn("put the invoice on that list", out["message"])
        self.assertEqual(contract_errors("coverage_answer", out), [])

    def test_the_old_wire_is_refused(self):
        old = {"contract": "payer/1", "call": "covers", "customer": "C1"}
        self.assertEqual(self.call("/icp/payer", old, "payer")[0], 400)
        self.assertEqual(self.coverage(lines=[dict(LINES[0])], total_minor=1)[0], 400)   # lines not adding up
        ctx = {"v": 1, "point": "payer", "call": "covers", "customer": "C1", "date": "2026-10-23"}
        self.assertEqual(self.call("/icp/payer", {"point": "check/1", "context": ctx}, "payer")[0], 400)
        self.assertEqual(self.call("/icp/payer", {"point": "payer/1", "context": ctx}, "payer")[0], 200)


def door_lines(answer, asked=LINES):
    """The lines the door stores from a cover answer: each share in the sale's currency (the answer is in minor
    units)."""
    code = {l["line_id"]: l["item_code"] for l in asked}
    return [{"name": l["line_id"], "item_code": code[l["line_id"]], "qty": float(l["covered_qty"]), "stock_qty":
             float(l["covered_qty"]), "uom": "Nos", "barcode": "0612345678901", "warehouse": "Pharmacy Dispensary",
             "payer_share": f"{l['payer_share_minor'] / 100:.2f}", "patient_share": f"{l['patient_share_minor'] / 100:.2f}",
             "payer_covered_qty": float(l["covered_qty"])} for l in answer["lines"]]


class Claims(Base):
    def booked(self, name="PHD-26-0001"):
        out = self.coverage(sale_ref=name)[1]
        return self.shop.book(name, door_lines(out))

    def build(self):
        return self.call("/icp/press/claims", press("PP ICP Payer", "GEN-INS"), "claims")

    def test_a_booked_sale_becomes_a_ready_claim_once(self):
        self.booked()
        code, out = self.build()
        self.assertEqual((code, out["message"]["body"]), (200, "1 claims made, 0 reduced by returns, 0 failed."))
        c = self.shop.find("PP ICP Claim", "GEN-INS-PHD-26-0001")
        self.assertEqual((c["status"], c["payer_share"], c["member_number"], c["prescription"]),
                         ("Ready", "228.80", "GEN-000123", "RX-77"))
        self.shop.done.clear()                                    # the feed sends it again: the claim's name holds
        self.assertEqual(self.build()[1]["message"]["body"], "0 claims made, 0 reduced by returns, 0 failed.")
        self.assertEqual(len(self.shop.rows("PP ICP Claim")), 1)

    def test_one_press_reads_a_busy_days_ordinary_sales_and_makes_the_insured_ones_claim(self):
        # PH-AF-KIT (the A6 walk): after 430 ordinary sales the press said "0 claims made ... press again" 17 times;
        # now only the sales that carry a payer leg are read further, and one press reads the day through
        page, app.FEED_PAGE = app.FEED_PAGE, 250            # two pages, so the press follows the feed's page token
        self.addCleanup(setattr, app, "FEED_PAGE", page)
        for i in range(430):
            self.shop.ordinary(f"WLD-26-{i:06d}")
        self.shop.ordinary("ACC-SINV-1", "Sales Invoice")
        self.booked("WLD-26-000430")
        code, out = self.build()
        self.assertEqual((code, out["message"]["body"]), (200, "1 claims made, 0 reduced by returns, 0 failed."))
        self.assertEqual(len(self.shop.done), 432)
        read = [c for c in self.shop.calls if c[0] == "list" and ["name", "=", "WLD-26-000430"] in (c[2] or [])]
        self.assertEqual(len(read), 2)                  # the insured sale's items, and its line details
        lists = [c for c in self.shop.calls if c[0] == "list" and c[1] in ("POS Invoice", "Sales Invoice") and c not in read]
        self.assertEqual(len(lists), 6)                 # 250 POS names in three reads, 181 in two, one Desk invoice
        self.assertEqual(len([c for c in self.shop.calls if c == ("feed", "events")]), 2)
        self.assertEqual(max(len(c[2][0][2]) for c in lists), 121)     # names of 23 bytes in the address

    def test_the_claim_carries_each_lines_position_dose_and_frequency_from_the_sales_line_details(self):
        # the walk's file had internal row ids in *line* and empty dose and frequency: the till's line details (rxc's
        # Dose, a store's own Frequency) are rows on the sale naming their line by position
        doc = self.booked()
        sale = self.shop.find("POS Invoice", doc["name"])
        sale[app.LINE_DETAILS] = [
            {"row_no_ref": 1, "transaction_item_attribute": "Dose", "attribute_value": "1 capsule"},
            {"row_no_ref": 1, "transaction_item_attribute": "Frequency", "attribute_value": "three times a day"},
            {"row_no_ref": 2, "transaction_item_attribute": "Dose", "attribute_value": "2 tablets when needed"},
            {"row_no_ref": 2, "transaction_item_attribute": "Batch note", "attribute_value": "x"}]
        self.build()
        (c,) = self.shop.rows("PP ICP Claim")
        self.assertEqual([(l["line_no"], l["line_id"], l["dose"], l["frequency"]) for l in c["lines"]],
                         [(1, "r1", "1 capsule", "three times a day"), (2, "r2", "2 tablets when needed", None)])

    def test_only_what_a_claim_uses_of_a_sale_leaves_the_store(self):
        """A sale, its return, an invoice made in Desk and its return: every field that reaches the service, by name. The
        store holds the customer's phone, e-mail and address, the payments and the taxes, and none of them is asked for."""
        kept = dict(contact_mobile="0700 000 001", contact_email="amara@example.com", address_display="4 Hill Rd", customer_name="Amara",
                    payments=[{"mode_of_payment": "Cash", "amount": 61.2}], taxes=[{"rate": 15}], grand_total=290, docstatus=1)
        for n, dt, back in (("S-1", "POS Invoice", "pos_invoice_item"), ("SINV-1", "Sales Invoice", "sales_invoice_item")):
            lines = [{"name": f"{n}-{i}", "item_code": "PHD-AMOX-500", "qty": 2, "uom": "Nos", "payer_share": "80.00", "patient_share": "20.00",
                      "rate": 50, "description": "for her back", "warehouse": "Till Shelf", "barcode": f"061234567890{i}"} for i in (1, 2, 3)]
            self.shop.book(n, lines, dt, **kept, set_warehouse=None, **({app.LINE_DETAILS: [
                {"row_no_ref": 2, "transaction_item_attribute": "Dose", "attribute_value": "1 capsule"},
                {"row_no_ref": 2, "transaction_item_attribute": "Frequency", "attribute_value": "daily"},
                {"row_no_ref": 3, "transaction_item_attribute": "Left eye", "attribute_value": "-2.25"}]} if dt == "POS Invoice" else {}))
            self.build()
            self.shop.book(f"{n}-RET", [{"name": f"{n}-r", "item_code": "PHD-AMOX-500", "qty": -1, back: f"{n}-2", "payer_back": "-40.00"}], dt,
                           is_return=1, return_against=n, payer_claim_ref=f"GEN-INS-{n}", **kept)
            self.build()
            c = self.shop.find("PP ICP Claim", f"GEN-INS-{n}")
            self.assertEqual((c["payer_share"], [(l["line_no"], l["line_id"], l.get("payer_back")) for l in c["lines"]]),
                             ("200.00", [(1, f"{n}-1", None), (2, f"{n}-2", "40.00"), (3, f"{n}-3", None)]))
            self.assertEqual((c["store"], [l["gtin"][-1] for l in c["lines"]]), ("Till Shelf", ["1", "2", "3"]))
            self.assertEqual([(l["dose"], l["frequency"]) for l in c["lines"]],
                             [(None, None), ("1 capsule", "daily") if dt == "POS Invoice" else (None, None), (None, None)])
        head, item = {*app.SALE_FIELDS}, {f"line_{f}" for f in app.ITEM_FIELDS}
        for dt, takes in (("POS Invoice", head | item | {f"line_{f}" for f in app.DETAIL_FIELDS}),
                          ("Sales Invoice", head | item | {"is_consolidated", "line_pos_invoice", "line_sales_invoice_item"})):
            self.assertEqual({k for d, r in self.shop.sent if d == dt for k in r}, takes)
        for kept in ("0700 000 001", "amara@example.com", "4 Hill Rd", "for her back", "Cash", "-2.25"):    # the last: a line detail no claim takes
            self.assertNotIn(kept, str(self.shop.sent))

    def test_who_made_a_record_never_leaves_the_store(self):
        """A cover, a split, a claim, the file, a remittance matched and a claim settled: each record is read by its fields, the
        claims and the remittances, which are written back, too."""
        self.payer({"call": "covers", "customer": "C1", "date": "2026-10-23"})
        self.coverage()
        self.booked()
        self.build()
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        self.shop.add("PP ICP Remittance", name="R1", payer="GEN-INS", status="Open", creation="2026-10-23 12:00:00", lines=[
            {"claim_ref": "GEN-INS-PHD-26-0001", "paid": "200", "owner": "mary@store.example"}])
        self.call("/icp/press/remit", press("PP ICP Remittance", "R1"), "remit")
        self.call("/icp/press/settle", press("PP ICP Claim", "GEN-INS-PHD-26-0001"), "settle")
        self.assertEqual(self.shop.find("PP ICP Claim", "GEN-INS-PHD-26-0001")["status"], "Paid")
        for dt in ("PP ICP Claim", "PP ICP Remittance", "PP ICP Payer", "PP ICP Plan", "PP ICP Member", "PP ICP Formulary", "Price List", app.RECORD):
            self.assertTrue([r for d, r in self.shop.sent if d == dt], dt)
        self.assertNotIn("mary@store.example", str(self.shop.sent))
        self.assertEqual({k for d, r in self.shop.sent if d == "Price List" for k in r}, {"currency"})

    def test_the_claims_file_names_the_sale_and_its_lines_and_every_amount_is_the_booked_one(self):
        # the file the insurer reads: the receipt's sale number and each line's position, never the till's long
        # reference or a row id; each line's money exactly as the payer door booked it (the renaming moves no amount)
        doc = self.booked("WLD-26-000070")
        rec = self.shop.record_of("WLD-26-000070")
        self.build()
        (c,) = self.shop.rows("PP ICP Claim")
        self.assertEqual((c["name"], c["claim_ref"], c["sale"]), ("GEN-INS-WLD-26-000070",) * 2 + ("WLD-26-000070",))
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        rows = list(csv.DictReader(io.StringIO(self.shop.rows("PP ICP Claim Batch")[0]["csv"])))
        self.assertEqual([(r["claim_ref"], r["line"]) for r in rows], [("WLD-26-000070", "1"), ("WLD-26-000070", "2")])
        booked = [(str(l[app.DOOR["line_payer"]]), str(l[app.DOOR["line_patient"]])) for l in rec["lines"]]
        self.assertEqual([(r["payer_share"], r["patient_share"]) for r in rows], booked)
        self.assertEqual([r["amount"] for r in rows],
                         [str(Decimal(p) + Decimal(q)) for p, q in booked])
        self.assertEqual(sum(Decimal(r["payer_share"]) for r in rows), Decimal(c["payer_share"]))
        self.assertEqual(len(doc["items"]), 2)

    def test_a_press_stops_inside_a_page_before_the_desk_stops_waiting_and_the_next_press_goes_on(self):
        # a page is 500 sales and an insured one takes five reads and writes: the press stops between two sales once
        # PRESS_BY has passed, marks done only what it handled, and the next press takes the rest
        for n in ("A", "B", "C"):
            self.booked(n)
        clock, handle = [0.0], self.svc.handle_sale

        def slow(*a, **k):
            clock[0] += 5.0                         # each insured sale takes five seconds on a slow site
            return handle(*a, **k)
        self.svc.handle_sale = slow
        real, app.time.monotonic = app.time.monotonic, lambda: clock[0]
        try:
            self.assertEqual(self.build()[1]["message"]["body"],
                             "2 claims made, 0 reduced by returns, 0 failed. More sales are waiting: press again.")
            self.assertEqual(len(self.shop.done), 2)
            self.assertEqual(self.build()[1]["message"]["body"], "1 claims made, 0 reduced by returns, 0 failed.")
        finally:
            app.time.monotonic = real
        self.assertEqual(len(self.shop.rows("PP ICP Claim")), 3)

    def test_an_incomplete_claim_names_its_line_by_position(self):
        self.shop.find("PP ICP Payer", "GEN-INS")["needs_dose_frequency"] = 1
        self.booked()
        self.build()
        (c,) = self.shop.rows("PP ICP Claim")
        self.assertEqual(c["status"], "Incomplete")
        self.assertIn("the dose and frequency of line 1 (PHD-AMOX-500)", c["incomplete_reason"])

    def test_two_sales_under_one_claim_reference_fail_loudly_never_silently(self):
        self.booked("S-1")
        self.shop.book("S-2", [], payer_claim_ref="GEN-INS-S-1")
        self.assertEqual(self.build()[1]["message"]["body"], "1 claims made, 0 reduced by returns, 1 failed. Will be tried again: S-2.")

    def test_the_tills_own_posting_of_a_payer_sale_is_never_a_second_claim(self):
        self.booked("S-1")
        self.shop.book("SINV-1", [{"name": "x", "item_code": "PHD-AMOX-500", "pos_invoice": "S-1"}],
                       doctype="Sales Invoice", payer_claim_ref="GEN-INS-S-1")
        self.assertEqual(self.build()[1]["message"]["body"], "1 claims made, 0 reduced by returns, 0 failed.")

    def test_a_return_before_its_claim_is_tried_again_never_dropped(self):
        out = self.coverage(sale_ref="S-1")[1]
        self.shop.book("S-1-RET", [{"name": "x1", "item_code": "PHD-PARA-500", "qty": -2, "pos_invoice_item": "r2",
                                    "payer_back": "45.60"}], is_return=1, payer_claim_ref=out["claim_ref"])
        self.assertIn("1 failed", self.build()[1]["message"]["body"])
        self.shop.book("S-1", door_lines(out))
        self.shop.events.append(self.shop.events.pop(0))            # the failed return comes back after its sale
        self.build()
        self.assertEqual(self.shop.find("PP ICP Claim", "GEN-INS-S-1")["payer_share"], "183.20")

    def test_several_remittance_lines_for_one_claim_are_summed_before_it_is_settled(self):
        self.booked("S-1")
        self.build()
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        self.shop.add("PP ICP Remittance", name="REM-9", payer="GEN-INS", lines=[
            {"name": "a", "claim_ref": "GEN-INS-S-1", "paid": "120"},
            {"name": "b", "claim_ref": "GEN-INS-S-1", "paid": "108.80"}])
        self.call("/icp/press/remit", press("PP ICP Remittance", "REM-9"), "remit")
        c = self.shop.find("PP ICP Claim", "GEN-INS-S-1")
        self.assertEqual((c["status"], c["received"]), ("Paid", "228.80"))
        self.assertEqual({r["result"] for r in self.shop.find("PP ICP Remittance", "REM-9")["lines"]}, {"Paid"})

    def test_a_later_part_payment_of_a_short_claim_is_kept(self):
        self.booked("S-1")
        self.build()
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        for i, paid in enumerate(("100", "50", "78.80")):
            self.shop.add("PP ICP Remittance", name=f"R{i}", payer="GEN-INS",
                          lines=[{"name": f"l{i}", "claim_ref": "GEN-INS-S-1", "paid": paid}])
            self.call("/icp/press/remit", press("PP ICP Remittance", f"R{i}"), "remit")
        c = self.shop.find("PP ICP Claim", "GEN-INS-S-1")
        self.assertEqual((c["status"], c["received"]), ("Paid", "228.80"))

    def test_a_door_that_books_nothing_leaves_the_claim_unchanged(self):
        self.booked("S-1")
        self.build()
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        self.shop.add("PP ICP Remittance", name="R", payer="GEN-INS",
                      lines=[{"name": "l", "claim_ref": "GEN-INS-S-1", "paid": "0", "rejected": 1, "reason": "x"}])
        self.call("/icp/press/remit", press("PP ICP Remittance", "R"), "remit")
        self.shop.bill_back = lambda *a: {}
        out = self.call("/icp/press/billback", press("PP ICP Claim", "GEN-INS-S-1"), "billback")[1]
        self.assertEqual(out["message"]["level"], "warning")
        self.assertEqual(self.shop.find("PP ICP Claim", "GEN-INS-S-1")["status"], "Rejected")

    def test_the_clerk_marks_a_claim_ready_only_once_complete_and_a_corrected_one_goes_again(self):
        self.shop.book("S-1", door_lines(self.coverage(sale_ref="S-1")[1]), payer_prescription=None)
        self.build()
        c = self.shop.find("PP ICP Claim", "GEN-INS-S-1")
        self.assertEqual(c["status"], "Incomplete")
        out = self.call("/icp/press/ready", press("PP ICP Claim", "GEN-INS-S-1"), "ready")[1]
        self.assertEqual(out["message"]["level"], "warning")                  # the prescription is still missing
        c["prescription"] = "RX-77"
        self.call("/icp/press/ready", press("PP ICP Claim", "GEN-INS-S-1"), "ready")
        self.assertEqual(c["status"], "Ready")
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        self.shop.add("PP ICP Remittance", name="R", payer="GEN-INS",
                      lines=[{"name": "l", "claim_ref": "GEN-INS-S-1", "paid": "0", "rejected": 1, "reason": "x"}])
        self.call("/icp/press/remit", press("PP ICP Remittance", "R"), "remit")
        self.call("/icp/press/ready", press("PP ICP Claim", "GEN-INS-S-1"), "ready")
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        self.assertEqual((c["status"], c["resubmissions"]), ("Resubmitted", 1))

    def test_only_a_short_paid_claim_is_settled_as_it_stands(self):
        self.booked("S-1")
        self.build()
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        out = self.call("/icp/press/settle", press("PP ICP Claim", "GEN-INS-S-1"), "settle")[1]
        self.assertEqual(out["message"]["level"], "warning")                  # sent, not short-paid: never closed
        self.assertEqual(self.shop.find("PP ICP Claim", "GEN-INS-S-1")["status"], "Submitted")
        self.shop.add("PP ICP Remittance", name="R", payer="GEN-INS",
                      lines=[{"name": "l", "claim_ref": "GEN-INS-S-1", "paid": "200"}])
        self.call("/icp/press/remit", press("PP ICP Remittance", "R"), "remit")
        self.call("/icp/press/settle", press("PP ICP Claim", "GEN-INS-S-1"), "settle")
        self.assertEqual(self.shop.find("PP ICP Claim", "GEN-INS-S-1")["status"], "Paid")

    def drop(self, doctype, name):
        self.shop.tables[f"PP ICP {doctype}"].remove(self.shop.find(f"PP ICP {doctype}", name))

    def rename(self, doctype, name, to, **more):
        """A record renamed in Desk: the links to it follow, the text on a booked sale's payer record does not."""
        self.shop.find(f"PP ICP {doctype}", name).update(name=to, **more)
        for table in ("Plan", "Member", "Claim"):
            for r in self.shop.rows(f"PP ICP {table}"):
                if r.get(doctype.lower()) == name:
                    r[doctype.lower()] = to

    def claim_of(self, sale="S-1", said="1 claims made, 0 reduced by returns, 0 failed."):
        self.assertEqual(self.build()[1]["message"]["body"], said)
        return self.shop.find("PP ICP Claim", f"GEN-INS-{sale}")

    BARE = "1 claims made, 0 reduced by returns, 0 failed. Plan member gone, so no member number on the claim of S-1."

    def test_a_member_deleted_before_the_claim_leaves_the_payer_billed(self):
        self.shop.find("PP ICP Payer", "GEN-INS")["needs_member_number"] = 0
        self.booked("S-1")
        self.drop("Member", "m1")
        c = self.claim_of(said=self.BARE)
        self.assertEqual((c["status"], c["payer_share"], c["customer"], c["plan"], c["member"], c["member_number"]),
                         ("Ready", "228.80", "C1", "Generic Silver", None, None))
        self.assertEqual(c["incomplete_reason"], "no plan member when the claim was made (its number ended in …0123)")

    def test_a_claim_that_needs_the_number_of_a_member_gone_waits_for_the_clerk_and_says_how_it_ended(self):
        self.booked("S-1")
        self.drop("Member", "m1")
        c = self.claim_of(said=self.BARE)
        self.assertEqual((c["status"], c["incomplete_reason"]), ("Incomplete", "the member number; no plan member when the claim was made (its number ended in …0123)"))
        c["member_number"] = "GEN-000123"
        self.call("/icp/press/ready", press("PP ICP Claim", c["name"]), "ready")
        self.assertEqual([self.shop.find("PP ICP Claim", c["name"])[k] for k in ("status", "incomplete_reason")], ["Ready", ""])

    def test_a_member_renamed_or_merged_into_the_customers_other_one_is_found_by_its_number(self):
        self.booked("S-1")
        self.rename("Member", "m1", "m1-new")
        c = self.claim_of()
        self.assertEqual((c["member"], c["member_number"], c["policy_number"]), ("m1-new", "GEN-000123", "POL-9"))

    def test_only_the_same_cover_stands_in_for_a_member_gone(self):
        # another number, a cover that starts after the sale, another plan, two alike: none is taken for the sale's
        other = {"customer": "C1", "plan": "Generic Silver", "payer": "GEN-INS", "active": 1, "member_number": "GEN-000123"}
        for i, more in enumerate(({"member_number": "GEN-000777"}, {"valid_from": "2026-10-24"}, {"plan": "Generic Gold"}, {"customer": "C2"}, None)):
            with self.subTest(more):
                self.setUp()
                self.shop.add("PP ICP Plan", name="Generic Gold", title="Generic Gold", payer="GEN-INS", active=1)
                self.booked("S-1")
                self.drop("Member", "m1")
                for n in ("a", "b")[:1 if more else 2]:
                    self.shop.add("PP ICP Member", name=f"m-{n}", **other | (more or {}))
                self.assertIsNone(self.claim_of(said=self.BARE)["member"])

    def test_a_member_switched_off_or_ended_since_keeps_its_claim(self):
        self.booked("S-1")
        self.shop.find("PP ICP Member", "m1").update(active=0, valid_to="2026-10-01")
        c = self.claim_of()
        self.assertEqual((c["status"], c["member"], c["member_number"]), ("Ready", "m1", "GEN-000123"))

    def test_a_plan_renamed_or_deleted_before_the_claim_leaves_the_payer_billed(self):
        self.booked("S-1")
        self.rename("Plan", "Generic Silver", "Generic Silver 2027", title="Generic Silver 2027")
        c = self.claim_of()
        self.assertEqual((c["status"], c["payer_share"], c["plan"], c["member"]), ("Ready", "228.80", None, "m1"))
        self.setUp()
        self.shop.find("PP ICP Payer", "GEN-INS")["needs_member_number"] = 0
        self.booked("S-1")
        self.drop("Member", "m1")
        self.drop("Plan", "Generic Silver")
        c = self.claim_of(said=self.BARE)
        self.assertEqual((c["status"], c["payer_share"], c["plan"], c["member"]), ("Ready", "228.80", None, None))

    def test_a_payer_whose_code_was_changed_since_the_sale_is_billed_and_its_return_counts(self):
        self.booked("S-1")
        self.rename("Payer", "GEN-INS", "GEN-2027", code="GEN-2027")
        c = self.claim_of()
        self.assertEqual((c["payer"], c["payer_share"]), ("GEN-2027", "228.80"))
        self.shop.book("S-1-RET", [{"name": "x1", "item_code": "PHD-PARA-500", "qty": -2, "pos_invoice_item": "r2", "payer_back": "-45.60"}],
                       is_return=1, return_against="S-1", payer_claim_ref="GEN-INS-S-1")
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-2027"), "file")
        self.assertEqual(self.shop.find("PP ICP Claim", "GEN-INS-S-1")["payer_share"], "183.20")
        self.assertEqual(self.shop.rows("PP ICP Claim Batch")[0]["payer_share"], "183.20")

    def test_another_services_sale_for_the_same_insurer_is_never_claimed_here(self):
        self.shop.book("OTHER-1", [{"name": "r1", "item_code": "PHD-AMOX-500", "payer_share": "10"}], payer_code="LINK-APP", payer_member="their-own")
        self.assertIsNone(self.claim_of("OTHER-1", "0 claims made, 0 reduced by returns, 0 failed."))
        self.assertEqual((self.shop.rows("PP ICP Claim"), len(self.shop.done)), ([], 1))

    def test_another_services_sale_by_the_same_payer_code_waits_and_is_named(self):
        # its member is not ours and another payer service answered it: before 0.7.3 the store itself refused such a claim
        self.booked("S-1")
        self.claim_of()
        self.shop.find("PP ICP Payer", "GEN-INS")["needs_member_number"] = 0
        self.shop.book("OTHER-1", [{"name": "r1", "item_code": "PHD-AMOX-500", "payer_share": "10"}], payer_member="their-own", payer_service="their-service")
        self.claim_of(said="0 claims made, 0 reduced by returns, 1 failed. Will be tried again: OTHER-1.")
        self.assertEqual(len(self.shop.rows("PP ICP Claim")), 1)

    def test_a_payers_code_changed_and_the_member_gone_too_is_still_billed(self):
        self.booked("S-0")
        self.claim_of("S-0")
        self.booked("S-1")
        self.rename("Payer", "GEN-INS", "GEN-2027", code="GEN-2027")
        self.drop("Member", "m1")
        c = self.claim_of(said=self.BARE)
        self.assertEqual((c["payer"], c["payer_share"]), ("GEN-2027", "228.80"))

    def test_of_two_payers_on_one_customer_record_the_members_own_is_billed_or_the_sale_waits(self):
        for gone in (False, True):
            with self.subTest(member_gone=gone):
                self.setUp()
                self.booked("S-0")
                self.claim_of("S-0")
                self.booked("S-1")
                self.shop.rows("PP ICP Payer").insert(0, dict(self.shop.find("PP ICP Payer", "GEN-INS"), name="GEN-FAMILY", code="GEN-FAMILY"))
                self.rename("Payer", "GEN-INS", "GEN-2027", code="GEN-2027")
                if gone:
                    self.drop("Member", "m1")
                    self.assertIsNone(self.claim_of(said="0 claims made, 0 reduced by returns, 1 failed. Will be tried again: S-1."))
                else:
                    self.assertEqual(self.claim_of()["payer"], "GEN-2027")

    def test_a_press_whose_every_sale_fails_answers_and_names_them(self):
        ins = self.shop.insert
        self.shop.insert = lambda u, k, dt, doc: self.shop._down("refused") or (_ for _ in ()).throw(app.ShopUnreadable("the shop answered 417"))
        for n in "12345":
            self.booked(f"S-{n}")
        self.claim_of(said="0 claims made, 0 reduced by returns, 5 failed. Will be tried again: S-1, S-2 and 3 more.")
        self.shop.insert = ins                                  # none was marked done, so the next press makes them all
        self.assertEqual(self.claim_of(said="5 claims made, 0 reduced by returns, 0 failed.")["payer_share"], "228.80")

    def test_the_longest_answer_fits_the_desks_window(self):
        ins, n = self.shop.insert, "ACC-PSINV-2026-HQ1-{:05d}".format
        self.shop.insert = lambda u, k, dt, doc: ins(u, k, dt, doc) if doc["sale"] < n(20) else (_ for _ in ()).throw(app.ShopUnreadable("417"))
        for i in range(10, 31):
            self.booked(n(i))
        self.drop("Member", "m1")
        page, app.FEED_PAGE = app.FEED_PAGE, 1000
        self.addCleanup(setattr, app, "FEED_PAGE", page)
        clock = itertools.count()
        with unittest.mock.patch.object(app.time, "monotonic", lambda: next(clock) * app.PRESS_BY / 15):
            said = self.build()[1]["message"]["body"]
        self.assertIn("More sales are waiting: press again. Will be tried again: ", said)
        self.assertIn(" Plan member gone, so no member number on the claim of ", said)
        self.assertLessEqual(len(said), 280)

    def test_a_sale_with_no_payer_leg_or_another_payers_is_not_ours(self):
        self.shop.book("CASH-1", [], payer_claim_ref=None, payer_code=None)
        self.shop.book("OTHER-1", [], payer_code="SOMEONE-ELSE", payer_member="theirs")
        self.build()
        self.assertEqual(self.shop.rows("PP ICP Claim"), [])
        self.assertEqual(len(self.shop.done), 2)

    def test_a_return_reduces_its_claim_once(self):
        self.booked()
        self.build()
        self.shop.book("PHD-26-0001-RET", [{"name": "x1", "item_code": "PHD-PARA-500", "qty": -2,
                                             "pos_invoice_item": "r2", "payer_back": "-45.60"}],
                       is_return=1, return_against="PHD-26-0001", payer_claim_ref="GEN-INS-PHD-26-0001")
        self.build()
        self.shop.done.clear()
        self.build()                                              # the same return again: reduced once
        c = self.shop.find("PP ICP Claim", "GEN-INS-PHD-26-0001")
        self.assertEqual((c["payer_share"], c["returns"]), ("183.20", "PHD-26-0001-RET"))

    def test_a_sale_whose_booking_journal_was_cancelled_is_no_claim(self):
        # payer.md §4b: its day's closing cancelled on a shop that posts each sale at once took its journal with it
        out = self.coverage(sale_ref="PHD-26-0009")[1]
        self.shop.book("PHD-26-0009", door_lines(out), payer_journal=None)
        self.build()
        self.assertIsNone(self.shop.find("PP ICP Claim", "GEN-INS-PHD-26-0009"))

    def test_a_returned_line_counts_back_in_its_own_unit(self):
        # a box of 10 sold and returned: the claim line and its return are both counted in boxes
        self.shop.book("PHD-26-0010", [{"name": "b1", "item_code": "PHD-AMOX-500", "qty": 1, "stock_qty": 10,
                                        "uom": "Box", "payer_share": "96.00", "patient_share": "24.00",
                                        "payer_covered_qty": 1}])
        self.build()
        self.shop.book("PHD-26-0010-RET", [{"name": "x1", "item_code": "PHD-AMOX-500", "qty": -1, "stock_qty": -10,
                                            "uom": "Box", "pos_invoice_item": "b1", "payer_back": "-96.00"}],
                       is_return=1, return_against="PHD-26-0010", payer_claim_ref="GEN-INS-PHD-26-0010")
        self.build()
        line = self.shop.find("PP ICP Claim", "GEN-INS-PHD-26-0010")["lines"][0]
        self.assertEqual((float(line["qty"]), float(line["returned_qty"])), (1.0, 1.0))

    def test_a_claim_whose_sale_was_cancelled_after_it_was_built_never_goes_in_a_file(self):
        self.booked("PHD-26-0011")
        self.booked("PHD-26-0012")
        self.build()
        self.shop.find("POS Invoice", "PHD-26-0012").update(docstatus=2)
        self.shop.record_of("PHD-26-0012").update(journal=None)
        code, out = self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        self.assertIn("1 taken out: their sale was cancelled.", out["message"]["body"])
        gone = self.shop.find("PP ICP Claim", "GEN-INS-PHD-26-0012")
        self.assertEqual((gone["status"], gone["payer_share"]), ("Returned", "0"))     # owed nothing, as the books say
        self.assertEqual(self.shop.find("PP ICP Claim", "GEN-INS-PHD-26-0011")["status"], "Submitted")

    def test_an_incomplete_claim_of_a_cancelled_sale_is_retired_too(self):
        out = self.coverage(sale_ref="PHD-26-0013")[1]
        self.shop.book("PHD-26-0013", door_lines(out), payer_prescription=None)     # the insurer needs one: Incomplete
        self.build()
        self.assertEqual(self.shop.find("PP ICP Claim", "GEN-INS-PHD-26-0013")["status"], "Incomplete")
        self.shop.find("POS Invoice", "PHD-26-0013").update(docstatus=2)
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        self.assertEqual(self.shop.find("PP ICP Claim", "GEN-INS-PHD-26-0013")["status"], "Returned")

    def test_the_claims_file_puts_ready_claims_in_one_batch_and_marks_them_sent(self):
        self.booked()
        self.booked("PHD-26-0002")
        self.build()
        code, out = self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        self.assertIn("2 claims in", out["message"]["body"])
        batch = self.shop.rows("PP ICP Claim Batch")[0]
        rows = list(csv.DictReader(io.StringIO(batch["csv"])))
        self.assertEqual(len(rows), 4)
        self.assertEqual({c["status"] for c in self.shop.rows("PP ICP Claim")}, {"Submitted"})
        f, = self.shop.rows("File")              # the same text, attached to the batch for the clerk to download
        self.assertEqual((f["file_name"], f["attached_to_doctype"], f["attached_to_name"], f["is_private"], f["content"]),
                         (f"{batch['name']}.csv", "PP ICP Claim Batch", batch["name"], 1, batch["csv"]))
        self.assertIn(f"Download {batch['name']}.csv from its attachments", out["message"]["body"])
        code, out = self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        self.assertEqual(out["message"]["body"], "No claim of Generic Insurer is ready.")
        self.assertEqual(len(self.shop.rows("File")), 1)

    def test_a_file_the_site_refuses_leaves_the_batch_and_says_to_copy_it_from_the_field(self):
        self.booked()
        self.build()
        insert = self.shop.insert

        def no_file(url, key, doctype, doc):
            if doctype == "File":
                raise app.ShopUnreadable("the shop answered 417")
            return insert(url, key, doctype, doc)
        self.shop.insert = no_file
        code, out = self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        self.assertEqual(code, 200)
        self.assertIn("Copy its file from The file (CSV)", out["message"]["body"])
        self.assertEqual(len(self.shop.rows("PP ICP Claim Batch")), 1)
        self.assertEqual({c["status"] for c in self.shop.rows("PP ICP Claim")}, {"Submitted"})

    def test_a_remittance_pays_shorts_and_rejects_claims(self):
        for n in ("A", "B", "C"):
            self.booked(n)
        self.build()
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        self.shop.add("PP ICP Remittance", name="REM-1", payer="GEN-INS", lines=[
            {"name": "l1", "claim_ref": "GEN-INS-A", "paid": "228.80"},
            {"name": "l2", "claim_ref": "GEN-INS-B", "paid": "200"},
            {"name": "l3", "claim_ref": "GEN-INS-C", "paid": "0", "rejected": 1, "reason": "card expired"},
            {"name": "l4", "claim_ref": "GEN-INS-Z", "paid": "10"},
            {"name": "l5", "claim_ref": "OTHER-1", "paid": "50"}])
        self.shop.add("PP ICP Claim", name="OTHER-1", claim_ref="OTHER-1", payer="OTHER", status="Submitted",
                      payer_share="50", lines=[])
        code, out = self.call("/icp/press/remit", press("PP ICP Remittance", "REM-1"), "remit")
        self.assertEqual(out["message"]["body"], "3 of 5 lines matched. 2 lines name no claim of this "
                         "payer: correct, save and press Match again.")
        self.assertEqual(self.shop.find("PP ICP Claim", "OTHER-1")["status"], "Submitted")
        st = {c["name"]: (c["status"], c.get("received")) for c in self.shop.rows("PP ICP Claim") if c["payer"] == "GEN-INS"}
        self.assertEqual(st, {"GEN-INS-A": ("Paid", "228.80"), "GEN-INS-B": ("Short paid", "200.00"),
                              "GEN-INS-C": ("Rejected", "0")})
        r = self.shop.find("PP ICP Remittance", "REM-1")
        self.assertEqual(r["status"], "Partly matched")
        self.assertEqual([l["result"] for l in r["lines"]], ["Paid", "Short paid", "Rejected", "Unmatched", "Unmatched"])
        self.assertEqual(self.shop.find("PP ICP Claim", "GEN-INS-C")["rejection_reason"], "card expired")

    def test_a_short_paid_claim_is_billed_back_through_the_door(self):
        self.booked()
        self.build()
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        self.shop.add("PP ICP Remittance", name="REM-1", payer="GEN-INS",
                      lines=[{"name": "l1", "claim_ref": "GEN-INS-PHD-26-0001", "paid": "200"}])
        self.call("/icp/press/remit", press("PP ICP Remittance", "REM-1"), "remit")
        code, out = self.call("/icp/press/billback", press("PP ICP Claim", "GEN-INS-PHD-26-0001"), "billback")
        self.assertEqual(out["message"]["body"], "28.80 is owed by the customer again, on their own sale.")
        self.assertEqual(self.shop.billed, [{"sale": "PHD-26-0001", "claim_ref": "GEN-INS-PHD-26-0001",
                                             "amount": "28.80", "reason": "claim not paid"}])
        self.assertEqual(self.shop.find("PP ICP Claim", "GEN-INS-PHD-26-0001")["status"], "Billed to patient")

    def test_without_the_payer_door_nothing_is_billed_and_the_claim_is_unchanged(self):
        self.booked()
        self.build()
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        self.shop.add("PP ICP Remittance", name="REM-1", payer="GEN-INS", lines=[
            {"name": "l1", "claim_ref": "GEN-INS-PHD-26-0001", "paid": "0", "rejected": 1, "reason": "x"}])
        self.call("/icp/press/remit", press("PP ICP Remittance", "REM-1"), "remit")
        self.shop.door = False
        code, out = self.call("/icp/press/billback", press("PP ICP Claim", "GEN-INS-PHD-26-0001"), "billback")
        self.assertEqual(out["message"]["level"], "warning")
        self.assertEqual(self.shop.find("PP ICP Claim", "GEN-INS-PHD-26-0001")["status"], "Rejected")

    def test_a_bill_back_the_door_refuses_says_why_and_leaves_the_claim(self):
        self.booked()
        self.build()
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        self.shop.add("PP ICP Remittance", name="REM-1", payer="GEN-INS", lines=[
            {"name": "l1", "claim_ref": "GEN-INS-PHD-26-0001", "paid": "0", "rejected": 1, "reason": "x"}])
        self.call("/icp/press/remit", press("PP ICP Remittance", "REM-1"), "remit")
        self.shop.refuse = "This sale is posted at the day's close. Bill it back after the close."
        code, out = self.call("/icp/press/billback", press("PP ICP Claim", "GEN-INS-PHD-26-0001"), "billback")
        self.assertEqual((out["message"]["level"], out["message"]["body"]),
                         ("warning", "Nothing was billed: This sale is posted at the day's close. Bill it back after "
                                     "the close."))
        self.assertEqual(self.shop.find("PP ICP Claim", "GEN-INS-PHD-26-0001")["status"], "Rejected")

    def test_the_doors_refusal_is_read_from_the_shops_answer(self):
        import urllib.error
        body = json.dumps({"_server_messages": json.dumps([json.dumps({"message": "Say why the claim is billed back."})])})
        err = urllib.error.HTTPError("https://shop.example/x", 417, "Expectation Failed", {}, io.BytesIO(body.encode()))
        self.assertEqual(app._refusal(err), "Say why the claim is billed back.")
        err = urllib.error.HTTPError("https://shop.example/x", 417, "Expectation Failed", {}, io.BytesIO(b"<html>"))
        self.assertEqual(app._refusal(err), "The payer door refused it.")

    def test_a_long_refusal_fits_the_doors_answer_and_a_broken_body_is_read_as_a_refusal(self):
        import urllib.error

        class Broken(io.BytesIO):
            def read(self, *a):
                raise OSError("timed out")
        long = json.dumps({"_server_messages": json.dumps([json.dumps({"message": "x" * 900})])}).encode()
        text = app._refusal(urllib.error.HTTPError("https://shop.example/x", 417, "E", {}, io.BytesIO(long)))
        self.assertLessEqual(len("Nothing was billed: " + text), 280)
        err = urllib.error.HTTPError("https://shop.example/x", 417, "E", {}, Broken())
        self.assertEqual(app._refusal(err), "The payer door refused it.")

    def test_the_shops_417_on_a_bill_back_comes_back_as_the_doors_words(self):
        import urllib.error
        import urllib.request
        body = json.dumps({"_server_messages": json.dumps([json.dumps({"message": "Bill back an amount above zero."})])})

        class Opener:
            def open(self, req, timeout=None):
                raise urllib.error.HTTPError(req.full_url, 417, "E", {}, io.BytesIO(body.encode()))
        keep = urllib.request.build_opener
        urllib.request.build_opener = lambda *a: Opener()
        try:
            got = app.ShopApi().bill_back("https://shop.example", "k:s", {"sale": "S"})
        finally:
            urllib.request.build_opener = keep
        self.assertEqual(got, {"refused": "Bill back an amount above zero."})

    def test_a_save_receives_nothing_of_the_record_and_a_refused_one_is_no_save(self):
        """A ``PUT`` is answered with the whole record, who made it too. ``bulk_update`` answers 200 to a refusal."""
        api, sent = app.ShopApi(), []
        api._call = lambda url, key, method, path, query=None, body=None, **k: sent.append((method, path, query, json.loads(body["docs"]), k)) or {"message": {"failed_docs": []}}
        self.assertIsNone(api.update("https://x", "k", "PP ICP Remittance", "R 1", {"status": "Matched", "lines": [{"name": "l1"}]}, wait=7))
        self.assertEqual(sent, [("POST", "/api/method/ivendnext_mpos.api.v1.bulk_update", None,
                                 [{"doctype": "PP ICP Remittance", "docname": "R 1", "status": "Matched", "lines": [{"name": "l1"}]}], {"wait": 7})])
        for answer in ({"message": {"failed_docs": [{"doc": {}, "exc": "TimestampMismatchError"}]}}, {}, {"message": None}, {"message": {}}):
            api._call = lambda *a, **k: answer
            self.assertRaises(app.ShopUnreadable, api.update, "https://x", "k", "PP ICP Claim", "C", {})

    def test_a_lines_price_is_asked_in_the_calls_body_and_an_answer_without_one_is_no_answer(self):
        api, sent = app.ShopApi(), []
        for answer, takes in (({"message": {"price_list_rate": 90.0, "item_name": "X"}}, 90.0), ({"message": {"item_name": "X"}}, None)):
            api._call = lambda url, key, method, path, query=None, body=None, **k: sent.append((method, path, query, body)) or answer
            self.assertEqual(api.line_price("https://x", "k", {"customer": "Ruth"}), takes)
        self.assertEqual(sent[0], ("POST", "/api/method/ivendnext_mpos.api.v1.get_item_details", None, {"args": {"customer": "Ruth"}}))
        for answer in ({}, {"message": None}, {"duplicate": True}):
            api._call = lambda *a, **k: answer
            self.assertRaises(app.ShopUnreadable, api.line_price, "https://x", "k", {})

    def test_a_ready_claim_cannot_be_billed_back(self):
        self.booked()
        self.build()
        out = self.call("/icp/press/billback", press("PP ICP Claim", "GEN-INS-PHD-26-0001"), "billback")[1]
        self.assertEqual(out["message"]["body"], "A claim that is Ready cannot become Billed to patient.")
        self.assertEqual(self.shop.billed, [])




class CountedOnce(Base):
    """Each line of a remittance counts once on its claim, however often Match is pressed. Claims
    A and B of 100.00 to claim, sent; every figure here is worked out by hand."""

    def setUp(self):
        super().setUp()
        for n in "AB":
            self.shop.add("PP ICP Claim", name=f"GEN-{n}", claim_ref=f"GEN-{n}", sale=n, sale_doctype="POS Invoice",
                          status="Submitted", payer="GEN-INS", payer_share="100.00", received="0", billed_back="0",
                          resubmissions=0, returns=None, member_number="GEN-000123", prescription="RX-77", lines=[{"line_id": "r1", "item_code": "I", "payer_share": "100.00"}])

    def remit(self, name, *lines, **kw):
        """A remittance as the clerk types it: ("A", 60) a payment, ("A", "card expired") a rejection."""
        rows = [{"name": f"{name}-{i}", "claim_ref": f"GEN-{c}", "paid": 0 if isinstance(p, str) else p,
                 "rejected": int(isinstance(p, str)), "reason": p if isinstance(p, str) else None}
                for i, (c, p) in enumerate(lines)]
        self.shop.add("PP ICP Remittance", **{"name": name, "payer": "GEN-INS", "status": "Open",
                                              "creation": "2026-10-23 10:00:00", "lines": rows} | kw)
        return self.shop.find("PP ICP Remittance", name)

    def match(self, name):
        return self.call("/icp/press/remit", press("PP ICP Remittance", name), "remit")[1]["message"]["body"]

    def test_a_line_that_names_no_claim_is_told_apart_whoever_matched_it(self):
        rem = self.remit("REM-1", ("NOPE", 60))
        body = press("PP ICP Remittance", "REM-1")
        body["context"]["lang"] = "ar"
        for _ in range(2):
            said = self.call("/icp/press/remit", body, "remit")[1]["message"]["body"]
            self.assertRegex(said, "[\u0600-\u06ff]")
        self.assertIn(app.words.AR[" 1 line names no claim of this payer: correct, save and press Match again."], said)
        self.assertEqual(rem["lines"][0]["result"], app.words.AR["Unmatched"])
        self.assertEqual(self.svc.seen(self.svc.shop, "GEN-NOPE"), {})         # no payment of anybody's
        self.assertIn("1 line names no claim", self.match("REM-1"))

    def claim(self, n="A"):
        return self.shop.find("PP ICP Claim", f"GEN-{n}")

    def is_(self, n, status, received):
        self.assertEqual((self.claim(n)["status"], Decimal(str(self.claim(n)["received"]))), (status, Decimal(received)))

    def bill(self, n="A"):
        """What *Bill to the customer* bills, or the words that refuse it."""
        self.call("/icp/press/billback", press("PP ICP Claim", f"GEN-{n}"), "billback")
        return self.shop.billed[-1]["amount"] if self.claim(n)["status"] == "Billed to patient" else None

    def settle(self, n="A"):
        """*Settle as it stands*: the answer's words."""
        return self.call("/icp/press/settle", press("PP ICP Claim", f"GEN-{n}"), "settle")[1]["message"]["body"]

    def test_a_second_press_counts_nothing_and_the_shortfall_is_billed_whole(self):
        for paid, status, left in ((100, "Paid", None), (60, "Short paid", "40.00"), (30, "Short paid", "70.00")):
            with self.subTest(paid=paid):
                self.setUp()
                self.remit("R1", ("A", paid))
                self.assertEqual([self.match("R1"), self.match("R1"), self.match("R1")], ["1 of 1 lines matched."] * 3)
                self.is_("A", status, paid)
                (line,) = self.shop.find("PP ICP Remittance", "R1")["lines"]
                self.assertEqual((line["expected"], line["result"]), ("100.00", status))
                self.assertEqual(self.bill(), left)

    def test_a_press_cut_off_half_way_is_finished_by_the_next(self):
        r = self.remit("R1", ("A", 30), ("B", 30))
        save = self.shop.update

        def cut(url, key, doctype, name, values, **k):
            if doctype == "PP ICP Remittance":                      # the claims are saved, the remittance is not
                raise app.ShopUnreadable("cut off")
            return save(url, key, doctype, name, values, **k)
        self.shop.update = cut
        code, _ = self.call("/icp/press/remit", press("PP ICP Remittance", "R1"), "remit")
        self.assertEqual((code, r["status"], r["lines"][0].get("result")), (503, "Open", None))
        self.is_("A", "Short paid", 30)
        self.shop.update = save
        self.assertEqual(self.match("R1"), "2 of 2 lines matched.")
        self.is_("A", "Short paid", 30)
        self.is_("B", "Short paid", 30)
        self.assertEqual([l["result"] for l in r["lines"]], ["Short paid (still 70.00 due)"] * 2)
        self.assertEqual((self.bill("A"), self.bill("B")), ("70.00", "70.00"))

    def test_a_large_remittance_stops_before_the_desk_does_and_the_next_presses_go_on(self):
        self.addCleanup(setattr, app, "AT_ONCE", app.AT_ONCE)
        app.AT_ONCE = 1
        r = self.remit("R1", ("A", 30), ("B", 30))
        clock, real, read = [0.0], app.time.monotonic, self.shop.get_list

        def slow(url, key, doctype, *a, **k):
            clock[0] += 4.0 * one_claim(doctype, *a)
            return read(url, key, doctype, *a, **k)
        self.shop.get_list, app.time.monotonic = slow, lambda: clock[0]
        self.addCleanup(setattr, app.time, "monotonic", real)
        self.shop.add("PP ICP Claim", **dict(self.claim("B"), name="GEN-C", claim_ref="GEN-C", sale="C"))
        r["lines"].append(dict(r["lines"][0], name="R1-2", claim_ref="GEN-C"))
        self.assertEqual(self.match("R1"), "2 of 3 lines matched. 1 claim left: press Match again.")
        self.assertEqual((r["status"], r["lines"][2]["result"]), ("Partly matched", None))
        self.assertEqual(self.match("R1"), "3 of 3 lines matched.")
        self.assertEqual(r["status"], "Matched")
        for n in "ABC":
            self.is_(n, "Short paid", 30)
        self.assertEqual(clock[0], 12.0)                # a claim counted, its line saying so, is not read again

    def test_a_claim_that_cannot_be_saved_waits_and_the_others_are_matched(self):
        r = self.remit("R1", ("A", 30), ("B", 30))
        save = self.shop.update

        def refuse(url, key, doctype, name, values, **k):
            if name == "GEN-A":
                raise app.ShopUnreadable("the shop answered 417")
            return save(url, key, doctype, name, values, **k)
        self.shop.update = refuse
        self.assertEqual(self.match("R1"), "1 of 2 lines matched. 1 claim left: press Match again.")
        self.assertEqual([l["result"] for l in r["lines"]], [None, "Short paid"])
        self.shop.update = save
        self.assertEqual(self.match("R1"), "2 of 2 lines matched.")
        self.is_("A", "Short paid", 30)
        self.is_("B", "Short paid", 30)

    def test_a_save_that_reached_the_store_but_did_not_answer_counts_once(self):
        r = self.remit("R1", ("A", 60))
        save = self.shop.update

        def lost(url, key, doctype, name, values, **k):
            save(url, key, doctype, name, values, **k)
            if doctype == "PP ICP Claim":
                raise app.ShopUnreadable("timed out")
        self.shop.update = lost
        self.assertEqual(self.match("R1"), "0 of 1 lines matched. 1 claim left: press Match again.")
        self.shop.update = save
        self.assertEqual((self.match("R1"), r["status"]), ("1 of 1 lines matched.", "Matched"))
        self.is_("A", "Short paid", 60)

    def test_a_claim_another_person_saved_meanwhile_waits_for_the_next_press(self):
        self.remit("R1", ("A", 60))
        self.remit("R2", ("A", 40))
        read, waiting = self.shop.get_list, ["R2"]

        def both(url, key, doctype, *a, **k):
            """R2 is matched at another desk between this press's read of the claim and its save."""
            got = read(url, key, doctype, *a, **k)
            if one_claim(doctype, *a) and waiting:
                self.match(waiting.pop())
            return got
        self.shop.get_list = both
        self.assertEqual(self.match("R1"), "0 of 1 lines matched. 1 claim left: press Match again.")
        self.is_("A", "Short paid", 40)
        self.assertEqual(self.match("R1"), "1 of 1 lines matched.")
        self.is_("A", "Paid", 100)

    def test_a_line_on_the_wrong_claim_corrected_moves_only_what_it_gave(self):
        self.remit("R0", ("A", 25))
        self.match("R0")
        r = self.remit("R1", ("A", 60))
        self.match("R1")
        self.is_("A", "Short paid", 85)
        r["lines"][0]["claim_ref"] = "GEN-B"
        self.assertEqual(self.match("R1"), "1 of 1 lines matched. A: Received was 85.00, now 25.00.")
        self.is_("A", "Short paid", 25)
        self.is_("B", "Short paid", 60)
        self.assertEqual((r["lines"][0]["expected"], r["lines"][0]["result"]), ("100.00", "Short paid"))
        self.assertEqual((self.bill("A"), self.bill("B")), ("75.00", "40.00"))

    def test_the_wrong_claim_goes_back_to_waiting_for_the_payer(self):
        for was in (100, 60, "card expired"):
            for sent_again in (0, 1):
                with self.subTest(was=was, sent_again=sent_again):
                    self.setUp()
                    self.claim().update(status="Resubmitted" if sent_again else "Submitted", resubmissions=sent_again)
                    r = self.remit("R1", ("A", was))
                    self.match("R1")
                    self.assertIn(self.claim()["status"], ("Paid", "Short paid", "Rejected"))
                    r["lines"][0]["claim_ref"] = "GEN-B"
                    self.match("R1")
                    self.is_("A", "Resubmitted" if sent_again else "Submitted", 0)
                    self.assertFalse(self.claim()["rejection_reason"])
                    self.assertIsNone(self.bill())                      # the payer has not answered it yet

    def test_a_second_rejection_on_the_wrong_claim_leaves_the_first_answered(self):
        self.remit("R1", ("A", "card expired"))
        self.match("R1")
        self.claim().update(status="Resubmitted", resubmissions=1)
        r = self.remit("R2", ("A", "not covered"))
        self.match("R2")
        self.is_("A", "Rejected", 0)
        r["lines"][0]["claim_ref"] = "GEN-B"
        self.assertEqual(self.match("R2"), "1 of 1 lines matched. A is Resubmitted.")
        self.is_("A", "Resubmitted", 0)
        self.is_("B", "Rejected", 0)

    def test_a_line_that_named_no_claim_corrected_counts_and_the_right_ones_do_not_count_again(self):
        r = self.remit("R1", ("A", 30), ("X", 60))
        self.assertEqual((self.match("R1"), r["status"]), (
            "1 of 2 lines matched. 1 line names no claim of this payer: correct, save and press Match again.", "Partly matched"))
        r["lines"][1]["claim_ref"] = "GEN-B"
        self.assertEqual((self.match("R1"), r["status"]), ("2 of 2 lines matched.", "Matched"))
        self.is_("A", "Short paid", 30)
        self.is_("B", "Short paid", 60)

    def test_an_amount_corrected_takes_the_place_of_the_first(self):
        r = self.remit("R1", ("A", 60))
        self.match("R1")
        for paid, status in ((70, "Short paid"), (100, "Paid"), (40, "Short paid")):
            r["lines"][0]["paid"] = paid
            self.match("R1")
            self.is_("A", status, paid)
            self.assertEqual(r["lines"][0]["expected"], "100.00")
        self.assertEqual(self.bill(), "60.00")

    def test_two_remittances_on_one_claim_add_once_each(self):
        for first, then, status, left in ((30, 50, "Short paid", "20.00"), (60, 40, "Paid", None)):
            with self.subTest(first=first):
                self.setUp()
                self.remit("R1", ("A", first))
                r2 = self.remit("R2", ("A", then))
                for name in ("R1", "R2", "R1", "R2"):
                    self.match(name)
                self.is_("A", status, first + then)
                self.assertEqual(Decimal(r2["lines"][0]["expected"]), 100 - first)
                self.assertEqual(self.bill(), left)

    def test_a_rejection_answered_by_sending_the_claim_again_does_not_reject_it_twice(self):
        self.remit("R1", ("A", "card expired"))
        self.match("R1")
        self.is_("A", "Rejected", 0)
        self.call("/icp/press/ready", press("PP ICP Claim", "GEN-A"), "ready")
        self.assertEqual((self.claim()["status"], self.claim()["resubmissions"]), ("Ready", 1))
        self.claim()["status"] = "Resubmitted"                      # the next claims file sends it
        self.assertEqual(self.match("R1"), "1 of 1 lines matched.")
        self.is_("A", "Resubmitted", 0)
        self.assertIsNone(self.bill())
        self.remit("R2", ("A", "not covered"))                      # the payer's own second answer still counts
        self.match("R2")
        self.is_("A", "Rejected", 0)
        self.assertEqual((self.claim()["rejection_reason"], self.bill()), ("not covered", "100.00"))

    def test_a_return_between_two_presses_keeps_its_note_and_the_customer_owes_the_rest(self):
        for corrected, left in ((60, "20.00"), (50, "30.00")):
            with self.subTest(corrected=corrected):
                self.setUp()
                r = self.remit("R1", ("A", 60))
                self.match("R1")
                c = self.claim()
                c.update(payer_share="80.00", returns=c["returns"] + "\nRET-1")
                r["lines"][0]["paid"] = corrected
                self.match("R1")
                self.is_("A", "Short paid", corrected)
                self.assertIn("RET-1", c["returns"].split("\n"))
                self.assertEqual(self.bill(), left)

    def test_a_remittance_deleted_and_keyed_again_counts_once(self):
        self.remit("R1", ("A", 60))
        self.match("R1")
        self.shop.rows("PP ICP Remittance").clear()
        self.remit("R2", ("A", 60))
        self.assertEqual(self.match("R2"), "1 of 1 lines matched.")
        self.is_("A", "Short paid", 60)

    def test_a_claim_billed_to_the_customer_is_never_reopened_only_said(self):
        r = self.remit("R1", ("A", 60))
        self.match("R1")
        self.assertEqual(self.bill(), "40.00")
        r["lines"][0]["claim_ref"] = "GEN-B"
        self.assertEqual(self.match("R1"), "1 of 1 lines matched. "
                         "A: Received was 60.00, now 0.00, already billed to the customer: check it.")
        self.is_("A", "Billed to patient", 0)

    def test_a_billed_claim_with_another_payment_left_is_not_reopened(self):
        self.remit("R0", ("A", 25))
        r = self.remit("R1", ("A", 35))
        self.match("R0")
        self.match("R1")
        self.assertEqual(self.bill(), "40.00")
        r["lines"][0]["claim_ref"] = "GEN-B"
        self.match("R1")
        self.is_("A", "Billed to patient", 25)

    def test_the_bill_waits_when_a_deleted_remittance_had_paid(self):
        self.remit("R1", ("A", 60))
        self.match("R1")
        self.shop.rows("PP ICP Remittance").clear()         # it was B's payment: deleted, and keyed again for B
        self.remit("R2", ("B", 60))
        self.match("R2")
        out = self.call("/icp/press/billback", press("PP ICP Claim", "GEN-A"), "billback")[1]["message"]
        self.assertEqual((out["body"], out["level"]), ("Nothing was billed: A: Received was 60.00, now 0.00. "
                         "Check the claim, then press again if it is still to bill.", "warning"))
        self.is_("A", "Submitted", 0)
        self.assertIsNone(self.bill())                      # the payer has not answered it
        self.assertEqual(self.bill("B"), "40.00")

    def test_a_short_paid_claim_is_settled_once_and_its_figures_stay(self):
        self.remit("R1", ("A", 60))
        self.match("R1")
        self.assertEqual(self.settle(), "A is Paid.")
        self.is_("A", "Paid", 60)                           # the 40.00 stays on the payer's account
        self.assertEqual(self.settle(), "Only a short-paid claim is settled as it stands.")
        self.assertEqual(self.match("R1"), "1 of 1 lines matched.")
        self.is_("A", "Paid", 60)
        self.assertIsNone(self.bill())

    def test_a_claim_whose_payment_was_deleted_since_is_not_settled(self):
        self.remit("R1", ("A", 60))
        self.match("R1")
        self.shop.rows("PP ICP Remittance").clear()
        self.assertTrue(self.settle().startswith("Nothing was settled: A: Received was 60.00, now 0.00."))
        self.is_("A", "Submitted", 0)

    def test_the_answers_name_a_claim_by_its_sales_number(self):
        for n in "AB":                                      # the clerk marks several, one after the other
            self.claim(n)["sale"] = f"WLD-26-00002{n}"
        self.remit("R1", ("A", "card expired"), ("B", "card expired"))
        self.match("R1")
        for n in "AB":
            out = self.call("/icp/press/ready", press("PP ICP Claim", f"GEN-{n}"), "ready")[1]["message"]
            self.assertEqual((out["body"], out["level"]), (f"WLD-26-00002{n} is Ready.", "info"))
        self.claim()["sale"], self.claim()["status"] = None, "Rejected"         # a claim that names no sale keeps its reference
        out = self.call("/icp/press/ready", press("PP ICP Claim", "GEN-A"), "ready")[1]["message"]
        self.assertEqual(out["body"], "GEN-A is Ready.")

    def test_a_claim_paid_after_all_is_paid_whatever_a_second_remittance_rejected(self):
        r = self.remit("R1", ("A", 40))
        self.remit("R2", ("A", "the rest is not covered"))
        self.match("R1")
        self.match("R2")
        self.is_("A", "Short paid", 40)
        r["lines"][0]["paid"] = 100
        self.match("R1")
        self.is_("A", "Paid", 100)
        self.assertEqual(r["lines"][0]["result"], "Paid")
        r["lines"][0]["paid"] = 70                          # and paid in part, it is short paid, not rejected
        self.match("R1")
        self.is_("A", "Short paid", 70)

    def test_a_rejection_ticked_by_mistake_and_made_ready_is_put_right_whole(self):
        r = self.remit("R1", ("A", "ticked by mistake"))
        self.match("R1")
        self.call("/icp/press/ready", press("PP ICP Claim", "GEN-A"), "ready")
        self.assertEqual((self.claim()["status"], self.claim()["resubmissions"]), ("Ready", 1))
        r["lines"][0].update(rejected=0, paid=100)
        self.match("R1")
        self.is_("A", "Paid", 100)                          # never in the next file
        self.assertEqual(self.claim()["resubmissions"], 0)

    def test_a_rejected_line_added_to_a_matched_remittance_rejects_a_claim_sent_again(self):
        self.claim().update(status="Resubmitted", resubmissions=1)
        r = self.remit("R1", ("B", 100))
        self.match("R1")
        r["lines"].append(dict(r["lines"][0], name="R1-1", claim_ref="GEN-A", paid=0, rejected=1, reason="again",
                               result=None))
        self.match("R1")
        self.is_("A", "Rejected", 0)

    def test_a_payment_on_a_claim_not_sent_yet_is_kept_and_comes_off_when_corrected(self):
        self.claim().update(status="Ready")
        self.remit("R0", ("A", 25))
        self.match("R0")
        r = self.remit("R1", ("A", 60))
        self.match("R1")
        self.is_("A", "Ready", 85)
        self.assertEqual(r["lines"][0]["result"], "Short paid recorded on a claim that is Ready: check it")
        r["lines"][0]["claim_ref"] = "GEN-B"
        self.match("R1")
        self.is_("A", "Ready", 25)

    def test_the_answer_fits_the_desks_window_whatever_changed(self):
        for i in range(30):
            self.shop.add("PP ICP Claim", **dict(self.claim(), name=f"GEN-{i}", claim_ref=f"GEN-{i}", sale=f"WLD-26-{i:06d}"))
        r = self.remit("R1", *[(i, 60) for i in range(30)])
        self.match("R1")
        for l in r["lines"]:
            l["claim_ref"] = "GEN-X"
        body = self.match("R1")
        self.assertLessEqual(len(body), 280)
        self.assertIn("30 lines name no claim of this payer", body)
        self.assertRegex(body, r"now 0\.00\. \d+ more claims changed\.$")

    def test_a_claim_billed_to_the_customer_is_said_first(self):
        for i in range(30):
            self.shop.add("PP ICP Claim", **dict(self.claim(), name=f"GEN-{i}", claim_ref=f"GEN-{i}", sale=f"WLD-26-{i:06d}"))
        r = self.remit("R1", *[(i, 60) for i in range(30)])
        self.match("R1")
        self.bill(29)
        for l in r["lines"]:
            l["claim_ref"] = "GEN-X"
        self.assertIn("WLD-26-000029: Received was 60.00, now 0.00, already billed to the customer: check it.",
                      self.match("R1"))

    def test_every_press_goes_on_even_where_the_remittances_own_save_fails(self):
        self.addCleanup(setattr, app, "AT_ONCE", app.AT_ONCE)
        app.AT_ONCE = 1
        self.remit("R1", ("A", 30), ("B", 30))
        clock, real, read, save = [0.0], app.time.monotonic, self.shop.get_list, self.shop.update

        def slow(url, key, doctype, *a, **k):
            clock[0] += 7.0 * one_claim(doctype, *a)               # one claim a press
            return read(url, key, doctype, *a, **k)

        def never(url, key, doctype, name, values, **k):
            if doctype == "PP ICP Remittance":
                raise app.ShopUnreadable("timed out")
            return save(url, key, doctype, name, values, **k)
        self.shop.get_list, self.shop.update, app.time.monotonic = slow, never, lambda: clock[0]
        self.addCleanup(setattr, app.time, "monotonic", real)
        for _ in range(2):
            self.call("/icp/press/remit", press("PP ICP Remittance", "R1"), "remit")
        self.is_("A", "Short paid", 30)
        self.is_("B", "Short paid", 30)

    # ── claims an earlier version counted: Received with no note of what it holds

    def before(self, received, status, *lines, **kw):
        """A remittance an earlier version matched (as often as it was pressed), and claim A as it left it."""
        r = self.remit("R1", *lines, status="Matched")
        for l in r["lines"]:
            l.update(result=status)
        self.claim().update(received=received, status=status, **kw)

    def test_a_claim_counted_twice_before_is_put_right_by_the_next_press(self):
        self.before(120, "Paid", ("A", 60))
        self.assertEqual(self.match("R1"), "1 of 1 lines matched. A: Received was 120.00, now 60.00.")
        self.is_("A", "Short paid", 60)
        self.assertEqual((self.match("R1"), self.bill()), ("1 of 1 lines matched.", "40.00"))

    def test_a_claim_counted_once_before_is_not_counted_again(self):
        self.before(60, "Paid", ("A", 60))                          # settled as it stands
        self.assertEqual(self.match("R1"), "1 of 1 lines matched.")
        self.is_("A", "Paid", 60)

    def test_a_later_payment_of_a_claim_counted_before_adds_to_what_the_first_paid(self):
        self.before(120, "Paid", ("A", 60))
        self.remit("R2", ("A", 15))
        self.assertEqual(self.match("R2"), "1 of 1 lines matched. A: Received was 120.00, now 75.00.")
        self.is_("A", "Short paid", 75)
        self.match("R1")
        self.is_("A", "Short paid", 75)

    def test_a_rejection_matched_before_and_answered_does_not_reject_again(self):
        self.before(0, "Rejected", ("A", "card expired"), resubmissions=1)
        self.claim()["status"] = "Resubmitted"
        self.match("R1")
        self.is_("A", "Resubmitted", 0)

    def test_a_rejection_answered_stays_answered_when_the_remittance_is_known_by_another_claim(self):
        # B was rejected and sent again under an earlier version; A's note names the old remittance before it is pressed
        self.before(120, "Paid", ("A", 60), ("B", "card expired"))
        self.claim("B").update(status="Resubmitted", resubmissions=1)
        self.remit("R2", ("A", 10))
        self.match("R2")
        self.match("R1")
        self.is_("A", "Short paid", 70)
        self.is_("B", "Resubmitted", 0)

    def test_a_claim_an_earlier_version_rejected_twice_waits_for_the_payer_again(self):
        self.before(0, "Rejected", ("A", "card expired"), resubmissions=1)
        self.assertEqual(self.match("R1"), "1 of 1 lines matched. A is Resubmitted.")
        self.is_("A", "Resubmitted", 0)

    def test_nothing_is_billed_from_what_an_earlier_version_counted_wrong(self):
        for received, status, line, kw, then, left in (
                (60, "Short paid", ("A", 30), {}, ("Short paid", 30), "70.00"),             # 30 counted twice
                (120, "Paid", ("A", 60), {}, ("Short paid", 60), "40.00"),
                (60, "Short paid", ("B", 30), {}, ("Submitted", 0), None),                  # its line was B's, corrected
                (0, "Rejected", ("A", "expired"), {"resubmissions": 1}, ("Resubmitted", 0), None)):
            with self.subTest(received=received, line=line):
                self.setUp()
                self.before(received, status, line, **kw)
                self.assertIsNone(self.bill())
                self.is_("A", *then)
                self.assertEqual(self.bill(), left)

    def test_nothing_is_settled_from_what_an_earlier_version_counted_wrong(self):
        only = "Only a short-paid claim is settled as it stands."
        for received, status, line, kw, said, then, again, end in (
                (60, "Short paid", ("A", 30), {}, "A: Received was 60.00, now 30.00", ("Short paid", 30),    # 30 counted twice
                 "A is Paid.", ("Paid", 30)),
                (120, "Paid", ("A", 60), {}, "A: Received was 120.00, now 60.00", ("Short paid", 60),
                 "A is Paid.", ("Paid", 60)),
                (60, "Short paid", ("B", 30), {}, "A: Received was 60.00, now 0.00", ("Submitted", 0),        # its line was B's, corrected
                 only, ("Submitted", 0)),
                (0, "Rejected", ("A", "expired"), {"resubmissions": 1}, "A is Resubmitted", ("Resubmitted", 0),
                 only, ("Resubmitted", 0))):
            with self.subTest(received=received, line=line):
                self.setUp()
                self.before(received, status, line, **kw)
                self.assertEqual(self.settle(), f"Nothing was settled: {said}. Check the claim, then press again if it is "
                                                "still to settle.")
                self.is_("A", *then)
                self.assertEqual(self.settle(), again)
                self.is_("A", *end)

    def test_a_claim_an_earlier_version_rejected_once_is_billed_at_the_first_press(self):
        self.before(0, "Rejected", ("A", "expired"))
        self.assertEqual(self.bill(), "100.00")

    def test_a_press_an_earlier_version_left_half_done_counts_once(self):
        r = self.remit("R1", ("A", 60), ("B", 30))                  # its status is still Open, its lines blank
        self.claim().update(received=60, status="Short paid")
        self.assertEqual(self.match("R1"), "2 of 2 lines matched.")
        self.is_("A", "Short paid", 60)
        self.is_("B", "Short paid", 30)
        self.assertEqual(r["status"], "Matched")


class AsTheyStand(Base):
    """What a bill, a settlement and a claims file read when pressed: the remittances' lines as saved, and the returns
    booked, whether or not **Match** or **Build claims** was pressed since. Each sale is 100.00 to claim, 50.00 a unit."""

    remit, bill, settle, match = CountedOnce.remit, CountedOnce.bill, CountedOnce.settle, CountedOnce.match
    claim, is_, build = CountedOnce.claim, CountedOnce.is_, Claims.build

    def setUp(self):
        super().setUp()
        for n in "AB":
            self.shop.book(n, [{"name": f"{n}1", "item_code": "PHD-AMOX-500", "qty": 2, "uom": "Nos", "payer_share": "100.00",
                                "patient_share": "20.00", "payer_covered_qty": 2, "barcode": "0612345678901"}], payer_claim_ref=f"GEN-{n}")
        self.build()

    def give_back(self, n, name, qty=1, **kw):
        self.shop.book(name, [{"name": f"{name}1", "item_code": "PHD-AMOX-500", "qty": -qty, "uom": "Nos", "pos_invoice_item": f"{n}1",
                               "payer_back": f"-{50 * qty}.00"}], is_return=1, return_against=n, payer_claim_ref=f"GEN-{n}", **kw)

    def file(self):
        return self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")[1]["message"]["body"]

    def rows(self, i=-1):
        return {r["claim_ref"]: r["payer_share"] for r in csv.DictReader(io.StringIO(self.shop.rows("PP ICP Claim Batch")[i]["csv"]))}

    def billed(self, n="A"):
        return self.call("/icp/press/billback", press("PP ICP Claim", f"GEN-{n}"), "billback")[1]["message"]["body"]

    def test_a_line_corrected_and_not_matched_is_not_billed_or_settled(self):
        self.file()
        for to, due in ((65, "35.00"), (75, "25.00"), (100, None)):
            for press_it, done, to_do in ((self.billed, "billed", "bill"), (self.settle, "settled", "settle")):
                with self.subTest(to=to, press=done):
                    self.setUp()
                    self.file()
                    r = self.remit("R1", ("A", 70))
                    self.match("R1")
                    r["lines"][0]["paid"] = to
                    want = (f"Nothing was {done}: R1 has a line for this claim that is not matched as it stands now. Open R1, press "
                            f"Match, then press again if it is still to {to_do}.")
                    self.assertEqual([press_it(), press_it()], [want, want])
                    self.is_("A", "Short paid", 70)
                    self.assertEqual(self.shop.billed, [])
                    self.match("R1")
                    self.assertEqual(self.bill() if done == "billed" else self.settle(),
                                     due if done == "billed" else "A is Paid." if due else "Only a short-paid claim is settled as it stands.")
                    self.assertEqual(Decimal(str(self.claim()["received"])), to)

    def test_a_line_added_moved_or_rejected_since_waits_for_match_too(self):
        self.file()
        r = self.remit("R1", ("A", 60))
        self.match("R1")
        new = self.remit("R2", ("A", 40))
        self.assertIn("R2 has a line for this claim", self.billed())
        self.shop.rows("PP ICP Remittance").remove(new)
        r["lines"][0]["claim_ref"] = "GEN-B"                        # it names this claim no more
        self.assertIn("R1 has a line for this claim", self.billed())
        r["lines"][0].update(claim_ref="GEN-A", paid=0, rejected=1)
        self.assertIn("R1 has a line for this claim", self.settle())
        r["lines"][0].update(paid=60, rejected=0)
        self.remit("R3", ("A", 40), payer="OTHER")                 # another payer's is never counted, so never waited for
        self.assertEqual(self.bill(), "40.00")

    def test_a_line_corrected_after_the_bill_is_said_and_bills_nothing_more(self):
        self.file()
        r = self.remit("R1", ("A", 70))
        self.match("R1")
        self.assertEqual(self.billed(), "30.00 is owed by the customer again, on their own sale.")
        r["lines"][0]["paid"] = 65
        self.assertIn("R1 has a line for this claim", self.billed())
        self.assertIn("Received was 70.00, now 65.00, already billed to the customer: check it", self.match("R1"))
        self.assertEqual(self.billed(), "A claim that is Billed to patient cannot become Billed to patient.")
        self.assertEqual(len(self.shop.billed), 1)

    def test_goods_that_came_back_are_never_billed(self):
        for back, paid, due in ((2, 0, None), (1, 0, "50.00"), (1, 30, "20.00"), (1, 70, None)):
            for built in (0, 1):
                with self.subTest(back=back, paid=paid, built=built):
                    self.setUp()
                    self.file()
                    self.remit("R1", ("A", paid or "not covered"))
                    self.match("R1")
                    self.give_back("A", "A-RET", back)
                    if built:
                        self.build()
                    else:
                        self.assertEqual(self.billed(), f"Nothing was billed: A: the payer's share was 100.00, now {100 - 50 * back}.00. "
                                         "Check the claim, then press again if it is still to bill.")
                    self.assertEqual(self.bill(), due)
                    self.assertEqual(self.claim()["payer_share"], f"{100 - 50 * back}.00")
                    self.build()                                    # the feed brings the same return: it counts once
                    self.assertEqual(self.claim()["payer_share"], f"{100 - 50 * back}.00")

    def test_a_return_and_a_line_not_matched_are_both_put_right_before_the_bill(self):
        self.file()
        r = self.remit("R1", ("A", 20))
        self.match("R1")
        r["lines"][0]["paid"] = 30
        self.give_back("A", "A-RET")
        self.assertIn("the payer's share was 100.00, now 50.00", self.billed())
        self.assertIn("press Match", self.billed())
        self.match("R1")
        self.assertEqual(self.bill(), "20.00")                      # 100 less 50 that came back, less 30 paid

    def test_a_return_the_payer_paid_nothing_of_and_a_cancelled_one_hold_nothing_up(self):
        self.file()
        self.remit("R1", ("A", 70))
        self.match("R1")
        self.give_back("A", "A-RET1", 0)
        self.give_back("A", "A-RET2", docstatus=2)
        self.assertEqual(self.bill(), "30.00")

    def test_the_file_never_asks_for_goods_that_came_back(self):
        self.give_back("A", "A-RET")
        self.give_back("B", "B-RET", 2)
        self.assertIn("1 claims in ", self.file())
        self.assertEqual(self.rows(), {"A": "50.00"})
        self.assertEqual([self.claim(n)["status"] for n in "AB"], ["Submitted", "Returned"])
        self.build()
        self.assertEqual([self.claim(n)["payer_share"] for n in "AB"], ["50.00", "0.00"])

    def test_the_file_never_asks_for_goods_that_came_back_and_says_none_when_none_did(self):
        self.give_back("A", "A-RET")
        self.build()                                                # already on its claim
        self.assertNotIn("Returns", self.file())
        self.assertEqual(self.rows(), {"A": "50.00", "B": "100.00"})

    def test_a_sale_whose_booking_alone_was_cancelled_is_taken_out_of_the_file(self):
        self.shop.record_of("B").update(journal=None)
        self.assertIn("1 taken out: their sale was cancelled.", self.file())
        self.assertEqual((self.rows(), self.claim("B")["status"]), ({"A": "100.00"}, "Returned"))

    def test_only_the_newest_file_is_looked_at(self):
        """An earlier file names a claim that was rejected and is sent again: it is not one a press left behind."""
        self.shop.add("PP ICP Claim Batch", name="OLD", payer="GEN-INS", creation="2026-10-01 10:00:00", csv="claim_ref\nA\n")
        self.shop.add("PP ICP Claim Batch", name="NEW", payer="GEN-INS", creation="2026-11-01 10:00:00", csv="claim_ref\nZ\n")
        self.assertIn("2 claims in ", self.file())

    def test_a_short_paid_claim_whose_return_covers_the_rest_says_how_to_close_it(self):
        self.file()
        self.remit("R1", ("A", 70))
        self.match("R1")
        self.give_back("A", "A-RET")
        self.billed()
        self.assertEqual(self.billed(), "Nothing is left to bill back to the patient. Press Settle as it stands to close the claim.")
        self.assertEqual(self.settle(), "A is Paid.")

    def test_a_normal_month_end_has_no_new_step(self):
        self.assertRegex(self.file(), r"^2 claims in (\S+), 200\.00 to claim\. Download \1\.csv from its attachments and send it to the payer\.$")
        self.assertEqual(self.file(), "No claim of Generic Insurer is ready.")
        self.remit("R1", ("A", 100), ("B", 70))
        self.assertEqual(self.match("R1"), "2 of 2 lines matched.")
        self.assertEqual(self.bill("B"), "30.00")

    def test_a_press_cut_off_after_the_file_was_made_is_finished_by_the_next_and_no_claim_is_filed_twice(self):
        self.shop.add("PP ICP Claim Batch", name="LAST-MONTH", payer="GEN-INS", creation="2026-09-30 10:00:00", csv="claim_ref\nZ\n")
        self.shop.add("PP ICP Claim Batch", name="ANOTHER-PAYER", payer="OTHER", creation="2027-01-01 10:00:00", csv="claim_ref\nZ\n")
        self.shop.add("PP ICP Claim", name="OTHER-1", claim_ref="OTHER-1", sale="O1", sale_doctype="POS Invoice", payer="OTHER", status="Ready",
                      payer_share="50", received="0", lines=[{"line_id": "o", "payer_share": "50"}])
        save = self.shop.update

        def cut(url, key, doctype, name, values, **k):
            if name == "GEN-B":
                raise app.ShopUnreadable("cut off")
            return save(url, key, doctype, name, values, **k)
        self.shop.update = cut
        b = [self.file(), self.shop.rows("PP ICP Claim Batch")][1][-1]
        self.assertEqual([self.claim(n)["status"] for n in "AB"], ["Submitted", "Ready"])
        self.assertIn(f"1 claims of {b['name']} are not marked sent yet: press Make the claims file again before you send it.", self.file())
        self.shop.update = save
        self.shop.book("C", [{"name": "C1", "item_code": "PHD-AMOX-500", "qty": 1, "payer_share": "10.00", "patient_share": "0",
                              "barcode": "0612345678901"}], payer_claim_ref="GEN-C")
        self.build()                                                # a claim made since is not the cut-off file's
        self.assertEqual(self.file(), f"{b['name']} is complete: its last 1 claims are marked sent. If you have not sent it, download "
                                      f"{b['name']}.csv from its attachments, or copy The file (CSV), and send it. More claims are ready: press again.")
        self.assertEqual([(self.claim(n)["status"], self.claim(n).get("batch")) for n in "AB"], [("Submitted", b["name"])] * 2)
        self.file()
        self.assertEqual([self.rows(i) for i in (-2, -1)], [{"A": "100.00", "B": "100.00"}, {"C": "10.00"}])
        self.assertEqual(self.shop.find("PP ICP Claim", "OTHER-1")["status"], "Ready")         # another payer's, in no file of this one

    def test_an_invoice_made_in_desk_and_its_return_go_through_the_file_too(self):
        line = {"name": "D1", "item_code": "PHD-AMOX-500", "qty": 2, "payer_share": "80.00", "patient_share": "0", "barcode": "0612345678901"}
        self.shop.book("SINV-1", [line], "Sales Invoice", payer_claim_ref="GEN-D")
        self.build()
        self.shop.book("SINV-2", [{"name": "D2", "item_code": "PHD-AMOX-500", "qty": -1, "sales_invoice_item": "D1", "payer_back": "-40.00"}],
                       "Sales Invoice", is_return=1, return_against="SINV-1", payer_claim_ref="GEN-D")
        self.file()
        self.assertEqual(self.rows()["SINV-1"], "40.00")

    def test_a_claim_the_payer_paid_before_it_was_sent_again_is_left_out(self):
        self.file()
        self.remit("R1", ("A", "wrong number"), ("B", "wrong number"))
        self.match("R1")
        for n in "AB":
            self.call("/icp/press/ready", press("PP ICP Claim", f"GEN-{n}"), "ready")
        self.remit("R2", ("A", 100))
        self.match("R2")
        self.assertIn(" 1 left out: the payer has paid them.", self.file())
        self.assertEqual((self.rows(), self.claim()["status"]), ({"B": "100.00"}, "Paid"))

    def test_a_claim_never_sent_that_reads_paid_waits_for_a_person(self):
        self.remit("R1", ("A", 100))                                # perhaps another claim's, keyed by mistake
        self.match("R1")
        self.assertIn(" 1 left out: the payer has paid them.", self.file())
        self.assertEqual((self.rows(), self.claim()["status"]), ({"B": "100.00"}, "Ready"))

    def test_a_cancelled_sales_return_leaves_its_claim_at_nothing(self):
        self.give_back("B", "B-RET")
        self.shop.record_of("B").update(journal=None)
        self.file()
        self.assertEqual((self.claim("B")["status"], self.claim("B")["payer_share"]), ("Returned", "0"))

    def test_a_file_holds_so_many_claims_and_says_when_more_are_ready(self):
        self.addCleanup(setattr, app, "FILE_MOST", app.FILE_MOST)
        app.FILE_MOST = 1
        self.give_back("A", "A-RET")
        self.assertIn("1 claims in ", (said := self.file()))
        self.assertTrue(said.endswith(" More claims are ready: press again for the next file."), said)
        self.assertNotIn("More claims", self.file())
        self.assertEqual([self.rows(i) for i in (0, 1)], [{"A": "50.00"}, {"B": "100.00"}])

    def test_a_store_on_an_older_manifest_with_no_line_position_gets_its_file(self):
        read = self.shop.get_list

        def older(url, key, doctype, fields, *a, **k):
            if any("line_no" in f for f in fields):
                raise app.NoSuchField("the shop answered 417")
            return read(url, key, doctype, fields, *a, **k)
        self.shop.get_list = lambda *a, **k: (_ for _ in ()).throw(app.ShopUnreadable("TimeoutError: timed out")) if "lines.line_no as l_line_no" in a[3] else read(*a, **k)
        self.assertEqual(self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")[0], 503)      # slow, not refused: no file
        self.shop.get_list = older
        self.assertIn("2 claims in ", self.file())
        self.assertEqual([r["line"] for r in csv.DictReader(io.StringIO(self.shop.rows("PP ICP Claim Batch")[-1]["csv"]))], ["A1", "B1"])

    def test_a_store_on_an_older_manifest_with_no_line_position_bills_its_claim(self):
        self.file()
        read = self.shop.get_list
        self.remit("R1", ("A", 70))
        for l in self.claim()["lines"]:
            del l["line_no"]

        def older(url, key, doctype, fields, *a, **k):
            if any("line_no" in f for f in fields):
                raise app.NoSuchField("the shop answered 417")
            return read(url, key, doctype, fields, *a, **k)
        self.shop.get_list = older
        self.assertEqual(self.match("R1"), "1 of 1 lines matched.")
        self.assertEqual(self.bill(), "30.00")

    def test_a_claim_corrected_after_a_rejection_goes_in_a_second_file(self):
        self.file()
        self.remit("R1", ("A", "wrong number"))
        self.match("R1")
        self.call("/icp/press/ready", press("PP ICP Claim", "GEN-A"), "ready")
        self.assertIn("1 claims in ", self.file())                  # the last file names it, and it is not that file's
        self.assertEqual((self.rows(), self.claim()["status"]), ({"A": "100.00"}, "Resubmitted"))

    def test_the_marking_stops_before_the_desk_does(self):
        clock, real = [0.0], app.time.monotonic
        app.time.monotonic = lambda: clock[0]
        self.addCleanup(setattr, app.time, "monotonic", real)
        insert = self.shop.insert

        def slow(url, key, doctype, doc):
            clock[0] += 5.0
            return insert(url, key, doctype, doc)
        self.shop.insert = slow
        self.assertIn("2 claims of ", self.file())
        self.assertEqual({self.claim(n)["status"] for n in "AB"}, {"Ready"})
        self.assertIn("its last 2 claims are marked sent", self.file())
        self.assertEqual(len(self.shop.rows("PP ICP Claim Batch")), 1)

    def test_many_returns_wait_for_a_second_press_and_no_file_is_made_meanwhile(self):
        clock, real, handle = [0.0], app.time.monotonic, self.svc.handle_sale
        app.time.monotonic = lambda: clock[0]
        self.addCleanup(setattr, app.time, "monotonic", real)
        self.give_back("A", "A-RET")
        self.give_back("B", "B-RET")

        def slow(*a):
            clock[0] += 4.0
            return handle(*a)
        self.svc.handle_sale, reads = slow, self.shop.get_list

        def late(*a, **k):                                               # the reads before them can take the time as well: one is put on
            clock[0] += 5.0 * (a[2] == "PP ICP Payer")
            return reads(*a, **k)
        self.shop.get_list = late
        self.assertEqual(self.file(), "No file yet: 1 returns were put on their claims and 1 are left. Press again.")
        self.assertEqual(self.shop.rows("PP ICP Claim Batch"), [])
        self.assertIn("2 claims in ", self.file())
        self.assertEqual(self.rows(), {"A": "50.00", "B": "50.00"})

    def test_a_rejected_claim_the_payer_then_pays_whole_is_paid(self):
        self.file()
        self.remit("R1", ("A", "not covered"), ("B", "not covered"))
        self.match("R1")
        self.remit("R2", ("A", 100), ("B", 60))
        self.match("R2")
        self.is_("A", "Paid", 100)
        self.is_("B", "Rejected", 60)                               # part of it: the clerk may still send it again, or bill the rest
        self.assertEqual(self.bill("B"), "40.00")

    def test_a_rejected_claim_whose_goods_all_came_back_is_returned_and_never_sent_again(self):
        self.file()
        self.remit("R1", ("A", "not covered"))
        self.match("R1")
        self.give_back("A", "A-RET", 2)
        self.build()
        self.assertEqual(self.claim()["status"], "Returned")
        self.setUp()
        self.file()
        self.give_back("A", "A-RET", 2)
        self.build()
        self.remit("R1", ("A", "not covered"))
        self.match("R1")
        self.is_("A", "Returned", 0)                                # whichever came first
        self.remit("R2", ("B", "not covered"), ("B", 60))
        self.match("R2")
        self.claim("B").update(status="Rejected")
        self.give_back("B", "B-RET", 2)
        self.build()
        self.assertEqual(self.claim("B")["status"], "Rejected")     # the payer paid part of it: a person looks at it
        self.claim().update(status="Rejected")                      # as an earlier version left it
        out = self.call("/icp/press/ready", press("PP ICP Claim", "GEN-A"), "ready")[1]["message"]
        self.assertEqual(out["body"], "Nothing is left to claim: all of it came back.")

    def test_a_reads_address_fits_what_a_store_takes(self):
        sent = []
        api = app.ShopApi()
        api._call = lambda url, key, method, path, query=None, **k: sent.append(f"{method} {path}?{app.urllib.parse.urlencode(query)} HTTP/1.1") or {"data": []}
        svc = app.Service(conf(), api=api)
        shop = {"url": "https://x", "key": "k"}
        claims = [{"name": f"IVENDNEXT-PAYER-{i:04d}", "claim_ref": f"NORTHGATE-HEALTH-{i:032d}", "sale": f"WESTLANDS-2026-{i:06d}",
                   "sale_doctype": "POS Invoice", "payer": "P"} for i in range(500)]
        svc.booked(shop, claims)
        svc.payer_legs(shop, [{"event": "sale.booked", "doc_type": "POS Invoice", "doc_name": c["sale"]} for c in claims])
        svc.not_sent(shop, "NORTHGATE HEALTH INSURANCE")
        svc.list_prices(shop, {"price_list": "A price list"}, [{"item_code": f"MEDICINE-{i:06d}"} for i in range(200)], "2026-12-22", "C1")
        long = "\u0635" * 140                                    # the longest names a store can give, each letter eight bytes as sent
        svc.list_prices(shop, {"price_list": long}, [{"item_code": f"MEDICINE-{i:06d}"} for i in range(200)], "2026-12-22", long)
        self.assertGreater(len(sent), 20)
        self.assertLess(max(map(len, sent)), 4094)

    def test_random_months_bill_exactly_what_the_payer_owes_and_file_each_claim_once(self):
        """What is billed is always the sale's share less what came back, less what the remittances say, as they stand at
        the press; and every file asks for each claim at its share as it stands, once."""
        import random
        for seed in range(150):
            rnd = random.Random(seed)
            self.setUp()
            gave, filed, bills = {"A": 0, "B": 0}, {"A": 0, "B": 0}, 0
            for step in range(rnd.randint(4, 14)):
                n = rnd.choice("AB")
                does = rnd.choice(("remit", "fix", "back", "build", "match", "bill", "bill", "file", "file", "delete"))
                remits = self.shop.rows("PP ICP Remittance")
                if does == "remit":
                    self.remit(f"R{seed}-{step}", (n, rnd.choice((10, 20, 35.5, "no"))), (rnd.choice("AB"), rnd.choice((5, 15))))
                elif does == "fix" and remits:
                    rnd.choice(rnd.choice(remits)["lines"]).update(paid=rnd.choice((7, 12.25, 40)), rejected=0, claim_ref=f"GEN-{n}")
                elif does == "delete" and remits:
                    remits.remove(rnd.choice(remits))
                elif does == "back" and gave[n] < 2 and self.claim(n)["status"] != "Billed to patient":
                    gave[n] += 1
                    self.give_back(n, f"{n}-RET{gave[n]}")
                elif does == "build":
                    self.build()
                elif does == "match" and remits:
                    self.match(rnd.choice(remits)["name"])
                elif does == "file":
                    k = len(self.shop.rows("PP ICP Claim Batch"))
                    self.file()
                    if len(self.shop.rows("PP ICP Claim Batch")) > k:
                        for m, share in self.rows().items():
                            filed[m] += 1
                            self.assertEqual((filed[m], Decimal(share)), (1, 100 - 50 * gave[m]), seed)
                elif does == "bill" and self.bill(n) and len(self.shop.billed) > bills:
                    bills += 1
                    paid = sum(Decimal(str(l["paid"])) for r in remits for l in r["lines"] if l["claim_ref"] == f"GEN-{n}")
                    self.assertEqual(Decimal(self.shop.billed[-1]["amount"]), 100 - 50 * gave[n] - paid, (seed, step))


class MixedSale(Base):
    """ICP-KE-MIXED-SALE: one insured sale with a medicine on the plan's list and one off it. The plan pays its share of
    the listed line exactly as if it were sold alone; the off-list line is the customer's in full, on the same sale;
    every figure to the minor unit, through the door's own handler and into the claim."""

    VITC = {"line_id": "r3", "item_code": "PHD-VITC", "qty": 1, "amount": 30}     # on no list of the insurer
    build = Claims.build

    def shares(self, out):
        return [(l["line_id"], l["payer_share_minor"], l["patient_share_minor"]) for l in out["lines"]]

    def test_the_listed_lines_split_as_before_and_the_off_list_line_is_all_the_customers(self):
        for base in ([LINES[0]], LINES):
            alone = self.coverage(lines=base)[1]
            code, mixed = self.coverage(lines=base + [self.VITC])
            self.assertEqual((code, mixed["answer"]), (200, "cover"))
            self.assertEqual(self.shares(mixed), self.shares(alone) + [("r3", 0, 3000)])
            self.assertEqual(mixed["totals"], {"payer_share_minor": alone["totals"]["payer_share_minor"],
                                               "patient_share_minor": alone["totals"]["patient_share_minor"] + 3000,
                                               "total_minor": alone["totals"]["total_minor"] + 3000})
            self.assertEqual(mixed["totals"]["payer_share_minor"], sum(l[1] for l in self.shares(mixed)))
            self.assertEqual(mixed["totals"]["patient_share_minor"], sum(l[2] for l in self.shares(mixed)))
            self.assertEqual(mixed["totals"]["total_minor"], sum(door_line(l)["amount_minor"] for l in base + [self.VITC]))
            self.assertEqual(contract_errors("coverage_answer", mixed), [])
        self.assertEqual(self.shares(self.coverage(lines=[LINES[0], self.VITC])[1]), [("r1", 19200, 4800), ("r3", 0, 3000)])

    def test_zero_on_the_list_splits_the_sale_exactly_as_off_the_list(self):
        off = self.coverage(lines=LINES + [self.VITC])[1]
        self.shop.add("Item Price", item_code="PHD-VITC", price_list="Generic Insurer Prices", uom="Nos", price_list_rate=0)
        zero = self.coverage(lines=LINES + [self.VITC])[1]
        self.assertEqual((off["lines"][2]["reason"], zero["lines"][2]["reason"]), ("not_on_list", "zero_on_list"))
        self.assertEqual((self.shares(off), off["totals"]), (self.shares(zero), zero["totals"]))

    def test_the_payer_never_takes_more_than_the_rounded_total_with_a_line_off_the_list(self):
        plan = self.shop.find("PP ICP Plan", "Generic Silver")
        plan.update(copay_percent=0, invoice_upper_limit=0)
        self.shop.find("PP ICP Formulary", plan["formulary"])["rows"] = [{"item_group": "Prescription Medicines",
                                                                         "covered": 1}]
        lines = [dict(LINES[0], amount=240.03), dict(self.VITC, amount=0.01)]
        out = self.coverage(lines=lines, rounding_minor=-4)[1]          # the till rounds 240.04 to 240.00
        self.assertEqual(self.shares(out), [("r1", 24000, 3), ("r3", 0, 1)])
        self.assertEqual(out["totals"], {"payer_share_minor": 24000, "patient_share_minor": 4, "total_minor": 24004})
        self.assertEqual(contract_errors("coverage_answer", out), [])

    def test_a_whole_sale_discount_with_a_line_off_the_list_bills_the_plan_to_the_cent(self):
        # the measured Sandton sale (Door, above) plus a 10.00 line off the list with its 20% of the sale's discount:
        # the two listed lines answer exactly as without it; the off-list line, its discount and tax, is the customer's
        Door.whole_sale_discount_plan(self)
        listed = [Door.sale_line("r1", "PHD-AMOX-500", 2500, 500, 2300, 2000),
                  Door.sale_line("r2", "PHD-PARA-500", 3000, 600, 2760, 2400)]
        off = Door.sale_line("r3", "PHD-VITC", 1000, 200, 920, 800)
        alone = self.coverage(lines=listed, tax_included=False)[1]
        mixed = self.coverage(lines=listed + [off], tax_included=False)[1]
        self.assertEqual(alone["totals"], {"payer_share_minor": 3795, "patient_share_minor": 1265, "total_minor": 5060})
        self.assertEqual(self.shares(mixed), self.shares(alone) + [("r3", 0, 920)])
        self.assertEqual(mixed["totals"], {"payer_share_minor": 3795, "patient_share_minor": 2185, "total_minor": 5980})

    def test_the_invoice_limit_binds_on_the_listed_lines_only(self):
        # Generic Silver: 20% co-pay, the limit compared before the discount; the limit set to 100.00. Worked by hand:
        # amoxicillin 240.00 is listed, the plan covers 100.00 of it, the customer's 20% of that is 20.00, so the plan
        # pays 80.00; the customer pays 20.00 + the 140.00 over the limit = 160.00 on it, and the 30.00 off the list
        self.shop.find("PP ICP Plan", "Generic Silver").update(invoice_upper_limit=100)
        out = self.coverage(lines=[LINES[0], self.VITC])[1]
        self.assertEqual(self.shares(out), [("r1", 8000, 16000), ("r3", 0, 3000)])
        self.assertEqual(out["totals"], {"payer_share_minor": 8000, "patient_share_minor": 19000, "total_minor": 27000})
        self.assertEqual(contract_errors("coverage_answer", out), [])

    def test_a_sale_with_no_line_on_the_list_is_no_cover(self):
        for lines in ([self.VITC], [self.VITC, {"line_id": "r4", "item_code": "PHD-TRAM-50", "qty": 1, "amount": 180}]):
            code, out = self.coverage(lines=lines)
            self.assertEqual((code, out["answer"], out["code"]), (200, "no_cover", "pays_nothing"))
            self.assertEqual(contract_errors("coverage_answer", out), [])

    def book_mixed(self, name="WLD-26-000075"):
        out = self.coverage(sale_ref=name, lines=[LINES[0], self.VITC])[1]
        lines = door_lines(out, [LINES[0], self.VITC])        # each row's shares from the handler's own answer
        lines[1].update(qty=self.VITC["qty"], stock_qty=self.VITC["qty"])    # the sold quantity; none of it covered
        self.assertEqual((lines[1]["payer_share"], lines[1]["patient_share"]), ("0.00", "30.00"))
        self.shop.book(name, lines)
        return out

    def test_the_claim_bills_only_the_listed_lines_share_the_door_booked(self):
        out = self.book_mixed()
        self.assertEqual(self.build()[1]["message"]["body"], "1 claims made, 0 reduced by returns, 0 failed.")
        (c,) = self.shop.rows("PP ICP Claim")
        self.assertEqual([(l["line_no"], l["item_code"], l["payer_share"]) for l in c["lines"]],
                         [(1, "PHD-AMOX-500", "192.00")])
        self.assertEqual((c["payer_share"], c["total"]), ("192.00", "240.00"))
        self.assertEqual(Decimal(c["payer_share"]) * 100, out["totals"]["payer_share_minor"])
        self.call("/icp/press/file", press("PP ICP Payer", "GEN-INS"), "file")
        rows = list(csv.DictReader(io.StringIO(self.shop.rows("PP ICP Claim Batch")[0]["csv"])))
        self.assertEqual([(r["line"], r["item_code"], r["payer_share"]) for r in rows], [("1", "PHD-AMOX-500", "192.00")])

    def test_returning_the_whole_mixed_sale_gives_the_plan_back_its_share_only(self):
        # with no partial refunds the door demands every line back, the off-list line too; it gave the plan nothing
        self.book_mixed()
        self.build()
        self.shop.book("WLD-26-000075-RET", [
            {"name": "x1", "item_code": "PHD-AMOX-500", "qty": -2, "pos_invoice_item": "r1", "payer_back": "-192.00"},
            {"name": "x2", "item_code": "PHD-VITC", "qty": -1, "pos_invoice_item": "r3", "payer_back": "0"}],
            is_return=1, return_against="WLD-26-000075", payer_claim_ref="GEN-INS-WLD-26-000075")
        self.assertEqual(self.build()[1]["message"]["body"], "0 claims made, 1 reduced by returns, 0 failed.")
        c = self.shop.find("PP ICP Claim", "GEN-INS-WLD-26-000075")
        self.assertEqual((c["payer_share"], c["status"]), ("0.00", "Returned"))


class ManyShops(unittest.TestCase):
    """The App library's hosted copy: one service, many shops (tools/app_template/service/shops.py), the prefix
    IVENDNEXT ICP. A COPY of samples/s51_refund_rules/tests/test_service.py ManyShops' shape (a defect there is a
    defect here)."""
    A, B = "shop-a.ivendnext.com", "shop-b.ivendnext.com"

    def setUp(self):
        import shops
        import tempfile
        self.store = shops.FileStore(os.path.join(tempfile.mkdtemp(), "shops.json"))
        for site, n in ((self.A, "a"), (self.B, "b")):
            self.store.put(site, {"site": site, "url": f"https://{site}", "secrets": {
                "ivendnext_icp:sub:payer": f"payer-{n}", "user:icp@x": f"key-{n}:sec-{n}"}})
        self.store.put("shop-c.ivendnext.com", {"site": "shop-c.ivendnext.com", "url": "https://shop-c.ivendnext.com",
                                                "secrets": {"ivendnext_icp:sub:payer": "payer-c"}})   # no user key
        self.shop = FakeShop().generic()
        for c in self.shop.rows("Customer"):
            if "pp_icp_insurance_barred" in c:
                c["ivendnext_icp_insurance_barred"] = c.pop("pp_icp_insurance_barred")
        for dt in [d for d in list(self.shop.tables) if d.startswith("PP ICP ")]:
            self.shop.tables["IVENDNEXT ICP " + dt[len("PP ICP "):]] = self.shop.tables.pop(dt)
        self.svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_icp", "ICP_PREFIX": "IVENDNEXT ICP"}, store=self.store,
                               api=self.shop, now=lambda: NOW)

    def covers(self, secret, site, customer="C2"):
        body = {"point": "payer/1", "context": {"v": 1, "point": "payer", "call": "covers", "customer": customer,
                                                "date": "2026-10-23"}}
        raw = json.dumps(body).encode()
        ts = str(int(time.time()))
        sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        headers = {"X-iVendNext-Timestamp": ts, "X-iVendNext-Signature": sig}
        if site:
            headers[app.shops.SITE_HEADER] = site
        return self.svc.handle("POST", "/icp/payer", headers, raw)

    def test_each_shop_is_read_with_its_own_key_and_the_librarys_prefix(self):
        # C2 is barred under the library's field name (ivendnext_icp_insurance_barred), on either shop's own secret
        self.assertEqual(self.covers("payer-a", self.A)[1]["refused"]["code"], "barred")
        self.assertEqual(self.covers("payer-b", self.B)[1]["refused"]["code"], "barred")
        self.assertEqual(self.covers("payer-a", self.A, customer="C1")[1]["covers"][0]["plan"], "Generic Silver")

    def test_another_shops_secret_an_unknown_site_and_no_site_are_refused(self):
        self.assertEqual(self.covers("payer-b", self.A)[0], 401)
        self.assertEqual(self.covers("payer-a", "shop-z.ivendnext.com")[0], 401)
        self.assertEqual(self.covers("payer-a", None)[0], 401)

    def test_a_shop_without_its_integration_key_is_a_503_the_door_reads_as_no_cover(self):
        self.assertEqual(self.covers("payer-c", "shop-c.ivendnext.com")[0], 503)


class TestCall(ReadingPoint, unittest.TestCase):
    """The test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py), with the tests every point that reads the site shares."""
    ROUTES = {p: (k, SECRETS[k]) for p, (k, _point) in app.ROUTES.items()}          # every signed point route of the service
    READS = {p: {"POS Invoice", "Sales Invoice", "Retail Payer Record", "PP ICP Payer", "PP ICP Member"} | ({"PP ICP Plan", "PP ICP Formulary", "Customer", "Item", "Item Price", "Price List"} if p == "/icp/payer" else {"PP ICP Claim", "PP ICP Claim Batch", "PP ICP Remittance"})
             for p in app.ROUTES}

    def make(self, url):
        return app.Service(conf(IVN_SHOP_URL=url))

    def warm(self):
        self.svc.local.t0 = -1000.0                     # a sale long over, on the same thread: its time is not this call's

    def test_read_on_item_taken_away_brings_no_error_and_is_said(self):
        self.site.data = {"Item": [{"name": "PHD-AMOX-500", "item_group": "Prescription Medicines"}]}
        self.not_connected("/icp/payer", SECRETS["payer"])


if __name__ == "__main__":
    unittest.main()
