"""S72's service against a stand-in for the retailer's iVendNext: a pass makes one list per store with changes and
nothing when nothing changed, no price row of a customer, a supplier or a lot reaches the service, each store's labels
carry what its own till charges its walk-in customer, a wrong price taken back in any way brings the right label back, the next
list starts where the last one ended, a dated price is listed on its day, a store with no label format is named, a site
without the Handheld is read again without its field, a refused write or a till that does not answer leaves the other
stores' lists, the reads are the app's rights and nothing else, and health answers.

    python3 -m unittest discover -s samples/s72_shelf_labels/tests -p 'test_*.py'
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import threading
import unittest
import urllib.parse
import zoneinfo

SAMPLE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(SAMPLE, "service"))
import app  # noqa: E402
import shelf  # noqa: E402
import slp  # noqa: E402

ZONE = "Africa/Nairobi"
READS = {"System Settings", "Warehouse", "POS Profile", "Thermal Label", "Item Label Printing", "Item Price", "Item",
         "Bin", "Item Barcode", "UOM Conversion Detail", "Item Label Printing Detail"}
OWN = {"PP SLP Shelf check", "PP SLP Shelf check item"}          # the app's own record types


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
    if op == "like":
        return value.strip("%").lower() in str(got).lower()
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
        self.steps: list = []           # each till asked and each list written, in order
        self.lock = threading.Lock()    # stores are worked side by side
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
        self.codes: dict = {"5000001": {"item_code": "A"}}      # the site's own lookup of a scanned code
        self.currency = "USD"
        self.checks = True              # False: a site on an earlier version, with no shelf checks
        self.lists_say = True           # False: a site not updated yet, whose lists do not say their price list
        self.clock = None               # the site's clock, for a record's creation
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

    def rows(self, doctype, fields, filters, or_filters=None, parent="", group_by="", limit=0, order_by=""):
        self.calls.append(("rows", doctype))
        self._fail("rows", doctype)
        if doctype in OWN and not self.checks:
            raise app.TenantError(f"GET {doctype} -> HTTP 404", 404, "DoesNotExistError")
        self.addresses.append(len(urllib.parse.urlsplit(app.Tenant("https://chain.example.com", "k", "s")._url(
            doctype, app.Tenant.query(fields, filters, or_filters, parent, group_by))).query) + len(doctype) + 40)
        if doctype == "Warehouse" and not self.handheld and slp.HH_FORMAT in fields:
            raise app.TenantError("GET Warehouse -> HTTP 417", 417, "DataError")
        if doctype == slp.LIST and slp.PRICE_LIST in fields and not self.lists_say:
            raise app.TenantError(f"GET {doctype} -> HTTP 417", 417, "DataError")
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
        if doctype == shelf.CHECK and group_by == "shelf_check":              # shelf_check, max(creation) as last
            return self._answer([{group_by: v, "last": max(r["creation"] for r in recs if r[group_by] == v)} for v in {r[group_by] for r in recs}])
        if doctype == shelf.CHECK and group_by:                               # store, item, unit
            return self._answer([dict(zip(fields, k)) for k in sorted({tuple(r.get(f) for f in fields) for r in recs})])
        if group_by and fields == [group_by]:
            return self._answer([{group_by: v} for v in sorted({r.get(group_by) for r in recs})])
        if group_by == "parent":                             # parent, count(name) as labels
            return self._answer([{"parent": p, "labels": sum(r["parent"] == p for r in recs)}
                                 for p in sorted({r["parent"] for r in recs})])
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
        with self.lock:
            if body.get("client_key") and any(r["client_key"] == body["client_key"] for r in self.db.get(doctype, {}).values()):
                raise app.TenantError(f"POST {doctype} -> HTTP 409", 409, "UniqueValidationError")
            if doctype == shelf.CHECK and body["item"] not in self.db["Item"]:
                raise app.TenantError(f"POST {doctype} -> HTTP 417", 417, "LinkValidationError")
            name = f"{'ILP' if doctype == slp.LIST else 'SLP'}-{len(self.db.get(doctype, {})) + 1:04d}"
            self.put(doctype, name, **{"creation": self.clock() if self.clock else ""}, **body)
            if doctype == slp.LIST and not self.lists_say:
                self.db[doctype][name].pop(slp.PRICE_LIST, None)      # a site drops a field it does not have
            if doctype == slp.LIST:
                self.steps.append(("list", body["warehouse"]))
        return dict(body, name=name)

    def update(self, doctype, name, body):
        self.calls.append(("update", doctype))
        self._fail("update", doctype)
        self.db[doctype][name].update(body)
        return dict(self.db[doctype][name])

    def call(self, name, body):
        self.calls.append(("call", name))
        if name == "scan_barcode":
            return dict(self.codes.get(body["search_value"]) or {})
        self._fail("call", body["pos_profile"])
        assert name == "item_prices" and len(body["items"]) <= slp.PRICES_MAX
        self.sizes.append((name, len(body["items"])))
        self.asked.append((body["pos_profile"], sorted(body["items"])))
        self.steps.append(("till", body["pos_profile"]))
        mine = {**self.till, **self.tills.get(body["pos_profile"], {})}
        return {"pos_profile": body["pos_profile"], "currency": self.currency,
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
        self.assertTrue(read <= READS | OWN, read - READS)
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

    def moving_store(self, **was):
        """Store 1, whose last list was made from *Retail* an hour ago, sells from *Airport* now: A 2.49 on both, B 1.10 and 1.35."""
        self.shop.put(slp.LIST, "OLD", warehouse="Store 1", format="Shelf 40x30",
                      **{slp.FIELD: "2026-12-15 08:00:00.000000", slp.PRICE_LIST: "Retail", **was})
        for lst, a, b in (("Retail", 2.49, 1.10), ("Airport", 2.49, 1.35)):
            for code, rate in (("A", a), ("B", b), ("Z", a + b)):
                self.shop.put("Item Price", f"{lst}-{code}", item_code=code, uom="Nos", price_list=lst, price_list_rate=rate,
                              modified="2026-11-01 08:00:00.000000")
        self.shop.db["Warehouse"]["Store 1"]["custom_selling_price_list"] = "Airport"
        self.shop.db["POS Profile"]["Store 1 POS"]["selling_price_list"] = "Airport"
        self.shop.till = {"A": 2.49, "B": 1.35, "Z": 3.84}

    def test_a_store_that_moved_to_another_price_list_gets_every_label_whose_price_is_not_the_same_on_both(self):
        self.moving_store()
        out = self.svc.pass_site(self.shop)
        made = self.shop.lists()[-1]
        self.assertEqual((out["lists"], made[slp.PRICE_LIST]), (1, "Airport"))
        self.assertEqual({(r["item"], r["price"]) for r in made[slp.ROWS]}, {("B", 1.35)})   # A is the same, Z has no stock record
        self.now = at("2026-12-15T10:00:00")
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 0)               # its last list says the new one

    def test_a_moved_stores_label_from_before_the_old_lists_last_change_is_listed_too(self):
        self.moving_store()                      # A went to 2.49 on Retail after the last list: the shelf still says the price before
        self.shop.db["Item Price"]["Retail-A"]["modified"] = "2026-12-15 08:20:00.000000"
        self.svc.pass_site(self.shop)
        self.assertEqual({r["item"] for r in self.shop.lists()[-1][slp.ROWS]}, {"A", "B"})

    def test_a_moved_store_lists_what_its_walk_in_customer_has_a_price_of_its_own_for_on_either_list(self):
        for lst in ("Retail", "Airport"):
            with self.subTest(lst):
                self.setUp()
                self.moving_store()
                self.shop.db["Warehouse"]["Store 1"][slp.WALK_IN] = "Walk-in 1"
                self.shop.put("Item Price", "own", item_code="A", uom="Nos", price_list=lst, price_list_rate=2.01, customer="Walk-in 1",
                              modified="2026-11-01 08:00:00.000000")
                self.shop.put("Item Price", "other", item_code="Z", uom="Nos", price_list=lst, price_list_rate=2.02, customer="Contract Foods",
                              modified="2026-11-01 08:00:00.000000")
                self.svc.pass_site(self.shop)
                self.assertEqual({r["item"] for r in self.shop.lists()[-1][slp.ROWS]}, {"A", "B"})
                self.assertNotIn("2.01", json.dumps(self.shop.received))
                self.assertNotIn("Contract Foods", json.dumps(self.shop.received))

    def test_a_store_that_stayed_gets_nothing_when_another_moves(self):
        self.second_store()
        self.shop.put(slp.LIST, "OLD-2", warehouse="Store 2", format="Peg 30x20",
                      **{slp.FIELD: "2026-12-15 08:00:00.000000", slp.PRICE_LIST: "Retail"})
        self.moving_store()
        self.svc.pass_site(self.shop)
        self.assertEqual([m["warehouse"] for m in self.shop.lists()[2:]], ["Store 1"])

    def test_a_store_is_judged_by_its_last_list_never_an_older_one_whatever_comes_first(self):
        self.moving_store(**{slp.PRICE_LIST: "Airport"})                          # it moved a week ago: its last list says the new one
        lists = self.shop.db[slp.LIST]
        self.shop.put(slp.LIST, "OLDER", warehouse="Store 1", format="Shelf 40x30",
                      **{slp.FIELD: "2026-12-11 08:00:00.000000", slp.PRICE_LIST: "Retail"})     # answered after the last one
        self.assertEqual(list(lists), ["OLD", "OLDER"])
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 0)

    def test_the_stock_records_of_the_chains_other_stores_are_dropped_as_they_come(self):
        self.moving_store()
        for n in range(3, 40):
            for code in ("A", "B"):
                self.shop.put("Bin", f"{code}-S{n}", item_code=code, warehouse=f"Store {n}")
        kept = []
        real = app.together
        app.together = lambda calls, most=app.READERS: kept.append(real(calls, most)) or kept[-1]
        try:
            self.svc.pass_site(self.shop)
        finally:
            app.together = real
        self.assertNotIn("Store 39", repr(kept))                                  # nothing the pass holds names them
        self.assertEqual({r["item"] for r in self.shop.lists()[-1][slp.ROWS]}, {"B"})

    def test_a_last_list_that_does_not_say_its_price_list_is_no_move(self):
        self.moving_store(**{slp.PRICE_LIST: None})                               # made by the version before
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 0)

    def test_a_site_not_updated_is_read_without_the_price_list_and_its_lists_are_made_as_before(self):
        self.shop.lists_say = False
        self.moving_store()
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.shop.db["Item Price"]["row-1"]["price_list"] = "Airport"
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["lists"], out["failed"]), (1, 0))
        self.assertEqual({r["item"] for r in self.shop.lists()[-1][slp.ROWS]}, {"A"})

    def test_no_customers_suppliers_or_lots_price_reaches_the_service(self):
        for n, (field, who) in enumerate((("customer", "Contract Foods"), ("supplier", "Orchard Co"), ("batch_no", "LOT-9"))):
            self.shop.price(f"own-{n}", "A", 1.01 + n, "2026-12-15 08:30:00.000000", **{field: who})
            self.shop.price(f"own-b{n}", "B", 1.01 + n, "2026-12-15 08:30:00.000000", **{field: who})
        self.shop.price("general", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.svc.pass_site(self.shop)
        self.assertTrue(self.shop.received)
        text = json.dumps([rows for rows in self.shop.received if not any(slp.WALK_IN in r for r in rows)])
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
        # one question a store, to its own till, for all its items
        self.assertEqual(sorted(self.shop.asked), [("Store 1 POS", ["A", "B"]), ("Store 2 POS", ["A", "B"])])

    def test_a_store_whose_walk_in_customer_has_a_price_list_of_its_own_changes_no_other_stores_labels(self):
        self.second_store()                                     # Store 1's till rings the airport's list
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.shop.tills = {"Store 1 POS": {"A": 26.0}}          # no price row names a customer: nothing tells them apart
        self.svc.pass_site(self.shop)
        self.assertEqual(self.labels(), {"Store 1": {("A", "Nos"): 26.0}, "Store 2": {("A", "Nos"): 2.49}})

    def a_wrong_price_is_listed(self):
        """A at 10.00; at 08:30 somebody makes a row at 150.00 from today; the 09:00 pass prints it."""
        self.shop.price("right", "A", 10.0, "2026-12-01 08:00:00.000000", frm="2026-12-01")
        self.shop.price("wrong", "A", 150.0, "2026-12-15 08:30:00.000000", frm="2026-12-15")
        self.shop.till["A"] = 150.0
        self.svc.pass_site(self.shop)
        self.assertEqual(self.labels(), {"Store 1": {("A", "Nos"): 150.0}})
        self.now, self.shop.till["A"] = at("2026-12-15T10:00:00"), 10.0

    def next_list(self):
        self.svc.pass_site(self.shop)
        return [{(r["item"], r["uom"]): r["price"] for r in m[slp.ROWS]} for m in self.shop.lists()[1:]]

    def test_a_wrong_price_moved_to_a_later_day_brings_the_right_label_back_and_is_listed_on_its_day(self):
        self.a_wrong_price_is_listed()
        self.shop.db["Item Price"]["wrong"].update(valid_from="2026-12-22", modified="2026-12-15 09:20:00.000000")
        self.assertEqual(self.next_list(), [{("A", "Nos"): 10.0}])
        self.now = at("2026-12-15T11:00:00")
        self.assertEqual(self.next_list(), [{("A", "Nos"): 10.0}])                     # once
        self.now, self.shop.till["A"] = at("2026-12-22T00:05:00"), 150.0
        self.assertEqual(self.next_list(), [{("A", "Nos"): 10.0}, {("A", "Nos"): 150.0}])

    def test_a_wrong_price_deleted_brings_the_right_label_back(self):
        self.a_wrong_price_is_listed()
        del self.shop.db["Item Price"]["wrong"]
        self.assertEqual(self.next_list(), [{("A", "Nos"): 10.0}])

    def test_a_wrong_price_given_to_the_customer_it_was_for_brings_the_right_label_back(self):
        self.a_wrong_price_is_listed()
        self.shop.db["Item Price"]["wrong"].update(customer="Contract Foods", modified="2026-12-15 09:20:00.000000")
        self.assertEqual(self.next_list(), [{("A", "Nos"): 10.0}])

    def test_a_wrong_price_typed_over_is_listed_once(self):
        self.a_wrong_price_is_listed()
        self.shop.db["Item Price"]["wrong"].update(price_list_rate=10.0, modified="2026-12-15 09:20:00.000000")
        self.assertEqual(self.next_list(), [{("A", "Nos"): 10.0}])

    def test_a_deleted_price_of_a_pack_no_tap_rings_brings_its_right_label_back(self):
        self.shop.put("UOM Conversion Detail", "u1", parent="A", uom="Box", conversion_factor=6)
        self.shop.price("unit", "A", 2.0, "2026-12-01 08:00:00.000000")
        self.shop.price("wrong", "A", 99.0, "2026-12-15 08:30:00.000000")
        self.shop.db["Item Price"]["wrong"]["uom"] = "Box"
        self.svc.pass_site(self.shop)
        del self.shop.db["Item Price"]["wrong"]
        self.now = at("2026-12-15T10:00:00")
        self.assertEqual(self.next_list(), [{("A", "Box"): 12.0}])

    def test_a_variants_label_goes_back_when_its_templates_wrong_price_is_deleted(self):
        self.shop.put("Item", "SHIRT", item_name="Shirt", stock_uom="Nos", has_variants=1)
        self.shop.put("Item", "SHIRT-RED", item_name="Shirt red", stock_uom="Nos", variant_of="SHIRT")
        self.shop.put("Bin", "SR-S1", item_code="SHIRT-RED", warehouse="Store 1")
        self.shop.price("right", "SHIRT", 19.0, "2026-12-01 08:00:00.000000", frm="2026-12-01")
        self.shop.price("wrong", "SHIRT", 190.0, "2026-12-15 08:30:00.000000", frm="2026-12-15")
        self.shop.till["SHIRT-RED"] = 190.0
        self.svc.pass_site(self.shop)
        del self.shop.db["Item Price"]["wrong"]
        self.shop.till["SHIRT-RED"], self.now = 19.0, at("2026-12-15T10:00:00")
        self.assertEqual(self.next_list(), [{("SHIRT-RED", "Nos"): 19.0}])
        self.shop.asked.clear()
        self.now = at("2026-12-15T11:00:00")
        self.svc.pass_site(self.shop)
        self.assertEqual(self.shop.asked, [])                   # the template's own row says the label is right

    def test_an_hour_with_no_change_asks_no_till_about_labels_that_are_right(self):
        self.second_store()
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.shop.price("row-2", "B", 1.10, "2026-12-15 08:30:00.000000")
        self.shop.tills = {"Store 2 POS": {"B": 1.05}}          # Store 2's walk-in customer has a price of its own
        self.svc.pass_site(self.shop)
        self.shop.asked.clear()
        self.now = at("2026-12-15T10:00:00")
        self.shop.received.clear()
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 0)
        self.assertEqual(self.shop.asked, [("Store 2 POS", ["B"])])
        # nor is the stock of an item whose label is right read again, in any warehouse
        self.assertEqual({r["item_code"] for rows in self.shop.received for r in rows if set(r) == {"item_code", "warehouse"}}, {"B"})

    def test_only_the_newest_label_of_the_last_days_is_looked_at_again(self):
        def label(name, mark, price, item="A"):
            self.shop.put(slp.LIST, name, warehouse="Store 1", format="Shelf 40x30", **{slp.FIELD: mark, slp.ROWS: [
                {"item": item, "uom": "Nos", "price": price, "quantity_to_print": 1}]})
        self.shop.price("right", "A", 2.49, "2026-12-01 08:00:00.000000")
        self.shop.price("right-b", "B", 1.10, "2026-12-01 08:00:00.000000")
        label("L2", "2026-12-15 08:00:00.000000", 1.10, "B")    # the store's last list
        label("L1", "2026-12-14 08:00:00.000000", 2.49)
        label("L0", "2026-12-13 08:00:00.000000", 9.0)          # an older label, already printed over
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 0)
        label("L1", "2026-12-07 08:00:00.000000", 9.0)          # eight days old: not looked at
        label("L0", "2026-12-06 08:00:00.000000", 9.0)
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 0)
        label("L1", "2026-12-09 08:00:00.000000", 9.0)          # six days old
        self.assertEqual(self.svc.pass_site(self.shop)["labels"], 1)

    def test_a_wrong_label_two_lists_back_is_put_right_and_a_right_one_is_not_repeated(self):
        self.a_wrong_price_is_listed()                          # A at 150.00
        self.shop.till["A"] = 150.0
        self.shop.price("row-b", "B", 1.10, "2026-12-15 09:30:00.000000")
        self.assertEqual(self.next_list(), [{("B", "Nos"): 1.10}])       # A still rings 150.00: its label stays
        del self.shop.db["Item Price"]["wrong"]                 # taken back two lists later
        self.shop.till["A"], self.now = 10.0, at("2026-12-15T11:00:00")
        self.assertEqual(self.next_list(), [{("B", "Nos"): 1.10}, {("A", "Nos"): 10.0}])
        self.now = at("2026-12-15T12:00:00")                    # B's label is not on the last list, and is right
        self.assertEqual(self.next_list(), [{("B", "Nos"): 1.10}, {("A", "Nos"): 10.0}])

    def test_a_week_of_very_many_labels_is_read_from_its_newest_lists(self):
        self.shop.price("right", "A", 2.49, "2026-12-01 08:00:00.000000")
        self.shop.price("right-b", "B", 1.10, "2026-12-01 08:00:00.000000")
        for n, (item, day) in enumerate((("A", "10"), ("B", "12"), ("Z", "14"))):
            self.shop.put(slp.LIST, f"L{n}", warehouse="Store 1", format="Shelf 40x30", **{
                slp.FIELD: f"2026-12-{day} 08:00:00.000000", slp.ROWS: [{"item": item, "uom": "Nos", "price": 9.0}]})
        most, slp.LOOK_AGAIN_ROWS = slp.LOOK_AGAIN_ROWS, 2
        self.addCleanup(setattr, slp, "LOOK_AGAIN_ROWS", most)
        self.svc.pass_site(self.shop)
        self.assertEqual([r["item"] for r in self.shop.lists()[-1][slp.ROWS]], ["B"])      # A's list is the oldest
        slp.LOOK_AGAIN_ROWS = 0                                 # a last list too long to read is left too: the pass goes on
        self.shop.received.clear()
        self.svc.pass_site(self.shop)
        self.assertEqual([r for rows in self.shop.received for r in rows if "price" in r], [])

    def test_a_list_older_than_a_week_is_still_where_the_next_one_starts(self):
        self.shop.price("row-1", "A", 2.49, "2026-12-01 08:59:30.000000")
        self.shop.price("row-b", "B", 1.10, "2026-11-20 08:00:00.000000")
        self.shop.put(slp.LIST, "OLD", warehouse="Store 1", format="Shelf 40x30", **{slp.FIELD: "2026-12-01 09:00:00.000000",
                      slp.ROWS: [{"item": c, "uom": "Nos", "price": p, "quantity_to_print": 1} for c, p in (("A", 2.49), ("B", 9.0))]})
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 0)

    def test_a_store_is_done_before_the_next_ones_till_is_asked(self):
        self.second_store()                                     # a pass cut short keeps the stores it finished
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        most, app.STORES = app.STORES, 1
        self.addCleanup(setattr, app, "STORES", most)
        self.svc.pass_site(self.shop)
        self.assertEqual(self.shop.steps, [("till", "Store 1 POS"), ("list", "Store 1"), ("till", "Store 2 POS"), ("list", "Store 2")])

    def test_a_price_saved_again_unchanged_is_not_listed_again(self):
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.svc.pass_site(self.shop)
        self.shop.price("row-2", "B", 1.10, "2026-12-15 09:30:00.000000")
        self.now = at("2026-12-15T10:00:00")
        self.svc.pass_site(self.shop)                           # the store's last list holds B alone
        self.shop.price("row-1", "A", 2.49, "2026-12-15 10:30:00.000000")        # a price sync writes A again
        self.now = at("2026-12-15T11:00:00")
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 0)

    def test_a_till_that_does_not_answer_leaves_the_other_stores_lists_and_its_own_come_an_hour_later(self):
        self.second_store()
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.shop.fail[("call", "Store 1 POS")] = 504
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["lists"], out["failed"], set(self.labels())), (1, 1, {"Store 2"}))
        self.now = at("2026-12-15T10:00:00")
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 1)
        self.assertEqual(self.labels()["Store 1"], {("A", "Nos"): 2.49})

    def test_a_store_with_no_till_takes_the_general_price(self):
        self.second_store()
        del self.shop.db["POS Profile"]["Store 2 POS"]
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        self.shop.price("walk-in-1", "A", 2.29, "2026-12-01 08:00:00.000000", customer="Walk-in 1")
        self.shop.tills = {"Store 1 POS": {"A": 2.29}}
        self.svc.pass_site(self.shop)
        self.assertEqual(self.labels(), {"Store 1": {("A", "Nos"): 2.29}, "Store 2": {("A", "Nos"): 2.49}})

    def test_a_variant_rings_its_own_stores_price(self):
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
        self.assertEqual(sorted({p for p, _ in self.shop.asked}), sorted(p for p in self.shop.db["POS Profile"]))
        self.assertEqual((len(self.shop.asked), {tuple(i) for _, i in self.shop.asked}), (101, {("A", "B")}))  # one each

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

    # ── a price by the pack, a pack at the unit's price, the walk-in customer's own price ──
    def case_of_water(self, **item):
        self.shop.put("Item", "A", item_name="Water", stock_uom="Nos", **item)
        self.shop.put("UOM Conversion Detail", "u1", parent="A", uom="Case", conversion_factor=24)

    def test_a_label_for_one_case_never_carries_the_price_by_the_five(self):
        self.case_of_water()
        self.shop.price("each", "A", 1.50, "2026-12-01 08:00:00.000000", frm="2026-01-01")
        self.shop.price("case", "A", 30.0, "2026-12-01 08:00:00.000000", frm="2026-01-01")
        self.shop.price("by-five", "A", 26.0, "2026-12-15 08:30:00.000000", frm="2026-12-01", packing_unit=5)
        for n in ("case", "by-five"):
            self.shop.db["Item Price"][n]["uom"] = "Case"
        self.svc.pass_site(self.shop)
        self.assertEqual(self.labels(), {"Store 1": {("A", "Case"): 30.0}})
        del self.shop.db["Item Price"]["case"]                  # the case has the by-the-five price alone: no price for one
        self.shop.db["Item Price"]["by-five"]["modified"] = "2026-12-15 09:30:00.000000"
        self.now = at("2026-12-15T10:00:00")
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 0)

    def test_a_pack_at_the_units_price_is_listed_with_its_unit(self):
        self.case_of_water(sales_uom="Case")
        self.shop.price("each", "A", 1.50, "2026-12-15 08:30:00.000000")
        self.shop.till["A"] = 36.0                              # a tap rings the case: 24 x 1.50
        self.svc.pass_site(self.shop)
        self.assertEqual(self.labels(), {"Store 1": {("A", "Nos"): 1.50, ("A", "Case"): 36.0}})

    def test_a_pack_with_a_price_of_its_own_is_not_listed_when_the_units_price_changes(self):
        self.case_of_water(sales_uom="Case")
        self.shop.price("each", "A", 1.50, "2026-12-15 08:30:00.000000")
        self.shop.price("case", "A", 30.0, "2026-12-01 08:00:00.000000")
        self.shop.db["Item Price"]["case"]["uom"] = "Case"
        self.shop.till["A"] = 30.0
        self.svc.pass_site(self.shop)
        self.assertEqual(self.labels(), {"Store 1": {("A", "Nos"): 1.50}})

    def test_a_pack_no_tap_rings_is_listed_where_a_shelf_check_has_met_it(self):
        self.second_store()
        self.case_of_water()                                    # sold by the bottle, the case scanned by its own code
        self.shop.till["A"] = 1.50
        self.shop.put(shelf.CHECK, "C1", store="Store 2", item="A", unit="Case", taken_back=0, till_price=36.0, answer="Right", creation="2026-06-01")
        self.shop.put(shelf.CHECK, "C2", store="Store 1", item="A", unit="Case", taken_back=1, till_price=36.0, answer="Right", creation="2026-06-01")
        self.shop.price("each", "A", 1.50, "2026-12-15 08:30:00.000000")
        self.svc.pass_site(self.shop)
        self.assertEqual(self.labels(), {"Store 1": {("A", "Nos"): 1.50}, "Store 2": {("A", "Nos"): 1.50, ("A", "Case"): 36.0}})

    def test_a_walk_in_customers_own_price_changed_alone_makes_that_stores_list_and_its_price_is_never_read(self):
        self.second_store()
        self.shop.db["Warehouse"]["Store 2"][slp.WALK_IN] = "Mall walk-in"
        self.shop.db["Warehouse"]["Store 1"][slp.WALK_IN] = "Street walk-in"
        self.shop.price("general", "A", 2.49, "2026-12-01 08:00:00.000000")
        self.shop.price("own", "A", 1.77, "2026-12-15 08:30:00.000000", customer="Mall walk-in")
        self.shop.price("contract", "B", 1.66, "2026-12-15 08:30:00.000000", customer="Contract Foods")
        self.shop.tills = {"Store 2 POS": {"A": 1.77}}
        self.svc.pass_site(self.shop)
        self.assertEqual(self.labels(), {"Store 2": {("A", "Nos"): 1.77}})
        text = json.dumps(self.shop.received)
        self.assertNotIn("1.77", text)                          # the till said it: the row's price was never asked for
        self.assertNotIn("Contract Foods", text)
        self.now = at("2026-12-15T10:00:00")
        self.assertEqual(self.svc.pass_site(self.shop)["lists"], 0)

    def test_a_walk_in_customers_price_that_ended_brings_the_general_one_back(self):
        self.shop.db["Warehouse"]["Store 1"][slp.WALK_IN] = "Mall walk-in"
        self.shop.put(slp.LIST, "OLD", warehouse="Store 1", format="Shelf 40x30", **{slp.FIELD: "2026-12-14 18:00:00.000000", slp.ROWS: []})
        self.shop.price("general", "A", 2.49, "2026-12-01 08:00:00.000000")
        self.shop.price("own", "A", 1.77, "2026-12-01 08:00:00.000000", customer="Mall walk-in", upto="2026-12-14")
        self.svc.pass_site(self.shop)
        self.assertEqual(self.labels()["Store 1"], {("A", "Nos"): 2.49})

    def test_a_site_on_an_earlier_version_gets_its_lists_as_before(self):
        self.shop.checks = False
        self.shop.price("row-1", "A", 2.49, "2026-12-15 08:30:00.000000")
        out = self.svc.pass_all()["chain.example.com"]
        self.assertEqual((out["lists"], "rounds" in out, "error" in out), (1, False, False))

    def test_health_answers_and_anything_else_is_not_found(self):
        code, body, _ = self.svc.handle("GET", "/health", {}, b"")
        self.assertEqual((code, json.loads(body)["ok"]), (200, 1))
        self.assertEqual(self.svc.handle("POST", "/slp/anything", {}, b"")[0], 404)

    def test_the_library_app_needs_its_prefix(self):
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_slp", "IVN_SHOPS_FILE": os.devnull})


if __name__ == "__main__":
    unittest.main()
