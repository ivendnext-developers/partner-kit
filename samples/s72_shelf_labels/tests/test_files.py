"""S72's price files against a stand-in for the retailer's iVendNext. The scale file: only from the till's own answer that names its
list's money, only in the till's own money, each item the till would not charge as printed left out and named, whole or untouched, and
never emptied into a scale. The label file: the lists' own rows, whole each morning, brought up to date each hour. The record: made
once, written only when something moved and once a morning, *Tell* never read. The pass: a site on an earlier version, a store that
fails, a pass cut short. The collecting script: every file, whole, never an empty one, and an error when one stops.

    python3 -m unittest discover -s samples/s72_shelf_labels/tests -p 'test_*.py'
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import tempfile
import unittest
import unittest.mock
import urllib.parse

from test_service import SAMPLE, Shop, app, at, slp        # first: it names the sample's folders
import pricefiles as pf  # noqa: E402,I001

_spec = importlib.util.spec_from_file_location("price_files", os.path.join(SAMPLE, "collect", "price_files.py"))
script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(script)
KEPT = re.compile(r"<[a-zA-Z][^>]*>")


class FileShop(Shop):
    """``Shop`` with the price file's record, a paged list read and a till of either release (``new_till``)."""

    def __init__(self):
        super().__init__()
        self.new_till, self.list_money, self.old_site = True, None, False
        self.saves: list = []
        self.leave_out: set = set()                     # items the till does not answer for, without saying why
        self.put("POS Profile", "Store 1 POS", warehouse="Store 1", selling_price_list="Retail", currency="USD")
        self.db["Warehouse"]["Store 1"].update({pf.SCALE_TICK: 1, pf.LABEL_TICK: 0})
        for code in ("A", "B", "Z"):
            self.db["Item"][code].update(is_stock_item=1, disabled=0, has_variants=0)
        self.scale_item("OLV", "Olives", 12.5, plu="101", life=5)
        self.scale_item("MNC", "Mince", 9.99, plu="102")

    def scale_item(self, code, name, price, unit="Kg", store="Store 1", plu=None, life=0, weighed=1, stock=1, **more):
        self.put("Item", code, item_name=name, stock_uom=unit, sales_uom=None, disabled=0, has_variants=0, is_stock_item=stock,
                 shelf_life_in_days=life, custom_is_weighted_item=weighed, custom_barcode_mask=None, **{pf.SCALE_NO: plu}, **more)
        if stock:
            self.put("Bin", f"{code}-{store}", item_code=code, warehouse=store)
        self.till[code] = price

    def rows(self, doctype, fields, filters, or_filters=None, parent="", group_by="", limit=0, order_by=""):
        new = {pf.LABEL_TICK, pf.SCALE_TICK, pf.SCALE_NO}
        if self.old_site and (new & set(fields) or doctype == pf.FILE):
            raise app.TenantError(f"GET {doctype} -> HTTP 417", 417, "DataError")
        if fields == ["count(name) as n"]:
            return [{"n": len(super().rows(doctype, ["name"], filters, or_filters, parent))}]
        filters = [f for f in filters if f[0] != "parenttype"]
        got = super().rows(doctype, fields, filters, or_filters, parent, group_by)
        if order_by == "name asc":
            got = sorted(got, key=lambda r: r["name"])
        return got[:limit] if limit else got

    def call(self, name, body):
        if name == "bulk_update":
            self.calls.append(("call", name))
            (doc,) = json.loads(body["docs"])
            self.saves.append(doc)
            if self.fail.pop("save", None):
                return {"failed_docs": [{"doc": doc, "exc": "ValidationError"}]}
            self.db[doc["doctype"]][doc["docname"]].update({k: v for k, v in doc.items() if k not in ("doctype", "docname")})
            return {"failed_docs": []}
        got = super().call(name, body)
        if name == "item_prices":
            got["items"] = [r for r in got["items"] if r["item_code"] in self.db["Item"] and r["item_code"] not in self.leave_out]
            if self.new_till:
                got.update(price_list="Retail", price_list_currency=self.currency if self.list_money is None else self.list_money)
        return got

    def file(self, kind=pf.SCALES, store="Store 1"):
        return next(r for r in self.db.get(pf.FILE, {}).values() if (r["store"], r["kind"]) == (store, kind))

    def table(self, kind=pf.SCALES, store="Store 1"):
        return pf.rows_of(self.file(kind, store).get("price_file"))

    def said(self, kind=pf.SCALES, store="Store 1"):
        return (self.file(kind, store).get("left_out") or "").split("\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.now, self.shop, self.tick = at("2026-12-15T09:00:00"), FileShop(), 0.0
        self.svc = app.Service({"IVN_SHOP_URL": "https://chain.example.com", "IVN_SHOP_KEY": "k:s"}, tenant=self.shop, now=lambda: self.now,
                               clock=lambda: self.tick)

    def run_at(self, when, seconds=900):
        self.now = at(when)
        with contextlib.redirect_stdout(io.StringIO()) as log:
            out = self.svc.pass_all(seconds)["chain.example.com"]
        self.log = log.getvalue()
        return out.get("files")


def by_name(app, real):
    """A site's list reads once the app's role has lost *Read* on Item: 200, each item by its name and a few words, through the service's own door."""
    def rows(doctype, fields, filters, *a, **k):
        got = real(doctype, fields, filters, *a, **k)
        if doctype != "Item":
            return got
        with unittest.mock.patch.object(app.Tenant, "_data", return_value=[{f: r[f] for f in ("name", "item_name", "item_group") if f in r} for r in got]):
            return app.Tenant("https://x.example", "k", "s").rows(doctype, fields, [])
    return rows


class ScaleTest(Base):
    def test_a_list_without_a_field_that_was_asked_for_is_a_right_lost(self):
        """What a site answers an app whose role has lost *Read* on Item: 200, the names, and no error."""
        door, names = app.Tenant("https://x.example", "k", "s"), [{"name": "A", "item_name": "A"}]
        with unittest.mock.patch.object(app.Tenant, "_data", return_value=names):
            self.assertEqual(door.rows("Item", ["name", "item_name"], []), names)
            with self.assertRaises(app.TenantError) as e:
                door.rows("Item", ["name", "stock_uom"], [])
        self.assertEqual(e.exception.code, 403)

    def prices(self, **kw):
        return {r["item"]: r["price"] for r in self.shop.table(**kw)}

    def left(self, item, words):
        """The item is not in the file, and *Left out* has these words."""
        self.run_at("2026-12-15T09:00:00")
        self.assertNotIn(item, self.prices())
        self.assertIn(words, self.shop.said())
        self.assertIn("MNC", self.prices())                     # and nothing else suffers for it

    def test_a_store_with_the_tick_has_a_file_of_its_counter_items_at_the_tills_answer(self):
        self.shop.put("Item Barcode", "o", parent="OLV", barcode="2000101", uom="Kg")
        self.assertEqual(self.run_at("2026-12-15T09:00:00"), {"files": 1, "failed": 0, "waiting": 0})
        f = self.shop.file()
        self.assertEqual((f["item_rows"], f["made_at"], f["left_out"]), (2, "2026-12-15 09:00:00", ""))
        self.assertEqual(f["price_file"], "store,plu,item,barcode,name,unit,price,currency,shelf_life_days\r\n"
                         "Store 1,102,MNC,,Mince,kg,9.99,USD,\r\nStore 1,101,OLV,2000101,Olives,kg,12.50,USD,5\r\n")

    def test_without_the_items_figures_the_scales_keep_their_file(self):
        self.run_at("2026-12-15T09:00:00")
        was, real = dict(self.shop.file()), self.shop.rows

        self.shop.rows = by_name(app, real)
        self.run_at("2026-12-16T09:00:00")
        now = self.shop.file()
        self.assertEqual({k: now[k] for k in ("price_file", "item_rows", "made_at")}, {k: was[k] for k in ("price_file", "item_rows", "made_at")})
        self.assertEqual((now["left_out"], now["left_out_at"][:16]), (pf.NO_RIGHT, "2026-12-16 09:00"))        # the bell rings on this field
        saves = len(self.shop.saves)
        self.run_at("2026-12-16T10:00:00")
        self.assertEqual(len(self.shop.saves), saves)                   # said once
        self.shop.rows = real
        self.run_at("2026-12-16T10:05:00")
        self.assertEqual((len(self.shop.table()), self.shop.file()["left_out"], self.shop.file()["made_at"]), (2, "", "2026-12-16 10:05:00"))

    def test_the_price_is_the_tills_and_never_a_rows(self):
        self.shop.price("row", "OLV", 3.33, "2026-12-15 08:30:00.000000")
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual(self.prices()["OLV"], "12.50")

    def test_a_till_that_does_not_name_its_lists_money_makes_no_file_and_the_record_says_why(self):
        self.shop.new_till = False
        self.run_at("2026-12-15T09:00:00")
        f = self.shop.file()
        self.assertEqual((f.get("price_file"), f["item_rows"], f.get("made_at"), f["left_out"]), ("", 0, None, pf.NOT_YET))
        saves = len(self.shop.saves)
        self.run_at("2026-12-16T10:00:00")
        self.assertEqual(len(self.shop.saves), saves)           # said once
        self.shop.new_till = True                               # the update, and nothing pressed
        self.run_at("2026-12-16T11:00:00")
        self.assertEqual((self.shop.file()["item_rows"], self.shop.file()["left_out"]), (2, ""))

    def test_a_till_before_27_1_0_is_known_with_no_item_to_ask_for_too(self):
        self.shop.new_till = False
        for c in ("OLV", "MNC"):
            del self.shop.db["Item"][c]
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual(self.shop.said(), [pf.NOT_YET])

    def test_a_list_in_another_money_or_none_makes_no_file(self):
        for money, words in (("EUR", pf.OTHER_MONEY.format("EUR", "USD")), ("", pf.NO_LIST)):
            self.shop.list_money = money
            self.run_at("2026-12-15T09:00:00")
            self.assertEqual((self.shop.table(), self.shop.said()), ([], [words]))

    def test_the_stores_tills_sell_from_one_list_in_one_money_or_there_is_no_file(self):
        for name, more in (("Fresh POS", {"selling_price_list": "Fresh", "currency": "USD"}), ("Euro POS", {"selling_price_list": "Retail", "currency": "EUR"})):
            self.shop.put("POS Profile", name, warehouse="Store 1", **more)
            self.run_at("2026-12-15T09:00:00")
            self.assertEqual(self.shop.said(), [pf.TWO_LISTS.format(f"{name}, Store 1 POS")])
            self.shop.db["POS Profile"][name]["disabled"] = 1
            self.run_at("2026-12-15T09:30:00")
            self.assertEqual(len(self.shop.table()), 2)         # a disabled profile sells nothing

    def test_a_store_with_no_till_has_no_scale_file(self):
        self.shop.db["POS Profile"]["Store 1 POS"]["disabled"] = 1
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual(self.shop.said(), [pf.NO_TILL])

    def test_an_item_the_till_reads_no_label_price_for_is_left_out(self):
        self.shop.scale_item("BGL", "Bagels", 0.8, unit="Nos", plu="7", weighed=0)
        self.left("BGL", "Bagels: not weighed and linked to no barcode mask, so the till would not read the price on its label. Link the "
                  "item to its barcode mask, or take its scale number off.")
        self.shop.db["Item"]["BGL"]["custom_barcode_mask"] = "SCALE-20"
        self.run_at("2026-12-15T10:00:00")
        self.assertEqual([(r["unit"], r["price"]) for r in self.shop.table() if r["item"] == "BGL"], [("pc", "0.80")])

    def test_an_item_sold_by_default_in_another_unit_is_left_out_and_a_weighed_one_is_not(self):
        self.shop.scale_item("BGL", "Bagels", 0.8, unit="Nos", plu="7", weighed=0)
        self.shop.db["Item"]["BGL"].update(custom_barcode_mask="SCALE-20", sales_uom="Pack of 6")
        self.shop.db["Item"]["OLV"]["sales_uom"] = "Tub"
        self.left("BGL", "Bagels: sold by default in Pack of 6. A scale prices one kilogram, pound or piece: clear its Default Sales Unit "
                  "of Measure, or take its scale number off.")
        self.assertIn("OLV", self.prices())

    def test_an_item_kept_in_another_unit_is_left_out(self):
        self.shop.scale_item("SAF", "Saffron", 4, unit="Gram")
        self.left("SAF", "Saffron: kept in Gram. A scale needs kg, lb or a piece: make an item that is kept by the kilogram, or take this one off the scale.")

    def test_an_item_with_no_price_is_left_out(self):
        self.shop.scale_item("NEW", "Feta", 0)
        self.left("NEW", "Feta: no price at this store's till.")

    def test_a_price_with_more_decimals_than_the_till_keeps_is_left_out(self):
        self.shop.scale_item("PAR", "Parma ham", 12.346)
        self.left("PAR", "Parma ham: its price, 12.346, has more than 2 decimals, which is all your money keeps. Give it a price with no more.")
        self.shop.db["System Settings"]["System Settings"]["currency_precision"] = "3"
        self.run_at("2026-12-15T10:00:00")
        self.assertEqual((self.prices()["PAR"], self.prices()["OLV"]), ("12.346", "12.500"))

    def test_a_disabled_item_and_a_template_are_on_no_scale(self):
        self.shop.scale_item("OLD", "Retired cheese", 8)
        self.shop.scale_item("TMP", "Any cheese", 8)
        self.shop.db["Item"]["OLD"]["disabled"] = self.shop.db["Item"]["TMP"]["has_variants"] = 1
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual(sorted(self.prices()), ["MNC", "OLV"])

    def test_the_unit_is_written_as_a_scale_reads_it(self):
        for n, (unit, said) in enumerate((("Pound", "lb"), ("Lbs", "lb"), ("KG", "kg"), ("Each", "pc"))):
            self.shop.scale_item(f"U{n}", f"Unit {n}", 2, unit=unit)
            self.run_at(f"2026-12-15T09:0{n}:00")
            self.assertEqual({r["item"]: r["unit"] for r in self.shop.table()}[f"U{n}"], said)

    def test_two_answers_of_one_till_that_differ_leave_the_file_as_it_was(self):
        for n in range(501):
            self.shop.scale_item(f"M{n:03d}", f"Item {n}", 2)
        self.run_at("2026-12-15T09:00:00")
        was, real, turn = dict(self.shop.file()), self.shop.call, []
        for key in ("price_list_currency", "price_list"):               # another money, or another list in the same money
            turn.clear()

            def other(name, body, key=key):
                got = real(name, body)
                if name == "item_prices":
                    turn.append(1)
                    got.update({key: "EUR"} if len(turn) == 2 else {})
                return got
            self.shop.call = other
            self.assertEqual(self.run_at("2026-12-15T10:00:00")["failed"], 1, key)
            self.assertEqual(self.shop.file(), was)

    def test_two_items_with_one_scale_number_are_both_left_out(self):
        self.shop.scale_item("LMB", "Lamb", 15, plu="0101")
        self.left("LMB", "Lamb and Olives have the same scale number, 0101. Neither is in the file: give each its own.")
        self.assertNotIn("OLV", self.prices())

    def test_a_scale_number_that_is_another_items_code_or_barcode_leaves_both_out(self):
        self.shop.put("Item Barcode", "m1", parent="LMB", barcode="99", uom="Kg")
        self.shop.put("Item Barcode", "m2", parent="LMB", barcode="00101", uom="Box")            # not the one in the file's column
        self.shop.scale_item("LMB", "Lamb", 15)
        self.left("LMB", "Olives' scale number, 101, is Lamb's barcode. Neither is in the file: change the number.")
        self.shop.db["Item Barcode"].clear()
        self.shop.db["Item"]["OLV"][pf.SCALE_NO] = "lmb"
        self.run_at("2026-12-15T10:00:00")
        self.assertIn("Olives' scale number, lmb, is Lamb's item code. Neither is in the file: change the number.", self.shop.said())

    def test_only_what_the_store_stocks_or_makes(self):
        self.shop.scale_item("FAR", "Farm cheese", 20, store="Store 2")
        self.shop.scale_item("SAL", "Salad", 6, stock=0)                  # made at the counter: no stock item
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual(sorted(self.prices()), ["MNC", "OLV", "SAL"])

    def test_a_till_that_answers_for_fewer_items_leaves_the_file_as_it_was(self):
        self.run_at("2026-12-15T09:00:00")
        was = dict(self.shop.file())
        self.shop.till["MNC"], self.shop.leave_out = 11, {"OLV"}
        self.assertEqual(self.run_at("2026-12-15T10:00:00")["failed"], 1)
        self.assertEqual(self.shop.file(), was)
        self.shop.leave_out = set()
        self.run_at("2026-12-15T11:00:00")
        self.assertEqual(self.prices(), {"MNC": "11.00", "OLV": "12.50"})

    def test_a_save_the_site_refuses_inside_a_200_is_not_done(self):
        self.shop.fail["save"] = 1
        self.assertEqual(self.run_at("2026-12-15T09:00:00"), {"files": 0, "failed": 1, "waiting": 0})
        self.assertNotIn("Olives", self.log)

    def test_an_item_that_leaves_is_named_first_for_seven_days(self):
        self.shop.scale_item("NEW", "Feta", 0)
        self.run_at("2026-12-15T09:00:00")
        self.shop.db["Item"]["OLV"].update(custom_is_weighted_item=0, **{pf.SCALE_NO: None})
        self.shop.till["MNC"] = 0
        self.run_at("2026-12-15T10:00:00")
        self.assertEqual(self.shop.said()[:2], ["Gone on 15 Dec: take it off the scale: Mince.", "Gone on 15 Dec: take it off the scale: Olives."])
        self.shop.till["MNC"] = 9.99
        self.run_at("2026-12-21T10:00:00")
        self.assertEqual(self.shop.said(), ["Gone on 15 Dec: take it off the scale: Olives.", "Feta: no price at this store's till."])
        rung = self.shop.file()["left_out_at"]
        self.run_at("2026-12-22T00:10:00")
        self.assertEqual(self.shop.said(), ["Feta: no price at this store's till."])
        self.assertEqual(self.shop.file()["left_out_at"], rung)                      # a line that goes rings no bell

    def test_the_bell_moves_only_when_a_line_is_gained(self):
        self.run_at("2026-12-15T09:00:00")
        self.assertIsNone(self.shop.file().get("left_out_at"))
        self.shop.till["OLV"] = 0
        self.run_at("2026-12-15T10:00:00")
        self.assertEqual(self.shop.file()["left_out_at"], "2026-12-15 10:00:00.000000")
        self.shop.till["MNC"] = 5
        self.run_at("2026-12-15T11:00:00")
        self.assertEqual((self.prices(), self.shop.file()["left_out_at"]), ({"MNC": "5.00"}, "2026-12-15 10:00:00.000000"))

    def test_nothing_is_written_in_an_hour_with_no_change_and_once_each_morning(self):
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual(self.run_at("2026-12-15T23:00:00"), {"files": 0, "failed": 0, "waiting": 0})
        self.run_at("2026-12-16T00:20:00")
        self.assertEqual((len(self.shop.saves), self.shop.file()["made_at"]), (2, "2026-12-16 00:20:00"))
        self.run_at("2026-12-16T01:20:00")
        self.assertEqual(len(self.shop.saves), 2)

    def test_a_store_that_can_no_longer_have_a_file_keeps_the_header_alone(self):
        self.run_at("2026-12-15T09:00:00")
        self.shop.db["Warehouse"]["Store 1"][pf.SCALE_TICK] = 0
        self.run_at("2026-12-15T10:00:00")
        f = self.shop.file()
        self.assertEqual((f["price_file"], f["item_rows"], f["left_out"]), (",".join(pf.COLUMNS[pf.SCALES]) + "\r\n", 0, pf.SCALES_OFF))
        saves = len(self.shop.saves)
        self.run_at("2026-12-16T10:00:00")
        self.assertEqual(len(self.shop.saves), saves)
        self.shop.db["Warehouse"]["Store 1"][pf.SCALE_TICK] = 1
        self.run_at("2026-12-16T11:00:00")
        self.assertEqual((len(self.shop.table()), self.shop.said()), (2, [""]))

    def test_a_disabled_store_keeps_no_file(self):
        self.run_at("2026-12-15T09:00:00")
        self.shop.db["Warehouse"]["Store 1"]["disabled"] = 1
        self.run_at("2026-12-15T10:00:00")
        self.assertEqual((self.shop.table(), self.shop.said()), ([], [pf.SCALES_OFF]))

    def test_with_nothing_for_the_scales_the_record_says_what_to_tick(self):
        for c in ("OLV", "MNC"):
            del self.shop.db["Item"][c]
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual((self.shop.file()["price_file"], self.shop.said()), ("", [pf.NO_ITEMS]))

    def test_the_text_and_its_names(self):
        self.shop.scale_item("AAA", 'Tea <small, "loose" & fine\n ', 3)
        self.shop.scale_item("ARB", "زيتون 5 > 4", 4)
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual({r["item"]: r["name"] for r in self.shop.table()}["AAA"], 'Tea <small, "loose" & fine')
        self.assertEqual({r["item"]: r["name"] for r in self.shop.table()}["ARB"], "زيتون 5 > 4")
        self.assertRegex(self.shop.file()["price_file"], KEPT)                       # what a site would clean in a plain text field

    def test_left_out_holds_two_hundred_lines(self):
        for n in range(230):
            self.shop.scale_item(f"X{n:03d}", f"Item {n:03d}", 0)
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual((len(self.shop.said()), self.shop.said()[-1]), (201, "and 30 more"))


class LabelTest(Base):
    def setUp(self):
        super().setUp()
        self.shop.db["Warehouse"]["Store 1"].update({pf.SCALE_TICK: 0, pf.LABEL_TICK: 1})
        self.shop.put("UOM Conversion Detail", "a6", parent="A", uom="Case", conversion_factor=6)
        for n, (code, rate, uom) in enumerate((("A", 2.49, "Nos"), ("A", 13.5, "Case"), ("B", 1.1, "Nos"), ("OLV", 12.5, "Kg"), ("MNC", 9.99, "Kg"))):
            self.shop.price(f"r{n}", code, rate, "2026-12-01 08:00:00.000000", currency="USD")
            self.shop.db["Item Price"][f"r{n}"]["uom"] = uom

    def prices(self):
        return {(r["item"], r["unit"]): (r["price"], r["currency"]) for r in self.shop.table(pf.LABELS)}

    def test_the_whole_store_in_the_unit_a_tap_rings_and_every_unit_with_a_price(self):
        self.shop.put("Item", "C", item_name="Candle", stock_uom="Nos", is_stock_item=1, disabled=0, has_variants=0)
        self.shop.put("Bin", "C-S1", item_code="C", warehouse="Store 1")
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual(self.prices(), {("A", "Nos"): ("2.49", "USD"), ("A", "Case"): ("13.50", "USD"), ("B", "Nos"): ("1.10", "USD"),
                                         ("MNC", "Kg"): ("9.99", "USD"), ("OLV", "Kg"): ("12.50", "USD")})
        f = self.shop.file(pf.LABELS)
        self.assertEqual((f["price_file"].split("\r\n")[:2], f["changes_to"]),
                         (["store,item,barcode,name,unit,price,currency", "Store 1,A,5000001,Apple juice 1L,Case,13.50,USD"], "2026-12-15 09:00:00.000000"))
        self.assertEqual(self.shop.said(pf.LABELS), ["1 item with a stock record here has no price, so not in the file:", "Candle: no price."])

    def test_each_right_taken_away_is_said_on_the_record_and_the_file_stands(self):
        """A label file and a scale file: whichever right the app's role has lost, *Left out* says so once and the next pass with it makes the file again."""
        for kind, tick in ((pf.LABELS, pf.LABEL_TICK), (pf.SCALES, pf.SCALE_TICK)):
            for right in ("Item", "Item Price", "Bin", "Warehouse", "POS Profile", "System Settings"):
                if (kind, right) == (pf.SCALES, "Item Price"):
                    continue                                            # a scale file's prices are the till's own
                with self.subTest(kind=kind, right=right):
                    self.setUp()
                    self.shop.db["Warehouse"]["Store 1"].update({pf.SCALE_TICK: 0, pf.LABEL_TICK: 0, tick: 1})
                    self.run_at("2026-12-15T09:00:00")
                    was, real = dict(self.shop.file(kind)), {k: getattr(self.shop, k) for k in ("rows", "doc")}
                    self.assertTrue(was["made_at"])

                    def gate(verb, real=real, right=right):
                        def go(doctype, *a, **k):
                            if doctype == right:
                                raise app.KeyRefused(f"GET {doctype} -> HTTP 403", 403, "PermissionError")
                            return real[verb](doctype, *a, **k)
                        return go
                    self.shop.rows, self.shop.doc = gate("rows"), gate("doc")
                    self.run_at("2026-12-16T09:00:00")
                    now, saves = self.shop.file(kind), len(self.shop.saves)
                    self.assertEqual((now["price_file"], now["made_at"], now["left_out"]), (was["price_file"], was["made_at"], pf.NO_RIGHT))
                    self.run_at("2026-12-16T10:00:00")
                    self.assertEqual(len(self.shop.saves), saves)
                    self.shop.rows, self.shop.doc = real["rows"], real["doc"]
                    self.run_at("2026-12-16T11:00:00")
                    self.assertEqual((self.shop.file(kind)["price_file"], self.shop.file(kind)["left_out"]), (was["price_file"], was["left_out"]))

    def test_a_scale_file_that_can_be_made_is_not_marked_for_its_label_files_lost_right(self):
        """*Read* on Item Price lost: the label file needs it, the scale file beside it does not, and nobody's bell rings each hour."""
        self.shop.db["Warehouse"]["Store 1"].update({pf.SCALE_TICK: 1, pf.LABEL_TICK: 1})
        self.run_at("2026-12-15T09:00:00")
        real = self.shop.rows

        def lost(doctype, *a, **k):
            if doctype == "Item Price":
                raise app.KeyRefused("GET Item Price -> HTTP 403", 403, "PermissionError")
            return real(doctype, *a, **k)
        self.shop.rows = lost
        for hour in range(10, 15):
            self.run_at(f"2026-12-15T{hour}:00:00")
            self.assertEqual((self.shop.file(pf.SCALES)["left_out"], self.shop.file(pf.LABELS)["left_out"]), ("", pf.NO_RIGHT), hour)

    def test_the_currency_is_written_only_where_the_till_said_it(self):
        self.shop.new_till = False
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual({c for _, c in self.prices().values()}, {""})
        self.shop.new_till, self.shop.list_money = True, "EUR"
        self.run_at("2026-12-16T09:00:00")
        self.assertEqual({c for _, c in self.prices().values()}, {""})

    def test_a_unit_the_till_was_not_asked_has_its_rows_currency_or_none(self):
        self.shop.db["Item Price"]["r1"]["currency"] = "EUR"
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual((self.prices()[("A", "Case")], self.prices()[("A", "Nos")]), (("13.50", ""), ("2.49", "USD")))

    def test_a_change_is_in_the_file_within_the_hour_and_an_hour_with_none_writes_nothing(self):
        self.run_at("2026-12-15T09:00:00")
        self.run_at("2026-12-15T10:00:00")
        self.assertEqual(len(self.shop.saves), 1)
        self.shop.price("r2", "B", 1.25, "2026-12-15 10:20:00.000000", currency="USD")
        self.shop.till["B"] = 1.25
        self.run_at("2026-12-15T11:00:00")
        self.assertEqual((self.prices()[("B", "Nos")][0], len(self.prices()), len(self.shop.saves)), ("1.25", 5, 2))
        self.assertEqual(self.shop.asked[-1], ("Store 1 POS", ["B"]))                # one item asked for, not the store
        self.run_at("2026-12-15T12:00:00")
        self.assertEqual(len(self.shop.saves), 2)

    def test_a_price_saved_again_unchanged_is_looked_at_once(self):
        self.run_at("2026-12-15T09:00:00")
        self.shop.price("r2", "B", 1.1, "2026-12-15 09:20:00.000000", currency="USD")        # an import that saves every row
        self.run_at("2026-12-15T10:00:00")
        f = self.shop.file(pf.LABELS)
        self.assertEqual((f["changes_to"], f["made_at"], self.shop.asked[-1][1]), ("2026-12-15 10:00:00.000000", "2026-12-15 09:00:00", ["B"]))
        asked = len(self.shop.asked)
        self.run_at("2026-12-15T11:00:00")
        self.assertEqual(len(self.shop.asked), asked)

    def test_a_great_many_saved_again_unchanged_make_the_file_anew_once(self):
        self.run_at("2026-12-15T09:00:00")
        many, app.filepass.MANY = app.filepass.MANY, 0
        self.addCleanup(setattr, app.filepass, "MANY", many)
        self.shop.price("r2", "B", 1.1, "2026-12-15 09:20:00.000000", currency="USD")
        self.run_at("2026-12-15T10:00:00")
        asked = len(self.shop.asked)
        self.run_at("2026-12-15T11:00:00")
        self.assertEqual(len(self.shop.asked), asked)

    def test_a_site_with_too_many_items_is_told(self):
        most, app.filepass.ITEMS_MAX = app.filepass.ITEMS_MAX, 3
        self.addCleanup(setattr, app.filepass, "ITEMS_MAX", most)
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual((self.prices(), self.shop.said(pf.LABELS)), ({}, [pf.TOO_MANY.format(5, 3)]))

    def test_a_table_is_read_a_page_at_a_time(self):
        page, app.filepass.PAGE = app.filepass.PAGE, 2
        self.addCleanup(setattr, app.filepass, "PAGE", page)
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual(len(self.prices()), 5)

    def test_a_wrong_price_deleted_again_leaves_the_file_right_within_the_hour(self):
        self.run_at("2026-12-15T09:00:00")
        self.shop.price("oops", "B", 110, "2026-12-15 09:20:00.000000", currency="USD", frm="2026-12-15")
        self.shop.till["B"] = 110
        self.run_at("2026-12-15T10:00:00")
        self.assertEqual(self.prices()[("B", "Nos")][0], "110.00")
        del self.shop.db["Item Price"]["oops"]
        self.shop.till["B"] = 1.1
        self.run_at("2026-12-15T11:00:00")
        self.assertEqual(self.prices()[("B", "Nos")][0], "1.10")

    def test_an_item_that_loses_its_price_goes_and_is_named_and_comes_back(self):
        self.run_at("2026-12-15T09:00:00")
        self.shop.price("r2", "B", 1.1, "2026-12-15 09:20:00.000000", currency="USD", upto="2026-12-14")
        self.shop.till["B"] = 0
        self.run_at("2026-12-15T10:00:00")
        self.assertNotIn(("B", "Nos"), self.prices())
        self.assertEqual((self.shop.said(pf.LABELS)[1:], self.shop.file(pf.LABELS)["left_out_at"]), (["Bread: no price."], "2026-12-15 10:00:00.000000"))
        self.shop.price("r2", "B", 1.3, "2026-12-15 10:20:00.000000", currency="USD")
        self.shop.till["B"] = 1.3
        self.run_at("2026-12-15T11:00:00")
        self.assertEqual((self.prices()[("B", "Nos")][0], self.shop.said(pf.LABELS)), ("1.30", [""]))

    def test_each_morning_it_is_made_anew(self):
        self.run_at("2026-12-15T09:00:00")
        self.shop.put("Item", "D", item_name="Dates", stock_uom="Nos", is_stock_item=1, disabled=0, has_variants=0)
        self.shop.put("Bin", "D-S1", item_code="D", warehouse="Store 1")             # first stocked: no price changed
        self.shop.price("d", "D", 4, "2026-11-01 08:00:00.000000", currency="USD")
        self.shop.till["D"] = 4
        self.run_at("2026-12-15T23:00:00")
        self.assertNotIn(("D", "Nos"), self.prices())
        self.run_at("2026-12-16T00:10:00")
        self.assertIn(("D", "Nos"), self.prices())
        self.assertEqual(pf.state_of(self.shop.file(pf.LABELS))["whole"], "2026-12-16")

    def test_a_store_moved_to_another_price_list_is_made_anew(self):
        self.run_at("2026-12-15T09:00:00")
        self.shop.db["Warehouse"]["Store 1"]["custom_selling_price_list"] = "Airport"
        self.shop.db["POS Profile"]["Store 1 POS"]["selling_price_list"] = "Airport"
        self.shop.price("ap", "A", 5, "2026-11-01 08:00:00.000000", currency="USD")
        self.shop.db["Item Price"]["ap"]["price_list"] = "Airport"
        self.shop.till.update({"A": 5})
        self.run_at("2026-12-15T10:00:00")
        self.assertEqual(self.prices()[("A", "Nos")][0], "5.00")

    def test_a_great_many_changes_make_the_file_anew(self):
        self.run_at("2026-12-15T09:00:00")
        many, app.filepass.MANY = app.filepass.MANY, 0
        self.addCleanup(setattr, app.filepass, "MANY", many)
        self.shop.price("r2", "B", 1.25, "2026-12-15 10:20:00.000000", currency="USD")
        self.shop.till["B"] = 1.25
        self.run_at("2026-12-15T11:00:00")
        self.assertEqual((self.prices()[("B", "Nos")][0], self.shop.asked[-1][1]), ("1.25", ["A", "B", "MNC", "OLV"]))

    def test_a_store_with_no_till_takes_the_price_rows_and_names_no_currency(self):
        self.shop.db["POS Profile"]["Store 1 POS"]["disabled"] = 1
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual(self.prices()[("B", "Nos")], ("1.10", ""))

    def test_a_file_taken_off_and_ticked_again_the_same_day_is_whole(self):
        self.run_at("2026-12-15T09:00:00")
        self.shop.db["Warehouse"]["Store 1"][pf.LABEL_TICK] = 0
        self.run_at("2026-12-15T10:00:00")
        self.assertEqual((self.shop.file(pf.LABELS)["item_rows"], self.shop.said(pf.LABELS)), (0, [pf.LABELS_OFF]))
        self.shop.db["Warehouse"]["Store 1"][pf.LABEL_TICK] = 1
        self.run_at("2026-12-15T11:00:00")
        self.assertEqual((len(self.prices()), self.shop.said(pf.LABELS)), (5, [""]))

    def test_the_file_and_the_store_s_label_lists_say_the_same_price(self):
        for r in ("r0", "r1", "r2", "r3", "r4"):
            self.shop.db["Item Price"][r]["modified"] = "2026-12-15 08:30:00.000000"
        self.run_at("2026-12-15T09:00:00")
        (made,) = self.shop.lists()
        self.assertEqual({(r["item"], r["uom"]): f"{r['price']:.2f}" for r in made[slp.ROWS]}, {k: p for k, (p, _) in self.prices().items()})


class PassTest(Base):
    def test_a_site_on_an_earlier_version_keeps_its_label_lists_and_has_no_file(self):
        self.shop.old_site = True
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.assertIsNone(self.run_at("2026-12-15T09:00:00"))
        self.assertEqual((len(self.shop.lists()), self.shop.saves, self.shop.db.get(pf.FILE)), (1, [], None))
        self.assertNotIn("files_failed", self.log)        # and no error an hour, for a site nobody updated

    def test_a_store_with_no_tick_costs_two_reads(self):
        self.shop.db["Warehouse"]["Store 1"][pf.SCALE_TICK] = 0
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.assertIsNone(self.run_at("2026-12-15T09:00:00"))
        self.assertNotIn(pf.FILE, self.shop.db)
        self.assertEqual([d for op, d in self.shop.calls if op == "rows"][-2:].count(pf.FILE), 1)

    def two(self):
        self.shop.put("Warehouse", "Store 2", is_group=0, custom_is_retail_store=1, custom_selling_price_list="Retail", **{pf.SCALE_TICK: 1})
        self.shop.put("POS Profile", "Store 2 POS", warehouse="Store 2", selling_price_list="Retail", currency="USD")
        self.shop.put("Bin", "OLV-S2", item_code="OLV", warehouse="Store 2")

    def test_a_till_that_fails_leaves_its_own_store_alone(self):
        self.two()
        self.shop.fail[("call", "Store 1 POS")] = 500
        self.assertEqual(self.run_at("2026-12-15T09:00:00"), {"files": 1, "failed": 1, "waiting": 0})
        self.assertEqual((self.shop.file().get("price_file"), len(self.shop.table(store="Store 2"))), (None, 1))

    def test_a_pass_cut_short_starts_no_store_and_the_next_takes_the_oldest_first(self):
        self.two()
        self.tick = 0
        real = self.shop.call

        def slow(name, body):
            self.tick += 700                                    # one till takes the pass's time
            return real(name, body)
        self.shop.call, app.STORES = slow, 1
        self.addCleanup(setattr, app, "STORES", 4)
        out = self.run_at("2026-12-15T09:00:00")
        self.assertEqual((out["files"], out["waiting"]), (1, 1))
        done = {s for s in ("Store 1", "Store 2") if self.shop.file(store=s).get("made_at")}
        self.run_at("2026-12-15T10:00:00")
        self.assertEqual({s for s in ("Store 1", "Store 2") if self.shop.file(store=s).get("made_at")} - done, {"Store 1", "Store 2"} - done)

    def test_the_scales_come_before_the_label_files(self):
        self.shop.db["Warehouse"]["Store 1"][pf.LABEL_TICK] = 1
        real, done = self.shop.call, []

        def slow(name, body):
            if name == "bulk_update":
                done.append(json.loads(body["docs"])[0]["docname"])
                self.tick += 700
            return real(name, body)
        self.shop.call = slow
        out = self.run_at("2026-12-15T09:00:00")
        self.assertEqual((done, out["waiting"]), ([self.shop.file()["name"]], 1))

    def test_a_fault_in_the_files_never_stops_the_label_lists(self):
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.shop.db["Item"]["OLV"]["shelf_life_in_days"] = "five"
        out = self.run_at("2026-12-15T09:00:00")
        self.assertEqual((len(self.shop.lists()), out["failed"]), (1, 1))

    def test_no_name_is_read_from_tell_and_the_record_is_made_empty(self):
        self.shop.db["Warehouse"]["Store 1"][pf.LABEL_TICK] = 1
        made, asked, insert, rows = [], [], self.shop.insert, self.shop.rows
        self.shop.insert = lambda d, body: made.append((d, dict(body))) or insert(d, body)
        self.shop.rows = lambda d, fields, *a, **k: asked.append((d, fields)) or rows(d, fields, *a, **k)
        for hour in ("09", "10"):
            self.run_at(f"2026-12-15T{hour}:00:00")
        self.assertEqual([b for d, b in made if d == pf.FILE], [{"store": "Store 1", "kind": pf.SCALES}, {"store": "Store 1", "kind": pf.LABELS}])
        self.assertTrue(all("tell" not in f and "*" not in f for _, f in asked))
        self.assertFalse({"Customer", "POS Invoice", "Sales Invoice", "User"} & {d for d, _ in asked})
        self.assertNotIn(("update", pf.FILE), self.shop.calls)          # a plain save would answer with the record, *Tell* in it

    def test_every_address_fits_a_customers_site(self):
        self.shop.db["Warehouse"]["Store 1"][pf.LABEL_TICK] = 1
        for n in range(400):
            self.shop.scale_item(f"COUNTER-ITEM-{n:04d}", f"Counter item {n}", 1 + n)
        self.run_at("2026-12-15T09:00:00")
        self.assertEqual(len(self.shop.table()), 402)
        self.assertLess(max(self.shop.addresses), 4094)


class ManyTest(unittest.TestCase):
    """Two retailers on one hosted service."""

    def test_one_retailers_fault_never_stops_anothers_files_and_every_claim_is_freed(self):
        class Table:
            """The retailers' table, with their claims."""
            held: dict = {}

            def sites(self): return ["a.example.com", "b.example.com"]
            def get(self, site): return {"url": f"https://{site}", "secrets": {"user:x": site}}

            def claim(self, key, *a):
                self.held[key] = 1
                return True

            def delete(self, key): self.held.pop(key, None)
        shops = {"a.example.com": FileShop(), "b.example.com": FileShop()}
        rows = shops["a.example.com"].rows
        shops["a.example.com"].rows = lambda d, *a, **k: rows(d, *a, **k) if d != pf.FILE else [][1]          # a fault nobody foresaw
        table = Table()
        svc = app.Service({"IVN_LIBRARY_APP": "pp_slp", "SLP_PREFIX": "PP SLP"}, store=table, tenants=lambda url, key: shops[key], now=lambda: at("2026-12-15T09:00:00"))
        with contextlib.redirect_stdout(io.StringIO()):
            out = svc.pass_all()
        self.assertEqual((out["b.example.com"]["files"]["files"], len(shops["b.example.com"].table())), (1, 2))
        self.assertNotIn("error", out["a.example.com"])                                # and its label lists were made
        self.assertEqual(table.held, {})


class RuleTest(unittest.TestCase):
    def test_how_many_decimals_the_till_keeps(self):
        for settings, currency, want in (({"currency_precision": "3", "number_format": "#,###.##"}, "USD", 3), ({"currency_precision": "0"}, "USD", 0),
                                         ({"currency_precision": "", "number_format": "#.###,##"}, "EUR", 2), ({"number_format": "#,###"}, "JPY", 0),
                                         ({"number_format": "#,###.###"}, "KWD", 3), ({"number_format": "#,###.##", "use_number_format_from_currency": 1}, "KWD", 3),
                                         ({"number_format": "#,###.##", "use_number_format_from_currency": 1}, "HUF", 0), ({}, "USD", 2)):
            self.assertEqual(pf.places(settings, currency), want, (settings, currency))

    def test_a_price_is_written_as_the_till_keeps_it_or_not_at_all(self):
        self.assertEqual([pf.written(pf.exact(p), n) for p, n in ((12.5, 2), (100, 2), (0.1 + 0.2, 2), (12.346, 2), (1500.0, 0), (1500.5, 0))],
                         ["12.50", "100.00", "0.30", None, "1500", None])

    def test_the_bell_counts_new_lines_and_no_count(self):
        self.assertFalse(pf.gained("3 items with a stock record here have no price, so not in the file:\nA: no price.",
                                   "4 items with a stock record here have no price, so not in the file:\nA: no price.\nand 3 more"))
        self.assertTrue(pf.gained("A: no price.", "A: no price.\nB: no price."))


class ScriptTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir, self.asked = d.name, []
        self.shop = {("Store 1", "Scales"): self.record("Store 1", "Scales", "2026-12-15 09:00:00")}
        self.conf(("Store 1", "Scales"))
        real = script.rows
        self.addCleanup(setattr, script, "rows", real)
        script.rows = self.rows

    @staticmethod
    def record(store, kind, made, lines=1, left=""):
        text = "store,plu\r\n" + "".join(f'{store},"{n}, tea <small>"\r\n' for n in range(lines))
        return {"name": f"{store} {kind}", "store": store, "kind": kind, "made_at": made, "item_rows": lines, "left_out": left, "price_file": text}

    def conf(self, *files):
        with open(os.path.join(self.dir, "s.json"), "w") as f:
            json.dump({"site": "https://x", "record": "PP SLP Price file", "folder": self.dir, "files": [{"store": s, "kind": k} for s, k in files]}, f)

    def rows(self, conf, fields, filters):
        self.asked.append(fields)
        return [{f: r[f] for f in fields} for r in self.shop.values() if not filters or r["name"] == filters[0][2]]

    def go(self, hours=0.0):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            code = script.main(os.path.join(self.dir, "s.json"), now=1_000_000 + hours * 3600)
        return code, out.getvalue() + err.getvalue()

    def file(self, name="Store 1-Scales.csv"):
        with open(os.path.join(self.dir, name), encoding="utf-8", newline="") as f:
            return f.read()

    def test_it_collects_only_what_moved_and_puts_it_in_place_whole(self):
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(self.file(), self.shop[("Store 1", "Scales")]["price_file"])
        self.asked.clear()
        self.assertEqual(self.go(1)[0], 0)
        self.assertNotIn("price_file", sum(self.asked, []))
        self.shop[("Store 1", "Scales")] = self.record("Store 1", "Scales", "2026-12-15 10:00:00", 3)
        self.go(2)
        self.assertEqual(len(self.file().splitlines()), 4)
        self.assertEqual([f for f in os.listdir(self.dir) if f.endswith(".part")], [])

    def test_a_file_with_no_rows_is_never_written_and_is_an_error(self):
        self.go()
        self.shop[("Store 1", "Scales")] = self.record("Store 1", "Scales", "2026-12-15 10:00:00", 0, "No scale file yet.")
        code, said = self.go(1)
        self.assertEqual((code, len(self.file().splitlines())), (1, 2))
        self.assertIn("No scale file yet.", said)
        self.assertIn("holds no rows", said)

    def test_a_file_emptied_between_the_two_reads_is_not_written(self):
        self.go()
        real = script.rows

        def rows(conf, fields, filters):
            if "price_file" in fields:
                self.shop[("Store 1", "Scales")] = self.record("Store 1", "Scales", "2026-12-15 10:00:01", 0)
            return real(conf, fields, filters)
        script.rows = rows
        self.shop[("Store 1", "Scales")]["made_at"] = "2026-12-15 10:00:00"
        self.assertEqual((self.go(1)[0], len(self.file().splitlines())), (1, 2))

    def test_a_name_the_computers_log_cannot_hold_never_stops_the_file(self):
        self.shop[("Store 1", "Scales")]["left_out"] = "زيتون: no price at this store's till."
        out = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.assertEqual(script.main(os.path.join(self.dir, "s.json"), now=1_000_000), 0)
        self.assertEqual(len(self.file().splitlines()), 2)

    def test_settings_it_cannot_read_and_a_key_that_is_refused_are_said_in_words(self):
        with open(os.path.join(self.dir, "s.json"), encoding="utf-8") as f:
            text = f.read()
        with open(os.path.join(self.dir, "s.json"), "w", encoding="utf-8-sig") as f:                     # as Notepad saves it
            f.write(text)
        self.assertEqual(self.go()[0], 0)

        def answers(code):
            def rows(*a):
                raise script.urllib.request.HTTPError("https://x", code, "no", None, None)
            script.rows = rows
            return self.go(1)[1]
        self.assertIn("role Price file reader", answers(403))
        self.assertIn("Check site and record", answers(404))
        with open(os.path.join(self.dir, "s.json"), "w") as f:
            f.write('{"folder": "C:\\Scales"}'.replace("\\\\", "\\"))
        self.assertIn("Write folders with /", self.go(2)[1])

    def test_a_file_that_did_not_arrive_whole_is_not_written(self):
        self.shop[("Store 1", "Scales")]["item_rows"] = 9
        self.assertEqual(self.go()[0], 1)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "Store 1-Scales.csv")))

    def test_each_file_that_stopped_is_an_error_though_another_is_fresh(self):
        self.shop[("Store 1", "Shelf labels")] = self.record("Store 1", "Shelf labels", "2026-12-15 09:00:00")
        self.conf(("Store 1", "Scales"), ("Store 1", "Shelf labels"))
        self.assertEqual(self.go()[0], 0)
        self.shop[("Store 1", "Shelf labels")]["made_at"] = "2026-12-16 09:00:00"
        self.assertEqual(self.go(25)[0], 0)
        self.shop[("Store 1", "Shelf labels")]["made_at"] = "2026-12-16 10:00:00"
        code, said = self.go(27)
        self.assertEqual((code, "Store 1, Scales:  It has" in said or "Store 1, Scales: It has" in said, "Shelf labels: It" in said), (1, True, False))

    def test_a_site_that_does_not_answer_and_a_store_with_no_file_are_errors(self):
        self.conf(("Store 9", "Scales"))
        self.assertIn("there is no such price file", self.go()[1])

        def down(*a):
            raise OSError("no route")
        script.rows = down
        self.assertEqual(self.go(1)[0], 1)

    def test_it_asks_for_every_record(self):
        url = []
        real = script.urllib.request.urlopen
        self.addCleanup(setattr, script.urllib.request, "urlopen", real)
        script.urllib.request.urlopen = lambda ask, timeout: url.append(ask) or io.BytesIO(b'{"data": []}')
        _spec.loader.exec_module(fresh := importlib.util.module_from_spec(_spec))
        fresh.rows({"site": "https://x/", "record": "PP SLP Price file", "api_key": "a", "api_secret": "b"}, ["name"], [])
        got = urllib.parse.parse_qs(urllib.parse.urlsplit(url[0].full_url).query)
        self.assertEqual((got["limit_page_length"], url[0].get_header("Authorization")), (["0"], "token a:b"))


if __name__ == "__main__":
    unittest.main()
