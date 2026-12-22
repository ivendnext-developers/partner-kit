"""S72's service against a stand-in for the retailer's iVendNext: a pass makes one list per store with changes and
nothing when nothing changed, no price row of a customer, a supplier or a lot reaches the service, each store's labels
carry what its own till charges its walk-in customer, the next list starts where the last one ended, a dated price is listed on its day, a store
with no label format is named, a site without the Handheld is read again without its field, a refused write leaves the
other stores' lists, the reads are the app's rights and nothing else, and health answers.

    python3 -m unittest discover -s samples/s72_shelf_labels/tests -p 'test_*.py'
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import unittest
import urllib.parse
import zoneinfo

SAMPLE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(SAMPLE, "service"))
import app  # noqa: E402
import slp  # noqa: E402

ZONE = "Africa/Nairobi"
READS = {"System Settings", "Warehouse", "POS Profile", "Thermal Label", "Item Label Printing", "Item Price", "Item",
         "Bin", "Item Barcode", "UOM Conversion Detail", "Item Label Printing Detail"}


def at(text: str) -> float:
    return datetime.datetime.fromisoformat(text).replace(tzinfo=zoneinfo.ZoneInfo(ZONE)).timestamp()


def _match(rec: dict, f) -> bool:
    field, op, value = f[-3], f[-2], f[-1]
    got = rec.get(field)
    if op == "=":
        return got == value
    if op == "in":
        return got in value
    if op == "is":
        return bool(got) if value == "set" else not got
    if got in (None, ""):
        return False
    return {">": got > value, ">=": got >= value, "<": got < value}[op]


class Shop:
    """The record API and the till's ``item_prices`` over the records a pass reads and writes."""

    def __init__(self, handheld=True):
        self.handheld = handheld
        self.db: dict = {}
        self.calls: list = []
        self.addresses: list = []       # each read's request line, as sent
        self.received: list = []        # each answer's rows
        self.asked: list = []           # (POS Profile, items) of each question to a till
        self.sizes: list = []
        self.fail: dict = {}
        self.put("System Settings", "System Settings", time_zone=ZONE)
        self.put("Thermal Label", "Shelf 40x30", label_type="Item")
        self.put("Thermal Label", "Peg 30x20", label_type="Item")
        self.put("Warehouse", "Store 1", is_group=0, custom_is_retail_store=1, custom_selling_price_list="Retail",
                 custom_hh_default_label_format="Shelf 40x30")
        self.put("Warehouse", "Store 2", is_group=0, custom_selling_price_list="Retail")   # no format, no profile, not marked
        self.db["Warehouse"]["Store 2"]["custom_is_retail_store"] = 1
        self.put("Warehouse", "DC", is_group=0, custom_is_retail_store=0, custom_selling_price_list="Retail")
        self.put("POS Profile", "Store 1 POS", warehouse="Store 1", selling_price_list="Retail")
        for code, name in (("A", "Apple juice 1L"), ("B", "Bread"), ("Z", "Not stocked")):
            self.put("Item", code, item_name=name, stock_uom="Nos", sales_uom=None)
        for code in ("A", "B"):
            self.put("Bin", f"{code}-S1", item_code=code, warehouse="Store 1")
        self.put("Item Barcode", "bc1", parent="A", barcode="5000001", uom="")
        self.till = {"A": 2.49, "B": 1.10, "Z": 3.00}           # what a tap rings today at every till
        self.tills: dict = {}           # {POS Profile: {item: price}}: where a till rings its walk-in customer's own price

    def put(self, doctype, name, **values):
        self.db.setdefault(doctype, {})[name] = dict(values, name=name)

    def price(self, name, item, rate, modified, frm=None, upto=None, **more):
        self.put("Item Price", name, item_code=item, uom="Nos", price_list="Retail", price_list_rate=rate,
                 valid_from=frm, valid_upto=upto, modified=modified, **more)

    def _fail(self, op, doctype):
        how = self.fail.pop((op, doctype), None)
        if how:
            raise app.TenantError(f"{op} {doctype} -> HTTP {how}", how, "PermissionError")

    def doc(self, doctype, name):
        self.calls.append(("doc", doctype))
        return dict(self.db.get(doctype, {}).get(name) or {})

    def rows(self, doctype, fields, filters, or_filters=None, parent="", group_by=""):
        self.calls.append(("rows", doctype))
        self._fail("rows", doctype)
        self.addresses.append(len(urllib.parse.urlsplit(app.Tenant("https://chain.example.com", "k", "s")._url(
            doctype, app.Tenant.query(fields, filters, or_filters, parent, group_by))).query) + len(doctype) + 40)
        if doctype == "Warehouse" and not self.handheld and slp.HH_FORMAT in fields:
            raise app.TenantError("GET Warehouse -> HTTP 417", 417, "DataError")
        if doctype in ("Item Barcode", "UOM Conversion Detail"):
            assert parent == "Item", "a child table is read through its parent"
        if doctype == slp.DETAIL:
            assert parent == slp.LIST, "a list's rows are read through the list"
            source = {f"{n}-{i}": dict(r, parent=n) for n, d in self.db.get(slp.LIST, {}).items()
                      for i, r in enumerate(d.get(slp.ROWS) or [])}
        else:
            source = self.db.get(doctype, {})
        recs = [r for r in source.values() if all(_match(r, f) for f in filters)
                and (not or_filters or any(_match(r, f) for f in or_filters))]
        if group_by and fields == [group_by]:
            return self._answer([{group_by: v} for v in sorted({r.get(group_by) for r in recs})])
        if group_by:                                         # warehouse, max(<field>) as made_up_to
            out = {}
            for r in recs:
                k = r.get(group_by)
                out[k] = max(out.get(k) or "", r.get(slp.FIELD) or "")
            return self._answer([{group_by: k, "made_up_to": v} for k, v in out.items()])
        return self._answer([{f: r.get(f) for f in fields} for r in recs])

    def _answer(self, rows):
        self.received.append(rows)
        return rows

    def insert(self, doctype, body):
        self.calls.append(("insert", doctype))
        self._fail("insert", doctype)
        name = f"ILP-{len(self.db.get(doctype, {})) + 1:04d}"
        self.put(doctype, name, **body)
        return {"name": name}

    def call(self, name, body):
        self.calls.append(("call", name))
        assert name == "item_prices" and len(body["items"]) <= slp.PRICES_MAX
        self.sizes.append((name, len(body["items"])))
        self.asked.append((body["pos_profile"], body["items"]))
        mine = {**self.till, **self.tills.get(body["pos_profile"], {})}
        return {"pos_profile": body["pos_profile"],
                "items": [{"item_code": c, "price_list_rate": mine.get(c, 0)} for c in body["items"]]}

    def lists(self):
        return [r for r in self.db.get(slp.LIST, {}).values() if r.get(slp.FIELD)]


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.now = at("2026-12-15T09:00:00")
        self.shop = Shop()
        self.svc = app.Service({"IVN_SHOP_URL": "https://chain.example.com", "IVN_SHOP_KEY": "k:s"}, tenant=self.shop,
                               now=lambda: self.now)

    def test_a_changed_price_makes_one_list_for_the_store_at_the_tills_own_price(self):
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.shop.price("row-2", "Z", 3.00, "2026-12-15 08:31:00.000000")          # the store has no stock record
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["lists"], out["labels"], out["no_format"]), (1, 1, ["Store 2"]))
        (made,) = self.shop.lists()
        self.assertEqual((made["warehouse"], made["format"], made["source"], made[slp.FIELD]),
                         ("Store 1", "Shelf 40x30", "None", "2026-12-15 09:00:00.000000"))
        self.assertEqual(made[slp.ROWS], [{"item": "A", "description": "Apple juice 1L", "uom": "Nos",
                                           "quantity_to_print": 1, "price": 2.49, "bar_code": "5000001"}])

    def test_nothing_changed_since_the_last_list_writes_nothing_and_the_next_change_makes_a_new_list(self):
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.svc.pass_site(self.shop)
        self.now = at("2026-12-15T10:00:00")
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 0)
        self.shop.price("row-3", "B", 1.10, "2026-12-15 10:20:00.000000")
        self.now = at("2026-12-15T11:00:00")
        self.svc.pass_site(self.shop)
        self.assertEqual([[r["item"] for r in m[slp.ROWS]] for m in self.shop.lists()], [["A"], ["B"]])

    def test_a_dated_price_is_listed_on_its_first_morning(self):
        self.shop.put(slp.LIST, "OLD", warehouse="Store 1", format="Shelf 40x30", **{slp.FIELD: "2026-12-15 18:00:00.000000"})
        self.shop.price("row-4", "B", 0.99, "2026-12-15 12:00:00.000000", frm="2026-12-16")
        self.now = at("2026-12-15T23:00:00")
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 0)                 # not before its day
        self.shop.till["B"] = 0.99
        self.now = at("2026-12-16T00:05:00")
        self.assertEqual(self.svc.pass_site(self.shop)["labels"], 1)
        self.assertEqual(self.shop.lists()[-1][slp.ROWS][0]["price"], 0.99)

    def test_a_site_without_the_handheld_takes_its_only_label_format(self):
        shop = Shop(handheld=False)
        del shop.db["Thermal Label"]["Peg 30x20"]
        shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        svc = app.Service({"IVN_SHOP_URL": "https://chain.example.com", "IVN_SHOP_KEY": "k:s"}, tenant=shop,
                          now=lambda: self.now)
        self.assertEqual(svc.pass_site(shop)["no_format"], [])
        self.assertEqual({m["format"] for m in shop.lists()}, {"Shelf 40x30"})

    def test_a_refused_list_is_counted_and_the_pass_goes_on(self):
        self.shop.put("Warehouse", "Store 2", is_group=0, custom_is_retail_store=1, custom_selling_price_list="Retail",
                      **{slp.FORMAT_FIELD: "Peg 30x20"})
        self.shop.put("Bin", "A-S2", item_code="A", warehouse="Store 2")
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.shop.fail[("insert", slp.LIST)] = 403
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["lists"], out["failed"]), (1, 1))

    def test_a_refused_read_ends_that_retailers_pass_with_its_error(self):
        self.shop.fail[("rows", "Item Price")] = 403
        out = self.svc.pass_all()
        self.assertIn("error", out["chain.example.com"])

    def test_it_reads_only_what_its_rights_cover_and_writes_only_label_lists(self):
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.svc.pass_site(self.shop)
        read = {d for op, d in self.shop.calls if op in ("rows", "doc")}
        self.assertTrue(read <= READS, read - READS)
        self.assertEqual({d for op, d in self.shop.calls if op == "insert"}, {slp.LIST})
        self.assertEqual({d for op, d in self.shop.calls if op == "call"}, {"item_prices"})

    def test_the_label_takes_the_tills_own_price_not_the_rows(self):
        self.shop.price("row-1", "A", 9.99, "2026-12-15 08:30:00.000000")
        self.shop.till["A"] = 2.49                          # a tap rings 2.49 (the till's own pricer)
        self.svc.pass_site(self.shop)
        self.assertEqual(self.shop.lists()[0][slp.ROWS][0]["price"], 2.49)

    def test_a_row_that_ended_yesterday_brings_the_price_back_on_the_mornings_list(self):
        self.shop.put(slp.LIST, "OLD", warehouse="Store 1", format="Shelf 40x30", **{slp.FIELD: "2026-12-14 18:00:00.000000"})
        self.shop.price("row-1", "A", 1.99, "2026-12-01 08:00:00.000000", upto="2026-12-14")   # an offer that ended
        self.shop.price("row-2", "A", 2.49, "2026-12-01 08:00:00.000000")
        self.assertEqual(self.svc.pass_site(self.shop)["labels"], 1)
        self.assertEqual(self.shop.lists()[-1][slp.ROWS][0]["price"], 2.49)

    def test_two_stores_on_one_list_each_from_its_own_last_list(self):
        self.shop.put("Warehouse", "Store 2", is_group=0, custom_is_retail_store=1, custom_selling_price_list="Retail",
                      **{slp.FORMAT_FIELD: "Peg 30x20"})
        self.shop.put("Bin", "B-S2", item_code="B", warehouse="Store 2")
        self.shop.put(slp.LIST, "S1-OLD", warehouse="Store 1", format="Shelf 40x30", **{slp.FIELD: "2026-12-15 08:00:00.000000"})
        self.shop.put(slp.LIST, "S2-OLD", warehouse="Store 2", format="Peg 30x20", **{slp.FIELD: "2026-12-14 08:00:00.000000"})
        self.shop.price("row-1", "B", 1.10, "2026-12-14 20:00:00.000000")    # after store 2's list, before store 1's
        out = self.svc.pass_site(self.shop)
        self.assertEqual([(m["warehouse"], [r["item"] for r in m[slp.ROWS]]) for m in self.shop.lists()[2:]],
                         [("Store 2", ["B"])])
        self.assertEqual(out["lists"], 1)

    def test_a_price_set_on_a_template_lists_its_variants(self):
        self.shop.put("Item", "SHIRT", item_name="Shirt", stock_uom="Nos", has_variants=1)
        self.shop.put("Item", "SHIRT-RED", item_name="Shirt red", stock_uom="Nos", variant_of="SHIRT")
        self.shop.put("Bin", "SR-S1", item_code="SHIRT-RED", warehouse="Store 1")
        self.shop.till["SHIRT-RED"] = 19.0
        self.shop.price("row-1", "SHIRT", 19.0, "2026-12-15 08:30:00.000000")
        self.svc.pass_site(self.shop)
        self.assertEqual([(r["item"], r["price"]) for r in self.shop.lists()[0][slp.ROWS]], [("SHIRT-RED", 19.0)])

    def second_store(self):
        self.shop.put("Warehouse", "Store 2", is_group=0, custom_is_retail_store=1, custom_selling_price_list="Retail",
                      **{slp.FORMAT_FIELD: "Peg 30x20"})
        self.shop.put("POS Profile", "Store 2 POS", warehouse="Store 2", selling_price_list="Retail")
        for code in ("A", "B"):
            self.shop.put("Bin", f"{code}-S2", item_code=code, warehouse="Store 2")

    def labels(self):
        return {m["warehouse"]: {(r["item"], r["uom"]): r["price"] for r in m[slp.ROWS]} for m in self.shop.lists()}

    def test_no_customers_suppliers_or_lots_price_reaches_the_service(self):
        for n, (field, who) in enumerate((("customer", "Contract Foods"), ("supplier", "Orchard Co"), ("batch_no", "LOT-9"))):
            self.shop.price(f"own-{n}", "A", 1.01 + n, "2026-12-15 08:30:00.000000", **{field: who})
            self.shop.price(f"own-b{n}", "B", 1.01 + n, "2026-12-15 08:30:00.000000", **{field: who})
        self.shop.price("general", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.svc.pass_site(self.shop)
        text = json.dumps(self.shop.received)
        for word in ("Contract Foods", "Orchard Co", "LOT-9", "1.01", "2.01", "3.01", "customer", "supplier", "batch_no", "own-"):
            self.assertNotIn(word, text)
        self.assertEqual(self.labels(), {"Store 1": {("A", "Nos"): 2.49}})      # B's general price did not change

    def test_a_customers_dated_price_is_not_read_in_an_hour_with_no_change(self):
        self.shop.price("own-1", "A", 1.01, "2026-12-01 08:00:00.000000", frm="2026-12-15", customer="Contract Foods")
        self.shop.price("own-2", "A", 1.02, "2026-12-01 08:00:00.000000", upto="2026-12-14", customer="Contract Foods")
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 0)
        self.assertEqual([r for rows in self.shop.received for r in rows if "price_list_rate" in r], [])

    def test_two_stores_on_one_list_each_carry_what_its_own_till_charges_its_walk_in_customer(self):
        self.second_store()
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.shop.price("row-2", "B", 1.10, "2026-12-15 08:30:00.000000")
        self.shop.price("walk-in-1", "A", 2.29, "2026-12-01 08:00:00.000000", customer="Walk-in 1")
        self.shop.price("walk-in-2", "A", 1.99, "2026-12-01 08:00:00.000000", customer="Walk-in 2")
        self.shop.tills = {"Store 1 POS": {"A": 2.29}, "Store 2 POS": {"A": 1.99}}
        self.svc.pass_site(self.shop)
        self.assertEqual(self.labels(), {"Store 1": {("A", "Nos"): 2.29, ("B", "Nos"): 1.10},
                                         "Store 2": {("A", "Nos"): 1.99, ("B", "Nos"): 1.10}})
        # B, which no customer has a price of its own for, is asked once for the list
        self.assertEqual(sorted(self.shop.asked), [("Store 1 POS", ["A"]), ("Store 1 POS", ["B"]), ("Store 2 POS", ["A"])])

    def test_a_store_with_no_till_takes_the_general_price(self):
        self.second_store()
        del self.shop.db["POS Profile"]["Store 2 POS"]
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.shop.price("walk-in-1", "A", 2.29, "2026-12-01 08:00:00.000000", customer="Walk-in 1")
        self.shop.tills = {"Store 1 POS": {"A": 2.29}}
        self.svc.pass_site(self.shop)
        self.assertEqual(self.labels(), {"Store 1": {("A", "Nos"): 2.29}, "Store 2": {("A", "Nos"): 2.49}})

    def test_a_variant_whose_template_has_a_customers_price_is_asked_at_each_stores_till(self):
        self.second_store()
        self.shop.put("Item", "SHIRT", item_name="Shirt", stock_uom="Nos", has_variants=1)
        self.shop.put("Item", "SHIRT-RED", item_name="Shirt red", stock_uom="Nos", variant_of="SHIRT")
        for n in (1, 2):
            self.shop.put("Bin", f"SR-S{n}", item_code="SHIRT-RED", warehouse=f"Store {n}")
        self.shop.price("row-1", "SHIRT-RED", 19.0, "2026-12-15 08:30:00.000000")         # the variant's own row changed
        self.shop.price("walk-in-2", "SHIRT", 17.0, "2026-12-01 08:00:00.000000", customer="Walk-in 2")
        self.shop.tills = {"Store 1 POS": {"SHIRT-RED": 19.0}, "Store 2 POS": {"SHIRT-RED": 17.0}}
        self.svc.pass_site(self.shop)
        self.assertEqual(self.labels(), {"Store 1": {("SHIRT-RED", "Nos"): 19.0}, "Store 2": {("SHIRT-RED", "Nos"): 17.0}})

    def test_a_box_a_tap_rings_takes_the_tills_own_price_too(self):
        self.shop.put("Item", "A", item_name="Apple juice 1L", stock_uom="Nos", sales_uom="Box")
        self.shop.put("UOM Conversion Detail", "u1", parent="A", uom="Box", conversion_factor=6)
        self.shop.price("row-1", "A", 27.0, "2026-12-15 08:30:00.000000")
        self.shop.db["Item Price"]["row-1"]["uom"] = "Box"
        self.shop.tills = {"Store 1 POS": {"A": 25.0}}
        self.svc.pass_site(self.shop)
        self.assertEqual(self.labels(), {"Store 1": {("A", "Box"): 25.0}})

    def test_a_serial_numbered_or_weighed_item_never_puts_its_unit_price_on_a_pack(self):
        for field in ("has_serial_no", "custom_is_weighted_item"):
            shop = Shop()
            shop.put("Item", "A", item_name="Phone", stock_uom="Nos", sales_uom="Box", **{field: 1})
            shop.put("UOM Conversion Detail", "u1", parent="A", uom="Box", conversion_factor=6)
            shop.price("row-1", "A", 27.0, "2026-12-15 08:30:00.000000")
            shop.db["Item Price"]["row-1"]["uom"] = "Box"                      # the till rings it by the unit: 2.49
            self.svc.pass_site(shop)
            self.assertEqual([(r["uom"], r["price"]) for r in shop.lists()[0][slp.ROWS]], [("Box", 27.0)])

    def test_a_list_made_before_the_update_is_where_the_next_one_starts(self):
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.shop.put(slp.LIST, "BEFORE", warehouse="Store 1", format="Shelf 40x30", source="None", **{
            slp.FIELD: "2026-12-15 08:31:00.000000", slp.ROWS: [{"item": "A", "uom": "Nos", "price": 2.49, "quantity_to_print": 1}]})
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 0)
        self.shop.price("row-2", "B", 1.10, "2026-12-15 08:50:00.000000")
        self.svc.pass_site(self.shop)
        self.assertEqual([[r["item"] for r in m[slp.ROWS]] for m in self.shop.lists()], [["A"], ["B"]])

    def test_a_hundred_stores_with_a_walk_in_customer_each_ask_few_questions(self):
        for i in range(100):
            name = f"Store {i:03d} High Street"
            self.shop.put("Warehouse", name, is_group=0, custom_is_retail_store=1, custom_selling_price_list="Retail",
                          **{slp.FORMAT_FIELD: "Shelf 40x30"})
            self.shop.put("POS Profile", f"{name} POS", warehouse=name, selling_price_list="Retail")
            for code in ("A", "B"):
                self.shop.put("Bin", f"{code}-{i}", item_code=code, warehouse=name)
        for code, rate in (("A", 2.49), ("B", 1.10)):
            self.shop.price(f"row-{code}", code, rate, "2026-12-15 08:30:00.000000")
        self.shop.price("walk-in", "A", 2.29, "2026-12-01 08:00:00.000000", customer="Walk-in 7")
        self.svc.pass_site(self.shop)
        self.assertEqual(len([p for p, items in self.shop.asked if items == ["A"]]), 101)     # once a store
        self.assertEqual(len([p for p, items in self.shop.asked if items == ["B"]]), 1)       # once for the list

    def test_a_save_just_before_the_last_mark_is_read_again_and_not_listed_twice(self):
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:59:59.000000")
        self.svc.pass_site(self.shop)                                          # 09:00: listed
        self.now = at("2026-12-15T10:00:00")
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 0)          # read again, already on the list

    def test_a_chain_of_sixty_stores_keeps_every_request_line_small(self):
        for i in range(60):
            name = f"Store {i:02d} Long High Street Branch"
            self.shop.put("Warehouse", name, is_group=0, custom_is_retail_store=1, custom_selling_price_list="Retail",
                          **{slp.FORMAT_FIELD: "Shelf 40x30"})
            self.shop.put("Bin", f"A-{i}", item_code="A", warehouse=name)
        for i in range(700):
            self.shop.put("Item", f"ITEM-{i:05d}", item_name="x", stock_uom="Nos")
            self.shop.price(f"row-x{i}", f"ITEM-{i:05d}", 1, "2026-12-15 08:30:00.000000")
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        out = self.svc.pass_site(self.shop)
        self.assertEqual(out["lists"], 61)                                     # Store 1 and the sixty
        self.assertLess(max(self.shop.addresses), 4094)                        # a site refuses a longer request line
        self.assertTrue(all(n <= slp.PRICES_MAX for op, n in self.shop.sizes))

    def test_health_answers_and_anything_else_is_not_found(self):
        code, body, _ = self.svc.handle("GET", "/health", {}, b"")
        self.assertEqual((code, json.loads(body)["ok"]), (200, 1))
        self.assertEqual(self.svc.handle("POST", "/slp/anything", {}, b"")[0], 404)

    def test_the_library_app_needs_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_slp", "IVN_SHOPS_FILE": os.devnull})


if __name__ == "__main__":
    unittest.main()
