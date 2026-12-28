"""S86's service against a stand-in for the retailer's iVendNext (``fakeshop.py``): the till's signed context, finding an
item, what a column holds, and the alternatives that open beside the first.

    python3 -m unittest discover -s samples/s86_compare_items/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakeshop import PROFILE, SECRET, SITE, STORE, STORE2, URL, Shop, app, cmp, context  # noqa: E402

NOW = 1_800_000_000.0
D = cmp.DETAILS


class Base(unittest.TestCase):
    def setUp(self):
        cmp.use_prefix("PP CMP")
        self.shop, self.now = Shop(), NOW
        self.svc = app.Service({"IVN_SHOP_URL": URL, "IVN_SHOP_KEY": "k:s", "IVN_PAGE_SECRET": SECRET}, tenant=self.shop, now=lambda: self.now)
        said = mock.patch("builtins.print")
        said.start()
        self.addCleanup(said.stop)

    def call(self, verb, **body):
        code, out = self.svc.api(verb, json.dumps(dict({"ctx": context(SECRET, NOW)}, **body)).encode())
        self.code = code
        return out

    def column(self, item):
        return self.call("find", item=item)["column"]

    def beside(self, item):
        return [c["item"] for c in self.call("with", item=item)["columns"]]


class ContextTest(Base):
    def test_the_tills_context_opens_the_page_with_no_user_and_no_sale(self):
        self.assertEqual(self.call("open"), {"state": "open", "at": SITE, "store": STORE})

    def test_an_altered_context_is_refused_in_words_and_reads_nothing(self):
        self.shop.item("A")
        body, sig = context(SECRET, NOW).split(".")
        for bad in (context("another-secret", NOW), body + "." + sig[:-2] + "AA", "x", None, "", 5, body):
            got = self.call("find", ctx=bad, item="A")
            self.assertEqual(got, {"state": "unknown", "why": app.UNKNOWN})
        self.assertEqual(self.shop.calls, [])

    def test_after_fifteen_minutes_it_asks_for_the_key_again(self):
        self.shop.item("A")
        ctx, self.now = context(SECRET, NOW), NOW + 901
        for at in ("", SITE):
            self.assertEqual(self.call("find", ctx=ctx, at=at, item="A"), {"state": "late", "why": app.LATE})
        self.assertIn("press Compare again", app.LATE)

    def test_a_context_that_names_no_store_or_till_is_refused(self):
        self.assertEqual(self.call("open", ctx=context(SECRET, NOW, pos_profile=""))["state"], "unknown")

    def test_an_unset_secret_signs_nothing(self):
        self.svc.secret = ""
        self.assertEqual(self.call("open", ctx=context("", NOW))["state"], "unknown")

    def test_many_retailers_each_with_its_own_secret(self):
        shops = {"a.example.com": Shop(), "b.example.com": Shop()}
        records = {s: {"url": f"https://{s}", "secrets": {"ivendnext_cmp:sub:compare": f"secret-{s}", "user:x": f"{s}:k"}} for s in shops}

        class Store:
            asked = []

            def sites(self):
                return sorted(records)

            def get(self, site):
                Store.asked.append(site)
                return records.get(site)
        with mock.patch.object(app.shops, "secrets_for", lambda r, key: [r["secrets"][key].encode()] if r else []):
            svc = app.Service({"IVN_LIBRARY_APP": "ivendnext_cmp", "CMP_PREFIX": "IVENDNEXT CMP"}, store=Store(), now=lambda: NOW,
                              tenants=lambda url, key: shops[url[8:]])
            for s in shops.values():
                s.item("A", s and "Item of " + [k for k, v in shops.items() if v is s][0])
            ask = lambda verb, **k: svc.api(verb, json.dumps(dict(k, ctx=context("secret-b.example.com", NOW))).encode())[1]  # noqa: E731
            self.assertEqual(ask("open")["at"], "b.example.com")
            Store.asked = []
            self.assertEqual(ask("find", at="b.example.com", item="A")["column"]["item_name"], "Item of b.example.com")
            self.assertEqual(Store.asked, ["b.example.com"])             # looked for there first, not in every retailer's record
            self.assertEqual(ask("find", at="a.example.com", item="A")["column"]["item_name"], "Item of b.example.com")   # never proof
            records["b.example.com"]["secrets"].pop("user:x")
            self.assertEqual(ask("open"), {"state": "not_set_up", "why": app.NOT_SET_UP})

    def test_the_librarys_copy_needs_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_cmp"}, store=object())


class FindTest(Base):
    def setUp(self):
        super().setUp()
        self.shop.item("PH-1", "Galaxy S24 256 GB Black")
        self.shop.item("PH-2", "Galaxy S24 128 GB Black")
        self.shop.item("TV-1", "Television 43 in")
        self.shop.codes["501"] = "PH-1"

    def test_a_code_first_then_the_item_code(self):
        self.assertEqual(self.call("find", text="501")["column"]["item"], "PH-1")
        self.assertEqual(self.call("find", text="TV-1")["column"]["item"], "TV-1")

    def test_every_word_in_any_order(self):
        self.assertEqual(self.call("find", text="black 256 galaxy")["column"]["item"], "PH-1")   # one item: no list to pick from
        got = self.call("find", text="black galaxy")
        self.assertEqual([i["item"] for i in got["items"]], ["PH-2", "PH-1"])                      # by name
        self.assertEqual(got["more"], 0)

    def test_part_of_an_item_code(self):
        self.assertEqual([i["item"] for i in self.call("find", text="PH-")["items"]], ["PH-1", "PH-2"])

    def test_only_what_the_till_sells_is_found(self):
        self.shop.item("OFF", "Radio off", disabled=1)
        self.shop.item("TPL", "Radio template", has_variants=1)
        self.shop.item("PART", "Radio part", is_sales_item=0)
        self.shop.codes["777"] = "OFF"
        for text in ("OFF", "TPL", "PART", "radio", "777", "nothing like it"):
            self.assertEqual(self.call("find", text=text), {"state": "not_found", "why": "No item with this code or name."})
        self.assertEqual(self.call("find", item="OFF")["state"], "not_found")

    def test_a_long_list_says_there_are_more(self):
        for i in range(25):
            self.shop.item(f"C-{i:02d}", f"Cable {i:02d}")
        got = self.call("find", text="cable")
        self.assertEqual((len(got["items"]), got["more"]), (20, 1))

    def test_nothing_typed(self):
        self.assertEqual(self.call("find", text="  "), {"state": "refused", "why": app.EMPTY})


class ColumnTest(Base):
    def test_on_hand_is_the_tills_figure_and_the_total_row_is_not_counted(self):
        self.shop.item("A", stock=5, sold=2, held=1)
        self.shop.bins.append({"item_code": "A", "warehouse": STORE2, "actual_qty": 50, "reserved_stock": 0})
        c = self.column("A")
        self.assertEqual((c["on_hand"], c["unread"]), (2, 0))

    def test_no_row_is_none_here_and_a_set_has_no_figure(self):
        self.shop.item("NEW")
        self.shop.item("SET", is_stock_item=0)
        self.assertEqual(self.column("NEW")["on_hand"], 0)
        self.assertEqual((self.column("SET")["on_hand"], self.column("SET")["unread"]), (None, 0))

    def test_a_report_that_does_not_answer_leaves_the_rest(self):
        self.shop.item("A", "Phone", stock=5, price=799)
        for status in (403, 417, 500, None):
            self.shop.fail = {app.STOCK_REPORT: status}
            c = self.column("A")
            self.assertEqual((c["on_hand"], c["unread"], c["price"]), (None, 1, 799))

    def test_the_price_its_currency_and_its_unit(self):
        self.shop.item("A", price=0)
        self.shop.item("P", price=480, sales_uom="Pack", uoms=[{"uom": "Nos", "conversion_factor": 1}, {"uom": "Pack", "conversion_factor": 4}])
        self.shop.item("Q", price=120, sales_uom="Pack", uoms=[{"uom": "Nos", "conversion_factor": 1}])
        self.assertEqual([self.column("Q")[k] for k in ("price", "unit", "stock_unit")], [120, "", ""])     # the till rings one
        self.shop.calls.clear()
        self.assertEqual([self.column("A")[k] for k in ("price", "currency", "unit", "stock_unit")], [0, "USD", "", ""])
        self.assertEqual([self.column("P")[k] for k in ("price", "unit", "stock_unit")], [480, "Pack", "Nos"])
        asked = [c[1] for c in self.shop.calls if c[0] == app.ITEM_PRICES]
        self.assertEqual(asked[0], {"pos_profile": PROFILE, "items": ["A"]})                    # the till's own profile

    def test_a_variant_takes_its_templates_details_and_picture(self):
        self.shop.item("T", "Nova", has_variants=1, image="/files/nova.jpg", **{D: "Screen size: 6.1 in\nBattery: 3,349 mAh\nStorage: 128 GB"})
        attrs = [{"idx": 2, "attribute": "Colour", "attribute_value": "Black"}, {"idx": 1, "attribute": "Storage", "attribute_value": "256 GB"}]
        self.shop.item("V", "Nova 256", variant_of="T", attributes=attrs, warranty_period="365", **{D: "battery: 4,000 mAh"})
        c = self.column("V")
        self.assertEqual(c["image"], f"{URL}/files/nova.jpg")
        self.assertEqual(c["attributes"], [("Storage", "256 GB"), ("Colour", "Black")])
        self.assertEqual(c["details"], [("Screen size", "6.1 in"), ("battery", "4,000 mAh")])
        self.assertEqual(c["warranty"], 365)

    def test_where_a_picture_is(self):
        self.assertEqual([app.picture(URL, p) for p in ("/files/a.jpg", "/private/files/a.jpg", "https://cdn.example.com/a.jpg", "//x/a.jpg", "a.jpg", None)],
                         [f"{URL}/files/a.jpg", "", "https://cdn.example.com/a.jpg", "", "", ""])

    def test_every_record_read_names_its_fields_and_nothing_is_written(self):
        self.shop.item("A", stock=1)
        self.shop.link("A", self.shop.item("B", stock=1))
        self.call("find", text="A")
        self.call("with", item="A")
        reads = {c[0]: set(c[1]) for c in self.shop.calls if len(c) == 3}
        self.assertEqual(set(reads), {"Item", "Bin", "Item Alternative"})
        self.assertNotIn("supplier_items", reads["Item"])
        door = {m for m in dir(app.Tenant) if not m.startswith("_")}
        self.assertEqual(door, {"rows", "method", "report"})                                      # no way to write a record

    def test_a_missing_right_and_no_answer_say_so(self):
        self.shop.item("A")
        self.shop.fail = {"Item": 403}
        self.assertEqual(self.call("find", item="A"), {"state": "not_set_up", "why": app.REFUSED})
        self.shop.fail = {"Item": None}
        self.assertEqual((self.call("find", item="A")["state"], self.code), ("unavailable", 503))


class AlternativesTest(Base):
    def test_only_those_on_hand_here_closest_first_two_at_most(self):
        for code, units, sold, factor in (("NONE", 0, 0, 99), ("GONE", 2, 2, 95), ("HELD", 1, 0, 94), ("B", 2, 0, 80), ("C", 6, 0, 80), ("D", 9, 0, 10)):
            self.shop.item(code, stock=units, sold=sold, held=int(code == "HELD"))
            self.shop.link("A", code, factor)
        self.shop.item("A", stock=0)
        self.assertEqual(self.beside("A"), ["C", "B"])                     # GONE was sold today, HELD waits for its order
        self.assertEqual(self.column("A")["on_hand"], 0)                   # what is scanned shows whatever its stock

    def test_a_two_way_row_from_both_sides_a_one_way_row_from_one(self):
        for c in "ABC":
            self.shop.item(c, stock=1)
        self.shop.link("A", "B", 50, two_way=1)
        self.shop.link("A", "C", 40)
        self.assertEqual((self.beside("A"), self.beside("B"), self.beside("C")), (["B", "C"], ["A"], []))

    def test_a_variant_with_no_row_of_its_own_takes_its_templates(self):
        self.shop.item("T", has_variants=1)
        for c in "XY":
            self.shop.item(c, stock=1)
        for v in ("V1", "V2"):
            self.shop.item(v, stock=1, variant_of="T")
        self.shop.link("T", "X", 50)
        self.shop.link("V2", "Y", 10)
        self.assertEqual((self.beside("V1"), self.beside("V2"), self.beside("X")), (["X"], ["Y"], []))

    def test_what_the_till_does_not_sell_is_left_out(self):
        self.shop.item("A", stock=1)
        self.shop.link("A", self.shop.item("OFF", stock=5, disabled=1), 90)
        self.shop.link("A", self.shop.item("SVC", is_stock_item=0), 80)
        self.assertEqual(self.beside("A"), [])

    def test_the_report_is_asked_for_eight_at_most(self):
        self.shop.item("A", stock=1)
        for i in range(12):
            self.shop.link("A", self.shop.item(f"B{i:02d}", stock=1), 50 - i)
        self.assertEqual(self.beside("A"), ["B00", "B01"])
        self.assertEqual(self.shop.reports, 8)

    def test_with_no_report_the_match_factor_alone_decides(self):
        self.shop.item("A", stock=1)
        self.shop.link("A", self.shop.item("B", stock=1), 10)
        self.shop.link("A", self.shop.item("C", stock=9), 5)
        self.shop.fail = {app.STOCK_REPORT: 403}
        got = self.call("with", item="A")["columns"]
        self.assertEqual([(c["item"], c["on_hand"], c["unread"]) for c in got], [("B", None, 1), ("C", None, 1)])
        self.assertEqual(self.shop.reports, 2)                             # a report that does not answer is not asked again

    def test_long_names_are_read_in_parts(self):
        names = ["ภาษา" * 30 + str(i) for i in range(30)]
        parts = app.named(names)
        self.assertEqual([n for p in parts for n in p], names)
        self.assertGreater(len(parts), 1)
        fields = ["name", *app.ITEM, D, "attributes.idx as line_idx", "attributes.attribute as line_attribute", "attributes.attribute_value as line_attribute_value"]
        import urllib.parse
        for p in app.named([f"VME-ACCESSORY-{i:03d}" for i in range(100)]):
            line = urllib.parse.urlencode({"fields": json.dumps(fields), "filters": json.dumps([["name", "in", p], *app.FOR_SALE]), "limit_page_length": 0})
            self.assertLess(len(line) + 60, 4000)


class DoorTest(Base):
    def test_the_page_and_its_address_rules(self):
        code, body, hdrs = self.svc.handle("GET", "/cmp/", {}, b"")
        self.assertEqual(code, 200)
        self.assertIn(b"Tap here, then type or scan to compare. To sell, close and scan.", body)
        self.assertIn("img-src https:;", hdrs["Content-Security-Policy"])
        self.assertEqual(self.svc.handle("GET", "/cmp/app.py", {}, b"")[0], 404)
        self.assertEqual(self.svc.handle("GET", "/health", {}, b"")[0], 200)
        self.assertEqual(self.svc.handle("POST", "/cmp/api/save", {}, b"{}")[0], 404)
        self.assertEqual(self.svc.api("find", b"[]")[0], 400)

    def test_the_sites_test_call_needs_the_pages_secret(self):
        import base64
        import hashlib
        import hmac
        raw, stamp = b"{}", "1800000000"
        sig = base64.b64encode(hmac.new(SECRET.encode(), stamp.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        with mock.patch.object(app.testcall, "is_test", lambda h: True):
            ok = self.svc.handle("POST", "/cmp/", {"X-iVendNext-Timestamp": stamp, "X-iVendNext-Signature": sig}, raw)
            self.assertEqual((ok[0], json.loads(ok[1])), (200, {"test": "ok", "point": "compare"}))
            self.assertEqual(self.svc.handle("POST", "/cmp/", {"X-iVendNext-Timestamp": stamp, "X-iVendNext-Signature": "x"}, raw)[0], 401)

    def test_a_reports_rows_by_column_name(self):
        door = app.Tenant(URL, "k", "s")
        with mock.patch.object(door, "method", return_value={"columns": [{"fieldname": "item_code"}, {"fieldname": "actual_qty"}],
                                                             "result": [["A", 3], {"item_code": "B", "actual_qty": 1}]}):
            self.assertEqual(door.report("R", {}), [{"item_code": "A", "actual_qty": 3}, {"item_code": "B", "actual_qty": 1}])
        with mock.patch.object(door, "method", return_value={}), self.assertRaises(app.TenantError):
            door.report("R", {})

    def test_a_report_moved_to_the_background_is_run_now(self):
        """iVendNext moves a report to the background after one run of over 15 seconds, anyone's: ``run_report`` then answers no
        rows, unless the call asks for them now."""
        door = app.Tenant(URL, "k", "s")
        with mock.patch.object(door, "method", side_effect=lambda name, body: {"result": [{"item_code": "A"}]} if body.get("ignore_prepared_report") == 1 else {"prepared_report": True, "doc": None}):
            self.assertEqual(door.report("R", {}), [{"item_code": "A"}])


if __name__ == "__main__":
    unittest.main()
